"""Map the shipped schema to Hyprland 0.57 values. No free-form expressions."""
from __future__ import annotations

import json
import math
from pathlib import Path
import re

from hypr_bindings import Bindings, Problem, combination
import hypr_motion

GROUPS = json.loads(Path(__file__).with_name("settings.json").read_text())["groups"]
FIELDS = {f["id"]: f for group in GROUPS for f in group["fields"]}
DISPLAY = {"monitor_scale", "monitor_transform"}
KEYBOARD = ("input:kb_layout", "input:kb_model", "input:kb_variant")
KEYMAPS = {"br": ("br", "pc105", "abnt2"), "us": ("us", "", ""),
           "pt": ("pt", "", ""), "intl": ("us", "", "intl")}
INVALID = "Valor inválido para os ajustes do Hyprland."
UNSUPPORTED = "Essa opção não está disponível neste Hyprland."
GAPS = {"general:gaps_in", "general:gaps_out"}
# A change to the swatch edits the first gradient stop, keeping alpha, direction
# and all other colors intact. Refuse formats that cannot round-trip losslessly.
GRADIENT = re.compile(r"([0-9a-f]{8}(?: [0-9a-f]{8}){0,9})(?: ([0-9]{1,3})deg)?", re.ASCII)


def valid(key, value):
    f = FIELDS.get(key)
    if not f:
        return False
    kind = f["kind"]
    if kind == "key":
        return value == "" or bool(combination(key, value))
    if kind == "bool":
        return type(value) is bool
    if kind == "color":
        return isinstance(value, str) and re.fullmatch("#[0-9a-f]{6}", value) is not None
    if kind == "choice":
        return type(value) in (str, int, float) and any(value == c["value"] for c in f["choices"])
    return (kind == "range" and type(value) in (int, float) and f["min"] <= value <= f["max"]
            and math.isclose((value-f["min"])/f["step"], round((value-f["min"])/f["step"]), abs_tol=1e-7))


def validate(values):
    if type(values) is not dict or any(not valid(k, v) for k, v in values.items()):
        raise Problem(INVALID)


# The Lua provider's descriptions return numeric IDs for some named choices
# and a sentinel for the unset libinput defaults. Neither is a profile value.
UNSET_INPUT = frozenset(k for k, f in FIELDS.items() if f.get("deviceDefault"))


def mapped_choice(current, mapping):
    if type(current) is not int or not isinstance(mapping, list) or len(mapping) > 128:
        return None
    inverse, seen = {}, set()
    for pair in mapping:
        if not isinstance(pair, dict) or len(pair) != 1:
            return None
        name, value = next(iter(pair.items()))
        if type(value) is not int or value in inverse or name in seen:
            return None
        inverse[value] = name
        seen.add(name)
    return inverse.get(current)


def option(key, raw, maps=None):
    f = FIELDS[key]
    value = raw.get(f["path"])
    if key in UNSET_INPUT and value in ("", "[[EMPTY]]"):
        return "default"
    if key == "decoration_blur_variant" and not isinstance(value, str):
        return mapped_choice(value, (maps or {}).get(f["path"]))
    if f["kind"] == "color":
        match = GRADIENT.fullmatch(str(value))
        return "#" + match[1][2:8] if match else None
    if f["path"] in GAPS:
        parts = str(value).split()
        if len(parts) == 4 and len(set(parts)) == 1 and re.fullmatch(r"[0-9]{1,3}", parts[0]):
            return int(parts[0])
        return None
    return value


def gradient(before, color):
    match = GRADIENT.fullmatch(str(before))
    if not match:
        raise Problem(UNSUPPORTED)
    stops = match[1].split()
    stops[0] = stops[0][:2] + color[1:]
    literals = ['"rgba(' + s[2:] + s[:2] + ')"' for s in stops]
    if len(stops) == 1 and not int(match[2] or 0):
        return literals[0]
    return "{colors={" + ",".join(literals) + "},angle=" + str(int(match[2] or 0)) + "}"


def valid_hex(color):
    return isinstance(color, str) and re.fullmatch(r"#[0-9a-f]{6}", color) is not None


def gradient_literal(raw_gradient):
    match = GRADIENT.fullmatch(str(raw_gradient))
    if not match:
        raise Problem(UNSUPPORTED)
    literals = ['"rgba(' + s[2:] + s[:2] + ')"' for s in match[1].split()]
    if len(literals) == 1 and not int(match[2] or 0):
        return literals[0]
    return "{colors={" + ",".join(literals) + "},angle=" + str(int(match[2] or 0)) + "}"


def matugen_border_literals(before_active, before_inactive, active_hex, secondary_hex,
                            inactive_hex, *, full_gradient=True):
    if not (valid_hex(active_hex) and valid_hex(secondary_hex) and valid_hex(inactive_hex)):
        raise Problem(INVALID)
    act_match = GRADIENT.fullmatch(str(before_active))
    inact_match = GRADIENT.fullmatch(str(before_inactive))
    if not act_match or not inact_match:
        raise Problem(UNSUPPORTED)
    if full_gradient:
        alpha_a = act_match[1].split()[0][:2]
        angle = int(act_match[2]) if act_match[2] else 45
        act_lit = ('{colors={"rgba(' + active_hex[1:] + alpha_a + ')","rgba('
                   + secondary_hex[1:] + alpha_a + ')"},angle=' + str(angle) + '}')
        alpha_i = inact_match[1].split()[0][:2]
        inact_lit = '"rgba(' + inactive_hex[1:] + alpha_i + ')"'
        return act_lit, inact_lit
    return (gradient(before_active, active_hex), gradient(before_inactive, inactive_hex))


def valid_output(name):
    return isinstance(name, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,95}", name) is not None


def monitor_script(output, changes):
    """Keep the existing mode and logical origin. Never disable or move an output."""
    if not valid_output(output["name"]):
        raise Problem(UNSUPPORTED)
    scale = changes.get("monitor_scale", output["scale"])
    transform = changes.get("monitor_transform", output["transform"])
    if not valid("monitor_scale", scale) or not valid("monitor_transform", transform):
        raise Problem(UNSUPPORTED)
    mode = f'{int(output["width"])}x{int(output["height"])}@{float(output["refreshRate"]):.5f}'
    position = f'{int(output["x"])}x{int(output["y"])}'
    return (f'hl.monitor({{output="{output["name"]}",mode="{mode}",position="{position}",'
            f'scale={scale},transform={int(transform)}}})')


class Snapshot:
    def __init__(self, descriptions, outputs, rows, connector, animations=None):
        self.bindings = Bindings(FIELDS, rows)
        self.raw = {d["name"]: d["current"] for d in descriptions if "current" in d}
        maps = {d["name"]: d["map"] for d in descriptions if "map" in d and "name" in d}
        targets = [m for m in outputs if m.get("name") == connector and not m.get("disabled")]
        if not valid_output(connector) or len(targets) != 1:
            raise Problem("O monitor mudou. Recarregue os ajustes.")
        self.output = targets[0]
        self.values = dict(self.bindings.values)
        for key, field in FIELDS.items():
            if "path" in field:
                value = option(key, self.raw, maps)
                if valid(key, value):
                    self.values[key] = value
        if (valid("monitor_scale", self.output.get("scale")) and
                valid("monitor_transform", self.output.get("transform")) and
                self.output.get("mirrorOf", "none") in ("none", "", None)):
            self.values.update(monitor_scale=float(self.output["scale"]), monitor_transform=int(self.output["transform"]))
        self.keyboard = tuple("" if self.raw.get(k) == "[[EMPTY]]" else self.raw.get(k) for k in KEYBOARD)
        for name, codes in KEYMAPS.items():
            if self.keyboard == codes or (self.keyboard[0] == codes[0] and
                    self.keyboard[1] in ("pc105", "pc104", "") and self.keyboard[2] == codes[2]):
                self.values["keyboard_layout"] = name
                break
        self.animations = (hypr_motion.capture_leaves(animations)
                           if animations is not None else None)
        if animations is not None:
            self.values["ananta_motion_preset"] = hypr_motion.detect_preset(animations)

    def config(self, changes, original_keyboard=None, original_animations=None):
        """Compile validated, edited keys only. A Lua request never contains UI text."""
        validate(changes)
        if not changes.keys() <= self.values.keys():
            raise Problem(UNSUPPORTED)
        args = {}
        motion = []
        for key, value in changes.items():
            if key == "ananta_motion_preset":
                if value == "custom" and original_animations is not None:
                    try:
                        script = hypr_motion.render_restore_lua(original_animations, single_line=True)
                    except ValueError as err:
                        raise Problem(INVALID) from err
                else:
                    script = hypr_motion.render_lua_script(
                        value, include_enable=False, single_line=True)
                if script:
                    motion.append(script)
                continue
            if key == "keyboard_layout":
                codes = original_keyboard or KEYMAPS[value]
                if (not isinstance(codes, (tuple, list)) or len(codes) != 3 or
                        codes[0] != KEYMAPS[value][0] or codes[2] != KEYMAPS[value][2] or
                        codes[1] not in ("", "abnt2", "pc104", "pc105")):
                    raise Problem(INVALID)
                args.update({k: json.dumps(v) for k, v in zip(KEYBOARD, codes)})
                continue
            f = FIELDS[key]
            if "path" not in f:
                continue
            path = f["path"]
            # The stock Lua provider rejects both "" and "[[EMPTY]]" for
            # these libinput choices. Refuse any change without an inverse.
            if key in UNSET_INPUT and "default" in (value, self.values[key]):
                if self.values[key] == value:
                    continue
                raise Problem(UNSUPPORTED)
            args[path] = (gradient(self.raw[path], value) if f["kind"] == "color"
                          else json.dumps(value, allow_nan=False))
        pieces = []
        if args:
            pairs = [f'["{path.replace(":", ".").replace("-", "_")}"]={val}' for path, val in args.items()]
            pieces.append("hl.config({" + ",".join(pairs) + "})")
        pieces.extend(motion)
        return "; ".join(pieces)

    def subset(self, keys):
        return {k: self.values[k] for k in keys}

    def signature(self):
        # Fingerprint only settings that this editor could replace. Ignore focus,
        # refresh counters and other fast-changing window or output metadata.
        extra = {f["id"]: self.raw.get(f["path"]) for f in FIELDS.values()
                 if f["kind"] == "color" and f["id"] in self.values}
        output = {k: self.output.get(k) for k in ("name","x","y","width","height","refreshRate")}
        if self.bindings.custom_keys:
            return self.values, self.keyboard, extra, output, tuple(sorted(self.bindings.custom_keys.items()))
        return self.values, self.keyboard, extra, output

