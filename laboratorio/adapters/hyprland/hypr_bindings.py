"""The desktop owns only the bind handles it created. Never unbind a combination."""
from __future__ import annotations

import re

MODS = {"ctrl": ("CTRL", 4), "alt": ("ALT", 8), "logo": ("SUPER", 64), "shift": ("SHIFT", 1)}
SPECIAL = set(("Left Right Up Down space Return BackSpace Delete Tab Escape slash comma period "
               "minus equal Page_Up Page_Down Home End Insert Print XF86MonBrightnessUp "
               "XF86MonBrightnessDown XF86AudioRaiseVolume XF86AudioLowerVolume XF86AudioMute "
               "XF86AudioNext XF86AudioPrev").split())
SPECIAL.update("F" + str(i) for i in range(1, 13))
SPECIAL_NAMES = {name.lower(): name for name in SPECIAL}
LOWER_KEYS = {"Left": "left", "Right": "right", "Up": "up", "Down": "down"}
PREFIX = "Ananta · "
HANDLE = "__ananta_keybinds_v1"
CONFLICT = "Atalho em uso no Hyprland. Escolha outra combinação."
INVALID = "Combinação de teclas inválida."


class Problem(ValueError):
    """Static, localized diagnostic. Never relay IPC payloads to the UI."""


def combination(name, key):
    """Convert a typed shell shortcut to one unambiguous bind and collision key."""
    if not isinstance(key, str) or not key or len(key) > 64:
        raise Problem(INVALID)
    if name == "shell_launcher" and key in ("Super_L", "Super_R"):
        return key, (64, key.lower())
    *mods, last = key.split("-")
    if (len(set(mods)) != len(mods) or set(mods) - MODS.keys() or
            not (re.fullmatch("[a-z0-9]", last) or last in SPECIAL) or
            (not mods and not re.fullmatch(r"F(?:[1-9]|1[0-2])|Print|XF86\w+", last))):
        raise Problem(INVALID)
    words = [alt for mod, (alt, _) in MODS.items() if mod in mods]
    shown = LOWER_KEYS.get(last, last.upper() if len(last) == 1 else last)
    label = " + ".join(words + [shown])
    return label, (sum(MODS[m][1] for m in mods), last.lower())


def dispatcher(field):
    # Both the ID and dispatcher come exclusively from the packaged schema.
    name = field["id"]
    if field.get("command"):
        return 'hl.dsp.global("ananta:' + name + '")'
    commands = {
        "close": "hl.dsp.window.close()",
        "toggle_fullscreen": 'hl.dsp.window.fullscreen({action="toggle"})',
        "toggle_floating": 'hl.dsp.window.float({action="toggle"})',
    }
    if name in commands:
        return commands[name]
    if re.fullmatch("focus_(left|right|up|down)", name):
        return 'hl.dsp.focus({direction="' + name[6:] + '"})'
    match = re.fullmatch(r"shell_(space|send)_([1-9]|10)", name)
    if not match:
        raise Problem(INVALID)
    action = "focus" if match[1] == "space" else "window.move"
    return 'hl.dsp.' + action + '({workspace="' + match[2] + '"})'


class Bindings:
    """Describe matches for Ananta's own handles, retaining no foreign commands."""
    def __init__(self, fields, rows):
        self.fields = fields
        self.foreign = set()
        self.codes = set()
        self.values = {name: "" for name, f in fields.items() if f["kind"] == "key"}
        for row in rows:
            label = row.get("description", "")
            name = label[len(PREFIX):] if label.startswith(PREFIX) else ""
            # A familiar description cannot turn an unrelated user's action
            # into an opt-in. Only the tagged global route may match; older
            # providers can lack dispatcher metadata or expose a Lua handle.
            if name in ("shell_next", "shell_previous"):
                kind = row.get("dispatcher")
                if (kind not in (None, "", "global", "lua", "HL.Dispatcher(global)") or row.get("release") or
                        row.get("submap") or row.get("keycode") or
                        (kind == "global" and row.get("arg") != "ananta:" + name)):
                    name = ""
            mask = int(row["modmask"])
            key = str(row.get("key", ""))
            if name not in self.values:
                if key:
                    self.foreign.add((mask, key.lower()))
                    if key.lower() == "iso_left_tab":
                        self.foreign.add((mask | 1, "tab"))
                if row.get("keycode"):
                    self.codes.add(mask)
                continue
            if self.values[name] or row.get("keycode") or row.get("submap"):
                raise Problem(CONFLICT)
            if key in ("Super_L", "Super_R") and row.get("release"):
                val = key
            else:
                named = SPECIAL_NAMES.get(key.lower(), key)
                val = "-".join([m for m, (_, bit) in MODS.items() if mask & bit] +
                               [key.lower() if len(key) == 1 else named])
            if combination(name, val)[1] != (mask, key.lower()):
                raise Problem(CONFLICT)
            self.values[name] = val

    def service_keys(self):
        """The four reference combinations, never the foreign command or its purpose."""
        slots={"clipboard":(64,"v"),"notices":(65,"v"),"region":(65,"s"),"capture":(0,"print")}
        used=self.foreign | {combination(k,v)[1] for k,v in self.values.items() if v}
        return {k:("occupied" if token in used else "uncertain" if token[0] in self.codes else "unseen")
                for k,token in slots.items()}

    def script(self, changes):
        """Handle swaps together. A missing handle stops before the first removal."""
        edits = {k: v for k, v in changes.items() if k in self.values and v != self.values[k]}
        if not edits:
            return ""
        taken = set()
        checks, removals, additions = [], [], []
        for name, value in (self.values | edits).items():
            handle = HANDLE + "." + name
            if name in edits and self.values[name]:
                checks.append(f'assert({handle},"missing handle")')
                removals.append(f"{handle}:remove();{handle}=nil")
            if not value:
                continue
            combo, token = combination(name, value)
            if token in taken or name in edits and (token in self.foreign or token[0] in self.codes):
                raise Problem(CONFLICT)
            taken.add(token)
            if name in edits:
                release = ",release=true" if value in ("Super_L", "Super_R") else ""
                options = '{description="' + PREFIX + name + '"' + release + '}'
                additions.append(f'{handle}=hl.bind("{combo}",{dispatcher(self.fields[name])},{options})')
        return ";".join([f"{HANDLE}={HANDLE} or {{}}", *checks, *removals, *additions])

