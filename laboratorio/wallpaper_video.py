#!/usr/bin/env python3
"""Bounded, cached optimisation of an explicit local wallpaper video.

Usage:
    python3 -B wallpaper_video.py prepare ABSOLUTE_VIDEO low|balanced|high

Prints exactly one JSON line:
    {"ok": true, "path": "/abs/cache/file.mp4", "cached": false}
    {"ok": false, "error": "..."}

The source is validated with the same symlink/container allowlist as every
other local film. Compatible MP4s within the selected budget play directly.
Larger videos are cached as bounded H.264 with one optional stereo AAC track.
Mute and volume are playback settings and never invalidate the cache.
"""
from __future__ import annotations

import fcntl
from fractions import Fraction
import hashlib
import json
import math
import os
from pathlib import Path
import signal
import stat
import subprocess
import sys
import tempfile

_HERE = str(Path(__file__).resolve().parent)
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
import binaries
import local_video

VERSION = "ananta-wallpaper-video-3"
QUALITY = {
    "low": {"max_width": 960, "max_height": 540, "fps": 24, "crf": 27, "preset": "veryfast"},
    "balanced": {"max_width": 1280, "max_height": 720, "fps": 30, "crf": 24, "preset": "veryfast"},
    "high": {"max_width": 1920, "max_height": 1080, "fps": 30, "crf": 20, "preset": "veryfast"},
}
MAX_CACHE_FILES = 8
MAX_CACHE_BYTES = 512 * 1024 * 1024
TIMEOUT_SECONDS = 300


class Failure(Exception):
    pass


def cache_folder(env):
    base_raw = env.get("XDG_CACHE_HOME") or ""
    if not base_raw:
        home = env.get("HOME") or ""
        if not home:
            raise Failure("cache")
        base_raw = home + "/.cache"
    base = Path(base_raw)
    if not base.is_absolute():
        raise Failure("cache")
    parent = base / "ananta"
    folder = parent / "wallpapers"
    try:
        base.mkdir(parents=True, mode=0o700, exist_ok=True)
    except OSError:
        raise Failure("cache") from None
    for item in (parent, folder):
        try:
            item.mkdir(mode=0o700, exist_ok=True)
        except OSError:
            raise Failure("cache") from None
        try:
            info = item.lstat()
        except OSError:
            raise Failure("cache") from None
        if (stat.S_ISLNK(info.st_mode) or not stat.S_ISDIR(info.st_mode)
                or info.st_uid != os.getuid() or info.st_mode & 0o022):
            raise Failure("cache")
        if stat.S_IMODE(info.st_mode) & 0o077:
            try:
                item.chmod(0o700)
            except OSError:
                raise Failure("cache") from None
    return folder


def cached_file(path):
    try:
        info = path.lstat()
    except OSError:
        return False
    return (stat.S_ISREG(info.st_mode) and not stat.S_ISLNK(info.st_mode)
            and info.st_uid == os.getuid() and info.st_size >= 12
            and local_video.allowed(str(path)))


def prune(folder, keep):
    entries = []
    try:
        for item in folder.iterdir():
            if item.suffix != ".mp4" or item == keep:
                continue
            try:
                info = item.lstat()
            except OSError:
                continue
            if stat.S_ISREG(info.st_mode) and not stat.S_ISLNK(info.st_mode) and info.st_uid == os.getuid():
                entries.append((info.st_mtime_ns, info.st_size, item))
    except OSError:
        return
    entries.sort(reverse=True)
    total = 0
    try:
        total = keep.stat().st_size
    except OSError:
        pass
    count = 1
    for _, size, item in entries:
        if count < MAX_CACHE_FILES and total + size <= MAX_CACHE_BYTES:
            count += 1
            total += size
            continue
        try:
            item.unlink()
        except OSError:
            pass


def media_env():
    return {"PATH": binaries.trusted_path() or "/usr/bin:/bin",
            "LC_ALL": "C", "LANG": "C", "HOME": "/nonexistent"}


def probe_streams(source):
    probe = binaries.resolve("ffprobe")
    if not probe:
        return []
    try:
        raw = subprocess.check_output([
            probe, "-v", "error", "-protocol_whitelist", "file", "-show_entries",
            "stream=codec_type,codec_name,width,height,pix_fmt,color_space,avg_frame_rate,r_frame_rate,channels,duration"
            ":stream_disposition=attached_pic:stream_side_data=rotation",
            "-of", "json", source,
        ], stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=media_env(), timeout=4)
        streams = json.loads(raw)["streams"]
        return streams if isinstance(streams, list) and all(isinstance(s, dict) for s in streams) else []
    except (OSError, subprocess.SubprocessError, KeyError, ValueError, TypeError):
        return []


def playback_route(source, spec, streams):
    """Only skip conversion when both the nominal and average rates fit."""
    try:
        video, = [s for s in streams if s["codec_type"] == "video"]
        audio = [s for s in streams if s["codec_type"] == "audio"]
        w, h = video["width"], video["height"]
        if (w <= 0 or h <= 0 or video.get("pix_fmt") != "yuv420p"
                or video.get("color_space", "bt709") != "bt709"
                or video.get("disposition", {}).get("attached_pic")
                or any(s.get("rotation") for s in video.get("side_data_list", []))):
            return "cpu"
        if (source.lower().endswith((".mp4", ".m4v")) and video["codec_name"] == "h264"
                and w <= spec["max_width"] and h <= spec["max_height"]
                and all(0 < Fraction(video[k]) <= spec["fps"] for k in ("avg_frame_rate", "r_frame_rate"))
                and len(audio) <= 1 and len(streams) == 1 + len(audio)
                and all(a["codec_name"] == "aac" and 0 < a["channels"] <= 2 for a in audio)):
            return "direct"
        # Avoid driver setup for small clips. Keep SD matrix conversion on
        # the CPU, where the output matrix is explicit on every FFmpeg build.
        if (w >= 1280 and h >= 720 and video["codec_name"] in ("h264", "hevc", "vp9", "av1")
                and Path("/dev/dri/renderD128").is_char_device()):
            return "vaapi"
    except (OSError, KeyError, ValueError, TypeError, ZeroDivisionError):
        pass
    return "cpu"


def audio_options(streams):
    """Keep the video clock authoritative without an infinite silence source."""
    def duration(track):
        try:
            value = float(track.get("duration", 0))
            return value if math.isfinite(value) and value > 0 else 0
        except (TypeError, ValueError):
            return 0

    audio = next((s for s in streams if s.get("codec_type") == "audio"), {})
    video = next((s for s in streams if s.get("codec_type") == "video"), {})
    if streams and not audio:
        return ["-an"]
    seconds = duration(video)
    if (seconds and audio.get("codec_name") == "aac" and audio.get("channels") in (1, 2)
            and abs(duration(audio) - seconds) <= .05):
        return ["-c:a", "copy"]
    options = ["-c:a", "aac", "-b:a", "128k", "-ac", "2", "-ar", "48000"]
    # Unknown duration (e.g. WebM) must still reach natural EOF. Unbounded
    # apad with -shortest can keep encoding silence after the last frame.
    if seconds:
        options += ["-af", f"atrim=duration={seconds:.6f}"]
    return options


def encode(source, folder, final, spec, route, streams):
    ffmpeg = binaries.resolve("ffmpeg")
    if not ffmpeg:
        raise Failure("ffmpeg")
    work = Path(tempfile.mkdtemp(prefix=".work-", dir=folder))
    output = work / "wallpaper.mp4"
    # Use the same YUV matrix for small and large cache entries. Convert the
    # values and signal the matrix so switching sizes cannot reinterpret SD
    # samples using the previous HD video's coefficients.
    scale = ("scale=w='min(iw,%d)':h='min(ih,%d)':force_original_aspect_ratio=decrease:"
             "force_divisible_by=2:out_color_matrix=bt709:out_range=tv"
             % (spec["max_width"], spec["max_height"]))
    # Discard surplus frames before scaling. Limit the source decoder too:
    # the -threads after -i only applies to the encoder. A deep lookahead
    # queue otherwise keeps dozens of 1080p frames alive during preparation.
    video_filter = "fps=min(source_fps\\,%d),%s,format=yuv420p" % (spec["fps"], scale)
    common = [ffmpeg, "-nostdin", "-hide_banner", "-loglevel", "error", "-y",
              "-filter_threads", "1", "-threads", "1", "-protocol_whitelist", "file"]
    tracks = ["-i", source, "-map", "0:v:0", "-map", "0:a:0?", "-sn", "-dn"] + audio_options(streams)
    tail = ["-movflags", "+faststart", "-threads", "2", str(output)]
    commands = []
    if route == "vaapi":
        hw_filter = "fps=min(source_fps\\,%d),%s:format=nv12" % (spec["fps"], scale.replace("scale=", "scale_vaapi="))
        commands.append(("vaapi", common + ["-hwaccel", "vaapi", "-hwaccel_device", "/dev/dri/renderD128",
                        "-hwaccel_output_format", "vaapi"] + tracks + ["-vf", hw_filter, "-c:v", "h264_vaapi",
                        "-rc_mode", "CQP", "-qp", str(spec["crf"])] + tail))
    commands.append(("cpu", common + tracks + [
        "-vf", video_filter, "-c:v", "libx264", "-preset", spec["preset"],
        "-x264-params", "rc-lookahead=6:sync-lookahead=0",
        "-crf", str(spec["crf"]), "-pix_fmt", "yuv420p", "-colorspace", "bt709"] + tail))
    child_env = media_env()
    child = None
    cancelled = False

    def stop(_signum, _frame):
        nonlocal cancelled
        cancelled = True
        if child is not None and child.poll() is None:
            child.terminate()

    previous = {}
    for sig in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        previous[sig] = signal.signal(sig, stop)
    try:
        for backend, command in commands:
            if cancelled:
                raise Failure("cancelled")
            try:
                child = subprocess.Popen(
                    command, cwd=work, env=child_env, stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
                if cancelled:
                    child.terminate()
                child.wait(timeout=TIMEOUT_SECONDS)
            except OSError:
                raise Failure("ffmpeg") from None
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()
                raise Failure("timeout") from None
            if not cancelled and child.returncode == 0 and cached_file(output):
                break
        else:
            raise Failure("encode")
        os.chmod(output, 0o600)
        os.replace(output, final)
    finally:
        for sig, handler in previous.items():
            signal.signal(sig, handler)
        try:
            if output.exists():
                output.unlink()
            work.rmdir()
        except OSError:
            pass
    prune(folder, final)
    return backend


def prepare(source, quality, env=None):
    if not isinstance(source, str) or not isinstance(quality, str) or quality not in QUALITY:
        raise Failure("input")
    if not local_video.allowed(source):
        raise Failure("source")
    env = os.environ if env is None else env
    try:
        info = os.stat(source, follow_symlinks=False)
    except OSError:
        raise Failure("source") from None
    if not stat.S_ISREG(info.st_mode):
        raise Failure("source")
    folder = cache_folder(env)
    identity = "\0".join((VERSION, quality, source, str(info.st_size),
                          str(info.st_mtime_ns), str(info.st_ino)))
    digest = hashlib.sha256(identity.encode("utf-8", "surrogateescape")).hexdigest()
    final = folder / (digest + ".mp4")
    lock_path = folder / (digest + ".lock")
    flags = os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW | os.O_CLOEXEC
    try:
        lock_fd = os.open(lock_path, flags, 0o600)
    except OSError:
        raise Failure("cache") from None
    with os.fdopen(lock_fd, "r+b") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if cached_file(final):
            try:
                os.utime(final, None)
            except OSError:
                pass
            return {"ok": True, "path": str(final), "cached": True}
        spec = QUALITY[quality]
        streams = probe_streams(source)
        route = playback_route(source, spec, streams)
        if route == "direct":
            return {"ok": True, "path": source, "cached": False, "route": route}
        backend = encode(source, folder, final, spec, route, streams)
        return {"ok": True, "path": str(final), "cached": False, "route": backend}


def main(argv):
    try:
        if len(argv) != 4 or argv[1] != "prepare":
            raise Failure("input")
        result = prepare(argv[2], argv[3])
        print(json.dumps(result, ensure_ascii=False), flush=True)
        return 0
    except Failure as error:
        print(json.dumps({"ok": False, "error": str(error)}, ensure_ascii=False), flush=True)
        return 1
    except Exception:
        print(json.dumps({"ok": False, "error": "internal"}, ensure_ascii=False), flush=True)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
