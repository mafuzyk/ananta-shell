"""Automated installer matrix over synthetic distributions, languages and lifecycle."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import daily_install as deploy
import daily_session
import install_packages as packages
import installer
import installer_i18n as i18n
import session_services
import user_install

DISTROS = (
    "aerynos", "aeryn", "arch", "endeavouros", "cachyos", "manjaro",
    "garuda", "fedora", "nobara", "ubuntu", "debian", "pop", "linuxmint",
    "nixos",
)
LANGUAGES = ("pt", "en")
SIZES = ((42, 13), (80, 24), (108, 27))
ANSI = re.compile(r"\x1b\[[0-9;]*m")


def canonical_distro(name):
    return packages.DISTRO_ALIASES.get(name, name)


def synthetic_inventory(name):
    os_id = canonical_distro(name)
    return packages.Inventory(
        os_id,
        frozenset(),
        frozenset(packages.GAPS.get(os_id, ())),
        frozenset(),
        detection="id",
    )


def make_fixture(base):
    source = base / "source"
    lab = source / "laboratorio"
    (lab / "icons").mkdir(parents=True)
    for name in (
        "icons/ananta.png", "shell.qml", "daily_session.py", "daily_logind.py",
        "daily_install.py", "daily_lock.py",
    ):
        (lab / name).write_text("fixture", encoding="utf-8")
    (source / "VERSION").write_text("1", encoding="utf-8")
    for name in ("LICENSE", "TERCEIROS.md", "ananta-hyprland"):
        (source / name).write_text(name, encoding="utf-8")
    (source / "ananta-hyprland").chmod(0o700)
    return source


class InstallerMatrixTests(unittest.TestCase):
    def setUp(self):
        old_umask = os.umask(0o022)
        self.addCleanup(os.umask, old_umask)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name).resolve()
        self.home, self.env = self.make_home(self.base)

    @staticmethod
    def make_home(base):
        home = base / "home"
        home.mkdir(mode=0o700)
        env = {
            "HOME": str(home),
            "XDG_DATA_HOME": str(home / ".local/share"),
            "XDG_CONFIG_HOME": str(home / ".config"),
            "XDG_STATE_HOME": str(home / ".local/state"),
            "XDG_CACHE_HOME": str(home / ".cache"),
            "LC_ALL": "C.UTF-8",
        }
        return home, env

    def run_installer(self, argv, inventory, env=None):
        out, err = io.StringIO(), io.StringIO()
        with patch.dict(os.environ, env or self.env, clear=True), \
             patch.object(packages.Inventory, "scan", return_value=inventory), \
             redirect_stdout(out), redirect_stderr(err):
            code = installer.main(argv)
        return code, out.getvalue(), err.getvalue()

    def run_user_install(self, argv, env, language):
        out, err = io.StringIO(), io.StringIO()
        with patch.dict(os.environ, env, clear=True), \
             patch.object(i18n, "language", language), \
             redirect_stdout(out), redirect_stderr(err):
            code = user_install.main(argv)
        return code, out.getvalue(), err.getvalue()

    def run_daily_session(self, argv, env, language):
        out, err = io.StringIO(), io.StringIO()
        with patch.dict(os.environ, env, clear=True), \
             patch.object(i18n, "language", language), \
             redirect_stdout(out), redirect_stderr(err):
            code = daily_session.main(argv)
        return code, out.getvalue(), err.getvalue()

    def test_synthetic_distro_aliases_are_detected(self):
        for name in DISTROS:
            with self.subTest(distro=name), \
                 patch.object(packages.platform, "freedesktop_os_release",
                              return_value={"ID": name}), \
                 patch.object(packages.binaries, "resolve", return_value=None):
                os_id, detection = packages.detect_distro()
            self.assertEqual(os_id, canonical_distro(name))
            self.assertEqual(detection, "id")
            self.assertIn(os_id, packages.MANAGERS)

    def test_plan_json_and_nix_matrix(self):
        for name in DISTROS:
            inv = synthetic_inventory(name)
            for language in LANGUAGES:
                with self.subTest(distro=name, language=language):
                    code, out, err = self.run_installer(
                        ["instalar", "--lang", language, "--plan"], inv)
                    self.assertEqual(code, 0, err)
                    self.assertIn(inv.name, out)
                    self.assertIn(
                        "Recursos selecionados" if language == "pt" else "Selected features",
                        out,
                    )

                    code, out, err = self.run_installer(
                        ["instalar", "--lang", language, "--json"], inv)
                    self.assertEqual(code, 0, err)
                    plan = json.loads(out)
                    self.assertEqual(plan["os_id"], canonical_distro(name))
                    self.assertTrue(plan["detection"])
                    self.assertEqual(plan["compositor"], packages.DEFAULT_COMPOSITOR)
                    self.assertIsInstance(plan["hints"], list)
                    self.assertTrue(plan["packages"])
                    self.assertEqual(len(plan["packages"]), len(set(plan["packages"])))

                    code, out, err = self.run_installer(
                        ["instalar", "--lang", language, "--nix"], inv)
                    self.assertEqual(code, 0, err)
                    self.assertTrue(out.startswith("{ pkgs, ... }:"))
                    self.assertIn("environment.systemPackages = with pkgs; [", out)
                    self.assertIn("quickshell", out)
                    self.assertEqual(out.count("environment.systemPackages"), 1)
                    self.assertTrue(out.rstrip().endswith("}"))

    def test_yes_autostart_and_skipped_modes_matrix(self):
        for name in DISTROS:
            inv = synthetic_inventory(name)
            for language in LANGUAGES:
                with self.subTest(distro=name, language=language, mode="autostart"):
                    with patch.object(packages, "run_packages") as run, \
                         patch.object(packages, "verify_runtime", return_value=[]), \
                         patch.object(user_install, "install", return_value="ok"), \
                         patch.object(user_install, "configure_session",
                                      return_value="session") as configure, \
                         patch.object(user_install, "repair") as repair, \
                         patch.object(deploy, "version", return_value="a" * 64), \
                         patch.object(deploy, "standalone_autostart_status",
                                      return_value=""), \
                         patch.object(deploy, "has_end4_startup", return_value=False):
                        code, out, err = self.run_installer(
                            ["install", "--lang", language, "--yes"], inv)
                    self.assertEqual(code, 0, err)
                    self.assertEqual(run.call_count, 1)
                    configure.assert_called_once_with(os.environ, hardware=True)
                    repair.assert_not_called()
                    self.assertIn("1/4", out)
                    self.assertIn("4/4", out)
                    self.assertIn(
                        "Configurando a sessão Hyprland" if language == "pt"
                        else "Configuring Hyprland session",
                        out,
                    )

                for mode, extra in (
                    ("no-autostart", ["--no-autostart"]),
                    ("compositor-none", ["--compositor", "none"]),
                ):
                    with self.subTest(distro=name, language=language, mode=mode):
                        with patch.object(packages, "run_packages") as run, \
                             patch.object(packages, "verify_runtime", return_value=[]), \
                             patch.object(user_install, "install", return_value="ok"), \
                             patch.object(user_install, "configure_session") as configure, \
                             patch.object(user_install, "repair") as repair, \
                             patch.object(deploy, "version", return_value="a" * 64), \
                             patch.object(deploy, "standalone_autostart_status",
                                          return_value=""), \
                             patch.object(deploy, "has_end4_startup", return_value=False):
                            code, out, err = self.run_installer(
                                ["install", "--lang", language, "--yes", *extra], inv)
                        self.assertEqual(code, 0, err)
                        run.assert_called_once()
                        configure.assert_not_called()
                        repair.assert_not_called()
                        self.assertIn("1/3", out)
                        self.assertIn("3/3", out)
                        self.assertNotIn("4/3", out)

    def test_setup_flags_reach_configure_session_on_yes(self):
        for name in DISTROS:
            inv = synthetic_inventory(name)
            for language in LANGUAGES:
                keyboard_flag = "--keyboard" if language == "en" else "--teclado"
                services_flag = ("--no-session-services" if language == "en"
                                 else "--sem-servicos-sessao")
                with self.subTest(distro=name, language=language), \
                     patch.object(packages, "run_packages"), \
                     patch.object(packages, "verify_runtime", return_value=[]), \
                     patch.object(user_install, "install", return_value="ok"), \
                     patch.object(user_install, "configure_session",
                                  return_value="session") as configure, \
                     patch.object(user_install, "repair") as repair, \
                     patch.object(deploy, "version", return_value="a" * 64), \
                     patch.object(deploy, "standalone_autostart_status",
                                  return_value=""), \
                     patch.object(deploy, "has_end4_startup", return_value=False):
                    code, out, err = self.run_installer(
                        ["install", "--lang", language, "--yes",
                         keyboard_flag, "br-abnt2", services_flag], inv)
                self.assertEqual(code, 0, err)
                configure.assert_called_once_with(
                    os.environ, keyboard="br-abnt2", enable_session_services=False, hardware=True)
                repair.assert_not_called()
                self.assertIn("4/4", out)

    def test_local_repair_setup_flags_reach_configure_session(self):
        for language in LANGUAGES:
            keyboard_flag = "--keyboard" if language == "en" else "--teclado"
            services_flag = ("--no-session-services" if language == "en"
                             else "--sem-servicos-sessao")
            with self.subTest(language=language), \
                 tempfile.TemporaryDirectory() as tmp:
                base = Path(tmp).resolve()
                home, env = self.make_home(base)
                source = make_fixture(base)
                inventory = synthetic_inventory("arch")
                code, out, err = self.run_installer(
                    ["install", "--local", "--lang", language,
                     "--source", str(source)], inventory, env)
                self.assertEqual(code, 0, out + err)
                lua = home / ".config/hypr/hyprland.lua"
                lua.parent.mkdir(parents=True, mode=0o700)
                lua.write_bytes(b"-- personal lua\n")
                with patch.object(packages.Inventory, "scan") as scan, \
                     patch.object(user_install, "configure_session",
                                  return_value="configured") as configure, \
                     patch.object(user_install, "repair") as repair, \
                     patch.dict(os.environ, env, clear=True), \
                     redirect_stdout(io.StringIO()) as out, \
                     redirect_stderr(io.StringIO()) as err:
                    code = installer.main([
                        "install", "--local", "--repair", "--lang", language,
                        keyboard_flag, "br-abnt2", services_flag,
                        "--source", str(source),
                    ])
                self.assertEqual(code, 0, out.getvalue() + err.getvalue())
                configure.assert_called_once_with(
                    os.environ, keyboard="br-abnt2", enable_session_services=False)
                repair.assert_not_called()
                scan.assert_not_called()
                self.assertIn("configured", out.getvalue())

    def test_local_lifecycle_end_to_end(self):
        for language in LANGUAGES:
            with self.subTest(language=language), \
                 tempfile.TemporaryDirectory() as tmp:
                base = Path(tmp).resolve()
                home, env = self.make_home(base)
                source = make_fixture(base)
                inventory = synthetic_inventory("arch")
                profile = home / ".config/ananta/shell.json"
                profile.parent.mkdir(parents=True, mode=0o700)
                profile.write_bytes(b"personal profile")
                launcher = home / ".local/bin/ananta-hyprland"
                apps = home / ".local/share/applications"
                state = home / ".local/share/ananta/hyprland/instalacao.json"
                releases = home / ".local/share/ananta/hyprland/releases"

                digest_first = deploy.version(source)
                code, out, err = self.run_installer(
                    ["install", "--local", "--lang", language,
                     "--source", str(source)], inventory, env)
                self.assertEqual(code, 0, out + err)
                self.assertTrue(launcher.is_symlink())
                self.assertEqual(launcher.resolve().parent.name, digest_first)
                self.assertEqual(
                    sorted(p.name for p in apps.glob("*.desktop")),
                    ["ananta-hyprland.desktop", "ananta-personalizar.desktop"],
                )

                (source / "VERSION").write_text("2", encoding="utf-8")
                digest_second = deploy.version(source)
                self.assertNotEqual(digest_first, digest_second)
                code, out, err = self.run_installer(
                    ["update", "--local", "--lang", language,
                     "--source", str(source)], inventory, env)
                self.assertEqual(code, 0, out + err)
                self.assertEqual(launcher.resolve().parent.name, digest_second)
                self.assertNotEqual(digest_first, digest_second)

                lua = home / ".config/hypr/hyprland.lua"
                lua.parent.mkdir(parents=True, mode=0o700)
                lua.write_bytes(b"-- personal lua\n")
                keyboard_flag = "--keyboard" if language == "en" else "--teclado"
                services_flag = ("--no-session-services" if language == "en"
                                 else "--sem-servicos-sessao")
                code, out, err = self.run_installer(
                    ["install", "--local", "--repair", "--lang", language,
                     keyboard_flag, "br-abnt2", services_flag,
                     "--source", str(source)], inventory, env)
                self.assertEqual(code, 0, out + err)
                content = lua.read_bytes()
                self.assertTrue(content.startswith(b"-- personal lua\n"))
                self.assertIsNotNone(deploy.locate_hyprland_lua_block(content))
                self.assertIn(b'kb_layout = "br"', content)
                self.assertIn(b'kb_model = "pc105"', content)
                self.assertIn(b'kb_variant = "abnt2"', content)
                unit = deploy.systemd_unit_target(env)
                unit_text = unit.path.read_text(encoding="utf-8")
                self.assertIn(
                    f'/releases/{digest_second}/ananta-hyprland" _session\n', unit_text)
                self.assertFalse(session_services.session_services_enabled(env))

                code, out, err = self.run_user_install(["reverter"], env, language)
                self.assertEqual(code, 0, out + err)
                self.assertEqual(launcher.resolve().parent.name, digest_first)
                unit_text = unit.path.read_text(encoding="utf-8")
                self.assertIn(
                    f'/releases/{digest_first}/ananta-hyprland" _session\n', unit_text)
                self.assertNotIn(digest_second, unit_text)

                code, out, err = self.run_daily_session(["desfazer"], env, language)
                self.assertEqual(code, 0, out + err)
                self.assertFalse(os.path.lexists(unit.path))
                self.assertFalse(os.path.lexists(unit.activation))
                self.assertEqual(lua.read_bytes(), b"-- personal lua\n")

                code, out, err = self.run_user_install(["remover"], env, language)
                self.assertEqual(code, 0, out + err)
                self.assertFalse(os.path.lexists(launcher))
                self.assertEqual(list(apps.glob("*.desktop")), [])
                self.assertFalse(state.exists())
                self.assertFalse((releases / digest_first).exists())
                self.assertFalse((releases / digest_second).exists())
                self.assertEqual(profile.read_bytes(), b"personal profile")

    def test_tui_draw_matrix_fits_every_terminal(self):
        for name in DISTROS:
            inv = synthetic_inventory(name)
            for language in LANGUAGES:
                with patch.object(i18n, "language", language):
                    for review in (False, True):
                        for color in (False, True):
                            for width, height in SIZES:
                                with self.subTest(
                                    distro=name, language=language,
                                    review=review, color=color,
                                    size=(width, height),
                                ):
                                    rows, scroll = installer.draw(
                                        width, height, inv, packages.DEFAULT,
                                        0, review, 0, "Instalar", color)
                                    self.assertTrue(rows)
                                    self.assertLessEqual(len(rows), height)
                                    plain = [ANSI.sub("", row) for row in rows]
                                    self.assertTrue(
                                        all(len(row) <= width for row in plain),
                                        max(len(row) for row in plain),
                                    )
                                    self.assertGreaterEqual(scroll, 0)
                                    if color:
                                        self.assertTrue(
                                            any("\x1b[" in row for row in rows))


if __name__ == "__main__":
    unittest.main()
