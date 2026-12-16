"""Ananta utilities. No real captures, devices, clipboard or user profile."""
from __future__ import annotations

import io
import os
from pathlib import Path
import socket
import stat
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zlib

LAB = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(LAB))
import app_icons
import jay_config as cfg
import bindings
import screenshot
import session_tools


def image(width=12, height=7):
    def chunk(name, data=b""):
        return (struct.pack(">I", len(data)) + name + data +
                struct.pack(">I", zlib.crc32(name + data)))

    rows = b"".join(b"\x00" +
                     b"".join(bytes((x, y, 42)) for x in range(width)) for y in range(height))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND"))


class CaptureTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="mafu-", dir="/tmp")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.home = self.root / "home"
        self.home.mkdir(mode=0o700)
        self.env = {"HOME": str(self.home), "JAY_SHELL_SESSION": "1", "WAYLAND_DISPLAY": "wayland-1000",
                    "XDG_RUNTIME_DIR": str(self.root), "MAFU_NESTED": "1",
                    "ANANTA_GRIM": "/test/grim", "ANANTA_WL_COPY": "/test/wl-copy"}
        self.commands = []
        self.png = image()
        self.copied = None
        mock = patch.object(screenshot, "_tool", side_effect=lambda env, key, expected: env.get(key, ""))
        mock.start()
        self.addCleanup(mock.stop)

    def fake_run(self, args, *, env, stdin, stdout, **kwargs):
        self.commands.append(args)
        self.assertTrue(kwargs["check"])
        self.assertGreater(kwargs["timeout"], 0)
        if args[0] == "/test/grim":
            self.assertIs(self.env, env)
            stdout.write(self.png)
        elif args[0] == "/test/wl-copy":
            self.assertEqual(args[1:], ["--type", "image/png"])
            self.assertIs(self.env, env)
            self.copied = stdin.read()
        elif args[0] == self.env.get("ANANTA_PREVIEW_JAY"):
            self.assertEqual(env["WAYLAND_DISPLAY"], "wayland-1")
            self.assertEqual(args[-1], "/proc/self/fd/1")
            stdout.write(self.png)
        elif args[0] == "/usr/bin/ffmpeg":
            # Only the synthetic PNG above and anonymous descriptors.
            return subprocess.run(args, env=env, stdin=stdin, stdout=stdout, **kwargs)
        else:
            self.fail("programa inesperado")

    def capture(self, output="DP-1", region=None, **kwargs):
        return screenshot.capture(output, region, env=self.env, run=self.fake_run, **kwargs)

    def embedded(self):
        self.env.update(ANANTA_PREVIEW_JAY=sys.executable, ANANTA_PREVIEW_CROP="1")
        del self.env["ANANTA_GRIM"]
        for name in ["wayland-1.jay", "wayland-1000"]:
            s = socket.socket(socket.AF_UNIX)
            self.addCleanup(s.close)
            s.bind(str(self.root / name))

    def test_same_bytes_private_modes_and_no_clobber(self):
        a = self.capture()
        b = self.capture(cursor=True)
        self.assertTrue(a["ok"] and b["copied"])
        self.assertEqual((a["width"], a["height"]), (12, 7))
        self.assertNotEqual(a["path"], b["path"])
        self.assertNotIn("-c", self.commands[0])
        self.assertEqual(self.commands[2][-4:], ["-c", "-o", "DP-1", "-"])
        self.assertEqual(self.copied, self.png)
        for p in map(Path, (a["path"], b["path"])):
            self.assertEqual(p.read_bytes(), self.png)
            self.assertEqual(stat.S_IMODE(p.stat().st_mode), 0o600)
            self.assertEqual(p.parent, self.home / "Imagens" / "Capturas de tela")
            self.assertFalse(list(p.parent.glob(".ananta-*")))

    def test_only_copy_and_signed_global_coordinates(self):
        reply = self.capture(region=[-960, -80, 12, 7], destination="copy")
        self.assertEqual(self.commands[0][-3:], ["-g", "-960,-80 12x7", "-"])
        self.assertEqual(reply["path"], "")
        self.assertEqual(self.copied, self.png)
        self.assertFalse(list(self.home.iterdir()))

    def test_refuse_unsafe_preview_and_invalid_geometry_before_launch(self):
        for field, value in [("JAY_SHELL_SESSION", ""), ("WAYLAND_DISPLAY", "/path/to/another/display"),
                             ("WAYLAND_SOCKET", "3"), ("XDG_RUNTIME_DIR", "relative"), ("WAYLAND_DISPLAY", "")]:
            with patch.dict(self.env, {field: value}):
                self.assertEqual(self.capture()["reason"], "preview")
        for region in ([0, 0, 0, 1], [1, 1, -20, 1], [0, 1, True, 2], [0, 1, 16384, 8192], [1]):
            self.assertEqual(self.capture(region=region)["reason"], "invalid")
        for name in ("", "--help", "../outs", "DP-X;test"):
            self.assertEqual(self.capture(output=name)["reason"], "invalid")
        self.assertFalse(self.commands)

    def test_fallback_pictures_and_symbolic_links(self):
        folder = self.home / ".config"
        folder.mkdir()
        (folder / "user-dirs.dirs").write_text('XDG_PICTURES_DIR="$HOME/Minhas Imagens"\n')
        target = screenshot.pictures(self.env)
        self.assertEqual(target, self.home / "Minhas Imagens" / "Capturas de tela")
        self.env["XDG_PICTURES_DIR"] = str(self.root)
        target = screenshot.pictures(self.env)
        self.assertEqual(target, self.home / "Imagens" / "Capturas de tela")
        target.parent.mkdir()
        target.symlink_to(self.root, target_is_directory=True)
        reply = self.capture()
        self.assertEqual(reply["reason"], "save")
        self.assertTrue(reply["ok"] and reply["copied"])
        self.assertFalse(list(self.root.glob("*.png")))

    def test_copy_dependency_missing_only_affects_copy(self):
        del self.env["ANANTA_WL_COPY"]
        self.assertEqual(self.capture(destination="copy")["reason"], "unavailable")
        self.assertFalse(self.commands)
        reply = self.capture()
        self.assertTrue(reply["ok"] and Path(reply["path"]).exists())
        self.assertEqual(reply["reason"], "copy")
        self.assertFalse(reply["copied"])
        self.assertEqual(self.capture(destination="save")["reason"], "")

    def test_corruption_and_timeout_never_publish(self):
        for blob in (b"", self.png[:24], b"not an image", self.png[:-1]):
            self.png = blob
            self.assertFalse(self.capture()["ok"])
        with patch.object(self, "fake_run", side_effect=subprocess.TimeoutExpired("grim", 1.0)):
            self.assertEqual(self.capture()["reason"], "capture")
        self.assertIsNone(self.copied)
        self.assertFalse(list(self.home.iterdir()))

    def test_preview_uses_only_its_private_socket_and_returns_to_tagged_clipboard(self):
        self.embedded()
        reply = self.capture("EmbeddedWindow-2", preview_size=(12, 7))
        self.assertTrue(reply["ok"] and reply["copied"])
        self.assertEqual(self.copied, self.png)
        self.assertEqual(self.env["WAYLAND_DISPLAY"], "wayland-1000")
        self.assertEqual(self.capture("EmbeddedWindow-2", preview_size=(12, 8))["reason"], "capture")
        self.assertEqual(len(self.commands), 3)

    @unittest.skipUnless(os.access("/usr/bin/ffmpeg", os.X_OK), "requer o FFmpeg")
    def test_preview_real_crop_odd_dimensions(self):
        self.embedded()
        with patch.object(screenshot.binaries, "resolve",
                          side_effect=lambda name: "/usr/bin/ffmpeg" if name == "ffmpeg" else None):
            reply = self.capture("EmbeddedWindow-2", [3, 2, 7, 3], preview_size=(12, 7), destination="copy")
        self.assertTrue(reply["ok"] and reply["copied"])
        self.assertFalse(list(self.home.iterdir()))
        self.assertEqual(screenshot.dimensions(io.BytesIO(self.copied)), (7, 3))
        pixels = subprocess.run(["/usr/bin/ffmpeg", "-v", "error", "-nostdin", "-threads", "1",
                                 "-filter_threads", "1", "-f", "png_pipe", "-i", "pipe:0",
                                 "-pix_fmt", "rgb24", "-threads", "1", "-f", "rawvideo", "pipe:1"],
                                input=self.copied, capture_output=True, timeout=6, check=True).stdout
        self.assertEqual(pixels[:3], bytes((3, 2, 42)))
        self.assertEqual(pixels[-3:], bytes((9, 4, 42)))

    def test_preview_refuses_ambiguous_or_foreign_screens(self):
        self.embedded()
        self.assertFalse(self.capture("HDMI-A-1", preview_size=(12, 7))["ok"])
        self.assertFalse(self.capture("EmbeddedWindow-2", [-1, 0, 10, 2], preview_size=(12, 7))["ok"])
        with patch.dict(self.env, {"HOME": str(self.root)}):
            self.assertFalse(self.capture("EmbeddedWindow-2", preview_size=(12, 7))["ok"])
        with socket.socket(socket.AF_UNIX) as extra:
            extra.bind(str(self.root / "wayland-2.jay"))
            self.assertFalse(self.capture("EmbeddedWindow-2", preview_size=(12, 7))["ok"])
        self.assertFalse(self.commands)


class ProfileTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        state = patch.dict(os.environ, {"XDG_STATE_HOME": str(self.root),
                                       "JAY_CONFIG_SCHEMA": str(LAB / "jay.json")})
        state.start()
        self.addCleanup(state.stop)
        # The initial Jay profile also needs the fixture's Quickshell path.
        finder = patch.object(session_tools.binaries, "resolve",
                              side_effect=lambda name, **opts: None if name == "wf-recorder" else str(self.root / name))
        finder.start()
        self.addCleanup(finder.stop)
        self.file = cfg.config_path()
        cfg.save_state("", cfg.NEW_REVISION, {})
        self.doc = cfg.tomlkit.parse(self.file.read_text())
        compiler = patch.object(session_tools, "build",
                                side_effect=lambda name, directory: self.root / ("ananta-" + name))
        compiler.start()
        self.addCleanup(compiler.stop)

    def test_fresh_shortcuts_and_only_one_explicit_capability_per_helper(self):
        self.assertEqual(self.doc["keymap"].unwrap(), {"rmlvo": {}})
        for chord, action in (("Print", "capture"), ("logo-shift-s", "region"),
                              ("logo-v", "clipboard"), ("logo-shift-v", "notices"),
                              ("XF86MonBrightnessUp", "brighter"), ("XF86MonBrightnessDown", "darker")):
            self.assertEqual(self.doc["shortcuts"][chord], "$mafu-" + action)
        original = self.doc["clients"][0].unwrap()
        session_tools.enable(self.doc, self.root, hardware=True)
        self.assertEqual(self.doc["clients"][0].unwrap(), original)
        self.assertEqual(len(self.doc["clients"]), 6)
        env = self.doc["on-graphics-initialized"]["exec"]["env"]
        for rule in self.doc["clients"][1:]:
            self.assertEqual(rule["match"]["tag"], bindings.TAG)
            self.assertIn(rule["match"]["exe"], env.values())
            self.assertEqual(len(rule["capabilities"]), 1)
        self.assertEqual(sorted(x["capabilities"][0] for x in self.doc["clients"][1:]),
                         ["data-control", "data-control", "gamma-control-manager", "screencopy", "workspace-manager"])
        workspace = next(r for r in self.doc["clients"] if r["match"]["exe"] == env["ANANTA_WORKSPACE_HELPER"])
        self.assertEqual(workspace["capabilities"].unwrap(), ["workspace-manager"])

    def test_optional_recorder_only_gets_screencopy_once(self):
        with patch.object(session_tools.binaries,"resolve",side_effect=lambda name, **opts: str(self.root / name)):
            for _ in range(2):
                session_tools.enable(self.doc,self.root,hardware=True)
        env = self.doc["on-graphics-initialized"]["exec"]["env"]
        matches=[r for r in self.doc["clients"] if r["match"].get("exe")==env["ANANTA_RECORDER"]]
        self.assertEqual(len(matches),1)
        self.assertEqual(matches[0]["capabilities"].unwrap(),["screencopy"])
        with patch.object(session_tools.binaries,"resolve",side_effect=lambda name, **opts: str(self.root / name)):
            session_tools.enable(self.doc,self.root,nested_jay=self.root/"jay")
        self.assertNotIn("ANANTA_RECORDER",self.doc["on-graphics-initialized"]["exec"]["env"])

    def test_first_upgrade_preserves_existing_shortcuts_commands_comments_and_undo(self):
        doc = self.doc
        doc.pop("keymap")
        for name in list(bindings.UTILITY_ACTIONS):
            doc["actions"].pop("mafu-" + name)
        for key in ("Print", "logo-shift-s", "logo-v", "XF86MonBrightnessUp", "XF86MonBrightnessDown"):
            doc["shortcuts"].pop(key)
        doc["actions"]["mafu-terminal"] = "focus-right"
        doc["shortcuts"]["Print"] = "focus-left"
        doc["shortcuts"]["logo-F11"] = "$mafu-region"
        doc["complex-shortcuts"]["mod4-v"] = bindings.inline({"action": "focus-down"})
        raw = ("# minhas opções\n" + cfg.tomlkit.dumps(doc)).encode()
        self.file.write_bytes(raw)
        cfg.backup_path().write_bytes(b"normal undo")
        session_tools.prepare_session(self.file.parent)
        updated = self.file.read_bytes()
        parsed = cfg.tomlkit.parse(updated.decode()).unwrap()
        self.assertIn(b"# minhas", updated)
        self.assertEqual(parsed["keymap"], {"rmlvo": {}})
        self.assertEqual(parsed["actions"]["mafu-terminal"], "focus-right")
        self.assertEqual(parsed["shortcuts"]["Print"], "focus-left")
        self.assertEqual(parsed["shortcuts"]["logo-F11"], "$mafu-region")
        self.assertNotIn("logo-shift-s", parsed["shortcuts"])
        self.assertNotIn("logo-v", parsed["shortcuts"])
        self.assertEqual(parsed["shortcuts"]["XF86MonBrightnessUp"], "$mafu-brighter")
        self.assertEqual(parsed["actions"]["mafu-capture"]["exec"]["args"][-2:], ["acao", "capture"])
        session_tools.prepare_session(self.file.parent)
        self.assertEqual(updated, self.file.read_bytes())
        self.assertEqual(self.file.with_name("config.pre-tools.toml").read_bytes(), raw)
        self.assertEqual(cfg.backup_path().read_bytes(), b"normal undo")

    def old_shortcuts(self):
        self.doc["on-graphics-initialized"]["exec"]["env"].pop("ANANTA_KEYS_REV")
        self.doc["shortcuts"]["logo-v"] = "$mafu-notices"
        self.doc["shortcuts"]["logo-shift-v"] = "$mafu-clipboard"
        return self.doc["shortcuts"]

    def test_migrate_default_pair_only_once(self):
        shortcuts = self.old_shortcuts()
        session_tools._upgrade_keys(self.doc)
        self.assertEqual(shortcuts["logo-v"], "$mafu-clipboard")
        self.assertEqual(shortcuts["logo-shift-v"], "$mafu-notices")
        shortcuts["logo-v"], shortcuts["logo-shift-v"] = "$mafu-notices", "$mafu-clipboard"
        session_tools._upgrade_keys(self.doc)
        self.assertEqual(shortcuts["logo-v"], "$mafu-notices")
        self.assertEqual(shortcuts["logo-shift-v"], "$mafu-clipboard")

    def test_preserve_custom_pair_actions_aliases_and_disabled_keys(self):
        self.old_shortcuts()
        for change in ("disabled", "remapped", "command", "alias", "duplicate"):
            with self.subTest(change=change):
                doc = cfg.tomlkit.parse(cfg.tomlkit.dumps(self.doc))
                keys = doc["shortcuts"]
                if change == "disabled":
                    keys.pop("logo-v")
                elif change == "remapped":
                    keys["logo-F12"] = keys.pop("logo-v")
                elif change == "command":
                    doc["actions"]["mafu-notices"] = "focus-up"
                elif change == "alias":
                    doc["complex-shortcuts"]["shift-mod4-v"] = bindings.inline({"action":"focus-down"})
                else:
                    keys["logo-F12"] = "$mafu-clipboard"
                before = keys.unwrap()
                session_tools._upgrade_keys(doc)
                self.assertEqual(before, keys.unwrap())

    def test_disabled_shortcut_and_personal_layout_stay_disabled_and_personal(self):
        self.doc["keymap"] = bindings.inline({"rmlvo": {"layout": "br", "model": "abnt2"}})
        self.doc["shortcuts"].pop("Print")
        self.file.write_text(cfg.tomlkit.dumps(self.doc))
        session_tools.prepare_session(self.file.parent)
        saved = cfg.tomlkit.parse(self.file.read_text()).unwrap()
        self.assertEqual(saved["keymap"]["rmlvo"], {"layout": "br", "model": "abnt2"})
        self.assertNotIn("Print", saved["shortcuts"])

    def test_nested_window_has_no_direct_output_or_physical_controls(self):
        session_tools.enable(self.doc, self.root, nested_jay=self.root / "jay")
        env = self.doc["on-graphics-initialized"]["exec"]["env"]
        self.assertEqual(env["ANANTA_PREVIEW_JAY"], str(self.root / "jay"))
        self.assertNotIn("ANANTA_GRIM", env)
        self.assertNotIn("ANANTA_GAMMA_HELPER", env)
        self.assertNotIn("ANANTA_HARDWARE", env)
        for rule in self.doc["clients"]:
            self.assertFalse({"screencopy", "gamma-control-manager"} & set(rule["capabilities"]))

    def test_existing_rule_and_custom_launcher_are_not_replaced(self):
        rule = cfg.tomlkit.table()
        rule["match"] = bindings.inline({"exe": str(self.root / "grim")})
        rule["capabilities"] = []
        self.doc["clients"].append(rule)
        session_tools.enable(self.doc, self.root)
        self.assertNotIn("ANANTA_GRIM", self.doc["on-graphics-initialized"]["exec"]["env"])
        self.doc["on-graphics-initialized"]["exec"]["prog"] = "other-shell"
        original = cfg.tomlkit.dumps(self.doc)
        self.file.write_text(original)
        with patch.object(session_tools, "enable") as attach:
            session_tools.prepare_session(self.file.parent)
        attach.assert_not_called()
        self.assertEqual(self.file.read_text(), original)

    def test_distribution_icon_and_wallpaper_directory(self):
        path = self.root / "aurora.svg"
        path.write_text("<svg/>")
        release = {"ID": "AuroraOS", "NAME": "Aurora", "PRETTY_NAME": "Aurora 3", "LOGO": "aurora"}
        (self.root / "auroraos").mkdir()
        actual = app_icons.system_info([self.root], release, self.root)
        self.assertEqual(actual, {"name": "Aurora", "pretty": "Aurora 3", "logo": str(path),
                                   "backgrounds": str(self.root / "auroraos")})
        self.assertEqual(app_icons.system_info([self.root], {"ID": "other"}, self.root)["logo"], "")
