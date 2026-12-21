"""Hyprland 0.57 motion presets aligned with Motion.js.

Pure data and deterministic Lua/conf rendering. No compositor calls, user
profile access or free-form text enters the emitted configuration.
"""
from __future__ import annotations

import math
import re

CURVES = {
    "anantaSpatial": (0.38, 1.21, 0.22, 1.00),
    "anantaDecel": (0.05, 0.70, 0.10, 1.00),
    "anantaAccel": (0.30, 0.00, 0.80, 0.15),
    "anantaEffects": (0.34, 0.80, 0.34, 1.00),
    "anantaSidebar": (0.32, 0.72, 0.00, 1.00),
    "anantaSpringFallback": (0.22, 1.00, 0.36, 1.00),
}

MANAGED_LEAVES = (
    "windowsIn",
    "windowsOut",
    "windowsMove",
    "workspaces",
    "specialWorkspace",
    "layersIn",
    "layersOut",
    "fadeIn",
    "fadeOut",
)
_LEAF_SET = frozenset(MANAGED_LEAVES)
_WINDOW_LEAVES = frozenset(("windowsIn", "windowsOut", "windowsMove"))
_CURVE_NAME = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
_STYLE = re.compile(r"^[A-Za-z0-9 %._-]{0,48}$")

_SPRING_PREFIX = "spring:"

PRESETS = {
    "custom": {"springs": {}, "leaves": ()},
    "ananta": {
        "springs": {
            "anantaSpring": {"stiffness": 340, "damping": 32, "mass": 1.0},
        },
        "leaves": (
            ("windowsIn", True, 3.2, "spring", "anantaSpring", "popin 88%"),
            ("windowsOut", True, 2.0, "bezier", "anantaAccel", "popin 92%"),
            ("windowsMove", True, 3.6, "spring", "anantaSpring", "slide"),
            ("workspaces", True, 3.4, "bezier", "anantaSidebar", "slide"),
            ("specialWorkspace", True, 3.0, "bezier", "anantaSidebar", "slidevert"),
            ("layersIn", True, 2.4, "bezier", "anantaDecel", "fade"),
            ("layersOut", True, 1.6, "bezier", "anantaAccel", "fade"),
            ("fadeIn", True, 2.0, "bezier", "anantaEffects", ""),
            ("fadeOut", True, 1.5, "bezier", "anantaAccel", ""),
        ),
    },
    "snappy": {
        "springs": {
            "anantaSpringSnappy": {"stiffness": 440, "damping": 38, "mass": 1.0},
        },
        "leaves": (
            ("windowsIn", True, 2.4, "spring", "anantaSpringSnappy", "popin 92%"),
            ("windowsOut", True, 1.5, "bezier", "anantaAccel", "popin 95%"),
            ("windowsMove", True, 2.6, "spring", "anantaSpringSnappy", "slide"),
            ("workspaces", True, 2.5, "bezier", "anantaSidebar", "slide"),
            ("specialWorkspace", True, 2.2, "bezier", "anantaSidebar", "slidevert"),
            ("layersIn", True, 1.8, "bezier", "anantaDecel", "fade"),
            ("layersOut", True, 1.2, "bezier", "anantaAccel", "fade"),
            ("fadeIn", True, 1.5, "bezier", "anantaEffects", ""),
            ("fadeOut", True, 1.1, "bezier", "anantaAccel", ""),
        ),
    },
    "gentle": {
        "springs": {
            "anantaSpringGentle": {"stiffness": 260, "damping": 28, "mass": 1.0},
        },
        "leaves": (
            ("windowsIn", True, 4.2, "spring", "anantaSpringGentle", "popin 84%"),
            ("windowsOut", True, 2.6, "bezier", "anantaAccel", "popin 90%"),
            ("windowsMove", True, 4.6, "spring", "anantaSpringGentle", "slide"),
            ("workspaces", True, 4.4, "bezier", "anantaSidebar", "slide"),
            ("specialWorkspace", True, 3.8, "bezier", "anantaSidebar", "slidevert"),
            ("layersIn", True, 3.2, "bezier", "anantaDecel", "fade"),
            ("layersOut", True, 2.2, "bezier", "anantaAccel", "fade"),
            ("fadeIn", True, 2.6, "bezier", "anantaEffects", ""),
            ("fadeOut", True, 2.0, "bezier", "anantaAccel", ""),
        ),
    },
    "reduced": {
        "springs": {},
        "leaves": (
            ("windowsIn", True, 1.4, "bezier", "anantaEffects", "fade"),
            ("windowsOut", True, 1.1, "bezier", "anantaAccel", "fade"),
            ("windowsMove", False, 1.0, "bezier", "anantaEffects", ""),
            ("workspaces", True, 1.4, "bezier", "anantaEffects", "fade"),
            ("specialWorkspace", True, 1.4, "bezier", "anantaEffects", "fade"),
            ("layersIn", True, 1.2, "bezier", "anantaEffects", "fade"),
            ("layersOut", True, 1.0, "bezier", "anantaAccel", "fade"),
            ("fadeIn", True, 1.4, "bezier", "anantaEffects", ""),
            ("fadeOut", True, 1.0, "bezier", "anantaAccel", ""),
        ),
    },
}
_ACTIVE_PRESETS = ("ananta", "snappy", "gentle", "reduced")


def valid_preset(preset_id) -> bool:
    return isinstance(preset_id, str) and preset_id in PRESETS


def _point(value) -> str:
    return f"{float(value):.2f}"


def _number(value) -> str:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError("invalid number")
    if not math.isfinite(value):
        raise ValueError("non-finite number")
    if isinstance(value, int):
        return str(value)
    return str(float(value))


def _leaf_items(animations_reply):
    if isinstance(animations_reply, (list, tuple)):
        items = animations_reply
        if items and isinstance(items[0], (list, tuple)):
            items = items[0]
        return [item for item in items if isinstance(item, dict)]
    return []


def _render_style(leaf, style) -> str:
    # Hyprland 0.57 windows only accept slide/popin/gnome styles; popin 100%
    # keeps a pure cross-fade without spatial movement for the reduced preset.
    if leaf in _WINDOW_LEAVES and style == "fade":
        return "popin 100%"
    return style


def render_lua_lines(preset_id, *, include_enable=True) -> list[str]:
    if not valid_preset(preset_id):
        raise ValueError("invalid motion preset")
    if preset_id == "custom":
        return []
    preset = PRESETS[preset_id]
    lines: list[str] = []
    if include_enable:
        lines.append("hl.config({ animations = { enabled = true } })")
    for name, points in CURVES.items():
        x1, y1, x2, y2 = points
        lines.append(
            f'hl.curve("{name}", {{ type = "bezier", points = {{ '
            f'{{{_point(x1)}, {_point(y1)}}}, {{{_point(x2)}, {_point(y2)}}} }} }})'
        )
    for name, spring in preset["springs"].items():
        lines.append(
            f'hl.curve("{name}", {{ type = "spring", '
            f'stiffness = {_number(spring["stiffness"])}, '
            f'damping = {_number(spring["damping"])}, '
            f'mass = {_number(spring["mass"])} }})'
        )
    for leaf, enabled, speed, kind, curve, style in preset["leaves"]:
        lines.append(
            f'hl.animation({{ leaf = "{leaf}", '
            f'enabled = {"true" if enabled else "false"}, '
            f'speed = {_number(speed)}, {kind} = "{curve}", '
            f'style = "{_render_style(leaf, style)}" }})'
        )
    return lines


def render_lua_script(preset_id, *, include_enable=True, single_line=False) -> str:
    lines = render_lua_lines(preset_id, include_enable=include_enable)
    for line in lines:
        if any(ch in line for ch in "\0\r\n"):
            raise ValueError("unsafe Lua line")
    if not lines:
        return ""
    return "; ".join(lines) if single_line else "\n".join(lines)


def render_conf_lines(preset_id) -> list[str]:
    if not valid_preset(preset_id):
        raise ValueError("invalid motion preset")
    if preset_id == "custom":
        return []
    lines: list[str] = []
    for name, points in CURVES.items():
        x1, y1, x2, y2 = points
        lines.append(
            f"bezier = {name}, {_point(x1)}, {_point(y1)}, "
            f"{_point(x2)}, {_point(y2)}"
        )
    for leaf, enabled, speed, kind, curve, style in PRESETS[preset_id]["leaves"]:
        reference = curve if kind == "bezier" else "anantaSpringFallback"
        parts = [leaf, "1" if enabled else "0", _number(speed), reference]
        rendered_style = _render_style(leaf, style)
        if rendered_style:
            parts.append(rendered_style)
        lines.append("animation = " + ", ".join(parts))
    return lines


def capture_leaves(animations_reply) -> dict[str, dict]:
    captured: dict[str, dict] = {}
    for item in _leaf_items(animations_reply):
        name = item.get("name")
        if not isinstance(name, str) or name not in _LEAF_SET:
            continue
        leaf: dict = {}
        if "enabled" in item:
            leaf["enabled"] = item["enabled"]
        if "speed" in item:
            leaf["speed"] = item["speed"]
        spring = item.get("spring")
        bezier = item.get("bezier")
        if isinstance(spring, str) and spring:
            leaf["spring"] = spring
        elif isinstance(bezier, str) and bezier:
            if bezier.startswith(_SPRING_PREFIX):
                leaf["spring"] = bezier[len(_SPRING_PREFIX):]
            else:
                leaf["bezier"] = bezier
        elif isinstance(spring, str):
            leaf["spring"] = spring
        elif isinstance(bezier, str):
            leaf["bezier"] = bezier
        leaf["style"] = item.get("style", "")
        captured[name] = leaf
    return captured


def _effective_curve(item: dict) -> str | None:
    spring = item.get("spring")
    if isinstance(spring, str) and spring:
        return spring
    bezier = item.get("bezier")
    if isinstance(bezier, str) and bezier:
        if bezier.startswith(_SPRING_PREFIX):
            return bezier[len(_SPRING_PREFIX):]
        return bezier
    return None


def _leaf_matches(leaf, item, enabled, speed, kind, curve, style) -> bool:
    if not isinstance(item, dict):
        return False
    if item.get("enabled") is not enabled:
        return False
    raw_speed = item.get("speed")
    if enabled or raw_speed is not None:
        if (isinstance(raw_speed, bool) or
                not isinstance(raw_speed, (int, float)) or
                not math.isfinite(raw_speed) or
                not math.isclose(float(raw_speed), float(speed), rel_tol=0.0, abs_tol=0.011)):
            return False
    if enabled:
        if _effective_curve(item) != curve:
            return False
        styles = {style}
        if leaf in _WINDOW_LEAVES and style == "fade":
            styles.add("popin 100%")
        return item.get("style", "") in styles
    effective = _effective_curve(item)
    if effective is not None and effective not in (curve, "default"):
        return False
    if "style" in item and item.get("style", "") not in (style, ""):
        return False
    return True


def detect_preset(animations_reply) -> str:
    items = {}
    for item in _leaf_items(animations_reply):
        name = item.get("name")
        if isinstance(name, str) and name in _LEAF_SET:
            if name in items:
                return "custom"
            items[name] = item
    if len(items) < len(MANAGED_LEAVES):
        return "custom"
    for preset_id in _ACTIVE_PRESETS:
        leaves = PRESETS[preset_id]["leaves"]
        if all(_leaf_matches(leaf, items.get(leaf), enabled, speed, kind, curve, style)
               for leaf, enabled, speed, kind, curve, style in leaves):
            return preset_id
    return "custom"


def _valid_curve_name(value) -> bool:
    return isinstance(value, str) and _CURVE_NAME.fullmatch(value) is not None


def render_restore_lua(original_leaves, *, single_line=True) -> str:
    if not isinstance(original_leaves, dict):
        raise ValueError("invalid original animations")
    for name in original_leaves:
        if not isinstance(name, str) or name not in _LEAF_SET:
            raise ValueError("invalid animation leaf")
    lines: list[str] = []
    for name in MANAGED_LEAVES:
        if name not in original_leaves:
            continue
        item = original_leaves[name]
        if not isinstance(item, dict):
            raise ValueError("invalid animation leaf")
        enabled = item.get("enabled")
        if type(enabled) is not bool:
            raise ValueError("invalid animation state")
        speed = item.get("speed")
        if (isinstance(speed, bool) or not isinstance(speed, (int, float)) or
                not math.isfinite(speed) or speed <= 0):
            raise ValueError("invalid animation speed")
        style = item.get("style", "")
        if not isinstance(style, str) or _STYLE.fullmatch(style) is None:
            raise ValueError("invalid animation style")
        spring = item.get("spring")
        bezier = item.get("bezier")
        if spring is not None and not _valid_curve_name(spring):
            raise ValueError("invalid spring name")
        if bezier is not None and not _valid_curve_name(bezier):
            raise ValueError("invalid bezier name")
        if isinstance(spring, str) and spring:
            kind, curve = "spring", spring
        elif isinstance(bezier, str) and bezier:
            kind, curve = "bezier", bezier
        else:
            raise ValueError("missing animation curve")
        lines.append(
            f'hl.animation({{ leaf = "{name}", '
            f'enabled = {"true" if enabled else "false"}, '
            f'speed = {_number(speed)}, {kind} = "{curve}", style = "{style}" }})'
        )
    if not lines:
        return ""
    for line in lines:
        if any(ch in line for ch in "\0\r\n"):
            raise ValueError("unsafe Lua line")
    return "; ".join(lines) if single_line else "\n".join(lines)
