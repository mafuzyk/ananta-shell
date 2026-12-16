"""Hyprland focus is tied to a selected window, not a title, app ID or row."""
from pathlib import Path
import subprocess
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"adapters/hyprland"))
import focus_window as f


def window(address):
    return dict(address=address,pid=111,stableId="slot"+address,mapped=True,hidden=False,
                title="Aman's notes",workspace={"name":"1"})


class Peer:
    def __init__(self):
        self.windows=[window("0x123a"),window("0x123b")]
        self.current=self.windows[0]
        self.sent=[]
        self.read=[]
        self.next="ok"
        self.provider="lua"

    def query(self,name):
        self.read.append(name)
        if name=="clients": return self.windows
        if name=="activewindow": return self.current
        if name=="status": return {"configProvider":self.provider}
        raise AssertionError(name)

    def apply(self,expr):
        self.sent.append(expr)
        self._advance()

    def call(self,command):
        self.sent.append(command)
        self._advance()
        return "ok"

    def _advance(self):
        if self.next=="ok":
            self.current=self.windows[1]
        elif self.next=="closed":
            self.windows.pop()
        elif self.next=="reused":
            self.current=self.windows[1]
            self.current["pid"]=112
        elif self.next=="timeout":
            raise TimeoutError


class FocusTests(unittest.TestCase):
    def setUp(self):
        self.p=Peer()
        self.target={"address":"0x123b","pid":111,"stable":"slot0x123b"}

    def test_exact_homonym_with_readback(self):
        self.assertTrue(f.focus(self.p,self.target))
        self.assertEqual(len(self.p.sent),1)
        op=self.p.sent[0]
        self.assertNotIn("Aman",op)
        self.assertIn("0x123b",op)
        self.assertNotIn("0x123a",op)
        self.assertEqual(self.p.read.count("clients"),2)
        self.assertEqual(self.p.read.count("activewindow"),2)

    def test_live_but_unfocusable_never_receives_action(self):
        for update in ({"hidden":True},{"mapped":False},{"pid":77},{"stableId":"new"},
                       {"workspace":{"name":"special:lab"}},{"address":"0x456"},
                       {"workspace":{"type":"special","name":"chat"}}):
            p=Peer()
            p.windows[1].update(update)
            self.assertFalse(f.focus(p,self.target))
            self.assertFalse(p.sent)

    def test_client_gone_or_ambiguous(self):
        self.p.windows.append(self.p.windows[1])
        self.assertFalse(f.focus(self.p,self.target))
        self.p.windows.clear()
        self.assertFalse(f.focus(self.p,self.target))
        self.assertFalse(self.p.sent)

    def test_existing_active_is_idempotent(self):
        self.p.current=self.p.windows[1]
        self.assertTrue(f.focus(self.p,self.target))
        self.assertFalse(self.p.sent)

    def test_ok_reply_does_not_substitute_for_focus_or_liveness(self):
        for mode in ("ack-only","closed","reused"):
            p=Peer()
            p.next=mode
            self.assertFalse(f.focus(p,self.target))
            self.assertEqual(len(p.sent),1)
            self.assertLessEqual(len(p.read),10)

    def test_timeout_never_resends(self):
        self.p.next="timeout"
        with self.assertRaises(TimeoutError):
            f.focus(self.p,self.target)
        self.assertEqual(len(self.p.sent),1)

    def test_invalid_target_is_inert(self):
        for k,v in (("pid",True),("pid",1),("pid",-1),("pid",5.0),("address","0x0"),
                    ("address","0x1 0x2"),("address","same title"),("address",0),
                    ("stable",1),("title","Aman"),("command","anything")):
            self.assertFalse(f.focus(self.p,{**self.target,k:v}))
        self.assertFalse(self.p.sent or self.p.read)

    @unittest.skipUnless(Path("/usr/bin/luajit").is_file(),"Lua unavailable")
    def test_dispatcher_matches_only_a_live_object(self):
        self.assertTrue(f.focus(self.p,self.target))
        script="""
        local a={address="0x123a",pid=111,mapped=true,accepts_input=true,stable_id="slot0x123a"}
        local b={address="0x123b",pid=111,mapped=true,accepts_input=true,stable_id="slot0x123b"}
        local n=0
        local hl={get_windows=function() return {a,b} end,
                  dispatch=function(w) assert(w==b) n=n+1 end,
                  dsp={focus=function(args) return args.window end}}
        local function request()
        """+self.p.sent[0]+"""
        end
        request(); assert(n==1)
        b.hidden=true; request()
        b.hidden=false; b.mapped=false; request()
        b.mapped=true; b.accepts_input=false; request()
        b.accepts_input=true; b.pid=333; request()
        b.pid=111; b.stable_id="changed"; request()
        assert(n==1)
        """
        subprocess.run(["/usr/bin/luajit","-joff","-"],input=script,text=True,check=True,
                       timeout=2,env={"PATH":"/usr/bin:/bin","HOME":"/nonexistent","LC_ALL":"C"})

    def test_standard_hyprland_ipc_focuswindow_and_readback(self):
        self.p.provider="hyprlang"
        self.assertTrue(f.focus(self.p,self.target))
        self.assertEqual(self.p.sent,["dispatch focuswindow address:0x123b"])
        self.assertEqual(self.p.read.count("clients"),2)
        self.assertEqual(self.p.read.count("activewindow"),2)
        # Stale/reused window fails readback on standard Hyprland too.
        p=Peer()
        p.provider="hyprlang"
        p.next="reused"
        self.assertFalse(f.focus(p,self.target))
        self.assertEqual(p.sent,["dispatch focuswindow address:0x123b"])
