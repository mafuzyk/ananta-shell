"""Pure contract tests for the isolated guest probe scenarios."""
import ast
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

LAB = Path(__file__).resolve().parents[1]
ROOT = LAB.parent
FIXTURE = LAB / "tests" / "hyprland"
if str(FIXTURE) not in sys.path:
    sys.path.insert(0, str(FIXTURE))

import guest


class GuestProbeContractTests(unittest.TestCase):
    def test_probe_scenarios_have_explicit_windows81_shortcuts_and_default_apps(self):
        scenarios = guest.probe_scenarios()

        self.assertEqual(
            set(scenarios), {"windows81", "shortcuts", "default_apps", "updates"}
        )
        self.assertEqual(
            scenarios["windows81"],
            {
                "lookId": "system:windows81",
                "barTheme": "fluent",
                "settingsTheme": "fluent",
                "verify": "metro",
            },
        )
        self.assertEqual(scenarios["shortcuts"]["safeKinds"], ("action", "app"))
        self.assertEqual(scenarios["default_apps"]["stubTools"], ("xdg-mime", "xdg-settings"))
        self.assertEqual(scenarios["updates"]["gates"], guest.UPDATE_GATES)

    def test_probe_source_applies_the_windows81_profile_and_checks_metro_bar(self):
        source = (FIXTURE / "Probe.qml.in").read_text(encoding="utf-8")

        self.assertIn('name==="windows81" || name==="metro"', source)
        self.assertIn('root.profile.lookId="system:windows81"', source)
        self.assertIn('root.profile.barTheme="fluent"', source)
        self.assertIn('root.profile.settingsTheme="fluent"', source)
        self.assertIn('root.profile.lookId==="system:windows81"', source)
        self.assertIn('p.barTheme==="fluent"', source)
        self.assertIn('p.settingsTheme==="fluent"', source)

    def test_safe_custom_shortcuts_cover_add_edit_remove_without_exec(self):
        action = guest.safe_custom_shortcut("action", "menu")
        app = guest.safe_custom_shortcut("app", "guest-browser.desktop")

        self.assertEqual(action["kind"], "action")
        self.assertEqual(action["target"], "menu")
        self.assertEqual(app["kind"], "app")
        self.assertEqual(app["target"], "guest-browser.desktop")
        self.assertNotIn("exec", action)
        self.assertNotIn("exec", app)

        state = guest.custom_shortcut_lifecycle([action])
        self.assertEqual(state["added"][0], action)
        self.assertEqual(state["edited"][0]["label"], "Guest shortcut edited")
        self.assertEqual(state["removed"], [])
        self.assertEqual(state["persisted"][0]["kind"], "action")

        for kind, target in (("shell", "menu"), ("action", "sh -c evil"), ("app", "../host.desktop")):
            with self.subTest(kind=kind, target=target):
                with self.assertRaises(ValueError):
                    guest.safe_custom_shortcut(kind, target)

    def test_default_apps_use_disposable_stub_contract(self):
        fixture = guest.default_app_fixture("browser", "guest-browser.desktop")

        self.assertEqual(fixture, {"browser": "guest-browser.desktop"})
        for browser in ("guest-browser", "guest-browser.desktop"):
            with self.subTest(browser=browser):
                self.assertTrue(guest.default_app_persisted(
                    {"defaultApps": {"browser": browser}}, fixture))
        for shell in ({}, {"defaultApps": {}}, {"defaultApps": {"browser": "other"}}):
            with self.subTest(shell=shell):
                self.assertFalse(guest.default_app_persisted(shell, fixture))
        self.assertFalse(guest.default_app_persisted(
            {"defaultApps": {"browser": "guest-browser"}}, {"browser": "guest-browser"}))
        self.assertEqual(guest.XDG_STUBS, ("xdg-mime", "xdg-settings"))
        self.assertTrue(guest.default_apps_use_stubs(guest.XDG_STUBS))
        self.assertFalse(guest.default_apps_use_stubs(("xdg-mime", "/usr/bin/xdg-settings")))

        probe_source = (FIXTURE / "Probe.qml.in").read_text(encoding="utf-8")
        self.assertIn(
            'defaultAppSelected:["guest-browser","guest-browser.desktop"].includes(p.defaultApps?.browser)',
            probe_source,
        )
        guest_source = (FIXTURE / "guest.py").read_text(encoding="utf-8")
        self.assertIn('xdg_file = ROOT/"state/xdg-defaults.json"', guest_source)
        self.assertIn(
            'json.loads(xdg_file.read_text()).get("browser") ==\n          "guest-browser.desktop"',
            guest_source,
        )

    def test_generated_xdg_stubs_query_set_and_persist_without_host_state(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "state").mkdir()
            with patch.object(guest, "ROOT", root):
                stub_dir, shim = guest._write_guest_xdg_stubs()

            env = dict(os.environ, ANANTA_XDG_STUB_DIR=str(stub_dir))

            def call(name, *args):
                return subprocess.run(
                    [str(stub_dir / name), *args], text=True,
                    capture_output=True, env=env, check=True,
                ).stdout.strip()

            self.assertEqual(call("xdg-mime", "query", "default", "text/html"), "")
            call("xdg-mime", "default", "guest-browser.desktop", "text/html")
            self.assertEqual(
                call("xdg-mime", "query", "default", "text/html"),
                "guest-browser.desktop",
            )
            self.assertEqual(
                call("xdg-settings", "get", "default-web-browser"),
                "guest-browser.desktop",
            )
            call("xdg-settings", "set", "default-web-browser", "guest-browser.desktop")
            self.assertEqual(
                call("xdg-settings", "get", "default-web-browser"),
                "guest-browser.desktop",
            )
            self.assertEqual(
                json.loads((root / "state/xdg-defaults.json").read_text()),
                {"browser": "guest-browser.desktop"},
            )

            failing_stub = stub_dir / "xdg-mime"
            failing_stub.write_text("#!/usr/bin/python3\nraise SystemExit(7)\n")
            failing_stub.chmod(0o700)
            result = subprocess.run(
                [str(shim), "-B", "/guest/default_apps.py", '{"op":"read"}'],
                text=True, capture_output=True, env=env, check=False,
            )
            self.assertEqual(result.returncode, 7)

    def test_guest_flow_keeps_ui_alive_and_restores_material_theme(self):
        source = (FIXTURE / "guest.py").read_text(encoding="utf-8")
        tree = ast.parse(source)
        validate = next(
            node for node in tree.body
            if isinstance(node, ast.FunctionDef) and node.name == "validate"
        )
        calls = [node for node in ast.walk(validate) if isinstance(node, ast.Call)]
        new_scenarios = next(
            node.lineno for node in calls
            if isinstance(node.func, ast.Name) and node.func.id == "new_guest_scenarios"
        )
        quit_ui = next(
            node.lineno for node in calls
            if isinstance(node.func, ast.Name) and node.func.id == "ipc"
            and len(node.args) >= 4 and isinstance(node.args[3], ast.Constant)
            and node.args[3].value == "quit-ui"
        )
        check_logs = [
            node.lineno for node in calls
            if isinstance(node.func, ast.Name) and node.func.id == "check_log"
        ]
        self.assertLess(new_scenarios, quit_ui)
        self.assertTrue(any(new_scenarios < line < quit_ui for line in check_logs))
        scenario_call = next(
            node for node in calls
            if isinstance(node.func, ast.Name) and node.func.id == "new_guest_scenarios"
        )
        self.assertEqual(
            [arg.id for arg in scenario_call.args if isinstance(arg, ast.Name)],
            ["shell", "wait", "step"],
        )

        new_guest = next(
            node for node in tree.body
            if isinstance(node, ast.FunctionDef) and node.name == "new_guest_scenarios"
        )
        new_guest_calls = [node for node in ast.walk(new_guest) if isinstance(node, ast.Call)]
        restore_line = next(
            node.lineno for node in new_guest_calls
            if isinstance(node.func, ast.Name) and node.func.id == "restore_guest_theme"
        )
        gear_line = next(
            node.lineno for node in new_guest_calls
            if isinstance(node.func, ast.Name) and node.func.id == "step"
            and node.args and isinstance(node.args[0], ast.Constant)
            and node.args[0].value == "gear"
        )
        self.assertLess(restore_line, gear_line)
        until_calls = [
            node for node in new_guest_calls
            if isinstance(node.func, ast.Name) and node.func.id == "until"
        ]
        self.assertTrue(until_calls)
        self.assertTrue(all(isinstance(node.args[1], ast.Name)
                            and node.args[1].id == "shell_proc" for node in until_calls))
        profile_until = next(
            node for node in until_calls
            if isinstance(node.args[0], ast.Constant)
            and node.args[0].value == "app padrão persistido em shell.json"
        )
        profile_read = next(
            node for node in ast.walk(new_guest)
            if isinstance(node, ast.Assign)
            and any(isinstance(target, ast.Name) and target.id == "profile_state"
                    for target in node.targets)
        )
        self.assertLess(profile_until.lineno, profile_read.lineno)

        restore = next(
            node for node in tree.body
            if isinstance(node, ast.FunctionDef) and node.name == "restore_guest_theme"
        )
        self.assertEqual(
            restore.body[0].value.func.id, "step"
        )
        self.assertEqual(restore.body[0].value.args[0].value, "guest-safe-theme")
        self.assertEqual(restore.body[1].value.func.id, "wait")
        self.assertEqual(
            {keyword.arg: keyword.value.value for keyword in restore.body[1].value.keywords},
            {"lookId": "lilas", "barTheme": "material", "settingsTheme": "material", "metro": False},
        )

        probe = (FIXTURE / "Probe.qml.in").read_text(encoding="utf-8")
        safe_theme = probe.split('if (name==="guest-safe-theme") {', 1)[1].split("}", 1)[0]
        self.assertIn('root.profile.lookId="lilas"', safe_theme)
        self.assertIn('root.profile.barTheme="material"', safe_theme)
        self.assertIn('root.profile.settingsTheme="material"', safe_theme)

        for loop in (
            node for node in ast.walk(validate)
            if isinstance(node, ast.For)
            and isinstance(node.iter, ast.Tuple)
            and any(isinstance(item, ast.Name) and item.id == "WINDOWS81_LOOK"
                    for item in node.iter.elts)
        ):
            siblings = next(
                value for parent in ast.walk(validate)
                for field, value in ast.iter_fields(parent)
                if field == "body" and isinstance(value, list) and loop in value
            )
            self.assertEqual(
                siblings[siblings.index(loop) + 1].value.func.id, "restore_guest_theme"
            )

    def test_default_apps_probe_selects_offscreen_group_programmatically(self):
        probe = (FIXTURE / "Probe.qml.in").read_text(encoding="utf-8")
        branch = probe.split('if (name==="default-apps") {', 1)[1].split("}", 1)[0]
        self.assertIn('editor.selectGroup("apps")', branch)
        self.assertNotIn('root.hit(root.probeButton(lab,"native-group-apps"))', branch)

    def test_update_gate_blocks_guest_markers_before_external_work(self):
        self.assertEqual(guest.update_gate({}), None)
        for marker in guest.UPDATE_GATES:
            with self.subTest(marker=marker):
                self.assertEqual(guest.update_gate({marker: ""}), marker)
                self.assertEqual(guest.update_gate({marker: "1"}), marker)
        probe_source = (FIXTURE / "Probe.qml.in").read_text(encoding="utf-8")
        self.assertIn(
            '["MAFU_NESTED", "ANANTA_GUEST", "WAYLAND_SOCKET"].some(key => Quickshell.env(key) !== undefined)',
            probe_source,
        )
        self.assertNotIn("!!Quickshell.env", probe_source)
        guest_source = (FIXTURE / "guest.py").read_text(encoding="utf-8")
        for marker in guest.UPDATE_GATES:
            self.assertIn(marker, guest_source)
        self.assertIn("update_gate", guest_source)


if __name__ == "__main__":
    unittest.main()
