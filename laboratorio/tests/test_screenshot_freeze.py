"""Synthetic PNG fixtures only. Screen, Wayland, compositor and clipboard are never addressed."""
from __future__ import annotations

import ctypes as C
import io
import json
import os
from pathlib import Path
import re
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


def _chunk(name, data=b""):
    return (struct.pack(">I", len(data)) + name + data +
            struct.pack(">I", zlib.crc32(name + data)))


def pattern(width=80, height=50):
    rows = []
    for y in range(height):
        row = bytearray()
        for x in range(width):
            row += source_pixel(x, y)
        rows.append(b"\x00" + bytes(row))
    return (b"\x89PNG\r\n\x1a\n" +
            _chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)) +
            _chunk(b"IDAT", zlib.compress(b"".join(rows))) + _chunk(b"IEND"))


def source_pixel(x, y):
    return bytes(((x * 3 + 1) % 256, (y * 5 + 2) % 256, (x * 7 + y * 11 + 3) % 256))


def decode_rgb(data):
    width, height = screenshot.dimensions(io.BytesIO(data))
    cairo = C.CDLL("libcairo.so.2")
    load = cairo.cairo_image_surface_create_from_png
    load.argtypes, load.restype = [C.c_char_p], C.c_void_p
    status = cairo.cairo_surface_status
    status.argtypes, status.restype = [C.c_void_p], C.c_int
    get_width = cairo.cairo_image_surface_get_width
    get_width.argtypes, get_width.restype = [C.c_void_p], C.c_int
    get_height = cairo.cairo_image_surface_get_height
    get_height.argtypes, get_height.restype = [C.c_void_p], C.c_int
    get_stride = cairo.cairo_image_surface_get_stride
    get_stride.argtypes, get_stride.restype = [C.c_void_p], C.c_int
    get_data = cairo.cairo_image_surface_get_data
    get_data.argtypes, get_data.restype = [C.c_void_p], C.c_void_p
    destroy = cairo.cairo_surface_destroy
    destroy.argtypes = [C.c_void_p]
    with os.fdopen(os.memfd_create("freeze-test-pixels"), "w+b") as frame:
        frame.write(data)
        frame.flush()
        surface = load(os.fsencode(f"/proc/self/fd/{frame.fileno()}"))
        try:
            if status(surface):
                raise AssertionError("PNG inválido")
            if (get_width(surface), get_height(surface)) != (width, height):
                raise AssertionError("dimensões divergentes")
            stride = get_stride(surface)
            base = get_data(surface)
            pixels = []
            for y in range(height):
                row = C.string_at(base + y * stride, width * 4)
                pixels.append([bytes((row[i + 2], row[i + 1], row[i]))
                               for i in range(0, width * 4, 4)])
            return pixels
        finally:
            destroy(surface)


def snapshot_source(source):
    descriptor = os.open(source, os.O_RDONLY)
    try:
        size = os.fstat(descriptor).st_size
        parts, offset = [], 0
        while offset < size:
            piece = os.pread(descriptor, size - offset, offset)
            if not piece:
                break
            parts.append(piece)
            offset += len(piece)
        return b"".join(parts)
    finally:
        os.close(descriptor)


def identify(path):
    result = subprocess.run(["/usr/bin/magick", "identify", "-format", "%m %w %h", str(path)],
                            env={"LC_ALL": "C", "PATH": "/usr/bin:/bin", "HOME": "/nonexistent"},
                            stdin=subprocess.DEVNULL, capture_output=True, timeout=10, check=True)
    kind, width, height = result.stdout.decode("ascii").split()
    return kind, int(width), int(height)


class TrackedInput(io.BytesIO):
    def __init__(self, raw, before_read=None):
        super().__init__(raw)
        self.before_read = before_read
        self.reads = 0

    def readline(self, *args):
        self.reads += 1
        if self.before_read:
            self.before_read(self.reads)
        return super().readline(*args)


class FakeStdin:
    def __init__(self, raw, before_read=None):
        self.buffer = TrackedInput(raw, before_read)


class FakeStdout:
    def __init__(self, watcher=None, fail_write=False):
        self.text = ""
        self.lines = []
        self.flushes = 0
        self.watcher = watcher
        self.fail_write = fail_write
        self._pending = ""

    def write(self, text):
        if self.fail_write:
            raise BrokenPipeError("pipe fechado")
        self.text += text
        self._pending += text
        return len(text)

    def flush(self):
        self.flushes += 1
        while "\n" in self._pending:
            line, self._pending = self._pending.split("\n", 1)
            self.lines.append(line)
            if self.watcher:
                self.watcher(line, self)

    def events(self):
        return [json.loads(line) for line in self.lines]


class FreezeTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="mafu-", dir="/tmp")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.root.chmod(0o700)
        self.home = self.root / "home"
        self.home.mkdir(mode=0o700)
        self.env = {"HOME": str(self.home), "JAY_SHELL_SESSION": "1", "WAYLAND_DISPLAY": "wayland-1000",
                    "XDG_RUNTIME_DIR": str(self.root), "MAFU_NESTED": "1",
                    "ANANTA_GRIM": "/test/grim", "ANANTA_WL_COPY": "/test/wl-copy"}
        self.commands = []
        self.copied = None
        self.png = pattern()
        self.size = (80, 50)
        self.magick_calls = []
        self.run_behavior = "ok"
        self._tool = patch.object(screenshot, "_tool",
                                  side_effect=lambda env, key, expected: env.get(key, ""))
        self._tool.start()
        self.addCleanup(self._tool.stop)

    def fake_run(self, args, *, env, stdin, stdout, **kwargs):
        self.assertTrue(kwargs["check"])
        self.assertNotIn("shell", kwargs)
        self.commands.append(args)
        if args[0] == "/test/grim":
            self.assertIs(env, self.env)
            if self.run_behavior == "ok":
                stdout.write(self.png)
            elif self.run_behavior == "fail":
                raise subprocess.CalledProcessError(1, args)
            elif self.run_behavior == "timeout":
                raise subprocess.TimeoutExpired(args, kwargs["timeout"])
            elif self.run_behavior == "empty":
                pass
            else:
                self.fail("comportamento desconhecido")
        elif args[0] == "/test/wl-copy":
            self.assertEqual(args[1:], ["--type", "image/png"])
            self.assertIs(env, self.env)
            self.copied = stdin.read()
        elif args[0] == self.env.get("ANANTA_PREVIEW_JAY"):
            self.assertIn("--format", args)
            self.assertEqual(args[args.index("--format") + 1], "png")
            self.assertEqual(args[-1], "/proc/self/fd/1")
            self.assertEqual(env["WAYLAND_DISPLAY"], "wayland-1")
            stdout.write(self.png)
        elif args[0] == "/usr/bin/magick":
            self.magick_calls.append(args)
            subprocess.run(args, env=env, stdin=stdin, stdout=stdout,
                           stderr=kwargs.get("stderr"), timeout=kwargs["timeout"],
                           check=kwargs["check"])
        else:
            self.fail("programa inesperado: " + repr(args[:2]))

    def run_capture(self, raw_in, output="DP-1", region=None, watcher=None, before_read=None,
                    fail_write=False, **kwargs):
        incoming = FakeStdin(raw_in, before_read)
        outgoing = FakeStdout(watcher, fail_write)
        with patch.object(screenshot.sys, "stdin", incoming), \
                patch.object(screenshot.sys, "stdout", outgoing):
            reply = screenshot.capture(output, region, env=self.env, run=self.fake_run, **kwargs)
        return reply, outgoing, incoming

    def snapshot_watcher(self):
        events = []

        def watch(line, _out):
            event = json.loads(line)
            if event["event"] == "preview" and events:
                # The review may reuse the descriptor number for an empty edit
                # buffer, but it must no longer point at the full screen.
                old = Path(events[0][0]["source"])
                self.assertFalse(old.exists() and old.stat().st_size > 0)
            events.append((event, snapshot_source(event["source"])))
        watch.events = events
        return watch

    def embedded(self):
        self.env.update(ANANTA_PREVIEW_JAY=sys.executable, ANANTA_PREVIEW_CROP="1")
        del self.env["ANANTA_GRIM"]
        for name in ["wayland-1.jay", "wayland-1000"]:
            sock = socket.socket(socket.AF_UNIX)
            self.addCleanup(sock.close)
            sock.bind(str(self.root / name))

    def assert_cropped(self, data, region, width=None, height=None):
        x, y, w, h = region
        if width is not None:
            self.assertEqual((width, height), (w, h))
        pixels = decode_rgb(data)
        self.assertEqual((len(pixels[0]), len(pixels)), (w, h))
        for py in range(h):
            for px in range(w):
                self.assertEqual(pixels[py][px], source_pixel(x + px, y + py),
                                 (px, py, x, y))

    def assert_no_publish(self):
        self.assertIsNone(self.copied)
        self.assertFalse((self.home / "Imagens").exists())
        self.assertEqual(list(self.home.rglob("*")), [])

    def test_single_full_output_grim_capture_freeze_protocol_and_exact_crop(self):
        watch = self.snapshot_watcher()
        state = {}

        # The frozen line must already be flushed before stdin is read.
        outgoing = FakeStdout(watch)
        incoming = FakeStdin(b'{"region":[7,5,13,9]}\n',
                             before_read=lambda reads: state.update(
                                 reads=reads, flushed=outgoing.flushes, lines=list(outgoing.lines)))
        with patch.object(screenshot.sys, "stdin", incoming), \
                patch.object(screenshot.sys, "stdout", outgoing):
            reply = screenshot.capture("DP-1", env=self.env, run=self.fake_run, freeze=True)
        self.assertTrue(reply["ok"], reply)
        self.assertEqual(reply["reason"], "")
        self.assertEqual((reply["width"], reply["height"]), (13, 9))
        self.assertTrue(reply["copied"] and reply["path"])
        self.assertEqual(set(reply), {"ok", "reason", "path", "copied", "width", "height"})
        # One grim call, full output, fast compression, no geometry.
        grim_calls = [cmd for cmd in self.commands if cmd[0] == "/test/grim"]
        copy_calls = [cmd for cmd in self.commands if cmd[0] == "/test/wl-copy"]
        self.assertEqual(grim_calls, [["/test/grim", "-t", "png", "-l", "1", "-o", "DP-1", "-"]])
        self.assertEqual(len(copy_calls), 1)
        # Exactly one frozen event, flushed before reading the selection.
        events = outgoing.events()
        self.assertEqual(len(events), 1)
        event, full_snapshot = watch.events[0]
        self.assertEqual(set(event), {"event", "source", "width", "height"})
        self.assertEqual(event["event"], "frozen")
        self.assertEqual((event["width"], event["height"]), self.size)
        match = re.fullmatch(r"/proc/(\d+)/fd/(\d+)", event["source"])
        self.assertIsNotNone(match)
        self.assertEqual(int(match.group(1)), os.getpid())
        self.assertEqual(full_snapshot, self.png)
        self.assertEqual(state["reads"], 1)
        self.assertGreaterEqual(state["flushed"], 1)
        self.assertEqual(state["lines"], outgoing.lines)
        # Published PNG is the exact crop, both saved and copied; full frame never leaks.
        path = Path(reply["path"])
        saved = path.read_bytes()
        self.assertEqual(saved, self.copied)
        self.assertNotEqual(saved, self.png)
        self.assertEqual(path.parent, self.home / "Imagens" / "Capturas de tela")
        self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
        self.assertFalse(list(path.parent.glob(".ananta-*")))
        self.assert_cropped(saved, [7, 5, 13, 9], reply["width"], reply["height"])

    def test_crop_uses_single_capture_ink_render_crop_in_a_new_memfd(self):
        real_render = capture_ink.render
        calls = []

        def spy(source, dest, operations):
            calls.append((operations, source.fileno(), dest.fileno()))
            return real_render(source, dest, operations)

        with patch.object(capture_ink, "render", side_effect=spy):
            reply, outgoing, _ = self.run_capture(
                b'{"region":[7,5,13,9]}\n', freeze=True, destination="copy")
        self.assertTrue(reply["ok"], reply)
        self.assertEqual(len(calls), 1)
        operations, source_fd, dest_fd = calls[0]
        self.assertEqual(operations, [dict(kind="crop", color="#000000", width=1,
                                           x=7, y=5, x2=19, y2=13)])
        self.assertNotEqual(source_fd, dest_fd)
        self.assertEqual(len([c for c in self.commands if c[0] == "/test/grim"]), 1)
        self.assertEqual(outgoing.events()[0]["event"], "frozen")

    def test_region_edges_and_cursor_are_exact(self):
        cases = [
            ([0, 0, 80, 50], False),
            ([79, 49, 1, 1], True),
            ([0, 0, 1, 1], False),
            ([10, 12, 70, 38], True),
        ]
        for region, cursor in cases:
            with self.subTest(region=region, cursor=cursor):
                self.commands.clear()
                self.copied = None
                raw = json.dumps({"region": region}).encode("ascii") + b"\n"
                reply, outgoing, _ = self.run_capture(raw, freeze=True, cursor=cursor,
                                                      destination="copy")
                self.assertTrue(reply["ok"], reply)
                expected = ["/test/grim", "-t", "png", "-l", "1"]
                if cursor:
                    expected.append("-c")
                expected += ["-o", "DP-1", "-"]
                self.assertEqual(self.commands,
                                 [expected, ["/test/wl-copy", "--type", "image/png"]])
                self.assertEqual(len(outgoing.events()), 1)
                self.assert_cropped(self.copied, region, reply["width"], reply["height"])

    def test_edit_reviews_the_crop_and_never_previews_or_publishes_full_frame(self):
        region = [7, 5, 13, 9]
        operations = [dict(kind="redact", color="#000000", width=1, x=0, y=0, x2=2, y2=2)]
        raw = (json.dumps({"region": region}) + "\n" +
               json.dumps({"operations": operations}) + "\n").encode("utf-8")
        watch = self.snapshot_watcher()
        reply, outgoing, incoming = self.run_capture(raw, freeze=True, edit=True,
                                                     destination="both", watcher=watch)
        self.assertTrue(reply["ok"], reply)
        self.assertEqual((reply["width"], reply["height"]), (13, 9))
        self.assertTrue(reply["copied"] and reply["path"])
        self.assertEqual(incoming.buffer.reads, 2)
        self.assertEqual(len([c for c in self.commands if c[0] == "/test/grim"]), 1)
        self.assertEqual(len([c for c in self.commands if c[0] == "/test/wl-copy"]), 1)
        events = watch.events
        self.assertEqual([event["event"] for event, _ in events], ["frozen", "preview"])
        frozen, full_snapshot = events[0]
        preview, crop_snapshot = events[1]
        self.assertEqual((frozen["width"], frozen["height"]), self.size)
        self.assertEqual(full_snapshot, self.png)
        self.assertEqual((preview["width"], preview["height"]), (13, 9))
        self.assertNotEqual(preview["source"], frozen["source"])
        self.assertRegex(preview["source"], r"^/proc/\d+/fd/\d+$")
        self.assertEqual(screenshot.dimensions(io.BytesIO(crop_snapshot)), (13, 9))
        self.assert_cropped(crop_snapshot, region)
        # Review received the crop, applied edits in crop coordinates and published only it.
        saved = Path(reply["path"]).read_bytes()
        self.assertEqual(saved, self.copied)
        pixels = decode_rgb(saved)
        for py in range(9):
            for px in range(13):
                expected = bytes(3) if px <= 2 and py <= 2 else source_pixel(7 + px, 5 + py)
                self.assertEqual(pixels[py][px], expected, (px, py))

    def test_edit_can_crop_again_inside_the_reviewed_crop(self):
        raw = (b'{"region":[7,5,13,9]}\n' +
               b'{"operations":[{"kind":"crop","color":"#000000","width":1,"x":1,"y":2,"x2":5,"y2":4}]}\n')
        reply, outgoing, _ = self.run_capture(raw, freeze=True, edit=True, destination="copy")
        self.assertTrue(reply["ok"], reply)
        self.assertEqual((reply["width"], reply["height"]), (5, 3))
        self.assertEqual(len([c for c in self.commands if c[0] == "/test/grim"]), 1)
        events = outgoing.events()
        self.assertEqual([event["event"] for event in events], ["frozen", "preview"])
        self.assertEqual((events[1]["width"], events[1]["height"]), (13, 9))
        self.assert_cropped(self.copied, [8, 7, 5, 3])

    def test_edit_cancel_or_invalid_answer_publishes_nothing(self):
        cases = [
            ("eof", b'{"region":[7,5,13,9]}\n'),
            ("invalid-json", b'{"region":[7,5,13,9]}\nnot-json\n'),
            ("wrong-shape", b'{"region":[7,5,13,9]}\n{"operations":"x"}\n'),
            ("bad-operation", b'{"region":[7,5,13,9]}\n{"operations":[{"kind":"crop"}]}\n'),
            ("no-newline", b'{"region":[7,5,13,9]}\n{"operations":[]}'),
        ]
        for label, raw in cases:
            with self.subTest(label=label):
                self.commands.clear()
                self.copied = None
                reply, outgoing, incoming = self.run_capture(raw, freeze=True, edit=True)
                self.assertFalse(reply["ok"], reply)
                self.assertEqual(reply["reason"], "review")
                self.assertEqual(reply["path"], "")
                self.assertFalse(reply["copied"])
                self.assertEqual(self.copied, None)
                self.assertFalse((self.home / "Imagens").exists())
                self.assertEqual(len([c for c in self.commands if c[0] == "/test/grim"]), 1)
                events = outgoing.events()
                self.assertEqual([event["event"] for event in events], ["frozen", "preview"])
                self.assertEqual((events[1]["width"], events[1]["height"]), (13, 9))

    def test_cancel_eof_and_write_failure_never_publish_original(self):
        cases = [("eof", b""), ("truncated", b'{"region":[0,0,4,4]}'),
                 ("partial", b'{"region":[0,0,4,'), ("carriage-return", b'{"region":[0,0,4,4]}\r')]
        for label, raw in cases:
            with self.subTest(label=label):
                self.commands.clear()
                self.copied = None
                with patch.object(screenshot, "publish") as publish, \
                        patch.object(screenshot, "save_png") as save:
                    reply, outgoing, incoming = self.run_capture(raw, freeze=True)
                self.assertFalse(reply["ok"])
                self.assertEqual(reply["reason"], "cancelled")
                self.assertEqual(reply["path"], "")
                self.assertFalse(reply["copied"])
                publish.assert_not_called()
                save.assert_not_called()
                self.assertEqual(self.commands,
                                 [["/test/grim", "-t", "png", "-l", "1", "-o", "DP-1", "-"]])
                self.assertEqual([event["event"] for event in outgoing.events()], ["frozen"])
                self.assertEqual(incoming.buffer.reads, 1)
                self.assert_no_publish()
        # A closed stdout (broken pipe, parent gone) also cancels before reading.
        self.commands.clear()
        incoming = FakeStdin(b'{"region":[0,0,4,4]}\n')
        outgoing = FakeStdout(fail_write=True)
        with patch.object(screenshot, "publish") as publish, \
                patch.object(screenshot.sys, "stdin", incoming), \
                patch.object(screenshot.sys, "stdout", outgoing):
            reply = screenshot.capture("DP-1", env=self.env, run=self.fake_run, freeze=True)
        self.assertFalse(reply["ok"])
        self.assertEqual(reply["reason"], "cancelled")
        publish.assert_not_called()
        self.assertEqual(incoming.buffer.reads, 0)
        self.assertEqual(len(self.commands), 1)
        self.assert_no_publish()

    def test_invalid_selections_are_fully_rejected_without_crop_or_publication(self):
        invalid_lines = [
            b"\n",
            b"null\n",
            b"[]\n",
            b"123\n",
            b'"region"\n',
            b"{}\n",
            b'{"region":null}\n',
            b'{"region":[0,0,4]}\n',
            b'{"region":[0,0,4,4,1]}\n',
            b'{"region":"0,0,4,4"}\n',
            b'{"region":{"x":0,"y":0,"w":4,"h":4}}\n',
            b'{"region":[0,0,4,4],"path":"/tmp/x"}\n',
            b'{"region":[0,0,4,4],"command":"grim"}\n',
            b'{"region":[0,0,4,4],"operations":[]}\n',
            b'{"region":[0,0,4,4],"region":[0,0,2,2]}\n',
            b'{"operations":[]}\n',
            b'{"region":[0,0,4.0,4]}\n',
            b'{"region":[0,0,"4",4]}\n',
            b'{"region":[true,0,4,4]}\n',
            b'{"region":[0,false,4,4]}\n',
            b'{"region":[0,0,4,true]}\n',
            b'{"region":[null,0,4,4]}\n',
            b'{"region":[NaN,0,4,4]}\n',
            b'{"region":[Infinity,0,4,4]}\n',
            b'{"region":[-1,0,4,4]}\n',
            b'{"region":[0,-1,4,4]}\n',
            b'{"region":[0,0,0,4]}\n',
            b'{"region":[0,0,4,0]}\n',
            b'{"region":[0,0,-4,4]}\n',
            b'{"region":[77,0,4,4]}\n',
            b'{"region":[0,47,4,4]}\n',
            b'{"region":[80,0,1,1]}\n',
            b'{"region":[0,50,1,1]}\n',
            b'{"region":[0,0,81,1]}\n',
            b'{"region":[0,0,1,51]}\n',
            b'{"region":[0,0,4,4]\n',
            b'{region:[0,0,4,4]}\n',
            b'{"region":[0,0,4,4]} extra\n',
            b'{"region":[0,0,4,4]}{"region":[0,0,1,1]}\n',
            b'{"region":[\xff,0,4,4]}\n',
            b'{"region":[0,0,4,4]}' + b" " * 1200 + b"\n",
            b'{"region":[0,0,4,4]}' + b" " * 1100,
        ]
        for raw in invalid_lines:
            with self.subTest(raw=raw[:60]):
                self.commands.clear()
                self.copied = None
                with patch.object(screenshot, "publish") as publish, \
                        patch.object(capture_ink, "render") as render:
                    reply, outgoing, incoming = self.run_capture(raw, freeze=True, destination="both")
                self.assertFalse(reply["ok"], (raw, reply))
                self.assertEqual(reply["reason"], "invalid", raw)
                self.assertEqual(reply["path"], "")
                self.assertFalse(reply["copied"])
                publish.assert_not_called()
                render.assert_not_called()
                self.assertEqual(self.commands,
                                 [["/test/grim", "-t", "png", "-l", "1", "-o", "DP-1", "-"]])
                events = outgoing.events()
                self.assertEqual(len(events), 1)
                self.assertEqual(events[0]["event"], "frozen")
                self.assertEqual(incoming.buffer.reads, 1)
                self.assert_no_publish()

    def test_selection_line_limit_accepts_exact_boundary_and_rejects_one_more(self):
        base = b'{"region":[7,5,13,9]}'
        limit = 1024
        accepted = base + b" " * (limit - len(base) - 1) + b"\n"
        self.assertEqual(len(accepted), limit)
        reply, _, _ = self.run_capture(accepted, freeze=True, destination="copy")
        self.assertTrue(reply["ok"], reply)
        self.assertEqual((reply["width"], reply["height"]), (13, 9))
        self.assert_cropped(self.copied, [7, 5, 13, 9])
        rejected = base + b" " * (limit - len(base)) + b"\n"
        self.assertEqual(len(rejected), limit + 1)
        self.commands.clear()
        self.copied = None
        with patch.object(screenshot, "publish") as publish:
            reply, _, _ = self.run_capture(rejected, freeze=True)
        self.assertFalse(reply["ok"])
        self.assertEqual(reply["reason"], "invalid")
        publish.assert_not_called()
        self.assert_no_publish()

    def test_capture_and_crop_failures_never_publish_original(self):
        for behavior in ("fail", "timeout", "empty"):
            with self.subTest(behavior=behavior):
                self.run_behavior = behavior
                self.commands.clear()
                with patch.object(screenshot, "publish") as publish:
                    reply, outgoing, incoming = self.run_capture(
                        b'{"region":[0,0,4,4]}\n', freeze=True)
                self.assertFalse(reply["ok"])
                self.assertEqual(reply["reason"], "capture")
                publish.assert_not_called()
                self.assertEqual(outgoing.lines, [])
                self.assertEqual(incoming.buffer.reads, 0)
                self.assertEqual(len(self.commands), 1)
                self.assert_no_publish()
        self.run_behavior = "ok"
        for blob in (b"", b"not a png", self.png[:30], self.png[:-1]):
            with self.subTest(blob=blob[:12]):
                self.png = blob
                self.commands.clear()
                with patch.object(screenshot, "publish") as publish:
                    reply, outgoing, _ = self.run_capture(
                        b'{"region":[0,0,4,4]}\n', freeze=True)
                self.assertFalse(reply["ok"])
                self.assertEqual(reply["reason"], "capture")
                publish.assert_not_called()
                self.assertEqual(outgoing.lines, [])
                self.assert_no_publish()
        self.png = pattern()
        # Renderer failure (or an invalid crop result) after the freeze handshake.
        for effect in (OSError("cairo"), None):
            with self.subTest(effect=effect):
                self.commands.clear()
                with patch.object(screenshot, "publish") as publish, \
                        patch.object(capture_ink, "render",
                                     side_effect=effect) as render:
                    if effect is None:
                        render.side_effect = lambda source, dest, ops: None
                    reply, outgoing, _ = self.run_capture(
                        b'{"region":[7,5,13,9]}\n', freeze=True)
                self.assertFalse(reply["ok"])
                self.assertEqual(reply["reason"], "capture")
                publish.assert_not_called()
                self.assertEqual(outgoing.events()[0]["event"], "frozen")
                self.assert_no_publish()

    def test_incompatible_options_and_all_guards_run_before_capture(self):
        for kwargs in ({"freeze": True, "region": [0, 0, 4, 4]},
                       {"freeze": True, "region": [0, 0, 4, 4], "edit": True},
                       {"freeze": True, "sample": True},
                       {"freeze": True, "sample": True, "edit": True},
                       {"freeze": True, "format": "gif"},
                       {"freeze": True, "quality": 0},
                       {"freeze": True, "destination": "disk"},
                       {"freeze": True, "output": ""}):
            with self.subTest(kwargs=str(kwargs)[:80]):
                output = kwargs.pop("output", "DP-1")
                region = kwargs.pop("region", None)
                with patch.object(screenshot, "publish") as publish:
                    reply, outgoing, incoming = self.run_capture(b"", output=output,
                                                                 region=region, **kwargs)
                self.assertFalse(reply["ok"])
                self.assertEqual(reply["reason"], "invalid")
                self.assertEqual(self.commands, [])
                self.assertEqual(outgoing.lines, [])
                self.assertEqual(incoming.buffer.reads, 0)
                publish.assert_not_called()
                self.assert_no_publish()
        # Session and preview guards are unchanged for freeze.
        bad_envs = [
            {"WAYLAND_DISPLAY": ""},
            {"WAYLAND_SOCKET": "3"},
            {"JAY_SHELL_SESSION": ""},
            {"WAYLAND_DISPLAY": "/outside/wayland-1"},
            {"XDG_RUNTIME_DIR": "relative"},
            {"ANANTA_GRIM": ""},
            {"ANANTA_WL_COPY": ""},
        ]
        base_env = dict(self.env)
        for change in bad_envs:
            with self.subTest(change=change):
                self.env = dict(base_env, **change)
                self.commands.clear()
                reply, outgoing, _ = self.run_capture(
                    b'{"region":[0,0,4,4]}\n', freeze=True,
                    destination="copy" if "ANANTA_WL_COPY" in change else "both")
                self.assertFalse(reply["ok"])
                expected = "preview" if any(k in change for k in (
                    "WAYLAND_DISPLAY", "WAYLAND_SOCKET", "JAY_SHELL_SESSION",
                    "XDG_RUNTIME_DIR")) else "unavailable"
                self.assertEqual(reply["reason"], expected)
                self.assertEqual(self.commands, [])
                self.assertEqual(outgoing.lines, [])
        self.env = dict(base_env)
        # Hyprland attached requires confirmed session identity before capture.
        hypr = {"WAYLAND_DISPLAY": "wayland-10", "ANANTA_SESSION_BACKEND": "hyprland",
                "ANANTA_DESKTOP": "1", "ANANTA_SESSION_ROLE": "attached",
                "ANANTA_GRIM": "/test/grim", "ANANTA_WL_COPY": "/test/wl-copy"}
        saved_env = self.env
        self.env = hypr
        with patch("session_identity.identify", return_value={"identityValid": False}) as identify, \
                patch.object(screenshot, "publish") as publish:
            reply, outgoing, _ = self.run_capture(b'{"region":[0,0,4,4]}\n', freeze=True)
        self.assertEqual(reply["reason"], "preview")
        identify.assert_called_once()
        publish.assert_not_called()
        self.assertEqual(self.commands, [])
        self.assertEqual(outgoing.lines, [])
        self.env = saved_env
        # Unsafe custom directories keep being refused in nested mode.
        outside = self.root / "outside"
        outside.mkdir(mode=0o700)
        reply, _, _ = self.run_capture(b'{"region":[0,0,4,4]}\n', freeze=True,
                                       destination="save", directory=str(outside))
        self.assertEqual(reply["reason"], "invalid")
        self.assertEqual(self.commands, [])

    def test_embedded_preview_jay_freeze_captures_once_and_crops(self):
        self.embedded()
        watch = self.snapshot_watcher()
        reply, outgoing, _ = self.run_capture(b'{"region":[5,4,10,8]}\n',
                                              output="EmbeddedWindow-2",
                                              preview_size=self.size, freeze=True,
                                              destination="copy", watcher=watch)
        self.assertTrue(reply["ok"], reply)
        self.assertEqual((reply["width"], reply["height"]), (10, 8))
        jay_calls = [c for c in self.commands if c[0] == sys.executable]
        copy_calls = [c for c in self.commands if c[0] == "/test/wl-copy"]
        self.assertEqual(len(jay_calls), 1)
        self.assertEqual(len(copy_calls), 1)
        self.assertFalse([c for c in self.commands if c[0] == "/test/grim"])
        self.assert_cropped(self.copied, [5, 4, 10, 8])
        events = outgoing.events()
        self.assertEqual(len(events), 1)
        event, full_snapshot = watch.events[0]
        self.assertEqual(event["event"], "frozen")
        self.assertEqual((event["width"], event["height"]), self.size)
        self.assertEqual(full_snapshot, self.png)
        # Cursor stays forbidden on embedded preview; window size mismatch fails capture.
        self.commands.clear()
        self.copied = None
        reply, outgoing, _ = self.run_capture(b"", output="EmbeddedWindow-2",
                                              preview_size=self.size, freeze=True, cursor=True)
        self.assertEqual(reply["reason"], "unavailable")
        self.assertEqual(self.commands, [])
        reply, outgoing, _ = self.run_capture(b'{"region":[0,0,4,4]}\n',
                                              output="EmbeddedWindow-2",
                                              preview_size=(79, 50), freeze=True)
        self.assertEqual(reply["reason"], "capture")
        self.assertEqual(outgoing.lines, [])
        self.assertEqual(len([c for c in self.commands if c[0] == sys.executable]), 1)
        self.assert_no_publish()

    @unittest.skipUnless(screenshot._magick(), "requer ImageMagick em /usr/bin/magick")
    def test_formats_and_destinations_apply_to_the_crop(self):
        inside = self.home / "Escolhida"
        inside.mkdir(mode=0o700)
        watch = self.snapshot_watcher()
        reply, _, _ = self.run_capture(b'{"region":[7,5,13,9]}\n', freeze=True,
                                       destination="both", format="webp",
                                       quality=70, directory=str(inside), watcher=watch)
        self.assertTrue(reply["ok"], reply)
        self.assertEqual(reply["reason"], "")
        self.assertTrue(reply["copied"])
        self.assertEqual((reply["width"], reply["height"]), (13, 9))
        path = Path(reply["path"])
        self.assertEqual(path.suffix, ".webp")
        self.assertEqual(path.parent, inside)
        self.assertEqual(identify(path), ("WEBP", 13, 9))
        self.assertEqual(screenshot.dimensions(io.BytesIO(self.copied)), (13, 9))
        self.assert_cropped(self.copied, [7, 5, 13, 9])
        self.assertEqual(len(self.magick_calls), 1)
        self.assertIn("-quality", self.magick_calls[0])
        self.assertEqual(self.magick_calls[0][self.magick_calls[0].index("-quality") + 1], "70")
        self.assertEqual(len([c for c in self.commands if c[0] == "/test/grim"]), 1)
        self.assertNotEqual(self.copied, self.png)
        # Save-only does not invoke wl-copy and keeps the crop as PNG.
        self.commands.clear()
        self.copied = None
        reply, _, _ = self.run_capture(b'{"region":[3,2,6,5]}\n', freeze=True,
                                       destination="save", directory=str(inside))
        self.assertTrue(reply["ok"], reply)
        self.assertFalse(reply["copied"])
        self.assertEqual(Path(reply["path"]).parent, inside)
        self.assertEqual(screenshot.dimensions(io.BytesIO(Path(reply["path"]).read_bytes())), (6, 5))
        self.assertFalse([c for c in self.commands if c[0] == "/test/wl-copy"])
        # Copy-only leaves no files in the preview home.
        self.commands.clear()
        self.copied = None
        before = sorted(inside.iterdir())
        reply, _, _ = self.run_capture(b'{"region":[1,1,4,3]}\n', freeze=True,
                                       destination="copy")
        self.assertTrue(reply["ok"], reply)
        self.assertEqual(reply["path"], "")
        self.assertTrue(reply["copied"])
        self.assertEqual(sorted(inside.iterdir()), before)
        self.assertFalse((self.home / "Imagens").exists())
        self.assert_cropped(self.copied, [1, 1, 4, 3])

    def test_cli_freeze_option_and_incompatible_flags(self):
        expected = dict(ok=True, reason="", path=str(self.home / "x.png"), copied=False,
                        width=13, height=9)
        out = io.StringIO()
        argv = ["screenshot.py", "DP-1", "--freeze", "--edit", "--cursor", "--format", "webp",
                "--quality", "55", "--destination", "save", "--directory", str(self.home)]
        with patch.object(screenshot, "capture", return_value=expected) as capture, \
                patch.object(screenshot.sys, "argv", argv), \
                patch.object(screenshot.sys, "stdout", out):
            code = screenshot.main()
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out.getvalue()), expected)
        capture.assert_called_once_with(
            "DP-1", None, destination="save", cursor=True, preview_size=None, edit=True,
            sample=False, format="webp", quality=55, directory=str(self.home), freeze=True)
        out = io.StringIO()
        with patch.object(screenshot, "capture", return_value=expected) as capture, \
                patch.object(screenshot.sys, "argv", ["screenshot.py", "DP-1"]), \
                patch.object(screenshot.sys, "stdout", out):
            screenshot.main()
        self.assertFalse(capture.call_args.kwargs.get("freeze", False))
        capture.assert_called_once_with(
            "DP-1", None, destination="both", cursor=False, preview_size=None, edit=False,
            sample=False, format="png", quality=90, directory=None)
        # --freeze with --region or --sample is rejected before capture with JSON output.
        for extra in (["--region", "0", "0", "4", "4"], ["--sample"]):
            with self.subTest(extra=extra):
                self.commands.clear()
                out = io.StringIO()
                with patch.dict(os.environ, self.env, clear=True), \
                        patch.object(screenshot.sys, "argv",
                                     ["screenshot.py", "DP-1", "--freeze", *extra]), \
                        patch.object(screenshot.sys, "stdout", out):
                    code = screenshot.main()
                reply = json.loads(out.getvalue())
                self.assertEqual(code, 1)
                self.assertEqual(reply["reason"], "invalid")
                self.assertEqual(set(reply), {"ok", "reason", "path", "copied", "width", "height"})
                self.assertEqual(self.commands, [])

    def test_frozen_selection_helper_bounds_and_strictness(self):
        with os.fdopen(os.memfd_create("freeze-helper"), "w+b") as stream:
            stream.write(self.png)
            stream.flush()
            out = FakeStdout()
            self.assertEqual(
                screenshot._frozen_selection(stream, io.BytesIO(b'{"region":[2,3,4,5]}\n'), out),
                (2, 3, 4, 5))
            event = json.loads(out.lines[0])
            self.assertEqual((event["width"], event["height"]), self.size)
            self.assertEqual(event["event"], "frozen")
            for raw, error in [
                (b"", EOFError),
                (b'{"region":[0,0,4,4]}', EOFError),
                (b'{"region":[0,0,4,4]}\r', EOFError),
                (b'{"region":[0,0,4,4],"x":1}\n', ValueError),
                (b'{"region":[0,0,4,4],"region":[0,0,2,2]}\n', ValueError),
                (b'{"region":[0,0,true,4]}\n', ValueError),
                (b'{"region":[78,0,4,4]}\n', ValueError),
                (b'{"region":[0,48,4,4]}\n', ValueError),
            ]:
                with self.subTest(raw=raw), self.assertRaises(error):
                    screenshot._frozen_selection(stream, io.BytesIO(raw), FakeStdout())


if __name__ == "__main__":
    unittest.main()
