"""Local tests only. No login, desktop, IPC or service is contacted."""
from pathlib import Path
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch, call

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import ananta_state
import daily_session as daily


SYNTHETIC_BIN = "/synthetic/bin"


def synthetic_binaries(*names):
    """Return explicit synthetic executable paths and a strict fake resolver."""
    paths = {name: f"{SYNTHETIC_BIN}/{name}" for name in names}

    def resolve(name, *args, **kwargs):
        if name not in paths:
            raise AssertionError(f"unexpected binary discovery: {name!r}")
        return paths[name]

    return paths, resolve


class HandoffTests(unittest.TestCase):
    def test_flatpak_dirs(self):
        with tempfile.TemporaryDirectory() as home:
            user = Path(home)/'.local/share/flatpak/exports/share'
            system = Path(home)/'system'
            env = {'HOME':home}
            daily.ensure_flatpak_data_dirs(env, system_root=str(system))
            self.assertNotIn('XDG_DATA_DIRS', env)
            user.mkdir(parents=True)
            system.mkdir()
            for flag in ('ANANTA_GUEST','MAFU_NESTED'):
                self.assertNotIn('XDG_DATA_DIRS', daily.ensure_flatpak_data_dirs({**env,flag:'1'}, system_root=str(system)))
            for _ in range(2):
                daily.ensure_flatpak_data_dirs(env, system_root=str(system))
                self.assertEqual(env['XDG_DATA_DIRS'],f'/usr/local/share:/usr/share:{user}:{system}')
            env['XDG_DATA_DIRS']=f'/custom:{system}/'
            daily.ensure_flatpak_data_dirs(env, system_root=str(system))
            self.assertEqual(env['XDG_DATA_DIRS'], f'/custom:{system}/:{user}')

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.env = {"HOME": str(self.root), "XDG_RUNTIME_DIR": str(self.root),
                    "HYPRLAND_INSTANCE_SIGNATURE": "test_A", "WAYLAND_DISPLAY":"wayland-2",
                    "XDG_SESSION_TYPE":"wayland"}
        self.folder = self.root / ".config/quickshell"
        self.folder.mkdir(parents=True)
        self.old = self.folder / daily.OLD
        self.old.mkdir()
        (self.old/"shell.qml").write_text("dummy")
        self.link = self.folder / daily.NAME

    def test_reject_nested_or_mixed_before_connecting(self):
        for key in ("JAY_SHELL_SESSION","MAFU_NESTED","WAYLAND_SOCKET","ANANTA_GUEST",
                    "ANANTA_LAB_PIN","QS_MANIFEST","QS_CONFIG_PATH","QS_CONFIG_NAME"):
            for value in ("1",""):
                with self.subTest(key=key, v=value), patch.object(daily.identity,"hyprland_desktop") as probe:
                    with self.assertRaises(daily.Refused):
                        daily.desktop_env({**self.env,key:value})
                    probe.assert_not_called()

    def test_session_state_does_not_leak_into_editor_or_launched_apps(self):
        state = str(self.root/"state")
        env = {**self.env, "XDG_STATE_HOME":state, "ANANTA_HARDWARE":"1",
               "ANANTA_GAMMA_HELPER":"/bad", "ANANTA_CLIPBOARD_HELPER":"/bad"}
        def attach(source, exe):
            return dict(source, ANANTA_SESSION_BACKEND="hyprland",
                        ANANTA_SESSION_ROLE="attached",ANANTA_DESKTOP="1")
        with patch.object(daily.identity, "hyprland_desktop",side_effect=attach):
            desktop = daily.desktop_env(env)
        self.assertEqual(desktop["XDG_STATE_HOME"],state)
        for k in ("ANANTA_HARDWARE", "ANANTA_GAMMA_HELPER", "ANANTA_CLIPBOARD_HELPER"):
            self.assertNotIn(k,desktop)
        with patch.dict(os.environ, desktop,clear=True):
            self.assertEqual(ananta_state.state_dir(), Path(state)/"ananta/daily")
        with patch.dict(os.environ,env,clear=True):
            self.assertEqual(ananta_state.state_dir(), Path(state)/"ananta/editor")
        with patch.object(daily.identity, "hyprland_desktop", side_effect=attach), \
             patch.object(daily, "gamma_helper", return_value="/tmp/ananta-gamma") as gh:
            hw_env = daily.desktop_env(env, hardware=True)
        gh.assert_called_once()
        self.assertEqual(hw_env["ANANTA_HARDWARE"], "1")
        self.assertEqual(hw_env["ANANTA_GAMMA_HELPER"], "/tmp/ananta-gamma")

    def test_agent_and_electron_runtime_never_reach_launched_apps(self):
        leaked = {"ELECTRON_RUN_AS_NODE":"1","CHROME_DESKTOP":"com.t3tools.T3Code.desktop",
                  "OPENCODE_PASSWORD":"secret","Opencode_Key":"key","T3CODE_CLI_PATH":"/bin/t3",
                  "T3CODE_DESKTOP_HOST_SCOPE":"abc","AGENT":"1","AI_AGENT":"opencode",
                  "NoDefaultCurrentDirectoryInExePath":"1","OLDPWD":"/tmp/agent"}
        def attach(source, exe):
            return dict(source, ANANTA_SESSION_BACKEND="hyprland",
                        ANANTA_SESSION_ROLE="attached",ANANTA_DESKTOP="1")
        with patch.object(daily.identity, "hyprland_desktop",side_effect=attach):
            desktop = daily.desktop_env({**self.env,**leaked})
        for key in leaked:
            self.assertNotIn(key,desktop)
        self.assertEqual(desktop["HOME"],str(self.root))
        self.assertEqual(desktop["WAYLAND_DISPLAY"],"wayland-2")

    def test_supervisor_and_restored_desktop_drop_terminal_environment(self):
        source = dict(self.env, ELECTRON_RUN_AS_NODE="1", T3CODE_THREAD_ID="test",
                      ELECTRON_OZONE_PLATFORM_HINT="wayland")
        with patch.object(daily, "supervisor_command", return_value=["test"]), \
             patch.object(daily.sp, "Popen", side_effect=OSError) as spawn:
            with self.assertRaises(OSError):
                daily.detached(source, False)
        with patch.object(daily, "desktop_env", return_value=self.env.copy()), \
             patch.object(daily.daily_install, "version", return_value="test"), \
             patch.object(daily, "Connection"), patch.object(daily, "checked_path"), \
             patch.object(daily, "SessionLock"):
            restored = daily.Handoff(source).old_env
        for child in (spawn.call_args.kwargs["env"], restored):
            self.assertNotIn("ELECTRON_RUN_AS_NODE", child)
            self.assertNotIn("T3CODE_THREAD_ID", child)
            self.assertEqual(child["ELECTRON_OZONE_PLATFORM_HINT"], "wayland")
        self.assertEqual(source["ELECTRON_RUN_AS_NODE"], "1")

    def test_reserved_path_never_replaces_a_user_file(self):
        self.link.write_text("unrelated")
        with self.assertRaises(daily.Refused):
            with daily.alias(self.link): self.fail()
        self.assertEqual(self.link.read_text(),"unrelated")
        self.link.unlink()
        self.link.symlink_to("broken")
        with self.assertRaises(daily.Refused):
            with daily.alias(self.link): self.fail()
        self.assertEqual(os.readlink(self.link),"broken")

    def test_after_power_loss_reclaim_only_own_expired_runtime_alias(self):
        dead=self.root/"ananta-daily-89a8b_ca"/"shell"
        self.link.symlink_to(dead)
        self.assertTrue(daily.expired_link(self.link,self.env))
        # Inspecting a link for preflight never removes or rewrites it.
        self.assertEqual(self.link.readlink(),dead)
        with daily.events(self.env):
            with daily.alias(self.link,self.env):
                self.assertEqual(self.link.resolve(),daily.HERE)
                self.assertFalse(daily.expired_link(self.link,self.env))
        self.assertFalse(self.link.is_symlink())

    def test_foreign_or_live_links_block_reclamation(self):
        temporary=self.root/"ananta-daily-89a8b_ca"
        temporary.mkdir()
        for target in (temporary/"shell", self.root/"ananta-daily-custom"/"shell",
                       self.root/"elsewhere"/"ananta-daily-abcd1234"/"shell",
                       self.root/"ananta-daily-12345678"/"file", self.root/"unrelated"):
            self.link.symlink_to(target)
            with daily.events(self.env):
                self.assertFalse(daily.expired_link(self.link,self.env))
                with self.assertRaises(daily.Refused):
                    with daily.alias(self.link,self.env): self.fail()
            self.assertEqual(self.link.readlink(),target)
            self.link.unlink()

    def test_alias_lifetime_and_foreign_replacement(self):
        with self.assertRaises(ValueError):
            with daily.alias(self.link):
                self.assertEqual(self.link.resolve(),daily.HERE)
                raise ValueError
        self.assertFalse(self.link.is_symlink())
        with daily.alias(self.link):
            self.link.unlink()
            self.link.write_text("externally replaced")
        self.assertEqual(self.link.read_text(),"externally replaced")

    def test_preflight_rejects_foreign_owner_instead_of_stopping_it(self):
        for owners in [(123,456),(None,123),(None,None),(123,None)]:
            with self.assertRaises(daily.Refused):
                daily.validate_owners(123,owners)
        daily.validate_owners(123,(123,123))
        daily.validate_owners(None,(None,None))

    def service_lifetime(self, *, main="185", exit_type="main", kill="control-group",
                         remain="no", restart="no", unit="run-fixture.service"):
        uid=os.getuid()
        cgroup=f"0::/user.slice/user-{uid}.slice/user@{uid}.service/app.slice/{unit}\n"
        props=(f"MainPID={main}\nExitType={exit_type}\nKillMode={kill}\n"
               f"RemainAfterExit={remain}\nRestart={restart}")
        paths, resolver = synthetic_binaries("systemctl")
        with patch.object(Path,"read_text",return_value=cgroup), patch.object(
                daily.binaries,"resolve", side_effect=resolver) as discover, patch.object(
                daily,"invoke",return_value=props) as query:
            daily.check_lifetime(self.env,185)
        if unit.endswith(".service"):
            discover.assert_called_once_with("systemctl")
            self.assertEqual(query.call_args.args, (
                self.env, paths["systemctl"], "--user", "--no-pager", "show",
                "--property=MainPID,ExitType,KillMode,RemainAfterExit,Restart", "--", unit))
        else:
            discover.assert_not_called()
            query.assert_not_called()
        return query

    def test_quitting_a_main_service_cannot_be_allowed_to_kill_apps(self):
        for props in ({}, {"kill":"mixed"}, {"exit_type":"unknown"}, {"main":"bad"}, {"main":"0"}, {"main":"0", "exit_type":"cgroup","restart":"always"},
                      {"restart":"always","exit_type":"cgroup"}, {"restart":"on-success"}):
            with self.subTest(props=props), self.assertRaises(daily.Refused):
                self.service_lifetime(**props)

    def test_user_scope_or_separate_supervisor_retains_apps(self):
        self.service_lifetime(unit="app-shell.scope").assert_not_called()
        for props in ({"main":"132"}, {"exit_type":"cgroup"}, {"main":"0","exit_type":"cgroup"},
                      {"kill":"process"}, {"remain":"yes"}):
            with self.subTest(props=props):
                query=self.service_lifetime(**props)
                query.assert_called_once()
                self.assertIn("show", query.call_args.args)
                self.assertIn("run-fixture.service",query.call_args.args)

    def test_qs_instance_must_match_exact_display_config_and_process(self):
        data = [{"config_path":str(self.old/"shell.qml"),"pid":185},
                {"config_path":str(self.folder/"other/shell.qml"),"pid":199}]
        with patch.object(daily,"quickshell_process",return_value=True):
            self.assertEqual(daily.instance(data,self.old),185)
            self.assertIsNone(daily.instance(data,self.link))
            with self.assertRaises(daily.Refused): daily.instance(data+data,self.old)
        with patch.object(daily,"quickshell_process",return_value=False):
            with self.assertRaises(daily.Refused): daily.instance(data,self.old)

    def test_qs_returns_a_sentence_on_an_empty_first_login(self):
        session=daily.Handoff.__new__(daily.Handoff)
        session.env=self.env
        session.config=self.folder
        with patch.object(daily,"invoke",return_value="No running instances."):
            self.assertIsNone(session.current(daily.OLD))
            self.assertTrue(session.released())
        for result in ("","No matching instances.", "null", "{}", "[0]"):
            with self.subTest(result=result), patch.object(daily,"invoke",return_value=result):
                with self.assertRaises((ValueError,daily.Refused)):
                    session.rows()

    def test_departing_dbus_owner_must_be_confirmed_absent(self):
        paths, resolver = synthetic_binaries("busctl")
        busctl = paths["busctl"]
        gone=daily.sp.CalledProcessError(1,["busctl"])
        with patch.object(daily.binaries,"resolve", side_effect=resolver) as discover, \
             patch.object(daily,"invoke",side_effect=["b true",gone,"b false","b false"]) as invoke:
            self.assertEqual(daily.owners(self.env),(None,None))
        discover.assert_called_once_with("busctl")
        self.assertEqual(invoke.call_count, 4)
        self.assertEqual([used.args[:2] for used in invoke.call_args_list],
                         [(self.env, busctl)] * 4)
        self.assertEqual([used.args[10] for used in invoke.call_args_list],
                         ["NameHasOwner","GetConnectionUnixProcessID","NameHasOwner","NameHasOwner"])
        for second in ("b true","bad reply",gone):
            with self.subTest(reply=second):
                with patch.object(daily.binaries,"resolve", side_effect=resolver) as discover, \
                     patch.object(daily,"invoke",side_effect=["b true",gone,second]) as invoke:
                    with self.assertRaises(daily.sp.CalledProcessError):
                        daily.owners(self.env)
                discover.assert_called_once_with("busctl")
                self.assertEqual(invoke.call_count, 3)
                self.assertEqual(invoke.call_args_list[-1].args[:2], (self.env, busctl))
                self.assertEqual(invoke.call_args_list[-1].args[10], "NameHasOwner")

    def test_only_known_variable_and_handles_are_changed(self):
        peer=Mock()
        daily.select(peer,True)
        daily.select(peer,False)
        scripts=[call.args[0] for call in peer.apply.call_args_list]
        self.assertIn('hl.env("qsConfig","ananta-daily")',scripts[0])
        self.assertIn('hl.env("qsConfig","end4-pC")',scripts[1])
        self.assertIn('os.getenv("qsConfig")',scripts[1])
        for script in scripts:
            for bad in ("hl.unbind(", "hl.exec_cmd(", "hl.reload(", "hl.dsp.exit("):
                self.assertNotIn(bad,script)

    def test_no_stop_with_activity_or_different_ui(self):
        status={"pid":91,"ready":True,"desktop":True,"busy":False,"locked":False}
        self.assertTrue(daily.can_return(status,91))
        for altered in ({"pid":93},{"ready":False},{"desktop":False},{"busy":True},{"locked":True}):
            self.assertFalse(daily.can_return({**status,**altered},91))
        self.assertFalse(daily.can_return({},91))

    def test_supervisor_command_isolates_in_user_scope_when_available(self):
        import socket as sockmod
        paths, resolver = synthetic_binaries("systemd-run", "python3")
        expected_py = paths["python3"]
        systemd_run = paths["systemd-run"]
        with patch.object(daily.binaries, "resolve_python", return_value=expected_py) as python_lookup, \
             patch.object(daily.binaries, "resolve", side_effect=resolver) as discover:
            base = daily.supervisor_command(self.env, False)
            self.assertEqual(base[:3], [expected_py, "-ISB", str(daily.HERE / "daily_session.py")])
            self.assertEqual(base[3:], ["_watch"])
            sock_dir = self.root / "systemd"
            sock_dir.mkdir(mode=0o700)
            sock_path = sock_dir / "private"
            with sockmod.socket(sockmod.AF_UNIX, sockmod.SOCK_STREAM) as srv:
                srv.bind(str(sock_path))
                with patch.object(daily.os, "access", return_value=True):
                    scoped = daily.supervisor_command(self.env, True)
                self.assertEqual(scoped[:4], [systemd_run, "--user", "--scope", "--quiet"])
                self.assertTrue(any(arg.startswith("--unit=ananta-daily-") and arg.endswith(".scope") for arg in scoped))
                self.assertEqual(scoped[-5:], [expected_py, "-ISB", str(daily.HERE / "daily_session.py"), "_watch", "--brilho"])
                nested = daily.supervisor_command({**self.env, "MAFU_NESTED": "1"}, False)
                self.assertEqual(nested[0], expected_py)
        self.assertEqual(python_lookup.call_count, 3)
        self.assertEqual(discover.call_args_list, [call("systemd-run")] * 3)


class MonitorTests(unittest.TestCase):
    def setUp(self):
        paths, resolver = synthetic_binaries("busctl", "loginctl", "hyprlock", "python3")
        self.busctl = paths["busctl"]
        with patch.object(daily.binaries, "resolve", side_effect=resolver) as discover, \
             patch.object(daily.binaries, "resolve_python", return_value=paths["python3"]) as python_lookup:
            self.lock=daily.SessionLock({})
        self.assertEqual(discover.call_args_list,
                         [call("busctl"), call("loginctl"), call("hyprlock")])
        python_lookup.assert_called_once_with()
        self.assertEqual(self.lock.busctl_bin, self.busctl)
        self.lock.peer=Mock()
        self.lock.peer.query.return_value={"locked": False}
        self.lock.monitor=Mock()
        self.lock.drain=Mock()

    def test_login_checks_typed_user_active_type_and_remote(self):
        values=[f'(uo) {os.getuid()} "/org/freedesktop/login1/user/_1000"',
                "b true","b false",'s "wayland"',"b false"]
        lock=self.lock
        lock.read=Mock(return_value="\n".join(values))
        with patch.object(Path,"iterdir",return_value=[]):
            lock.check_unlocked()
            self.assertEqual(lock.read.call_args.args, (
                self.busctl, "--system", "--auto-start=no", "--timeout=1s",
                "get-property", "org.freedesktop.login1", lock.path,
                "org.freedesktop.login1.Session",
                "User", "Active", "LockedHint", "Type", "Remote"))
            for i,value in enumerate(('(uo) 1 "/wrong/path"',"b false","b true",'s "x11"',"b true")):
                rows=values.copy()
                rows[i]=value
                lock.read.return_value="\n".join(rows)
                with self.subTest(i=i), self.assertRaises(RuntimeError):
                    lock.check_unlocked()
        for reply in ({"locked":"false"},{"locked": True},{},None):
            lock.peer.query.return_value=reply
            lock.read.reset_mock()
            with self.assertRaises(RuntimeError):
                lock.check_unlocked()
            lock.read.assert_not_called()

    def test_sleep_ack_requires_wayland_confirmation_even_when_ui_restarts(self):
        lock=self.lock
        lock.spawn_locker=Mock()
        lock.spawn_locker.return_value.poll.return_value=None
        lock.pending=lock.sleep_pending=True
        ui=Mock(side_effect=[OSError(),None,None,None])
        lock.tick(ui)
        self.assertTrue(lock.running)
        self.assertFalse(lock.confirmed)
        lock.monitor.stdin.write.assert_not_called()
        lock.peer.query.return_value={"locked":True}
        lock.tick(ui)
        lock.tick(ui)
        self.assertTrue(lock.confirmed)
        lock.monitor.stdin.write.assert_called_once_with(b"1")
        lock.spawn_locker.assert_called_once()
        lock.locker.poll.return_value=lock.locker.returncode=0
        lock.peer.query.return_value={"locked":False}
        lock.tick(ui)
        self.assertFalse(lock.running)
        self.assertEqual(ui.call_args_list,[
            call("privacy","true"),
            call("privacy","true"),
            call("lockConfirmed","true"),
            call("privacy","false"),
        ])

    def test_failed_locker_cannot_confirm_sleep(self):
        lock=self.lock
        lock.pending=lock.sleep_pending=True
        lock.spawn_locker=Mock()
        lock.spawn_locker.return_value.poll.return_value=1
        ui=Mock()
        lock.tick(ui)
        self.assertFalse(lock.confirmed)
        lock.monitor.stdin.write.assert_not_called()
        ui.assert_any_call("lockFailed")
        self.assertNotIn(call("lockConfirmed","true"), ui.call_args_list)

    def test_external_lock_is_not_replaced(self):
        lock=self.lock
        lock.peer.query.return_value={"locked":True}
        lock.pending=True
        lock.spawn_locker=Mock()
        ui=Mock()
        lock.tick(ui)
        self.assertTrue(lock.confirmed)
        lock.spawn_locker.assert_not_called()
        lock.peer.query.return_value={"locked":False}
        lock.tick(ui)
        self.assertFalse(lock.running)
        ui.assert_called_with("privacy","false")

    def test_only_current_qs_can_send_pulses(self):
        listener=Mock()
        stream=daily.EventStream(listener)
        old=Mock()
        old.getsockopt.return_value=daily.struct.pack("3i",41,os.getuid(),os.getgid())
        listener.accept.return_value=(old,None)
        self.assertEqual(stream.receive([listener],42),(False,False))
        old.close.assert_called_once()
        good=Mock()
        good.getsockopt.return_value=daily.struct.pack("3i",42,os.getuid(),os.getgid())
        listener.accept.return_value=(good,None)
        stream.receive([listener],42)
        good.recv.side_effect=[b"pp",b"cpp",b"?"]
        for result in ((True,False),(True,True),(False,False)):
            self.assertEqual(stream.receive([good],42),result)
        good.close.assert_called_once()
        self.assertFalse(stream.channels())


class StandaloneAndFallbackTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.root.chmod(0o700)
        self.env = {
            "HOME": str(self.root),
            "XDG_RUNTIME_DIR": str(self.root),
            "XDG_SESSION_TYPE": "wayland",
        }

    def _bind_sock(self, path: Path):
        import socket as sockmod
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        srv = sockmod.socket(sockmod.AF_UNIX, sockmod.SOCK_STREAM)
        self.addCleanup(srv.close)
        srv.bind(str(path))
        srv.listen(8)
        return srv

    def test_discover_hyprland_env_fail_closed(self):
        # 0 instances -> refused
        with self.assertRaises(daily.Refused):
            daily.discover_hyprland_env(self.env)

        # 1 live instance + 1 matching Wayland socket -> succeeds
        self._bind_sock(self.root / "wayland-1")
        self._bind_sock(self.root / "hypr" / "sig_one" / ".socket.sock")
        self._bind_sock(self.root / "hypr" / "sig_one" / ".socket2.sock")
        found = daily.discover_hyprland_env(self.env)
        self.assertEqual(found["HYPRLAND_INSTANCE_SIGNATURE"], "sig_one")
        self.assertEqual(found["WAYLAND_DISPLAY"], "wayland-1")

        # >1 live instances -> refused
        self._bind_sock(self.root / "hypr" / "sig_two" / ".socket.sock")
        self._bind_sock(self.root / "hypr" / "sig_two" / ".socket2.sock")
        with self.assertRaises(daily.Refused):
            daily.discover_hyprland_env(self.env)

    def test_validate_standalone_owners_refuses_foreign_daemons(self):
        daily.validate_standalone_owners((None, None))
        for pair, expected in (((42, None), "org.freedesktop.Notifications"),
                               ((None, 99), "org.kde.StatusNotifierWatcher"),
                               ((42, 99), "org.freedesktop.Notifications")):
            with self.assertRaises(daily.Refused) as ctx:
                daily.validate_standalone_owners(pair)
            self.assertIn(expected, str(ctx.exception))

    def test_exhaustion_does_not_renew_the_budget_via_systemd(self):
        session = daily.StandaloneSession.__new__(daily.StandaloneSession)
        session.recovery = daily.RecoveryState()
        for now in (1, 3, 6):
            session.recovery.failure(now)
        session.child = Mock(pid=10)
        session.child.poll.return_value = 1
        session.lock = Mock(running=False)
        session.stopping = False
        session.watch = lambda: session.loop(None, None)
        with patch.object(daily, 'StandaloneSession', return_value=session), patch.object(daily.os,'umask'):
            self.assertEqual(daily.main(['_session']), 75)

    def test_recovery_serves_status_while_locked_and_defers_restart(self):
        session = daily.StandaloneSession.__new__(daily.StandaloneSession)
        session.recovery = daily.RecoveryState()
        session.child = Mock(pid=10)
        session.child.poll.return_value = 1
        session.lock = Mock(monitor=None, running=True)
        session.stopping = False
        session.start_ui = Mock(side_effect=lambda: setattr(session, 'stopping', True))
        server, stream = Mock(), Mock()
        stream.channels.return_value = ()
        stream.receive.return_value = (False, False)
        from unittest.mock import MagicMock
        channel = MagicMock()
        server.accept.return_value = (channel, None)
        channel.getsockopt.return_value = daily.struct.pack('3i', 1, os.getuid(), 1)
        channel.recv.return_value = b'diagnostics'
        clock = [0]
        def select(*args):
            clock[0] += .5
            self.assertLess(clock[0], 5)
            session.start_ui.assert_not_called()
            if clock[0] >= 2:
                session.lock.running = False
            return [server], [], []
        with patch.object(daily.time, 'monotonic', side_effect=lambda:clock[0]), \
                patch.object(daily.time, 'sleep', side_effect=AssertionError('blocked control socket')), \
                patch.object(daily.select_module, 'select', side_effect=select):
            session.loop(server, stream)
        session.start_ui.assert_called_once()
        self.assertGreaterEqual(clock[0], 2)
        status = json.loads(channel.send.call_args_list[0].args[0])
        self.assertFalse(status['ready'])
        self.assertEqual(status['shell']['serviceState'], 'waiting')
        self.assertEqual(status['shell']['restartCount'], 1)

    def test_recovery_diagnostics_do_not_relay_private_shell_payload(self):
        session = daily.StandaloneSession.__new__(daily.StandaloneSession)
        session.recovery = daily.RecoveryState()
        session.status = Mock(return_value={'ready':True, 'notes':'private', 'stats':{
            'serviceState':'waiting','restartCount':1,'lastFailure':100,'nextRetryAt':1100,'url':'secret'}})
        result = json.loads(session.diagnostics())
        self.assertEqual(result['stats'],dict(serviceState='waiting',restartCount=1,lastFailure=100,nextRetryAt=1100))
        self.assertEqual(result['shell']['serviceState'],'healthy')
        self.assertNotIn('notes',result)
        session.status.return_value = {}
        self.assertFalse(json.loads(session.diagnostics())['ready'])

    def test_standalone_session_runs_without_end4_or_lua(self):
        self._bind_sock(self.root / "wayland-1")
        self._bind_sock(self.root / "hypr" / "sig_std" / ".socket.sock")
        self._bind_sock(self.root / "hypr" / "sig_std" / ".socket2.sock")
        fake_peer = Mock()
        fake_peer.query.return_value = {"configProvider": "hyprlang"}
        def attach(source, exe):
            return dict(source, ANANTA_SESSION_BACKEND="hyprland",
                        ANANTA_SESSION_ROLE="attached", ANANTA_DESKTOP="1")
        with patch.object(daily.identity, "hyprland_desktop", side_effect=attach), \
             patch.object(daily, "Connection", return_value=fake_peer):
            sess = daily.StandaloneSession(self.env)
        self.assertEqual(sess.env["ANANTA_DAILY"], "1")
        self.assertEqual(sess.env["ANANTA_DAILY_STANDALONE"], "1")
        self.assertEqual(sess.env["ANANTA_HYPRLAND_PROVIDER"], "standard")
        self.assertEqual(sess.recovery.status(0)["state"], "healthy")
        self.assertNotIn("qsConfig", sess.env)
        # Verify fails cleanly if foreign D-Bus daemon owns Notifications/SNW.
        with patch.object(daily, "owners", return_value=(777, None)):
            with self.assertRaises(daily.Refused):
                sess.verify()

    def test_supervisor_command_standalone_scope(self):
        paths, resolver = synthetic_binaries("systemd-run", "python3")
        with patch.object(daily.binaries, "resolve_python", return_value=paths["python3"]) as python_lookup, \
             patch.object(daily.binaries, "resolve", side_effect=resolver) as discover:
            cmd = daily.supervisor_command(self.env, False, subcommand="_session")
        self.assertEqual(cmd[0], paths["python3"])
        self.assertEqual(cmd[-2:], [str(daily.HERE / "daily_session.py"), "_session"])
        python_lookup.assert_called_once_with()
        discover.assert_called_once_with("systemd-run")

    def test_daily_logind_pygobject_free_fallback_protocol(self):
        import daily_logind
        import json as jsonmod
        import select as sel
        import subprocess as spmod

        session = "/org/freedesktop/login1/session/_1"
        # Signal parser checks
        self.assertEqual(
            daily_logind.parse_busctl_signal(
                jsonmod.dumps({"type": "signal", "interface": "org.freedesktop.login1.Session",
                               "member": "Lock", "path": session}), session),
            ("lock", None),
        )
        self.assertEqual(
            daily_logind.parse_busctl_signal(
                jsonmod.dumps({"type": "signal", "interface": "org.freedesktop.login1.Manager",
                               "member": "PrepareForSleep", "path": "/org/freedesktop/login1",
                               "payload": {"type": "b", "data": [True]}}), session),
            ("sleep", True),
        )

        # End-to-end fallback subprocess with stub systemd-inhibit & busctl
        inhibit_log = self.root / "inhibit.log"
        stub_inhibit = self.root / "systemd-inhibit"
        stub_inhibit.write_text(
            f"#!{sys.executable}\n"
            "import sys, subprocess\n"
            f"open({str(inhibit_log)!r}, 'a').write('acquire\\n')\n"
            "idx = sys.argv.index('--')\n"
            "rc = subprocess.call(sys.argv[idx+1:])\n"
            f"open({str(inhibit_log)!r}, 'a').write('release\\n')\n"
            "sys.exit(rc)\n",
            encoding="utf-8",
        )
        stub_inhibit.chmod(0o755)

        stub_busctl = self.root / "busctl"
        stub_busctl.write_text(
            f"#!{sys.executable}\n"
            "import json, sys, time\n"
            "ev = [\n"
            f"  {{'type':'signal','interface':'org.freedesktop.login1.Session','member':'Lock','path':{session!r}}},\n"
            "  {'type':'signal','interface':'org.freedesktop.login1.Manager','member':'PrepareForSleep','path':'/org/freedesktop/login1','payload':{'type':'b','data':[True]}},\n"
            "  {'type':'signal','interface':'org.freedesktop.login1.Manager','member':'PrepareForSleep','path':'/org/freedesktop/login1','payload':{'type':'b','data':[False]}},\n"
            "]\n"
            "time.sleep(0.08)\n"
            "print(json.dumps(ev[0]), flush=True)\n"
            "print(json.dumps(ev[1]), flush=True)\n"
            "time.sleep(0.25)\n"
            "print(json.dumps(ev[2]), flush=True)\n"
            "time.sleep(5)\n",
            encoding="utf-8",
        )
        stub_busctl.chmod(0o755)

        runner = (
            f"import sys; sys.path.insert(0, {str(daily.HERE)!r}); "
            "import daily_logind; "
            f"daily_logind.monitor_fallback({session!r}, busctl_bin={str(stub_busctl)!r}, inhibit_bin={str(stub_inhibit)!r})"
        )
        proc = spmod.Popen(
            [sys.executable, "-IBu", "-c", runner],
            stdin=spmod.PIPE, stdout=spmod.PIPE, stderr=spmod.PIPE, bufsize=0,
        )
        try:
            def read_line():
                self.assertTrue(sel.select([proc.stdout], [], [], 4)[0], "timed out waiting for fallback output")
                return proc.stdout.readline().decode().strip()

            self.assertEqual(read_line(), "ready")
            self.assertEqual(read_line(), "lock")
            self.assertEqual(read_line(), "sleep")
            # Acknowledge lock confirmation to release sleep delay inhibitor
            proc.stdin.write(b"1")
            proc.stdin.flush()
            self.assertEqual(read_line(), "awake")
            proc.stdin.close()
            self.assertEqual(proc.wait(timeout=4), 0)
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait(timeout=2)
            for pipe in (proc.stdin, proc.stdout, proc.stderr):
                if pipe and not pipe.closed:
                    pipe.close()
        events = inhibit_log.read_text(encoding="utf-8").splitlines()
        self.assertGreaterEqual(events.count("acquire"), 2)
        self.assertGreaterEqual(events.count("release"), 2)

    def test_spawn_locker_only_passes_share_config_if_present(self):
        paths, resolver = synthetic_binaries("busctl", "loginctl", "hyprlock", "python3")
        with patch.object(daily.binaries, "resolve", side_effect=resolver) as discover, \
             patch.object(daily.binaries, "resolve_python", return_value=paths["python3"]) as python_lookup:
            lock = daily.SessionLock({"HOME": str(self.root)})
        self.assertEqual(discover.call_args_list,
                         [call("busctl"), call("loginctl"), call("hyprlock")])
        python_lookup.assert_called_once_with()
        lock.hyprlock_bin = "/usr/bin/hyprlock"
        with patch.object(daily.SessionLock, "verify"), \
             patch("daily_lock.sp.Popen") as popen, \
             patch("daily_lock.Path.is_file", return_value=False):
            lock.spawn_locker()
        self.assertEqual(popen.call_args.args[0], ["/usr/bin/hyprlock"])

    def test_tty_started_hyprland_allowed_by_lock_and_discovery(self):
        # daily_lock.check_unlocked accepts both 'wayland' and 'tty' session types.
        paths, resolver = synthetic_binaries("busctl", "loginctl", "hyprlock", "python3")
        with patch.object(daily.binaries, "resolve", side_effect=resolver) as discover, \
             patch.object(daily.binaries, "resolve_python", return_value=paths["python3"]) as python_lookup:
            lock = daily.SessionLock({})
        self.assertEqual(discover.call_args_list,
                         [call("busctl"), call("loginctl"), call("hyprlock")])
        python_lookup.assert_called_once_with()
        lock.peer = Mock()
        lock.peer.query.return_value = {"locked": False}
        lock.monitor = Mock()
        lock.drain = Mock()
        tty_values = [
            f'(uo) {os.getuid()} "/org/freedesktop/login1/user/_1000"',
            "b true", "b false", 's "tty"', "b false",
        ]
        lock.read = Mock(return_value="\n".join(tty_values))
        with patch.object(Path, "iterdir", return_value=[]):
            lock.check_unlocked()
        self.assertEqual(lock.read.call_args.args[0], paths["busctl"])

        # discover_hyprland_env overwrites XDG_SESSION_TYPE='tty' with 'wayland' once peer is verified.
        self._bind_sock(self.root / "wayland-1")
        self._bind_sock(self.root / "hypr" / "sig_tty" / ".socket.sock")
        self._bind_sock(self.root / "hypr" / "sig_tty" / ".socket2.sock")
        tty_env = {
            "HOME": str(self.root),
            "XDG_RUNTIME_DIR": str(self.root),
            "XDG_SESSION_TYPE": "tty",
        }
        found = daily.discover_hyprland_env(tty_env)
        self.assertEqual(found["XDG_SESSION_TYPE"], "wayland")
        self.assertEqual(found["HYPRLAND_INSTANCE_SIGNATURE"], "sig_tty")
        self.assertEqual(found["WAYLAND_DISPLAY"], "wayland-1")

        # Also overwrites when sig + display are already set alongside XDG_SESSION_TYPE='tty'.
        found2 = daily.discover_hyprland_env({
            **tty_env,
            "HYPRLAND_INSTANCE_SIGNATURE": "sig_tty",
            "WAYLAND_DISPLAY": "wayland-1",
        })
        self.assertEqual(found2["XDG_SESSION_TYPE"], "wayland")

    def test_desktop_env_standalone_strips_inherited_qsconfig(self):
        self._bind_sock(self.root / "wayland-1")
        self._bind_sock(self.root / "hypr" / "sig_clean" / ".socket.sock")
        self._bind_sock(self.root / "hypr" / "sig_clean" / ".socket2.sock")
        def attach(source, exe):
            return dict(source, ANANTA_SESSION_BACKEND="hyprland",
                        ANANTA_SESSION_ROLE="attached", ANANTA_DESKTOP="1")
        with patch.object(daily.identity, "hyprland_desktop", side_effect=attach):
            env = daily.desktop_env({**self.env, "qsConfig": "end4-pC"}, standalone=True)
        self.assertNotIn("qsConfig", env)
        self.assertEqual(env["ANANTA_DAILY_STANDALONE"], "1")

    def test_standalone_fixar_and_desfazer_cli_roundtrip(self):
        ver = daily.daily_install.version(daily.HERE.parent)
        conf_dir = self.root / ".config" / "hypr"
        conf_dir.mkdir(parents=True, mode=0o700)
        hypr_conf = conf_dir / "hyprland.conf"
        original = b"monitor=,preferred,auto,1\n"
        hypr_conf.write_bytes(original)
        base_env = {
            "HOME": str(self.root),
            "XDG_RUNTIME_DIR": str(self.root),
            "HYPRLAND_INSTANCE_SIGNATURE": "sig_cli",
            "WAYLAND_DISPLAY": "wayland-1",
            "XDG_SESSION_TYPE": "wayland",
            "qsConfig": "end4-pC",
        }
        with patch.dict(os.environ, base_env, clear=True), \
             patch.object(daily, "desktop_env", return_value=dict(base_env)) as mock_de, \
             patch.object(daily, "control", return_value=f"standalone:{ver}1"):
            self.assertEqual(daily.main(["fixar"]), 0)
            mock_de.assert_called_once_with(os.environ, standalone=True)

        unit_path = self.root / ".config" / "systemd" / "user" / daily.daily_install.SYSTEMD_UNIT_NAME
        self.assertTrue(unit_path.is_file())
        self.assertIn("--brilho", unit_path.read_text(encoding="utf-8"))
        self.assertIn(daily.daily_install.HYPRLAND_BLOCK_START, hypr_conf.read_bytes())

        # desfazer removes both systemd unit and hyprland.conf block without requiring execs.lua.
        with patch.dict(os.environ, base_env, clear=True):
            self.assertEqual(daily.main(["desfazer"]), 0)
        self.assertFalse(unit_path.exists())
        self.assertEqual(hypr_conf.read_bytes(), original)

        # fixar also succeeds in standalone mode when hyprland.conf is absent.
        hypr_conf.unlink()
        with patch.dict(os.environ, base_env, clear=True), \
             patch.object(daily, "desktop_env", return_value=dict(base_env)), \
             patch.object(daily, "control", return_value=f"standalone:{ver}0"):
            self.assertEqual(daily.main(["fixar"]), 0)
        self.assertTrue(unit_path.is_file())
        self.assertFalse(hypr_conf.exists())
        link = unit_path.parent / "graphical-session.target.wants" / unit_path.name
        self.assertTrue(link.is_symlink() and link.samefile(unit_path))
        with patch.dict(os.environ, base_env, clear=True):
            self.assertEqual(daily.main(["desfazer"]), 0)
        self.assertFalse(unit_path.exists())
        self.assertFalse(os.path.lexists(link))

    def test_standalone_fixar_and_desfazer_roundtrip_with_hyprland_lua(self):
        ver = daily.daily_install.version(daily.HERE.parent)
        conf_dir = self.root / ".config" / "hypr"
        conf_dir.mkdir(parents=True, mode=0o700)
        lua = conf_dir / "hyprland.lua"
        original = b"-- user lua\nhl.config({ general = { gaps_in = 5 } })\n"
        lua.write_bytes(original)
        base_env = {
            "HOME": str(self.root),
            "XDG_RUNTIME_DIR": str(self.root),
            "HYPRLAND_INSTANCE_SIGNATURE": "sig_lua",
            "WAYLAND_DISPLAY": "wayland-1",
            "XDG_SESSION_TYPE": "wayland",
            "qsConfig": "end4-pC",
        }
        out = io.StringIO()
        with patch.dict(os.environ, base_env, clear=True), \
             patch.object(daily, "desktop_env", return_value=dict(base_env)), \
             patch.object(daily, "control", return_value=f"standalone:{ver}1"), \
             patch("sys.stdout", out):
            self.assertEqual(daily.main(["fixar"]), 0)
        self.assertIn("Início da Ananta configurado em hyprland.lua.", out.getvalue())
        unit_path = self.root / ".config" / "systemd" / "user" / daily.daily_install.SYSTEMD_UNIT_NAME
        self.assertTrue(unit_path.is_file())
        content = lua.read_bytes()
        self.assertIn(daily.daily_install.HYPRLAND_LUA_BLOCK_START, content)
        self.assertIn(daily.daily_install.HYPRLAND_LUA_BLOCK_END, content)
        self.assertIn(b" --brilho\n", unit_path.read_bytes())

        with patch.dict(os.environ, base_env, clear=True):
            self.assertEqual(daily.main(["desfazer"]), 0)
        self.assertFalse(unit_path.exists())
        self.assertEqual(lua.read_bytes(), original)

    @unittest.skipUnless(shutil.which("systemctl"), "systemctl is unavailable")
    def test_activation_without_conf_is_enabled_offline(self):
        # --root reads the test tree only. It cannot contact the user's manager.
        ver = daily.daily_install.version(daily.HERE.parent)
        env = dict(self.env, XDG_CONFIG_HOME=str(self.root / "etc"))
        query = [shutil.which("systemctl"), "--global", f"--root={self.root}",
                 "is-enabled", daily.daily_install.SYSTEMD_UNIT_NAME]
        with patch.dict(os.environ, env, clear=True), \
             patch.object(daily, "desktop_env", return_value=env), \
             patch.object(daily, "control", return_value=f"standalone:{ver}0"):
            self.assertEqual(daily.main(["fixar"]), 0)
            check = subprocess.run(query, capture_output=True, text=True, timeout=4)
            self.assertEqual((check.returncode, check.stdout.strip()), (0, "enabled"), check.stderr)
            self.assertEqual(daily.main(["desfazer"]), 0)
            self.assertNotEqual(subprocess.run(query, capture_output=True, timeout=4).returncode, 0)

    def test_daily_logind_falls_back_when_gi_fails_before_ready(self):
        import daily_logind
        import types

        fake_gi_repo = types.ModuleType("gi.repository")
        class FakeGError(Exception):
            pass
        fake_glib = types.SimpleNamespace(
            Error=FakeGError,
            MainLoop=Mock,
            Variant=Mock,
            VariantType=Mock,
            PRIORITY_DEFAULT=0,
            IO_IN=1, IO_HUP=2, IO_ERR=4,
            io_add_watch=Mock(),
        )
        fake_gio = types.SimpleNamespace(
            BusType=types.SimpleNamespace(SYSTEM=1),
            DBusCallFlags=types.SimpleNamespace(NO_AUTO_START=1),
            DBusSignalFlags=types.SimpleNamespace(NONE=0),
            bus_get_sync=Mock(side_effect=FakeGError("system bus error")),
        )
        fake_gi_repo.Gio = fake_gio
        fake_gi_repo.GLib = fake_glib
        fake_gi = types.ModuleType("gi")
        fake_gi.repository = fake_gi_repo

        with patch.dict(sys.modules, {"gi": fake_gi, "gi.repository": fake_gi_repo}), \
             patch.dict(os.environ, {}, clear=False), \
             patch.object(daily_logind, "monitor_fallback") as fb:
            os.environ.pop("ANANTA_LOGIND_NO_GI", None)
            daily_logind.monitor("/org/freedesktop/login1/session/_1")
        fb.assert_called_once_with("/org/freedesktop/login1/session/_1")

    def _standalone_for_reap(self):
        sess = daily.StandaloneSession.__new__(daily.StandaloneSession)
        sess.env = {
            **self.env,
            "HYPRLAND_INSTANCE_SIGNATURE": "sig_reap",
            "WAYLAND_DISPLAY": "wayland-1",
            "ANANTA_SESSION_ROLE": "attached",
            "ANANTA_SESSION_PID": "321",
        }
        sess.peer = Mock()
        sess.lock = Mock()
        return sess, str(daily.HERE / "shell.qml")

    def test_standalone_reaps_only_proven_orphan_qs_in_same_session(self):
        sess, own_cfg = self._standalone_for_reap()
        foreign_cfg = str(self.root / ".config/quickshell/end4-pC/shell.qml")
        base_child = {
            "HOME": str(self.root),
            "XDG_RUNTIME_DIR": str(self.root),
            "HYPRLAND_INSTANCE_SIGNATURE": "sig_reap",
            "WAYLAND_DISPLAY": "wayland-1",
            "ANANTA_DAILY": "1",
            "ANANTA_DAILY_STANDALONE": "1",
            "ANANTA_DAILY_PERSISTENT": "1",
            "ANANTA_SESSION_ROLE": "attached",
            "ANANTA_SESSION_BACKEND": "hyprland",
            "ANANTA_DESKTOP": "1",
            "ANANTA_SESSION_PID": "321",
        }
        envs = {
            4242: dict(base_child),
            5151: dict(base_child),  # foreign config path
            5252: dict(base_child, ANANTA_SESSION_ROLE="editor", ANANTA_DAILY="0"),
            5353: dict(base_child, JAY_SHELL_SESSION="1", ANANTA_SESSION_ROLE="lab"),
            5454: dict(base_child, ANANTA_DAILY_PERSISTENT="0"),
            5555: dict(base_child, HYPRLAND_INSTANCE_SIGNATURE="other"),
            5656: {k: v for k, v in base_child.items() if k != "ANANTA_DAILY_STANDALONE"},
            5757: dict(base_child),  # live supervisor is still its parent
            5858: None,  # environ unreadable: fail closed
            5959: dict(base_child, WAYLAND_DISPLAY="wayland-2"),
        }
        rows = [{"pid": pid, "config_path": foreign_cfg if pid == 5151 else own_cfg}
                for pid in sorted(envs)]
        rows.append({"pid": 4242, "config_path": own_cfg})
        alive = {pid: True for pid in envs}
        killed = []
        def fake_qs_proc(pid, qs_bin=None):
            return alive.get(pid, False)
        def fake_kill(pid, sig):
            killed.append((pid, sig))
            alive[pid] = False
        def fake_stat(pid):
            return ("S", 777) if pid == 5757 else ("S", 1)
        def fake_parent(ppid):
            if ppid == 777:
                return b"/usr/bin/python3\0-ISB\0daily_session.py\0_session\0"
            return b"/sbin/init\0"
        sess.rows = Mock(return_value=rows)
        with patch.object(daily, "quickshell_process", side_effect=fake_qs_proc), \
             patch.object(daily, "_process_environ", side_effect=lambda pid: envs.get(pid)), \
             patch.object(daily, "_process_stat", side_effect=fake_stat), \
             patch.object(daily, "_parent_cmdline", side_effect=fake_parent), \
             patch.object(daily.os, "getsid", side_effect=lambda pid: pid), \
             patch.object(daily.os, "kill", side_effect=fake_kill), \
             patch.object(daily, "owners", side_effect=[(None, None), (None, None)]):
            sess.verify()
        self.assertEqual(killed, [(4242, daily.signal.SIGTERM)])
        for pid in envs:
            if pid != 4242:
                self.assertTrue(alive[pid], pid)

    def test_desfazer_ignores_execs_without_ananta_marker_and_repeats(self):
        variants = {
            "original_exact": daily.daily_install.ORIGINAL + b"\n",
            "empty": b"",
            "foreign": b"exec-once = wayland-something\n",
            "variant_without_marker": b"hl.exec_cmd('custom')\nhl.exec_cmd('custom')\n",
        }
        for index, (name, variant) in enumerate(variants.items()):
            with self.subTest(variant=name):
                home = self.root / f"desfazer_{index}"
                home.mkdir(mode=0o700)
                runtime = home / "run"
                runtime.mkdir(mode=0o700)
                ver = daily.daily_install.version(daily.HERE.parent)
                conf_dir = home / ".config" / "hypr"
                conf_dir.mkdir(parents=True, mode=0o700)
                hypr_conf = conf_dir / "hyprland.conf"
                original_conf = b"monitor=,preferred,auto,1\n"
                hypr_conf.write_bytes(original_conf)
                execs = conf_dir / "hyprland" / "execs.lua"
                execs.parent.mkdir(mode=0o700)
                execs.write_bytes(variant)
                base_env = {
                    "HOME": str(home),
                    "XDG_RUNTIME_DIR": str(runtime),
                    "HYPRLAND_INSTANCE_SIGNATURE": "sig_cli",
                    "WAYLAND_DISPLAY": "wayland-1",
                    "XDG_SESSION_TYPE": "wayland",
                    "qsConfig": "end4-pC",
                }
                with patch.dict(os.environ, base_env, clear=True), \
                     patch.object(daily, "desktop_env", return_value=dict(base_env)), \
                     patch.object(daily, "control", return_value=f"standalone:{ver}0"):
                    self.assertEqual(daily.main(["fixar"]), 0)
                unit_path = home / ".config/systemd/user" / daily.daily_install.SYSTEMD_UNIT_NAME
                self.assertTrue(unit_path.is_file())
                for _ in range(2):
                    with patch.dict(os.environ, base_env, clear=True):
                        self.assertEqual(daily.main(["desfazer"]), 0)
                    self.assertFalse(unit_path.exists())
                    self.assertEqual(hypr_conf.read_bytes(), original_conf)
                    self.assertEqual(execs.read_bytes(), variant)

    def test_desfazer_propagates_real_legacy_conflict_before_changing_standalone(self):
        ver = daily.daily_install.version(daily.HERE.parent)
        conf_dir = self.root / ".config" / "hypr"
        conf_dir.mkdir(parents=True, mode=0o700)
        hypr_conf = conf_dir / "hyprland.conf"
        original_conf = b"monitor=,preferred,auto,1\n"
        hypr_conf.write_bytes(original_conf)
        base_env = {
            "HOME": str(self.root),
            "XDG_RUNTIME_DIR": str(self.root),
            "HYPRLAND_INSTANCE_SIGNATURE": "sig_cli",
            "WAYLAND_DISPLAY": "wayland-1",
            "XDG_SESSION_TYPE": "wayland",
            "qsConfig": "end4-pC",
        }
        with patch.dict(os.environ, base_env, clear=True), \
             patch.object(daily, "desktop_env", return_value=dict(base_env)), \
             patch.object(daily, "control", return_value=f"standalone:{ver}0"):
            self.assertEqual(daily.main(["fixar"]), 0)
        execs = conf_dir / "hyprland" / "execs.lua"
        execs.parent.mkdir(mode=0o700)
        damaged = (
            b'hl.exec_cmd("' + daily.daily_install.LOCATION
            + b"0" * 64 + b'/broken")\n'
        )
        execs.write_bytes(damaged)
        unit_path = self.root / ".config/systemd/user" / daily.daily_install.SYSTEMD_UNIT_NAME
        unit_before = unit_path.read_bytes()
        conf_before = hypr_conf.read_bytes()
        self.assertIn(daily.daily_install.HYPRLAND_BLOCK_START, conf_before)
        with patch.dict(os.environ, base_env, clear=True):
            with self.assertRaises(daily.daily_install.Conflict):
                daily.main(["desfazer"])
        self.assertEqual(unit_path.read_bytes(), unit_before)
        self.assertEqual(hypr_conf.read_bytes(), conf_before)
        self.assertEqual(execs.read_bytes(), damaged)

    def test_voltar_cleans_stale_dead_control_socket(self):
        import socket
        base_env = {
            "HOME": str(self.root),
            "XDG_RUNTIME_DIR": str(self.root),
            "HYPRLAND_INSTANCE_SIGNATURE": "sig_stale",
            "WAYLAND_DISPLAY": "wayland-1",
            "XDG_SESSION_TYPE": "wayland",
        }
        sock_path = daily.address(base_env)
        lock_path = sock_path.with_suffix(".lock")
        lock_path.write_bytes(b"")
        with socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET) as server:
            server.bind(str(sock_path))
            server.listen(1)
        self.assertTrue(sock_path.exists())
        with patch.dict(os.environ, base_env, clear=True), \
             patch.object(daily, "desktop_env", return_value=dict(base_env)):
            with self.assertRaises(daily.Refused):
                daily.main(["voltar"])
        self.assertFalse(sock_path.exists())
        self.assertFalse(lock_path.exists())


if __name__ == "__main__":
    unittest.main()
