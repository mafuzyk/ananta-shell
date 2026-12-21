#!/usr/bin/env python3
"""Power menu backend for an explicitly opted-in Ananta desktop.

CLI contract:
    python3 -B power_actions.py capabilities
    python3 -B power_actions.py run suspend|hibernate|reboot|poweroff --confirmed

Always prints exactly one JSON line:
    {"ok":bool,"reason":str,
     "available":{"suspend":"yes"|"no"|"challenge"|"na",
                  "hibernate":"yes"|"no"|"challenge"|"na",
                  "reboot":"yes"|"no"|"challenge"|"na",
                  "poweroff":"yes"|"no"|"challenge"|"na"}}

Security contract:
- Before any session probe or service call, reject MAFU_NESTED or
  WAYLAND_SOCKET (even empty), editor/lab roles, missing inherited Jay intent
  (JAY_SHELL_SESSION=1) and mixed/undeclared Hyprland intent. Only Jay managed
  or Hyprland attached with ANANTA_DESKTOP=1 passes, then
  session_identity.identify(env) must confirm the same backend and role.
- Only /usr/bin/busctl --system is used, without shell, sudo or password
  collection. It calls org.freedesktop.login1.Manager at
  /org/freedesktop/login1 with a fixed, tiny environment and bounded timeouts:
  at most four calls for capabilities, and one capability re-check plus one
  action for a confirmed run. There are no retries.
- CanSuspend/CanHibernate/CanReboot/CanPowerOff return systemd statuses. The
  public vocabulary keeps yes/no/challenge/na; inhibited,
  inhibitor-blocked and challenge-inhibitor-blocked become no because
  inhibitors are never bypassed. Unknown or malformed statuses become na.
- A confirmed run re-checks only its own capability. It executes exactly one
  of Suspend/Hibernate/Reboot/PowerOff with signature "b" and argument "true".
  Yes and challenge are admitted; no/na/inhibited statuses are refused. Only
  the ordinary methods are allowed: never *WithFlags, Sleep, Halt, HybridSleep,
  force or inhibitor-ignoring calls. Normal system Polkit remains responsible
  for authorization and inhibition locks remain enforced. Logout, lock and
  automatic execution are outside this backend.

Reason codes: "", usage, confirmation-required, blocked, unverified, timeout,
unavailable, protocol, rejected, error. Exit code is 0 only on ok=true.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import subprocess
import sys
from typing import Callable, Mapping, Sequence

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import binaries  # noqa: E402
import session_identity  # noqa: E402

BUSCTL = "/usr/bin/busctl"
LOGIN1_SERVICE = "org.freedesktop.login1"
LOGIN1_OBJECT = "/org/freedesktop/login1"
LOGIN1_INTERFACE = "org.freedesktop.login1.Manager"

ACTIONS = ("suspend", "hibernate", "reboot", "poweroff")
ACTION_METHODS = {
    "suspend": ("CanSuspend", "Suspend"),
    "hibernate": ("CanHibernate", "Hibernate"),
    "reboot": ("CanReboot", "Reboot"),
    "poweroff": ("CanPowerOff", "PowerOff"),
}
AVAILABLE_VALUES = frozenset(("yes", "no", "challenge", "na"))
# login1 also reports inhibited variants. Ignoring inhibitors is forbidden, so
# every inhibited status is not actionable and maps to "no".
RAW_CAPABILITY_MAP = {
    "yes": "yes",
    "no": "no",
    "challenge": "challenge",
    "na": "na",
    "inhibited": "no",
    "inhibitor-blocked": "no",
    "challenge-inhibitor-blocked": "no",
}

QUERY_TIMEOUT = 1.5
QUERY_BUS_TIMEOUT = "1200ms"
ACTION_TIMEOUT = 10.0
ACTION_BUS_TIMEOUT = "8s"
MAX_REPLY_CHARS = 4096
CHILD_ENV = {
    "PATH": binaries.trusted_path() or "/usr/bin:/bin",
    "HOME": "/nonexistent",
    "LC_ALL": "C",
    "LANG": "C",
}
TERSE_REPLY_RE = re.compile(r's[ \t]+"([a-z][a-z-]{0,31})"')
Runner = Callable[..., subprocess.CompletedProcess]


def _empty_available() -> dict[str, str]:
    return {action: "na" for action in ACTIONS}


def _result(*, ok: bool = False, reason: str = "",
            available: Mapping[str, str] | None = None) -> dict:
    clean = _empty_available()
    if isinstance(available, Mapping):
        for action in ACTIONS:
            value = available.get(action)
            if isinstance(value, str) and value in AVAILABLE_VALUES:
                clean[action] = value
    return {
        "ok": ok is True and reason == "",
        "reason": reason if isinstance(reason, str) else "error",
        "available": clean,
    }


def _success(available: Mapping[str, str]) -> dict:
    return _result(ok=True, reason="", available=available)


def _failure(reason: str, available: Mapping[str, str] | None = None) -> dict:
    return _result(ok=False, reason=reason, available=available)


# ---------------------------------------------------------------------------
# Session gate. Nothing below _identify() touches IPC, files or subprocesses.
# ---------------------------------------------------------------------------

def _preflight(env: object) -> tuple[str, str]:
    """Validate the inherited opt-in intent before calling identify()."""
    if not isinstance(env, Mapping):
        return "blocked", ""
    if "MAFU_NESTED" in env or "WAYLAND_SOCKET" in env:
        return "blocked", ""
    legacy = env.get("JAY_SHELL_SESSION") == "1"
    backend = env.get("ANANTA_SESSION_BACKEND", "jay" if legacy else "none")
    role = env.get("ANANTA_SESSION_ROLE", "managed" if legacy else "editor")
    if role in ("editor", "lab") or role not in ("managed", "attached"):
        return "blocked", ""
    if backend == "jay" and role == "managed" and legacy:
        return "", "jay"
    if (backend in ("niri", "mangowc", "labwc") and env.get("ANANTA_DAILY") == "1"
            and env.get("ANANTA_DAILY_LOCK") and role == "attached" and env.get("ANANTA_DESKTOP") == "1"
            and not env.get("JAY_SHELL_SESSION")):
        return "", backend
    if (backend == "hyprland" and role == "attached"
            and env.get("ANANTA_DESKTOP") == "1"
            and not env.get("JAY_SHELL_SESSION")):
        return "", "hyprland"
    return "blocked", ""


def _identify(env: Mapping[str, str], backend: str) -> bool:
    """Confirm the exact existing session with the shared identity contract."""
    try:
        report = session_identity.identify(env)
    except Exception:
        return False
    if not isinstance(report, dict) or report.get("identityValid") is not True:
        return False
    expected_role = "managed" if backend == "jay" else "attached"
    return report.get("backend") == backend and report.get("role") == expected_role


def _gate(env: Mapping[str, str]) -> dict | None:
    reason, backend = _preflight(env)
    if reason:
        return _failure(reason)
    if not _identify(env, backend):
        return _failure("unverified")
    return None


# ---------------------------------------------------------------------------
# Fixed busctl transport. No shell, no sudo, no retries, no inherited secrets.
# ---------------------------------------------------------------------------

def _default_runner(cmd: list[str], *, timeout: float,
                    env: Mapping[str, str]) -> subprocess.CompletedProcess:
    return subprocess.run(
        cmd,
        shell=False,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        timeout=timeout,
        env=dict(env),
        check=False,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


def _busctl_bin() -> str:
    if BUSCTL != "/usr/bin/busctl":
        return BUSCTL
    resolved = binaries.resolve("busctl")
    if not resolved:
        raise ValueError("busctl indisponível")
    return resolved


def _command(method: str, *, action: bool) -> list[str]:
    cmd = [
        _busctl_bin(),
        "--system",
        "--no-pager",
        "--json=short",
        "--auto-start=no",
        # Queries never trigger authentication. The action keeps system
        # Polkit interactive authorization enabled and passes interactive=true.
        "--allow-interactive-authorization=" + ("yes" if action else "no"),
        "--timeout=" + (ACTION_BUS_TIMEOUT if action else QUERY_BUS_TIMEOUT),
        "call",
        LOGIN1_SERVICE,
        LOGIN1_OBJECT,
        LOGIN1_INTERFACE,
        method,
    ]
    if action:
        cmd.extend(("b", "true"))
    return cmd


def _call(method: str, *, argument: bool, runner: Runner, timeout: float,
          failure_reason: str) -> tuple[subprocess.CompletedProcess | None, str]:
    try:
        proc = runner(_command(method, action=argument), timeout=timeout,
                      env=dict(CHILD_ENV))
    except subprocess.TimeoutExpired:
        return None, "timeout"
    except (OSError, ValueError, subprocess.SubprocessError):
        return None, "unavailable"
    except Exception:
        return None, "error"
    if proc is None or type(getattr(proc, "returncode", None)) is not int:
        return None, "unavailable"
    if proc.returncode != 0:
        return None, failure_reason
    return proc, ""


def _parse_capability(raw: object) -> str | None:
    """Parse only a single string reply from busctl and map it fail-closed."""
    if isinstance(raw, bytes):
        if len(raw) > MAX_REPLY_CHARS * 4:
            return None
        try:
            raw = raw.decode("utf-8")
        except UnicodeDecodeError:
            return None
    if not isinstance(raw, str) or len(raw) > MAX_REPLY_CHARS:
        return None
    text = raw.strip()
    if (not text or "\n" in text or "\r" in text
            or len(text) > MAX_REPLY_CHARS):
        return None
    if text.startswith("{"):
        try:
            doc = json.loads(text)
        except (ValueError, TypeError):
            return None
        if (type(doc) is not dict or doc.get("type") != "s"
                or type(doc.get("type")) is not str):
            return None
        data = doc.get("data")
        if (not isinstance(data, list) or len(data) != 1
                or not isinstance(data[0], str)):
            return None
        value = data[0]
    else:
        match = TERSE_REPLY_RE.fullmatch(text)
        if match is None:
            return None
        value = match.group(1)
    return RAW_CAPABILITY_MAP.get(value)


def _query_capability(action: str, runner: Runner) -> tuple[str | None, str]:
    can_method, _ = ACTION_METHODS[action]
    proc, error = _call(can_method, argument=False, runner=runner,
                        timeout=QUERY_TIMEOUT, failure_reason="unavailable")
    if error:
        return None, error
    value = _parse_capability(proc.stdout)
    if value is None:
        return None, "protocol"
    return value, ""


def _query_all(runner: Runner) -> dict:
    available = _empty_available()
    errors: list[str] = []
    for action in ACTIONS:
        value, error = _query_capability(action, runner)
        if error:
            errors.append(error)
        else:
            available[action] = value
    if errors:
        for reason in ("timeout", "unavailable", "protocol", "error"):
            if reason in errors:
                return _failure(reason, available)
        return _failure(errors[0], available)
    return _success(available)


def _dispatch_action(action: str, runner: Runner) -> dict:
    available = _empty_available()
    # Re-check only the selected capability immediately before the mutation.
    capability, error = _query_capability(action, runner)
    if error:
        return _failure(error, available)
    available[action] = capability
    if capability not in ("yes", "challenge"):
        return _failure("unavailable", available)

    _, method = ACTION_METHODS[action]
    _, error = _call(method, argument=True, runner=runner,
                     timeout=ACTION_TIMEOUT, failure_reason="rejected")
    if error:
        return _failure(error, available)
    return _success(available)


# ---------------------------------------------------------------------------
# Public API and CLI.
# ---------------------------------------------------------------------------

def capabilities(env: Mapping[str, str] | None = None, *,
                 runner: Runner | None = None) -> dict:
    source = os.environ if env is None else env
    refused = _gate(source)
    if refused is not None:
        return refused
    return _query_all(_default_runner if runner is None else runner)


def run(action: str, env: Mapping[str, str] | None = None, *,
        confirmed: bool = False, runner: Runner | None = None) -> dict:
    if type(action) is not str or action not in ACTIONS:
        return _failure("usage")
    if confirmed is not True:
        return _failure("confirmation-required")
    source = os.environ if env is None else env
    refused = _gate(source)
    if refused is not None:
        return refused
    return _dispatch_action(action, _default_runner if runner is None else runner)


def execute(argv: Sequence[str], *, env: Mapping[str, str] | None = None,
            runner: Runner | None = None) -> dict:
    try:
        args = list(argv)
    except (TypeError, ValueError):
        return _failure("usage")
    if any(type(arg) is not str for arg in args):
        return _failure("usage")
    if args == ["capabilities"]:
        return capabilities(env, runner=runner)
    if (len(args) == 3 and args[0] == "run" and args[1] in ACTIONS
            and args[2] == "--confirmed"):
        return run(args[1], env, confirmed=True, runner=runner)
    if len(args) == 2 and args[0] == "run" and args[1] in ACTIONS:
        return _failure("confirmation-required")
    return _failure("usage")


def main(argv: Sequence[str] | None = None,
         env: Mapping[str, str] | None = None, *,
         runner: Runner | None = None, stream=None) -> int:
    try:
        args = list(sys.argv[1:] if argv is None else argv)
        source = os.environ if env is None else env
        result = execute(args, env=source, runner=runner)
    except Exception:
        result = _failure("error")
    line = json.dumps(result, ensure_ascii=True, separators=(",", ":")) + "\n"
    output = sys.stdout if stream is None else stream
    try:
        output.write(line)
        output.flush()
    except (BrokenPipeError, OSError, ValueError):
        pass
    return 0 if result.get("ok") is True else 1


if __name__ == "__main__":
    raise SystemExit(main())
