"""One simulated action, explicit response and independent readback. Never a desktop."""
from copy import deepcopy
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"adapters/hyprland"))
import workspace

TARGET={"id":-1302,"name":"escrita $() ; x","monitor":"DP-1","monitorID":0,"address":"0xabc"}
PIN="9"*64


class Peer:
    def __init__(self):
        self.items=[dict(TARGET)]
        self.active={"id":1,"name":"1"}
        self.head={"id":0,"name":"DP-1","specialWorkspace":{"id":0}}
        self.actions=[]
        self.queries=[]
        self.provider="lua"
        self.delay=0
        self.replacement=False

    def query(self,name):
        self.queries.append(name)
        if name=="status":
            return {"configProvider":self.provider}
        if name=="workspaces":
            return deepcopy(self.items)
        if name=="monitors":
            until=self.delay
            if self.actions:
                self.delay-=1
            return [dict(self.head,activeWorkspace=dict(self.active) if not self.actions or until else dict(self.items[0]))]
        raise AssertionError(name)

    def apply(self,script):
        self.actions.append(script)
        if self.replacement:
            self.items[0]["address"]="0xabb"

    def call(self,command):
        self.actions.append(command)
        if self.replacement:
            self.items[0]["address"]="0xabb"
        return "ok"


class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        self.p=Peer()

    def run_action(self,**fields):
        return workspace.focus(self.p,TARGET|fields)

    def test_cli_requires_a_real_result(self):
        res=subprocess.run([sys.executable,"-ISB",workspace.__file__],input="{}\n",text=True,
                           capture_output=True,timeout=3,env={"PATH":"/usr/bin:/bin","LC_ALL":"C"})
        self.assertEqual((res.returncode,res.stdout.strip(),res.stderr),(1,"input",""))

    def test_address_error_precedes_connection(self):
        with patch.object(workspace,"Connection") as connection:
            req={"target":dict(TARGET,id=3,address="2"),"stamp":PIN}
            self.assertEqual(workspace.result(req,workspace.valid,workspace.focus),"workspace-address")
            connection.assert_not_called()

    def test_reason_distinguishes_absent_target_from_unconfirmed_action(self):
        def outcome():
            return workspace.drive(self.p,TARGET,workspace.active,workspace.dispatch)

        self.p.provider="hyprlang"
        self.assertEqual(outcome(),"provider")
        self.p.provider="lua"
        self.p.items=[]
        self.assertEqual(outcome(),"target-before")
        self.assertEqual(self.p.actions,[])
        self.p.items=[dict(TARGET)]
        self.p.replacement=True
        self.assertEqual(outcome(),"target-after")
        self.assertEqual(len(self.p.actions),1)
        self.p=Peer()
        self.p.delay=10
        with patch.object(workspace.time,"sleep"):
            self.assertEqual(outcome(),"readback")
        self.assertEqual(len(self.p.actions),1)
        self.assertEqual(self.p.queries.count("monitors"),4)

    def test_stock_numbered_address_and_display_name(self):
        # 0.57's addressable name is the number as a string. Display names
        # are mutable, so validating against the label would reject renames.
        target=dict(TARGET,id=2,name="Trabalho",address="2")
        self.p.items=[dict(target,type="normal")]
        self.p.head["specialWorkspace"]={"address":"","name":"","type":""}
        self.p.active={"id":1,"address":"1","name":"1","type":"normal"}
        self.assertTrue(workspace.focus(self.p,target))
        self.assertEqual(self.p.queries.count("monitors"),2)
        self.assertEqual(len(self.p.actions),1)
        self.assertNotIn("Trabalho",self.p.actions[0])

    def test_stock_named_address_bound_to_live_normal_workspace(self):
        target=dict(TARGET,id=None,name="Edição",address="Notas '☕'")
        self.p.items=[dict(target,type="normal")]
        self.assertTrue(workspace.focus(self.p,target))
        self.assertEqual(len(self.p.actions),1)
        self.assertNotIn(target["name"],self.p.actions[0])
        self.assertNotIn(target["address"],self.p.actions[0])
        self.p.actions.clear()
        self.p.items[0]["type"]="special"
        self.assertFalse(workspace.focus(self.p,target))
        self.assertFalse(self.p.actions)

    def test_reject_reserved_or_malformed_named_address(self):
        for addr in ("", "1","-2","special","special:chat","0x0","1\0name","name\n","a"*513):
            self.assertFalse(workspace.valid(dict(TARGET,id=None,name="Rótulo",address=addr)),repr(addr))

    def test_verify_number_and_address_on_active_monitor(self):
        target=dict(TARGET,id=2,address="2")
        self.p.items=[dict(target,type="normal")]
        self.p.active=dict(self.p.items[0],id=1)
        self.assertFalse(workspace.focus(self.p,target))
        self.assertFalse(self.p.actions)

    def test_reject_mismatched_number_before_connecting(self):
        for addr in ("02","0","20","-2","+2"," 2","2\n","２"):
            self.assertFalse(self.run_action(id=2,name="2",address=addr))
        self.assertFalse(self.p.queries)

    def test_special_workspace_without_legacy_id_blocks_switch(self):
        self.p.head["specialWorkspace"]={"address":"special:chat","type":"special","name":"chat"}
        self.assertFalse(self.run_action())
        self.assertFalse(self.p.actions)

    def test_readback_and_only_typed_ids(self):
        p=self.p
        self.assertTrue(self.run_action())
        self.assertEqual(len(p.actions),1)
        cmd=p.actions[0]
        self.assertIn("hl.dsp.focus",cmd)
        self.assertIn("w.id==-1302",cmd)
        self.assertIn("w.monitor.id==0",cmd)
        for key in ("monitor","address","name"):
            self.assertNotIn(TARGET[key],cmd)
        self.assertEqual(p.queries.count("monitors"),2)
        self.assertEqual(p.queries.count("workspaces"),2)

    def test_named_without_number_requires_current_address(self):
        target=dict(TARGET,id=None)
        self.p.items=[target]
        self.p.active=target
        self.assertTrue(workspace.focus(self.p,target))
        self.assertFalse(workspace.focus(self.p,dict(target,address="")))
        self.assertFalse(workspace.focus(self.p,dict(target,address="0x0")))
        self.assertFalse(self.p.actions)

    @unittest.skipUnless(Path("/usr/bin/luajit").is_file(),"Lua interpreter unavailable; no installation")
    def test_only_exact_existing_workspace_reaches_the_lua_dispatcher(self):
        # Parse the emitted operation in a local mock, independent of the Python
        # socket fixture. This does NOT certify the stock compositor's Lua API.
        cases=((2,"2","2"), (None,"Música / 'ensaio' ☕","Notas '☕'"),
               (None,"Antiga","0xabc"), (-1302,'texto "literal" [1]',"0xabc"))
        for wid,name,address in cases:
            with self.subTest(wid=wid,address=address):
                target=dict(TARGET,id=wid,name=name,address=address)
                self.p.items=[target]
                with patch.object(workspace,"active",side_effect=[False,True]):
                    self.assertTrue(workspace.focus(self.p,target))
                op=self.p.actions[-1]
                if wid is None:
                    self.assertNotIn(target["address"],op)
                number="nil" if wid is None else str(wid)
                octets=",".join(str(b) for b in name.encode())
                address_bytes=",".join(str(b) for b in address.encode())
                program=(f"local item={{name=string.char({octets}),id={number},monitor={{id=0}},"
                         f"addressable_name=string.char({address_bytes})}}\n")
                program+="""
                local windows = {item}
                local count=0
                local token={}
                local hl={
                    get_workspaces=function() return windows end,
                    dsp={focus=function(args) assert(args.workspace==item) return token end},
                    dispatch=function(t) assert(t==token) count=count+1 end
                }
                local function select_item()
                """+op+"""
                end
                select_item()
                assert(count==1)
                item.visible=true; select_item()
                item.visible=false; item.special=true; select_item()
                item.special=false; item.monitor.id=2; select_item()
                item.monitor.id=0
                if item.id==2 then
                    item.id=nil; select_item(); item.id=2
                elseif not item.id and item.addressable_name~="0xabc" then
                    local old=item.addressable_name
                    item.addressable_name="unrelated"; select_item(); item.addressable_name=old
                end
                item.name="renamed"; select_item()
                windows={}; select_item()
                assert(count==1)
                """
                subprocess.run(["/usr/bin/luajit","-joff","-"],input=program,text=True,check=True,
                               timeout=2,env={"PATH":"/usr/bin:/bin","HOME":"/nonexistent","LC_ALL":"C"})

    def test_delayed_readback_without_second_command(self):
        self.p.delay=1
        self.assertTrue(self.run_action())
        self.assertEqual(len(self.p.actions),1)
        self.assertGreaterEqual(self.p.queries.count("monitors"),3)

    def test_ack_is_not_completion(self):
        self.p.delay=500
        self.assertFalse(self.run_action())
        self.assertEqual(len(self.p.actions),1)
        self.assertLessEqual(len(self.p.queries),10)

    def test_same_number_recycled_fails_after_ack(self):
        self.p.replacement=True
        self.assertFalse(self.run_action())
        self.assertEqual(len(self.p.actions),1)

    def test_stale_or_ambiguous_target_never_dispatches(self):
        for key,value in (("id",2),("address","0xab0"),("name","other"),
                          ("monitorID",1),("monitor","DP-2")):
            with self.subTest(key=key):
                self.assertFalse(self.run_action(**{key:value}))
        self.p.items*=2
        self.assertFalse(self.run_action())
        self.assertFalse(self.p.actions)

    def test_existing_active_is_not_a_toggle(self):
        self.p.active=dict(TARGET)
        self.assertTrue(self.run_action())
        self.assertFalse(self.p.actions)

    def test_overlay_blocks_and_standard_provider_dispatches_via_ipc(self):
        self.p.head["specialWorkspace"]={"id":-99}
        self.assertFalse(self.run_action())
        self.assertFalse(self.p.actions)
        self.p.head["specialWorkspace"]={"id":0}
        self.p.provider="hyprlang"
        # Numbered workspace on standard Hyprland uses `dispatch workspace <id>`.
        numbered=dict(TARGET,id=2,name="2",address="2")
        self.p.items=[dict(numbered)]
        self.assertTrue(workspace.focus(self.p,numbered))
        self.assertEqual(self.p.actions,["dispatch workspace 2"])
        # Named workspace uses `dispatch workspace name:<name>`.
        self.p=Peer()
        self.p.provider="hyprlang"
        self.p.items=[dict(TARGET)]
        self.assertTrue(self.run_action())
        self.assertEqual(self.p.actions,[f"dispatch workspace name:{TARGET['name']}"])

    def test_standard_provider_rejects_stale_before_and_after_dispatch(self):
        self.p.provider="hyprlang"
        numbered=dict(TARGET,id=3,name="3",address="3")
        self.p.items=[]
        self.assertEqual(workspace.drive(self.p,numbered,workspace.active,workspace.dispatch,workspace.dispatch_standard),"target-before")
        self.assertFalse(self.p.actions)
        self.p.items=[dict(numbered)]
        self.p.replacement=True
        self.assertEqual(workspace.drive(self.p,numbered,workspace.active,workspace.dispatch,workspace.dispatch_standard),"target-after")
        self.assertEqual(self.p.actions,["dispatch workspace 3"])

    def test_malformed_inputs_rejected_before_ipc(self):
        for key,value in (("id",True),("id",1.0),("id",0),("id",-1),("id","1;bad"),("id",1<<32),
                          ("name","special:music"),("monitorID",False),("monitorID",-2),
                          ("address","not-a-handle"),("name",""),("monitor",""),("command","spawn")):
            with self.subTest(key=key):
                self.assertFalse(self.run_action(**{key:value}))
        self.assertFalse(self.p.queries)
        self.assertFalse(self.p.actions)

    def test_replaced_peer_is_not_a_different_generation_target(self):
        with patch.object(workspace,"Connection",return_value=self.p), \
                patch.object(workspace.session_identity,"endpoint_stamp",return_value="a"*64):
            self.p.pid=123
            self.p.peers={}
            self.assertFalse(workspace.request({"target":TARGET,"stamp":PIN}))
        self.assertFalse(self.p.queries)
        self.assertFalse(self.p.actions)
