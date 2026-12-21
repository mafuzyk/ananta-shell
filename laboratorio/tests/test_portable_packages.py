"""Unit tests for multi-compositor package selection and dependency handling."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
LAB = HERE.parent
if str(LAB) not in sys.path:
    sys.path.insert(0, str(LAB))

import install_packages as pkgs
import installer


DISTROS = ("aerynos", "arch", "fedora", "ubuntu", "nixos")
COMPOSITOR_BINS = {
    "hyprland": "hyprland",
    "niri": "niri",
    "mangowc": "mango",
    "labwc": "labwc",
}
HYPRLAND_ONLY = {"hyprland", "hyprlock", "xdg-desktop-portal-hyprland"}


class PortablePackagesTests(unittest.TestCase):
    def _inv(self, os_id, present=(), unavailable=(), programs=()):
        return pkgs.Inventory(
            os_id,
            frozenset(present),
            frozenset(unavailable),
            frozenset(programs),
            detection="id",
        )

    def test_supported_compositors_and_metadata(self):
        for name in ("hyprland", "niri", "mangowc", "labwc"):
            self.assertIn(name, pkgs.SUPPORTED_COMPOSITORS)
            self.assertEqual(pkgs.COMPOSITORS[name]["status"], "supported")
        self.assertEqual(pkgs.DEFAULT_COMPOSITOR, "hyprland")

    def test_matrix_packages_portal_lock_xwayland_and_exclusions(self):
        for os_id in DISTROS:
            for compositor in ("hyprland", "niri", "mangowc", "labwc"):
                with self.subTest(os_id=os_id, compositor=compositor):
                    inv = self._inv(os_id)
                    plan = inv.plan(pkgs.FEATURES, compositor=compositor)
                    selected = set(plan["packages"])
                    self.assertEqual(plan["compositor"], compositor)
                    self.assertEqual(len(plan["packages"]), len(selected))

                    if compositor == "hyprland":
                        self.assertIn("hyprlock", selected)
                        self.assertIn("xdg-desktop-portal-hyprland", selected)
                    else:
                        self.assertTrue(selected.isdisjoint(HYPRLAND_ONLY))
                        self.assertIn("swaylock", selected)
                        if compositor == "niri":
                            self.assertIn("xdg-desktop-portal-gnome", selected)
                            self.assertIn("xwayland-satellite", selected)
                        else:
                            self.assertIn("xdg-desktop-portal-wlr", selected)
                            self.assertIn("slurp", selected)
                        self.assertIn("foot", selected)
                        if os_id == "arch":
                            self.assertIn("xorg-xwayland", selected)
                        elif os_id == "fedora":
                            self.assertIn("xorg-x11-server-Xwayland", selected)
                        else:
                            self.assertIn("xwayland", selected)

                        if compositor == "mangowc":
                            expected_bin = "mango" if os_id in ("fedora", "nixos") else "mangowm"
                            self.assertIn(expected_bin, selected)
                        else:
                            self.assertIn(COMPOSITOR_BINS[compositor], selected)

    def test_compositor_none_and_invalid_rejected(self):
        inv = self._inv("arch")
        plan = inv.plan(pkgs.FEATURES, compositor="none")
        self.assertEqual(plan["compositor"], "none")
        self.assertTrue(set(plan["packages"]).isdisjoint(HYPRLAND_ONLY))

        for bad in ("sway", "river", ""):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    inv.packages(pkgs.FEATURES, compositor=bad)

    def test_blockers_for_missing_base_compositor_packages(self):
        inv = self._inv("ubuntu", unavailable={"niri", "xwayland-satellite"})
        plan = inv.plan(pkgs.DEFAULT, compositor="niri")
        self.assertIn("niri", plan["blockers"])
        self.assertIn("xwayland-satellite", plan["blockers"])
        with self.assertRaises(pkgs.InstallError):
            pkgs.run_packages(plan)

    def test_gaps_preserved_and_providers_map_binaries(self):
        self.assertEqual(
            pkgs.GAPS,
            {
                "ubuntu": {"quickshell", "matugen", "xdg-desktop-portal-hyprland", "libpam-kwallet5"},
                "fedora": {"hyprland", "hyprlock", "xdg-desktop-portal-hyprland"},
            },
        )
        for pkg_name, exe_name in (
            ("niri", "niri"),
            ("mangowm", "mango"),
            ("mango", "mango"),
            ("labwc", "labwc"),
            ("swaylock", "swaylock"),
        ):
            self.assertEqual(pkgs.PROVIDERS[pkg_name], exe_name)

    def test_scan_and_verify_runtime_forward_compositor(self):
        fake_report = {"missingEssential": [], "requirements": [{"id": "niri", "status": "ok"}]}
        with patch.object(pkgs, "detect_distro", return_value=("arch", "id")), \
             patch.object(pkgs, "installed", return_value=set()), \
             patch.object(pkgs, "_extra_candidates", return_value=set()), \
             patch.object(pkgs.dependencies, "check", return_value=fake_report) as check_mock:
            inv = pkgs.Inventory.scan(compositor="niri")
            self.assertIn("niri", inv.present)
            check_mock.assert_called_once_with("niri")

        with patch.object(pkgs.dependencies, "check", return_value=fake_report) as check_mock:
            self.assertEqual(pkgs.verify_runtime({"base"}), [])
            check_mock.assert_called_with()
            self.assertEqual(pkgs.verify_runtime({"base"}, compositor="labwc"), [])
            check_mock.assert_called_with("labwc")

    def test_repository_hints_and_installer_nix_module(self):
        hints = pkgs.repository_hints("fedora", ["mango"], ["mango"], compositor="mangowc")
        self.assertTrue(hints)
        module = installer.nix_module({"base"}, compositor="niri")
        self.assertIn("niri", module)
        self.assertNotIn("hyprland", module)


if __name__ == "__main__":
    unittest.main()
