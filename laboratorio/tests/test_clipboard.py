"""No connection to a display. Only generated raster data and anonymous pipes."""
import asyncio
import base64
import io
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import unittest
from unittest.mock import patch
import zlib

LAB = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(LAB))
import clipboard as clip


def png(width=31, height=17):
    def part(key, data=b""):
        return struct.pack(">I", len(data)) + key + data + struct.pack(">I", zlib.crc32(key + data))
    rows = b"".join(b"\0" + bytes((42, 8, y % 256, 127)) * width for y in range(height))
    return (b"\x89PNG\r\n\x1a\n" + part(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0))
            + part(b"tEXt", b"private\0test-secret") + part(b"IDAT", zlib.compress(rows)) + part(b"IEND"))


class ImageTests(unittest.TestCase):
    def test_reject_invalid_and_incomplete_without_invoking_decoders(self):
        with patch.object(clip, "decode") as decode:
            for mime, blob in [("image/png", b""), ("image/png", png()[:-1]), ("image/jpeg", png()),
                               ("image/gif", b"GIF89a"), ("text/plain", b"hello"),
                               ("image/webp", b"RIFF\x01\0\0\0WEBP"), ("image/jpeg", b"\xff\xd8\xffabc"),
                               ("image/png", b"x" * (clip.MAX_IMAGE + 1))]:
                with self.subTest(mime=mime), self.assertRaises((ValueError, OSError)):
                    clip.thumbnail(mime, blob)
            original = png()
            for w, h in ((10000, 3000), (16385, 3)):
                with self.assertRaises(OverflowError):
                    clip.thumbnail("image/png", original[:16] + struct.pack(">II", w, h) + original[24:])
        decode.assert_not_called()

    @unittest.skipUnless(clip.supported({"ANANTA_WL_COPY": "/usr/bin/wl-copy"}), "FFmpeg e wl-copy")
    def test_real_thumbnail_across_formats(self):
        for mime, encoder in (("image/png", "png"), ("image/jpeg", "mjpeg"), ("image/webp", "libwebp")):
            with self.subTest(mime=mime):
                blob = png(1040, 520)
                if mime != "image/png":
                    blob = subprocess.run(["/usr/bin/ffmpeg", "-v", "error", "-threads", "1", "-filter_threads",
                                           "1", "-i", "pipe:0", "-threads", "1", "-c:v", encoder,
                                           "-frames:v", "1", "-f", "image2pipe", "pipe:1"],
                                          input=blob, capture_output=True, timeout=5, check=True).stdout
                data = clip.thumbnail(mime, blob)
                self.assertEqual(data["mime"], mime)
                self.assertEqual((data["width"], data["height"], data["size"]), (1040, 520, len(blob)))
                start, encoded = data["preview"].split(",", 1)
                self.assertEqual(start, "data:image/webp;base64")
                preview = base64.b64decode(encoded, validate=True)
                self.assertNotIn(b"test-secret", preview)
                self.assertEqual(clip.tipo_do_cabecalho(preview), "WEBP")
                size = subprocess.run(["/usr/bin/ffprobe", "-v", "error", "-show_entries",
                                       "stream=width,height", "-of", "csv=p=0", "pipe:0"],
                                      input=preview, capture_output=True, check=True, timeout=4)
                self.assertEqual(size.stdout.strip(), b"600,300")

    def test_data_gate(self):
        for path in ("", "/bin/false", "wl-copy"):
            self.assertFalse(clip.supported({"ANANTA_WL_COPY": path}))
        for args in ([], ["--clear-session"]):
            run = subprocess.run([sys.executable, "-B", str(LAB / "clipboard.py"), *args], env={},
                                 capture_output=True, timeout=4)
            self.assertEqual(run.returncode, 2 if not args else 1)
            self.assertEqual((run.stdout, run.stderr), (b"", b""))

    def test_limits_evict_oldest_image_and_deduplicate(self):
        originals = clip.Originals()
        def put(value):
            return originals.remember("image/png", value, {"width": 10})
        first = put(b"a")["key"]
        second = put(b"b")["key"]
        self.assertEqual(put(b"a")["key"], first)
        self.assertEqual(list(originals.items), [second, first])
        with patch.object(clip, "MAX_TOTAL", 7):
            self.assertEqual(put(b"123456")["dropped"], [second])
            self.assertEqual(put(b"1234567")["dropped"][0], first)
        for i in range(clip.MAX_IMAGES + 2):
            put(bytes([i]))
        self.assertEqual(len(originals.items), clip.MAX_IMAGES)
        self.assertEqual(next(iter(originals.items.values()))[1], b"\x02")
        with self.assertRaises(ValueError):
            put(b"z" * (clip.MAX_IMAGE + 1))

    def test_pins_evict_unpinned_and_stay_bounded(self):
        c=clip.Originals()
        with patch.object(clip,"MAX_IMAGES",2):
            def put(data):
                return c.remember("image/png",data,{})["key"]
            older,newer=put(b"a"),put(b"b")
            c.pin(older,True)
            third=put(b"c")
            self.assertNotIn(newer,c.items)
            c.pin(third,True)
            self.assertNotIn(put(b"d"),c.items)
            self.assertEqual(set(c.items), {older,third})
            c.forget(older)
            self.assertEqual(c.pins,{third})
            c.pin(third,False)
            self.assertFalse(c.pins)

    def test_helper_requires_attached_identity_at_both_checks(self):
        base={"ANANTA_SESSION_ROLE":"attached","ANANTA_SESSION_BACKEND":"hyprland",
              "ANANTA_DESKTOP":"1","XDG_RUNTIME_DIR":"/synthetic"}
        full={"identityValid":True,"backend":"hyprland","role":"attached"}
        with patch("session_tools.build",return_value=Path("/synthetic/reader")) as build, \
             patch("session_identity.identify") as identify:
            for flags in ({"MAFU_NESTED":"1"},{"JAY_SHELL_SESSION":"1"},{"WAYLAND_SOCKET":""},{"ANANTA_SESSION_ROLE":"lab"}):
                self.assertFalse(clip.reader_path(dict(base,**flags)))
            identify.assert_not_called()
            build.assert_not_called()
            identify.side_effect=[full,{"identityValid":False},full,full]
            self.assertFalse(clip.reader_path(base))
            self.assertNotIn("ANANTA_CLIPBOARD_HELPER",base)
            self.assertEqual(clip.reader_path(base),"/synthetic/reader")
            self.assertEqual(base["ANANTA_CLIPBOARD_HELPER"],"/synthetic/reader")

    def test_restore_only_original_bytes_through_stdin(self):
        originals = clip.Originals()
        original = png()
        key = originals.remember("image/png", original, {"preview": "tiny"})["key"]
        def sender(cmd, *, stdin, **kwargs):
            self.assertEqual(cmd, ["/test/wl-copy", "--type", "image/png"])
            self.assertEqual(stdin.read(), original)
            self.assertTrue(kwargs["check"])
            self.assertEqual(kwargs["stderr"], subprocess.DEVNULL)
        with patch.object(clip.subprocess, "run", side_effect=sender) as write:
            self.assertFalse(originals.copy(key, {}))
            with patch.object(clip, "_tool", return_value="/test/wl-copy"):
                self.assertFalse(originals.copy("missing", {}))
                self.assertTrue(originals.copy(key, {}))
                write.assert_called_once()
                write.side_effect = subprocess.TimeoutExpired("wl-copy", 4)
                self.assertFalse(originals.copy(key, {}))
                self.assertIn(key, originals.items)


class FrameTests(unittest.IsolatedAsyncioTestCase):
    async def test_fragmented_image_and_multiline_text_do_not_interfere(self):
        data = b"abc\x00\n" + b'{"event":"text","text":"not an event"}\n' + bytes(range(256))
        stream = asyncio.StreamReader()
        cache = clip.Originals()
        stream.feed_data(json.dumps({"event":"image", "mime":"image/png", "size":len(data)}).encode() + b"\n")
        stream.feed_data(data[:2])
        stream.feed_data(data[2:] + b'{"event":"text","text":"a\\nb"}\n')
        with patch.object(clip, "thumbnail", return_value={"preview":"tiny"}), \
                patch("sys.stdout", new_callable=io.StringIO) as out:
            await clip.accept(stream, cache, 3, True)
            await clip.accept(stream, cache, 3, True)
        rows = [json.loads(line) for line in out.getvalue().splitlines()]
        self.assertEqual([r["event"] for r in rows], ["image", "text"])
        self.assertNotIn("not an event", out.getvalue())
        self.assertEqual(rows[1]["text"], "a\nb")
        self.assertEqual(rows[0]["epoch"], 3)
        self.assertEqual(cache.items[rows[0]["key"]], ("image/png", data))

    async def test_truncated_or_unexpected_frames_never_create_entries(self):
        cache = clip.Originals()
        for size, images in [(0, True), (clip.MAX_IMAGE + 1, True), (50, False), (50, True)]:
            stream = asyncio.StreamReader()
            stream.feed_data(json.dumps({"event":"image", "mime":"image/png", "size":size}).encode() + b"\nx")
            stream.feed_eof()
            with self.assertRaises((EOFError, ValueError)):
                await clip.accept(stream, cache, 1, images)
        self.assertEqual(len(cache.items), 0)


if __name__ == "__main__":
    unittest.main()
