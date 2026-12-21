"""No live sockets, display or user profile is touched by the contract tests.

The optional compositor check runs only `Hyprland --verify-config`.
"""
import copy
import importlib.util
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

LAB = Path(__file__).resolve().parents[1]
ADAPTER = LAB / "adapters/hyprland"
sys.path[:0] = [str(ADAPTER), str(LAB)]

import hypr_motion  # noqa: E402
import daily_install as deploy  # noqa: E402

spec = importlib.util.spec_from_file_location("native_motion_settings", ADAPTER / "settings.py")
app = importlib.util.module_from_spec(spec)
spec.loader.exec_module(app)
from hypr_bindings import Problem  # noqa: E402
from hypr_values import FIELDS, Snapshot  # noqa: E402

DISPLAY = dict(name="WAYLAND-1", width=1920, height=1080, x=0, y=0,
               scale=1, transform=0, refreshRate=60)
RAW = {"general:border_size": 1, "general:layout": "dwindle",
       "general:gaps_in": "6 6 6 6",
       "general:col.active_border": "bf012345 fffedcba 65deg",
       "animations:enabled": False,
       "input:kb_layout": "us", "input:kb_model": "pc105",
       "input:kb_variant": "[[EMPTY]]"}
ACTIVE = ("ananta", "snappy", "gentle", "reduced")
ANIMATION_RE = re.compile(
    r'hl\.animation\(\{ leaf = "([^"]+)", enabled = (true|false), '
    r'speed = ([0-9.]+), (bezier|spring) = "([^"]+)", style = "([^"]*)" \}\)'
)


def reply_from_preset(preset_id, *, use_spring_field=False):
    entries = []
    for leaf, enabled, speed, kind, curve, style in hypr_motion.PRESETS[preset_id]["leaves"]:
        item = {"name": leaf, "overridden": True, "enabled": enabled,
                "speed": float(speed), "style": style}
        if kind == "spring":
            if use_spring_field:
                item["spring"] = curve
            else:
                # Mirrors Hyprland 0.57's 'spring:<name>' bezier field.
                item["bezier"] = "spring:" + curve
        else:
            item["bezier"] = curve
        entries.append(item)
    entries.append({"name": "__internal_fadeCTM", "overridden": True,
                    "bezier": "linear", "enabled": True, "speed": 5.0, "style": ""})
    return entries


def reply_from_script(script):
    entries = []
    for leaf, enabled, speed, kind, curve, style in ANIMATION_RE.findall(script):
        entries.append({
            "name": leaf,
            "overridden": True,
            "bezier": ("spring:" + curve) if kind == "spring" else curve,
            "enabled": enabled == "true",
            "speed": float(speed),
            "style": style,
        })
    return entries


def custom_reply():
    entries = []
    for index, leaf in enumerate(hypr_motion.MANAGED_LEAVES):
        entries.append({
            "name": leaf,
            "overridden": True,
            "bezier": "linear" if index % 2 else "default",
            "enabled": True,
            "speed": 4.1 + index,
            "style": "fade" if index % 2 else "slide",
        })
    entries.append({"name": "global", "overridden": False, "bezier": "default",
                    "enabled": True, "speed": 10.0, "style": ""})
    return entries


def snapshot(animations=None, raw=None):
    return Snapshot([dict(name=k, current=v) for k, v in (raw or RAW).items()],
                    [dict(DISPLAY)], [], DISPLAY["name"], animations=animations)


def motion_reply(entries):
    return [copy.deepcopy(entries), []]


def parse_motion_js_curves():
    source = (LAB / "Motion.js").read_text(encoding="utf-8")
    block = source.split("var CURVES = {", 1)[1].split("\n}", 1)[0]
    curves = {}
    for line in block.splitlines():
        match = re.match(r"\s*(\w+):\s*\[([^\]]+)\]", line)
        if not match:
            continue
        values = [part.strip() for part in match.group(2).split(",")]
        try:
            curves[match.group(1)] = [float(value) for value in values]
        except ValueError:
            continue
    return curves


class Presets(unittest.TestCase):
    def test_curves_match_motion_js_control_points(self):
        motion = parse_motion_js_curves()
        parity = {
            "anantaSpatial": "expressiveDefaultSpatial",
            "anantaDecel": "emphasizedDecel",
            "anantaAccel": "emphasizedAccel",
            "anantaEffects": "expressiveEffects",
            "anantaSidebar": "smoothSidebar",
        }
        for name, source in parity.items():
            with self.subTest(name=name):
                self.assertEqual(hypr_motion.CURVES[name], tuple(motion[source][:4]))
        self.assertEqual(hypr_motion.CURVES["anantaSpringFallback"],
                         (0.22, 1.00, 0.36, 1.00))
        self.assertEqual(set(hypr_motion.MANAGED_LEAVES), {
            "windowsIn", "windowsOut", "windowsMove", "workspaces",
            "specialWorkspace", "layersIn", "layersOut", "fadeIn", "fadeOut",
        })

    def test_preset_table_is_closed_and_ordered(self):
        self.assertTrue(hypr_motion.valid_preset("custom"))
        for preset in ACTIVE:
            self.assertTrue(hypr_motion.valid_preset(preset))
            leaves = hypr_motion.PRESETS[preset]["leaves"]
            self.assertEqual(tuple(item[0] for item in leaves), hypr_motion.MANAGED_LEAVES)
            for leaf, enabled, speed, kind, curve, style in leaves:
                self.assertIsInstance(enabled, bool)
                self.assertGreater(speed, 0)
                self.assertIn(kind, ("spring", "bezier"))
                if kind == "spring":
                    self.assertIn(curve, hypr_motion.PRESETS[preset]["springs"])
                else:
                    self.assertIn(curve, hypr_motion.CURVES)
        for bad in ("", "unknown", None, 1, True, "ANANTA"):
            with self.subTest(bad=bad):
                self.assertFalse(hypr_motion.valid_preset(bad))
        self.assertEqual(hypr_motion.PRESETS["custom"], {"springs": {}, "leaves": ()})
        with self.assertRaises(ValueError):
            hypr_motion.render_lua_lines("unknown")
        with self.assertRaises(ValueError):
            hypr_motion.render_conf_lines("unknown")

    def test_lua_rendering_defines_curves_before_animations(self):
        self.assertEqual(hypr_motion.render_lua_lines("custom"), [])
        self.assertEqual(hypr_motion.render_lua_script("custom"), "")
        for preset in ACTIVE:
            with self.subTest(preset=preset):
                lines = hypr_motion.render_lua_lines(preset)
                curves = [i for i, line in enumerate(lines) if line.startswith("hl.curve(")]
                animations = [i for i, line in enumerate(lines) if line.startswith("hl.animation(")]
                self.assertEqual(lines[0], "hl.config({ animations = { enabled = true } })")
                self.assertEqual(len(curves), len(hypr_motion.CURVES) +
                                 len(hypr_motion.PRESETS[preset]["springs"]))
                self.assertEqual(len(animations), len(hypr_motion.MANAGED_LEAVES))
                self.assertLess(max(curves), min(animations))
                for name, points in hypr_motion.CURVES.items():
                    self.assertTrue(any(
                        line.startswith(f'hl.curve("{name}", {{ type = "bezier", points = {{ '
                                        f'{{{points[0]:.2f}, {points[1]:.2f}}}, '
                                        f'{{{points[2]:.2f}, {points[3]:.2f}}}')
                        for line in lines), name)
                no_enable = hypr_motion.render_lua_lines(preset, include_enable=False)
                self.assertFalse(any("animations = { enabled = true }" in line for line in no_enable))
                self.assertEqual(len(no_enable), len(lines) - 1)

    def test_single_line_eval_script_is_safe_and_ordered(self):
        for preset in ACTIVE:
            with self.subTest(preset=preset):
                script = hypr_motion.render_lua_script(
                    preset, include_enable=False, single_line=True)
                self.assertTrue(script)
                for forbidden in ("\0", "\r", "\n"):
                    self.assertNotIn(forbidden, script)
                self.assertLess(script.index("hl.curve("), script.index("hl.animation("))
                self.assertEqual(script.count("hl.animation("), len(hypr_motion.MANAGED_LEAVES))
                self.assertFalse(script.endswith("; "))
                multiline = hypr_motion.render_lua_script(
                    preset, include_enable=False, single_line=False)
                self.assertNotIn("; ", multiline)
                self.assertEqual(len(multiline.splitlines()), script.count("; ") + 1)
        enabled = hypr_motion.render_lua_script(
            "ananta", include_enable=True, single_line=True)
        self.assertTrue(enabled.startswith("hl.config({ animations = { enabled = true } }); "))

    def test_conf_lines_cover_curves_animations_and_spring_fallback(self):
        self.assertEqual(hypr_motion.render_conf_lines("custom"), [])
        for preset in ACTIVE:
            with self.subTest(preset=preset):
                lines = hypr_motion.render_conf_lines(preset)
                for line in lines:
                    self.assertNotIn("\n", line)
                    self.assertNotIn("\r", line)
                bezier = [i for i, line in enumerate(lines) if line.startswith("bezier = ")]
                animation = [i for i, line in enumerate(lines) if line.startswith("animation = ")]
                self.assertEqual(len(bezier), len(hypr_motion.CURVES))
                self.assertEqual(len(animation), len(hypr_motion.MANAGED_LEAVES))
                self.assertLess(max(bezier), min(animation))
                for name in hypr_motion.CURVES:
                    self.assertTrue(any(line.startswith(f"bezier = {name}, ") for line in lines))
                references = [line.split(", ")[3] for line in (lines[i] for i in animation)]
                if preset == "reduced":
                    self.assertNotIn("anantaSpring", " ".join(references))
                else:
                    self.assertIn("anantaSpringFallback", references)
                    self.assertTrue(all(ref.startswith("ananta") for ref in references))
        ananta = hypr_motion.render_conf_lines("ananta")
        self.assertIn("animation = windowsIn, 1, 3.2, anantaSpringFallback, popin 88%", ananta)
        self.assertIn("animation = windowsOut, 1, 2.0, anantaAccel, popin 92%", ananta)
        reduced = hypr_motion.render_conf_lines("reduced")
        self.assertIn("animation = windowsMove, 0, 1.0, anantaEffects", reduced)
        self.assertIn("animation = windowsIn, 1, 1.4, anantaEffects, popin 100%", reduced)

    def test_animation_leaf_defaults_are_validated_for_springs(self):
        self.assertGreaterEqual(hypr_motion.PRESETS["ananta"]["springs"]["anantaSpring"]["stiffness"], 0.5)
        self.assertEqual(hypr_motion.PRESETS["ananta"]["springs"]["anantaSpring"],
                         {"stiffness": 340, "damping": 32, "mass": 1.0})
        self.assertEqual(hypr_motion.PRESETS["snappy"]["springs"]["anantaSpringSnappy"],
                         {"stiffness": 440, "damping": 38, "mass": 1.0})
        self.assertEqual(hypr_motion.PRESETS["gentle"]["springs"]["anantaSpringGentle"],
                         {"stiffness": 260, "damping": 28, "mass": 1.0})
        self.assertEqual(hypr_motion.PRESETS["reduced"]["springs"], {})


class CaptureRestore(unittest.TestCase):
    def test_detect_preset_accepts_real_nested_and_flat_replies(self):
        self.assertEqual(hypr_motion.detect_preset(custom_reply()), "custom")
        for preset in ACTIVE:
            with self.subTest(preset=preset):
                self.assertEqual(hypr_motion.detect_preset(reply_from_preset(preset)), preset)
                self.assertEqual(hypr_motion.detect_preset(motion_reply(reply_from_preset(preset))), preset)
                self.assertEqual(
                    hypr_motion.detect_preset(reply_from_preset(preset, use_spring_field=True)),
                    preset)
                rendered = hypr_motion.render_lua_script(
                    preset, include_enable=False, single_line=True)
                self.assertEqual(
                    hypr_motion.detect_preset(reply_from_script(rendered)), preset)
                if preset == "reduced":
                    normalized = reply_from_script(rendered)
                    for item in normalized:
                        if item["name"] == "windowsMove":
                            item["bezier"] = "default"
                            item["style"] = ""
                    self.assertEqual(hypr_motion.detect_preset(normalized), "reduced")
        self.assertEqual(hypr_motion.detect_preset(None), "custom")
        self.assertEqual(hypr_motion.detect_preset([]), "custom")
        self.assertEqual(hypr_motion.detect_preset([{"name": "windowsIn"}]), "custom")
        partial = [item for item in reply_from_preset("ananta") if item["name"] != "windowsIn"]
        self.assertEqual(hypr_motion.detect_preset(partial), "custom")
        duplicate = reply_from_preset("ananta") + [dict(reply_from_preset("ananta")[0])]
        self.assertEqual(hypr_motion.detect_preset(duplicate), "custom")
        altered = reply_from_preset("ananta")
        altered[0]["speed"] = 9.9
        self.assertEqual(hypr_motion.detect_preset(altered), "custom")

    def test_capture_leaves_filters_and_normalizes_springs(self):
        reply = reply_from_preset("ananta")
        captured = hypr_motion.capture_leaves(motion_reply(reply))
        self.assertEqual(set(captured), set(hypr_motion.MANAGED_LEAVES))
        self.assertEqual(captured["windowsIn"]["spring"], "anantaSpring")
        self.assertNotIn("bezier", captured["windowsIn"])
        self.assertEqual(captured["windowsOut"]["bezier"], "anantaAccel")
        self.assertEqual(captured["windowsIn"]["speed"], 3.2)
        self.assertEqual(captured["windowsIn"]["style"], "popin 88%")
        self.assertEqual(hypr_motion.capture_leaves(None), {})
        self.assertEqual(hypr_motion.capture_leaves([{"name": "global"}]), {})
        explicit = reply_from_preset("ananta", use_spring_field=True)
        captured_spring = hypr_motion.capture_leaves(explicit)
        self.assertEqual(captured_spring["windowsMove"]["spring"], "anantaSpring")

    def test_capture_and_restore_roundtrip(self):
        for preset in ACTIVE:
            with self.subTest(preset=preset):
                captured = hypr_motion.capture_leaves(reply_from_preset(preset))
                script = hypr_motion.render_restore_lua(captured, single_line=True)
                self.assertNotIn("\n", script)
                self.assertEqual(script.count("hl.animation("), len(hypr_motion.MANAGED_LEAVES))
                restored = hypr_motion.capture_leaves(reply_from_script(script))
                self.assertEqual(restored, captured)
                multiline = hypr_motion.render_restore_lua(captured, single_line=False)
                self.assertEqual(len(multiline.splitlines()), len(hypr_motion.MANAGED_LEAVES))
        custom = hypr_motion.capture_leaves(custom_reply())
        self.assertEqual(hypr_motion.detect_preset(reply_from_script(
            hypr_motion.render_restore_lua(custom))), "custom")
        self.assertEqual(hypr_motion.render_restore_lua({}), "")

    def test_restore_rejects_injection_and_invalid_fields(self):
        valid = {"enabled": True, "speed": 3.2, "bezier": "anantaAccel", "style": "fade"}
        base = {"windowsIn": dict(valid)}
        self.assertIn('bezier = "anantaAccel"',
                      hypr_motion.render_restore_lua(base))
        cases = [
            ([],),
            (None,),
            ({"not_a_leaf": dict(valid)},),
            ({"windowsIn": "bad"},),
            ({"windowsIn": dict(valid, enabled=1)},),
            ({"windowsIn": dict(valid, enabled="true")},),
            ({"windowsIn": dict(valid, speed=0)},),
            ({"windowsIn": dict(valid, speed=-1)},),
            ({"windowsIn": dict(valid, speed=math.nan)},),
            ({"windowsIn": dict(valid, speed=math.inf)},),
            ({"windowsIn": dict(valid, speed=True)},),
            ({"windowsIn": dict(valid, speed="3.2")},),
            ({"windowsIn": dict(valid, bezier="bad\"name")},),
            ({"windowsIn": dict(valid, bezier="bad;name")},),
            ({"windowsIn": dict(valid, bezier="")},),
            ({"windowsIn": dict(valid, bezier="x" * 65)},),
            ({"windowsIn": dict(valid, bezier=None)},),
            ({"windowsIn": dict(valid, bezier="a\nb")},),
            ({"windowsIn": dict(valid, spring="bad name")},),
            ({"windowsIn": {"enabled": True, "speed": 1, "style": ""}},),
            ({"windowsIn": dict(valid, style='bad"style')},),
            ({"windowsIn": dict(valid, style="fade; hl.exec_cmd('x')")},),
            ({"windowsIn": dict(valid, style="x" * 49)},),
            ({"windowsIn": dict(valid, style="fade\nx")},),
            ({"windowsIn": dict(valid, style=None)},),
        ]
        for (bad,) in cases:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                hypr_motion.render_restore_lua(bad)


class FakeMotionPeer:
    session = [44, 65, 7, 8]

    def __init__(self, reply):
        self.reply = copy.deepcopy(reply)
        self.raw = dict(RAW)
        self.output = dict(DISPLAY)
        self.scripts = []
        self.on_apply = None

    def query(self, name):
        if name == "monitors":
            return [dict(self.output)]
        if name == "status":
            return {"configProvider": "lua"}
        if name == "animations":
            return copy.deepcopy(self.reply)
        raise AssertionError(name)

    def snapshot(self, connector):
        assert connector == DISPLAY["name"]
        return Snapshot([dict(name=k, current=v) for k, v in self.raw.items()],
                        [dict(self.output)], [], connector,
                        animations=copy.deepcopy(self.reply))

    def apply(self, script):
        self.scripts.append(script)
        if "hl.animation(" in script:
            self.reply = reply_from_script(script)
        if self.on_apply:
            self.on_apply(self, script)


class SettingsIntegration(unittest.TestCase):
    def test_incomplete_motion_backup_is_rejected_before_writing(self):
        with tempfile.TemporaryDirectory() as tmp:
            peer = FakeMotionPeer(custom_reply())
            path = Path(tmp) / 'settings.json'
            journal = Path(tmp) / 'trial.json'
            connector = DISPLAY['name']
            state = app.edit(peer, path, dict(op='read', connector=connector))
            state = app.edit(peer, path, dict(op='save', connector=connector,
                revision=state['revision'], values=dict(state['values'], ananta_motion_preset='ananta')), journal=journal)
            doc = app.read_file(path)
            del doc['undo']['animations']['windowsIn']
            app.store_file(path, doc)
            with self.assertRaises(Problem):
                app.read_file(path)
            rows = app.read_trial(journal)
            rows['ananta_motion_preset']['animations']['windowsIn']['style'] = '"; invalid()'
            app.store_file(journal, rows)
            with self.assertRaises(Problem):
                app.restore_trial(peer, journal)
            self.assertEqual(len(peer.scripts), 1)

    def test_custom_motion_survives_undo_and_trial_restore(self):
        for trial in (False, True):
            with self.subTest(trial=trial), tempfile.TemporaryDirectory() as tmp:
                peer = FakeMotionPeer(custom_reply())
                connector = DISPLAY['name']
                original = peer.snapshot(connector).animations
                path = Path(tmp) / 'settings.json'
                journal = Path(tmp) / 'trial.json' if trial else None
                state = app.edit(peer, path, dict(op='read', connector=connector))
                state = app.edit(peer, path, dict(op='save', connector=connector,
                    revision=state['revision'], values=dict(state['values'], ananta_motion_preset='snappy')), journal=journal)
                if trial:
                    self.assertEqual(app.restore_trial(peer, journal), {'ananta_motion_preset'})
                else:
                    app.edit(peer, path, dict(op='undo', connector=connector, revision=state['revision']))
                self.assertEqual(peer.snapshot(connector).animations, original)

    def test_snapshot_without_animations_stays_unchanged(self):
        view = snapshot(None)
        self.assertNotIn("ananta_motion_preset", view.values)
        self.assertIsNone(view.animations)
        with self.assertRaises(Problem):
            view.config({"ananta_motion_preset": "ananta"})

    def test_snapshot_detects_and_config_joins_single_line(self):
        original = custom_reply()
        start = snapshot(motion_reply(original))
        self.assertEqual(start.values["ananta_motion_preset"], "custom")
        self.assertEqual(set(start.animations), set(hypr_motion.MANAGED_LEAVES))
        script = start.config({"ananta_motion_preset": "ananta"})
        self.assertEqual(script, hypr_motion.render_lua_script(
            "ananta", include_enable=False, single_line=True))
        self.assertNotIn("\n", script)
        joined = start.config({"ananta_motion_preset": "ananta", "theme_border_width": 6})
        self.assertTrue(joined.startswith('hl.config({["general.border_size"]=6}); '))
        self.assertIn('hl.curve("anantaSpatial"', joined)
        self.assertNotIn("\n", joined)
        after = snapshot(reply_from_preset("ananta"))
        self.assertEqual(after.values["ananta_motion_preset"], "ananta")
        restore = after.config({"ananta_motion_preset": "custom"},
                               original_animations=start.animations)
        self.assertEqual(restore, hypr_motion.render_restore_lua(start.animations))
        self.assertNotIn("\n", restore)

    def test_transaction_applies_preset_persists_and_matches(self):
        peer = FakeMotionPeer(custom_reply())
        start = peer.snapshot(DISPLAY["name"])
        committed = []
        result = app.transaction(peer, start, {"ananta_motion_preset": "ananta"},
                                 lambda: committed.append(True))
        preset_script = hypr_motion.render_lua_script(
            "ananta", include_enable=False, single_line=True)
        self.assertEqual(peer.scripts, [preset_script])
        self.assertEqual(committed, [True])
        self.assertEqual(result.values["ananta_motion_preset"], "ananta")
        self.assertEqual(result.animations["windowsIn"]["spring"], "anantaSpring")

    def test_transaction_rolls_back_to_custom_and_matches_inverse(self):
        peer = FakeMotionPeer(custom_reply())
        start = peer.snapshot(DISPLAY["name"])
        preset_script = hypr_motion.render_lua_script(
            "ananta", include_enable=False, single_line=True)

        def partial(active, script):
            if script == preset_script and len(active.scripts) == 1:
                raise Problem(app.FAILED)

        peer.on_apply = partial
        committed = []
        with self.assertRaises(Problem) as caught:
            app.transaction(peer, start, {"ananta_motion_preset": "ananta"},
                            lambda: committed.append(True))
        self.assertEqual(str(caught.exception), app.REVERTED)
        self.assertEqual(committed, [])
        self.assertEqual(len(peer.scripts), 2)
        self.assertEqual(peer.scripts[1], hypr_motion.render_restore_lua(
            hypr_motion.capture_leaves(custom_reply())))
        restored = peer.snapshot(DISPLAY["name"])
        self.assertEqual(restored.values["ananta_motion_preset"], "custom")
        self.assertEqual(restored.animations,
                         hypr_motion.capture_leaves(custom_reply()))

    def test_connection_snapshot_queries_animations(self):
        class Peer(app.Connection):
            def __init__(self, reply):
                self.reply = reply
                self.asked = []

            def query(self, name):
                self.asked.append(name)
                if name == "descriptions":
                    return [dict(name=k, current=v) for k, v in RAW.items()]
                if name == "monitors":
                    return [dict(DISPLAY)]
                if name == "binds":
                    return []
                if name == "animations":
                    return self.reply
                raise AssertionError(name)

        peer = Peer(motion_reply(reply_from_preset("snappy")))
        view = app.Connection.snapshot(peer, DISPLAY["name"])
        self.assertIn("animations", peer.asked)
        self.assertEqual(view.values["ananta_motion_preset"], "snappy")


class DailyInstallIntegration(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "home com espaço"
        self.root.mkdir()
        self.env = {"HOME": str(self.root)}

    def test_conf_and_lua_blocks_include_motion_and_preserve_regression_defaults(self):
        conf = deploy.hyprland_conf_target(self.env)
        lua = deploy.hyprland_lua_target(self.env)
        self.assertEqual(conf.render_block(motion_preset=None),
                         conf.render_block(motion_preset="custom"))
        self.assertEqual(lua.render_block(motion_preset=None),
                         lua.render_block(motion_preset="custom"))
        conf_text = conf.render_block(motion_preset="ananta").decode("utf-8")
        self.assertIn("bezier = anantaSpatial, 0.38, 1.21, 0.22, 1.00", conf_text)
        self.assertIn("animation = windowsIn, 1, 3.2, anantaSpringFallback, popin 88%", conf_text)
        lua_text = lua.render_block(motion_preset="ananta").decode("utf-8")
        self.assertIn("hl.config({ animations = { enabled = true } })", lua_text)
        self.assertIn('hl.curve("anantaSpring", { type = "spring", stiffness = 340, '
                      'damping = 32, mass = 1.0 })', lua_text)
        self.assertIn('hl.animation({ leaf = "windowsIn", enabled = true, speed = 3.2, '
                      'spring = "anantaSpring", style = "popin 88%" })', lua_text)
        self.assertLess(lua_text.index("hl.curve("), lua_text.index("hl.animation("))
        for target in (conf, lua):
            with self.subTest(target=type(target).__name__), self.assertRaises(deploy.Conflict):
                target.render_block(motion_preset="not-a-preset")
            with self.assertRaises(deploy.Conflict):
                target.render_block(motion_preset=123)

    def test_conf_roundtrip_preserves_bytes_with_motion(self):
        path = self.root / ".config/hypr/hyprland.conf"
        path.parent.mkdir(parents=True)
        original = b"# user\n"
        path.write_bytes(original)
        target = deploy.hyprland_conf_target(self.env)
        target.enable(motion_preset="reduced", keybinds=False, use_systemd=True)
        data = path.read_bytes()
        self.assertIn(b"animation = windowsMove, 0, 1.0, anantaEffects", data)
        self.assertTrue(target.disable())
        self.assertEqual(path.read_bytes(), original)

    def test_lua_enable_with_invalid_motion_does_not_write(self):
        path = self.root / ".config/hypr/hyprland.lua"
        path.parent.mkdir(parents=True)
        original = b"-- personal\n"
        path.write_bytes(original)
        target = deploy.hyprland_lua_target(self.env)
        with self.assertRaises(deploy.Conflict):
            target.enable(motion_preset="bad", keybinds=False)
        self.assertEqual(path.read_bytes(), original)


class CompositorVerification(unittest.TestCase):
    @unittest.skipUnless(shutil.which("Hyprland"), "Hyprland unavailable")
    def test_active_presets_and_lua_block_pass_real_config_verification(self):
        hyprland = shutil.which("Hyprland")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            runtime = root / "runtime"
            runtime.mkdir(mode=0o700)
            env = {"HOME": str(root), "XDG_RUNTIME_DIR": str(runtime),
                   "PATH": os.environ.get("PATH", "/usr/bin:/bin")}

            def verify(config_path):
                result = subprocess.run(
                    [hyprland, "--verify-config", "--config", str(config_path)],
                    capture_output=True, text=True, timeout=30, env=env)
                combined = result.stdout + result.stderr
                self.assertEqual(result.returncode, 0, combined)
                self.assertIn("config ok", combined)

            for preset in ACTIVE:
                with self.subTest(preset=preset):
                    config = root / f"{preset}.lua"
                    config.write_text(
                        "\n".join(hypr_motion.render_lua_lines(preset)) + "\n",
                        encoding="utf-8")
                    verify(config)
                    single = root / f"{preset}-single.lua"
                    single.write_text(
                        hypr_motion.render_lua_script(
                            preset, include_enable=False, single_line=True) + "\n",
                        encoding="utf-8")
                    verify(single)

            sealed = root / "sealed"
            sealed.mkdir()
            target = deploy.hyprland_lua_target({"HOME": str(sealed)})
            block = target.render_block(motion_preset="ananta")
            lua_file = root / "hyprland.lua"
            lua_file.write_bytes(b"-- minimal\n" + block)
            verify(lua_file)


if __name__ == "__main__":
    unittest.main()
