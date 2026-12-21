"""Portable identity: use only in-process fake peers under a private test root."""
import os
from pathlib import Path
import socket
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import session_identity as mod


class IdentityTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory(prefix="validar-jay-", dir="/tmp")
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.rt=self.root/"runtime"
        self.rt.mkdir(mode=0o700)
        self.env={"MAFU_NESTED":"1", "ANANTA_SESSION_BACKEND":"hyprland",
                  "ANANTA_SESSION_ROLE":"lab",
                  "ANANTA_COMPOSITOR_EXE":str(Path(sys.executable).resolve()),
                  "HYPRLAND_INSTANCE_SIGNATURE":"instance_test",
                  "HOME":str(self.root/"home"), "XDG_STATE_HOME":str(self.root/"state"),
                  "XDG_RUNTIME_DIR":str(self.rt), "WAYLAND_DISPLAY":"wayland-1000",
                  "XDG_SESSION_TYPE":"wayland"}

    def endpoint(self, path):
        server=socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.addCleanup(server.close)
        server.settimeout(.25)
        server.bind(str(path))
        server.listen(64)
        return server

    def bind_session(self, instance="instance_test", display="wayland-1000"):
        display_server=self.endpoint(self.rt/display)
        folder=self.rt/"hypr"/instance
        folder.mkdir(parents=True, mode=0o700, exist_ok=True)
        self.endpoint(folder/".socket2.sock")
        self.endpoint(folder/".socket.sock")
        return display_server

    def test_editor_or_conflict_never_opens_a_socket(self):
        with patch.object(mod, "_peer", side_effect=AssertionError("unexpected IPC")):
            for fields in ({"ANANTA_SESSION_ROLE":"editor"}, {"WAYLAND_SOCKET":"2"},
                           {"WAYLAND_DISPLAY":str(self.rt/"wayland-1000")},
                           {"WAYLAND_DISPLAY":"wayland-2/../wayland-1000"},
                           {"HYPRLAND_INSTANCE_SIGNATURE":""},
                           {"HYPRLAND_INSTANCE_SIGNATURE":"../instance"},
                           {"HOME":"/tmp"}, {"XDG_SESSION_TYPE":"tty"},
                           {"ANANTA_SESSION_ROLE":"managed"},
                           {"ANANTA_SESSION_BACKEND":"jay"},
                           {"JAY_SHELL_SESSION":"1"}, {"MAFU_NESTED":""},
                           {"ANANTA_COMPOSITOR_EXE":""},
                           {"ANANTA_COMPOSITOR_EXE":"relative/python"}):
                with self.subTest(fields=fields):
                    self.assertFalse(mod.identify(self.env|fields)["identityValid"])
            self.assertFalse(mod.identify({})["identityValid"])
            self.rt.chmod(0o755)
            try:
                self.assertFalse(mod.identify(self.env)["identityValid"])
            finally:
                self.rt.chmod(0o700)

    def test_jay_sessions_are_rejected_fail_closed(self):
        with patch.object(mod, "_peer", side_effect=AssertionError("unexpected connection")):
            for fields in ({"JAY_SHELL_SESSION":"1"},
                           {"ANANTA_SESSION_BACKEND":"jay"},
                           {"JAY_SHELL_SESSION":"1", "ANANTA_SESSION_ROLE":"managed",
                            "MAFU_JAY":sys.executable}):
                with self.subTest(fields=fields):
                    self.assertEqual(mod.identify(self.env|fields),
                        dict(version=1,backend="none",role="editor",identityValid=False,
                             reason="unknown-context"))
            legacy={"JAY_SHELL_SESSION":"1","ANANTA_SESSION_ROLE":"managed",
                    "MAFU_JAY":sys.executable,"HOME":str(self.root/"home"),
                    "XDG_RUNTIME_DIR":str(self.rt),"WAYLAND_DISPLAY":"wayland-1000"}
            self.assertEqual(mod.identify(legacy),
                dict(version=1,backend="none",role="editor",identityValid=False,
                     reason="unknown-context"))

    def test_tagged_socket_validated_without_writing_anything(self):
        server=self.bind_session()
        self.assertEqual(mod.identify(self.env),
            dict(version=1,backend="hyprland",role="lab",identityValid=True,reason=""))
        with server.accept()[0] as conn:
            conn.settimeout(.25)
            self.assertEqual(conn.recv(1),b"")

    def test_foreign_binary_symlinks_and_missing_display_rejected(self):
        self.assertFalse(mod.identify(self.env)["identityValid"])
        self.bind_session()
        self.assertTrue(mod.identify(self.env)["identityValid"])
        self.assertFalse(mod.identify(self.env|{"ANANTA_COMPOSITOR_EXE":"/usr/bin/false"})["identityValid"])
        (self.rt/"wayland-99").symlink_to("wayland-1000")
        self.assertFalse(mod.identify(self.env|{"WAYLAND_DISPLAY":"wayland-99"})["identityValid"])

    def test_managed_context_requires_positive_matching_owner(self):
        self.bind_session()
        managed=self.env|{"MAFU_NESTED":"", "ANANTA_SESSION_ROLE":"managed",
                          "ANANTA_SESSION_PID":str(os.getpid())}
        self.assertEqual(mod.identify(managed)["role"],"managed")
        self.assertEqual(mod.identify(managed)["backend"],"hyprland")
        for value in ("-2", "0", "", "99999999", "123456789012", "1"):
            with self.subTest(owner=value):
                self.assertFalse(mod.identify(managed|{"ANANTA_SESSION_PID":value})["identityValid"])

    def test_hyprland_checks_both_channel_peers(self):
        self.endpoint(self.rt/"wayland-1000")
        folder=self.rt/"hypr/instance_test"
        folder.mkdir(parents=True,mode=0o700)
        self.endpoint(folder/".socket2.sock")
        self.assertFalse(mod.identify(self.env)["identityValid"])
        self.endpoint(folder/".socket.sock")
        self.assertEqual(mod.identify(self.env)["backend"],"hyprland")
        pid=os.getpid()
        for order in ([pid,pid+1],[pid,pid,pid+1]):
            with patch.object(mod,"_peer",side_effect=order):
                self.assertEqual(mod.identify(self.env)["reason"],"wrong-instance")
        with patch.object(mod,"_peer",side_effect=AssertionError("not an instance")):
            for signature in ("", "../test", "a/b", "."):
                self.assertFalse(mod.identify(self.env|{"HYPRLAND_INSTANCE_SIGNATURE":signature})["identityValid"])

    def test_attach_uses_only_the_existing_peer_and_exact_executable(self):
        for tag in ("wayland-1000","hypr/existing/.socket.sock","hypr/existing/.socket2.sock"):
            path=self.rt/tag
            path.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
            self.endpoint(path)
        env={**self.env, "MAFU_NESTED":"","HYPRLAND_INSTANCE_SIGNATURE":"existing"}
        selected=mod.hyprland_desktop(env,sys.executable)
        self.assertEqual(selected["ANANTA_SESSION_PID"], str(os.getpid()))
        self.assertEqual(selected["ANANTA_SESSION_ROLE"], "attached")
        self.assertEqual(selected["ANANTA_DESKTOP"], "1")
        self.assertNotIn("ANANTA_DESKTOP", env)
        with self.assertRaises(ValueError):
            mod.hyprland_desktop(env,"/usr/bin/false")
        for legacy in ({"JAY_SHELL_SESSION":"1"}, {"JAY_SHELL_SESSION":"true"}):
            with self.subTest(legacy=legacy), self.assertRaises(ValueError):
                mod.hyprland_desktop({**env,**legacy},sys.executable)
        nested=mod.hyprland_desktop({**env,"MAFU_NESTED":"1"},sys.executable)
        self.assertEqual(nested["ANANTA_SESSION_ROLE"], "lab")
        self.assertNotIn("ANANTA_SESSION_PID", nested)

    def test_running_compositor_accepted_across_atomic_binary_upgrade(self):
        proc_exe=Path("/proc")/str(os.getpid())/"exe"
        executable=Path(sys.executable).resolve(strict=True)
        self.assertTrue(mod._same_executable(proc_exe,executable))
        # Simulate a read-only system release even in a single-user namespace
        # or a user-owned Python environment. Preserve the real file type.
        running=proc_exe.resolve(strict=True)
        release={running,*running.parents}
        original=Path.stat
        def release_stat(path, *args, **kwargs):
            info=original(path,*args,**kwargs)
            if path not in release:
                return info
            values=list(info)
            values[0] &= ~0o022
            values[4] = 0
            return os.stat_result(values)
        with patch.object(mod.os.path,"samefile",return_value=False), \
                patch.object(Path,"stat",release_stat), \
                patch.object(Path,"lstat",lambda path:release_stat(path,follow_symlinks=False)):
            self.assertTrue(mod._same_executable(proc_exe,executable))
            renamed=self.root/"other-name"
            self.assertFalse(mod._same_executable(proc_exe,renamed))
            with patch.object(mod.binaries,"_trusted_dir",return_value=False):
                self.assertFalse(mod._same_executable(proc_exe,executable))
        fake=self.root/"proc"
        fake.mkdir()
        binary=self.root/executable.name
        binary.write_bytes(b"#!/bin/sh\n")
        binary.chmod(0o755)
        (fake/"exe").symlink_to(binary)
        self.assertFalse(mod._same_executable(fake/"exe",executable))

    def test_attach_refuses_mixed_or_ambiguous_sessions(self):
        with patch.object(mod,"_peer",side_effect=AssertionError("unexpected connection")):
            base={**self.env,"MAFU_NESTED":"", "HYPRLAND_INSTANCE_SIGNATURE":"sample"}
            for more in ({"WAYLAND_DISPLAY":"../other"}, {"HYPRLAND_INSTANCE_SIGNATURE":""},
                         {"WAYLAND_SOCKET":""},{"JAY_SHELL_SESSION":"1"},{"XDG_SESSION_TYPE":"x11"}):
                with self.subTest(more=more), self.assertRaises(ValueError):
                    mod.hyprland_desktop({**base,**more},sys.executable)

    def test_watch_stops_on_socket_replacement_or_parent_close(self):
        import json
        import select
        import subprocess
        folder=self.rt/"hypr"/"watch"
        folder.mkdir(parents=True,mode=0o700)
        self.endpoint(folder/".socket.sock")
        self.endpoint(folder/".socket2.sock")
        for number in (1,2):
            path=self.rt/("wayland-"+str(number))
            self.endpoint(path)
            with subprocess.Popen([sys.executable,"-I","-S","-B",mod.__file__,"--watch"],
                    stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                    env=self.env|{"WAYLAND_DISPLAY":path.name,
                                  "HYPRLAND_INSTANCE_SIGNATURE":"watch",
                                  "MAFU_NESTED":"1"}) as child:
                try:
                    self.assertTrue(select.select([child.stdout],[],[],3)[0])
                    reply=json.loads(child.stdout.readline())
                    self.assertTrue(reply["identityValid"])
                    self.assertTrue(0<reply["generation"]<=2147483645)
                    self.assertIsNone(child.poll())
                    if number==1:
                        path.rename(self.rt/"retired")
                        self.endpoint(path)
                    else:
                        child.stdin.close()
                    self.assertEqual(child.wait(timeout=2),0)
                    self.assertEqual(child.stdout.read(),b"")
                finally:
                    if child.poll() is None:
                        child.terminate()
                        child.wait(timeout=2)

    def preview(self):
        # All three peers are in this test process. Production namespace
        # detection is deliberately *not* relaxed in the launcher.
        for name in ("wayland-1000","hypr/fake/.socket.sock","hypr/fake/.socket2.sock"):
            path=self.rt/name
            path.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
            self.endpoint(path)
        return mod.hyprland_desktop(self.env|{"ANANTA_GUEST":"1",
                                  "HYPRLAND_INSTANCE_SIGNATURE":"fake"},sys.executable)

    def test_preview_does_not_enable_retry_just_from_env_flags(self):
        env=self.preview()
        with patch.object(mod,"_peer",side_effect=AssertionError("unexpected IPC")):
            for fields in ({},{"ANANTA_SESSION_ROLE":"attached"},{"MAFU_NESTED":""},
                           {"ANANTA_SESSION_BACKEND":"jay"},{"ANANTA_GUEST":"0"}, {"WAYLAND_SOCKET":"7"}):
                self.assertFalse(mod.can_retry(env|fields|{"ANANTA_LAB_PIN":"1:2:3"}))

    def test_preview_rechecks_both_api_peers_and_display_inode(self):
        env=self.preview()
        with patch.object(mod,"recovery_lab",return_value=True):
            env["ANANTA_LAB_PIN"]=mod.display_pin(env)
            self.assertTrue(mod.can_retry(env))
            for api in (".socket.sock",".socket2.sock"):
                original=mod._peer
                with patch.object(mod,"_peer",side_effect=lambda p:os.getpid()+1 if p.name==api else original(p)):
                    self.assertFalse(mod.can_retry(env))
            display=self.rt/"wayland-1000"
            display.rename(self.rt/"retired")
            self.endpoint(display)
            self.assertFalse(mod.can_retry(env))
            self.assertFalse(mod.identify(env)["identityValid"])

    def test_explicit_request_only_no_respawn_and_no_parallel_shell(self):
        import session
        env=self.preview()
        with patch.object(mod,"recovery_lab",return_value=True):
            for status in (0, 1, -15):
                with patch.object(session,"preview_child",return_value=status) as launch:
                    self.assertEqual(session.recovery_preview(env),status)
                    launch.assert_called_once()
            with patch.object(session,"preview_child",side_effect=[75,0]) as launch:
                self.assertEqual(session.recovery_preview(env),0)
                self.assertEqual(launch.call_count,2)
                a,b=[c.args[0] for c in launch.call_args_list]
                self.assertEqual(a["ANANTA_LAB_PIN"],b["ANANTA_LAB_PIN"])
            def first(child):
                with self.assertRaises(BlockingIOError):
                    session.recovery_preview(env)
                return 0
            with patch.object(session,"preview_child",side_effect=first):
                self.assertEqual(session.recovery_preview(env),0)
            (self.rt/"hypr/fake/.socket2.sock").rename(self.rt/"retired")
            with patch.object(session,"preview_child",side_effect=AssertionError("stale")):
                with self.assertRaises(ValueError):
                    session.recovery_preview(env)

    def test_recheck_race_falls_back_to_editor_only_on_same_display(self):
        import session
        env=self.preview()
        for target in ("hypr/fake/.socket2.sock","wayland-1000"):
            called=[]
            def lose_peer(child):
                called.append(child)
                if len(called)==1:
                    (self.rt/target).rename(self.rt/"retired")
                    return 75
                self.assertNotIn("ANANTA_LAB_PIN",child)
                self.assertNotIn("HYPRLAND_INSTANCE_SIGNATURE",child)
                self.assertNotIn("ANANTA_DESKTOP",child)
                self.assertEqual(mod.identify(child)["role"],"editor")
                return 0
            with patch.object(mod,"recovery_lab",return_value=True), patch.object(session,"preview_child",side_effect=lose_peer):
                if target=="wayland-1000":
                    with self.assertRaises((OSError,ValueError)):
                        session.recovery_preview(env)
                    self.assertEqual(len(called),1)
                else:
                    self.assertEqual(session.recovery_preview(env),0)
                    self.assertEqual(len(called),2)
            (self.rt/"retired").rename(self.rt/target)
