#!/usr/bin/env python3
# Ananta Shell · sincroniza a paleta ativa da shell com KDE 6 e Dolphin.
# Copyright (C) 2026 Mafu
# SPDX-License-Identifier: GPL-3.0-or-later
"""Sincroniza a paleta da Ananta com Ananta.colors, kdeglobals e dolphinrc.

CLI: lê um objeto JSON em stdin ({"colors": {...}, "dark": true|false}) e grava
atomicamente o esquema KDE 6 do usuário, preservando fontes, ícones e demais
preferências fora das seções de cor. Nunca grava em sessões aninhadas/de teste.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

import binaries
import palette_export as pe

SCHEME_NAME = "Ananta"
MAX_INPUT_BYTES = 32 * 1024
MAX_STATE_INPUT_BYTES = 1024 * 1024
DEFAULT_PALETTE = {
    "primary": "#c1c1ff",
    "secondary": "#c6c4dd",
    "tertiary": "#e9b9d3",
    "primary_container": "#404178",
    "on_primary": "#292a60",
    "surface": "#131318",
    "on_surface": "#e5e1e9",
    "surface_container_highest": "#35343a",
    "source_color": "#25265c",
}
QT6_PLATFORMTHEME_DIRS = (
    "/usr/lib/qt6/plugins/platformthemes",
    "/usr/lib64/qt6/plugins/platformthemes",
    "/usr/lib/x86_64-linux-gnu/qt6/plugins/platformthemes",
    "/usr/lib/aarch64-linux-gnu/qt6/plugins/platformthemes",
    "/run/current-system/sw/lib/qt-6/plugins/platformthemes",
)
XDG_MENU_PATHS = (
    "/etc/xdg/menus/plasma-applications.menu",
    "/usr/share/xdg/menus/plasma-applications.menu",
)
QT6_STYLE_DIRS = (
    "/usr/lib/qt6/plugins/styles",
    "/usr/lib64/qt6/plugins/styles",
    "/usr/lib/x86_64-linux-gnu/qt6/plugins/styles",
    "/usr/lib/aarch64-linux-gnu/qt6/plugins/styles",
    "/run/current-system/sw/lib/qt-6/plugins/styles",
)
BREEZE_ICON_DIRS = (
    "/usr/share/icons/breeze-dark",
    "/usr/share/icons/breeze",
)
GTK_BLOCK_START = "/* >>> ananta-theme >>> */"
GTK_BLOCK_END = "/* <<< ananta-theme <<< */"
GTK_BLOCK_IMPORT = '@import url("ananta-colors.css");'
MANAGED_SECTIONS = (
    "ColorEffects:Disabled",
    "ColorEffects:Inactive",
    "Colors:Button",
    "Colors:Complementary",
    "Colors:Header",
    "Colors:Header][Inactive",
    "Colors:Selection",
    "Colors:Tooltip",
    "Colors:View",
    "Colors:Window",
    "WM",
)
_MANAGED_SET = frozenset(MANAGED_SECTIONS)
_SECTION_RE = re.compile(r"^\[(.+)\]\s*$")


def _any_existing_file(dirs, name: str) -> bool:
    for raw in dirs:
        try:
            if (Path(raw) / name).is_file():
                return True
        except OSError:
            continue
    return False


def _any_existing_dir(dirs) -> bool:
    for raw in dirs:
        try:
            if Path(raw).is_dir():
                return True
        except OSError:
            continue
    return False


def detect_theme_env(*, plugin_dirs=QT6_PLATFORMTHEME_DIRS,
                     menu_paths=XDG_MENU_PATHS) -> dict[str, str]:
    env: dict[str, str] = {}
    if _any_existing_file(plugin_dirs, "KDEPlasmaPlatformTheme6.so"):
        env["QT_QPA_PLATFORMTHEME"] = "kde"
        env["KDE_SESSION_VERSION"] = "6"
    elif _any_existing_file(plugin_dirs, "libqt6ct.so"):
        env["QT_QPA_PLATFORMTHEME"] = "qt6ct"
    if any(os.path.exists(raw) for raw in menu_paths):
        env["XDG_MENU_PREFIX"] = "plasma-"
    if env:
        env["QT_QPA_PLATFORM"] = "wayland;xcb"
    return env


def has_breeze_style(*, style_dirs=QT6_STYLE_DIRS) -> bool:
    return _any_existing_file(style_dirs, "breeze6.so")


def has_breeze_icons(*, icon_dirs=BREEZE_ICON_DIRS) -> bool:
    return _any_existing_dir(icon_dirs)


def _safe_dir(path: Path) -> Path:
    if not path.is_absolute():
        raise ValueError("caminho relativo")
    resolved = path.resolve()
    if path.is_symlink():
        raise ValueError("link simbólico não aceito")
    path.mkdir(parents=True, exist_ok=True)
    info = path.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid():
        raise ValueError("diretório inseguro")
    if resolved != path.resolve():
        raise ValueError("diretório indireto")
    return path


def _safe_target(path: Path) -> None:
    if os.path.lexists(path):
        info = path.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid():
            raise ValueError(f"destino inseguro: {path}")


def _atomic_write(path: Path, text: str) -> None:
    _safe_dir(path.parent)
    _safe_target(path)
    data = text.encode("utf-8")
    fd, tmp_name = tempfile.mkstemp(prefix=".ananta-kde-", dir=str(path.parent))
    tmp = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.chmod(tmp, stat.S_IMODE(path.lstat().st_mode) if os.path.lexists(path) else 0o644)
        _safe_target(path)
        os.replace(tmp, path)
    except BaseException:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
        raise


def _readable_fg(background: str, preferred: str, fallback_dark: str, fallback_light: str) -> str:
    if pe._contrast(background, preferred) >= 4.5:
        return preferred
    return pe._readable(background, (preferred, fallback_light, fallback_dark, "#f5f5f5", "#121212"))


def _color_sections(roles: dict[str, str], dark: bool) -> dict[str, list[str]]:
    b = pe.base16_colors(roles)

    def rgb(hex_color: str) -> str:
        return pe._rgb_triplet(hex_color)

    light_ink = roles["on_surface"] if dark else roles["inverse_on_surface"]
    dark_ink = roles["inverse_on_surface"] if dark else roles["on_surface"]

    def make_section(bg: str, alt: str, fg_pref: str, inactive_pref: str,
                     active_pref: str, link_pref: str, visited_pref: str,
                     neg_pref: str, neu_pref: str, pos_pref: str,
                     focus_pref: str, hover_pref: str) -> list[str]:
        fg = _readable_fg(bg, fg_pref, dark_ink, light_ink)
        inactive = _readable_fg(bg, inactive_pref, dark_ink, light_ink)
        active = _readable_fg(bg, active_pref, dark_ink, light_ink)
        link = _readable_fg(bg, link_pref, dark_ink, light_ink)
        visited = _readable_fg(bg, visited_pref, dark_ink, light_ink)
        negative = _readable_fg(bg, neg_pref, dark_ink, light_ink)
        neutral = _readable_fg(bg, neu_pref, dark_ink, light_ink)
        positive = _readable_fg(bg, pos_pref, dark_ink, light_ink)
        return [
            f"BackgroundAlternate={rgb(alt)}",
            f"BackgroundNormal={rgb(bg)}",
            f"DecorationFocus={rgb(focus_pref)}",
            f"DecorationHover={rgb(hover_pref)}",
            f"ForegroundActive={rgb(active)}",
            f"ForegroundInactive={rgb(inactive)}",
            f"ForegroundLink={rgb(link)}",
            f"ForegroundNegative={rgb(negative)}",
            f"ForegroundNeutral={rgb(neutral)}",
            f"ForegroundNormal={rgb(fg)}",
            f"ForegroundPositive={rgb(positive)}",
            f"ForegroundVisited={rgb(visited)}",
        ]

    surface = roles["surface"]
    view_bg = roles["surface_container_low"]
    alt_bg = roles["surface_container"]
    button_bg = roles["surface_container"]
    button_alt = roles["surface_container_high"]
    header_bg = roles["surface_container_low"]
    header_alt = roles["surface_container"]
    header_inactive_bg = roles["surface"]
    header_inactive_alt = roles["surface_container_low"]
    tooltip_bg = roles["surface_container_highest"]
    tooltip_alt = roles["surface_container_high"]
    sel_bg = roles["primary"]
    sel_alt = roles["primary_container"]
    sel_fg = _readable_fg(sel_bg, roles["on_primary"], dark_ink, light_ink)
    header_fg = _readable_fg(header_bg, roles["on_surface"], dark_ink, light_ink)
    header_inactive_fg = _readable_fg(header_inactive_bg, roles["on_surface_variant"], dark_ink, light_ink)

    base_args = (
        roles["on_surface"], roles["on_surface_variant"], roles["primary"], roles["primary"],
        roles["tertiary"], roles["error"], b["base09"], b["base0B"],
        roles["primary"], roles["primary_container"],
    )

    return {
        "ColorEffects:Disabled": [
            "ChangeSelectionColor=",
            "Color=56,56,56",
            "ColorAmount=0",
            "ColorEffect=0",
            "ContrastAmount=0.65",
            "ContrastEffect=1",
            "Enable=",
            "IntensityAmount=0.1",
            "IntensityEffect=2",
        ],
        "ColorEffects:Inactive": [
            "ChangeSelectionColor=true",
            "Color=112,111,110",
            "ColorAmount=0.025",
            "ColorEffect=2",
            "ContrastAmount=0.1",
            "ContrastEffect=2",
            "Enable=false",
            "IntensityAmount=0",
            "IntensityEffect=0",
        ],
        "Colors:Button": make_section(button_bg, button_alt, *base_args),
        "Colors:Complementary": make_section(header_bg, header_alt, *base_args),
        "Colors:Header": make_section(header_bg, header_alt, *base_args),
        "Colors:Header][Inactive": make_section(
            header_inactive_bg, header_inactive_alt,
            roles["on_surface_variant"], roles["on_surface_variant"], roles["primary"],
            roles["primary"], roles["tertiary"], roles["error"], b["base09"], b["base0B"],
            roles["primary"], roles["primary_container"],
        ),
        "Colors:Selection": make_section(
            sel_bg, sel_alt,
            sel_fg, sel_fg, sel_fg, sel_fg, sel_fg,
            roles["error"], b["base09"], b["base0B"],
            roles["primary"], roles["primary"],
        ),
        "Colors:Tooltip": make_section(tooltip_bg, tooltip_alt, *base_args),
        "Colors:View": make_section(view_bg, alt_bg, *base_args),
        "Colors:Window": make_section(surface, alt_bg, *base_args),
        "WM": [
            f"activeBackground={rgb(header_bg)}",
            f"activeBlend={rgb(header_fg)}",
            f"activeForeground={rgb(header_fg)}",
            f"inactiveBackground={rgb(header_inactive_bg)}",
            f"inactiveBlend={rgb(header_inactive_fg)}",
            f"inactiveForeground={rgb(header_inactive_fg)}",
        ],
    }


def render_scheme(colors: dict[str, str], dark: bool) -> tuple[str, dict[str, list[str]], str]:
    valid = pe.validate_colors(colors)
    roles = pe.derive_roles(valid, dark)
    sections = _color_sections(roles, dark)
    lines = [
        "[General]",
        f"ColorScheme={SCHEME_NAME}",
        f"Name={SCHEME_NAME}",
        "shadeSortColumn=true",
        "",
    ]
    for name in MANAGED_SECTIONS:
        lines.append(f"[{name}]")
        lines.extend(sections[name])
        lines.append("")
    content = "\n".join(lines)
    digest = hashlib.sha1(content.encode("utf-8")).hexdigest()
    return content, sections, digest


def _split_ini(text: str) -> list[tuple[str | None, list[str]]]:
    blocks: list[tuple[str | None, list[str]]] = []
    current_name: str | None = None
    current_lines: list[str] = []
    for raw in text.splitlines():
        match = _SECTION_RE.match(raw)
        if match:
            if current_name is not None or current_lines:
                blocks.append((current_name, current_lines))
            current_name = match.group(1)
            current_lines = []
        else:
            current_lines.append(raw)
    if current_name is not None or current_lines:
        blocks.append((current_name, current_lines))
    return blocks


def _update_section_keys(lines: list[str], updates: dict[str, str]) -> list[str]:
    remaining = dict(updates)
    out: list[str] = []
    for line in lines:
        if "=" in line and not line.lstrip().startswith(("#", ";")):
            key = line.split("=", 1)[0].strip()
            if key in remaining:
                out.append(f"{key}={remaining.pop(key)}")
                continue
        out.append(line)
    # Insert missing keys before trailing blank lines.
    insert_at = len(out)
    while insert_at > 0 and not out[insert_at - 1].strip():
        insert_at -= 1
    extra = [f"{key}={value}" for key, value in remaining.items()]
    return out[:insert_at] + extra + out[insert_at:]


def _ini_value(lines: list[str], key: str) -> str | None:
    for line in lines:
        if "=" in line and not line.lstrip().startswith(("#", ";")):
            name, value = line.split("=", 1)
            if name.strip() == key:
                return value
    return None


def _merge_kdeglobals(existing: str, sections: dict[str, list[str]], digest: str,
                      *, dark: bool = True, breeze_style: bool = False,
                      breeze_icons: bool = False) -> str:
    blocks = _split_ini(existing)
    kept: list[tuple[str | None, list[str]]] = []
    general_seen = False
    kde_seen = False
    icons_seen = False
    general_updates = {"ColorScheme": SCHEME_NAME, "ColorSchemeHash": digest}
    icon_name = "breeze-dark" if dark else "breeze"
    for name, lines in blocks:
        if name in _MANAGED_SET:
            continue
        if name == "General":
            general_seen = True
            lines = _update_section_keys(lines, general_updates)
        elif name == "KDE":
            kde_seen = True
            if breeze_style and _ini_value(lines, "widgetStyle") is None:
                lines = _update_section_keys(lines, {"widgetStyle": "Breeze"})
        elif name == "Icons":
            icons_seen = True
            if breeze_icons:
                current = _ini_value(lines, "Theme")
                if current is None:
                    lines = _update_section_keys(lines, {"Theme": icon_name})
                elif current.strip() in ("breeze", "breeze-dark"):
                    lines = _update_section_keys(lines, {"Theme": icon_name})
        kept.append((name, lines))

    out_lines: list[str] = []
    for name in MANAGED_SECTIONS:
        out_lines.append(f"[{name}]")
        out_lines.extend(sections[name])
        out_lines.append("")
    if not general_seen:
        out_lines.append("[General]")
        out_lines.append(f"ColorScheme={SCHEME_NAME}")
        out_lines.append(f"ColorSchemeHash={digest}")
        out_lines.append("")
    for name, lines in kept:
        if name is not None:
            out_lines.append(f"[{name}]")
        trimmed = list(lines)
        while trimmed and not trimmed[-1].strip():
            trimmed.pop()
        out_lines.extend(trimmed)
        out_lines.append("")
    if breeze_style and not kde_seen:
        out_lines.append("[KDE]")
        out_lines.append("widgetStyle=Breeze")
        out_lines.append("")
    if breeze_icons and not icons_seen:
        out_lines.append("[Icons]")
        out_lines.append(f"Theme={icon_name}")
        out_lines.append("")
    return "\n".join(out_lines).rstrip("\n") + "\n"


def merge_kdeglobals(existing: str, sections: dict[str, list[str]], digest: str,
                     *, dark: bool = True, breeze_style: bool = False,
                     breeze_icons: bool = False) -> str:
    return _merge_kdeglobals(
        existing, sections, digest, dark=dark,
        breeze_style=breeze_style, breeze_icons=breeze_icons,
    )


def merge_dolphinrc(existing: str) -> str:
    blocks = _split_ini(existing)
    seen = False
    out_lines: list[str] = []
    for name, lines in blocks:
        if name == "UiSettings":
            seen = True
            lines = _update_section_keys(lines, {"ColorScheme": SCHEME_NAME})
        if name is not None:
            out_lines.append(f"[{name}]")
        trimmed = list(lines)
        while trimmed and not trimmed[-1].strip():
            trimmed.pop()
        out_lines.extend(trimmed)
        out_lines.append("")
    if not seen:
        out_lines.append("[UiSettings]")
        out_lines.append(f"ColorScheme={SCHEME_NAME}")
        out_lines.append("")
    return "\n".join(out_lines).rstrip("\n") + "\n"


def _gtk_colors_css(roles: dict[str, str], version: str) -> str:
    b = pe.base16_colors(roles)
    breeze = [
        ("theme_bg_color_breeze", roles["surface"]),
        ("theme_fg_color_breeze", roles["on_surface"]),
        ("theme_base_color_breeze", roles["surface_container_low"]),
        ("content_view_bg_breeze", roles["surface_container_low"]),
        ("theme_selected_bg_color_breeze", roles["primary"]),
        ("theme_selected_fg_color_breeze", roles["on_primary"]),
        ("borders_breeze", roles["surface_container_highest"]),
        ("theme_button_background_normal_breeze", roles["surface_container"]),
        ("theme_button_foreground_normal_breeze", roles["on_surface"]),
        ("theme_button_decoration_focus_breeze", roles["primary"]),
        ("theme_button_decoration_hover_breeze", roles["primary_container"]),
        ("link_color_breeze", roles["primary"]),
        ("link_visited_color_breeze", roles["tertiary"]),
        ("error_color_breeze", roles["error"]),
        ("success_color_breeze", b["base0B"]),
        ("theme_header_background_breeze", roles["surface_container"]),
        ("theme_header_foreground_breeze", roles["on_surface"]),
    ]
    base = pe._gtk_css(roles, version).rstrip("\n")
    lines = [base, "", "/* Breeze-GTK */"]
    lines.extend(f"@define-color {name} {value};" for name, value in breeze)
    return "\n".join(lines) + "\n"


def _merge_gtk_css(existing: str) -> str:
    lines = existing.splitlines(keepends=True)
    start: int | None = None
    end: int | None = None
    for index, line in enumerate(lines):
        stripped = line.strip()
        if stripped == GTK_BLOCK_START:
            if start is not None or end is not None:
                raise ValueError("Bloco de tema GTK duplicado")
            start = index
        elif stripped == GTK_BLOCK_END:
            if start is None or end is not None:
                raise ValueError("Bloco de tema GTK inválido")
            end = index
    if (start is None) != (end is None):
        raise ValueError("Bloco de tema GTK incompleto")
    replacement = [GTK_BLOCK_START + "\n", GTK_BLOCK_IMPORT + "\n", GTK_BLOCK_END + "\n"]
    if start is not None:
        lines[start:end + 1] = replacement
        return "".join(lines)
    base = existing
    if base and not base.endswith("\n"):
        base += "\n"
    return base + "".join(replacement)


def _merge_ini_section(existing: str, section: str, updates: dict[str, str]) -> str:
    blocks = _split_ini(existing)
    out_lines: list[str] = []
    seen = False
    for name, lines in blocks:
        if name == section:
            seen = True
            lines = _update_section_keys(lines, updates)
        if name is not None:
            out_lines.append(f"[{name}]")
        out_lines.extend(lines)
    if not seen:
        if out_lines and out_lines[-1].strip():
            out_lines.append("")
        out_lines.append(f"[{section}]")
        out_lines.extend(f"{key}={value}" for key, value in updates.items())
    return "\n".join(out_lines).rstrip("\n") + "\n"


def _merge_gtk_settings(existing: str, dark: bool, breeze_icons: bool) -> str:
    base_updates = {"gtk-application-prefer-dark-theme": "true" if dark else "false"}
    icon_name = "breeze-dark" if dark else "breeze"
    blocks = _split_ini(existing)
    out_lines: list[str] = []
    seen = False
    for name, lines in blocks:
        if name == "Settings":
            seen = True
            updates = dict(base_updates)
            current = _ini_value(lines, "gtk-icon-theme-name")
            if breeze_icons and (current is None or current.strip() in ("breeze", "breeze-dark")):
                updates["gtk-icon-theme-name"] = icon_name
            lines = _update_section_keys(lines, updates)
        if name is not None:
            out_lines.append(f"[{name}]")
        out_lines.extend(lines)
    if not seen:
        if out_lines and out_lines[-1].strip():
            out_lines.append("")
        out_lines.append("[Settings]")
        out_lines.append(f"gtk-application-prefer-dark-theme={'true' if dark else 'false'}")
        if breeze_icons:
            out_lines.append(f"gtk-icon-theme-name={icon_name}")
    return "\n".join(out_lines).rstrip("\n") + "\n"


def _notify_gsettings(env: dict[str, str], dark: bool) -> bool:
    if not env.get("DBUS_SESSION_BUS_ADDRESS"):
        return False
    gsettings = binaries.resolve("gsettings")
    if not gsettings:
        return False
    try:
        res = subprocess.run(
            [gsettings, "set", "org.gnome.desktop.interface", "color-scheme",
             "prefer-dark" if dark else "prefer-light"],
            env={
                "DBUS_SESSION_BUS_ADDRESS": env["DBUS_SESSION_BUS_ADDRESS"],
                "PATH": binaries.trusted_path() or "/usr/bin:/bin",
                "LC_ALL": "C",
            },
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=2,
            check=False,
        )
        return res.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def sync_gtk(roles: dict[str, str], dark: bool, cfg_dir: Path | str, env: dict[str, str],
             *, notify: bool = True, breeze_icons: bool = False) -> dict[str, object]:
    if env.get("MAFU_NESTED") or env.get("ANANTA_GUEST") or env.get("HOME") == "/nonexistent":
        raise ValueError("sincronização bloqueada em ambiente isolado")
    cfg_dir = Path(cfg_dir)
    if cfg_dir.is_symlink():
        raise ValueError("diretório de configuração inseguro")
    result: dict[str, object] = {}
    for version, key in (("3", "gtk3"), ("4", "gtk4")):
        folder = cfg_dir / f"gtk-{version}.0"
        colors_path = folder / "ananta-colors.css"
        _atomic_write(colors_path, _gtk_colors_css(roles, version))
        css_path = folder / "gtk.css"
        existing_css = ""
        if os.path.lexists(css_path):
            _safe_target(css_path)
            existing_css = css_path.read_text(encoding="utf-8", errors="replace")
        _atomic_write(css_path, _merge_gtk_css(existing_css))
        settings_path = folder / "settings.ini"
        existing_settings = ""
        if os.path.lexists(settings_path):
            _safe_target(settings_path)
            existing_settings = settings_path.read_text(encoding="utf-8", errors="replace")
        _atomic_write(settings_path, _merge_gtk_settings(existing_settings, dark, breeze_icons))
        result[key] = str(colors_path)
    result["gsettings"] = _notify_gsettings(env, dark) if notify else False
    return result


def sync_qtct(roles: dict[str, str], cfg_dir: Path | str,
              env: dict[str, str]) -> dict[str, str]:
    if env.get("MAFU_NESTED") or env.get("ANANTA_GUEST") or env.get("HOME") == "/nonexistent":
        raise ValueError("sincronização bloqueada em ambiente isolado")
    cfg_dir = Path(cfg_dir)
    if cfg_dir.is_symlink():
        raise ValueError("diretório de configuração inseguro")
    written: dict[str, str] = {}
    content = pe._qtct_conf(roles, "dark")
    for tool in ("qt6ct", "qt5ct"):
        tool_dir = cfg_dir / tool
        conf_path = tool_dir / f"{tool}.conf"
        if env.get("QT_QPA_PLATFORMTHEME") != tool and not conf_path.is_file():
            continue
        _safe_dir(tool_dir)
        existing = ""
        if os.path.lexists(conf_path):
            _safe_target(conf_path)
            existing = conf_path.read_text(encoding="utf-8", errors="replace")
        colors_path = tool_dir / "colors" / f"{SCHEME_NAME}.conf"
        _atomic_write(colors_path, content)
        merged = _merge_ini_section(existing, "Appearance", {
            "custom_palette": "true",
            "color_scheme_path": str(colors_path),
        })
        _atomic_write(conf_path, merged)
        written[tool] = str(colors_path)
    return written


def _notify_kde(env: dict[str, str]) -> bool:
    if not env.get("DBUS_SESSION_BUS_ADDRESS"):
        return False
    dbus_send = binaries.resolve("dbus-send")
    if not dbus_send:
        return False
    try:
        res = subprocess.run(
            [dbus_send, "--session", "--type=signal", "/KGlobalSettings",
             "org.kde.KGlobalSettings.notifyChange", "int32:0", "int32:0"],
            env={
                "DBUS_SESSION_BUS_ADDRESS": env["DBUS_SESSION_BUS_ADDRESS"],
                "PATH": binaries.trusted_path() or "/usr/bin:/bin",
                "LC_ALL": "C",
            },
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=3,
            check=False,
        )
        return res.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def sync(colors: dict[str, str], dark: bool, env: dict[str, str] | None = None,
         *, notify: bool = True, include_gtk: bool = True, include_qtct: bool = True,
         breeze_style: bool | None = None,
         breeze_icons: bool | None = None) -> dict[str, object]:
    source = dict(os.environ if env is None else env)
    if source.get("MAFU_NESTED") or source.get("ANANTA_GUEST"):
        raise ValueError("sincronização bloqueada em ambiente isolado")
    home_raw = source.get("HOME") or ""
    if not home_raw or home_raw == "/nonexistent" or not os.path.isabs(home_raw):
        raise ValueError("HOME inválido")
    home = Path(home_raw)
    if not home.is_dir() or home.is_symlink():
        raise ValueError("HOME inseguro")

    cfg_raw = source.get("XDG_CONFIG_HOME") or ""
    cfg_dir = Path(cfg_raw) if (cfg_raw and os.path.isabs(cfg_raw)) else home / ".config"
    data_raw = source.get("XDG_DATA_HOME") or ""
    data_dir = Path(data_raw) if (data_raw and os.path.isabs(data_raw)) else home / ".local/share"

    valid = pe.validate_colors(colors)
    dark = bool(dark)
    roles = pe.derive_roles(valid, dark)
    scheme_text, sections, digest = render_scheme(valid, dark)
    if breeze_style is None:
        breeze_style = has_breeze_style()
    if breeze_icons is None:
        breeze_icons = has_breeze_icons()

    scheme_path = data_dir / "color-schemes" / f"{SCHEME_NAME}.colors"
    _atomic_write(scheme_path, scheme_text)

    kdeglobals_path = cfg_dir / "kdeglobals"
    existing_kde = ""
    if os.path.lexists(kdeglobals_path):
        _safe_target(kdeglobals_path)
        existing_kde = kdeglobals_path.read_text(encoding="utf-8", errors="replace")
    _atomic_write(
        kdeglobals_path,
        merge_kdeglobals(
            existing_kde, sections, digest, dark=dark,
            breeze_style=breeze_style, breeze_icons=breeze_icons,
        ),
    )

    dolphinrc_path = cfg_dir / "dolphinrc"
    dolphin_updated = False
    if os.path.lexists(dolphinrc_path) or binaries.resolve("dolphin"):
        existing_dolphin = ""
        if os.path.lexists(dolphinrc_path):
            _safe_target(dolphinrc_path)
            existing_dolphin = dolphinrc_path.read_text(encoding="utf-8", errors="replace")
        _atomic_write(dolphinrc_path, merge_dolphinrc(existing_dolphin))
        dolphin_updated = True

    notified = _notify_kde(source) if notify else False
    result: dict[str, object] = {
        "ok": True,
        "scheme": SCHEME_NAME,
        "hash": digest,
        "schemePath": str(scheme_path),
        "kdeglobals": str(kdeglobals_path),
        "dolphinrc": str(dolphinrc_path) if dolphin_updated else "",
        "notified": notified,
    }
    if include_gtk:
        result.update(sync_gtk(roles, dark, cfg_dir, source, notify=notify,
                               breeze_icons=breeze_icons))
    else:
        result.update({"gtk3": "", "gtk4": "", "gsettings": False})
    if include_qtct:
        result["qtct"] = sync_qtct(roles, cfg_dir, source)
    else:
        result["qtct"] = {}
    return result


def _state_json(path: Path) -> dict | None:
    if not os.path.lexists(path):
        return None
    try:
        info = path.lstat()
        if (stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode)
                or info.st_uid != os.getuid() or info.st_size > MAX_STATE_INPUT_BYTES):
            return None
        if path.resolve(strict=True) != path:
            return None
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except OSError:
        return None
    try:
        if not os.path.samestat(info, os.fstat(fd)):
            return None
        raw = b""
        while len(raw) <= MAX_STATE_INPUT_BYTES:
            chunk = os.read(fd, 65536)
            if not chunk:
                break
            raw += chunk
    except OSError:
        return None
    finally:
        os.close(fd)
    if len(raw) > MAX_STATE_INPUT_BYTES:
        return None
    try:
        data = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def resolve_install_palette(env: dict[str, str]) -> tuple[dict[str, str], bool]:
    fallback = (dict(DEFAULT_PALETTE), True)
    home_raw = env.get("HOME") or ""
    state_raw = env.get("XDG_STATE_HOME") or ""
    if state_raw and os.path.isabs(state_raw):
        state_root = Path(state_raw)
    elif home_raw and os.path.isabs(home_raw):
        state_root = Path(home_raw) / ".local/state"
    else:
        return fallback
    for folder in ("daily", "editor"):
        data = _state_json(state_root / "ananta" / folder / "shell.json")
        if data is None:
            continue
        raw_colors = data.get("colors")
        try:
            colors = pe.validate_colors(raw_colors)
        except Exception:
            continue
        surface = colors.get("surface", "")
        if len(surface) == 7 and surface.startswith("#"):
            r = int(surface[1:3], 16)
            g = int(surface[3:5], 16)
            b = int(surface[5:7], 16)
            dark = (0.2126 * r + 0.7152 * g + 0.0722 * b) < 128
        else:
            dark = True
        return colors, dark
    return fallback


def apply_on_install(env: dict[str, str]) -> dict[str, object]:
    source = dict(os.environ if env is None else env)
    if source.get("MAFU_NESTED") or source.get("ANANTA_GUEST"):
        return {"ok": False, "skipped": True}
    home_raw = source.get("HOME") or ""
    if not home_raw or home_raw == "/nonexistent" or not os.path.isabs(home_raw):
        return {"ok": False, "skipped": True}
    home = Path(home_raw)
    if not home.is_dir() or home.is_symlink():
        return {"ok": False, "skipped": True}
    colors, dark = resolve_install_palette(source)
    return sync(
        colors, dark, env=source,
        notify=bool(source.get("DBUS_SESSION_BUS_ADDRESS")),
    )


def main() -> int:
    try:
        raw = sys.stdin.buffer.read(MAX_INPUT_BYTES + 1)
        if not raw or len(raw) > MAX_INPUT_BYTES:
            raise ValueError("entrada inválida")
        payload = json.loads(raw.decode("utf-8"))
        if not isinstance(payload, dict):
            raise ValueError("entrada inválida")
        colors = payload.get("colors")
        dark = bool(payload.get("dark", True))
        if not isinstance(colors, dict):
            raise ValueError("paleta inválida")
        result = sync(colors, dark)
        print(json.dumps(result, ensure_ascii=False))
        return 0
    except Exception as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False))
        return 1


if __name__ == "__main__":
    sys.exit(main())
