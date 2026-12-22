import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import guest_matrix


ROOT = Path(__file__).resolve().parents[2]
BACKENDS = ("hyprland", "niri", "mangowc", "labwc")


def complete_availability():
    return {**dict.fromkeys(BACKENDS, True), "prefix": True, "display": True,
            "network": True}


class GuestMatrixTests(unittest.TestCase):
    def test_plan_has_one_deterministic_row_for_each_backend_and_scenario(self):
        rows = guest_matrix.plan(complete_availability(), {})

        self.assertEqual(guest_matrix.BACKENDS, BACKENDS)
        self.assertEqual(guest_matrix.SCENARIOS,
                         ("metro", "shortcuts", "default_apps", "updates", "stability"))
        self.assertEqual(len(rows), 20)
        self.assertEqual(
            [(row["backend"], row["scenario"]) for row in rows],
            [(backend, scenario) for backend in BACKENDS
             for scenario in guest_matrix.SCENARIOS],
        )
        self.assertEqual(rows, guest_matrix.plan(complete_availability(), {}))
        self.assertTrue(all(row["status"] == "ok" and row["reason"] == ""
                            for row in rows))

    def test_missing_backend_binary_is_reported_for_all_its_scenarios(self):
        available = complete_availability()
        available["niri"] = False

        rows = guest_matrix.plan(available, {})

        niri_rows = [row for row in rows if row["backend"] == "niri"]
        self.assertEqual(len(niri_rows), len(guest_matrix.SCENARIOS))
        self.assertTrue(all(row["status"] == "unavailable" and row["reason"] == "binary"
                            for row in niri_rows))
        self.assertTrue(all(row["status"] == "ok" for row in rows
                            if row["backend"] != "niri"))

    def test_empty_environment_reports_binary_unavailable_without_dropping_rows(self):
        rows = guest_matrix.plan({}, {})

        self.assertEqual(len(rows), 20)
        self.assertTrue(all(row["status"] == "unavailable" and row["reason"] == "binary"
                            for row in rows))

    def test_missing_prefix_guest_display_and_network_have_explicit_reasons(self):
        no_prefix = complete_availability()
        no_prefix["prefix"] = False
        self.assertTrue(all(row["reason"] == "prefix"
                            for row in guest_matrix.plan(no_prefix, {})))

        no_guest_display = complete_availability()
        no_guest_display["display"] = False
        rows = guest_matrix.plan(no_guest_display, {})
        self.assertTrue(all(row["reason"] == "guest" for row in rows
                            if row["scenario"] in ("metro", "shortcuts", "default_apps", "stability")))
        self.assertTrue(all(row["status"] == "ok" for row in rows
                            if row["scenario"] == "updates"))

        no_network = complete_availability()
        no_network["network"] = False
        rows = guest_matrix.plan(no_network, {})
        self.assertTrue(all(row["status"] == "unavailable" and row["reason"] == "network"
                            for row in rows if row["scenario"] == "updates"))
        self.assertTrue(all(row["status"] == "ok" for row in rows
                            if row["scenario"] != "updates"))

    def test_update_gate_is_unavailable_in_guest_environment(self):
        for key in ("MAFU_NESTED", "ANANTA_GUEST", "WAYLAND_SOCKET"):
            with self.subTest(key=key):
                rows = guest_matrix.plan(complete_availability(), {key: ""})
                updates = [row for row in rows if row["scenario"] == "updates"]
                self.assertTrue(all(row["status"] == "unavailable" and row["reason"] == "guest"
                                    for row in updates))
                self.assertTrue(all(row["status"] == "ok" for row in rows
                                    if row["scenario"] != "updates"))

    def test_summary_counts_and_preserves_every_state(self):
        rows = guest_matrix.plan(complete_availability(), {"ANANTA_GUEST": "1"})

        report = guest_matrix.summary(rows)

        self.assertEqual(report["total"], 20)
        self.assertEqual(report["counts"], {"ok": 16, "unavailable": 4})
        self.assertEqual(report["states"], rows)

    def test_cli_matrix_only_plans_when_prefix_is_absent(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            bin_dir = root / "bin"
            bin_dir.mkdir()
            for name in ("Hyprland", "niri", "mangowc", "labwc"):
                binary = bin_dir / name
                binary.write_text("#!/bin/sh\nexit 99\n")
                binary.chmod(0o700)
            home = root / "home"
            home.mkdir()
            result = subprocess.run(
                [sys.executable, str(ROOT / "testar-portabilidade.py"), "contrato", "--matrix"],
                capture_output=True, text=True, check=False,
                env={"PATH": str(bin_dir), "HOME": str(home),
                     "XDG_CONFIG_HOME": str(home / "config"),
                     "XDG_DATA_HOME": str(home / "data"),
                     "XDG_STATE_HOME": str(home / "state")},
            )

        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(len(report["rows"]), 20)
        self.assertTrue(all(row["status"] == "unavailable" and row["reason"] == "prefix"
                            for row in report["rows"]))
        self.assertEqual(report["summary"]["total"], 20)


if __name__ == "__main__":
    unittest.main()
