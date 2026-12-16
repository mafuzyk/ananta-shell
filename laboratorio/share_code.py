"""Render one explicitly selected text as a QR code. No files or networking."""
import base64
import json
from pathlib import Path
import subprocess
import sys
import struct
import zlib

_HERE = str(Path(__file__).resolve().parent)
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
import binaries


def _png(matrix: bytes) -> bytes:
    # qrencode's PNG backend is optional. Its ASCII mode uses two characters
    # per module. Retain the quiet zone and produce an integer-scale bitmap.
    rows = matrix.splitlines()
    side = len(rows)
    if not 29 <= side <= 185 or (side-29) % 4:
        return b""
    width = side * 4
    raw = bytearray()
    for line in rows:
        if len(line) != side*2 or line[::2] != line[1::2] or line.strip(b"# "):
            return b""
        pixels = line.replace(b"#", b"\0\0").replace(b" ", b"\xff\xff")
        raw.extend((b"\0" + pixels)*4)

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, width, 8, 0, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


def process(stream, run=subprocess.run):
    line = stream.readline(16385)
    try:
        value = json.loads(line) if len(line) <= 16384 else None
        if not isinstance(value, str) or not value.strip() or "\0" in value:
            return {"ok": False, "reason": "invalid"}
        payload = value.encode("utf-8")
    except (UnicodeError, ValueError, RecursionError):
        return {"ok": False, "reason": "invalid"}
    if len(payload) > 1536:
        return {"ok": False, "reason": "large"}
    qrencode_bin = binaries.resolve("qrencode")
    if not qrencode_bin:
        return {"ok": False, "reason": "unavailable"}
    try:
        tool = run([qrencode_bin, "-8", "-t", "ASCII", "-s", "1", "-m", "4", "-l", "M", "-o", "-"],
                   env={"LC_ALL": "C"}, input=payload, stdout=subprocess.PIPE,
                   stderr=subprocess.DEVNULL, timeout=3)
        png = _png(tool.stdout)
        if tool.returncode == 0 and len(png) <= 256 * 1024 and png.startswith(b"\x89PNG\r\n\x1a\n"):
            return {"ok": True, "image": base64.b64encode(png).decode("ascii")}
    except (OSError, subprocess.SubprocessError):
        pass
    return {"ok": False, "reason": "unavailable"}


if __name__ == "__main__":
    print(json.dumps(process(sys.stdin.buffer), separators=(",", ":")))

