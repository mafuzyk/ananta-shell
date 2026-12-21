"""Pure contract tests for laboratorio/default_apps.py (no real XDG mutations)."""
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

LAB = Path(__file__).resolve().parents[1]
if str(LAB) not in sys.path:
    sys.path.insert(0, str(LAB))

import default_apps as da


class DefaultAppsTests(unittest.TestCase):
    def test_read_queries_trusted_xdg_tools_without_shell(self):
        calls = []

        def fake_run(cmd):
            calls.append(cmd)
            if cmd[0] == "/usr/bin/xdg-settings":
                return subprocess.CompletedProcess(cmd, 0, "helium.desktop\n", "")
            if cmd[-1] == "inode/directory":
                return subprocess.CompletedProcess(cmd, 0, "org.kde.dolphin.desktop\n", "")
            if cmd[-1] == "text/plain":
                return subprocess.CompletedProcess(cmd, 0, "org.kde.kate.desktop\n", "")
            return subprocess.CompletedProcess(cmd, 0, "", "")

        resolver = lambda name: "/usr/bin/" + name if name in ("xdg-mime", "xdg-settings") else None
        with patch.object(da.binaries, "resolve", side_effect=resolver), \
                patch.object(da, "_run", side_effect=fake_run):
            result = da.handle({"op": "read"})
        self.assertTrue(result["ok"])
        self.assertTrue(result["available"])
        self.assertEqual(result["xdg"], {
            "browser": "helium.desktop",
            "files": "org.kde.dolphin.desktop",
            "editor": "org.kde.kate.desktop",
        })
        self.assertTrue(all(cmd[0].startswith("/usr/bin/") for cmd in calls))

    def test_set_rejects_invalid_categories_and_desktop_ids(self):
        resolver = lambda name: "/usr/bin/" + name
        with patch.object(da.binaries, "resolve", side_effect=resolver), \
                patch.object(da, "_run", side_effect=AssertionError("must not run")):
            for bad in (
                {"op": "set", "category": "terminal", "desktop": "foot.desktop"},
                {"op": "set", "category": "browser", "desktop": "../evil.desktop"},
                {"op": "set", "category": "files", "desktop": "bad;id.desktop"},
                {"op": "set", "category": "editor", "desktop": "noext"},
                {"op": "set", "category": "browser", "desktop": "a/b.desktop"},
                {"op": "delete"},
                "not-a-dict",
            ):
                with self.subTest(bad=bad):
                    res = da.handle(bad)
                    self.assertFalse(res["ok"])

    def test_set_browser_updates_settings_and_all_mime_types_then_confirms(self):
        calls = []

        def fake_run(cmd):
            calls.append(cmd)
            if cmd[:2] == ["/usr/bin/xdg-settings", "get"]:
                return subprocess.CompletedProcess(cmd, 0, "helium.desktop\n", "")
            return subprocess.CompletedProcess(cmd, 0, "", "")

        resolver = lambda name: "/usr/bin/" + name if name in ("xdg-mime", "xdg-settings") else None
        with patch.object(da.binaries, "resolve", side_effect=resolver), \
                patch.object(da, "_run", side_effect=fake_run):
            res = da.handle({"op": "set", "category": "browser", "desktop": "helium.desktop"})
        self.assertTrue(res["ok"])
        self.assertEqual(res["xdg"]["browser"], "helium.desktop")
        self.assertIn(["/usr/bin/xdg-settings", "set", "default-web-browser", "helium.desktop"], calls)
        for mime in da.MIME_TYPES["browser"]:
            self.assertIn(["/usr/bin/xdg-mime", "default", "helium.desktop", mime], calls)

    def test_unavailable_tools_reported_cleanly(self):
        with patch.object(da.binaries, "resolve", return_value=None):
            res = da.handle({"op": "read"})
            self.assertTrue(res["ok"])
            self.assertFalse(res["available"])
            self.assertEqual(res["xdg"], {})
            set_res = da.handle({"op": "set", "category": "files", "desktop": "org.kde.dolphin.desktop"})
            self.assertFalse(set_res["ok"])


if __name__ == "__main__":
    unittest.main()
