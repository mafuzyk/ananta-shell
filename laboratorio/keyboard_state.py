#!/usr/bin/env python3
"""Keyboard layout/LED panel state for an explicitly opted-in Ananta desktop.

CLI contract:
    python3 -B keyboard_state.py read
    python3 -B keyboard_state.py next

Always prints exactly one JSON line:
    {"ok":bool,"reason":str,"backend":"jay"|"hyprland"|"",
     "layout":str,"variant":str,"name":str,
     "caps":bool|null,"num":bool|null,"scroll":bool|null,"canSwitch":bool}

Security contract:
- No key capture, /dev/input, evdev, ioctl, subprocess, shell, D-Bus or network.
- Before any session probe or filesystem/IPC read, refuse when MAFU_NESTED or
  WAYLAND_SOCKET is present, when the declared role is editor/lab, or when the
  caller did not opt in as a managed Jay desktop or as a Hyprland attached
  desktop with ANANTA_DESKTOP=1.
- Jay: session_identity.identify() validates the exact existing peer. Read
  only /sys/class/leds/input*::{capslock,numlock,scrolllock}/brightness. More
  than one matching LED (or an unreadable/invalid value) is unknown (null).
  Layout, variant and name stay empty because Jay exposes none here; the QML
  panel supplies the configured layout. `next` is unsupported.
- Hyprland: adapters/hyprland/settings.py.Connection() validates and pins the
  exact display and both compositor sockets. `read` uses only j/devices; the
  single keyboard with main=true supplies active_layout_index/active_keymap and
  layout/variant (mapped through the active index). Device names, addresses and
  other fields never enter the result. `next` is sent only when more than one
  layout is configured, using the hardcoded request `/switchxkblayout main next`,
  and succeeds only after a bounded readback observes a change on the same main
  keyboard. A mutation is never resent.

Reason codes: "", usage, blocked, unverified, unsupported, single-layout,
ambiguous, unavailable, protocol, layout-index, ipc, timeout, rejected,
unconfirmed, error.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import signal
import stat
import string
import sys
import time
import unicodedata
from typing import Mapping, Sequence

HERE = Path(__file__).resolve().parent
HYPRLAND_DIR = HERE / "adapters" / "hyprland"
for _path in (str(HERE), str(HYPRLAND_DIR)):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import session_identity  # noqa: E402
import settings as hypr_settings  # noqa: E402

RESULT_KEYS = ("ok", "reason", "backend", "layout", "variant", "name",
               "caps", "num", "scroll", "canSwitch")
LEDS_ROOT = Path("/sys/class/leds")
SWITCH_REQUEST = "/switchxkblayout main next"
CLI_TIMEOUT_SECONDS = 5.0
READBACK_DELAYS = (0.0, 0.03, 0.08)
MAX_LAYOUTS = 32
MAX_CODE_LEN = 64
MAX_NAME_LEN = 80
MAX_LED_BYTES = 32
MAX_CONFIG_TEXT = 4096
LED_DIR_RE = re.compile(r"input[^\x00-\x1f\x7f/]*::(capslock|numlock|scrolllock)")
CODE_CHARS = frozenset(string.ascii_letters + string.digits + "_+-.")
NAME_PUNCT = frozenset("()[]+-_.,/&':")
OPERATIONAL_ERRORS = (OSError, ValueError, RuntimeError, KeyError, TypeError,
                      IndexError, AttributeError, OverflowError, RecursionError)


def _result(*, ok: bool = False, reason: str = "", backend: str = "",
            layout: str = "", variant: str = "", name: str = "",
            caps: bool | None = None, num: bool | None = None,
            scroll: bool | None = None, can_switch: bool = False) -> dict:
    def led(value):
        return value if type(value) is bool else None
    return {
        "ok": bool(ok),
        "reason": reason,
        "backend": backend,
        "layout": layout,
        "variant": variant,
        "name": name,
        "caps": led(caps),
        "num": led(num),
        "scroll": led(scroll),
        "canSwitch": bool(can_switch),
    }


def _failure(reason: str, backend: str = "", state: "_HyprState | None" = None) -> dict:
    if state is None:
        return _result(reason=reason, backend=backend)
    return _result(reason=reason, backend=backend, layout=state.layout,
                   variant=state.variant, name=state.name, caps=state.caps,
                   num=state.num, scroll=None, can_switch=state.can_switch)


def _success(backend: str, *, layout: str = "", variant: str = "", name: str = "",
             caps: bool | None = None, num: bool | None = None,
             scroll: bool | None = None, can_switch: bool = False) -> dict:
    return _result(ok=True, backend=backend, layout=layout, variant=variant,
                   name=name, caps=caps, num=num, scroll=scroll,
                   can_switch=can_switch)


def _clean_code(raw: object, *, allow_empty: bool = False) -> str | None:
    """Keep only bounded ASCII XKB code characters; empty layout is invalid."""
    if not isinstance(raw, str):
        return None
    token = raw.strip()
    if not token:
        return "" if allow_empty else None
    clean = "".join(ch for ch in token if ch in CODE_CHARS)[:MAX_CODE_LEN]
    if not clean:
        return "" if allow_empty else None
    if not (clean[0].isascii() and clean[0].isalnum()):
        return "" if allow_empty else None
    return clean


def _clean_name(raw: object) -> str | None:
    """Keep a printable single-line layout name without control/markup chars."""
    if not isinstance(raw, str):
        return None
    value = unicodedata.normalize("NFC", raw[:MAX_CONFIG_TEXT])
    kept = []
    for char in value:
        if char.isspace():
            kept.append(" ")
        elif char in NAME_PUNCT or unicodedata.category(char)[0] in ("L", "M", "N"):
            kept.append(char)
    text = " ".join("".join(kept).split())
    return text[:MAX_NAME_LEN].rstrip()


# ---------------------------------------------------------------------------
# Session/context gates. These functions never touch IPC, /proc, /sys or /dev.
# ---------------------------------------------------------------------------

def preflight(env: Mapping[str, str]) -> tuple[str, str]:
    """Return (reason, backend) before any identification."""
    if not isinstance(env, Mapping):
        return "blocked", ""
    if "MAFU_NESTED" in env or "WAYLAND_SOCKET" in env:
        return "blocked", ""
    legacy = env.get("JAY_SHELL_SESSION") == "1"
    backend = env.get("ANANTA_SESSION_BACKEND", "jay" if legacy else "none")
    role = env.get("ANANTA_SESSION_ROLE", "managed" if legacy else "editor")
    if role in ("editor", "lab") or role not in ("managed", "attached"):
        return "blocked", ""
    if backend == "jay" and role == "managed":
        return "", "jay"
    if (backend == "hyprland" and role == "attached"
            and env.get("ANANTA_DESKTOP") == "1"):
        return "", "hyprland"
    return "blocked", ""


# ---------------------------------------------------------------------------
# Jay backend: read-only LED class entries; no layout metadata.
# ---------------------------------------------------------------------------

def _read_brightness(path: Path) -> bool | None:
    flags = (os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
             | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_CLOEXEC", 0))
    try:
        fd = os.open(path, flags)
    except OSError:
        return None
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode):
            return None
        data = os.read(fd, MAX_LED_BYTES + 1)
    except OSError:
        return None
    finally:
        os.close(fd)
    if len(data) > MAX_LED_BYTES:
        return None
    try:
        text = data.decode("ascii").strip()
    except UnicodeDecodeError:
        return None
    if text == "0":
        return False
    if text == "1":
        return True
    return None


def _jay_leds(root: Path = LEDS_ROOT) -> tuple[bool | None, bool | None, bool | None]:
    groups: dict[str, list[str]] = {"capslock": [], "numlock": [], "scrolllock": []}
    try:
        with os.scandir(root) as entries:
            for entry in entries:
                match = LED_DIR_RE.fullmatch(entry.name)
                if match is not None:
                    groups[match.group(1)].append(entry.path)
    except OSError:
        return None, None, None
    values: dict[str, bool | None] = {}
    for kind, matches in groups.items():
        if len(matches) != 1:
            values[kind] = None
        else:
            values[kind] = _read_brightness(Path(matches[0]) / "brightness")
    return values["capslock"], values["numlock"], values["scrolllock"]


def _read_jay(action: str, env: Mapping[str, str], leds_root: Path) -> dict:
    try:
        report = session_identity.identify(env)
    except OPERATIONAL_ERRORS:
        return _failure("unverified")
    if (not isinstance(report, dict) or report.get("identityValid") is not True
            or report.get("backend") != "jay" or report.get("role") != "managed"):
        return _failure("unverified")
    if action == "next":
        return _failure("unsupported", backend="jay")
    caps, num, scroll = _jay_leds(leds_root)
    return _success("jay", caps=caps, num=num, scroll=scroll)


# ---------------------------------------------------------------------------
# Hyprland backend: pinned connector + j/devices, optional hardcoded switch.
# ---------------------------------------------------------------------------

class _HyprState:
    __slots__ = ("layout", "variant", "name", "index", "count", "caps", "num",
                 "keymap", "device")

    def __init__(self, layout: str, variant: str, name: str, index: int, count: int,
                 caps: bool | None, num: bool | None, keymap: str, device: tuple):
        self.layout = layout
        self.variant = variant
        self.name = name
        self.index = index
        self.count = count
        self.caps = caps
        self.num = num
        self.keymap = keymap
        self.device = device

    @property
    def can_switch(self) -> bool:
        return self.count > 1


def _bool_or_none(value: object) -> bool | None:
    return value if type(value) is bool else None


def parse_devices(payload: object) -> tuple[_HyprState | None, str]:
    """Extract one unambiguous main keyboard; discard all identifying fields."""
    if not isinstance(payload, dict):
        return None, "protocol"
    keyboards = payload.get("keyboards")
    if not isinstance(keyboards, list):
        return None, "protocol"
    if any(not isinstance(row, dict) for row in keyboards):
        return None, "protocol"
    main = [row for row in keyboards if row.get("main") is True]
    if not main:
        return None, "unavailable"
    if len(main) != 1:
        return None, "ambiguous"
    keyboard = main[0]
    raw_layout, raw_variant = keyboard.get("layout"), keyboard.get("variant")
    raw_keymap = keyboard.get("active_keymap")
    index = keyboard.get("active_layout_index")
    if (not isinstance(raw_layout, str) or not isinstance(raw_variant, str)
            or not isinstance(raw_keymap, str)
            or len(raw_layout) > MAX_CONFIG_TEXT or len(raw_variant) > MAX_CONFIG_TEXT):
        return None, "protocol"
    layout_parts = raw_layout.split(",")
    if not (1 <= len(layout_parts) <= MAX_LAYOUTS):
        return None, "protocol"
    if type(index) is not int or not (0 <= index < len(layout_parts)):
        return None, "layout-index"
    layouts = []
    for part in layout_parts:
        code = _clean_code(part)
        if code is None:
            return None, "protocol"
        layouts.append(code)
    variant_parts = raw_variant.split(",") if raw_variant != "" else []
    variants = []
    for part in variant_parts[:len(layouts)]:
        code = _clean_code(part, allow_empty=True)
        if code is None:
            return None, "protocol"
        variants.append(code)
    variants.extend([""] * (len(layouts) - len(variants)))
    name = _clean_name(raw_keymap)
    if name is None:
        return None, "protocol"
    address = keyboard.get("address")
    device_name = keyboard.get("name")
    device = (address if isinstance(address, str) else None,
              device_name if isinstance(device_name, str) else None)
    state = _HyprState(
        layout=layouts[index],
        variant=variants[index],
        name=name,
        index=index,
        count=len(layouts),
        caps=_bool_or_none(keyboard.get("capsLock")),
        num=_bool_or_none(keyboard.get("numLock")),
        keymap=name,
        device=device,
    )
    return state, ""


def _query_devices(peer) -> tuple[object | None, str]:
    try:
        return peer.query("devices"), ""
    except TimeoutError:
        return None, "timeout"
    except OPERATIONAL_ERRORS:
        return None, "ipc"


def _send_next(peer) -> str:
    try:
        reply = peer.call(SWITCH_REQUEST)
    except TimeoutError:
        return "timeout"
    except OPERATIONAL_ERRORS:
        return "ipc"
    if not isinstance(reply, str) or reply.strip() != "ok":
        return "rejected"
    return ""


def _same_and_changed(before: _HyprState, after: _HyprState) -> bool:
    return (before.device == after.device
            and (before.index != after.index or before.keymap != after.keymap))


def _read_hyprland(action: str, env: Mapping[str, str]) -> dict:
    try:
        peer = hypr_settings.Connection(env)
    except TimeoutError:
        return _failure("timeout")
    except OPERATIONAL_ERRORS:
        return _failure("unverified")

    payload, reason = _query_devices(peer)
    if reason:
        return _failure(reason, backend="hyprland")
    before, reason = parse_devices(payload)
    if before is None:
        return _failure(reason, backend="hyprland")

    def ok(state: _HyprState) -> dict:
        return _success("hyprland", layout=state.layout, variant=state.variant,
                        name=state.name, caps=state.caps, num=state.num,
                        scroll=None, can_switch=state.can_switch)

    if action == "read":
        return ok(before)
    if not before.can_switch:
        return _failure("single-layout", backend="hyprland", state=before)

    reason = _send_next(peer)
    if reason:
        return _failure(reason, backend="hyprland", state=before)

    last = "unconfirmed"
    for delay in READBACK_DELAYS:
        if delay:
            time.sleep(delay)
        payload, reason = _query_devices(peer)
        if reason:
            last = reason
            continue
        after, reason = parse_devices(payload)
        if after is None:
            last = reason
            continue
        if _same_and_changed(before, after):
            return ok(after)
        last = "unconfirmed"
    return _failure(last, backend="hyprland", state=before)


# ---------------------------------------------------------------------------
# Public API and CLI.
# ---------------------------------------------------------------------------

def run(action: str, env: Mapping[str, str] | None = None, *,
        leds_root: Path = LEDS_ROOT) -> dict:
    """Execute one read/next request and always return a complete result dict."""
    source = os.environ if env is None else env
    if action not in ("read", "next"):
        return _result(reason="usage")
    reason, backend = preflight(source)
    if reason:
        return _result(reason=reason)
    if backend == "jay":
        return _read_jay(action, source, leds_root)
    return _read_hyprland(action, source)


def read(env: Mapping[str, str] | None = None, *,
         leds_root: Path = LEDS_ROOT) -> dict:
    return run("read", env, leds_root=leds_root)


def next_layout(env: Mapping[str, str] | None = None) -> dict:
    return run("next", env)


def serve(stream, env: Mapping[str, str]) -> int:
    """Reuse imports, never the session identity or the authorization to switch.

    QML drives sampling. During silence we block on stdin, with no file or
    compositor polling. Each complete line runs the same bounded operation as
    the one-shot CLI, including preflight, peer verification and deadline.
    """
    if preflight(env)[0]:
        return emit(_result(reason="blocked"))
    while True:
        try:
            line = stream.readline(8)
        except OSError:
            return 1
        if not line:
            return 0
        if line not in (b"read\n", b"next\n"):
            return main(["invalid"], env)
        main([line[:-1].decode("ascii")], env)


def main(argv: Sequence[str] | None = None,
         env: Mapping[str, str] | None = None, *,
         leds_root: Path = LEDS_ROOT) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if args == ["serve"]:
        return serve(sys.stdin.buffer, os.environ if env is None else env)
    old_handler = None
    can_alarm = hasattr(signal, "SIGALRM") and hasattr(signal, "setitimer")
    try:
        if can_alarm:
            def expired(*_):
                raise TimeoutError
            old_handler = signal.signal(signal.SIGALRM, expired)
            signal.setitimer(signal.ITIMER_REAL, CLI_TIMEOUT_SECONDS)
        if len(args) != 1 or args[0] not in ("read", "next"):
            result = _result(reason="usage")
        else:
            try:
                result = run(args[0], env, leds_root=leds_root)
            except TimeoutError:
                result = _result(reason="timeout")
            except Exception:
                result = _result(reason="error")
    finally:
        if can_alarm:
            signal.setitimer(signal.ITIMER_REAL, 0.0)
            if old_handler is not None:
                signal.signal(signal.SIGALRM, old_handler)
    return emit(result)


def emit(result: dict) -> int:
    try:
        sys.stdout.write(json.dumps(result, ensure_ascii=False,
                                    separators=(",", ":")) + "\n")
        sys.stdout.flush()
    except (BrokenPipeError, OSError, ValueError):
        pass
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
