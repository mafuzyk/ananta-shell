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

PORTABLE_BACKENDS = ("niri", "mangowc", "labwc")
_COMPOSITOR_EXECUTABLES = {
    "hyprland": ("Hyprland",),
    "niri": ("niri",),
    "mangowc": ("mango",),
    "labwc": ("labwc",),
}
_ALL_COMPOSITOR_NAMES = frozenset(
    name for names in _COMPOSITOR_EXECUTABLES.values() for name in names)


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


def _safe_executable_path(path: Path, uid: int | None = None) -> bool:
    """Check a regular executable without requiring root-owned prefixes.

    A compositor may be installed in a package-managed root tree, a snapshot
    store, or a per-user/local prefix (including a private isolated lab root).
    Only the exact owner or root may write the binary or its parent chain; a
    root-owned sticky directory such as /tmp is allowed above a private prefix.
    """
    if uid is None:
        uid = os.getuid()
    try:
        real = path.resolve(strict=True)
        info = real.lstat()
        if (not stat.S_ISREG(info.st_mode) or info.st_uid not in (0, uid)
                or info.st_mode & 0o022 or not os.access(real, os.X_OK)):
            return False
        for parent in real.parents:
            pinfo = parent.lstat()
            if not stat.S_ISDIR(pinfo.st_mode) or pinfo.st_uid not in (0, uid):
                return False
            if pinfo.st_mode & 0o022:
                if not (pinfo.st_uid == 0 and pinfo.st_mode & stat.S_ISVTX):
                    return False
        return True
    except OSError:
        return False


def _local_prefix_anchor(path: Path, uid: int) -> Path | None:
    """Topmost directory owned by uid for a user-owned local installation."""
    try:
        real = path.resolve(strict=True)
        if real.lstat().st_uid != uid:
            return None
        anchor = None
        for parent in reversed(real.parents):
            if parent == Path("/"):
                continue
            info = parent.lstat()
            if not stat.S_ISDIR(info.st_mode):
                return None
            if info.st_uid == uid and anchor is None:
                anchor = parent
        return anchor
    except OSError:
        return None


def _same_executable(proc_exe: Path, executable: Path) -> bool:
    try:
        if os.path.samefile(proc_exe, executable):
            return True
        # Atomic/snapshot package updates replace /usr/bin/<name> while the
        # running compositor keeps its old inode (e.g. /.moss/root/<id>/usr/bin).
        real = proc_exe.resolve(strict=True)
        if (real.name == executable.name and binaries._trusted_file(real, 0)
                and all(binaries._trusted_dir(parent, 0) for parent in real.parents)):
            return True
        # Local and isolated prefixes may be user-owned. Do not trust them
        # globally: the exact running peer and the selected executable must
        # both be safe files under the same user-owned prefix.
        uid = os.getuid()
        if uid == 0 or real.name != executable.name:
            return False
        target = executable.resolve(strict=True)
        if not (_safe_executable_path(real, uid) and _safe_executable_path(target, uid)):
            return False
        if real.lstat().st_uid != uid or target.lstat().st_uid != uid:
            return False
        anchor = _local_prefix_anchor(real, uid)
        return anchor is not None and anchor == _local_prefix_anchor(target, uid)
    except OSError:
        return False


def _peer_executable(pid: int) -> Path | None:
    try:
        proc = Path("/proc") / str(pid)
        if proc.stat().st_uid != os.getuid():
            return None
        return (proc / "exe").resolve(strict=True)
    except OSError:
        return None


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


def _identify_portable(env: dict, backend: str, role: str, nested: bool, watch) -> dict:
    if role != "attached" or env.get("ANANTA_DAILY") != "1":
        return _result("unknown-context")
    if (nested or env.get("MAFU_NESTED") not in (None, "")
            or env.get("ANANTA_GUEST") not in (None, "")
            or "ANANTA_LAB_PIN" in env or "WAYLAND_SOCKET" in env
            or env.get("XDG_SESSION_TYPE", "wayland") not in ("wayland", "tty")):
        return _result("ambiguous")
    owner = env.get("ANANTA_SESSION_PID", "")
    if not re.fullmatch(r"[1-9][0-9]{0,8}", owner) or int(owner) <= 1:
        return _result("no-owner")
    runtime = Path(env.get("XDG_RUNTIME_DIR", ""))
    display = env.get("WAYLAND_DISPLAY", "")
    if not re.fullmatch(r"wayland-[0-9]{1,8}", display):
        return _result("unsafe-display")
    try:
        if not _private_dir(runtime):
            return _result("unsafe-runtime")
        executable = env.get("ANANTA_COMPOSITOR_EXE")
        if not executable or not Path(executable).is_absolute():
            return _result("no-executable")
        binary = Path(executable).resolve(strict=True)
        if not binary.is_file() or not os.access(binary, os.X_OK):
            return _result("no-executable")
        if not _safe_executable_path(binary, os.getuid()):
            return _result("unverified")
        if binary.name not in _COMPOSITOR_EXECUTABLES[backend]:
            return _result("unverified")

        def endpoint(path):
            if watch is not None:
                watch(path)
            return _peer(path)

        peer = endpoint(runtime / display)
        if watch is not None:
            watch(peer)
        # A portable session is exactly its live compositor peer, never a
        # parent Hyprland process that happened to launch it.
        if int(owner) != peer or not _owns_session(peer, peer, binary):
            return _result("wrong-owner")
        return _result("", backend, role)
    except (OSError, ValueError, RuntimeError):
        return _result("unverified")


def identify(env: dict, *, watch=None) -> dict:
    """Inspect only explicitly declared roles. A foreign environment is inert."""
    legacy = env.get("JAY_SHELL_SESSION") == "1"
    backend = env.get("ANANTA_SESSION_BACKEND", "none")
    nested = env.get("MAFU_NESTED") == "1"
    role = env.get("ANANTA_SESSION_ROLE", "editor")
    if legacy or backend == "jay":
        return _result("unknown-context")
    if role == "editor" or backend == "none":
        return _result("editor")
    if backend in PORTABLE_BACKENDS:
        return _identify_portable(env, backend, role, nested, watch)
    if backend != "hyprland" or role not in ("lab","managed","attached"):
        return _result("unknown-context")
    if (nested != (role == "lab") or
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
        if not executable or not Path(executable).is_absolute():
            return _result("no-executable")
        binary = Path(executable).resolve(strict=True)
        if not binary.is_file() or not os.access(binary,os.X_OK):
            return _result("no-executable")
        instance = env.get("HYPRLAND_INSTANCE_SIGNATURE","")
        if not re.fullmatch(r"[A-Za-z0-9_+-][A-Za-z0-9_+.-]{0,159}",instance):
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
        if exe.name == "Hyprland" and _safe_executable_path(exe, os.getuid()):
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


def _portable_executable(source: dict, backend: str, pid: int) -> Path:
    uid = os.getuid()
    allowed = _COMPOSITOR_EXECUTABLES[backend]
    proc_exe = Path("/proc") / str(pid) / "exe"
    raw = source.get("ANANTA_COMPOSITOR_EXE")
    if raw is not None and raw != "":
        if not isinstance(raw, str) or "\0" in raw or not Path(raw).is_absolute():
            raise ValueError("not-portable")
        if Path(raw).name not in allowed:
            # A child compositor started from Hyprland inherits the parent's
            # ANANTA_COMPOSITOR_EXE. Ignore a different known compositor's
            # name and resolve the process actually owning this display.
            if Path(raw).name in _ALL_COMPOSITOR_NAMES:
                raw = None
            else:
                raise ValueError("not-portable")
    if raw is not None and raw != "":
        try:
            binary = Path(raw).resolve(strict=True)
        except OSError as error:
            raise ValueError("not-portable") from error
        if (binary.name not in allowed or not binary.is_file()
                or not os.access(binary, os.X_OK)
                or not _safe_executable_path(binary, uid)
                or not _same_executable(proc_exe, binary)):
            raise ValueError("not-portable")
        return binary
    actual = _peer_executable(pid)
    if actual is None:
        for name in allowed:
            found = binaries.resolve(name)
            if not found:
                continue
            try:
                candidate = Path(found).resolve(strict=True)
            except OSError:
                continue
            if (_safe_executable_path(candidate, uid) and candidate.name in allowed
                    and _same_executable(proc_exe, candidate)):
                return candidate
        raise ValueError("not-portable")
    if actual.name not in allowed or not _safe_executable_path(actual, uid):
        raise ValueError("not-portable")
    return actual


def portable_desktop(source: dict, backend: str) -> dict:
    """Bind an explicit portable compositor request to the selected display.

    Real Niri, MangoWC and labwc sessions are attached to the one compositor
    process that owns the selected Wayland socket. No process-tree or desktop
    scan is performed, and inherited Hyprland identity never crosses over.
    """
    if not isinstance(backend, str) or not hasattr(source, "items"):
        raise ValueError("not-portable")
    canonical = backend
    if canonical not in PORTABLE_BACKENDS:
        raise ValueError("not-portable")
    if ("WAYLAND_SOCKET" in source or source.get("JAY_SHELL_SESSION")
            or source.get("MAFU_NESTED") not in (None, "")
            or source.get("ANANTA_GUEST") not in (None, "")
            or "ANANTA_LAB_PIN" in source
            or source.get("XDG_SESSION_TYPE", "wayland") not in ("wayland", "tty")):
        raise ValueError("not-portable")
    runtime = Path(source.get("XDG_RUNTIME_DIR", ""))
    display = source.get("WAYLAND_DISPLAY", "")
    if not re.fullmatch(r"wayland-[0-9]{1,8}", display) or not _private_dir(runtime):
        raise ValueError("not-display")
    try:
        pid = _peer(runtime / display)
        executable = _portable_executable(source, canonical, pid)
    except (OSError, ValueError) as error:
        raise ValueError("not-portable") from error
    target = {**source,
              "ANANTA_SESSION_BACKEND": canonical,
              "ANANTA_SESSION_ROLE": "attached",
              "ANANTA_DAILY": "1",
              "ANANTA_DESKTOP": "1",
              "ANANTA_COMPOSITOR_EXE": str(executable),
              "ANANTA_SESSION_PID": str(pid),
              "XDG_SESSION_TYPE": "wayland",
              "QT_QPA_PLATFORM": "wayland"}
    # Never leave a parent Hyprland (or lab pin) marker in a portable child.
    for key in list(target):
        if key.startswith("HYPRLAND_") or key == "ANANTA_LAB_PIN":
            target.pop(key, None)
    report = identify(target)
    if (not report["identityValid"] or report["backend"] != canonical
            or report["role"] != "attached"):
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
