"""Session Lock + PrepareForSleep only. Runs with a minimal system-bus environment.

Inhibit uses 'delay', never 'block'. logind owns the upper bound on the delay.
Only a confirmed compositor lock releases the descriptor before that deadline.
Supports PyGObject (gi.repository.Gio/GLib) when installed, with a clean
zero-PyGObject systemd-native fallback (systemd-inhibit + busctl monitor).
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import select
import stat
import subprocess as sp
import sys

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import binaries

SERVICE = "org.freedesktop.login1"
MANAGER = "/org/freedesktop/login1"
INTERFACE = SERVICE + ".Manager"
INHIBIT_WHO = "Ananta"
INHIBIT_WHY = "Aguardar o bloqueio da tela"


def parse_busctl_signal(line: str, session: str) -> tuple[str, object] | None:
    """Parse one JSON line from `busctl --system --json=short monitor`."""
    raw = line.strip()
    if not raw or not raw.startswith("{"):
        return None
    try:
        msg = json.loads(raw)
    except ValueError:
        return None
    if not isinstance(msg, dict) or msg.get("type") != "signal":
        return None
    iface = msg.get("interface")
    member = msg.get("member")
    path = msg.get("path")
    payload = msg.get("payload")
    data = payload.get("data") if isinstance(payload, dict) else None
    if iface == SERVICE + ".Session" and member == "Lock" and path == session:
        return ("lock", None)
    if iface == INTERFACE and member == "PrepareForSleep" and path == MANAGER:
        if isinstance(data, list) and len(data) == 1 and isinstance(data[0], bool):
            return ("sleep", data[0])
    if (iface == "org.freedesktop.DBus" and member == "NameOwnerChanged"
            and path == "/org/freedesktop/DBus"):
        if (isinstance(data, list) and len(data) >= 2
                and data[0] == SERVICE and isinstance(data[1], str) and data[1]):
            return ("owner-changed", data[1])
    return None


class _GiStartupError(RuntimeError):
    """Raised when PyGObject initialization fails before 'ready' is emitted."""


def _monitor_gi(session: str) -> None:
    inhibitor = None
    release_fn = None
    startup_errors: tuple[type[BaseException], ...] = (ImportError, ValueError, OSError, RuntimeError)
    try:
        from gi.repository import Gio, GLib
        startup_errors = (ImportError, ValueError, OSError, RuntimeError, GLib.Error)

        bus = Gio.bus_get_sync(Gio.BusType.SYSTEM, None)
        loop = GLib.MainLoop()
        sleeping = False

        def release():
            nonlocal inhibitor
            if inhibitor is not None:
                os.close(inhibitor)
                inhibitor = None

        release_fn = release

        def acquire():
            nonlocal inhibitor
            release()
            result, fds = bus.call_with_unix_fd_list_sync(
                SERVICE, MANAGER, INTERFACE, "Inhibit",
                GLib.Variant("(ssss)", ("sleep", INHIBIT_WHO, INHIBIT_WHY, "delay")),
                GLib.VariantType.new("(h)"), Gio.DBusCallFlags.NO_AUTO_START, 1800, None, None,
            )
            fd = fds.get(result.unpack()[0])
            if fd < 0:
                raise RuntimeError("no inhibitor")
            inhibitor = fd

        def lock(*_):
            print("lock", flush=True)

        def power(conn, sender, path, iface, name, args):
            nonlocal sleeping
            if args.get_type_string() != "(b)":
                return
            state = args.unpack()[0]
            if state == sleeping:
                return
            sleeping = state
            if sleeping:
                print("sleep", flush=True)
            else:
                try:
                    acquire()
                except (GLib.Error, OSError, RuntimeError):
                    loop.quit()
                    return
                print("awake", flush=True)

        def input_ready(_channel, condition):
            if condition & (GLib.IO_HUP | GLib.IO_ERR):
                loop.quit()
                return False
            chunk = os.read(0, 16)
            if not chunk or chunk.strip(b"1"):
                loop.quit()
                return False
            if sleeping:
                release()
            return True

        def owner_change(_conn, _sender, _path, _interface, _name, args):
            if args.unpack()[1]:
                loop.quit()

        bus.signal_subscribe(SERVICE, SERVICE + ".Session", "Lock", session, None, Gio.DBusSignalFlags.NONE, lock)
        bus.signal_subscribe(SERVICE, INTERFACE, "PrepareForSleep", MANAGER, None, Gio.DBusSignalFlags.NONE, power)
        bus.signal_subscribe("org.freedesktop.DBus", "org.freedesktop.DBus", "NameOwnerChanged",
                             "/org/freedesktop/DBus", SERVICE, Gio.DBusSignalFlags.NONE, owner_change)
        GLib.io_add_watch(0, GLib.PRIORITY_DEFAULT, GLib.IO_IN | GLib.IO_HUP | GLib.IO_ERR, input_ready)
        acquire()
    except startup_errors as exc:
        if release_fn is not None:
            release_fn()
        raise _GiStartupError(str(exc)) from exc

    try:
        print("ready", flush=True)
        loop.run()
    finally:
        if release_fn is not None:
            release_fn()


def _spawn_inhibit(systemd_inhibit: str, env: dict[str, str]) -> sp.Popen:
    holder = sp.Popen(
        [
            systemd_inhibit,
            "--what=sleep",
            f"--who={INHIBIT_WHO}",
            f"--why={INHIBIT_WHY}",
            "--mode=delay",
            "--",
            sys.executable,
            "-IB",
            "-c",
            "import sys; print('inhibited', flush=True); sys.stdin.read()",
        ],
        env=env,
        stdin=sp.PIPE,
        stdout=sp.PIPE,
        stderr=sp.DEVNULL,
        bufsize=0,
    )
    ready, _, _ = select.select([holder.stdout], [], [], 3.0)
    line = holder.stdout.readline(64) if ready else b""
    if line.strip() != b"inhibited" or holder.poll() is not None:
        _stop_proc(holder)
        raise RuntimeError("no inhibitor")
    return holder


def _stop_proc(proc: sp.Popen | None) -> None:
    if proc is None:
        return
    try:
        if proc.stdin and not proc.stdin.closed:
            proc.stdin.close()
    except OSError:
        pass
    if proc.poll() is None:
        try:
            proc.wait(timeout=1.5)
        except sp.TimeoutExpired:
            proc.terminate()
            try:
                proc.wait(timeout=1.5)
            except sp.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=1.0)
    try:
        if proc.stdout and not proc.stdout.closed:
            proc.stdout.close()
    except OSError:
        pass


def monitor_fallback(session: str, *, busctl_bin: str | None = None, inhibit_bin: str | None = None) -> None:
    """Zero-PyGObject systemd-native fallback using systemd-inhibit + busctl monitor."""
    busctl = busctl_bin or binaries.resolve("busctl")
    systemd_inhibit = inhibit_bin or binaries.resolve("systemd-inhibit")
    if not busctl or not systemd_inhibit:
        raise RuntimeError("systemd-inhibit or busctl unavailable")

    clean_env = {
        "PATH": binaries.trusted_path() or "/usr/bin:/bin",
        "LC_ALL": "C",
        "HOME": "/nonexistent",
    }
    sys_bus = os.environ.get("DBUS_SYSTEM_BUS_ADDRESS")
    if sys_bus:
        clean_env["DBUS_SYSTEM_BUS_ADDRESS"] = sys_bus
    inhibitor: sp.Popen | None = None
    bus_proc: sp.Popen | None = None
    sleeping = False

    def release():
        nonlocal inhibitor
        if inhibitor is not None:
            _stop_proc(inhibitor)
            inhibitor = None

    def acquire():
        nonlocal inhibitor
        release()
        inhibitor = _spawn_inhibit(systemd_inhibit, clean_env)

    matches = [
        f"--match=type='signal',sender='{SERVICE}',interface='{INTERFACE}',member='PrepareForSleep',path='{MANAGER}'",
        f"--match=type='signal',sender='{SERVICE}',interface='{SERVICE}.Session',member='Lock',path='{session}'",
        f"--match=type='signal',sender='org.freedesktop.DBus',interface='org.freedesktop.DBus',member='NameOwnerChanged',path='/org/freedesktop/DBus',arg0='{SERVICE}'",
    ]
    try:
        bus_proc = sp.Popen(
            [busctl, "--system", "--json=short", "monitor", *matches],
            env=clean_env,
            stdin=sp.DEVNULL,
            stdout=sp.PIPE,
            stderr=sp.DEVNULL,
            bufsize=0,
        )
        acquire()
        if bus_proc.poll() is not None:
            raise RuntimeError("busctl monitor exited")
        print("ready", flush=True)
        buf = b""
        fd_bus = bus_proc.stdout.fileno()
        while True:
            if bus_proc.poll() is not None:
                break
            readable, _, _ = select.select([0, fd_bus], [], [], 0.5)
            if 0 in readable:
                chunk = os.read(0, 16)
                if not chunk or chunk.strip(b"1"):
                    break
                if sleeping:
                    release()
            if fd_bus in readable:
                chunk = os.read(fd_bus, 8192)
                if not chunk or len(buf) > 131072:
                    break
                buf += chunk
                should_stop = False
                while b"\n" in buf:
                    raw_line, buf = buf.split(b"\n", 1)
                    event = parse_busctl_signal(raw_line.decode("utf-8", errors="replace"), session)
                    if event is None:
                        continue
                    kind, value = event
                    if kind == "lock":
                        print("lock", flush=True)
                    elif kind == "owner-changed":
                        should_stop = True
                        break
                    elif kind == "sleep":
                        state = bool(value)
                        if state == sleeping:
                            continue
                        sleeping = state
                        if sleeping:
                            print("sleep", flush=True)
                        else:
                            try:
                                acquire()
                            except (OSError, RuntimeError, sp.SubprocessError):
                                should_stop = True
                                break
                            print("awake", flush=True)
                if should_stop:
                    break
    finally:
        release()
        _stop_proc(bus_proc)


def monitor(session: str) -> None:
    if os.environ.get("ANANTA_LOGIND_NO_GI") != "1":
        try:
            _monitor_gi(session)
            return
        except (_GiStartupError, ImportError):
            pass
    monitor_fallback(session)


if __name__ == "__main__":
    if (os.getuid() == 0 or len(sys.argv) != 2 or not stat.S_ISFIFO(os.fstat(0).st_mode)
            or not re.fullmatch(r"/org/freedesktop/login1/session/[a-zA-Z0-9_]+", sys.argv[1])
            or os.environ.get("ANANTA_LOGIND_PARENT") != str(os.getppid())):
        sys.exit(2)
    monitor(sys.argv[1])
