#!/usr/bin/env python3
"""Session sound backend for an explicitly opted-in Ananta desktop.

CLI contract:
    python3 -B session_sound.py EVENT --theme THEME --volume PERCENT [--file PATH]

EVENT: login|notification|volume|plug|unplug|timer|break|test
THEME: system|freedesktop|ocean|yaru|ananta
PERCENT: integer 1..100, mapped to pw-play --volume=0.01..1.00

Always prints exactly one JSON line:
    {"ok":bool,"reason":str,"source":"system"|"file"|"internal"|""}

Exit code is 0 only on ok=true. "source" never contains a path. Selection,
validation and gate failures report source ""; player-stage failures keep the
already selected source.

Security contract:
- Same preflight/identity gate as power_actions.py: reject MAFU_NESTED or
  WAYLAND_SOCKET (even empty), editor/lab roles and mixed/undeclared intent.
  Only Jay managed (JAY_SHELL_SESSION=1) or Hyprland attached with
  ANANTA_DESKTOP=1 passes preflight, then session_identity.identify(env) must
  confirm the same backend and role. The gate runs before any file, memfd or
  player I/O.
- Only /usr/bin/pw-play is executed, by absolute path, without shell, with a
  fixed argv, --volume mapped from PERCENT, a 6 s timeout and a minimal local
  PipeWire environment (fixed pipewire-0 remote). The only variable argument is
  /proc/self/fd/N for an already opened/validated file or sealed memfd, so the
  checked bytes are the played bytes.
- Theme lookup is limited to /usr/share/sounds/<theme>/stereo/<standard name>.
  Theme ananta and every missing or invalid system candidate use an original
  in-memory PCM motive (sine notes with a short ADSR envelope), written with
  wave/io to a memfd; nothing is written to disk.
- --file accepts only an absolute, symlink-free, regular local file of at most
  5 MiB with a valid RIFF/WAVE, Ogg Vorbis/Opus or FLAC signature and duration
  up to 10 s. URIs, symlinks and non-regular files are refused.

Reason codes: "", usage, blocked, unverified, unsafe, missing, too-large,
unsupported, invalid-file, too-long, timeout, unavailable, rejected, error.
"""
from __future__ import annotations

import errno
import io
import json
import math
import os
from pathlib import Path
import posixpath
import re
import stat
import struct
import subprocess
import sys
import wave
from typing import Callable, Mapping, Sequence

try:
    import fcntl
except ImportError:  # pragma: no cover - non-POSIX fallback
    fcntl = None

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import binaries  # noqa: E402
import session_identity  # noqa: E402

PW_PLAY = "/usr/bin/pw-play"
SYSTEM_SOUND_ROOT = "/usr/share/sounds"
MAX_FILE_BYTES = 5 * 1024 * 1024
MAX_DURATION = 10.0
PLAYER_TIMEOUT = 6.0
PIPEWIRE_REMOTE = "pipewire-0"

EVENTS = ("login", "notification", "volume", "plug", "unplug", "timer",
          "break", "test")
THEMES = ("system", "freedesktop", "ocean", "yaru", "ananta")
SOURCES = frozenset(("system", "file", "internal"))

# Standard sound-theme lookup. "system" follows the usual desktop default:
# freedesktop first, then ocean (the two themes shipped locally). Theme ananta
# never reads system files; it is always the original internal motives.
THEME_DIRS = {
    "system": ("freedesktop", "ocean"),
    "freedesktop": ("freedesktop",),
    "ocean": ("ocean",),
    "yaru": ("yaru",),
    "ananta": (),
}
EVENT_SOUNDS = {
    "login": ("service-login", "desktop-login"),
    "notification": ("message-new-instant", "message"),
    "volume": ("audio-volume-change",),
    "plug": ("power-plug", "device-added"),
    "unplug": ("power-unplug", "device-removed"),
    "timer": ("alarm-clock-elapsed", "bell"),
    "break": ("complete", "completion-success", "bell"),
    "test": ("bell", "audio-test-signal", "complete"),
}
SOUND_EXTENSIONS = (".oga", ".ogg", ".wav")

# Original motives: (frequency Hz, duration seconds) per note, played in order.
# Every note is a pure sine under a short ADSR envelope and starts/ends at 0.
MOTIVES = {
    "login": ((523.25, 0.11), (659.25, 0.11), (783.99, 0.20)),
    "notification": ((783.99, 0.09), (1046.50, 0.17)),
    "volume": ((880.00, 0.09),),
    "plug": ((587.33, 0.09), (880.00, 0.15)),
    "unplug": ((880.00, 0.09), (587.33, 0.16)),
    "timer": ((880.00, 0.10), (1046.50, 0.10), (1318.51, 0.22)),
    "break": ((659.25, 0.14), (523.25, 0.14), (392.00, 0.26)),
    "test": ((523.25, 0.10), (783.99, 0.18)),
}
SYNTH_RATE = 48000
MOTIVE_AMPLITUDE = 0.24

Runner = Callable[..., subprocess.CompletedProcess]


# ---------------------------------------------------------------------------
# Result vocabulary.
# ---------------------------------------------------------------------------

def _result(*, ok: bool = False, reason: str = "", source: str = "") -> dict:
    if not isinstance(reason, str):
        reason = "error"
    if source not in SOURCES:
        source = ""
    success = ok is True and reason == "" and source != ""
    if not success and reason == "":
        reason = "error"
    return {"ok": success, "reason": reason, "source": source}


def _success(source: str) -> dict:
    return _result(ok=True, reason="", source=source)


def _failure(reason: str, source: str = "") -> dict:
    return _result(ok=False, reason=reason, source=source)


# ---------------------------------------------------------------------------
# Session gate (same ports as power_actions.py). Nothing below _gate() does
# file, memfd or player I/O before it succeeds.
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
    if ((backend == 'hyprland' or (backend in ('niri', 'mangowc', 'labwc') and env.get('ANANTA_DAILY') == '1')) and role == "attached"
            and env.get("ANANTA_DESKTOP") == "1"
            and not env.get("JAY_SHELL_SESSION")):
        return "", backend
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
# Audio format inspection (pure bytes; never decodes or plays anything).
# ---------------------------------------------------------------------------

def _inspect_wav(data: bytes) -> tuple[str, str]:
    if len(data) < 12 or data[:4] != b"RIFF" or data[8:12] != b"WAVE":
        return "", "invalid-file"
    pos = 12
    fmt = None
    data_size = None
    while pos + 8 <= len(data):
        cid = bytes(data[pos:pos + 4])
        size = struct.unpack_from("<I", data, pos + 4)[0]
        body = pos + 8
        if body + size > len(data):
            return "", "invalid-file"
        if cid == b"fmt " and fmt is None:
            if size < 16:
                return "", "invalid-file"
            fmt = struct.unpack_from("<HHIIHH", data, body)
        elif cid == b"data" and data_size is None:
            data_size = size
        pos = body + size + (size & 1)
    if fmt is None or data_size is None:
        return "", "invalid-file"
    audio_format, channels, rate, byte_rate, align, bits = fmt
    if audio_format not in (1, 3, 0xFFFE):
        return "", "invalid-file"
    if not 1 <= channels <= 8 or not 1000 <= rate <= 384000:
        return "", "invalid-file"
    if bits not in (8, 16, 24, 32, 64):
        return "", "invalid-file"
    if audio_format == 3 and bits not in (32, 64):
        return "", "invalid-file"
    if audio_format == 1 and bits == 64:
        return "", "invalid-file"
    expected_align = channels * ((bits + 7) // 8)
    if align != expected_align:
        return "", "invalid-file"
    if byte_rate != rate * align:
        return "", "invalid-file"
    if data_size < align:
        return "", "invalid-file"
    frames = data_size // align
    duration = frames / rate
    if duration <= 0:
        return "", "invalid-file"
    if duration > MAX_DURATION:
        return "", "too-long"
    return "wav", ""


def _inspect_ogg(data: bytes) -> tuple[str, str]:
    n = len(data)
    if n < 27 or data[:4] != b"OggS" or data[4] != 0:
        return "", "invalid-file"
    pos = 0
    codec = ""
    rate = 0
    pre_skip = 0
    serial0 = None
    last_granule = None
    pages = 0
    while pos < n:
        if (pos + 27 > n or data[pos:pos + 4] != b"OggS"
                or data[pos + 4] != 0):
            return "", "invalid-file"
        header_type = data[pos + 5]
        granule = struct.unpack_from("<q", data, pos + 6)[0]
        serial = struct.unpack_from("<I", data, pos + 14)[0]
        segments = data[pos + 26]
        table_end = pos + 27 + segments
        if table_end > n:
            return "", "invalid-file"
        body_len = sum(data[pos + 27:table_end])
        body_end = table_end + body_len
        if body_end > n:
            return "", "invalid-file"
        if pages == 0:
            if not (header_type & 0x02) or body_len == 0:
                return "", "invalid-file"
            payload = bytes(data[table_end:body_end])
            if payload.startswith(b"\x01vorbis"):
                # identification header: type(1) "vorbis"(6) version(4)
                # channels(1) rate(4) bitrates(12) blocksize(1) framing(1)
                if len(payload) < 30:
                    return "", "invalid-file"
                codec = "vorbis"
                rate = struct.unpack_from("<I", payload, 12)[0]
                channels = payload[11]
                if not 1 <= channels <= 8 or not 1000 <= rate <= 384000:
                    return "", "invalid-file"
            elif payload.startswith(b"OpusHead"):
                # "OpusHead"(8) version(1) channels(1) pre-skip(2) ...
                if len(payload) < 19 or payload[8] & 0xF0 != 0:
                    return "", "invalid-file"
                codec = "opus"
                rate = 48000
                channels = payload[9]
                pre_skip = struct.unpack_from("<H", payload, 10)[0]
                if not 1 <= channels <= 8:
                    return "", "invalid-file"
            else:
                return "", "unsupported"
            serial0 = serial
        elif serial != serial0:
            return "", "invalid-file"
        if granule >= 0:
            last_granule = granule
        pages += 1
        pos = body_end
    if not codec or serial0 is None or last_granule is None:
        return "", "invalid-file"
    total = last_granule - pre_skip if codec == "opus" else last_granule
    if total <= 0:
        return "", "invalid-file"
    duration = total / rate
    if duration > MAX_DURATION:
        return "", "too-long"
    return "ogg", ""


def _inspect_flac(data: bytes) -> tuple[str, str]:
    n = len(data)
    if n < 42 or data[:4] != b"fLaC":
        return "", "invalid-file"
    pos = 4
    streaminfo = None
    last = False
    blocks = 0
    while not last:
        if pos + 4 > n:
            return "", "invalid-file"
        header = data[pos]
        last = bool(header & 0x80)
        block_type = header & 0x7F
        block_len = int.from_bytes(data[pos + 1:pos + 4], "big")
        pos += 4
        if block_type == 127 or pos + block_len > n:
            return "", "invalid-file"
        if block_type == 0:
            if streaminfo is not None or block_len != 34:
                return "", "invalid-file"
            streaminfo = bytes(data[pos:pos + 34])
        pos += block_len
        blocks += 1
        if blocks > 256:
            return "", "invalid-file"
    if streaminfo is None or pos >= n:
        return "", "invalid-file"
    packed = int.from_bytes(streaminfo[10:18], "big")
    rate = (packed >> 44) & 0xFFFFF
    channels = ((packed >> 41) & 0x7) + 1
    bits = ((packed >> 36) & 0x1F) + 1
    total = packed & ((1 << 36) - 1)
    if (not 1000 <= rate <= 655350 or not 1 <= channels <= 8
            or not 4 <= bits <= 32 or total <= 0):
        return "", "invalid-file"
    duration = total / rate
    if duration > MAX_DURATION:
        return "", "too-long"
    return "flac", ""


def _inspect_audio(data: object) -> tuple[str, str]:
    """Return (format, reason); reason is "" only for a valid short sound."""
    if not isinstance(data, (bytes, bytearray)) or len(data) < 4:
        return "", "unsupported"
    data = bytes(data)
    magic = data[:4]
    if magic == b"RIFF":
        return _inspect_wav(data)
    if magic == b"OggS":
        return _inspect_ogg(data)
    if magic == b"fLaC":
        return _inspect_flac(data)
    return "", "unsupported"


# ---------------------------------------------------------------------------
# Sound selection. Theme files come only from fixed system paths; user files
# are opened component by component with O_NOFOLLOW. The validated descriptor
# itself is what pw-play receives through /proc/self/fd/N.
# ---------------------------------------------------------------------------

def _validate_opened(fd: int) -> str:
    try:
        info = os.fstat(fd)
    except OSError:
        return "unsafe"
    if not stat.S_ISREG(info.st_mode):
        return "unsafe"
    if info.st_size > MAX_FILE_BYTES:
        return "too-large"
    if info.st_size <= 0:
        return "invalid-file"
    try:
        os.lseek(fd, 0, os.SEEK_SET)
        chunks: list[bytes] = []
        total = 0
        while True:
            chunk = os.read(fd, 65536)
            if not chunk:
                break
            total += len(chunk)
            if total > MAX_FILE_BYTES:
                return "too-large"
            chunks.append(chunk)
        data = b"".join(chunks)
        if not data:
            return "invalid-file"
        _, reason = _inspect_audio(data)
        if reason:
            return reason
        if os.lseek(fd, 0, os.SEEK_SET) != 0:
            return "error"
        return ""
    except OSError:
        return "error"


def _open_user_sound(path: str) -> tuple[int | None, str]:
    """Open a user sound without following symlinks in any component."""
    if type(path) is not str or not path or len(path) > 4096:
        return None, "unsafe"
    if not path.startswith("/") or "://" in path:
        return None, "unsafe"
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in path):
        return None, "unsafe"
    if path == "/" or posixpath.normpath(path) != path:
        return None, "unsafe"
    parts = path[1:].split("/")
    if any(part in ("", ".", "..") for part in parts):
        return None, "unsafe"

    dir_flags = os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC | os.O_NOFOLLOW
    file_flags = os.O_RDONLY | os.O_CLOEXEC | os.O_NOFOLLOW | os.O_NONBLOCK
    try:
        dir_fd = os.open("/", os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    except OSError:
        return None, "unavailable"
    fd = None
    reason = ""
    try:
        for part in parts[:-1]:
            try:
                nxt = os.open(part, dir_flags, dir_fd=dir_fd)
            except FileNotFoundError:
                reason = "missing"
                break
            except NotADirectoryError:
                # O_DIRECTORY|O_NOFOLLOW reports ENOTDIR for a symlink too;
                # inspect it without following to keep the refusal explicit.
                try:
                    leaf = os.stat(part, dir_fd=dir_fd, follow_symlinks=False)
                    reason = "unsafe" if stat.S_ISLNK(leaf.st_mode) else "missing"
                except OSError:
                    reason = "missing"
                break
            except OSError as exc:
                reason = "unsafe" if exc.errno == errno.ELOOP else "missing"
                break
            os.close(dir_fd)
            dir_fd = nxt
        if not reason:
            try:
                fd = os.open(parts[-1], file_flags, dir_fd=dir_fd)
            except FileNotFoundError:
                reason = "missing"
            except OSError as exc:
                if exc.errno in (errno.ELOOP, errno.EISDIR, errno.ENXIO,
                                 errno.ENOTDIR, errno.EACCES):
                    reason = "unsafe"
                else:
                    reason = "missing"
    finally:
        try:
            os.close(dir_fd)
        except OSError:
            pass
    if reason:
        return None, reason
    if fd is None:
        return None, "missing"
    check = _validate_opened(fd)
    if check:
        try:
            os.close(fd)
        except OSError:
            pass
        return None, check
    return fd, ""


def _system_candidates(theme: str, event: str):
    for theme_dir in THEME_DIRS.get(theme, ()):
        for name in EVENT_SOUNDS.get(event, ()):
            for extension in SOUND_EXTENSIONS:
                yield f"{theme_dir}/stereo/{name}{extension}"


def _find_system_sound(theme: str, event: str,
                       root: str | None = None) -> tuple[int | None, str]:
    base = SYSTEM_SOUND_ROOT if root is None else root
    if type(base) is not str or not base.startswith("/") or "\x00" in base:
        return None, ""
    real_base = os.path.realpath(base)
    prefix = real_base.rstrip("/") + "/"
    for relative in _system_candidates(theme, event):
        path = os.path.join(real_base, relative)
        try:
            resolved = os.path.realpath(path)
            if not resolved.startswith(prefix):
                continue
            fd = os.open(resolved, os.O_RDONLY | os.O_CLOEXEC | os.O_NONBLOCK)
        except OSError:
            continue
        if _validate_opened(fd) == "":
            return fd, ""
        try:
            os.close(fd)
        except OSError:
            pass
    return None, ""


# ---------------------------------------------------------------------------
# Original internal PCM synthesis: wave/io -> sealed memfd, never disk.
# ---------------------------------------------------------------------------

def _pcm_for_event(event: str, rate: int = SYNTH_RATE) -> list[int]:
    samples: list[int] = []
    for frequency, duration in MOTIVES[event]:
        count = max(2, int(round(duration * rate)))
        attack = min(0.008, duration * 0.10)
        decay = min(0.030, duration * 0.20)
        release = min(0.070, duration * 0.40)
        sustain = 0.55
        for index in range(count):
            t = index / rate
            if index == 0 or index == count - 1:
                envelope = 0.0
            elif t < attack:
                envelope = t / attack
            elif t < attack + decay:
                envelope = 1.0 - (1.0 - sustain) * (
                    (t - attack) / decay)
            elif t < duration - release:
                envelope = sustain
            else:
                envelope = sustain * max(
                    0.0, min(1.0, (duration - t) / release))
            value = (MOTIVE_AMPLITUDE * envelope
                     * math.sin(2.0 * math.pi * frequency * t))
            sample = int(round(value * 32767.0))
            samples.append(max(-32767, min(32767, sample)))
    return samples


def _wav_bytes(event: str) -> bytes:
    samples = _pcm_for_event(event)
    raw = struct.pack("<" + "h" * len(samples), *samples)
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as output:
        output.setnchannels(1)
        output.setsampwidth(2)
        output.setframerate(SYNTH_RATE)
        output.writeframes(raw)
    return buffer.getvalue()


def _memfd_from_bytes(data: bytes, name: str = "ananta-session-sound"
                      ) -> tuple[int | None, str]:
    flags = os.MFD_CLOEXEC | getattr(os, "MFD_ALLOW_SEALING", 0)
    try:
        fd = os.memfd_create(name, flags)
    except (AttributeError, OSError):
        return None, "unavailable"
    try:
        view = memoryview(data)
        while view:
            written = os.write(fd, view)
            if written <= 0:
                raise OSError("short-write")
            view = view[written:]
        if os.lseek(fd, 0, os.SEEK_SET) != 0:
            raise OSError("seek")
        if fcntl is not None and hasattr(fcntl, "F_ADD_SEALS"):
            seals = (getattr(fcntl, "F_SEAL_SEAL", 0)
                     | getattr(fcntl, "F_SEAL_SHRINK", 0)
                     | getattr(fcntl, "F_SEAL_GROW", 0)
                     | getattr(fcntl, "F_SEAL_WRITE", 0))
            try:
                fcntl.fcntl(fd, fcntl.F_ADD_SEALS, seals)
            except OSError:
                pass
    except OSError:
        try:
            os.close(fd)
        except OSError:
            pass
        return None, "unavailable"
    return fd, ""


def _synthesize(event: str) -> tuple[int | None, str]:
    try:
        data = _wav_bytes(event)
    except Exception:
        return None, "error"
    return _memfd_from_bytes(data)


# ---------------------------------------------------------------------------
# Fixed pw-play player.
# ---------------------------------------------------------------------------

def _child_env(env: Mapping[str, str]) -> dict[str, str] | None:
    """Build the minimal local PipeWire environment; inherit nothing else."""
    if not isinstance(env, Mapping):
        return None
    runtime = env.get("XDG_RUNTIME_DIR")
    if type(runtime) is not str or not runtime.startswith("/") or len(runtime) > 4096:
        return None
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in runtime):
        return None
    trusted_path = binaries.trusted_path()
    if not trusted_path:
        return None
    return {
        "PATH": trusted_path,
        "HOME": "/nonexistent",
        "LC_ALL": "C",
        "LANG": "C",
        "XDG_RUNTIME_DIR": runtime,
        "PIPEWIRE_RUNTIME_DIR": runtime,
        "PIPEWIRE_REMOTE": PIPEWIRE_REMOTE,
    }


def _volume_arg(volume: int) -> str:
    return f"{volume / 100:.2f}"


def _player_bin() -> str:
    if PW_PLAY != "/usr/bin/pw-play":
        return PW_PLAY
    for root in binaries.DEFAULT_ROOTS:
        candidate = os.path.join(root, "pw-play")
        if binaries.is_trusted(candidate, "pw-play"):
            return candidate
    return ""


def _command(player: str, volume: int, fd: int) -> list[str]:
    return [
        player,
        "--volume=" + _volume_arg(volume),
        f"/proc/self/fd/{fd}",
    ]


def _default_runner(cmd: list[str], *, timeout: float,
                    env: Mapping[str, str],
                    pass_fds: Sequence[int]) -> subprocess.CompletedProcess:
    return subprocess.run(
        cmd,
        shell=False,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        timeout=timeout,
        env=dict(env),
        check=False,
        pass_fds=tuple(pass_fds),
    )


def _play_fd(volume: int, fd: int, child_env: Mapping[str, str],
             runner: Runner) -> tuple[bool, str]:
    player = _player_bin()
    if not player:
        return False, "unavailable"
    cmd = _command(player, volume, fd)
    try:
        proc = runner(cmd, timeout=PLAYER_TIMEOUT, env=dict(child_env),
                      pass_fds=(fd,))
    except subprocess.TimeoutExpired:
        return False, "timeout"
    except (OSError, ValueError, subprocess.SubprocessError):
        return False, "unavailable"
    except Exception:
        return False, "error"
    if proc is None or type(getattr(proc, "returncode", None)) is not int:
        return False, "unavailable"
    if proc.returncode != 0:
        return False, "rejected"
    return True, ""


# ---------------------------------------------------------------------------
# Public API and CLI.
# ---------------------------------------------------------------------------

def _dispatch(event: str, theme: str, volume: int, path: str | None,
              env: Mapping[str, str], runner: Runner) -> dict:
    child_env = _child_env(env)
    if child_env is None:
        return _failure("blocked")
    fd = None
    origin = ""
    reason = ""
    if path is not None:
        origin = "file"
        fd, reason = _open_user_sound(path)
    elif theme != "ananta":
        origin = "system"
        fd, reason = _find_system_sound(theme, event)
    if fd is None and not reason:
        origin = "internal"
        fd, reason = _synthesize(event)
    if fd is None:
        return _failure(reason or "unavailable")
    try:
        ok, failure = _play_fd(volume, fd, child_env, runner)
    finally:
        try:
            os.close(fd)
        except OSError:
            pass
    if not ok:
        return _failure(failure, origin)
    return _success(origin)


def play(event: str, env: Mapping[str, str] | None = None, *,
         theme: str, volume: int, file: str | None = None,
         runner: Runner | None = None) -> dict:
    if type(event) is not str or event not in EVENTS:
        return _failure("usage")
    if type(theme) is not str or theme not in THEMES:
        return _failure("usage")
    if type(volume) is not int or not 1 <= volume <= 100:
        return _failure("usage")
    if file is not None and type(file) is not str:
        return _failure("usage")
    source = os.environ if env is None else env
    refused = _gate(source)
    if refused is not None:
        return refused
    return _dispatch(event, theme, volume, file, source,
                     _default_runner if runner is None else runner)


def _parse_argv(argv: Sequence[str]) -> tuple[str, str, int, str | None] | None:
    try:
        args = list(argv)
    except (TypeError, ValueError):
        return None
    if not args or len(args) > 7:
        return None
    if any(type(arg) is not str for arg in args):
        return None
    event = args[0]
    if event not in EVENTS:
        return None
    options: dict[str, str] = {}
    index = 1
    while index < len(args):
        flag = args[index]
        if flag not in ("--theme", "--volume", "--file") or flag in options:
            return None
        if index + 1 >= len(args):
            return None
        options[flag] = args[index + 1]
        index += 2
    if "--theme" not in options or "--volume" not in options:
        return None
    theme = options["--theme"]
    if theme not in THEMES:
        return None
    raw_volume = options["--volume"]
    if re.fullmatch(r"[0-9]{1,3}", raw_volume) is None:
        return None
    volume = int(raw_volume)
    if not 1 <= volume <= 100:
        return None
    return event, theme, volume, options.get("--file")


def execute(argv: Sequence[str], *, env: Mapping[str, str] | None = None,
            runner: Runner | None = None) -> dict:
    parsed = _parse_argv(argv)
    if parsed is None:
        return _failure("usage")
    event, theme, volume, file = parsed
    return play(event, env, theme=theme, volume=volume, file=file,
                runner=runner)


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
