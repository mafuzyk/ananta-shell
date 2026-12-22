import unittest

import recovery


class RecoveryPlanTests(unittest.TestCase):
    def plan(self, **overrides):
        state = {
            "pending": False,
            "installed": True,
            "previous": "",
            "currentVersionOk": True,
            "pin": "",
            "pinMatch": True,
            "compositorMode": "systemd",
            "configRepairable": False,
            "profileUndoAvailable": False,
        }
        state.update(overrides)
        return recovery.plan(state)

    def test_healthy_install_has_no_recovery_actions(self):
        report = self.plan()

        self.assertEqual(report["safeMode"], "healthy")
        self.assertTrue(all(not step["available"] for step in report["steps"].values()))
        self.assertTrue(report["summary"])

    def test_interrupted_journal_only_offers_finish(self):
        report = self.plan(pending=True, previous="b" * 64, configRepairable=True)

        self.assertTrue(report["steps"]["finish"]["available"])
        self.assertFalse(report["steps"]["rollback"]["available"])
        self.assertFalse(report["steps"]["repair"]["available"])

    def test_malformed_interrupted_journal_cannot_be_finished(self):
        report = self.plan(pending=True, journalValid=False)

        self.assertFalse(report["steps"]["finish"]["available"])
        self.assertIn("inválido", report["steps"]["finish"]["reason"].lower())

    def test_pending_safe_mode_follows_journal_validity_not_installation(self):
        initial_install = self.plan(pending=True, installed=False, journalValid=True)
        invalid_journal = self.plan(pending=True, installed=True, journalValid=False)
        invalid_with_profile = self.plan(
            pending=True, installed=True, journalValid=False, profileUndoAvailable=True
        )

        self.assertEqual(initial_install["safeMode"], "repair")
        self.assertEqual(invalid_journal["safeMode"], "reinstall")
        self.assertEqual(invalid_with_profile["safeMode"], "editor")

    def test_broken_current_release_offers_rollback_only_with_previous_release(self):
        rollback = self.plan(currentVersionOk=False, previous="b" * 64)
        reinstall = self.plan(currentVersionOk=False)

        self.assertEqual(rollback["safeMode"], "rollback")
        self.assertTrue(rollback["steps"]["rollback"]["available"])
        self.assertFalse(rollback["steps"]["repair"]["available"])
        self.assertEqual(reinstall["safeMode"], "reinstall")
        self.assertFalse(reinstall["steps"]["rollback"]["available"])

    def test_repair_requires_repairable_config_and_valid_current_release(self):
        repair = self.plan(configRepairable=True, compositorMode="hyprland.conf")
        broken = self.plan(configRepairable=True, currentVersionOk=False, previous="b" * 64)
        end4 = self.plan(configRepairable=True, compositorMode="end4")
        portable_end4 = self.plan(
            compositorMode="end4", portableRepairable=["niri"]
        )

        self.assertEqual(repair["safeMode"], "repair")
        self.assertTrue(repair["steps"]["repair"]["available"])
        self.assertFalse(broken["steps"]["repair"]["available"])
        self.assertFalse(end4["steps"]["repair"]["available"])
        self.assertTrue(portable_end4["steps"]["repair"]["available"])

    def test_stale_pin_is_repairable_and_profile_undo_selects_editor(self):
        stale_pin = self.plan(pin="a" * 64, pinMatch=False)
        profile = self.plan(installed=False, profileUndoAvailable=True)

        self.assertTrue(stale_pin["steps"]["repair"]["available"])
        self.assertEqual(profile["safeMode"], "editor")
        self.assertTrue(profile["steps"]["profile"]["available"])

    def test_every_step_has_availability_and_explanation(self):
        report = self.plan(
            pending=True,
            installed=False,
            profileUndoAvailable=False,
        )

        self.assertEqual(set(report["steps"]), {"finish", "rollback", "repair", "profile"})
        for step in report["steps"].values():
            self.assertIs(type(step["available"]), bool)
            self.assertIsInstance(step["reason"], str)
            self.assertTrue(step["reason"])


if __name__ == "__main__":
    unittest.main()
