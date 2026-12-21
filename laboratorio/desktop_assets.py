"""Local, opt-in wallpaper cache for the four desktop layout studies."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from urllib.request import urlopen

CACHE = (Path(os.environ["JAY_PREVIEW_GALLERY"]).parent if os.environ.get("JAY_PREVIEW_GALLERY")
         else Path(os.environ.get("XDG_CACHE_HOME") or Path.home()/".cache")/"mafu-shell") / "desktops"
ASSETS = {
    "plasma": (
        "plasma.png", 1589354, "5b79c0b7883d4ffd51d46f4b77e6efc25f26916fb745e3de5d04d73c5e87866a",
        "https://raw.githubusercontent.com/KDE/breeze/v6.0.5/wallpapers/Next/contents/images/2560x1440.png"),
    "windows": (
        "windows.jpg", 1602752, "a37491a5e479e191cfe547b484426037455ce8aacff7ab15f91925330c24864f",
        "https://raw.githubusercontent.com/bartekl1/windows-ui-assets/main/Wallpapers/Windows%2011/Desktop/Windows/img0.jpg"),
    "macos": (
        "macos.jpg", 2746049, "33cee4866db3362d3154e509399ab28fb007f8c927c19816f6a55f4741f1c731",
        "https://raw.githubusercontent.com/LAYTAT/macOS-Wallpapers/main/14-Sonoma-Light.jpg"),
    "ubuntu": (
        "ubuntu.png", 5871771, "75e190117dd5f5fa1dc5f51dd06b4d48624144266fccda945a9634b4165ffdbc",
        "https://archive.ubuntu.com/ubuntu/pool/main/u/ubuntu-wallpapers/ubuntu-wallpapers_24.04.2_all.deb")
}
NOBLE = (9456574, "092f4cdcbb1c0c0bfa03c7f2b31d7a1863b8c36e4ee9efcb522b4a7332f78eba")
ALIASES = {"windows81": "windows"}


def valid(data: bytes, size: int, digest: str) -> bool:
    return len(data) == size and hashlib.sha256(data).hexdigest() == digest


def catalog(cache: Path = CACHE) -> dict:
    result = {}
    for key, (name, size, digest, _) in ASSETS.items():
        path = cache / name
        if (not path.is_symlink() and path.is_file() and path.stat().st_size == size
                and valid(path.read_bytes(), size, digest)):
            result[key] = str(path.absolute())
    return result


def install(key: str, cache: Path = CACHE) -> None:
    key = ALIASES.get(key, key)
    name, size, digest, url = ASSETS[key]
    if key in catalog(cache):
        return
    cache.mkdir(mode=0o700, parents=True, exist_ok=True)
    with urlopen(url, timeout=30) as response:
        data = response.read((NOBLE[0] if key == "ubuntu" else size) + 1)
    if key == "ubuntu":
        if not valid(data, *NOBLE):
            raise ValueError("Pacote diferente da versão esperada")
        # Extract only the public image from the pinned Canonical archive.
        def extract_ar_tar(blob: bytes, member: str) -> bytes:
            """Fallback for hosts without bsdtar: GNU ar + tar --zstd."""
            with tempfile.TemporaryDirectory(prefix="ananta-unpack-") as directory:
                archive = Path(directory) / ("package.deb" if member == "data.tar.zst" else "data.tar.zst")
                archive.write_bytes(blob)
                if member == "data.tar.zst":
                    command = ["ar", "p", str(archive), member]
                else:
                    command = ["tar", "--zstd", "-xOf", str(archive), member]
                return subprocess.run(command, capture_output=True, check=True, timeout=12).stdout

        def extract(blob: bytes, member: str) -> bytes:
            try:
                return subprocess.run(["bsdtar", "-xOf", "-", member], input=blob,
                                      capture_output=True, check=True, timeout=12).stdout
            except FileNotFoundError:
                return extract_ar_tar(blob, member)
        data = extract(extract(data, "data.tar.zst"), "./usr/share/backgrounds/warty-final-ubuntu.png")
    if not valid(data, size, digest):
        raise ValueError("Papel de parede inválido")
    temp = None
    try:
        with tempfile.NamedTemporaryFile(dir=cache, delete=False) as dest:
            temp = Path(dest.name)
            dest.write(data)
        temp.replace(cache / name)
    finally:
        if temp:
            temp.unlink(missing_ok=True)


def existing_images(names: list[str]) -> list[str]:
    """Only stat local candidates. Qt still confirms decoding before application."""
    images = []
    for name in dict.fromkeys(names):
        path = Path(name)
        if not path.is_absolute() or path.suffix.lower() not in {".jpg", ".jpeg", ".webp", ".png", ".avif", ".bmp"}:
            continue
        try:
            if path.is_file() and path.stat().st_size and os.access(path, os.R_OK):
                images.append(name)
        except (ValueError, OSError):
            continue  # A recent image may have moved since the last login.
    return images


def main(args: list[str]) -> int:
    try:
        checking = args[:1] == ["--local"]
        if args and not checking:
            install(args[0])
        result = {"ok": True, "files": catalog(), "error": ""}
        if checking:
            result["local"] = existing_images(args[1:])
    except (OSError, KeyError, ValueError, subprocess.SubprocessError):
        result = {"ok": False, "files": {},
                  "error": "Não consegui obter o fundo. Desative ‘Incluir fundo’ para usar só o layout."}
    print(json.dumps(result, ensure_ascii=False))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
