"""Testes de unidade de kde_theme_sync.py e KDE_SESSION_VERSION em daily_session."""
from __future__ import annotations

import configparser
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

LAB = Path(__file__).resolve().parents[1]
if str(LAB) not in sys.path:
    sys.path.insert(0, str(LAB))

import daily_session as daily
import kde_theme_sync as ksync
import palette_export as pe

MAOMAO_DARK = {
    "primary": "#b8cac8",
    "secondary": "#bec9c7",
    "tertiary": "#b0ccc9",
    "primary_container": "#394a49",
    "on_primary": "#233332",
    "surface": "#121413",
    "on_surface": "#e3e2e1",
    "surface_container_highest": "#343535",
    "source_color": "#1d4442",
}

LIGHT_PALETTE = {
    "primary": "#2c6b66",
    "secondary": "#4a6360",
    "tertiary": "#46617a",
    "primary_container": "#b2efea",
    "on_primary": "#ffffff",
    "surface": "#f5fbfa",
    "on_surface": "#171d1c",
    "surface_container_highest": "#dde4e3",
    "source_color": "#1d4442",
}


def _rgb_to_hex(triplet: str) -> str:
    r, g, b = (int(p) for p in triplet.split(","))
    return f"#{r:02x}{g:02x}{b:02x}"


class KdeThemeSyncTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name) / "user"
        self.home.mkdir(mode=0o700)
        self.cfg = self.home / ".config"
        self.data = self.home / ".local/share"
        self.cfg.mkdir(parents=True, mode=0o700)
        self.data.mkdir(parents=True, mode=0o700)
        self.env = {
            "HOME": str(self.home),
            "XDG_CONFIG_HOME": str(self.cfg),
            "XDG_DATA_HOME": str(self.data),
        }

    def test_restrictive_modes_survive_sync(self):
        paths=[self.cfg/name for name in ('kdeglobals','gtk-3.0/settings.ini','gtk-3.0/gtk.css','gtk-4.0/settings.ini','qt6ct/qt6ct.conf')]
        for path in paths:
            path.parent.mkdir(exist_ok=True)
            path.touch(mode=0o600)
        ksync.sync(MAOMAO_DARK,True,env=self.env,notify=False)
        for path in paths:
            self.assertEqual(path.stat().st_mode & 0o777,0o600,path)

    def test_dark_and_light_schemes_guarantee_readable_contrast_everywhere(self):
        for dark, palette in ((True, MAOMAO_DARK), (False, LIGHT_PALETTE)):
            text, sections, digest = ksync.render_scheme(palette, dark)
            self.assertEqual(len(digest), 40)
            self.assertIn("Name=Ananta\n", text)
            self.assertIn("ColorScheme=Ananta\n", text)
            for name in ("Colors:Window", "Colors:View", "Colors:Button", "Colors:Selection",
                         "Colors:Tooltip", "Colors:Complementary", "Colors:Header", "Colors:Header][Inactive"):
                kv = dict(line.split("=", 1) for line in sections[name])
                bg = _rgb_to_hex(kv["BackgroundNormal"])
                fg = _rgb_to_hex(kv["ForegroundNormal"])
                ratio = pe._contrast(bg, fg)
                self.assertGreaterEqual(ratio, 4.5, f"{name} dark={dark} bg={bg} fg={fg} ratio={ratio:.2f}")
                if dark and name != "Colors:Selection":
                    # Dark mode must never produce near-black foreground text on dark surfaces.
                    self.assertGreater(pe._luminance(fg), 0.35, f"{name} dark fg too dark: {fg}")

    def test_sync_preserves_user_kdeglobals_and_dolphinrc_settings(self):
        kdeglobals = self.cfg / "kdeglobals"
        kdeglobals.write_text(
            "[Colors:View]\nBackgroundNormal=14,14,14\nForegroundNormal=0,0,0\n\n"
            "[General]\nColorScheme=MatugenShell\nColorSchemeHash=oldhash\n"
            "font=GohuFont uni14 Nerd Font,11,-1,5,400,0,0,0,0,0,0,0,0,0,0,1\n"
            "fixed=GohuFont uni14 Nerd Font Mono,11,-1,5,400,0,0,0,0,0,0,0,0,0,0,1\n\n"
            "[Icons]\nTheme=breeze-dark\n\n"
            "[KDE]\ncontrast=4\n",
            encoding="utf-8",
        )
        dolphinrc = self.cfg / "dolphinrc"
        dolphinrc.write_text(
            "[General]\nVersion=202\n\n"
            "[MainWindow]\nMenuBar=Disabled\n\n"
            "[UiSettings]\nColorScheme=MatugenShell\n",
            encoding="utf-8",
        )

        result = ksync.sync(MAOMAO_DARK, True, env=self.env, notify=False)
        self.assertTrue(result["ok"])
        self.assertEqual(result["scheme"], "Ananta")

        scheme_file = self.data / "color-schemes/Ananta.colors"
        self.assertTrue(scheme_file.is_file())
        self.assertIn("ColorScheme=Ananta", scheme_file.read_text(encoding="utf-8"))

        merged_kde = kdeglobals.read_text(encoding="utf-8")
        self.assertIn("ColorScheme=Ananta\n", merged_kde)
        self.assertIn(f"ColorSchemeHash={result['hash']}\n", merged_kde)
        self.assertNotIn("oldhash", merged_kde)
        self.assertIn("font=GohuFont uni14 Nerd Font,11,-1,5,400,0,0,0,0,0,0,0,0,0,0,1\n", merged_kde)
        self.assertIn("fixed=GohuFont uni14 Nerd Font Mono,11,-1,5,400,0,0,0,0,0,0,0,0,0,0,1\n", merged_kde)
        self.assertIn("[Icons]\nTheme=breeze-dark\n", merged_kde)
        self.assertIn("[KDE]\ncontrast=4\n", merged_kde)
        self.assertIn("[Colors:Header]\n", merged_kde)
        self.assertIn("[Colors:Header][Inactive]\n", merged_kde)

        merged_dolphin = dolphinrc.read_text(encoding="utf-8")
        self.assertIn("Version=202\n", merged_dolphin)
        self.assertIn("MenuBar=Disabled\n", merged_dolphin)
        self.assertIn("[UiSettings]\nColorScheme=Ananta\n", merged_dolphin)
        self.assertNotIn("MatugenShell", merged_dolphin)

        # Ensure no leftover temp files remain.
        self.assertFalse(list(self.cfg.glob(".ananta-kde-*")))
        self.assertFalse(list((self.data / "color-schemes").glob(".ananta-kde-*")))

    def test_sync_refuses_isolated_environments_and_symlinks(self):
        for flag in ("MAFU_NESTED", "ANANTA_GUEST"):
            with self.assertRaises(ValueError):
                ksync.sync(MAOMAO_DARK, True, env={**self.env, flag: "1"}, notify=False)
        with self.assertRaises(ValueError):
            ksync.sync(MAOMAO_DARK, True, env={"HOME": "/nonexistent"}, notify=False)
        evil = self.home / "outside.txt"
        evil.write_text("keep", encoding="utf-8")
        (self.cfg / "kdeglobals").symlink_to(evil)
        with self.assertRaises(ValueError):
            ksync.sync(MAOMAO_DARK, True, env=self.env, notify=False)
        self.assertEqual(evil.read_text(encoding="utf-8"), "keep")

    def test_cli_isolated_mode_roundtrip(self):
        payload = json.dumps({"colors": MAOMAO_DARK, "dark": True})
        proc = subprocess.run(
            [sys.executable, "-ISB", str(LAB / "kde_theme_sync.py")],
            input=payload,
            capture_output=True,
            text=True,
            env={**self.env, "PATH": "/usr/bin:/bin", "LC_ALL": "C.UTF-8"},
            timeout=10,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        data = json.loads(proc.stdout)
        self.assertTrue(data["ok"])
        self.assertTrue((self.data / "color-schemes/Ananta.colors").is_file())
        self.assertTrue((self.cfg / "kdeglobals").is_file())

    def test_detect_theme_env_variants(self):
        plugin = Path(self.home) / "plugins"
        plugin.mkdir()
        menu_dir = Path(self.home) / "menus"
        menu_dir.mkdir()
        menu = menu_dir / "plasma-applications.menu"
        menu.write_text("<Menu/>", encoding="utf-8")

        (plugin / "KDEPlasmaPlatformTheme6.so").write_text("kde", encoding="utf-8")
        self.assertEqual(
            ksync.detect_theme_env(plugin_dirs=(str(plugin),), menu_paths=(str(menu),)),
            {
                "QT_QPA_PLATFORMTHEME": "kde",
                "KDE_SESSION_VERSION": "6",
                "XDG_MENU_PREFIX": "plasma-",
                "QT_QPA_PLATFORM": "wayland;xcb",
            },
        )
        (plugin / "KDEPlasmaPlatformTheme6.so").unlink()
        (plugin / "libqt6ct.so").write_text("qt6ct", encoding="utf-8")
        self.assertEqual(
            ksync.detect_theme_env(plugin_dirs=(str(plugin),), menu_paths=()),
            {"QT_QPA_PLATFORMTHEME": "qt6ct", "QT_QPA_PLATFORM": "wayland;xcb"},
        )
        (plugin / "libqt6ct.so").unlink()
        self.assertEqual(
            ksync.detect_theme_env(plugin_dirs=(str(plugin),), menu_paths=()), {}
        )

    def test_merge_kdeglobals_breeze_defaults_and_custom_preservation(self):
        _, sections, digest = ksync.render_scheme(MAOMAO_DARK, True)
        text = ksync.merge_kdeglobals(
            "[KDE]\ncontrast=4\n\n[Icons]\nTheme=Papirus-Dark\n",
            sections, digest, dark=True, breeze_style=True, breeze_icons=True,
        )
        self.assertIn("widgetStyle=Breeze\n", text)
        self.assertIn("Theme=Papirus-Dark\n", text)
        self.assertNotIn("breeze-dark", text)

        text = ksync.merge_kdeglobals(
            "", sections, digest, dark=False, breeze_style=True, breeze_icons=True,
        )
        self.assertIn("[KDE]\nwidgetStyle=Breeze\n", text)
        self.assertIn("[Icons]\nTheme=breeze\n", text)

        text = ksync.merge_kdeglobals(
            "[KDE]\nwidgetStyle=kvantum\n\n[Icons]\nTheme=breeze-dark\n",
            sections, digest, dark=False, breeze_style=True, breeze_icons=True,
        )
        self.assertIn("widgetStyle=kvantum\n", text)
        self.assertNotIn("widgetStyle=Breeze", text)
        self.assertIn("Theme=breeze\n", text)

        text = ksync.merge_kdeglobals(
            "[Icons]\nTheme=Papirus\n", sections, digest, dark=True,
            breeze_style=False, breeze_icons=True,
        )
        self.assertIn("Theme=Papirus\n", text)
        self.assertNotIn("widgetStyle=Breeze", text)

    def test_gtk3_gtk4_sync_colors_managed_block_settings_and_idempotence(self):
        roles = pe.derive_roles(pe.validate_colors(MAOMAO_DARK), True)
        gtk3 = self.cfg / "gtk-3.0"
        gtk3.mkdir(parents=True)
        (gtk3 / "gtk.css").write_text(
            "@import 'colors.css';\n/* user css */\n.window { padding: 2px; }\n",
            encoding="utf-8",
        )
        (gtk3 / "settings.ini").write_text(
            "[Settings]\ngtk-font-name=Cantarell 11\ngtk-icon-theme-name=Papirus-Dark\n",
            encoding="utf-8",
        )
        gtk4 = self.cfg / "gtk-4.0"
        gtk4.mkdir(parents=True)
        (gtk4 / "gtk.css").write_text("/* gtk4 user */\n", encoding="utf-8")

        result = ksync.sync_gtk(
            roles, True, self.cfg, self.env, notify=False, breeze_icons=True,
        )
        self.assertFalse(result["gsettings"])
        for version in ("3", "4"):
            folder = self.cfg / f"gtk-{version}.0"
            colors = (folder / "ananta-colors.css").read_text(encoding="utf-8")
            self.assertIn("@define-color accent_color #b8cac8;", colors)
            self.assertIn("@define-color theme_bg_color_breeze #121413;", colors)
            self.assertIn("@define-color theme_fg_color_breeze #e3e2e1;", colors)
            self.assertIn("@define-color success_color_breeze #", colors)
            self.assertIn("@define-color theme_button_decoration_focus_breeze #b8cac8;", colors)
            css = (folder / "gtk.css").read_text(encoding="utf-8")
            self.assertIn('/* >>> ananta-theme >>> */\n@import url("ananta-colors.css");\n/* <<< ananta-theme <<< */\n', css)
            self.assertEqual(css.count("ananta-theme >>>"), 1)
            settings = (folder / "settings.ini").read_text(encoding="utf-8")
            self.assertIn("gtk-application-prefer-dark-theme=true\n", settings)
        gtk3_css = (gtk3 / "gtk.css").read_text(encoding="utf-8")
        self.assertIn("@import 'colors.css';", gtk3_css)
        self.assertIn("/* user css */", gtk3_css)
        self.assertLess(gtk3_css.index("@import 'colors.css';"), gtk3_css.index("/* >>> ananta-theme >>> */"))
        settings3 = (gtk3 / "settings.ini").read_text(encoding="utf-8")
        self.assertIn("gtk-icon-theme-name=Papirus-Dark\n", settings3)
        self.assertIn("gtk-font-name=Cantarell 11\n", settings3)
        settings4 = (gtk4 / "settings.ini").read_text(encoding="utf-8")
        self.assertIn("gtk-icon-theme-name=breeze-dark\n", settings4)
        self.assertIn("gtk-application-prefer-dark-theme=true\n", settings4)

        # Idempotent: a second pass changes nothing.
        before = {p: p.read_bytes() for p in self.cfg.glob("gtk-*/*")}
        ksync.sync_gtk(roles, True, self.cfg, self.env, notify=False, breeze_icons=True)
        after = {p: p.read_bytes() for p in self.cfg.glob("gtk-*/*")}
        self.assertEqual(before, after)

        # Light mode flips managed Breeze icons and theme flag only.
        (gtk4 / "settings.ini").write_text(
            "[Settings]\ngtk-icon-theme-name=breeze-dark\n", encoding="utf-8",
        )
        ksync.sync_gtk(roles, False, self.cfg, self.env, notify=False, breeze_icons=True)
        light_settings = (gtk4 / "settings.ini").read_text(encoding="utf-8")
        self.assertIn("gtk-application-prefer-dark-theme=false\n", light_settings)
        self.assertIn("gtk-icon-theme-name=breeze\n", light_settings)

    def test_sync_qt6ct_writes_colors_and_updates_appearance(self):
        conf = self.cfg / "qt6ct/qt6ct.conf"
        conf.parent.mkdir(parents=True)
        conf.write_text(
            "[Appearance]\nstyle=Fusion\ncustom_palette=false\n\n[Fonts]\nfixed=Foo\n",
            encoding="utf-8",
        )
        result = ksync.sync(
            MAOMAO_DARK, True, env={**self.env, "QT_QPA_PLATFORMTHEME": "qt6ct"},
            notify=False, include_gtk=False, breeze_style=False, breeze_icons=False,
        )
        self.assertIn("qt6ct", result["qtct"])
        colors = self.cfg / "qt6ct/colors/Ananta.conf"
        self.assertTrue(colors.is_file())
        text = colors.read_text(encoding="utf-8")
        self.assertIn("[ColorScheme]", text)
        self.assertIn("active_colors=", text)
        updated = conf.read_text(encoding="utf-8")
        self.assertIn("style=Fusion\n", updated)
        self.assertIn("custom_palette=true\n", updated)
        self.assertIn(f"color_scheme_path={colors}\n", updated)
        self.assertIn("fixed=Foo\n", updated)
        self.assertFalse((self.cfg / "qt5ct").exists())

    def test_resolve_install_palette_state_default_and_symlink_rejection(self):
        colors, dark = ksync.resolve_install_palette(self.env)
        self.assertEqual(colors, ksync.DEFAULT_PALETTE)
        self.assertTrue(dark)

        state = self.home / ".local/state"
        saved = state / "ananta/daily/shell.json"
        saved.parent.mkdir(parents=True)
        saved.write_text(json.dumps({"colors": LIGHT_PALETTE}), encoding="utf-8")
        colors, dark = ksync.resolve_install_palette(self.env)
        self.assertEqual(colors, pe.validate_colors(LIGHT_PALETTE))
        self.assertFalse(dark)

        saved.unlink()
        editor = state / "ananta/editor/shell.json"
        editor.parent.mkdir(parents=True, exist_ok=True)
        editor.write_text(json.dumps({"colors": MAOMAO_DARK}), encoding="utf-8")
        colors, dark = ksync.resolve_install_palette(self.env)
        self.assertEqual(colors, pe.validate_colors(MAOMAO_DARK))
        self.assertTrue(dark)

        outside = self.home / "outside.json"
        outside.write_text(json.dumps({"colors": LIGHT_PALETTE}), encoding="utf-8")
        editor.unlink()
        editor.symlink_to(outside)
        self.assertEqual(
            ksync.resolve_install_palette(self.env), (ksync.DEFAULT_PALETTE, True)
        )

    def test_apply_on_install_writes_theme_and_skips_isolated_homes(self):
        result = ksync.apply_on_install(self.env)
        self.assertTrue(result["ok"])
        self.assertTrue((self.data / "color-schemes/Ananta.colors").is_file())
        self.assertTrue((self.cfg / "kdeglobals").is_file())
        self.assertTrue((self.cfg / "gtk-3.0/ananta-colors.css").is_file())
        self.assertTrue((self.cfg / "gtk-4.0/ananta-colors.css").is_file())
        for extra in ({"MAFU_NESTED": "1"}, {"ANANTA_GUEST": "1"},
                      {"HOME": "/nonexistent"}):
            env = {**self.env, **extra}
            self.assertEqual(
                ksync.apply_on_install(env), {"ok": False, "skipped": True}
            )
        link_home = Path(self.home).parent / "linked-home"
        link_home.symlink_to(self.home, target_is_directory=True)
        self.assertEqual(
            ksync.apply_on_install({"HOME": str(link_home), "XDG_CONFIG_HOME": str(self.cfg),
                                    "XDG_DATA_HOME": str(self.data)}),
            {"ok": False, "skipped": True},
        )

    def test_desktop_env_sets_kde_session_version_when_kde_platform_theme_active(self):
        def fake_attach(clean, _exe):
            return {**clean, "ANANTA_SESSION_ROLE": "attached", "ANANTA_SESSION_BACKEND": "hyprland"}

        base = {
            "HOME": str(self.home),
            "XDG_RUNTIME_DIR": str(self.home),
            "HYPRLAND_INSTANCE_SIGNATURE": "sig",
            "WAYLAND_DISPLAY": "wayland-1",
            "QT_QPA_PLATFORMTHEME": "kde",
        }
        with patch.object(daily.identity, "hyprland_desktop", side_effect=fake_attach):
            out = daily.desktop_env(base)
        self.assertEqual(out.get("KDE_SESSION_VERSION"), "6")

        with patch.object(daily.identity, "hyprland_desktop", side_effect=fake_attach):
            preserved = daily.desktop_env({**base, "KDE_SESSION_VERSION": "6"})
        self.assertEqual(preserved.get("KDE_SESSION_VERSION"), "6")

        without_kde = dict(base)
        without_kde.pop("QT_QPA_PLATFORMTHEME")
        with patch.object(daily.identity, "hyprland_desktop", side_effect=fake_attach):
            plain = daily.desktop_env(without_kde)
        self.assertNotIn("KDE_SESSION_VERSION", plain)


if __name__ == "__main__":
    unittest.main()
