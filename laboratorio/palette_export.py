"""Exportador local de temas da Ananta a partir de uma paleta Material.

CLI: le um JSON em stdin e escreve UMA linha JSON em stdout. So grava dentro
da subpasta Ananta do diretorio absoluto escolhido; nunca recarrega apps,
nunca chama subprocessos, rede ou IPC.
"""
from __future__ import annotations

import base64
import colorsys
import hashlib
import json
import os
import re
import stat
import sys
import tempfile

GENERATOR = "palette_export"
SUBDIR = "Ananta"
STATE_NAME = ".ananta-state.json"
TMP_PREFIX = ".ananta-tmp-"

MAX_INPUT_BYTES = 128 * 1024
MAX_PATH_CHARS = 1024
MAX_COLORS = 64
MAX_TEMPLATES = 32
MAX_TEMPLATE_BYTES = 64 * 1024
MAX_OUTPUT_BYTES = 64 * 1024
MAX_TOTAL_OUTPUT_BYTES = 192 * 1024
MAX_BACKUP_BYTES = 256 * 1024
MAX_STATE_BYTES = 512 * 1024
MAX_FILES = 64
PREVIEW_MAX_CHARS = 8000

HEX_RE = re.compile(r"#[0-9a-fA-F]{6}")
NAME_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}")
TOKEN_RE = re.compile(r"([a-z][a-z0-9_]*)(?:\.(hex|rgb))?")

ALL_FORMATS = (
    "gtk", "qt", "kitty", "alacritty", "foot", "ghostty", "hyprland",
    "waybar", "vscode", "css", "json", "terminal",
    "emacs", "neovim", "wezterm", "zed", "firefox", "pywal", "discord",
    "fcitx5", "qtct", "custom",
)
REQUEST_KEYS = frozenset({"action", "colors", "dark", "formats", "directory", "templates"})

BUILTIN_FILES = {
    "gtk": ("gtk-3.0.css", "gtk-4.0.css"),
    "qt": ("kde.colors", "qt.qss"),
    "kitty": ("kitty.conf",),
    "alacritty": ("alacritty.toml",),
    "foot": ("foot.ini",),
    "ghostty": ("ghostty.conf",),
    "hyprland": ("hyprland.conf",),
    "waybar": ("waybar.css",),
    "vscode": ("vscode-theme.json",),
    "css": ("colors.css",),
    "json": ("palette.json",),
    "terminal": ("base16.yaml",),
    "emacs": ("ananta-theme.el",),
    "neovim": ("ananta.lua",),
    "wezterm": ("wezterm.toml",),
    "zed": ("zed-theme.json",),
    "firefox": ("firefox-userChrome.css",),
    "pywal": ("pywal-colors.json",),
    "discord": ("discord.css",),
    "fcitx5": ("fcitx5-theme.conf",),
    "qtct": ("qtct-colors.conf",),
}
BUILTIN_OUTPUT_NAMES = frozenset(n for names in BUILTIN_FILES.values() for n in names)

ROLE_ORDER = (
    "primary", "on_primary", "primary_container", "on_primary_container",
    "primary_fixed", "primary_fixed_dim", "on_primary_fixed", "on_primary_fixed_variant",
    "secondary", "on_secondary", "secondary_container", "on_secondary_container",
    "secondary_fixed", "secondary_fixed_dim", "on_secondary_fixed", "on_secondary_fixed_variant",
    "tertiary", "on_tertiary", "tertiary_container", "on_tertiary_container",
    "tertiary_fixed", "tertiary_fixed_dim", "on_tertiary_fixed", "on_tertiary_fixed_variant",
    "error", "on_error", "error_container", "on_error_container",
    "surface", "on_surface", "surface_variant", "on_surface_variant", "surface_dim",
    "surface_bright", "surface_container_lowest", "surface_container_low",
    "surface_container", "surface_container_high", "surface_container_highest",
    "outline", "outline_variant", "shadow", "scrim",
    "inverse_surface", "inverse_on_surface", "inverse_primary",
    "background", "on_background", "hover", "on_hover", "source_color",
)
ROLE_SET = frozenset(ROLE_ORDER)
BASE16_KEYS = tuple(f"base0{i:X}" for i in range(16))


class ExportError(Exception):
    def __init__(self, reason: str, detail: str = ""):
        super().__init__(detail)
        self.reason = reason
        self.detail = detail


# ---------------------------------------------------------------------------
# Cores e papeis derivados

def _parse_hex(value: str) -> tuple[int, int, int]:
    return int(value[1:3], 16), int(value[3:5], 16), int(value[5:7], 16)


def _to_hex(rgb) -> str:
    return "#{:02x}{:02x}{:02x}".format(*(max(0, min(255, int(c))) for c in rgb))


def _mix(a: str, b: str, t: float) -> str:
    ra, rb = _parse_hex(a), _parse_hex(b)
    return _to_hex(int(ra[i] + (rb[i] - ra[i]) * t + 0.5) for i in range(3))


def _mute(value: str, t: float) -> str:
    r, g, b = _parse_hex(value)
    gray = int(0.299 * r + 0.587 * g + 0.114 * b + 0.5)
    return _mix(value, _to_hex((gray, gray, gray)), t)


def _rotate_hue(value: str, degrees: float) -> str:
    r, g, b = (c / 255.0 for c in _parse_hex(value))
    h, l, s = colorsys.rgb_to_hls(r, g, b)
    r, g, b = colorsys.hls_to_rgb((h + degrees / 360.0) % 1.0, l, s)
    return _to_hex((round(r * 255), round(g * 255), round(b * 255)))


def _luminance(value: str) -> float:
    def linear(channel: int) -> float:
        c = channel / 255.0
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = _parse_hex(value)
    return 0.2126 * linear(r) + 0.7152 * linear(g) + 0.0722 * linear(b)


def _contrast(a: str, b: str) -> float:
    la, lb = _luminance(a), _luminance(b)
    if la < lb:
        la, lb = lb, la
    return (la + 0.05) / (lb + 0.05)


def _readable(background: str, candidates) -> str:
    best, best_ratio = None, -1.0
    for candidate in candidates:
        if candidate is None:
            continue
        ratio = _contrast(background, candidate)
        if ratio > best_ratio + 1e-12:
            best, best_ratio = candidate, ratio
    return best


def _rgb_triplet(value: str) -> str:
    return ",".join(str(c) for c in _parse_hex(value))


def _css_rgb(value: str) -> str:
    r, g, b = _parse_hex(value)
    return f"rgb({r}, {g}, {b})"


def validate_colors(colors) -> dict[str, str]:
    if not isinstance(colors, dict) or not colors:
        raise ExportError("invalid", "colors precisa ser um objeto nao vazio")
    if len(colors) > MAX_COLORS:
        raise ExportError("limit", "paleta grande demais")
    result = {}
    for key, value in colors.items():
        if not isinstance(key, str) or key not in ROLE_SET:
            raise ExportError("invalid", f"papel desconhecido: {key!r}")
        if not isinstance(value, str) or not HEX_RE.fullmatch(value):
            raise ExportError("invalid", f"cor invalida em {key}")
        result[key] = value.lower()
    if "primary" not in result:
        raise ExportError("invalid", "primary e obrigatorio")
    return result


def derive_roles(colors: dict[str, str], dark: bool) -> dict[str, str]:
    def given(name):
        return colors.get(name)

    primary = colors["primary"]
    if given("surface"):
        surface = given("surface")
    else:
        surface = _mix(primary, "#000000", 0.82) if dark else _mix(primary, "#ffffff", 0.88)
    on_surface = given("on_surface") or _readable(
        surface, ["#ffffff", "#000000"] if dark else ["#000000", "#ffffff"])
    on_primary = given("on_primary") or _readable(
        primary, [on_surface, "#ffffff", "#000000"] if dark else [on_surface, "#000000", "#ffffff"])
    secondary = given("secondary") or _mute(primary, 0.65)
    on_secondary = given("on_secondary") or _readable(
        secondary, [on_primary, on_surface, "#ffffff", "#000000"])
    tertiary = given("tertiary") or _rotate_hue(primary, 60)
    on_tertiary = given("on_tertiary") or _readable(
        tertiary, [on_primary, on_surface, "#ffffff", "#000000"])

    primary_container = given("primary_container") or _mix(primary, surface, 0.35)
    on_primary_container = given("on_primary_container") or _readable(
        primary_container, [on_primary, on_surface, "#ffffff", "#000000"])
    secondary_container = given("secondary_container") or _mix(secondary, surface, 0.45)
    on_secondary_container = given("on_secondary_container") or _readable(
        secondary_container, [on_secondary, on_surface, "#ffffff", "#000000"])
    tertiary_container = given("tertiary_container") or _mix(tertiary, surface, 0.45)
    on_tertiary_container = given("on_tertiary_container") or _readable(
        tertiary_container, [on_tertiary, on_surface, "#ffffff", "#000000"])

    if dark:
        surfaces = {
            "surface_dim": surface,
            "surface_bright": _mix(surface, "#ffffff", 0.10),
            "surface_container_lowest": _mix(surface, "#000000", 0.22),
            "surface_container_low": _mix(surface, "#000000", 0.11),
            "surface_container": _mix(surface, "#ffffff", 0.04),
            "surface_container_high": _mix(surface, "#ffffff", 0.10),
            "surface_container_highest": _mix(surface, "#ffffff", 0.16),
        }
    else:
        surfaces = {
            "surface_dim": _mix(surface, "#000000", 0.06),
            "surface_bright": surface,
            "surface_container_lowest": _mix(surface, "#ffffff", 0.55),
            "surface_container_low": _mix(surface, "#ffffff", 0.28),
            "surface_container": _mix(surface, "#000000", 0.03),
            "surface_container_high": _mix(surface, "#000000", 0.07),
            "surface_container_highest": _mix(surface, "#000000", 0.12),
        }
    surfaces = {name: given(name) or value for name, value in surfaces.items()}

    surface_variant = given("surface_variant") or _mix(surface, on_surface, 0.12)
    on_surface_variant = given("on_surface_variant") or _mix(on_surface, surface, 0.25)
    outline = given("outline") or _mix(on_surface, surface, 0.45)
    outline_variant = given("outline_variant") or _mix(on_surface, surface, 0.70)
    error = given("error") or ("#f2b8b5" if dark else "#ba1a1a")
    on_error = given("on_error") or _readable(error, ["#000000", "#ffffff"])
    error_container = given("error_container") or _mix(error, surface, 0.45)
    on_error_container = given("on_error_container") or _readable(
        error_container, [on_error, on_surface, "#000000", "#ffffff"])
    background = given("background") or surface
    on_background = given("on_background") or on_surface
    inverse_surface = given("inverse_surface") or on_surface
    inverse_on_surface = given("inverse_on_surface") or surface
    inverse_primary = given("inverse_primary") or primary
    shadow = given("shadow") or "#000000"
    scrim = given("scrim") or "#000000"

    def fixed_family(base: str, base_value: str) -> dict[str, str]:
        fixed = given(f"{base}_fixed") or _mix(base_value, "#ffffff", 0.10)
        fixed_dim = given(f"{base}_fixed_dim") or base_value
        on_fixed = given(f"on_{base}_fixed") or _readable(fixed, ["#000000", "#ffffff"])
        on_fixed_variant = given(f"on_{base}_fixed_variant") or _mix(on_fixed, fixed, 0.25)
        return {
            f"{base}_fixed": fixed,
            f"{base}_fixed_dim": fixed_dim,
            f"on_{base}_fixed": on_fixed,
            f"on_{base}_fixed_variant": on_fixed_variant,
        }

    derived = {
        "primary": primary, "on_primary": on_primary,
        "primary_container": primary_container, "on_primary_container": on_primary_container,
        **fixed_family("primary", primary),
        "secondary": secondary, "on_secondary": on_secondary,
        "secondary_container": secondary_container, "on_secondary_container": on_secondary_container,
        **fixed_family("secondary", secondary),
        "tertiary": tertiary, "on_tertiary": on_tertiary,
        "tertiary_container": tertiary_container, "on_tertiary_container": on_tertiary_container,
        **fixed_family("tertiary", tertiary),
        "error": error, "on_error": on_error,
        "error_container": error_container, "on_error_container": on_error_container,
        "surface": surface, "on_surface": on_surface,
        "surface_variant": surface_variant, "on_surface_variant": on_surface_variant,
        **surfaces,
        "outline": outline, "outline_variant": outline_variant,
        "shadow": shadow, "scrim": scrim,
        "inverse_surface": inverse_surface, "inverse_on_surface": inverse_on_surface,
        "inverse_primary": inverse_primary,
        "background": background, "on_background": on_background,
        "hover": given("hover") or tertiary_container,
        "on_hover": given("on_hover") or on_tertiary_container,
        "source_color": given("source_color") or primary,
    }
    return {name: colors.get(name, derived[name]) for name in ROLE_ORDER}


def base16_colors(roles: dict[str, str]) -> dict[str, str]:
    b = {
        "base00": roles["surface"],
        "base01": roles["surface_container_low"],
        "base02": roles["surface_container_high"],
        "base03": roles["outline"],
        "base04": roles["on_surface_variant"],
        "base05": roles["on_surface"],
        "base06": _mix(roles["on_surface"], roles["surface"], 0.08),
        "base07": roles["on_surface"],
        "base08": roles["error"],
        "base09": _mix(roles["tertiary"], "#ff8a3d", 0.5),
        "base0A": _mix(roles["tertiary"], "#ffd60a", 0.5),
        "base0B": _mix("#2eb35a", roles["primary"], 0.20),
        "base0C": _mix("#2bb3b3", roles["primary"], 0.20),
        "base0D": roles["primary"],
        "base0E": _mix(roles["tertiary"], roles["error"], 0.45),
        "base0F": _mix(roles["primary_container"], roles["error"], 0.35),
    }
    return {key: b[key] for key in BASE16_KEYS}


def ansi_colors(roles: dict[str, str]) -> list[str]:
    b = base16_colors(roles)

    def bright(color: str) -> str:
        return _mix(color, roles["on_surface"], 0.30)

    return [
        b["base00"], b["base08"], b["base0B"], b["base0A"], b["base0D"], b["base0E"], b["base0C"], b["base05"],
        b["base03"], bright(b["base08"]), bright(b["base0B"]), bright(b["base0A"]),
        bright(b["base0D"]), bright(b["base0E"]), bright(b["base0C"]), b["base07"],
    ]


def _theme_name(mode: str) -> str:
    return "Ananta Dark" if mode == "dark" else "Ananta Light"


# ---------------------------------------------------------------------------
# Fragmentos por aplicativo

def _gtk_css(roles: dict[str, str], version: str) -> str:
    defs = [
        ("accent_color", roles["primary"]),
        ("accent_bg_color", roles["primary"]),
        ("accent_fg_color", roles["on_primary"]),
        ("window_bg_color", roles["surface"]),
        ("window_fg_color", roles["on_surface"]),
        ("view_bg_color", roles["surface_container_low"]),
        ("view_fg_color", roles["on_surface"]),
        ("headerbar_bg_color", roles["surface_container"]),
        ("headerbar_fg_color", roles["on_surface"]),
        ("sidebar_bg_color", roles["surface_container_low"]),
        ("sidebar_fg_color", roles["on_surface"]),
        ("card_bg_color", roles["surface_container"]),
        ("card_fg_color", roles["on_surface"]),
        ("dialog_bg_color", roles["surface_container_high"]),
        ("dialog_fg_color", roles["on_surface"]),
        ("popover_bg_color", roles["surface_container_high"]),
        ("popover_fg_color", roles["on_surface"]),
        ("destructive_bg_color", roles["error"]),
        ("destructive_fg_color", roles["on_error"]),
        ("error_color", roles["error"]),
        ("warning_color", base16_colors(roles)["base09"]),
        ("success_color", base16_colors(roles)["base0B"]),
        ("theme_bg_color", roles["surface"]),
        ("theme_fg_color", roles["on_surface"]),
        ("theme_base_color", roles["surface_container_low"]),
        ("theme_text_color", roles["on_surface"]),
        ("theme_selected_bg_color", roles["primary"]),
        ("theme_selected_fg_color", roles["on_primary"]),
        ("insensitive_fg_color", roles["outline"]),
        ("borders", roles["surface_container_highest"]),
    ]
    lines = [f"/* Ananta - fragmento de cores GTK {version} (gerado localmente). */"]
    lines.extend(f"@define-color {name} {value};" for name, value in defs)
    return "\n".join(lines) + "\n"


def _qt_qss(roles: dict[str, str]) -> str:
    return f"""/* Ananta - fragmento QSS para Qt 5/6 (gerado localmente). */
QWidget {{
    color: {roles['on_surface']};
    background-color: {roles['surface']};
    selection-background-color: {roles['primary']};
    selection-color: {roles['on_primary']};
}}
QToolTip {{
    color: {roles['on_surface']};
    background-color: {roles['surface_container_highest']};
    border: 1px solid {roles['outline']};
}}
QPushButton {{
    color: {roles['on_primary']};
    background-color: {roles['primary']};
    border: 1px solid {roles['primary_container']};
}}
QPushButton:hover {{
    color: {roles['on_primary_container']};
    background-color: {roles['primary_container']};
}}
QLineEdit, QTextEdit, QPlainTextEdit {{
    color: {roles['on_surface']};
    background-color: {roles['surface_container_low']};
    border: 1px solid {roles['outline']};
    selection-background-color: {roles['primary']};
    selection-color: {roles['on_primary']};
}}
QMenu {{
    color: {roles['on_surface']};
    background-color: {roles['surface_container_high']};
    border: 1px solid {roles['outline_variant']};
}}
QMenu::item:selected {{
    color: {roles['on_primary']};
    background-color: {roles['primary']};
}}
QHeaderView::section {{
    color: {roles['on_surface']};
    background-color: {roles['surface_container']};
    border: 1px solid {roles['outline_variant']};
}}
"""


def _kde_colors(roles: dict[str, str], mode: str) -> str:
    def rgb(name: str) -> str:
        return _rgb_triplet(roles[name] if name in roles else b[name])

    def section(title: str, bg: str, alt: str, fg: str, inactive: str, active: str,
                link: str, visited: str, negative: str, neutral: str, positive: str,
                focus: str, hover: str) -> list[str]:
        return [
            f"[{title}]",
            f"BackgroundNormal={rgb(bg)}",
            f"BackgroundAlternate={rgb(alt)}",
            f"ForegroundNormal={rgb(fg)}",
            f"ForegroundInactive={rgb(inactive)}",
            f"ForegroundActive={rgb(active)}",
            f"ForegroundLink={rgb(link)}",
            f"ForegroundVisited={rgb(visited)}",
            f"ForegroundNegative={rgb(negative)}",
            f"ForegroundNeutral={rgb(neutral)}",
            f"ForegroundPositive={rgb(positive)}",
            f"DecorationFocus={rgb(focus)}",
            f"DecorationHover={rgb(hover)}",
            "",
        ]

    b = base16_colors(roles)
    lines = [
        "[General]",
        f"ColorScheme=Ananta{'Dark' if mode == 'dark' else 'Light'}",
        f"Name={_theme_name(mode)}",
        "shadeSortColumn=true",
        "",
    ]
    common = dict(fg="on_surface", inactive="on_surface_variant", active="primary", link="primary",
                  visited="tertiary", negative="error", neutral="base09", positive="base0B",
                  focus="primary", hover="primary_container")
    lines += section("Colors:Window", "surface", "surface_container", **common)
    lines += section("Colors:View", "surface_container_low", "surface_container",
                     fg="on_surface", inactive="on_surface_variant", active="primary", link="primary",
                     visited="tertiary", negative="error", neutral="base09", positive="base0B",
                     focus="primary", hover="primary_container")
    lines += section("Colors:Button", "surface_container", "surface_container_high", **common)
    lines += section("Colors:Selection", "primary", "primary_container",
                     fg="on_primary", inactive="on_primary", active="on_primary", link="on_primary",
                     visited="on_primary", negative="on_primary", neutral="on_primary", positive="on_primary",
                     focus="on_primary", hover="on_primary")
    lines += section("Colors:Tooltip", "surface_container_highest", "surface_container_high",
                     fg="on_surface", inactive="on_surface_variant", active="primary", link="primary",
                     visited="tertiary", negative="error", neutral="base09", positive="base0B",
                     focus="primary", hover="primary_container")
    lines += section("Colors:Complementary", "inverse_surface", "inverse_surface",
                     fg="inverse_on_surface", inactive="inverse_on_surface", active="primary", link="primary",
                     visited="tertiary", negative="error", neutral="base09", positive="base0B",
                     focus="primary", hover="primary_container")
    lines += [
        "[WM]",
        f"activeBackground={rgb('primary')}",
        f"activeForeground={rgb('on_primary')}",
        f"inactiveBackground={rgb('surface_container_high')}",
        f"inactiveForeground={rgb('on_surface_variant')}",
        "",
    ]
    return "\n".join(lines)


def _kitty_conf(roles: dict[str, str]) -> str:
    ansi = ansi_colors(roles)
    lines = [
        "# Ananta - fragmento para kitty (gerado localmente).",
        f"background {roles['surface']}",
        f"foreground {roles['on_surface']}",
        f"cursor {roles['primary']}",
        f"cursor_text_color {roles['on_primary']}",
        f"selection_background {roles['primary_container']}",
        f"selection_foreground {roles['on_primary_container']}",
        f"url_color {roles['tertiary']}",
        f"active_border_color {roles['primary']}",
        f"inactive_border_color {roles['outline']}",
        f"bell_border_color {roles['error']}",
    ]
    lines += [f"color{i} {value}" for i, value in enumerate(ansi)]
    return "\n".join(lines) + "\n"


def _alacritty_toml(roles: dict[str, str]) -> str:
    ansi = ansi_colors(roles)
    names = ("black", "red", "green", "yellow", "blue", "magenta", "cyan", "white")
    lines = [
        "# Ananta - fragmento de cores para Alacritty (TOML, 0.13+).",
        "[colors.primary]",
        f'background = "{roles["surface"]}"',
        f'foreground = "{roles["on_surface"]}"',
        "",
        "[colors.cursor]",
        f'text = "{roles["on_primary"]}"',
        f'cursor = "{roles["primary"]}"',
        "",
        "[colors.selection]",
        f'text = "{roles["on_primary_container"]}"',
        f'background = "{roles["primary_container"]}"',
        "",
        "[colors.normal]",
    ]
    lines += [f'{name} = "{ansi[i]}"' for i, name in enumerate(names)]
    lines += ["", "[colors.bright]"]
    lines += [f'{name} = "{ansi[8 + i]}"' for i, name in enumerate(names)]
    return "\n".join(lines) + "\n"


def _foot_ini(roles: dict[str, str]) -> str:
    ansi = ansi_colors(roles)
    lines = [
        "# Ananta - fragmento para foot (gerado localmente).",
        "[main]",
        f"foreground={roles['on_surface']}",
        f"background={roles['surface']}",
        f"selection-foreground={roles['on_primary_container']}",
        f"selection-background={roles['primary_container']}",
        f"cursor={roles['primary']}",
        "",
        "[colors]",
    ]
    lines += [f"regular{i}={ansi[i]}" for i in range(8)]
    lines += [f"bright{i}={ansi[8 + i]}" for i in range(8)]
    return "\n".join(lines) + "\n"


def _ghostty_conf(roles: dict[str, str]) -> str:
    ansi = ansi_colors(roles)
    lines = [
        "# Ananta - fragmento para Ghostty (gerado localmente).",
        f"background = {roles['surface']}",
        f"foreground = {roles['on_surface']}",
        f"cursor-color = {roles['primary']}",
        f"cursor-text = {roles['on_primary']}",
        f"selection-background = {roles['primary_container']}",
        f"selection-foreground = {roles['on_primary_container']}",
    ]
    lines += [f"palette = {i}={value}" for i, value in enumerate(ansi)]
    return "\n".join(lines) + "\n"


def _hypr_color(value: str) -> str:
    return "rgb(" + value[1:] + ")"


def _hyprland_conf(roles: dict[str, str]) -> str:
    lines = ["# Ananta - fragmento para Hyprland (gerado localmente)."]
    lines += [f"$ananta_{name} = {_hypr_color(roles[name])}" for name in ROLE_ORDER]
    lines += [
        "",
        "general {",
        "    col.active_border = $ananta_primary $ananta_tertiary 45deg",
        f"    col.inactive_border = rgba({roles['primary'][1:]}33)",
        "}",
        "",
        "decoration {",
        "    col.shadow = rgba(00000055)",
        "}",
    ]
    return "\n".join(lines) + "\n"


def _waybar_css(roles: dict[str, str]) -> str:
    lines = ["/* Ananta - fragmento para Waybar (style.css), gerado localmente. */"]
    lines += [f"@define-color {name} {roles[name]};" for name in ROLE_ORDER]
    lines += [
        f"@define-color foreground {roles['on_surface']};",
        f"@define-color accent {roles['primary']};",
    ]
    return "\n".join(lines) + "\n"


def _vscode_theme(roles: dict[str, str], mode: str) -> str:
    ansi = ansi_colors(roles)
    b = base16_colors(roles)
    ui = {
        "editor.background": roles["surface"],
        "editor.foreground": roles["on_surface"],
        "editorCursor.foreground": roles["primary"],
        "editor.selectionBackground": roles["primary_container"],
        "editorLineNumber.foreground": roles["outline"],
        "editorLineNumber.activeForeground": roles["primary"],
        "editorWhitespace.foreground": roles["outline_variant"],
        "editorGroupHeader.tabsBackground": roles["surface_container_low"],
        "tab.activeBackground": roles["surface_container"],
        "tab.activeForeground": roles["primary"],
        "tab.inactiveBackground": roles["surface_container_low"],
        "tab.inactiveForeground": roles["on_surface_variant"],
        "activityBar.background": roles["surface_container_low"],
        "activityBar.foreground": roles["on_surface"],
        "activityBar.inactiveForeground": roles["on_surface_variant"],
        "activityBar.activeBorder": roles["primary"],
        "sideBar.background": roles["surface_container_low"],
        "sideBar.foreground": roles["on_surface"],
        "sideBar.border": roles["outline_variant"],
        "statusBar.background": roles["surface_container"],
        "statusBar.foreground": roles["on_surface"],
        "statusBar.debuggingBackground": roles["tertiary"],
        "statusBar.debuggingForeground": roles["on_tertiary"],
        "titleBar.activeBackground": roles["surface_container"],
        "titleBar.activeForeground": roles["on_surface"],
        "titleBar.inactiveBackground": roles["surface_container_low"],
        "titleBar.inactiveForeground": roles["on_surface_variant"],
        "button.background": roles["primary"],
        "button.foreground": roles["on_primary"],
        "button.hoverBackground": roles["primary_container"],
        "button.secondaryBackground": roles["surface_container_high"],
        "button.secondaryForeground": roles["on_surface"],
        "input.background": roles["surface_container_low"],
        "input.foreground": roles["on_surface"],
        "input.border": roles["outline"],
        "focusBorder": roles["primary"],
        "dropdown.background": roles["surface_container_high"],
        "dropdown.foreground": roles["on_surface"],
        "list.activeSelectionBackground": roles["primary_container"],
        "list.activeSelectionForeground": roles["on_primary_container"],
        "list.hoverBackground": roles["surface_container_high"],
        "list.inactiveSelectionBackground": roles["surface_container"],
        "list.inactiveSelectionForeground": roles["on_surface"],
        "list.highlightForeground": roles["primary"],
        "badge.background": roles["primary"],
        "badge.foreground": roles["on_primary"],
        "progressBar.background": roles["primary"],
        "scrollbarSlider.background": roles["surface_container_highest"],
        "scrollbarSlider.hoverBackground": roles["outline"],
        "panel.background": roles["surface"],
        "panel.border": roles["outline_variant"],
        "terminal.background": roles["surface"],
        "terminal.foreground": roles["on_surface"],
        "terminalCursor.foreground": roles["primary"],
        "errorForeground": roles["error"],
        "editorError.foreground": roles["error"],
        "editorWarning.foreground": b["base09"],
        "editorInfo.foreground": roles["primary"],
        "gitDecoration.addedResourceForeground": b["base0B"],
        "gitDecoration.modifiedResourceForeground": b["base09"],
        "gitDecoration.deletedResourceForeground": roles["error"],
    }
    ansi_names = ("ansiBlack", "ansiRed", "ansiGreen", "ansiYellow", "ansiBlue", "ansiMagenta",
                  "ansiCyan", "ansiWhite", "ansiBrightBlack", "ansiBrightRed", "ansiBrightGreen",
                  "ansiBrightYellow", "ansiBrightBlue", "ansiBrightMagenta", "ansiBrightCyan",
                  "ansiBrightWhite")
    for key, value in zip(ansi_names, ansi):
        ui[f"terminal.{key}"] = value
    token_rules = [
        (["comment", "punctuation.definition.comment"], roles["outline"], "italic"),
        (["string", "punctuation.definition.string"], b["base0B"], None),
        (["constant.numeric", "constant.language", "constant.character"], b["base09"], None),
        (["keyword", "storage.type", "storage.modifier"], b["base0E"], None),
        (["entity.name.function", "support.function", "meta.function-call"], roles["primary"], None),
        (["variable", "variable.other"], roles["on_surface"], None),
        (["variable.parameter"], b["base0A"], None),
        (["entity.name.type", "entity.name.class", "support.type", "support.class"], b["base0A"], None),
        (["constant", "variable.other.constant"], b["base09"], None),
        (["entity.name.tag"], b["base08"], None),
        (["entity.other.attribute-name"], b["base0A"], None),
        (["keyword.operator", "operator"], roles["on_surface_variant"], None),
        (["invalid", "invalid.illegal"], roles["error"], None),
    ]
    token_colors = []
    for scopes, foreground, font_style in token_rules:
        settings = {"foreground": foreground}
        if font_style:
            settings["fontStyle"] = font_style
        token_colors.append({"name": scopes[0], "scope": scopes, "settings": settings})
    theme = {
        "name": _theme_name(mode),
        "type": mode,
        "semanticHighlighting": True,
        "colors": ui,
        "tokenColors": token_colors,
    }
    return json.dumps(theme, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def _colors_css(roles: dict[str, str], mode: str) -> str:
    lines = ["/* Ananta - variaveis CSS (gerado localmente). */", ":root {", f"  color-scheme: {mode};"]
    for name in ROLE_ORDER:
        lines.append(f"  --ananta-{name.replace('_', '-')}: {roles[name]};")
    lines.append("}")
    return "\n".join(lines) + "\n"


def _palette_json(roles: dict[str, str], mode: str) -> str:
    payload = {
        "name": _theme_name(mode),
        "mode": mode,
        "colors": roles,
        "base16": base16_colors(roles),
        "ansi": ansi_colors(roles),
    }
    return json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def _base16_yaml(roles: dict[str, str], mode: str) -> str:
    b = base16_colors(roles)
    lines = [
        'system: "base16"',
        f'name: "{_theme_name(mode)}"',
        f'variant: "{mode}"',
        'author: "Ananta"',
        "palette:",
    ]
    lines += [f'  {key}: "{b[key]}"' for key in BASE16_KEYS]
    return "\n".join(lines) + "\n"


def _argb_color(value: str) -> str:
    return "#ff" + value[1:]


def _css_variables(pairs: list[tuple[str, str]]) -> list[str]:
    seen = set()
    lines = []
    for name, value in pairs:
        if name in seen:
            continue
        seen.add(name)
        lines.append(f"  --{name}: {value};")
    return lines


def _emacs_theme(roles: dict[str, str], mode: str) -> str:
    b = base16_colors(roles)
    faces = [
        ("default", roles["on_surface"], roles["surface"], False, False, False),
        ("cursor", roles["on_primary"], roles["primary"], False, False, False),
        ("region", roles["on_primary_container"], roles["primary_container"], False, False, False),
        ("highlight", roles["on_hover"], roles["hover"], False, False, False),
        ("secondary-selection", roles["on_surface"], roles["surface_container_high"], False, False, False),
        ("fringe", roles["on_surface_variant"], roles["surface"], False, False, False),
        ("vertical-border", roles["outline_variant"], None, False, False, False),
        ("window-divider", roles["outline_variant"], None, False, False, False),
        ("mode-line", roles["on_surface"], roles["surface_container"], False, True, False),
        ("mode-line-inactive", roles["on_surface_variant"], roles["surface_container_low"], False, False, False),
        ("mode-line-buffer-id", roles["primary"], None, False, True, False),
        ("header-line", roles["on_surface"], roles["surface_container"], False, False, False),
        ("minibuffer-prompt", roles["primary"], None, False, True, False),
        ("tooltip", roles["on_surface"], roles["surface_container_highest"], False, False, False),
        ("link", roles["primary"], None, False, False, True),
        ("link-visited", roles["tertiary"], None, False, False, True),
        ("button", roles["primary"], None, False, False, True),
        ("error", roles["error"], None, False, True, False),
        ("warning", b["base09"], None, False, True, False),
        ("success", b["base0B"], None, False, True, False),
        ("shadow", roles["outline"], None, False, False, False),
        ("line-number", roles["outline"], roles["surface"], False, False, False),
        ("line-number-current-line", roles["primary"], roles["surface_container"], False, True, False),
        ("isearch", roles["on_primary"], roles["primary"], False, True, False),
        ("lazy-highlight", roles["on_primary_container"], roles["primary_container"], False, False, False),
        ("match", roles["on_tertiary_container"], roles["tertiary_container"], False, False, False),
        ("show-paren-match", roles["on_primary_container"], roles["primary_container"], False, True, False),
        ("show-paren-mismatch", roles["on_error_container"], roles["error_container"], False, True, False),
        ("diff-added", b["base0B"], roles["surface_container_low"], False, False, False),
        ("diff-removed", roles["error"], roles["surface_container_low"], False, False, False),
        ("diff-changed", b["base09"], roles["surface_container_low"], False, False, False),
        ("diff-header", roles["on_surface"], roles["surface_container"], False, False, False),
        ("diff-hunk-header", roles["primary"], roles["surface_container_high"], False, False, False),
        ("diff-file-header", roles["primary"], None, False, True, False),
        ("font-lock-comment-face", roles["outline"], None, True, False, False),
        ("font-lock-comment-delimiter-face", roles["outline_variant"], None, True, False, False),
        ("font-lock-doc-face", roles["on_surface_variant"], None, True, False, False),
        ("font-lock-string-face", b["base0B"], None, False, False, False),
        ("font-lock-keyword-face", b["base0E"], None, False, True, False),
        ("font-lock-builtin-face", b["base0C"], None, False, False, False),
        ("font-lock-function-name-face", roles["primary"], None, False, True, False),
        ("font-lock-variable-name-face", roles["on_surface"], None, False, False, False),
        ("font-lock-variable-use-face", roles["on_surface"], None, False, False, False),
        ("font-lock-type-face", b["base0A"], None, False, False, False),
        ("font-lock-constant-face", b["base09"], None, False, False, False),
        ("font-lock-number-face", b["base09"], None, False, False, False),
        ("font-lock-operator-face", roles["on_surface_variant"], None, False, False, False),
        ("font-lock-preprocessor-face", b["base0F"], None, False, False, False),
        ("font-lock-negation-char-face", b["base0E"], None, False, False, False),
        ("font-lock-warning-face", roles["error"], None, False, True, False),
        ("font-lock-property-name-face", b["base0A"], None, False, False, False),
        ("font-lock-property-use-face", b["base0A"], None, False, False, False),
        ("font-lock-escape-face", b["base0F"], None, False, False, False),
        ("font-lock-regexp-grouping-backslash", b["base0F"], None, False, True, False),
        ("font-lock-regexp-grouping-construct", b["base0F"], None, False, True, False),
    ]
    lines = [
        ";;; ananta-theme.el --- Ananta color theme (generated locally). -*- lexical-binding: t; -*-",
        "",
        "(deftheme ananta",
        f'  "Ananta {mode} color theme, generated locally.")',
        "",
        "(custom-theme-set-faces",
        " 'ananta",
    ]
    for name, fg, bg, italic, bold, underline in faces:
        parts = []
        if fg is not None:
            parts.append(f':foreground "{fg}"')
        if bg is not None:
            parts.append(f':background "{bg}"')
        if italic:
            parts.append(":slant italic")
        if bold:
            parts.append(":weight bold")
        if underline:
            parts.append(":underline t")
        lines.append(f" '({name} ((t ({' '.join(parts)}))))")
    lines += [" )", "", "(custom-theme-set-variables", " 'ananta"]
    ansi = ansi_colors(roles)
    vector = " ".join(f'"{value}"' for value in ansi[:8])
    lines.append(f" '(ansi-color-names-vector [{vector}])")
    lines.append(f" '(frame-background-mode '{mode})")
    lines += [" )", "", "(provide-theme 'ananta)", "", ";;; ananta-theme.el ends here", ""]
    return "\n".join(lines)


def _neovim_lua(roles: dict[str, str], mode: str) -> str:
    b = base16_colors(roles)
    ansi = ansi_colors(roles)
    lines = [
        "-- Ananta colorscheme (generated locally; standalone, no plugins).",
        'vim.cmd("hi clear")',
        'if vim.fn.exists("syntax_on") == 1 then',
        '  vim.cmd("syntax reset")',
        "end",
        f'vim.o.background = "{mode}"',
        "vim.o.termguicolors = true",
        'vim.g.colors_name = "ananta"',
        "",
        "local c = {",
    ]
    for name in ROLE_ORDER:
        lines.append(f'  {name} = "{roles[name]}",')
    lines += ["}", "", "local b = {"]
    for key in BASE16_KEYS:
        lines.append(f'  {key} = "{b[key]}",')
    lines += ["}", ""]
    lines += [f'vim.g.terminal_color_{i} = "{value}"' for i, value in enumerate(ansi)]
    lines += [
        "",
        "local groups = {",
        "  Normal = { fg = c.on_surface, bg = c.surface },",
        "  NormalNC = { fg = c.on_surface, bg = c.surface },",
        "  NormalFloat = { fg = c.on_surface, bg = c.surface_container_high },",
        "  FloatBorder = { fg = c.outline, bg = c.surface_container_high },",
        "  FloatTitle = { fg = c.primary, bg = c.surface_container_high, bold = true },",
        "  Cursor = { fg = c.on_primary, bg = c.primary },",
        "  lCursor = { fg = c.on_primary, bg = c.primary },",
        "  CursorLine = { bg = c.surface_container_low },",
        "  CursorColumn = { bg = c.surface_container_low },",
        "  ColorColumn = { bg = c.surface_container_low },",
        "  LineNr = { fg = c.outline },",
        "  CursorLineNr = { fg = c.primary, bold = true },",
        "  SignColumn = { fg = c.outline, bg = c.surface },",
        "  Folded = { fg = c.on_surface_variant, bg = c.surface_container },",
        "  FoldColumn = { fg = c.outline, bg = c.surface },",
        "  VertSplit = { fg = c.outline_variant },",
        "  WinSeparator = { fg = c.outline_variant },",
        "  StatusLine = { fg = c.on_surface, bg = c.surface_container },",
        "  StatusLineNC = { fg = c.on_surface_variant, bg = c.surface_container_low },",
        "  TabLine = { fg = c.on_surface_variant, bg = c.surface_container_low },",
        "  TabLineFill = { bg = c.surface_container_low },",
        "  TabLineSel = { fg = c.primary, bg = c.surface_container, bold = true },",
        "  Visual = { fg = c.on_primary_container, bg = c.primary_container },",
        "  VisualNOS = { bg = c.surface_container_high },",
        "  Search = { fg = c.on_primary, bg = c.primary },",
        "  IncSearch = { fg = c.on_tertiary, bg = c.tertiary },",
        "  CurSearch = { fg = c.on_tertiary, bg = c.tertiary },",
        "  MatchParen = { fg = c.on_primary_container, bg = c.primary_container, bold = true },",
        "  Pmenu = { fg = c.on_surface, bg = c.surface_container_high },",
        "  PmenuSel = { fg = c.on_primary, bg = c.primary },",
        "  PmenuSbar = { bg = c.surface_container_highest },",
        "  PmenuThumb = { bg = c.outline },",
        "  WildMenu = { fg = c.on_primary, bg = c.primary },",
        "  Directory = { fg = c.primary },",
        "  Title = { fg = c.primary, bold = true },",
        "  Question = { fg = c.tertiary },",
        "  MoreMsg = { fg = c.primary },",
        "  ModeMsg = { fg = c.on_surface, bold = true },",
        "  ErrorMsg = { fg = c.error, bold = true },",
        "  WarningMsg = { fg = b.base09, bold = true },",
        "  NonText = { fg = c.outline_variant },",
        "  SpecialKey = { fg = c.outline },",
        "  Whitespace = { fg = c.outline_variant },",
        "  Conceal = { fg = c.outline },",
        "  EndOfBuffer = { fg = c.surface },",
        "  DiagnosticError = { fg = c.error },",
        "  DiagnosticWarn = { fg = b.base09 },",
        "  DiagnosticInfo = { fg = c.primary },",
        "  DiagnosticHint = { fg = c.tertiary },",
        "  DiagnosticOk = { fg = b.base0B },",
        "  DiffAdd = { fg = b.base0B, bg = c.surface_container_low },",
        "  DiffChange = { fg = b.base09, bg = c.surface_container_low },",
        "  DiffDelete = { fg = c.error, bg = c.surface_container_low },",
        "  DiffText = { fg = c.inverse_on_surface, bg = c.inverse_surface },",
        "  Added = { fg = b.base0B },",
        "  Changed = { fg = b.base09 },",
        "  Removed = { fg = c.error },",
        "  Comment = { fg = c.outline, italic = true },",
        "  Constant = { fg = b.base09 },",
        "  String = { fg = b.base0B },",
        "  Character = { fg = b.base0B },",
        "  Number = { fg = b.base09 },",
        "  Boolean = { fg = b.base09 },",
        "  Float = { fg = b.base09 },",
        "  Identifier = { fg = c.on_surface },",
        "  Function = { fg = c.primary, bold = true },",
        "  Statement = { fg = b.base0E },",
        "  Conditional = { fg = b.base0E },",
        "  Repeat = { fg = b.base0E },",
        "  Label = { fg = b.base0E },",
        "  Operator = { fg = c.on_surface_variant },",
        "  Keyword = { fg = b.base0E, bold = true },",
        "  Exception = { fg = c.error },",
        "  PreProc = { fg = b.base0F },",
        "  Include = { fg = b.base0E },",
        "  Define = { fg = b.base0F },",
        "  Macro = { fg = b.base0F },",
        "  PreCondit = { fg = b.base0F },",
        "  Type = { fg = b.base0A },",
        "  StorageClass = { fg = b.base0A },",
        "  Structure = { fg = b.base0A },",
        "  Typedef = { fg = b.base0A },",
        "  Special = { fg = b.base0C },",
        "  SpecialChar = { fg = b.base0F },",
        "  Tag = { fg = b.base08 },",
        "  Delimiter = { fg = c.on_surface_variant },",
        "  SpecialComment = { fg = c.outline, italic = true },",
        "  Debug = { fg = c.error },",
        "  Underlined = { fg = c.primary, underline = true },",
        "  Ignore = { fg = c.outline },",
        "  Error = { fg = c.error, bold = true },",
        "  Todo = { fg = c.on_tertiary, bg = c.tertiary, bold = true },",
        '  ["@variable"] = { fg = c.on_surface },',
        '  ["@variable.builtin"] = { fg = c.primary },',
        '  ["@constant"] = { fg = b.base09 },',
        '  ["@constant.builtin"] = { fg = b.base09 },',
        '  ["@string"] = { fg = b.base0B },',
        '  ["@string.escape"] = { fg = b.base0F },',
        '  ["@function"] = { fg = c.primary, bold = true },',
        '  ["@function.builtin"] = { fg = b.base0C },',
        '  ["@keyword"] = { fg = b.base0E, bold = true },',
        '  ["@keyword.function"] = { fg = b.base0E, bold = true },',
        '  ["@keyword.operator"] = { fg = c.on_surface_variant },',
        '  ["@type"] = { fg = b.base0A },',
        '  ["@type.builtin"] = { fg = b.base0A },',
        '  ["@operator"] = { fg = c.on_surface_variant },',
        '  ["@punctuation.bracket"] = { fg = c.on_surface_variant },',
        '  ["@punctuation.delimiter"] = { fg = c.on_surface_variant },',
        '  ["@property"] = { fg = b.base0A },',
        '  ["@number"] = { fg = b.base09 },',
        '  ["@boolean"] = { fg = b.base09 },',
        '  ["@tag"] = { fg = b.base08 },',
        '  ["@attribute"] = { fg = b.base0A },',
        "}",
        "",
        "for group, spec in pairs(groups) do",
        "  vim.api.nvim_set_hl(0, group, spec)",
        "end",
        "",
    ]
    return "\n".join(lines)


def _wezterm_toml(roles: dict[str, str], mode: str) -> str:
    ansi = ansi_colors(roles)
    lines = [
        "# Ananta - esquema de cores para WezTerm (gerado localmente).",
        "[metadata]",
        f'name = "{_theme_name(mode)}"',
        "",
        "[colors]",
        f'foreground = "{roles["on_surface"]}"',
        f'background = "{roles["surface"]}"',
        f'cursor_bg = "{roles["primary"]}"',
        f'cursor_fg = "{roles["on_primary"]}"',
        f'cursor_border = "{roles["primary"]}"',
        f'selection_fg = "{roles["on_primary_container"]}"',
        f'selection_bg = "{roles["primary_container"]}"',
        f'scrollbar_thumb = "{roles["outline_variant"]}"',
        f'split = "{roles["outline_variant"]}"',
        "ansi = [",
    ]
    lines += [f'  "{value}",' for value in ansi[:8]]
    lines += ["]", "brights = ["]
    lines += [f'  "{value}",' for value in ansi[8:]]
    lines += [
        "]",
        "",
        "[colors.tab_bar]",
        f'background = "{roles["surface_container_low"]}"',
        "",
        "[colors.tab_bar.active_tab]",
        f'bg_color = "{roles["surface_container"]}"',
        f'fg_color = "{roles["primary"]}"',
        'intensity = "Normal"',
        "",
        "[colors.tab_bar.inactive_tab]",
        f'bg_color = "{roles["surface_container_low"]}"',
        f'fg_color = "{roles["on_surface_variant"]}"',
        'intensity = "Normal"',
        "",
    ]
    return "\n".join(lines)


def _zed_theme(roles: dict[str, str], mode: str) -> str:
    b = base16_colors(roles)
    ansi = ansi_colors(roles)
    style = {
        "background": roles["surface"],
        "border": roles["outline_variant"],
        "text": roles["on_surface"],
        "text.muted": roles["on_surface_variant"],
        "text.placeholder": roles["outline"],
        "text.disabled": roles["outline"],
        "text.accent": roles["primary"],
        "icon": roles["on_surface"],
        "icon.muted": roles["on_surface_variant"],
        "icon.disabled": roles["outline"],
        "icon.placeholder": roles["outline"],
        "icon.accent": roles["primary"],
        "status_bar.background": roles["surface_container"],
        "title_bar.background": roles["surface_container"],
        "title_bar.inactive_background": roles["surface_container_low"],
        "toolbar.background": roles["surface"],
        "tab_bar.background": roles["surface_container_low"],
        "tab.active_background": roles["surface_container"],
        "tab.inactive_background": roles["surface_container_low"],
        "tab.active_foreground": roles["primary"],
        "tab.inactive_foreground": roles["on_surface_variant"],
        "tab_bar.border": roles["outline_variant"],
        "panel.background": roles["surface"],
        "panel.focused_border": roles["primary"],
        "panel.border": roles["outline_variant"],
        "pane.focused_border": roles["primary"],
        "elevated_surface.background": roles["surface_container_high"],
        "surface.background": roles["surface"],
        "element.background": roles["surface_container"],
        "element.hover": roles["surface_container_high"],
        "element.active": roles["primary_container"],
        "element.selected": roles["primary_container"],
        "element.disabled": roles["surface_container_low"],
        "ghost_element.background": roles["surface"],
        "ghost_element.hover": roles["surface_container_high"],
        "ghost_element.active": roles["primary_container"],
        "ghost_element.selected": roles["primary_container"],
        "ghost_element.disabled": roles["surface_container_low"],
        "drop_target.background": roles["surface_container_high"],
        "scrollbar.thumb.background": roles["outline_variant"],
        "scrollbar.thumb.hover_background": roles["outline"],
        "scrollbar.thumb.border": roles["surface"],
        "scrollbar.track.background": roles["surface_container_low"],
        "scrollbar.track.border": roles["surface"],
        "editor.background": roles["surface"],
        "editor.foreground": roles["on_surface"],
        "editor.gutter.background": roles["surface"],
        "editor.subheader.background": roles["surface_container_low"],
        "editor.active_line.background": roles["surface_container_low"],
        "editor.highlighted_line.background": roles["surface_container"],
        "editor.line_number": roles["outline"],
        "editor.active_line_number": roles["primary"],
        "editor.invisible": roles["outline_variant"],
        "editor.wrap_guide": roles["surface_container_high"],
        "editor.active_wrap_guide": roles["outline"],
        "editor.document_highlight.read_background": roles["primary_container"],
        "editor.document_highlight.write_background": roles["tertiary_container"],
        "terminal.background": roles["surface"],
        "terminal.foreground": roles["on_surface"],
        "terminal.bright_foreground": roles["on_surface"],
        "terminal.dim_foreground": roles["outline"],
        "link_text.hover": roles["tertiary"],
    }
    ansi_names = ("black", "red", "green", "yellow", "blue", "magenta", "cyan", "white")
    for index, name in enumerate(ansi_names):
        style[f"terminal.ansi.{name}"] = ansi[index]
        style[f"terminal.ansi.bright_{name}"] = ansi[8 + index]
    status_colors = (
        ("conflict", b["base09"]),
        ("created", b["base0B"]),
        ("deleted", roles["error"]),
        ("error", roles["error"]),
        ("hidden", roles["outline"]),
        ("hint", roles["tertiary"]),
        ("ignored", roles["outline"]),
        ("info", roles["primary"]),
        ("modified", b["base09"]),
        ("predictive", roles["tertiary"]),
        ("renamed", roles["primary"]),
        ("success", b["base0B"]),
        ("unreachable", roles["outline_variant"]),
        ("warning", b["base09"]),
    )
    for name, color in status_colors:
        style[name] = color
        style[f"{name}.background"] = _mix(color, roles["surface"], 0.82)
        style[f"{name}.border"] = _mix(color, roles["surface"], 0.55)

    def token(color: str, font_style: str | None = None, font_weight: int | None = None) -> dict:
        return {"color": color, "font_style": font_style, "font_weight": font_weight}

    syntax = {
        "attribute": token(b["base0A"]),
        "boolean": token(b["base09"]),
        "comment": token(roles["outline"], "italic"),
        "comment.doc": token(roles["on_surface_variant"], "italic"),
        "constant": token(b["base09"]),
        "constructor": token(b["base0A"]),
        "embedded": token(roles["on_surface"]),
        "emphasis": token(roles["on_surface"], "italic"),
        "emphasis.strong": token(roles["on_surface"], None, 700),
        "enum": token(b["base0A"]),
        "function": token(roles["primary"]),
        "function.builtin": token(b["base0C"]),
        "function.method": token(roles["primary"]),
        "hint": token(roles["tertiary"]),
        "keyword": token(b["base0E"]),
        "label": token(b["base0A"]),
        "link_text": token(roles["primary"]),
        "link_uri": token(roles["tertiary"]),
        "number": token(b["base09"]),
        "operator": token(roles["on_surface_variant"]),
        "predictive": token(roles["outline"]),
        "preproc": token(b["base0F"]),
        "primary": token(roles["on_surface"]),
        "property": token(b["base0A"]),
        "punctuation": token(roles["on_surface_variant"]),
        "punctuation.bracket": token(roles["on_surface_variant"]),
        "punctuation.delimiter": token(roles["on_surface_variant"]),
        "punctuation.list_marker": token(roles["primary"]),
        "punctuation.special": token(b["base0F"]),
        "string": token(b["base0B"]),
        "string.escape": token(b["base0F"]),
        "string.regex": token(b["base0C"]),
        "string.special": token(b["base0C"]),
        "string.special.symbol": token(b["base0A"]),
        "tag": token(b["base08"]),
        "text.literal": token(b["base0B"]),
        "title": token(roles["primary"], None, 700),
        "type": token(b["base0A"]),
        "type.builtin": token(b["base0A"]),
        "variable": token(roles["on_surface"]),
        "variable.special": token(b["base0E"]),
        "variant": token(b["base0A"]),
    }
    players = []
    for color in (roles["primary"], roles["tertiary"], b["base0B"], b["base09"],
                  b["base0C"], b["base0E"], roles["secondary"], roles["error"]):
        players.append({
            "cursor": color,
            "background": _mix(color, roles["surface"], 0.78),
            "selection": _mix(color, roles["surface"], 0.58),
        })
    style["players"] = players
    style["syntax"] = syntax
    payload = {
        "name": "Ananta",
        "author": "Ananta",
        "themes": [{
            "name": _theme_name(mode),
            "appearance": mode,
            "style": style,
        }],
    }
    return json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def _firefox_css(roles: dict[str, str], mode: str) -> str:
    b = base16_colors(roles)
    firefox = [
        ("toolbar-bgcolor", roles["surface_container"]),
        ("toolbar-color", roles["on_surface"]),
        ("lwt-accent-color", roles["surface"]),
        ("lwt-text-color", roles["on_surface"]),
        ("lwt-toolbar-field-background-color", roles["surface_container_low"]),
        ("lwt-toolbar-field-color", roles["on_surface"]),
        ("lwt-toolbar-field-border-color", roles["outline"]),
        ("lwt-toolbar-field-focus", roles["surface_container_high"]),
        ("lwt-toolbar-field-focus-color", roles["on_surface"]),
        ("lwt-toolbarbutton-icon-fill", roles["on_surface"]),
        ("lwt-toolbarbutton-icon-fill-attention", roles["primary"]),
        ("lwt-selected-tab-background-color", roles["surface_container_high"]),
        ("lwt-sidebar-background-color", roles["surface_container_low"]),
        ("lwt-sidebar-text-color", roles["on_surface"]),
        ("tab-selected-bgcolor", roles["surface_container_high"]),
        ("tab-selected-textcolor", roles["primary"]),
        ("tab-textcolor", roles["on_surface_variant"]),
        ("toolbarbutton-hover-background", roles["surface_container_high"]),
        ("toolbarbutton-active-background", roles["primary_container"]),
        ("toolbarbutton-icon-fill", roles["on_surface"]),
        ("arrowpanel-background", roles["surface_container_high"]),
        ("arrowpanel-color", roles["on_surface"]),
        ("arrowpanel-border-color", roles["outline_variant"]),
        ("panel-separator-color", roles["outline_variant"]),
        ("sidebar-background-color", roles["surface_container_low"]),
        ("sidebar-text-color", roles["on_surface"]),
        ("sidebar-border-color", roles["outline_variant"]),
        ("sidebar-highlight-background-color", roles["primary_container"]),
        ("sidebar-highlight-text-color", roles["on_primary_container"]),
        ("urlbar-box-bgcolor", roles["surface_container"]),
        ("urlbar-box-hover-bgcolor", roles["surface_container_high"]),
        ("urlbar-box-active-bgcolor", roles["primary_container"]),
        ("urlbar-box-focus-bgcolor", roles["surface_container_high"]),
        ("urlbarView-highlight-background", roles["primary_container"]),
        ("urlbarView-highlight-color", roles["on_primary_container"]),
        ("urlbarView-row-inner-selected-background", roles["primary_container"]),
        ("urlbarView-row-inner-selected-color", roles["on_primary_container"]),
        ("autocomplete-popup-background", roles["surface_container_high"]),
        ("autocomplete-popup-color", roles["on_surface"]),
        ("autocomplete-popup-highlight-background", roles["primary_container"]),
        ("autocomplete-popup-highlight-color", roles["on_primary_container"]),
        ("focus-outline-color", roles["primary"]),
        ("tabpanel-background-color", roles["surface"]),
        ("newtab-background-color", roles["surface"]),
        ("newtab-text-primary-color", roles["on_surface"]),
        ("newtab-card-background-color", roles["surface_container"]),
        ("newtab-card-hairline-color", roles["outline_variant"]),
        ("chrome-content-separator-color", roles["outline_variant"]),
        ("toolbar-field-background-color", roles["surface_container_low"]),
        ("toolbar-field-color", roles["on_surface"]),
        ("toolbar-field-border-color", roles["outline"]),
        ("toolbar-field-focus-background-color", roles["surface_container_high"]),
        ("toolbar-field-focus-color", roles["on_surface"]),
        ("toolbar-field-focus-border-color", roles["primary"]),
        ("status-panel-background-color", roles["surface_container_high"]),
        ("status-panel-color", roles["on_surface"]),
        ("text-color", roles["on_surface"]),
        ("accent-color", roles["primary"]),
    ]
    zen = [
        ("zen-primary-color", roles["primary"]),
        ("zen-primary-color-light", roles["primary_container"]),
        ("zen-main-browser-background", roles["surface"]),
        ("zen-main-browser-background-toolbar", roles["surface_container"]),
        ("zen-main-browser-background-current", roles["surface"]),
        ("zen-sidebar-background", roles["surface_container_low"]),
        ("zen-sidebar-text", roles["on_surface"]),
        ("zen-sidebar-border", roles["outline_variant"]),
        ("zen-workspace-background", roles["surface"]),
        ("zen-workspace-border", roles["outline_variant"]),
        ("zen-tab-text", roles["on_surface"]),
        ("zen-tab-text-selected", roles["on_surface"]),
        ("zen-tab-background", roles["surface_container_low"]),
        ("zen-tab-background-selected", roles["surface_container_high"]),
        ("zen-tab-background-hover", roles["surface_container"]),
        ("zen-urlbar-background", roles["surface_container_low"]),
        ("zen-urlbar-text", roles["on_surface"]),
        ("zen-urlbar-border", roles["outline_variant"]),
        ("zen-urlbar-focus-border", roles["primary"]),
        ("zen-essential-background", roles["surface_container_low"]),
        ("zen-essential-hover-background", roles["surface_container_high"]),
        ("zen-splitview-separator", roles["outline_variant"]),
        ("zen-window-border", roles["outline_variant"]),
    ]
    lines = [
        "/* Ananta - variaveis userChrome.css para Firefox e Zen (gerado localmente). */",
        ":root {",
        f"  color-scheme: {mode};",
    ]
    lines += [f"  --ananta-{name.replace('_', '-')}: {roles[name]};" for name in ROLE_ORDER]
    lines += _css_variables(firefox)
    lines += _css_variables(zen)
    lines += ["}", ""]
    return "\n".join(lines)


def _pywal_colors(roles: dict[str, str]) -> str:
    ansi = ansi_colors(roles)
    payload = {
        "alpha": "100",
        "special": {
            "background": roles["surface"],
            "foreground": roles["on_surface"],
            "cursor": roles["primary"],
        },
        "colors": {f"color{index}": value for index, value in enumerate(ansi)},
    }
    return json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def _discord_css(roles: dict[str, str], mode: str) -> str:
    b = base16_colors(roles)
    variables = [
        ("background-primary", roles["surface"]),
        ("background-secondary", roles["surface_container_low"]),
        ("background-secondary-alt", roles["surface_container"]),
        ("background-tertiary", roles["surface_container"]),
        ("background-accent", roles["primary"]),
        ("background-floating", roles["surface_container_high"]),
        ("background-nested-floating", roles["surface_container_high"]),
        ("background-mobile-primary", roles["surface"]),
        ("background-mobile-secondary", roles["surface_container_low"]),
        ("background-modifier-hover", roles["surface_container_high"]),
        ("background-modifier-active", roles["primary_container"]),
        ("background-modifier-selected", roles["primary_container"]),
        ("background-modifier-accent", roles["outline_variant"]),
        ("background-mentioned", _mix(roles["tertiary"], roles["surface"], 0.80)),
        ("background-mentioned-hover", _mix(roles["tertiary"], roles["surface"], 0.70)),
        ("background-message-hover", roles["surface_container_low"]),
        ("background-textarea", roles["surface_container_low"]),
        ("background-textarea-focus", roles["surface_container"]),
        ("chat-background", roles["surface"]),
        ("chat-input-container-background", roles["surface_container"]),
        ("channeltextarea-background", roles["surface_container_low"]),
        ("custom-channel-members-bg", roles["surface_container_low"]),
        ("activity-card-background", roles["surface_container"]),
        ("modal-background", roles["surface_container_high"]),
        ("modal-footer-background", roles["surface_container"]),
        ("input-background", roles["surface_container_low"]),
        ("input-border", roles["outline_variant"]),
        ("border-subtle", roles["outline_variant"]),
        ("border-strong", roles["outline"]),
        ("border-muted", roles["surface_container_high"]),
        ("text-normal", roles["on_surface"]),
        ("text-muted", roles["on_surface_variant"]),
        ("text-link", roles["primary"]),
        ("text-positive", b["base0B"]),
        ("text-warning", b["base09"]),
        ("text-danger", roles["error"]),
        ("text-brand", roles["primary"]),
        ("text-primary", roles["on_surface"]),
        ("text-secondary", roles["on_surface_variant"]),
        ("text-default", roles["on_surface"]),
        ("text-strong", roles["on_surface"]),
        ("text-weak", roles["on_surface_variant"]),
        ("text-subtle", roles["outline"]),
        ("header-primary", roles["on_surface"]),
        ("header-secondary", roles["on_surface_variant"]),
        ("interactive-normal", roles["on_surface_variant"]),
        ("interactive-hover", roles["on_surface"]),
        ("interactive-active", roles["primary"]),
        ("interactive-muted", roles["outline"]),
        ("brand-experiment", roles["primary"]),
        ("brand-experiment-360", roles["primary"]),
        ("brand-experiment-460", roles["primary"]),
        ("brand-experiment-560", _mix(roles["primary"], roles["surface"], 0.20)),
        ("brand-experiment-600", _mix(roles["primary"], roles["surface"], 0.35)),
        ("brand-360", roles["primary"]),
        ("brand-500", roles["primary"]),
        ("brand-560", _mix(roles["primary"], roles["surface"], 0.20)),
        ("brand-600", _mix(roles["primary"], roles["surface"], 0.35)),
        ("control-primary", roles["primary"]),
        ("control-secondary", roles["surface_container_high"]),
        ("control-brand-foreground", roles["on_primary"]),
        ("control-brand-foreground-new", roles["on_primary"]),
        ("focus-primary", roles["primary"]),
        ("focus-ring", roles["primary"]),
        ("status-positive", b["base0B"]),
        ("status-warning", b["base09"]),
        ("status-danger", roles["error"]),
        ("info-positive-background", _mix(b["base0B"], roles["surface"], 0.80)),
        ("info-positive-foreground", b["base0B"]),
        ("info-warning-background", _mix(b["base09"], roles["surface"], 0.80)),
        ("info-warning-foreground", b["base09"]),
        ("info-danger-background", _mix(roles["error"], roles["surface"], 0.80)),
        ("info-danger-foreground", roles["error"]),
        ("mention-background", roles["primary_container"]),
        ("mention-foreground", roles["on_primary_container"]),
        ("message-mentioned-background", _mix(roles["tertiary"], roles["surface"], 0.80)),
        ("scrollbar-thin-thumb", roles["outline"]),
        ("scrollbar-thin-track", roles["surface"]),
        ("scrollbar-auto-thumb", roles["outline"]),
        ("scrollbar-auto-track", roles["surface_container_low"]),
        ("deprecated-store-bg", roles["surface"]),
        ("bg-overlay-1", roles["surface_container_low"]),
        ("bg-overlay-2", roles["surface_container"]),
        ("bg-surface-overlay", roles["surface_container_high"]),
        ("bg-base-primary", roles["surface"]),
        ("bg-base-secondary", roles["surface_container_low"]),
        ("bg-base-tertiary", roles["surface_container"]),
        ("bg-brand", roles["primary"]),
        ("bg-brand-hover", _mix(roles["primary"], roles["surface"], 0.15)),
        ("bg-mod-subtle", roles["surface_container_low"]),
        ("bg-mod-strong", roles["surface_container_high"]),
        ("bg-backdrop", roles["surface"]),
        ("focus-border", roles["primary"]),
    ]
    lines = [
        "/* Ananta - variaveis CSS locais para Vencord, Vesktop e Equibop (gerado localmente). */",
        ":root,",
        ".theme-dark,",
        ".theme-light {",
        f"  color-scheme: {mode};",
    ]
    lines += [f"  --ananta-{name.replace('_', '-')}: {roles[name]};" for name in ROLE_ORDER]
    lines += _css_variables(variables)
    lines += ["}", ""]
    return "\n".join(lines)


def _fcitx5_theme(roles: dict[str, str], mode: str) -> str:
    lines = [
        "[Theme]",
        f"Name={_theme_name(mode)}",
        f"Description=Ananta {mode} color theme (generated locally)",
        "Version=1",
        "Author=Ananta",
        f"Gray={roles['outline']}",
        f"White={roles['on_surface']}",
        "",
        "[InputPanel]",
        f"NormalColor={roles['on_surface']}",
        f"HighlightColor={roles['on_primary']}",
        f"HighlightBackgroundColor={roles['primary']}",
        f"HighlightCandidateColor={roles['on_primary']}",
        "DisableSpacing=False",
        "",
        "[InputPanel/Background]",
        f"Color={roles['surface_container_high']}",
        f"BorderColor={roles['outline_variant']}",
        "BorderSize=1",
        f"Overlay={roles['surface']}",
        f"OverlayColor={roles['surface']}",
        "",
        "[InputPanel/Highlight]",
        f"Color={roles['primary']}",
        f"BorderColor={roles['primary']}",
        "BorderSize=0",
        f"Overlay={roles['primary']}",
        f"OverlayColor={roles['primary']}",
        "",
        "[Menu]",
        f"NormalColor={roles['on_surface']}",
        f"HighlightColor={roles['on_primary']}",
        f"HighlightBackgroundColor={roles['primary']}",
        f"HighlightCandidateColor={roles['on_primary']}",
        "DisableSpacing=False",
        "",
        "[Menu/Background]",
        f"Color={roles['surface_container_high']}",
        f"BorderColor={roles['outline_variant']}",
        "BorderSize=1",
        f"Overlay={roles['surface']}",
        f"OverlayColor={roles['surface']}",
        "",
        "[Menu/Highlight]",
        f"Color={roles['primary']}",
        f"BorderColor={roles['primary']}",
        "BorderSize=0",
        f"Overlay={roles['primary']}",
        f"OverlayColor={roles['primary']}",
        "",
        "[Menu/Separator]",
        f"Color={roles['outline_variant']}",
        "",
    ]
    return "\n".join(lines)


def _qtct_conf(roles: dict[str, str], mode: str) -> str:
    active = [
        roles["on_surface"], roles["surface_container"], roles["surface_container_highest"],
        roles["surface_container_high"], roles["outline"], roles["outline_variant"],
        roles["on_surface"], roles["on_primary"], roles["on_surface"],
        roles["surface_container_lowest"], roles["surface"], roles["shadow"],
        roles["primary"], roles["on_primary"], roles["primary"], roles["tertiary"],
        roles["surface_container_low"], roles["surface_container_highest"],
        roles["on_surface"], roles["on_surface_variant"],
    ]
    disabled = [
        roles["outline"], roles["surface_container"], roles["surface_container_high"],
        roles["surface_container"], roles["outline_variant"], roles["outline_variant"],
        roles["outline"], roles["outline"], roles["outline"],
        roles["surface_container_low"], roles["surface"], roles["shadow"],
        roles["surface_container_high"], roles["on_surface_variant"],
        roles["outline"], roles["outline"], roles["surface_container_low"],
        roles["surface_container"], roles["outline"], roles["outline_variant"],
    ]
    inactive = [
        roles["on_surface_variant"], roles["surface_container"], roles["surface_container_highest"],
        roles["surface_container_high"], roles["outline_variant"], roles["outline_variant"],
        roles["on_surface_variant"], roles["on_surface_variant"], roles["on_surface_variant"],
        roles["surface_container_low"], roles["surface"], roles["shadow"],
        roles["primary"], roles["on_primary"], roles["primary"], roles["tertiary"],
        roles["surface_container_low"], roles["surface_container_high"],
        roles["on_surface_variant"], roles["outline"],
    ]
    lines = [
        "; Ananta - paleta para Qt5ct e Qt6ct (gerado localmente).",
        "[ColorScheme]",
        "active_colors=" + ", ".join(_argb_color(value) for value in active),
        "disabled_colors=" + ", ".join(_argb_color(value) for value in disabled),
        "inactive_colors=" + ", ".join(_argb_color(value) for value in inactive),
        "",
    ]
    return "\n".join(lines)


def _render_builtin(fmt: str, roles: dict[str, str], mode: str) -> dict[str, str]:
    if fmt == "gtk":
        return {"gtk-3.0.css": _gtk_css(roles, "3"), "gtk-4.0.css": _gtk_css(roles, "4")}
    if fmt == "qt":
        return {"kde.colors": _kde_colors(roles, mode), "qt.qss": _qt_qss(roles)}
    if fmt == "kitty":
        return {"kitty.conf": _kitty_conf(roles)}
    if fmt == "alacritty":
        return {"alacritty.toml": _alacritty_toml(roles)}
    if fmt == "foot":
        return {"foot.ini": _foot_ini(roles)}
    if fmt == "ghostty":
        return {"ghostty.conf": _ghostty_conf(roles)}
    if fmt == "hyprland":
        return {"hyprland.conf": _hyprland_conf(roles)}
    if fmt == "waybar":
        return {"waybar.css": _waybar_css(roles)}
    if fmt == "vscode":
        return {"vscode-theme.json": _vscode_theme(roles, mode)}
    if fmt == "css":
        return {"colors.css": _colors_css(roles, mode)}
    if fmt == "json":
        return {"palette.json": _palette_json(roles, mode)}
    if fmt == "terminal":
        return {"base16.yaml": _base16_yaml(roles, mode)}
    if fmt == "emacs":
        return {"ananta-theme.el": _emacs_theme(roles, mode)}
    if fmt == "neovim":
        return {"ananta.lua": _neovim_lua(roles, mode)}
    if fmt == "wezterm":
        return {"wezterm.toml": _wezterm_toml(roles, mode)}
    if fmt == "zed":
        return {"zed-theme.json": _zed_theme(roles, mode)}
    if fmt == "firefox":
        return {"firefox-userChrome.css": _firefox_css(roles, mode)}
    if fmt == "pywal":
        return {"pywal-colors.json": _pywal_colors(roles)}
    if fmt == "discord":
        return {"discord.css": _discord_css(roles, mode)}
    if fmt == "fcitx5":
        return {"fcitx5-theme.conf": _fcitx5_theme(roles, mode)}
    if fmt == "qtct":
        return {"qtct-colors.conf": _qtct_conf(roles, mode)}
    raise ExportError("invalid", f"formato desconhecido: {fmt}")


# ---------------------------------------------------------------------------
# Templates locais

def render_template(text: str, roles: dict[str, str], mode: str) -> str:
    if "\x00" in text:
        raise ExportError("template", "template contem byte nulo")
    for marker in ("{%", "<*", "*>"):
        if marker in text:
            raise ExportError("template", "sintaxe de template nao suportada")
    out: list[str] = []
    index = 0
    while True:
        start = text.find("{{", index)
        if start < 0:
            out.append(text[index:])
            break
        out.append(text[index:start])
        end = text.find("}}", start + 2)
        if end < 0:
            raise ExportError("template", "placeholder sem fechamento")
        raw = text[start + 2:end]
        if "{{" in raw:
            raise ExportError("template", "placeholder aninhado")
        token = raw.strip(" \t")
        match = TOKEN_RE.fullmatch(token)
        if not match:
            raise ExportError("template", f"placeholder invalido: {raw!r}")
        name, fmt = match.group(1), match.group(2)
        if name == "mode":
            if fmt is not None:
                raise ExportError("template", "mode nao aceita formato")
            out.append(mode)
        else:
            if name not in roles:
                raise ExportError("template", f"papel desconhecido: {name}")
            value = roles[name]
            out.append(value if fmt in (None, "hex") else _css_rgb(value))
        index = end + 2
    return "".join(out)


# ---------------------------------------------------------------------------
# Caminhos, estado e disco

def _normalize_abs_path(value, label: str) -> str:
    if not isinstance(value, str) or not value:
        raise ExportError("invalid", f"{label} precisa ser um caminho absoluto")
    if "\x00" in value:
        raise ExportError("invalid", f"{label} contem byte nulo")
    if len(value) > MAX_PATH_CHARS:
        raise ExportError("limit", f"{label} longo demais")
    if not value.startswith("/"):
        raise ExportError("invalid", f"{label} precisa ser absoluto")
    parts = []
    for piece in value.split("/"):
        if piece in ("", "."):
            if piece == ".":
                raise ExportError("invalid", f"{label} nao pode conter '.'")
            continue
        if piece == "..":
            raise ExportError("invalid", f"{label} nao pode conter '..'")
        parts.append(piece)
    return "/" + "/".join(parts)


def _ananta_path(directory: str) -> str:
    return os.path.join(directory, SUBDIR)


def _inspect_directory(directory: str, mode: str) -> tuple[bool, bool]:
    """Valida o caminho sem seguir symlinks. Retorna (dir_existe, ananta_existe)."""
    current = "/"
    exists = True
    for piece in [p for p in directory.split("/") if p]:
        current = os.path.join(current, piece)
        try:
            info = os.lstat(current)
        except FileNotFoundError:
            exists = False
            break
        except PermissionError:
            raise ExportError("permission", "sem permissao para acessar o diretorio")
        if stat.S_ISLNK(info.st_mode):
            raise ExportError("unsafe", "symlink no caminho do diretorio")
        if not stat.S_ISDIR(info.st_mode):
            raise ExportError("unsafe", "componente do caminho nao e diretorio")
    if not exists:
        if mode != "preview":
            raise ExportError("missing", "diretorio de destino nao existe")
        return False, False
    ananta = _ananta_path(directory)
    try:
        info = os.lstat(ananta)
    except FileNotFoundError:
        return True, False
    except PermissionError:
        raise ExportError("permission", "sem permissao para acessar Ananta")
    if stat.S_ISLNK(info.st_mode):
        raise ExportError("unsafe", "Ananta e um symlink")
    if not stat.S_ISDIR(info.st_mode):
        raise ExportError("unsafe", "Ananta existe e nao e diretorio")
    return True, True


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _valid_name(name) -> bool:
    return isinstance(name, str) and bool(NAME_RE.fullmatch(name)) and name != STATE_NAME


def _hash_name(value) -> bool:
    return isinstance(value, str) and len(value) == 64 and all(c in "0123456789abcdef" for c in value)


def _check_state(state) -> dict:
    def bad():
        raise ExportError("backup", "estado de backup invalido")

    if not isinstance(state, dict) or set(state) != {
            "version", "generator", "mode", "created_dir", "files", "undo"}:
        bad()
    if (type(state["version"]) is not int or state["version"] != 1
            or state["generator"] != GENERATOR or state["mode"] not in ("dark", "light")):
        bad()
    if not isinstance(state["created_dir"], bool):
        bad()
    files = state["files"]
    if not isinstance(files, dict):
        bad()
    for name, digest in files.items():
        if not _valid_name(name) or not _hash_name(digest):
            bad()
    undo = state["undo"]
    if undo is None:
        return state
    if not isinstance(undo, dict) or set(undo) != {"restore", "create", "after"}:
        bad()
    restore, create, after = undo["restore"], undo["create"], undo["after"]
    if not isinstance(restore, dict) or not isinstance(create, list) or not isinstance(after, dict):
        bad()
    if any(not isinstance(name, str) or not _valid_name(name) for name in create):
        bad()
    if len(set(create)) != len(create):
        bad()
    for name, entry in restore.items():
        if not _valid_name(name) or not isinstance(entry, dict):
            bad()
        if set(entry) != {"content", "sha256", "mode"}:
            bad()
        mode = entry["mode"]
        if not isinstance(entry["content"], str) or not _hash_name(entry["sha256"]):
            bad()
        if not isinstance(mode, int) or isinstance(mode, bool) or not 0 <= mode <= 0o7777:
            bad()
    for name, digest in after.items():
        if not _valid_name(name) or (digest is not None and not _hash_name(digest)):
            bad()
    restore_names, create_names = set(restore), set(create)
    if restore_names & create_names:
        bad()
    if set(after) != restore_names | create_names:
        bad()
    if set(files) != {name for name, digest in after.items() if digest is not None}:
        bad()
    if not create_names <= set(files):
        bad()
    return state


def _dump_state(state: dict) -> bytes:
    return json.dumps(state, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8")


def _load_state(ananta: str) -> dict | None:
    path = os.path.join(ananta, STATE_NAME)
    try:
        info = os.lstat(path)
    except FileNotFoundError:
        return None
    except PermissionError:
        raise ExportError("permission", "sem permissao para ler o estado")
    if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode):
        raise ExportError("unsafe", "arquivo de estado especial")
    if info.st_size > MAX_STATE_BYTES:
        raise ExportError("backup", "estado de backup grande demais")
    try:
        with open(path, "rb") as handle:
            raw = handle.read(MAX_STATE_BYTES + 1)
    except PermissionError:
        raise ExportError("permission", "sem permissao para ler o estado")
    except OSError:
        raise ExportError("backup", "nao foi possivel ler o estado")
    if len(raw) > MAX_STATE_BYTES:
        raise ExportError("backup", "estado de backup grande demais")
    try:
        state = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise ExportError("backup", "estado de backup corrompido")
    return _check_state(state)


def _decode_restore(state: dict) -> dict[str, bytes]:
    decoded = {}
    total = 0
    for name, entry in state["undo"]["restore"].items():
        try:
            raw = base64.b64decode(entry["content"].encode("ascii"), validate=True)
        except Exception:
            raise ExportError("backup", "conteudo de backup invalido")
        if _sha256(raw) != entry["sha256"]:
            raise ExportError("backup", "conteudo de backup nao confere")
        total += len(raw)
        if total > MAX_BACKUP_BYTES:
            raise ExportError("backup", "backup grande demais")
        decoded[name] = raw
    return decoded


def _verify_after(ananta: str, state: dict) -> dict[str, tuple[bytes, int] | None]:
    """Confere que o disco ainda esta como a ultima exportacao deixou."""
    after = state["undo"]["after"]
    snapshot: dict[str, tuple[bytes, int] | None] = {}
    for name in sorted(after):
        path = os.path.join(ananta, name)
        expected = after[name]
        try:
            info = os.lstat(path)
        except FileNotFoundError:
            if expected is None:
                snapshot[name] = None
                continue
            raise ExportError("conflict", f"arquivo da ultima exportacao ausente: {name}")
        except PermissionError:
            raise ExportError("permission", "sem permissao para verificar arquivos")
        if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode):
            raise ExportError("unsafe", f"arquivo especial em Ananta: {name}")
        if expected is None:
            raise ExportError("conflict", f"arquivo externo criado em Ananta: {name}")
        try:
            with open(path, "rb") as handle:
                raw = handle.read(MAX_OUTPUT_BYTES + 1)
        except PermissionError:
            raise ExportError("permission", "sem permissao para ler arquivo")
        except OSError:
            raise ExportError("failed", "falha ao ler arquivo")
        if len(raw) > MAX_OUTPUT_BYTES or _sha256(raw) != expected:
            raise ExportError("conflict", f"arquivo alterado desde a ultima exportacao: {name}")
        snapshot[name] = (raw, stat.S_IMODE(info.st_mode))
    return snapshot


def _can_undo(ananta: str) -> bool:
    try:
        state = _load_state(ananta)
        if state is None or state["undo"] is None:
            return False
        _verify_after(ananta, state)
        _decode_restore(state)
        return True
    except (ExportError, OSError):
        return False


def _peek_can_undo(directory: str) -> bool:
    if not directory:
        return False
    try:
        _, ananta_exists = _inspect_directory(directory, "preview")
        return _can_undo(_ananta_path(directory)) if ananta_exists else False
    except ExportError:
        return False


def _atomic_write(ananta: str, name: str, data: bytes, mode: int) -> None:
    target = os.path.join(ananta, name)
    fd = None
    tmp = None
    try:
        fd, tmp = tempfile.mkstemp(prefix=TMP_PREFIX, dir=ananta)
        with os.fdopen(fd, "wb") as handle:
            fd = None
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.chmod(tmp, mode)
        os.replace(tmp, target)
        tmp = None
    finally:
        if fd is not None:
            try:
                os.close(fd)
            except OSError:
                pass
        if tmp is not None:
            try:
                os.unlink(tmp)
            except OSError:
                pass


def _remove_if_regular(ananta: str, name: str) -> None:
    path = os.path.join(ananta, name)
    try:
        info = os.lstat(path)
    except FileNotFoundError:
        return
    if stat.S_ISREG(info.st_mode):
        os.unlink(path)


def _restore_paths(ananta: str, snapshot: dict[str, tuple[bytes, int] | None]) -> None:
    for name in sorted(snapshot):
        entry = snapshot[name]
        try:
            if entry is None:
                _remove_if_regular(ananta, name)
            else:
                _atomic_write(ananta, name, entry[0], entry[1])
        except OSError:
            pass


# ---------------------------------------------------------------------------
# Operacoes

def _validate_formats(formats) -> list[str]:
    if not isinstance(formats, list) or not formats:
        raise ExportError("invalid", "formats precisa ser uma lista nao vazia")
    if len(formats) > len(ALL_FORMATS):
        raise ExportError("invalid", "formats contem entradas demais")
    seen = set()
    for fmt in formats:
        if not isinstance(fmt, str) or fmt not in ALL_FORMATS:
            raise ExportError("invalid", f"formato desconhecido: {fmt!r}")
        if fmt in seen:
            raise ExportError("invalid", f"formato repetido: {fmt}")
        seen.add(fmt)
    return list(formats)


def _validate_templates_dir(value) -> str:
    path = _normalize_abs_path(value, "templates")
    pieces = [p for p in path.split("/") if p]
    current = "/"
    for index, piece in enumerate(pieces):
        current = os.path.join(current, piece)
        last = index == len(pieces) - 1
        try:
            info = os.lstat(current)
        except FileNotFoundError:
            raise ExportError("missing", "pasta de templates nao existe")
        except PermissionError:
            raise ExportError("permission", "sem permissao para acessar templates")
        if stat.S_ISLNK(info.st_mode):
            raise ExportError("unsafe", "symlink no caminho de templates")
        if last:
            if not stat.S_ISDIR(info.st_mode):
                raise ExportError("invalid", "templates nao e um diretorio")
        elif not stat.S_ISDIR(info.st_mode):
            raise ExportError("unsafe", "componente de templates nao e diretorio")
    return path


def _render_custom(templates_path: str, roles: dict[str, str], mode: str) -> dict[str, bytes]:
    try:
        with os.scandir(templates_path) as scan:
            entries = sorted(scan, key=lambda entry: entry.name)
    except PermissionError:
        raise ExportError("permission", "sem permissao para listar templates")
    except OSError:
        raise ExportError("failed", "nao foi possivel ler templates")
    if not entries:
        raise ExportError("template", "nenhum template .tmpl encontrado")
    if len(entries) > MAX_TEMPLATES:
        raise ExportError("limit", "templates demais")
    outputs: dict[str, bytes] = {}
    for entry in entries:
        name = entry.name
        if entry.is_symlink():
            raise ExportError("unsafe", f"symlink em templates: {name}")
        if not entry.is_file(follow_symlinks=False):
            raise ExportError("unsafe", f"entrada especial em templates: {name}")
        if not name.endswith(".tmpl"):
            raise ExportError("template", f"template sem extensao .tmpl: {name}")
        out_name = name[:-5]
        if not _valid_name(out_name):
            raise ExportError("template", f"nome de saida invalido: {name}")
        if out_name in BUILTIN_OUTPUT_NAMES:
            raise ExportError("conflict", f"template colide com saida nativa: {out_name}")
        try:
            info = entry.stat(follow_symlinks=False)
        except OSError:
            raise ExportError("failed", f"nao foi possivel ler template: {name}")
        if info.st_size > MAX_TEMPLATE_BYTES:
            raise ExportError("limit", f"template grande demais: {name}")
        try:
            with open(os.path.join(templates_path, name), "rb") as handle:
                raw = handle.read(MAX_TEMPLATE_BYTES + 1)
        except PermissionError:
            raise ExportError("permission", f"sem permissao para ler template: {name}")
        except OSError:
            raise ExportError("failed", f"nao foi possivel ler template: {name}")
        if len(raw) > MAX_TEMPLATE_BYTES:
            raise ExportError("limit", f"template grande demais: {name}")
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            raise ExportError("template", f"template nao e UTF-8: {name}")
        rendered = render_template(text, roles, mode).encode("utf-8")
        if len(rendered) > MAX_OUTPUT_BYTES:
            raise ExportError("limit", f"saida grande demais: {out_name}")
        outputs[out_name] = rendered
    return outputs


def _build_outputs(roles: dict[str, str], mode: str, formats: list[str],
                   templates_path: str | None) -> dict[str, bytes]:
    outputs: dict[str, bytes] = {}
    for fmt in formats:
        if fmt == "custom":
            continue
        for name, text in _render_builtin(fmt, roles, mode).items():
            data = text.encode("utf-8")
            if len(data) > MAX_OUTPUT_BYTES:
                raise ExportError("limit", f"saida grande demais: {name}")
            outputs[name] = data
    if templates_path is not None:
        outputs.update(_render_custom(templates_path, roles, mode))
    if len(outputs) > MAX_FILES:
        raise ExportError("limit", "arquivos demais")
    if sum(len(data) for data in outputs.values()) > MAX_TOTAL_OUTPUT_BYTES:
        raise ExportError("limit", "saida total grande demais")
    return outputs


def _preview_text(outputs: dict[str, bytes]) -> str:
    blocks = []
    for name in sorted(outputs):
        blocks.append(f"===== {name} =====\n" + outputs[name].decode("utf-8"))
    text = "\n".join(block if block.endswith("\n") else block + "\n" for block in blocks)
    if len(text) > PREVIEW_MAX_CHARS:
        text = text[:PREVIEW_MAX_CHARS] + "\n... (previa truncada)\n"
    return text


def _do_write(directory: str, outputs: dict[str, bytes], mode: str) -> None:
    _, ananta_exists = _inspect_directory(directory, "write")
    ananta = _ananta_path(directory)
    state = _load_state(ananta) if ananta_exists else None
    previous = state["files"] if state else {}
    new_hashes = {name: _sha256(data) for name, data in outputs.items()}
    touched = sorted(set(outputs) | set(previous))
    original: dict[str, tuple[bytes, int] | None] = {}
    backup_total = 0

    for name in touched:
        path = os.path.join(ananta, name)
        try:
            info = os.lstat(path)
        except FileNotFoundError:
            if name in previous:
                raise ExportError("conflict", f"arquivo da ultima exportacao ausente: {name}")
            original[name] = None
            continue
        except PermissionError:
            raise ExportError("permission", "sem permissao para inspecionar Ananta")
        if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode):
            raise ExportError("unsafe", f"arquivo especial em Ananta: {name}")
        if name not in previous:
            raise ExportError("conflict", f"arquivo externo em Ananta: {name}")
        try:
            with open(path, "rb") as handle:
                raw = handle.read(MAX_OUTPUT_BYTES + 1)
        except PermissionError:
            raise ExportError("permission", f"sem permissao para ler: {name}")
        except OSError:
            raise ExportError("failed", f"nao foi possivel ler: {name}")
        if len(raw) > MAX_OUTPUT_BYTES or _sha256(raw) != previous[name]:
            raise ExportError("conflict", f"arquivo alterado desde a ultima exportacao: {name}")
        backup_total += len(raw)
        if backup_total > MAX_BACKUP_BYTES:
            raise ExportError("limit", "backup grande demais")
        original[name] = (raw, stat.S_IMODE(info.st_mode))

    create = sorted(name for name in outputs if original[name] is None)
    restore = {
        name: {
            "content": base64.b64encode(entry[0]).decode("ascii"),
            "sha256": _sha256(entry[0]),
            "mode": entry[1],
        }
        for name, entry in original.items() if entry is not None
    }
    after = {name: new_hashes.get(name) for name in touched}
    new_state = {
        "version": 1,
        "generator": GENERATOR,
        "mode": mode,
        "created_dir": not ananta_exists,
        "files": new_hashes,
        "undo": {"after": after, "create": create, "restore": restore},
    }
    state_bytes = _dump_state(new_state)
    if len(state_bytes) > MAX_STATE_BYTES:
        raise ExportError("limit", "estado de backup grande demais")

    created_dir = False
    if not ananta_exists:
        try:
            os.mkdir(ananta, 0o700)
            created_dir = True
        except FileExistsError:
            raise ExportError("unsafe", "Ananta apareceu durante a gravacao")
        except PermissionError:
            raise ExportError("permission", "sem permissao para criar Ananta")
        except OSError:
            raise ExportError("failed", "nao foi possivel criar Ananta")
    try:
        for name in sorted(outputs):
            _atomic_write(ananta, name, outputs[name], 0o644)
        for name in sorted(previous):
            if name not in outputs:
                try:
                    os.unlink(os.path.join(ananta, name))
                except FileNotFoundError:
                    raise ExportError("conflict", f"arquivo removido durante a gravacao: {name}")
        _atomic_write(ananta, STATE_NAME, state_bytes, 0o600)
    except (ExportError, OSError) as exc:
        _restore_paths(ananta, original)
        if created_dir:
            try:
                os.rmdir(ananta)
            except OSError:
                pass
        if isinstance(exc, ExportError):
            raise
        if isinstance(exc, PermissionError):
            raise ExportError("permission", "sem permissao para gravar")
        raise ExportError("failed", "falha ao gravar arquivos")


def _do_undo(directory: str) -> list[str]:
    _, ananta_exists = _inspect_directory(directory, "undo")
    ananta = _ananta_path(directory)
    if not ananta_exists:
        raise ExportError("backup", "nao ha exportacao para desfazer")
    state = _load_state(ananta)
    if state is None or state["undo"] is None:
        raise ExportError("backup", "nao ha exportacao para desfazer")
    decoded = _decode_restore(state)
    snapshot = _verify_after(ananta, state)
    restore = state["undo"]["restore"]
    create = state["undo"]["create"]
    touched = sorted(snapshot)
    # Se havia arquivos antes da ultima geracao, eles voltam a ser geridos
    # (sem outro undo) para que uma nova exportacao nao os trate como externos.
    managed = None
    if decoded:
        managed = {
            "version": 1,
            "generator": GENERATOR,
            "mode": state["mode"],
            "created_dir": False,
            "files": {name: _sha256(raw) for name, raw in decoded.items()},
            "undo": None,
        }
        managed_bytes = _dump_state(managed)
        if len(managed_bytes) > MAX_STATE_BYTES:
            raise ExportError("limit", "estado restaurado grande demais")
    try:
        for name in sorted(decoded):
            _atomic_write(ananta, name, decoded[name], restore[name]["mode"])
        for name in sorted(create):
            try:
                os.unlink(os.path.join(ananta, name))
            except FileNotFoundError:
                raise ExportError("conflict", f"arquivo ausente durante o rollback: {name}")
        if managed is not None:
            _atomic_write(ananta, STATE_NAME, managed_bytes, 0o600)
        else:
            try:
                os.unlink(os.path.join(ananta, STATE_NAME))
            except FileNotFoundError:
                raise ExportError("backup", "estado de backup ausente durante o rollback")
    except (ExportError, OSError) as exc:
        _restore_paths(ananta, snapshot)
        if isinstance(exc, ExportError):
            raise
        if isinstance(exc, PermissionError):
            raise ExportError("permission", "sem permissao para desfazer")
        raise ExportError("failed", "falha ao desfazer a exportacao")
    if state["created_dir"]:
        try:
            os.rmdir(ananta)
        except OSError:
            pass
    return touched


# ---------------------------------------------------------------------------
# Protocolo JSON

def _response(ok: bool, files=(), directory: str = "", reason: str = "",
              preview: str = "", can_undo: bool = False) -> dict:
    return {
        "ok": bool(ok),
        "files": list(files),
        "directory": directory,
        "reason": reason,
        "preview": preview,
        "canUndo": bool(can_undo),
    }


def handle(request) -> dict:
    directory = ""
    directory_out = ""
    try:
        if not isinstance(request, dict):
            raise ExportError("invalid", "pedido precisa ser um objeto JSON")
        unknown = set(request) - REQUEST_KEYS
        if unknown:
            raise ExportError("invalid", "chave desconhecida no pedido")
        action = request.get("action", "preview")
        if action not in ("preview", "write", "undo"):
            raise ExportError("invalid", "acao invalida")

        raw_directory = request.get("directory")
        if action == "preview" and raw_directory in (None, ""):
            directory = ""
        else:
            directory = _normalize_abs_path(raw_directory, "directory")
            directory_out = _ananta_path(directory)

        if action == "undo":
            touched = _do_undo(directory)
            return _response(True, touched, directory_out, "",
                             f"{len(touched)} arquivo(s) restaurado(s) em {directory_out}.",
                             _peek_can_undo(directory))

        ananta_exists = False
        if directory:
            _, ananta_exists = _inspect_directory(directory, action)

        colors = validate_colors(request.get("colors"))
        dark = request.get("dark", True)
        if not isinstance(dark, bool):
            raise ExportError("invalid", "dark precisa ser booleano")
        mode = "dark" if dark else "light"
        formats = _validate_formats(request.get("formats"))
        roles = derive_roles(colors, dark)
        templates_path = None
        if "custom" in formats:
            templates_path = _validate_templates_dir(request.get("templates"))
        outputs = _build_outputs(roles, mode, formats, templates_path)
        names = sorted(outputs)

        if action == "preview":
            can = _can_undo(_ananta_path(directory)) if directory and ananta_exists else False
            return _response(True, names, directory_out, "", _preview_text(outputs), can)

        _do_write(directory, outputs, mode)
        return _response(True, names, directory_out, "",
                         f"{len(names)} arquivo(s) gravado(s) em {directory_out}.",
                         _peek_can_undo(directory))
    except ExportError as exc:
        return _response(False, [], directory_out, exc.reason, "", _peek_can_undo(directory) if directory_out else False)
    except PermissionError:
        return _response(False, [], directory_out, "permission", "", _peek_can_undo(directory) if directory_out else False)
    except OSError:
        return _response(False, [], directory_out, "failed", "", _peek_can_undo(directory) if directory_out else False)
    except Exception:
        return _response(False, [], directory_out, "failed", "", False)


def main() -> int:
    try:
        raw = sys.stdin.buffer.read(MAX_INPUT_BYTES + 1)
    except OSError:
        response = _response(False, reason="failed")
    else:
        if len(raw) > MAX_INPUT_BYTES:
            response = _response(False, reason="limit")
        else:
            try:
                request = json.loads(raw.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                response = _response(False, reason="invalid")
            else:
                response = handle(request)
    try:
        # ensure_ascii mantem a saida de uma linha valida mesmo com LC_ALL=C.
        sys.stdout.write(json.dumps(response, ensure_ascii=True, separators=(",", ":")) + "\n")
        sys.stdout.flush()
    except OSError:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
