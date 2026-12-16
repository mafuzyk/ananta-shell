"""Unit tests for trusted distro-agnostic binary resolution."""
from __future__ import annotations

import os
from pathlib import Path
import stat
import sys
import tempfile
import unittest

LAB = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(LAB))
import binaries


class BinariesTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.uid = os.getuid()
        self.trusted = self.root / "usr_bin"
        self.trusted.mkdir(mode=0o755)
        self.nix_sw = self.root / "run" / "current-system" / "sw" / "bin"
        self.nix_sw.mkdir(parents=True, mode=0o755)
        self.nix_store = self.root / "nix" / "store" / "abc123-pkg" / "bin"
        self.nix_store.mkdir(parents=True, mode=0o755)

    def _make_exec(self, path: Path, mode: int = 0o755) -> Path:
        path.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        path.chmod(mode)
        return path

    def test_nixos_style_symlink_root_resolves_and_is_trusted(self):
        store_bin = self._make_exec(self.nix_store / "qs")
        link = self.nix_sw / "qs"
        link.symlink_to(store_bin)
        roots = (str(self.trusted), str(self.nix_sw))

        resolved = binaries.resolve("qs", roots=roots, trusted_uid=self.uid)
        self.assertEqual(resolved, str(store_bin.resolve()))
        self.assertTrue(binaries.is_trusted(link, expected_name="qs", roots=roots, trusted_uid=self.uid))
        self.assertTrue(binaries.is_trusted(store_bin, expected_name="qs", roots=roots, trusted_uid=self.uid))
        self.assertTrue(binaries.is_trusted(store_bin, roots=roots, trusted_uid=self.uid))
        self.assertFalse(binaries.is_trusted(store_bin, expected_name="other", roots=roots, trusted_uid=self.uid))

    def test_rejects_untrusted_uid_writable_non_exec_and_traversal(self):
        # Default trusted_uid=0 must reject non-root user files in temp dirs.
        if self.uid != 0:
            user_bin = self._make_exec(self.trusted / "tool")
            self.assertIsNone(binaries.resolve("tool", roots=(self.trusted,)))
            self.assertFalse(binaries.is_trusted(user_bin, roots=(self.trusted,)))

        # Group/world-writable target is rejected.
        writable_file = self._make_exec(self.trusted / "gw", mode=0o775)
        self.assertIsNone(binaries.resolve("gw", roots=(self.trusted,), trusted_uid=self.uid))
        self.assertFalse(binaries.is_trusted(writable_file, roots=(self.trusted,), trusted_uid=self.uid))

        world_file = self._make_exec(self.trusted / "ww", mode=0o757)
        self.assertIsNone(binaries.resolve("ww", roots=(self.trusted,), trusted_uid=self.uid))

        # Non-executable file is rejected.
        non_exec = self._make_exec(self.trusted / "noexec", mode=0o644)
        self.assertIsNone(binaries.resolve("noexec", roots=(self.trusted,), trusted_uid=self.uid))
        self.assertFalse(binaries.is_trusted(non_exec, roots=(self.trusted,), trusted_uid=self.uid))

        # Group/world-writable root directory is rejected.
        bad_dir = self.root / "bad_bin"
        bad_dir.mkdir(mode=0o775)
        bad_dir.chmod(0o775)
        self._make_exec(bad_dir / "ok")
        self.assertIsNone(binaries.resolve("ok", roots=(bad_dir,), trusted_uid=self.uid))
        self.assertEqual(binaries.trusted_path(roots=(bad_dir,), trusted_uid=self.uid), "")

        # Directory target or invalid executable names are rejected.
        (self.trusted / "subdir").mkdir(mode=0o755)
        self.assertIsNone(binaries.resolve("subdir", roots=(self.trusted,), trusted_uid=self.uid))
        for bad_name in ("", ".", "..", "a/b", "../tool", "tool\0"):
            self.assertIsNone(binaries.resolve(bad_name, roots=(self.trusted,), trusted_uid=self.uid))

    def test_rejects_arbitrary_caller_path_outside_roots(self):
        rogue_dir = self.root / "rogue"
        rogue_dir.mkdir(mode=0o755)
        rogue_bin = self._make_exec(rogue_dir / "qs")
        self.assertFalse(binaries.is_trusted(rogue_bin, roots=(self.trusted,), trusted_uid=self.uid))
        self.assertIsNone(binaries.resolve("qs", roots=(self.trusted,), trusted_uid=self.uid))

    def test_trusted_path_and_resolve_env_map(self):
        for name in ("python3", "qs", "grim", "wl-copy", "busctl", "systemctl", "qrencode", "curl"):
            self._make_exec(self.trusted / name)
        missing = self.root / "does_not_exist"
        roots = (self.trusted, self.nix_sw, missing)
        tpath = binaries.trusted_path(roots=roots, trusted_uid=self.uid)
        self.assertEqual(tpath.split(os.pathsep), [str(self.trusted), str(self.nix_sw)])

        env_map = binaries.resolve_env_map(roots=roots, trusted_uid=self.uid)
        self.assertEqual(env_map["ANANTA_PYTHON"], str((self.trusted / "python3").resolve()))
        self.assertEqual(env_map["ANANTA_QS"], str((self.trusted / "qs").resolve()))
        self.assertEqual(env_map["ANANTA_GRIM"], str((self.trusted / "grim").resolve()))
        self.assertEqual(env_map["ANANTA_WL_COPY"], str((self.trusted / "wl-copy").resolve()))
        self.assertEqual(env_map["ANANTA_BUSCTL"], str((self.trusted / "busctl").resolve()))
        self.assertEqual(env_map["ANANTA_SYSTEMCTL"], str((self.trusted / "systemctl").resolve()))
        self.assertEqual(env_map["ANANTA_QRENCODE"], str((self.trusted / "qrencode").resolve()))
        self.assertEqual(env_map["ANANTA_CURL"], str((self.trusted / "curl").resolve()))
        self.assertNotIn("ANANTA_DDCUTIL", env_map)

    def test_resolve_python_rejects_untrusted_sys_executable_and_falls_back(self):
        from unittest.mock import patch
        trusted_py = self._make_exec(self.trusted / "python3")
        rogue_dir = self.root / "venv" / "bin"
        rogue_dir.mkdir(parents=True, mode=0o755)
        rogue_py = self._make_exec(rogue_dir / "python3")
        writable_py = self._make_exec(self.trusted / "python3-writable", mode=0o775)
        roots = (self.trusted, self.nix_sw)

        # Untrusted sys.executable outside trusted roots falls back to trusted python3.
        with patch.object(binaries.sys, "executable", str(rogue_py)):
            self.assertEqual(binaries.resolve_python(roots=roots, trusted_uid=self.uid), str(trusted_py.resolve()))
            env_map = binaries.resolve_env_map(roots=roots, trusted_uid=self.uid)
            self.assertEqual(env_map["ANANTA_PYTHON"], str(trusted_py.resolve()))

        # Writable sys.executable inside trusted root is rejected and falls back.
        with patch.object(binaries.sys, "executable", str(writable_py)):
            self.assertEqual(binaries.resolve_python(roots=roots, trusted_uid=self.uid), str(trusted_py.resolve()))

        # Trusted sys.executable inside trusted roots is accepted directly.
        custom_trusted_py = self._make_exec(self.trusted / "python3.14")
        with patch.object(binaries.sys, "executable", str(custom_trusted_py)):
            self.assertEqual(binaries.resolve_python(roots=roots, trusted_uid=self.uid), str(custom_trusted_py.resolve()))

        # Untrusted sys.executable with no fallback python3 returns None and omits ANANTA_PYTHON.
        empty_root = self.root / "empty_bin"
        empty_root.mkdir(mode=0o755)
        with patch.object(binaries.sys, "executable", str(rogue_py)):
            self.assertIsNone(binaries.resolve_python(roots=(empty_root,), trusted_uid=self.uid))
            self.assertNotIn("ANANTA_PYTHON", binaries.resolve_env_map(roots=(empty_root,), trusted_uid=self.uid))

    def test_launcher_script_uses_env_bash_and_portable_python(self):
        launcher = LAB.parent / "ananta-hyprland"
        text = launcher.read_text(encoding="utf-8")
        self.assertTrue(text.startswith("#!/usr/bin/env bash\n"))
        self.assertIn("ANANTA_PYTHON", text)
        self.assertIn("command -v python3", text)
        self.assertTrue(os.access(launcher, os.X_OK))
        self.assertFalse(stat.S_IMODE(launcher.stat().st_mode) & 0o022)


if __name__ == "__main__":
    unittest.main()
