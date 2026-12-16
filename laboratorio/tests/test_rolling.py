"""Local rolling transitions. All roots are synthetic and all process launches mocked."""
from __future__ import annotations

import fcntl
import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "sessao"))
import instalar as release


class RollingTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        env = patch.dict(os.environ, {"HOME": str(self.root), "XDG_CONFIG_HOME": str(self.root)}, clear=True)
        env.start()
        self.addCleanup(env.stop)
        self.base = self.root / "lib/ananta-jay"
        self.store = self.root / "candidates"
        self.lab = self.root / "source/laboratorio"
        self.jay = self.root / "vendor/bin/jay"
        for path in (self.base / "releases", self.store, self.lab, self.jay.parent):
            path.mkdir(parents=True)
        self.jay.write_bytes(b"fake")
        self.jay.chmod(0o755)
        (self.lab / "session.py").write_text("# fake")
        (self.lab / "widgets").mkdir()
        (self.lab / "widgets/Clock.qml").write_text("Item {}")
        (self.lab / "helper.py").write_text("# helper")
        self.qml = self.lab / "shell.qml"
        self.qml.write_text("A")
        here = patch.object(release, "HERE", self.lab.parent / "sessao")
        here.start()
        self.addCleanup(here.stop)
        run = patch.object(release.subprocess, "run")
        self.run = run.start()
        self.addCleanup(run.stop)
        first = self.root / "old"
        self.a = release.stage(first, self.jay)
        self.active = self.base / "releases" / self.a[:16]
        first.rename(self.active)
        self.current = self.base / "current"
        self.current.symlink_to(self.active.relative_to(self.base))
        self.qml.write_text("B")

    def cli(self, *args):
        argv = ["instalar.py", "--prefixo", str(self.root), "--jay", str(self.jay),
                "--candidatas", str(self.store), *args]
        with (patch.object(sys, "argv", argv), patch.object(os, "geteuid", return_value=1000),
              patch("builtins.print")):
            release.main()

    def test_temporary_by_default_and_with_verificar(self):
        self.cli()
        self.cli("--verificar")
        self.assertEqual(self.run.call_count, 6)
        self.assertFalse(list(self.store.iterdir()))
        self.assertEqual(release.current(self.base), self.a)

    def test_cli_pins_verified_copy_and_only_switches_next_login(self):
        prefs = self.root / "config.toml"
        prefs.write_bytes(b"keep")
        with patch.dict(os.environ, {"WAYLAND_DISPLAY": "private",
                                     "DBUS_SESSION_BUS_ADDRESS": "private", "PYTHONPATH": "private"}):
            self.cli("--preparar")
        bundle, = self.store.iterdir()
        b = release.verify(bundle, bundle.name)
        self.assertEqual(self.run.call_count, 3)
        for call in self.run.call_args_list:
            env = call.kwargs["env"]
            self.assertFalse({"WAYLAND_DISPLAY", "DBUS_SESSION_BUS_ADDRESS", "PYTHONPATH", "XDG_CONFIG_HOME"} & env.keys())
            self.assertFalse(Path(env["HOME"]).exists())
        self.qml.write_text("new developer edit")
        self.cli("--verificar", b)
        self.assertEqual(release.current(self.base), self.a)
        self.cli("--promover", b, "--base", self.a)
        self.assertEqual(release.current(self.base), b)
        self.assertEqual(release.previous(self.base, b), self.a)
        self.assertEqual((self.current / "laboratorio/shell.qml").read_text(), "B")
        self.assertEqual((self.current / "laboratorio/widgets/Clock.qml").read_text(), "Item {}")
        self.assertEqual((self.current / "laboratorio/helper.py").read_text(), "# helper")
        self.assertEqual((self.active / "laboratorio/shell.qml").read_text(), "A")
        bundle.rename(self.root / "offline")
        self.cli("--reverter", self.a, "--base", b)
        self.assertEqual(self.current.resolve(), self.active)
        self.assertEqual(release.previous(self.base, self.a), b)
        self.assertEqual(prefs.read_bytes(), b"keep")
        self.assertEqual(self.run.call_count, 3)
        self.assertFalse((self.root / "bin").exists())
        self.assertFalse((self.root / "share").exists())

    def test_diagnostics_cannot_change_the_pin(self):
        def mutate(command, **kwargs):
            Path(kwargs["env"]["MAFU_JAY"]).write_bytes(b"changed")
        self.run.side_effect = mutate
        with self.assertRaises(ValueError):
            release.prepare(self.jay, self.store)
        self.assertFalse(list(self.store.iterdir()))

    def test_copy_is_rechecked_before_publication(self):
        b = release.prepare(self.jay, self.store)
        candidate = release.candidate

        def changed_after_check(store, digest):
            bundle = candidate(store, digest)
            (bundle / "laboratorio/helper.py").write_text("changed")
            return bundle

        with patch.object(release, "candidate", side_effect=changed_after_check), self.assertRaises(ValueError):
            release.select_release(self.base, b, self.a, candidates=self.store)
        self.assertFalse((self.base / "releases" / b[:16]).exists())
        self.assertEqual(release.current(self.base), self.a)

    def test_candidate_must_be_the_exact_tree(self):
        b = release.prepare(self.jay, self.store)
        for change in ("extra", "empty", "symlink", "hardlink", "fifo", "mode", "missing", "rehashed"):
            with self.subTest(change=change):
                folder = self.root / change
                clone = Path(shutil.copytree(self.store / b, folder / b))
                extra = clone / "extra"
                if change == "extra":
                    extra.touch()
                elif change == "empty":
                    extra.mkdir()
                elif change == "symlink":
                    extra.symlink_to(self.qml)
                elif change == "hardlink":
                    extra.hardlink_to(self.qml)
                elif change == "fifo":
                    os.mkfifo(extra)
                elif change == "mode":
                    (clone / "bin/jay").chmod(0o777)
                elif change == "missing":
                    (clone / "BUILD").unlink()
                else:
                    (clone / "laboratorio/shell.qml").write_text("C")
                    (clone / "SHA256SUMS").write_bytes(release._manifest(clone))
                with self.assertRaises(ValueError):
                    release.select_release(self.base, b, self.a, candidates=folder)
                self.assertEqual(self.current.resolve(), self.active)
                self.assertFalse((self.base / "releases" / b[:16]).exists())

    def test_lock_full_ids_and_base_guard(self):
        b = release.prepare(self.jay, self.store)
        for value, base in ((b[:16], self.a), ("../bad", self.a), (b, self.a[:16]), (b, "0" * 64)):
            with self.assertRaises(ValueError):
                release.select_release(self.base, value, base, candidates=self.store)
        fd = os.open(self.base, os.O_DIRECTORY)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            with self.assertRaises(BlockingIOError):
                release.select_release(self.base, b, self.a, candidates=self.store)
        finally:
            os.close(fd)
        self.assertEqual(self.current.resolve(), self.active)

    def test_interrupted_commit_keeps_rollback_and_never_overwrites_existing_release(self):
        b = release.prepare(self.jay, self.store)
        release.select_release(self.base, b, self.a, candidates=self.store)
        self.qml.write_text("C")
        c = release.prepare(self.jay, self.store)
        replace = os.replace

        def interrupt(src, dst):
            if dst == self.current:
                raise OSError("interrupted")
            replace(src, dst)

        with patch.object(os, "replace", side_effect=interrupt), self.assertRaises(OSError):
            release.select_release(self.base, c, b, candidates=self.store)
        self.assertEqual(release.current(self.base), b)
        self.assertEqual(release.previous(self.base, b), self.a)
        with self.assertRaises(ValueError):
            release.select_release(self.base, c, b)
        damaged = self.base / "releases" / c[:16] / "BUILD"
        damaged.write_bytes(b"damaged")
        with self.assertRaises(ValueError):
            release.select_release(self.base, c, b, candidates=self.store)
        self.assertEqual(damaged.read_bytes(), b"damaged")
        release.select_release(self.base, self.a, b)
        self.assertEqual(release.current(self.base), self.a)


if __name__ == "__main__":
    unittest.main()
