"""Session upgrade, logout and SDDM packaging checks, without a desktop or sudo."""
from __future__ import annotations

from configparser import ConfigParser
import copy
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

LAB = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(LAB))
sys.path.insert(0, str(LAB.parent / "sessao"))
import jay_config as cfg
import bindings
import session
import session_exit
import session_tools
import instalar


class SessionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        env = patch.dict(os.environ, {"HOME": self.temp.name, "XDG_STATE_HOME": self.temp.name,
                                    "PATH": "/usr/bin:/bin", "JAY_CONFIG_SCHEMA": str(LAB / "jay.json")},
                         clear=True)
        env.start()
        self.addCleanup(env.stop)

    def create(self):
        cfg.save_state("", cfg.NEW_REVISION, {})
        return cfg._parse(cfg.config_path().read_bytes())

    def test_primary_terminal_recovery_and_logout(self):
        profile = self.create()
        self.assertEqual(profile["shortcuts"]["logo-t"], "$mafu-terminal")
        self.assertEqual(profile["shortcuts"]["logo-Return"], "$mafu-term-alt")
        self.assertEqual(profile["shortcuts"]["ctrl-alt-Return"], "$mafu-recovery")
        self.assertEqual(profile["shortcuts"]["logo-shift-e"], "$mafu-logout")
        for name, key in (("terminal", "terminal"), ("term-alt", "terminal"), ("logout", "logout")):
            args = profile["actions"]["mafu-" + name]["exec"]["args"]
            self.assertEqual(args[-2:], ["acao", key])
        fallback = profile["actions"]["mafu-recovery"]["exec"]
        self.assertNotIn("tag", fallback)
        self.assertNotEqual(fallback["prog"], "qs")
        self.assertNotIn("quit", profile["shortcuts"].values())

    def test_update_rewrites_all_managed_routes_and_keeps_edits(self):
        old = self.root / "one/laboratorio"
        with patch.object(bindings, "HERE", old):
            doc = self.create()
            doc["actions"]["my-ipc"] = bindings.command("previous")
        doc["shortcuts"]["logo-F12"] = doc["shortcuts"].pop("logo-t")
        doc["shortcuts"].pop("ctrl-alt-Return")
        doc["actions"]["mafu-keep"] = bindings.inline({"type":"exec", "exec":{
            "tag":"mine", "prog":"qs", "args":["-p", str(old), "ipc", "call", "shell", "menu"]}})
        originals = [copy.deepcopy(doc["actions"][name]) for name in ("my-ipc", "mafu-keep")]
        session_tools._relocate(doc)
        self.assertEqual(bindings.launch_path(doc), str(LAB))
        self.assertEqual(doc["actions"]["mafu-terminal"]["exec"]["args"][1], str(LAB))
        shortcut = doc["modes"][bindings.MODE_MENU]["shortcuts"]["release-logo-Super_L"]
        self.assertEqual(shortcut[-1]["exec"]["args"][1], str(LAB))
        switch = doc["modes"][bindings.MODE_SWITCH]["complex-shortcuts"]
        self.assertEqual(switch["release-alt-Alt_L"]["action"]["exec"]["args"][1], str(LAB))
        self.assertEqual([doc["actions"][name] for name in ("my-ipc", "mafu-keep")], originals)
        session_tools._upgrade_keys(doc)
        self.assertNotIn("ctrl-alt-Return", doc["shortcuts"])
        self.assertNotIn("logo-t", doc["shortcuts"])
        self.assertEqual(doc["shortcuts"]["logo-F12"], "$mafu-terminal")
        previous = cfg._dump(doc)
        session_tools._relocate(doc)
        self.assertEqual(previous, cfg._dump(doc))

    def test_foreign_launch_path_preserved(self):
        doc = self.create()
        for foreign in ("custom", "another/laboratorio"):
            with self.subTest(foreign=foreign):
                doc["on-graphics-initialized"]["exec"]["args"][2] = str(self.root / foreign)
                if "/" in foreign:
                    doc["on-graphics-initialized"]["exec"]["prog"] = "another"
                previous = cfg._dump(doc)
                session_tools._relocate(doc)
                self.assertEqual(cfg._dump(doc), previous)

    def test_scratch_editor_keeps_ipc_on_running_version(self):
        pinned = self.root / "pin/laboratorio"
        with patch.object(bindings, "HERE", pinned):
            self.create()
        current = cfg.read_state("")
        cfg.save_state("", current["revision"], dict(current["values"], shell_terminal="logo-F12"))
        doc = cfg._parse(cfg.config_path().read_bytes())
        self.assertEqual(doc["actions"]["mafu-terminal"]["exec"]["args"][1], str(pinned))
        self.assertEqual(bindings.launch_path(doc), str(pinned))
        for name in ("next", "previous"):
            self.assertEqual(doc["actions"]["mafu-"+name][-1]["exec"]["args"][1], str(pinned))
        cfg.save_state("", cfg.read_state("")["revision"], dict(cfg.read_state("")["values"],
                       shell_next="F7", shell_previous="F8"))
        doc = cfg._parse(cfg.config_path().read_bytes())
        for name in ("next", "previous"):
            self.assertEqual(doc["actions"]["mafu-"+name]["exec"]["args"][1], str(pinned))

    def test_shortcuts_from_older_release_respect_existing_assignments(self):
        doc = self.create()
        for name in ("mafu-recovery", "mafu-logout"):
            doc["actions"].pop(name)
        doc["shortcuts"].pop("logo-shift-e")
        doc["shortcuts"]["ctrl-alt-Return"] = "focus-left"
        session_tools._upgrade_keys(doc)
        self.assertEqual(doc["shortcuts"]["ctrl-alt-Return"], "focus-left")
        self.assertEqual(doc["shortcuts"]["logo-shift-e"], "$mafu-logout")
        self.assertEqual(doc["actions"]["mafu-logout"]["exec"]["args"][-1], "logout")

    def test_never_launch_metal_inside_a_desktop(self):
        with (patch.object(sys, "argv", ["session.py", "--sessao"]),
              patch.object(session, "compositor", return_value="/bin/true"),
              patch.object(session.shutil, "which", return_value="/usr/bin/qs"),
              patch.object(os, "execvpe") as execute):
            for variable in ["DISPLAY", "WAYLAND_DISPLAY"]:
                with patch.dict(os.environ, {variable: "simulated"}):
                    with self.assertRaises(cfg.JayError):
                        session.main()
            execute.assert_not_called()
            self.assertFalse(cfg.config_path().exists())

    def test_session_command_uses_selected_build_and_per_user_config(self):
        with (patch.object(sys, "argv", ["session.py", "--sessao"]),
              patch.object(session, "compositor", return_value="/release/bin/jay"),
              patch.object(session.shutil, "which", return_value="/usr/bin/qs"),
              patch.object(session_tools, "prepare_session") as prepare,
              patch.object(os, "execvpe") as execute):
            with patch.dict(os.environ, {"DBUS_SESSION_BUS_ADDRESS": "unix:path=/test-only"}):
                session.main()
            prepare.assert_called_once_with(cfg.config_path().parent)
            program, argv, env = execute.call_args.args
            self.assertEqual(argv, ["/release/bin/jay", "--config-dir", str(cfg.config_path().parent),
                                    "run", "--backends", "metal"])
            self.assertEqual(program, env["MAFU_JAY"])
            self.assertEqual(env["XDG_CURRENT_DESKTOP"], "jay")
            self.assertEqual(env["ANANTA_SESSION_PID"], str(os.getpid()))
            self.assertEqual(env["PATH"].split(":")[0], "/release/bin")

    def test_launcher_uses_private_bus_only_if_needed(self):
        with (patch.object(sys, "argv", ["session.py", "--sessao"]),
              patch.object(session, "compositor", return_value="/usr/bin/true"),
              patch.object(session.shutil, "which", return_value="/usr/bin/qs"),
              patch.object(os, "execvpe", side_effect=SystemExit(0)) as execute):
            with self.assertRaises(SystemExit):
                session.main()
            self.assertEqual(execute.call_args.args[1][:2], ["dbus-run-session", "--"])
            self.assertEqual(execute.call_args.args[1][-1], "--sessao")
            self.assertFalse(cfg.config_path().exists())

    def test_entry_and_snapshot_ignore_developer_files(self):
        ini = ConfigParser(interpolation=None)
        ini.read(LAB.parent / "sessao/ananta-jay.desktop")
        row = ini["Desktop Entry"]
        self.assertEqual(row["Name"], "Ananta (Jay)")
        self.assertEqual(row["TryExec"], str(instalar.START))
        self.assertEqual(row["Exec"], str(instalar.START) + " --sessao")
        self.assertEqual(row["DesktopNames"].rstrip(";"), "jay")
        a, b = self.root / "a", self.root / "b"
        self.assertEqual(instalar.stage(a, Path("/bin/true")), instalar.stage(b, Path("/bin/true")))
        self.assertTrue((a / "laboratorio/shell.qml").is_file())
        self.assertFalse((a / "laboratorio/tests").exists())
        self.assertFalse(any(a.rglob("*.pyc")))
        self.assertFalse(any(p.is_symlink() for p in a.rglob("*")))
        self.assertTrue(os.access(a / "bin/jay", os.X_OK))
        self.assertEqual((a / "bin/jay").stat().st_mode & 0o022, 0)

    def session_env(self):
        display = self.root / "wayland-2.jay"
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.addCleanup(sock.close)
        sock.bind(str(display))
        return {"JAY_SHELL_SESSION": "1", "ANANTA_SESSION_PID": str(os.getpid()),
                "MAFU_JAY": "/usr/bin/true", "XDG_RUNTIME_DIR": str(self.root)}

    def test_logout_excludes_editor_preview_and_other_sessions(self):
        env = self.session_env()
        with patch.object(session_exit.subprocess, "run") as run:
            for extra in ({"MAFU_NESTED": "1"}, {"JAY_SHELL_SESSION": ""}, {"ANANTA_SESSION_PID": ""},
                          {"ANANTA_SESSION_PID": "0"}, {"XDG_RUNTIME_DIR": "relative"}):
                self.assertFalse(session_exit.leave(dict(env, **extra)))
            run.assert_not_called()
            run.return_value.stdout = b"1\n"
            self.assertFalse(session_exit.leave(env))
            self.assertEqual(run.call_count, 1)
            self.assertEqual(run.call_args.args[0][1], "pid")

    def test_logout_uses_only_matching_supervised_jay(self):
        env = self.session_env()
        with subprocess.Popen([sys.executable, "-c", "import sys;sys.stdin.read()"], stdin=subprocess.PIPE) as child:
            pid = str(child.pid).encode()
            with patch.object(session_exit.subprocess, "run") as run:
                run.return_value.stdout = pid + b"\n"
                run.return_value.returncode = 0
                self.assertTrue(session_exit.leave(env))
                self.assertEqual([c.args[0][-1] for c in run.call_args_list], ["pid", "quit"])
                self.assertEqual(run.call_args.kwargs["env"]["WAYLAND_DISPLAY"], "wayland-2")
            child.stdin.close()

    def test_hyprland_daily_logout_requires_verified_attached_session(self):
        base = {
            "ANANTA_DAILY": "1",
            "ANANTA_SESSION_BACKEND": "hyprland",
            "ANANTA_SESSION_ROLE": "attached",
            "ANANTA_DESKTOP": "1",
        }
        from unittest.mock import MagicMock
        import adapters.hyprland.settings as hypr_settings
        with patch.object(hypr_settings, "Connection") as conn_cls:
            for extra in ({"MAFU_NESTED": "1"}, {"WAYLAND_SOCKET": "3"}, {"JAY_SHELL_SESSION": "1"},
                          {"ANANTA_SESSION_ROLE": "lab"}, {"ANANTA_DESKTOP": "0"}):
                self.assertFalse(session_exit.leave(dict(base, **extra)))
            conn_cls.assert_not_called()
            peer = MagicMock()
            peer.query.return_value = {"configProvider": "lua"}
            peer.call.return_value = "ok"
            conn_cls.return_value = peer
            self.assertTrue(session_exit.leave(base))
            peer.query.assert_called_once_with("status")
            peer.call.assert_called_once_with("/dispatch hl.dsp.exit()")
            peer.call.reset_mock()
            peer.call.side_effect = ConnectionResetError()
            self.assertTrue(session_exit.leave(base))
            peer.call.assert_called_once_with("/dispatch hl.dsp.exit()")

    def test_logout_never_retries_a_rejected_dispatch_or_guesses_the_provider(self):
        base = dict(ANANTA_DAILY="1", ANANTA_SESSION_BACKEND="hyprland",
                    ANANTA_SESSION_ROLE="attached", ANANTA_DESKTOP="1")
        import adapters.hyprland.settings as hypr_settings
        with patch.object(hypr_settings, "Connection") as connection:
            peer = connection.return_value
            for provider, command in (("lua", "/dispatch hl.dsp.exit()"),
                                      ("hyprlang", "/dispatch exit")):
                peer.query.return_value = {"configProvider": provider}
                peer.call.return_value = "error: invalid dispatcher"
                self.assertFalse(session_exit.leave(base))
                peer.call.assert_called_once_with(command)
                peer.call.reset_mock()
            for invalid in (None, [], {"configProvider": "unknown"}):
                peer.query.return_value = invalid
                self.assertFalse(session_exit.leave(base))
                peer.call.assert_not_called()
            peer.query.side_effect = ConnectionResetError()
            self.assertFalse(session_exit.leave(base))
            peer.call.assert_not_called()


    def test_session_injects_resolved_ananta_binaries(self):
        with (patch.object(sys, "argv", ["session.py"]),
              patch.object(session.binaries, "resolve", side_effect=lambda name, **_: f"/run/current-system/sw/bin/{name}"),
              patch.object(session.binaries, "resolve_env_map", return_value={
                  "ANANTA_PYTHON": sys.executable,
                  "ANANTA_QS": "/run/current-system/sw/bin/qs",
              }),
              patch.object(os, "execvpe", side_effect=SystemExit(0)) as execute):
            with self.assertRaises(SystemExit):
                session.main()
        program, argv, env = execute.call_args.args
        self.assertEqual(program, "/run/current-system/sw/bin/qs")
        self.assertEqual(argv[0], "/run/current-system/sw/bin/qs")
        self.assertEqual(env["ANANTA_PYTHON"], sys.executable)
        self.assertEqual(env["ANANTA_QS"], "/run/current-system/sw/bin/qs")


if __name__ == "__main__":
    unittest.main()
