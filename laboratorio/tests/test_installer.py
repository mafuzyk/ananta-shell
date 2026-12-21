"""Exercise the installer without invoking a package manager or a real login."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import re
from string import Formatter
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

    def test_daily_desktop_dependencies_across_distros(self):
        expected = {
            "aerynos": {
                "xdg-desktop-portal", "xdg-desktop-portal-hyprland",
                "xdg-desktop-portal-gtk", "xdg-user-dirs",
                "kf6-kwallet", "kwallet-pam", "polkit-kde-agent",
            },
            "arch": {
                "xdg-desktop-portal", "xdg-desktop-portal-hyprland",
                "xdg-desktop-portal-gtk", "xdg-user-dirs",
                "kwallet", "kwallet-pam", "polkit-kde-agent",
            },
            "fedora": {
                "xdg-desktop-portal", "xdg-desktop-portal-hyprland",
                "xdg-desktop-portal-gtk", "xdg-user-dirs",
                "kf6-kwallet", "pam-kwallet", "polkit-kde",
            },
            "ubuntu": {
                "xdg-desktop-portal", "xdg-desktop-portal-hyprland",
                "xdg-desktop-portal-gtk", "xdg-user-dirs",
                "polkit-kde-agent-1", "libpam-kwallet5",
            },
            "nixos": {
                "xdg-desktop-portal", "xdg-desktop-portal-hyprland",
                "xdg-desktop-portal-gtk", "xdg-user-dirs",
                "kdePackages.kwallet", "kdePackages.kwallet-pam",
                "kdePackages.polkit-kde-agent-1",
            },
        }
        for distro, packages in expected.items():
            with self.subTest(distro=distro):
                rows = pkgs.BUNDLES[distro]
                self.assertEqual(len(rows), 6)
                for row in rows:
                    names = row.split()
                    self.assertEqual(len(names), len(set(names)), names)
                plan = inventory(distro).plan(pkgs.DEFAULT)["packages"]
                self.assertEqual(len(plan), len(set(plan)))
                for package in packages:
                    self.assertIn(package, plan)
        self.assertEqual(
            pkgs.GAPS,
            {
                "ubuntu": {"quickshell", "matugen", "jay",
                           "xdg-desktop-portal-hyprland", "libpam-kwallet5"},
                "fedora": {"hyprland", "hyprlock", "jay",
                           "xdg-desktop-portal-hyprland"},
                "arch": {"jay"},
            },
        )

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
        for language in ("en", "pt"):
            with self.subTest(language=language), patch.object(ui.i18n, "language", language):
                self.check_layout(" F2 Português  " if language == "en" else " F2 English  ")

    def check_layout(self, switch):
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
                        if w >= 42:
                            self.assertTrue(any(r.endswith(switch) for r in plain), (w, h, plain))
                        if review and scroll:
                            self.assertNotIn("I  " + ui.tr("Atualizar"), rows[-1])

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


class InstallerLanguageTests(unittest.TestCase):
    def setUp(self):
        self.inventory = inventory("arch")
        scan = patch.object(pkgs.Inventory, "scan", return_value=self.inventory)
        scan.start()
        self.addCleanup(scan.stop)
        self.empty = tempfile.TemporaryDirectory()
        self.addCleanup(self.empty.cleanup)
        env = patch.dict(os.environ, {"HOME": self.empty.name, "LC_ALL": "C.UTF-8"}, clear=True)
        env.start()
        self.addCleanup(env.stop)

    def output(self, *argv, command="instalar"):
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(ui.main([command, *argv]), 0)
        return out.getvalue()

    def test_locale_precedence_and_explicit_overrides(self):
        cases = [
            ({}, "Selected features"),
            ({"LANG": "pt_BR.UTF-8"}, "Recursos selecionados"),
            ({"LANG": "pt_PT", "LANGUAGE": "en_GB:pt"}, "Selected features"),
            ({"LANGUAGE": "en", "LC_MESSAGES": "pt-BR"}, "Recursos selecionados"),
            ({"LC_ALL": "en_US.UTF-8", "LC_MESSAGES": "pt"}, "Selected features"),
            ({"LANG": "fr_FR"}, "Selected features"),
        ]
        for env, expected in cases:
            with self.subTest(env=env), patch.dict(os.environ, dict(env, HOME=self.empty.name), clear=True):
                self.assertIn(expected, self.output("--plan"))
                self.assertIn("Selected features", self.output("--plano", "--lang", "en"))
                self.assertIn("Recursos selecionados", self.output("--idioma=pt-BR", "--plan"))
                self.assertIn(expected, self.output("--lang=auto", "--plan"))

    def test_jay_option_is_deprecated_and_excluded_from_default(self):
        self.assertNotIn("jay", pkgs.DEFAULT)
        title, detail = pkgs.FEATURES["jay"]
        self.assertIn("legado", title)
        self.assertIn("descontinuado", detail)
        self.assertEqual(ui.i18n.EN[title], "Jay preview (legacy)")
        self.assertEqual(
            ui.i18n.EN[detail],
            "Deprecated and scheduled for removal; Hyprland is the supported desktop.",
        )
        with patch.object(pkgs, "run_packages") as run, patch.object(ui.user_install, "install") as save:
            for output in ("--json", "--nix"):
                en_out, en_err = io.StringIO(), io.StringIO()
                pt_out, pt_err = io.StringIO(), io.StringIO()
                with redirect_stdout(en_out), redirect_stderr(en_err):
                    self.assertEqual(ui.main(["instalar", "--lang=en", "--minimal", "--with-jay", output]), 0)
                with redirect_stdout(pt_out), redirect_stderr(pt_err):
                    self.assertEqual(ui.main(["instalar", "--idioma", "pt", "--minimo", "--com-jay", output]), 0)
                self.assertEqual(en_out.getvalue(), pt_out.getvalue())
                self.assertIn("Warning: Jay support is deprecated", en_err.getvalue())
                self.assertIn("Aviso: o suporte ao Jay está descontinuado", pt_err.getvalue())
                self.assertNotIn("Jay support is deprecated", en_out.getvalue())
                self.assertNotIn("suporte ao Jay está descontinuado", pt_out.getvalue())
                if output == "--json":
                    self.assertEqual(json.loads(en_out.getvalue())["features"], ["base", "jay"])
            run.assert_not_called()
            save.assert_not_called()

    def test_aliases_keep_json_commands_and_nix_output_identical(self):
        with patch.object(pkgs, "run_packages") as run, patch.object(ui.user_install, "install") as save:
            for output in ("--json", "--nix"):
                en = self.output("--lang=en", "--minimal", "--with-jay", "--no-color", output)
                pt = self.output("--idioma", "pt", "--minimo", "--com-jay", "--sem-cor", output)
                self.assertEqual(en, pt)
                if output == "--json":
                    self.assertEqual(json.loads(en)["features"], ["base", "jay"])
            run.assert_not_called()
            save.assert_not_called()

    def test_help_in_both_languages_even_after_help_flag(self):
        for command in ("instalar", "install"):
            for code, title, flag in (("en", "Install Ananta", "--plan"), ("pt", "Instala a Ananta", "--plano")):
                out = io.StringIO()
                with self.assertRaises(SystemExit) as result, redirect_stdout(out):
                    ui.main([command, "--help", "--lang", code])
                self.assertEqual(result.exception.code, 0)
                self.assertIn(title, out.getvalue())
                self.assertIn(flag, out.getvalue())
                self.assertIn("--plan", out.getvalue())
                self.assertIn("./install", out.getvalue())
                self.assertIn("update", out.getvalue())
                self.assertIn("F2", out.getvalue())
                self.assertIn("options:" if code == "en" else "opções:", out.getvalue())
                self.assertTrue(out.getvalue().startswith("usage:" if code == "en" else "uso:"))

    def test_english_commands_match_portuguese_aliases(self):
        with patch.object(pkgs, "run_packages") as run, patch.object(ui.user_install, "install") as save:
            for output in ("--json", "--nix"):
                en = self.output("--lang=en", "--minimal", "--with-jay", "--no-color", output,
                                 command="install")
                pt = self.output("--idioma", "pt", "--minimo", "--com-jay", "--sem-cor", output,
                                 command="instalar")
                self.assertEqual(en, pt)
                if output == "--json":
                    self.assertEqual(json.loads(en)["features"], ["base", "jay"])
            self.assertEqual(self.output("--lang=en", "--nix", command="update"),
                             self.output("--idioma", "pt", "--nix", command="atualizar"))
            run.assert_not_called()
            save.assert_not_called()

    def test_invalid_language_stops_before_any_changes(self):
        previous = ui.i18n.language
        with patch.object(pkgs.Inventory, "scan") as scan, patch.object(ui.user_install, "install") as save:
            for bad in ("fr", "pt-", "en-garbage", "en:pt", ""):
                err = io.StringIO()
                with self.subTest(bad=bad), self.assertRaises(SystemExit) as result, redirect_stderr(err):
                    ui.main(["instalar", "--yes", "--lang=" + bad])
                self.assertEqual(result.exception.code, 2)
                self.assertIn("Choose en, pt or auto.", err.getvalue())
            scan.assert_not_called()
            save.assert_not_called()
        self.assertEqual(ui.i18n.language, previous)

    def test_parser_errors_follow_the_selected_language(self):
        cases = (
            (["--plan", "--json"], "não pode ser usada com", "not allowed with", "--plan", "--json"),
            (["--source"], "exige um valor", "expected one argument", "--source"),
            (["--plan=yes"], "não aceita valor", "ignored explicit argument", "--plan"),
            (["--unknown"], "Argumentos não reconhecidos", "unrecognized arguments", "--unknown"),
            (["--local", "--minimal"], "não altera os pacotes", "cannot change system packages", "--local"),
            (["--lang"], "exige um valor", "expected one argument", "--lang"),
            (["--idioma=fr"], "Escolha en, pt ou auto.", "Choose en, pt or auto.", "--idioma"),
        )
        before = ui.i18n.language
        with patch.object(pkgs.Inventory, "scan") as scan, patch.object(ui.user_install, "install") as save:
            for option, locale, usage, prefix in (
                (["--idioma", "pt"], "C.UTF-8", "uso:", "erro:"),
                (["--lang=en"], "pt_BR.UTF-8", "usage:", "error:"),
            ):
                for argv, pt, en, *flags in cases:
                    with self.subTest(option=option, argv=argv), patch.dict(os.environ, LC_ALL=locale):
                        err = io.StringIO()
                        with self.assertRaises(SystemExit) as result, redirect_stderr(err):
                            ui.main(["instalar", *option, *argv])
                        self.assertEqual(result.exception.code, 2)
                        self.assertTrue(err.getvalue().startswith(usage), err.getvalue())
                        line = err.getvalue().splitlines()[-1]
                        self.assertTrue(line.startswith("./install: " + prefix), line)
                        self.assertIn(pt if prefix == "erro:" else en, line)
                        for flag in flags:
                            self.assertIn(flag, line)
                        self.assertEqual(ui.i18n.language, before)
            scan.assert_not_called()
            save.assert_not_called()

    def test_catalog_covers_features_and_preserves_format_fields(self):
        def fields(text):
            return sorted(key for _, key, _, _ in Formatter().parse(text) if key is not None)

        for title, detail in pkgs.FEATURES.values():
            self.assertIn(title, ui.i18n.EN)
            self.assertIn(detail, ui.i18n.EN)
        for source, english in ui.i18n.EN.items():
            self.assertEqual(fields(source), fields(english), source)

    def test_progress_and_warnings(self):
        with patch.object(pkgs, "run_packages") as packages, \
             patch.object(pkgs, "verify_runtime", return_value=["grim"]), \
             patch.object(ui.user_install, "install", return_value="ok") as install, \
             patch.object(ui.user_install, "configure_session") as configure, \
             patch.object(ui.daily_install, "has_end4_startup", return_value=False):
            out = self.output("--lang", "en", "--yes", "--no-autostart",
                              "--source", self.empty.name)
        packages.assert_called_once_with(self.inventory.plan(pkgs.DEFAULT))
        self.assertEqual(install.call_args.kwargs["source"], Path(self.empty.name))
        configure.assert_not_called()
        for part in ("1/3", "2/3", "3/3", "System packages", "Checking dependencies",
                     "Creating shortcuts", "grim", "ananta-hyprland start"):
            self.assertIn(part, out)
        self.assertNotIn("end4-pC", out)
        self.assertNotIn("ananta-hyprland check", out)
        self.assertNotIn("instalação", out)

        with patch.object(pkgs, "run_packages"), \
             patch.object(pkgs, "verify_runtime", return_value=[]), \
             patch.object(ui.user_install, "install", return_value="ok"), \
             patch.object(ui.user_install, "configure_session") as configure, \
             patch.object(ui.daily_install, "has_end4_startup", return_value=True):
            end4_out = self.output("--lang", "en", "--yes", "--no-autostart",
                                   "--source", self.empty.name)
        configure.assert_not_called()
        self.assertIn("end4-pC", end4_out)
        self.assertIn("ananta-hyprland check", end4_out)

    def test_default_yes_configures_hyprland_session(self):
        with patch.object(pkgs, "run_packages") as packages, \
             patch.object(pkgs, "verify_runtime", return_value=[]), \
             patch.object(ui.user_install, "install", return_value="ok") as install, \
             patch.object(ui.user_install, "configure_session",
                          return_value="Sessão configurada") as configure:
            out = self.output("--lang", "en", "--yes", "--source", self.empty.name)
        packages.assert_called_once_with(self.inventory.plan(pkgs.DEFAULT))
        install.assert_called_once()
        configure.assert_called_once_with(os.environ)
        for part in ("1/4", "2/4", "3/4", "4/4", "Configuring Hyprland session",
                     "Sessão configurada",
                     "Log in to the Hyprland session to use Ananta"):
            self.assertIn(part, out)

    def test_english_plan_describes_automatic_autostart(self):
        out = self.output("--lang=en", "--plan")
        self.assertIn(
            "Configures Hyprland autostart (use --no-autostart to skip); "
            "your current session is unchanged.",
            out,
        )

    def test_english_plan_and_errors(self):
        with patch.object(pkgs.Inventory, "scan", return_value=inventory("ubuntu", blocked=["quickshell"])):
            out = self.output("--lang=en", "--plan")
            self.assertIn("quickshell", out)
            self.assertIn("No packages will be installed", out)
            with self.assertRaisesRegex(pkgs.InstallError, "Missing from the local package catalog: quickshell"), \
                 redirect_stdout(io.StringIO()):
                ui.main(["instalar", "--yes", "--lang=en"])
        with patch.object(sys.stdin, "isatty", return_value=False), \
             self.assertRaisesRegex(pkgs.InstallError, r"Run \./install in a terminal or use --plan "):
            ui.main(["install", "--lang=en"])

    def test_interruption_uses_selected_language_and_resets_it(self):
        previous = ui.i18n.language
        err = io.StringIO()
        with patch.object(pkgs, "run_packages", side_effect=KeyboardInterrupt), \
             redirect_stdout(io.StringIO()), redirect_stderr(err):
            self.assertEqual(ui.main(["instalar", "--lang=en", "--yes"]), 130)
        self.assertIn("Installation interrupted.", err.getvalue())
        self.assertEqual(ui.i18n.language, previous)

    def test_yes_without_repair_prints_localized_autostart_hint(self):
        reasons = {
            "lua": ("hyprland.lua sem bloco da Ananta", "hyprland.lua without an Ananta block"),
            "conf": ("atalho Super ausente em hyprland.conf", "missing Super shortcut in hyprland.conf"),
            "pin": ("serviço apontando para versão antiga", "service pointing to an older version"),
        }
        templates = {
            "pt": "Início automático de versão anterior detectado ({reason}). Rode ~/.local/bin/ananta-hyprland repair (ou ./install --local --repair) para atualizar.",
            "en": "Older autostart setup detected ({reason}). Run ~/.local/bin/ananta-hyprland repair (or ./install --local --repair) to update.",
        }
        for language, index in (("pt", 0), ("en", 1)):
            for status, reason in reasons.items():
                with self.subTest(language=language, status=status), \
                     patch.object(ui.daily_install, "version", return_value="a" * 64), \
                     patch.object(ui.daily_install, "standalone_autostart_status", return_value=status) as check, \
                     patch.object(ui.user_install, "repair") as repair, \
                     patch.object(ui.user_install, "configure_session") as configure, \
                     patch.object(pkgs, "run_packages"), \
                     patch.object(pkgs, "verify_runtime", return_value=[]), \
                     patch.object(ui.user_install, "install", return_value="ok"):
                    out = self.output("--yes", "--no-autostart", "--lang", language,
                                      "--source", self.empty.name)
                    self.assertIn(templates[language].format(reason=reason[index]), out)
                    repair.assert_not_called()
                    configure.assert_not_called()
                    self.assertEqual(check.call_args.args[1], "a" * 64)

    def test_no_autostart_with_repair_is_rejected_in_both_languages(self):
        for language, expected in (
            ("pt", "--no-autostart não pode ser usada com --repair"),
            ("en", "--no-autostart cannot be used with --repair"),
        ):
            with self.subTest(language=language), patch.object(pkgs.Inventory, "scan") as scan, \
                 patch.object(pkgs, "run_packages") as run:
                err = io.StringIO()
                with self.assertRaises(SystemExit) as result, redirect_stderr(err):
                    ui.main(["instalar", "--lang", language, "--yes",
                             "--no-autostart", "--repair"])
                self.assertEqual(result.exception.code, 2)
                self.assertIn(expected, err.getvalue())
                scan.assert_not_called()
                run.assert_not_called()

    def test_help_lists_no_autostart_option_in_both_languages(self):
        for language, expected in (
            ("pt", "não configura o início automático da sessão Hyprland"),
            ("en", "do not configure Hyprland session autostart"),
        ):
            with self.subTest(language=language):
                out = io.StringIO()
                with self.assertRaises(SystemExit) as result, redirect_stdout(out):
                    ui.main(["instalar", "--help", "--lang", language])
                self.assertEqual(result.exception.code, 0)
                text = " ".join(out.getvalue().split())
                self.assertIn("--no-autostart", text)
                self.assertIn("--sem-inicio", text)
                self.assertIn(expected, text)

    def test_help_lists_repair_option_in_both_languages(self):
        for language, expected in (
            ("pt", "atualiza um início automático já configurado para a nova versão"),
            ("en", "update an already configured autostart setup to the new version"),
        ):
            with self.subTest(language=language):
                out = io.StringIO()
                with self.assertRaises(SystemExit) as result, redirect_stdout(out):
                    ui.main(["instalar", "--help", "--lang", language])
                self.assertEqual(result.exception.code, 0)
                text = " ".join(out.getvalue().split())
                self.assertIn("--repair", text)
                self.assertIn("--reparar", text)
                self.assertIn(expected, text)


class LocalRepairFlowTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base = Path(tmp.name)
        self.home = base / "home"
        self.home.mkdir(mode=0o700)
        self.env = {"HOME": str(self.home), "XDG_DATA_HOME": str(self.home / "data")}
        self.src = base / "source"
        lab = self.src / "laboratorio"
        (lab / "icons").mkdir(parents=True)
        for name in ("icons/ananta.png", "shell.qml", "daily_session.py", "daily_logind.py",
                     "daily_install.py", "daily_lock.py"):
            (lab / name).write_text("fixture")
        for name in ("LICENSE", "TERCEIROS.md", "VERSION", "ananta-hyprland"):
            (self.src / name).write_text(name)
        (self.src / "ananta-hyprland").chmod(0o700)

    def test_local_repair_updates_install_and_runs_repair(self):
        digest = ui.daily_install.version(self.src)
        with patch.dict(os.environ, self.env, clear=True), \
             patch.object(pkgs.Inventory, "scan") as scan, \
             patch.object(pkgs, "run_packages") as run:
            with redirect_stdout(io.StringIO()):
                self.assertEqual(
                    ui.main(["install", "--lang=en", "--local", "--source", str(self.src)]), 0
                )
            self.assertTrue((self.home / ".local/bin/ananta-hyprland").is_symlink())
            lua = self.home / ".config/hypr/hyprland.lua"
            lua.parent.mkdir(parents=True, mode=0o700)
            lua.write_bytes(b"-- user\n")
            unit = ui.daily_install.systemd_unit_target(self.env)
            unit.enable(self.src, digest, hardware=True)
            self.assertTrue(os.path.lexists(unit.activation))

            real_repair = ui.user_install.repair
            with patch.object(ui.user_install, "repair", wraps=real_repair) as repair:
                out = io.StringIO()
                with redirect_stdout(out):
                    self.assertEqual(
                        ui.main(["install", "--local", "--repair", "--lang=en",
                                 "--source", str(self.src)]),
                        0,
                    )
                repair.assert_called_once()
            self.assertIn("Hyprland session configured in hyprland.lua (version " + digest[:12],
                          out.getvalue())
            self.assertFalse(os.path.lexists(unit.activation))
            self.assertIn(ui.daily_install.HYPRLAND_LUA_BLOCK_START, lua.read_bytes())
            self.assertIn(
                f"/releases/{digest}/ananta-hyprland\" _session --brilho\n",
                unit.path.read_text(encoding="utf-8"),
            )
        scan.assert_not_called()
        run.assert_not_called()


class DistroDetectionTests(unittest.TestCase):
    def detected(self, release=None, error=None, available=()):
        resolver = lambda name: "/usr/bin/" + name if name in available else None
        if error is not None:
            context = patch.object(pkgs.platform, "freedesktop_os_release", side_effect=error)
        else:
            context = patch.object(pkgs.platform, "freedesktop_os_release", return_value=release or {})
        with context, patch.object(pkgs.binaries, "resolve", side_effect=resolver):
            return pkgs.distro()

    def test_distro_reads_id_and_id_like_before_fallback(self):
        self.assertEqual(self.detected({"ID":"aerynos"}), "aerynos")
        self.assertEqual(self.detected({"ID":"AERYNOS"}), "aerynos")
        self.assertEqual(self.detected({"ID":"endeavouros"}), "arch")
        self.assertEqual(self.detected({"ID":"cachyos"}), "arch")
        self.assertEqual(self.detected({"ID":"pop","ID_LIKE":"ubuntu debian"}), "ubuntu")
        self.assertEqual(self.detected({"ID":"unknown","ID_LIKE":"rhel fedora"}), "fedora")

    def test_distro_falls_back_to_trusted_package_manager_when_unreadable(self):
        for manager, expected in (("moss","aerynos"),("pacman","arch"),("dnf","fedora"),("apt-get","ubuntu")):
            with self.subTest(manager=manager):
                self.assertEqual(self.detected(error=PermissionError, available={manager}), expected)
        self.assertEqual(self.detected(error=PermissionError, available=set()), "")

    def test_inventory_plans_aerynos_without_readable_os_release(self):
        with patch.object(pkgs.platform,"freedesktop_os_release",side_effect=PermissionError), \
             patch.object(pkgs.binaries,"resolve",side_effect=lambda name: "/usr/bin/moss" if name=="moss" else None), \
             patch.object(pkgs,"installed",return_value={"python"}), \
             patch.object(pkgs,"_programs",return_value=set()), \
             patch.object(pkgs,"_extra_candidates",return_value=set()):
            inv = pkgs.Inventory.scan()
        self.assertEqual(inv.os_id, "aerynos")
        plan = inv.plan(pkgs.DEFAULT)
        self.assertEqual(plan["distribution"], "aerynOS")
        self.assertEqual(plan["command"][:3], ["moss", "pkg", "add"])
        self.assertFalse(plan["blockers"])
        self.assertIn("quickshell", plan["packages"])
