#!/usr/bin/env python3
"""Backend declarativo de perfis da shell (exportar, inspecionar, aplicar e desfazer).

Cada perfil e um arquivo TOML (ou JSON) legivel e reproduzivel que captura a
aparencia completa da shell (barra, dock, lancador, widgets, bloqueio,
notificacoes, ajustes, paleta e fundos opcionais) e, opcionalmente, os ajustes
visuais/comportamentais do Jay.

Dados pessoais (notas, tarefas, cidade/clima, fusos, historico de arquivos,
pastas locais e lista de estilos pessoais) nunca sao exportados e sao sempre
preservados ao aplicar um perfil.
"""

from __future__ import annotations

import copy
from contextlib import contextmanager
from datetime import datetime
from functools import lru_cache
import hashlib
import json
import math
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile
import tomllib
import traceback

_HERE = Path(__file__).resolve().parent
for _extra in (_HERE / "vendor", _HERE):
    if _extra.is_dir() and str(_extra) not in sys.path:
        sys.path.insert(0, str(_extra))

import tomlkit  # noqa: E402
import ananta_state  # noqa: E402
import jay_config  # noqa: E402

PROFILE_FORMAT = "mafu-shell-profile"
PROFILE_VERSION = 1
MAX_PROFILE_BYTES = 1_048_576
MAX_REQUEST_BYTES = 128 * 1024
MAX_LOCAL_STATE_BYTES = 2 * 1024 * 1024
# A local patch can contain both versions of the same private note array.
MAX_LOCAL_REQUEST_BYTES = 5 * 1024 * 1024
MAX_ASSET_BYTES = 40 * 1024 * 1024
MANAGED_ASSETS = ".perfil-assets.json"
MAX_IMAGE_SIDE = 16_384
MAX_IMAGE_PIXELS = 64_000_000
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp"}
IMAGE_FORMATS = {".png": ("png_pipe", "png"), ".jpg": ("jpeg_pipe", "mjpeg"),
                 ".jpeg": ("jpeg_pipe", "mjpeg"), ".webp": ("webp_pipe", "libwebp")}
HEX_RE = re.compile(r"^#[0-9a-fA-F]{6}$")
SLUG_RE = re.compile(r"[^a-z0-9_-]+")

# Mantido em sincronia com Looks.js e shell.qml (validado em test_shell_profile.py).
CHOICES = {
    "lockTheme": ["auto", "material", "breeze", "fluent", "apple", "yaru"],
    "notificationsTheme": ["auto", "material", "breeze", "fluent", "apple", "yaru"],
    "switcherTheme": ["auto", "material", "breeze", "fluent", "apple", "yaru"],
    "dashboardTheme": ["auto", "material", "breeze", "fluent", "apple", "yaru"],
    "wallpaperTheme": ["auto", "material", "breeze", "fluent", "apple", "yaru"],
    "notificationPlace": ["auto", "topRight", "topCenter", "bottomCenter", "bottomRight", "topLeft", "bottomLeft"],
    "lockClock": ["wide", "stack", "slim"],
    "barEdge": ["top", "left", "right", "bottom"],
    "barStyle": ["islands", "floating", "flush", "clear", "inset", "concave"],
    "spaceStyle": ["dots", "icons", "names"],
    "launcherMode": ["radial", "list", "grid", "kickoff", "start", "launchpad", "overview", "spaces"],
    "overviewGrid": ["5x2", "10x1", "2x5"],
    "launcherIcon": ["auto", "ananta", "plasma", "windows", "macos", "ubuntu", "grid", "distro", "custom"],
    "barTheme": ["material", "breeze", "fluent", "apple", "yaru"],
    "settingsTheme": ["auto", "material", "breeze", "fluent", "apple", "yaru"],
    "settingsTone": ["light", "dark", "auto"],
    "settingsAccent": [
        "auto", "wallpaper", "blue", "purple", "pink", "red", "orange", "yellow",
        "green", "graphite", "bark", "sage", "olive", "viridian", "prussian", "magenta",
    ],
    "settingsDensity": ["compact", "normal", "large"],
    "calendarTheme": ["auto", "material", "breeze", "fluent", "apple", "yaru"],
    "controlsTheme": ["material", "breeze", "fluent", "apple", "yaru"],
    "dockStyle": ["cards", "glass", "rail"],
    "dockLayout": ["compact", "bar"],
    "dockEdge": ["auto", "top", "bottom", "left", "right"],
    "desktopIcon": ["off", "home", "trash"],
    "dockMode": ["off", "hover", "fixed"],
    "panelPlace": ["top", "center", "bottom", "edge"],
    "panelTone": ["dark", "tinted", "glass"],
    "panelCurve": ["soft", "round", "square"],
    "controlPlace": ["auto", "left", "center", "right"],
    "fontMode": ["flex", "system", "mono"],
    "clockFace": ["stack", "wide", "analog", "flower", "slim", "daily"],
    "widgetLayout": ["sides", "column", "center", "canvas"],
    "calendarBox": ["week", "month", "large", "tile"],
    "playerBox": ["wide", "compact", "large", "tile", "banner"],
    "weatherBox": ["wide", "compact", "large", "tile", "banner"],
    "identityBox": ["compact", "large", "banner"],
    "frameTone": ["surface", "black", "accent", "paper"],
    "bannerArt": ["avatar", "wallpaper"],
    "artShape": ["arch", "clover", "round", "square", "bun"],
    "widgetTone": ["tonal", "varied", "subtle"],
    "workspaceOrder": ["normal", "reverse"],
}

RANGES = {
    "animationSpeed": (50, 200),
    "lockShade": (20, 85),
    "lockBlur": (0, 100),
    "canvasWidth": (320, 16384),
    "canvasHeight": (240, 16384),
    "frameSize": (1, 24),
    "clockSides": (5, 18),
    "deckStyle": (0, 2),
    "barHeight": (26, 60),
    "barAlpha": (0, 100),
    "barRadius": (0, 28),
    "barMargin": (0, 28),
    "barScreenGap": (0, 64),
    "barWindowGap": (0, 64),
    "widgetAlpha": (35, 100),
    "widgetScale": (65, 135),
    "panelAlpha": (65, 100),
    "dockSize": (34, 68),
    "size": (72, 135),
    "angle": (-180, 180),
}

FLAGS = [
    "showBanners", "useFavorites", "lockPanels", "lockAvatar", "widgetStats",
    "widgetTimers", "widgetWorld", "widgetImage", "widgetConvert", "widgetNotes",
    "widgetTasks", "statsVertical", "timersVertical", "showFrame", "visualizer",
    "barVisible", "barBorder", "reserveSpace", "widgetsVisible", "widgetClock",
    "widgetCalendar", "widgetWeather", "widgetIdentity", "widgetPlayer", "labels",
    "showHints", "colorful", "titleOnly", "use24Hour", "showDay", "dockRunning",
    "decorateIcons", "launcherIconTint",
]

EXTRA_FLAGS = ("reduceMotion", "dynamicColors", "widgetGlass", "lockWeather", "lockMedia", "showThumbnails", "rememberPreviews")

# The portable appearance must not override where a person chooses to show
# their communications, activity, images or personal widgets on this device.
# FLAGS/EXTRA_FLAGS still describe valid local and legacy profile keys.
PRIVATE_VISIBILITY_FLAGS = frozenset({
    "showBanners", "lockPanels", "lockAvatar", "lockWeather", "lockMedia", "titleOnly",
    "showThumbnails", "rememberPreviews", "widgetsVisible", "widgetNotes", "widgetTasks", "widgetIdentity",
    "widgetWeather", "widgetPlayer", "widgetWorld", "widgetImage", "widgetCalendar",
})

MODULE_IDS = {
    "trail",
    "power-menu",
    "custom-1", "custom-2", "custom-3", "custom-4", "custom-5", "custom-6",
    "key-layout", "key-locks",
    "notepad",
    "wellbeing",
    "eyedropper",
    "timer",
    "record-screen",
    "updates",
    "privacy",
    "night",
    "energy",
    "tray", "audio", "microphone", "wifi", "bluetooth", "caffeine", "dnd", "themeMode", "cpu", "ram", "storage", "temperature", "tuning", "separator", "text",
    "dashboard", "menu", "weather", "now", "wallpaper", "agenda", "dock",
    "spaces", "notices", "windows", "controls", "system", "settings", "keys",
    "active", "avatar", "traffic", "search", "menubar", "lock", "battery", "wave",
    "capture", "clipboard", "display",
}

# Fallback for CLI profiles without a previously persisted or live layout.
# Keep in sync with DesktopProfile.initialBars.
INITIAL_BARS = [
    [["weather", "now"], ["menu", "dashboard", "dock", "spaces"], ["agenda", "windows", "controls", "settings"]],
    [["menu", "dashboard", "spaces"], ["agenda", "now"], ["windows", "system", "controls", "settings"]],
    [["dashboard", "menu", "spaces"], ["agenda"], ["now", "weather", "controls", "settings"]],
]

WIDGET_KEYS = {
    "clock", "calendar", "identity", "weather", "player", "stats",
    "timers", "world", "portrait", "convert", "notes", "tasks",
    "trail", "video", "forge", "metricCpu", "metricRam", "metricTemp", "metricDisk", "metricBattery", "metricUptime", "metricWellbeing", "metricNetwork",
}

# Keep in sync with DesktopProfile.builtin (validated in test_shell_profile.py).
DOCK_BUILTIN_KEYS = frozenset({
    "apps", "trash", "capture", "updates", "privacy", "timer", "eyedropper", "wellbeing",
    "notepad", "power-menu", "trail", "record-screen", "clipboard", "display", "notices",
    "agenda", "now", "notes", "lock", "wallpaper", "dashboard", "settings", "windows",
    "customize", "keys", "files", "terminal", "media", "games", "editor", "code",
    "browser", "chat", "calc", "images", "blank",
})
DOCK_PIN_LIMIT = 256
DEFAULT_APP_CATEGORIES = frozenset({
    "terminal", "files", "browser", "editor", "code",
    "media", "images", "chat", "calc", "games",
})

SCHEMES = {
    "tonal-spot", "expressive", "vibrant", "fidelity", "content", "rainbow", "neutral",
    "fruit-salad", "monochrome",
}

COLOR_KEYS = (
    "primary", "secondary", "tertiary", "primary_container", "on_primary",
    "surface", "on_surface", "surface_container_highest", "source_color",
)

PERSONAL_KEYS = (
    "notes", "wellnessLog", "trailBest", "todos", "city", "forecast", "worldZones", "recent", "folder",
    "customLooks", "slots", "deviceOptions", "doNotDisturb", "includeBackdrop", "includeZones",
)

# Do not import shortcuts (including the modifier that regenerates bindings),
# or export machine-specific monitor values into a portable profile.
def _profile_jay_fields() -> dict:
    return {
        f["id"]: f for f in jay_config.load_schema()
        if f["kind"] != "key" and f["id"] != "window_management_key"
    }

THEME_NAMES = {
    "auto": "Automático",
    "material": "Material",
    "breeze": "KDE Plasma",
    "fluent": "Windows 11",
    "apple": "macOS",
    "yaru": "Ubuntu",
}

# Only stable, public preset identifiers belong in the shared profile.
# Never announce a custom preset name or download an external theme on import.
PUBLIC_BASES = {
    "lilas": "Lilás", "orbita": "Órbita", "bruma": "Bruma",
    "system:plasma": "KDE Plasma", "system:windows": "Windows 11",
    "system:windows81": "Windows 8.1 Revamped",
    "system:macos": "macOS", "system:ubuntu": "Ubuntu", "profile": "Personalizado",
}

LAUNCHER_NAMES = {
    "radial": "Radial",
    "list": "Lista",
    "grid": "Grade",
    "kickoff": "Kickoff",
    "start": "Iniciar",
    "launchpad": "Launchpad",
    "overview": "GNOME", "spaces": "Visão geral",
}


class ProfileError(Exception):
    """Erro esperado, exibido em portugues."""

class ProfileBusy(ProfileError):
    """Outra operação está usando as preferências locais."""


def state_dir() -> Path:
    try:
        ananta_state.migrate_legacy_state()
    except OSError:
        pass
    return ananta_state.state_dir()


def shell_json_path() -> Path:
    return state_dir() / "shell.json"


def profiles_dir() -> Path:
    return state_dir() / "perfis"


def assets_cache_dir() -> Path:
    return state_dir() / "profile-assets"


def undo_path() -> Path:
    return state_dir() / "profile-undo.json"


def _atomic_write(path: Path, data: bytes, mode: int = 0o600) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, raw_tmp = tempfile.mkstemp(
            dir=str(path.parent), prefix="." + path.name + ".", suffix=".tmp"
        )
    except OSError as exc:
        raise ProfileError("não consegui gravar o arquivo de perfil") from exc
    tmp = Path(raw_tmp)
    try:
        try:
            os.fchmod(fd, mode)
        except OSError:
            pass
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, path)
    except OSError as exc:
        try:
            tmp.unlink()
        except OSError:
            pass
        raise ProfileError("não consegui gravar o arquivo de perfil") from exc


def _slugify(name: str) -> str:
    clean = name.strip().lower()
    # Normalizacao simples de acentos comuns para nome de arquivo seguro.
    table = str.maketrans(
        "áàâãäéèêëíìîïóòôõöúùûüçñ",
        "aaaaaeeeeiiiiooooouuuucn",
    )
    clean = SLUG_RE.sub("-", clean.translate(table)).strip("-_")
    return (clean or "perfil")[:40]


def _read_shell_state() -> tuple[dict, bytes]:
    path = shell_json_path()
    try:
        data = _read_bounded(path, MAX_LOCAL_STATE_BYTES)
        raw = json.loads(data.decode("utf-8"))
    except FileNotFoundError:
        return {"version": 1}, b""
    except (OSError, ValueError, UnicodeDecodeError, RecursionError) as exc:
        raise ProfileError("não consegui ler o shell.json atual") from exc
    if not isinstance(raw, dict) or type(raw.get("version")) is not int or raw["version"] != 1:
        raise ProfileError("o shell.json atual está corrompido ou tem formato incompatível")
    return raw, data


def _read_shell_json() -> dict:
    return _read_shell_state()[0]


def _json_bytes(value: dict) -> bytes:
    return (json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode("utf-8")


@contextmanager
def _profile_transaction():
    try:
        with ananta_state.profile_lock(state_dir()):
            yield
    except ananta_state.StateLockBusy as exc:
        raise ProfileBusy("outra operação está usando as preferências; tente novamente") from exc
    except ananta_state.StateLockError as exc:
        raise ProfileError(str(exc)) from exc


def _finite_number(value) -> bool:
    try:
        return type(value) in (float, int) and math.isfinite(value)
    except OverflowError:
        return False


def _valid_groups(groups) -> bool:
    if not isinstance(groups, list) or len(groups) != 3:
        return False
    seen = set()
    for zone in groups:
        if not isinstance(zone, list):
            return False
        for key in zone:
            if not isinstance(key, str) or key not in MODULE_IDS or key in seen:
                return False
            seen.add(key)
    return bool(seen)


@lru_cache(maxsize=1)
def _preference_index():
    groups = json.loads((_HERE / "tuning.json").read_text(encoding="utf-8"))
    index = {}
    for group in groups:
        fields = {f["id"]: f for f in group["fields"]}
        if "repeat" not in group:
            index.update(fields)
            continue
        prefix = group["prefix"]
        for slot in range(1, group["repeat"] + 1):
            for name, base in fields.items():
                suffix = name.removeprefix(prefix + "1")
                key = f"{prefix}{slot}{suffix}"
                field = dict(base, id=key, slot=slot)
                if "optionsFrom" in base:
                    field["choices"] = fields[base["optionsFrom"]]["choices"]
                index[key] = field
    return index


def _valid_preference(f: dict, value) -> bool:
    kind = f.get("type")
    if kind == "alarms":
        return (isinstance(value, list) and len(value) <= f["max"]
                and all(isinstance(v, str) and re.fullmatch(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]:[01]:[01]{7}", v)
                        for v in value) and len(set(value)) == len(value))
    if kind == "order":
        return (isinstance(value, list) and f["min"] <= len(value) <= f["max"]
                and all(isinstance(item, str) and item in {c[0] for c in f["choices"]} for item in value)
                and len(set(value)) == len(value))
    if "choices" in f:
        return any(_same_json(value, c[0]) for c in f["choices"])
    if type(f["value"]) is bool:
        return type(value) is bool
    if type(f["value"]) is int:
        return (type(value) is int and f["min"] <= value <= f["max"]
                and not (value - f["min"]) % f.get("step", 1))
    if not isinstance(value, str) or re.search(r"[\x00-\x1f\x7f]", value):
        return False
    # Qt counts UTF-16 code units, including two for a non-BMP character.
    def units(text):
        return len(text.encode("utf-16-le", errors="surrogatepass")) // 2
    if kind == "list":
        parts = value.split(",")
        return len(parts) <= f["max"] and all(units(s) <= 96 and not re.search(r"[\\/]", s) for s in parts)
    if kind == "iconTheme":
        return value == "" or (".." not in value and re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9._+-]{0,127}", value) is not None)
    if kind == "color":
        return value == "" or HEX_RE.fullmatch(value) is not None
    return kind == "text" and units(value) <= f["max"]


def _clean_preferences(data, local: bool) -> dict:
    if not isinstance(data, dict):
        return {}
    return {key: copy.deepcopy(data[key]) for key, f in _preference_index().items()
            if key in data and bool(f.get("local")) == local and _valid_preference(f, data[key])
            and not _same_json(data[key], f["value"])}


def _clean_shell_section(raw: dict) -> dict:
    if not isinstance(raw, dict):
        return {}
    out: dict = {}
    for key, allowed in CHOICES.items():
        val = raw.get(key)
        if isinstance(val, str) and val in allowed:
            out[key] = val
    for key, (low, high) in RANGES.items():
        val = raw.get(key)
        if _finite_number(val):
            rounded = round(val)
            if low <= rounded <= high:
                out[key] = int(rounded)
    for key in (*FLAGS, *EXTRA_FLAGS):
        val = raw.get(key)
        if isinstance(val, bool):
            out[key] = val
    count = raw.get("count")
    if isinstance(count, int) and not isinstance(count, bool) and count in (4, 6, 8):
        out["count"] = count
    dash_order = raw.get("dashOrder")
    if (
        isinstance(dash_order, list)
        and len(dash_order) == 3
        and all(isinstance(item, str) for item in dash_order)
        and set(dash_order) == {"calendar", "resources", "music"}
    ):
        out["dashOrder"] = list(dash_order)
    positions = raw.get("positions")
    if isinstance(positions, dict):
        cleaned_pos = {}
        for key, item in positions.items():
            if key not in WIDGET_KEYS or not isinstance(item, dict):
                continue
            x, y = item.get("x"), item.get("y")
            if (
                _finite_number(x) and _finite_number(y)
            ):
                zoom = item.get("zoom", 1)
                if not _finite_number(zoom):
                    zoom = 1
                cleaned_pos[key] = {
                    "x": round(max(0.0, min(1.0, float(x))), 4),
                    "y": round(max(0.0, min(1.0, float(y))), 4),
                    "zoom": round(max(0.5, min(1.6, float(zoom))), 3),
                }
        out["positions"] = cleaned_pos
    tuning = raw.get("tuning")
    if isinstance(tuning, dict):
        public = _clean_preferences(tuning, False)
        if public or not tuning or any(not spec.get("local") and key in tuning
                                       and _valid_preference(spec, tuning[key])
                                       for key, spec in _preference_index().items()):
            out["tuning"] = public
    groups = raw.get("groups")
    if _valid_groups(groups):
        out["groups"] = [list(z) for z in groups]
    bars = raw.get("bars")
    if isinstance(bars, list) and len(bars) == 3 and all(_valid_groups(z) for z in bars):
        out["bars"] = [[list(zone) for zone in layout] for layout in bars]
    return out


def _portable_shell_section(raw: dict) -> dict:
    return {key: val for key, val in _clean_shell_section(raw).items()
            if key not in PRIVATE_VISIBILITY_FLAGS}


def _clean_colors(raw) -> dict | None:
    if not isinstance(raw, dict):
        return None
    out = {}
    for key in COLOR_KEYS:
        val = raw.get(key)
        if not isinstance(val, str) or not HEX_RE.fullmatch(val):
            return None
        out[key] = val.lower()
    return out


def _clean_jay_section(raw) -> dict:
    """Aceita somente campos declarativos nao-atalho presentes no jay.json."""
    if not isinstance(raw, dict):
        return {}
    by_id = _profile_jay_fields()
    out = {}
    for fid, value in raw.items():
        field = by_id.get(fid)
        if not field:
            continue
        try:
            out[fid] = jay_config._validate_value(field, value)
        except jay_config.JayError:
            continue
    return out


def _read_bounded(path: Path, limit: int) -> bytes:
    # Nonblocking so a malformed reference to a FIFO never stalls the worker.
    fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
    with os.fdopen(fd, "rb") as handle:
        info = os.fstat(handle.fileno())
        if not stat.S_ISREG(info.st_mode) or not 0 < info.st_size <= limit:
            raise OSError("arquivo não regular, vazio ou acima do limite")
        data = handle.read(limit + 1)
        if not 0 < len(data) <= limit:
            raise OSError("arquivo vazio ou acima do limite")
        return data


def _asset_bytes(path: Path) -> bytes:
    suffix = path.suffix.lower()
    if suffix not in IMAGE_EXTS:
        raise ProfileError("formato de imagem não suportado")
    try:
        return _read_bounded(path, MAX_ASSET_BYTES)
    except OSError as exc:
        raise ProfileError("não consegui ler a imagem do perfil") from exc


def _check_image(data: bytes, suffix: str) -> None:
    source_format, encoder = IMAGE_FORMATS[suffix]
    codec = {"libwebp": "webp"}.get(encoder, encoder)
    try:
        result = subprocess.run(
            ["ffprobe", "-v", "error", "-f", source_format, "-i", "pipe:0",
             "-select_streams", "v:0", "-show_entries", "stream=codec_name,width,height",
             "-of", "json"],
            input=data, capture_output=True, timeout=8, check=True,
        )
        stream = json.loads(result.stdout)["streams"][0]
        width, height = int(stream.get("width", 0)), int(stream.get("height", 0))
        if result.stderr or stream.get("codec_name") != codec or not (
            0 < width <= MAX_IMAGE_SIDE and 0 < height <= MAX_IMAGE_SIDE
            and width * height <= MAX_IMAGE_PIXELS
        ):
            raise ValueError("image dimensions or format")
    except FileNotFoundError:
        raise ProfileError("instale ffprobe para validar imagens de perfis") from None
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, IndexError, TypeError):
        raise ProfileError("imagem inválida, grande demais ou não suportada") from None


def _resolve_asset(raw_ref, bundle_dir: Path, warnings: list[str], label: str) -> dict | None:
    if raw_ref == "":
        return None
    if not isinstance(raw_ref, str) or not raw_ref.strip() or "\0" in raw_ref:
        warnings.append(f"Caminho inválido ignorado em {label}.")
        return None
    ref = Path(raw_ref)
    if ref.is_absolute() or ".." in ref.parts or "://" in raw_ref:
        warnings.append(f"Caminho inválido em {label}; use uma imagem no pacote.")
        return None
    try:
        base = bundle_dir.resolve()
        candidate = (bundle_dir / ref).resolve()
        if not candidate.is_relative_to(base):
            warnings.append(f"Caminho inválido ignorado em {label}.")
            return None
    except (OSError, RuntimeError):
        warnings.append(f"Caminho inválido ignorado em {label}.")
        return None
    try:
        data = _asset_bytes(candidate)
        _check_image(data, candidate.suffix.lower())
    except ProfileError as exc:
        warnings.append(f"{label} ignorado: {exc}.")
        return None
    return {"path": str(candidate), "sha256": hashlib.sha256(data).hexdigest()}


def _copy_asset_to_bundle(src_str: str, assets_dir: Path, prefix: str) -> str:
    if not isinstance(src_str, str) or not src_str.startswith("/"):
        return ""
    src = Path(src_str).resolve()
    ext = src.suffix.lower()
    if prefix == "launcherFile" and ext == ".svg":
        # Only a locally selected vector is rasterized. Portable bundles
        # contain a transparent PNG and never embed SVG or external resources.
        try:
            raw = _read_bounded(src, 2 * 1024 * 1024)
            result = subprocess.run(
                ["ffmpeg", "-nostdin", "-v", "error", "-threads", "1", "-f", "svg_pipe",
                 "-frame_size", str(len(raw)), "-c:v", "librsvg", "-width", "256", "-height", "256",
                 "-i", "pipe:0", "-map", "0:v:0", "-map_metadata", "-1", "-frames:v", "1",
                 "-c:v", "png", "-threads", "1", "-f", "image2pipe", "pipe:1"],
                input=raw, capture_output=True, timeout=8, check=True,
            )
            data, ext = result.stdout, ".png"
        except (OSError, subprocess.SubprocessError):
            raise ProfileError("não consegui converter o ícone SVG para PNG") from None
    else:
        data = _asset_bytes(src)
    _check_image(data, ext)
    source_format, encoder = IMAGE_FORMATS[ext]
    try:
        # Normalize the raster and strip EXIF/GPS, comments and other metadata.
        result = subprocess.run(
            ["ffmpeg", "-nostdin", "-v", "error", "-threads", "1", "-f", source_format,
             "-i", "pipe:0", "-map", "0:v:0", "-map_metadata", "-1", "-frames:v", "1",
             "-c:v", encoder, "-threads", "1", "-f", "image2pipe", "pipe:1"],
            input=data, capture_output=True, timeout=20, check=True,
        )
        sanitized = result.stdout
        if not 0 < len(sanitized) <= MAX_ASSET_BYTES:
            raise ValueError("image output too large")
    except FileNotFoundError:
        raise ProfileError("instale ffmpeg para exportar imagens sem metadados") from None
    except (OSError, subprocess.SubprocessError, ValueError):
        raise ProfileError("não consegui exportar a imagem sem metadados") from None
    if assets_dir.is_symlink():
        raise ProfileError("a pasta de imagens do perfil não pode ser um link")
    assets_dir.mkdir(parents=True, exist_ok=True)
    target = assets_dir / f"{prefix}{ext}"
    if target.exists() or target.is_symlink():
        target = assets_dir / f"{prefix}-{hashlib.sha256(sanitized).hexdigest()}{ext}"
        if target.is_symlink() or target.exists():
            raise ProfileError("já existe uma imagem com esse nome na pasta de exportação")
    _atomic_write(target, sanitized)
    return f"assets/{target.name}"


def _asset_cache_path(asset: dict, prefix: str) -> Path:
    ext = Path(asset["path"]).suffix.lower()
    return assets_cache_dir() / f"{prefix}-{asset['sha256']}{ext}"


def _install_asset_to_cache(asset: dict, prefix: str) -> None:
    src = Path(asset["path"])
    data = _asset_bytes(src)
    if hashlib.sha256(data).hexdigest() != asset["sha256"]:
        raise ProfileError("a imagem mudou desde a inspeção; inspecione novamente")
    dest_dir = assets_cache_dir()
    if dest_dir.is_symlink():
        raise ProfileError("a pasta de imagens instaladas não pode ser um link")
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = _asset_cache_path(asset, prefix)
    try:
        present = hashlib.sha256(_asset_bytes(dest)).hexdigest() == asset["sha256"]
    except ProfileError:
        present = False
    if not present:
        _atomic_write(dest, data, mode=0o600)


def _format_toml(doc_data: dict) -> str:
    doc = tomlkit.document()
    doc.add(tomlkit.comment("Perfil declarativo da shell Jay · Quickshell"))
    doc.add(tomlkit.comment("Apply in Settings or run ./open.sh --apply <file>"))
    doc["format"] = PROFILE_FORMAT
    doc["version"] = PROFILE_VERSION

    meta = tomlkit.table()
    for key, val in doc_data["meta"].items():
        meta[key] = val
    doc["meta"] = meta

    shell_tbl = tomlkit.table()
    positions = doc_data["shell"].get("positions")
    for key in sorted(doc_data["shell"].keys()):
        if key == "positions":
            continue
        shell_tbl[key] = doc_data["shell"][key]
    if positions is not None:
        pos_tbl = tomlkit.table()
        for wkey in sorted(positions.keys()):
            inline = tomlkit.inline_table()
            inline.update(positions[wkey])
            pos_tbl[wkey] = inline
        shell_tbl["positions"] = pos_tbl
    doc["shell"] = shell_tbl

    backdrop = doc_data.get("backdrop")
    if backdrop:
        bd_tbl = tomlkit.table()
        for key in ("scheme", "follow", "oled", *ASSET_KEYS):
            if key in backdrop:
                bd_tbl[key] = backdrop[key]
        if backdrop.get("colors"):
            c_tbl = tomlkit.table()
            for ckey in COLOR_KEYS:
                if ckey in backdrop["colors"]:
                    c_tbl[ckey] = backdrop["colors"][ckey]
            bd_tbl["colors"] = c_tbl
        doc["backdrop"] = bd_tbl

    jay_data = doc_data.get("jay")
    if jay_data:
        j_tbl = tomlkit.table()
        for key in sorted(jay_data.keys()):
            j_tbl[key] = jay_data[key]
        doc["jay"] = j_tbl

    text = tomlkit.dumps(doc)
    # Garante releitura limpa antes de gravar.
    tomllib.loads(text)
    if not text.endswith("\n"):
        text += "\n"
    return text


def _summary_of(shell_data: dict, backdrop: dict | None, jay_data: dict) -> dict:
    bar_theme = shell_data.get("barTheme", "material")
    def _effective(field: str) -> str:
        val = shell_data.get(field, "auto")
        return bar_theme if val == "auto" else val

    edge = {"top": "no topo", "bottom": "na base", "left": "à esquerda", "right": "à direita"}
    shape = {"islands": "em grupos", "floating": "flutuante", "flush": "inteira",
             "clear": "livre", "inset": "com recorte", "concave": "côncava"}
    location = edge[shell_data.get("barEdge", "top")]
    kind = shape[shell_data.get("barStyle", "islands")]
    description = f"barra {kind} {location}" if shell_data.get("barVisible", True) else "barra oculta"
    return {
        "bar": f"{THEME_NAMES.get(bar_theme, bar_theme)} · {description}",
        "launcher": LAUNCHER_NAMES.get(shell_data.get("launcherMode", "radial"), shell_data.get("launcherMode", "radial")),
        "dock": shell_data.get("dockMode", "off"),
        "settings": THEME_NAMES.get(_effective("settingsTheme"), _effective("settingsTheme")),
        "lock": THEME_NAMES.get(_effective("lockTheme"), _effective("lockTheme")),
        "notifications": THEME_NAMES.get(_effective("notificationsTheme"), _effective("notificationsTheme")),
        "wallpaperPicker": THEME_NAMES.get(_effective("wallpaperTheme"), _effective("wallpaperTheme")),
        "dashboard": THEME_NAMES.get(_effective("dashboardTheme"), _effective("dashboardTheme")),
        "widgets": bool(shell_data.get("widgetsVisible", True)),
        "hasBackdrop": bool(backdrop),
        "jayFields": len(jay_data),
    }


def _parse_profile_file(path: Path, *, check_assets: bool = True) -> tuple[dict, list[str]]:
    if path.suffix.lower() not in (".json", ".toml"):
        raise ProfileError("escolha um arquivo .toml ou .json")
    try:
        path = path.resolve()
        raw_bytes = _read_bounded(path, MAX_PROFILE_BYTES)
        text = raw_bytes.decode("utf-8")
    except (OSError, RuntimeError, UnicodeDecodeError) as exc:
        raise ProfileError("não consegui ler o perfil; confirme que o arquivo existe, é UTF-8 e tem até 1 MiB") from exc

    if path.suffix.lower() == ".json":
        try:
            parsed = json.loads(text)
        except json.JSONDecodeError as exc:
            raise ProfileError("JSON do perfil inválido") from exc
    else:
        try:
            parsed = tomllib.loads(text)
        except tomllib.TOMLDecodeError as exc:
            raise ProfileError("TOML do perfil inválido") from exc

    if not isinstance(parsed, dict):
        raise ProfileError("formato de perfil inválido")
    if (parsed.get("format") != PROFILE_FORMAT or type(parsed.get("version")) is not int
            or parsed["version"] != PROFILE_VERSION):
        raise ProfileError("este arquivo não é um perfil compatível da shell")

    raw_shell = parsed.get("shell")
    valid_shell = _clean_shell_section(raw_shell)
    if not valid_shell:
        raise ProfileError("o perfil não contém opções válidas da shell")
    shell_data = {key: val for key, val in valid_shell.items() if key not in PRIVATE_VISIBILITY_FLAGS}

    meta_raw = parsed.get("meta") if isinstance(parsed.get("meta"), dict) else {}
    meta = {
        "name": (meta_raw["name"] if isinstance(meta_raw.get("name"), str) else path.stem).strip()[:48] or "Perfil",
        "created": meta_raw["created"][:32] if isinstance(meta_raw.get("created"), str) else "",
    }

    base = meta_raw.get("base")
    if isinstance(base, str) and base in PUBLIC_BASES:
        meta["base"] = base

    warnings: list[str] = []
    if len(valid_shell) != len(raw_shell):
        warnings.append("Opções da shell desconhecidas ou inválidas foram ignoradas.")
    if PRIVATE_VISIBILITY_FLAGS.intersection(raw_shell):
        warnings.append("Preferências de privacidade do dispositivo foram mantidas.")
    backdrop = {}
    assets = {}
    bd_raw = parsed.get("backdrop")
    if isinstance(bd_raw, dict):
        scheme = bd_raw.get("scheme")
        if isinstance(scheme, str) and scheme in SCHEMES:
            backdrop["scheme"] = scheme
        elif "scheme" in bd_raw:
            warnings.append("Esquema de cores desconhecido: mantive o atual.")
        colors = _clean_colors(bd_raw.get("colors"))
        if colors:
            backdrop["colors"] = colors
        elif "colors" in bd_raw:
            warnings.append("Paleta inválida: mantive a atual.")
        follow = bd_raw.get("follow")
        if follow is True or (follow is False and colors):
            backdrop["follow"] = follow
        elif "follow" in bd_raw:
            warnings.append("O modo de paleta fixa exige todas as cores válidas.")
        oled = bd_raw.get("oled")
        if type(oled) is bool:
            backdrop["oled"] = oled
        elif "oled" in bd_raw:
            warnings.append("Modo OLED inválido: mantive o atual.")
        if check_assets:
            for key, label in ASSET_LABELS.items():
                if key in bd_raw:
                    asset = _resolve_asset(bd_raw[key], path.parent, warnings, label)
                    if asset:
                        assets[key] = asset
        else:
            for key in ASSET_LABELS:
                if isinstance(bd_raw.get(key), str) and bd_raw[key]:
                    backdrop[key] = bd_raw[key]

    if shell_data.get("launcherIcon") != "custom":
        assets.pop("launcherFile", None)
        backdrop.pop("launcherFile", None)
    jay_data = _clean_jay_section(parsed.get("jay"))
    if isinstance(parsed.get("jay"), dict) and len(jay_data) != len(parsed["jay"]):
        warnings.append("Ajustes do Jay desconhecidos, inválidos ou não portáveis foram ignorados.")
    return {
        "meta": meta,
        "shell": shell_data,
        "backdrop": backdrop,
        "assets": assets,
        "jay": jay_data,
        "raw_text": text,
        "source_hash": hashlib.sha256(raw_bytes).hexdigest(),
    }, warnings


ASSET_LABELS = {"wallpaper": "Papel de parede", "avatar": "Avatar", "portrait": "Ilustração",
                "launcherFile": "Ícone do lançador"}
ASSET_KEYS = {"wallpaper": "wallpaper", "avatar": "avatarPath", "portrait": "portraitPath",
              "launcherFile": "launcherIconPath"}
BACKDROP_KEYS = {"scheme", "follow", "oled", "colors", *ASSET_KEYS.values()}
LAYOUT_KEYS = {"bars", "groups", "deckStyle"}
PALETTE_KEYS = {"dynamicColors", "follow", "oled", "scheme", "wallpaper", "colors"}
SHELL_LABELS = {
    "barTheme": "Barra", "barEdge": "Posição da barra", "barStyle": "Formato da barra",
    "launcherIcon": "Ícone do lançador", "launcherIconTint": "Usar a cor do tema",
    "launcherMode": "Lançador", "overviewGrid": "Grade de espaços", "dockMode": "Dock", "settingsTheme": "Ajustes",
    "wallpaperTheme": "Seletor de fundos", "dashboardTheme": "Dashboard",
    "lockTheme": "Bloqueio", "notificationsTheme": "Notificações", "switcherTheme": "Alt+Tab",
    "widgetsVisible": "Widgets", "barHeight": "Altura da barra", "groups": "Módulos da barra ativa",
    "tuning": "Ajustes finos",
    "bars": "Layouts da barra", "positions": "Posições dos widgets", "scheme": "Esquema de cores",
    "barAlpha": "Opacidade da barra", "barMargin": "Margem nas pontas",
    "barScreenGap": "Distância da tela", "barWindowGap": "Distância das janelas", "barBorder": "Contorno da barra",
    "barRadius": "Cantos da barra", "deckStyle": "Barra ativa", "dashOrder": "Ordem dos cartões do Dashboard",
    "dockLayout": "Comprimento do dock",
    "dockSize": "Tamanho dos ícones do dock", "dockEdge": "Posição do dock", "panelTone": "Superfície do Dashboard",
    "panelCurve": "Cantos do Dashboard", "panelAlpha": "Opacidade do Dashboard", "widgetAlpha": "Opacidade dos widgets",
    "size": "Tamanho do lançador", "angle": "Rotação do menu radial", "fontMode": "Fonte",
    "clockSides": "Pétalas do relógio", "settingsAccent": "Cor de destaque dos ajustes",
    "settingsTone": "Modo dos ajustes", "workspaceOrder": "Ordem dos espaços", "titleOnly": "Só o título da janela",
    "canvasWidth": "Largura da área de widgets", "canvasHeight": "Altura da área de widgets",
    "widgetLayout": "Posição dos widgets", "widgetTone": "Cores dos widgets", "calendarBox": "Formato do calendário",
    "playerBox": "Formato do player", "weatherBox": "Formato do clima", "identityBox": "Formato do perfil",
    "artShape": "Formato da foto", "bannerArt": "Capa do perfil", "frameTone": "Cor da moldura",
    "showFrame": "Mostrar moldura", "frameSize": "Espessura da moldura",
    "statsVertical": "Recursos na vertical", "timersVertical": "Temporizadores na vertical",
    "lookId": "Estilo de base", "dynamicColors": "Cores dinâmicas nos estilos",
    "widgetGlass": "Vidro nos widgets", "oled": "Preto OLED",
    "follow": "Vincular paleta ao fundo", "colors": "Cores da paleta", **{
        key: ASSET_LABELS[asset] for asset, key in ASSET_KEYS.items()
    },
}
APPEARANCE_KEYS = {*CHOICES, *RANGES, *FLAGS, *EXTRA_FLAGS,
                   "count", "dashOrder", "positions", "groups", "bars", "tuning"}
SHELL_UNDO_KEYS = (APPEARANCE_KEYS - PRIVATE_VISIBILITY_FLAGS) | BACKDROP_KEYS | {"lookId"}
LOCAL_WRITABLE_KEYS = APPEARANCE_KEYS | BACKDROP_KEYS | set(PERSONAL_KEYS) | {
    "lookId", "welcomeSeen", "language", "barGapBeforeConcave", "presetPhotos", "dockPinChanges",
    "defaultApps",
}


def _effective_state(disk: dict, snapshot: dict | None) -> dict:
    state = _clean_shell_section(disk)
    for source in (disk, snapshot):
        if not isinstance(source, dict):
            continue
        state.update(_clean_shell_section(source))
        if isinstance(source.get("lookId"), str):
            state["lookId"] = source["lookId"]
        if isinstance(source.get("scheme"), str) and source["scheme"] in SCHEMES:
            state["scheme"] = source["scheme"]
        if type(source.get("follow")) is bool:
            state["follow"] = source["follow"]
        if type(source.get("oled")) is bool:
            state["oled"] = source["oled"]
        colors = _clean_colors(source.get("colors"))
        if colors:
            state["colors"] = colors
        for key in ASSET_KEYS.values():
            val = source.get(key)
            if isinstance(val, str) and "\0" not in val and (not val or val.startswith("/")):
                state[key] = val
    return state


def _entry(state: dict, key: str) -> dict:
    return {"present": key in state, "value": state.get(key)}


def _same_json(left, right) -> bool:
    if isinstance(left, bool) or isinstance(right, bool):
        return left is right
    if isinstance(left, dict) and isinstance(right, dict):
        return left.keys() == right.keys() and all(_same_json(value, right[key]) for key, value in left.items())
    if isinstance(left, list) and isinstance(right, list):
        return len(left) == len(right) and all(_same_json(a, b) for a, b in zip(left, right))
    return left == right


def _local_entry(value) -> dict:
    if not isinstance(value, dict) or type(value.get("present")) is not bool:
        raise ProfileError("a mudança de preferências está incompleta")
    if value["present"] and "value" not in value:
        raise ProfileError("a mudança de preferências está incompleta")
    return {"present": value["present"], "value": value.get("value") if value["present"] else None}


def _set_entry(state: dict, key: str, entry: dict) -> None:
    if entry["present"]:
        state[key] = entry["value"]
    else:
        state.pop(key, None)


def _valid_activity(log) -> bool:
    """Daily totals only. Window titles, content and precise times stay out."""
    if not isinstance(log, list) or len(log) > 7:
        return False
    days = set()
    for row in log:
        if not isinstance(row, dict) or set(row) != {"day", "apps"}:
            return False
        day, apps = row["day"], row["apps"]
        if not isinstance(day, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", day) or day in days:
            return False
        try:
            datetime.fromisoformat(day)
        except ValueError:
            return False
        if not isinstance(apps, list) or len(apps) > 80:
            return False
        days.add(day)
        ids = set()
        for entry in apps:
            if not isinstance(entry, dict) or set(entry) != {"id", "seconds"}:
                return False
            key, duration = entry["id"], entry["seconds"]
            if not isinstance(key, str) or not 1 <= len(key) <= 100 or not key.isprintable() or key in ids:
                return False
            if type(duration) is not int or not 0 <= duration <= 86400:
                return False
            ids.add(key)
    return True


def _valid_dock_pin_key(key) -> bool:
    if not isinstance(key, str) or not 0 < len(key) <= 256:
        return False
    if any(char.isspace() or ord(char) < 0x20 or ord(char) == 0x7f for char in key):
        return False
    if key.startswith("app:"):
        return len(key) > 4
    return key in DOCK_BUILTIN_KEYS


def _valid_dock_pins(value) -> bool:
    if not isinstance(value, dict) or set(value) != {"added", "removed"}:
        return False
    return all(
        isinstance(value[side], list) and len(value[side]) <= DOCK_PIN_LIMIT
        and all(_valid_dock_pin_key(key) for key in value[side])
        for side in ("added", "removed")
    )


def _valid_default_apps(value) -> bool:
    if not isinstance(value, dict) or not value.keys() <= DEFAULT_APP_CATEGORIES:
        return False
    for app_id in value.values():
        if not isinstance(app_id, str) or not 1 <= len(app_id) <= 200:
            return False
        if app_id != app_id.strip() or ".." in app_id or "/" in app_id:
            return False
        if not re.fullmatch(r"[A-Za-z0-9._:@+ -]{1,200}", app_id):
            return False
    return True


def _valid_local_value(key: str, value) -> bool:
    if key == "defaultApps":
        return _valid_default_apps(value)
    if key == "dockPinChanges":
        return _valid_dock_pins(value)
    if key == "barGapBeforeConcave":
        return type(value) is int and -1 <= value <= 64
    if key == "presetPhotos":
        return isinstance(value, dict) and value.keys() <= {"avatar", "portrait"} and all(
            _valid_local_value(ASSET_KEYS[field], path) for field, path in value.items())
    if key == "trailBest":
        return type(value) is int and 0 <= value <= 10000
    if key == "wellnessLog":
        return _valid_activity(value)
    if key in {"deviceOptions", "tuning"}:
        return isinstance(value, dict) and _same_json(value, _clean_preferences(value, key == "deviceOptions"))
    if key == "language":
        return isinstance(value, str) and value in ("pt-BR", "en")
    if key in APPEARANCE_KEYS:
        return key in _clean_shell_section({key: value})
    if key in ASSET_KEYS.values() or key == "folder":
        return isinstance(value, str) and "\0" not in value and (
            value.startswith("/") or key in ASSET_KEYS.values() and not value)
    if key == "scheme":
        return isinstance(value, str) and value in SCHEMES
    if key == "colors":
        return _clean_colors(value) is not None
    if key in {"follow", "oled", "includeBackdrop", "includeZones", "doNotDisturb", "welcomeSeen"}:
        return type(value) is bool
    if key == "lookId":
        return isinstance(value, str) and 0 < len(value) <= 512 and "\0" not in value
    if key in {"notes", "worldZones", "recent", "slots"}:
        if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
            return False
        if key == "notes":
            return len(value) <= 120 and all(len(item) <= 2400 for item in value)
        if key == "recent":
            return len(value) <= 12 and all(item.startswith("/") and "\0" not in item for item in value)
        return len(value) == (4 if key == "worldZones" else 8)
    if key in {"todos", "customLooks"}:
        return isinstance(value, list) and len(value) <= (300 if key == "todos" else 60) and all(
            isinstance(item, dict) for item in value)
    if key == "city":
        if not isinstance(value, dict):
            return False
        name, lat, lon = value.get("name"), value.get("lat"), value.get("lon")
        return (isinstance(name, str) and bool(name.strip())
                and _finite_number(lat) and _finite_number(lon)
                and -90 <= lat <= 90 and -180 <= lon <= 180)
    return key == "forecast" and isinstance(value, dict)


@_profile_transaction()
def save_local(changes: dict) -> dict:
    if not isinstance(changes, dict) or not changes.keys() <= LOCAL_WRITABLE_KEYS:
        raise ProfileError("pedido inválido para gravar as preferências locais")
    state, original = _read_shell_state()
    revised = dict(state)
    conflicts = []
    for key, raw in changes.items():
        if not isinstance(raw, dict):
            raise ProfileError("a mudança de preferências está incompleta")
        before = _local_entry(raw.get("before"))
        after = _local_entry(raw.get("after"))
        if after["present"] and not _valid_local_value(key, after["value"]):
            raise ProfileError("um valor de preferência local é inválido")
        current = _entry(state, key)
        if _same_json(current, after):
            continue
        if not _same_json(current, before):
            conflicts.append(key)
            continue
        _set_entry(revised, key, after)
    if conflicts:
        return {"ok": False, "error": "as mesmas preferências mudaram em outro lugar",
                "conflict": True, "conflictKeys": sorted(conflicts)}
    changed = not _same_json(revised, state)
    if changed and not original:
        revised.setdefault("welcomeSeen", False)
    written = original
    if changed:
        try:
            written = _json_bytes(revised)
        except (ValueError, UnicodeError, RecursionError) as exc:
            raise ProfileError("um valor de preferência local é inválido") from exc
        if len(written) > MAX_LOCAL_STATE_BYTES:
            raise ProfileError("as preferências locais estão grandes demais")
        _atomic_write(shell_json_path(), written)
    # Local change detector only. Qt.md5() hashes the same UTF-8 bytes.
    return {"ok": True, "error": "", "changed": changed,
            "previousRevision": hashlib.md5(original, usedforsecurity=False).hexdigest(),
            "revision": hashlib.md5(written, usedforsecurity=False).hexdigest()}


def _display_value(key: str, value):
    if key == "lookId":
        return PUBLIC_BASES.get(value, "Estilo local") if value else None
    if key in ASSET_KEYS.values():
        # The diff must never expose paths in the user's HOME.
        return "imagem atual" if value else None
    return value


def _plan(path_str: str, include_backdrop: bool, include_jay: bool, connector: str,
          snapshot: dict | None) -> dict:
    if not isinstance(path_str, str) or not path_str.strip() or "\0" in path_str:
        raise ProfileError("informe o caminho do perfil")
    path = Path(path_str).expanduser().resolve()
    parsed, warnings = _parse_profile_file(path, check_assets=include_backdrop)
    disk = _read_shell_json()
    current = _effective_state(disk, snapshot)
    changes = []
    shell_updates = copy.deepcopy(parsed["shell"])
    # Full legacy looks encode both spacings in the margin. A partial edit
    # (e.g. end margins alone) must not change the other two controls.
    if {"barMargin", "barStyle"} <= shell_updates.keys() and not (
            {"barScreenGap", "barWindowGap"} & shell_updates.keys()):
        bar = {**current, **shell_updates}
        margin = 0 if bar["barStyle"] == "flush" else bar["barMargin"]
        attached = bar["barStyle"] == "concave" or (
                    bar["barStyle"] == "inset" and bar.get("barTheme", "material") == "material"
                    and bar.get("barEdge", "top") in ("top", "bottom"))
        shell_updates["barScreenGap"] = 0 if attached else margin
        shell_updates["barWindowGap"] = 2 * margin if attached else margin
    if LAYOUT_KEYS.intersection(shell_updates):
        old_deck = current.get("deckStyle", 0)
        deck = shell_updates.get("deckStyle", old_deck)
        layouts = copy.deepcopy(shell_updates.get("bars", current.get("bars", INITIAL_BARS)))
        if "bars" not in shell_updates and "bars" not in current and _valid_groups(current.get("groups")):
            layouts[old_deck] = current["groups"]
        if "groups" in shell_updates:
            layouts[deck] = shell_updates["groups"]
        # DesktopProfile writes this duplicate group into the *new* active deck
        # on load. Couple it to the selected index even for deckStyle-only TOML.
        shell_updates["bars"] = layouts
        shell_updates["groups"] = layouts[deck]

    if "base" in parsed["meta"]:
        shell_updates["lookId"] = parsed["meta"]["base"]

    assets = parsed["assets"]
    backdrop_updates = {}
    preview_backdrop = {}
    if include_backdrop:
        backdrop_updates.update(parsed["backdrop"])
        # The runtime prioritizes dynamicColors over a fixed palette. Reflect the
        # same decision in the preview, the journal and the file on disk.
        if shell_updates.get("dynamicColors"):
            backdrop_updates["follow"] = True
        elif backdrop_updates.get("follow") is False and current.get("dynamicColors"):
            shell_updates.setdefault("dynamicColors", False)
        preview_backdrop.update(backdrop_updates)
        for asset, data in assets.items():
            backdrop_updates[ASSET_KEYS[asset]] = str(_asset_cache_path(data, asset))
            preview_backdrop[asset] = data["path"]
    else:
        shell_updates.pop("dynamicColors", None)

    # Without a valid companion image a profile must not reactivate an
    # arbitrary icon left on the receiving computer.
    if shell_updates.get("launcherIcon") == "custom" and "launcherIconPath" not in backdrop_updates:
        shell_updates.pop("launcherIcon")
        shell_updates.pop("launcherIconTint", None)
    shell_updates.update(backdrop_updates)
    for key, after in sorted(shell_updates.items()):
        before = current.get(key)
        if before == after:
            continue
        changes.append({
            "section": "backdrop" if key in BACKDROP_KEYS or key == "dynamicColors" else "shell",
            "key": key, "label": SHELL_LABELS.get(key, key),
            "before": _display_value(key, before),
            "after": "imagem do perfil" if key in ASSET_KEYS.values() else after,
        })
    jay = {}
    jay_state = None
    if include_jay and parsed["jay"]:
        fields = _profile_jay_fields()
        if not connector and any(fields[key].get("path", "").startswith("monitor.") for key in parsed["jay"]):
            warnings.append("Os ajustes de monitor não serão aplicados sem uma tela de destino.")
        try:
            jay_state = jay_config.read_state(connector)
        except jay_config.JayError as exc:
            warnings.append(f"Não foi possível verificar os ajustes do Jay: {exc}")
        if jay_state:
            for key, after in sorted(parsed["jay"].items()):
                if not connector and fields[key].get("path", "").startswith("monitor."):
                    continue
                before = jay_state["values"].get(key)
                if before != after:
                    jay[key] = {"before": before, "after": after}
                    changes.append({"section": "jay", "key": key, "label": fields[key].get("label", key),
                                    "before": before, "after": after})
    affected = set(shell_updates)
    if PALETTE_KEYS.intersection(affected):
        affected.update(PALETTE_KEYS)
    if LAYOUT_KEYS.intersection(affected):
        affected.update(LAYOUT_KEYS)
    identity = {
        "source": parsed["source_hash"], "path": str(path), "backdrop": include_backdrop, "jay": include_jay,
        "connector": connector if include_jay else "", "assets": assets,
        "disk": {key: _entry(disk, key) for key in sorted(affected)},
        "current": {key: _entry(current, key) for key in sorted(affected)},
        "jayRevision": jay_state["revision"] if jay_state else None,
    }
    return {
        "path": path, "parsed": parsed, "warnings": warnings, "disk": disk, "current": current,
        "updates": shell_updates, "affected": affected, "assets": assets, "previewBackdrop": preview_backdrop,
        "jay": jay, "jayState": jay_state, "diff": changes,
        "token": hashlib.sha256(_json_bytes(identity)).hexdigest(),
        "hasBackdrop": bool(parsed["backdrop"] or assets or "dynamicColors" in parsed["shell"]),
    }


_NATIVE_HISTORY = "O último perfil inclui ajustes do Jay. Restaure-o numa sessão Jay antes de trocar de perfil."
_NATIVE_UNAVAILABLE = "Não é possível alterar ajustes do Jay nesta sessão."


def _undo_info(*, strict=False) -> tuple[bool, str, bool]:
    try:
        data = json.loads(_read_bounded(undo_path(), MAX_PROFILE_BYTES))
        if not isinstance(data, dict) or data.get("version") != 2:
            raise ValueError
        native = bool(data.get("jay"))
        return bool(data.get("shell") or native), str(data.get("applied_name") or ""), native
    except FileNotFoundError:
        return False, "", False
    except (OSError, ValueError, RecursionError) as exc:
        if strict:
            raise ProfileError("não consegui ler o backup do perfil") from exc
        return False, "", False


# ---------------------------------------------------------------------------
# Operacoes
# ---------------------------------------------------------------------------


def list_profiles() -> dict:
    root = profiles_dir()
    items = []
    if root.is_dir():
        candidates = sorted(root.glob("*/perfil.toml")) + sorted(root.glob("*.toml")) + sorted(root.glob("*.json"))
        seen = set()
        for path in candidates:
            if path.is_symlink() or path.parent.is_symlink():
                continue
            resolved = path.resolve()
            if resolved in seen or not resolved.is_relative_to(root.resolve()):
                continue
            seen.add(resolved)
            try:
                parsed, warnings = _parse_profile_file(path, check_assets=False)
            except ProfileError:
                continue
            items.append({
                "path": str(path),
                "name": parsed["meta"]["name"],
                "created": parsed["meta"]["created"],
                "summary": _summary_of(parsed["shell"], parsed["backdrop"], parsed["jay"]),
                "warnings": warnings,
                "managed": True,
            })
    items.sort(key=lambda it: (it.get("created") or "", it["name"]), reverse=True)
    can_undo, undo_name, undo_native = _undo_info()
    return {
        "ok": True,
        "error": "",
        "profilesDir": str(root),
        "items": items,
        "canUndo": can_undo,
        "undoRequiresJay": undo_native,
        "undoName": undo_name,
    }


def export_profile(
    name: str,
    include_assets: bool = True,
    include_jay: bool = False,
    target_path: str = "",
    connector: str = "",
    snapshot: dict | None = None,
    include_personal_assets: bool = False,
) -> dict:
    clean_name = str(name or "").strip()[:48]
    if not clean_name:
        raise ProfileError("dê um nome ao perfil antes de exportar")

    current = snapshot if isinstance(snapshot, dict) else _read_shell_json()
    shell_data = _portable_shell_section(current)
    if not shell_data:
        raise ProfileError("salve ao menos uma preferência antes de exportar")

    if target_path:
        dest = Path(target_path).expanduser()
        if dest.is_dir():
            dest = dest / "perfil.toml"
        elif dest.suffix.lower() not in (".toml", ".json"):
            dest = dest.with_suffix(".toml")
        bundle_dir = dest.parent
        if dest.exists() or dest.is_symlink():
            raise ProfileError("esse arquivo já existe; escolha outro destino")
    else:
        slug = _slugify(clean_name)
        root = profiles_dir()
        root.mkdir(parents=True, exist_ok=True, mode=0o700)
        if root.is_symlink():
            raise ProfileError("a pasta de perfis não pode ser um link")
        for i in range(1, 10001):
            bundle_dir = root / (slug if i == 1 else f"{slug}-{i}")
            try:
                bundle_dir.mkdir(mode=0o700)
                break
            except FileExistsError:
                continue
        else:
            raise ProfileError("não encontrei um nome livre na pasta de perfis")
        dest = bundle_dir / "perfil.toml"

    bundle_dir.mkdir(parents=True, exist_ok=True)
    assets_dir = bundle_dir / "assets"

    backdrop: dict = {}
    warnings = []
    scheme = current.get("scheme")
    if isinstance(scheme, str) and scheme in SCHEMES:
        backdrop["scheme"] = scheme
    colors = _clean_colors(current.get("colors"))
    if colors:
        backdrop["colors"] = colors
    follow = current.get("follow")
    if follow is True or (follow is False and colors):
        backdrop["follow"] = follow
    oled = current.get("oled")
    if type(oled) is bool:
        backdrop["oled"] = oled

    for key, state_key in ASSET_KEYS.items():
        if key == "launcherFile" and shell_data.get("launcherIcon") != "custom":
            continue
        if not (include_assets if key in {"wallpaper", "launcherFile"} else include_personal_assets):
            continue
        if not current.get(state_key):
            continue
        try:
            ref = _copy_asset_to_bundle(current[state_key], assets_dir, key)
            if ref:
                backdrop[key] = ref
        except ProfileError as exc:
            warnings.append(f"{ASSET_LABELS[key]} não incluído: {exc}.")

    if shell_data.get("launcherIcon") == "custom" and "launcherFile" not in backdrop:
        shell_data.pop("launcherIcon")
        shell_data.pop("launcherIconTint", None)

    jay_data = {}
    if include_jay:
        try:
            state = jay_config.read_state(connector or "")
            jay_data = _clean_jay_section(state.get("values", {}))
            fields = _profile_jay_fields()
            jay_data = {fid: val for fid, val in jay_data.items()
                        if not fields[fid].get("path", "").startswith("monitor.")}
        except jay_config.JayError as exc:
            warnings.append(f"Ajustes do Jay não incluídos: {exc}")

    doc_data = {
        "meta": {
            "name": clean_name,
            "created": datetime.now().replace(microsecond=0).isoformat(),
        },
        "shell": shell_data,
        "backdrop": backdrop,
        "jay": jay_data,
    }

    base = current.get("lookId")
    if isinstance(base, str) and base:
        doc_data["meta"]["base"] = base if base in PUBLIC_BASES else "profile"

    if dest.suffix.lower() == ".json":
        payload = copy.deepcopy(doc_data)
        payload["format"] = PROFILE_FORMAT
        payload["version"] = PROFILE_VERSION
        text = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    else:
        text = _format_toml(doc_data)

    if not target_path:
        ownership = {
            ref: hashlib.sha256(_asset_bytes(bundle_dir / ref)).hexdigest()
            for key in ASSET_KEYS if (ref := backdrop.get(key))
        }
        if ownership:
            _atomic_write(bundle_dir / MANAGED_ASSETS, _json_bytes(ownership))
    _atomic_write(dest, text.encode("utf-8"), mode=0o600)
    return {
        "ok": True,
        "error": "",
        "path": str(dest),
        "name": clean_name,
        "summary": _summary_of(shell_data, backdrop, jay_data),
        "preview": text[:4000],
        "previewTruncated": len(text) > 4000,
        "warnings": warnings,
    }


def inspect_profile(path_str: str, include_backdrop: bool = True, include_jay: bool = True,
                    connector: str = "", snapshot: dict | None = None) -> dict:
    plan = _plan(path_str, include_backdrop, include_jay, connector, snapshot)
    parsed = plan["parsed"]
    effective = dict(plan["current"], **plan["updates"])
    backdrop = plan["previewBackdrop"]
    can_undo, undo_name, undo_native = _undo_info()
    return {
        "ok": True,
        "error": "",
        "path": str(plan["path"]),
        "name": parsed["meta"]["name"],
        "created": parsed["meta"]["created"],
        "summary": _summary_of(effective, backdrop, plan["jay"]),
        "changes": [f'{item["label"]}: {item["before"]} → {item["after"]}' for item in plan["diff"]],
        "diff": plan["diff"],
        "planToken": plan["token"],
        "effectiveShell": _clean_shell_section(effective),
        "effectiveBackdrop": backdrop,
        "warnings": plan["warnings"],
        "hasBackdrop": plan["hasBackdrop"],
        "hasJay": bool(parsed["jay"]),
        "preview": parsed["raw_text"][:4000],
        "previewTruncated": len(parsed["raw_text"]) > 4000,
        "canUndo": can_undo,
        "undoRequiresJay": undo_native,
        "undoName": undo_name,
    }


def _prior_entry(disk: dict, current: dict, key: str) -> dict:
    before = _entry(disk, key)
    if not before["present"] and key in current:
        return _entry(current, key)
    return before


@_profile_transaction()
def apply_profile(
    path_str: str,
    include_backdrop: bool = True,
    include_jay: bool = True,
    connector: str = "",
    plan_token: str = "",
    snapshot: dict | None = None,
    *,
    allow_jay: bool = True,
) -> dict:
    # Re-read under the transaction lock; another window may have changed
    # the sole undo record after the visual preview was calculated.
    had_undo, undo_name, undo_native = _undo_info(strict=not allow_jay)
    if not allow_jay:
        if include_jay:
            raise ProfileError(_NATIVE_UNAVAILABLE)
        if undo_native:
            raise ProfileError(_NATIVE_HISTORY)
    plan = _plan(path_str, include_backdrop, include_jay, connector, snapshot)
    if plan_token and plan_token != plan["token"]:
        raise ProfileError("o perfil ou as preferências mudaram; inspecione o arquivo novamente")
    parsed = plan["parsed"]
    warnings = plan["warnings"]
    updates = plan["updates"]
    for key, asset in plan["assets"].items():
        _install_asset_to_cache(asset, key)

    shell_path = shell_json_path()
    shell_existed = shell_path.is_file()
    disk = _read_shell_json()
    if any(_entry(disk, key) != _entry(plan["disk"], key) for key in plan["affected"]):
        raise ProfileError("as preferências mudaram durante a aplicação; inspecione novamente")
    journal_shell = {}
    merged = dict(disk)
    for key, val in updates.items():
        if _entry(disk, key) == {"present": True, "value": val}:
            continue
        # A fresh desktop may have defaults in memory but no shell.json yet.
        # Persist just the prior visual values needed to undo the patch.
        journal_shell[key] = {"before": _prior_entry(disk, plan["current"], key), "after": val}
        merged[key] = val

    linked = {}
    for group, keys in (("layout", LAYOUT_KEYS), ("palette", PALETTE_KEYS)):
        if keys.intersection(journal_shell):
            linked[group] = {
                "before": {key: _prior_entry(disk, plan["current"], key) for key in sorted(keys)},
                "after": {key: _entry(merged, key) for key in sorted(keys)},
            }
    if "palette" in linked:
        linked["palette"]["derivedColors"] = bool(
            merged.get("follow", plan["current"].get("follow", True))
            or merged.get("dynamicColors", plan["current"].get("dynamicColors", False))
        )
    journal = {
        "version": 2,
        "applied_name": parsed["meta"]["name"],
        "shell_existed": shell_existed,
        "shell": journal_shell,
        "linked": linked,
        "jay": {},
    }
    previous_undo = None
    if undo_path().is_file():
        try:
            previous_undo = _read_bounded(undo_path(), MAX_PROFILE_BYTES)
        except OSError:
            pass
    planned_jay = plan["jay"]
    if journal_shell:
        # Applying a profile via the CLI can precede the first shell session.
        if not shell_existed:
            merged["welcomeSeen"] = False
        merged["version"] = 1
        shell_bytes = _json_bytes(merged)
        _atomic_write(undo_path(), _json_bytes(journal))
        try:
            _atomic_write(shell_path, shell_bytes)
        except ProfileError:
            if previous_undo:
                _atomic_write(undo_path(), previous_undo)
            else:
                undo_path().unlink(missing_ok=True)
            raise

    applied_jay = False
    if planned_jay:
        state = plan["jayState"]
        journal["jay"] = {
            "connector": connector, "existed": state["exists"], "before_revision": state["revision"],
            "fields": planned_jay,
        }
        # Record the intended patch before touching Jay. The whole TOML
        # (including unrelated commands) never enters the profile journal.
        try:
            _atomic_write(undo_path(), _json_bytes(journal))
            result = jay_config.save_state(
                connector, state["revision"], {key: val["after"] for key, val in planned_jay.items()}
            )
            applied_jay = True
            journal["jay"]["after_revision"] = result["revision"]
        except (ProfileError, jay_config.JayError) as exc:
            warnings.append(f"Ajustes do Jay não aplicados: {exc}")
            journal["jay"] = {}
        try:
            if journal_shell or applied_jay:
                _atomic_write(undo_path(), _json_bytes(journal))
            elif previous_undo:
                _atomic_write(undo_path(), previous_undo)
            else:
                undo_path().unlink(missing_ok=True)
        except (OSError, ProfileError):
            warnings.append("Não consegui atualizar todos os dados de desfazer.")

    changed = bool(journal_shell or applied_jay)
    return {
        "ok": True,
        "error": "",
        "name": parsed["meta"]["name"],
        "summary": _summary_of(_effective_state(merged, None), plan["previewBackdrop"], planned_jay if applied_jay else {}),
        "appliedJay": applied_jay,
        "changed": changed,
        "warnings": warnings,
        "canUndo": changed or had_undo,
        "undoRequiresJay": applied_jay if changed else undo_native,
        "undoName": parsed["meta"]["name"] if changed else undo_name,
    }


@_profile_transaction()
def undo_profile(*, allow_jay: bool = True) -> dict:
    up = undo_path()
    if not up.is_file():
        raise ProfileError("não há aplicação de perfil para desfazer")
    try:
        record = json.loads(_read_bounded(up, MAX_PROFILE_BYTES))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ProfileError("não consegui ler o backup do perfil") from exc
    if not isinstance(record, dict) or record.get("version") != 2:
        raise ProfileError("este backup antigo não pode ser restaurado sem sobrescrever suas alterações")

    if record.get("jay") and not allow_jay:
        # Never undo half a profile or consume the journal of another backend.
        raise ProfileError(_NATIVE_HISTORY)

    warnings = []
    shell_records = record.get("shell")
    shell_path = shell_json_path()
    if isinstance(shell_records, dict) and shell_records:
        shell = _read_shell_json()
        changed = False
        linked = record.get("linked")
        handled = set()
        if isinstance(linked, dict):
            for group, keys, warning in (
                ("layout", LAYOUT_KEYS, "O layout da barra foi alterado depois e ficou como está."),
                ("palette", PALETTE_KEYS, "O fundo ou a paleta foi alterado depois e ficou como está."),
            ):
                if group not in linked:
                    continue
                handled.update(keys)
                try:
                    before = {key: _local_entry(linked[group]["before"][key]) for key in keys}
                    after = {key: _local_entry(linked[group]["after"][key]) for key in keys}
                except (ProfileError, TypeError, KeyError):
                    warnings.append(warning)
                    continue
                # While still following the same wallpaper/scheme, Matugen may
                # have written new cache colors. Changing any mode/anchor
                # (including freezing the palette) is a real user conflict.
                automatic = group == "palette" and linked[group].get("derivedColors") is True
                match_keys = keys - {"colors"} if automatic else keys
                if any(not _same_json(_entry(shell, key), after[key]) for key in match_keys):
                    warnings.append(warning)
                    continue
                for key in keys:
                    if not _same_json(_entry(shell, key), before[key]):
                        _set_entry(shell, key, before[key])
                        changed = True
        untouched = (key for key, change in shell_records.items()
                     if key in SHELL_UNDO_KEYS and key not in handled and isinstance(change, dict)
                     and isinstance(change.get("before"), dict) and "after" in change)
        layout_conflict = any(
            key in LAYOUT_KEYS - handled and _entry(shell, key) != {"present": True, "value": change.get("after")}
            for key, change in shell_records.items() if isinstance(change, dict)
        )
        if layout_conflict:
            warnings.append("O layout da barra foi alterado depois e ficou como está.")
        for key in untouched:
            change = shell_records[key]
            if layout_conflict and key in LAYOUT_KEYS:
                continue
            if _entry(shell, key) != {"present": True, "value": change["after"]}:
                warnings.append(f"{SHELL_LABELS.get(key, key)} foi alterado depois e ficou como está.")
                continue
            before = change["before"]
            if before.get("present") is True and "value" in before:
                shell[key] = before["value"]
            else:
                shell.pop(key, None)
            changed = True
        if changed:
            if not record.get("shell_existed") and set(shell) == {"version"}:
                shell_path.unlink(missing_ok=True)
            else:
                _atomic_write(shell_path, _json_bytes(shell))

    jay_restored = False
    jay_record = record.get("jay")
    if isinstance(jay_record, dict) and jay_record.get("fields"):
        try:
            connector = str(jay_record.get("connector") or "")
            state = jay_config.read_state(connector)
            if not state["exists"] or state["revision"] == jay_record.get("before_revision"):
                pass
            elif not jay_record.get("existed") and state["revision"] == jay_record.get("after_revision"):
                jay_config.config_path().unlink()
                jay_restored = True
            else:
                restore = {}
                fields = _profile_jay_fields()
                for key, change in jay_record["fields"].items():
                    if key not in fields or not isinstance(change, dict) or not {"before", "after"} <= change.keys():
                        continue
                    if state["values"].get(key) == change["after"]:
                        restore[key] = change["before"]
                    else:
                        warnings.append(f'{fields[key].get("label", key)} do Jay foi alterado depois e ficou como está.')
                if restore:
                    jay_config.save_state(connector, state["revision"], restore)
                    jay_restored = True
        except (OSError, jay_config.JayError) as exc:
            warnings.append(f"Não consegui desfazer os ajustes do Jay: {exc}")
            # Retry only the part that has not been undone yet.
            record["shell"] = {}
            _atomic_write(up, _json_bytes(record))
            return {"ok": True, "error": "", "restoredName": str(record.get("applied_name") or ""),
                    "jayRestored": False, "canUndo": True, "undoRequiresJay": True,
                    "undoName": str(record.get("applied_name") or ""),
                    "warnings": warnings}

    try:
        up.unlink()
    except OSError:
        pass

    return {
        "ok": True,
        "error": "",
        "restoredName": str(record.get("applied_name") or ""),
        "jayRestored": jay_restored,
        "canUndo": False,
        "undoRequiresJay": False,
        "warnings": warnings,
    }


def delete_profile(path_str: str) -> dict:
    if not isinstance(path_str, str) or not path_str.strip() or "\0" in path_str:
        raise ProfileError("informe o perfil a excluir")
    root = profiles_dir()
    incoming = Path(path_str).expanduser()
    if root.is_symlink() or incoming.is_symlink() or incoming.parent.is_symlink():
        raise ProfileError("só é possível excluir perfis gerenciados pela shell")
    root = root.resolve()
    target = incoming.resolve()
    is_bundle = target.name == "perfil.toml" and target.parent.parent == root
    is_flat = target.parent == root and target.suffix.lower() in {".json", ".toml"}
    if not (is_bundle or is_flat):
        raise ProfileError("só é possível excluir perfis gerenciados pela shell")
    _parse_profile_file(target, check_assets=False)
    target.unlink()
    if is_bundle:
        assets = target.parent / "assets"
        marker = target.parent / MANAGED_ASSETS
        if assets.is_dir() and not assets.is_symlink():
            try:
                owned_refs = json.loads(_read_bounded(marker, 4096))
            except (OSError, UnicodeDecodeError, ValueError):
                owned_refs = {}
            if not isinstance(owned_refs, dict):
                owned_refs = {}
            for ref, sha in owned_refs.items():
                if not re.fullmatch(r"assets/(?:wallpaper|avatar|portrait|launcherFile)(?:-[0-9a-f]{64})?\.(?:png|jpe?g|webp)", ref):
                    continue
                owned = target.parent / ref
                try:
                    if hashlib.sha256(_asset_bytes(owned)).hexdigest() == sha:
                        owned.unlink()
                except (OSError, ProfileError):
                    pass
            try:
                if marker.is_file() and not marker.is_symlink():
                    marker.unlink()
                assets.rmdir()
            except OSError:
                pass  # The folder may contain assets that do not belong to this profile.
        try:
            target.parent.rmdir()
        except OSError:
            pass  # Never recursively remove files alongside the manifest.
    return {"ok": True, "error": ""}


def _selection(request: dict) -> dict:
    for key in ("includeBackdrop", "includeJay"):
        if key in request and type(request[key]) is not bool:
            raise ProfileError("as opções de aplicação precisam ser booleanas")
    return {
        "include_backdrop": request.get("includeBackdrop", True),
        "include_jay": request.get("includeJay", True),
        "connector": str(request.get("connector") or ""),
        "snapshot": request.get("snapshot") if isinstance(request.get("snapshot"), dict) else None,
    }


def handle_request(request: dict) -> dict:
    if not isinstance(request, dict):
        raise ProfileError("pedido inválido")
    op = request.get("op")
    # Legacy local CLI callers keep their existing Jay behavior. Portable
    # frontends must explicitly pass their eligibility, never a truthy string.
    allow_jay = request.get("allowJay", True)
    if type(allow_jay) is not bool:
        raise ProfileError("as opções de aplicação precisam ser booleanas")
    if not allow_jay and op in ("export", "inspect", "apply") and request.get("includeJay", op != "export"):
        raise ProfileError(_NATIVE_UNAVAILABLE)
    if op == "saveLocal":
        try:
            return save_local(request.get("changes"))
        except ProfileBusy as exc:
            return {"ok": False, "busy": True, "error": str(exc)}
    if op == "list":
        return list_profiles()
    if op == "export":
        return export_profile(
            name=request.get("name", ""),
            include_assets=bool(request.get("includeAssets", True)),
            include_jay=bool(request.get("includeJay", False)),
            target_path=str(request.get("path") or ""),
            connector=str(request.get("connector") or ""),
            snapshot=request.get("snapshot") if isinstance(request.get("snapshot"), dict) else None,
            include_personal_assets=request.get("includePersonalAssets") is True,
        )
    if op == "inspect":
        return inspect_profile(request.get("path", ""), **_selection(request))
    if op == "apply":
        token = request.get("planToken", "")
        if not isinstance(token, str) or (token and not re.fullmatch(r"[0-9a-f]{64}", token)):
            raise ProfileError("a inspeção é inválida; inspecione o arquivo novamente")
        return apply_profile(
            path_str=request.get("path", ""),
            plan_token=token,
            allow_jay=allow_jay,
            **_selection(request),
        )
    if op == "undo":
        return undo_profile(allow_jay=allow_jay)
    if op == "delete":
        return delete_profile(request.get("path", ""))
    raise ProfileError("operação desconhecida")


def _respond(payload: dict) -> None:
    line = json.dumps(payload, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    sys.stdout.buffer.write((line + "\n").encode("utf-8"))
    sys.stdout.buffer.flush()


def main(argv=None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    request = None
    try:
        if len(args) != 1 or not args[0].strip():
            raise ProfileError("pedido ausente")
        try:
            if args == ["-"]:
                line = sys.stdin.buffer.readline(MAX_LOCAL_REQUEST_BYTES + 1)
                if not line or len(line) > MAX_LOCAL_REQUEST_BYTES:
                    raise ProfileError("pedido vazio ou grande demais")
                request = json.loads(line.decode("utf-8"))
                if len(line) > MAX_REQUEST_BYTES and (
                    not isinstance(request, dict) or request.get("op") != "saveLocal"
                ):
                    raise ProfileError("pedido vazio ou grande demais")
            else:
                request = json.loads(args[0])
                if isinstance(request, dict) and request.get("op") == "saveLocal":
                    raise ProfileError("as preferências locais devem ser enviadas pela entrada padrão")
        except (UnicodeDecodeError, ValueError) as exc:
            raise ProfileError("pedido inválido") from exc
        payload = handle_request(request)
    except ProfileError as err:
        payload = {"ok": False, "error": str(err)}
    except Exception:
        if os.environ.get("JAY_CONFIG_DEBUG") == "1" and (
            not isinstance(request, dict) or request.get("op") != "saveLocal"
        ):
            traceback.print_exc()
        payload = {"ok": False, "error": "erro interno ao processar o perfil"}
    _respond(payload)
    return 0


if __name__ == "__main__":
    sys.exit(main())
