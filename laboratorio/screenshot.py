#!/usr/bin/env python3
"""One explicit capture of a named Wayland output or a rectangle in global logical coordinates."""
from __future__ import annotations

import argparse
from datetime import datetime
import json
import os
from pathlib import Path
import re
import shutil
import stat
import struct
import subprocess
import sys
import tempfile

_HERE = str(Path(__file__).resolve().parent)
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
import binaries


IMAGE_FORMATS = ("png", "jpg", "webp")
MAGICK = "/usr/bin/magick"
_MAGICK_ENV = {"LC_ALL": "C", "PATH": binaries.trusted_path() or "/usr/bin:/bin", "HOME": "/nonexistent"}
FREEZE_PNG_LEVEL = 1
_SELECTION_LIMIT = 1024


def pictures(env) -> Path:
    home = Path(env["HOME"])
    folder = env.get("XDG_PICTURES_DIR", "")
    if not folder:
        path = Path(env.get("XDG_CONFIG_HOME") or home / ".config") / "user-dirs.dirs"
        try:
            raw = path.read_text(encoding="utf-8")
            match = re.search(r'^\s*XDG_PICTURES_DIR="([^"\n]*)"\s*$', raw, re.M)
            if match:
                folder = match[1]
        except (OSError, UnicodeError):
            pass
    if folder.startswith("$HOME/"):
        folder = str(home / folder[6:])
    if not folder.startswith("/") or Path(folder) == home:
        folder = home / ("Pictures" if (home / "Pictures").is_dir() else "Imagens")
    # A preview must never write to the real user's picture directory.
    if "MAFU_NESTED" in env and not Path(folder).resolve().is_relative_to(home.resolve()):
        folder = home / "Imagens"
    directory = Path(folder) / "Capturas de tela"
    if "MAFU_NESTED" in env and not directory.resolve().is_relative_to(home.resolve()):
        raise OSError("pasta de prévia inválida")
    return directory


def save_png(stream, directory: Path, extension: str = ".png") -> Path:
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    prefix = datetime.now().strftime("Ananta %Y-%m-%d %H-%M-%S")
    # Publish only the complete image. Repeated captures never overwrite each other.
    with tempfile.NamedTemporaryFile(dir=directory, prefix=".ananta-", mode="wb") as temp:
        stream.seek(0)
        shutil.copyfileobj(stream, temp)
        temp.flush()
        for index in range(1, 1001):
            dest = directory / (prefix + (f" ({index})" if index > 1 else "") + extension)
            try:
                os.link(temp.name, dest)
            except FileExistsError:
                continue
            return dest
    raise OSError("too many captures")


def _user_directory(directory, env) -> Path:
    """Accept only an existing, private, symlink-free directory owned by us."""
    if (type(directory) is not str or not directory or len(directory) > 4096
            or "\x00" in directory or not directory.startswith("/") or directory.startswith("//")
            or "//" in directory):
        raise ValueError("pasta inválida")
    if any(part in (".", "..") for part in directory.split("/")):
        raise ValueError("pasta inválida")
    path = Path(directory)
    if path == Path("/"):
        raise ValueError("pasta inválida")
    current = Path("/")
    info = None
    for part in path.parts[1:]:
        current = current / part
        info = os.lstat(current)
        if stat.S_ISLNK(info.st_mode) or not stat.S_ISDIR(info.st_mode):
            raise ValueError("pasta inválida")
    if info is None or info.st_uid != os.getuid() or info.st_mode & 0o022:
        raise PermissionError("pasta insegura")
    if not os.access(path, os.W_OK | os.X_OK):
        raise PermissionError("pasta sem permissão")
    if "MAFU_NESTED" in env:
        home = env.get("HOME", "")
        if type(home) is not str or not home.startswith("/") or "\x00" in home:
            raise ValueError("pasta de prévia inválida")
        try:
            inside = path.resolve().is_relative_to(Path(home).resolve())
        except (OSError, RuntimeError):
            inside = False
        if not inside:
            raise ValueError("pasta fora da prévia")
    return path


def _save_directory(env, directory) -> Path:
    return _user_directory(directory, env) if directory is not None else pictures(env)


def _magick():
    if MAGICK != "/usr/bin/magick":
        return ""
    return binaries.resolve("magick") or binaries.resolve("convert") or ""


def _validate_converted(stream, image_format):
    size = os.fstat(stream.fileno()).st_size
    stream.seek(0)
    head = stream.read(16)
    if size <= 0 or size > 128 * 1024 * 1024:
        raise OSError("conversão vazia ou grande demais")
    if image_format == "jpg":
        stream.seek(-2, os.SEEK_END)
        tail = stream.read(2)
        if len(head) < 3 or head[:3] != b"\xff\xd8\xff" or tail != b"\xff\xd9":
            raise OSError("JPEG inválido")
    elif image_format == "webp":
        if len(head) < 12 or head[:4] != b"RIFF" or head[8:12] != b"WEBP":
            raise OSError("WEBP inválido")
        declared = int.from_bytes(head[4:8], "little") + 8
        if declared < 12 or declared > size:
            raise OSError("WEBP incompleto")
    else:
        raise ValueError("formato")
    stream.seek(0)


def _convert(stream, converted, image_format, quality, run):
    binary = _magick()
    if not binary or image_format not in ("jpg", "webp"):
        raise OSError("conversor indisponível")
    command = [binary, "-limit", "memory", "256MiB", "-limit", "map", "512MiB",
               "-limit", "time", "8", "-limit", "disk", "0", "-regard-warnings",
               "png:-", "-strip", "-quality", str(quality), image_format + ":-"]
    stream.seek(0)
    converted.seek(0)
    converted.truncate()
    run(command, env=dict(_MAGICK_ENV), stdin=stream, stdout=converted,
        stderr=subprocess.DEVNULL, timeout=10, check=True)
    _validate_converted(converted, image_format)
    converted.seek(0)


def result(reason="", path="", copied=False, width=0, height=0):
    return dict(ok=bool(path or copied), reason=reason, path=str(path), copied=copied,
                width=width, height=height)


def _tool(env, key, expected):
    path = env.get(key, "")
    return path if binaries.is_trusted(path, expected) else ""


def dimensions(stream):
    """Reject incomplete or implausibly large output even on a successful exit."""
    stream.seek(0)
    header = stream.read(24)
    if not header.startswith(b"\x89PNG\r\n\x1a\n\0\0\0\rIHDR") or len(header) != 24:
        raise OSError("PNG inválido")
    width, height = struct.unpack(">II", header[16:24])
    stream.seek(-12, os.SEEK_END)
    if (not width or not height or width * height > 160_000_000
            or stream.read(12) != b"\0\0\0\0IEND\xaeB\x60\x82"):
        raise OSError("PNG incompleto")
    stream.seek(0)
    return width, height


def _embedded(stream, env, output, size, region, run):
    """The one window made by --janela. Never address a parent compositor."""
    root = Path(env["XDG_RUNTIME_DIR"])
    binary = Path(env["ANANTA_PREVIEW_JAY"])
    if (env.get("MAFU_NESTED") != "1" or env.get("ANANTA_HARDWARE") or
            not binary.is_absolute() or not binary.is_file() or not os.access(binary, os.X_OK)
            or not root.is_absolute() or root.is_symlink() or not root.name.startswith("mafu-")
            or root.stat().st_uid != os.getuid() or root.stat().st_mode & 0o077
            or env.get("HOME") != str(root / "home") or not re.fullmatch(r"EmbeddedWindow-\d+", output)
            or not re.fullmatch(r"wayland-\d+", env["WAYLAND_DISPLAY"])
            or not (root / env["WAYLAND_DISPLAY"]).is_socket() or not size or len(size) != 2
            or any(type(n) is not int or not 0 < n <= 32768 for n in size)
            or size[0] * size[1] > 80_000_000):
        raise OSError("saída da prévia inválida")
    # The shell runs on a tagged socket. Jay's own command uses its control
    # socket in this same mkdtemp directory. Refuse ambiguous sessions.
    sockets = [p for p in root.glob("wayland-*.jay") if re.fullmatch(r"wayland-\d+\.jay", p.name)
               and not p.is_symlink() and p.is_socket()]
    if len(sockets) != 1:
        raise OSError("prévia indisponível")
    if region is not None:
        x, y, w, h = region
        if min(x, y) < 0 or x + w > size[0] or y + h > size[1] or env.get("ANANTA_PREVIEW_CROP") != "1":
            raise OSError("recorte inválido")
    preview = dict(env, WAYLAND_DISPLAY=sockets[0].stem)
    run([str(binary), "screenshot", "--format", "png", "/proc/self/fd/1"], env=preview,
        stdin=subprocess.DEVNULL, stdout=stream, stderr=subprocess.DEVNULL, timeout=6, check=True)
    if dimensions(stream) != tuple(size):
        raise OSError("a janela mudou de tamanho")
    if region is not None:
        # Retain neither the full image nor the crop on disk for a copy-only request.
        ffmpeg_bin = binaries.resolve("ffmpeg")
        if not ffmpeg_bin:
            raise OSError("ffmpeg indisponível")
        with os.fdopen(os.memfd_create("ananta-crop", os.MFD_CLOEXEC), "w+b") as cropped:
            run([ffmpeg_bin, "-v", "error", "-nostdin", "-threads", "1",
                 "-filter_threads", "1", "-f", "png_pipe", "-i", "pipe:0",
                 "-vf", f"crop={w}:{h}:{x}:{y}", "-frames:v", "1", "-c:v", "png",
                 "-compression_level", "3", "-threads", "1", "-f", "image2pipe", "pipe:1"],
                env=env, stdin=stream, stdout=cropped, stderr=subprocess.DEVNULL, timeout=6, check=True)
            if dimensions(cropped) != (w, h):
                raise OSError("dimensões do recorte inválidas")
            stream.seek(0)
            stream.truncate()
            shutil.copyfileobj(cropped, stream)


def _preview(stream, outgoing, event="preview"):
    """Offer the child-owned memory file only for the duration of this request."""
    width, height = dimensions(stream)
    if width * height > 40_000_000 or max(width, height) > 32767:
        raise ValueError("size")
    print(json.dumps({"event": event, "source": f"/proc/{os.getpid()}/fd/{stream.fileno()}",
                      "width": width, "height": height}), file=outgoing, flush=True)
    return width, height


def _strict_object(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError("answer")
        obj[key] = value
    return obj


def _reject_constant(_value):
    raise ValueError("answer")


def _frozen_selection(stream, incoming=None, outgoing=None):
    """Offer the full frozen frame once and read one strict crop selection."""
    width, height = _preview(stream, sys.stdout if outgoing is None else outgoing, "frozen")
    reader = sys.stdin.buffer if incoming is None else incoming
    raw = reader.readline(_SELECTION_LIMIT + 1)
    if not raw:
        raise EOFError("cancelled")
    if len(raw) > _SELECTION_LIMIT:
        raise ValueError("answer")
    if not raw.endswith(b"\n"):
        raise EOFError("cancelled")
    reply = json.loads(raw.decode("utf-8"), object_pairs_hook=_strict_object,
                       parse_constant=_reject_constant)
    if not isinstance(reply, dict) or set(reply) != {"region"}:
        raise ValueError("answer")
    region = reply["region"]
    if (not isinstance(region, list) or len(region) != 4
            or any(type(value) is not int for value in region)):
        raise ValueError("answer")
    x, y, w, h = region
    if x < 0 or y < 0 or w < 1 or h < 1 or x + w > width or y + h > height:
        raise ValueError("answer")
    return x, y, w, h


def sample_only(stream, incoming=None, outgoing=None):
    """The color picker cannot save a screenshot or put a full image on the clipboard."""
    _preview(stream, sys.stdout if outgoing is None else outgoing)
    reader = sys.stdin.buffer if incoming is None else incoming
    return reader.readline(7) == b"close\n"


def review(stream, edited, incoming=None, outgoing=None):
    """Offer only our in-memory image. No filename or external command in replies."""
    _preview(stream, sys.stdout if outgoing is None else outgoing)
    incoming = sys.stdin.buffer if incoming is None else incoming
    # One answer. EOF, an invalid reply, or a cancelled review publishes nothing.
    raw=incoming.readline(4*1024*1024+1)
    if len(raw)>4*1024*1024 or not raw.endswith(b"\n"):
        raise ValueError("answer")
    reply=json.loads(raw.decode("utf-8"))
    if not isinstance(reply,dict) or set(reply)!={"operations"}:
        raise ValueError("answer")
    if reply["operations"]==[]:
        stream.seek(0)
        shutil.copyfileobj(stream,edited)
        edited.seek(0)
    else:
        from capture_ink import render
        render(stream,edited,reply["operations"])


def _deliver(stream, edit, destination, env, run, copier, format, quality, directory):
    if edit:
        try:
            with os.fdopen(os.memfd_create("ananta-edited", os.MFD_CLOEXEC), "w+b") as edited:
                review(stream, edited)
                return publish(edited, destination, env, run, copier, format, quality, directory)
        except (OSError, ValueError, ImportError, AttributeError, RecursionError):
            return result("review")
    return publish(stream, destination, env, run, copier, format, quality, directory)


def capture(output: str, region=None, *, destination="both", cursor=False, env=None, run=None,
            preview_size=None, edit=False, sample=False, format="png", quality=90, directory=None,
            freeze=False):
    if sample and (edit or cursor or region is not None):
        return result("invalid")
    if freeze and (sample or region is not None):
        return result("invalid")
    if format not in IMAGE_FORMATS or type(quality) is not int or not 1 <= quality <= 100:
        return result("invalid")
    env = os.environ if env is None else env
    run = subprocess.run if run is None else run
    if not env.get("WAYLAND_DISPLAY") or "WAYLAND_SOCKET" in env:
        return result("preview")
    if env.get("ANANTA_SESSION_BACKEND") in ("hyprland", "mangowc", "labwc"):
        if (env.get("JAY_SHELL_SESSION") or env.get("ANANTA_DESKTOP")!="1" or
                env.get("ANANTA_SESSION_ROLE")!="attached" or "MAFU_NESTED" in env or env.get("ANANTA_PREVIEW_JAY")):
            return result("preview")
        from session_identity import identify
        evidence=identify(env)
        if not evidence["identityValid"] or evidence["backend"]!=env["ANANTA_SESSION_BACKEND"] or evidence["role"]!="attached":
            return result("preview")
    elif env.get("JAY_SHELL_SESSION") != "1" or env.get("ANANTA_SESSION_BACKEND","jay")!="jay":
        return result("preview")
    if "MAFU_NESTED" in env and ("/" in env["WAYLAND_DISPLAY"] or "WAYLAND_SOCKET" in env
                                 or not env.get("XDG_RUNTIME_DIR", "").startswith("/")):
        return result("preview")
    grim = _tool(env, "ANANTA_GRIM", "grim")
    copier = _tool(env, "ANANTA_WL_COPY", "wl-copy")
    embedded = bool(env.get("ANANTA_PREVIEW_JAY"))
    if (embedded and (cursor or env.get("MAFU_NESTED") != "1")) or (not embedded and not grim) or (
            not sample and destination == "copy" and not copier):
        return result("unavailable")
    if (destination not in ("save", "copy", "both") or
            not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.:-]{0,127}", output)):
        return result("invalid")
    if directory is not None:
        try:
            _user_directory(directory, env)
        except (OSError, ValueError, PermissionError):
            return result("invalid")
    # Freezing uses the fastest PNG compression level to return the frame sooner.
    command = [grim, "-t", "png", "-l", str(FREEZE_PNG_LEVEL if freeze else 3)]
    if cursor:
        command.append("-c")
    if region is None:
        command += ["-o", output]
    else:
        if (len(region) != 4 or any(type(v) is not int or abs(v) > 131072 for v in region)
                or min(region[2:]) < 1 or max(region[2:]) > 32768 or region[2] * region[3] > 80_000_000):
            return result("invalid")
        x, y, w, h = region
        command += ["-g", f"{x},{y} {w}x{h}"]
    try:
        fd = os.memfd_create("ananta-capture", os.MFD_CLOEXEC)
    except OSError:
        return result("unavailable")
    # Clipboard-only captures never need a temporary PNG on disk.
    with os.fdopen(fd, "w+b") as stream:
        try:
            if embedded:
                _embedded(stream, env, output, preview_size, region, run)
            else:
                run([*command, "-"], env=env, stdin=subprocess.DEVNULL, stdout=stream,
                    stderr=subprocess.DEVNULL, timeout=12, check=True)
            width, height = dimensions(stream)
        except (OSError, subprocess.SubprocessError):
            return result("capture")
        if sample:
            try:
                if sample_only(stream):
                    return dict(result(width=width, height=height), ok=True)
            except (OSError, ValueError):
                pass
            return result("cancelled")
        if freeze:
            if width * height > 40_000_000 or max(width, height) > 32767:
                return result("capture")
            try:
                x, y, w, h = _frozen_selection(stream)
            except (EOFError, OSError):
                return result("cancelled")
            except ValueError:
                return result("invalid")
            try:
                crop_fd = os.memfd_create("ananta-crop", os.MFD_CLOEXEC)
            except OSError:
                return result("capture")
            with os.fdopen(crop_fd, "w+b") as cropped:
                try:
                    from capture_ink import render
                    render(stream, cropped, [dict(kind="crop", color="#000000", width=1,
                                                  x=x, y=y, x2=x + w - 1, y2=y + h - 1)])
                    # A review can stay open indefinitely. Keep only its crop.
                    stream.close()
                    if dimensions(cropped) != (w, h):
                        raise OSError("crop")
                    cropped.seek(0)
                except (OSError, ValueError, ImportError, AttributeError, RecursionError):
                    return result("capture")
                return _deliver(cropped, edit, destination, env, run, copier, format, quality, directory)
        return _deliver(stream, edit, destination, env, run, copier, format, quality, directory)


def publish(stream, destination, env, run, copier, image_format="png", quality=90, directory=None):
    width,height=dimensions(stream)
    path, copied, reason = "", False, ""
    if destination != "copy":
        try:
            folder = _save_directory(env, directory)
        except (OSError, KeyError, ValueError):
            reason = "save"
        else:
            if image_format == "png":
                try:
                    path = save_png(stream, folder)
                except (OSError, KeyError):
                    reason = "save"
            else:
                try:
                    fd = os.memfd_create("ananta-format", os.MFD_CLOEXEC)
                except OSError:
                    reason = "format"
                else:
                    with os.fdopen(fd, "w+b") as converted:
                        try:
                            _convert(stream, converted, image_format, quality, run)
                        except (OSError, subprocess.SubprocessError, ValueError):
                            reason = "format"
                        else:
                            try:
                                path = save_png(converted, folder, "." + image_format)
                            except OSError:
                                reason = "save"
    if destination != "save":
        if copier:
            try:
                stream.seek(0)
                run([copier, "--type", "image/png"], env=env, stdin=stream, stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL, timeout=5, check=True)
                copied = True
            except (OSError, subprocess.SubprocessError):
                pass
        if not copied and reason != "format":
            reason = "copy" if path or destination == "copy" else "capture"
    return result(reason, path, copied, width, height)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("output")
    parser.add_argument("--region", type=int, nargs=4)
    parser.add_argument("--preview-size", type=int, nargs=2)
    parser.add_argument("--destination", choices=["save", "copy", "both"], default="both")
    presentation = parser.add_mutually_exclusive_group()
    presentation.add_argument("--edit", action="store_true")
    presentation.add_argument("--sample", action="store_true")
    parser.add_argument("--freeze", action="store_true")
    parser.add_argument("--cursor", action="store_true")
    parser.add_argument("--format", default="png")
    parser.add_argument("--quality", type=int, default=90)
    parser.add_argument("--directory", default=None)
    args = parser.parse_args()
    options = dict(destination=args.destination, cursor=args.cursor, preview_size=args.preview_size,
                   edit=args.edit, sample=args.sample, format=args.format, quality=args.quality,
                   directory=args.directory)
    if args.freeze:
        options["freeze"] = True
    response = capture(args.output, args.region, **options)
    print(json.dumps(response, ensure_ascii=False))
    return 0 if response["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
