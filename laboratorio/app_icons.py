#!/usr/bin/env python3
"""Resolve freedesktop application icons as files, without Qt's shared QIcon cache."""
from configparser import ConfigParser, Error
import json
import os
import platform
import re
from pathlib import Path
import sys


def themes():
    config = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home()/".config")
    for path, section, name in (("kdeglobals","Icons","Theme"),
                                ("gtk-4.0/settings.ini","Settings","gtk-icon-theme-name"),
                                ("gtk-3.0/settings.ini","Settings","gtk-icon-theme-name")):
        cfg = ConfigParser(interpolation=None, strict=False)
        try:
            cfg.read(config/path)
            value = cfg.get(section, name, fallback="").strip().strip('"')
            if value and "/" not in value and value not in (".", ".."):
                yield value
        except (OSError, Error, UnicodeError):
            continue
    yield from ("hicolor", "breeze", "Adwaita", "AdwaitaLegacy")


DEFAULT_DATA_DIRS = "/usr/local/share:/usr/share"
BACKGROUND_FALLBACKS = (
    Path("/usr/local/share/backgrounds"),
    Path("/usr/share/backgrounds"),
)
WALLPAPER_SUFFIXES = (".png", ".jpg", ".jpeg", ".webp", ".avif", ".bmp")
MAX_BACKGROUND_ENTRIES = 1024


def data_dirs():
    """Absolute XDG_DATA_DIRS entries (default /usr/local/share:/usr/share)."""
    raw = os.environ.get("XDG_DATA_DIRS") or DEFAULT_DATA_DIRS
    roots = []
    for part in raw.split(":"):
        if not part or "\x00" in part or not os.path.isabs(part):
            continue
        path = Path(part)
        if path not in roots:
            roots.append(path)
    return roots


def background_dirs():
    """System wallpaper roots: XDG_DATA_DIRS then the distro defaults."""
    roots = []
    for base in data_dirs():
        candidate = base / "backgrounds"
        if candidate not in roots:
            roots.append(candidate)
    for candidate in BACKGROUND_FALLBACKS:
        if candidate not in roots:
            roots.append(candidate)
    return roots


def directories():
    data = [Path(os.environ.get("XDG_DATA_HOME") or Path.home()/".local/share")]
    data.extend(data_dirs())
    icons = [Path.home()/".icons"] + [p/"icons" for p in data]
    sizes = ("scalable","96x96","128x128","64x64","48x48","256x256","512x512","32x32","symbolic")
    paths = [size+"/apps" for size in sizes] + ["apps/"+s for s in ("scalable","96","64","48","32","22")]
    paths += ["preferences/32", "preferences/48", "32x32/preferences", "scalable/preferences"]
    for theme in dict.fromkeys(themes()):
        for base in icons:
            root = base/theme
            if root.is_dir():
                for path in paths:
                    if (root/path).is_dir():
                        yield root/path
    yield from icons
    yield from (p/"pixmaps" for p in data)


def resolve(names, dirs):
    todo = {name for name in names if isinstance(name,str) and name and "/" not in name and len(name)<230}
    found = {}
    for folder in dirs:
        if not todo:
            break
        try:
            files = set(os.listdir(folder))
        except OSError:
            continue
        for key in tuple(todo):
            for filename in (key+".svg",key+".png",key+".webp",key+".xpm",key):
                if filename in files and (folder/filename).is_file():
                    found[key] = str(folder/filename)
                    todo.remove(key)
                    break
    return found


def _background_roots(backgrounds):
    if backgrounds is None:
        return background_dirs()
    if isinstance(backgrounds, (str, os.PathLike)):
        return [Path(backgrounds)]
    try:
        items = list(backgrounds)
    except TypeError:
        return [Path(backgrounds)]
    return [Path(item) for item in items
            if isinstance(item, (str, os.PathLike))]


def _first_wallpaper(folder):
    """Return the first readable-looking wallpaper path in a bounded scan."""
    if not folder.is_dir():
        return ""
    queue = [(folder, 0)]
    examined = 0
    while queue:
        current, depth = queue.pop(0)
        try:
            with os.scandir(current) as iterator:
                entries = sorted(iterator, key=lambda entry: entry.name.lower())
        except OSError:
            continue
        for entry in entries:
            examined += 1
            if examined > MAX_BACKGROUND_ENTRIES:
                return ""
            try:
                if entry.is_file() and entry.name.lower().endswith(WALLPAPER_SUFFIXES):
                    return str(Path(entry.path))
                if depth < 2 and entry.is_dir():
                    queue.append((Path(entry.path), depth + 1))
            except OSError:
                continue
    return ""


def system_info(folders, release=None, backgrounds=None):
    """Use the OS vendor's own icon, or leave the generic desktop glyph visible."""
    if release is None:
        try:
            release = platform.freedesktop_os_release()
        except (OSError, UnicodeError, ValueError):
            release = {}
    name = release.get("NAME") or "Linux"
    pretty = release.get("PRETTY_NAME") or name
    distro = release.get("ID", "").lower()
    if not re.fullmatch(r"[a-z][a-z0-9_-]{0,62}", distro):
        distro = "linux"
    logos = [release.get("LOGO", ""), distro + "-logo-dark", distro + "-logo",
             "distributor-logo-" + distro, "distributor-logo", distro]
    names = [s for s in logos if re.fullmatch(r"[a-zA-Z][a-zA-Z0-9._-]{0,150}",s)]
    mapping = resolve(names, folders)
    icon = next((mapping[name] for name in names if name in mapping), "")
    roots = _background_roots(backgrounds)
    folder = None
    for root in roots:
        try:
            candidate = root / distro
            if candidate.is_dir():
                folder = candidate
                break
        except OSError:
            continue
    if folder is None:
        for root in roots:
            try:
                if root.is_dir():
                    folder = root
                    break
            except OSError:
                continue
    info = {"name":name, "pretty":pretty, "logo":icon,
            "backgrounds":str(folder) if folder is not None else ""}
    if folder is not None:
        wallpaper = _first_wallpaper(folder)
        if wallpaper:
            info["defaultWallpaper"] = wallpaper
    return info


if __name__ == "__main__":
    folders = list(directories())
    desktop = sys.argv[1:2] == ["--desktop"]
    names = sys.argv[2:] if desktop else sys.argv[1:]
    icons = resolve(names, folders)
    data = {"icons":icons, "system":system_info(folders)} if desktop else icons
    print(json.dumps(data, ensure_ascii=False))
