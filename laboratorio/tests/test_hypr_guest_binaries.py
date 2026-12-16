"""Isolated checks for the test-only guest binary owner fixture."""
from __future__ import annotations

import importlib.util
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

TESTS = Path(__file__).resolve().parent
LAB = TESTS.parent
sys.path.insert(0, str(TESTS))
import validar_hyprland as lab


class HyprGuestBinariesTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.uid = os.getuid()

    @staticmethod
    def _make_exec(path: Path, mode: int = 0o755) -> Path:
        path.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        path.chmod(mode)
        return path

    @staticmethod
    def _load(path: Path, name: str):
        spec = importlib.util.spec_from_file_location(name, path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def _patched_module(self, name: str = "guest_binaries"):
        app = self.root / (name + "_app")
        lab.inject(app, daily=True)
        return self._load(app / "laboratorio" / "binaries.py", name)

    def _owner(self, module, *, module_file="/opt/ananta/laboratorio/binaries.py",
               mapping=None, overflow=None, usr_uid=None, guest_file=True,
               home=False, error=False):
        uid = os.getuid()
        if overflow is None:
            overflow = 65534 if uid != 65534 else 60000
        if mapping is None:
            mapping = f"{uid} {uid} 1\n"
        if usr_uid is None:
            usr_uid = overflow
        markers = {"/home": home, "/run/user": False, "/dev/input": False, "/dev/tty": False}
        original_exists = Path.exists
        original_is_file = Path.is_file
        original_read_text = Path.read_text
        original_stat = Path.stat

        def fake_exists(self_path):
            if str(self_path) in markers:
                return markers[str(self_path)]
            return original_exists(self_path)

        def fake_is_file(self_path):
            if str(self_path) == "/opt/ananta/guest.py":
                return guest_file
            return original_is_file(self_path)

        def fake_read_text(self_path, *args, **kwargs):
            if error:
                raise OSError("fixture read failure")
            if str(self_path) == "/proc/self/uid_map":
                return mapping
            if str(self_path) == "/proc/sys/kernel/overflowuid":
                return f"{overflow}\n"
            return original_read_text(self_path, *args, **kwargs)

        def fake_stat(self_path, *args, **kwargs):
            if str(self_path) == "/usr/bin":
                return SimpleNamespace(st_uid=usr_uid)
            return original_stat(self_path, *args, **kwargs)

        with patch.object(module, "__file__", module_file), \
                patch.object(module.os, "getuid", return_value=uid), \
                patch.object(module.Path, "exists", fake_exists), \
                patch.object(module.Path, "is_file", fake_is_file), \
                patch.object(module.Path, "read_text", fake_read_text), \
                patch.object(module.Path, "stat", fake_stat):
            return module._guest_overflow_owner()

    def test_production_owner_checks_and_launcher_stay_untouched(self):
        binaries_source = (LAB / "binaries.py").read_text(encoding="utf-8")
        launcher_source = (LAB.parent / "ananta-hyprland").read_text(encoding="utf-8")
        self.assertNotIn("BEGIN test-only guest binaries fixture", binaries_source)
        self.assertEqual(binaries_source.count("trusted_uid: int = 0,"), 5)
        self.assertNotIn("_guest_overflow_owner", binaries_source)
        self.assertNotIn("_guest_readonly_python", launcher_source)
        self.assertIn('[[ "$uid" == "0" && $(( 8#$mode & 0022 )) -eq 0 ]]', launcher_source)

        # A copy of production left outside the guest still requires host uid 0 by default.
        module = self._load(LAB / "binaries.py", "production_binaries")
        root = self.root / "root_owned_by_user"
        root.mkdir(mode=0o755)
        tool = self._make_exec(root / "busctl")
        self.assertIsNone(module.resolve("busctl", roots=(root,)))
        self.assertFalse(module.is_trusted(tool, expected_name="busctl", roots=(root,)))
        self.assertEqual(module.resolve("busctl", roots=(root,), trusted_uid=self.uid), str(tool.resolve()))

    def test_fixture_injection_covers_all_guest_modes_and_login_release(self):
        production_binaries = (LAB / "binaries.py").read_bytes()
        production_launcher = (LAB.parent / "ananta-hyprland").read_bytes()

        daily = self.root / "daily"
        lab.inject(daily, daily=True)
        patched = daily / "laboratorio" / "binaries.py"
        patched_text = patched.read_text(encoding="utf-8")
        self.assertIn("BEGIN test-only guest binaries fixture", patched_text)
        self.assertEqual(patched_text.count("trusted_uid: int | None = None,"), 5)
        self.assertNotIn("trusted_uid: int = 0,", patched_text)
        self.assertIn("_guest_owner_ok(root, info.st_uid, trusted_uid, directory=True)", patched_text)
        self.assertIn("_guest_owner_ok(target, info.st_uid, trusted_uid, directory=False)", patched_text)
        self.assertEqual(list(daily.rglob("binaries.py")), [patched])

        launcher = daily / "ananta-hyprland"
        launcher_text = launcher.read_text(encoding="utf-8")
        self.assertIn("_guest_readonly_python()", launcher_text)
        self.assertIn("/tmp/mafu-g/home/.local/share/ananta/hyprland/releases/*", launcher_text)
        self.assertIn('[[ "$uid" == "0" ]] || _guest_readonly_python "$real" "$uid"', launcher_text)
        self.assertTrue(os.access(launcher, os.X_OK))
        self.assertEqual(stat.S_IMODE(launcher.stat().st_mode),
                         stat.S_IMODE((LAB.parent / "ananta-hyprland").stat().st_mode))

        other = self.root / "other"
        lab.inject(other, daily=False)
        patched_other = other / "laboratorio" / "binaries.py"
        self.assertIn("BEGIN test-only guest binaries fixture", patched_other.read_text(encoding="utf-8"))
        self.assertEqual(list(other.rglob("binaries.py")), [patched_other])
        self.assertFalse((other / "ananta-hyprland").exists())

        # The installed login copy is staged from this same ephemeral fixture.
        install = self._load(LAB / "daily_install.py", "fixture_daily_install")
        base = self.root / "hyprland"
        base.mkdir(mode=0o700)
        version = install.version(daily)
        release = install.stage(daily, base, version)
        self.assertIn("BEGIN test-only guest binaries fixture",
                      (release / "laboratorio" / "binaries.py").read_text(encoding="utf-8"))
        self.assertIn("_guest_readonly_python()",
                      (release / "ananta-hyprland").read_text(encoding="utf-8"))
        self.assertTrue(os.access(release / "ananta-hyprland", os.X_OK))

        self.assertEqual((LAB / "binaries.py").read_bytes(), production_binaries)
        self.assertEqual((LAB.parent / "ananta-hyprland").read_bytes(), production_launcher)

    def test_guest_guard_requires_disposable_single_user_namespace(self):
        module = self._patched_module("guard")
        uid = self.uid
        overflow = 65534 if uid != 65534 else 60000
        release = f"/tmp/mafu-g/home/.local/share/ananta/hyprland/releases/{'a' * 64}"
        self.assertEqual(self._owner(module), overflow)
        self.assertEqual(self._owner(module, module_file=release + "/laboratorio/binaries.py"), overflow)
        self.assertIsNone(self._owner(module, module_file=str(self.root / "binaries.py")))
        self.assertIsNone(self._owner(module, module_file=release.replace("a" * 64, "A" * 64) + "/laboratorio/binaries.py"))
        self.assertIsNone(self._owner(module, module_file=release + "/outro/binaries.py"))
        self.assertIsNone(self._owner(module, module_file="/tmp/outro/laboratorio/binaries.py"))
        self.assertIsNone(self._owner(module, home=True))
        self.assertIsNone(self._owner(module, guest_file=False))
        self.assertIsNone(self._owner(module, mapping=f"{uid} {uid} 1\n0 0 1\n"))
        self.assertIsNone(self._owner(module, mapping=f"{uid} {uid} 2\n"))
        self.assertIsNone(self._owner(module, mapping=f"0 {uid} 1\n"))
        self.assertIsNone(self._owner(module, overflow=0))
        self.assertIsNone(self._owner(module, overflow=uid))
        self.assertIsNone(self._owner(module, usr_uid=overflow + 1))
        self.assertIsNone(self._owner(module, error=True))

    def test_guest_resolution_requires_overflow_uid_in_exact_readonly_roots(self):
        module = self._patched_module("resolution")
        usr_bin = self.root / "usr_bin"
        alias = self.root / "bin"
        other = self.root / "other_bin"
        outside = self.root / "outside"
        for folder in (usr_bin, other, outside):
            folder.mkdir(mode=0o755)
        alias.symlink_to(usr_bin, target_is_directory=True)
        tool_other = self._make_exec(other / "busctl")
        outside_tool = self._make_exec(outside / "tool")
        real_qs = self._make_exec(usr_bin / "quickshell")
        real_python = self._make_exec(usr_bin / "python3.14")
        (usr_bin / "qs").symlink_to(real_qs)
        (usr_bin / "python3").symlink_to(real_python)
        busctl = self._make_exec(usr_bin / "busctl")
        systemctl = self._make_exec(usr_bin / "systemctl")
        writable = self._make_exec(usr_bin / "writable", mode=0o775)
        (usr_bin / "escape").symlink_to(outside_tool)

        with patch.object(module, "_GUEST_USR_ROOTS", (str(usr_bin),)), \
                patch.object(module, "_GUEST_USR_ROOT_ALIASES",
                             {str(usr_bin): str(usr_bin), str(alias): str(usr_bin)}), \
                patch.object(module, "_guest_overflow_owner", lambda: self.uid):
            self.assertTrue(module._guest_readonly_usr_path(usr_bin, directory=True))
            self.assertTrue(module._guest_readonly_usr_path(alias, directory=True))
            self.assertTrue(module._guest_readonly_usr_path(busctl, directory=False))
            self.assertFalse(module._guest_readonly_usr_path(other, directory=True))
            self.assertFalse(module._guest_readonly_usr_path(tool_other, directory=False))
            self.assertFalse(module._guest_readonly_usr_path(outside_tool, directory=False))
            self.assertFalse(module._guest_readonly_usr_path(usr_bin / "escape", directory=False))

            self.assertEqual(module.resolve("busctl", roots=(usr_bin,)), str(busctl.resolve()))
            self.assertEqual(module.resolve("qs", roots=(alias,)), str(real_qs.resolve()))
            self.assertTrue(module.is_trusted(alias / "qs", expected_name="qs", roots=(alias,)))
            self.assertTrue(module.is_trusted(real_qs, expected_name="qs", roots=(usr_bin,)))
            self.assertEqual(module.trusted_path(roots=(usr_bin, alias, other, outside)),
                             f"{usr_bin}{os.pathsep}{alias}")
            env_map = module.resolve_env_map(roots=(usr_bin,))
            self.assertEqual(env_map["ANANTA_PYTHON"], str(real_python.resolve()))
            self.assertEqual(env_map["ANANTA_QS"], str(real_qs.resolve()))
            self.assertEqual(env_map["ANANTA_BUSCTL"], str(busctl.resolve()))
            self.assertEqual(env_map["ANANTA_SYSTEMCTL"], str(systemctl.resolve()))

            self.assertIsNone(module.resolve("busctl", roots=(other,)))
            self.assertIsNone(module.resolve("escape", roots=(usr_bin,)))
            self.assertIsNone(module.resolve("writable", roots=(usr_bin,)))
            self.assertIsNone(module.resolve("busctl", roots=(usr_bin,), trusted_uid=0))
            self.assertIsNone(module.resolve("busctl", roots=(usr_bin,), trusted_uid=self.uid + 1))
            self.assertFalse(module.is_trusted(tool_other, roots=(usr_bin,)))
            self.assertFalse(module.is_trusted(busctl, expected_name="busctl", roots=(other,)))
            self.assertEqual(module.trusted_path(roots=(other, outside)), "")
            self.assertNotEqual(module.resolve("writable", roots=(usr_bin,)), str(writable.resolve()))

    def test_injected_path_helper_accepts_only_known_usr_paths(self):
        module = self._patched_module("paths")
        self.assertTrue(module._guest_readonly_usr_path(Path("/usr/bin"), directory=True))
        self.assertTrue(module._guest_readonly_usr_path(Path("/usr/bin/busctl"), directory=False))
        self.assertTrue(module._guest_readonly_usr_path(Path("/bin"), directory=True))
        for path, directory in (
            (Path("/usr"), True), (Path("/usr/lib"), True), (Path("/usr/lib"), False),
            (Path("/etc"), True), (Path("/tmp"), True),
            (Path("/usr/bin/../bin"), True), (Path("usr/bin"), True),
            (self._make_exec(self.root / "tool"), False),
            (self.root, True),
        ):
            with self.subTest(path=path, directory=directory):
                self.assertFalse(module._guest_readonly_usr_path(path, directory=directory))

    def test_patched_copy_keeps_owner_checks_outside_guest(self):
        module = self._patched_module("host")
        self.assertIsNone(module._guest_overflow_owner())
        root = self.root / "host_root"
        root.mkdir(mode=0o755)
        tool = self._make_exec(root / "busctl")
        self.assertIsNone(module.resolve("busctl", roots=(root,)))
        self.assertFalse(module.is_trusted(tool, expected_name="busctl", roots=(root,)))
        self.assertEqual(module.resolve("busctl", roots=(root,), trusted_uid=self.uid), str(tool.resolve()))
        self.assertTrue(module.is_trusted(tool, expected_name="busctl", roots=(root,), trusted_uid=self.uid))

    def _fake_usr(self, name: str) -> Path:
        usr = self.root / name
        usr.mkdir(mode=0o755)
        usr.chmod(0o755)
        return usr

    def test_host_usr_guard_checks_immutable_roots_and_entries_before_bind(self):
        usr = self._fake_usr("host_usr")
        (usr / "bin").mkdir(mode=0o755)
        (usr / "local" / "bin").mkdir(parents=True, mode=0o755)
        (usr / "local").chmod(0o755)
        (usr / "local" / "bin").chmod(0o755)
        self._make_exec(usr / "bin" / "busctl")
        self._make_exec(usr / "local" / "bin" / "tool")
        self.assertEqual(lab.host_usr_guard(usr, trusted_uid=self.uid), ("/usr/bin", "/usr/local/bin"))
        with self.assertRaisesRegex(RuntimeError, "imutável"):
            lab.host_usr_guard(usr)

        usr_bad_mode = self._fake_usr("bad_mode")
        (usr_bad_mode / "bin").mkdir(mode=0o755)
        self._make_exec(usr_bad_mode / "bin" / "tool")
        (usr_bad_mode / "bin").chmod(0o775)
        with self.assertRaisesRegex(RuntimeError, "imutável"):
            lab.host_usr_guard(usr_bad_mode, trusted_uid=self.uid)

        usr_missing = self._fake_usr("missing_bin")
        with self.assertRaisesRegex(RuntimeError, "ausente"):
            lab.host_usr_guard(usr_missing, trusted_uid=self.uid)

        usr_symlink = self._fake_usr("symlink_local")
        (usr_symlink / "bin").mkdir(mode=0o755)
        self._make_exec(usr_symlink / "bin" / "tool")
        outside_local = self.root / "var_local"
        (outside_local / "bin").mkdir(parents=True, mode=0o755)
        self._make_exec(outside_local / "bin" / "tool")
        (usr_symlink / "local").symlink_to(outside_local, target_is_directory=True)
        self.assertEqual(lab.host_usr_guard(usr_symlink, trusted_uid=self.uid), ("/usr/bin",))

        bad_target = usr / "bin" / "busctl"
        original_lstat = Path.lstat

        def fake_lstat(self_path, *args, **kwargs):
            info = original_lstat(self_path, *args, **kwargs)
            if self_path == bad_target:
                return SimpleNamespace(st_mode=info.st_mode, st_uid=self.uid + 1)
            return info

        with patch.object(Path, "lstat", fake_lstat):
            with self.assertRaisesRegex(RuntimeError, "dono confiável"):
                lab.host_usr_guard(usr, trusted_uid=self.uid)

    def test_fixture_launcher_rejects_overflow_uid_outside_guest(self):
        app = self.root / "launcher_app"
        lab.inject(app, daily=True)
        launcher = app / "ananta-hyprland"
        syntax = subprocess.run(["/bin/bash", "-n", str(launcher)], capture_output=True, text=True,
                                env={"PATH": "/usr/bin:/bin", "LC_ALL": "C.UTF-8"}, timeout=5)
        self.assertEqual(syntax.returncode, 0, syntax.stderr)
        fake = self.root / "fakebin"
        fake.mkdir(mode=0o755)
        stat_cmd = fake / "stat"
        stat_cmd.write_text('#!/bin/sh\n'
                            'case "${2:-}" in\n'
                            '  %u) echo 65534 ;;\n'
                            '  %a) echo 755 ;;\n'
                            '  *) exec /usr/bin/stat "$@" ;;\n'
                            'esac\n', encoding="utf-8")
        stat_cmd.chmod(0o755)
        for locale, message in (
            ("C.UTF-8", "Install Python 3.11 or newer in a system directory."),
            ("pt_BR.UTF-8", "Instale o Python 3.11 ou mais recente em um diretório do sistema."),
        ):
            with self.subTest(locale=locale):
                result = subprocess.run([str(launcher), "fixar"], stdin=subprocess.DEVNULL,
                                        capture_output=True, text=True, timeout=5,
                                        env={"PATH": f"{fake}:/usr/bin:/bin", "HOME": "/nonexistent",
                                             "LANG": locale})
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(message, result.stderr)


if __name__ == "__main__":
    unittest.main()
