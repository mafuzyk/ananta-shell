"""Pure contract and native-syntax tests for the Niri settings editor."""
from __future__ import annotations

import builtins
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

LAB = Path(__file__).resolve().parents[1]
if str(LAB) not in sys.path:
    sys.path.insert(0, str(LAB))

import portable_config as pc
from adapters.wayland import niri_settings as editor

PREFIX = Path(os.environ.get('ANANTA_TEST_PREFIX', '/usr'))
NIRI = PREFIX / 'bin/niri'
NIRI_LIB = str(PREFIX / 'lib')


def _by_key(fields):
    return {field["key"]: field for field in fields}


class NiriSettingsTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.tmp = Path(folder.name)
        self.home = self.tmp / "home"
        self.home.mkdir(mode=0o700)

    def fields(self, text, outputs=("DP-1",)):
        return editor.fields(text, filename="config.kdl", outputs=list(outputs))

    def render(self, text, changes, outputs=("DP-1",)):
        return editor.render(text, changes, filename="config.kdl", outputs=list(outputs))

    def values(self, text, outputs=("DP-1",)):
        return {key: field["value"] for key, field in _by_key(self.fields(text, outputs)).items()}

    def portable(self, keyboard="br-abnt2"):
        env = {"HOME": str(self.home)}
        pc.configure(env, "niri", keyboard=keyboard)
        return (self.home / ".config/niri/config.kdl").read_text()

    def assert_niri_valid(self, text):
        if not os.environ.get('ANANTA_TEST_PREFIX') or not NIRI.is_file():
            return
        folder = tempfile.TemporaryDirectory(dir=self.tmp)
        self.addCleanup(folder.cleanup)
        path = Path(folder.name) / "config.kdl"
        path.write_text(text)
        env = dict(os.environ, LD_LIBRARY_PATH=NIRI_LIB)
        result = subprocess.run([str(NIRI), "validate", "-c", str(path)], env=env,
                                capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_contract_schema_and_pure_module(self):
        text = ""
        with patch.object(builtins, "open", side_effect=AssertionError("I/O proibido")):
            fields = editor.fields(text, filename="config.kdl",
                                   outputs=["DP-1", "HDMI-A-1"])
            rendered = editor.render(text, {"layout_gaps": 24}, filename="config.kdl",
                                     outputs=["DP-1", "HDMI-A-1"])
        self.assertTrue(fields)
        self.assertIn("gaps 24", rendered)
        self.assertEqual({f["group"] for f in fields},
                         {"Colunas", "Layout", "Animações", "Monitores", "Atalhos"})
        keys = [f["key"] for f in fields]
        self.assertEqual(len(keys), len(set(keys)))
        for field in fields:
            with self.subTest(key=field.get("key")):
                self.assertTrue(set(("key", "group", "label", "type", "value")) <= set(field))
                for name in ("key", "group", "label"):
                    self.assertIsInstance(field[name], str)
                    self.assertTrue(field[name].strip())
                self.assertIn(field["type"], ("bool", "int", "float", "choice", "text"))
                if "hint" in field:
                    self.assertIsInstance(field["hint"], str)
                    self.assertTrue(field["hint"].strip())
                kind, value = field["type"], field["value"]
                if kind == "bool":
                    self.assertIs(type(value), bool)
                elif kind == "int":
                    self.assertIs(type(value), int)
                    self.assertIs(type(field["min"]), int)
                    self.assertIs(type(field["max"]), int)
                    self.assertLessEqual(field["min"], value)
                    self.assertLessEqual(value, field["max"])
                elif kind == "float":
                    self.assertIn(type(value), (int, float))
                    self.assertNotIsInstance(value, bool)
                    self.assertLessEqual(field["min"], value)
                    self.assertLessEqual(value, field["max"])
                elif kind == "choice":
                    self.assertIsInstance(field["options"], list)
                    self.assertTrue(field["options"])
                    self.assertIn(value, field["options"])
                else:
                    self.assertIsInstance(value, str)
        monitor_fields = [f for f in fields if f["group"] == "Monitores"]
        for output in ("DP-1", "HDMI-A-1"):
            self.assertTrue(any(output in f["key"] and output in f["label"]
                                for f in monitor_fields))
        self.assertFalse(any("desativar" in (f["label"] + f.get("hint", "")).lower()
                             or f["key"].endswith("_off") for f in fields))

    def test_extracts_native_values_without_disabling_outputs(self):
        defaults = self.values("")
        self.assertEqual(defaults["layout_gaps"], 16)
        self.assertEqual(defaults["column_default_width_mode"], "Proporção")
        for source in ('', 'layout { gaps 10; }\n'):
            auto = self.render(source, {'column_default_width_mode':'Automático'})
            self.assertIn('default-column-width {}', auto)
            self.assertEqual(self.values(auto)['column_default_width_mode'], 'Automático')
            self.assert_niri_valid(auto)
        self.assertEqual(defaults["animations_enabled"], True)
        self.assertEqual(defaults["animations_slowdown"], 1.0)
        self.assertEqual(defaults["monitor_DP-1_scale"], 1.0)
        self.assertEqual(defaults["monitor_DP-1_transform"], "Normal")

        text = (
            "layout {\n"
            "    gaps 30\n"
            "    center-focused-column \"always\"\n"
            "    default-column-width { fixed 960; }\n"
            "    preset-column-widths {\n"
            "        proportion 0.25\n"
            "        fixed 1200\n"
            "    }\n"
            "    focus-ring {\n"
            "        off\n"
            "        width 2\n"
            "    }\n"
            "    border {\n"
            "        width 6\n"
            "    }\n"
            "}\n"
            "animations {\n"
            "    off\n"
            "    slowdown 2.5\n"
            "    window-open {\n"
            "        duration-ms 420\n"
            "        curve \"cubic-bezier\" 0.38 1.21 0.22 1\n"
            "    }\n"
            "}\n"
            "output \"DP-1\" {\n"
            "    scale 1.5\n"
            "    transform \"90\"\n"
            "}\n"
            "output \"eDP-1\" {\n"
            "    off\n"
            "    scale 2\n"
            "}\n"
        )
        fields = _by_key(self.fields(text, outputs=("DP-1", "eDP-1")))
        self.assertEqual(fields["layout_gaps"]["value"], 30)
        self.assertEqual(fields["layout_center_focused"]["value"], "Sempre")
        self.assertEqual(fields["column_default_width_mode"]["value"], "Fixo")
        self.assertEqual(fields["column_default_fixed"]["value"], 960)
        self.assertEqual(fields["column_preset_widths"]["value"], "0.25, fixed:1200")
        self.assertEqual(fields["layout_focus_ring"]["value"], False)
        self.assertEqual(fields["layout_focus_ring_width"]["value"], 2)
        self.assertEqual(fields["layout_border"]["value"], True)
        self.assertEqual(fields["layout_border_width"]["value"], 6)
        self.assertEqual(fields["animations_enabled"]["value"], False)
        self.assertEqual(fields["animations_slowdown"]["value"], 2.5)
        self.assertEqual(fields["animations_window_open_ms"]["value"], 420)
        self.assertEqual(fields["monitor_DP-1_scale"]["value"], 1.5)
        self.assertEqual(fields["monitor_DP-1_transform"]["value"], "90°")
        self.assertEqual(fields["monitor_eDP-1_scale"]["value"], 2.0)
        self.assertNotIn("monitor_DP-1_off", fields)
        self.assertNotIn("monitor_eDP-1_off", fields)

    def test_motion_presets_detect_generated_profiles_and_custom_state(self):
        labels = {
            "ananta": "Ananta (equilibrado)",
            "snappy": "Ágil",
            "gentle": "Suave",
            "reduced": "Movimento reduzido",
        }
        options = list(labels.values())
        for preset, label in labels.items():
            with self.subTest(preset=preset):
                home = self.tmp / preset
                home.mkdir()
                path = Path(pc.configure({"HOME": str(home)}, "niri",
                                         motion_preset=preset)[0])
                field = _by_key(self.fields(path.read_text()))["ananta_motion_preset"]
                self.assertEqual(field["value"], label)
                self.assertEqual(field["options"], options)
                self.assertEqual(field["group"], "Animações")

        missing = _by_key(self.fields(""))["ananta_motion_preset"]
        self.assertEqual(missing["value"], "Personalizado")
        self.assertEqual(missing["options"], ["Personalizado", *options])
        generated = self.portable()
        changed = self.render(generated, {"animations_window_open_ms": 333})
        changed_field = _by_key(self.fields(changed))["ananta_motion_preset"]
        self.assertEqual(changed_field["value"], "Personalizado")
        self.assertEqual(changed_field["options"], ["Personalizado", *options])
        disabled = self.render(generated, {"animations_enabled": False})
        self.assertEqual(self.values(disabled)["ananta_motion_preset"], "Personalizado")

    def test_invalid_motion_preset_is_rejected(self):
        with self.assertRaises(ValueError):
            self.render("", {"ananta_motion_preset": "invalido"})

    def test_motion_presets_rewrite_all_nodes_and_keep_unrelated_values(self):
        nested = self.render("", {"ananta_motion_preset": "Ágil"})
        self.assertIn(
            '    window-open {\n        duration-ms 170\n'
            '        curve "cubic-bezier" 0.38 1.21 0.22 1\n    }',
            nested)
        labels = {
            "ananta": "Ananta (equilibrado)",
            "snappy": "Ágil",
            "gentle": "Suave",
            "reduced": "Movimento reduzido",
        }
        source = self.render("// comentário fora do perfil\n" + self.portable(),
                             {"animations_window_open_ms": 333})
        source = source.replace("    window-open {\n",
                                "    window-open {\n        // comentário do nó\n", 1)
        for preset, label in labels.items():
            with self.subTest(preset=preset):
                rendered = self.render(source, {"ananta_motion_preset": label})
                self.assertEqual(self.values(rendered)["ananta_motion_preset"], label)
                self.assertIn("// comentário fora do perfil", rendered)
                self.assertIn("// comentário do nó", rendered)
                self.assertIn("// >>> ananta-niri:keys >>>", rendered)
                self.assertEqual(rendered.count("animations {"), 1)
                self.assertEqual(self.render(rendered, {"ananta_motion_preset": label}),
                                 rendered)

        disabled = self.render(source, {
            "animations_enabled": False,
            "animations_slowdown": 2.25,
        })
        reduced = self.render(disabled, {"ananta_motion_preset": "Suave"})
        values = self.values(reduced)
        self.assertFalse(values["animations_enabled"])
        self.assertEqual(values["animations_slowdown"], 2.25)
        self.assertEqual(values["ananta_motion_preset"], "Personalizado")
        self.assertIn("    off", reduced)
        self.assertEqual(self.render(reduced, {"ananta_motion_preset": "Personalizado"}),
                         reduced)

        overridden = self.render(source, {
            "ananta_motion_preset": "Ágil",
            "animations_window_open_ms": 345,
        })
        self.assertEqual(self.values(overridden)["animations_window_open_ms"], 345)
        self.assertEqual(self.values(overridden)["ananta_motion_preset"], "Personalizado")
        unchanged_duration = self.render(source, {
            "ananta_motion_preset": "Ágil",
            "animations_window_open_ms": 333,
        })
        self.assertEqual(self.values(unchanged_duration)["animations_window_open_ms"], 333)

    def test_render_columns_and_layout_surges_preserving_user_text(self):
        original = (
            "// comentário do usuário\n"
            "layout {\n"
            "    gaps 10\n"
            "}\n"
            "binds {\n"
            "    Mod+Space { spawn \"my-launcher\"; }\n"
            "}\n"
        )
        out = self.render(original, {
            "layout_gaps": 28,
            "layout_center_focused": "Sempre",
            "column_default_width_mode": "Proporção",
            "column_default_proportion": 0.75,
            "column_preset_widths": "0.25, 0.5, fixed:1100",
            "layout_focus_ring": False,
            "layout_focus_ring_width": 7,
            "layout_border": True,
            "layout_border_width": 3,
        })
        self.assertIn("// comentário do usuário", out)
        self.assertIn('Mod+Space { spawn "my-launcher"; }', out)
        self.assertEqual(out.count("layout {"), 1)
        self.assertEqual(out.count("gaps "), 1)
        self.assertEqual(out.count("default-column-width"), 1)
        self.assertEqual(out.count("preset-column-widths"), 1)
        self.assertEqual(out.count("focus-ring {"), 1)
        self.assertEqual(out.count("border {"), 1)
        values = self.values(out)
        self.assertEqual(values["layout_gaps"], 28)
        self.assertEqual(values["layout_center_focused"], "Sempre")
        self.assertEqual(values["column_default_width_mode"], "Proporção")
        self.assertEqual(values["column_default_proportion"], 0.75)
        self.assertEqual(values["column_preset_widths"], "0.25, 0.5, fixed:1100")
        self.assertEqual(values["layout_focus_ring"], False)
        self.assertEqual(values["layout_focus_ring_width"], 7)
        self.assertEqual(values["layout_border"], True)
        self.assertEqual(values["layout_border_width"], 3)
        self.assertEqual(self.render(original, {"layout_gaps": 10}), original)
        # Idempotent when the same values are sent again.
        same = {f["key"]: f["value"] for f in self.fields(out)}
        self.assertEqual(self.render(out, same), out)
        fixed = self.render(out, {"column_default_width_mode": "Fixo",
                                  "column_default_fixed": 1000})
        self.assertEqual(self.values(fixed)["column_default_width_mode"], "Fixo")
        self.assertEqual(self.values(fixed)["column_default_fixed"], 1000)
        auto = self.render(fixed, {"column_default_width_mode": "Automático"})
        self.assertEqual(self.values(auto)["column_default_width_mode"], "Automático")
        self.assert_niri_valid(out)
        self.assert_niri_valid(auto)

    def test_render_animations_preserves_managed_blocks(self):
        original = self.portable()
        self.assertIn("// >>> ananta-niri:motion >>>", original)
        self.assertIn("spring damping-ratio=0.868", original)
        out = self.render(original, {
            "animations_enabled": False,
            "animations_slowdown": 2.0,
            "animations_workspace_switch_ms": 360,
            "animations_window_open_ms": 300,
            "animations_window_close_ms": 200,
        })
        self.assertIn("// >>> ananta-niri:motion >>>", out)
        self.assertIn("// <<< ananta-niri:motion <<<", out)
        self.assertIn("// >>> ananta-niri:keys >>>", out)
        self.assertIn("spawn-at-startup \"" + str(self.home / ".local/bin/ananta-niri") + "\" \"start\"", out)
        self.assertIn("spring damping-ratio=0.868", out)
        self.assertEqual(out.count("animations {"), 1)
        self.assertEqual(out.count("off\n"), 1)
        self.assertEqual(out.count("slowdown "), 1)
        self.assertEqual(out.count("workspace-switch {"), 1)
        values = self.values(out)
        self.assertEqual(values["animations_enabled"], False)
        self.assertEqual(values["animations_slowdown"], 2.0)
        self.assertEqual(values["animations_workspace_switch_ms"], 360)
        self.assertEqual(values["animations_window_open_ms"], 300)
        self.assertEqual(values["animations_window_close_ms"], 200)
        enabled = self.render(out, {"animations_enabled": True})
        self.assertEqual(self.values(enabled)["animations_enabled"], True)
        self.assertNotIn("    off\n", enabled)
        self.assert_niri_valid(out)
        self.assert_niri_valid(enabled)

    def test_render_monitors_updates_and_creates_without_off(self):
        original = (
            "// monitor principal\n"
            "output \"DP-1\" {\n"
            "    off\n"
            "    scale 1.0\n"
            "    transform \"normal\"\n"
            "}\n"
        )
        outputs = ("DP-1", "HDMI-A-1")
        out = self.render(original, {
            "monitor_DP-1_scale": 1.75,
            "monitor_DP-1_transform": "Invertido 90°",
            "monitor_HDMI-A-1_scale": 1.25,
            "monitor_HDMI-A-1_transform": "180°",
        }, outputs=outputs)
        self.assertIn("// monitor principal", out)
        self.assertEqual(out.count('output "DP-1"'), 1)
        self.assertEqual(out.count('output "HDMI-A-1"'), 1)
        self.assertEqual(out.count("off"), 1)  # existing off is preserved untouched
        dp_block = out.split('output "DP-1" {', 1)[1].split("}", 1)[0]
        hdmi_block = out.split('output "HDMI-A-1" {', 1)[1].split("}", 1)[0]
        self.assertIn("off", dp_block)
        self.assertNotIn("off", hdmi_block)
        values = self.values(out, outputs=outputs)
        self.assertEqual(values["monitor_DP-1_scale"], 1.75)
        self.assertEqual(values["monitor_DP-1_transform"], "Invertido 90°")
        self.assertEqual(values["monitor_HDMI-A-1_scale"], 1.25)
        self.assertEqual(values["monitor_HDMI-A-1_transform"], "180°")
        for bad in ("DP-1 {", "DP 1", "DP-1\n", "DP-1\"", ""):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.fields("", outputs=(bad,))
        with self.assertRaises(ValueError):
            editor.fields("", filename="config.kdl", outputs="DP-1")
        self.assert_niri_valid(out)

    def test_shortcuts_remap_conflicts_swap_and_validation(self):
        original = self.portable()
        values = self.values(original)
        self.assertEqual(values["shortcut_menu"], "Mod+Space")
        self.assertEqual(values["shortcut_controls"], "Mod+A")
        self.assertEqual(values["shortcut_power_menu"], "Mod+Alt+P")
        out = self.render(original, {"shortcut_menu": "Mod+Alt+M"})
        self.assertIn("Mod+Alt+M { spawn", out)
        self.assertNotIn("Mod+Space { spawn", out)
        self.assertIn('"action" "menu"', out)
        self.assertIn("// >>> ananta-niri:keys >>>", out)
        self.assertEqual(self.values(out)["shortcut_menu"], "Mod+Alt+M")
        # User-owned binding used by the generated base must not be stolen.
        with self.assertRaises(ValueError) as caught:
            self.render(original, {"shortcut_menu": "Mod+F"})
        self.assertIn("Conflito", str(caught.exception))
        # A generated destination owned by another action is also a conflict.
        with self.assertRaises(ValueError):
            self.render(original, {"shortcut_menu": "Mod+A"})
        # Swapping two managed shortcuts in one request is atomic and valid.
        swapped = self.render(original, {"shortcut_menu": "Mod+A",
                                         "shortcut_controls": "Mod+Space"})
        swap_values = self.values(swapped)
        self.assertEqual(swap_values["shortcut_menu"], "Mod+A")
        self.assertEqual(swap_values["shortcut_controls"], "Mod+Space")
        for bad in ("Mod+Space; spawn \"x\"", "Mod+Space\n", "", "Mod++", "Mod+Space {}",
                    "Mod+X" * 30, "Mod+Mod+Space"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.render(original, {"shortcut_menu": bad})
        created = self.render("", {"shortcut_menu": "Mod+Space"})
        self.assertIn('Mod+Space { spawn "ananta-niri" "action" "menu"; }', created)
        self.assertEqual(self.values(created)["shortcut_menu"], "Mod+Space")
        self.assert_niri_valid(out)
        self.assert_niri_valid(swapped)
        self.assert_niri_valid(created)

    def test_rejects_bad_inputs_and_duplicate_sections(self):
        text = "layout {\n    gaps 16\n}\n"
        for filename in ("config.conf", "config.toml", "rc.xml", None, ""):
            with self.subTest(filename=filename), self.assertRaises(ValueError):
                editor.fields(text, filename=filename, outputs=[])
        with self.assertRaises(ValueError):
            editor.render(text, [], filename="config.kdl", outputs=[])
        for changes in (
            {"desconhecido": 1},
            {"layout_gaps": True},
            {"layout_gaps": "16"},
            {"layout_gaps": -1},
            {"layout_gaps": 999},
            {"column_default_proportion": 2.0},
            {"column_default_width_mode": "Outro"},
            {"layout_center_focused": "always"},
            {"column_preset_widths": "0.5; quit"},
            {"column_preset_widths": ""},
            {"animations_enabled": 1},
            {"animations_slowdown": float("nan")},
            {"monitor_DP-1_scale": 10.0},
            {"monitor_DP-1_scale": True},
            {"monitor_DP-1_transform": "Normal\n"},
        ):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.render(text, changes)
        with self.assertRaises(ValueError):
            self.fields("layout {\n}\nlayout {\n}\n")
        with self.assertRaises(ValueError):
            self.fields("layout {\n    gaps 16\n    gaps 20\n}\n")
        with self.assertRaises(ValueError):
            self.fields('output "DP-1" {\n    scale 1\n}\noutput "DP-1" {\n    scale 2\n}\n')
        with self.assertRaises(ValueError):
            self.fields('binds {\n    Mod+A { spawn "a"; }\n}\nbinds {\n}\n')
        with self.assertRaises(ValueError):
            self.fields('layout {\n    gaps "16"\n}\n')
        with self.assertRaises(ValueError):
            self.fields("layout {\n")
        with self.assertRaises(ValueError):
            self.fields('layout {\n    gaps 16\n}\n"unterminated\n')

    def test_default_configuration_can_be_fully_rendered(self):
        source = PREFIX / 'share/doc/niri/default-config.kdl'
        if not source.is_file():
            self.skipTest("configuração padrão do Niri indisponível")
        text = source.read_text()
        fields = self.fields(text, outputs=("eDP-1",))
        changes = {}
        original = _by_key(fields)
        for index, field in enumerate(fields):
            key = field["key"]
            if key in ("column_default_width_mode", "column_default_proportion",
                       "column_default_fixed"):
                # Only one width kind can live in default-column-width at a time.
                if key == "column_default_proportion" and field["value"] != 0.5:
                    continue
                if key in ("column_default_width_mode", "column_default_fixed"):
                    continue
            if field["type"] == "bool":
                changes[key] = not field["value"]
            elif field["type"] == "int":
                changes[key] = (field["value"] + 1
                                if field["value"] < field["max"] else field["value"] - 1)
            elif field["type"] == "float":
                changes[key] = (0.75 if field["value"] != 0.75 else 0.5)
            elif field["type"] == "choice":
                changes[key] = next(option for option in field["options"]
                                    if option != field["value"])
            elif key == "column_preset_widths":
                changes[key] = "0.25, 0.5, 0.75"
            else:
                changes[key] = f"Ctrl+Alt+F{index}"
        out = self.render(text, changes, outputs=("eDP-1",))
        values = self.values(out, outputs=("eDP-1",))
        for key, value in changes.items():
            self.assertEqual(values[key], value)
        self.assertEqual(values["column_default_width_mode"], "Proporção")
        self.assertEqual(original["column_default_width_mode"]["value"], "Proporção")
        self.assertIn("// Work around WezTerm", out)
        self.assert_niri_valid(out)


if __name__ == "__main__":
    unittest.main()
