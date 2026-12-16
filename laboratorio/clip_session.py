"""Hold anonymous clipboard buffers for one compositor, independently of Qt.

The holder has no clipboard reader. Only the foreground clipboard agent can
offer a snapshot, after the UI has applied its privacy and retention rules.
The sole filesystem entry is a private Unix socket, never a history file.
"""
from __future__ import annotations

import contextlib
import ctypes
import fcntl
import mmap
import hashlib
import json
import os
from pathlib import Path
import select
import socket
import stat
import struct
import subprocess
import sys
import time

MAX_ROWS = 100
MAX_HEADER = 8192


class LockChanged(ConnectionError):
    """The compositor changed lock state. A fresh reader may reconnect."""


SEALS = fcntl.F_SEAL_WRITE | fcntl.F_SEAL_SHRINK | fcntl.F_SEAL_GROW | fcntl.F_SEAL_SEAL


def seal(record, blob):
    """The original comes first so it can be mapped without copying."""
    header = json.dumps(record, ensure_ascii=False, separators=(",",":")).encode("utf-8")
    if not 0 < len(header) <= 1024*1024:
        raise ValueError("metadata")
    fd = os.memfd_create("ananta-clip", os.MFD_CLOEXEC | os.MFD_ALLOW_SEALING)
    try:
        with os.fdopen(fd, "wb", closefd=False) as buf:
            buf.write(blob)
            buf.write(header)
            buf.write(struct.pack("!I", len(header)))
        fcntl.fcntl(fd, fcntl.F_ADD_SEALS, SEALS)
        return fd
    except BaseException:
        os.close(fd)
        raise


def image(fd, size):
    return mmap.mmap(fd, size, access=mmap.ACCESS_READ)


def unpack(fd, maximum):
    if fcntl.fcntl(fd, fcntl.F_GET_SEALS) & SEALS != SEALS:
        raise ValueError("unsealed")
    end = os.fstat(fd).st_size - 4
    if end <= 0:
        raise ValueError("empty")
    n = int.from_bytes(os.pread(fd,4,end), "big")
    size = end-n
    if not 0 < n <= 1024*1024 or not 0 <= size <= maximum:
        raise ValueError("size")
    row = json.loads(os.pread(fd,n,size))
    if not isinstance(row,dict) or not row.keys() <= {
            "event","key","text","preview","mime","size","width","height","dropped"}:
        raise ValueError("metadata")
    return row, image(fd,size) if size else None


def attach(env):
    info = endpoint(env)
    if info:
        path, pid = info
        try:
            lifetime = os.pidfd_open(pid)
            try:
                watch = {}
                if env.get("ANANTA_SESSION_BACKEND") == "hyprland":
                    watch = {k: env[k] for k in ("ANANTA_CLIPBOARD_HELPER", "WAYLAND_DISPLAY", "XDG_RUNTIME_DIR",
                             "ANANTA_SESSION_PID", "ANANTA_SESSION_ROLE", "ANANTA_SESSION_BACKEND", "ANANTA_DESKTOP")}
                return Channel.open(path, lifetime, watch)
            finally:
                os.close(lifetime)
        except (KeyError, OSError, AttributeError):
            pass
    return None


def endpoint(env):
    """Scope the socket to the verified display, never to a release or profile."""
    if "MAFU_NESTED" in env or "WAYLAND_SOCKET" in env:
        return None
    from session_identity import display_pin, identify
    try:
        identity = identify(env)
        if not identity["identityValid"] or identity["role"] not in ("attached", "managed"):
            return None
        selected = env
        if identity["backend"] == "jay" and not env.get("ANANTA_COMPOSITOR_EXE"):
            selected = dict(env, ANANTA_COMPOSITOR_EXE=env["MAFU_JAY"])
        pin = display_pin(selected)
        name = hashlib.sha256(pin.encode("ascii")).hexdigest()[:24]
        return Path(env["XDG_RUNTIME_DIR"]) / f"ananta-clip-{name}.sock", int(pin.split(":")[0])
    except (KeyError, ValueError, OSError):
        return None


def _owned(sock):
    _, uid, _ = struct.unpack("3i", sock.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))
    return uid == os.getuid()


def _connect(path):
    sock = socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET)
    try:
        sock.settimeout(2)
        sock.connect(str(path))
        if not _owned(sock):
            raise PermissionError("clipboard owner")
        return sock
    except BaseException:
        sock.close()
        raise


def _receive(sock):
    data, fds, flags, _ = socket.recv_fds(sock, MAX_HEADER, MAX_ROWS, socket.MSG_CMSG_CLOEXEC)
    if flags & (socket.MSG_TRUNC | socket.MSG_CTRUNC):
        _close(fds)
        raise ValueError("oversized snapshot")
    return data, fds


def _close(fds):
    for fd in fds:
        os.close(fd)


def forget(path):
    """Revoke even a client that was still producing thumbnails on lock."""
    # The independent lock monitor may revoke all peers, including us,
    # just before this request reaches the holder.
    for _ in range(2):
        try:
            with _connect(path) as sock:
                sock.sendall(b"forget")
                if sock.recv(8) == b"ok":
                    return
        except (FileNotFoundError, ConnectionRefusedError):
            return
        except (BrokenPipeError, ConnectionResetError):
            continue
    raise OSError("clipboard reset")


class Channel:
    def __init__(self, sock, child):
        self.sock = sock
        self.child = child

    @classmethod
    def open(cls, path, lifetime, watch=None):
        child = None
        try:
            return cls(_connect(path), None)
        except ConnectionRefusedError:
            info = path.lstat()
            if not stat.S_ISSOCK(info.st_mode) or info.st_uid != os.getuid():
                raise
            path.unlink()
        except FileNotFoundError:
            pass
        with socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET) as listener:
            listener.bind(str(path))
            try:
                path.chmod(0o600)
                listener.listen(2)
                child = subprocess.Popen(
                    [sys.executable, "-ISB", str(Path(__file__).resolve()), str(listener.fileno()), str(lifetime)],
                    stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                    env={"LC_ALL":"C", "PATH":"/usr/bin:/bin", **(watch or {})}, cwd="/", start_new_session=True,
                    pass_fds=(listener.fileno(), lifetime))
                return cls(_connect(path), child)
            except BaseException:
                path.unlink(missing_ok=True)
                raise

    def close(self):
        self.sock.close()

    def read(self):
        self.sock.sendall(b"load")
        header, fds = _receive(self.sock)
        try:
            if header == b"locked" and not fds:
                return None, False
            if header == b"reset":
                raise LockChanged()
            if not header:
                raise ConnectionResetError("clipboard disconnected")
            paused, rows = json.loads(header)
            if (type(paused) is not bool or len(rows) != len(fds) or
                    any(type(stamp) is not int or stamp < 0 or type(pin) is not bool or
                        type(until) is not int or until < 0 for stamp, pin, until in rows)):
                raise ValueError("bad snapshot")
            return [(fd, *meta) for fd,meta in zip(fds, rows)], paused
        except BaseException:
            _close(fds)
            raise

    def write(self, rows, paused, age=0, keep_pins=False):
        self.replace([(fd, t, pin, t + age if age and not (pin and keep_pins) else 0)
                      for fd, t, pin in rows], paused)

    def replace(self, rows, paused):
        metadata = [row[1:] for row in rows]
        header = json.dumps([paused, metadata], separators=(",",":")).encode()
        if len(rows) > MAX_ROWS or len(header) > MAX_HEADER:
            raise ValueError("oversized snapshot")
        socket.send_fds(self.sock, [header], [row[0] for row in rows])
        reply = self.sock.recv(8)
        if reply == b"reset":
            raise LockChanged()
        if reply != b"ok":
            raise ConnectionResetError("clipboard disconnected")


@contextlib.contextmanager
def lock_notifications():
    # Separate from data control: keep watching even while capture is paused
    # or while no shell is connected (update / crash / user restart).
    binary = os.environ.get("ANANTA_CLIPBOARD_HELPER")
    if not binary:
        yield None
        return
    with subprocess.Popen([binary, "--watch-lock"], stdout=subprocess.PIPE) as monitor:
        try:
            yield monitor.stdout.fileno()
        finally:
            monitor.terminate()


class Snapshot:
    """Only timestamps and flags are visible to the holder."""

    def __init__(self):
        self.rows = []
        self.paused = False

    def clear(self):
        _close(row[0] for row in self.rows)
        self.rows = []
        self.paused = False

    def replace(self, header, fds):
        try:
            paused, rows = json.loads(header)
            if (type(paused) is not bool or len(rows) != len(fds)
                    or any(type(t) is not int or t < 0 or type(pin) is not bool
                           or type(until) is not int or until < 0 for t, pin, until in rows)):
                raise ValueError("bad snapshot")
        except BaseException:
            _close(fds)
            raise
        self.clear()
        self.paused = paused
        self.rows = [(fd, *row) for fd, row in zip(fds, rows)]

    def expire(self):
        # Enforce deadlines even when the UI has been stopped for an update.
        now = time.time_ns() // 1_000_000
        keep, wait = [], None
        for row in self.rows:
            fd, stamp, _, until = row
            if until and not stamp <= now < until:
                os.close(fd)
                continue
            keep.append(row)
            if until:
                delay = min((until - now) / 1000, 86400)
                wait = delay if wait is None else min(wait, delay)
        self.rows = keep
        return wait

    def send(self, client):
        self.expire()
        metadata = [row[1:] for row in self.rows]
        header = json.dumps([self.paused, metadata], separators=(",",":")).encode()
        socket.send_fds(client, [header], [row[0] for row in self.rows])


def _hold(listener, lifetime, monitor):
    """An atomic set of descriptors. Never decode the copied bytes here."""
    path = Path(listener.getsockname())
    original = path.lstat()
    snapshot = Snapshot()
    client = None
    locked = False
    initial = monitor is not None
    try:
        while True:
            watching = [lifetime] if initial else [listener, lifetime] + ([client] if client else [])
            if monitor is not None:
                watching.append(monitor)
            ready, _, _ = select.select(watching, [], [], snapshot.expire())
            if not ready:
                continue
            if lifetime in ready:
                return
            if monitor in ready:
                initial = False
                event = os.read(monitor, 1)
                if event == b"N":
                    # Older compositors rely on the shell's login lock guard.
                    monitor = None
                elif event not in (b"L", b"U"):
                    return
                locked = event == b"L"
                if locked:
                    snapshot.clear()
                # Drop the previous reader, including an in-flight copy. A new
                # reader has to load again and cannot start while locked.
                if client:
                    with contextlib.suppress(OSError):
                        client.sendall(b"reset")
                    client.close()
                    client = None
                continue
            if listener in ready:
                peer, _ = listener.accept()
                if not _owned(peer):
                    peer.close()
                    continue
                if client:
                    client.close()
                client = peer
                client.settimeout(2)
                continue
            try:
                data, incoming = _receive(client)
                if data == b"forget":
                    _close(incoming)
                    snapshot.clear()
                    listener.close()
                    if os.path.samestat(original, path.lstat()):
                        path.unlink()
                    client.sendall(b"ok")
                    return
                if data == b"load":
                    _close(incoming)
                    if locked:
                        client.sendall(b"locked")
                    else:
                        snapshot.send(client)
                elif not locked and data.startswith(b"["):
                    snapshot.replace(data, incoming)
                    client.sendall(b"ok")
                else:
                    _close(incoming)
                    client.close()
                    client = None
            except (OSError, ValueError, TypeError, RecursionError):
                client.close()
                client = None
    finally:
        snapshot.clear()
        if client:
            client.close()
        with contextlib.suppress(FileNotFoundError):
            if os.path.samestat(original, path.lstat()):
                path.unlink()


if __name__ == "__main__":
    if len(sys.argv) != 3 or ctypes.CDLL(None).prctl(4, 0, 0, 0, 0):
        sys.exit(2)
    with socket.socket(fileno=int(sys.argv[1])) as listener, lock_notifications() as monitor:
        _hold(listener, int(sys.argv[2]), monitor)
