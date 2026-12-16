"""Ananta clipboard. Only the opt-in Wayland reader sees data-control.

The UI receives text and small, metadata-free thumbnails. Original images
stay in memory until deletion, screen lock or logout. Pausing tears down the
reader without losing the items the user explicitly chose to keep.
"""
from __future__ import annotations

import asyncio
import base64
from collections import OrderedDict
import contextlib
import ctypes
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys

_HERE = str(Path(__file__).resolve().parent)
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
import binaries
import clip_session
from convert_image import tipo_do_cabecalho
from screenshot import _tool, dimensions


MAX_IMAGE = 16 * 1024 * 1024
MAX_TOTAL = 32 * 1024 * 1024
MAX_IMAGES = 8
MAX_PIXELS = 24_000_000
FORMATS = {
    "image/png": ("PNG", "png_pipe", "png"),
    "image/jpeg": ("JPEG", "jpeg_pipe", "mjpeg"),
    "image/webp": ("WEBP", "webp_pipe", "webp"),
}


def emit(event, **fields):
    print(json.dumps(dict(event=event, **fields), ensure_ascii=False, separators=(",", ":")), flush=True)


def supported(env):
    return bool(_tool(env, "ANANTA_WL_COPY", "wl-copy") and
                binaries.resolve("ffmpeg") and binaries.resolve("ffprobe"))


def thumbnail(mime, blob):
    """Decode exactly one raster frame from stdin, without resolving file names."""
    if not 0 < len(blob) <= MAX_IMAGE or mime not in FORMATS:
        raise ValueError("format")
    kind, demuxer, codec = FORMATS[mime]
    if tipo_do_cabecalho(blob[:64]) != kind:
        raise ValueError("signature")
    if kind == "PNG":
        width, height = dimensions(io.BytesIO(blob))
    else:
        if kind == "WEBP" and int.from_bytes(blob[4:8], "little") + 8 != len(blob):
            raise ValueError("incomplete")
        if kind == "JPEG" and not blob.rstrip(b"\0\r\n \t").endswith(b"\xff\xd9"):
            raise ValueError("incomplete")
        output = decode("ffprobe", blob, demuxer, [
            "-select_streams", "v:0", "-show_entries", "stream=width,height", "-of", "csv=p=0",
        ])
        width, height = map(int, output.strip().split(b","))
    if min(width, height) < 1 or max(width, height) > 16384 or width * height > MAX_PIXELS:
        raise OverflowError("pixels")
    # Keep transparency and EXIF orientation in the preview. Never pass the
    # original (including profiles, comments and location) through to Qt.
    reduced = decode("ffmpeg", blob, demuxer, [
        "-map", "0:v:0", "-map_metadata", "-1", "-an", "-sn", "-dn", "-frames:v", "1",
        "-vf", "scale=w='min(iw,600)':h='min(ih,390)':force_original_aspect_ratio=decrease:flags=area,setsar=1",
        "-c:v", "libwebp", "-quality", "90", "-compression_level", "3", "-threads", "1",
        "-f", "image2pipe", "pipe:1",
    ], codec)
    if tipo_do_cabecalho(reduced[:12]) != "WEBP" or len(reduced) > 512 * 1024:
        raise ValueError("preview")
    return {"width": width, "height": height, "size": len(blob), "mime": mime,
            "preview": "data:image/webp;base64," + base64.b64encode(reduced).decode("ascii")}


def decode(tool, blob, demuxer, output, codec=None):
    if tool not in ("ffmpeg", "ffprobe"):
        raise ValueError("tool")
    binary = binaries.resolve(tool)
    if not binary:
        raise FileNotFoundError(tool)
    cmd = [binary, "-v", "error", "-max_alloc", "134217728",
           "-protocol_whitelist", "pipe", "-max_pixels", str(MAX_PIXELS), "-threads", "1",
           "-f", demuxer]
    if codec:
        cmd += ["-nostdin", "-xerror", "-filter_threads", "1", "-err_detect", "crccheck+explode", "-c:v", codec]
    return subprocess.run(cmd + ["-i", "pipe:0", *output], input=blob, check=True,
                          stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                          timeout=3, env={"LC_ALL": "C", "PATH": binaries.trusted_path() or "/usr/bin:/bin"}).stdout


class Originals:
    """Ordered by last copy. Both total bytes and entry count are bounded."""
    def __init__(self, channel=None):
        self.items = OrderedDict()
        self.pins = set()
        self.channel = channel
        self.serial = 0
        self.pending = OrderedDict()
        self.saved = {}

    def close(self):
        for fd in self.saved.values():
            os.close(fd)
        self.saved.clear()
        self.pending.clear()
        if self.channel:
            self.channel.close()
            self.channel = None

    def offer(self, row):
        self.serial += 1
        if self.channel:
            self.pending[self.serial] = row
            while len(self.pending) > clip_session.MAX_ROWS:
                self.pending.popitem(last=False)
        return self.serial

    def commit(self, rows, paused, age=0, keep_pins=False, seen=0):
        """QML acknowledges only accepted items, never sends their content back."""
        if not self.channel:
            return
        if not isinstance(rows, list) or len(rows)>clip_session.MAX_ROWS or type(paused) is not bool:
            raise ValueError("metadata")
        live = {}
        for serial, stamp, pinned in rows:
            if (type(serial) is not int or type(stamp) is not int or stamp < 0
                    or type(pinned) is not bool or serial in live):
                raise ValueError("metadata")
            if serial not in self.saved:
                row = self.pending.pop(serial, None)
                if not row:
                    continue
                key = row.get("key")
                if key and key not in self.items:
                    continue
                blob = self.items[key][1] if key else b""
                fd = clip_session.seal(row, blob)
                self.saved[serial] = fd
                # Map the shared pages instead of holding a second image copy.
                if key:
                    self.items[key] = (row["mime"], clip_session.image(fd, len(blob)))
            live[serial] = (self.saved[serial], stamp, pinned)
        for serial in self.saved.keys() - live.keys():
            os.close(self.saved.pop(serial))
        # A full set of pins may reject a new copy. Discard that pending
        # payload as soon as the UI has processed its token.
        while self.pending and next(iter(self.pending)) <= seen:
            self.pending.popitem(last=False)
        self.channel.write(list(live.values()), paused, age, keep_pins)

    def resume(self, images):
        paused = False
        if self.channel:
            rows, paused = self.channel.read()
            if rows is None:
                emit("locked")
                return
            accepted = []
            for fd, stamp, pinned, until in rows:
                try:
                    row, blob = clip_session.unpack(fd, MAX_IMAGE if images else 0)
                    if row.get("event") == "image" and blob is not None:
                        if (len(self.items) >= MAX_IMAGES or sum(len(r[1]) for r in self.items.values())+len(blob)>MAX_TOTAL
                                or row["mime"] not in FORMATS or hashlib.sha256(blob).hexdigest()!=row["key"]):
                            raise ValueError("image")
                        self.items[row["key"]] = (row["mime"],blob)
                        self.pin(row["key"],pinned)
                    elif row.get("event")!="text" or not isinstance(row.get("text"),str) or blob is not None:
                        raise ValueError("text")
                except (OSError, ValueError, KeyError, TypeError):
                    os.close(fd)
                    continue
                self.serial += 1
                self.saved[self.serial] = fd
                accepted.append((fd,stamp,pinned,until))
                emit(row.pop("event"),**row,token=self.serial,saved=True,time=stamp,pinned=pinned)
            # The UI lists the newest copies first. Evict the oldest unpinned image first.
            self.items = OrderedDict(reversed(self.items.items()))
            if len(accepted)!=len(rows):
                self.channel.replace(accepted,paused)
        emit("resumed",paused=paused,volatile=bool(self.channel))

    def pin(self,key,value):
        if key in self.items and value:
            self.pins.add(key)
        else:
            self.pins.discard(key)

    def forget(self,key):
        self.pins.discard(key)
        self.items.pop(key,None)

    def remember(self, mime, blob, preview):
        if mime not in FORMATS or not 0 < len(blob) <= MAX_IMAGE:
            raise ValueError("format")
        key = hashlib.sha256(blob).hexdigest()
        self.items[key] = (mime, blob)
        self.items.move_to_end(key)
        dropped = []
        while len(self.items) > MAX_IMAGES or sum(len(b) for _, b in self.items.values()) > MAX_TOTAL:
            victim=next((k for k in self.items if k not in self.pins),next(iter(self.items)))
            self.forget(victim)
            dropped.append(victim)
        return dict(preview, key=key, dropped=dropped)

    def copy(self, key, env):
        binary = _tool(env, "ANANTA_WL_COPY", "wl-copy")
        if not binary or key not in self.items:
            return False
        mime, blob = self.items[key]
        try:
            with os.fdopen(os.memfd_create("ananta-copy", os.MFD_CLOEXEC), "w+b") as stream:
                stream.write(blob)
                stream.seek(0)
                subprocess.run([binary, "--type", mime], check=True, timeout=4, env=env,
                               stdin=stream, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return True
        except (OSError, subprocess.SubprocessError):
            return False


async def accept(stream, cache, epoch, images):
    # Binary transfers have an exact length and never pass through a JSON
    # parser, a line splitter or the QML engine.
    line = await stream.readline()
    if not line:
        raise EOFError
    data = json.loads(line)
    event = data["event"]
    if event == "ready":
        emit("ready", epoch=epoch, images=images)
    elif event == "text":
        emit("text", epoch=epoch, text=data["text"], token=cache.offer(data))
    elif event == "too-large" and images:
        emit("too-large", epoch=epoch)
    elif event == "image" and images and 0 < data["size"] <= MAX_IMAGE:
        blob = await stream.readexactly(data["size"])
        mime = data["mime"]
        try:
            preview = await asyncio.to_thread(thumbnail, mime, blob)
        except OverflowError:
            emit("too-large", epoch=epoch)
        except (OSError, ValueError, subprocess.SubprocessError):
            emit("invalid", epoch=epoch)
        else:
            row = cache.remember(mime, blob, preview)
            dropped = row.pop("dropped")
            emit("image", epoch=epoch, **row, dropped=dropped, token=cache.offer(dict(event="image",**row)))
    else:
        raise ValueError("unexpected frame")


async def watch(binary, cache, epoch, images):
    try:
        child = await asyncio.create_subprocess_exec(
            binary, *(["--images"] if images else []), stdin=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL, stdout=subprocess.PIPE, limit=512 * 1024)
        try:
            while True:
                await accept(child.stdout, cache, epoch, images)
        finally:
            if child.returncode is None:
                with contextlib.suppress(ProcessLookupError):
                    child.kill()
            # Drain any partial large frame to release the subprocess pipes.
            await child.communicate()
    except (EOFError, OSError, ValueError, KeyError, asyncio.IncompleteReadError):
        emit("failed", epoch=epoch)


async def stop(task):
    if task:
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task


async def run(binary, channel=None):
    control = asyncio.StreamReader(limit=8192)
    pipe, _ = await asyncio.get_running_loop().connect_read_pipe(
        lambda: asyncio.StreamReaderProtocol(control), sys.stdin.buffer)
    cache = Originals(channel)
    if channel:
        # Only a lock transition warrants automatic reconnection. A second
        # shell taking ownership must not start a pair of competing agents.
        loop, task = asyncio.get_running_loop(), asyncio.current_task()
        def revoked():
            loop.remove_reader(channel.sock)
            task.cancel()
        loop.add_reader(channel.sock, revoked)
    images = sys.argv[1:] == ["--images"] and supported(os.environ)
    reader = None
    try:
        async for command in control:
            op, _, value = command.decode("ascii").strip().partition(" ")
            if op == "resume":
                cache.resume(images)
            elif op == "keep":
                cache.commit(*json.loads(value))
            elif op in ("listen", "pause", "clear"):
                await stop(reader)
                reader = None
                cache.pending.clear()
                if op == "clear":
                    cache.items.clear()
                    cache.pins.clear()
                    cache.commit([], value == "paused")
                if op == "listen":
                    reader = asyncio.create_task(watch(binary, cache, int(value), images))
            elif op == "remove":
                cache.forget(value)
            elif op in ("pin","unpin"):
                cache.pin(value,op=="pin")
            elif op == "copy":
                ok = await asyncio.to_thread(cache.copy, value, os.environ)
                emit("copied", key=value, ok=ok)
    except asyncio.CancelledError:
        if channel and channel.sock.recv(8) == b"reset":
            raise clip_session.LockChanged() from None
        raise ConnectionResetError("clipboard reader replaced") from None
    finally:
        if channel:
            asyncio.get_running_loop().remove_reader(channel.sock)
        await stop(reader)
        cache.items.clear()
        cache.close()
        pipe.close()


def reader_path(env):
    if "WAYLAND_SOCKET" in env:
        return ""
    if env.get("ANANTA_SESSION_BACKEND")=="hyprland":
        # Only build the reader after the user has opted in on this device.
        if ("MAFU_NESTED" in env or env.get("ANANTA_SESSION_ROLE")!="attached" or
                env.get("ANANTA_DESKTOP")!="1" or env.get("JAY_SHELL_SESSION")):
            return ""
        from session_identity import identify
        identity=identify(env)
        if not (identity["identityValid"] and identity["role"]=="attached" and identity["backend"]=="hyprland"):
            return ""
        from pathlib import Path
        import session_tools
        try:
            path=str(session_tools.build("clipboard",Path(env["XDG_RUNTIME_DIR"])))
        except (KeyError,OSError,ValueError,subprocess.SubprocessError):
            return ""
        if identify(env)!=identity:
            return ""
        env["ANANTA_CLIPBOARD_HELPER"]=path
        return path
    if env.get("JAY_SHELL_SESSION")=="1" and env.get("ANANTA_SESSION_BACKEND","jay")=="jay":
        return env.get("ANANTA_CLIPBOARD_HELPER","")
    return ""


if __name__ == "__main__":
    if sys.argv[1:] == ["--clear-session"]:
        info = clip_session.endpoint(os.environ)
        if not info:
            raise SystemExit(1)
        clip_session.forget(info[0])
        raise SystemExit(0)
    path = reader_path(os.environ)
    if not os.path.isabs(path):
        raise SystemExit(2)
    if ctypes.CDLL(None).prctl(4, 0, 0, 0, 0):  # PR_SET_DUMPABLE
        raise SystemExit(2)
    try:
        asyncio.run(run(path, clip_session.attach(os.environ)))
    except clip_session.LockChanged:
        raise SystemExit(75) from None
    except (OSError, ValueError):
        raise SystemExit(1) from None
