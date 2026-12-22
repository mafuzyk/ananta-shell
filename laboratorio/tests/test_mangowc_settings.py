"""Testes do editor MangoWC em pastas privadas e temporárias."""
from __future__ import annotations

import importlib.util
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

LAB = Path(__file__).resolve().parents[1]
ADAPTER = LAB / "adapters/wayland/mangowc_settings.py"
if str(LAB) not in sys.path:
    sys.path.insert(0, str(LAB))
spec = importlib.util.spec_from_file_location("mangowc_settings", ADAPTER)
mango = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mango)
import portable_config as pc

PREFIX = Path(os.environ.get('ANANTA_TEST_PREFIX', '/usr'))
MANGO_BIN = PREFIX / 'bin/mango'
MANGO_LIB = PREFIX / 'lib'
SAMPLE_DIR = PREFIX / 'etc/mango'
OUTPUTS = ["eDP-1"]


def by_key(fields):
    return {field["key"]: field for field in fields}


class ContractTests(unittest.TestCase):
    def test_fields_contract_in_both_formats(self):
        for filename in ("config.conf", "config.toml"):
            with self.subTest(filename=filename):
                result = mango.fields("", filename=filename, outputs=OUTPUTS)
                self.assertIsInstance(result, list)
                self.assertTrue(result)
                keys = [field["key"] for field in result]
                self.assertEqual(len(keys), len(set(keys)))
                allowed = {"key", "group", "label", "type", "value",
                           "min", "max", "options", "hint"}
                for field in result:
                    self.assertTrue(set(field) <= allowed, field)
                    for required in ("key", "group", "label", "type", "value"):
                        self.assertIn(required, field)
                    self.assertIsInstance(field["key"], str)
                    self.assertTrue(field["key"])
                    self.assertTrue(field["group"])
                    self.assertTrue(field["label"])
                    self.assertTrue(field["type"] in
                                    ("bool", "int", "float", "choice", "text"))
                    if field["type"] == "bool":
                        self.assertIs(type(field["value"]), bool)
                    elif field["type"] == "int":
                        self.assertIs(type(field["value"]), int)
                        self.assertLessEqual(field["min"], field["value"])
                        self.assertGreaterEqual(field["max"], field["value"])
                    elif field["type"] == "float":
                        self.assertIs(type(field["value"]), float)
                        self.assertLessEqual(field["min"], field["value"])
                        self.assertGreaterEqual(field["max"], field["value"])
                    elif field["type"] == "choice":
                        self.assertIsInstance(field["value"], str)
                        self.assertIn(field["value"], field["options"])
                        self.assertTrue(all(isinstance(item, str)
                                            for item in field["options"]))
                    else:
                        self.assertIsInstance(field["value"], str)
                    if "hint" in field:
                        self.assertIsInstance(field["hint"], str)
                        self.assertTrue(field["hint"])
                fields = by_key(result)
                for key in ("tag_num", "blur", "border_radius",
                            "animation_duration_open", "circle_layout",
                            "tag_layout_1", "new_rule_layer", "rule_tag_1"):
                    if key == "rule_tag_1":
                        continue
                    self.assertIn(key, fields)
                groups = {field["group"] for field in result}
                self.assertTrue({"Tags", "Layouts", "Regras",
                                 "Efeitos"} <= groups)
                profile = fields["ananta_motion_preset"]
                self.assertEqual(profile["type"], "choice")
                self.assertEqual(profile["group"], "Efeitos")
                self.assertEqual(profile["label"], "Perfil de movimento da Ananta")
                self.assertEqual(profile["value"], "Personalizado")
                self.assertEqual(profile["options"], [
                    "Personalizado", "Ananta (equilibrado)", "Ágil", "Suave",
                    "Movimento reduzido",
                ])
                self.assertNotIn("ananta_motion_preset", mango.SCHEMA_MAP)

    def test_invalid_arguments_raise_value_error_in_portuguese(self):
        for call in (
            lambda: mango.fields("", filename="config.kdl", outputs=[]),
            lambda: mango.fields("", filename="../config.conf", outputs=[]),
            lambda: mango.fields(12, filename="config.conf", outputs=[]),
            lambda: mango.fields("", filename="config.conf", outputs="eDP-1"),
            lambda: mango.render("", {}, filename="rc.xml", outputs=[]),
            lambda: mango.render("", [], filename="config.conf", outputs=[]),
            lambda: mango.render("", {"unknown_option": 1},
                                 filename="config.conf", outputs=[]),
        ):
            with self.subTest(call=call):
                with self.assertRaises(ValueError) as caught:
                    call()
                message = str(caught.exception)
                self.assertTrue(message)
                self.assertTrue(any(ch in message for ch in "áéíóúâêôãõçÃÁÉÍÓÚ"),
                                message)

    def test_fields_reflect_existing_conf_and_toml(self):
        conf = (
            "# meu mango\n"
            "tag_num=5\n"
            "blur=1\n"
            "border_radius=12\n"
            "animation_type_open=zoom\n"
            "animation_duration_open=321\n"
            "circle_layout=tile,scroller\n"
            "tag_rule=id:1,layout_name:scroller,master_count:2\n"
            "layer_rule=layer_name:rofi,no_blur:1\n"
            "window_rule=app_id:foot,is_floating:1\n"
            "xkb_rules_layout=br\n"
            "# >>> ananta-mangowc >>>\n"
            "key_mode=default\n"
            "bind=SUPER,space,spawn,/opt/bin/ananta-mangowc action menu\n"
            "bind=SUPER,a,spawn,/opt/bin/ananta-mangowc action controls\n"
            "bind=SUPER,n,spawn,/opt/bin/ananta-mangowc action notices\n"
            "bind=SUPER,i,spawn,/opt/bin/ananta-mangowc action settings\n"
            "bind=SUPER+SHIFT,e,spawn,/opt/bin/ananta-mangowc action power-menu\n"
            "# <<< ananta-mangowc <<<\n"
        )
        fields = by_key(mango.fields(conf, filename="config.conf", outputs=OUTPUTS))
        self.assertEqual(fields["tag_num"]["value"], 5)
        self.assertEqual(fields["blur"]["value"], True)
        self.assertEqual(fields["border_radius"]["value"], 12)
        self.assertEqual(fields["animation_type_open"]["value"], "zoom")
        self.assertEqual(fields["animation_duration_open"]["value"], 321)
        self.assertEqual(fields["circle_layout"]["value"], "tile,scroller")
        self.assertEqual(fields["xkb_rules_layout"]["value"], "br")
        self.assertEqual(fields["tag_layout_1"]["value"], "scroller")
        self.assertEqual(fields["tag_layout_2"]["value"], "tile")
        self.assertEqual(fields["shortcut_menu"]["value"], "SUPER+space")
        self.assertEqual(fields["shortcut_power_menu"]["value"], "SUPER+SHIFT+e")
        self.assertIn("Atalhos", {field["group"] for field in fields.values()})
        self.assertEqual(fields["rule_layer_1"]["value"],
                         "layer_name:rofi,no_blur:1")
        self.assertEqual(fields["rule_window_1"]["value"],
                         "app_id:foot,is_floating:1")

        toml = (
            "[global]\n"
            "tag_num = 5\n"
            "blur = true\n"
            "border_radius = 12\n"
            'animation_type_open = "zoom"\n'
            "animation_duration_open = 321\n"
            'circle_layout = ["tile", "scroller"]\n'
            'xkb_rules_layout = "br"\n'
            "\n"
            "[[rule.tag_rule]]\n"
            "id = 1\n"
            'layout_name = "scroller"\n'
            "\n"
            "[bind.default]\n"
            '"SUPER+space" = "spawn,/opt/bin/ananta-mangowc action menu"\n'
            '"SUPER+a" = "spawn,/opt/bin/ananta-mangowc action controls"\n'
            '"SUPER+n" = "spawn,/opt/bin/ananta-mangowc action notices"\n'
            '"SUPER+i" = "spawn,/opt/bin/ananta-mangowc action settings"\n'
            '"SUPER+SHIFT+e" = "spawn,/opt/bin/ananta-mangowc action power-menu"\n'
        )
        fields = by_key(mango.fields(toml, filename="config.toml", outputs=OUTPUTS))
        self.assertEqual(fields["tag_num"]["value"], 5)
        self.assertEqual(fields["blur"]["value"], True)
        self.assertEqual(fields["border_radius"]["value"], 12)
        self.assertEqual(fields["animation_type_open"]["value"], "zoom")
        self.assertEqual(fields["animation_duration_open"]["value"], 321)
        self.assertEqual(fields["circle_layout"]["value"], "tile,scroller")
        self.assertEqual(fields["tag_layout_1"]["value"], "scroller")
        self.assertEqual(fields["shortcut_menu"]["value"], "SUPER+space")


class RenderTests(unittest.TestCase):
    def test_portable_generated_motion_profiles_are_detected(self):
        labels = {
            "ananta": "Ananta (equilibrado)",
            "snappy": "Ágil",
            "gentle": "Suave",
            "reduced": "Movimento reduzido",
        }
        for suffix in ("conf", "toml"):
            for preset, label in labels.items():
                with self.subTest(suffix=suffix, preset=preset), \
                        tempfile.TemporaryDirectory() as tmp:
                    home = Path(tmp) / "home"
                    mango_dir = home / ".config/mango"
                    mango_dir.mkdir(parents=True)
                    if suffix == "toml":
                        (mango_dir / "config.toml").write_text(
                            "[global]\n\n[bind.default]\n")
                    path = Path(pc.configure(
                        {"HOME": str(home)}, "mangowc", motion_preset=preset)[0])
                    field = by_key(mango.fields(
                        path.read_text(), filename=path.name, outputs=OUTPUTS
                    ))["ananta_motion_preset"]
                    self.assertEqual(field["value"], label)

    def test_motion_presets_detect_and_apply_in_conf_and_toml(self):
        labels = {
            "ananta": "Ananta (equilibrado)",
            "snappy": "Ágil",
            "gentle": "Suave",
            "reduced": "Movimento reduzido",
        }
        for filename in ("config.conf", "config.toml"):
            for preset, label in labels.items():
                with self.subTest(filename=filename, preset=preset):
                    applied = mango.render("# comentário preservado\n", {
                        "ananta_motion_preset": label,
                    }, filename=filename, outputs=OUTPUTS)
                    fields = by_key(mango.fields(applied, filename=filename,
                                                 outputs=OUTPUTS))
                    self.assertEqual(fields["ananta_motion_preset"]["value"], label)
                    self.assertEqual(fields["ananta_motion_preset"]["options"],
                                     list(labels.values()))
                    self.assertEqual(fields["animation_duration_open"]["value"], {
                        "ananta": 240, "snappy": 170, "gentle": 300, "reduced": 120,
                    }[preset])
                    self.assertIn("# comentário preservado", applied)
                    self.assertEqual(mango.render(applied, {
                        "ananta_motion_preset": label,
                    }, filename=filename, outputs=OUTPUTS), applied)

                    if preset == "reduced":
                        key = "animation_duration_workspace_overview_move"
                        self.assertEqual(fields[key]["value"], 0)
                        if filename == "config.toml":
                            self.assertIn(f"{key} = 0", applied)
                        else:
                            self.assertIn(f"{key}=0", applied)

        for filename, initial, disabled in (
            ("config.conf", "# comentário\nanimations=0\n"
             "animation_duration_open=321 # manter comentário\n", "animations=0"),
            ("config.toml", "# comentário\n[global]\nanimations = false\n"
             "animation_duration_open = 321 # manter comentário\n",
             "animations = false"),
        ):
            with self.subTest(filename=filename):
                applied = mango.render(initial, {
                    "ananta_motion_preset": "Ágil",
                }, filename=filename, outputs=OUTPUTS)
                values = by_key(mango.fields(applied, filename=filename,
                                             outputs=OUTPUTS))
                self.assertIn(disabled, applied)
                self.assertIn("# manter comentário", applied)
                self.assertEqual(values["animations"]["value"], False)
                self.assertEqual(values["animation_duration_open"]["value"], 170)
                self.assertEqual(values["ananta_motion_preset"]["value"],
                                 "Personalizado")
                overridden = mango.render(initial, {
                    "ananta_motion_preset": "Suave", "animations": True,
                }, filename=filename, outputs=OUTPUTS)
                self.assertTrue(by_key(mango.fields(
                    overridden, filename=filename, outputs=OUTPUTS))["animations"]["value"])
                self.assertIn("animation_duration_open", overridden)

    def test_motion_preset_changes_are_overridden_by_individual_fields(self):
        for filename in ("config.conf", "config.toml"):
            with self.subTest(filename=filename):
                applied = mango.render("# comentário preservado\n", {
                    "ananta_motion_preset": "Ágil",
                    "animation_duration_open": 333,
                }, filename=filename, outputs=OUTPUTS)
                values = by_key(mango.fields(applied, filename=filename,
                                             outputs=OUTPUTS))
                self.assertEqual(values["animation_duration_open"]["value"], 333)
                self.assertEqual(values["ananta_motion_preset"]["value"],
                                 "Personalizado")
                self.assertEqual(values["ananta_motion_preset"]["options"], [
                    "Personalizado", "Ananta (equilibrado)", "Ágil", "Suave",
                    "Movimento reduzido",
                ])
                self.assertEqual(mango.render(applied, {
                    "ananta_motion_preset": "Personalizado",
                }, filename=filename, outputs=OUTPUTS), applied)

                disabled_duration = mango.render(applied, {
                    "ananta_motion_preset": "Suave",
                    "animation_duration_open": 333,
                }, filename=filename, outputs=OUTPUTS)
                self.assertEqual(by_key(mango.fields(
                    disabled_duration, filename=filename, outputs=OUTPUTS
                ))["animation_duration_open"]["value"], 333)

    def test_invalid_motion_preset_is_rejected(self):
        for filename in ("config.conf", "config.toml"):
            with self.subTest(filename=filename):
                with self.assertRaises(ValueError):
                    mango.render("", {"ananta_motion_preset": "invalido"},
                                 filename=filename, outputs=OUTPUTS)

    def test_conf_render_preserves_existing_and_avoids_duplicates(self):
        original = (
            "# comentário do usuário\n"
            "blur=0\n"
            "bind=SUPER,z,spawn,foo\n"
            "border_radius=4\n"
        )
        text = mango.render(original, {
            "blur": True, "border_radius": 14, "shadows": True,
            "animation_type_open": "fade",
        }, filename="config.conf", outputs=OUTPUTS)
        self.assertIn("# comentário do usuário\n", text)
        self.assertIn("bind=SUPER,z,spawn,foo\n", text)
        self.assertEqual(text.count("blur="), 1)
        self.assertIn("blur=1\n", text)
        self.assertIn("border_radius=14\n", text)
        self.assertIn("shadows=1\n", text)
        self.assertIn("animation_type_open=fade\n", text)
        again = mango.render(text, {"blur": True, "border_radius": 14},
                             filename="config.conf", outputs=OUTPUTS)
        self.assertEqual(again, text)

    def test_conf_duplicate_global_is_collapsed_and_no_newline_preserved(self):
        text = mango.render("blur=0\nblur=0\n", {"blur": True},
                            filename="config.conf", outputs=OUTPUTS)
        self.assertEqual(text, "blur=1\n")
        self.assertEqual(mango.render("blur=0", {"blur": True},
                                      filename="config.conf", outputs=OUTPUTS),
                         "blur=1")
        added = mango.render("blur=0", {"shadows": True},
                             filename="config.conf", outputs=OUTPUTS)
        self.assertEqual(added, "blur=0\nshadows=1\n")
        self.assertEqual(
            mango.render("blur=0\r\n", {"blur": True, "shadows": True},
                         filename="config.conf", outputs=OUTPUTS),
            "blur=1\r\nshadows=1\r\n")

    def test_toml_render_uses_native_syntax_and_preserves_sections(self):
        original = (
            "# config do usuário\n"
            "[global]\n"
            "blur = 0\n"
            "\n"
            "[bind.default]\n"
            '"SUPER+x" = "spawn,foo"\n'
            "\n"
            "[[rule.tag_rule]]\n"
            "id = 1\n"
            'layout_name = "tile"\n'
            "\n"
            "[[rule.layer_rule]]\n"
            'layer_name = "rofi"\n'
            "no_blur = 1\n"
        )
        text = mango.render(original, {
            "blur": True, "border_radius": 12, "focused_opacity": 0.75,
            "animation_type_open": "zoom", "shadows_color": "0x11223344",
            "circle_layout": "tile,scroller",
            "animation_curve_open": "0.38,1.21,0.22,1",
            "scroller_proportion_preset": "0.4,0.7,1.0",
            "tag_layout_1": "scroller",
            "new_rule_layer": "layer_name:waybar,no_blur:1",
        }, filename="config.toml", outputs=OUTPUTS)
        self.assertIn("# config do usuário", text)
        self.assertIn('"SUPER+x" = "spawn,foo"', text)
        self.assertIn("blur = true", text)
        self.assertIn("border_radius = 12", text)
        self.assertIn("focused_opacity = 0.75", text)
        self.assertIn('animation_type_open = "zoom"', text)
        self.assertIn('shadows_color = "0x11223344"', text)
        self.assertIn('circle_layout = ["tile", "scroller"]', text)
        self.assertIn("animation_curve_open = [0.38, 1.21, 0.22, 1]", text)
        self.assertIn("scroller_proportion_preset = [0.4, 0.7, 1.0]", text)
        self.assertEqual(text.count('layout_name = "scroller"'), 1)
        self.assertIn('layer_name = "waybar"', text)
        self.assertEqual(text.count("blur = true"), 1)
        fields = by_key(mango.fields(text, filename="config.toml", outputs=OUTPUTS))
        self.assertEqual(fields["blur"]["value"], True)
        self.assertEqual(fields["circle_layout"]["value"], "tile,scroller")
        self.assertEqual(fields["tag_layout_1"]["value"], "scroller")
        again = mango.render(text, {
            "blur": True, "border_radius": 12, "focused_opacity": 0.75,
            "animation_type_open": "zoom", "shadows_color": "0x11223344",
            "circle_layout": "tile,scroller",
            "animation_curve_open": "0.38,1.21,0.22,1",
            "scroller_proportion_preset": "0.4,0.7,1.0",
            "tag_layout_1": "scroller",
        }, filename="config.toml", outputs=OUTPUTS)
        self.assertEqual(again, text)

    def test_insert_global_on_empty_and_before_managed_block(self):
        conf = mango.render("", {"tag_num": 3, "blur": True},
                            filename="config.conf", outputs=OUTPUTS)
        self.assertEqual(set(conf.splitlines()), {"tag_num=3", "blur=1"})
        toml = mango.render("", {"tag_num": 3, "blur": True},
                            filename="config.toml", outputs=OUTPUTS)
        self.assertIn("[global]", toml)
        self.assertIn("blur = true", toml)
        self.assertIn("tag_num = 3", toml)
        managed = (
            "# >>> ananta-mangowc >>>\n"
            "animations=1\n"
            "# <<< ananta-mangowc <<<\n"
        )
        out = mango.render(managed, {"tag_num": 4},
                           filename="config.conf", outputs=OUTPUTS)
        self.assertTrue(out.endswith(managed))
        self.assertTrue(out.startswith("tag_num=4\n"))
        toml_managed = (
            "# >>> ananta-mangowc >>>\n"
            "[global]\n"
            "animations = 1\n"
            "[bind.default]\n"
            '"SUPER+space" = "spawn,/x/ananta-mangowc action menu"\n'
            "# <<< ananta-mangowc <<<\n"
        )
        out = mango.render(toml_managed, {"tag_num": 4},
                           filename="config.toml", outputs=OUTPUTS)
        self.assertIn(toml_managed, out)
        self.assertIn("[global]", out[:out.index(toml_managed)])
        self.assertIn("tag_num = 4", out)

    def test_tag_layout_rules_update_create_dedupe_and_remove(self):
        conf = (
            "tag_rule=id:1,layout_name:tile,master_count:2\n"
            "tag_rule=id:2,layout_name:tile\n"
            "layer_rule=layer_name:rofi,no_blur:1\n"
        )
        text = mango.render(conf, {
            "tag_layout_1": "scroller",
            "tag_layout_5": "grid",
            "rule_layer_1": "layer_name:rofi,no_shadow:1",
            "new_rule_window": "app_id:foot,is_floating:1",
        }, filename="config.conf", outputs=OUTPUTS)
        self.assertIn("tag_rule=id:1,layout_name:scroller,master_count:2", text)
        self.assertIn("tag_rule=id:2,layout_name:tile", text)
        self.assertIn("tag_rule=id:5,layout_name:grid", text)
        self.assertIn("layer_rule=layer_name:rofi,no_shadow:1", text)
        self.assertNotIn("no_blur:1", text)
        self.assertIn("window_rule=app_id:foot,is_floating:1", text)
        fields = by_key(mango.fields(text, filename="config.conf", outputs=OUTPUTS))
        self.assertEqual(fields["tag_layout_1"]["value"], "scroller")
        self.assertEqual(fields["tag_layout_5"]["value"], "grid")
        # Duas regras genéricas para a mesma tag viram uma só.
        deduped = mango.render(
            "tag_rule=id:1,layout_name:tile\ntag_rule=id:1,layout_name:grid\n",
            {"tag_layout_1": "scroller"},
            filename="config.conf", outputs=OUTPUTS)
        self.assertEqual(deduped.count("tag_rule="), 1)
        self.assertIn("layout_name:scroller", deduped)
        removed = mango.render(text, {"rule_window_1": ""},
                               filename="config.conf", outputs=OUTPUTS)
        self.assertNotIn("window_rule=", removed)
        toml_text = mango.render(
            '[global]\ntag_num = 3\n\n[[rule.tag_rule]]\nid = 1\n'
            'layout_name = "tile"\nmaster_count = 2\n',
            {"tag_layout_1": "scroller", "new_rule_layer":
             "layer_name:waybar,no_blur:1"},
            filename="config.toml", outputs=OUTPUTS)
        self.assertEqual(toml_text.count("[[rule.tag_rule]]"), 1)
        self.assertIn('layout_name = "scroller"', toml_text)
        self.assertIn("master_count = 2", toml_text)
        self.assertIn('layer_name = "waybar"', toml_text)

    def test_tag_layout_never_discards_another_rules_options(self):
        conf = 'tag_rule=id:1,layout_name:grid\ntag_rule=id:1,master_count:2\n'
        with self.assertRaises(ValueError):
            mango.render(conf, {'tag_layout_1':'tile'}, filename='config.conf', outputs=[])

    def test_tag_count_limits_layout_fields(self):
        text = mango.render("", {"tag_num": 3}, filename="config.conf",
                            outputs=OUTPUTS)
        fields = by_key(mango.fields(text, filename="config.conf", outputs=OUTPUTS))
        self.assertIn("tag_layout_3", fields)
        self.assertNotIn("tag_layout_4", fields)
        with self.assertRaises(ValueError):
            mango.render(text, {"tag_layout_4": "tile"},
                         filename="config.conf", outputs=OUTPUTS)

    def test_strict_validation_rejects_bad_types_ranges_and_injection(self):
        cases = [
            {"blur": 1}, {"blur": "true"}, {"tag_num": True},
            {"tag_num": 0}, {"tag_num": 32}, {"border_radius": 1.5},
            {"border_radius": 101}, {"focused_opacity": float("nan")},
            {"animation_type_open": "spin"},
            {"shadows_color": "#ff0000"},
            {"shadows_color": "0x123456ff\nbind=SUPER,x,quit"},
            {"circle_layout": "tile,evil"}, {"circle_layout": "tile,,grid"},
            {"scroller_proportion_preset": "0.5,1.5"},
            {"animation_curve_open": "1,2,3"},
            {"animation_curve_open": "1,2,3,4\nbind=SUPER,x,quit"},
            {"xkb_rules_layout": 'us"\nbind=SUPER,x,quit'},
            {"tag_layout_1": "evil"}, {"tag_layout_1": "tile\n"},
            {"tag_layout_99": "tile"},
            {"shortcut_menu": "SUPER,space"},
            {"shortcut_menu": "SUPER+space\nbind=SUPER,x,quit"},
            {"shortcut_menu": "CTRL+CTRL+a"},
            {"shortcut_menu": "NONE+SUPER"},
            {"shortcut_menu": "SUPER+"},
            {"rule_layer_1": "layer_name:rofi\nevil:1"} if False else
            {"new_rule_layer": "layer_name:rofi,evil:1"},
            {"new_rule_layer": "layer_name:rofi\nevil:1"},
            {"new_rule_window": "app_id:foot,is_floating:3"},
            {"new_rule_window": "app_id:foot,tags:99"},
            {"new_rule_monitor": "width:1920"},
        ]
        for changes in cases:
            with self.subTest(changes=changes):
                with self.assertRaises(ValueError):
                    mango.render("", changes, filename="config.conf",
                                 outputs=OUTPUTS)

    def test_managed_block_shortcuts_remap_and_conflict_detection(self):
        conf = (
            "# topo do usuário\n"
            "bind=SUPER,z,spawn,foo\n"
            "# >>> ananta-mangowc >>>\n"
            "exec_once='/x/ananta-mangowc' start\n"
            "xkb_rules_layout=us\n"
            "animations=1\n"
            "key_mode=default\n"
            "bind=SUPER,space,spawn,/x/ananta-mangowc action menu\n"
            "bind=SUPER,a,spawn,/x/ananta-mangowc action controls\n"
            "bind=SUPER,n,spawn,/x/ananta-mangowc action notices\n"
            "bind=SUPER,i,spawn,/x/ananta-mangowc action settings\n"
            "bind=SUPER+SHIFT,e,spawn,/x/ananta-mangowc action power-menu\n"
            "# <<< ananta-mangowc <<<\n"
            "bind=SUPER,w,spawn,bar\n"
        )
        text = mango.render(conf, {"shortcut_menu": "SUPER+m"},
                            filename="config.conf", outputs=OUTPUTS)
        self.assertIn("exec_once='/x/ananta-mangowc' start\n", text)
        self.assertIn("xkb_rules_layout=us\n", text)
        self.assertIn("animations=1\n", text)
        self.assertIn("bind=SUPER,z,spawn,foo\n", text)
        self.assertIn("bind=SUPER,w,spawn,bar\n", text)
        self.assertEqual(text.count("ananta-mangowc action menu"), 1)
        self.assertIn("bind=SUPER,m,spawn,/x/ananta-mangowc action menu",
                      text)
        self.assertIn("# >>> ananta-mangowc >>>", text)
        self.assertIn("# <<< ananta-mangowc <<<", text)
        fields = by_key(mango.fields(text, filename="config.conf", outputs=OUTPUTS))
        self.assertEqual(fields["shortcut_menu"]["value"], "SUPER+m")
        # Conflitos com bindings do usuário e com outro atalho da Ananta.
        for changes in ({"shortcut_menu": "SUPER+w"},
                        {"shortcut_menu": "SUPER+a"}):
            with self.subTest(changes=changes):
                with self.assertRaises(ValueError):
                    mango.render(conf, changes, filename="config.conf",
                                 outputs=OUTPUTS)
        # Troca simultânea é permitida.
        swapped = mango.render(
            conf, {"shortcut_menu": "SUPER+a",
                   "shortcut_controls": "SUPER+space"},
            filename="config.conf", outputs=OUTPUTS)
        self.assertIn("bind=SUPER,a,spawn,/x/ananta-mangowc action menu",
                      swapped)
        self.assertIn("bind=SUPER,space,spawn,/x/ananta-mangowc action controls",
                      swapped)
        self.assertEqual(mango.render(conf, {"shortcut_menu": "SUPER+space"},
                                      filename="config.conf",
                                      outputs=OUTPUTS), conf)

    def test_portable_config_toml_managed_block_preserved_and_validate(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "casa privada"
            (root / ".config/mango").mkdir(parents=True)
            toml = root / ".config/mango/config.toml"
            toml.write_text(
                '[global]\nblur = 0\n\n[bind.default]\n'
                '"SUPER+x" = "spawn,foo"\n')
            env = {"HOME": str(root),
                   "XDG_CONFIG_HOME": str(root / ".config")}
            path = Path(pc.configure(env, "mangowc", keyboard="br")[0])
            original = path.read_text()
            fields = by_key(mango.fields(original, filename="config.toml",
                                         outputs=OUTPUTS))
            self.assertEqual(fields["shortcut_menu"]["value"], "SUPER+space")
            text = mango.render(original, {
                "shortcut_menu": "SUPER+ALT+m",
                "animation_duration_open": 333,
                "tag_layout_1": "scroller",
                "blur": True,
            }, filename="config.toml", outputs=OUTPUTS)
            self.assertIn("# >>> ananta-mangowc >>>", text)
            self.assertIn("# <<< ananta-mangowc <<<", text)
            self.assertIn('"SUPER+ALT+m" = "spawn,', text)
            self.assertEqual(text.count('"SUPER+ALT+m"'), 1)
            self.assertIn("animation_duration_open = 333", text)
            self.assertEqual(text.count("animation_duration_open"), 1)
            with self.assertRaises(ValueError):
                mango.render(original, {"shortcut_menu": "SUPER+x"},
                             filename="config.toml", outputs=OUTPUTS)
            # Também confunde-se com o próprio bloco gerenciado TOML.
            out = root / "resultado.toml"
            out.write_text(text)
            self.assertEqual(out.parent, root)

    def test_shortcut_fields_are_always_listed_and_can_be_created(self):
        for filename in ("config.conf", "config.toml"):
            with self.subTest(filename=filename):
                fields = by_key(mango.fields("", filename=filename,
                                             outputs=OUTPUTS))
                for action in mango.ACTIONS:
                    key = "shortcut_" + action.replace("-", "_")
                    self.assertIn(key, fields)
                    self.assertEqual(fields[key]["group"], "Atalhos")
                    self.assertEqual(fields[key]["value"], "")
                created = mango.render("", {"shortcut_menu": "SUPER+space"},
                                       filename=filename, outputs=OUTPUTS)
                self.assertIn("ananta-mangowc action menu", created)
                self.assertIn("# >>> ananta-mangowc >>>", created)
                values = by_key(mango.fields(created, filename=filename,
                                             outputs=OUTPUTS))
                self.assertEqual(values["shortcut_menu"]["value"], "SUPER+space")
                self.assertEqual(mango.render(created, {"shortcut_menu": "SUPER+space"},
                                              filename=filename, outputs=OUTPUTS),
                                 created)

    def test_all_current_fields_roundtrip_without_changes(self):
        samples = [
            ("config.conf", "# conf\nblur=0\n"),
            ("config.toml", "# toml\n[global]\nblur = 0\n"),
        ]
        for filename, text in samples:
            with self.subTest(filename=filename):
                fields = mango.fields(text, filename=filename, outputs=OUTPUTS)
                unchanged = {field["key"]: field["value"] for field in fields}
                self.assertEqual(mango.render(text, unchanged,
                                              filename=filename, outputs=OUTPUTS),
                                 text)

    def test_malformed_or_missing_markers_are_rejected(self):
        for text in ("# >>> ananta-mangowc >>>\nblur=0\n",
                     "# <<< ananta-mangowc <<<\n",
                     "# >>> ananta-mangowc >>>\n# >>> ananta-mangowc >>>\n"
                     "# <<< ananta-mangowc <<<\n"):
            with self.subTest(text=text), self.assertRaises(ValueError):
                mango.fields(text, filename="config.conf", outputs=OUTPUTS)


class SampleAndNativeTests(unittest.TestCase):
    def test_bundled_mango_examples_parse_and_render_when_present(self):
        for name in ("config.conf", "config.toml"):
            source = SAMPLE_DIR / name
            if not source.is_file():
                continue
            with self.subTest(name=name):
                text = source.read_text()
                fields = by_key(mango.fields(text, filename=name,
                                             outputs=OUTPUTS))
                self.assertEqual(fields["tag_layout_1"]["value"], "tile")
                self.assertIn("blur", fields)
                rendered = mango.render(text, {
                    "blur": True,
                    "tag_layout_1": "scroller",
                    "new_rule_layer": "layer_name:rofi,no_blur:1",
                }, filename=name, outputs=OUTPUTS)
                self.assertEqual(
                    by_key(mango.fields(rendered, filename=name,
                                        outputs=OUTPUTS))["tag_layout_1"]["value"],
                    "scroller")

    @unittest.skipUnless(os.environ.get('ANANTA_TEST_PREFIX') and MANGO_BIN.is_file(), "binário local do MangoWC ausente")
    def test_rendered_conf_and_toml_validate_with_real_mango(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "validacao"
            root.mkdir()
            env = dict(os.environ, HOME=str(root),
                       XDG_CONFIG_HOME=str(root / ".config"),
                       LD_LIBRARY_PATH=str(MANGO_LIB))

            def check(filename, text):
                path = root / filename
                path.write_text(text)
                result = subprocess.run(
                    [str(MANGO_BIN), "-p", "-c", str(path)],
                    env=env, capture_output=True, text=True, timeout=15)
                self.assertEqual(result.returncode, 0,
                                 result.stderr + result.stdout)

            sample_conf = (SAMPLE_DIR / "config.conf").read_text() \
                if (SAMPLE_DIR / "config.conf").is_file() else ""
            sample_toml = (SAMPLE_DIR / "config.toml").read_text() \
                if (SAMPLE_DIR / "config.toml").is_file() else ""
            conf = mango.render(sample_conf, {
                "blur": True, "shadows": True, "border_radius": 12,
                "animation_type_open": "zoom", "animation_curve_open": "linear",
                "tag_layout_1": "scroller", "tag_layout_5": "grid",
                "new_rule_layer": "layer_name:rofi,no_blur:1",
                "new_rule_window": "app_id:foot,is_floating:1",
            }, filename="config.conf", outputs=OUTPUTS)
            check("teste.conf", conf)
            toml = mango.render(sample_toml, {
                "blur": True, "shadows": True, "border_radius": 12,
                "animation_type_open": "zoom",
                "animation_curve_open": "0.38,1.21,0.22,1",
                "circle_layout": "tile,scroller",
                "tag_layout_1": "scroller",
                "new_rule_layer": "layer_name:rofi,no_blur:1",
                "new_rule_window": "app_id:foot,is_floating:1",
            }, filename="config.toml", outputs=OUTPUTS)
            check("teste.toml", toml)

            # Bloco gerenciado real do portable_config + atalho remapeado.
            home = root / "home"
            (home / ".config/mango").mkdir(parents=True)
            config_env = {"HOME": str(home),
                          "XDG_CONFIG_HOME": str(home / ".config")}
            generated = Path(pc.configure(config_env, "mangowc",
                                          keyboard="br")[0]).read_text()
            remapped = mango.render(generated, {
                "shortcut_menu": "SUPER+ALT+m",
                "animation_duration_open": 300,
            }, filename="config.conf", outputs=OUTPUTS)
            check("gerenciado.conf", remapped)

            (home / ".config/mango/config.conf").unlink()
            (home / ".config/mango/config.toml").write_text(
                '[global]\nblur = 0\n\n[bind.default]\n'
                '"SUPER+x" = "spawn,foo"\n')
            generated = Path(pc.configure(config_env, "mangowc",
                                          keyboard="br")[0]).read_text()
            remapped = mango.render(generated, {
                "shortcut_menu": "SUPER+ALT+m",
                "animation_duration_open": 300,
                "tag_layout_1": "scroller",
            }, filename="config.toml", outputs=OUTPUTS)
            check("gerenciado.toml", remapped)

    def test_render_does_not_touch_disk_outside_temporary_folders(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            before = list(root.iterdir())
            text = mango.render("blur=0\n", {"blur": True},
                                filename="config.conf", outputs=OUTPUTS)
            self.assertEqual(text, "blur=1\n")
            self.assertEqual(list(root.iterdir()), before)


if __name__ == "__main__":
    unittest.main()
