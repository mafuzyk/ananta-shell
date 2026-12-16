pragma ComponentBehavior: Bound
import QtQuick
import Quickshell
import Quickshell.Io
import "Snapshot.js" as Snapshot

Item {
    id: root
    visible: false

    required property var sessionContext
    // A scale change need not announce a new monitor. Refresh on Qt geometry,
    // not on our projected outputs: the latter include the response itself.
    readonly property var screenGeometry: sessionContext.logicalScreens
    onScreenGeometryChanged: if (native.item) Qt.callLater(refreshGeometry)
    function refreshGeometry():void {
        if (native.active) native.item?.refreshMonitors()
    }
    // Only numeric geometry and output names leave the optional module.
    readonly property var scaleHints: Array.from(native.item?.monitors || []).filter(Boolean).map(m=>{
        const swap=((m.lastIpcObject?.transform || 0) & 1)!==0
        return {name:m.name,x:m.x,y:m.y,width:swap?m.height:m.width,height:swap?m.width:m.height,scale:m.scale}
    })
    readonly property var snapshot: binding.model.project(sessionContext, native.item, native.status === Loader.Error)

    QtObject {
        id: binding
        readonly property var model: Snapshot.createSession()
    }

    // The observer stays read-only. Only a verified desktop can ask for
    // a specific live target; native handles and the endpoint pin stay here.
    // Workspace and window actions work on both Lua and standard Hyprland IPC;
    // the live settings editor requires the Lua config provider.
    readonly property string pythonBin: Quickshell.env("ANANTA_PYTHON") || "python3"
    readonly property string hyprlandProvider: Quickshell.env("ANANTA_HYPRLAND_PROVIDER") || ""
    readonly property bool settingsSupported: sessionContext.hyprlandDesktop===true && hyprlandProvider!=="standard"
    readonly property bool workspaceControl: sessionContext.hyprlandDesktop===true &&
        snapshot.phase==="ready" && /^[a-f0-9]{64}$/.test(sessionContext.identity?.workspaceStamp || "")
    readonly property var workspaceIds: workspaceControl ? snapshot.spaces.filter(s=>
        s.kind==="normal" && s.outputIds.length===1 && !!selection(s.id,snapshot.generation,false)).map(s=>s.id) : []
    readonly property bool windowControl: workspaceControl &&
        snapshot.capabilities.observeWindows?.state==="available"
    readonly property var windowIds: windowControl ?
        Array.from(binding.model.windowTargets(sessionContext,native.item,snapshot.generation).keys()) : []
    // openwindow gives QS 0.3.2 a toplevel before it fills lastIpcObject.
    // Coalesce arrivals and ask for the missing owner data on a verified
    // desktop only. QS can ignore a refresh while another read is in flight.
    readonly property int partialClients: windowControl ?
        Array.from(native.item?.toplevels || []).filter(w=>w?.workspace && !w.lastIpcObject?.address).length : 0
    onPartialClientsChanged: {
        fillClients.retry=false
        if (partialClients) fillClients.restart()
        else fillClients.stop()
    }
    Timer {
        id:fillClients
        property bool retry:false
        interval:retry ? 180 : 16
        onTriggered:{
            if (!root.partialClients || !root.windowControl) return
            native.item.refreshToplevels()
            if (!retry && root.partialClients) {
                retry=true
                restart()
            }
        }
    }

    // Fixed outcome codes keep IPC failure and a missing Qt event distinct.
    property string lastReason: ""
    property var pending: null
    readonly property bool workspacePending: !!pending && !pending.window
    readonly property bool windowPending: !!pending && pending.window
    signal windowFinished(string result)
    signal workspaceFinished(string result)
    function selection(key:string, epoch:int, window:bool):var {
        if (window) return binding.model.windowTargets(sessionContext,native.item,epoch).get(key)
        return binding.model.target(sessionContext,native.item,key,epoch)
    }
    function current():bool {
        return workspaceControl && !!pending && sessionContext.identity.workspaceStamp===pending.stamp &&
            JSON.stringify(selection(pending.key,pending.epoch,pending.window))===JSON.stringify(pending.target)
    }
    // The helper checks the actual peer. Its event may not have reached Qt;
    // reconcile the model once, then require the visible model to agree.
    property bool awaitingModel:false
    function activeTarget():bool {
        return current() && (pending.window?snapshot.windows:snapshot.spaces).some(row=>row.id===pending.key && row.active)
    }
    onSnapshotChanged: if (awaitingModel) Qt.callLater(settled)
    function settled():void {
        if (awaitingModel && activeTarget()) finish("confirmed","")
    }
    function finish(result:string,reason:string):void {
        if (!pending) return
        lastReason=reason || result
        deadline.stop()
        awaitingModel=false
        const window=pending.window
        pending=null
        if (window) windowFinished(result)
        else workspaceFinished(result)
    }
    function perform(action: string, targetId: string, generation: int): string {
        const fallback=binding.model.perform(sessionContext,generation)
        const window=action==="focusWindow"
        if (fallback==="stale" || !(window ? windowControl : action==="switchWorkspace" && workspaceControl))
            return fallback
        if (pending || helper.running) return "busy"
        const target=selection(targetId,generation,window)
        if (!target || !(window?windowIds:workspaceIds).includes(targetId)) return "stale"
        if ((window?snapshot.windows:snapshot.spaces).some(s=>s.id===targetId && s.active)) return "unchanged"
        lastReason=""
        pending={window,key:targetId,epoch:generation,target,stamp:sessionContext.identity.workspaceStamp}
        const script=window?"adapters/hyprland/focus_window.py":"adapters/hyprland/workspace.py"
        helper.command=[root.pythonBin,"-ISB",Quickshell.shellPath(script)]
        deadline.start()
        helper.running=true
        return "pending"
    }
    Process {
        id:helper
        stdinEnabled:true
        onStarted:{
            if (!root.current()) {
                running=false
                root.finish("stale","")
                return
            }
            // Keep names off argv and out of logs.
            write(JSON.stringify({target:root.pending.target,stamp:root.pending.stamp})+"\n")
        }
        stdout: StdioCollector { id:answer; waitForEnd:true }
        stderr: StdioCollector {}
        onExited:(code,status)=>{
            if (!root.pending) return
            // An empty or interrupted reply cannot stand in for readback.
            if (status!==0) return root.finish("unconfirmed","helper-crash")
            const reason=answer.text.trim()
            if (code!==0 || reason!=="confirmed") {
                const known=reason!=="confirmed" && /^[a-z-]{1,32}$/.test(reason)
                return root.finish("unconfirmed",known?reason:"helper-failed")
            }
            if (!root.current()) return root.finish("unconfirmed","target-changed")
            if (root.activeTarget()) return root.finish("confirmed","")
            root.awaitingModel=true
            if (root.pending.window) native.item.refreshToplevels()
            else native.item.refreshMonitors()
        }
    }
    Timer {
        id:deadline
        interval:1800
        onTriggered:{
            helper.running=false
            root.finish("unconfirmed",root.awaitingModel?"model-timeout":"helper-timeout")
        }
    }

    Loader {
        id: native
        active: binding.model.accepts(root.sessionContext)
        source: active ? Qt.resolvedUrl("Native.qml") : ""
    }
}
