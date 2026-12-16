"""Synthetic data only. These tests never connect to a desktop or clipboard."""
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import clipboard as clip
import clip_session as session


def text(value):
    return {"event": "text", "text": value}


class HolderCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.path = self.folder / "clip.sock"
        # A pipe read end behaves like the compositor pidfd for this test.
        self.life, self.end = os.pipe()
        self.addCleanup(os.close, self.life)
        self.handles = []
        self.addCleanup(self.cleanup)

    def cleanup(self):
        if self.end >= 0:
            os.close(self.end)
            self.end = -1
        for handle in self.handles:
            handle.close()
            if handle.child:
                self.assertEqual(handle.child.wait(timeout=3), 0)
        self.assertFalse(self.path.exists())

    def cache(self, channel):
        cache = clip.Originals(channel)
        self.addCleanup(cache.close)
        return cache

    def connect(self, path=None, watch=None, tools=None):
        handle = session.Channel.open(path or self.path, self.life, watch=watch, tools=tools)
        self.handles.append(handle)
        return handle

    def monitor(self, name="lock"):
        """Fake independent lock monitor speaking the helper's L/U/N protocol."""
        ctl = self.folder / (name + ".ctl")
        os.mkfifo(ctl, 0o600)
        script = self.folder / (name + ".py")
        script.write_text(
            "#!" + sys.executable + "\n"
            "import os,select,sys\n"
            f"fd=os.open({str(ctl)!r}, os.O_RDWR|os.O_NONBLOCK)\n"
            "os.write(1,b'U')\n"
            "while True:\n"
            "    select.select([fd],[],[])\n"
            "    data=os.read(fd,1)\n"
            "    if data==b'X': sys.exit(0)\n"
            "    if data==b'N':\n"
            "        os.write(1,b'N'); sys.exit(0)\n"
            "    if data in (b'L',b'U'): os.write(1,data)\n")
        script.chmod(0o700)
        return {"ANANTA_CLIPBOARD_HELPER": str(script)}, ctl

    def signal(self, ctl, data):
        with open(ctl, "wb", buffering=0) as stream:
            stream.write(data)

    def wait_gone(self, path=None):
        path = path or self.path
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline:
            if not path.exists():
                return
            time.sleep(0.01)
        self.fail("holder did not exit")

    def wait(self, predicate):
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline:
            if predicate():
                return
            time.sleep(0.01)
        self.fail("condition not reached")


class SessionTests(HolderCase):
    def test_only_acknowledged_items_survive_a_new_process(self):
        watch, _ = self.monitor()
        sender = self.connect(watch=watch)
        cache = self.cache(sender)
        one = cache.offer(text("A\n🦊"))
        cache.offer(text("paused or excluded"))
        two = cache.offer(text("new"))
        cache.commit([[one, 100, True], [two, 200, False]], True)
        sender.close()
        receiver = self.connect()
        with patch("sys.stdout", new_callable=io.StringIO) as out:
            self.cache(receiver).resume(False)
        events = [json.loads(line) for line in out.getvalue().splitlines()]
        self.assertEqual([(e["text"],e["time"],e["pinned"]) for e in events[:-1]],
                         [("A\n🦊",100,True), ("new",200,False)])
        self.assertEqual(events[-1]["event"], "resumed")
        self.assertIs(events[-1]["paused"], True)
        self.assertTrue(self.path.is_socket())
        self.assertFalse(list(self.path.parent.glob("*.json")))

    def test_original_image_survives_without_placing_bytes_in_qml(self):
        watch, _ = self.monitor()
        blob = b"original-image\0\nmetadata"
        sender = self.connect(watch=watch)
        first = self.cache(sender)
        preview = dict(preview="data:image/webp;base64,AAAA",width=32,height=24,
                       mime="image/png",size=len(blob))
        record = first.remember("image/png",blob,preview)
        token = first.offer(dict(event="image",**record))
        first.commit([[token, 1234, True]], False)
        sender.close()
        receiver = self.connect()
        second = self.cache(receiver)
        with patch("sys.stdout", new_callable=io.StringIO) as out:
            second.resume(True)
        event = json.loads(out.getvalue().splitlines()[0])
        self.assertNotIn("metadata", out.getvalue())
        self.assertEqual(event["preview"], preview["preview"])
        mime, mapped = second.items[event["key"]]
        self.assertEqual((mime, bytes(mapped)), ("image/png", blob))
        def write(cmd, *, stdin, **options):
            self.assertEqual(stdin.read(), blob)
            self.assertEqual(cmd, ["/test/wl-copy","--type","image/png"])
        with patch.object(clip,"_tool",return_value="/test/wl-copy"), patch.object(clip.subprocess,"run",side_effect=write):
            self.assertTrue(second.copy(event["key"],{}))
        self.assertIn(event["key"],second.pins)
        receiver.close()
        # Switching the device to text-only purges previously accepted images.
        third = self.cache(self.connect())
        with patch("sys.stdout", new_callable=io.StringIO) as out:
            third.resume(False)
        self.assertFalse(third.items)
        self.assertNotIn("preview",out.getvalue())

    def test_removing_pins_clear_and_session_isolation(self):
        watch, _ = self.monitor()
        a = self.connect(watch=watch)
        b = self.connect(self.path.with_name("other.sock"))
        cache = self.cache(a)
        one = cache.offer(text("one"))
        two = cache.offer(text("two"))
        cache.commit([[one,10,True],[two,20,False]],False)
        cache.commit([[two,20,False]],False)
        a.close()
        self.assertEqual(b.read(), ([],False))
        active = self.connect()
        with patch("sys.stdout",new_callable=io.StringIO) as out:
            after = self.cache(active)
            after.resume(False)
        self.assertNotIn('"one"',out.getvalue())
        self.assertIn('"two"',out.getvalue())
        after.commit([],False)
        active.close()
        self.assertEqual(self.connect().read(), ([],False))

    def test_lock_revokes_old_writer_then_logout_drops_everything(self):
        watch, ctl = self.monitor()
        first = self.connect(watch=watch)
        cache = self.cache(first)
        token = cache.offer(text("before lock"))
        cache.commit([[token,1,False]],False)
        self.signal(ctl, b"L")
        def revoked():
            try:
                cache.commit([[token,1,False]],False)
            except OSError:
                return True
            return False
        self.wait(revoked)
        self.signal(ctl, b"U")
        time.sleep(0.1)
        after = self.connect()
        self.assertEqual(after.read(), ([],False))
        os.close(self.end)
        self.end = -1
        self.assertEqual(self.handles[0].child.wait(timeout=3),0)
        self.assertFalse(self.path.exists())

    def test_forget_removes_history_when_no_reader_is_attached(self):
        watch, _ = self.monitor()
        first = self.connect(watch=watch)
        cache = self.cache(first)
        token = cache.offer(text("to erase"))
        cache.commit([[token, 1, False]], False)
        first.close()
        session.forget(self.path)
        self.assertFalse(self.path.exists())
        fresh = self.connect()
        self.assertEqual(fresh.read(), ([], False))

    def test_holder_expires_items_even_without_a_reader(self):
        watch, _ = self.monitor()
        sender = self.connect(watch=watch)
        first = self.cache(sender)
        now = int(time.time()*1000)
        stale = first.offer(text("expired"))
        pinned = first.offer(text("pinned"))
        first.commit([[pinned, now-61000, True],[stale, now-60000, False]], False, 60000, True)
        sender.close()
        second = self.cache(self.connect())
        with patch("sys.stdout", new_callable=io.StringIO) as out:
            second.resume(False)
        self.assertNotIn("expired", out.getvalue())
        self.assertIn("pinned", out.getvalue())

    def test_switching_to_text_only_preserves_pending_text_expiration(self):
        watch, _ = self.monitor()
        first = self.cache(self.connect(watch=watch))
        blob = b"image"
        row = first.remember("image/png", blob, dict(mime="image/png", size=len(blob)))
        a = first.offer(text("will expire"))
        b = first.offer(dict(event="image", **row))
        now = time.time_ns() // 1_000_000
        first.commit([[a, now, False], [b, now, False]], False, 700)
        first.close()
        second = self.cache(self.connect())
        with patch("sys.stdout", new_callable=io.StringIO) as out:
            second.resume(False)
        self.assertIn("will expire", out.getvalue())
        # Stop the UI before its first checkpoint.
        second.close()
        time.sleep(.8)
        self.assertEqual(self.connect().read(), ([], False))

    def test_memory_bounds_and_private_socket(self):
        channel = self.connect()
        self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)
        original = self.cache(channel)
        tokens = [original.offer(text(str(i))) for i in range(120)]
        self.assertEqual(len(original.pending),100)
        original.commit([[t, 10, False] for t in tokens[-100:]],False)
        self.assertEqual(len(original.saved),100)
        self.assertFalse(original.pending)
        with self.assertRaises(OSError):
            os.write(next(iter(original.saved.values())),b"change")
        original.commit([],False)
        self.assertFalse(original.saved)

    def test_history_never_outlives_the_shell_without_a_lock_monitor(self):
        # Jay and older Hyprland holders have no independent lock signal.
        first = self.connect()
        cache = self.cache(first)
        token = cache.offer(text("private"))
        cache.commit([[token, 1, False]], False)
        child = first.child
        first.close()
        self.wait_gone()
        self.assertEqual(child.wait(timeout=3), 0)
        fresh = self.connect()
        self.assertEqual(fresh.read(), ([], False))

    def test_monitor_loss_discards_history(self):
        watch, ctl = self.monitor()
        first = self.connect(watch=watch)
        cache = self.cache(first)
        token = cache.offer(text("private"))
        cache.commit([[token, 1, False]], False)
        self.signal(ctl, b"X")  # helper dies: no one can report a future lock
        self.wait_gone()
        fresh_watch, _ = self.monitor("lock2")
        fresh = self.connect(watch=fresh_watch)
        self.assertEqual(fresh.read(), ([], False))

    def test_unsupported_lock_notifier_behaves_like_no_monitor(self):
        ctl = self.folder / "none.ctl"
        os.mkfifo(ctl, 0o600)
        script = self.folder / "none.py"
        script.write_text(
            "#!" + sys.executable + "\n"
            "import os\nos.write(1,b'N')\n")
        script.chmod(0o700)
        watch = {"ANANTA_CLIPBOARD_HELPER": str(script)}
        first = self.connect(watch=watch)
        cache = self.cache(first)
        token = cache.offer(text("private"))
        cache.commit([[token, 1, False]], False)
        child = first.child
        first.close()
        self.wait_gone()
        self.assertEqual(child.wait(timeout=3), 0)
        self.assertEqual(self.connect().read(), ([], False))

    def test_same_uid_stranger_cannot_load_displace_or_clear(self):
        watch, _ = self.monitor()
        legit = self.connect(watch=watch)
        cache = self.cache(legit)
        token = cache.offer(text("secret"))
        cache.commit([[token, 5, False]], False)
        code = (
            "import json,os,socket,sys\n"
            "out=[]\n"
            "for cmd in (b'load',b'forget'):\n"
            "    s=socket.socket(socket.AF_UNIX,socket.SOCK_SEQPACKET); s.settimeout(1.5); s.connect(sys.argv[1])\n"
            "    try:\n"
            "        s.sendall(cmd)\n"
            "        try: data,fds,_,_=socket.recv_fds(s,8192,8)\n"
            "        except OSError: data,fds=b'',[]\n"
            "        out.append([cmd.decode(),data.decode('latin1'),len(fds)])\n"
            "        for fd in fds: os.close(fd)\n"
            "    finally: s.close()\n"
            "print(json.dumps(out))\n")
        result = subprocess.run([sys.executable, "-c", code, str(self.path)], capture_output=True,
                                text=True, timeout=5, check=True)
        self.assertEqual(json.loads(result.stdout), [["load", "", 0], ["forget", "", 0]])
        rows, paused = legit.read()
        try:
            self.assertIs(paused, False)
            self.assertEqual(len(rows), 1)
        finally:
            session._close([row[0] for row in rows])
        # Closing the active reader does not let a stranger take its place.
        legit.close()
        again = subprocess.run([sys.executable, "-c", code, str(self.path)], capture_output=True,
                               text=True, timeout=5, check=True)
        self.assertEqual(json.loads(again.stdout), [["load", "", 0], ["forget", "", 0]])
        replacement = self.connect()
        rows, _ = replacement.read()
        try:
            self.assertEqual(len(rows), 1)
        finally:
            session._close([row[0] for row in rows])

    def test_jay_endpoint_uses_the_selected_compositor(self):
        env={"MAFU_JAY":"/usr/bin/jay","JAY_SHELL_SESSION":"1","XDG_RUNTIME_DIR":str(self.path.parent)}
        def pin(env):
            self.assertEqual(env["ANANTA_COMPOSITOR_EXE"],"/usr/bin/jay")
            return "1234:2:8"
        with patch("session_identity.identify",return_value={"identityValid":True,"role":"managed","backend":"jay"}), \
             patch("session_identity.display_pin",side_effect=pin):
            socket_path, pid = session.endpoint(env)
            self.assertEqual(socket_path.parent,self.path.parent)
            self.assertEqual(pid,1234)
        self.assertNotIn("ANANTA_COMPOSITOR_EXE",env)

    def test_invalid_or_nested_context_does_not_share_a_session(self):
        with patch("session_identity.identify",return_value={"identityValid":False}):
            self.assertIsNone(session.endpoint({}))
            self.assertIsNone(session.endpoint({"MAFU_NESTED":"1"}))
        self.assertIsNone(session.endpoint({"MAFU_NESTED":"1","ANANTA_SESSION_ROLE":"lab"}))

    def test_foreign_path_is_not_replaced(self):
        self.path.write_text("untouched")
        with self.assertRaises(OSError):
            self.connect()
        self.assertEqual(self.path.read_text(),"untouched")
        self.path.unlink()


class QuickshellIdentityTests(HolderCase):
    """Clients must come from a Quickshell instance registered in its own IPC."""

    def setUp(self):
        super().setUp()
        self.state = self.folder / "qs-pid"
        self.config = self.folder / "qs-config"
        self.config.write_text("/synthetic/first/shell.qml")
        self.state.write_text(str(os.getppid()))
        qs = self.folder / "fake-qs"
        qs.write_text(
            "#!" + sys.executable + "\n"
            "import json,sys\n"
            "if sys.argv[1:3]!=['list','--all']: sys.exit(2)\n"
            "try: pid=int(open(" + repr(str(self.state)) + ").read())\n"
            "except Exception: pid=0\n"
            "config=open(" + repr(str(self.config)) + ").read().strip()\n"
            "print(json.dumps([{'pid':pid,'config_path':config}]))\n")
        qs.chmod(0o700)
        self.tools = {"ANANTA_QS": str(qs), "XDG_RUNTIME_DIR": str(self.folder)}
        self.watch, self.ctl = self.monitor()
        self.host = self.folder / "host.py"
        self.host.write_text(
            "#!" + sys.executable + "\n"
            "import subprocess,sys\n"
            "state,*cmd=sys.argv[1:]\n"
            "open(state,'w').write(str(__import__('os').getpid()))\n"
            "sys.exit(subprocess.run(cmd).returncode)\n")
        self.host.chmod(0o700)
        self.worker = self.folder / "worker.py"
        self.worker.write_text(
            "#!" + sys.executable + "\n"
            "import json,os,sys\n"
            "sys.path.insert(0," + repr(str(Path(__file__).resolve().parents[1])) + ")\n"
            "import clipboard as clip, clip_session as session\n"
            "path,watch,mode,value=sys.argv[1:5]\n"
            "tools={'ANANTA_QS':os.environ['FAKE_QS'],'XDG_RUNTIME_DIR':os.environ['FAKE_RUNTIME']}\n"
            "env={'ANANTA_CLIPBOARD_HELPER':watch} if watch else {}\n"
            "try:\n"
            "    if mode=='forget':\n"
            "        session.forget(__import__('pathlib').Path(path)); print(json.dumps({'ok':True,'mode':'forget'}))\n"
            "        sys.exit(0)\n"
            "    channel=session.Channel.open(__import__('pathlib').Path(path),os.pidfd_open(os.getppid()),env,tools)\n"
            "    if mode=='write':\n"
            "        cache=clip.Originals(channel)\n"
            "        token=cache.offer({'event':'text','text':value})\n"
            "        cache.commit([[token,7,False]],False)\n"
            "        cache.close()\n"
            "        print(json.dumps({'ok':True,'mode':'write'}))\n"
            "    elif mode=='load':\n"
            "        rows,paused=channel.read()\n"
            "        texts=[]\n"
            "        for fd,*meta in rows:\n"
            "            try:\n"
            "                row,blob=session.unpack(fd,0); texts.append(row.get('text'))\n"
            "            finally: os.close(fd)\n"
            "        print(json.dumps({'ok':True,'texts':texts,'paused':paused}))\n"
            "        channel.close()\n"
            "    else:\n"
            "        raise ValueError(mode)\n"
            "except Exception as error:\n"
            "    print(json.dumps({'ok':False,'error':type(error).__name__}))\n")
        self.worker.chmod(0o700)

    def run_worker(self, mode, value="", direct=False):
        env = dict(os.environ, FAKE_QS=self.tools["ANANTA_QS"], FAKE_RUNTIME=self.tools["XDG_RUNTIME_DIR"])
        cmd = [sys.executable, str(self.worker), str(self.path),
               self.watch["ANANTA_CLIPBOARD_HELPER"], mode, value]
        if not direct:
            cmd = [sys.executable, str(self.host), str(self.state), *cmd]
        result = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=8)
        return json.loads(result.stdout.strip().splitlines()[-1])

    def test_registered_shell_can_reconnect_but_other_parents_and_configs_cannot(self):
        # The test process itself is the parent listed by the fake registry.
        first = self.connect(watch=self.watch, tools=self.tools)
        cache = self.cache(first)
        token = cache.offer(text("kept"))
        cache.commit([[token, 7, False]], False)
        first.close()
        # A second process promoted to the same configuration path may resume.
        loaded = self.run_worker("load")
        self.assertEqual(loaded, {"ok": True, "texts": ["kept"], "paused": False})
        # A child of the test process has a different parent and is refused.
        refused = self.run_worker("load", direct=True)
        self.assertFalse(refused["ok"])
        refused = self.run_worker("forget", direct=True)
        self.assertFalse(refused["ok"])
        # A different registered configuration never inherits the same history.
        self.config.write_text("/synthetic/second/shell.qml")
        other = self.run_worker("load")
        self.assertFalse(other["ok"])
        # The registered shell may still explicitly erase the holder.
        self.config.write_text("/synthetic/first/shell.qml")
        self.assertTrue(self.run_worker("forget")["ok"])
        self.wait_gone()
        self.assertEqual(self.handles[0].child.wait(timeout=3), 0)


if __name__ == "__main__":
    unittest.main()
