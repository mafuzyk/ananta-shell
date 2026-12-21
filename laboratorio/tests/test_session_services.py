"""Fail-safe desktop session bootstrap tests without touching the real session."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import daily_install
import session_services as services


class SessionServicesTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.home = self.base / "home"
        self.home.mkdir(mode=0o700)
        self.env = {"HOME": str(self.home), "XDG_RUNTIME_DIR": str(self.base / "run")}
        self.env["XDG_RUNTIME_DIR"] = str(self.base / "run")
        (self.base / "run").mkdir(mode=0o700)

    def trusted_exe(self, name="tool"):
        path = self.base / name
        path.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        path.chmod(0o755)
        return path

    def bus_env(self, **extra):
        env = dict(self.env, DBUS_SESSION_BUS_ADDRESS="unix:path=/tmp/bus")
        env.update(extra)
        return env

    def test_session_services_pref_path_and_enabled_defaults(self):
        self.assertIsNone(services.session_services_pref_path({}))
        self.assertIsNone(services.session_services_pref_path({"HOME": ""}))
        path = services.session_services_pref_path(self.env)
        self.assertEqual(path, self.home / ".local/state/ananta/session-services.json")
        custom = self.base / "custom-state"
        custom_env = {**self.env, "XDG_STATE_HOME": str(custom)}
        self.assertEqual(
            services.session_services_pref_path(custom_env),
            custom / "ananta/session-services.json",
        )
        self.assertTrue(services.session_services_enabled(self.env))
        self.assertTrue(services.session_services_enabled({}))
        self.assertFalse(path.parent.exists())

    def test_session_services_enabled_parses_safe_preference_file(self):
        path = services.session_services_pref_path(self.env)
        path.parent.mkdir(parents=True, mode=0o700)
        path.write_text('{"enabled": false}\n', encoding="utf-8")
        path.chmod(0o600)
        self.assertFalse(services.session_services_enabled(self.env))
        path.write_text('{"enabled": true}\n', encoding="utf-8")
        self.assertTrue(services.session_services_enabled(self.env))
        path.write_text("{}\n", encoding="utf-8")
        self.assertTrue(services.session_services_enabled(self.env))
        path.write_text("[1]\n", encoding="utf-8")
        self.assertTrue(services.session_services_enabled(self.env))
        path.write_text("not json", encoding="utf-8")
        self.assertTrue(services.session_services_enabled(self.env))
        path.write_bytes(b'{"enabled": false}\x00')
        self.assertTrue(services.session_services_enabled(self.env))
        path.write_text('{"enabled": false}\n', encoding="utf-8")
        path.chmod(0o660)
        self.assertTrue(services.session_services_enabled(self.env))
        path.chmod(0o600)
        path.write_bytes(b'{"enabled": false}' + b" " * 5000)
        self.assertTrue(services.session_services_enabled(self.env))
        path.unlink()
        other = self.base / "other.json"
        other.write_text('{"enabled": false}\n', encoding="utf-8")
        path.symlink_to(other)
        self.assertTrue(services.session_services_enabled(self.env))

    def test_set_session_services_enabled_writes_private_preference(self):
        path = services.set_session_services_enabled(self.env, False)
        self.assertEqual(path, self.home / ".local/state/ananta/session-services.json")
        self.assertEqual(path.read_bytes(), b'{\n  "enabled": false\n}\n')
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        self.assertEqual(path.parent.stat().st_mode & 0o777, 0o700)
        self.assertFalse(services.session_services_enabled(self.env))
        services.set_session_services_enabled(self.env, True)
        self.assertEqual(path.read_bytes(), b'{\n  "enabled": true\n}\n')
        self.assertTrue(services.session_services_enabled(self.env))
        path.unlink()
        other = self.base / "target.json"
        other.write_text("{}", encoding="utf-8")
        path.symlink_to(other)
        with self.assertRaises(daily_install.Conflict):
            services.set_session_services_enabled(self.env, False)
        self.assertTrue(path.is_symlink())

    def test_bootstrap_skips_optional_session_services_when_disabled(self):
        services.set_session_services_enabled(self.env, False)
        env = self.bus_env()
        with patch.object(services, "sync_session_env", return_value=True) as sync, \
             patch.object(services, "ensure_portal_config") as portal, \
             patch.object(services, "ensure_user_dirs", return_value=True) as dirs, \
             patch.object(services, "start_kwallet") as kwallet, \
             patch.object(services, "start_polkit_agent") as polkit:
            result = services.bootstrap_desktop_services(env)
        self.assertEqual(
            result,
            {
                "session_env": "True",
                "portal": "",
                "user_dirs": "True",
                "kwallet": "",
                "polkit": "",
            },
        )
        sync.assert_called_once_with(env)
        dirs.assert_called_once_with(env)
        portal.assert_not_called()
        kwallet.assert_not_called()
        polkit.assert_not_called()

    def test_trusted_system_exec_checks_ownership_mode_and_type(self):
        exe = self.trusted_exe()
        self.assertEqual(
            services._trusted_system_exec(str(exe), trusted_uid=os.getuid()), str(exe)
        )
        self.assertEqual(
            services._trusted_system_exec(str(exe), trusted_uid=os.getuid() + 1), ""
        )
        self.assertEqual(services._trusted_system_exec("relative/tool"), "")
        self.assertEqual(services._trusted_system_exec(""), "")
        self.assertEqual(services._trusted_system_exec(str(exe) + "\0x"), "")

        link = self.base / "link"
        link.symlink_to(exe)
        self.assertEqual(
            services._trusted_system_exec(str(link), trusted_uid=os.getuid()), ""
        )

        writable = self.trusted_exe("writable")
        writable.chmod(0o775)
        self.assertEqual(
            services._trusted_system_exec(str(writable), trusted_uid=os.getuid()), ""
        )

        noexec = self.trusted_exe("noexec")
        noexec.chmod(0o644)
        self.assertEqual(
            services._trusted_system_exec(str(noexec), trusted_uid=os.getuid()), ""
        )

        directory = self.base / "dir"
        directory.mkdir(mode=0o755)
        self.assertEqual(
            services._trusted_system_exec(str(directory), trusted_uid=os.getuid()), ""
        )

    def test_has_session_bus_address_or_runtime_socket(self):
        self.assertFalse(services.has_session_bus({}))
        self.assertTrue(services.has_session_bus({"DBUS_SESSION_BUS_ADDRESS": "unix:path=/x"}))
        runtime = self.base / "runtime"
        runtime.mkdir(mode=0o700)
        env = {"XDG_RUNTIME_DIR": str(runtime)}
        self.assertFalse(services.has_session_bus(env))
        (runtime / "bus").write_text("", encoding="utf-8")
        self.assertTrue(services.has_session_bus(env))

    def test_bootstrap_skips_guest_nested_and_explicit_wayland_socket(self):
        with patch.object(services, "sync_session_env") as sync, \
             patch.object(services, "ensure_portal_config") as portal, \
             patch.object(services, "ensure_user_dirs") as dirs, \
             patch.object(services, "start_kwallet") as kwallet, \
             patch.object(services, "start_polkit_agent") as polkit:
            for key in ("ANANTA_GUEST", "MAFU_NESTED", "WAYLAND_SOCKET"):
                with self.subTest(key=key):
                    env = {"DBUS_SESSION_BUS_ADDRESS": "unix:path=/tmp/bus", key: "1"}
                    self.assertEqual(services.bootstrap_desktop_services(env), {})
            sync.assert_not_called()
            portal.assert_not_called()
            dirs.assert_not_called()
            kwallet.assert_not_called()
            polkit.assert_not_called()

    def test_bootstrap_skips_without_session_bus(self):
        with patch.object(services, "sync_session_env") as sync, \
             patch.object(services, "ensure_portal_config") as portal:
            self.assertEqual(services.bootstrap_desktop_services(self.env), {})
            self.assertEqual(
                services.bootstrap_desktop_services(
                    {"HOME": str(self.home), "XDG_RUNTIME_DIR": str(self.base / "missing")}
                ),
                {},
            )
            sync.assert_not_called()
            portal.assert_not_called()

    def test_bootstrap_runs_every_service_on_its_own(self):
        env = self.bus_env()
        with patch.object(services, "sync_session_env", return_value=True), \
             patch.object(services, "ensure_portal_config",
                          return_value=Path("/x/hyprland-portals.conf")), \
             patch.object(services, "ensure_user_dirs", return_value=True), \
             patch.object(services, "start_kwallet",
                          return_value="systemd:plasma-kwallet-pam.service"), \
             patch.object(services, "start_polkit_agent", return_value="already-running"):
            result = services.bootstrap_desktop_services(env)
        self.assertEqual(
            result,
            {
                "session_env": "True",
                "portal": "/x/hyprland-portals.conf",
                "user_dirs": "True",
                "kwallet": "systemd:plasma-kwallet-pam.service",
                "polkit": "already-running",
            },
        )

    def test_bootstrap_isolates_each_failure(self):
        env = self.bus_env()
        errors = (
            OSError("disk"),
            ValueError("bad"),
            subprocess.SubprocessError("timeout"),
            daily_install.Conflict("unsafe"),
        )
        for error in errors:
            with self.subTest(error=type(error).__name__), \
                 patch.object(services, "sync_session_env", return_value=True), \
                 patch.object(services, "ensure_portal_config", side_effect=error), \
                 patch.object(services, "ensure_user_dirs", return_value=True), \
                 patch.object(services, "start_kwallet", return_value="wallet"), \
                 patch.object(services, "start_polkit_agent", return_value="polkit"):
                result = services.bootstrap_desktop_services(env)
            self.assertEqual(result["portal"], "")
            self.assertEqual(result["session_env"], "True")
            self.assertEqual(result["user_dirs"], "True")
            self.assertEqual(result["kwallet"], "wallet")
            self.assertEqual(result["polkit"], "polkit")

        with patch.object(services, "sync_session_env", side_effect=OSError("a")), \
             patch.object(services, "ensure_portal_config", side_effect=ValueError("b")), \
             patch.object(services, "ensure_user_dirs", side_effect=OSError("c")), \
             patch.object(services, "start_kwallet", side_effect=OSError("d")), \
             patch.object(services, "start_polkit_agent", side_effect=OSError("e")):
            result = services.bootstrap_desktop_services(env)
        self.assertEqual(
            result,
            {"session_env": "", "portal": "", "user_dirs": "", "kwallet": "", "polkit": ""},
        )

    def test_ensure_portal_config_respects_system_file_and_preserves_existing(self):
        system = self.base / "system-portals"
        system.mkdir(mode=0o700)
        (system / "hyprland-portals.conf").write_text("system\n", encoding="utf-8")
        self.assertIsNone(
            services.ensure_portal_config(self.env, system_dirs=(system,))
        )
        self.assertFalse((self.home / ".config").exists())

        missing = self.base / "no-portals"
        target = self.home / ".config/xdg-desktop-portal/hyprland-portals.conf"
        result = services.ensure_portal_config(self.env, system_dirs=(missing,))
        self.assertEqual(result, target)
        self.assertEqual(
            target.read_bytes(), b"[preferred]\ndefault=hyprland;gtk\n"
        )
        self.assertEqual(target.stat().st_mode & 0o777, 0o644)
        self.assertEqual(target.parent.stat().st_mode & 0o777, 0o700)

        target.write_bytes(b"custom\n")
        self.assertIsNone(
            services.ensure_portal_config(self.env, system_dirs=(missing,))
        )
        self.assertEqual(target.read_bytes(), b"custom\n")

        self.assertIsNone(
            services.ensure_portal_config({}, system_dirs=(missing,))
        )
        self.assertIsNone(
            services.ensure_portal_config(
                {"HOME": str(self.base / "absent")}, system_dirs=(missing,)
            )
        )

    def test_ensure_user_dirs_runs_only_when_file_missing(self):
        self.assertFalse(services.ensure_user_dirs({}))
        with patch.object(services.binaries, "resolve") as resolve:
            config = self.home / ".config"
            config.mkdir(mode=0o700)
            (config / "user-dirs.dirs").write_text("XDG_DESKTOP_DIR=\"$HOME/Desktop\"\n")
            self.assertFalse(services.ensure_user_dirs(self.env))
            resolve.assert_not_called()

        (self.home / ".config/user-dirs.dirs").unlink()
        with patch.object(services.binaries, "resolve", return_value=None) as resolve:
            self.assertFalse(services.ensure_user_dirs(self.env))
            resolve.assert_called_once_with("xdg-user-dirs-update")

        with patch.object(services.binaries, "resolve", return_value="/usr/bin/xdg-user-dirs-update"), \
             patch.object(services.subprocess, "run", return_value=Mock(returncode=0)) as run:
            self.assertTrue(services.ensure_user_dirs(self.env))
        self.assertEqual(run.call_args.args[0], ["/usr/bin/xdg-user-dirs-update"])
        self.assertEqual(run.call_args.kwargs["timeout"], 4)
        self.assertEqual(run.call_args.kwargs["env"], self.env)
        self.assertIs(run.call_args.kwargs["stdin"], subprocess.DEVNULL)

        with patch.object(services.binaries, "resolve", return_value="/usr/bin/xdg-user-dirs-update"), \
             patch.object(services.subprocess, "run", return_value=Mock(returncode=1)):
            self.assertFalse(services.ensure_user_dirs(self.env))

        with patch.object(services.binaries, "resolve", return_value="/usr/bin/xdg-user-dirs-update"), \
             patch.object(services.subprocess, "run",
                          side_effect=subprocess.TimeoutExpired("x", 4)):
            self.assertFalse(services.ensure_user_dirs(self.env))

    def test_sync_session_env_exports_only_present_variables(self):
        env = {
            "HOME": str(self.home),
            "WAYLAND_DISPLAY": "wayland-1",
            "PAM_KWALLET5_LOGIN": "1",
            "UNRELATED": "x",
        }
        with patch.object(services.binaries, "resolve", return_value=None) as resolve:
            self.assertFalse(services.sync_session_env(env))
            resolve.assert_called_once_with("dbus-update-activation-environment")
        with patch.object(services.binaries, "resolve", return_value="/usr/bin/dbus-update-activation-environment"), \
             patch.object(services.subprocess, "run", return_value=Mock(returncode=0)) as run:
            self.assertTrue(services.sync_session_env(env))
        self.assertEqual(
            run.call_args.args[0],
            ["/usr/bin/dbus-update-activation-environment", "--systemd",
             "WAYLAND_DISPLAY", "PAM_KWALLET5_LOGIN"],
        )
        self.assertEqual(run.call_args.kwargs["timeout"], 3)
        self.assertEqual(run.call_args.kwargs["env"], env)

        with patch.object(services.binaries, "resolve", return_value="/usr/bin/dbus-update-activation-environment"), \
             patch.object(services.subprocess, "run") as run:
            self.assertFalse(services.sync_session_env({"HOME": str(self.home)}))
            run.assert_not_called()

        with patch.object(services.binaries, "resolve", return_value="/usr/bin/dbus-update-activation-environment"), \
             patch.object(services.subprocess, "run", return_value=Mock(returncode=1)):
            self.assertFalse(services.sync_session_env(env))

    def test_start_kwallet_prefers_systemd_then_trusted_init(self):
        env = self.bus_env(PAM_KWALLET5_LOGIN="1")
        with patch.object(services, "_start_systemd_unit", return_value=True) as unit, \
             patch.object(services.subprocess, "Popen") as popen:
            self.assertEqual(
                services.start_kwallet(env, trusted_uid=os.getuid()),
                "systemd:plasma-kwallet-pam.service",
            )
            unit.assert_called_once_with(env, "plasma-kwallet-pam.service")
            popen.assert_not_called()

        exe = self.trusted_exe("pam_kwallet_init")
        with patch.object(services, "_start_systemd_unit", return_value=False), \
             patch.object(services.subprocess, "Popen") as popen:
            self.assertEqual(
                services.start_kwallet(
                    self.bus_env(), init_paths=(str(exe),), trusted_uid=os.getuid()
                ),
                "",
            )
            popen.assert_not_called()

        untrusted = self.base / "untrusted-init"
        untrusted.write_text("#!/bin/sh\n", encoding="utf-8")
        untrusted.chmod(0o775)
        with patch.object(services, "_start_systemd_unit", return_value=False), \
             patch.object(services.subprocess, "Popen") as popen:
            self.assertEqual(
                services.start_kwallet(
                    env,
                    init_paths=(str(untrusted), str(exe)),
                    trusted_uid=os.getuid(),
                ),
                str(exe),
            )
            popen.assert_called_once()
        self.assertEqual(popen.call_args.args[0], [str(exe)])
        self.assertTrue(popen.call_args.kwargs["start_new_session"])
        self.assertEqual(popen.call_args.kwargs["env"], env)

        with patch.object(services, "_start_systemd_unit", return_value=False), \
             patch.object(services.subprocess, "Popen") as popen:
            self.assertEqual(
                services.start_kwallet(
                    env, init_paths=(str(untrusted),), trusted_uid=os.getuid()
                ),
                "",
            )
            popen.assert_not_called()

    def test_polkit_running_detects_systemd_and_proc_comm(self):
        with patch.object(services.binaries, "resolve", return_value="/usr/bin/systemctl"), \
             patch.object(services.subprocess, "run", return_value=Mock(returncode=0)) as run:
            self.assertTrue(services._polkit_running(self.env, proc_root=self.base / "empty"))
        self.assertEqual(
            run.call_args.args[0],
            ["/usr/bin/systemctl", "--user", "is-active", "--quiet",
             "plasma-polkit-agent.service"],
        )

        proc = self.base / "proc"
        proc.mkdir(mode=0o700)
        (proc / "notapid").mkdir()
        other = proc / "456"
        other.mkdir()
        (other / "comm").write_text("bash\n", encoding="utf-8")
        with patch.object(services.binaries, "resolve", return_value=None):
            self.assertFalse(services._polkit_running(self.env, proc_root=proc))
            agent = proc / "123"
            agent.mkdir()
            (agent / "comm").write_text("hyprpolkitagent\n", encoding="utf-8")
            self.assertTrue(services._polkit_running(self.env, proc_root=proc))
            (agent / "comm").write_text("polkit-kde-auth\n", encoding="utf-8")
            self.assertTrue(services._polkit_running(self.env, proc_root=proc))
            self.assertFalse(services._polkit_running(self.env, proc_root=self.base / "missing"))

    def test_start_polkit_agent_already_running_skips_launch(self):
        with patch.object(services, "_polkit_running", return_value=True), \
             patch.object(services, "_start_systemd_unit") as unit, \
             patch.object(services.subprocess, "Popen") as popen:
            self.assertEqual(
                services.start_polkit_agent(self.env, agent_paths=()),
                "already-running",
            )
            unit.assert_not_called()
            popen.assert_not_called()

    def test_start_polkit_agent_tries_systemd_units_in_order(self):
        attempted = []

        def start(env, unit):
            attempted.append(unit)
            return unit == "hyprpolkitagent.service"

        with patch.object(services, "_polkit_running", return_value=False), \
             patch.object(services, "_start_systemd_unit", side_effect=start), \
             patch.object(services.subprocess, "Popen") as popen:
            self.assertEqual(
                services.start_polkit_agent(self.env, agent_paths=()),
                "systemd:hyprpolkitagent.service",
            )
        self.assertEqual(attempted, ["plasma-polkit-agent.service", "hyprpolkitagent.service"])
        popen.assert_not_called()

    def test_start_polkit_agent_falls_back_to_first_trusted_agent(self):
        exe = self.trusted_exe("polkit-kde-authentication-agent-1")
        untrusted = self.base / "bad-agent"
        untrusted.write_text("#!/bin/sh\n", encoding="utf-8")
        untrusted.chmod(0o666)
        with patch.object(services, "_polkit_running", return_value=False), \
             patch.object(services, "_start_systemd_unit", return_value=False), \
             patch.object(services.subprocess, "Popen") as popen:
            self.assertEqual(
                services.start_polkit_agent(
                    self.env,
                    agent_paths=(str(untrusted), str(exe)),
                    proc_root=self.base / "empty",
                    trusted_uid=os.getuid(),
                ),
                str(exe),
            )
            popen.assert_called_once()
        self.assertEqual(popen.call_args.args[0], [str(exe)])
        self.assertTrue(popen.call_args.kwargs["start_new_session"])
        self.assertEqual(popen.call_args.kwargs["env"], self.env)

        with patch.object(services, "_polkit_running", return_value=False), \
             patch.object(services, "_start_systemd_unit", return_value=False), \
             patch.object(services.subprocess, "Popen") as popen:
            self.assertEqual(
                services.start_polkit_agent(
                    self.env,
                    agent_paths=(str(untrusted),),
                    proc_root=self.base / "empty",
                    trusted_uid=os.getuid(),
                ),
                "",
            )
            popen.assert_not_called()


if __name__ == "__main__":
    unittest.main()
