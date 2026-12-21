"""Unit tests for laboratorio/ananta_state.py."""
from __future__ import annotations

import fcntl
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest

LAB = Path(__file__).resolve().parents[1]
if str(LAB) not in sys.path:
    sys.path.insert(0, str(LAB))

import ananta_state  # noqa: E402


class AnantaStateTests(unittest.TestCase):
    def make_env(self):
        tmp = tempfile.TemporaryDirectory(prefix="ananta-state-")
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        state_home = root / "state"
        cache_home = root / "cache"
        home = root / "home"
        state_home.mkdir()
        cache_home.mkdir()
        home.mkdir()
        env = {
            "HOME": str(home),
            "XDG_STATE_HOME": str(state_home),
            "XDG_CACHE_HOME": str(cache_home),
        }
        return root, state_home, cache_home, home, env

    def test_state_dir_daily_vs_editor_vs_nested(self):
        _, state_home, _, home, env = self.make_env()
        self.assertEqual(ananta_state.state_home({"HOME": str(home)}), home / ".local" / "state")
        self.assertEqual(ananta_state.state_dir(env), state_home / "ananta/editor")

        daily_env = {
            **env,
            "ANANTA_DAILY": "1",
            "ANANTA_SESSION_BACKEND": "hyprland",
            "ANANTA_SESSION_ROLE": "attached",
        }
        self.assertTrue(ananta_state.is_daily_hyprland(daily_env))
        self.assertEqual(ananta_state.state_dir(daily_env), state_home / "ananta/daily")

        nested_env = {**daily_env, "MAFU_NESTED": "1"}
        self.assertFalse(ananta_state.is_daily_hyprland(nested_env))
        self.assertEqual(ananta_state.state_dir(nested_env), state_home / "ananta/editor")

    def test_preview_cache_dir_precedence_and_fallback(self):
        _, _, cache_home, home, env = self.make_env()
        self.assertEqual(ananta_state.preview_cache_dir(env), cache_home / "ananta/preview")

        rel_env = {**env, "XDG_CACHE_HOME": "relative/cache"}
        self.assertEqual(ananta_state.preview_cache_dir(rel_env), home / ".cache" / "ananta/preview")

        no_xdg = {"HOME": str(home)}
        self.assertEqual(ananta_state.preview_cache_dir(no_xdg), home / ".cache" / "ananta/preview")

    def test_migrate_legacy_state_copies_entries_and_preserves_legacy(self):
        _, state_home, _, _, env = self.make_env()
        legacy = state_home / "jay-preview"
        (legacy / "perfis").mkdir(parents=True)
        (legacy / "profile-assets").mkdir()
        (legacy / "shell.json").write_text('{"version": 1}\n', encoding="utf-8")
        (legacy / "config.toml").write_text('key = "val"\n', encoding="utf-8")
        (legacy / "profile-undo.json").write_text('{"undo": true}\n', encoding="utf-8")
        (legacy / "perfis" / "base.toml").write_text('name = "base"\n', encoding="utf-8")
        (legacy / "profile-assets" / "bg.png").write_bytes(b"PNG")

        migrated = ananta_state.migrate_legacy_state(env)
        self.assertTrue(migrated)

        target = state_home / "ananta/editor"
        self.assertEqual((target / "shell.json").read_text(encoding="utf-8"), '{"version": 1}\n')
        self.assertEqual((target / "profile-undo.json").read_text(encoding="utf-8"), '{"undo": true}\n')
        self.assertEqual((target / "perfis" / "base.toml").read_text(encoding="utf-8"), 'name = "base"\n')
        self.assertEqual((target / "profile-assets" / "bg.png").read_bytes(), b"PNG")
        self.assertFalse((target / "config.toml").exists())

        # Legacy files remain untouched.
        self.assertTrue((legacy / "config.toml").is_file())
        self.assertTrue((legacy / "shell.json").is_file())

        # Second run returns False when target shell.json already exists.
        self.assertFalse(ananta_state.migrate_legacy_state(env))

    def test_migrate_legacy_state_skips_daily_hyprland(self):
        _, state_home, _, _, env = self.make_env()
        legacy = state_home / "jay-preview"
        legacy.mkdir()
        (legacy / "shell.json").write_text('{"version": 1}\n', encoding="utf-8")
        daily_env = {
            **env,
            "ANANTA_DAILY": "1",
            "ANANTA_SESSION_BACKEND": "hyprland",
            "ANANTA_SESSION_ROLE": "attached",
        }
        self.assertFalse(ananta_state.migrate_legacy_state(daily_env))
        self.assertFalse((state_home / "ananta/daily" / "shell.json").exists())

    def test_migrate_legacy_state_rejects_symlinks(self):
        root, state_home, _, _, env = self.make_env()
        outside = root / "outside.json"
        outside.write_text('{"version": 1}\n', encoding="utf-8")

        # Symlinked legacy dir.
        legacy = state_home / "jay-preview"
        legacy.symlink_to(root)
        self.assertFalse(ananta_state.migrate_legacy_state(env))
        legacy.unlink()

        # Symlinked legacy/shell.json.
        legacy.mkdir()
        (legacy / "shell.json").symlink_to(outside)
        self.assertFalse(ananta_state.migrate_legacy_state(env))
        (legacy / "shell.json").unlink()

        # Regular shell.json, but symlinked parent dir state_home/ananta.
        (legacy / "shell.json").write_text('{"version": 1}\n', encoding="utf-8")
        parent_link = state_home / "ananta"
        outside_dir = root / "outside-dir"
        outside_dir.mkdir()
        parent_link.symlink_to(outside_dir)
        self.assertFalse(ananta_state.migrate_legacy_state(env))
        self.assertFalse((outside_dir / "editor" / "shell.json").exists())
        parent_link.unlink()

        # Regular shell.json, but symlinked descendant inside perfis.
        perfis = legacy / "perfis"
        perfis.mkdir()
        (perfis / "leak.toml").symlink_to(outside)
        self.assertTrue(ananta_state.migrate_legacy_state(env))
        target = state_home / "ananta/editor"
        self.assertTrue((target / "shell.json").is_file())
        self.assertFalse((target / "perfis").exists())

    def test_profile_lock_reentrant_and_contention(self):
        _, state_home, _, _, env = self.make_env()
        lock_dir = state_home / "ananta/editor"
        lock_dir.mkdir(parents=True)
        lock_file = lock_dir / "profile.lock"

        entered = []
        with ananta_state.profile_lock(lock_dir, env):
            entered.append(1)
            with ananta_state.profile_lock(lock_dir, env):
                entered.append(2)
        self.assertEqual(entered, [1, 2])

        # Contention from another process holding flock.
        holder = subprocess.Popen(
            [
                sys.executable,
                "-c",
                "import fcntl, os, sys, time\n"
                "fd = os.open(sys.argv[1], os.O_CREAT | os.O_RDWR, 0o600)\n"
                "fcntl.flock(fd, fcntl.LOCK_EX)\n"
                "sys.stdout.write('LOCKED\\n'); sys.stdout.flush()\n"
                "time.sleep(5)\n",
                str(lock_file),
            ],
            stdout=subprocess.PIPE,
            text=True,
        )
        try:
            line = holder.stdout.readline().strip()
            self.assertEqual(line, "LOCKED")
            with self.assertRaises(ananta_state.StateLockBusy):
                with ananta_state.profile_lock(lock_dir, env):
                    pass
        finally:
            holder.terminate()
            holder.wait(timeout=5)


if __name__ == "__main__":
    unittest.main()
