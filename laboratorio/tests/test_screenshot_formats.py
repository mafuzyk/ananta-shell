"""Synthetic PNGs only. Screen, Wayland, clipboard and network are never addressed."""
from __future__ import annotations

import io
import json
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

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import capture_ink
import screenshot


def image(width=12, height=7):
    def chunk(name, data=b""):
        return (struct.pack(">I", len(data)) + name + data +
                struct.pack(">I", zlib.crc32(name + data)))

    rows = b"".join(b"\x00" +
                     b"".join(bytes((x, y, 42)) for x in range(width)) for y in range(height))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND"))


def identify(path):
    magick = screenshot.binaries.resolve("magick")
    command = ([magick, "identify"] if magick
               else [screenshot.binaries.resolve("identify") or "/usr/bin/identify"])
    result = subprocess.run([*command, "-format", "%m %w %h", str(path)],
                            env=dict(screenshot._MAGICK_ENV),
                            stdin=subprocess.DEVNULL, capture_output=True, timeout=10, check=True)
    kind, width, height = result.stdout.decode("ascii").split()
    return kind, int(width), int(height)


class FormatTests(unittest.TestCase):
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
        self.magick_calls = []
        self.magick_executables = {"/usr/bin/magick", "/usr/bin/convert"}
        self.magick_behavior = "real"
        self.png = image()
        self.copied = None
        mock = patch.object(screenshot, "_tool", side_effect=lambda env, key, expected: env.get(key, ""))
        mock.start()
        self.addCleanup(mock.stop)

    def fake_run(self, args, *, env, stdin, stdout, **kwargs):
        self.assertTrue(kwargs["check"])
        self.assertNotIn("shell", kwargs)
        if args[0] == "/test/grim":
            self.commands.append(args)
            self.assertIs(env, self.env)
            stdout.write(self.png)
        elif args[0] == "/test/wl-copy":
            self.commands.append(args)
            self.assertEqual(args[1:], ["--type", "image/png"])
            self.assertIs(env, self.env)
            self.copied = stdin.read()
        elif args[0] == self.env.get("ANANTA_PREVIEW_JAY"):
            self.commands.append(args)
            self.assertIn("--format", args)
            self.assertEqual(args[args.index("--format") + 1], "png")
            self.assertEqual(args[-1], "/proc/self/fd/1")
            self.assertEqual(env["WAYLAND_DISPLAY"], "wayland-1")
            stdout.write(self.png)
        elif args[0] in self.magick_executables:
            self.magick_calls.append((args, env, kwargs))
            if self.magick_behavior == "real":
                subprocess.run(args, env=env, stdin=stdin, stdout=stdout,
                               stderr=kwargs.get("stderr"), timeout=kwargs["timeout"], check=kwargs["check"])
            elif self.magick_behavior == "fail":
                raise subprocess.CalledProcessError(1, args)
            elif self.magick_behavior == "timeout":
                raise subprocess.TimeoutExpired(args, kwargs["timeout"])
            elif self.magick_behavior == "bogus":
                stdout.write(b"not an image")
            elif self.magick_behavior == "truncated-webp":
                stdout.write(b"RIFF\xff\xff\xff\xffWEBP")
            else:
                self.fail("comportamento desconhecido")
        else:
            self.fail("programa inesperado: " + repr(args[:2]))

    def capture(self, output="DP-1", region=None, **kwargs):
        return screenshot.capture(output, region, env=self.env, run=self.fake_run, **kwargs)

    def embedded(self):
        self.env.update(ANANTA_PREVIEW_JAY=sys.executable, ANANTA_PREVIEW_CROP="1")
        del self.env["ANANTA_GRIM"]
        for name in ["wayland-1.jay", "wayland-1000"]:
            s = socket.socket(socket.AF_UNIX)
            self.addCleanup(s.close)
            s.bind(str(self.root / name))

    def test_default_png_is_unchanged_and_no_conversion(self):
        reply = self.capture()
        self.assertTrue(reply["ok"])
        self.assertEqual(reply["reason"], "")
        self.assertEqual(self.magick_calls, [])
        path = Path(reply["path"])
        self.assertEqual(path.suffix, ".png")
        self.assertEqual(path.read_bytes(), self.png)
        self.assertEqual(self.copied, self.png)
        self.assertEqual(set(reply), {"ok", "reason", "path", "copied", "width", "height"})

    @unittest.skipUnless(screenshot._magick(), "requer ImageMagick em /usr/bin/magick")
    def test_real_jpg_and_webp_conversion_with_fixed_magick_command(self):
        for fmt, quality in (("jpg", 80), ("webp", 55)):
            with self.subTest(fmt=fmt):
                self.magick_calls.clear()
                self.copied = None
                reply = self.capture(format=fmt, quality=quality, destination="both")
                self.assertTrue(reply["ok"], reply)
                self.assertEqual(reply["reason"], "")
                self.assertEqual(set(reply), {"ok", "reason", "path", "copied", "width", "height"})
                self.assertEqual((reply["width"], reply["height"]), (12, 7))
                path = Path(reply["path"])
                self.assertEqual(path.suffix, "." + fmt)
                self.assertEqual(path.parent, self.home / "Imagens" / "Capturas de tela")
                self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
                self.assertFalse(list(path.parent.glob(".ananta-*")))
                data = path.read_bytes()
                if fmt == "jpg":
                    self.assertTrue(data.startswith(b"\xff\xd8\xff") and data.endswith(b"\xff\xd9"))
                else:
                    self.assertEqual(data[:4], b"RIFF")
                    self.assertEqual(data[8:12], b"WEBP")
                self.assertNotEqual(data, self.png)
                self.assertEqual(self.copied, self.png)
                self.assertEqual(screenshot.dimensions(io.BytesIO(self.copied)), (12, 7))
                self.assertEqual(len(self.magick_calls), 1)
                args, env, kwargs = self.magick_calls[0]
                self.assertEqual(args, [
                    screenshot._magick(), "-limit", "memory", "256MiB", "-limit", "map", "512MiB",
                    "-limit", "time", "8", "-limit", "disk", "0", "-regard-warnings",
                    "png:-", "-strip", "-quality", str(quality), fmt + ":-"])
                self.assertEqual(env, {"LC_ALL": "C",
                                       "PATH": screenshot.binaries.trusted_path() or "/usr/bin:/bin",
                                       "HOME": "/nonexistent"})
                self.assertEqual(kwargs["timeout"], 10)
                self.assertEqual(identify(path), ("JPEG" if fmt == "jpg" else "WEBP", 12, 7))

    @unittest.skipUnless(screenshot._magick(), "requer ImageMagick em /usr/bin/magick")
    def test_edit_crop_converted_only_after_edit_and_clipboard_keeps_png(self):
        def review(raw, dest):
            capture_ink.render(raw, dest, [dict(kind="crop", color="#000000", width=1,
                                               x=2, y=1, x2=9, y2=5)])
        with patch.object(screenshot, "review", side_effect=review):
            reply = self.capture(format="webp", quality=90, edit=True, destination="both")
        self.assertTrue(reply["ok"], reply)
        self.assertEqual(reply["reason"], "")
        self.assertEqual((reply["width"], reply["height"]), (8, 5))
        self.assertEqual(Path(reply["path"]).suffix, ".webp")
        self.assertEqual(identify(Path(reply["path"])), ("WEBP", 8, 5))
        self.assertTrue(self.copied.startswith(b"\x89PNG\r\n\x1a\n"))
        self.assertEqual(screenshot.dimensions(io.BytesIO(self.copied)), (8, 5))
        self.assertEqual(len(self.magick_calls), 1)

    @unittest.skipUnless(screenshot._magick(), "requer ImageMagick em /usr/bin/magick")
    def test_custom_directory_requires_existing_owned_and_never_overwrites(self):
        chosen = self.root / "chosen"
        chosen.mkdir(mode=0o700)
        self.env = {key: value for key, value in self.env.items() if key != "MAFU_NESTED"}
        first = self.capture(format="jpg", quality=70, directory=str(chosen))
        second = self.capture(format="jpg", quality=70, directory=str(chosen))
        self.assertTrue(first["ok"] and second["ok"], (first, second))
        self.assertNotEqual(first["path"], second["path"])
        self.assertEqual(Path(first["path"]).parent, chosen)
        self.assertEqual(Path(second["path"]).parent, chosen)
        first_bytes = Path(first["path"]).read_bytes()
        self.assertTrue(first_bytes.startswith(b"\xff\xd8\xff"))
        self.assertEqual(Path(first["path"]).read_bytes(), first_bytes)
        for path in map(Path, (first["path"], second["path"])):
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
        self.assertFalse(list(chosen.glob(".ananta-*")))
        self.assertFalse((self.home / "Imagens").exists())

    def test_nested_refuses_new_write_location_outside_lab_but_allows_inside(self):
        outside = self.root / "outside"
        outside.mkdir(mode=0o700)
        for kwargs in ({"directory": str(outside)}, {"directory": str(outside), "format": "jpg"},
                       {"directory": str(outside), "destination": "save"}):
            reply = self.capture(**kwargs)
            self.assertFalse(reply["ok"])
            self.assertEqual(reply["reason"], "invalid")
        self.assertEqual(self.commands, [])
        inside = self.home / "Escolhida"
        inside.mkdir(mode=0o700)
        reply = self.capture(directory=str(inside), format="png")
        self.assertTrue(reply["ok"], reply)
        self.assertEqual(reply["reason"], "")
        self.assertEqual(Path(reply["path"]).parent, inside)
        self.assertEqual(Path(reply["path"]).suffix, ".png")

    def test_preview_keeps_refusal_before_capture_or_conversion(self):
        for changes in ({"WAYLAND_DISPLAY": ""}, {"JAY_SHELL_SESSION": ""}, {"WAYLAND_SOCKET": "3"}):
            env = dict(self.env, **changes)
            for kwargs in ({"format": "jpg"}, {"directory": str(self.root)},
                           {"format": "webp", "quality": 40, "directory": str(self.home)}):
                reply = screenshot.capture("DP-1", env=env, run=self.fake_run, **kwargs)
                self.assertFalse(reply["ok"])
                self.assertEqual(reply["reason"], "preview")
        self.assertEqual(self.commands, [])
        self.assertEqual(self.magick_calls, [])

    def test_refuse_invalid_format_quality_and_unsafe_directory_before_capture(self):
        real = self.root / "real"
        real.mkdir(mode=0o700)
        inner = real / "inner"
        inner.mkdir(mode=0o700)
        link = self.root / "link"
        link.symlink_to(real, target_is_directory=True)
        regular = self.root / "file"
        regular.write_bytes(b"x")
        world = self.root / "world"
        world.mkdir(mode=0o700)
        world.chmod(0o777)
        self.addCleanup(world.chmod, 0o700)
        for bad in ("", "gif", "PNG", "jpeg", None, 1):
            with self.subTest(format=bad):
                self.assertEqual(self.capture(format=bad)["reason"], "invalid")
        for quality in (0, 101, -1, True, False, 90.0, "90", None):
            with self.subTest(quality=quality):
                self.assertEqual(self.capture(quality=quality)["reason"], "invalid")
        directories = [
            "relative/dir", "../x", "/tmp/../tmp", str(self.root / "missing"), str(regular),
            str(link), str(link / "inner"), str(real / ".." / "real"), str(real) + "/./inner",
            "/", "//tmp", str(world),
        ]
        for directory in directories:
            with self.subTest(directory=directory[:48]):
                reply = self.capture(directory=directory)
                self.assertFalse(reply["ok"])
                self.assertEqual(reply["reason"], "invalid")
        with patch.object(screenshot.os, "getuid", return_value=os.getuid() + 1):
            self.assertEqual(self.capture(directory=str(real))["reason"], "invalid")
        self.assertEqual(self.commands, [])
        self.assertEqual(self.magick_calls, [])

    def test_conversion_unavailable_or_failed_reports_format_and_keeps_png_copy(self):
        chosen = self.root / "chosen"
        chosen.mkdir(mode=0o700)
        self.env = {key: value for key, value in self.env.items() if key != "MAFU_NESTED"}
        with patch.object(screenshot, "MAGICK", "/nonexistent/magick"):
            reply = self.capture(format="jpg", destination="save", directory=str(chosen))
            self.assertFalse(reply["ok"])
            self.assertEqual(reply["reason"], "format")
            self.assertEqual(reply["path"], "")
            reply = self.capture(format="webp", destination="both", directory=str(chosen))
            self.assertTrue(reply["ok"] and reply["copied"], reply)
            self.assertEqual(reply["reason"], "format")
            self.assertEqual(reply["path"], "")
            self.assertEqual(self.copied, self.png)
        self.assertEqual(self.magick_calls, [])
        for behavior in ("fail", "timeout", "bogus"):
            with self.subTest(behavior=behavior):
                self.magick_behavior = behavior
                self.copied = None
                reply = self.capture(format="jpg", destination="both", directory=str(chosen))
                self.assertTrue(reply["copied"], reply)
                self.assertEqual(reply["reason"], "format")
                self.assertEqual(reply["path"], "")
                self.assertEqual(self.copied, self.png)
                reply = self.capture(format="jpg", destination="save", directory=str(chosen))
                self.assertFalse(reply["ok"])
                self.assertEqual(reply["reason"], "format")
        self.magick_behavior = "truncated-webp"
        reply = self.capture(format="webp", destination="save", directory=str(chosen))
        self.assertFalse(reply["ok"])
        self.assertEqual(reply["reason"], "format")
        self.assertFalse(list(chosen.iterdir()))

    def test_missing_trusted_magick_and_convert_is_unavailable_without_executing_raw_path(self):
        chosen = self.root / "chosen"
        chosen.mkdir(mode=0o700)
        self.env = {key: value for key, value in self.env.items() if key != "MAFU_NESTED"}
        self.magick_behavior = "fail"
        real_resolve = screenshot.binaries.resolve

        def resolve(name, *args, **kwargs):
            return None if name in ("magick", "convert") else real_resolve(name, *args, **kwargs)

        with patch.object(screenshot.binaries, "resolve", side_effect=resolve):
            reply = self.capture(format="jpg", destination="save", directory=str(chosen))
        self.assertFalse(reply["ok"])
        self.assertEqual(reply["reason"], "format")
        self.assertEqual(self.magick_calls, [])

    @unittest.skipUnless(screenshot.binaries.resolve("convert"), "requer ImageMagick convert")
    def test_trusted_convert_is_used_when_magick_is_absent(self):
        chosen = self.root / "chosen"
        chosen.mkdir(mode=0o700)
        self.env = {key: value for key, value in self.env.items() if key != "MAFU_NESTED"}
        real_resolve = screenshot.binaries.resolve
        actual_convert = real_resolve("convert")
        self.magick_executables.add(actual_convert)
        names = []

        def resolve(name, *args, **kwargs):
            names.append(name)
            if name == "magick":
                return None
            if name == "convert":
                return actual_convert
            return real_resolve(name, *args, **kwargs)

        with patch.object(screenshot.binaries, "resolve", side_effect=resolve):
            reply = self.capture(format="jpg", quality=75, destination="save", directory=str(chosen))
        self.assertTrue(reply["ok"], reply)
        self.assertEqual(reply["reason"], "")
        self.assertIn("magick", names)
        self.assertIn("convert", names)
        self.assertEqual(len(self.magick_calls), 1)
        args, env, kwargs = self.magick_calls[0]
        self.assertEqual(args, [
            actual_convert, "-limit", "memory", "256MiB", "-limit", "map", "512MiB",
            "-limit", "time", "8", "-limit", "disk", "0", "-regard-warnings",
            "png:-", "-strip", "-quality", "75", "jpg:-"])
        self.assertEqual(kwargs["timeout"], 10)
        self.assertTrue(env["PATH"])
        self.assertEqual(Path(reply["path"]).suffix, ".jpg")
        self.assertTrue(Path(reply["path"]).read_bytes().startswith(b"\xff\xd8\xff"))

    def test_untrusted_convert_is_rejected_without_executing_it(self):
        chosen = self.root / "chosen"
        chosen.mkdir(mode=0o700)
        self.env = {key: value for key, value in self.env.items() if key != "MAFU_NESTED"}
        rogue = self.root / "rogue-bin"
        rogue.mkdir(mode=0o777)
        rogue.chmod(0o777)
        self.addCleanup(rogue.chmod, 0o700)
        fake = rogue / "convert"
        fake.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        fake.chmod(0o755)
        real_resolve = screenshot.binaries.resolve

        def resolve(name, *args, **kwargs):
            if name in ("magick", "convert"):
                return real_resolve(name, roots=(str(rogue),), trusted_uid=os.getuid())
            return real_resolve(name, *args, **kwargs)

        with patch.object(screenshot.binaries, "resolve", side_effect=resolve):
            reply = self.capture(format="jpg", destination="save", directory=str(chosen))
        self.assertFalse(reply["ok"])
        self.assertEqual(reply["reason"], "format")
        self.assertEqual(self.magick_calls, [])

    def test_missing_trusted_ffmpeg_fails_crop_without_executing_raw_path(self):
        self.embedded()
        real_resolve = screenshot.binaries.resolve

        def resolve(name, *args, **kwargs):
            return None if name == "ffmpeg" else real_resolve(name, *args, **kwargs)

        with patch.object(screenshot.binaries, "resolve", side_effect=resolve):
            reply = self.capture("EmbeddedWindow-2", region=(2, 1, 5, 4),
                                 preview_size=(12, 7), format="png",
                                 destination="copy")
        self.assertFalse(reply["ok"])
        self.assertEqual(reply["reason"], "capture")
        self.assertEqual([cmd for cmd in self.commands if cmd and cmd[0] == "/usr/bin/ffmpeg"], [])

    @unittest.skipUnless(screenshot._magick(), "requer ImageMagick em /usr/bin/magick")
    def test_embedded_preview_capture_stays_png_while_saved_media_is_converted(self):
        self.embedded()
        reply = self.capture("EmbeddedWindow-2", preview_size=(12, 7), format="jpg", quality=85,
                             destination="both")
        self.assertTrue(reply["ok"], reply)
        self.assertEqual(reply["reason"], "")
        path = Path(reply["path"])
        self.assertEqual(path.suffix, ".jpg")
        self.assertEqual(path.parent, self.home / "Imagens" / "Capturas de tela")
        self.assertEqual(self.copied, self.png)
        preview_calls = [c for c in self.commands if c and c[0] == sys.executable]
        self.assertEqual(len(preview_calls), 1)
        self.assertEqual(preview_calls[0][preview_calls[0].index("--format") + 1], "png")
        self.assertEqual(identify(path), ("JPEG", 12, 7))

    def test_cli_accepts_new_options_and_keeps_json_shape(self):
        chosen = self.root / "chosen"
        chosen.mkdir(mode=0o700)
        expected = dict(ok=True, reason="", path=str(chosen / "x.webp"), copied=False, width=12, height=7)
        out = io.StringIO()
        argv = ["screenshot.py", "DP-1", "--destination", "save", "--format", "webp",
                "--quality", "55", "--directory", str(chosen)]
        with patch.object(screenshot, "capture", return_value=expected) as capture, \
             patch.object(screenshot.sys, "argv", argv), patch("sys.stdout", out):
            code = screenshot.main()
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out.getvalue()), expected)
        capture.assert_called_once_with(
            "DP-1", None, destination="save", cursor=False, preview_size=None, edit=False,
            sample=False, format="webp", quality=55, directory=str(chosen))
        out = io.StringIO()
        with patch.object(screenshot, "capture", return_value=expected) as capture, \
             patch.object(screenshot.sys, "argv", ["screenshot.py", "DP-1"]), patch("sys.stdout", out):
            screenshot.main()
        capture.assert_called_once_with(
            "DP-1", None, destination="both", cursor=False, preview_size=None, edit=False,
            sample=False, format="png", quality=90, directory=None)
        for extra in (["--format", "gif"], ["--quality", "0"], ["--quality", "101"],
                      ["--directory", "relativo"], ["--directory", str(self.root / "missing")]):
            with self.subTest(extra=extra):
                out = io.StringIO()
                with patch.dict(os.environ, self.env, clear=True), \
                     patch.object(screenshot.sys, "argv", ["screenshot.py", "DP-1", *extra]), \
                     patch("sys.stdout", out):
                    code = screenshot.main()
                reply = json.loads(out.getvalue())
                self.assertEqual(code, 1)
                self.assertEqual(reply["reason"], "invalid")
                self.assertEqual(set(reply), {"ok", "reason", "path", "copied", "width", "height"})


if __name__ == "__main__":
    unittest.main()
