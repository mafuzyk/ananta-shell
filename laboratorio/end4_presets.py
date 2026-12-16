#!/usr/bin/env python3
"""Leitor somente-leitura dos presets locais do end4-pC.

Uso:
    python3 -B end4_presets.py [PASTA_DE_PRESETS]

Sem argumento, usa ``~/.cache/quickshell/presets``.  A saída é uma única
linha JSON (um array) e contém apenas os campos consumidos pela interface.
Nenhum preset é alterado ou executado.
"""

from __future__ import annotations

import json
import math
import os
import re
import struct
import sys
from pathlib import Path

DEFAULT_DIR = Path.home() / ".cache" / "quickshell" / "presets"
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp", ".avif", ".jxl"}
MAX_JSON_BYTES = 2 * 1024 * 1024
PNG_SIG = b"\x89PNG\r\n\x1a\n"
FALLBACK_SIZE = (1920, 1080)
HEX_COLOR = re.compile(r"^#[0-9a-fA-F]{6}$")
WIDGET_KEYS = (
    "clock",
    "calendar",
    "media",
    "weather",
    "userCard",
    "resources",
    "timers",
    "visualizer",
    "worldClock", "customImage", "images", "notes", "todo",
)


def _dict(value) -> dict:
    return value if isinstance(value, dict) else {}


def _bool(value) -> bool:
    return value if isinstance(value, bool) else False


def _int(value) -> int:
    return value if isinstance(value, int) and not isinstance(value, bool) else 0


def _str(value) -> str:
    return value if isinstance(value, str) else ""


def _float(value, default: float = 0.0) -> float:
    if type(value) in {int, float} and math.isfinite(value):
        return float(value)
    return default


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def _color(value) -> str:
    return value if isinstance(value, str) and HEX_COLOR.fullmatch(value) else ""


def _corner_style(value) -> int:
    number = _int(value)
    return number if 0 <= number <= 6 else 0


def _rounding(value) -> int:
    if value is None:
        return 2
    number = _int(value)
    return number if 0 <= number <= 2 else 0


def _polarity(data: dict, appearance: dict, palette: dict) -> str:
    meta = _dict(data.get("_presetMeta"))
    for candidate in (
        palette.get("polarity"),
        palette.get("mode"),
        appearance.get("polarity"),
        appearance.get("mode"),
        appearance.get("tone"),
        data.get("polarity"),
        data.get("mode"),
        meta.get("mode"),
        meta.get("polarity"),
    ):
        if isinstance(candidate, str) and candidate.strip().lower() in {"light", "dark"}:
            return candidate.strip().lower()
    return "dark"


def _inside(path: Path, root: Path) -> Path | None:
    """Resolve um arquivo regular, rejeitando symlinks que saiam de root."""
    try:
        if not path.is_file():
            return None
        real = path.resolve(strict=True)
        if real == root or root in real.parents:
            return real
    except (OSError, RuntimeError):
        pass
    return None


def _load_json(path: Path, root: Path) -> dict | None:
    try:
        real = path.resolve(strict=True)
        if real.parent != root or not real.is_file() or real.stat().st_size > MAX_JSON_BYTES:
            return None
        with real.open("rb") as stream:
            raw = stream.read(MAX_JSON_BYTES + 1)
        if len(raw) > MAX_JSON_BYTES:
            return None
        value = json.loads(raw.decode("utf-8-sig"))
    except (OSError, UnicodeDecodeError, ValueError, RecursionError, RuntimeError):
        return None
    return value if isinstance(value, dict) else None


def _image(value, presets: Path, assets: Path, stem: str) -> str | None:
    """Acha o wallpaper local, remapeando assets/<id>/<basename> se preciso."""
    if not isinstance(value, str) or not value:
        return None
    name = os.path.basename(value.replace("\\", "/"))
    if not name or Path(name).suffix.lower() not in IMAGE_EXTS:
        return None

    local = _inside(assets / stem / name, assets)
    if local is not None:
        return str(local)

    original = Path(value)
    if not original.is_absolute():
        original = presets / original
    found = _inside(original, assets)
    return str(found) if found is not None else None


def _png_size(path: Path) -> tuple[int, int]:
    try:
        with path.open("rb") as stream:
            head = stream.read(24)
        if len(head) == 24 and head[:8] == PNG_SIG and head[12:16] == b"IHDR":
            width, height = struct.unpack(">II", head[16:24])
            if 0 < width <= 20000 and 0 < height <= 20000:
                return width, height
    except OSError:
        pass
    return FALLBACK_SIZE


def _preview(assets: Path, stem: str) -> tuple[str, int, int]:
    path = _inside(assets / stem / "preview.png", assets)
    if path is None:
        return "", *FALLBACK_SIZE
    width, height = _png_size(path)
    return str(path), width, height


def _strings(value, limit: int = 64) -> list[str]:
    if not isinstance(value, list):
        return []
    return [item for item in value[:limit] if isinstance(item, str)]


def _widget(value, key: str) -> dict:
    data = _dict(value)
    vertical = _bool(data.get("vertical"))
    if key == "clock" and "vertical" not in data:
        vertical = _bool(_dict(data.get("digital")).get("vertical"))
    return {
        "enable": _bool(data.get("enable")),
        "x": _int(data.get("x")),
        "y": _int(data.get("y")),
        "style": _str(data.get("style")),
        "sizeMode": _str(data.get("sizeMode")),
        "vertical": vertical,
    }


def _appearance(data: dict, appearance: dict, palette: dict) -> dict:
    transparency = _dict(appearance.get("transparency"))
    background = _clamp(_float(transparency.get("backgroundTransparency")), 0.0, 1.0)
    content = _clamp(_float(transparency.get("contentTransparency")), 0.0, 1.0)
    return {
        "uiBackground": "oled" if appearance.get("uiBackground") == "oled" else "themed",
        "transparency": {
            "enable": _bool(transparency.get("enable")),
            "backgroundTransparency": background,
            "contentTransparency": content,
        },
        "palette": {
            "type": _str(palette.get("type")),
            "namedScheme": _str(palette.get("namedScheme")),
            "namedSchemePrimary": _str(palette.get("namedSchemePrimary")),
            "namedSchemeSecondary": _str(palette.get("namedSchemeSecondary")),
            "accentColor": _color(palette.get("accentColor")),
            "polarity": _polarity(data, appearance, palette),
        },
        "fakeScreenRounding": _rounding(appearance.get("fakeScreenRounding")),
    }


def _clock_info(clock_data: dict, cookie: dict) -> dict:
    digital = _dict(clock_data.get("digital"))
    daily = _dict(clock_data.get("daily"))
    quote = _dict(clock_data.get("quote"))
    return {
        "style": _str(clock_data.get("style")),
        "digital": {"vertical": _bool(digital.get("vertical"))},
        "cookie": {
            "sides": _int(cookie.get("sides")),
            "dialNumberStyle": _str(cookie.get("dialNumberStyle")),
            "hourHandStyle": _str(cookie.get("hourHandStyle")),
            "minuteHandStyle": _str(cookie.get("minuteHandStyle")),
            "secondHandStyle": _str(cookie.get("secondHandStyle")),
            "dateStyle": _str(cookie.get("dateStyle")),
            "constantlyRotate": _bool(cookie.get("constantlyRotate")),
            "useSineCookie": _bool(cookie.get("useSineCookie")),
            "timeIndicators": _bool(cookie.get("timeIndicators")),
            "hourMarks": _bool(cookie.get("hourMarks")),
            "dateInClock": _bool(cookie.get("dateInClock")),
            "aiStyling": _bool(cookie.get("aiStyling")),
        },
        "daily": {"variant": _str(daily.get("variant"))},
        "quote": {
            "enable": _bool(quote.get("enable")),
            "text": _str(quote.get("text")),
            "followClock": _bool(quote.get("followClock")),
        },
    }


def _glass_info(widgets: dict) -> dict:
    glass = _dict(widgets.get("glass"))
    return {
        "enable": _bool(glass.get("enable")),
        "haze": _clamp(_float(glass.get("haze"), 3.0), 0.0, 100.0),
        "tint": _str(glass.get("tint")) or "transparent",
        "tintStrength": _clamp(_float(glass.get("tintStrength"), 0.3), 0.0, 1.0),
        "rimWidth": _clamp(_float(glass.get("rimWidth"), 16.0), 0.0, 4096.0),
    }


def _name(stem: str) -> str:
    tail = stem.split("--")[-1]
    words = tail.replace("_", " ").replace("-", " ").split()
    return " ".join(word[:1].upper() + word[1:] for word in words) or stem


def _entry(data: dict, stem: str, presets: Path, assets: Path) -> dict | None:
    background = _dict(data.get("background"))
    wallpaper = _image(background.get("wallpaperPath"), presets, assets, stem)
    if wallpaper is None:
        return None

    preview, width, height = _preview(assets, stem)
    appearance = _dict(data.get("appearance"))
    palette = _dict(appearance.get("palette"))
    scheme = _str(palette.get("type"))
    if scheme.startswith("scheme-"):
        scheme = scheme[len("scheme-"):]

    bar = _dict(data.get("bar"))
    layouts = _dict(bar.get("layouts"))
    workspaces = _dict(bar.get("workspaces"))
    dock = _dict(data.get("dock"))
    widgets = _dict(background.get("widgets"))
    art = _dict(widgets.get("customImage"))
    clock_data = _dict(widgets.get("clock"))
    cookie = _dict(clock_data.get("cookie"))

    bar_out = {
        "bottom": _bool(bar.get("bottom")),
        "vertical": _bool(bar.get("vertical")),
        "showBackground": _bool(bar.get("showBackground")),
        "showFrame": _bool(bar.get("showFrame")),
        "frameThickness": _int(bar.get("frameThickness")),
        "frameColor": _str(bar.get("frameColor")),
        "borderless": _str(bar.get("borderless")),
        "cornerStyle": _corner_style(bar.get("cornerStyle")),
        "groups": [
            _strings(layouts.get("leftLayout")),
            _strings(layouts.get("middleLayout")),
            _strings(layouts.get("rightLayout")),
        ],
        "workspaceStyle": _str(workspaces.get("style") or workspaces.get("indicatorStyle")),
    }
    modern_palette = any(key in palette for key in (
        "accentColor", "namedSchemePrimary", "namedSchemeSecondary", "polarity", "mode",
    ))
    modern_appearance = any(key in appearance for key in (
        "uiBackground", "transparency", "fakeScreenRounding", "mode", "tone", "polarity",
    )) or modern_palette
    modern_extra = (
        modern_appearance
        or "autoHide" in bar or "groupColor" in bar
        or "indicatorStyle" in workspaces or "numberMap" in workspaces
        or any(key in dock for key in ("position", "magnify", "showBackground", "radius"))
        or any(key in clock_data for key in ("cookie", "daily", "quote"))
        or "glass" in widgets or "lockWall" in background
    )
    if modern_extra:
        auto_hide = _dict(bar.get("autoHide"))
        bar_out["autoHide"] = {"enable": _bool(auto_hide.get("enable"))}
        bar_out["groupColor"] = _str(bar.get("groupColor"))
        bar_out["workspaces"] = {
            "style": _str(workspaces.get("style")),
            "indicatorStyle": _str(workspaces.get("indicatorStyle")),
            "numberMap": _strings(workspaces.get("numberMap"), 64),
        }

    dock_out = {
        "enable": _bool(dock.get("enable")),
        "hoverToReveal": _bool(dock.get("hoverToReveal")),
        "iconSize": _int(dock.get("iconSize")),
        "style": _str(dock.get("style")),
    }
    if modern_extra:
        position = _str(dock.get("position"))
        radius = dock.get("radius")
        if "radius" not in dock:
            radius_out = 23
        elif type(radius) in {int, float} and math.isfinite(radius):
            radius_out = int(_clamp(round(radius), 0, 64))
        else:
            radius_out = 0
        dock_out.update({
            "position": position if position in {"bottom", "left", "right"} else "bottom",
            "magnify": _bool(dock.get("magnify")),
            "showBackground": _bool(dock.get("showBackground")) if "showBackground" in dock else True,
            "radius": radius_out,
        })

    entry = {
        "id": stem,
        "name": _name(stem),
        "wallpaper": wallpaper,
        "avatar": _image(_dict(data.get("profile")).get("avatarPicture"), presets, assets, stem) or "",
        "portrait": _image(art.get("path"), presets, assets, stem) or "",
        "portraitShape": _str(art.get("shape")),
        "portraitSize": round(art["size"]) if type(art.get("size")) in {int, float} and 32 <= art["size"] <= 4096 else 276,
        "clockSides": _int(cookie.get("sides")),
        "zones": _strings(_dict(widgets.get("worldClock")).get("timezones"), 4),
        "preview": preview,
        "width": width,
        "height": height,
        "scheme": scheme,
        "namedScheme": _str(palette.get("namedScheme")),
        "bar": bar_out,
        "dock": dock_out,
        "widgets": {key: _widget(widgets.get(key), key) for key in WIDGET_KEYS},
    }

    if modern_extra:
        entry["appearance"] = _appearance(data, appearance, palette)
        entry["clock"] = _clock_info(clock_data, cookie)
        entry["glass"] = _glass_info(widgets)
        entry["lockWall"] = _image(background.get("lockWall"), presets, assets, stem) or ""
    return entry


def scan(folder: str | os.PathLike[str] = DEFAULT_DIR) -> list[dict]:
    """Devolve os presets válidos da pasta, sem escrever nada nela."""
    try:
        presets = Path(folder).expanduser().resolve(strict=True)
    except (OSError, RuntimeError):
        return []
    if not presets.is_dir():
        return []

    assets = presets / "assets"
    try:
        assets = assets.resolve(strict=True)
    except (OSError, RuntimeError):
        return []
    if not assets.is_dir():
        return []

    result = []
    try:
        candidates = sorted(presets.glob("*.json"), key=lambda item: item.name)
    except OSError:
        return []
    for path in candidates:
        data = _load_json(path, presets)
        if data is None:
            continue
        entry = _entry(data, path.stem, presets, assets)
        if entry is not None:
            result.append(entry)
    return result


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    folder = args[0] if args else DEFAULT_DIR
    sys.stdout.write(
        json.dumps(scan(folder), ensure_ascii=False, separators=(",", ":")) + "\n"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
