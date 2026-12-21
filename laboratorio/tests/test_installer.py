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
            self.assertNotIn("jay", full["packages"])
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
                "plasma-integration", "breeze", "breeze-icons", "breeze-gtk-theme",
            },
            "arch": {
                "xdg-desktop-portal", "xdg-desktop-portal-hyprland",
                "xdg-desktop-portal-gtk", "xdg-user-dirs",
                "kwallet", "kwallet-pam", "polkit-kde-agent",
                "plasma-integration", "breeze", "breeze-icons", "breeze-gtk",
            },
            "fedora": {
                "xdg-desktop-portal", "xdg-desktop-portal-hyprland",
                "xdg-desktop-portal-gtk", "xdg-user-dirs",
                "kf6-kwallet", "pam-kwallet", "polkit-kde",
                "plasma-integration", "plasma-breeze", "breeze-icon-theme", "breeze-gtk",
            },
            "ubuntu": {
                "xdg-desktop-portal", "xdg-desktop-portal-hyprland",
                "xdg-desktop-portal-gtk", "xdg-user-dirs",
                "polkit-kde-agent-1", "libpam-kwallet5",
                "plasma-integration", "breeze", "breeze-icon-theme", "breeze-gtk-theme",
            },
            "nixos": {
                "xdg-desktop-portal", "xdg-desktop-portal-hyprland",
                "xdg-desktop-portal-gtk", "xdg-user-dirs",
                "kdePackages.kwallet", "kdePackages.kwallet-pam",
                "kdePackages.polkit-kde-agent-1",
                "kdePackages.plasma-integration", "kdePackages.breeze",
                "kdePackages.breeze-icons", "kdePackages.breeze-gtk",
            },
        }
        for distro, packages in expected.items():
            with self.subTest(distro=distro):
                rows = pkgs.BUNDLES[distro]
                self.assertEqual(len(rows), 5)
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
                "ubuntu": {"quickshell", "matugen",
                           "xdg-desktop-portal-hyprland", "libpam-kwallet5"},
                "fedora": {"hyprland", "hyprlock",
                           "xdg-desktop-portal-hyprland"},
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
        inv = inventory("fedora", blocked=["hyprland", "hyprlock"])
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
        with patch.object(pkgs.dependencies, "check", return_value=hypr) as check_mock:
            warnings = pkgs.verify_runtime({"base", "media", "capture", "display", "desktop"})
            self.assertEqual(warnings, ["ffprobe", "magick", "ddcutil", "qrencode"])
            self.assertEqual(pkgs.verify_runtime({"base"}), [])
            self.assertEqual(pkgs.verify_runtime({"media", "display"}), ["ffprobe", "ddcutil"])
            check_mock.assert_called_with()

    def test_verify_runtime_raises_only_for_missing_essentials(self):
        hypr = {"missingEssential": [], "requirements": [{"id": "magick", "status": "missing"}]}
        with patch.object(pkgs.dependencies, "check", return_value=hypr):
            self.assertEqual(pkgs.verify_runtime({"capture"}), ["magick"])
        missing_hypr = {"missingEssential": ["qs"],
                        "requirements": [{"id": "magick", "status": "missing"}]}
        with patch.object(pkgs.dependencies, "check", return_value=missing_hypr):
            with self.assertRaises(pkgs.InstallError) as caught:
                pkgs.verify_runtime({"base", "capture"})
        self.assertIn("qs", str(caught.exception))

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
                self.assertEqual(ui.main(["instalar", "--nix"]), 0)
            self.assertIn("environment.systemPackages", buf.getvalue())
            self.assertNotIn("    jay\n", buf.getvalue())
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

    def test_review_renders_repository_hints(self):
        inv = inventory("ubuntu", blocked=["quickshell"])
        for language, expected in (("pt", ("PPA", "Ubuntu/Debian")),
                                   ("en", ("PPA", "Ubuntu/Debian"))):
            with self.subTest(language=language), patch.object(ui.i18n, "language", language):
                rows, _ = ui.draw(108, 27, inv, pkgs.DEFAULT, 2, True, 0, "Instalar", False)
                text = " ".join(rows)
                for needle in expected:
                    self.assertIn(needle, text)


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

    def test_five_features_and_two_shortcut_summary_without_jay(self):
        self.assertEqual(len(pkgs.FEATURES), 5)
        self.assertNotIn("jay", pkgs.FEATURES)
        self.assertEqual(pkgs.DEFAULT, frozenset(pkgs.FEATURES))
        plan = self.inventory.plan(pkgs.DEFAULT)
        for language, expected in (
            ("pt", "dois atalhos no menu de aplicativos"),
            ("en", "two application menu shortcuts"),
        ):
            with self.subTest(language=language), patch.object(ui.i18n, "language", language):
                text = " ".join(value for value, _ in ui.summary(plan, "Instalar"))
                self.assertIn(expected, text)
                self.assertNotIn("Jay", text)
        with patch.object(pkgs.Inventory, "scan") as scan, \
                patch.object(pkgs, "run_packages") as run, \
                patch.object(ui.user_install, "install") as save:
            for flag in ("--with-jay", "--com-jay"):
                for language, expected in (
                    ("pt", "Argumentos não reconhecidos"),
                    ("en", "unrecognized arguments"),
                ):
                    for output in ("--json", "--nix"):
                        err = io.StringIO()
                        with self.subTest(flag=flag, language=language, output=output), \
                                self.assertRaises(SystemExit) as result, redirect_stderr(err):
                            ui.main(["instalar", "--lang", language, flag, output])
                        self.assertEqual(result.exception.code, 2)
                        self.assertIn(expected, err.getvalue())
            scan.assert_not_called()
            run.assert_not_called()
            save.assert_not_called()

    def test_aliases_keep_json_commands_and_nix_output_identical(self):
        with patch.object(pkgs, "run_packages") as run, patch.object(ui.user_install, "install") as save:
            for output in ("--json", "--nix"):
                en = self.output("--lang=en", "--minimal", "--no-color", output)
                pt = self.output("--idioma", "pt", "--minimo", "--sem-cor", output)
                self.assertEqual(en, pt)
                if output == "--json":
                    self.assertEqual(json.loads(en)["features"], ["base"])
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
                en = self.output("--lang=en", "--minimal", "--no-color", output,
                                 command="install")
                pt = self.output("--idioma", "pt", "--minimo", "--sem-cor", output,
                                 command="instalar")
                self.assertEqual(en, pt)
                if output == "--json":
                    self.assertEqual(json.loads(en)["features"], ["base"])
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
        configure.assert_called_once_with(os.environ, hardware=True)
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
            ("pt", "não configura o início automático da sessão"),
            ("en", "do not configure session autostart"),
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

    def test_help_lists_setup_options_in_both_languages(self):
        for language, expected in (
            ("en", ("--compositor", "--keyboard", "--teclado", "--no-session-services",
                    "--sem-servicos-sessao", "choose the compositor",
                    "set the keyboard layout", "skip optional session services")),
            ("pt", ("--compositor", "--keyboard", "--teclado", "--no-session-services",
                    "--sem-servicos-sessao", "escolhe o compositor",
                    "define o layout do teclado", "pula a configuração opcional dos serviços")),
        ):
            with self.subTest(language=language):
                out = io.StringIO()
                with self.assertRaises(SystemExit) as result, redirect_stdout(out):
                    ui.main(["instalar", "--help", "--lang", language])
                self.assertEqual(result.exception.code, 0)
                text = " ".join(out.getvalue().split())
                for value in expected:
                    self.assertIn(value, text)

    def test_repository_hints_are_localized_in_summary(self):
        cases = (
            ("fedora", "hyprland", "No Fedora, ative um COPR", "On Fedora, enable a COPR"),
            ("ubuntu", "quickshell", "No Ubuntu/Debian, instale Quickshell",
             "On Ubuntu/Debian, install Quickshell"),
            ("arch", "quickshell", "No Arch, use um auxiliar AUR", "On Arch, use an AUR helper"),
        )
        for os_id, blocked, pt_text, en_text in cases:
            plan = inventory(os_id, blocked=[blocked]).plan(pkgs.DEFAULT)
            for language, expected in (("pt", pt_text), ("en", en_text)):
                with self.subTest(os_id=os_id, language=language), \
                     patch.object(ui.i18n, "language", language):
                    text = " ".join(value for value, _ in ui.summary(plan, "Instalar"))
                    self.assertIn(expected, text)

    def test_summary_skips_duplicate_nixos_and_unknown_hints(self):
        nixos_plan = inventory("nixos").plan(pkgs.DEFAULT)
        self.assertTrue(nixos_plan["hints"])
        unknown_plan = inventory("mystery").plan(pkgs.DEFAULT)
        self.assertTrue(unknown_plan["hints"])
        for language in ("pt", "en"):
            with self.subTest(language=language), patch.object(ui.i18n, "language", language):
                nixos_text = " ".join(value for value, _ in ui.summary(nixos_plan, "Instalar"))
                self.assertEqual(nixos_text.count("./install --nix"), 1)
                unknown_text = " ".join(value for value, _ in ui.summary(unknown_plan, "Instalar"))
                self.assertEqual(unknown_text.count("doctor"), 1)

    def test_summary_shows_target_keyboard_and_session_choice(self):
        plan = inventory("arch").plan(pkgs.DEFAULT)
        info = {"compositor": "Hyprland", "config": "hyprland.lua",
                "backup_supported": True, "preserved_shortcuts": 3}
        for language, expected in (
            ("en", ("Hyprland · hyprland.lua", "backed up",
                    "3 custom shortcuts will be preserved.",
                    "Keyboard: br-abnt2", "skipped (--no-session-services)")),
            ("pt", ("Sessão detectada", "Hyprland · hyprland.lua", "backup",
                    "3 atalhos personalizados serão preservados.",
                    "Teclado: br-abnt2", "Serviços opcionais")),
        ):
            with self.subTest(language=language), patch.object(ui.i18n, "language", language):
                rows = ui.summary(plan, "Instalar", target_info=info, keyboard="br-abnt2",
                                  enable_session_services=False)
                text = " ".join(value for value, _ in rows)
                for needle in expected:
                    self.assertIn(needle, text)
                self.assertNotIn("1 custom shortcut", text.replace("3 custom shortcuts", ""))
        with patch.object(ui.i18n, "language", "en"):
            single = " ".join(value for value, _ in ui.summary(
                plan, "Instalar", target_info={"compositor": "hyprland",
                                               "config": "hyprland.conf",
                                               "preserved_shortcuts": 1}))
            self.assertIn("Hyprland · hyprland.conf", single)
            self.assertIn("1 custom shortcut will be preserved.", single)
            for target_info, visible in (
                ({"target": "systemd"}, "systemd"),
                ({"compositor": "end4-pC"}, "end4-pC"),
            ):
                text = " ".join(value for value, _ in ui.summary(
                    plan, "Instalar", target_info=target_info))
                self.assertIn(visible, text)

    def test_compositor_option_accepts_supported_values(self):
        with patch.object(ui.i18n, "language", "en"):
            for argv, expected in (
                (["--compositor", "auto"], "hyprland"),
                (["--compositor", "Hyprland"], "hyprland"),
                (["--compositor", "NONE"], "none"),
            ):
                with self.subTest(argv=argv):
                    parser = ui._parser(["--lang", "en", *argv])
                    args = parser.parse_args(["--lang", "en", *argv])
                    self.assertEqual(args.compositor, expected)

    def test_portable_targets_and_invalid_compositor_in_both_languages(self):
        with patch.object(pkgs.Inventory, "scan") as scan, \
             patch.object(pkgs, "run_packages") as run, \
             patch.object(ui.user_install, "install") as save:
            for language, invalid in (
                ("pt", "Compositor inválido"),
                ("en", "Invalid compositor"),
            ):
                for value in ("niri", "mangowc", "mango", "labwc"):
                    argv = ["--lang", language, "--compositor", value]
                    self.assertEqual(ui._parser(argv).parse_args(argv).compositor,
                                     "mangowc" if value == "mango" else value)
                err = io.StringIO()
                with self.subTest(language=language, value="sway"), \
                     self.assertRaises(SystemExit) as result, redirect_stderr(err):
                    ui.main(["instalar", "--lang", language, "--yes", "--compositor", "sway"])
                self.assertEqual(result.exception.code, 2)
                message = err.getvalue()
                self.assertIn(invalid, message)
                for valid in ("auto", "hyprland", "none", "niri", "mangowc", "labwc"):
                    self.assertIn(valid, message)
            scan.assert_not_called()
            run.assert_not_called()
            save.assert_not_called()

    def test_auto_uses_running_desktop_and_explicit_target_wins(self):
        for name, expected in (("Niri", "niri"), ("mango", "mangowc"), ("labwc:wlroots", "labwc")):
            with patch.dict(os.environ, {"XDG_CURRENT_DESKTOP": name}, clear=True):
                self.assertEqual(ui.compositor_option("auto"), expected)
                self.assertEqual(ui.compositor_option("hyprland"), "hyprland")

    def test_compositor_none_with_repair_is_rejected_in_both_languages(self):
        for language, expected in (
            ("pt", "--compositor none não pode ser usado com --repair"),
            ("en", "--compositor none cannot be used with --repair"),
        ):
            with self.subTest(language=language), \
                 patch.object(pkgs.Inventory, "scan") as scan, \
                 patch.object(pkgs, "run_packages") as run:
                err = io.StringIO()
                with self.assertRaises(SystemExit) as result, redirect_stderr(err):
                    ui.main(["instalar", "--lang", language, "--yes",
                             "--compositor", "none", "--repair"])
                self.assertEqual(result.exception.code, 2)
                self.assertIn(expected, err.getvalue())
                scan.assert_not_called()
                run.assert_not_called()

    def test_portable_install_runs_package_plan_before_configuring(self):
        for name in ('niri', 'mangowc', 'labwc'):
            with self.subTest(name=name), patch.object(pkgs, 'run_packages') as run, \
                    patch.object(pkgs, 'verify_runtime', return_value=[]) as verify, \
                    patch.object(ui.user_install, 'install', return_value='ok') as install, \
                    patch.object(ui.user_install, 'configure_portable', return_value='ok') as configure:
                self.output('--compositor', name, '--yes', '--keyboard', 'br-abnt2', '--no-session-services')
                plan = run.call_args.args[0]
                self.assertEqual(plan['compositor'], name)
                self.assertIn('swaylock', plan['command'])
                self.assertNotIn('hyprland', plan['packages'])
                self.assertEqual(verify.call_args.kwargs['compositor'], name)
                self.assertEqual(install.call_args.kwargs['compositor'], name)
                configure.assert_called_once_with(os.environ, name, keyboard='br-abnt2', enable_session_services=False)
                self.output('--compositor', name, '--yes', '--no-autostart')
                self.assertEqual(configure.call_count, 1)

    def test_compositor_none_plan_and_perform_disable_autostart(self):
        with patch.object(pkgs, "run_packages"), \
             patch.object(pkgs, "verify_runtime", return_value=[]), \
             patch.object(ui.user_install, "install", return_value="ok"), \
             patch.object(ui.user_install, "configure_session") as configure, \
             patch.object(ui.daily_install, "version", return_value="a" * 64), \
             patch.object(ui.daily_install, "standalone_autostart_status", return_value="none"), \
             patch.object(ui.daily_install, "has_end4_startup", return_value=False):
            out = self.output("--lang", "en", "--yes", "--compositor", "none",
                              "--source", self.empty.name)
        configure.assert_not_called()
        self.assertIn("1/3", out)
        self.assertIn("3/3", out)
        self.assertNotIn("4/3", out)
        self.assertIn("Next steps:", out)
        self.assertIn("ananta-hyprland doctor", out)
        plan = json.loads(self.output("--lang", "en", "--json", "--compositor", "none"))
        self.assertEqual(plan["compositor"], "none")

    def test_keyboard_option_accepts_presets_and_rejects_invalid(self):
        with patch.object(ui.i18n, "language", "en"):
            for flag, value, expected in (
                ("--keyboard", "BR-ABNT2", "br-abnt2"),
                ("--teclado", "us", "us"),
                ("--keyboard", "pt", "pt"),
            ):
                with self.subTest(flag=flag, value=value):
                    parser = ui._parser(["--lang", "en", flag, value])
                    args = parser.parse_args(["--lang", "en", flag, value])
                    self.assertEqual(args.keyboard, expected)
        with patch.object(pkgs.Inventory, "scan") as scan, \
             patch.object(pkgs, "run_packages") as run:
            for language, expected in (
                ("pt", "Teclado inválido: dvorak. Exemplos: br-abnt2, us, pt, es."),
                ("en", "Invalid keyboard: dvorak. Examples: br-abnt2, us, pt, es."),
            ):
                err = io.StringIO()
                with self.subTest(language=language), \
                     self.assertRaises(SystemExit) as result, redirect_stderr(err):
                    ui.main(["instalar", "--lang", language, "--plan", "--keyboard", "dvorak"])
                self.assertEqual(result.exception.code, 2)
                self.assertIn(expected, err.getvalue())
            scan.assert_not_called()
            run.assert_not_called()

    def test_plan_shows_keyboard_and_session_service_choice(self):
        for argv, needles in (
            (["--lang", "pt", "--plan", "--teclado", "br-abnt2"],
             ("Teclado: br-abnt2",)),
            (["--lang", "en", "--plan", "--keyboard", "br-abnt2"],
             ("Keyboard: br-abnt2",)),
            (["--lang", "pt", "--plan", "--sem-servicos-sessao"],
             ("Serviços opcionais da sessão serão pulados",)),
            (["--lang", "en", "--plan", "--no-session-services"],
             ("Optional session services will be skipped",)),
        ):
            with self.subTest(argv=argv):
                out = self.output(*argv)
                for needle in needles:
                    self.assertIn(needle, out)

    def test_setup_flags_reach_perform_and_session_configuration(self):
        for language, command, keyboard_flag, services_flag in (
            ("en", "install", "--keyboard", "--no-session-services"),
            ("pt", "instalar", "--teclado", "--sem-servicos-sessao"),
        ):
            with self.subTest(language=language), \
                 patch.object(pkgs, "run_packages"), \
                 patch.object(pkgs, "verify_runtime", return_value=[]), \
                 patch.object(ui.user_install, "install", return_value="ok"), \
                 patch.object(ui.user_install, "configure_session",
                              return_value="ok") as configure:
                out = self.output("--lang", language, "--yes", keyboard_flag, "br-abnt2",
                                  services_flag, "--source", self.empty.name, command=command)
                configure.assert_called_once_with(
                    os.environ, keyboard="br-abnt2", enable_session_services=False, hardware=True)
                self.assertIn("doctor", out)

    def test_local_repair_with_setup_flags_uses_configure_session(self):
        with patch.object(ui.user_install, "configure_session", return_value="ok") as configure, \
             patch.object(ui.user_install, "repair") as repair:
            with redirect_stdout(io.StringIO()):
                ui._post_install_autostart(Path(self.empty.name), repair_flag=True,
                                           keyboard="us", enable_session_services=False)
        configure.assert_called_once_with(os.environ, keyboard="us",
                                          enable_session_services=False)
        repair.assert_not_called()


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
        self.assertEqual(inv.detection, "manager")
        plan = inv.plan(pkgs.DEFAULT)
        self.assertEqual(plan["distribution"], "aerynOS")
        self.assertEqual(plan["command"][:3], ["moss", "pkg", "add"])
        self.assertFalse(plan["blockers"])
        self.assertIn("quickshell", plan["packages"])
        self.assertEqual(plan["os_id"], "aerynos")
        self.assertEqual(plan["detection"], "manager")
        self.assertEqual(plan["compositor"], pkgs.DEFAULT_COMPOSITOR)
        self.assertEqual(plan["hints"], [])

    def test_expanded_aliases_and_dnf5_nixos_rebuild_fallbacks(self):
        for os_id, expected in (
            ("debian", "ubuntu"),
            ("linuxmint", "ubuntu"),
            ("pop", "ubuntu"),
            ("elementary", "ubuntu"),
            ("zorin", "ubuntu"),
            ("neon", "ubuntu"),
            ("nobara", "fedora"),
            ("bazzite", "fedora"),
            ("ultramarine", "fedora"),
            ("artix", "arch"),
            ("arcolinux", "arch"),
            ("archcraft", "arch"),
            ("archlinux", "arch"),
            ("nixos", "nixos"),
        ):
            with self.subTest(os_id=os_id):
                self.assertEqual(self.detected({"ID": os_id}), expected)
        for manager, expected in (("dnf5", "fedora"), ("nixos-rebuild", "nixos")):
            with self.subTest(manager=manager):
                self.assertEqual(self.detected(error=PermissionError, available={manager}), expected)

    def test_detect_distro_reports_source(self):
        def detected(release=None, error=None, available=()):
            resolver = lambda name: "/usr/bin/" + name if name in available else None
            if error is not None:
                context = patch.object(pkgs.platform, "freedesktop_os_release", side_effect=error)
            else:
                context = patch.object(pkgs.platform, "freedesktop_os_release", return_value=release or {})
            with context, patch.object(pkgs.binaries, "resolve", side_effect=resolver):
                return pkgs.detect_distro()
        self.assertEqual(detected({"ID": "arch"}), ("arch", "id"))
        self.assertEqual(detected({"ID": "pop"}), ("ubuntu", "id"))
        self.assertEqual(detected({"ID": "unknown", "ID_LIKE": "rhel fedora"}), ("fedora", "id_like"))
        self.assertEqual(detected(error=PermissionError, available={"dnf5"}), ("fedora", "manager"))
        self.assertEqual(detected(error=PermissionError, available={"nixos-rebuild"}), ("nixos", "manager"))
        self.assertEqual(detected({"ID": "mystery"}), ("mystery", "unknown"))
        self.assertEqual(detected(error=PermissionError, available=set()), ("", "unknown"))

    def test_repository_hints_by_os_and_quiet_when_not_needed(self):
        self.assertEqual(pkgs.repository_hints("arch", [], []), [])
        self.assertEqual(len(pkgs.repository_hints("fedora", [], [])), 0)
        self.assertTrue(any("COPR" in h for h in pkgs.repository_hints("fedora", ["hyprland"], ["hyprland"])))
        self.assertTrue(any("PPA" in h for h in pkgs.repository_hints("ubuntu", ["quickshell"], ["quickshell"])))
        self.assertTrue(any("AUR" in h for h in pkgs.repository_hints("arch", ["quickshell"], [])))
        self.assertTrue(any("--nix" in h for h in pkgs.repository_hints("nixos", [], [])))
        self.assertTrue(any("doctor" in h for h in pkgs.repository_hints("mystery", [], [])))
