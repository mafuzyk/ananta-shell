"""Leave only the verified compositor session that started this shell."""
import os
from pathlib import Path
import re
import signal
import subprocess
import sys

HERE = Path(__file__).resolve().parent


def leave_hyprland(env):
    if (env.get("ANANTA_DAILY") != "1"
            or env.get("ANANTA_SESSION_BACKEND") != "hyprland"
            or env.get("ANANTA_SESSION_ROLE") != "attached"
            or env.get("ANANTA_DESKTOP") != "1"
            or "MAFU_NESTED" in env
            or "WAYLAND_SOCKET" in env
            or "JAY_SHELL_SESSION" in env):
        return False
    if str(HERE) not in sys.path:
        sys.path.insert(0, str(HERE))
    from adapters.hyprland.settings import Connection
    try:
        peer = Connection(env)
        status = peer.query("status")
        if not isinstance(status, dict):
            return False
        provider = status.get("configProvider")
        if provider == "lua":
            command = "/dispatch hl.dsp.exit()"
        elif provider == "hyprlang" or (
                provider is None and env.get("ANANTA_HYPRLAND_PROVIDER") == "standard"):
            command = "/dispatch exit"
        else:
            return False
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError):
        return False
    try:
        # On Lua builds 'exit' is an expression, not a dispatcher. Send a
        # single command to the same verified peer, even on a lost reply.
        reply = peer.call(command)
        return reply.strip().lower() in ("ok", "")
    except (ConnectionResetError, BrokenPipeError, EOFError):
        # The compositor may close its IPC socket while exiting.
        return True
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError):
        return False


def leave(env):
    if env.get("ANANTA_SESSION_BACKEND") in ("niri", "mangowc", "labwc"):
        if (env.get("ANANTA_DAILY") != "1" or env.get("ANANTA_DESKTOP") != "1" or
                env.get("ANANTA_SESSION_ROLE") != "attached" or "MAFU_NESTED" in env or
                "WAYLAND_SOCKET" in env or "JAY_SHELL_SESSION" in env):
            return False
        if str(HERE) not in sys.path:
            sys.path.insert(0, str(HERE))
        import session_identity
        # Keep a process handle across verification to avoid a PID reuse race.
        pid = int(env.get("ANANTA_SESSION_PID", "0"))
        if pid < 2:
            return False
        fd = os.pidfd_open(pid)
        try:
            report = session_identity.identify(env)
            if (not report["identityValid"] or report["backend"] != env["ANANTA_SESSION_BACKEND"]
                    or report["role"] != "attached"):
                return False
            signal.pidfd_send_signal(fd, signal.SIGTERM)
            return True
        finally:
            os.close(fd)
    if env.get("ANANTA_DAILY") == "1" and env.get("ANANTA_SESSION_BACKEND") == "hyprland":
        return leave_hyprland(env)
    pid = env.get("ANANTA_SESSION_PID", "")
    binary = Path(env.get("MAFU_JAY", ""))
    runtime = Path(env.get("XDG_RUNTIME_DIR", ""))
    if (env.get("JAY_SHELL_SESSION") != "1" or "MAFU_NESTED" in env
            or not re.fullmatch(r"[1-9][0-9]{0,8}", pid) or int(pid) < 2
            or not binary.is_absolute() or not binary.is_file()
            or not runtime.is_absolute() or runtime.is_symlink() or not runtime.is_dir()
            or runtime.stat().st_uid != os.getuid()):
        return False
    # Tagged clients have their own WAYLAND_DISPLAY. Resolve the normal
    # endpoint by PID instead of guessing the display index or closing other Jays.
    for path in runtime.glob("wayland-*.jay"):
        if (not re.fullmatch(r"wayland-\d+\.jay", path.name) or path.is_symlink()
                or not path.is_socket() or path.stat().st_uid != os.getuid()):
            continue
        child = {"XDG_RUNTIME_DIR": str(runtime), "WAYLAND_DISPLAY": path.stem, "LC_ALL": "C"}
        kwargs = dict(env=child, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                      stderr=subprocess.DEVNULL, timeout=1.5)
        try:
            target = subprocess.run([str(binary), "pid"], check=True, **kwargs)
        except (OSError, subprocess.SubprocessError):
            continue
        # Recent Jay versions keep the original process as a supervisor and
        # fork one compositor. Older versions run under the original PID.
        actual = target.stdout.strip()
        try:
            children = Path(f"/proc/{pid}/task/{pid}/children").read_bytes().split()
        except OSError:
            children = []
        if actual == pid.encode() or actual in children:
            result = subprocess.run([str(binary), "quit"], **kwargs)
            return result.returncode == 0 or not path.exists()
    return False


if __name__ == "__main__":
    try:
        sys.exit(0 if sys.argv[1:] == ["--confirmar"] and leave(os.environ) else 1)
    except (OSError, ValueError, subprocess.SubprocessError):
        sys.exit(1)
