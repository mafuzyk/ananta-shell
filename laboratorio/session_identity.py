"""Validate the already selected display, never search the desktop for other sessions.

Only a fixed result and a reason code cross the Python/QML boundary. No window,
keyboard, user-config or clipboard requests. The observation adapter grants
no session-control privilege.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import shutil
import socket
import stat
import struct
import sys

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import binaries


# Embedded terminals pass their host's runtime to child processes. In
# particular, ELECTRON_RUN_AS_NODE makes desktop apps start without a GUI.
_TERMINAL_KEYS = frozenset(("AGENT", "AI_AGENT", "CHROME_DESKTOP", "ELECTRON_RUN_AS_NODE",
                            "NoDefaultCurrentDirectoryInExePath", "OLDPWD"))
_TERMINAL_PREFIXES = ("OPENCODE", "Opencode_", "T3CODE_")


def desktop_environment(source):
    return {key: value for key, value in source.items()
            if key not in _TERMINAL_KEYS and not key.startswith(_TERMINAL_PREFIXES)}


def _private_dir(path: Path) -> bool:
    if not path.is_absolute() or path.resolve() != path:
        return False
    info = path.lstat()
    return (stat.S_ISDIR(info.st_mode) and info.st_uid == os.getuid()
            and stat.S_IMODE(info.st_mode) == 0o700)


def _peer(path: Path) -> int:
    before = path.lstat()
    if not stat.S_ISSOCK(before.st_mode) or before.st_uid != os.getuid():
        raise ValueError("unsafe-endpoint")
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as stream:
        stream.settimeout(.30)
        stream.connect(str(path))
        pid, uid, _ = struct.unpack("3i",stream.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))
    if uid != os.getuid() or pid <= 1 or not os.path.samestat(before, path.lstat()):
        raise ValueError("wrong-peer")
    return pid


def _same_executable(proc_exe: Path, executable: Path) -> bool:
    try:
        if os.path.samefile(proc_exe, executable):
            return True
        # Atomic/snapshot package updates replace /usr/bin/<name> while the
        # running compositor keeps its old inode (e.g. /.moss/root/<id>/usr/bin).
        real = proc_exe.resolve(strict=True)
        if real.name != executable.name or not binaries._trusted_file(real, 0):
            return False
        return all(binaries._trusted_dir(parent, 0) for parent in real.parents)
    except OSError:
        return False


def _owns_session(pid: int, owner: int, executable: Path) -> bool:
    # Jay may keep its original PID as a supervisor. Accept precisely its
    # direct compositor child, not an arbitrary member of the process tree.
    def matches(n: int) -> bool:
        proc = Path("/proc") / str(n)
        return (proc.stat().st_uid == os.getuid() and
                _same_executable(proc / "exe", executable))
    if not matches(pid) or not matches(owner):
        return False
    if pid == owner:
        return True
    status = (Path("/proc") / str(pid) / "status").read_text()
    return bool(re.search(rf"^PPid:\s+{owner}$", status, re.M))


def _result(reason: str, backend="none", role="editor") -> dict:
    return dict(version=1, backend=backend, role=role, identityValid=not reason, reason=reason)


def recovery_lab(env):
    """The optional supervisor is *only* for our disposable nested fixture.

    Never infer an unlocked personal session from a successful peer probe.
    """
    return (env.get("ANANTA_GUEST")=="1" and env.get("MAFU_NESTED")=="1"
            and env.get("ANANTA_SESSION_ROLE")=="lab" and env.get("ANANTA_SESSION_BACKEND")=="hyprland"
            and env.get("ANANTA_DESKTOP")=="1" and not env.get("JAY_SHELL_SESSION")
            and env.get("XDG_RUNTIME_DIR")=="/tmp/mafu-g" and env.get("WAYLAND_DISPLAY")=="wayland-1"
            and (env.get("ANANTA_COMPOSITOR_EXE")=="/usr/bin/Hyprland"
                 or binaries.is_trusted(env.get("ANANTA_COMPOSITOR_EXE",""), expected_name="Hyprland"))
            and "WAYLAND_SOCKET" not in env
            and Path(__file__).resolve()==Path("/opt/ananta/laboratorio/session_identity.py")
            and not any(Path(p).exists() for p in ("/home","/run/user","/dev/input","/dev/tty")))


def display_pin(env):
    """Call only after selecting the private, verified display; never scan."""
    path=Path(env["XDG_RUNTIME_DIR"])/env["WAYLAND_DISPLAY"]
    info=path.lstat()
    pid=_peer(path)
    if not os.path.samestat(info,path.lstat()) or not _owns_session(pid,pid,Path(env["ANANTA_COMPOSITOR_EXE"])):
        raise ValueError("display-replaced")
    return f"{pid}:{info.st_dev}:{info.st_ino}"


def can_retry(env):
    return bool(recovery_lab(env) and env.get("ANANTA_LAB_PIN") and identify(env)["identityValid"])


def identify(env: dict, *, watch=None) -> dict:
    """Inspect only explicitly declared roles. A foreign environment is inert."""
    legacy = env.get("JAY_SHELL_SESSION") == "1"
    backend = env.get("ANANTA_SESSION_BACKEND", "jay" if legacy else "none")
    nested = env.get("MAFU_NESTED") == "1"
    role = env.get("ANANTA_SESSION_ROLE", ("lab" if nested else "managed") if legacy else "editor")
    if role == "editor" or backend == "none":
        return _result("editor")
    if backend not in ("jay", "hyprland") or role not in ("lab","managed","attached"):
        return _result("unknown-context")
    if (nested != (role == "lab") or (legacy and backend != "jay") or
            (backend == "jay" and env.get("HYPRLAND_INSTANCE_SIGNATURE")) or
            env.get("WAYLAND_SOCKET") or env.get("XDG_SESSION_TYPE","wayland") != "wayland"):
        return _result("ambiguous")
    owner = env.get("ANANTA_SESSION_PID","")
    if not nested and (not re.fullmatch(r"[1-9][0-9]{0,8}",owner) or int(owner) <= 1):
        return _result("no-owner")
    runtime = Path(env.get("XDG_RUNTIME_DIR",""))
    display = env.get("WAYLAND_DISPLAY","")
    if not re.fullmatch(r"wayland-[0-9]{1,8}",display):
        return _result("unsafe-display")
    try:
        if not _private_dir(runtime):
            return _result("unsafe-runtime")
        if nested:
            # Only the two private runtime layouts used by the Ananta launcher
            # and VO-Lab. A stale MAFU_NESTED flag cannot opt the host in.
            laboratory = (runtime.name == "runtime" and runtime.parent.parent == Path("/tmp")
                          and re.fullmatch(r"validar-jay-[A-Za-z0-9_-]+",runtime.parent.name))
            if not laboratory and not re.fullmatch(r"mafu-[A-Za-z0-9_-]+",runtime.name):
                return _result("not-private")
            root = runtime.parent if laboratory else runtime
            if (not _private_dir(root) or Path(env.get("HOME","")) != root/"home"
                    or Path(env.get("XDG_STATE_HOME","")) != root/"state"):
                return _result("not-private")
        executable = env.get("ANANTA_COMPOSITOR_EXE")
        if backend == "jay":
            executable = executable or env.get("MAFU_JAY") or shutil.which("jay",path=env.get("PATH",""))
        if not executable or not Path(executable).is_absolute():
            return _result("no-executable")
        binary = Path(executable).resolve(strict=True)
        if not binary.is_file() or not os.access(binary,os.X_OK):
            return _result("no-executable")
        instance = env.get("HYPRLAND_INSTANCE_SIGNATURE","")
        if backend == "hyprland" and not re.fullmatch(r"[A-Za-z0-9_+-][A-Za-z0-9_+.-]{0,159}",instance):
            return _result("no-instance")
        def endpoint(path):
            if watch is not None:
                watch(path)
            return _peer(path)

        peer = endpoint(runtime / display)
        if watch is not None:
            watch(peer)
        if not _owns_session(peer,peer if nested else int(owner),binary):
            return _result("wrong-owner")
        if "ANANTA_LAB_PIN" in env:
            info=(runtime/display).lstat()
            if not recovery_lab(env) or env["ANANTA_LAB_PIN"]!=f"{peer}:{info.st_dev}:{info.st_ino}":
                return _result("display-replaced")
        if backend == "hyprland":
            folder = runtime/"hypr"/instance
            # Both sockets are used by the native module. Never accept a
            # legitimate event stream paired with a different request peer.
            for directory in (folder.parent,folder):
                info=directory.lstat()
                if not stat.S_ISDIR(info.st_mode) or info.st_uid!=os.getuid() or info.st_mode & 0o022:
                    return _result("unsafe-instance")
            if any(endpoint(folder/name)!=peer for name in (".socket2.sock",".socket.sock")):
                return _result("wrong-instance")
        return _result("",backend,role)
    except (OSError, ValueError, RuntimeError):
        return _result("unverified")


def resolve_hyprland_exe(env: dict) -> str | None:
    """Resolve the Hyprland compositor binary from trusted roots or the live Wayland peer."""
    found = binaries.resolve("Hyprland")
    if found:
        return found
    runtime_raw = env.get("XDG_RUNTIME_DIR", "")
    display = env.get("WAYLAND_DISPLAY", "")
    if not runtime_raw or not re.fullmatch(r"wayland-[0-9]{1,8}", display):
        return None
    runtime = Path(runtime_raw)
    try:
        if not _private_dir(runtime):
            return None
        pid = _peer(runtime / display)
        exe = (Path("/proc") / str(pid) / "exe").resolve(strict=True)
        if binaries.is_trusted(exe, expected_name="Hyprland"):
            return str(exe)
        info = exe.lstat()
        if (exe.name == "Hyprland" and stat.S_ISREG(info.st_mode)
                and info.st_uid == 0 and not (info.st_mode & 0o022) and os.access(exe, os.X_OK)):
            return str(exe)
    except (OSError, ValueError):
        return None
    return None


def hyprland_desktop(env: dict, executable: str | None = None) -> dict:
    """Bind an explicit --hyprland request to the current display, never a scan."""
    if executable is None:
        executable = resolve_hyprland_exe(env)
    if (not executable or "WAYLAND_SOCKET" in env or env.get("JAY_SHELL_SESSION") or
            not env.get("HYPRLAND_INSTANCE_SIGNATURE") or env.get("XDG_SESSION_TYPE", "wayland") != "wayland"):
        raise ValueError("not-hyprland")
    lab = env.get("MAFU_NESTED") == "1"
    target = {**env, "ANANTA_SESSION_BACKEND":"hyprland", "ANANTA_DESKTOP":"1",
              "ANANTA_SESSION_ROLE":"lab" if lab else "attached",
              "ANANTA_COMPOSITOR_EXE":str(Path(executable).resolve(strict=True)),
              "XDG_SESSION_TYPE":"wayland", "QT_QPA_PLATFORM":"wayland"}
    target.pop("ANANTA_SESSION_PID", None)
    if not lab:
        runtime, display = Path(env.get("XDG_RUNTIME_DIR", "")), env.get("WAYLAND_DISPLAY", "")
        if not re.fullmatch(r"wayland-[0-9]{1,8}",display) or not _private_dir(runtime):
            raise ValueError("not-display")
        target["ANANTA_SESSION_PID"] = str(_peer(runtime / display))
    report = identify(target)
    if not report["identityValid"] or report["backend"] != "hyprland":
        raise ValueError("unverified")
    return target


def endpoint_stamp(pid,stats):
    """Reader lifetime pin for explicit desktop actions, not a permission."""
    import hashlib
    marks=[(s.st_dev,s.st_ino,s.st_ctime_ns) for s in stats]
    return hashlib.sha256(repr((pid,marks)).encode("ascii")).hexdigest()


def observe(env):
    """Wait on the authenticated peer and *only* its selected socket inodes.

    No periodic subprocesses, directory events, keyboard or compositor traffic.
    The parent closes stdin to end the probe; any observed loss retires the
    generation. Qt's native singletons cannot be rebound to another peer.
    """
    import ctypes
    from contextlib import ExitStack
    import select

    # Linux inotify.h: IN_ATTRIB | IN_DELETE_SELF | IN_MOVE_SELF | IN_DONT_FOLLOW.
    mask = 0x4 | 0x400 | 0x800 | 0x02000000
    libc = ctypes.CDLL(None)
    with ExitStack() as files:
        poll = select.poll()
        poll.register(0, select.POLLIN)
        def register(fd):
            if fd < 0:
                raise OSError("watch-unavailable")
            files.callback(os.close,fd)
            poll.register(fd,select.POLLIN)
            return fd

        changes = register(libc.inotify_init1(os.O_CLOEXEC | os.O_NONBLOCK))
        endpoints=[]
        def watch(value):
            endpoints.append(value)
            if isinstance(value, int):
                register(os.pidfd_open(value))
            elif libc.inotify_add_watch(changes,os.fsencode(value),mask) < 0:
                raise OSError("socket-watch")

        result = identify(env,watch=watch)
        if result["identityValid"]:
            if result["backend"]=="hyprland" and env.get("ANANTA_DESKTOP")=="1":
                display,pid,events,request=endpoints
                result["workspaceStamp"]=endpoint_stamp(pid,(p.lstat() for p in (display,events,request)))
            # Opaque, non-authorizing namespace for the lifetime of this reader.
            # A replacement Quickshell must not reuse another process's IDs.
            result["generation"] = 1+int.from_bytes(os.urandom(4),"little") % 2147483645
        if poll.poll(0):
            return
        print(json.dumps(result,separators=(",",":")),flush=True)
        if result["identityValid"]:
            poll.poll()


if __name__ == "__main__":
    if sys.argv[1:]==["--can-retry"]:
        sys.exit(0 if can_retry(os.environ) else 1)
    if sys.argv[1:]==["--watch"]:
        try:
            observe(os.environ)
        except (OSError,AttributeError):
            sys.exit(1)
    else:
        print(json.dumps(identify(os.environ),separators=(",",":")))
