"""Only synthetic text and in-process bytes, without a real clipboard."""
import base64
import hashlib
import io
import json
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import share_code as qr
from synthetic_binaries import synthetic_binaries


class ShareCodeTests(unittest.TestCase):
    def test_rejects_invalid_and_oversized_without_starting(self):
        for data in [b'', b'\x00', b'null', b'5', b'""', b'" \\t "', b'"\\udfff"',
                     b'"\\u0000"', b'x'*18000, b'"'+b'a'*1537+b'"',
                     json.dumps("🚲"*385).encode()]:
            result = qr.process(io.BytesIO(data), lambda *a, **kw: self.fail("unexpected command"))
            self.assertFalse(result["ok"])
            self.assertNotIn("image", result)

    def test_only_standard_input_contains_text(self):
        called = []
        phrase = "Café com leite\n☀ 0123"
        def fake(cmd, **kw):
            called.append(cmd)
            self.assertEqual(cmd[0], "/usr/bin/qrencode")
            self.assertEqual(cmd[-1], "-")
            self.assertNotIn("Café", repr(cmd))
            self.assertEqual(kw["input"], phrase.encode())
            self.assertFalse(kw.get("shell"))
            self.assertLessEqual(kw["timeout"], 4)
            self.assertEqual(set(kw["env"]), {"LC_ALL"})
            return subprocess.CompletedProcess(cmd, 0, b'no')
        with synthetic_binaries(qr.binaries, ("qrencode",)):
            result = qr.process(io.BytesIO(json.dumps(phrase).encode()), fake)
        self.assertFalse(result["ok"])
        self.assertEqual(len(called), 1)
        self.assertNotIn("Café", repr(result))

    def test_missing_tool_and_timeout_are_safe(self):
        with synthetic_binaries(qr.binaries, ("qrencode",)):
            for err in [OSError(), subprocess.TimeoutExpired("cmd", 2)]:
                def fail(*a, **kw):
                    raise err
                self.assertEqual(qr.process(io.BytesIO(b'"example"'), fail), {"ok": False, "reason": "unavailable"})

    def test_missing_trusted_encoder_is_unavailable_without_executing_raw_path(self):
        def fail(*a, **kw):
            self.fail("unexpected command")
        with patch.object(qr.binaries, "resolve", return_value=None):
            result = qr.process(io.BytesIO(b'"example"'), fail)
        self.assertEqual(result, {"ok": False, "reason": "unavailable"})

    def test_png_from_synthetic_encoder_is_reproducible_and_input_sensitive(self):
        def render(text):
            payload = text.encode("utf-8")

            def fake(cmd, **kw):
                self.assertEqual(cmd, ["/usr/bin/qrencode", "-8", "-t", "ASCII",
                                       "-s", "1", "-m", "4", "-l", "M", "-o", "-"])
                self.assertEqual(kw["input"], payload)
                self.assertEqual(kw["env"], {"LC_ALL": "C"})
                self.assertFalse(kw.get("shell"))
                digest = hashlib.sha256(payload).digest()
                side = 29 + 4 * (digest[0] % 2)
                bits = digest * (side * side // len(digest) + 1)
                pixels = b"".join(b"##" if bits[i] & 1 else b"  "
                                  for i in range(side * side))
                rows = [pixels[r * side * 2:(r + 1) * side * 2]
                        for r in range(side)]
                return subprocess.CompletedProcess(cmd, 0, b"\n".join(rows) + b"\n")

            with synthetic_binaries(qr.binaries, ("qrencode",)):
                result = qr.process(io.BytesIO(json.dumps(text).encode()), fake)
            self.assertTrue(result["ok"], result)
            raw = base64.b64decode(result["image"], validate=True)
            self.assertTrue(raw.startswith(b"\x89PNG\r\n\x1a\n"))
            width = int.from_bytes(raw[16:20],"big")
            self.assertEqual(width, int.from_bytes(raw[20:24],"big"))
            self.assertGreater(width, 100)
            self.assertLessEqual(width, 800)
            return raw
        self.assertEqual(render("Bom dia!\n📎"), render("Bom dia!\n📎"))
        self.assertNotEqual(render("a"*1536), render("a"*1535+"b"))


if __name__ == "__main__":
    unittest.main()

