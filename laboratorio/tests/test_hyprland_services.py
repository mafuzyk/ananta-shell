"""Only fabricated IPC results and an unconnected socket in a private tmpdir."""
from pathlib import Path
import io
import json
import socket
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"adapters/hyprland"))
import service_owner as owner
import workspace
from hypr_bindings import Bindings,PREFIX
from synthetic_binaries import synthetic_binaries


class ServiceOwnerTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.socket=self.root/"bus"
        sock=socket.socket(socket.AF_UNIX)
        self.addCleanup(sock.close)
        sock.bind(str(self.socket))
        self.env={"ANANTA_SESSION_ROLE":"lab","XDG_RUNTIME_DIR":str(self.root),"DBUS_SESSION_BUS_ADDRESS":"unix:path="+str(self.socket)}
        self.run=Mock(return_value=subprocess.CompletedProcess([],0,b"b true\n"))

    def test_shared_cli_keeps_service_reply_separate_from_focus(self):
        # The service only verifies the peer, then prints its own one-line
        # protocol. It must not query the compositor or emit an action status.
        peer=Mock(pid=101,peers={})
        args=json.dumps({"target":"notices","stamp":"a"*64}).encode()+b"\n"
        with patch.object(workspace,"Connection",return_value=peer), \
                patch.object(workspace.session_identity,"endpoint_stamp",return_value="a"*64), \
                patch.object(owner,"query",return_value="external"), \
                patch.object(workspace.signal,"signal"), patch.object(workspace.signal,"setitimer"), \
                patch.object(sys,"stdin",io.TextIOWrapper(io.BytesIO(args))), \
                patch.object(sys,"stdout",new_callable=io.StringIO) as out, self.assertRaises(SystemExit) as done:
            owner.main(owner.valid,owner.report)
        self.assertEqual((done.exception.code,out.getvalue()),(0,"external\n"))
        peer.query.assert_not_called()
        peer.apply.assert_not_called()

    def test_ask_only_bus_for_one_known_name_with_activation_off(self):
        for action,name in [("notices","org.freedesktop.Notifications"),
                            ("clipboard","org.kde.klipper"),("capture","org.freedesktop.portal.Desktop"),
                            ("region","org.freedesktop.portal.Desktop")]:
            with self.subTest(action=action), \
                    synthetic_binaries(owner.binaries, ("busctl",)):
                self.assertEqual(owner.query(action,self.env,self.run),"external")
                argv=self.run.call_args.args[0]
                self.assertEqual(argv[0],"/usr/bin/busctl")
                self.assertEqual(argv[-7:],["call","org.freedesktop.DBus","/org/freedesktop/DBus",
                                             "org.freedesktop.DBus","NameHasOwner","s",name])
                self.assertIn("--auto-start=no",argv)
                self.assertIn("--allow-interactive-authorization=no",argv)
                self.assertIn("--address="+self.env["DBUS_SESSION_BUS_ADDRESS"],argv)
                self.assertFalse(self.run.call_args.kwargs.get("shell"))
                self.assertLessEqual(self.run.call_args.kwargs["timeout"],1)
                self.assertNotIn("DBUS_SESSION_BUS_ADDRESS",self.run.call_args.kwargs["env"])
        self.assertEqual(self.run.call_count,4)

    def test_absent_is_not_unknown_or_interrupted(self):
        with synthetic_binaries(owner.binaries, ("busctl",)):
            self.run.return_value=subprocess.CompletedProcess([],0,b"b false\n")
            self.assertEqual(owner.query("notices",self.env,self.run),"absent")
            for code,data in ((1,b"b false\n"),(0,b"b true\nother"),(0,b""),(0,b"unexpected")):
                self.run.return_value=subprocess.CompletedProcess([],code,data)
                self.assertEqual(owner.query("notices",self.env,self.run),"unknown")
            self.run.side_effect=subprocess.TimeoutExpired([],1)
            self.assertEqual(owner.query("capture",self.env,self.run),"unknown")

    def test_no_guessing_desktop_default_or_escaped_bus(self):
        for role in ("attached","editor","managed",""):
            self.assertEqual(owner.query("notices",dict(self.env,ANANTA_SESSION_ROLE=role),self.run),"unknown")
        for addr in ("","autolaunch:","unix:path=/run/user/1000/bus",self.env["DBUS_SESSION_BUS_ADDRESS"]+";autolaunch:"):
            self.assertEqual(owner.query("notices",dict(self.env,DBUS_SESSION_BUS_ADDRESS=addr),self.run),"unknown")
        for kind in ("org.example.App","actions",None,{},["clipboard"]):
            self.assertEqual(owner.query(kind,self.env,self.run),"unknown")
        self.root.chmod(0o755)
        self.assertEqual(owner.query("notices",self.env,self.run),"unknown")
        self.root.chmod(0o700)
        self.socket.rename(self.root/"old")
        self.socket.symlink_to(self.root/"old")
        self.assertEqual(owner.query("notices",self.env,self.run),"unknown")
        self.run.assert_not_called()

    def test_missing_trusted_busctl_or_empty_path_fails_closed(self):
        with patch.object(owner.binaries, "resolve", return_value=None):
            self.assertEqual(owner.query("notices", self.env, self.run), "unknown")
        with patch.object(owner.binaries, "resolve", return_value="/usr/bin/busctl"), \
                patch.object(owner.binaries, "trusted_path", return_value=""):
            self.assertEqual(owner.query("notices", self.env, self.run), "unknown")
        self.run.assert_not_called()

    def test_child_path_uses_trusted_path_only(self):
        with patch.object(owner.binaries, "resolve", return_value="/usr/bin/busctl"), \
                patch.object(owner.binaries, "trusted_path", return_value="/trusted/bin"):
            self.assertEqual(owner.query("notices", self.env, self.run), "external")
        self.assertEqual(self.run.call_args.kwargs["env"]["PATH"], "/trusted/bin")

    def test_lose_ability_to_answer_after_socket_disappears(self):
        called=[]
        def withdraw(*_,**__):
            called.append(True)
            self.socket.rename(self.root/"withdrawn")
            return subprocess.CompletedProcess([],0,b"b true\n")
        with synthetic_binaries(owner.binaries, ("busctl",)):
            self.assertEqual(owner.query("clipboard",self.env,withdraw),"unknown")
        self.assertEqual(called,[True])


class ShortcutMapTests(unittest.TestCase):
    def test_never_suggest_action_of_a_foreign_binding(self):
        bindings=Bindings({"shell_settings":{"kind":"key"}},
                          [dict(modmask=64,key="V",description="External",arg="discard me"),
                           dict(modmask=65,key="v",description=PREFIX+"shell_settings"),
                           dict(modmask=0,keycode=106)])
        self.assertEqual(bindings.service_keys(),{"clipboard":"occupied","notices":"occupied",
                                                 "region":"unseen","capture":"uncertain"})
        self.assertEqual(bindings.values,{"shell_settings":"logo-shift-v"})
        self.assertFalse(bindings.script({}))
        self.assertEqual(bindings.foreign,{(64,"v")})

    def test_region_and_print_are_distinct(self):
        bindings=Bindings({},[dict(modmask=65,key="S"),dict(modmask=0,key="Print")])
        self.assertEqual(bindings.service_keys(),{"clipboard":"unseen","notices":"unseen",
                                                 "region":"occupied","capture":"occupied"})
