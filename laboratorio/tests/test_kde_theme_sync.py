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
