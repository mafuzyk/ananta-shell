"""Focused checks for the private-namespace binary fixture."""
from contextlib import contextmanager
import importlib.util
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

TESTS = Path(__file__).resolve().parent
LAB = TESTS.parent
sys.path.insert(0, str(TESTS))
import portable_fixture as fixture


def load_binaries():
    spec = importlib.util.spec_from_file_location("fixture_binaries", LAB / "binaries.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@contextmanager
def fake_namespace(*, uid, overflow, mapping, error=False):
    original_read_text = Path.read_text

    def read_text(self, *args, **kwargs):
        if error and str(self) in ("/proc/self/uid_map", "/proc/sys/kernel/overflowuid"):
            raise OSError("fixture read failure")
        if str(self) == "/proc/self/uid_map":
            return mapping
        if str(self) == "/proc/sys/kernel/overflowuid":
            return f"{overflow}\n"
        return original_read_text(self, *args, **kwargs)

    with patch.object(fixture.os, "getuid", return_value=uid), \
            patch.object(Path, "read_text", read_text):
        yield


class PortableFixtureTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.uid = os.getuid()
        if self.uid == 0:
            self.skipTest("fixture ownership checks require a non-root user")
        self.usr = self.root / "usr"
        self.bin = self.usr / "bin"
        self.bin.mkdir(parents=True, mode=0o755)
        self.bin.chmod(0o755)
        self.tool = self._exec(self.bin / "fixturetool")
        self.other = self._exec(self.bin / "othertool")

    @staticmethod
    def _exec(path, mode=0o555):
        path.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        path.chmod(mode)
        return path

    def test_private_overflow_uid_accepts_only_single_user_namespace(self):
        fake = self.uid + 1
        mapping = f"{fake} {fake} 1\n"
        with fake_namespace(uid=fake, overflow=self.uid, mapping=mapping):
            self.assertEqual(fixture.private_overflow_uid(usr=self.usr, roots=(self.bin,)), self.uid)
        for params in (
            dict(uid=fake, overflow=self.uid, mapping="0 0 4294967295\n"),
            dict(uid=fake, overflow=self.uid, mapping=f"{fake} {fake} 2\n"),
            dict(uid=fake, overflow=self.uid, mapping=f"{fake} {fake + 1} 1\n"),
            dict(uid=fake, overflow=self.uid, mapping=mapping + "0 0 1\n"),
            dict(uid=fake, overflow=0, mapping=mapping),
            dict(uid=fake, overflow=fake, mapping=mapping),
            dict(uid=0, overflow=self.uid, mapping="0 0 1\n"),
            dict(uid=fake, overflow=self.uid, mapping=mapping, error=True),
        ):
            with self.subTest(params=params), fake_namespace(**params):
                self.assertIsNone(fixture.private_overflow_uid(usr=self.usr, roots=(self.bin,)))
        self.bin.chmod(0o775)
        try:
            with fake_namespace(uid=fake, overflow=self.uid, mapping=mapping):
                self.assertIsNone(fixture.private_overflow_uid(usr=self.usr, roots=(self.bin,)))
        finally:
            self.bin.chmod(0o755)
        alias = self.usr / "binlink"
        alias.symlink_to(self.bin, target_is_directory=True)
        with fake_namespace(uid=fake, overflow=self.uid, mapping=mapping):
            self.assertIsNone(fixture.private_overflow_uid(usr=self.usr, roots=(alias,)))

    def test_private_binaries_resolves_only_explicit_name_in_restricted_root(self):
        module = load_binaries()
        original_resolve = module.resolve
        original_path = module.trusted_path
        with patch.object(fixture, "private_overflow_uid", return_value=self.uid):
            with fixture.private_binaries(module, ("fixturetool",), roots=(self.bin,)):
                self.assertEqual(module.resolve("fixturetool"), str(self.tool.resolve()))
                self.assertIsNone(module.resolve("othertool"))
                self.assertIsNone(module.resolve("fixturetool", roots=(self.bin,), trusted_uid=0))
                self.assertEqual(module.trusted_path(), str(self.bin))
                self.assertEqual(module.trusted_path(roots=(self.bin,), trusted_uid=0), "")
        self.assertIs(module.resolve, original_resolve)
        self.assertIs(module.trusted_path, original_path)

    def test_private_binaries_rejects_invalid_namespace_and_missing_binary(self):
        module = load_binaries()
        original_resolve = module.resolve
        with patch.object(fixture, "private_overflow_uid", return_value=None):
            with self.assertRaisesRegex(RuntimeError, "private user namespace"):
                fixture.install_private_binaries(module, ("fixturetool",), roots=(self.bin,))
        self.assertIs(module.resolve, original_resolve)
        with patch.object(fixture, "private_overflow_uid", return_value=self.uid):
            with self.assertRaisesRegex(RuntimeError, "Explicit binary missing"):
                fixture.install_private_binaries(module, ("missingtool",), roots=(self.bin,))
            self.assertIs(module.resolve, original_resolve)
            restore = fixture.install_private_binaries(
                module, ("missingtool",), roots=(self.bin,), verify=False)
            try:
                self.assertIsNone(module.resolve("missingtool"))
            finally:
                restore()
        self.assertIs(module.resolve, original_resolve)

    def test_stage_only_updates_private_copies_in_an_overflow_namespace(self):
        with tempfile.TemporaryDirectory(dir="/tmp", prefix="validar-jay-") as name:
            root = Path(name)
            for app in (root / "controls", root / "copia/laboratorio"):
                app.mkdir(parents=True)
                script = app / "binaries.py"
                script.write_text("# staged\n")
                helper = app / "portable_fixture.py"
                with patch.object(fixture, "private_overflow_uid", return_value=None):
                    fixture.stage_private_binaries(app, ("qs",))
                self.assertEqual(script.read_text(), "# staged\n")
                self.assertFalse(helper.exists())
                with patch.object(fixture, "private_overflow_uid", return_value=self.uid):
                    fixture.stage_private_binaries(app, ("qs",))
                self.assertEqual(helper.read_bytes(), Path(fixture.__file__).read_bytes())
                self.assertIn("('qs',)", script.read_text())
                compile(script.read_text(), str(script), "exec")

    def test_stage_refuses_external_targets_and_existing_links(self):
        with tempfile.TemporaryDirectory(dir="/tmp", prefix="validar-jay-") as name, \
                patch.object(fixture, "private_overflow_uid", return_value=self.uid):
            app = Path(name) / "controls"
            app.mkdir()
            script = app / "binaries.py"
            external = self.root / "binaries.py"
            external.write_text("# original\n")
            with self.assertRaises(ValueError):
                fixture.stage_private_binaries(self.root, ("qs",))
            script.symlink_to(external)
            with self.assertRaises(ValueError):
                fixture.stage_private_binaries(app, ("qs",))
            script.unlink()
            script.write_text("# staged\n")
            (app / "portable_fixture.py").symlink_to(external)
            with self.assertRaises(FileExistsError):
                fixture.stage_private_binaries(app, ("qs",))
            self.assertEqual(script.read_text(), "# staged\n")
            self.assertEqual(external.read_text(), "# original\n")

    def test_host_binaries_guard_requires_immutable_trusted_files(self):
        module = load_binaries()
        self.assertEqual(
            fixture.host_binaries_guard(
                ("fixturetool",), roots=(self.bin,), trusted_uid=self.uid, module=module),
            {"fixturetool": str(self.tool.resolve())})
        with self.assertRaisesRegex(RuntimeError, "missing or untrusted"):
            fixture.host_binaries_guard(
                ("fixturetool",), roots=(self.bin,), trusted_uid=0, module=module)
        with self.assertRaisesRegex(RuntimeError, "missing or untrusted"):
            fixture.host_binaries_guard(
                ("missingtool",), roots=(self.bin,), trusted_uid=self.uid, module=module)
        self.other.chmod(0o775)
        with self.assertRaisesRegex(RuntimeError, "missing or untrusted"):
            fixture.host_binaries_guard(
                ("othertool",), roots=(self.bin,), trusted_uid=self.uid, module=module)


if __name__ == "__main__":
    unittest.main()
