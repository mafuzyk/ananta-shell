#!/usr/bin/env python3
"""Optional physical display brightness backend for Ananta QuickShell.

CLI contract:
    python3 -B display_light.py read OUTPUT
    python3 -B display_light.py set OUTPUT PERCENT
    python3 -B display_light.py step OUTPUT SIGNED_PERCENT

Always prints exactly one JSON line to stdout:
    {"ok": bool, "backend": "ddc"|"backlight"|"", "value": int, "reason": str}

Hardware access is strictly gated on:
    Jay managed session:
        JAY_SHELL_SESSION == "1"
        ANANTA_HARDWARE == "1"
        MAFU_NESTED not present in environment
    Opt-in daily Hyprland session:
        ANANTA_DAILY == "1"
        ANANTA_HARDWARE == "1"
        ANANTA_SESSION_BACKEND == "hyprland"
        ANANTA_SESSION_ROLE == "attached"
        ANANTA_DESKTOP == "1"
        MAFU_NESTED, WAYLAND_SOCKET and JAY_SHELL_SESSION absent
        session verified and the real output active in j/monitors through
        adapters/hyprland/settings.py Connection
"""

from __future__ import annotations

import contextlib
import dataclasses
import errno
import fcntl
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
from typing import Callable, Iterator, Mapping, Sequence

HERE = Path(__file__).resolve().parent
HYPRLAND_DIR = HERE / "adapters" / "hyprland"
for _path in (str(HERE), str(HYPRLAND_DIR)):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import binaries  # noqa: E402
import settings as hypr_settings  # noqa: E402

SYS_ROOT = Path("/sys")
DDCUTIL_BIN = "/usr/bin/ddcutil"
DEFAULT_PATH = binaries.trusted_path() or "/usr/bin:/bin"

MIN_PERCENT = 5
MAX_PERCENT = 100
MIN_STEP = -25
MAX_STEP = 25

DDC_TIMEOUT_SECONDS = 3.0
BACKLIGHT_TIMEOUT_SECONDS = 2.0

VALID_OUTPUT_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_.-]{0,63}$")
VALID_DEVICE_RE = re.compile(r"^[A-Za-z0-9_.-]{1,64}$")
INT_RE = re.compile(r"^[+-]?\d+$")
UINT_RE = re.compile(r"^\d+$")
I2C_NAME_RE = re.compile(r"^i2c-(\d+)$")
DDC_GETVCP_RE = re.compile(r"^\s*VCP\s+(?:0x)?10\s+C\s+(\d+)\s+(\d+)\s*$", re.IGNORECASE)

VIRTUAL_OUTPUT_PREFIXES = (
    "VO-",
    "WL-",
    "HEADLESS",
    "VIRTUAL",
    "X11-",
    "WAYLAND-",
    "WRITEBACK",
    "DUMMY",
    "NOOP",
    "FALLBACK",
    "UNKNOWN",
)
VIRTUAL_OUTPUT_EXACT = {"VO", "WL", "HEADLESS", "VIRTUAL", "X11", "WAYLAND", "WRITEBACK", "DUMMY", "NOOP"}
INTERNAL_CONNECTOR_RE = re.compile(r"^(?:eDP|LVDS|DSI|DPI)(?:-|$)", re.IGNORECASE)

Runner = Callable[..., subprocess.CompletedProcess[str]]


@dataclasses.dataclass(frozen=True)
class LightResult:
    ok: bool
    backend: str
    value: int
    reason: str

    def to_dict(self) -> dict[str, object]:
        return {
            "ok": self.ok,
            "backend": self.backend,
            "value": self.value,
            "reason": self.reason,
        }

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=False, separators=(",", ":"))


@dataclasses.dataclass(frozen=True)
class _ParsedCommand:
    action: str
    output: str
    value: int = 0


def _fail(reason: str, backend: str = "") -> LightResult:
    return LightResult(ok=False, backend=backend, value=-1, reason=reason)


def _ok(backend: str, value: int) -> LightResult:
    clamped = max(0, min(MAX_PERCENT, int(value)))
    return LightResult(ok=True, backend=backend, value=clamped, reason="")


def _default_runner(
    cmd: list[str],
    *,
    timeout: float,
    env: Mapping[str, str],
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        cmd,
        shell=False,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=timeout,
        env=dict(env),
        check=False,
    )


def _is_valid_output_name(output: str) -> bool:
    if not output or ".." in output:
        return False
    if output.endswith("-") or output.endswith("."):
        return False
    return bool(VALID_OUTPUT_RE.fullmatch(output))


def _is_virtual_output(output: str) -> bool:
    upper = output.upper()
    if upper in VIRTUAL_OUTPUT_EXACT:
        return True
    return any(upper.startswith(prefix) for prefix in VIRTUAL_OUTPUT_PREFIXES)


def _is_internal_output(output: str) -> bool:
    return bool(INTERNAL_CONNECTOR_RE.match(output))


def _parse_int(token: str, *, signed: bool = True) -> int | None:
    pattern = INT_RE if signed else UINT_RE
    if not pattern.fullmatch(token):
        return None
    try:
        return int(token, 10)
    except ValueError:
        return None


def _parse_argv(argv: Sequence[str]) -> _ParsedCommand | None:
    if not argv:
        return None
    action = argv[0]
    if action == "read":
        if len(argv) != 2:
            return None
        output = argv[1]
        if not _is_valid_output_name(output):
            return None
        return _ParsedCommand(action="read", output=output)

    if action == "set":
        if len(argv) != 3:
            return None
        output = argv[1]
        if not _is_valid_output_name(output):
            return None
        percent = _parse_int(argv[2], signed=False)
        if percent is None or percent < MIN_PERCENT or percent > MAX_PERCENT:
            return None
        return _ParsedCommand(action="set", output=output, value=percent)

    if action == "step":
        if len(argv) != 3:
            return None
        output = argv[1]
        if not _is_valid_output_name(output):
            return None
        delta = _parse_int(argv[2])
        if delta is None or delta < MIN_STEP or delta > MAX_STEP:
            return None
        return _ParsedCommand(action="step", output=output, value=delta)

    return None


def _jay_hardware_allowed(env: Mapping[str, str]) -> bool:
    if env.get("JAY_SHELL_SESSION") != "1":
        return False
    if env.get("ANANTA_DAILY") == "1":
        return False
    if env.get("ANANTA_HARDWARE") != "1":
        return False
    if "MAFU_NESTED" in env:
        return False
    return True


def _daily_env_allowed(env: Mapping[str, str]) -> bool:
    if "JAY_SHELL_SESSION" in env:
        return False
    if env.get("ANANTA_DAILY") != "1":
        return False
    if env.get("ANANTA_HARDWARE") != "1":
        return False
    if env.get("ANANTA_SESSION_BACKEND") != "hyprland":
        return False
    if env.get("ANANTA_SESSION_ROLE") != "attached":
        return False
    if env.get("ANANTA_DESKTOP") != "1":
        return False
    if "MAFU_NESTED" in env or "WAYLAND_SOCKET" in env:
        return False
    return True


def _hardware_allowed(env: Mapping[str, str]) -> bool:
    return _jay_hardware_allowed(env) or _daily_env_allowed(env)


_OPERATIONAL_ERRORS = (
    OSError,
    ValueError,
    RuntimeError,
    KeyError,
    TypeError,
    IndexError,
    AttributeError,
    OverflowError,
    RecursionError,
)


def _verify_daily_monitor(env: Mapping[str, str], output: str) -> str:
    """Verify the opted-in session and require one active real monitor."""
    try:
        peer = hypr_settings.Connection(env)
    except TimeoutError:
        return "timeout"
    except _OPERATIONAL_ERRORS:
        return "preview"
    try:
        monitors = peer.query("monitors")
    except TimeoutError:
        return "timeout"
    except _OPERATIONAL_ERRORS:
        return "unavailable"
    if not isinstance(monitors, list):
        return "unavailable"
    matches: list[dict[str, object]] = []
    for row in monitors:
        if not isinstance(row, dict):
            return "unavailable"
        if row.get("name") == output:
            matches.append(row)
    if len(matches) != 1:
        return "unavailable"
    if matches[0].get("disabled"):
        return "unavailable"
    return ""


def _ddc_subprocess_env() -> dict[str, str]:
    return {
        "PATH": DEFAULT_PATH,
        "LC_ALL": "C",
        "LANG": "C",
        "HOME": "/nonexistent",
        "XDG_CACHE_HOME": "/nonexistent",
        "XDG_CONFIG_HOME": "/nonexistent",
        "XDG_DATA_HOME": "/nonexistent",
        "XDG_STATE_HOME": "/nonexistent",
    }


def _brightnessctl_subprocess_env(parent_env: Mapping[str, str]) -> dict[str, str]:
    child = _ddc_subprocess_env()
    sys_bus = parent_env.get("DBUS_SYSTEM_BUS_ADDRESS")
    if sys_bus:
        child["DBUS_SYSTEM_BUS_ADDRESS"] = sys_bus
    return child


def _resolve_brightnessctl(explicit: str | None) -> str | None:
    if explicit is not None:
        return explicit if explicit else None
    return binaries.resolve("brightnessctl")


@contextlib.contextmanager
def _target_lock(env: Mapping[str, str], key: str) -> Iterator[str | None]:
    """Acquire a non-blocking per-target flock inside XDG_RUNTIME_DIR if present.

    Yields None when lock is acquired (or skipped because XDG_RUNTIME_DIR is absent),
    or yields an error reason ('busy' / 'permission') if acquiring the lock failed.
    """
    runtime = env.get("XDG_RUNTIME_DIR", "").strip()
    if not runtime:
        yield None
        return
    runtime_path = Path(runtime)
    try:
        if not runtime_path.is_dir():
            yield None
            return
    except OSError:
        yield None
        return

    safe_key = re.sub(r"[^A-Za-z0-9_.-]+", "_", key)
    lock_path = runtime_path / f"ananta-display-light-{safe_key}.lock"
    flags = os.O_CREAT | os.O_RDWR | getattr(os, "O_NOFOLLOW", 0)
    fd: int | None = None
    try:
        fd = os.open(lock_path, flags, 0o600)
    except PermissionError:
        yield "permission"
        return
    except OSError as exc:
        if exc.errno in (errno.EACCES, errno.EPERM):
            yield "permission"
            return
        if exc.errno == errno.ELOOP:
            yield "permission"
            return
        yield None
        return

    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            yield "busy"
            return
        except OSError as exc:
            if exc.errno in (errno.EAGAIN, errno.EWOULDBLOCK):
                yield "busy"
                return
            yield None
            return
        yield None
    finally:
        try:
            fcntl.flock(fd, fcntl.LOCK_UN)
        except OSError:
            pass
        try:
            os.close(fd)
        except OSError:
            pass


def _read_sysfs_text(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace").strip()


def _read_sysfs_int(path: Path) -> int:
    text = _read_sysfs_text(path)
    if not INT_RE.fullmatch(text):
        raise ValueError(f"invalid integer in {path}")
    return int(text, 10)


def _find_drm_connector(sys_root: Path, output: str) -> Path | None:
    """Find the unique active DRM connector directory cardN-<output>."""
    drm_dir = sys_root / "class" / "drm"
    try:
        entries = sorted(drm_dir.iterdir(), key=lambda p: p.name)
    except OSError:
        return None

    pattern = re.compile(rf"^card\d+-{re.escape(output)}$")
    matches = [entry for entry in entries if pattern.fullmatch(entry.name)]
    if not matches:
        return None

    active: list[Path] = []
    for entry in matches:
        status_file = entry / "status"
        if status_file.exists():
            try:
                status = _read_sysfs_text(status_file).lower()
            except OSError:
                status = ""
            if status == "disconnected":
                continue
        active.append(entry)

    if len(active) != 1:
        return None
    return active[0]


def _list_internal_connectors(sys_root: Path) -> list[Path]:
    drm_dir = sys_root / "class" / "drm"
    try:
        entries = sorted(drm_dir.iterdir(), key=lambda p: p.name)
    except OSError:
        return []

    result: list[Path] = []
    for entry in entries:
        m = re.match(r"^card\d+-(.+)$", entry.name)
        if not m:
            continue
        conn_name = m.group(1)
        if not _is_internal_output(conn_name):
            continue
        status_file = entry / "status"
        if status_file.exists():
            try:
                if _read_sysfs_text(status_file).lower() == "disconnected":
                    continue
            except OSError:
                pass
        result.append(entry)
    return result


def _is_valid_backlight_dir(path: Path) -> bool:
    if not VALID_DEVICE_RE.fullmatch(path.name):
        return False
    return (path / "brightness").exists() and (path / "max_brightness").exists()


def _resolve_backlight_device(sys_root: Path, conn_dir: Path) -> Path | None:
    """Resolve an unambiguous sysfs backlight directory for an internal connector."""
    bl_root = sys_root / "class" / "backlight"
    try:
        bl_entries = [
            entry for entry in sorted(bl_root.iterdir(), key=lambda p: p.name)
            if _is_valid_backlight_dir(entry)
        ]
    except OSError:
        bl_entries = []

    conn_resolved = conn_dir.resolve()
    direct_matches: dict[str, Path] = {}

    # 1a. Backlight devices whose `device` symlink resolves directly to the connector.
    for bl in bl_entries:
        dev_link = bl / "device"
        if dev_link.exists():
            try:
                if dev_link.resolve() == conn_resolved:
                    direct_matches[bl.name] = bl
            except OSError:
                pass

    # 1b. Direct subdirectories/symlinks inside the connector directory itself.
    try:
        conn_children = sorted(conn_dir.iterdir(), key=lambda p: p.name)
    except OSError:
        conn_children = []

    bl_by_resolved = {bl.resolve(): bl for bl in bl_entries}
    bl_by_name = {bl.name: bl for bl in bl_entries}

    for child in conn_children:
        if child.name in ("device", "subsystem", "power", "ddc"):
            continue
        if not child.is_dir():
            continue
        try:
            child_resolved = child.resolve()
        except OSError:
            continue
        if child_resolved in bl_by_resolved:
            matched = bl_by_resolved[child_resolved]
            direct_matches[matched.name] = matched
        elif child.name in bl_by_name:
            matched = bl_by_name[child.name]
            direct_matches[matched.name] = matched
        elif child.name == "backlight" and _is_valid_backlight_dir(child_resolved):
            direct_matches[child_resolved.name] = child_resolved
        elif _is_valid_backlight_dir(child) and not bl_entries:
            direct_matches[child.name] = child

    if len(direct_matches) == 1:
        return next(iter(direct_matches.values()))
    if len(direct_matches) > 1:
        raw_only = [
            bl for bl in direct_matches.values()
            if (bl / "type").exists() and _safe_read_type(bl / "type") == "raw"
        ]
        if len(raw_only) == 1:
            return raw_only[0]
        return None

    # 2. Fallback only when there is a single internal connector and a single
    # compatible backlight device (never guess among multiple backlights/panels).
    if len(bl_entries) != 1:
        return None
    internal_conns = _list_internal_connectors(sys_root)
    if len(internal_conns) != 1 or internal_conns[0].resolve() != conn_resolved:
        return None

    bl = bl_entries[0]
    bl_dev = bl / "device"
    conn_dev = conn_dir / "device"
    if bl_dev.exists():
        try:
            bl_dev_resolved = bl_dev.resolve()
        except OSError:
            return None
        # If backlight points to a specific DRM connector, it must be this one.
        if re.match(r"^card\d+-", bl_dev_resolved.name) and bl_dev_resolved != conn_resolved:
            return None
        # If both point to GPU devices, they must match.
        if conn_dev.exists():
            try:
                conn_dev_resolved = conn_dev.resolve()
            except OSError:
                return None
            if bl_dev_resolved != conn_resolved and bl_dev_resolved != conn_dev_resolved:
                return None

    return bl


def _safe_read_type(path: Path) -> str:
    try:
        return _read_sysfs_text(path).lower()
    except OSError:
        return ""


def _resolve_ddc_bus(conn_dir: Path) -> int | None:
    """Resolve exact I2C bus number from /sys/class/drm/cardN-<conn>/ddc."""
    ddc_path = conn_dir / "ddc"
    if not ddc_path.exists():
        return None
    try:
        resolved = ddc_path.resolve()
    except OSError:
        return None
    if not resolved.exists():
        return None

    match = I2C_NAME_RE.fullmatch(resolved.name)
    if match:
        return int(match.group(1), 10)

    i2c_dev_dir = resolved / "i2c-dev"
    if i2c_dev_dir.is_dir():
        try:
            entries = [
                m for p in i2c_dev_dir.iterdir()
                if (m := I2C_NAME_RE.fullmatch(p.name)) is not None
            ]
        except OSError:
            return None
        if len(entries) == 1:
            return int(entries[0].group(1), 10)

    return None


def _to_percent(raw: int, max_val: int) -> int:
    pct = round((raw * 100) / max_val)
    return max(0, min(MAX_PERCENT, pct))


def _to_native(percent: int, max_val: int) -> int:
    native = round((percent * max_val) / 100)
    return max(1, min(max_val, native))


def _classify_process_error(text: str, *, ddc: bool) -> str:
    lower = text.lower()
    if any(
        needle in lower
        for needle in (
            "permission denied",
            "access denied",
            "eacces",
            "eperm",
            "cannot open /dev/i2c",
            "open failed",
            "insufficient permissions",
            "org.freedesktop.dbus.error.accessdenied",
        )
    ):
        return "permission"
    if any(
        needle in lower
        for needle in (
            "ebusy",
            "resource busy",
            "device or resource busy",
            "already locked",
            "display is locked",
            "cross-instance lock",
            "ddcrc_locked",
            "flock",
        )
    ):
        return "busy"
    if any(needle in lower for needle in ("timed out", "timeout", "etimedout")):
        return "timeout"
    if ddc and any(
        needle in lower
        for needle in (
            "unsupported feature",
            "not supported",
            "invalid feature",
            "ddcrc_report_unsupported",
            "vcp 10 err",
            "vcp 0x10 err",
        )
    ):
        return "unsupported"
    return "unavailable"


def _parse_ddc_getvcp(stdout: str) -> tuple[int, int] | None:
    for line in stdout.splitlines():
        m = DDC_GETVCP_RE.match(line)
        if m:
            cur_val = int(m.group(1), 10)
            max_val = int(m.group(2), 10)
            if max_val <= 0 or cur_val < 0:
                return None
            return cur_val, max_val
    return None


def _ddc_read(
    bus: int,
    *,
    ddcutil_bin: str,
    runner: Runner,
) -> tuple[tuple[int, int] | None, str]:
    cmd = [
        ddcutil_bin,
        "--noconfig",
        "--disable-capabilities-cache",
        "--disable-dynamic-sleep",
        "--bus",
        str(bus),
        "getvcp",
        "10",
        "--terse",
    ]
    try:
        proc = runner(cmd, timeout=DDC_TIMEOUT_SECONDS, env=_ddc_subprocess_env())
    except subprocess.TimeoutExpired:
        return None, "timeout"
    except PermissionError:
        return None, "permission"
    except FileNotFoundError:
        return None, "unavailable"
    except OSError as exc:
        if exc.errno in (errno.EACCES, errno.EPERM):
            return None, "permission"
        return None, "unavailable"

    combined = f"{proc.stderr}\n{proc.stdout}"
    if proc.returncode != 0:
        return None, _classify_process_error(combined, ddc=True)

    parsed = _parse_ddc_getvcp(proc.stdout)
    if parsed is None:
        if "err" in combined.lower() or "unsupported" in combined.lower():
            return None, _classify_process_error(combined, ddc=True)
        return None, "unavailable"
    return parsed, ""


def _ddc_write(
    bus: int,
    native_value: int,
    *,
    ddcutil_bin: str,
    runner: Runner,
) -> str:
    cmd = [
        ddcutil_bin,
        "--noconfig",
        "--disable-capabilities-cache",
        "--disable-dynamic-sleep",
        "--bus",
        str(bus),
        "setvcp",
        "10",
        str(native_value),
    ]
    try:
        proc = runner(cmd, timeout=DDC_TIMEOUT_SECONDS, env=_ddc_subprocess_env())
    except subprocess.TimeoutExpired:
        return "timeout"
    except PermissionError:
        return "permission"
    except FileNotFoundError:
        return "unavailable"
    except OSError as exc:
        if exc.errno in (errno.EACCES, errno.EPERM):
            return "permission"
        return "unavailable"

    if proc.returncode != 0:
        return _classify_process_error(f"{proc.stderr}\n{proc.stdout}", ddc=True)
    return ""


def _confirm_light(
    backend: str,
    previous: tuple[int, int],
    target: int,
    read: Callable[[], tuple[tuple[int, int] | None, str]],
    write_err: str = "",
) -> LightResult:
    """Read back an explicit change under the same lock. Never repeat the write."""
    # An ambiguous setvcp exit can occur after an accepted write. A fresh
    # matching value, with the same native scale, is the only proof of success.
    if write_err:
        if write_err != "unavailable" or target == previous[0]:
            return _fail(write_err, backend)
        current, _ = read()
        if current != (target, previous[1]):
            return _fail(write_err, backend)
        return _ok(backend, _to_percent(*current))

    current, error = read()
    stale = current == previous and target != previous[0]
    if stale or (current is None and error in ("busy", "unavailable")):
        # Some monitors report the old value or no data while settling.
        # Keep this bounded even if the underlying command timed out.
        time.sleep(0.14)
        current, _ = read()
    # Accept native rounding (some displays only expose coarse levels), but
    # an unchanged value or a different scale cannot confirm this adjustment.
    if (current is None or current[1] != previous[1]
            or (current == previous and target != previous[0])):
        return _fail("unconfirmed", backend)
    return _ok(backend, _to_percent(*current))


def _handle_ddc(
    cmd: _ParsedCommand,
    bus: int,
    *,
    env: Mapping[str, str],
    ddcutil_bin: str,
    runner: Runner,
) -> LightResult:
    with _target_lock(env, f"ddc-bus-{bus}") as lock_err:
        if lock_err is not None:
            return _fail(lock_err, backend="ddc")

        current, err = _ddc_read(bus, ddcutil_bin=ddcutil_bin, runner=runner)
        if current is None:
            return _fail(err, backend="ddc")
        cur_raw, max_raw = current

        if cmd.action == "read":
            return _ok("ddc", _to_percent(cur_raw, max_raw))

        if cmd.action == "set":
            target_pct = cmd.value
        else:
            cur_pct = _to_percent(cur_raw, max_raw)
            target_pct = max(MIN_PERCENT, min(MAX_PERCENT, cur_pct + cmd.value))

        target_native = _to_native(target_pct, max_raw)
        write_err = _ddc_write(bus, target_native, ddcutil_bin=ddcutil_bin, runner=runner)
        return _confirm_light(
            "ddc", current, target_native,
            lambda: _ddc_read(bus, ddcutil_bin=ddcutil_bin, runner=runner),
            write_err,
        )


def _parse_brightnessctl_info(stdout: str, device: str) -> tuple[int, int] | None:
    for line in stdout.splitlines():
        parts = [p.strip() for p in line.split(",")]
        if len(parts) < 5:
            continue
        if parts[0] != device:
            continue
        try:
            cur_val = int(parts[2], 10)
            max_val = int(parts[4], 10)
        except ValueError:
            continue
        if max_val <= 0 or cur_val < 0:
            return None
        return cur_val, max_val
    return None


def _brightnessctl_read(
    device: str,
    *,
    brightnessctl_bin: str,
    env: Mapping[str, str],
    runner: Runner,
) -> tuple[tuple[int, int] | None, str]:
    cmd = [brightnessctl_bin, "-m", "-d", device, "info"]
    try:
        proc = runner(cmd, timeout=BACKLIGHT_TIMEOUT_SECONDS, env=_brightnessctl_subprocess_env(env))
    except subprocess.TimeoutExpired:
        return None, "timeout"
    except PermissionError:
        return None, "permission"
    except FileNotFoundError:
        return None, "unavailable"
    except OSError as exc:
        if exc.errno in (errno.EACCES, errno.EPERM):
            return None, "permission"
        return None, "unavailable"

    if proc.returncode != 0:
        return None, _classify_process_error(f"{proc.stderr}\n{proc.stdout}", ddc=False)

    parsed = _parse_brightnessctl_info(proc.stdout, device)
    if parsed is None:
        return None, "unavailable"
    return parsed, ""


def _brightnessctl_write(
    device: str,
    native_value: int,
    *,
    brightnessctl_bin: str,
    env: Mapping[str, str],
    runner: Runner,
) -> str:
    cmd = [brightnessctl_bin, "-m", "-d", device, "set", str(native_value)]
    try:
        proc = runner(cmd, timeout=BACKLIGHT_TIMEOUT_SECONDS, env=_brightnessctl_subprocess_env(env))
    except subprocess.TimeoutExpired:
        return "timeout"
    except PermissionError:
        return "permission"
    except FileNotFoundError:
        return "permission"
    except OSError as exc:
        if exc.errno in (errno.EACCES, errno.EPERM):
            return "permission"
        return "unavailable"

    if proc.returncode != 0:
        return _classify_process_error(f"{proc.stderr}\n{proc.stdout}", ddc=False)
    return ""


def _sysfs_backlight_read(bl_dir: Path) -> tuple[tuple[int, int] | None, str]:
    try:
        max_val = _read_sysfs_int(bl_dir / "max_brightness")
        cur_val = _read_sysfs_int(bl_dir / "brightness")
    except PermissionError:
        return None, "permission"
    except OSError as exc:
        if exc.errno in (errno.EACCES, errno.EPERM):
            return None, "permission"
        if exc.errno == errno.EBUSY:
            return None, "busy"
        return None, "unavailable"
    except ValueError:
        return None, "unavailable"

    if max_val <= 0 or cur_val < 0:
        return None, "unavailable"
    return (cur_val, max_val), ""


def _sysfs_backlight_write(bl_dir: Path, native_value: int) -> str:
    brightness_path = bl_dir / "brightness"
    flags = os.O_WRONLY | os.O_TRUNC | getattr(os, "O_NOFOLLOW", 0)
    fd: int | None = None
    try:
        fd = os.open(brightness_path, flags)
        payload = f"{native_value}\n".encode("ascii")
        os.write(fd, payload)
    except PermissionError:
        return "permission"
    except OSError as exc:
        if exc.errno in (errno.EACCES, errno.EPERM):
            return "permission"
        if exc.errno == errno.EBUSY:
            return "busy"
        if exc.errno == errno.ETIMEDOUT:
            return "timeout"
        return "unavailable"
    finally:
        if fd is not None:
            try:
                os.close(fd)
            except OSError:
                pass
    return ""


def _read_backlight(
    bl_dir: Path,
    *,
    brightnessctl_bin: str | None,
    env: Mapping[str, str],
    runner: Runner,
) -> tuple[tuple[int, int] | None, str]:
    vals, err = _sysfs_backlight_read(bl_dir)
    if vals is not None:
        return vals, ""
    if err == "permission" and brightnessctl_bin:
        return _brightnessctl_read(
            bl_dir.name,
            brightnessctl_bin=brightnessctl_bin,
            env=env,
            runner=runner,
        )
    return None, err


def _handle_backlight(
    cmd: _ParsedCommand,
    bl_dir: Path,
    *,
    env: Mapping[str, str],
    brightnessctl_bin: str | None,
    runner: Runner,
) -> LightResult:
    device = bl_dir.name
    with _target_lock(env, f"backlight-{device}") as lock_err:
        if lock_err is not None:
            return _fail(lock_err, backend="backlight")

        current, err = _read_backlight(
            bl_dir,
            brightnessctl_bin=brightnessctl_bin,
            env=env,
            runner=runner,
        )
        if current is None:
            return _fail(err, backend="backlight")
        cur_raw, max_raw = current

        if cmd.action == "read":
            return _ok("backlight", _to_percent(cur_raw, max_raw))

        if cmd.action == "set":
            target_pct = cmd.value
        else:
            cur_pct = _to_percent(cur_raw, max_raw)
            target_pct = max(MIN_PERCENT, min(MAX_PERCENT, cur_pct + cmd.value))

        target_native = _to_native(target_pct, max_raw)
        write_err = _sysfs_backlight_write(bl_dir, target_native)
        if write_err == "permission" and brightnessctl_bin:
            write_err = _brightnessctl_write(
                device,
                target_native,
                brightnessctl_bin=brightnessctl_bin,
                env=env,
                runner=runner,
            )
        if write_err:
            return _fail(write_err, backend="backlight")

        return _confirm_light(
            "backlight", current, target_native,
            lambda: _read_backlight(bl_dir, brightnessctl_bin=brightnessctl_bin, env=env, runner=runner),
        )


def execute(
    argv: Sequence[str],
    *,
    env: Mapping[str, str] | None = None,
    sys_root: Path = SYS_ROOT,
    ddcutil_bin: str = DDCUTIL_BIN,
    brightnessctl_bin: str | None = None,
    runner: Runner | None = None,
) -> LightResult:
    """Execute one display brightness command and return a structured result."""
    active_env = os.environ if env is None else env
    parsed = _parse_argv(argv)
    if parsed is None:
        return _fail("invalid")

    jay_allowed = _jay_hardware_allowed(active_env)
    daily_allowed = _daily_env_allowed(active_env)
    if not jay_allowed and not daily_allowed:
        return _fail("preview")

    if _is_virtual_output(parsed.output):
        return _fail("unsupported")

    if daily_allowed:
        verify_err = _verify_daily_monitor(active_env, parsed.output)
        if verify_err:
            return _fail(verify_err)

    conn_dir = _find_drm_connector(sys_root, parsed.output)
    if conn_dir is None:
        return _fail("unavailable")

    active_runner = _default_runner if runner is None else runner

    if _is_internal_output(parsed.output):
        bl_dir = _resolve_backlight_device(sys_root, conn_dir)
        if bl_dir is None:
            return _fail("unavailable")
        bctl = _resolve_brightnessctl(brightnessctl_bin)
        return _handle_backlight(
            parsed,
            bl_dir,
            env=active_env,
            brightnessctl_bin=bctl,
            runner=active_runner,
        )

    bus = _resolve_ddc_bus(conn_dir)
    if bus is None:
        return _fail("unavailable")
    if ddcutil_bin == "/usr/bin/ddcutil":
        resolved_ddcutil = binaries.resolve("ddcutil")
        if not resolved_ddcutil:
            return _fail("unavailable")
    else:
        resolved_ddcutil = ddcutil_bin
    return _handle_ddc(
        parsed,
        bus,
        env=active_env,
        ddcutil_bin=resolved_ddcutil,
        runner=active_runner,
    )


def main(argv: Sequence[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    result = execute(args)
    print(result.to_json(), flush=True)
    return 0 if result.ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
