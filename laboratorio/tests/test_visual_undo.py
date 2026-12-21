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
        self.assertTrue(preview["ok"])
        self.assertFalse(preview["hasJay"])
        self.assertTrue(any("Ajustes do Jay" in w and "ignorados" in w
                            for w in preview["warnings"]))
        applied=self.work("apply",planToken=preview["planToken"])
        self.assertTrue(applied["ok"])
        self.assertFalse(applied["appliedJay"])
        self.assertTrue(applied["canUndo"])
        self.assertFalse(applied["undoRequiresJay"])
        self.assertFalse(self.work("list")["undoRequiresJay"])
        self.assertFalse(self.work("inspect")["undoRequiresJay"])
        state=json.loads(self.current.read_bytes())
        self.assertEqual((state["barHeight"],state["barEdge"]),(56,"left"))
        restored=self.work("undo")
        self.assertTrue(restored["ok"])
        self.assertFalse(restored["jayRestored"])
        self.assertFalse(restored["canUndo"])
        self.assertFalse(profiles.undo_path().exists())
        state=json.loads(self.current.read_bytes())
        self.assertEqual((state["barHeight"],state["barEdge"],state["language"]), (40,"top","en"))
        self.assertNotIn("jay", state)

    def test_legacy_jay_in_undo_journal_is_ignored_without_half_applying(self):
        preview=self.work("inspect")
        self.assertTrue(preview["ok"])
        journal=profiles.undo_path()
        journal.write_text(json.dumps({
            "version":2, "shell":{"barHeight":{"before":{"present":True,"value":60},"after":40}},
            "jay":{"connector":"VO-Lab","fields":{"theme_border_width":{"before":3,"after":9}}},
        }))
        self.assertFalse(self.work("list")["undoRequiresJay"])
        self.assertFalse(self.work("inspect")["undoRequiresJay"])
        restored=self.work("undo")
        self.assertTrue(restored["ok"])
        self.assertFalse(restored["jayRestored"])
        self.assertFalse(restored["canUndo"])
        self.assertFalse(journal.exists())
        state=json.loads(self.current.read_bytes())
        self.assertEqual(state["barHeight"],60)
        self.assertNotIn("jay", state)

    def test_refuses_truthy_permission_and_ignores_removed_jay_flags(self):
        before=self.current.read_bytes()
        for op in ("export", "inspect", "apply", "undo"):
            with self.assertRaises(profiles.ProfileError):
                self.work(op,allowJay="false")
        self.assertEqual(self.current.read_bytes(),before)
        self.assertFalse(profiles.undo_path().exists())

        exported=self.work("export",name="Sem Jay",includeAssets=False,path="",includeJay=True)
        self.assertTrue(exported["ok"])
        self.assertNotIn("jay", Path(exported["path"]).read_text())
        inspected=self.work("inspect",includeJay=True)
        self.assertTrue(inspected["ok"])
        self.assertFalse(inspected["hasJay"])
        applied=self.work("apply",includeJay=True)
        self.assertTrue(applied["ok"])
        self.assertFalse(applied["appliedJay"])
        self.assertTrue(self.work("undo")["ok"])
        self.assertEqual(json.loads(self.current.read_bytes()), json.loads(before))
        self.assertFalse(profiles.undo_path().exists())

    def test_invalid_journal_is_replaced_only_by_a_complete_transaction(self):
        journal=profiles.undo_path()
        journal.write_bytes(b"bad")
        result=self.work("apply")
        self.assertTrue(result["ok"])
        record=json.loads(journal.read_bytes())
        self.assertEqual(record["version"],2)
        self.assertEqual(record["jay"],{})
        self.assertEqual(json.loads(self.current.read_bytes())["barHeight"],56)
        self.assertTrue(self.work("undo")["ok"])
        self.assertEqual(json.loads(self.current.read_bytes())["barHeight"],40)
        self.assertFalse(journal.exists())


if __name__ == "__main__":
    unittest.main()
