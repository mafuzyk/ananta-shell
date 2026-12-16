#!/usr/bin/env python3
"""Testes do leitor somente-leitura de presets locais do end4-pC."""

from __future__ import annotations

import json
import os
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

LAB = Path(__file__).resolve().parents[1]
SCRIPT = LAB / "end4_presets.py"
sys.path.insert(0, str(LAB))

import end4_presets as presets  # noqa: E402

PNG_SIG = b"\x89PNG\r\n\x1a\n"
REAL_PRESETS = Path.home() / ".cache" / "quickshell" / "presets"

ENTRY_KEYS = {
    "id", "name", "wallpaper", "avatar", "preview", "width", "height",
    "scheme", "namedScheme", "bar", "dock", "widgets", "portrait", "portraitShape", "portraitSize", "clockSides", "zones",
}
BAR_KEYS = {
    "bottom", "vertical", "showBackground", "showFrame", "frameThickness",
    "frameColor", "borderless", "cornerStyle", "groups", "workspaceStyle",
}
DOCK_KEYS = {"enable", "hoverToReveal", "iconSize", "style"}
WIDGET_KEYS = {
    "enable", "x", "y", "style", "sizeMode", "vertical",
}


def check_modern_entry(case, entry):
    case.assertEqual(set(entry), ENTRY_KEYS | {"appearance", "clock", "glass", "lockWall"})
    case.assertEqual(set(entry["bar"]), BAR_KEYS | {"autoHide", "groupColor", "workspaces"})
    case.assertEqual(set(entry["dock"]), DOCK_KEYS | {"position", "magnify", "showBackground", "radius"})
    case.assertEqual(set(entry["appearance"]), {"uiBackground", "palette", "transparency", "fakeScreenRounding"})
    case.assertIn(entry["appearance"]["palette"]["polarity"], ("light", "dark"))
    case.assertEqual(set(entry["clock"]), {"style", "digital", "daily", "cookie", "quote"})
    case.assertEqual(set(entry["glass"]), {"enable", "haze", "rimWidth", "tint", "tintStrength"})
    case.assertIsInstance(entry["lockWall"], str)


def png(width: int, height: int) -> bytes:
    return (
        PNG_SIG
        + struct.pack(">I", 13)
        + b"IHDR"
        + struct.pack(">II", width, height)
        + b"\x08\x06\x00\x00\x00"
    )


def write_png(path: Path, width: int = 640, height: int = 360) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(png(width, height))


def write_json(path: Path, data) -> None:
    path.write_text(json.dumps(data), encoding="utf-8")


def preset_data(assets: Path, pid: str = "demo", *, wallpaper: str | None = None) -> dict:
    write_png(assets / pid / "wp.png")
    write_png(assets / pid / "preview.png", 800, 450)
    write_png(assets / pid / "avatar.png", 32, 32)
    return {
        "background": {
            "wallpaperPath": wallpaper or str(assets / pid / "wp.png"),
            "widgets": {"clock": {"enable": True, "x": 1, "y": 2, "style": "digital"}},
        },
        "profile": {"avatarPicture": str(assets / pid / "avatar.png")},
        "appearance": {"palette": {"type": "scheme-content", "namedScheme": "nord"}},
        "bar": {"bottom": True, "layouts": {"leftLayout": ["a"]}},
        "dock": {"enable": True, "iconSize": 33, "style": "hug"},
    }


class TempPresets(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="end4-presets-")
        self.root = Path(self.tmp.name)
        self.assets = self.root / "assets"
        self.assets.mkdir()

    def tearDown(self):
        self.tmp.cleanup()

    def test_missing_or_file_directory_is_empty(self):
        self.assertEqual(presets.scan(self.root / "missing"), [])
        target = self.root / "not-a-dir"
        target.write_text("x", encoding="utf-8")
        self.assertEqual(presets.scan(target), [])

    def test_invalid_json_is_skipped(self):
        (self.root / "bad.json").write_text("{", encoding="utf-8")
        write_json(self.root / "array.json", [])
        write_json(self.root / "no-wallpaper.json", {"background": {}})
        self.assertEqual(presets.scan(self.root), [])

    def test_remaps_basename_in_moved_copy(self):
        write_png(self.assets / "demo" / "wp.png")
        data = preset_data(self.assets)
        data["background"]["wallpaperPath"] = "/other/machine/assets/demo/wp.png"
        write_json(self.root / "demo.json", data)

        entry = presets.scan(self.root)[0]
        self.assertEqual(entry["id"], "demo")
        self.assertEqual(entry["name"], "Demo")
        self.assertEqual(
            entry["wallpaper"], str((self.assets / "demo" / "wp.png").resolve())
        )

    def test_missing_or_external_wallpaper_is_skipped(self):
        write_json(
            self.root / "missing.json",
            {"background": {"wallpaperPath": str(self.assets / "missing" / "wp.png")}},
        )
        outside = self.root / "outside.png"
        write_png(outside)
        write_json(
            self.root / "outside.json",
            {"background": {"wallpaperPath": str(outside)}},
        )
        self.assertEqual(presets.scan(self.root), [])

    def test_symlink_escaping_assets_is_skipped(self):
        outside = self.root / "outside.png"
        write_png(outside)
        target = self.assets / "demo" / "wp.png"
        target.parent.mkdir(parents=True)
        try:
            target.symlink_to(outside)
        except OSError as error:
            self.skipTest(f"symlinks indisponíveis: {error}")
        write_json(
            self.root / "demo.json",
            {"background": {"wallpaperPath": str(target)}},
        )
        self.assertEqual(presets.scan(self.root), [])

    def test_current_preset_includes_tone_frame_glass_and_dock(self):
        data = preset_data(self.assets)
        data["appearance"].update(uiBackground="oled", fakeScreenRounding=1)
        data["appearance"]["palette"]["polarity"] = "light"
        data["background"]["widgets"]["glass"] = {"enable": True, "tintStrength": 1.5}
        data["background"]["widgets"]["clock"]["cookie"] = {"sides": 10}
        data["bar"].update(showFrame=True, frameThickness=8, autoHide={"enable": True})
        data["dock"].update(position="right", radius=72)
        write_json(self.root / "demo.json", data)
        entry, = presets.scan(self.root)
        check_modern_entry(self, entry)
        self.assertEqual(entry["appearance"]["palette"]["polarity"], "light")
        self.assertEqual(entry["appearance"]["uiBackground"], "oled")
        self.assertEqual(entry["appearance"]["fakeScreenRounding"], 1)
        self.assertEqual(entry["bar"]["frameThickness"], 8)
        self.assertTrue(entry["bar"]["autoHide"]["enable"])
        self.assertEqual(entry["glass"]["tintStrength"], 1)
        self.assertEqual(entry["clock"]["cookie"]["sides"], 10)
        self.assertEqual(entry["dock"]["position"], "right")
        self.assertEqual(entry["dock"]["radius"], 64)

    def test_maps_fields_and_discards_malformed_values(self):
        data = preset_data(self.assets)
        data["background"]["widgets"] = {
            "clock": {
                "enable": True,
                "x": 10,
                "y": 20,
                "style": "pixel",
                "digital": {"vertical": True},
            },
            "calendar": {
                "enable": False,
                "x": -3,
                "y": 4,
                "sizeMode": "2x3",
                "vertical": True,
            },
            "media": {"enable": True, "x": 1, "y": 2, "style": "cookie", "sizeMode": "1x2"},
            "weather": {},
            "userCard": "malformed",
            "resources": {"enable": True, "vertical": True, "x": 5, "y": 6},
            "timers": {"enable": True, "x": "7", "y": 7},
            "visualizer": {"enable": True, "style": "bars"},
        }
        data["bar"] = {
            "bottom": True,
            "vertical": "false",
            "showBackground": True,
            "showFrame": False,
            "frameThickness": "8",
            "frameColor": 3,
            "borderless": None,
            "cornerStyle": True,
            "layouts": {
                "leftLayout": ["a", 2, "b"],
                "middleLayout": "bad",
                "rightLayout": ["c"],
            },
            "workspaces": {"style": "gnome"},
        }
        data["dock"] = {
            "enable": True,
            "hoverToReveal": False,
            "iconSize": True,
            "style": "float",
        }
        write_json(self.root / "demo.json", data)

        entry = presets.scan(self.root)[0]
        self.assertEqual(set(entry), ENTRY_KEYS)
        self.assertEqual(set(entry["bar"]), BAR_KEYS)
        self.assertEqual(set(entry["dock"]), DOCK_KEYS)
        self.assertEqual(set(entry["widgets"]), set(presets.WIDGET_KEYS))
        for widget in entry["widgets"].values():
            self.assertEqual(set(widget), WIDGET_KEYS)

        self.assertEqual(entry["scheme"], "content")
        self.assertEqual(entry["namedScheme"], "nord")
        self.assertEqual(entry["width"], 800)
        self.assertEqual(entry["height"], 450)
        self.assertEqual(entry["bar"]["vertical"], False)
        self.assertEqual(entry["bar"]["frameThickness"], 0)
        self.assertEqual(entry["bar"]["frameColor"], "")
        self.assertEqual(entry["bar"]["borderless"], "")
        self.assertEqual(entry["bar"]["cornerStyle"], 0)
        self.assertEqual(entry["bar"]["groups"], [["a", "b"], [], ["c"]])
        self.assertEqual(entry["bar"]["workspaceStyle"], "gnome")
        self.assertEqual(entry["dock"]["iconSize"], 0)
        self.assertEqual(entry["dock"]["style"], "float")

        clock = entry["widgets"]["clock"]
        self.assertEqual((clock["x"], clock["y"], clock["style"]), (10, 20, "pixel"))
        self.assertEqual(clock["vertical"], True)
        self.assertEqual(entry["widgets"]["calendar"]["x"], -3)
        self.assertEqual(entry["widgets"]["media"]["style"], "cookie")
        self.assertEqual(entry["widgets"]["timers"]["x"], 0)
        self.assertEqual(entry["widgets"]["timers"]["y"], 7)
        self.assertEqual(entry["widgets"]["visualizer"]["style"], "bars")
        self.assertEqual(
            entry["widgets"]["userCard"],
            {"enable": False, "x": 0, "y": 0, "style": "", "sizeMode": "", "vertical": False},
        )

    def test_preview_fallback_and_avatar_rules(self):
        data = preset_data(self.assets)
        (self.assets / "demo" / "preview.png").unlink()
        write_json(self.root / "demo.json", data)
        entry = presets.scan(self.root)[0]
        self.assertEqual(entry["preview"], "")
        self.assertEqual((entry["width"], entry["height"]), (1920, 1080))
        self.assertEqual(
            entry["avatar"], str((self.assets / "demo" / "avatar.png").resolve())
        )

        (self.assets / "demo" / "preview.png").write_bytes(b"not a png")
        write_json(self.root / "demo.json", data)
        entry = presets.scan(self.root)[0]
        self.assertEqual(
            entry["preview"], str((self.assets / "demo" / "preview.png").resolve())
        )
        self.assertEqual((entry["width"], entry["height"]), (1920, 1080))

        data["profile"]["avatarPicture"] = 12
        write_json(self.root / "demo.json", data)
        self.assertEqual(presets.scan(self.root)[0]["avatar"], "")

    def test_avatar_symlink_escaping_assets_is_empty(self):
        data = preset_data(self.assets)
        outside = self.root / "avatar.png"
        write_png(outside, 16, 16)
        link = self.assets / "demo" / "avatar-link.png"
        try:
            link.symlink_to(outside)
        except OSError as error:
            self.skipTest(f"symlinks indisponíveis: {error}")
        data["profile"]["avatarPicture"] = str(link)
        write_json(self.root / "demo.json", data)
        self.assertEqual(presets.scan(self.root)[0]["avatar"], "")

    def test_oversized_json_is_skipped(self):
        data = preset_data(self.assets)
        data["padding"] = "x" * presets.MAX_JSON_BYTES
        write_json(self.root / "demo.json", data)
        self.assertEqual(presets.scan(self.root), [])

    def test_cli_prints_one_json_line(self):
        data = preset_data(self.assets)
        write_json(self.root / "demo.json", data)
        result = subprocess.run(
            [sys.executable, "-B", str(SCRIPT), str(self.root)],
            capture_output=True,
            text=True,
            check=True,
        )
        self.assertEqual(result.stderr, "")
        self.assertEqual(len(result.stdout.splitlines()), 1)
        self.assertEqual(json.loads(result.stdout), presets.scan(self.root))
        self.assertTrue(result.stdout.endswith("\n"))

        empty = subprocess.run(
            [sys.executable, "-B", str(SCRIPT), str(self.root / "missing")],
            capture_output=True,
            text=True,
            check=True,
        )
        self.assertEqual(empty.stdout, "[]\n")


@unittest.skipUnless(os.environ.get("JAY_TEST_REAL_END4")=="1" and REAL_PRESETS.is_dir(),
                     "cache pessoal do end4-pC desativado (use JAY_TEST_REAL_END4=1 apenas de propósito)")
class RealPresets(unittest.TestCase):
    """Lê os três presets instalados, sem criar ou alterar arquivos."""

    def test_three_installed_presets(self):
        before = sorted(
            (str(path.relative_to(REAL_PRESETS)), path.stat().st_size)
            for path in REAL_PRESETS.rglob("*")
            if path.is_file()
        )
        result = presets.scan(REAL_PRESETS)
        after = sorted(
            (str(path.relative_to(REAL_PRESETS)), path.stat().st_size)
            for path in REAL_PRESETS.rglob("*")
            if path.is_file()
        )
        self.assertEqual(before, after)

        by_id = {entry["id"]: entry for entry in result}
        self.assertEqual(set(by_id), {"yachiyo", "pctrade--Ryuko", "pctrade--nord"})
        self.assertEqual(by_id["yachiyo"]["name"], "Yachiyo")
        self.assertEqual(by_id["pctrade--Ryuko"]["name"], "Ryuko")
        self.assertEqual(by_id["pctrade--nord"]["name"], "Nord")
        self.assertEqual(by_id["yachiyo"]["scheme"], "rainbow")
        self.assertEqual(by_id["pctrade--Ryuko"]["scheme"], "content")
        self.assertEqual(by_id["pctrade--nord"]["scheme"], "auto")
        self.assertEqual(by_id["pctrade--nord"]["namedScheme"], "nord")

        for entry in result:
            check_modern_entry(self, entry)
            self.assertEqual(set(entry["widgets"]), set(presets.WIDGET_KEYS))
            self.assertTrue(Path(entry["wallpaper"]).is_file())
            self.assertTrue(Path(entry["wallpaper"]).is_relative_to(REAL_PRESETS / "assets"))
            if entry["avatar"]:
                self.assertTrue(Path(entry["avatar"]).is_file())
            self.assertTrue(Path(entry["preview"]).is_file())
            self.assertGreater(entry["width"], 0)
            self.assertGreater(entry["height"], 0)
            for widget in entry["widgets"].values():
                self.assertEqual(set(widget), WIDGET_KEYS)
                self.assertIsInstance(widget["enable"], bool)
                self.assertIsInstance(widget["x"], int)
                self.assertIsInstance(widget["y"], int)
                self.assertIsInstance(widget["style"], str)
                self.assertIsInstance(widget["sizeMode"], str)
                self.assertIsInstance(widget["vertical"], bool)


if __name__ == "__main__":
    unittest.main()
