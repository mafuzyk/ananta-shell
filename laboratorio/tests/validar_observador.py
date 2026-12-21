"""Exercise the actual core identity watcher and Hyprland adapter together.

No compositor, desktop, clipboard, input or account bus. The display, both IPC
channels and all their responses are private, in-process fixtures. Run in a
bounded --user service with PrivateTmp=yes.
"""
import contextlib
import json
import os
from pathlib import Path
import select
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import time

from portable_fixture import private_env

from test_hyprland_qml import REPLIES

LAB=Path(__file__).resolve().parents[1]
SHELL="""
import QtQuick
import Quickshell

ShellRoot {
    id: test
    readonly property bool renewed: Quickshell.env("ANANTA_TEST_RUN")==="renewed"
    SessionContext {
        id: ctx
        screens: [{name:"DP-1",x:0,y:0,width:1920,height:1080,devicePixelRatio:1}]
    }
    Timer {
        id: probe
        interval: 25; repeat:true; running:true
        property int saved:0
        property string idBefore:""
        property bool first:false
        property bool updated:false
        onTriggered:{
            const s=ctx.snapshot
            if (updated && !ctx.identityValid) {
                if (s.phase!=="detached" || s.outputs.length || s.windows.length || s.spaces.length ||
                    ctx.generation===saved || ctx.backend!=="none") return
                console.info("CORE_RETIRED")
                stop()
                Qt.callLater(Qt.quit)
                return
            }
            if (s.phase!=="ready" || s.outputs.length!==1 || s.windows.length!==1 || s.spaces.length!==2 ||
                !ctx.identityValid || ctx.backend!=="hyprland" || ctx.canUseJay || ctx.role!=="lab" ||
                s.generation!==ctx.generation || !s.spaces.some(p=>p.name==="1" && p.active && p.focused) ||
                !s.spaces.some(p=>p.name==="escrita" && !p.active) || s.capabilities.observeWindows.state!=="available") return
            const w=s.windows[0]
            if (w.outputIds[0]!=="DP-1" || w.appId!=="org.Fixture" || !s.spaces.some(p=>p.id===w.spaceId && p.name==="1")) return
            if (!first && w.title===(test.renewed?"Fresh":"First") && !w.active) {
                if (ctx.canFocusWindow || ctx.windowIds.length || ctx.focusWindow(w.id,s.generation)!=="unsupported" ||
                        ctx.canSwitchWorkspace || ctx.workspaceIds.length ||
                        ctx.switchWorkspace(s.spaces[1].id,s.generation)!=="unsupported") return Qt.exit(3)
                saved=s.generation
                idBefore=w.id
                first=true
                gc()
                console.info(test.renewed?"CORE_FRESH":"CORE_FIRST")
            } else if (first && !updated && w.id===idBefore && w.active && w.title==="Second" && saved===s.generation) {
                updated=true
                console.info("CORE_REACTIVE")
            }
        }
    }
}
"""
def check(condition,message):
    if not condition:
        raise RuntimeError(message)


def route_windows(lab):
    """Use the real event bridge with inert shortcuts, never register a key."""
    folder=LAB/"adapters/hyprland"
    schema=json.loads((folder/"settings.json").read_text())["groups"]
    fields=[f for g in schema for f in g["fields"] if f.get("command")]
    source=(folder/"Shortcuts.qml").read_text()
    for before,after in [
        ("import Quickshell.Hyprland",""),
        ("target:Hyprland","target:bridge.editor.compositor"),
        ("delegate:GlobalShortcut {","delegate:FakeShortcut {"),
        ("    Instantiator {","""    // Direct reads: a derived count binding can lag on the last removal.
    function handles():int {
        if (registration.model.length!==registration.count) return -1
        if (!registration.count && registration.objectAt(0)) return -1
        return registration.count
    }
    function fire(id:string):bool {
        for (let i=0;i<registration.count;++i) {
            const key=registration.objectAt(i)
            if (key.name!==id || key.appid!=="ananta") continue
            key.pressed()
            key.released()
            return true
        }
        return false
    }
    Instantiator {
        id:registration""")]:
        check(source.count(before)==1,"review global bridge before running")
        source=source.replace(before,after)
    check("Quickshell.Hyprland" not in source and "delegate:GlobalShortcut" not in source,
          "refuse registration in a test")
    (lab/"TestBridge.qml").write_text(source)
    (lab/"FakeShortcut.qml").write_text("""import QtQml
QtObject {
    property string appid
    property string name
    property string description
    signal pressed()
    signal released()
}
""")
    desktop=(LAB/"DesktopTools.qml").read_text()
    switch=desktop[desktop.index("    function switchWindow("):desktop.index("    function confirm(modifier:")]
    check("portable.begin(delta,modifier)" in switch,"review switcher")
    path=lab/"shell.qml"
    fixture=path.read_text().replace("__SHORTCUT_FIELDS__",json.dumps(fields))
    path.write_text(fixture.replace("// SWITCH_WINDOW",switch))


@contextlib.contextmanager
def fixture(mode):
    with tempfile.TemporaryDirectory(prefix="validar-jay-",dir="/tmp") as directory, contextlib.ExitStack() as stack:
        root=Path(directory)
        env=private_env(root)
        env.update(ANANTA_SESSION_BACKEND="hyprland",ANANTA_SESSION_ROLE="lab",ANANTA_TEST_RUN=mode,
                   ANANTA_COMPOSITOR_EXE=sys.executable,HYPRLAND_INSTANCE_SIGNATURE="ananta_fixture",
                   WAYLAND_DISPLAY="wayland-1000")
        if mode in ("spaces","windows"):
            env['ANANTA_DESKTOP']='1'
            env['QT_QUICK_CONTROLS_STYLE']='Basic'
        rt=root/"runtime"
        folder=rt/"hypr/ananta_fixture"
        folder.mkdir(mode=0o700,parents=True)
        lab=root/"laboratorio"
        adapter=lab/"adapters/hyprland"
        adapter.mkdir(mode=0o700,parents=True)
        for name in ("SessionContext.qml","Observation.js","session_identity.py","binaries.py"):
            shutil.copyfile(LAB/name,lab/name)
        for name in ("Adapter.qml","Snapshot.js","Native.qml"):
            shutil.copyfile(LAB/"adapters/hyprland"/name,adapter/name)
        if mode in ("spaces","windows"):
            for ext in ("*.qml","*.js","tuning.json"):
                for p in LAB.glob(ext):
                    if p.name!="shell.qml":
                        shutil.copyfile(p,lab/p.name)
            for name in ("workspace.py","focus_window.py","settings.py","settings.json","hypr_bindings.py","hypr_values.py","hypr_motion.py"):
                shutil.copyfile(LAB/"adapters/hyprland"/name,adapter/name)
            probe="tests/WindowProbe.qml" if mode=="windows" else "tests/WorkspaceProbe.qml"
            shutil.copyfile(LAB/probe,lab/"shell.qml")
            if mode=="windows":
                route_windows(lab)
        else:
            (lab/"shell.qml").write_text(SHELL)
        paths=[rt/"wayland-1000",folder/".socket2.sock",folder/".socket.sock"]
        servers=[]
        for path in paths:
            server=stack.enter_context(socket.socket(socket.AF_UNIX))
            server.bind(str(path))
            server.listen(8)
            servers.append(server)
        log=stack.enter_context((root/"qs.log").open("wb"))
        child=subprocess.Popen(["/usr/bin/qs","-n","-p",str(lab)],env=env,cwd=root,
            stdout=log,stderr=log,stdin=subprocess.DEVNULL)
        try:
            yield root,paths,servers,child,stack
        finally:
            if child.poll() is None:
                child.terminate()
                try:
                    child.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    child.kill()
                    child.wait(timeout=2)


def run(mode):
    with fixture(mode) as (root,paths,servers,child,stack):
        requester=stream=None
        probes=[]
        queries=[]
        step=0
        start=b"CORE_FRESH" if mode=="renewed" else b"CORE_FIRST"
        deadline=time.monotonic()+8
        while child.poll() is None and time.monotonic()<deadline:
            for endpoint in select.select(servers,[],[],.025)[0]:
                conn=stack.enter_context(endpoint.accept()[0])
                conn.settimeout(.5)
                pid,uid,_=struct.unpack("3i",conn.getsockopt(socket.SOL_SOCKET,socket.SO_PEERCRED,12))
                check(uid==os.getuid(),"unexpected peer")
                route=servers.index(endpoint)
                if pid!=child.pid:
                    if requester is None:
                        requester=pid
                    check(pid==requester and conn.recv(1)==b"","probe sent unexpected payload")
                    probes.append(route)
                else:
                    check(probes==[0,1,2],"native module loaded before identity proof")
                    if route==0:
                        # Qt may probe native Wayland after importing the
                        # Hyprland module. This headless listener has no display;
                        # refuse the connection rather than emulate a server.
                        print("[info] Qt attempted the synthetic display after identity validation")
                        conn.close()
                        continue
                    if route==1:
                        check(stream is None,"unexpected second event stream")
                        stream=conn
                    else:
                        check(route==2,"unexpected Wayland client")
                        query=conn.recv(512)
                        check(query in REPLIES and query not in queries,"unexpected command")
                        queries.append(query)
                        reply=REPLIES[query]
                        if mode=="renewed" and query==b"j/clients":
                            reply=[{**reply[0],"title":"Fresh"}]
                        conn.sendall(json.dumps(reply).encode())
                        conn.close()
            result=(root/"qs.log").read_bytes()
            if step==0 and start in result and stream:
                stream.sendall(b"activewindowv2>>123a\nwindowtitlev2>>123a,Second\n")
                step=1
            if step==1 and b"CORE_REACTIVE" in result:
                # Keep the old connection open: retirement must come from
                # the inode watch, not an injected identity or a Qt event.
                path=paths[1 if mode=="first" else 2]
                path.rename(path.with_name("retired"))
                step=2
        output=(root/"qs.log").read_text(errors="replace")
        if (child.returncode or step!=2 or "CORE_RETIRED" not in output or
                any(s in output for s in ("ReferenceError","TypeError","Cannot assign","Binding loop"))):
            print(output[-1900:])
            raise RuntimeError("Unconfirmed identity or model transition "+str((mode,step,len(probes),len(queries))))
        check(set(queries)==set(REPLIES),"incomplete native hydration")
        print("[ok]",mode,": 3 zero-payload peer probes → 4 read requests → 2 workspaces, 1 window → GC, focus + title → inode retirement, empty model")


if __name__=="__main__":
    run("first")
    run("renewed")
