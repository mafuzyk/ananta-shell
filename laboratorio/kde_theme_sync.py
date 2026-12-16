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
        os.chmod(tmp, 0o644)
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


def merge_kdeglobals(existing: str, sections: dict[str, list[str]], digest: str) -> str:
    blocks = _split_ini(existing)
    kept: list[tuple[str | None, list[str]]] = []
    general_seen = False
    general_updates = {"ColorScheme": SCHEME_NAME, "ColorSchemeHash": digest}
    for name, lines in blocks:
        if name in _MANAGED_SET:
            continue
        if name == "General":
            general_seen = True
            lines = _update_section_keys(lines, general_updates)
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
    return "\n".join(out_lines).rstrip("\n") + "\n"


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
         *, notify: bool = True) -> dict[str, object]:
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

    scheme_text, sections, digest = render_scheme(colors, bool(dark))

    scheme_path = data_dir / "color-schemes" / f"{SCHEME_NAME}.colors"
    _atomic_write(scheme_path, scheme_text)

    kdeglobals_path = cfg_dir / "kdeglobals"
    existing_kde = ""
    if os.path.lexists(kdeglobals_path):
        _safe_target(kdeglobals_path)
        existing_kde = kdeglobals_path.read_text(encoding="utf-8", errors="replace")
    _atomic_write(kdeglobals_path, merge_kdeglobals(existing_kde, sections, digest))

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
    return {
        "ok": True,
        "scheme": SCHEME_NAME,
        "hash": digest,
        "schemePath": str(scheme_path),
        "kdeglobals": str(kdeglobals_path),
        "dolphinrc": str(dolphinrc_path) if dolphin_updated else "",
        "notified": notified,
    }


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
