"""Exercise the actual Jay schema and its generated bindings in a private profile."""

from pathlib import Path
import os
import sys
import tempfile
import tomllib
import unittest
from unittest.mock import patch

LAB = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(LAB))
import jay_config as cfg
import bindings


class BindingTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.state = Path(temp.name)
        env = patch.dict(os.environ, {"XDG_STATE_HOME": temp.name,
                                       "JAY_CONFIG_SCHEMA": str(LAB / "jay.json")})
        env.start()
        self.addCleanup(env.stop)
        self.connector = "VO-Test"

    def save(self, **changes):
        state = cfg.read_state(self.connector)
        result = cfg.save_state(self.connector, state["revision"], dict(state["values"], **changes))
        self.assertEqual(cfg.read_state(self.connector)["values"], result["values"])
        return tomllib.loads(cfg.config_path().read_text())

    def test_recovery_uses_only_trusted_resolution_or_safe_fallback(self):
        calls = []

        def resolve(name):
            calls.append(name)
            return "/trusted/konsole" if name == "konsole" else None

        with patch.object(bindings.binaries, "resolve", side_effect=resolve):
            recovery = bindings.recovery()
        self.assertEqual(recovery["exec"]["prog"], "/trusted/konsole")
        self.assertEqual(recovery["exec"]["args"], ["--separate"])
        self.assertEqual(calls, ["konsole"])

        with patch.object(bindings.binaries, "resolve", return_value=None) as resolve:
            recovery = bindings.recovery()
        self.assertEqual(recovery["exec"]["prog"], "x-terminal-emulator")
        self.assertNotIn("shutil", dir(bindings))

    def test_missing_trusted_qs_skips_client_rule_without_raw_fallback(self):
        real = bindings.binaries.resolve

        def resolve(name, *args, **kwargs):
            return None if name == "qs" else real(name, *args, **kwargs)

        with patch.object(bindings.binaries, "resolve", side_effect=resolve):
            doc = self.save()
        self.assertNotIn("clients", doc)
        self.assertNotIn("/usr/bin/qs", str(doc))

    def test_privileges_are_limited_to_the_shell_program(self):
        with patch.object(bindings.binaries, "resolve",
                          side_effect=lambda name: "/test/qs" if name == "qs" else None):
            doc = self.save()
        self.assertFalse(doc["show-bar"])
        startup = doc["on-graphics-initialized"]["exec"]
        self.assertEqual(startup["env"], {"JAY_SHELL_SESSION": "1", "ANANTA_KEYS_REV": "2"})
        self.assertEqual(startup["args"], ["-n","-p",str(LAB)])
        rule, = doc["clients"]
        self.assertEqual(rule["match"]["tag"], startup["tag"])
        self.assertEqual(rule["match"]["exe"], "/test/qs")
        self.assertCountEqual(rule["capabilities"], ["layer-shell","workspace-manager",
                                                    "foreign-toplevel-manager","session-lock"])

    def test_native_title_font_does_not_override_an_existing_face_or_change_the_bar(self):
        self.assertEqual(self.save()["theme"]["title-font"],"monospace 8")
        path = cfg.config_path()
        doc = cfg._parse(path.read_bytes())
        doc["theme"]["title-font"] = "Example 12"
        path.write_bytes(cfg._dump(doc))
        preserved = self.save(shell_terminal="logo-F11")
        self.assertEqual(preserved["theme"]["title-font"],"Example 12")
        for face in ("Sans 10","Sans 11","monospace 8"):
            now = self.save(theme_title_font=face)
            self.assertEqual(now["theme"]["title-font"],face)
            self.assertEqual(now["theme"]["title-height"],26)
            self.assertEqual(now["theme"].get("bar-font"),preserved["theme"].get("bar-font"))

    def test_left_super_fires_only_on_release(self):
        doc = self.save()
        self.assertNotIn("window-management-key",doc)
        self.assertEqual(doc["shortcuts"]["Super_L"],"$mafu-launcher")
        self.assertNotIn("Super_R",doc["shortcuts"])
        arm = doc["actions"]["mafu-launcher"]
        self.assertEqual(arm[-1],{"type":"latch-mode","name":bindings.MODE_MENU})
        keys = doc["modes"][bindings.MODE_MENU]["shortcuts"]
        release = keys["release-logo-Super_L"]
        self.assertEqual(release[0],"disable-window-management")
        self.assertEqual(release[-1]["exec"]["args"][-1],"menu")
        self.assertNotIn("logo-c",keys)
        self.assertEqual(doc["shortcuts"]["logo-c"],"$mafu-wallpaper")
        self.assertEqual(doc["shortcuts"]["logo-shift-v"],"$mafu-notices")
        self.assertEqual(doc["actions"]["mafu-notices"]["exec"]["args"][-2:],["acao","notices"])
        self.assertEqual(doc["shortcuts"]["logo-l"],"$mafu-lock")
        self.assertIn("logo-F9",keys)

    def test_switcher_supports_either_alt_and_both_directions(self):
        doc = self.save()
        for shortcut, action, method in [("alt-Tab","mafu-next","proxima"),
                                         ("alt-shift-Tab","mafu-previous","anterior")]:
            self.assertEqual(doc["shortcuts"][shortcut],"$"+action)
            arm, ipc = doc["actions"][action]
            self.assertEqual(arm["name"],bindings.MODE_SWITCH)
            self.assertEqual(ipc["exec"]["args"][-2:],[method,"alt"])
        release=doc["modes"][bindings.MODE_SWITCH]["complex-shortcuts"]
        for side in ("L","R"):
            key=release["release-alt-Alt_"+side]
            self.assertEqual(key["mod-mask"],"alt")
            self.assertEqual(key["action"]["exec"]["args"][-2:],["confirmar","alt"])

    def test_rebinding_removes_unused_modes_and_reinstates_drag(self):
        self.save()
        doc = self.save(shell_launcher="logo-F9",shell_next="F10",shell_previous="F11")
        self.assertNotIn(bindings.MODE_MENU,doc.get("modes",{}))
        self.assertNotIn(bindings.MODE_SWITCH,doc.get("modes",{}))
        self.assertNotIn("release-logo-Super_L",doc.get("complex-shortcuts",{}))
        self.assertEqual(doc["window-management-key"],"Super_L")
        self.assertEqual(doc["actions"]["mafu-next"]["exec"]["args"][-1],"enter")
        doc = self.save(shell_launcher="Super_L")
        self.assertNotIn("window-management-key",doc)
        self.assertEqual(doc["shortcuts"]["Super_L"],"$mafu-launcher")

    def test_reserved_combination_and_duplicate_do_not_clobber_user_data(self):
        self.save()
        path=cfg.config_path()
        initial=path.read_bytes()
        with self.assertRaises(cfg.JayError):
            self.save(shell_wallpaper="logo-l")
        self.assertEqual(initial,path.read_bytes())
        self.assertFalse(cfg.backup_path().exists())

    def test_switch_from_left_to_right_and_disable_launcher(self):
        doc = self.save(shell_launcher="Super_R")
        self.assertIn("release-logo-Super_R",doc["modes"][bindings.MODE_MENU]["shortcuts"])
        self.assertNotIn("release-logo-Super_L",doc["modes"][bindings.MODE_MENU]["shortcuts"])
        doc = self.save(shell_launcher="")
        self.assertNotIn(bindings.MODE_MENU,doc.get("modes",{}))
        self.assertNotIn("$mafu-launcher",doc["shortcuts"].values())

    def test_ten_workspaces_and_actions(self):
        doc = self.save()
        for i in range(1,11):
            move = {"type":"move-to-workspace","name":str(i)}
            show = {"type":"show-workspace","name":str(i)}
            self.assertEqual(doc["actions"][f"mafu-send-{i}"],move)
            self.assertEqual(doc["actions"][f"mafu-space-{i}"],show)
            self.assertEqual(doc["actions"][f"mafu-follow-{i}"],[move,show])

    def test_right_and_left_monitors_can_be_edited_separately(self):
        self.connector=""
        self.assertNotIn("outputs",self.save())
        self.connector="DP-1"
        scale_id=next(f["id"] for f in cfg.load_schema() if f.get("path")=="monitor.scale")
        self.save(**{scale_id:2})
        self.connector="DP-2"
        doc=self.save(**{scale_id:1.5})
        self.assertEqual({o["match"]["connector"]:o["scale"] for o in doc["outputs"]},
                         {"DP-1":2,"DP-2":1.5})

if __name__=="__main__":
    unittest.main()
