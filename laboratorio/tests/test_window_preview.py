"""The bridge is confined to an opt-in, tagged client in a disposable Jay."""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

LAB = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(LAB))
from jay_config import tomlkit
import bindings
import window_preview as preview


class PreviewPolicy(unittest.TestCase):
    def setUp(self):
        self.doc = tomlkit.document()
        bindings.configure(self.doc, {"shell_launcher": "Super_L"}, initial=True)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.exe = self.root / "jay-miniaturas" / "window-preview"

    def test_scoped_to_one_executable_and_tag(self):
        self.assertNotIn("screencopy", tomlkit.dumps(self.doc))
        with patch.object(preview, "build", return_value=self.exe):
            preview.enable(self.doc, self.root)
        doc = tomlkit.parse(tomlkit.dumps(self.doc)).unwrap()
        qs, helper = doc["clients"]
        self.assertNotIn("screencopy", qs["capabilities"])
        self.assertEqual(helper["match"], {"exe": str(self.exe), "tag": bindings.TAG})
        self.assertEqual(helper["capabilities"], ["foreign-toplevel-list", "screencopy"])
        self.assertEqual(doc["on-graphics-initialized"]["exec"]["env"][preview.OPT_IN], "1")

    def test_compile_failure_preserves_the_original(self):
        original = tomlkit.dumps(self.doc)
        with patch.object(preview, "build", side_effect=FileNotFoundError), self.assertRaises(FileNotFoundError):
            preview.enable(self.doc, self.root)
        self.assertEqual(original, tomlkit.dumps(self.doc))

    def test_foreign_profile_is_not_extended(self):
        self.doc["on-graphics-initialized"]["exec"]["tag"] = "other"
        with patch.object(preview, "build") as build, self.assertRaises(ValueError):
            preview.enable(self.doc, self.root)
        build.assert_not_called()

    def test_reject_public_or_existing_directories(self):
        self.root.chmod(0o755)
        with self.assertRaises(ValueError):
            preview.build(self.root)
        self.root.chmod(0o700)
        self.exe.parent.mkdir()
        with self.assertRaises(FileExistsError):
            preview.build(self.root)
