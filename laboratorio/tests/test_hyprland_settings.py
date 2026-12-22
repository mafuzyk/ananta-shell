"""No live sockets, user state, display or compositor in the contract tests."""
import copy
import importlib.util
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import unittest
from unittest.mock import patch

ADAPTER = Path(__file__).resolve().parents[1] / "adapters/hyprland"
spec = importlib.util.spec_from_file_location("native_settings", ADAPTER/"settings.py")
app = importlib.util.module_from_spec(spec)
spec.loader.exec_module(app)
from hypr_values import FIELDS, Snapshot, gradient, valid, validate, monitor_script
from hypr_bindings import Bindings, Problem, combination, PREFIX

DISPLAY = dict(name="WAYLAND-1", width=1920, height=1080, x=0, y=0,
               scale=1, transform=0, refreshRate=60)
RAW = {"general:border_size": 1, "general:layout": "dwindle", "general:gaps_in":"6 6 6 6",
       "general:col.active_border":"bf012345 fffedcba 65deg", "animations:enabled": False,
       "input:kb_layout":"us", "input:kb_model":"pc105", "input:kb_variant":"[[EMPTY]]"}


def snapshot(raw=RAW, outputs=None, rows=()):
    return Snapshot([dict(name=k,current=v) for k,v in raw.items()],
                    [DISPLAY] if outputs is None else outputs, rows, DISPLAY["name"])


class Schema(unittest.TestCase):
    def test_all_bundled_defaults_and_types(self):
        for key, field in FIELDS.items():
            with self.subTest(key=key):
                self.assertTrue(valid(key, field["default"]))
                for bad in (None, [], {}, "\n", ";", "true"):
                    with self.assertRaises(Problem):
                        validate({key:bad})
        for key, v in [("general_layout","foreign"), ("theme_border_width",True),
                       ("animations_enabled",0), ("monitor_scale",True), ("monitor_scale",0.75),
                       ("theme_focused_border_color","#ff00001"), ("theme_border_width",1.1),
                       ("theme_border_width",float("nan")), ("input_sensitivity", float("inf")),
                       ("new_option",1), ("repeat_rate_rate","25"), ("keyboard_layout","br,us")]:
            with self.subTest(key=key), self.assertRaises(Problem):
                validate({key:v})

    def test_keep_alpha_angle_extra_stops_and_unknown_settings(self):
        s=snapshot()
        self.assertEqual(s.values["theme_focused_border_color"], "#012345")
        self.assertEqual(s.values["general_gaps_in"],6)
        self.assertEqual(s.config({"theme_focused_border_color":"#ffffff"}),
            'hl.config({["general.col.active_border"]={colors={"rgba(ffffffbf)","rgba(fedcbaff)"},angle=65}})')
        self.assertEqual(gradient("ff012345 0deg","#112233"),'"rgba(112233ff)"')
        self.assertEqual(s.config({"general_layout":"master"}),'hl.config({["general.layout"]="master"})')
        self.assertEqual(s.config({"monitor_scale":1.25}),"")

    def test_unrepresented_values_are_not_exposed_or_overwritten(self):
        s=snapshot(RAW|{"general:gaps_in":"2 3 2 3","input:kb_layout":"br,us","general:layout":"plugin",
                        "general:col.active_border":"custom", "general:border_size":100})
        for key in ("keyboard_layout","general_layout","theme_focused_border_color","general_gaps_in","theme_border_width"):
            self.assertNotIn(key,s.values)
            with self.assertRaises(Problem):
                s.config({key:FIELDS[key]["default"]})
        self.assertEqual(s.config({"animations_enabled":True}),'hl.config({["animations.enabled"]=true})')

    def test_keyboard_maps_and_original_model(self):
        s=snapshot()
        self.assertEqual(s.values["keyboard_layout"],"us")
        br = s.config({"keyboard_layout":"br"})
        self.assertIn('["input.kb_layout"]="br"',br)
        self.assertIn('["input.kb_model"]="pc105"',br)
        self.assertIn('["input.kb_variant"]="abnt2"',br)
        self.assertIn('["input.kb_variant"]="intl"',s.config({"keyboard_layout":"intl"}))
        self.assertIn('["input.kb_model"]="pc105"',s.config({"keyboard_layout":"us"},s.keyboard))
        with self.assertRaises(Problem):
            s.config({"keyboard_layout":"us"},["us","other",""])
        br_snapshot = snapshot(RAW | {"input:kb_layout":"br","input:kb_model":"pc105","input:kb_variant":"abnt2"})
        self.assertEqual(br_snapshot.values["keyboard_layout"],"br")

    def test_lowercase_hyprland_arrow_rows_remain_editable(self):
        rows=[dict(modmask=64,key=key,description=PREFIX+"focus_"+key)
              for key in ("left","right","up","down")]
        binds=Bindings(FIELDS,rows)
        self.assertEqual(binds.values["focus_left"],"logo-Left")
        cmd=binds.script({"focus_left":"logo-h"})
        self.assertIn('hl.bind("SUPER + H",hl.dsp.focus({direction="left"})',cmd)
        self.assertIn("__ananta_keybinds_v1.focus_left:remove()",cmd)

    def test_color_picker_lowercases_before_hypr_validation(self):
        root=ADAPTER.parents[1]
        picker=(root/"ColorPicker.qml").read_text(encoding="utf-8")
        settings=(root/"CompositorSettings.qml").read_text(encoding="utf-8")
        self.assertIn("picker.accepted(hex.text.toLowerCase())",picker)
        self.assertIn('String(result).slice(-7).toLowerCase()',settings)

    def test_settings_and_color_picker_drop_hardcoded_dark_surfaces(self):
        root=ADAPTER.parents[1]
        for name in ("CompositorSettings.qml","ColorPicker.qml"):
            text=(root/name).read_text(encoding="utf-8")
            for literal in ("#101013","#15151d","#1b1b22","#202026","#ffb4af","#ffbeb3"):
                self.assertNotIn(literal,text,name+" "+literal)

    def test_app_launch_shortcuts_use_global_routes(self):
        binds=Bindings(FIELDS,[])
        for key in ("shell_files","shell_browser","shell_editor","shell_code"):
            cmd=binds.script({key:"logo-shift-a"})
            self.assertIn('hl.dsp.global("ananta:'+key+'")',cmd)
            self.assertNotIn("exec",cmd)

    def test_custom_shortcuts_validation_and_dispatch(self):
        from hypr_bindings import validate_custom, custom_dispatcher
        valid_items=[
            {"id":"custom_browser","label":"Meu navegador","key":"logo-shift-b","kind":"app","target":"helium.desktop"},
            {"id":"custom_center","label":"Centralizar","key":"logo-alt-c","kind":"hypr","target":"center_window"},
            {"id":"custom_clip","label":"Histórico","key":"logo-alt-v","kind":"action","target":"clipboard"},
        ]
        cleaned=validate_custom(valid_items)
        self.assertEqual(cleaned,valid_items)
        self.assertEqual(custom_dispatcher(cleaned[0]),'hl.dsp.global("ananta:custom_browser")')
        self.assertEqual(custom_dispatcher(cleaned[1]),'hl.dsp.window.center()')
        self.assertEqual(custom_dispatcher(cleaned[2]),'hl.dsp.global("ananta:custom_clip")')
        for bad in (
            [{"id":"bad_id","label":"X","key":"logo-k","kind":"action","target":"clipboard"}],
            [{"id":"custom_1","label":"X","key":"logo-k","kind":"app","target":"../evil"}],
            [{"id":"custom_1","label":"X","key":"logo-k","kind":"exec","target":"rm -rf /"}],
            [{"id":"custom_1","label":"X","key":"logo-k","kind":"hypr","target":"exec_cmd"}],
            [{"id":"custom_1","label":"X","key":"logo-k","kind":"action","target":"unknown_act"}],
            [{"id":"custom_1","label":"A","key":"logo-k","kind":"action","target":"clipboard"},
             {"id":"custom_2","label":"B","key":"logo-k","kind":"action","target":"notices"}],
            [{"id":f"custom_{i}","label":f"A{i}","key":f"ctrl-alt-F{i%12+1}" if i<12 else f"logo-{chr(97+i-12)}","kind":"action","target":"clipboard"} for i in range(33)],
        ):
            with self.subTest(bad=bad[:1]), self.assertRaises(Problem):
                validate_custom(bad)

    def test_monitor_is_unambiguous_and_origin_preserved(self):
        for pair in ([], [DISPLAY,DISPLAY], [DISPLAY | {"disabled":True}]):
            with self.assertRaises(Problem):
                snapshot(outputs=pair)
        result=monitor_script(DISPLAY|{"x":-1920},{"monitor_scale":1.25})
        self.assertIn('position="-1920x0"',result)
        self.assertIn("scale=1.25",result)
        for change in ({"monitor_scale":0},{"monitor_transform":8}):
            with self.assertRaises(Problem):
                monitor_script(DISPLAY,change)
        with self.assertRaises(Problem):
            monitor_script(DISPLAY|{"name":'invalid"screen'},{})

    def test_shortcuts_are_typed_and_meta_is_launcher_only(self):
        self.assertEqual(combination("shell_launcher","Super_L"),("Super_L",(64,"super_l")))
        self.assertEqual(combination("close","shift-logo-q"),("SUPER + SHIFT + Q",(65,"q")))
        for key in ("Super_L","a","ctrl-ctrl-t","ctrl--t","logo-Return\n","ctrl- ","ctrl-F19","ctrl-shift","logo-1;"):
            with self.subTest(key=key), self.assertRaises(Problem):
                combination("close",key)

    def test_swaps_are_scoped_to_handles_and_external_combos_reserved(self):
        rows=[dict(modmask=64,key="D",description=PREFIX+"shell_dashboard"),
              dict(modmask=64,key="S",description=PREFIX+"shell_settings"),
              dict(modmask=5,key="p",description="local"), dict(modmask=9,key="",keycode=24)]
        binds=Bindings(FIELDS,rows)
        cmd=binds.script({"shell_dashboard":"logo-s","shell_settings":"logo-d"})
        self.assertEqual(cmd.count(":remove()"),2)
        self.assertLess(cmd.rindex(":remove()"),cmd.index("hl.bind("))
        self.assertNotIn("hl.unbind",cmd)
        self.assertIn('hl.dsp.global("ananta:shell_settings")',cmd)
        for value in ("ctrl-shift-p","shift-ctrl-p","shift-alt-w","logo-s"):
            with self.subTest(value=value), self.assertRaises(Problem):
                binds.script({"shell_dashboard":value})

    def test_no_command_text_in_binding_surface(self):
        binds=Bindings(FIELDS,[])
        for key in binds.values:
            cmd=binds.script({key:"ctrl-a"})
            self.assertNotIn("exec",cmd)
            self.assertNotIn("hl.unbind",cmd)
        for key in ("Super_L", "Super_R"):
            script=binds.script({"shell_launcher":key})
            self.assertIn("release=true",script)
            self.assertIn('ananta:shell_launcher_tap',script)
            self.assertIn(
                '__ananta_keybinds_v1.shell_launcher=hl.bind("' + key + '",'
                'hl.dsp.global("ananta:shell_launcher_tap"),'
                '{description="Ananta · shell_launcher",release=true})',
                script,
            )
            for release in (False,True):
                live=Bindings(FIELDS,[dict(description="Ananta · shell_launcher",modmask=64,key=key,release=release)])
                self.assertEqual(live.values["shell_launcher"],key)
                self.assertEqual(live.script({"shell_launcher":key}),"")
                self.assertNotIn("release=true",live.script({"shell_launcher":"logo-a"}))
        combo = binds.script({"shell_launcher": "logo-a"})
        self.assertIn(
            '__ananta_keybinds_v1.shell_launcher=hl.bind("SUPER + A",'
            'hl.dsp.global("ananta:shell_launcher"),'
            '{description="Ananta · shell_launcher"})',
            combo,
        )
        self.assertNotIn("release=true", combo)
        self.assertNotIn("shell_launcher_tap", combo)
        rows = [
            dict(description="Ananta · shell_launcher", modmask=64, key=key, release=True)
            for key in ("Super_L", "Super_R")
        ]
        live = Bindings(FIELDS, rows)
        self.assertEqual(live.values["shell_launcher"], "Super_L")
        self.assertEqual(live.foreign, set())
        self.assertEqual(live.script({"shell_launcher": "Super_L"}), "")
        changed = live.script({"shell_launcher": "logo-a"})
        self.assertIn("__ananta_keybinds_v1.shell_launcher:remove()", changed)
        self.assertIn('hl.bind("SUPER + A",hl.dsp.global("ananta:shell_launcher")', changed)
        self.assertNotIn("release=true", changed)
        self.assertEqual(
            Bindings(FIELDS, list(reversed(rows))).values["shell_launcher"], "Super_L"
        )
        with self.assertRaises(Problem):
            Bindings(FIELDS, [rows[0], rows[0]])
        for invalid_aliases in (
            [rows[0], rows[1] | {"modmask": 65}],
            [rows[0], rows[1], rows[1]],
        ):
            with self.subTest(invalid_aliases=invalid_aliases), self.assertRaises(Problem):
                Bindings(FIELDS, invalid_aliases)


def border_after_script(script, field):
    tag = '["general.col.' + field + '"]='
    if tag not in script:
        return None
    rest = script.split(tag, 1)[1]
    single = re.match(r'"rgba\(([0-9a-f]{6})([0-9a-f]{2})\)"', rest)
    if single:
        return single.group(2) + single.group(1)
    gradient_match = re.match(r'\{colors=\{([^}]*)\},angle=([0-9]+)\}', rest)
    if gradient_match:
        stops = re.findall(r'"rgba\(([0-9a-f]{6})([0-9a-f]{2})\)"', gradient_match.group(1))
        return " ".join(alpha + rgb for rgb, alpha in stops) + " " + gradient_match.group(2) + "deg"
    return None


class FakePeer:
    session = [44,65,7,8]
    def __init__(self):
        self.snap = snapshot()
        self.scripts=[]
        self.on_apply=None

    def query(self, name):
        if name == "monitors":
            return [self.snap.output]
        if name == "status":
            return {"configProvider":"lua"}
        raise AssertionError(name)

    def snapshot(self, connector):
        assert connector==DISPLAY["name"]
        return copy.deepcopy(self.snap)

    def apply(self, script):
        self.scripts.append(script)
        if '["general.border_size"]=' in script:
            self.snap.values["theme_border_width"]=int(script.split('["general.border_size"]=')[1].split("}")[0].split(",")[0])
        if script.startswith("hl.monitor("):
            self.snap.output["scale"]=self.snap.values["monitor_scale"]=float(script.split("scale=")[1].split(",")[0])
        for field, key in (("active_border", "theme_focused_border_color"),
                           ("inactive_border", "theme_border_color")):
            raw = border_after_script(script, field)
            if raw is not None:
                self.snap.raw["general:col." + field] = raw
                if key in self.snap.values:
                    self.snap.values[key] = "#" + raw.split()[0][2:]
        if self.on_apply:
            self.on_apply(self)


class Editor(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path=Path(tmp.name)/"state/ananta/hyprland.json"
        self.peer=FakePeer()
        self.peer.snap=copy.deepcopy(self.peer.snap)
        self.start=self.call("read")
        self.commit={"theme_border_width":6}

    def call(self,op,initial=None,edits=None,confirm=None):
        data={"op":op,"connector":DISPLAY["name"]}
        if initial is not None:
            data["revision"]=initial["revision"]
        if op=="save":
            data["values"]=initial["values"] | edits
        return app.edit(self.peer,self.path,data,confirm)

    BORDERS = {"general:col.active_border": "ee112233 ee445566 45deg",
               "general:col.inactive_border": "ee778899"}

    def sync(self, **payload):
        return app.edit(self.peer,self.path,{"op":"sync_borders","connector":DISPLAY["name"],**payload})

    def trial(self, values):
        current=self.call("read")
        return app.edit(self.peer,self.path,{"op":"save","connector":DISPLAY["name"],
                         "revision":current["revision"],"values":current["values"] | values},
                        journal=self.path.parents[2]/"trial.json")

    def test_trial_preserves_saved_profile_but_returns_first_runtime_value(self):
        self.trial({"theme_border_width":4})
        self.trial({"theme_border_width":6})
        journal=self.path.parents[2]/"trial.json"
        before=self.path.read_bytes()
        self.assertEqual(app.restore_trial(self.peer,journal),{"theme_border_width"})
        self.assertEqual(self.peer.snap.values["theme_border_width"],1)
        self.assertEqual(self.path.read_bytes(),before)
        self.assertEqual(app.restore_trial(self.peer,journal),set())

    def test_trial_respects_external_change_and_rebases_later_edit(self):
        self.trial({"theme_border_width":4})
        self.peer.snap.values["theme_border_width"]=7
        journal=self.path.parents[2]/"trial.json"
        self.assertEqual(app.restore_trial(self.peer,journal),set())
        self.assertEqual(self.peer.snap.values["theme_border_width"],7)
        self.trial({"theme_border_width":3})
        self.assertEqual(app.restore_trial(self.peer,journal),{"theme_border_width"})
        self.assertEqual(self.peer.snap.values["theme_border_width"],7)

    def test_trial_bad_journal_never_becomes_a_command(self):
        self.trial({"theme_border_width":4})
        journal=self.path.parents[2]/"trial.json"
        data=json.loads(journal.read_text())
        data["theme_border_width"]["value"]='hl.exec_cmd("external")'
        journal.write_text(json.dumps(data))
        with self.assertRaises(Problem):
            app.restore_trial(self.peer,journal)
        self.assertEqual(len(self.peer.scripts),1)

    def test_trial_never_sends_monitor_or_unrelated_settings_on_return(self):
        self.trial({"theme_border_width":5})
        journal=self.path.parents[2]/"trial.json"
        self.peer.snap.output["scale"]=2.0
        self.peer.snap.values["monitor_scale"]=2.0
        self.peer.snap.values["keyboard_layout"]="br"
        app.restore_trial(self.peer,journal)
        self.assertEqual(self.peer.snap.output["scale"],2)
        self.assertEqual(self.peer.snap.values["keyboard_layout"],"br")
        self.assertTrue(all("monitor" not in command and "kb_layout" not in command for command in self.peer.scripts))

    def test_trial_missing_persistent_storage_rolls_back_journal(self):
        self.trial({"theme_border_width":4})
        with patch.object(app,"store_file",side_effect=OSError):
            with self.assertRaises(Problem):
                self.trial({"theme_border_width":6})
        journal=self.path.parents[2]/"trial.json"
        self.assertEqual(self.peer.snap.values["theme_border_width"],4)
        self.assertEqual(app.restore_trial(self.peer,journal),{"theme_border_width"})

    def test_window_keys_opt_in_disable_and_legacy_restore(self):
        self.path.parent.mkdir(parents=True)
        legacy=b'{ "version": 1, "overrides": {"theme_border_width":1}, "undo": null }'
        self.path.write_bytes(legacy)
        start=self.call("restore")
        fields=("shell_next","shell_previous")
        on=dict(zip(fields,("alt-Tab","alt-shift-Tab")))
        off={k:"" for k in fields}
        for k in fields:
            self.assertEqual(FIELDS[k]["default"],"")
            self.assertEqual(start["values"][k],"")
        self.assertFalse(self.peer.scripts)
        self.assertEqual(self.path.read_bytes(),legacy)
        foreign=dict(modmask=64,key="D",description="Other",arg="not our command")
        enabled=[dict(modmask=mask,key="Tab",description=PREFIX+k,dispatcher="global",arg="ananta:"+k)
                 for k,mask in zip(fields,(8,9))]
        # The installed Lua API reports the actual global dispatcher through
        # its wrapper, not the classic "global" string (guest.py readback).
        enabled[0].update(dispatcher="HL.Dispatcher(global)",arg="")
        self.peer.snap=snapshot(rows=[foreign])
        def effect(peer):
            cmd=peer.scripts[-1]
            self.assertNotIn("hl.unbind",cmd)
            self.assertNotIn("not our command",cmd)
            self.assertNotIn("exec",cmd)
            self.assertNotIn("hl.config",cmd)
            self.assertNotIn("release=true",cmd)
            if "hl.bind(" in cmd:
                self.assertEqual(cmd.count("hl.bind("),2)
                for key,chord in zip(fields,("ALT + Tab","ALT + SHIFT + Tab")):
                    self.assertIn('hl.bind("'+chord+'",hl.dsp.global("ananta:'+key+'")',cmd)
                peer.snap=snapshot(rows=[foreign,*enabled])
            else:
                self.assertEqual(cmd.count(":remove()"),2)
                for k in fields:self.assertIn("."+k+":remove()",cmd)
                peer.snap=snapshot(rows=[foreign])
        self.peer.on_apply=effect
        first=self.call("save",start,on)
        persisted=self.path.read_bytes()
        self.assertEqual(json.loads(persisted)["overrides"],{"theme_border_width":1,**on})
        self.assertEqual(self.call("restore")["values"],first["values"])
        self.assertEqual(len(self.peer.scripts),1)
        self.peer.snap=snapshot(rows=[foreign])
        self.assertEqual(self.call("restore")["values"],first["values"])
        self.assertEqual(len(self.peer.scripts),2)
        self.assertEqual(persisted,self.path.read_bytes())
        second=self.call("save",first,off)
        self.assertEqual(json.loads(self.path.read_bytes())["overrides"],{"theme_border_width":1})
        self.assertEqual(self.call("restore")["values"],second["values"])
        self.assertEqual(len(self.peer.scripts),3)
        restored=self.call("undo",second)
        self.assertEqual(restored["values"],first["values"])
        self.assertEqual(len(self.peer.scripts),4)
        self.assertEqual(self.peer.snap.bindings.foreign,{(64,"d")})

    def test_window_keys_never_replace_a_foreign_binding(self):
        for row in (dict(modmask=8,key="Tab"),dict(modmask=9,key="Tab",submap="other"),
                    dict(modmask=8,keycode=23),dict(modmask=9,key="ISO_Left_Tab"),
                    dict(modmask=8,key="Tab",dispatcher="exec",description=PREFIX+"shell_next"),
                    dict(modmask=8,key="Tab",dispatcher="HL.Dispatcher(exec)",description=PREFIX+"shell_next"),
                    dict(modmask=8,key="Tab",dispatcher="global",arg="foreign",description=PREFIX+"shell_next")):
            with self.subTest(row=row):
                self.peer.snap=snapshot(rows=[row])
                start=self.call("read")
                self.assertEqual(start["values"]["shell_next"],"")
                with self.assertRaisesRegex(Problem,"Atalho em uso no Hyprland"):
                    self.call("save",start,{"shell_next":"alt-Tab","shell_previous":"alt-shift-Tab"})
                self.assertFalse(self.path.exists())
                self.assertFalse(self.peer.scripts)

    def test_shortcut_hints_never_enter_the_profile_or_expose_foreign_actions(self):
        self.peer.snap=snapshot(rows=[dict(modmask=64,key="V",arg="private command",description="private")])
        current=self.call("read")
        self.assertEqual(current["serviceKeys"]["clipboard"],"occupied")
        self.assertNotIn("private",json.dumps(current))
        self.call("save",current,self.commit)
        self.assertNotIn("serviceKeys",self.path.read_text())
        self.assertNotIn("private",self.path.read_text())

    def test_read_is_inert_only_edits_saved_undo_is_exact(self):
        self.assertFalse(self.path.exists())
        self.assertEqual(self.peer.scripts,[])
        result=self.call("save",self.start,self.commit)
        saved=json.loads(self.path.read_text())
        self.assertEqual(self.path.stat().st_mode & 0o777,0o600)
        self.assertEqual(saved["overrides"],self.commit)
        self.assertTrue(result["backup"])
        self.assertEqual(self.call("undo",result)["values"],self.start["values"])
        self.assertEqual(app.read_file(self.path),app.EMPTY)

    def test_reapply_only_overrides_after_config_reload(self):
        self.call("save",self.start,self.commit)
        self.peer.snap.values["theme_border_width"]=2
        self.peer.snap.values["general_gaps_in"]=9
        result=self.call("restore")
        self.assertEqual(result["values"]["theme_border_width"],6)
        self.assertEqual(result["values"]["general_gaps_in"],9)
        self.assertFalse("gaps_in" in self.peer.scripts[-1])
        self.call("restore")
        self.assertEqual(len(self.peer.scripts),2)

    def test_stale_peer_same_values_and_outside_changes(self):
        for key,value in (("session",[45,66,9]), ("values",{"general_gaps_in":8})):
            self.peer=FakePeer()
            if key=="session":
                self.peer.session=value
            else:
                self.peer.snap.values.update(value)
            with self.assertRaisesRegex(Problem,"Recarregue"):
                self.call("save",self.start,self.commit)
            self.assertEqual(self.peer.scripts,[])

    def test_missing_extra_or_bad_field_cannot_commit(self):
        for bad in ({"bogus":5},{"theme_border_width":-1},{"general_layout":"custom"}):
            with self.assertRaises(Problem):
                self.call("save",self.start,bad)
        del self.start["values"]["theme_border_width"]
        with self.assertRaises(Problem):
            self.call("save",self.start,{})
        self.assertEqual(self.peer.scripts,[])

    def test_partial_write_and_mismatched_readback_compensated(self):
        def fail(peer):
            if len(peer.scripts)==1:
                raise Problem(app.FAILED)
        self.peer.on_apply=fail
        with self.assertRaisesRegex(Problem,"restaurados"):
            self.call("save",self.start,self.commit)
        self.assertEqual(self.peer.snap.values, self.start["values"])
        self.assertEqual(len(self.peer.scripts),2)
        self.peer.on_apply=None
        with self.assertRaisesRegex(Problem,"restaurados"):
            self.call("save",self.start,{"general_layout":"master"})
        self.assertFalse(self.path.exists())

    def test_recover_applied_changes_after_lost_reply_and_short_read_outage(self):
        saved = self.call("save", self.start, {"theme_border_width": 3})
        previous = self.path.read_bytes()
        read = self.peer.snapshot

        def lose_reply(peer):
            peer.on_apply = None
            def unavailable(connector):
                peer.snapshot = read
                raise TimeoutError("read interrupted")
            peer.snapshot = unavailable
            raise Problem(app.FAILED)  # received after applying the first field

        self.peer.on_apply = lose_reply
        with self.assertRaises(Problem) as exc:
            self.call("save", saved, {"theme_border_width": 6, "general_layout": "master"})
        self.assertEqual(self.peer.snap.values, saved["values"])
        self.assertEqual(self.path.read_bytes(), previous)
        self.assertEqual(str(exc.exception), app.REVERTED)
        self.assertEqual(self.call("undo", saved)["values"], self.start["values"])

    def test_no_success_claim_without_final_readback(self):
        def lose_peer(peer):
            peer.on_apply = None
            def disconnected(connector):
                raise TimeoutError("read unavailable")
            peer.snapshot = disconnected
            raise Problem(app.FAILED)

        self.peer.on_apply = lose_peer
        with self.assertRaises(Problem) as exc:
            self.call("save", self.start, self.commit)
        self.assertEqual(str(exc.exception), app.INCOMPLETE)
        self.assertFalse(self.path.exists())
        self.assertEqual(self.peer.snap.values, self.start["values"])

    def test_partial_shortcut_batch_recovers_only_owned_handle(self):
        foreign = dict(modmask=64, key="V", description="External")
        owned = dict(modmask=64, key="D", description=PREFIX + "shell_dashboard")
        self.peer.snap = snapshot(rows=[foreign])

        def partial(peer):
            script = peer.scripts[-1]
            if "hl.bind(" in script:
                peer.snap = snapshot(RAW | {"general:border_size": 6}, rows=[foreign, owned])
                read = peer.snapshot
                def interrupted(connector):
                    peer.snapshot = read
                    raise ConnectionResetError()
                peer.snapshot = interrupted
                raise Problem(app.FAILED)
            if ":remove()" in script:
                self.assertIn(".shell_dashboard:remove()", script)
                self.assertNotIn("hl.unbind", script)
                peer.snap = snapshot(RAW | {"general:border_size": peer.snap.values["theme_border_width"]},
                                     rows=[foreign])
        self.peer.on_apply = partial
        with self.assertRaises(Problem) as exc:
            self.call("save", self.start, self.commit | {"shell_dashboard": "logo-d"})
        self.assertEqual(str(exc.exception), app.REVERTED)
        self.assertEqual(self.peer.snap.values, self.start["values"])
        self.assertEqual(self.peer.snap.bindings.foreign, {(64, "v")})
        self.assertFalse(self.path.exists())

    def config_reply(self, peer):
        script = peer.scripts[-1]
        if not script.startswith("hl.config("):
            return
        forward = '["input.kb_layout"]="br"' in script
        color = "654321" if forward else "012345"
        self.assertIn('["input.kb_model"]="pc105"', script)
        self.assertIn('["input.kb_variant"]="' + ("abnt2" if forward else "") + '"', script)
        self.assertIn('{colors={"rgba(' + color + 'bf)","rgba(fedcbaff)"},angle=65}', script)
        raw = RAW | {"input:kb_layout": "br", "input:kb_model": "pc105", "input:kb_variant": "abnt2",
                     "general:col.active_border": "bf654321 fffedcba 65deg"} if forward else RAW
        peer.snap = snapshot(raw, [peer.snap.output])

    @patch.object(app.time, "sleep", lambda _: None)
    def test_confirm_does_not_overwrite_hidden_changes(self):
        for external in ({"general:col.active_border": "11012345 ff8899aa 30deg"},
                         {"input:kb_model": "pc104"}):
            with self.subTest(external=external):
                self.peer = FakePeer()
                self.path = self.path.with_name(next(iter(external)) + ".json")
                self.peer.snap = snapshot(outputs=[dict(DISPLAY)])
                self.peer.on_apply = self.config_reply
                def confirm():
                    self.peer.snap = snapshot(RAW | external, [self.peer.snap.output])
                    return True
                edits = dict(monitor_scale=1.25, theme_focused_border_color="#654321", keyboard_layout="br")
                with self.assertRaises(Problem) as exc:
                    self.call("save", self.start, edits, confirm)
                self.assertEqual(str(exc.exception), app.STALE)
                self.assertEqual(self.peer.snap.raw, RAW | external)
                self.assertEqual(self.peer.snap.output["scale"], 1)
                self.assertTrue(all(c.startswith("hl.monitor(") for c in self.peer.scripts))
                self.assertFalse(self.path.exists())

    def test_no_restored_claim_for_wrong_alpha_angle_stop_or_keyboard_model(self):
        for external in ({"general:col.active_border": "11012345 fffedcba 65deg"},
                         {"general:col.active_border": "bf012345 fffedcba 35deg"},
                         {"general:col.active_border": "bf012345 ff445566 65deg"},
                         {"input:kb_model": "pc104"}):
            with self.subTest(external=external):
                self.peer = FakePeer()
                def incomplete(peer):
                    if len(peer.scripts) == 1:
                        raise Problem(app.FAILED)
                    peer.snap = snapshot(RAW | external)
                self.peer.on_apply = incomplete
                with self.assertRaises(Problem) as exc:
                    self.call("save", self.start,
                              {"theme_focused_border_color": "#654321", "keyboard_layout": "br"})
                self.assertEqual(str(exc.exception), app.INCOMPLETE)
                self.assertFalse(self.path.exists())

    def test_visible_readback_alone_cannot_commit_hidden_damage(self):
        cases = [({"theme_focused_border_color": "#654321"},
                  {"general:col.active_border": "11654321 fffedcba 65deg"}),
                 ({"keyboard_layout": "br"}, {"input:kb_layout": "br", "input:kb_model": "pc105"})]
        for changes, returned in cases:
            with self.subTest(changes=changes):
                self.path = self.path.with_name(next(iter(changes)) + ".json")
                self.peer = FakePeer()
                def wrong_hidden(peer):
                    peer.snap = snapshot(RAW | returned if len(peer.scripts) == 1 else RAW)
                self.peer.on_apply = wrong_hidden
                with self.assertRaises(Problem) as exc:
                    self.call("save", self.start, changes)
                self.assertEqual(str(exc.exception), app.REVERTED)
                self.assertEqual(self.peer.snap.raw, RAW)
                self.assertFalse(self.path.exists())

    @patch.object(app.time, "sleep", lambda _: None)
    def test_confirm_then_undo_preserves_complete_native_values(self):
        self.peer.on_apply = self.config_reply
        edits = {"theme_focused_border_color": "#654321", "keyboard_layout": "br"}
        saved = self.call("save", self.start, edits | {"monitor_scale": 1.25}, lambda: True)
        self.assertTrue(saved["backup"])
        state = app.read_file(self.path)
        self.assertEqual(state["overrides"], edits)
        self.assertEqual(state["undo"]["keyboard"], ["us", "pc105", ""])
        restored = self.call("undo", saved, confirm=lambda: True)
        self.assertEqual(restored["values"], self.start["values"])
        self.assertEqual(self.peer.snap.raw, RAW)
        self.assertEqual(app.read_file(self.path), app.EMPTY)

    @patch.object(app.time, "sleep", lambda _: None)
    def test_monitor_failure_does_not_block_independent_config_rollback(self):
        def reject(peer):
            if peer.snap.values["theme_border_width"] != 6:
                return
            if peer.scripts[-1].startswith("hl.monitor("):
                peer.snap.output["scale"] = peer.snap.values["monitor_scale"] = 1.25
            raise Problem(app.FAILED)

        self.peer.on_apply = reject
        with self.assertRaises(Problem) as exc:
            self.call("save", self.start, self.commit | {"monitor_scale": 1.25}, lambda: True)
        self.assertEqual(str(exc.exception), app.INCOMPLETE)
        self.assertEqual(self.peer.snap.values["theme_border_width"], 1)
        self.assertFalse(self.path.exists())

    @patch.object(app.time, "sleep", lambda _: None)
    def test_conflicting_external_shortcut_added_during_prompt_is_not_removed(self):
        occupied = dict(modmask=64, key="D", description="External")

        def confirm():
            self.peer.snap = snapshot(RAW, [self.peer.snap.output], [occupied])
            return True
        with self.assertRaisesRegex(Problem, "Atalho em uso"):
            self.call("save", self.start, {"monitor_scale": 1.25, "shell_dashboard": "logo-d"}, confirm)
        self.assertTrue(all(c.startswith("hl.monitor(") for c in self.peer.scripts))
        self.assertEqual(self.peer.snap.output["scale"], 1)
        self.assertIn((64, "d"), self.peer.snap.bindings.foreign)
        self.assertFalse(self.path.exists())

    def test_storage_failure_does_not_leave_live_settings_changed(self):
        with patch.object(app,"store_file",side_effect=OSError("full disk")), \
                self.assertRaisesRegex(Problem,"salvar o perfil"):
            self.call("save",self.start,self.commit)
        self.assertEqual(self.peer.snap.values,self.start["values"])

    def test_external_file_replaced_mid_save_preserved(self):
        self.path.parent.mkdir(parents=True)
        other=app.EMPTY|{"overrides":{"theme_border_width":9}}
        self.peer.on_apply=lambda p: app.store_file(self.path,other)
        with self.assertRaisesRegex(Problem,"Recarregue"):
            self.call("save",self.start,self.commit)
        self.assertEqual(self.peer.snap.values,self.start["values"])
        self.assertEqual(app.read_file(self.path),other)

    def test_monitor_requires_confirmation_and_never_auto_replays(self):
        with patch.object(app.time,"sleep"):
            for confirm in (lambda:False, lambda:(_ for _ in ()).throw(BrokenPipeError())):
                with self.assertRaises(Problem):
                    self.call("save",self.start,{"monitor_scale":1.25,**self.commit},confirm)
                self.assertEqual(self.peer.snap.values,self.start["values"])
                self.assertFalse(self.path.exists())
            saved=self.call("save",self.start,{"monitor_scale":1.25},lambda:True)
            self.assertEqual(saved["values"]["monitor_scale"],1.25)
            self.assertEqual(app.read_file(self.path)["overrides"],{})
            self.assertEqual(self.call("undo",saved,confirm=lambda:True)["values"],self.start["values"])

    def test_unsupported_provider_never_writes(self):
        with patch.object(self.peer,"query",return_value={"configProvider":"unknown"}), \
                self.assertRaisesRegex(Problem,"Lua"):
            self.call("save",self.start,self.commit)
        self.assertEqual(self.peer.scripts,[])

    def test_symlink_or_invalid_store_is_preserved(self):
        self.path.parent.mkdir(parents=True)
        self.path.write_text("{}")
        with self.assertRaisesRegex(Problem, "preservado"):
            self.call("read")
        self.assertEqual(self.path.read_text(),"{}")
        self.path.unlink()
        self.path.symlink_to("/nonexistent")
        with self.assertRaises(Problem):
            self.call("save",self.start,self.commit)
        self.assertTrue(self.path.is_symlink())

    def test_offline_observer_jay_and_editor_have_no_channel(self):
        valid=dict(ANANTA_DESKTOP="1", ANANTA_SESSION_BACKEND="hyprland", ANANTA_SESSION_ROLE="lab")
        with patch.object(app.session_identity,"identify",side_effect=AssertionError("unexpected verification")):
            for fields in ({"ANANTA_DESKTOP":""},{"ANANTA_SESSION_ROLE":"editor"},
                           {"JAY_SHELL_SESSION":"1"},{"WAYLAND_SOCKET":""},{"ANANTA_SESSION_BACKEND":"jay"}):
                with self.subTest(fields=fields), self.assertRaises(Problem):
                    app.Connection(valid|fields)

    def test_instance_lock_prevents_concurrent_requests(self):
        with tempfile.TemporaryDirectory() as root:
            env={"XDG_STATE_HOME":root, "XDG_RUNTIME_DIR":root}
            with app.exclusive(env), self.assertRaisesRegex(Problem, "andamento"), app.exclusive(env):
                self.fail("second lock acquired")

    def test_custom_shortcuts_save_restore_undo_and_empty_omission(self):
        item={"id":"custom_term","label":"Terminal extra","key":"logo-shift-t","kind":"action","target":"terminal"}
        def apply_custom(peer):
            script=peer.scripts[-1]
            if 'hl.bind("SUPER + SHIFT + T"' in script:
                self.assertIn('hl.dsp.global("ananta:custom_term")',script)
                peer.snap=snapshot(rows=[dict(modmask=65,key="t",description=PREFIX+"custom_term")])
            elif ".custom_term:remove()" in script:
                peer.snap=snapshot(rows=[])
        self.peer.on_apply=apply_custom
        saved=app.edit(self.peer,self.path,{"op":"save","connector":DISPLAY["name"],
            "revision":self.start["revision"],"values":self.start["values"],"customShortcuts":[item]})
        self.assertEqual(saved["customShortcuts"],[item])
        self.assertEqual(json.loads(self.path.read_text())["customShortcuts"],[item])
        # Simulate Hyprland reload dropping the custom handle.
        self.peer.snap=snapshot(rows=[])
        restored=self.call("restore")
        self.assertEqual(restored["customShortcuts"],[item])
        self.assertEqual(self.peer.snap.bindings.custom_keys,{"custom_term":"logo-shift-t"})
        # Undo removes custom shortcut and returns exact EMPTY document.
        undone=self.call("undo",restored)
        self.assertEqual(undone["customShortcuts"],[])
        self.assertEqual(app.read_file(self.path),app.EMPTY)

    def test_sync_borders_skipped_in_temporary_session(self):
        result=app.edit(self.peer,self.path,{'op':'sync_borders','connector':DISPLAY['name']},journal=self.path.with_suffix('.trial'))
        self.assertEqual(result['skipped'],'temporary')
        self.assertFalse(self.peer.scripts)
        self.assertFalse(self.path.exists())

    def test_sync_borders_rejects_concurrent_external_overwrite_during_apply(self):
        self.peer.snap=snapshot(RAW | self.BORDERS)
        apply=self.peer.apply
        def external(script):
            apply(script)
            self.peer.snap.raw['general:col.active_border']='ff123456'
        self.peer.apply=external
        with self.assertRaises(app.Problem):
            self.sync(active='#112233',secondary='#aabbcc',inactive='#334455')
        self.assertNotIn('matugenBorders',app.read_file(self.path))
        self.assertEqual(len(self.peer.scripts),1)

    def test_sync_borders_full_gradient_keeps_alpha_and_angle(self):
        self.peer.snap=snapshot(RAW | self.BORDERS)
        result=self.sync(active="#112233",secondary="#aabbcc",inactive="#334455",fullGradient=True)
        self.assertTrue(result["ok"])
        self.assertEqual(self.peer.scripts[-1],
            'hl.config({["general.col.active_border"]={colors={"rgba(112233ee)","rgba(aabbccee)"},angle=45},'
            '["general.col.inactive_border"]="rgba(334455ee)"})')
        self.assertEqual(self.peer.snap.raw["general:col.active_border"],"ee112233 eeaabbcc 45deg")
        self.assertEqual(self.peer.snap.raw["general:col.inactive_border"],"ee334455")
        self.assertEqual(app.read_file(self.path)["matugenBorders"],{
            "beforeActive":"ee112233 ee445566 45deg",
            "beforeInactive":"ee778899",
            "appliedActive":"ee112233 eeaabbcc 45deg",
            "appliedInactive":"ee334455"})

    def test_sync_borders_partial_gradient_keeps_extra_stops(self):
        self.peer.snap=snapshot(RAW | {
            "general:col.active_border":"ee112233 ff445566 65deg",
            "general:col.inactive_border":"aa778899 bb001122 30deg"})
        self.sync(active="#abcdef",secondary="#aabbcc",inactive="#123456",fullGradient=False)
        self.assertEqual(self.peer.scripts[-1],
            'hl.config({["general.col.active_border"]={colors={"rgba(abcdefee)","rgba(445566ff)"},angle=65},'
            '["general.col.inactive_border"]={colors={"rgba(123456aa)","rgba(001122bb)"},angle=30}})')
        self.assertEqual(self.peer.snap.raw["general:col.active_border"],"eeabcdef ff445566 65deg")
        self.assertEqual(self.peer.snap.raw["general:col.inactive_border"],"aa123456 bb001122 30deg")

    def test_repeated_sync_borders_preserves_original_borders(self):
        self.peer.snap=snapshot(RAW | self.BORDERS)
        self.sync(active="#112233",secondary="#aabbcc",inactive="#334455")
        self.sync(active="#654321",secondary="#123456",inactive="#abcdef")
        mb=app.read_file(self.path)["matugenBorders"]
        self.assertEqual(mb["beforeActive"],"ee112233 ee445566 45deg")
        self.assertEqual(mb["beforeInactive"],"ee778899")
        self.assertEqual(mb["appliedActive"],"ee654321 ee123456 45deg")
        self.assertEqual(mb["appliedInactive"],"eeabcdef")
        self.assertIn('"rgba(654321ee)","rgba(123456ee)"',self.peer.scripts[-1])

    def test_sync_borders_skips_external_border_edit(self):
        self.peer.snap=snapshot(RAW | self.BORDERS)
        self.sync(active="#112233",secondary="#aabbcc",inactive="#334455")
        saved=self.path.read_bytes()
        scripts=len(self.peer.scripts)
        self.peer.snap.raw["general:col.active_border"]="ff000000 ff111111 10deg"
        result=self.sync(active="#654321",secondary="#123456",inactive="#abcdef")
        self.assertEqual(result.get("skipped"),"external")
        self.assertEqual(len(self.peer.scripts),scripts)
        self.assertEqual(self.path.read_bytes(),saved)
        self.assertEqual(self.peer.snap.raw["general:col.active_border"],"ff000000 ff111111 10deg")

    def test_disable_sync_borders_restores_original_gradient(self):
        self.peer.snap=snapshot(RAW | self.BORDERS)
        self.sync(active="#112233",secondary="#aabbcc",inactive="#334455")
        result=self.sync(disable=True)
        self.assertTrue(result["ok"])
        self.assertEqual(self.peer.scripts[-1],
            'hl.config({["general.col.active_border"]={colors={"rgba(112233ee)","rgba(445566ee)"},angle=45},'
            '["general.col.inactive_border"]="rgba(778899ee)"})')
        self.assertEqual(self.peer.snap.raw["general:col.active_border"],"ee112233 ee445566 45deg")
        self.assertEqual(self.peer.snap.raw["general:col.inactive_border"],"ee778899")
        self.assertNotIn("matugenBorders",app.read_file(self.path))
        self.assertEqual(self.peer.snap.values["theme_focused_border_color"],"#112233")

    def test_disable_sync_borders_keeps_external_border_edit(self):
        self.peer.snap=snapshot(RAW | self.BORDERS)
        self.sync(active="#112233",secondary="#aabbcc",inactive="#334455")
        scripts=len(self.peer.scripts)
        self.peer.snap.raw["general:col.active_border"]="ff000000 ff111111 10deg"
        result=self.sync(disable=True)
        self.assertEqual(result.get("skipped"),"external")
        self.assertEqual(len(self.peer.scripts),scripts)
        self.assertEqual(self.peer.snap.raw["general:col.active_border"],"ff000000 ff111111 10deg")
        self.assertNotIn("matugenBorders",app.read_file(self.path))

    def test_manual_border_save_clears_matugen_borders(self):
        self.peer.snap=snapshot(RAW | self.BORDERS)
        self.sync(active="#112233",secondary="#aabbcc",inactive="#334455")
        current=self.call("read")
        saved=app.edit(self.peer,self.path,{
            "op":"save","connector":DISPLAY["name"],"revision":current["revision"],
            "values":current["values"] | {"theme_focused_border_color":"#654321"}})
        self.assertTrue(saved["ok"])
        state=app.read_file(self.path)
        self.assertNotIn("matugenBorders",state)
        self.assertEqual(state["overrides"]["theme_focused_border_color"],"#654321")

    def test_sync_borders_validates_colors_and_document(self):
        self.peer.snap=snapshot(RAW | self.BORDERS)
        for payload in (
            {"active":"#12345","secondary":"#aabbcc","inactive":"#334455"},
            {"active":"#AABBCC","secondary":"#aabbcc","inactive":"#334455"},
            {"active":"#112233","secondary":"aabbcc","inactive":"#334455"},
            {"active":"#112233","secondary":"#aabbcc","inactive":None},
            {"active":"#112233","secondary":"#aabbcc","inactive":"#334455","fullGradient":"yes"},
        ):
            with self.subTest(payload=payload), self.assertRaises(Problem) as exc:
                self.sync(**payload)
            self.assertEqual(str(exc.exception),"Valor inválido para os ajustes do Hyprland.")
        self.assertFalse(self.path.exists())
        self.assertFalse(self.peer.scripts)
        self.sync(active="#112233",secondary="#aabbcc",inactive="#334455")
        state=json.loads(self.path.read_text())
        state["matugenBorders"]["beforeActive"]="not-a-gradient"
        self.path.write_text(json.dumps(state))
        with self.assertRaisesRegex(Problem,"não é válido"):
            app.read_file(self.path)
        state["matugenBorders"]={"beforeActive":"ee112233"}
        self.path.write_text(json.dumps(state))
        with self.assertRaisesRegex(Problem,"não é válido"):
            app.read_file(self.path)


if __name__=="__main__":
    unittest.main()
