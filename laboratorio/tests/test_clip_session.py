"""Synthetic data only. These tests never connect to a desktop or clipboard."""
import io
import json
import os
from pathlib import Path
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


class SessionTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "clip.sock"
        # A pipe read end behaves like the compositor pidfd for this test.
        self.life, self.end = os.pipe()
        self.addCleanup(os.close, self.life)
        self.handles = []
        self.addCleanup(self.cleanup)

    def cleanup(self):
        if self.end >= 0:
            os.close(self.end)
        for handle in self.handles:
            handle.close()
            if handle.child:
                self.assertEqual(handle.child.wait(timeout=3), 0)
        self.assertFalse(self.path.exists())

    def cache(self, channel):
        cache = clip.Originals(channel)
        self.addCleanup(cache.close)
        return cache

    def connect(self, path=None):
        handle = session.Channel.open(path or self.path, self.life)
        self.handles.append(handle)
        return handle

    def test_only_acknowledged_items_survive_a_new_process(self):
        sender = self.connect()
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
        blob = b"original-image\0\nmetadata"
        sender = self.connect()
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
        a = self.connect()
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
        first = self.connect()
        cache = self.cache(first)
        token = cache.offer(text("before lock"))
        cache.commit([[token,1,False]],False)
        session.forget(self.path)
        self.assertFalse(self.path.exists())
        with self.assertRaises(OSError):
            cache.commit([[token,1,False]],False)
        after = self.connect()
        self.assertEqual(after.read(), ([],False))
        os.close(self.end)
        self.end = -1
        self.assertEqual(after.child.wait(timeout=3),0)
        self.assertFalse(self.path.exists())

    def test_holder_expires_items_even_without_a_reader(self):
        sender = self.connect()
        first = self.cache(sender)
        now = int(time.time()*1000)
        stale = first.offer(text("expired"))
        pinned = first.offer(text("pinned"))
        first.commit([[pinned, now-61000, True],[stale, now-60000, False]], False, 60000, True)
        first.close()
        second = self.cache(self.connect())
        with patch("sys.stdout", new_callable=io.StringIO) as out:
            second.resume(False)
        self.assertNotIn("expired", out.getvalue())
        self.assertIn("pinned", out.getvalue())

    def test_switching_to_text_only_preserves_pending_text_expiration(self):
        first = self.cache(self.connect())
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


if __name__ == "__main__":
    unittest.main()
