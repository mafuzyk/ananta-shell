"""Test the normal editor route on a private copy, private Wayland display but no adapter."""
from pathlib import Path
import json
import shutil
import subprocess

from atalhos_jay import isolated

LAB=Path(__file__).resolve().parents[1]
PROBE="""
    QtTest.TestEvent { id: events }
    Timer {
        id: editorProbe
        running: true
        repeat: true
        interval: 70
        property int phase: 0
        property int ticks: 0
        property bool busy: false
        function find(node:var,key:string):var {
            if (!node?.visible) return null
            if (node.objectName===key) return node
            for (const child of node.children || []) {
                const item=find(child,key)
                if (item) return item
            }
            return null
        }
        function finish(what:string):void {
            stop()
            console.info(what,phase)
            Qt.callLater(Qt.quit)
        }
        onTriggered:{
            if (busy) return
            const ctx=root.compositor,p=root.profile,m=root.profiles,j=lab.settings()
            if (root.session || ctx.identityValid || ctx.backend!=="none" ||
                    ctx.snapshot.phase!=="detached" || ctx.snapshot.windows.length ||
                    ctx.snapshot.spaces.length || j.ready || j.loading || j.usedConnector ||
                    root.tools.active || root.tools.windows.length)
                return finish("EDITOR_WRONG_BACKEND")
            if (++ticks>140 || p.error || m.failed) return finish("EDITOR_BLOCKED")
            if (!p.ready || p.preparing || p.saving || m.busy) return
            if (phase===0) {
                lab.showSettings("bar")
                lab.studio("bar")
                ++phase
            } else if (phase===1) {
                const left=find(lab,"bar-edge-left")
                if (!left?.enabled || !left.Accessible.name || left.width<2) return
                busy=true
                const issue=WindowProbe.exercise(events, lab, "material-title-drag", 490, 6)
                busy=false
                if (issue) return finish("EDITOR_WINDOW "+issue)
                left.click()
                ++phase
            } else if (phase===2 && p.barEdge==="left" && p.vertical) {
                lab.showSettings("profiles")
                ++phase
            } else if (phase===3 && m.active) {
                m.inspect(Quickshell.env("HOME")+"/fixture.json",false)
                ++phase
            } else if (phase===4 && m.canApply && m.selected?.hasJay && !m.applyJay) {
                m.apply()
                ++phase
            } else if (phase===5 && p.barEdge==="bottom" && m.canUndo && !m.undoBlocked) {
                const undo=find(lab,"profile-undo")
                if (!undo?.enabled || !undo.click) return
                undo.click()
                ++phase
            } else if (phase===6 && p.barEdge==="left" && p.vertical && !m.canUndo && !p.conflicted) {
                if (p.language!=="en") return finish("EDITOR_WRONG_LANGUAGE")
                lab.showSettings("lock")
                ++phase
            } else if (phase===7) {
                const blur=find(lab,"lock-range-lockBlur"), shade=find(lab,"lock-range-lockShade")
                if (!blur || !shade) return
                blur.value=67
                blur.moved()
                shade.value=57
                shade.moved()
                if (!saveLater.running || p.lockBlur!==67 || p.lockShade!==57) return finish("EDITOR_NO_PENDING_CHANGE")
                stop()
                console.info("EDITOR_OK",phase)
                window.contentItem.Window.window.close()
            }
        }
    }
"""


def verify(root,lab,env):
    isolated(root,env)
    if lab.resolve()!=root/"copia/laboratorio":
        raise RuntimeError("Not a test copy")
    entry=lab.parent/"abrir.sh"
    shutil.copyfile(LAB.parent/"abrir.sh",entry)
    shell=lab/"shell.qml"
    original=shell.read_text()
    if original.count("    id: root\n")!=1:
        raise RuntimeError("Editor probe marker missing")
    shutil.copyfile(LAB/"tests/WindowProbe.js",lab/"WindowProbe.js")
    imports='import QtTest as QtTest\nimport "WindowProbe.js" as WindowProbe\n'
    shell.write_text(original.replace("import QtQuick\n","import QtQuick\n"+imports)
                     .replace("    id: root\n","    id: root\n"+PROBE))
    state=root/"state/ananta/editor"
    profile=state/"shell.json"
    profile.write_text(json.dumps({"version":1,"language":"en","barEdge":"top","settingsTheme":"material",
        "welcomeSeen":True,"reduceMotion":True,"includeBackdrop":False,"city":{"name":"Sample","lat":0,"lon":0}}))
    (root/"home/fixture.json").write_text(json.dumps({"version":1,"format":"mafu-shell-profile",
        "shell":{"barEdge":"bottom"},"jay":{"theme_border_width":5}}))
    # A stale hint must not opt an ordinary editor into native observation.
    # Exercise native Wayland close and storage. The lock preview doesn't
    # need the OpenGL wallpaper textures for this interaction test.
    env=dict(env,ANANTA_SESSION_BACKEND="hyprland",ANANTA_SESSION_ROLE="lab",QT_QUICK_BACKEND="software")
    env.pop("QSG_RHI_BACKEND",None)
    try:
        run=subprocess.run(["/usr/bin/bash",entry],env=env,cwd=root,
            stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
            text=True,errors="replace",timeout=22)
    except subprocess.TimeoutExpired as exc:
        output=exc.stdout or ""
        if isinstance(output,bytes): output=output.decode(errors="replace")
        print(output[-4000:])
        raise RuntimeError("Editor timed out before closing") from exc
    if (run.returncode or "EDITOR_OK" not in run.stdout or any(s in run.stdout for s in
            ("TypeError","ReferenceError","Binding loop","Cannot assign","Could not load"))):
        print(run.stdout[-2400:])
        raise RuntimeError("Editor did not verify the visual-only path")
    restored=json.loads(profile.read_text())
    if (restored.get("barEdge")!="left" or restored.get("language")!="en"
            or restored.get("lockBlur")!=67 or restored.get("lockShade")!=57
            or (state/"config.toml").exists()):
        raise RuntimeError("Lost editor changes or wrote a native config")
    print("[ok] abrir.sh: detached Material drag, maximize and restore → Bar/Left → profile → Undo/Left → both lock sliders saved on immediate native close, en, no Jay config")
