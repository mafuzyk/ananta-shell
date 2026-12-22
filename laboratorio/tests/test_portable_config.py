"""Portable Niri/MangoWC/labwc configuration tests in disposable folders."""
from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

LAB = Path(__file__).resolve().parents[1]
if str(LAB) not in sys.path:
    sys.path.insert(0, str(LAB))

import portable_config as pc

ACTIONS = ("menu", "controls", "notices", "settings", "power-menu")
THEME_ENV = {
    "QT_QPA_PLATFORMTHEME": "kde",
    "KDE_SESSION_VERSION": "6",
    "XDG_MENU_PREFIX": "plasma-",
    "QT_QPA_PLATFORM": "wayland;xcb",
}


def configure_motion(test, env, compositor, preset):
    try:
        return pc.configure(env, compositor, motion_preset=preset)
    except TypeError as error:
        test.fail(f"configure ainda não aceita motion_preset: {error}")


class PortableConfigTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "home com espaço"
        self.root.mkdir()
        self.env = {"HOME": str(self.root)}
        self.config = self.root / ".config"
        theme_patch = patch.object(pc, "_detect_theme_env", return_value={})
        theme_patch.start()
        self.addCleanup(theme_patch.stop)

    def launcher(self, compositor):
        return str(self.root / ".local/bin" / f"ananta-{compositor}")

    def test_repair_preserves_keyboard(self):
        for backend in pc.COMPOSITORS:
            with self.subTest(backend=backend):
                pc.configure(self.env, backend, keyboard='br-abnt2')
                self.assertEqual(pc.configure(self.env, backend), [])

    def assert_commands(self, text, compositor):
        launcher = self.launcher(compositor)
        self.assertIn(launcher, text)
        self.assertIn("start", text)
        for action in ACTIONS:
            self.assertIn(action, text)

    def test_invalid_arguments_do_not_touch_disk(self):
        with self.assertRaises(ValueError):
            pc.configure(self.env, "hyprland")
        with self.assertRaises(pc.ConfigError):
            pc.configure({"HOME": "relative"}, "niri")
        with self.assertRaises(pc.ConfigError):
            pc.configure(self.env, "niri", keyboard="dv")
        self.assertFalse(self.config.exists())

    def test_dry_run_lists_paths_without_creating_directories(self):
        for detected in ({}, THEME_ENV):
            with self.subTest(detected=bool(detected)), \
                    patch.object(pc, "_detect_theme_env", return_value=detected):
                for compositor, expected in (
                    ("niri", [self.config / "niri/config.kdl"]),
                    ("mangowc", [self.config / "mango/config.conf"]),
                    ("labwc", [self.config / "labwc/rc.xml",
                               self.config / "labwc/autostart"]
                              + ([self.config / "labwc/environment"] if detected else [])),
                ):
                    with self.subTest(compositor=compositor):
                        changed = pc.configure(self.env, compositor, dry_run=True)
                        self.assertEqual(changed, [str(path) for path in expected])
                        self.assertFalse(self.config.exists())
        self.assertFalse((self.root / ".local").exists())

    def test_niri_absent_base_shortcuts_motion_startup_and_disable(self):
        paths = pc.configure(self.env, "niri", keyboard="br")
        expected = [str(self.config / "niri/config.kdl")]
        self.assertEqual(paths, expected)
        path = Path(paths[0])
        text = path.read_text()
        self.assertIn("binds {", text)
        self.assertIn("quit;", text)
        self.assertIn('spawn "foot"', text)
        self.assertIn('spawn-at-startup "' + self.launcher("niri") + '" "start"', text)
        for action in ACTIONS:
            self.assertIn(f'"action" "{action}"', text)
        self.assertIn('layout "br"', text)
        self.assertIn('variant "abnt2"', text)
        self.assertIn("window-open {", text)
        self.assertIn("cubic-bezier", text)
        self.assertIn("spring damping-ratio=0.868 stiffness=340", text)
        self.assertEqual(pc.configure(self.env, "niri", keyboard="br"), [])
        self.assertEqual(path.read_text(), text)
        self.assertEqual(pc.configure(self.env, "niri", enable=False), expected)
        after = path.read_text()
        self.assertIn('spawn "foot"', after)
        self.assertIn("quit;", after)
        self.assertNotIn("ananta-niri", after)
        self.assertEqual(pc.configure(self.env, "niri", enable=False), [])

    def test_niri_preserves_user_config_shortcuts_and_existing_animation(self):
        path = self.config / "niri/config.kdl"
        path.parent.mkdir(parents=True)
        original = (
            "// my config\n"
            "spawn-at-startup \"waybar\"\n"
            "binds {\n"
            "    Mod+Space { spawn \"my-launcher\"; }\n"
            "    Mod+Shift+E { quit; }\n"
            "}\n"
            "animations {\n"
            "    window-open { duration-ms 999; curve \"linear\"; }\n"
            "}\n"
        )
        path.write_text(original)
        pc.configure(self.env, "niri")
        text = path.read_text()
        self.assertIn("// my config", text)
        self.assertIn('spawn-at-startup "waybar"', text)
        self.assertIn('Mod+Space { spawn "my-launcher"; }', text)
        self.assertEqual(text.count("window-open {"), 1)
        self.assertIn("duration-ms 999", text)
        self.assertNotIn("duration-ms 240", text)
        self.assertIn("workspace-switch {", text)
        self.assertIn("Mod+D { spawn", text)  # preferred menu key belonged to user
        self.assertEqual(path.with_name("config.kdl.ananta-backup").read_text(), original)
        pc.configure(self.env, "niri", enable=False)
        self.assertEqual(path.read_text(), original)

    def test_niri_existing_animation_off_is_not_overridden(self):
        path = self.config / "niri/config.kdl"
        path.parent.mkdir(parents=True)
        path.write_text("binds {\n    Mod+T { spawn \"foot\"; }\n}\nanimations {\n    off\n}\n")
        pc.configure(self.env, "niri")
        text = path.read_text()
        self.assertIn("off", text)
        self.assertNotIn("window-open", text)
        self.assertNotIn("workspace-switch", text)

    def test_niri_missing_binds_and_no_trailing_newline_roundtrip(self):
        path = self.config / "niri/config.kdl"
        path.parent.mkdir(parents=True)
        original = '// no trailing newline\nspawn-at-startup "waybar"'
        path.write_text(original)
        pc.configure(self.env, "niri")
        text = path.read_text()
        self.assertIn("binds {", text)
        self.assertIn("window-open {", text)
        self.assertIn("spawn-at-startup \"waybar\"", text)
        pc.configure(self.env, "niri", enable=False)
        self.assertEqual(path.read_text(), original)

    def test_niri_existing_input_layout_is_preserved(self):
        path = self.config / "niri/config.kdl"
        path.parent.mkdir(parents=True)
        original = (
            "input {\n"
            "    keyboard {\n"
            "        xkb {\n"
            "            layout \"us\"\n"
            "            variant \"intl\"\n"
            "        }\n"
            "    }\n"
            "}\n"
            "binds {\n    Mod+T { spawn \"foot\"; }\n}\n"
        )
        path.write_text(original)
        pc.configure(self.env, "niri", keyboard="br")
        text = path.read_text()
        self.assertIn('layout "us"', text)
        self.assertIn('variant "intl"', text)
        self.assertNotIn('layout "br"', text)
        pc.configure(self.env, "niri", enable=False)
        self.assertEqual(path.read_text(), original)

    def test_niri_existing_input_without_xkb_gets_managed_keyboard(self):
        path = self.config / "niri/config.kdl"
        path.parent.mkdir(parents=True)
        original = (
            "input {\n"
            "    keyboard {\n"
            "        numlock\n"
            "    }\n"
            "}\n"
        )
        path.write_text(original)
        pc.configure(self.env, "niri", keyboard="pt")
        text = path.read_text()
        self.assertIn('layout "pt"', text)
        self.assertIn("numlock", text)
        pc.configure(self.env, "niri", enable=False)
        self.assertEqual(path.read_text(), original)

    def test_mangowc_absent_conf_shortcuts_motion_keyboard_and_disable(self):
        paths = pc.configure(self.env, "mangowc", keyboard="br")
        self.assertEqual(paths, [str(self.config / "mango/config.conf")])
        path = Path(paths[0])
        text = path.read_text()
        self.assertIn("bind=Alt,Return,spawn,foot", text)
        self.assertIn("bind=SUPER,m,quit", text)
        self.assertIn(f"exec_once='{self.launcher('mangowc')}' start", text)
        for action in ACTIONS:
            self.assertIn(f"action {action}", text)
        self.assertIn("xkb_rules_layout=br", text)
        self.assertIn("xkb_rules_variant=abnt2", text)
        self.assertIn("animation_duration_open=240", text)
        self.assertIn("animation_curve_open=0.38,1.21,0.22,1", text)
        self.assertEqual(pc.configure(self.env, "mangowc", keyboard="br"), [])
        self.assertEqual(path.read_text(), text)
        self.assertEqual(pc.configure(self.env, "mangowc", enable=False), paths)
        after = path.read_text()
        self.assertIn("bind=Alt,Return,spawn,foot", after)
        self.assertNotIn("ananta-mangowc", after)

    def test_mangowc_preserves_user_binds_existing_motion_and_no_newline(self):
        path = self.config / "mango/config.conf"
        path.parent.mkdir(parents=True)
        original = (
            "# my mango\n"
            "bind=SUPER,space,spawn,my-launcher\n"
            "bind=SUPER,i,minimized,\n"
            "animation_duration_open=111\n"
            "exec_once=waybar"
        )
        path.write_text(original)
        pc.configure(self.env, "mangowc", keyboard="us")
        text = path.read_text()
        self.assertIn("# my mango", text)
        self.assertIn("bind=SUPER,space,spawn,my-launcher", text)
        self.assertIn("bind=SUPER,i,minimized,", text)
        self.assertIn("animation_duration_open=111", text)
        self.assertNotIn("animation_duration_open=240", text)
        self.assertIn("animation_duration_close=180", text)
        self.assertIn("bind=SUPER,d,spawn", text)  # menu fallback
        self.assertIn("bind=SUPER+ALT,i,spawn", text)  # settings fallback
        self.assertIn("xkb_rules_layout=us", text)
        backup = path.with_name("config.conf.ananta-backup")
        self.assertEqual(backup.read_text(), original)
        pc.configure(self.env, "mangowc", enable=False)
        self.assertEqual(path.read_text(), original)

    def test_mangowc_animations_off_is_not_overridden(self):
        path = self.config / "mango/config.conf"
        path.parent.mkdir(parents=True)
        path.write_text("bind=Alt,Return,spawn,foot\nbind=SUPER,m,quit\nanimations=0\n")
        pc.configure(self.env, "mangowc")
        text = path.read_text()
        self.assertIn("animations=0", text)
        self.assertNotIn("animation_duration_open", text)
        self.assertNotIn("animation_curve_open", text)

    def test_mangowc_toml_is_used_and_preserved(self):
        path = self.config / "mango/config.toml"
        path.parent.mkdir(parents=True)
        original = (
            '[global]\n'
            'xkb_rules_layout = "us"\n'
            'animation_duration_open = 777\n'
            'exec_once = "waybar"\n'
            '\n'
            '[bind.default]\n'
            '"SUPER+space" = "spawn,my-launcher"\n'
            '"SUPER+i" = "minimized,"\n'
        )
        path.write_text(original)
        paths = pc.configure(self.env, "mangowc", keyboard="br")
        self.assertEqual(paths, [str(path)])
        self.assertFalse((path.parent / "config.conf").exists())
        text = path.read_text()
        self.assertIn('xkb_rules_layout = "us"', text)
        self.assertNotIn('xkb_rules_layout = "br"', text)
        self.assertIn("animation_duration_open = 777", text)
        self.assertNotIn("animation_duration_open = 240", text)
        self.assertIn("animation_duration_close = 180", text)
        self.assertIn('exec_once = "waybar"', text)
        self.assertIn("ananta-mangowc", text)
        self.assertTrue(path.with_name("config.toml.ananta-backup").exists())
        for action in ACTIONS:
            self.assertIn(f"action {action}", text)
        self.assertEqual(pc.configure(self.env, "mangowc", keyboard="br"), [])
        self.assertEqual(path.read_text(), text)
        self.assertEqual(pc.configure(self.env, "mangowc", enable=False), [str(path)])
        self.assertEqual(path.read_text(), original)

    def test_mangowc_conf_wins_when_both_conf_and_toml_exist(self):
        conf = self.config / "mango/config.conf"
        toml = self.config / "mango/config.toml"
        conf.parent.mkdir(parents=True)
        original_toml = '[bind.default]\n"SUPER+space" = "spawn,foo"\n'
        conf.write_text("bind=Alt,Return,spawn,foot\n")
        toml.write_text(original_toml)
        paths = pc.configure(self.env, "mangowc")
        self.assertEqual(paths, [str(conf)])
        self.assertEqual(toml.read_text(), original_toml)
        self.assertIn("ananta-mangowc", conf.read_text())

    def test_labwc_absent_rc_autostart_environment_and_disable(self):
        paths = pc.configure(self.env, "labwc", keyboard="br")
        expected = [
            str(self.config / "labwc/rc.xml"),
            str(self.config / "labwc/autostart"),
            str(self.config / "labwc/environment"),
        ]
        self.assertEqual(paths, expected)
        rc = Path(paths[0]).read_text()
        ET.fromstring(rc)  # must be valid XML
        self.assertIn("lab-sensible-terminal", rc)
        self.assertIn('name="Exit"', rc)
        self.assertIn("<default />", rc)
        for action in ACTIONS:
            self.assertIn(f"action {action}", rc)
        autostart = Path(paths[1]).read_text()
        self.assertIn(f"'{self.launcher('labwc')}' start &", autostart)
        self.assertNotIn("dbus-update-activation-environment", autostart)
        environment = Path(paths[2]).read_text()
        self.assertIn("XKB_DEFAULT_LAYOUT=br", environment)
        self.assertIn("XKB_DEFAULT_VARIANT=abnt2", environment)
        self.assertIn("XKB_DEFAULT_MODEL=pc105", environment)
        self.assertTrue(os.access(paths[1], os.X_OK))
        self.assertEqual(pc.configure(self.env, "labwc", keyboard="br"), [])
        self.assertEqual(pc.configure(self.env, "labwc", enable=False), expected)
        self.assertFalse(Path(paths[1]).exists())
        self.assertFalse(Path(paths[2]).exists())
        remaining = Path(paths[0]).read_text()
        self.assertNotIn("ananta-labwc", remaining)
        ET.fromstring(remaining)

    def test_labwc_preserves_user_xml_binds_and_environment(self):
        folder = self.config / "labwc"
        folder.mkdir(parents=True)
        rc_path = folder / "rc.xml"
        original_rc = (
            '<?xml version="1.0"?>\n'
            '<labwc_config>\n'
            '  <!-- keep me -->\n'
            '  <keyboard>\n'
            '    <default />\n'
            '    <keybind key="W-space">\n'
            '      <action name="Execute" command="my-launcher" />\n'
            '    </keybind>\n'
            '  </keyboard>\n'
            '</labwc_config>\n'
        )
        rc_path.write_text(original_rc)
        auto_path = folder / "autostart"
        auto_path.write_text("#!/bin/sh\nwaybar &\n")
        env_path = folder / "environment"
        env_path.write_text("XCURSOR_THEME=Adwaita\n")
        pc.configure(self.env, "labwc", keyboard="pt")
        rc = rc_path.read_text()
        self.assertIn("<!-- keep me -->", rc)
        self.assertIn('key="W-space"', rc)
        self.assertIn('command="my-launcher"', rc)
        self.assertIn('key="W-S-space"', rc)  # menu fallback, no overwrite
        self.assertIn('key="W-n"', rc)
        self.assertIn('key="W-i"', rc)
        self.assertIn('key="W-S-e"', rc)
        self.assertIn("waybar &", auto_path.read_text())
        self.assertIn(f"'{self.launcher('labwc')}' start &", auto_path.read_text())
        env_text = env_path.read_text()
        self.assertIn("XCURSOR_THEME=Adwaita", env_text)
        self.assertIn("XKB_DEFAULT_LAYOUT=pt", env_text)
        self.assertTrue(rc_path.with_name("rc.xml.ananta-backup").exists())
        self.assertTrue(auto_path.with_name("autostart.ananta-backup").exists())
        self.assertTrue(env_path.with_name("environment.ananta-backup").exists())
        pc.configure(self.env, "labwc", enable=False)
        self.assertEqual(rc_path.read_text(), original_rc)
        self.assertEqual(auto_path.read_text(), "#!/bin/sh\nwaybar &\n")
        self.assertEqual(env_path.read_text(), "XCURSOR_THEME=Adwaita\n")

    def test_labwc_existing_keyboard_layout_is_not_overridden(self):
        folder = self.config / "labwc"
        folder.mkdir(parents=True)
        (folder / "rc.xml").write_text("<labwc_config><keyboard><default /></keyboard></labwc_config>\n")
        env_path = folder / "environment"
        original = "XKB_DEFAULT_LAYOUT=us\n"
        env_path.write_text(original)
        paths = pc.configure(self.env, "labwc", keyboard="br")
        self.assertNotIn(str(env_path), paths)
        self.assertEqual(env_path.read_text(), original)

    def test_labwc_existing_without_keyboard_gets_valid_managed_section(self):
        folder = self.config / "labwc"
        folder.mkdir(parents=True)
        rc_path = folder / "rc.xml"
        original = "<labwc_config>\n  <theme><name>Clearlooks</name></theme>\n</labwc_config>\n"
        rc_path.write_text(original)
        pc.configure(self.env, "labwc")
        text = rc_path.read_text()
        self.assertIn("<name>Clearlooks</name>", text)
        self.assertIn("<keyboard>", text)
        self.assertIn("ananta-labwc", text)
        ET.fromstring(text)
        pc.configure(self.env, "labwc", enable=False)
        self.assertEqual(rc_path.read_text(), original)

    def test_system_defaults_are_used_when_present(self):
        sysroot = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, sysroot, True)
        labwc_dir = sysroot / "labwc"
        labwc_dir.mkdir()
        (labwc_dir / "rc.xml").write_text(
            "<?xml version=\"1.0\"?>\n<labwc_config>\n"
            "  <!-- distro default -->\n"
            "  <keyboard><default /></keyboard>\n"
            "</labwc_config>\n")
        env = dict(self.env, XDG_CONFIG_DIRS=str(sysroot))
        pc.configure(env, "labwc")
        text = (self.config / "labwc/rc.xml").read_text()
        self.assertIn("distro default", text)
        self.assertIn("lab-sensible-terminal", text)
        self.assertIn('name="Exit"', text)
        # Niri system template
        niri_default = sysroot / "niri.kdl"
        niri_default.write_text(
            "// distro niri\nbinds {\n    Mod+T { spawn \"foot\"; }\n    Mod+Shift+E { quit; }\n}\n")
        with patch.object(pc, "NIRI_SYSTEM_PATHS", (str(niri_default),)):
            pc.configure(self.env, "niri")
        text = (self.config / "niri/config.kdl").read_text()
        self.assertIn("// distro niri", text)
        self.assertIn("ananta-niri", text)
        # Mango system template
        mango_default = sysroot / "config.conf"
        mango_default.write_text("# distro mango\nbind=Alt,Return,spawn,foot\nbind=SUPER,m,quit\n")
        with patch.object(pc, "MANGO_SYSTEM_PATHS", (str(mango_default),)):
            pc.configure(self.env, "mangowc")
        text = (self.config / "mango/config.conf").read_text()
        self.assertIn("# distro mango", text)
        self.assertIn("ananta-mangowc", text)

    def test_existing_unmanaged_startup_is_not_duplicated(self):
        niri = self.config / "niri/config.kdl"
        niri.parent.mkdir(parents=True)
        original = (
            'spawn-at-startup "' + self.launcher("niri") + '" "start"\n'
            "binds {\n    Mod+T { spawn \"foot\"; }\n}\n"
        )
        niri.write_text(original)
        pc.configure(self.env, "niri")
        text = niri.read_text()
        self.assertEqual(text.count(self.launcher("niri") + '" "start"'), 1)
        self.assertNotIn("spawn-at-startup \"", text.split("binds {")[1])
        pc.configure(self.env, "niri", enable=False)
        self.assertEqual(niri.read_text(), original)

        mango = self.config / "mango/config.conf"
        mango.parent.mkdir(parents=True)
        original = (
            f"exec_once='{self.launcher('mangowc')}' start\n"
            "bind=Alt,Return,spawn,foot\nbind=SUPER,m,quit\n"
        )
        mango.write_text(original)
        pc.configure(self.env, "mangowc")
        text = mango.read_text()
        self.assertEqual(text.count(self.launcher("mangowc")), 6)  # startup + 5 actions
        # The startup line itself appears exactly once.
        self.assertEqual(sum(1 for line in text.splitlines() if line.startswith("exec_once=")), 1)
        pc.configure(self.env, "mangowc", enable=False)
        self.assertEqual(mango.read_text(), original)

        labwc_dir = self.config / "labwc"
        labwc_dir.mkdir(parents=True)
        autostart = labwc_dir / "autostart"
        original_auto = f"'{self.launcher('labwc')}' start &\n"
        autostart.write_text(original_auto)
        paths = pc.configure(self.env, "labwc")
        self.assertEqual(autostart.read_text(), original_auto)
        self.assertNotIn(str(autostart), paths)

    def test_backups_and_symlink_safety(self):
        path = self.config / "niri/config.kdl"
        path.parent.mkdir(parents=True)
        original = "// user\nbinds {\n    Mod+T { spawn \"foot\"; }\n}\n"
        path.write_text(original)
        outside = self.root / "outside.kdl"
        outside.write_text("outside")
        backup = path.with_name("config.kdl.ananta-backup")
        backup.symlink_to(outside)
        with self.assertRaises(pc.ConfigError):
            pc.configure(self.env, "niri")
        self.assertEqual(path.read_text(), original)
        self.assertEqual(outside.read_text(), "outside")
        backup.unlink()

        target = self.root / "real"
        target.mkdir()
        link_file = target / "config.kdl"
        link_file.write_text(original)
        path.unlink()
        path.symlink_to(link_file)
        with self.assertRaises(pc.ConfigError):
            pc.configure(self.env, "niri")
        self.assertEqual(link_file.read_text(), original)
        self.assertEqual(path.read_text(), original)

        linked_dir = self.root / "linked-dir"
        linked_dir.symlink_to(target, target_is_directory=True)
        env = dict(self.env, XDG_CONFIG_HOME=str(linked_dir))
        with self.assertRaises(pc.ConfigError):
            pc.configure(env, "labwc")

    def test_disable_only_removes_managed_block_from_mutable_file(self):
        path = self.config / "mango/config.conf"
        path.parent.mkdir(parents=True)
        original = "bind=Alt,Return,spawn,foot\n"
        path.write_text(original)
        pc.configure(self.env, "mangowc")
        path.write_text(path.read_text() + "# user added later\n")
        pc.configure(self.env, "mangowc", enable=False)
        self.assertEqual(path.read_text(), original + "# user added later\n")

    def test_niri_theme_env_creates_and_updates_environment_blocks(self):
        with patch.object(pc, "_detect_theme_env", return_value=THEME_ENV):
            paths = pc.configure(self.env, "niri")
        path = self.config / "niri/config.kdl"
        self.assertEqual(paths, [str(path)])
        text = path.read_text()
        self.assertIn(pc.NIRI_ENV_START, text)
        self.assertIn(pc.NIRI_ENV_END, text)
        self.assertIn("environment {", text)
        for key, value in THEME_ENV.items():
            self.assertIn(f'{key} "{value}"', text)
        with patch.object(pc, "_detect_theme_env", return_value=THEME_ENV):
            self.assertEqual(pc.configure(self.env, "niri"), [])
            self.assertEqual(pc.configure(self.env, "niri", enable=False), [str(path)])
        self.assertNotIn("ananta-niri", path.read_text())

        original = (
            "// my niri\n"
            "environment {\n"
            '    TERM "foot"\n'
            '    QT_QPA_PLATFORMTHEME "gtk"\n'
            "}\n"
            "binds {\n"
            '    Mod+T { spawn "foot"; }\n'
            "}\n"
        )
        path.write_text(original)
        with patch.object(pc, "_detect_theme_env", return_value=THEME_ENV):
            pc.configure(self.env, "niri")
        text = path.read_text()
        self.assertIn('TERM "foot"', text)
        self.assertEqual(text.count("QT_QPA_PLATFORMTHEME"), 1)
        self.assertIn('QT_QPA_PLATFORMTHEME "gtk"', text)
        self.assertIn('KDE_SESSION_VERSION "6"', text)
        self.assertIn(pc.NIRI_ENV_START, text)
        self.assertLess(text.index("environment {"), text.index(pc.NIRI_ENV_START))
        with patch.object(pc, "_detect_theme_env", return_value=THEME_ENV):
            pc.configure(self.env, "niri", enable=False)
        self.assertEqual(path.read_text(), original)

    def test_mangowc_theme_env_conf_and_toml_roundtrips(self):
        with patch.object(pc, "_detect_theme_env", return_value=THEME_ENV):
            paths = pc.configure(self.env, "mangowc")
        conf = self.config / "mango/config.conf"
        self.assertEqual(paths, [str(conf)])
        text = conf.read_text()
        for key, value in THEME_ENV.items():
            self.assertIn(f"env={key},{value}\n", text)
        with patch.object(pc, "_detect_theme_env", return_value=THEME_ENV):
            self.assertEqual(pc.configure(self.env, "mangowc", enable=False), [str(conf)])
        self.assertNotIn("ananta-mangowc", conf.read_text())
        conf.unlink()

        original = (
            "# my mango\n"
            "env=QT_QPA_PLATFORMTHEME,gtk\n"
            "env=USER_VAR,keep\n"
            "bind=Alt,Return,spawn,foot\nbind=SUPER,m,quit\n"
        )
        conf.write_text(original)
        with patch.object(pc, "_detect_theme_env", return_value=THEME_ENV):
            pc.configure(self.env, "mangowc")
        text = conf.read_text()
        self.assertEqual(text.count("env=QT_QPA_PLATFORMTHEME,"), 1)
        self.assertIn("env=QT_QPA_PLATFORMTHEME,gtk\n", text)
        self.assertIn("env=USER_VAR,keep\n", text)
        self.assertIn("env=KDE_SESSION_VERSION,6\n", text)
        self.assertIn("env=QT_QPA_PLATFORM,wayland;xcb\n", text)
        with patch.object(pc, "_detect_theme_env", return_value=THEME_ENV):
            pc.configure(self.env, "mangowc", enable=False)
        self.assertEqual(conf.read_text(), original)
        conf.unlink()

        toml_path = self.config / "mango/config.toml"
        original_toml = (
            '[global]\n'
            'xkb_rules_layout = "us"\n'
            '\n'
            '[bind.default]\n'
            '"SUPER+space" = "spawn,my-launcher"\n'
        )
        toml_path.write_text(original_toml)
        with patch.object(pc, "_detect_theme_env", return_value=THEME_ENV):
            paths = pc.configure(self.env, "mangowc")
        self.assertEqual(paths, [str(toml_path)])
        text = toml_path.read_text()
        self.assertEqual(text.count("[env]"), 1)
        self.assertIn("[env]\n", text)
        for key, value in THEME_ENV.items():
            self.assertIn(f'{key} = "{value}"\n', text)
        with patch.object(pc, "_detect_theme_env", return_value=THEME_ENV):
            self.assertEqual(pc.configure(self.env, "mangowc"), [])
            pc.configure(self.env, "mangowc", enable=False)
        self.assertEqual(toml_path.read_text(), original_toml)

        original_toml = (
            '[global]\n'
            'xkb_rules_layout = "us"\n'
            '\n'
            '[env]\n'
            'USER_VAR = "keep"\n'
            'QT_QPA_PLATFORMTHEME = "gtk"\n'
            '\n'
            '[bind.default]\n'
            '"SUPER+space" = "spawn,my-launcher"\n'
        )
        toml_path.write_text(original_toml)
        with patch.object(pc, "_detect_theme_env", return_value=THEME_ENV):
            pc.configure(self.env, "mangowc")
        text = toml_path.read_text()
        self.assertIn('USER_VAR = "keep"\n', text)
        self.assertEqual(text.count('QT_QPA_PLATFORMTHEME = "gtk"'), 1)
        self.assertNotIn('QT_QPA_PLATFORMTHEME = "kde"', text)
        self.assertEqual(text.count("[env]"), 1)
        self.assertIn('KDE_SESSION_VERSION = "6"\n', text)
        self.assertIn(pc.MANGO_ENV_START, text)
        self.assertLess(text.index("[env]"), text.index(pc.MANGO_ENV_START))
        with patch.object(pc, "_detect_theme_env", return_value=THEME_ENV):
            pc.configure(self.env, "mangowc", enable=False)
        self.assertEqual(toml_path.read_text(), original_toml)

    def test_labwc_theme_env_blocks_skip_user_env_and_restore(self):
        with patch.object(pc, "_detect_theme_env", return_value=THEME_ENV):
            paths = pc.configure(self.env, "labwc")
        env_path = self.config / "labwc/environment"
        self.assertIn(str(env_path), paths)
        text = env_path.read_text()
        self.assertIn(pc.LABWC_THEME_START, text)
        self.assertIn(pc.LABWC_THEME_END, text)
        for key, value in THEME_ENV.items():
            self.assertIn(f"{key}={value}\n", text)
        with patch.object(pc, "_detect_theme_env", return_value=THEME_ENV):
            self.assertEqual(pc.configure(self.env, "labwc", enable=False), paths)
        self.assertFalse(env_path.exists())

        folder = self.config / "labwc"
        folder.mkdir(parents=True, exist_ok=True)
        original_rc = (
            "<labwc_config>\n"
            "  <keyboard>\n"
            "    <default />\n"
            "  </keyboard>\n"
            "</labwc_config>\n"
        )
        (folder / "rc.xml").write_text(original_rc)
        original_env = "XCURSOR_THEME=Adwaita\nQT_QPA_PLATFORMTHEME=gtk\n"
        env_path.write_text(original_env)
        with patch.object(pc, "_detect_theme_env", return_value=THEME_ENV):
            pc.configure(self.env, "labwc", keyboard="br")
        text = env_path.read_text()
        self.assertIn("XCURSOR_THEME=Adwaita\n", text)
        self.assertIn("XKB_DEFAULT_LAYOUT=br\n", text)
        self.assertEqual(text.count("QT_QPA_PLATFORMTHEME="), 1)
        self.assertIn("QT_QPA_PLATFORMTHEME=gtk\n", text)
        self.assertIn("KDE_SESSION_VERSION=6\n", text)
        self.assertIn(pc.LABWC_KEYBOARD_START, text)
        self.assertIn(pc.LABWC_THEME_START, text)
        with patch.object(pc, "_detect_theme_env", return_value=THEME_ENV):
            self.assertEqual(pc.configure(self.env, "labwc"), [])
            self.assertIn("XKB_DEFAULT_LAYOUT=br\n", env_path.read_text())
            self.assertIn("KDE_SESSION_VERSION=6\n", env_path.read_text())
            pc.configure(self.env, "labwc", enable=False)
        self.assertEqual(env_path.read_text(), original_env)
        self.assertEqual((folder / "rc.xml").read_text(), original_rc)

    def test_disable_without_markers_is_noop(self):
        for compositor, relative in (
            ("niri", "niri/config.kdl"),
            ("mangowc", "mango/config.conf"),
            ("labwc", "labwc/rc.xml"),
        ):
            with self.subTest(compositor=compositor):
                path = self.config / relative
                path.parent.mkdir(parents=True, exist_ok=True)
                if compositor == "labwc":
                    path.write_text("<labwc_config><keyboard><default /></keyboard></labwc_config>\n")
                else:
                    path.write_text("# user\n")
                before = path.read_bytes()
                self.assertEqual(pc.configure(self.env, compositor, enable=False), [])
                self.assertEqual(path.read_bytes(), before)

    def test_native_motion_presets_generate_niri_and_mangowc_conf_and_toml(self):
        expected_niri = {
            "ananta": ('duration-ms 240', 'curve "cubic-bezier" 0.38 1.21 0.22 1'),
            "snappy": ('duration-ms 170', 'spring damping-ratio=0.906 stiffness=440 epsilon=0.0001'),
            "gentle": ('duration-ms 300', 'spring damping-ratio=0.868 stiffness=260 epsilon=0.0001'),
            "reduced": ('duration-ms 120', 'duration-ms 0'),
        }
        mango_values = {
            "ananta": ("zoom", 240, "0.86", "0.38,1.21,0.22,1"),
            "snappy": ("zoom", 170, "0.9", "0.38,1.21,0.22,1"),
            "gentle": ("zoom", 300, "0.92", "0.05,0.7,0.1,1"),
            "reduced": ("fade", 120, "1.0", "0.34,0.8,0.34,1"),
        }
        for profile, niri_lines in expected_niri.items():
            for compositor in ("niri", "mangowc"):
                formats = ("conf", "toml") if compositor == "mangowc" else ("kdl",)
                for format_name in formats:
                    with self.subTest(profile=profile, compositor=compositor,
                                      format=format_name):
                        home = self.root / f"{profile}-{compositor}-{format_name}"
                        home.mkdir()
                        env = {"HOME": str(home)}
                        config = home / ".config"
                        if format_name == "toml":
                            mango = config / "mango"
                            mango.mkdir(parents=True)
                            (mango / "config.toml").write_text(
                                '[global]\n\n[bind.default]\n"SUPER+x" = "spawn,foo"\n')
                        paths = configure_motion(self, env, compositor, profile)
                        path = Path(paths[0])
                        text = path.read_text()
                        if compositor == "niri":
                            self.assertIn("animations {", text)
                            self.assertIn(niri_lines[0], text)
                            self.assertIn(niri_lines[1], text)
                            if profile == "reduced":
                                self.assertIn('curve "linear"', text)
                        else:
                            mango_type, duration, ratio, curve = mango_values[profile]
                            if format_name == "toml":
                                self.assertIn(f'animation_type_open = "{mango_type}"', text)
                                self.assertIn(f"animation_duration_open = {duration}", text)
                                self.assertIn(f"zoom_initial_ratio = {ratio}", text)
                                self.assertIn(f"animation_curve_open = [{curve.replace(',', ', ')}]", text)
                                if profile != "ananta":
                                    self.assertIn("animation_duration_focus = 0", text)
                            else:
                                self.assertIn(f"animation_type_open={mango_type}", text)
                                self.assertIn(f"animation_duration_open={duration}", text)
                                self.assertIn(f"zoom_initial_ratio={ratio}", text)
                                self.assertIn(f"animation_curve_open={curve}", text)
                                if profile != "ananta":
                                    self.assertIn("animation_duration_focus=0", text)
                        before = path.read_bytes()
                        self.assertEqual(configure_motion(self, env, compositor, profile), [])
                        self.assertEqual(path.read_bytes(), before)

    def test_custom_and_none_do_not_inject_native_motion(self):
        for compositor in ("niri", "mangowc"):
            for profile in ("custom", None):
                with self.subTest(compositor=compositor, profile=profile):
                    home = self.root / f"custom-{compositor}-{profile}"
                    home.mkdir()
                    env = {"HOME": str(home)}
                    path = Path(configure_motion(self, env, compositor, profile)[0])
                    text = path.read_text()
                    if compositor == "niri":
                        self.assertNotIn("animations {", text)
                        self.assertNotIn(pc.NIRI_MOTION_START, text)
                    else:
                        self.assertNotIn("animation_duration_", text)
                        self.assertNotIn("animation_curve_", text)

    def test_invalid_motion_preset_fails_before_creating_home_or_config(self):
        for compositor in pc.COMPOSITORS:
            for profile in ("bad", 5, []):
                with self.subTest(compositor=compositor, profile=profile):
                    home = self.root / f"invalid-{compositor}-{type(profile).__name__}"
                    with self.assertRaises(pc.ConfigError) as raised:
                        configure_motion(self, {"HOME": str(home)}, compositor, profile)
                    self.assertIn("perfil", str(raised.exception).lower())
                    self.assertFalse(home.exists())

    def test_non_default_presets_preserve_global_animation_off(self):
        niri = self.config / "niri/config.kdl"
        niri.parent.mkdir(parents=True)
        niri.write_text('binds { Mod+T { spawn "foot"; } }\nanimations { off }\n')
        configure_motion(self, self.env, "niri", "snappy")
        self.assertIn("animations { off }", niri.read_text())
        self.assertNotIn("window-open", niri.read_text())

        mango = self.config / "mango/config.conf"
        mango.parent.mkdir(parents=True)
        mango.write_text("bind=Alt,Return,spawn,foot\nbind=SUPER,m,quit\nanimations=0\n")
        configure_motion(self, self.env, "mangowc", "reduced")
        self.assertIn("animations=0", mango.read_text())
        self.assertNotIn("animation_duration_open", mango.read_text())
        self.assertNotIn("animation_curve_open", mango.read_text())

    def test_existing_motion_and_backup_are_preserved_for_non_default_profile(self):
        niri = self.config / "niri/config.kdl"
        niri.parent.mkdir(parents=True)
        original_niri = (
            '// user\nbinds { Mod+T { spawn "foot"; } }\n'
            'animations { window-open { duration-ms 999; curve "linear"; } }\n')
        niri.write_text(original_niri)
        configure_motion(self, self.env, "niri", "gentle")
        after_niri = niri.read_bytes()
        backup = niri.with_name("config.kdl.ananta-backup")
        self.assertEqual(backup.read_bytes(), original_niri.encode())
        self.assertIn("duration-ms 999", after_niri.decode())
        self.assertNotIn("duration-ms 300", after_niri.decode())
        self.assertEqual(configure_motion(self, self.env, "niri", "gentle"), [])
        self.assertEqual(niri.read_bytes(), after_niri)
        self.assertEqual(backup.read_bytes(), original_niri.encode())

        mango = self.config / "mango/config.conf"
        mango.parent.mkdir(parents=True)
        original_mango = "bind=Alt,Return,spawn,foot\nanimation_duration_open=777\n"
        mango.write_text(original_mango)
        configure_motion(self, self.env, "mangowc", "snappy")
        after_mango = mango.read_bytes()
        backup = mango.with_name("config.conf.ananta-backup")
        self.assertEqual(backup.read_bytes(), original_mango.encode())
        self.assertIn(b"animation_duration_open=777", after_mango)
        self.assertNotIn(b"animation_duration_open=170", after_mango)
        self.assertEqual(configure_motion(self, self.env, "mangowc", "snappy"), [])
        self.assertEqual(mango.read_bytes(), after_mango)
        self.assertEqual(backup.read_bytes(), original_mango.encode())

    def test_omitted_motion_preset_preserves_selected_profile_without_previous(self):
        for compositor in ("niri", "mangowc"):
            with self.subTest(compositor=compositor):
                home = self.root / f"repair-{compositor}"
                home.mkdir()
                env = {"HOME": str(home)}
                path = Path(configure_motion(self, env, compositor, "snappy")[0])
                self.assertFalse(path.with_name(path.name + ".ananta-previous").exists())
                before = path.read_bytes()
                self.assertEqual(pc.configure(env, compositor), [])
                self.assertEqual(path.read_bytes(), before)

    def test_explicit_motion_preset_overrides_old_editor_preset_with_previous(self):
        for compositor in ("niri", "mangowc"):
            with self.subTest(compositor=compositor):
                home = self.root / f"override-{compositor}"
                home.mkdir()
                env = {"HOME": str(home)}
                path = Path(configure_motion(self, env, compositor, "snappy")[0])
                path.with_name(path.name + ".ananta-previous").write_text("old\n")
                configure_motion(self, env, compositor, "gentle")
                text = path.read_text()
                if compositor == "niri":
                    self.assertIn("duration-ms 300", text)
                    self.assertIn("stiffness=260", text)
                    self.assertNotIn("stiffness=440", text)
                else:
                    self.assertIn("animation_duration_open=300", text)
                    self.assertNotIn("animation_duration_open=170", text)

    def test_explicit_preset_reset_drops_all_mangowc_motion_editor_values(self):
        path = self.config / "mango/config.conf"
        path.parent.mkdir(parents=True)
        configure_motion(self, self.env, "mangowc", "snappy")
        text = path.read_text()
        text = text.replace("layer_animations=1", "layer_animations=0")
        text = text.replace("tag_animation_direction=1", "tag_animation_direction=0")
        text = text.replace("zoom_initial_ratio=0.9", "zoom_initial_ratio=0.77")
        path.write_text(text)
        path.with_name(path.name + ".ananta-previous").write_text("previous config\n")

        configure_motion(self, self.env, "mangowc", "gentle")

        repaired = path.read_text()
        self.assertIn("layer_animations=1", repaired)
        self.assertIn("tag_animation_direction=1", repaired)
        self.assertIn("zoom_initial_ratio=0.92", repaired)
        self.assertNotIn("layer_animations=0", repaired)
        self.assertNotIn("tag_animation_direction=0", repaired)
        self.assertNotIn("zoom_initial_ratio=0.77", repaired)

    def test_explicit_custom_and_none_do_not_restore_motion_from_previous(self):
        for compositor in ("niri", "mangowc"):
            for profile in ("custom", None):
                with self.subTest(compositor=compositor, profile=profile):
                    home = self.root / f"reset-{compositor}-{profile}"
                    home.mkdir()
                    env = {"HOME": str(home)}
                    path = Path(pc.configure(
                        env, compositor, keyboard="br-abnt2", motion_preset="snappy"
                    )[0])
                    path.with_name(path.name + ".ananta-previous").write_text("previous config\n")

                    configure_motion(self, env, compositor, profile)

                    repaired = path.read_text()
                    if compositor == "niri":
                        self.assertNotIn("animations {", repaired)
                        self.assertIn('layout "br"', repaired)
                        self.assertIn('variant "abnt2"', repaired)
                        self.assertNotIn("stiffness=440", repaired)
                    else:
                        self.assertNotIn("animation_duration_open", repaired)
                        self.assertNotIn("animation_curve_open", repaired)
                        self.assertIn("xkb_rules_layout=br", repaired)

    def test_labwc_ignores_native_motion_preset(self):
        pc.configure(self.env, "labwc")
        paths = [self.config / "labwc/rc.xml", self.config / "labwc/autostart"]
        before = [path.read_bytes() for path in paths]
        self.assertEqual(configure_motion(self, self.env, "labwc", "reduced"), [])
        self.assertEqual([path.read_bytes() for path in paths], before)
        self.assertNotIn(b"animation", before[0].lower())


_OPTIONAL_USR = Path(os.environ.get("ANANTA_TEST_PREFIX", "/usr"))


@unittest.skipUnless(os.environ.get("ANANTA_TEST_PREFIX"), "opt-in native config validation")
class OptionalCompositorValidationTests(unittest.TestCase):
    """Validate generated native syntax when local compositor binaries exist."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.root.mkdir(exist_ok=True)
        self.env = {"HOME": str(self.root)}
        self.binary_env = dict(
            os.environ,
            PATH=str(_OPTIONAL_USR / "bin") + os.pathsep + os.environ.get("PATH", ""),
            LD_LIBRARY_PATH=str(_OPTIONAL_USR / "lib"),
        )

    @unittest.skipUnless((_OPTIONAL_USR / "bin/niri").is_file(), "local niri unavailable")
    def test_niri_validates_generated_config(self):
        path = pc.configure(self.env, "niri", keyboard="br")[0]
        result = subprocess.run(
            [str(_OPTIONAL_USR / "bin/niri"), "validate", "-c", path],
            env=self.binary_env, capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stderr)

    @unittest.skipUnless((_OPTIONAL_USR / "bin/mango").is_file(), "local mango unavailable")
    def test_mango_validates_generated_conf_and_toml(self):
        conf = pc.configure(self.env, "mangowc", keyboard="br")[0]
        result = subprocess.run(
            [str(_OPTIONAL_USR / "bin/mango"), "-p", "-c", conf],
            env=self.binary_env, capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stderr)
        pc.configure(self.env, "mangowc", enable=False)
        Path(conf).unlink(missing_ok=True)
        Path(conf + ".ananta-backup").unlink(missing_ok=True)
        toml = self.root / ".config/mango/config.toml"
        toml.write_text('[global]\nxkb_rules_layout = "us"\n\n[bind.default]\n"SUPER+x" = "spawn,foo"\n')
        path = pc.configure(self.env, "mangowc", keyboard="pt")[0]
        self.assertEqual(path, str(toml))
        result = subprocess.run(
            [str(_OPTIONAL_USR / "bin/mango"), "-p", "-c", path],
            env=self.binary_env, capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
