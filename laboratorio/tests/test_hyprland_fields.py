"""Purely local checks for the expanded Hyprland 0.57 settings schema.

No compositor, socket, display, subprocess or user profile is touched. The
peer below is an in-memory mock; colors and every other value are written and
read back through the same Lua strings that settings.py would send.
"""
import copy
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

ADAPTER = Path(__file__).resolve().parents[1] / "adapters/hyprland"
spec = importlib.util.spec_from_file_location("native_settings_fields", ADAPTER / "settings.py")
app = importlib.util.module_from_spec(spec)
spec.loader.exec_module(app)
from hypr_values import FIELDS, GROUPS, Snapshot, gradient, valid, validate, monitor_script  # noqa: E402
from hypr_bindings import Problem  # noqa: E402

DISPLAY = dict(name="WAYLAND-1", width=1920, height=1080, x=0, y=0,
               scale=1, transform=0, refreshRate=60)
GAPS = {"general:gaps_in", "general:gaps_out"}

# Every field added to settings.json, with its kind, Hyprland option path and
# bundled default. All paths are present in the local /usr/bin/Hyprland 0.57.2
# option table (checked statically with strings, never by starting it).
NEW = {
    # windows / layouts / groups
    "master_new_status": ("choice", "master:new_status", "slave"),
    "master_new_on_top": ("bool", "master:new_on_top", False),
    "master_new_on_active": ("choice", "master:new_on_active", "none"),
    "master_always_keep_position": ("bool", "master:always_keep_position", False),
    "dwindle_force_split": ("choice", "dwindle:force_split", 0),
    "scrolling_direction": ("choice", "scrolling:direction", "right"),
    "scrolling_column_width": ("range", "scrolling:column_width", 0.5),
    "scrolling_fullscreen_on_one_column": ("bool", "scrolling:fullscreen_on_one_column", True),
    "scrolling_follow_focus": ("choice", "scrolling:follow_focus", 1),
    "scrolling_wrap_focus": ("bool", "scrolling:wrap_focus", True),
    "scrolling_wrap_swapcol": ("bool", "scrolling:wrap_swapcol", True),
    "general_allow_tearing": ("bool", "general:allow_tearing", False),
    "general_no_focus_fallback": ("bool", "general:no_focus_fallback", False),
    "binds_drag_center_window": ("bool", "binds:drag_center_window", True),
    "binds_movefocus_cycles_fullscreen": ("bool", "binds:movefocus_cycles_fullscreen", False),
    "binds_movefocus_cycles_groupfirst": ("bool", "binds:movefocus_cycles_groupfirst", False),
    "misc_focus_on_activate": ("bool", "misc:focus_on_activate", False),
    "misc_close_special_on_empty": ("bool", "misc:close_special_on_empty", True),
    "misc_enable_swallow": ("bool", "misc:enable_swallow", False),
    "group_auto_group": ("bool", "group:auto_group", True),
    "group_insert_after_current": ("bool", "group:insert_after_current", True),
    "group_focus_removed_window": ("bool", "group:focus_removed_window", True),
    "group_drag_into_group": ("choice", "group:drag_into_group", 1),
    "groupbar_enabled": ("bool", "group:groupbar:enabled", True),
    "groupbar_render_titles": ("bool", "group:groupbar:render_titles", True),
    "groupbar_height": ("range", "group:groupbar:height", 14),
    "groupbar_font_size": ("range", "group:groupbar:font_size", 8),
    "groupbar_rounding": ("range", "group:groupbar:rounding", 1),
    "groupbar_text_padding": ("range", "group:groupbar:text_padding", 0),
    "groupbar_middle_click_close": ("bool", "group:groupbar:middle_click_close", True),
    "groupbar_disable_when_only": ("bool", "group:groupbar:disable_when_only", False),
    "groupbar_scrolling": ("bool", "group:groupbar:scrolling", True),
    "groupbar_stacked": ("bool", "group:groupbar:stacked", False),
    "groupbar_gaps_in": ("range", "group:groupbar:gaps_in", 2),
    "groupbar_gaps_out": ("range", "group:groupbar:gaps_out", 2),
    # pointer / mouse / touchpad
    "input_accel_profile": ("choice", "input:accel_profile", "adaptive"),
    "input_force_no_accel": ("bool", "input:force_no_accel", False),
    "input_mouse_refocus": ("bool", "input:mouse_refocus", True),
    "input_scroll_method": ("choice", "input:scroll_method", "2fg"),
    "input_scroll_button_lock": ("bool", "input:scroll_button_lock", False),
    "input_follow_mouse_shrink": ("range", "input:follow_mouse_shrink", 0),
    "input_float_switch_override_focus": ("choice", "input:float_switch_override_focus", 1),
    "input_special_fallthrough": ("bool", "input:special_fallthrough", False),
    "input_swallow_focus_click": ("bool", "input:swallow_focus_click", False),
    "cursor_warp_back_after_non_mouse_input": ("bool", "cursor:warp_back_after_non_mouse_input", False),
    "cursor_persistent_warps": ("bool", "cursor:persistent_warps", False),
    "touchpad_clickfinger_behavior": ("bool", "input:touchpad:clickfinger_behavior", False),
    "touchpad_tap_button_map": ("choice", "input:touchpad:tap_button_map", "lrm"),
    "touchpad_drag_lock": ("choice", "input:touchpad:drag_lock", 0),
    "touchpad_middle_button_emulation": ("bool", "input:touchpad:middle_button_emulation", False),
    "touchpad_drag_3fg": ("choice", "input:touchpad:drag_3fg", 0),
    "touchpad_flip_x": ("bool", "input:touchpad:flip_x", False),
    "touchpad_flip_y": ("bool", "input:touchpad:flip_y", False),
    # gestures / spaces
    "gestures_workspace_swipe_cancel_ratio": ("range", "gestures:workspace_swipe_cancel_ratio", 0.5),
    "gestures_workspace_swipe_forever": ("bool", "gestures:workspace_swipe_forever", False),
    "gestures_workspace_swipe_touch": ("bool", "gestures:workspace_swipe_touch", False),
    "gestures_workspace_swipe_touch_invert": ("bool", "gestures:workspace_swipe_touch_invert", False),
    "gestures_workspace_swipe_use_r": ("bool", "gestures:workspace_swipe_use_r", False),
    "gestures_workspace_swipe_direction_lock_threshold":
        ("range", "gestures:workspace_swipe_direction_lock_threshold", 10),
    # borders / shadows / glow / colors
    "general_extend_border_grab_area": ("range", "general:extend_border_grab_area", 15),
    "general_hover_icon_on_border": ("bool", "general:hover_icon_on_border", True),
    "general_resize_corner": ("choice", "general:resize_corner", 0),
    "decoration_border_part_of_window": ("bool", "decoration:border_part_of_window", True),
    "decoration_rounding_power": ("range", "decoration:rounding_power", 2),
    "decoration_fullscreen_opacity": ("range", "decoration:fullscreen_opacity", 1),
    "decoration_dim_special": ("range", "decoration:dim_special", 0.2),
    "decoration_dim_modal": ("bool", "decoration:dim_modal", True),
    "theme_nogroup_border_color": ("color", "general:col.nogroup_border", "#ffaaff"),
    "theme_nogroup_border_active_color": ("color", "general:col.nogroup_border_active", "#ff50ff"),
    "shadow_color_inactive": ("color", "decoration:shadow:color_inactive", "#1a1a1a"),
    "shadow_render_power": ("range", "decoration:shadow:render_power", 3),
    "shadow_sharp": ("bool", "decoration:shadow:sharp", False),
    "shadow_scale": ("range", "decoration:shadow:scale", 1),
    "glow_color_inactive": ("color", "decoration:glow:color_inactive", "#33ccff"),
    "glow_range": ("range", "decoration:glow:range", 10),
    "glow_render_power": ("range", "decoration:glow:render_power", 3),
    # effects / native blur / wobble / groupbar blur
    "decoration_blur_ignore_opacity": ("bool", "decoration:blur:ignore_opacity", True),
    "decoration_blur_new_optimizations": ("bool", "decoration:blur:new_optimizations", True),
    "decoration_blur_xray": ("bool", "decoration:blur:xray", False),
    "decoration_blur_proportional": ("bool", "decoration:blur:proportional", False),
    "decoration_blur_noise": ("range", "decoration:blur:noise", 0.0117),
    "decoration_blur_contrast": ("range", "decoration:blur:contrast", 0.8916),
    "decoration_blur_brightness": ("range", "decoration:blur:brightness", 1),
    "decoration_blur_vibrancy": ("range", "decoration:blur:vibrancy", 0.1696),
    "decoration_blur_vibrancy_darkness": ("range", "decoration:blur:vibrancy_darkness", 0),
    "decoration_blur_input_methods": ("bool", "decoration:blur:input_methods", False),
    "decoration_motion_blur_samples": ("range", "decoration:motion_blur:samples", 7),
    "decoration_wobble_intensity": ("range", "decoration:wobble:intensity", 0.2),
    "decoration_wobble_stiffness": ("range", "decoration:wobble:stiffness", 200),
    "decoration_wobble_damping": ("range", "decoration:wobble:damping", 12),
    "decoration_wobble_mass": ("range", "decoration:wobble:mass", 1),
    "decoration_wobble_mesh": ("range", "decoration:wobble:mesh", 12),
    "groupbar_blur": ("bool", "group:groupbar:blur", False),
}


def base_raw():
    """A complete, valid descriptions snapshot built from bundled defaults."""
    raw = {}
    for key, field in FIELDS.items():
        if field["kind"] == "key" or "path" not in field:
            continue
        path, default = field["path"], copy.deepcopy(field["default"])
        if field["kind"] == "color":
            raw[path] = "80" + default[1:]
        elif path in GAPS:
            raw[path] = f"{default} {default} {default} {default}"
        else:
            raw[path] = default
    # Keep the representative multi-stop, alpha-bearing color and keyboard.
    raw.update({
        "general:col.active_border": "bf012345 fffedcba 65deg",
        "general:gaps_in": "6 6 6 6",
        "input:kb_layout": "us", "input:kb_model": "pc105", "input:kb_variant": "[[EMPTY]]",
    })
    return raw


def snapshot(raw=None, outputs=None, rows=()):
    return Snapshot([dict(name=k, current=v) for k, v in (raw if raw is not None else base_raw()).items()],
                    [dict(DISPLAY)] if outputs is None else outputs, rows, DISPLAY["name"])


def lua_path(path):
    return path.replace(":", ".").replace("-", "_")


def parse_color(script, pos):
    if script.startswith('"rgba(', pos):
        end = script.index(')"', pos)
        rgba = script[pos + 6:end]
        assert len(rgba) == 8 and all(c in "0123456789abcdef" for c in rgba)
        return rgba[6:8] + rgba[:6]
    if script.startswith("{colors={", pos):
        end = script.index("},angle=", pos)
        colors = script[pos + 9:end]
        rest = script[end + 8:]
        angle = ""
        if rest.startswith("0}") or rest.startswith("0") and rest.endswith("}"):
            pass
        angle_text, tail = rest.split("}", 1)
        angle = int(angle_text)
        stops = []
        cursor = 0
        while True:
            start = colors.find("rgba(", cursor)
            if start < 0:
                break
            rgba = colors[start + 5:start + 13]
            assert len(rgba) == 8
            stops.append(rgba[6:8] + rgba[:6])
            cursor = start + 13
        assert len(stops) == colors.count("rgba(")
        raw = " ".join(stops)
        if angle:
            raw += f" {angle}deg"
        return raw
    raise AssertionError(script[pos:pos + 80])


def apply_script(peer, script):
    """Mock only the subset of hl.config used by these fields."""
    if not script.startswith("hl.config("):
        return
    for key, field in FIELDS.items():
        if "path" not in field:
            continue
        marker = '["' + lua_path(field["path"]) + '"]='
        if marker not in script:
            continue
        pos = script.index(marker) + len(marker)
        if field["kind"] == "color":
            peer.raw[field["path"]] = parse_color(script, pos)
        else:
            value, _ = json.JSONDecoder().raw_decode(script[pos:])
            peer.raw[field["path"]] = value


class Peer:
    session = [44, 65, 7, 8]

    def __init__(self, raw=None, rows=(), output=None):
        self.raw = copy.deepcopy(base_raw() if raw is None else raw)
        self.rows = list(rows)
        self.output = dict(DISPLAY if output is None else output)
        self.scripts = []
        self.on_apply = None

    def query(self, name):
        if name == "monitors":
            return [dict(self.output)]
        if name == "status":
            return {"configProvider": "lua"}
        raise AssertionError(name)

    def snapshot(self, connector):
        assert connector == self.output["name"]
        return Snapshot([dict(name=k, current=v) for k, v in self.raw.items()],
                        [dict(self.output)], self.rows, connector)

    def apply(self, script):
        self.scripts.append(script)
        apply_script(self, script)
        if self.on_apply:
            self.on_apply(self, script)


class Schema(unittest.TestCase):
    def test_new_fields_are_simple_unique_and_gated_by_bundled_schema(self):
        seen_ids, seen_paths = set(), set()
        for group in GROUPS:
            for field in group["fields"]:
                key = field["id"]
                self.assertNotIn(key, seen_ids)
                seen_ids.add(key)
                self.assertTrue(valid(key, field["default"]))
                if field["kind"] != "key":
                    self.assertIn(field["kind"], {"bool", "range", "choice", "color"})
                    self.assertNotEqual(field["default"], "")
                    for bad in ("", None, [], {}, "\n", ";", "true"):
                        with self.subTest(key=key, bad=bad), self.assertRaises(Problem):
                            validate({key: bad})
                if "path" in field:
                    self.assertNotIn(field["path"], seen_paths)
                    seen_paths.add(field["path"])
        for key, (kind, path, default) in NEW.items():
            with self.subTest(key=key):
                self.assertIn(key, FIELDS)
                field = FIELDS[key]
                self.assertEqual((field["kind"], field["path"], field["default"]),
                                 (kind, path, default))
                self.assertEqual(valid(key, default), True)
        new_paths = {path for _, path, _ in NEW.values()}
        self.assertEqual(len(new_paths), len(NEW))
        self.assertTrue(new_paths <= seen_paths)

    def test_new_choices_are_closed_and_ranges_are_numeric(self):
        for key, field in FIELDS.items():
            if key not in NEW:
                continue
            with self.subTest(key=key):
                if field["kind"] == "choice":
                    self.assertTrue(field["choices"])
                    values = [c["value"] for c in field["choices"]]
                    self.assertEqual(len(values), len(set(values)))
                    self.assertIn(field["default"], values)
                    self.assertFalse(any(type(v) is bool or v == "" for v in values))
                    self.assertTrue(valid(key, values[-1]))
                    bad = "__not_a_choice__" if isinstance(values[-1], str) else values[-1] + 100
                    with self.assertRaises(Problem):
                        validate({key: bad})
                elif field["kind"] == "range":
                    self.assertLess(field["min"], field["max"])
                    self.assertGreater(field["step"], 0)
                    self.assertTrue(field["min"] <= field["default"] <= field["max"])
                    for bad in (field["min"] - field["step"], field["max"] + field["step"],
                                field["default"] + field["step"] / 2,
                                float("nan"), float("inf"), True, "1"):
                        with self.assertRaises(Problem):
                            validate({key: bad})
                elif field["kind"] == "bool":
                    for bad in (0, 1, "true", [], {}):
                        with self.assertRaises(Problem):
                            validate({key: bad})
                elif field["kind"] == "color":
                    for bad in ("#fff", "#12345678", "rgba(112233ff)", "#GGGGGG",
                                "112233", 123):
                        with self.assertRaises(Problem):
                            validate({key: bad})

    def test_description_map_translates_values_by_name_instead_of_json_order(self):
        key, path = "decoration_blur_variant", "decoration:blur:variant"
        def peer(value, mapping):
            return Snapshot([dict(name=path, current=value, map=mapping)], [DISPLAY], [], DISPLAY["name"])
        mapping = [{"aurora": 9}, {"kawase": 0}, {"haze": 10}, {"new": 99}]
        view = peer(0, mapping)
        self.assertEqual(view.values[key], "kawase")
        self.assertEqual(peer(9, mapping).values[key], "aurora")
        self.assertIn('["decoration.blur.variant"]="aurora"', view.config({key:"aurora"}))
        self.assertEqual(peer("frost", None).values[key], "frost")
        for val, data in [(99, mapping), (True, mapping), (0, []), (0, None),
                          (0, [{"aurora": 0}, {"kawase": 0}]), (0, [{"kawase":False}]),
                          (0, [{"kawase": 0}, {"kawase":1}]), (0, [1])]:
            with self.subTest(val=val, data=data):
                self.assertNotIn(key, peer(val, data).values)

    def test_device_default_cannot_be_restored_through_hl_config(self):
        for key in ("input_accel_profile", "input_scroll_method", "touchpad_tap_button_map"):
            path = FIELDS[key]["path"]
            unset = snapshot({path:"[[EMPTY]]"})
            self.assertEqual(unset.values[key], "default")
            self.assertEqual(snapshot({path:""}).values[key], "default")
            self.assertNotIn(key,snapshot({}).values)
            self.assertFalse(valid(key, ""))
            self.assertFalse(valid(key, "[[EMPTY]]"))
            self.assertEqual(unset.config({key:"default"}), "")
            with self.assertRaises(Problem):
                unset.config({key:FIELDS[key]["default"]})
            with self.assertRaises(Problem):
                snapshot().config({key:"default"})

    def test_stock_blurs_and_integer_modes(self):
        expected = {"kawase", "acrylic", "aurora", "drops", "fluid_jar", "frost", "haze",
                    "heat_shimmer", "prism", "ripple", "water"}
        self.assertEqual({v["value"] for v in FIELDS["decoration_blur_variant"]["choices"]}, expected)
        for key in ("touchpad_drag_lock", "touchpad_drag_3fg", "group_drag_into_group"):
            self.assertEqual([v["value"] for v in FIELDS[key]["choices"]], [0, 1, 2])
            self.assertFalse(valid(key, True))
        for key in ("glow_render_power", "shadow_render_power"):
            self.assertTrue(valid(key, 4))
            self.assertFalse(valid(key, 5))
        view = snapshot()
        cmd = view.config({"decoration_blur_variant": "aurora",
                           "decoration_blur_aurora_intensity": 0.41, "touchpad_drag_lock": 2})
        self.assertIn('["decoration.blur.variant"]="aurora"', cmd)
        self.assertIn('["decoration.blur.aurora.intensity"]=0.41', cmd)
        self.assertIn('["input.touchpad.drag_lock"]=2', cmd)
        self.assertNotIn("acrylic", cmd)
        self.assertFalse(valid("decoration_blur_aurora_intensity", 1.01))
        self.assertFalse(valid("decoration_wobble_intensity", 3.1))
        self.assertTrue(valid("decoration_wobble_intensity", .2))

    def test_all_defaults_roundtrip_in_a_full_snapshot(self):
        raw = base_raw()
        view = snapshot(raw)
        for key, field in FIELDS.items():
            if field["kind"] == "key":
                continue
            if "path" in field:
                self.assertIn(key, view.values)
        self.assertEqual(view.values["theme_focused_border_color"], "#012345")
        for key, (_, _, default) in NEW.items():
            with self.subTest(key=key):
                self.assertEqual(view.values[key], default)
                self.assertTrue(valid(key, view.values[key]))

    def test_invalid_or_unrepresented_values_are_hidden_and_never_written(self):
        cases = [
            ("master_new_status", "plugin"), ("master_new_status", 1),
            ("master_new_on_active", "sideways"), ("master_new_on_active", "before "),
            ("dwindle_force_split", 3), ("dwindle_force_split", True),
            ("dwindle_force_split", "0"),
            ("scrolling_direction", "diagonal"), ("scrolling_direction", None),
            ("scrolling_column_width", 1.5), ("scrolling_column_width", 0.50005),
            ("scrolling_column_width", "0.5"),
            ("scrolling_follow_focus", True), ("scrolling_follow_focus", 3),
            ("scrolling_follow_focus", "1"),
            ("scrolling_fullscreen_on_one_column", 1),
            ("general_resize_corner", 5), ("general_resize_corner", "1"),
            ("input_accel_profile", "custom"), ("input_accel_profile", " adaptive"),
            ("input_scroll_method", "3fg"),
            ("input_float_switch_override_focus", 3),
            ("touchpad_tap_button_map", "xyz"), ("touchpad_drag_lock", "yes"),
            ("input_follow_mouse_shrink", -1), ("input_follow_mouse_shrink", 1.5),
            ("gestures_workspace_swipe_cancel_ratio", 1.2),
            ("gestures_workspace_swipe_direction_lock_threshold", -1),
            ("decoration_blur_noise", 1.5), ("decoration_blur_noise", 0.01175),
            ("decoration_blur_contrast", -0.1), ("decoration_blur_brightness", 3),
            ("decoration_blur_vibrancy", 2), ("decoration_blur_vibrancy_darkness", -1),
            ("decoration_wobble_mesh", 1), ("decoration_motion_blur_samples", 0),
            ("shadow_color_inactive", "rgba(112233ff)"),
            ("theme_nogroup_border_color", "not-a-gradient"),
            ("glow_color_inactive", None), ("general_allow_tearing", 1),
            ("decoration_rounding_power", 0.5), ("shadow_scale", 0),
        ]
        for key, bad in cases:
            with self.subTest(key=key, bad=bad):
                raw = base_raw()
                raw[FIELDS[key]["path"]] = bad
                view = snapshot(raw)
                self.assertNotIn(key, view.values)
                with self.assertRaises(Problem):
                    view.config({key: FIELDS[key]["default"]})
                # An unrelated validated edit still works and keeps the hidden raw value.
                self.assertEqual(view.config({"animations_enabled": not view.values["animations_enabled"]}),
                                 'hl.config({["animations.enabled"]='
                                 + str(not view.values["animations_enabled"]).lower() + '})')

    def test_config_uses_native_paths_for_every_new_field(self):
        view = snapshot()
        for key, field in FIELDS.items():
            if key not in NEW:
                continue
            with self.subTest(key=key):
                if field["kind"] == "bool":
                    value = not field["default"]
                elif field["kind"] == "range":
                    value = field["max"] if field["default"] != field["max"] else field["min"]
                elif field["kind"] == "choice":
                    value = field["choices"][-1]["value"]
                else:
                    value = "#123456"
                script = view.config({key: value})
                self.assertTrue(script.startswith("hl.config({") and script.endswith("})"))
                expected = '["' + lua_path(field["path"]) + '"]='
                self.assertEqual(script.count(expected), 1)
                self.assertNotIn(":", script)  # Hyprland option path is Lua dotted
                if field["kind"] == "color":
                    self.assertIn(expected + '"rgba(12345680)"', script)
                else:
                    self.assertIn(expected + json.dumps(value, ensure_ascii=False), script)

    def test_gradient_roundtrip_preserves_hidden_stops_alpha_and_angle(self):
        raw = base_raw()
        raw["general:col.nogroup_border"] = "aa112233 bb445566 cc778899 90deg"
        raw["decoration:shadow:color_inactive"] = "cc0a0b0c"
        raw["decoration:glow:color_inactive"] = "55112233 66223344 45deg"
        view = snapshot(raw)
        self.assertEqual(view.values["theme_nogroup_border_color"], "#112233")
        self.assertEqual(view.values["shadow_color_inactive"], "#0a0b0c")
        self.assertEqual(view.values["glow_color_inactive"], "#112233")
        self.assertEqual(
            view.config({"theme_nogroup_border_color": "#abcdef"}),
            'hl.config({["general.col.nogroup_border"]={colors='
            '{"rgba(abcdefaa)","rgba(445566bb)","rgba(778899cc)"},angle=90}})')
        self.assertEqual(view.config({"shadow_color_inactive": "#112233"}),
                         'hl.config({["decoration.shadow.color_inactive"]="rgba(112233cc)"})')
        self.assertEqual(
            view.config({"glow_color_inactive": "#445566"}),
            'hl.config({["decoration.glow.color_inactive"]={colors='
            '{"rgba(44556655)","rgba(22334466)"},angle=45}})')
        # Calls never mutate the snapshot; malformed gradients stay hidden.
        for path, bad in (("general:col.nogroup_border", "aa112233 xyz 90deg"),
                          ("general:col.nogroup_border", ""),
                          ("general:col.nogroup_border", "aa112233 1 2 3 4 5 6 7 8 9 10 11"),
                          ("decoration:shadow:color_inactive", None)):
            with self.subTest(path=path, bad=bad):
                raw[path] = bad
                view = snapshot(raw)
                key = next(k for k in NEW if FIELDS[k]["path"] == path)
                self.assertNotIn(key, view.values)
                with self.assertRaises(Problem):
                    view.config({key: FIELDS[key]["default"]})

    def test_new_overrides_are_valid_profile_documents(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "hyprland.json"
            good = dict(version=1, overrides={"master_new_status": "inherit",
                                              "scrolling_column_width": 0.625,
                                              "groupbar_stacked": True,
                                              "theme_nogroup_border_color": "#abcdef"},
                        undo=None)
            path.write_text(json.dumps(good))
            self.assertEqual(app.read_file(path), good)
            for bad in ({"master_new_status": "bad"}, {"scrolling_column_width": 2},
                        {"groupbar_enabled": 1}, {"shadow_color_inactive": "#fff"},
                        {"unknown_field": 1}):
                path.write_text(json.dumps(dict(good, overrides=bad)))
                with self.subTest(bad=bad), self.assertRaisesRegex(Problem, "preservado"):
                    app.read_file(path)


class Editor(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "state/ananta/hyprland.json"
        self.initial_raw = base_raw()
        self.initial_raw.update({
            "general:col.nogroup_border": "bf012345 fffedcba 65deg",
            "decoration:blur:variant": "future-blur",   # unknown to this schema
            "plugin:future_option": {"keep": [1, 2]},  # foreign option, untouched
            "mystery:string": "preserve me",
        })
        self.peer = Peer(self.initial_raw)
        self.start = self.call("read")

    def call(self, op, initial=None, edits=None, confirm=None):
        data = {"op": op, "connector": DISPLAY["name"]}
        if initial is not None:
            data["revision"] = initial["revision"]
        if op == "save":
            data["values"] = initial["values"] | edits
        return app.edit(self.peer, self.path, data, confirm)

    def test_device_default_blocks_batch_before_first_write(self):
        key = "input_scroll_method"
        self.peer.raw[FIELDS[key]["path"]] = "[[EMPTY]]"
        initial = self.call("read")
        with self.assertRaises(Problem):
            self.call("save", initial, {"general_layout":"master", key:"edge"})
        self.assertFalse(self.path.exists())
        self.assertEqual(self.peer.scripts, [])

    def test_restore_skips_device_default_but_keeps_its_override(self):
        key = "input_accel_profile"
        self.call("save", self.start, {key:"flat", "input_scroll_method":"edge"})
        self.peer.raw.update({"input:accel_profile":"[[EMPTY]]", "input:scroll_method":"2fg"})
        self.peer.scripts.clear()
        result = self.call("restore")
        self.assertEqual(result["values"][key], "default")
        self.assertEqual(result["values"]["input_scroll_method"], "edge")
        self.assertNotIn("accel_profile", "".join(self.peer.scripts))
        self.assertEqual(app.read_file(self.path)["overrides"][key], "flat")

    def assert_unknown_untouched(self):
        self.assertEqual(self.peer.raw["decoration:blur:variant"], "future-blur")
        self.assertEqual(self.peer.raw["plugin:future_option"], {"keep": [1, 2]})
        self.assertEqual(self.peer.raw["mystery:string"], "preserve me")

    def test_save_undo_and_restore_new_fields_preserve_unknown_options(self):
        edits = {
            "master_new_status": "master",
            "master_new_on_active": "after",
            "scrolling_direction": "up",
            "scrolling_column_width": 0.65,
            "scrolling_follow_focus": 2,
            "input_float_switch_override_focus": 0,
            "touchpad_tap_button_map": "lmr",
            "input_scroll_method": "no_scroll",
            "groupbar_enabled": False,
            "groupbar_scrolling": False,
            "shadow_render_power": 4,
            "decoration_blur_noise": 0.02,
            "decoration_blur_contrast": 1.0,
            "decoration_blur_vibrancy": 0.25,
            "gestures_workspace_swipe_cancel_ratio": 0.25,
            "theme_nogroup_border_color": "#654321",
        }
        saved = self.call("save", self.start, edits)
        self.assertTrue(saved["backup"])
        self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)
        state = json.loads(self.path.read_text())
        self.assertEqual(state["overrides"], edits)
        for key, value in edits.items():
            self.assertEqual(saved["values"][key], value)
        self.assertEqual(self.peer.raw["master:new_status"], "master")
        self.assertEqual(self.peer.raw["scrolling:column_width"], 0.65)
        self.assertEqual(self.peer.raw["group:groupbar:enabled"], False)
        self.assertEqual(self.peer.raw["general:col.nogroup_border"], "bf654321 fffedcba 65deg")
        self.assertNotIn("plugin", self.peer.scripts[-1])
        self.assertNotIn("blur.variant", self.peer.scripts[-1])
        self.assert_unknown_untouched()

        undone = self.call("undo", saved)
        self.assertEqual(undone["values"], self.start["values"])
        self.assertEqual(self.peer.raw, self.initial_raw)
        self.assertEqual(app.read_file(self.path), app.EMPTY)
        self.assertEqual(len(self.peer.scripts), 2)

        # Restore after a config reload reapplies only saved overrides.
        again = self.call("save", self.start, {"groupbar_enabled": False,
                                               "shadow_scale": 1.5})
        self.peer.raw["group:groupbar:enabled"] = True       # reload lost our edit
        self.peer.raw["decoration:shadow:scale"] = 1.0       # reload lost our other edit
        self.peer.raw["decoration:blur:noise"] = 0.5         # external, not ours
        before_restore = len(self.peer.scripts)
        restored = self.call("restore")
        self.assertEqual(len(self.peer.scripts), before_restore + 1)
        script = self.peer.scripts[-1]
        self.assertIn('["group.groupbar.enabled"]=false', script)
        self.assertIn('["decoration.shadow.scale"]=1.5', script)
        self.assertNotIn("blur.noise", script)
        self.assertEqual(restored["values"]["groupbar_enabled"], False)
        self.assertEqual(restored["values"]["shadow_scale"], 1.5)
        self.assertEqual(restored["values"]["decoration_blur_noise"], 0.5)
        self.assert_unknown_untouched()
        self.call("restore")
        self.assertEqual(len(self.peer.scripts), before_restore + 1)

    def test_invalid_or_hidden_edit_never_writes(self):
        # Raw unrepresented values are gated out, so client cannot claim them.
        self.peer.raw["scrolling:follow_focus"] = True
        self.peer.raw["master:new_status"] = "plugin"
        self.start = self.call("read")
        for key in ("scrolling_follow_focus", "master_new_status"):
            self.assertNotIn(key, self.start["values"])
        for edits in ({"scrolling_follow_focus": 1}, {"master_new_status": "master"},
                      {"scrolling_column_width": 0.50005},
                      {"groupbar_enabled": 1}, {"shadow_color_inactive": "#fff"},
                      {"theme_nogroup_border_color": "rgba(112233ff)"},
                      {"future_field": True}, {"master_new_status": "bad"}):
            with self.subTest(edits=edits), self.assertRaises(Problem):
                self.call("save", self.start, edits)
        self.assertFalse(self.path.exists())
        self.assertEqual(self.peer.scripts, [])
        self.assertEqual(self.peer.raw["scrolling:follow_focus"], True)
        self.assertEqual(self.peer.raw["master:new_status"], "plugin")
        # Valid edit still succeeds.
        result = self.call("save", self.start, {"groupbar_enabled": False})
        self.assertEqual(result["values"]["groupbar_enabled"], False)
        self.assertEqual(self.peer.raw["scrolling:follow_focus"], True)
        self.assertEqual(self.peer.raw["master:new_status"], "plugin")

    def test_partial_apply_failure_compensates_and_preserves_file(self):
        class Interrupt(Exception):
            pass

        failed = {"done": False}

        def break_after_first(peer, script):
            if not failed["done"] and script.startswith("hl.config("):
                failed["done"] = True
                raise Problem(app.FAILED)

        self.peer.on_apply = break_after_first
        edits = {"scrolling_column_width": 0.7, "groupbar_text_padding": 5,
                 "theme_nogroup_border_color": "#abcdef"}
        with self.assertRaises(Problem) as exc:
            self.call("save", self.start, edits)
        self.assertEqual(str(exc.exception), app.REVERTED)
        self.assertEqual(self.peer.raw, self.initial_raw)
        self.assertEqual(len(self.peer.scripts), 2)
        self.assertIn('["scrolling.column_width"]=', self.peer.scripts[0])
        self.assertFalse(self.path.exists())
        self.assert_unknown_untouched()

    def test_readback_outage_reports_incomplete_and_rolls_back(self):
        shortened = {"done": False}

        def lose_peer(peer, script):
            if not shortened["done"] and script.startswith("hl.config("):
                shortened["done"] = True
                def disconnected(connector):
                    raise TimeoutError("read unavailable")
                peer.snapshot = disconnected
                raise Problem(app.FAILED)

        self.peer.on_apply = lose_peer
        with self.assertRaises(Problem) as exc:
            self.call("save", self.start, {"master_new_status": "master",
                                           "input_mouse_refocus": False})
        self.assertEqual(str(exc.exception), app.INCOMPLETE)
        self.assertEqual(self.peer.raw, self.initial_raw)
        self.assertFalse(self.path.exists())
        self.assert_unknown_untouched()

    def test_hidden_gradient_angle_damage_triggers_full_restore(self):
        damaged = {"done": False}

        def twist_angle(peer, script):
            if not damaged["done"] and script.startswith("hl.config("):
                damaged["done"] = True
                peer.raw["general:col.nogroup_border"] = "bf654321 fffedcba 30deg"

        self.peer.on_apply = twist_angle
        with self.assertRaises(Problem) as exc:
            self.call("save", self.start, {"theme_nogroup_border_color": "#654321"})
        self.assertEqual(str(exc.exception), app.REVERTED)
        self.assertEqual(self.peer.raw, self.initial_raw)
        self.assertFalse(self.path.exists())

    def test_storage_failure_restores_live_new_fields(self):
        with patch.object(app, "store_file", side_effect=OSError("full disk")), \
                self.assertRaisesRegex(Problem, "salvar o perfil"):
            self.call("save", self.start, {"groupbar_enabled": False,
                                           "decoration_blur_noise": 0.02,
                                           "glow_range": 20})
        self.assertEqual(self.peer.raw, self.initial_raw)
        self.assertFalse(self.path.exists())

    def test_ignored_readback_is_detected_and_compensated(self):
        def ignore_one(peer, script):
            if script.startswith("hl.config(") and peer.raw["scrolling:column_width"] == 0.7:
                peer.raw["scrolling:column_width"] = 0.5
                # The inverse script must later be allowed to change it back.
                peer.on_apply = None

        self.peer.on_apply = ignore_one
        with self.assertRaises(Problem) as exc:
            self.call("save", self.start, {"scrolling_column_width": 0.7,
                                           "groupbar_enabled": False})
        self.assertEqual(str(exc.exception), app.REVERTED)
        self.assertEqual(self.peer.raw, self.initial_raw)
        self.assertFalse(self.path.exists())

    def test_legacy_and_new_overrides_validate_before_any_write(self):
        self.path.parent.mkdir(parents=True)
        bad = '{"version":1,"overrides":{"scrolling_column_width":5},"undo":null}'
        self.path.write_text(bad)
        with self.assertRaisesRegex(Problem, "preservado"):
            self.call("read")
        self.assertEqual(self.path.read_text(), bad)
        self.assertEqual(self.peer.scripts, [])


if __name__ == "__main__":
    unittest.main()
