"""User installs must leave personal files, running sessions and old versions alone."""
import json
import fcntl
import os
from pathlib import Path
import shutil
import socket
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import user_install as ui
from daily_install import Conflict, SYSTEMD_HEADER, SYSTEMD_UNIT_NAME


class UserInstallTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name) / "conta de teste"
        self.home.mkdir(mode=0o700)
        self.apps = self.home / "dados/applications"
        self.env = {"HOME": str(self.home), "XDG_DATA_HOME": str(self.apps.parent),
                    "XDG_RUNTIME_DIR": str(self.home / "runtime")}
        self.bin = self.home / ".local/bin/ananta-hyprland"
        self.base = self.home / ".local/share/ananta/hyprland"
        self.tracked = self.base / "instalacao.json"
        self.src = self.home / "fonte"
        lab = self.src / "laboratorio"
        (lab / "icons").mkdir(parents=True)
        for name in ("icons/ananta.png", "shell.qml", "daily_session.py", "daily_logind.py",
                     "daily_install.py", "daily_lock.py"):
            (lab / name).write_text("fixture")
        for name in ("LICENSE", "TERCEIROS.md", "VERSION", "ananta-hyprland"):
            (self.src / name).write_text(name)
        (self.src / "ananta-hyprland").chmod(0o700)

    def run_cmd(self, cmd="instalar"):
        return ui.install(cmd, self.env, self.src)

    def test_lifecycle(self):
        profile = self.home / ".config/ananta/shell.json"
        profile.parent.mkdir(parents=True)
        profile.write_bytes(b"personal")
        self.run_cmd()
        first = self.bin.resolve().parent
        self.assertEqual((first / "LICENSE").read_text(), "LICENSE")
        self.assertEqual(len(list(self.apps.glob("ananta-*.desktop"))), 3)
        for entry in self.apps.glob("*.desktop"):
            data = entry.read_text()
            self.assertIn(f'Exec="{self.bin}" ', data)
            self.assertIn(f"Icon={first}/laboratorio/icons/ananta.png", data)
        self.run_cmd()
        with self.assertRaises(Conflict):
            self.run_cmd("reverter")
        (self.src / "VERSION").write_text("2")
        with self.assertRaises(Conflict):
            self.run_cmd()
        self.run_cmd("atualizar")
        second = self.bin.resolve().parent
        self.assertNotEqual(first, second)
        self.run_cmd("reverter")
        self.assertEqual(first, self.bin.resolve().parent)
        self.run_cmd("remover")
        self.run_cmd("remover")
        self.assertFalse(os.path.lexists(self.bin))
        self.assertFalse(first.exists() or second.exists() or self.tracked.exists())
        self.assertFalse(list(self.apps.iterdir()))
        self.assertEqual(profile.read_bytes(), b"personal")

    def test_conflicts_and_interrupted_upgrade_leave_commands_usable(self):
        self.bin.parent.mkdir(parents=True)
        self.bin.write_text("mine")
        with self.assertRaises(Conflict):
            self.run_cmd()
        self.assertEqual(self.bin.read_text(), "mine")
        self.bin.unlink()
        self.run_cmd()
        old = self.bin.resolve(), self.tracked.read_bytes()
        (self.src / "VERSION").write_text("2")
        write = ui._write
        def fail(path, before, after):
            if path.name == "ananta-personalizar.desktop":
                raise OSError("disk full")
            write(path, before, after)
        with patch.object(ui, "_write", side_effect=fail), self.assertRaises(OSError):
            self.run_cmd("atualizar")
        self.assertEqual((self.bin.resolve(), self.tracked.read_bytes()), old)
        self.assertEqual(len(list((self.base / "releases").iterdir())), 1)
        self.run_cmd("remover")

    def test_foreign_contents_are_preserved(self):
        self.run_cmd()
        folder = self.bin.resolve().parent
        extra = folder / "laboratorio/tests"
        extra.mkdir()
        (extra / "mine").touch()
        with self.assertRaises(Conflict):
            self.run_cmd("remover")
        self.assertTrue((extra / "mine").exists())
        shutil.rmtree(extra)
        shortcut = self.apps / "ananta-previa.desktop"
        shortcut.write_text("changed")
        with self.assertRaises(Conflict):
            self.run_cmd("remover")
        self.assertTrue(self.bin.exists() and self.tracked.exists())
        self.assertEqual(shortcut.read_text(), "changed")

    def test_startup_and_active_session_block_removal(self):
        self.run_cmd()
        unit = self.home / ".config/systemd/user" / SYSTEMD_UNIT_NAME
        unit.parent.mkdir(parents=True)
        unit.write_bytes(SYSTEMD_HEADER)
        with self.assertRaises(Conflict):
            self.run_cmd("remover")
        unit.unlink()
        runtime = Path(self.env["XDG_RUNTIME_DIR"])
        runtime.mkdir()
        sock_path = runtime / "ananta-daily-session.sock"
        with socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET) as server:
            server.bind(str(sock_path))
            server.listen(1)
            with self.assertRaises(Conflict):
                self.run_cmd("remover")
            self.assertTrue(self.bin.exists())
        # Once the supervisor dies (socket remains on disk with no listener),
        # remover cleans up the stale socket instead of blocking forever.
        self.assertTrue(sock_path.exists())
        self.run_cmd("remover")
        self.assertFalse(sock_path.exists())
        self.assertFalse(os.path.lexists(self.bin))

    def test_corrupt_state_and_indirect_install_directory(self):
        self.bin.parent.parent.mkdir()
        self.bin.parent.symlink_to(self.home)
        with self.assertRaises(Conflict):
            self.run_cmd()
        self.bin.parent.unlink()
        self.run_cmd()
        data = json.loads(self.tracked.read_bytes())
        data["versoes"] = data["criadas"] = ["../../personal"]
        self.tracked.write_text(json.dumps(data))
        with self.assertRaises(Conflict):
            self.run_cmd("remover")
        self.assertTrue(self.bin.exists())

    def test_release_not_created_by_installer_survives_removal(self):
        base = ui.deploy.storage(self.home)
        first = ui.deploy.stage(self.src, base, ui.deploy.version(self.src))
        self.run_cmd()
        self.run_cmd("remover")
        self.assertTrue((first / "ananta-hyprland").exists())

    def test_open_editor_locks_current_and_older_versions(self):
        self.run_cmd()
        fd = os.open(self.bin.resolve().parent, os.O_DIRECTORY)
        try:
            fcntl.flock(fd, fcntl.LOCK_SH)
            with self.assertRaisesRegex(Conflict, "editor"):
                self.run_cmd("remover")
            (self.src / "VERSION").write_text("2")
            self.run_cmd("atualizar")
            with self.assertRaisesRegex(Conflict, "editor"):
                self.run_cmd("remover")
            self.assertTrue(self.bin.exists())
        finally:
            os.close(fd)
        self.run_cmd("remover")

    def test_resume_after_abrupt_exit(self):
        self.run_cmd()
        first = self.bin.resolve()
        (self.src / "VERSION").write_text("2")
        pid = os.fork()
        if pid == 0:
            write = ui._write
            def interrupt(path, before, after):
                write(path, before, after)
                if path == self.bin:
                    os._exit(71)
            try:
                with patch.object(ui, "_write", side_effect=interrupt):
                    self.run_cmd("atualizar")
            finally:
                os._exit(72)
        self.assertEqual(os.waitstatus_to_exitcode(os.waitpid(pid, 0)[1]), 71)
        self.assertNotEqual(self.bin.resolve(), first)
        self.assertTrue((self.base / "pendente.json").is_file())
        self.run_cmd("atualizar")
        self.assertFalse((self.base / "pendente.json").exists())
        self.run_cmd("reverter")
        self.assertEqual(self.bin.resolve(), first)
        self.run_cmd("remover")

    def test_interrupted_stage_and_leftover_stage_dir_are_cleaned(self):
        self.run_cmd()
        first = self.bin.resolve().parent
        (self.src / "VERSION").write_text("2")
        new_digest = ui.deploy.version(self.src)
        stale_stage = self.base / "releases" / ".stage-leftover"
        stale_stage.mkdir(mode=0o700)
        (stale_stage / "partial").write_text("partial")
        pid = os.fork()
        if pid == 0:
            real_stage = ui.deploy.stage
            def crash_right_after_stage(source, base, expected):
                result = real_stage(source, base, expected)
                os._exit(73)
            try:
                with patch.object(ui.deploy, "stage", side_effect=crash_right_after_stage):
                    self.run_cmd("atualizar")
            finally:
                os._exit(74)
        self.assertEqual(os.waitstatus_to_exitcode(os.waitpid(pid, 0)[1]), 73)
        self.assertTrue((self.base / "releases" / new_digest).is_dir())
        self.assertTrue((self.base / "pendente.json").is_file())
        self.assertFalse(stale_stage.exists())
        # Recovery removes the orphaned release created before the crash.
        self.run_cmd("remover")
        self.assertFalse((self.base / "releases" / new_digest).exists())
        self.assertFalse(first.exists())
        self.assertFalse((self.base / "pendente.json").exists())

    def test_update_from_explicit_source_directory(self):
        self.run_cmd()
        first = self.bin.resolve().parent
        other = self.home / "nova-fonte"
        shutil.copytree(self.src, other)
        (other / "VERSION").write_text("3")
        with patch.dict(os.environ, self.env, clear=False):
            self.assertEqual(ui.main(["atualizar", "--origem", str(other)]), 0)
        second = self.bin.resolve().parent
        self.assertNotEqual(first, second)
        self.assertEqual((second / "VERSION").read_text(), "3")
        self.run_cmd("remover")

    def test_installer_atualizar_without_install_aborts_before_packages(self):
        import installer
        with patch.dict(os.environ, self.env, clear=False), \
             patch.object(installer.packages.Inventory, "scan") as scan_mock, \
             patch.object(installer.packages, "run_packages") as run_mock:
            with self.assertRaisesRegex(Conflict, "Instale a Ananta"):
                installer.main(["atualizar", "--sim"])
        scan_mock.assert_not_called()
        run_mock.assert_not_called()

    def test_nixos_components_and_perform_show_module_guidance(self):
        import io
        import installer
        inv = installer.packages.Inventory("nixos", frozenset(), frozenset(), frozenset())
        lines, _ = installer.draw(108, 27, inv, installer.DEFAULT, 0, False, 0, "Instalar", False)
        text = "\n".join(lines)
        self.assertIn("Módulo do NixOS", text)
        self.assertNotIn("pacotes detectados", text)
        buf = io.StringIO()
        with patch.object(installer.packages, "run_packages"), \
             patch.object(installer.packages, "verify_runtime", return_value=[]), \
             patch.object(installer.user_install, "install", return_value="ok"), \
             patch("sys.stdout", buf):
            installer.perform(inv, {"base"}, "instalar")
        self.assertIn("./instalar --nix", buf.getvalue())


class LauncherScriptTests(unittest.TestCase):
    def test_help_works_without_python_and_ubuntu_check_filters_old_candidates(self):
        import subprocess
        launcher = ui.ROOT / "ananta-hyprland"
        help_res = subprocess.run(
            ["/usr/bin/env", "-i", "PATH=/usr/bin:/bin", "bash", str(launcher), "--help"],
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(help_res.returncode, 0, help_res.stderr)
        self.assertIn("atualizar [--origem D]", help_res.stdout)

        script = launcher.read_text(encoding="utf-8")
        fn_start = script.index("_ubuntu_python_supported()")
        fn_end = script.index("_bootstrap_python()")
        fn_body = script[fn_start:fn_end]
        for candidate, expected in (("3.10.6-1~22.04", 1), ("1:3.10.12-1", 1), ("3.12.3-0ubuntu2", 0)):
            with tempfile.TemporaryDirectory() as tmp:
                fake_apt = Path(tmp) / "apt-cache"
                fake_apt.write_text(
                    f"#!/bin/sh\nprintf 'python3:\\n  Installed: (none)\\n  Candidate: {candidate}\\n'\n",
                    encoding="utf-8",
                )
                fake_apt.chmod(0o755)
                res = subprocess.run(
                    ["bash", "-c", fn_body + "\n_ubuntu_python_supported"],
                    env={"PATH": f"{tmp}:/usr/bin:/bin", "LC_ALL": "C"},
                    capture_output=True, text=True, check=False,
                )
                self.assertEqual(res.returncode, expected, candidate)
