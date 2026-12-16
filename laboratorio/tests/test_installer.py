"""Exercise the installer without invoking a package manager or a real login."""
from contextlib import redirect_stdout
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch, Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import installer as ui
import install_packages as pkgs
import window_preview


def inventory(os_id="aerynos", present=(), blocked=()):
    return pkgs.Inventory(os_id, frozenset(present), frozenset(blocked), frozenset())


class InstallTests(unittest.TestCase):
    def test_package_profiles_are_consistent(self):
        for name, rows in pkgs.BUNDLES.items():
            self.assertEqual(len(rows), len(pkgs.FEATURES))
            inv = inventory(name)
            full = inv.plan(pkgs.FEATURES)
            self.assertEqual(len(full["packages"]), len(set(full["packages"])))
            self.assertIn("quickshell", full["packages"])
            self.assertIn("hyprlock", full["packages"])
            self.assertIn("jay", full["packages"])
            self.assertNotIn("jay", inv.plan(pkgs.DEFAULT)["packages"])
            self.assertNotIn("wf-recorder", inv.plan(())["packages"])
            self.assertEqual(inv.plan((";touch x",))["packages"], inv.plan(())["packages"])
            for item in full["packages"]:
                self.assertRegex(item, r"^[a-zA-Z0-9][\w.+-]*$")
            self.assertFalse(inventory(name, full["packages"]).plan(pkgs.FEATURES)["command"])

    def test_realistic_aerynos_missing_set(self):
        all_pkgs = set(inventory().packages(pkgs.DEFAULT))
        inv = inventory(present=all_pkgs - {"wf-recorder", "brightnessctl"})
        self.assertEqual(inv.plan(pkgs.DEFAULT)["command"],
                         ["moss", "pkg", "add", "wf-recorder", "brightnessctl"])
        self.assertEqual(inv.plan({"capture"})["missing"], ["wf-recorder"])
        self.assertIn("wl-clipboard-rs", all_pkgs)
        self.assertIn("wl-clipboard", inventory("arch").packages(pkgs.DEFAULT))

    def test_missing_essential_prevents_any_package_install(self):
        p = inventory("ubuntu", blocked=["quickshell", "matugen"]).plan(pkgs.DEFAULT)
        self.assertEqual(p["blockers"], ["quickshell"])
        with patch.object(pkgs.subprocess, "run") as run, self.assertRaises(pkgs.InstallError):
            pkgs.run_packages(p)
        run.assert_not_called()
        inv = inventory("fedora", blocked=["hyprland", "hyprlock", "jay"])
        self.assertEqual(inv.plan(pkgs.DEFAULT)["blockers"], ["hyprland", "hyprlock"])

    def test_discovery_is_read_only(self):
        with patch.object(pkgs, "_query", return_value="ii  python3\nii  dbus\nrc  removed\n"):
            self.assertEqual(pkgs.installed("ubuntu"), {"python3", "dbus"})
        with patch.object(pkgs, "_query", return_value="quickshell  0.3.2-1 - Shell\n\npython 3.14\n"):
            self.assertEqual(pkgs.installed("aerynos"), {"python", "quickshell"})
        with patch.object(pkgs, "_query", return_value="quickshell\nrandom\n"):
            self.assertEqual(pkgs._extra_candidates("ubuntu"), {"quickshell"})
        with patch.object(pkgs, "_query") as query:
            self.assertFalse(pkgs._extra_candidates("aerynos"))
            query.assert_not_called()

    def test_ubuntu_held_packages_are_installed_but_removed_or_partial_are_not(self):
        output = ("ii  python3\n"
                  "hi  held-pkg\n"
                  "rc  removed\n"
                  "un  unknown\n"
                  "pn  purged\n"
                  "iU  unpacked\n"
                  "iF  half-configured\n"
                  "ii\n")
        with patch.object(pkgs, "_query", return_value=output):
            self.assertEqual(pkgs.installed("ubuntu"), {"python3", "held-pkg"})

    def test_verify_runtime_reports_optional_missing_without_raising(self):
        statuses = {
            "ffmpeg": "ok", "ffprobe": "missing", "pw-play": "unknown",
            "magick": "missing", "grim": "ok", "wl-copy": "ok", "wf-recorder": "ok",
            "ddcutil": "missing", "brightnessctl": "ok",
            "matugen": "ok", "qrencode": "missing", "curl": "ok",
            "cc": "ok", "pkg-config": "missing", "wayland-scanner": "unknown",
        }
        hypr = {"missingEssential": [],
                "requirements": [{"id": rid, "status": status} for rid, status in statuses.items()]}
        jay = {"missingEssential": [], "requirements": hypr["requirements"]}

        def check(backend="hyprland"):
            return jay if backend == "jay" else hypr

        with patch.object(pkgs.dependencies, "check", side_effect=check) as check_mock:
            warnings = pkgs.verify_runtime({"base", "media", "capture", "display", "desktop", "jay"})
            self.assertEqual(warnings, ["ffprobe", "magick", "ddcutil", "qrencode", "pkg-config"])
            self.assertEqual(pkgs.verify_runtime({"base"}), [])
            self.assertEqual(pkgs.verify_runtime({"media", "display"}), ["ffprobe", "ddcutil"])
            check_mock.assert_any_call()
            check_mock.assert_any_call("jay")

    def test_verify_runtime_raises_only_for_missing_essentials(self):
        hypr = {"missingEssential": [], "requirements": [{"id": "magick", "status": "missing"}]}
        jay = {"missingEssential": ["jay"], "requirements": []}

        def check(backend="hyprland"):
            return jay if backend == "jay" else hypr

        with patch.object(pkgs.dependencies, "check", side_effect=check):
            self.assertEqual(pkgs.verify_runtime({"capture"}), ["magick"])
            with self.assertRaises(pkgs.InstallError) as caught:
                pkgs.verify_runtime({"base", "jay"})
        self.assertIn("jay", str(caught.exception))
        missing_hypr = {"missingEssential": ["qs"],
                        "requirements": [{"id": "magick", "status": "missing"}]}
        with patch.object(pkgs.dependencies, "check", return_value=missing_hypr):
            with self.assertRaises(pkgs.InstallError) as caught:
                pkgs.verify_runtime({"base", "capture"})
        self.assertIn("qs", str(caught.exception))

    def test_window_preview_build_uses_trusted_path(self):
        protocols = Path("/tmp/protocols")
        for trusted, expected in (("/nix/store/trusted/bin:/run/current-system/sw/bin",
                                   "/nix/store/trusted/bin:/run/current-system/sw/bin"),
                                  ("", "/usr/bin:/bin")):
            with self.subTest(trusted=trusted), \
                 tempfile.TemporaryDirectory(prefix="mafu-", dir="/tmp") as tmp:
                runtime = Path(tmp).resolve()
                calls = []

                def fake_run(args, **kwargs):
                    calls.append((args, kwargs))
                    stdout = ""
                    if args[0] == "pkg-config" and "--variable=pkgdatadir" in args:
                        stdout = str(protocols) + "\n"
                    elif args[0] == "pkg-config":
                        stdout = "-I/usr/include\n"
                    elif args[0] == "cc":
                        Path(args[args.index("-o") + 1]).write_text("#!/bin/sh\n", encoding="utf-8")
                    return subprocess.CompletedProcess(args, 0, stdout=stdout, stderr="")

                with patch.object(window_preview.binaries, "trusted_path", return_value=trusted) as trusted_path, \
                     patch.object(window_preview.subprocess, "run", side_effect=fake_run):
                    binary = window_preview.build(runtime)
                trusted_path.assert_called_once_with()
                self.assertTrue(binary.is_file())
                self.assertTrue(calls)
                for args, kwargs in calls:
                    self.assertEqual(kwargs["env"]["PATH"], expected, args[0])
                    self.assertEqual(kwargs["env"]["LC_ALL"], "C")
                    self.assertEqual(kwargs["env"]["TMPDIR"], str(runtime / "jay-miniaturas"))

    def test_package_failure_prevents_local_pin(self):
        with patch.object(pkgs.binaries, "resolve", side_effect=lambda name: "/usr/bin/" + name), \
             patch.object(pkgs.subprocess, "run", return_value=Mock(returncode=4)) as run, \
             patch.object(ui.user_install, "install") as save, \
             self.assertRaises(pkgs.InstallError), redirect_stdout(io.StringIO()):
            ui.perform(inventory(), pkgs.DEFAULT, "instalar")
        self.assertEqual(run.call_args.args[0][:5], ["/usr/bin/sudo", "--", "/usr/bin/moss", "pkg", "add"])
        self.assertNotIn("shell", run.call_args.kwargs)
        save.assert_not_called()

    def test_plan_and_nix_are_dry_runs(self):
        with patch.object(pkgs.Inventory, "scan", return_value=inventory()), \
             patch.object(pkgs, "run_packages") as run, patch.object(ui.user_install, "install") as save:
            buf = io.StringIO()
            with redirect_stdout(buf):
                self.assertEqual(ui.main(["instalar", "--json"]), 0)
            self.assertEqual(json.loads(buf.getvalue())["distribution"], "aerynOS")
            buf = io.StringIO()
            with redirect_stdout(buf):
                self.assertEqual(ui.main(["instalar", "--nix", "--com-jay"]), 0)
            self.assertIn("environment.systemPackages", buf.getvalue())
            self.assertIn("    jay\n", buf.getvalue())
            run.assert_not_called()
            save.assert_not_called()

    def test_unknown_system_never_invents_commands(self):
        for name in ("unknown", "nixos"):
            self.assertFalse(inventory(name).plan(pkgs.DEFAULT)["command"])

    def test_color_contrast(self):
        def lum(name):
            channels = [c / 255 for c in bytes.fromhex(ui.PALETTE[name])]
            values = [c / 12.92 if c <= .04045 else ((c + .055) / 1.055) ** 2.4 for c in channels]
            return sum(c * w for c, w in zip(values, (.2126, .7152, .0722)))
        for bg in ("paper", "panel"):
            for fg in ("ink", "muted", "green", "violet", "rose", "warn"):
                self.assertGreater((lum(fg) + .05) / (lum(bg) + .05), 4.5)
        self.assertGreater((lum("violet") + .05) / (lum("selected") + .05), 4.5)

    def test_dimensions_and_color_fallback(self):
        for w, h in ((36, 10), (42, 13), (43, 15), (58, 22), (68, 22),
                     (79, 24), (80, 19), (80, 25), (108, 27), (156, 60)):
            for inv in (inventory(), inventory("ubuntu", blocked=["quickshell"])):
                for review in (False, True):
                    for color in (False, True):
                        rows, scroll = ui.draw(w, h, inv, pkgs.DEFAULT, 2, review, 0, "Atualizar", color)
                        self.assertLessEqual(len(rows), h, (w, h, review))
                        self.assertEqual(any("\x1b" in row for row in rows), color)
                        plain = [re.sub(r"\x1b\[[0-9;]*m", "", r) for r in rows]
                        self.assertTrue(all(len(r) <= w for r in plain), (w, h, plain))
                        if w >= 42 and review and scroll:
                            self.assertNotIn("I  Atualizar", rows[-1])

    def test_review_requires_separate_confirmation_and_can_go_back(self):
        def interact(keys):
            with patch.object(ui, "_key", side_effect=keys), \
                 patch.object(ui, "terminal") as term, patch.object(os, "get_terminal_size", return_value=(90, 28)), \
                 redirect_stdout(io.StringIO()):
                term.return_value.__enter__.return_value = 9
                return ui.choose(inventory(), pkgs.DEFAULT, "Instalar", False)
        self.assertIsNone(interact(["i", "\r", "\r", "q"]))
        self.assertEqual(interact([" ", "\r", "left", "j", " ", "\r", "i"]),
                         set(pkgs.DEFAULT) - {"media", "capture"})
        self.assertIn("base", interact(["k", " ", "\r", "i"]))
