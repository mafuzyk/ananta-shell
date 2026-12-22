"""Pure contract tests for the isolated guest probe scenarios."""
from pathlib import Path
import sys
import unittest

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
