"""A visual-only editor must work without invoking a compositor or its tools."""
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import shell_profile as profiles


class VisualUndo(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.enterContext(patch.dict(os.environ, {"XDG_STATE_HOME":str(self.root/"state")}))
        for fn in ("read_state", "save_state"):
            self.enterContext(patch.object(profiles.jay_config,fn,side_effect=AssertionError("native operation")))
        self.current=profiles.shell_json_path()
        self.current.parent.mkdir(parents=True,mode=0o700)
        self.current.write_text(json.dumps({"version":1, "barEdge":"top", "language":"en", "barHeight":40}))
        self.path=self.root/"sample.json"
        self.path.write_text(json.dumps({"version":1, "format":profiles.PROFILE_FORMAT,
            "shell":{"barHeight":56,"barEdge":"left"}, "jay":{"theme_border_width":9}}))
        self.request={"allowJay":False, "includeJay":False, "path":str(self.path)}

    def work(self, op, **fields):
        return profiles.handle_request(self.request | {"op":op} | fields)

    def test_visual_round_trip_never_requires_jay(self):
        export=self.work("export",name="Visual",includeAssets=False,path="")
        self.assertTrue(export["ok"])
        preview=self.work("inspect")
        self.assertTrue(preview["hasJay"])
        applied=self.work("apply",planToken=preview["planToken"])
        self.assertTrue(applied["canUndo"])
        self.assertFalse(applied["undoRequiresJay"])
        self.assertFalse(self.work("list")["undoRequiresJay"])
        self.assertFalse(self.work("inspect")["undoRequiresJay"])
        self.assertEqual(json.loads(self.current.read_bytes())["barEdge"],"left")
        restored=self.work("undo")
        self.assertFalse(restored["canUndo"])
        self.assertFalse(profiles.undo_path().exists())
        state=json.loads(self.current.read_bytes())
        self.assertEqual((state["barHeight"],state["barEdge"],state["language"]), (40,"top","en"))

    def test_mixed_undo_appearing_after_preview_never_half_applies(self):
        preview=self.work("inspect")
        journal=profiles.undo_path()
        journal.write_text(json.dumps({
            "version":2, "shell":{"barHeight":{"before":{"present":True,"value":60},"after":40}},
            "jay":{"connector":"VO-Lab","fields":{"theme_border_width":{"before":3,"after":9}}},
        }))
        before=self.current.read_bytes(),journal.read_bytes()
        self.assertTrue(self.work("list")["undoRequiresJay"])
        self.assertTrue(self.work("inspect")["undoRequiresJay"])
        for action in ("apply", "undo"):
            with self.assertRaisesRegex(profiles.ProfileError,"Jay"):
                self.work(action,planToken=preview["planToken"])
            self.assertEqual((self.current.read_bytes(),journal.read_bytes()),before)

    def test_refuses_truthy_permission_and_native_changes(self):
        before=self.current.read_bytes()
        for op in ("export", "inspect", "apply", "undo"):
            with self.assertRaises(profiles.ProfileError):
                self.work(op,allowJay="false")
            if op!="undo":
                with self.assertRaisesRegex(profiles.ProfileError,"Jay"):
                    self.work(op,includeJay=True)
        self.assertEqual(self.current.read_bytes(),before)
        self.assertFalse(profiles.undo_path().exists())

    def test_invalid_journal_is_not_replaced_in_editor(self):
        journal=profiles.undo_path()
        journal.write_bytes(b"bad")
        before=self.current.read_bytes()
        with self.assertRaises(profiles.ProfileError):
            self.work("apply")
        self.assertEqual(journal.read_bytes(),b"bad")
        self.assertEqual(self.current.read_bytes(),before)
