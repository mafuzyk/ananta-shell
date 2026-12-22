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
CUSTOM_LIMIT = 32
CUSTOM_ID_RE = re.compile(r"^custom_[a-z0-9_]{1,32}$")
CUSTOM_APP_RE = re.compile(r"^[A-Za-z0-9._:@-]{1,160}$")
CUSTOM_ACTIONS = frozenset({
    "terminal", "files", "browser", "editor", "code", "media", "chat", "calc",
    "images", "games", "menu", "search", "dashboard", "controls", "notices",
    "clipboard", "capture", "region", "record-screen", "wallpaper",
    "wallpaper-random", "lock", "power-menu", "timer", "eyedropper", "notepad",
    "wellbeing", "settings", "bar", "widgets", "toggle-theme", "mute", "mic",
    "volume-up", "volume-down", "brightness-up", "brightness-down",
    "next", "prev", "toggle",
})
CUSTOM_HYPR_DISPATCHERS = {
    "close_window": "hl.dsp.window.close()",
    "toggle_fullscreen": 'hl.dsp.window.fullscreen({action="toggle"})',
    "toggle_floating": 'hl.dsp.window.float({action="toggle"})',
    "center_window": "hl.dsp.window.center()",
    "pin_window": "hl.dsp.window.pin()",
    "pseudo_tile": "hl.dsp.window.pseudo()",
    "toggle_split": 'hl.dsp.layout("togglesplit")',
    "group_toggle": "hl.dsp.group.toggle()",
    "group_next": "hl.dsp.group.next()",
    "group_prev": "hl.dsp.group.prev()",
    "workspace_next": 'hl.dsp.focus({workspace="e+1"})',
    "workspace_prev": 'hl.dsp.focus({workspace="e-1"})',
    "special_toggle": 'hl.dsp.workspace.toggle_special("magic")',
    "special_move": 'hl.dsp.window.move({workspace="special:magic"})',
    "move_left": 'hl.dsp.window.move({direction="left"})',
    "move_right": 'hl.dsp.window.move({direction="right"})',
    "move_up": 'hl.dsp.window.move({direction="up"})',
    "move_down": 'hl.dsp.window.move({direction="down"})',
    "swap_left": 'hl.dsp.window.swap({direction="left"})',
    "swap_right": 'hl.dsp.window.swap({direction="right"})',
    "swap_up": 'hl.dsp.window.swap({direction="up"})',
    "swap_down": 'hl.dsp.window.swap({direction="down"})',
}


def validate_custom(items):
    """Validate user-created custom shortcuts against strict allowlists."""
    if not isinstance(items, list) or len(items) > CUSTOM_LIMIT:
        raise Problem(INVALID)
    seen_ids = set()
    seen_tokens = set()
    clean = []
    for item in items:
        if (not isinstance(item, dict) or
                set(item) != {"id", "label", "key", "kind", "target"}):
            raise Problem(INVALID)
        cid = item["id"]
        label = item["label"]
        key = item["key"]
        kind = item["kind"]
        target = item["target"]
        if (not isinstance(cid, str) or not CUSTOM_ID_RE.fullmatch(cid) or
                cid in seen_ids):
            raise Problem(INVALID)
        if (not isinstance(label, str) or not 1 <= len(label.strip()) <= 60 or
                not label.isprintable() or any(c in label for c in "\r\n\0")):
            raise Problem(INVALID)
        if not isinstance(key, str) or not key:
            raise Problem(INVALID)
        _, token = combination(cid, key)
        if token in seen_tokens:
            raise Problem(CONFLICT)
        if not isinstance(target, str):
            raise Problem(INVALID)
        if kind == "app":
            if not CUSTOM_APP_RE.fullmatch(target) or ".." in target:
                raise Problem(INVALID)
        elif kind == "action":
            if target not in CUSTOM_ACTIONS:
                raise Problem(INVALID)
        elif kind == "hypr":
            if target not in CUSTOM_HYPR_DISPATCHERS:
                raise Problem(INVALID)
        else:
            raise Problem(INVALID)
        seen_ids.add(cid)
        seen_tokens.add(token)
        clean.append({
            "id": cid,
            "label": label.strip(),
            "key": key,
            "kind": kind,
            "target": target,
        })
    return clean


def custom_dispatcher(item):
    if item["kind"] in ("app", "action"):
        return 'hl.dsp.global("ananta:' + item["id"] + '")'
    return CUSTOM_HYPR_DISPATCHERS[item["target"]]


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
        self.custom_keys = {}
        launcher_aliases = set()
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
                if CUSTOM_ID_RE.fullmatch(name):
                    if name in self.custom_keys or row.get("keycode") or row.get("submap"):
                        raise Problem(CONFLICT)
                    named = SPECIAL_NAMES.get(key.lower(), key)
                    val = "-".join([m for m, (_, bit) in MODS.items() if mask & bit] +
                                   [key.lower() if len(key) == 1 else named])
                    if combination(name, val)[1] != (mask, key.lower()):
                        raise Problem(CONFLICT)
                    self.custom_keys[name] = val
                    continue
                if key:
                    self.foreign.add((mask, key.lower()))
                    if key.lower() == "iso_left_tab":
                        self.foreign.add((mask | 1, "tab"))
                if row.get("keycode"):
                    self.codes.add(mask)
                continue
            if self.values[name]:
                current = self.values[name]
                if (name == "shell_launcher" and key in ("Super_L", "Super_R")
                        and current in ("Super_L", "Super_R")):
                    if (key in launcher_aliases or row.get("keycode") or row.get("submap")
                            or combination(name, key)[1] != (mask, key.lower())):
                        raise Problem(CONFLICT)
                    launcher_aliases.add(key)
                    if key == "Super_L":
                        self.values[name] = key
                    continue
                raise Problem(CONFLICT)
            if row.get("keycode") or row.get("submap"):
                raise Problem(CONFLICT)
            if name == "shell_launcher" and key in ("Super_L", "Super_R"):
                val = key
            else:
                named = SPECIAL_NAMES.get(key.lower(), key)
                val = "-".join([m for m, (_, bit) in MODS.items() if mask & bit] +
                               [key.lower() if len(key) == 1 else named])
            if combination(name, val)[1] != (mask, key.lower()):
                raise Problem(CONFLICT)
            self.values[name] = val
            if name == "shell_launcher" and key in ("Super_L", "Super_R"):
                launcher_aliases.add(key)

    def service_keys(self):
        """The four reference combinations, never the foreign command or its purpose."""
        slots={"clipboard":(64,"v"),"notices":(65,"v"),"region":(65,"s"),"capture":(0,"print")}
        used=(self.foreign | {combination(k,v)[1] for k,v in self.values.items() if v} |
              {combination(k,v)[1] for k,v in self.custom_keys.items() if v})
        return {k:("occupied" if token in used else "uncertain" if token[0] in self.codes else "unseen")
                for k,token in slots.items()}

    def script(self, changes, custom_before=None, custom_after=None):
        """Handle swaps together. A missing handle stops before the first removal."""
        edits = {k: v for k, v in changes.items() if k in self.values and v != self.values[k]}
        custom_enabled = custom_after is not None
        custom_removals, custom_additions = [], []
        after_map = {}
        if custom_enabled:
            validated_after = validate_custom(custom_after)
            before_map = {c["id"]: c for c in (custom_before or [])}
            after_map = {c["id"]: c for c in validated_after}
            for cid in sorted(set(self.custom_keys) | set(after_map)):
                live_val = self.custom_keys.get(cid)
                target_item = after_map.get(cid)
                prev_item = before_map.get(cid)
                changed = False
                if live_val and not target_item:
                    changed = True
                elif target_item and not live_val:
                    changed = True
                elif live_val and target_item:
                    same_token = combination(cid, live_val)[1] == combination(cid, target_item["key"])[1]
                    same_action = (prev_item is not None and
                                   (prev_item["kind"], prev_item["target"]) ==
                                   (target_item["kind"], target_item["target"]))
                    changed = not (same_token and same_action)
                if changed:
                    if live_val:
                        custom_removals.append(cid)
                    if target_item:
                        custom_additions.append(target_item)
        if not edits and not custom_removals and not custom_additions:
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
                tap = value in ("Super_L", "Super_R")
                action = 'hl.dsp.global("ananta:shell_launcher_tap")' if tap else dispatcher(self.fields[name])
                release = ",release=true" if tap else ""
                options = '{description="' + PREFIX + name + '"' + release + '}'
                additions.append(f'{handle}=hl.bind("{combo}",{action},{options})')
        added_ids = {item["id"] for item in custom_additions}
        for cid in custom_removals:
            handle = HANDLE + "." + cid
            checks.append(f'assert({handle},"missing handle")')
            removals.append(f"{handle}:remove();{handle}=nil")
        final_custom = (after_map.values() if custom_enabled else
                        [{"id": cid, "key": ck} for cid, ck in self.custom_keys.items()])
        for item in final_custom:
            cid = item["id"]
            combo, token = combination(cid, item["key"])
            if token in taken or (cid in added_ids and (token in self.foreign or token[0] in self.codes)):
                raise Problem(CONFLICT)
            taken.add(token)
        for item in custom_additions:
            cid = item["id"]
            combo, _ = combination(cid, item["key"])
            handle = HANDLE + "." + cid
            options = '{description="' + PREFIX + cid + '"}'
            additions.append(f'{handle}=hl.bind("{combo}",{custom_dispatcher(item)},{options})')
        return ";".join([f"{HANDLE}={HANDLE} or {{}}", *checks, *removals, *additions])

