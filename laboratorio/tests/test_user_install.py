"""User installs must leave personal files, running sessions and old versions alone."""
import json
import fcntl
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import user_install as ui
from daily_install import (
    Conflict, HYPRLAND_LUA_BLOCK_START, SYSTEMD_HEADER, SYSTEMD_UNIT_NAME,
)


def recovery_snapshot(available=(), state=None, summary="snapshot"):
    return {
        "ok": True,
        "error": "",
        "summary": summary,
        "state": state or {},
        "steps": {
            name: {"available": name in available, "reason": "not available"}
            for name in ("finish", "rollback", "repair", "profile")
        },
    }


def tree_snapshot(directory):
    return {
        path.relative_to(directory).as_posix(): (
            "dir" if path.is_dir() else path.read_bytes()
        )
        for path in directory.rglob("*")
    }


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

    def assert_recovery_diagnostic(self, report):
        self.assertFalse(report["ok"])
        self.assertEqual(report["safeMode"], "diagnostic")
        self.assertIn("diagnóstico", report["summary"].lower())
        self.assertTrue(report["error"])
        for step in report["steps"].values():
            self.assertFalse(step["available"])
            self.assertIn("diagnóstico", step["reason"].lower())

    def test_lifecycle(self):
        profile = self.home / ".config/ananta/shell.json"
        profile.parent.mkdir(parents=True)
        profile.write_bytes(b"personal")
        self.run_cmd()
        first = self.bin.resolve().parent
        self.assertEqual((first / "LICENSE").read_text(), "LICENSE")
        self.assertEqual(sorted(p.name for p in self.apps.glob("ananta-*.desktop")),
                         ["ananta-hyprland.desktop", "ananta-personalizar.desktop"])
        self.assertFalse((self.apps / "ananta-previa.desktop").exists())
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
        shortcut = self.apps / "ananta-personalizar.desktop"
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

    def test_remover_refuses_managed_hyprland_lua_block(self):
        self.run_cmd()
        lua = self.home / ".config/hypr/hyprland.lua"
        lua.parent.mkdir(parents=True)
        original = b"-- user lua\n" + HYPRLAND_LUA_BLOCK_START + b"\n-- managed\n"
        lua.write_bytes(original)
        with self.assertRaises(Conflict):
            self.run_cmd("remover")
        self.assertTrue(self.bin.exists())
        self.assertEqual(lua.read_bytes(), original)
        lua.write_bytes(b"-- user lua\n")
        self.run_cmd("remover")
        self.assertFalse(os.path.lexists(self.bin))
        self.assertEqual(lua.read_bytes(), b"-- user lua\n")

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

    def test_repair_migrates_profile_standalone_lua_and_cleans_dead_socket(self):
        self.run_cmd()
        digest = ui.deploy.version(self.src)
        lua = self.home / ".config/hypr/hyprland.lua"
        lua.parent.mkdir(parents=True, mode=0o700)
        original_lua = b"-- user lua\nhl.config({ general = { gaps_in = 5 } })\n"
        lua.write_bytes(original_lua)
        unit = ui.deploy.systemd_unit_target(self.env)
        unit.enable(self.src, digest, hardware=True)
        self.assertTrue(os.path.lexists(unit.activation))

        legacy = self.home / ".local/state/jay-preview/shell.json"
        legacy.parent.mkdir(parents=True, mode=0o700)
        legacy.write_bytes(b'{"legacy": true}')
        runtime = Path(self.env["XDG_RUNTIME_DIR"])
        runtime.mkdir(mode=0o700)
        stale = runtime / "ananta-daily-dead.sock"
        with socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET) as dead:
            dead.bind(str(stale))
        self.assertTrue(stale.exists())

        real_ensure = ui.session_services.ensure_portal_config
        with patch.object(ui.session_services, "ensure_portal_config",
                          side_effect=lambda env: real_ensure(env, system_dirs=())):
            result = ui.repair(self.env)
        self.assertIn("hyprland.lua", result)
        self.assertIn(digest[:12], result)
        self.assertFalse(os.path.lexists(unit.activation))
        content = lua.read_bytes()
        self.assertTrue(content.startswith(original_lua))
        self.assertEqual(content.count(HYPRLAND_LUA_BLOCK_START), 1)
        self.assertIn(
            f"/releases/{digest}/ananta-hyprland\" _session --brilho\n",
            unit.path.read_text(encoding="utf-8"),
        )
        self.assertFalse(stale.exists())
        migrated = self.home / ".local/state/ananta/editor/shell.json"
        self.assertEqual(migrated.read_bytes(), b'{"legacy": true}')
        self.assertEqual(legacy.read_bytes(), b'{"legacy": true}')
        portal = self.home / ".config/xdg-desktop-portal/hyprland-portals.conf"
        self.assertEqual(portal.read_bytes(), b"[preferred]\ndefault=hyprland;gtk\n")
        self.assertEqual(portal.stat().st_mode & 0o777, 0o644)

    def test_repair_delegates_to_configure_session(self):
        with patch.object(ui, "configure_session", return_value="configured") as configure:
            self.assertEqual(
                ui.repair(self.env, template_dirs=(), trusted_uid=42), "configured"
            )
        configure.assert_called_once_with(
            self.env,
            template_dirs=(),
            trusted_uid=42,
            keyboard=None,
            enable_session_services=None,
        )

    def test_display_feature_enables_hardware_and_repair_preserves_it(self):
        self.run_cmd()
        unit=self.home/'.config/systemd/user'/SYSTEMD_UNIT_NAME
        for hardware in (True,None,False):
            ui.configure_session(self.env,template_dirs=(),hardware=hardware)
            self.assertEqual('_session --brilho' in unit.read_text(),hardware is not False)

    def test_configure_session_without_template_falls_back_to_systemd(self):
        self.run_cmd()
        digest = ui.deploy.version(self.src)
        result = ui.configure_session(self.env, template_dirs=())
        self.assertIn("systemd", result)
        self.assertIn(digest[:12], result)
        unit = self.home / ".config/systemd/user" / SYSTEMD_UNIT_NAME
        self.assertTrue(unit.is_file())
        self.assertTrue(
            os.path.lexists(unit.parent / "graphical-session.target.wants" / SYSTEMD_UNIT_NAME)
        )
        self.assertFalse((self.home / ".config/hypr/hyprland.lua").exists())
        self.assertFalse((self.home / ".config/hypr/hyprland.conf").exists())

    def test_configure_session_ignores_portal_config_failure(self):
        self.run_cmd()
        with patch.object(ui.session_services, "ensure_portal_config",
                          side_effect=OSError("portal failed")):
            result = ui.configure_session(self.env, template_dirs=())
        self.assertIn("systemd", result)

    def test_configure_session_seeds_fresh_hyprland_config_from_template(self):
        self.run_cmd()
        digest = ui.deploy.version(self.src)
        template = self.home / "usr-hypr"
        template.mkdir(mode=0o700)
        (template / "hyprland.lua").write_text(
            "-- stock hyprland\nhl.config({ general = { gaps_in = 4 } })\n"
        )
        (template / "hyprland.conf").write_text("autogenerated = 1\n")
        result = ui.configure_session(
            self.env, template_dirs=(template,), trusted_uid=os.getuid()
        )
        self.assertIn("hyprland.lua", result)
        self.assertIn(digest[:12], result)
        lua = self.home / ".config/hypr/hyprland.lua"
        content = lua.read_bytes()
        self.assertTrue(content.startswith(b"-- stock hyprland\n"))
        self.assertEqual(content.count(HYPRLAND_LUA_BLOCK_START), 1)
        self.assertFalse((self.home / ".config/hypr/hyprland.conf").exists())
        self.assertEqual(lua.stat().st_mode & 0o777, 0o644)
        unit = self.home / ".config/systemd/user" / SYSTEMD_UNIT_NAME
        self.assertIn(
            f'/releases/{digest}/ananta-hyprland" _session\n',
            unit.read_text(encoding="utf-8"),
        )
        self.assertFalse(
            os.path.lexists(unit.parent / "graphical-session.target.wants" / SYSTEMD_UNIT_NAME)
        )

    def test_configure_session_saves_keyboard_and_session_services_opt_out(self):
        self.run_cmd()
        digest = ui.deploy.version(self.src)
        conf = self.home / ".config/hypr/hyprland.conf"
        conf.parent.mkdir(parents=True, mode=0o700)
        original = b"# personal\n"
        conf.write_bytes(original)
        result = ui.configure_session(
            self.env,
            template_dirs=(),
            keyboard="br-abnt2",
            enable_session_services=False,
        )
        self.assertIn("hyprland.conf", result)
        self.assertIn(digest[:12], result)
        content = conf.read_bytes()
        self.assertTrue(content.startswith(original))
        self.assertIn(
            b"input {\n    kb_layout = br\n    kb_model = pc105\n    kb_variant = abnt2\n}",
            content,
        )
        portal = self.home / ".config/xdg-desktop-portal/hyprland-portals.conf"
        self.assertFalse(portal.exists())
        pref = ui.session_services.session_services_pref_path(self.env)
        self.assertEqual(pref.read_bytes(), b'{\n  "enabled": false\n}\n')
        self.assertFalse(ui.session_services.session_services_enabled(self.env))

    def test_configure_session_applies_kde_and_gtk_theme(self):
        self.run_cmd()
        result = ui.configure_session(self.env, template_dirs=())
        self.assertIn("systemd", result)
        scheme = self.home / "dados/color-schemes/Ananta.colors"
        self.assertTrue(scheme.is_file())
        self.assertIn("ColorScheme=Ananta\n", scheme.read_text(encoding="utf-8"))
        kdeglobals = self.home / ".config/kdeglobals"
        self.assertTrue(kdeglobals.is_file())
        self.assertIn("ColorScheme=Ananta\n", kdeglobals.read_text(encoding="utf-8"))
        colors = self.home / ".config/gtk-3.0/ananta-colors.css"
        self.assertTrue(colors.is_file())
        self.assertIn("@define-color accent_color #c1c1ff;", colors.read_text(encoding="utf-8"))
        self.assertTrue((self.home / ".config/gtk-4.0/ananta-colors.css").is_file())

    def test_configure_session_skips_theme_when_session_services_disabled(self):
        self.run_cmd()
        ui.configure_session(
            self.env, template_dirs=(), enable_session_services=False
        )
        self.assertFalse((self.home / "dados/color-schemes/Ananta.colors").exists())
        self.assertFalse((self.home / ".config/kdeglobals").exists())
        self.assertFalse((self.home / ".config/gtk-3.0/ananta-colors.css").exists())

    def test_configure_session_skips_theme_in_nested_environment(self):
        self.run_cmd()
        nested = dict(self.env, MAFU_NESTED="1")
        ui.configure_session(nested, template_dirs=())
        self.assertFalse((self.home / "dados/color-schemes/Ananta.colors").exists())
        self.assertFalse((self.home / ".config/kdeglobals").exists())
        self.assertFalse((self.home / ".config/gtk-3.0/ananta-colors.css").exists())

    def test_rollback_syncs_systemd_login_pin_atomically(self):
        self.run_cmd()
        digest_first = ui.deploy.version(self.src)
        conf = self.home / ".config/hypr/hyprland.conf"
        conf.parent.mkdir(parents=True, mode=0o700)
        conf.write_bytes(b"# personal\n")
        ui.configure_session(self.env, template_dirs=(), enable_session_services=False)
        unit = ui.deploy.systemd_unit_target(self.env)
        self.assertIn(f"/releases/{digest_first}/", unit.path.read_text(encoding="utf-8"))
        (self.src / "VERSION").write_text("2", encoding="utf-8")
        self.run_cmd("atualizar")
        digest_second = ui.deploy.version(self.src)
        self.assertNotEqual(digest_first, digest_second)
        state = ui.installation(self.env)[2]
        ui.pin_installed(self.env, state, digest_first)
        self.assertIn(f"/releases/{digest_second}/", unit.path.read_text(encoding="utf-8"))
        self.run_cmd("reverter")
        final = unit.path.read_text(encoding="utf-8")
        self.assertIn(f"/releases/{digest_first}/", final)
        self.assertNotIn(digest_second, final)
        self.assertEqual(
            sorted(p.name for p in unit.unit_dir.iterdir() if p.name.startswith(".ananta-")),
            [],
        )

    def test_configure_session_preserves_end4_pc_execs_lua(self):
        self.run_cmd()
        execs = self.home / ".config/hypr/hyprland/execs.lua"
        execs.parent.mkdir(parents=True, mode=0o700)
        original = (
            b'-- do not change\nhl.on("hyprland.start", function ()\n'
            b'    hl.exec_cmd("timeout 6s /usr/lib/kf6/pam_kwallet_init; exec qs -n -c end4-pC")\nend)\n'
        )
        execs.write_bytes(original)
        template = self.home / "usr-hypr"
        template.mkdir(mode=0o700)
        (template / "hyprland.lua").write_text("-- stock\n")
        result = ui.configure_session(
            self.env, template_dirs=(template,), trusted_uid=os.getuid()
        )
        self.assertIn("end4-pC detectada", result)
        self.assertIn("preservado", result)
        self.assertEqual(execs.read_bytes(), original)
        self.assertFalse((self.home / ".config/hypr/hyprland.lua").exists())
        self.assertFalse((self.home / ".config/hypr/hyprland.conf").exists())
        unit = self.home / ".config/systemd/user" / SYSTEMD_UNIT_NAME
        self.assertFalse(unit.exists())
        self.assertFalse(
            os.path.lexists(unit.parent / "graphical-session.target.wants" / SYSTEMD_UNIT_NAME)
        )

    def test_configure_session_cleans_only_obsolete_ananta_preview_shortcut(self):
        self.run_cmd()
        obsolete = self.apps / "ananta-previa.desktop"
        obsolete.write_text(
            "[Desktop Entry]\nType=Application\nName=Ananta preview\n"
            f'Exec="{self.bin}" previa\nIcon=ananta\n',
            encoding="utf-8",
        )
        ui.configure_session(self.env, template_dirs=())
        self.assertFalse(obsolete.exists())

        foreign = self.apps / "ananta-previa.desktop"
        foreign.write_text(
            "[Desktop Entry]\nType=Application\nName=Foreign tool\n"
            "Exec=/usr/bin/true\n",
            encoding="utf-8",
        )
        before = foreign.read_bytes()
        ui.configure_session(self.env, template_dirs=())
        self.assertTrue(foreign.is_file())
        self.assertEqual(foreign.read_bytes(), before)

    def test_update_and_remove_clean_obsolete_ananta_preview_shortcut(self):
        self.run_cmd()
        obsolete = self.apps / "ananta-previa.desktop"
        entry = (
            "[Desktop Entry]\nType=Application\nName=Ananta preview\n"
            f'Exec="{self.bin}" previa\nIcon=ananta\n'
        )
        obsolete.write_text(entry, encoding="utf-8")
        (self.src / "VERSION").write_text("2")
        self.run_cmd("atualizar")
        self.assertFalse(obsolete.exists())
        obsolete.write_text(entry, encoding="utf-8")
        self.run_cmd("remover")
        self.assertFalse(obsolete.exists())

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

    def test_local_install_and_update_can_use_different_languages(self):
        import installer
        import io
        out = io.StringIO()
        with patch.dict(os.environ, self.env, clear=True), patch("sys.stdout", out), \
             patch.object(installer.packages.Inventory, "scan") as scan:
            self.assertEqual(installer.main(["instalar", "--lang=en", "--local", "--source", str(self.src)]), 0)
            self.assertIn(f"installed at {self.bin}", out.getvalue())
            original = self.bin.resolve()
            self.assertTrue(original.is_file())
            out.seek(0)
            out.truncate()
            self.assertEqual(installer.main(["atualizar", "--idioma=pt", "--local", "--origem", str(self.src)]), 0)
            self.assertIn(f"em {self.bin}", out.getvalue())
            self.assertEqual(self.bin.resolve(), original)
            scan.assert_not_called()

    def test_local_install_and_update_with_english_commands(self):
        import installer
        import io
        out = io.StringIO()
        with patch.dict(os.environ, self.env, clear=True), patch("sys.stdout", out), \
             patch.object(installer.packages.Inventory, "scan") as scan:
            self.assertEqual(installer.main(["install", "--lang=en", "--local", "--source", str(self.src)]), 0)
            self.assertIn(f"installed at {self.bin}", out.getvalue())
            original = self.bin.resolve()
            out.seek(0)
            out.truncate()
            self.assertEqual(installer.main(["update", "--idioma=pt", "--local", "--origem", str(self.src)]), 0)
            self.assertIn(f"em {self.bin}", out.getvalue())
            self.assertEqual(self.bin.resolve(), original)
            scan.assert_not_called()

    def test_installer_atualizar_without_install_aborts_before_packages(self):
        import installer
        with patch.dict(os.environ, self.env, clear=False), \
             patch.object(installer.packages.Inventory, "scan") as scan_mock, \
             patch.object(installer.packages, "run_packages") as run_mock:
            for command in ("atualizar", "update"):
                with self.assertRaisesRegex(Conflict, "Instale a Ananta"):
                    installer.main([command, "--sim", "--lang", "pt"])
                with self.assertRaisesRegex(Conflict, "Install Ananta"):
                    installer.main([command, "--yes", "--lang", "en"])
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
             patch.object(installer.user_install, "configure_session",
                          return_value="session configured"), \
             patch("sys.stdout", buf):
            installer.perform(inv, {"base"}, "instalar")
        self.assertIn("./install --nix", buf.getvalue())
        self.assertIn("4/4", buf.getvalue())
        self.assertIn("session configured", buf.getvalue())
        self.assertIn("ananta-hyprland start", buf.getvalue())

    def test_recovery_report_on_missing_home_state_is_read_only(self):
        before = self.home.stat().st_mtime_ns

        report = ui.recovery_report(self.env)

        self.assertTrue(report["ok"])
        self.assertEqual(report["safeMode"], "reinstall")
        self.assertFalse(self.base.exists())
        self.assertEqual(self.home.stat().st_mtime_ns, before)
        json.dumps(report)

    def test_recovery_report_on_nonexistent_home_does_not_create_it(self):
        missing = self.home / "not-created"
        report = ui.recovery_report({"HOME": str(missing)})

        self.assertTrue(report["ok"])
        self.assertFalse(missing.exists())
        self.assertEqual(report["safeMode"], "reinstall")

    def test_recovery_report_checks_release_and_login_pin_without_writing(self):
        self.run_cmd()
        first = ui.deploy.version(self.src)
        ui.configure_session(self.env, template_dirs=(), enable_session_services=False)
        (self.src / "VERSION").write_text("2")
        self.run_cmd("atualizar")
        before_state = self.tracked.read_bytes()
        before_mtime = self.tracked.stat().st_mtime_ns

        report = ui.recovery_report(self.env)

        self.assertTrue(report["ok"])
        self.assertTrue(report["state"]["currentVersionOk"])
        self.assertEqual(report["state"]["previous"], first)
        self.assertFalse(report["state"]["pinMatch"])
        self.assertTrue(report["steps"]["repair"]["available"])
        self.assertEqual(self.tracked.read_bytes(), before_state)
        self.assertEqual(self.tracked.stat().st_mtime_ns, before_mtime)

    def test_recovery_report_recognizes_a_matching_login_pin(self):
        self.run_cmd()
        ui.configure_session(self.env, template_dirs=(), enable_session_services=False)

        with patch.object(ui.deploy, "inspect_compositor_target", return_value={
            "compositor": "hyprland", "mode": "systemd", "path": "",
            "has_block": False, "backup_supported": False,
            "preserved_shortcuts": 0, "managed_shortcuts": 0,
        }):
            report = ui.recovery_report(self.env)

        self.assertTrue(report["state"]["pin"])
        self.assertTrue(report["state"]["pinMatch"])
        self.assertFalse(report["steps"]["repair"]["available"])

    def test_recovery_report_does_not_offer_repair_for_disabled_hyprland_autostart(self):
        self.run_cmd()
        with patch.object(ui.deploy, "inspect_compositor_target", return_value={
            "compositor": "hyprland", "mode": "hyprland.conf", "path": "",
            "has_block": False, "backup_supported": True,
            "preserved_shortcuts": 0, "managed_shortcuts": 0,
        }), patch.object(ui.deploy, "standalone_autostart_status", return_value="") as status:
            report = ui.recovery_report(self.env)

        status.assert_called_once()
        self.assertFalse(report["state"]["configRepairable"])
        self.assertFalse(report["steps"]["repair"]["available"])
        self.assertEqual(report["safeMode"], "healthy")

    def test_recovery_report_handles_symlinked_state_and_malformed_journal(self):
        self.base.mkdir(parents=True)
        target = self.home / "foreign-state"
        target.write_text("{}")
        self.tracked.symlink_to(target)

        symlink_report = ui.recovery_report(self.env)
        self.assert_recovery_diagnostic(symlink_report)
        self.tracked.unlink()
        self.tracked.write_text("not-json")

        invalid_report = ui.recovery_report(self.env)
        self.assert_recovery_diagnostic(invalid_report)
        self.tracked.unlink()
        (self.base / "pendente.json").write_text("not-json")

        journal_report = ui.recovery_report(self.env)
        self.assert_recovery_diagnostic(journal_report)
        self.assertTrue(journal_report["state"]["pending"])
        self.assertFalse(journal_report["steps"]["finish"]["available"])

    def test_recovery_report_marks_conflicting_hyprland_blocks_diagnostic(self):
        hypr = self.home / ".config/hypr"
        hypr.mkdir(parents=True)
        (hypr / "hyprland.lua").write_bytes(
            ui.deploy.HYPRLAND_LUA_BLOCK_START + b"\nmanaged\n"
            + ui.deploy.HYPRLAND_LUA_BLOCK_END + b"\n"
        )
        (hypr / "hyprland.conf").write_bytes(
            ui.deploy.HYPRLAND_BLOCK_START + b"\nmanaged\n"
            + ui.deploy.HYPRLAND_BLOCK_END + b"\n"
        )

        report = ui.recovery_report(self.env)

        self.assert_recovery_diagnostic(report)
        self.assertIn("hyprland.lua", report["error"])
        self.assertIn("hyprland.conf", report["error"])

    def test_managed_system_install_blocks_recovery_without_writes(self):
        root = self.home / "system-root"
        (root / "bin").mkdir(parents=True)
        (root / "bin/jay").write_text("managed jay")
        (root / "SHA256SUMS").write_text("verified")

        before_root = tree_snapshot(root)
        before_home = tree_snapshot(self.home)
        with patch.object(ui, "ROOT", root):
            report = ui.recovery_report(self.env)
            result = ui.recover(self.env, apply=True, step="repair")
            with self.assertRaisesRegex(Conflict, "gerenciada pelo sistema"):
                ui.restore_profile(self.env)

        self.assertEqual(report, {"ok": False, "reason": "managed"})
        self.assertEqual(result, {"ok": False, "reason": "managed"})
        self.assertEqual(tree_snapshot(root), before_root)
        self.assertEqual(tree_snapshot(self.home), before_home)

    def test_managed_system_recovery_cli_returns_exact_json_or_readable_text(self):
        import io

        root = self.home / "system-root"
        (root / "bin").mkdir(parents=True)
        (root / "bin/jay").write_text("managed jay")
        (root / "SHA256SUMS").write_text("verified")
        cases = (
            (["recuperar", "--json"], True),
            (["recuperar", "--json", "--aplicar", "repair"], True),
            (["recover", "--json", "--apply", "repair"], True),
            (["recuperar", "--json", "--aplicar"], True),
            (["recuperar"], False),
            (["recuperar", "--aplicar"], False),
        )
        before_home = tree_snapshot(self.home)
        with patch.object(ui, "ROOT", root), patch.dict(os.environ, self.env, clear=True):
            for argv, as_json in cases:
                with self.subTest(argv=argv), patch("sys.stdout", io.StringIO()) as out, \
                     patch("sys.stderr", io.StringIO()) as err:
                    self.assertEqual(ui.main(argv), 1)
                    if as_json:
                        self.assertEqual(out.getvalue(), '{"ok": false, "reason": "managed"}\n')
                        self.assertEqual(err.getvalue(), "")
                    else:
                        message = out.getvalue() + err.getvalue()
                        self.assertIn("gerenciada pelo sistema", message.lower())
        self.assertEqual(tree_snapshot(self.home), before_home)

    def test_managed_gate_requires_jay_sums_and_no_launcher(self):
        for launcher_present, sums_present in ((True, True), (False, False)):
            with self.subTest(launcher_present=launcher_present, sums_present=sums_present):
                root = self.home / f"system-root-{launcher_present}-{sums_present}"
                (root / "bin").mkdir(parents=True)
                (root / "bin/jay").write_text("managed jay")
                if launcher_present:
                    (root / "ananta-hyprland").write_text("launcher")
                if sums_present:
                    (root / "SHA256SUMS").write_text("verified")

                with patch.object(ui, "ROOT", root):
                    report = ui.recovery_report(self.env)
                    result = ui.recover(self.env, apply=False)

                self.assertTrue(report["ok"], report.get("error"))
                self.assertNotEqual(report.get("reason"), "managed")
                self.assertTrue(result["ok"], result.get("errors"))
                self.assertIn("report", result)

    def test_recover_dry_run_does_not_call_repair(self):
        self.run_cmd()
        with patch.object(ui.deploy, "inspect_compositor_target", return_value={
            "compositor": "hyprland", "mode": "hyprland.conf", "path": "",
            "has_block": False, "backup_supported": True,
            "preserved_shortcuts": 0, "managed_shortcuts": 0,
        }), patch.object(ui.deploy, "standalone_autostart_status", return_value="conf"), \
             patch.object(ui, "configure_session", return_value="configured") as configure:
            before = self.tracked.read_bytes()
            result = ui.recover(self.env, apply=False)

        configure.assert_not_called()
        self.assertEqual(result["applied"], [])
        self.assertTrue(any(item["action"] == "repair" for item in result["skipped"]))
        self.assertEqual(self.tracked.read_bytes(), before)

    def test_recover_refuses_mutation_from_nested_or_guest_environment(self):
        self.run_cmd()
        nested = dict(self.env, MAFU_NESTED="1")
        with patch.object(ui.deploy, "inspect_compositor_target", return_value={
            "compositor": "hyprland", "mode": "hyprland.conf", "path": "",
            "has_block": False, "backup_supported": True,
            "preserved_shortcuts": 0, "managed_shortcuts": 0,
        }), patch.object(ui.deploy, "standalone_autostart_status", return_value="conf"), \
             patch.object(ui, "configure_session") as configure:
            result = ui.recover(nested, apply=True)

        configure.assert_not_called()
        self.assertEqual(result["applied"], [])
        self.assertTrue(result["errors"])
        self.assertIsInstance(result["errors"][0], str)

    def test_recover_applies_only_available_repair_and_finishes_journal(self):
        self.run_cmd()
        with patch.object(ui.deploy, "inspect_compositor_target", return_value={
            "compositor": "hyprland", "mode": "hyprland.conf", "path": "",
            "has_block": False, "backup_supported": True,
            "preserved_shortcuts": 0, "managed_shortcuts": 0,
        }), patch.object(ui.deploy, "standalone_autostart_status", return_value="conf"), \
             patch.object(ui, "configure_session", return_value="configured") as configure:
            result = ui.recover(self.env, apply=True)

        configure.assert_called_once()
        self.assertEqual(result["applied"][0]["action"], "repair")
        self.assertEqual(result["applied"][0]["result"], "configured")
        self.assertIn("after", result)

        state = self.tracked.read_bytes()
        journal = self.base / "pendente.json"
        journal.write_text(json.dumps([state.decode(), state.decode()]))
        with patch.object(ui, "_recover") as finish:
            result = ui.recover(self.env, apply=True)

        finish.assert_called_once_with(self.home, self.apps, self.base)
        self.assertEqual(result["applied"][0]["action"], "finish")

    def test_recover_records_skipped_steps_when_finish_fails(self):
        self.run_cmd()
        state = self.tracked.read_bytes()
        (self.base / "pendente.json").write_text(json.dumps([state.decode(), state.decode()]))

        with patch.object(ui, "_recover", side_effect=Conflict("conflict")):
            result = ui.recover(self.env, apply=True)

        self.assertEqual(result["applied"], [])
        self.assertEqual(result["errors"][0]["action"], "finish")
        self.assertEqual(set(result["errors"][0]), {"action", "error"})
        self.assertEqual(
            {item["action"] for item in result["skipped"]},
            {"rollback", "repair", "profile"},
        )

    def test_recover_records_skipped_steps_when_report_after_finish_fails(self):
        self.run_cmd()
        state = self.tracked.read_bytes()
        (self.base / "pendente.json").write_text(json.dumps([state.decode(), state.decode()]))

        def corrupt_after_finish(home, apps, base):
            (base / "pendente.json").unlink()
            self.tracked.write_text("invalid state")

        with patch.object(ui, "_recover", side_effect=corrupt_after_finish):
            result = ui.recover(self.env, apply=True)

        self.assertFalse(result["ok"])
        self.assertEqual(result["applied"][0]["action"], "finish")
        self.assertEqual(
            {item["action"] for item in result["skipped"]},
            {"rollback", "repair", "profile"},
        )

    def test_finish_validates_required_directories_before_recover(self):
        events = []
        real_directory = ui._directory

        def directory(path):
            events.append(path)
            real_directory(path)

        def finish(home, apps, base):
            events.append("recover")

        with patch.object(ui, "_directory", side_effect=directory), \
             patch.object(ui, "_recover", side_effect=finish):
            ui._finish_recovery(self.env, self.home, self.apps, self.base)

        self.assertEqual(events, [
            self.home / ".local/bin", self.apps,
            self.base / "releases", "recover",
        ])

    def test_recover_rolls_back_only_when_a_valid_previous_release_exists(self):
        self.run_cmd()
        (self.src / "VERSION").write_text("2")
        self.run_cmd("atualizar")
        current = self.tracked.parent / "releases" / json.loads(self.tracked.read_bytes())["versoes"][-1]
        (current / "VERSION").write_text("damaged")

        with patch.object(ui, "install", return_value="rolled back") as install:
            result = ui.recover(self.env, apply=True)

        install.assert_called_once_with("reverter", self.env)
        self.assertEqual(result["applied"][0]["action"], "rollback")
        self.assertIn("after", result)

    def test_recover_does_not_reenable_unconfigured_portable_compositor(self):
        import portable_config
        (self.src / "laboratorio/portable_session.py").write_text("fixture")
        ui.install("instalar", self.env, self.src, compositor="niri")

        with patch.object(portable_config, "configure", wraps=portable_config.configure) as configure:
            result = ui.recover(self.env, apply=True)

        configure.assert_not_called()
        self.assertEqual(result["applied"], [])
        self.assertEqual(result["report"]["safeMode"], "healthy")

    def test_recover_finish_step_does_not_run_repair_after_replanning(self):
        before = recovery_snapshot({"finish"})
        after = recovery_snapshot({"repair"}, summary="repair remains available")
        with patch.object(ui, "recovery_report", side_effect=[before, after]), \
             patch.object(ui, "_finish_recovery", return_value="finished") as finish, \
             patch.object(ui, "_repair_recovery") as repair:
            result = ui.recover(self.env, apply=True, step="finish")

        finish.assert_called_once()
        repair.assert_not_called()
        self.assertEqual(result["applied"], [{"action": "finish", "result": "finished"}])
        self.assertEqual(result["after"], after)

    def test_recover_repair_step_does_not_finish_even_when_both_are_available(self):
        report = recovery_snapshot({"finish", "repair"}, {"hyprlandRepairable": True})
        with patch.object(ui, "recovery_report", side_effect=[report, report]), \
             patch.object(ui, "_finish_recovery") as finish, \
             patch.object(ui, "_repair_recovery", return_value="repaired") as repair:
            result = ui.recover(self.env, apply=True, step="repair")

        finish.assert_not_called()
        repair.assert_called_once_with(self.env, report["state"], result["applied"])
        self.assertEqual(result["applied"], [{"action": "repair", "result": "repaired"}])
        self.assertEqual(result["after"], report)

    def test_recover_rejects_invalid_profile_and_unavailable_steps_without_mutation(self):
        report = recovery_snapshot()
        with patch.object(ui, "recovery_report", return_value=report), \
             patch.object(ui, "_finish_recovery") as finish, \
             patch.object(ui, "install") as install, \
             patch.object(ui, "_repair_recovery") as repair, \
             patch.object(ui, "restore_profile") as restore:
            results = [
                ui.recover(self.env, apply=True, step="unknown"),
                ui.recover(self.env, apply=True, step=[]),
                ui.recover(self.env, apply=True, step="profile"),
                ui.recover(self.env, apply=True, step="rollback"),
            ]

        finish.assert_not_called()
        install.assert_not_called()
        repair.assert_not_called()
        restore.assert_not_called()
        self.assertTrue(all(result["ok"] is False for result in results))
        self.assertTrue(all(not result["applied"] for result in results))
        self.assertTrue(all(isinstance(result["errors"][0], str) for result in results))

    def test_recover_explicit_profile_step_restores_and_refreshes_report(self):
        import shell_profile
        state_dir = self.home / "profile-state" / "ananta" / "editor"
        state_dir.mkdir(parents=True)
        undo = state_dir / "profile-undo.json"
        env = dict(self.env, XDG_STATE_HOME=str(state_dir.parents[1]))
        key = next(iter(shell_profile.SHELL_UNDO_KEYS))
        undo.write_text(json.dumps({"version": 2, "shell": {
            key: {"before": {"present": False}, "after": "applied"},
        }}))

        def undo_profile():
            undo.unlink()
            return {"ok": True}

        with patch.object(shell_profile, "undo_profile", side_effect=undo_profile) as restore:
            result = ui.recover(env, apply=True, step="profile")

        restore.assert_called_once_with()
        self.assertTrue(result["ok"])
        self.assertEqual(result["applied"], [{"action": "profile", "result": {"ok": True}}])
        self.assertFalse(result["after"]["steps"]["profile"]["available"])

    def test_profile_recovery_delegates_unsafe_environment_checks_to_restore_profile(self):
        report = recovery_snapshot({"profile"})
        cases = [
            (dict(self.env, MAFU_NESTED="1"), False),
            (dict(self.env, ANANTA_GUEST="1"), False),
            (dict(self.env, WAYLAND_SOCKET=""), False),
            (dict(self.env, ANANTA_LAB_PIN="1"), False),
            (self.env, True),
        ]
        for env, root in cases:
            root_patch = patch.object(ui.os, "getuid", return_value=0) if root else patch.object(
                ui.os, "getuid", return_value=os.getuid())
            with root_patch, patch.object(ui, "recovery_report", return_value=report), \
                 patch.object(ui, "_profile_environment") as mutate:
                result = ui.recover(env, apply=True, step="profile")

            mutate.assert_not_called()
            self.assertFalse(result["ok"])
            self.assertEqual(result["errors"][0]["action"], "profile")

    def test_full_recovery_never_applies_available_profile_undo(self):
        report = recovery_snapshot({"profile"})
        with patch.object(ui, "recovery_report", return_value=report), \
             patch.object(ui, "restore_profile") as restore:
            result = ui.recover(self.env, apply=True)

        restore.assert_not_called()
        self.assertEqual(result["applied"], [])
        self.assertFalse("after" in result)

    def test_recovery_report_does_not_repair_current_portable_autostart(self):
        import portable_config
        (self.src / "laboratorio/portable_session.py").write_text("fixture")
        ui.install("instalar", self.env, self.src, compositor="niri")
        with patch.object(portable_config, "_detect_theme_env", return_value={}):
            paths = portable_config.configure(self.env, "niri")
        before = Path(paths[0]).read_bytes()

        with patch.object(portable_config, "_detect_theme_env", return_value={}):
            report = ui.recovery_report(self.env)

        self.assertFalse(report["steps"]["repair"]["available"])
        self.assertEqual(report["safeMode"], "healthy")
        self.assertEqual(Path(paths[0]).read_bytes(), before)

    def test_recovery_report_preserves_portable_config_without_autostart_marker(self):
        import portable_config
        (self.src / "laboratorio/portable_session.py").write_text("fixture")
        ui.install("instalar", self.env, self.src, compositor="niri")
        config = self.home / ".config/niri/config.kdl"
        config.parent.mkdir(parents=True)
        original = (
            portable_config.NIRI_KEYS_START + "\n"
            "// retained Ananta shortcuts\n"
            + portable_config.NIRI_KEYS_END + "\n"
        )
        config.write_text(original)
        before = config.read_bytes()

        report = ui.recovery_report(self.env)

        self.assertFalse(report["steps"]["repair"]["available"])
        self.assertEqual(report["safeMode"], "healthy")
        self.assertEqual(config.read_bytes(), before)

    def test_recover_applies_portable_and_hyprland_repairs_together(self):
        import portable_config
        (self.src / "laboratorio/portable_session.py").write_text("fixture")
        ui.install("instalar", self.env, self.src, compositor="niri")
        managed_config = self.home / ".config/niri/config.kdl"
        managed_config.parent.mkdir(parents=True)
        managed_config.write_text(
            portable_config.NIRI_START + "\n"
            "spawn-at-startup \"old-ananta\" \"start\"\n"
            + portable_config.NIRI_END + "\n"
        )

        def portable_dry_run(env, compositor, *, enable=True, dry_run=False, **_kwargs):
            return ["niri/config.kdl"] if dry_run else ["niri/config.kdl"]

        with patch.object(ui.deploy, "inspect_compositor_target", return_value={
            "compositor": "hyprland", "mode": "systemd", "path": "",
            "has_block": False, "backup_supported": False,
            "preserved_shortcuts": 0, "managed_shortcuts": 0,
        }), patch.object(ui.deploy, "standalone_autostart_status", return_value="pin"), \
             patch.object(ui.deploy, "login_pin", return_value="a" * 64), \
             patch.object(ui, "repair", return_value="hyprland repaired") as repair, \
             patch.object(portable_config, "configure", side_effect=portable_dry_run) as configure:
            result = ui.recover(self.env, apply=True)

        repair.assert_called_once_with(self.env)
        configure.assert_any_call(self.env, "niri", enable=False, dry_run=True)
        configure.assert_any_call(self.env, "niri", enable=True, dry_run=True)
        configure.assert_any_call(self.env, "niri")
        applied = result["applied"][0]["result"]
        self.assertEqual(applied, {
            "portable": {"niri": ["niri/config.kdl"]},
            "hyprland": "hyprland repaired",
        })

    def test_recover_repair_records_hyprland_if_portable_repair_fails(self):
        import portable_config
        (self.src / "laboratorio/portable_session.py").write_text("fixture")
        ui.install("instalar", self.env, self.src, compositor="niri")
        report = {
            "ok": True, "error": "", "summary": "before",
            "state": {"hyprlandRepairable": True, "portableRepairable": ["niri"]},
            "steps": {
                name: {"available": name == "repair", "reason": "unavailable"}
                for name in ("finish", "rollback", "repair", "profile")
            },
        }

        with patch.object(ui, "recovery_report", return_value=report), \
             patch.object(ui, "repair", return_value="hyprland repaired"), \
             patch.object(portable_config, "configure", side_effect=Conflict("portable failed")):
            result = ui.recover(self.env, apply=True, step="repair")

        self.assertFalse(result["ok"])
        self.assertEqual(result["applied"], [
            {"action": "repair", "result": {"hyprland": "hyprland repaired"}},
        ])
        self.assertEqual(result["errors"], [
            {"action": "repair", "error": "portable failed"},
        ])
        self.assertEqual(result["after"], report)

    def test_recover_repair_records_each_portable_result_before_the_next_can_fail(self):
        import portable_config
        (self.src / "laboratorio/portable_session.py").write_text("fixture")
        ui.install("instalar", self.env, self.src, compositor="niri")
        ui.install("instalar", self.env, self.src, compositor="mangowc")
        before = recovery_snapshot(
            {"repair"}, {"portableRepairable": ["niri", "mangowc"]}
        )
        after = recovery_snapshot(
            {"repair"}, {"portableRepairable": ["niri", "mangowc"]},
            summary="after first portable repair",
        )

        with patch.object(ui, "recovery_report", side_effect=[before, after]), \
             patch.object(portable_config, "configure", side_effect=[
                 ["niri/config.kdl"], Conflict("mangowc failed")
             ]) as configure:
            result = ui.recover(self.env, apply=True, step="repair")

        self.assertEqual(
            [args.args for args in configure.call_args_list],
            [(self.env, "niri"), (self.env, "mangowc")],
        )
        self.assertEqual(result["applied"], [{
            "action": "repair",
            "result": {"portable": {"niri": ["niri/config.kdl"]}},
        }])
        self.assertEqual(result["errors"], [
            {"action": "repair", "error": "mangowc failed"},
        ])
        self.assertEqual(result["after"], after)
        self.assertTrue(result["after"]["ok"])
        self.assertFalse(result["ok"])

    def test_recover_repair_records_both_portable_results_on_success(self):
        import portable_config
        (self.src / "laboratorio/portable_session.py").write_text("fixture")
        ui.install("instalar", self.env, self.src, compositor="niri")
        ui.install("instalar", self.env, self.src, compositor="mangowc")
        before = recovery_snapshot(
            {"repair"}, {"portableRepairable": ["niri", "mangowc"]}
        )
        after = recovery_snapshot(
            {"repair"}, {"portableRepairable": ["niri", "mangowc"]},
            summary="after both portable repairs",
        )

        with patch.object(ui, "recovery_report", side_effect=[before, after]), \
             patch.object(portable_config, "configure", side_effect=[
                 ["niri/config.kdl"], ["mango/config.conf"]
             ]) as configure:
            result = ui.recover(self.env, apply=True, step="repair")

        self.assertEqual(configure.call_count, 2)
        self.assertTrue(result["ok"])
        self.assertEqual(result["applied"], [{
            "action": "repair",
            "result": {
                "niri": ["niri/config.kdl"],
                "mangowc": ["mango/config.conf"],
            },
        }])
        self.assertEqual(result["after"], after)

    def test_profile_undo_requires_absolute_state_home_or_home(self):
        for env in ({}, {"HOME": str(self.home), "XDG_STATE_HOME": "relative"}):
            with self.subTest(env=env), patch.object(ui.ananta_state, "state_dir") as state_dir:
                available, reason = ui._profile_undo_status(env)

            self.assertFalse(available)
            self.assertTrue(reason)
            state_dir.assert_not_called()

    def test_recovery_cli_prints_json_for_preview_and_apply(self):
        import io
        with patch.dict(os.environ, self.env, clear=True), patch("sys.stdout", io.StringIO()) as out:
            self.assertEqual(ui.main(["recuperar", "--json"]), 0)
            preview = json.loads(out.getvalue())
            self.assertTrue(preview["ok"])

            out.seek(0)
            out.truncate()
            self.assertEqual(ui.main(["safe-mode", "--json", "--aplicar"]), 0)
            applied = json.loads(out.getvalue())
            self.assertIn("applied", applied)
            self.assertEqual(applied["applied"], [])

    def test_recovery_cli_rejects_unknown_flags(self):
        with patch.dict(os.environ, self.env, clear=True):
            self.assertEqual(ui.main(["recuperar", "--automatico"]), 2)

    def test_recovery_cli_step_json_and_text_use_after_summary(self):
        import io
        before = recovery_snapshot(summary="old summary")
        after = recovery_snapshot(summary="updated summary")
        result = {"ok": True, "report": before, "after": after,
                  "applied": [{"action": "repair", "result": "fixed"}],
                  "skipped": [], "errors": []}
        with patch.dict(os.environ, self.env, clear=True), \
             patch.object(ui, "recover", return_value=result) as recover, \
             patch("sys.stdout", io.StringIO()) as out:
            self.assertEqual(ui.main(["recuperar", "--json", "--aplicar", "repair"]), 0)
            self.assertEqual(json.loads(out.getvalue()), result)
            self.assertEqual(recover.call_args.kwargs, {"apply": True, "step": "repair"})

            self.assertEqual(ui.main(["recuperar", "--json", "--aplicar", "profile"]), 0)
            self.assertEqual(recover.call_args.kwargs, {"apply": True, "step": "profile"})

            out.seek(0)
            out.truncate()
            self.assertEqual(ui.main(["recuperar", "--apply", "repair"]), 0)
            self.assertIn("updated summary", out.getvalue())
            self.assertNotIn("old summary", out.getvalue())
            self.assertEqual(recover.call_args.kwargs, {"apply": True, "step": "repair"})

    def test_profile_undo_is_only_called_by_explicit_valid_restore(self):
        import shell_profile
        state_dir = self.home / "profile-state" / "ananta" / "editor"
        state_dir.mkdir(parents=True)
        undo = state_dir / "profile-undo.json"
        env = dict(self.env, XDG_STATE_HOME=str(state_dir.parents[1]))
        key = next(iter(shell_profile.SHELL_UNDO_KEYS))
        undo.write_text(json.dumps({"version": 2, "shell": {
            key: {"before": {"present": False}, "after": "applied"},
        }}))
        report = ui.recovery_report(env)
        self.assertTrue(report["steps"]["profile"]["available"])
        with patch.object(shell_profile, "undo_profile", return_value={"ok": True}) as undo_profile:
            self.assertEqual(ui.restore_profile(env), {"ok": True})
        undo_profile.assert_called_once_with()

        undo.write_text('{"version":2}')
        malformed = ui.recovery_report(env)
        self.assertFalse(malformed["steps"]["profile"]["available"])
        with patch.object(ui, "restore_profile") as restore:
            result = ui.recover(env, apply=True, step="profile")
        self.assertFalse(result["ok"])
        self.assertEqual(result["applied"], [])
        restore.assert_not_called()
        with patch.object(shell_profile, "undo_profile") as undo_profile:
            with self.assertRaises(Conflict):
                ui.restore_profile(env)
        undo_profile.assert_not_called()

    def test_mangowc_recovery_finds_managed_config_under_home_config(self):
        import portable_config
        (self.src / "laboratorio/portable_session.py").write_text("fixture")
        xdg_config = self.home / "alternate-xdg-config"
        env = dict(self.env, XDG_CONFIG_HOME=str(xdg_config))
        ui.install("instalar", env, self.src, compositor="mangowc")
        with patch.object(portable_config, "_detect_theme_env", return_value={}):
            paths = portable_config.configure(env, "mangowc")
        mango_config = self.home / ".config/mango/config.conf"
        self.assertEqual(Path(paths[0]), mango_config)
        self.assertTrue(ui._portable_startup_managed(env, "mangowc", portable_config))
        mango_config.write_text(
            portable_config.MANGO_START + "\ninvalid mangowc config\n"
            + portable_config.MANGO_END + "\n"
        )

        report = ui.recovery_report(env)

        self.assertTrue(report["ok"], report["error"])
        self.assertIn("mangowc", report["state"]["portableRepairable"])
        self.assertTrue(report["steps"]["repair"]["available"])
        self.assertFalse((xdg_config / "mango/config.conf").exists())

    def test_recovery_apply_blocks_ananta_lab_pin(self):
        self.run_cmd()
        env = dict(self.env, ANANTA_LAB_PIN="test-pin")
        with patch.object(ui, "repair") as repair:
            result = ui.recover(env, apply=True)

        repair.assert_not_called()
        self.assertEqual(result["applied"], [])
        self.assertTrue(result["errors"])


class LauncherScriptTests(unittest.TestCase):
    def test_help_works_without_python_and_ubuntu_check_filters_old_candidates(self):
        launcher = ui.ROOT / "ananta-hyprland"
        help_res = subprocess.run(
            ["/usr/bin/env", "-i", "PATH=/usr/bin:/bin", "bash", str(launcher), "--help"],
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(help_res.returncode, 0, help_res.stderr)
        self.assertIn("update [--source D]", help_res.stdout)
        self.assertIn("start [--brightness]", help_res.stdout)
        self.assertIn("./install --lang en", help_res.stdout)
        self.assertIn("./instalar", help_res.stdout)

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

    def test_launcher_help_uses_system_language(self):
        for env, expected, flag in (
            ({"LANG": "pt_BR.UTF-8"}, "Ananta Shell para Hyprland", "--plano"),
            ({"LANG": "pt", "LC_ALL": "C.UTF-8"}, "Ananta Shell for Hyprland", "--plan"),
            ({"LANG": "en", "LANGUAGE": "pt:en"}, "Ananta Shell para Hyprland", "--plano"),
            ({"LC_MESSAGES": "pt-BR", "LANGUAGE": "en"}, "Ananta Shell para Hyprland", "--plano"),
            ({"LANGUAGE": "fr:pt"}, "Ananta Shell for Hyprland", "--plan"),
        ):
            with self.subTest(env=env):
                result = subprocess.run(["bash", str(ui.ROOT / "ananta-hyprland"), "--help"],
                                        capture_output=True, text=True, check=True, timeout=5,
                                        env={"PATH": "/usr/bin:/bin", **env})
                self.assertIn(expected, result.stdout)
                self.assertIn(flag, result.stdout)
                self.assertIn("atualizar", result.stdout)
                self.assertIn("update [--source D]", result.stdout)
                self.assertIn("start [--brightness]", result.stdout)
                self.assertIn("./install", result.stdout)

    def test_help_lists_all_canonical_commands_in_both_languages_without_python(self):
        canonical = ("help", "doctor", "install", "update", "rollback", "uninstall", "version",
                     "recover", "safe-mode", "recuperar", "modo-seguro",
                     "settings", "start", "check", "try", "status", "stop",
                     "enable", "disable", "--brightness", "./install")
        for lang, title in (("C.UTF-8", "Ananta Shell for Hyprland"),
                            ("pt_BR.UTF-8", "Ananta Shell para Hyprland")):
            for args in (["--help"], ["help"]):
                with self.subTest(lang=lang, args=args):
                    result = subprocess.run(
                        ["/usr/bin/env", "-i", "PATH=/usr/bin:/bin", f"LANG={lang}",
                         "bash", str(ui.ROOT / "ananta-hyprland"), *args],
                        capture_output=True, text=True, check=False, timeout=5,
                    )
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertEqual(result.stdout.splitlines()[0], title)
                    for name in canonical:
                        self.assertIn(name, result.stdout)
                    self.assertIn("recover [--json] [--apply <step>] | safe-mode", result.stdout)
                    self.assertIn("recuperar [--json] [--aplicar <passo>] | modo-seguro", result.stdout)
                    for removed in ("preview", "previa", "[legacy]", "[legado]",
                                    "--com-jay", "--with-jay"):
                        self.assertNotIn(removed, result.stdout)
                    self.assertNotIn("Python", result.stderr)

    def test_help_hides_removed_preview_and_jay_options(self):
        for lang in ("pt_BR.UTF-8", "C.UTF-8"):
            with self.subTest(lang=lang):
                result = subprocess.run(
                    ["/usr/bin/env", "-i", "PATH=/usr/bin:/bin", f"LANG={lang}",
                     "bash", str(ui.ROOT / "ananta-hyprland"), "--help"],
                    capture_output=True, text=True, check=False, timeout=5,
                )
                self.assertEqual(result.returncode, 0, result.stderr)
                lower = result.stdout.lower()
                for removed in ("preview", "prévia", "previa", "[legacy]", "[legado]",
                                "--com-jay", "--with-jay"):
                    self.assertNotIn(removed, lower)

    def test_launcher_help_honors_language_flags_without_python(self):
        for lang, args, expected in (
            ("pt_BR.UTF-8", ["--help", "--lang", "en"], "Ananta Shell for Hyprland"),
            ("C.UTF-8", ["ajuda", "--idioma", "pt"], "Ananta Shell para Hyprland"),
            ("C.UTF-8", ["-h", "--lang=pt-BR"], "Ananta Shell para Hyprland"),
            ("pt_BR.UTF-8", ["--help", "--idioma=en", "--lang=auto"], "Ananta Shell para Hyprland"),
            ("C.UTF-8", ["help", "--lang", "pt"], "Ananta Shell para Hyprland"),
            ("pt_BR.UTF-8", ["help", "--idioma", "en"], "Ananta Shell for Hyprland"),
        ):
            with self.subTest(args=args):
                code, out = self.launcher(args, lang=lang)
                self.assertEqual(code, 0)
                self.assertEqual(out.splitlines()[0], expected)
                self.assertIn("./install", out)
                self.assertIn("doctor", out)
                self.assertNotIn("mock sudo", out)

    def launcher(self, args, *, lang="C.UTF-8", answer=None, distro="arch", python=False):
        """Run the entry point with a disposable os-release, no real Python or sudo."""
        source = (ui.ROOT / "ananta-hyprland").read_text()
        marker = '\ncase "${1:-}" in\n    --help|-h|ajuda|help|"")'
        self.assertIn(marker, source)
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            release = directory / "os-release"
            release.write_text(f'ID={distro}\n')
            fake = directory / "python"
            fake.write_text('#!/bin/sh\nprintf "%s\\n" "$@"\n')
            fake.chmod(0o700)
            hooks = """
_find_python() { [[ -n "$TEST_PY" ]] || return 1; python_bin=$TEST_PY; }
sudo() { printf 'mock sudo %s\\n' "$*"; }
_ubuntu_python_supported() { return 1; }
"""
            code = source.replace("/etc/os-release", '"$TEST_OS"').replace(marker, hooks + marker, 1)
            cmd = ["bash", "-c", code, str(directory / "ananta-hyprland"), *args]
            env = {"LANG": lang, "PATH": "/usr/bin:/bin", "TEST_OS": str(release),
                   "TEST_PY": str(fake) if python else ""}
            if answer is None:
                result = subprocess.run(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                        stderr=subprocess.STDOUT, env=env, text=True, timeout=5)
                return result.returncode, result.stdout
            try:
                master, slave = os.openpty()
            except FileNotFoundError:
                self.skipTest("requires /dev/pts")
            try:
                # The bootstrap reads one answer and emits only a few lines.
                os.write(master, (answer + "\n").encode())
                result = subprocess.run(cmd, stdin=slave, stdout=slave, stderr=slave, env=env, timeout=5)
                os.set_blocking(master, False)
                return result.returncode, os.read(master, 8192).decode()
            finally:
                os.close(master)
                os.close(slave)

    def test_missing_python_language_and_precedence(self):
        for command in ("instalar", "install"):
            for lang, args, expected in (
                ("pt_BR.UTF-8", ["--plan", "--lang", "en"], "Install Python"),
                ("pt", ["--idioma=en_US.UTF-8"], "Install Python"),
                ("C.UTF-8", ["--lang=pt-BR"], "Instale o Python"),
                ("C.UTF-8", ["--lang=pt", "--lang=auto"], "Install Python"),
                ("pt_BR.UTF-8", ["--lang", "en", "--idioma", "auto"], "Instale o Python"),
            ):
                with self.subTest(command=command, lang=lang, args=args):
                    code, out = self.launcher([command, *args], lang=lang)
                    self.assertEqual(code, 1)
                    self.assertIn(expected, out)
                    self.assertNotIn("mock sudo", out)
        for lang, msg in (("pt", "anterior a 3.11"), ("en", "older than 3.11")):
            for command in ("instalar", "install"):
                code, out = self.launcher([command, "--lang", lang], distro="ubuntu")
                self.assertEqual(code, 1)
                self.assertIn(msg, out)
                self.assertNotIn("mock sudo", out)
        for command in ("atualizar", "update"):
            for lang, expected in (("pt_BR.UTF-8", "Instale o Python"), ("C.UTF-8", "Install Python")):
                code, out = self.launcher([command, "--plan", "--lang", "en" if "C." in lang else "pt"], lang=lang)
                self.assertEqual(code, 1)
                self.assertIn(expected, out)
                self.assertNotIn("mock sudo", out)

    def test_prompt_accepts_only_localized_confirmation(self):
        for command in ("instalar", "install"):
            for lang, prompt, answer, accepted in (
                ("en", "[y/N]", "Y", True), ("pt_BR.UTF-8", "[s/N]", "s", True),
                ("en", "[y/N]", "s", False), ("pt", "[s/N]", "y", False),
                ("en", "[y/N]", "", False), ("pt", "[s/N]", "n", False),
            ):
                code, out = self.launcher([command, "--lang", lang], answer=answer)
                with self.subTest(command=command, lang=lang, answer=answer):
                    self.assertIn(prompt, out)
                    self.assertEqual("mock sudo -- pacman -S --needed python" in out, accepted)
                    self.assertEqual(code, 1)  # The fake Python is still absent.

    def test_dry_run_and_bad_flags_never_prompt_or_install_python(self):
        for command in ("instalar", "install"):
            for args in (["--lang", "pt", "--plan"], ["--plano"], ["--help"], ["--json"], ["--nix"],
                         ["--yes"], ["--local"], ["--source", "/tmp/test"], ["--lang"],
                         ["--lang=fr"], ["--idioma="], ["--lang=en-garbage"], ["--lang=pt-"],
                         ["--lang", "pt", "--unknown"]):
                code, out = self.launcher([command, *args], answer="y")
                with self.subTest(command=command, args=args):
                    self.assertEqual(code, 1)
                    self.assertNotIn("mock sudo", out)
                    self.assertNotIn("/N]", out)
        for args in (["atualizar", "--lang", "pt"], ["update", "--lang", "pt"],
                     ["instalar", "--lang=pt-çé"], ["install", "--lang=pt-çé"]):
            code, out = self.launcher(args, answer="s", lang="pt_BR.UTF-8")
            self.assertEqual(code, 1)
            self.assertNotIn("mock sudo", out)
            self.assertNotIn("/N]", out)

    def test_installer_arguments_reach_python_intact(self):
        for command in ("instalar", "atualizar", "install", "update"):
            args = [command, "--idioma=en-US", "--source", "/tmp/source with spaces", "--plan"]
            code, out = self.launcher(args, python=True)
            self.assertEqual(code, 0)
            flags, script, *forwarded = out.splitlines()
            self.assertEqual(flags, "-ISB")
            self.assertTrue(script.endswith("/laboratorio/installer.py"))
            self.assertEqual(forwarded, args)

    def test_canonical_commands_map_to_their_modules_and_flags_are_preserved(self):
        cases = [
            (["doctor", "--json"], "dependencies.py", ["--json"]),
            (["diagnostico", "--json"], "dependencies.py", ["--json"]),
            (["install", "--source", "/tmp/source with spaces", "--plan"],
             "installer.py", ["install", "--source", "/tmp/source with spaces", "--plan"]),
            (["update", "--source", "/tmp/source with spaces", "--plan"],
             "installer.py", ["update", "--source", "/tmp/source with spaces", "--plan"]),
            (["rollback"], "user_install.py", ["reverter"]),
            (["uninstall", "--extra", "a b"], "user_install.py", ["remover", "--extra", "a b"]),
            (["version"], "user_install.py", ["versao"]),
            (["repair"], "user_install.py", ["reparar"]),
            (["recover", "--json"], "user_install.py", ["recuperar", "--json"]),
            (["safe-mode", "--aplicar"], "user_install.py", ["recuperar", "--aplicar"]),
            (["modo-seguro", "--json"], "user_install.py", ["modo-seguro", "--json"]),
            (["recuperar", "--aplicar"], "user_install.py", ["recuperar", "--aplicar"]),
            (["reparar"], "user_install.py", ["reparar"]),
            (["reverter"], "user_install.py", ["reverter"]),
            (["remover"], "user_install.py", ["remover"]),
            (["versao"], "user_install.py", ["versao"]),
            (["settings"], "session.py", []),
            (["personalizar"], "session.py", []),
            (["start"], "daily_session.py", ["servir"]),
            (["start", "--brightness"], "daily_session.py", ["servir", "--brilho"]),
            (["servir", "--brightness"], "daily_session.py", ["servir", "--brilho"]),
            (["try", "--brightness"], "daily_session.py", ["testar", "--brilho"]),
            (["testar", "--brightness"], "daily_session.py", ["testar", "--brilho"]),
            (["check"], "daily_session.py", ["verificar"]),
            (["verificar"], "daily_session.py", ["verificar"]),
            (["status"], "daily_session.py", ["estado"]),
            (["estado"], "daily_session.py", ["estado"]),
            (["stop"], "daily_session.py", ["voltar"]),
            (["voltar"], "daily_session.py", ["voltar"]),
            (["enable"], "daily_session.py", ["fixar"]),
            (["fixar"], "daily_session.py", ["fixar"]),
            (["disable"], "daily_session.py", ["desfazer"]),
            (["desfazer"], "daily_session.py", ["desfazer"]),
            (["_session", "--brilho"], "daily_session.py", ["_session", "--brilho"]),
            (["_login", "--brilho"], "daily_session.py", ["_login", "--brilho"]),
            (["_watch", "--brilho"], "daily_session.py", ["_watch", "--brilho"]),
        ]
        for args, script_name, forwarded in cases:
            with self.subTest(args=args):
                code, out = self.launcher(args, python=True)
                self.assertEqual(code, 0, out)
                flags, script, *rest = out.splitlines()
                self.assertEqual(flags, "-ISB")
                self.assertTrue(script.endswith("/laboratorio/" + script_name), script)
                self.assertEqual(rest, forwarded)

    def test_editor_commands_reject_extra_arguments(self):
        for command in ("settings", "personalizar"):
            with self.subTest(command=command):
                code, out = self.launcher([command, "--extra"], python=True)
                self.assertEqual(code, 2)
                self.assertEqual(out, "")

    def test_root_install_scripts_delegate_without_python_or_sudo(self):
        for script, expected in (("install", "install"), ("instalar", "instalar")):
            with self.subTest(script=script), tempfile.TemporaryDirectory() as tmp:
                directory = Path(tmp)
                entry = directory / script
                shutil.copy2(ui.ROOT / script, entry)
                self.assertTrue(os.access(ui.ROOT / script, os.X_OK))
                fake = directory / "ananta-hyprland"
                fake.write_text('#!/bin/sh\nfor arg in "$@"; do printf "[%s]\\n" "$arg"; done\n')
                fake.chmod(0o755)
                result = subprocess.run(
                    [str(entry), "--plan", "--source", "/tmp/source with spaces"],
                    capture_output=True, text=True, check=False, timeout=5,
                    env={"PATH": "/usr/bin:/bin"},
                )
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stdout.splitlines(), [
                    f"[{expected}]", "[--plan]", "[--source]", "[/tmp/source with spaces]"])

    def test_open_script_preserves_arguments_for_session_parser(self):
        self.assertTrue(os.access(ui.ROOT / "open.sh", os.X_OK))
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            (directory / "laboratorio").mkdir()
            shutil.copy2(ui.ROOT / "open.sh", directory / "open.sh")
            (directory / "laboratorio/session.py").write_text(
                "import sys\nsys.stdout.write(chr(10).join(sys.argv[1:]))\n", encoding="utf-8")
            for args, expected in (
                ([], []),
                (["--hyprland", "--other", "a b"], ["--hyprland", "--other", "a b"]),
                (["--export", "Destino", "--sem-imagens"],
                 ["--export", "Destino", "--sem-imagens"]),
                (["--exportar", "Destino", "--arquivo", "a b"],
                 ["--exportar", "Destino", "--arquivo", "a b"]),
            ):
                with self.subTest(args=args):
                    result = subprocess.run(
                        [str(directory / "open.sh"), *args],
                        capture_output=True, text=True, check=False, timeout=5,
                        env={"PATH": "/usr/bin:/bin"},
                    )
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertEqual(result.stdout.splitlines(), expected)
