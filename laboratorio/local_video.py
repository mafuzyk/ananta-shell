"""Bounded preflight of an explicitly selected local movie before Qt sees a URL."""
import os
import stat
import sys

FORMATS = {"mp4", "m4v", "mov", "mkv", "webm", "ogv"}


def allowed(path):
    if not isinstance(path, str) or not path.startswith("/") or len(path) > 4096 or "\\" in path:
        return False
    parts = path.split("/")[1:]
    kind = parts[-1].rpartition(".")[2].lower()
    if (kind not in FORMATS or any(p in ("", ".", "..") for p in parts)
            or any(ord(c) < 32 or ord(c) == 127 for c in path)):
        return False
    fd = None
    try:
        flags = os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK
        fd = os.open("/", os.O_DIRECTORY | flags)
        for part in parts[:-1]:
            parent, fd = fd, os.open(part, os.O_DIRECTORY | flags, dir_fd=fd)
            os.close(parent)
        if not stat.S_ISREG(os.stat(parts[-1], dir_fd=fd, follow_symlinks=False).st_mode):
            return False
        parent, fd = fd, os.open(parts[-1], os.O_RDONLY | flags, dir_fd=fd)
        os.close(parent)
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_size < 12:
            return False
        head = os.read(fd, 4096)
        if kind in ("mp4", "m4v", "mov"):
            size = int.from_bytes(head[:4], "big")
            types = (b"ftyp", b"moov", b"mdat", b"wide") if kind == "mov" else (b"ftyp",)
            return 8 <= size <= info.st_size and head[4:8] in types
        if kind == "ogv":
            return head.startswith(b"OggS\0") and b"\x80theora" in head
        return head.startswith(b"\x1aE\xdf\xa3") and (b"webm" in head[:256] or b"matroska" in head[:256])
    except (OSError, ValueError):
        return False
    finally:
        if fd is not None:
            os.close(fd)


if __name__ == "__main__":
    sys.exit(0 if len(sys.argv) == 2 and allowed(sys.argv[1]) else 1)

