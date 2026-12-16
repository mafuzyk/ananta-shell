#!/usr/bin/env python3
"""System date, time, timezone and NTP backend for Ananta QuickShell.

CLI contract:
    python3 -B session_clock.py read
    python3 -B session_clock.py zones
    python3 -B session_clock.py zone ID
    python3 -B session_clock.py ntp on|off
    python3 -B session_clock.py time YYYY-MM-DDTHH:MM

Always prints exactly one JSON line to stdout:
    {"ok": bool, "reason": str, "zone": str, "ntp": bool, "canNtp": bool, "synchronized": bool}
For the ``zones`` subcommand only, also includes:
    "zones": list[str]

D-Bus / timedatectl access (both read and mutations) is gated on the real
dedicated Jay session:
    JAY_SHELL_SESSION == "1"
    ANANTA_SESSION_PID is an ASCII integer > 1
    MAFU_NESTED is absent from environment

Mutations use /usr/bin/timedatectl with normal system Polkit authorization,
never sudo or passwords, without a shell, and with explicit timeouts.
"""

from __future__ import annotations

import dataclasses
from datetime import datetime
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from typing import Callable, Iterable, Mapping, Sequence
import zoneinfo

_HERE = str(Path(__file__).resolve().parent)
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
import binaries

TIMEDATECTL_BIN = "/usr/bin/timedatectl"
ZONEINFO_DIR = Path("/usr/share/zoneinfo")
DEFAULT_PATH = binaries.trusted_path() or "/usr/bin:/bin"

READ_TIMEOUT_SECONDS = 3.0
WRITE_TIMEOUT_SECONDS = 60.0

MIN_YEAR = 1970
MAX_YEAR = 2099
MAX_ZONE_LEN = 128

SHOW_PROPERTIES = ("Timezone", "CanNTP", "NTP", "NTPSynchronized")
EXCLUDED_ZONE_PREFIXES = frozenset({"posix", "right"})
EXCLUDED_ZONE_EXACT = frozenset({"posix", "right", "localtime", "posixrules"})

SESSION_PID_RE = re.compile(r"[1-9][0-9]{0,8}")
ZONE_ID_RE = re.compile(r"[A-Za-z][A-Za-z0-9_+-]{0,63}(?:/[A-Za-z0-9_][A-Za-z0-9_+-]{0,63}){0,3}")
LOCAL_TIME_RE = re.compile(r"([0-9]{4})-([0-9]{2})-([0-9]{2})T([0-9]{2}):([0-9]{2})")

Runner = Callable[..., subprocess.CompletedProcess[str]]
ZonesProvider = Callable[[], Iterable[str]]


@dataclasses.dataclass(frozen=True)
class ClockResult:
    ok: bool
    reason: str = ""
    zone: str = ""
    ntp: bool = False
    can_ntp: bool = False
    synchronized: bool = False
    zones: tuple[str, ...] | None = None

    def to_dict(self) -> dict[str, object]:
        payload: dict[str, object] = {
            "ok": self.ok,
            "reason": self.reason,
            "zone": self.zone,
            "ntp": self.ntp,
            "canNtp": self.can_ntp,
            "synchronized": self.synchronized,
        }
        if self.zones is not None:
            payload["zones"] = list(self.zones)
        return payload

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=False, separators=(",", ":"))


@dataclasses.dataclass(frozen=True)
class _ClockState:
    zone: str
    ntp: bool
    can_ntp: bool
    synchronized: bool


@dataclasses.dataclass(frozen=True)
class _ParsedCommand:
    action: str
    value: str = ""


def _fail(
    reason: str,
    *,
    state: _ClockState | None = None,
    zones: tuple[str, ...] | None = None,
) -> ClockResult:
    if state is None:
        return ClockResult(ok=False, reason=reason, zones=zones)
    return ClockResult(
        ok=False,
        reason=reason,
        zone=state.zone,
        ntp=state.ntp,
        can_ntp=state.can_ntp,
        synchronized=state.synchronized,
        zones=zones,
    )


def _ok(
    *,
    state: _ClockState | None = None,
    zones: tuple[str, ...] | None = None,
) -> ClockResult:
    if state is None:
        return ClockResult(ok=True, reason="", zones=zones)
    return ClockResult(
        ok=True,
        reason="",
        zone=state.zone,
        ntp=state.ntp,
        can_ntp=state.can_ntp,
        synchronized=state.synchronized,
        zones=zones,
    )


def _session_allowed(env: Mapping[str, str]) -> bool:
    if env.get("JAY_SHELL_SESSION") != "1" or "MAFU_NESTED" in env:
        return False
    pid = env.get("ANANTA_SESSION_PID", "")
    return bool(SESSION_PID_RE.fullmatch(pid)) and int(pid) > 1


def _is_valid_zone_syntax(value: str) -> bool:
    if not isinstance(value, str) or not (1 <= len(value) <= MAX_ZONE_LEN):
        return False
    if ".." in value or value in EXCLUDED_ZONE_EXACT:
        return False
    if not ZONE_ID_RE.fullmatch(value):
        return False
    first = value.split("/", 1)[0]
    return first not in EXCLUDED_ZONE_PREFIXES


def _parse_local_time(value: str) -> str | None:
    if not isinstance(value, str):
        return None
    match = LOCAL_TIME_RE.fullmatch(value)
    if match is None:
        return None
    year, month, day, hour, minute = (int(part) for part in match.groups())
    if not (MIN_YEAR <= year <= MAX_YEAR):
        return None
    try:
        dt = datetime(year, month, day, hour, minute)
    except ValueError:
        return None
    return dt.strftime("%Y-%m-%d %H:%M:00")


def _parse_argv(argv: Sequence[str]) -> _ParsedCommand | None:
    if not argv or not all(isinstance(arg, str) for arg in argv):
        return None
    action = argv[0]
    if action in ("read", "zones"):
        if len(argv) != 1:
            return None
        return _ParsedCommand(action=action)
    if len(argv) != 2:
        return None
    arg = argv[1]
    if action == "zone":
        if not _is_valid_zone_syntax(arg):
            return None
        return _ParsedCommand(action="zone", value=arg)
    if action == "ntp":
        if arg not in ("on", "off"):
            return None
        return _ParsedCommand(action="ntp", value=arg)
    if action == "time":
        formatted = _parse_local_time(arg)
        if formatted is None:
            return None
        return _ParsedCommand(action="time", value=formatted)
    return None


def _child_env(env: Mapping[str, str]) -> dict[str, str]:
    clean = {
        "PATH": DEFAULT_PATH,
        "LC_ALL": "C",
        "LANG": "C",
        "SYSTEMD_PAGER": "",
        "SYSTEMD_COLORS": "0",
    }
    bus = env.get("DBUS_SYSTEM_BUS_ADDRESS")
    if bus:
        clean["DBUS_SYSTEM_BUS_ADDRESS"] = bus
    return clean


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


def _load_zones(
    *,
    zoneinfo_dir: Path,
    zones_provider: ZonesProvider | None,
) -> tuple[str, ...] | None:
    try:
        if zones_provider is not None:
            raw = list(zones_provider())
        else:
            if not zoneinfo_dir.is_dir():
                return None
            target = (str(zoneinfo_dir),)
            previous = zoneinfo.TZPATH
            changed = previous != target
            if changed:
                zoneinfo.reset_tzpath(target)
            try:
                raw = list(zoneinfo.available_timezones())
            finally:
                if changed:
                    zoneinfo.reset_tzpath(previous)
    except (OSError, ValueError):
        return None

    if not raw:
        return None

    filtered = {name for name in raw if isinstance(name, str) and _is_valid_zone_syntax(name)}
    if not filtered and "UTC" not in raw:
        return None
    filtered.add("UTC")
    return tuple(sorted(filtered))


def _parse_bool(value: str) -> bool | None:
    lowered = value.strip().lower()
    if lowered in ("yes", "true", "1"):
        return True
    if lowered in ("no", "false", "0"):
        return False
    return None


def _parse_show_output(stdout: str) -> _ClockState | None:
    props: dict[str, str] = {}
    for line in stdout.splitlines():
        if not line:
            continue
        key, sep, value = line.partition("=")
        if not sep or not key:
            return None
        props[key] = value

    if any(name not in props for name in SHOW_PROPERTIES):
        return None

    zone = props["Timezone"]
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in zone):
        return None

    ntp = _parse_bool(props["NTP"])
    can_ntp = _parse_bool(props["CanNTP"])
    synchronized = _parse_bool(props["NTPSynchronized"])
    if ntp is None or can_ntp is None or synchronized is None:
        return None

    return _ClockState(
        zone=zone,
        ntp=ntp,
        can_ntp=can_ntp,
        synchronized=synchronized,
    )


def _classify_error(stderr: str, stdout: str = "") -> str:
    text = f"{stderr}\n{stdout}".lower()

    if any(token in text for token in (
        "access denied",
        "interactive authentication required",
        "authentication is required",
        "authentication failed",
        "authentication cancelled",
        "authentication canceled",
        "authorization failed",
        "not authorized",
        "unauthorized",
        "permission denied",
        "operation not permitted",
        "org.freedesktop.dbus.error.accessdenied",
        "org.freedesktop.policykit",
        "dismissed",
    )):
        return "permission"

    if any(token in text for token in (
        "automatic time synchronization is enabled",
        "ntp is enabled",
        "ntp synchronization is active",
    )):
        return "ntp_active"

    if any(token in text for token in (
        "ntp not supported",
        "ntp is not supported",
    )):
        return "ntp_unsupported"

    if any(token in text for token in (
        "connection timed out",
        "did not receive a reply",
        "org.freedesktop.dbus.error.noreply",
        "timed out",
    )):
        return "timeout"

    if any(token in text for token in (
        "failed to connect to bus",
        "system has not been booted with systemd",
        "not booted with systemd",
        "org.freedesktop.dbus.error.serviceunknown",
        "org.freedesktop.dbus.error.namehasnoowner",
        "org.freedesktop.dbus.error.spawn",
        "org.freedesktop.dbus.error.disconnected",
        "connection refused",
        "no such file or directory",
        "service unavailable",
        "could not activate",
        "failed to activate",
        "unit dbus-org.freedesktop.timedate1.service not found",
        "systemd-timedated",
        "org.freedesktop.timedate1",
    )):
        return "unavailable"

    if any(token in text for token in (
        "invalid time zone",
        "invalid timezone",
        "failed to parse time",
        "invalid time",
    )):
        return "invalid"

    return "failed"


def _run_timedatectl(
    args: list[str],
    *,
    timedatectl_bin: str,
    timeout: float,
    env: Mapping[str, str],
    runner: Runner,
) -> tuple[subprocess.CompletedProcess[str] | None, str]:
    if not timedatectl_bin or not os.path.isabs(timedatectl_bin):
        return None, "unavailable"
    cmd = [timedatectl_bin, *args]
    try:
        proc = runner(cmd, timeout=timeout, env=_child_env(env))
    except subprocess.TimeoutExpired:
        return None, "timeout"
    except FileNotFoundError:
        return None, "unavailable"
    except PermissionError:
        return None, "permission"
    except (OSError, ValueError):
        return None, "unavailable"
    except subprocess.SubprocessError:
        return None, "failed"

    if proc.returncode != 0:
        return None, _classify_error(proc.stderr or "", proc.stdout or "")
    return proc, ""


def _read_state(
    *,
    timedatectl_bin: str,
    timeout: float,
    env: Mapping[str, str],
    runner: Runner,
) -> tuple[_ClockState | None, str]:
    args = ["show", *(f"--property={prop}" for prop in SHOW_PROPERTIES)]
    proc, err = _run_timedatectl(
        args,
        timedatectl_bin=timedatectl_bin,
        timeout=timeout,
        env=env,
        runner=runner,
    )
    if proc is None:
        return None, err
    state = _parse_show_output(proc.stdout or "")
    if state is None:
        return None, "failed"
    return state, ""


def execute(
    argv: Sequence[str],
    *,
    env: Mapping[str, str] | None = None,
    timedatectl_bin: str = TIMEDATECTL_BIN,
    zoneinfo_dir: Path = ZONEINFO_DIR,
    zones_provider: ZonesProvider | None = None,
    runner: Runner | None = None,
    read_timeout: float = READ_TIMEOUT_SECONDS,
    write_timeout: float = WRITE_TIMEOUT_SECONDS,
) -> ClockResult:
    """Execute one clock command and return a structured result."""
    active_env = os.environ if env is None else env
    if timedatectl_bin == "/usr/bin/timedatectl":
        timedatectl_bin = binaries.resolve("timedatectl") or ""
    parsed = _parse_argv(argv)
    if parsed is None:
        return _fail("invalid")

    if parsed.action == "zones":
        zones = _load_zones(zoneinfo_dir=zoneinfo_dir, zones_provider=zones_provider)
        if zones is None:
            return _fail("unavailable", zones=())
        return _ok(zones=zones)

    if not _session_allowed(active_env):
        return _fail("preview")

    active_runner = _default_runner if runner is None else runner

    if parsed.action == "read":
        state, err = _read_state(
            timedatectl_bin=timedatectl_bin,
            timeout=read_timeout,
            env=active_env,
            runner=active_runner,
        )
        if state is None:
            return _fail(err)
        return _ok(state=state)

    if parsed.action == "zone":
        zones = _load_zones(zoneinfo_dir=zoneinfo_dir, zones_provider=zones_provider)
        if zones is None:
            return _fail("unavailable")
        if parsed.value not in zones:
            return _fail("invalid")
        proc, err = _run_timedatectl(
            ["set-timezone", parsed.value],
            timedatectl_bin=timedatectl_bin,
            timeout=write_timeout,
            env=active_env,
            runner=active_runner,
        )
        if proc is None:
            return _fail(err)
        state, err = _read_state(
            timedatectl_bin=timedatectl_bin,
            timeout=read_timeout,
            env=active_env,
            runner=active_runner,
        )
        if state is None:
            return _fail(err)
        return _ok(state=state)

    if parsed.action == "ntp":
        enable_ntp = parsed.value == "on"
        current: _ClockState | None = None
        if enable_ntp:
            current, err = _read_state(
                timedatectl_bin=timedatectl_bin,
                timeout=read_timeout,
                env=active_env,
                runner=active_runner,
            )
            if current is None:
                return _fail(err)
            if not current.can_ntp:
                return _fail("ntp_unsupported", state=current)

        proc, err = _run_timedatectl(
            ["set-ntp", "true" if enable_ntp else "false"],
            timedatectl_bin=timedatectl_bin,
            timeout=write_timeout,
            env=active_env,
            runner=active_runner,
        )
        if proc is None:
            return _fail(err, state=current)
        state, err = _read_state(
            timedatectl_bin=timedatectl_bin,
            timeout=read_timeout,
            env=active_env,
            runner=active_runner,
        )
        if state is None:
            return _fail(err)
        return _ok(state=state)

    if parsed.action == "time":
        current, err = _read_state(
            timedatectl_bin=timedatectl_bin,
            timeout=read_timeout,
            env=active_env,
            runner=active_runner,
        )
        if current is None:
            return _fail(err)
        if current.ntp:
            return _fail("ntp_active", state=current)

        proc, err = _run_timedatectl(
            ["set-time", parsed.value],
            timedatectl_bin=timedatectl_bin,
            timeout=write_timeout,
            env=active_env,
            runner=active_runner,
        )
        if proc is None:
            return _fail(err, state=current)
        state, err = _read_state(
            timedatectl_bin=timedatectl_bin,
            timeout=read_timeout,
            env=active_env,
            runner=active_runner,
        )
        if state is None:
            return _fail(err)
        return _ok(state=state)

    return _fail("invalid")


def main(argv: Sequence[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    try:
        result = execute(args)
    except Exception:
        result = _fail("failed")
    print(result.to_json(), flush=True)
    return 0 if result.ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
