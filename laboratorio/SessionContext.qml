pragma ComponentBehavior: Bound

import QtQuick
import Quickshell
import Quickshell.Io
import "Observation.js" as Observation

// Observation v1 remains read-only. The login and the secure lock keep their original
// lifecycle. Loading an optional compositor must never gate local preferences.
Scope {
    id: ctx
    required property var screens
    readonly property var logicalScreens: identityValid ? Observation.normalizeOutputs(screens) : []
    // A Wayland QScreen can report a rounded buffer scale. Only take a
    // fractional correction when the adapter confirms this logical geometry.
    readonly property var outputs: backend==="hyprland" && adapter.status===Loader.Ready
        ? Observation.scaledOutputs(logicalScreens,adapter.item?.scaleHints || []) : logicalScreens
    readonly property string backend: identity.backend
    readonly property string role: identity.role
    readonly property bool identityValid: identity.identityValid
    readonly property var adapterRegistry: ({
        hyprland: "adapters/hyprland/Adapter.qml",
        niri: "adapters/wayland/Adapter.qml",
        mangowc: "adapters/wayland/Adapter.qml",
        labwc: "adapters/wayland/Adapter.qml"
    })
    readonly property bool hasCompositor: identityValid && backend !== "none"
    readonly property int generation: epoch
    readonly property bool canUseJay: false
    readonly property bool requested: !!Quickshell.env("ANANTA_SESSION_BACKEND")
    // A data-only observer must never turn an editor into a layer-shell desktop.
    // Privileged services still belong exclusively to their original lifecycle.
    readonly property bool portableRequested: ["niri","mangowc","labwc"].includes(Quickshell.env("ANANTA_SESSION_BACKEND")) &&
        Quickshell.env("ANANTA_SESSION_ROLE")==="attached" && Quickshell.env("ANANTA_DAILY")==="1"
    readonly property bool desktopRequested: Quickshell.env("ANANTA_DESKTOP")==="1" && (portableRequested || (
        Quickshell.env("ANANTA_SESSION_BACKEND")==="hyprland" &&
        ["lab","attached"].includes(Quickshell.env("ANANTA_SESSION_ROLE"))))
    // Issued only by the private preview launcher. The Python preflight also
    // verifies the namespace, display inode, binary and both socket owners.
    readonly property bool recoveryPreview: desktopRequested && Quickshell.env("ANANTA_SESSION_ROLE")==="lab" &&
        Quickshell.env("ANANTA_GUEST")==="1" && !!Quickshell.env("ANANTA_LAB_PIN")
    readonly property bool retiredPreview: recoveryPreview && surface.retired && !identityValid
    readonly property bool desktopActive: surface.mapped && identityValid
    readonly property bool hyprlandDesktop: desktopActive && backend==="hyprland"
    readonly property bool portableDesktop: desktopActive && portableRequested && backend!=="hyprland"
    readonly property bool awaitingDesktop: desktopRequested && !surface.mapped && !surface.retired
    // Decide once per process. A delayed monitor during hotplug must not open an
    // editor or steal focus. A retired adapter can only return in a new process.
    QtObject {
        id: surface
        property bool mapped: false
        property bool retired: false
        readonly property bool ready: ctx.desktopRequested && !retired && ctx.identityValid &&
            ctx.snapshot.phase==="ready" && (ctx.portableRequested ?
                ctx.role==="attached" && ctx.logicalScreens.length>0 && ctx.snapshot.capabilities.observeOutputs.state==="available" :
                ctx.backend==="hyprland" && ["lab","attached"].includes(ctx.role) && ctx.snapshot.capabilities.observeSpaces.state==="available")
        onReadyChanged: if (ready) mapped = true
    }
    Timer {
        interval: 4500
        running: ctx.awaitingDesktop
        onTriggered: {
            verify.running=false
            ctx.disconnectAdapter("desktop-timeout")
        }
    }
    property int epoch: 0
    property var identity: ({backend:"none",role:"editor",identityValid:false,reason:"editor"})
    readonly property var snapshot: {
        if (!identityValid) return Observation.blank("none",generation,"detached",identity.reason)
        if (adapter.status===Loader.Error)
            return Observation.blank(backend,generation,"detached","adapter-missing")
        if (!adapter.item) return Observation.blank(backend,generation,"starting","loading")
        return Observation.checked(ctx,adapter.item.snapshot)
    }
    readonly property string focusedOutputId: identityValid && snapshot.phase === "ready" ? Observation.focusedOutputId(snapshot) : ""

    // Separate, narrow capability. Do not grant editor or observer actions.
    // Workspace/window actions work on both Lua and standard Hyprland;
    // Hyprland settings editing requires the Lua config provider.
    readonly property string hyprlandProvider: hyprlandDesktop && adapter.status===Loader.Ready ?
        (adapter.item?.hyprlandProvider || "") : ""
    readonly property bool canEditHyprlandSettings: hyprlandDesktop && adapter.status===Loader.Ready &&
        adapter.item?.settingsSupported===true
    readonly property bool canEditPortableSettings: portableDesktop && adapter.status===Loader.Ready &&
        adapter.item?.settingsSupported===true
    readonly property bool canSwitchWorkspace: desktopActive && adapter.status===Loader.Ready &&
        adapter.item?.workspaceControl===true
    readonly property var workspaceIds: canSwitchWorkspace ? adapter.item.workspaceIds : []
    readonly property bool workspacePending: canSwitchWorkspace && !!adapter.item?.workspacePending
    readonly property bool canFocusWindow: desktopActive && adapter.status===Loader.Ready && adapter.item?.windowControl===true
    readonly property var windowIds: canFocusWindow ? adapter.item.windowIds : []
    readonly property bool windowPending: canFocusWindow && !!adapter.item?.windowPending
    signal windowFinished(string result)
    signal workspaceFinished(string result)
    Connections {
        target:ctx.canSwitchWorkspace || ctx.canFocusWindow ? adapter.item : null
        function onWindowFinished(result) { ctx.windowFinished(result) }
        function onWorkspaceFinished(result) { ctx.workspaceFinished(result) }
    }
    function focusWindow(key:string,epoch:int):string {
        if (epoch!==generation || !identityValid) return "stale"
        if (!canFocusWindow) return "unsupported"
        return adapter.item.perform("focusWindow",key,epoch)
    }
    function switchWorkspace(key:string,epoch:int):string {
        if (epoch!==generation || !identityValid) return "stale"
        if (!canSwitchWorkspace) return "unsupported"
        return adapter.item.perform("switchWorkspace",key,epoch)
    }

    function disconnectAdapter(why:string):void {
        if (workspacePending) workspaceFinished("stale")
        if (windowPending) windowFinished("stale")
        surface.retired = true
        adapter.source=""
        identity=({backend:"none",role:"editor",identityValid:false,reason:why})
        ++epoch
    }
    function accept(data:var):void {
        if (surface.retired || data?.version!==1 || data.identityValid!==true ||
            data.backend!==Quickshell.env("ANANTA_SESSION_BACKEND") || data.role!==Quickshell.env("ANANTA_SESSION_ROLE") ||
            !Number.isInteger(data.generation) || data.generation<1 || data.generation>2147483645 ||
            !Object.prototype.hasOwnProperty.call(adapterRegistry, data.backend) || !["lab","managed","attached"].includes(data.role)) {
            disconnectAdapter("unverified")
            return
        }
        epoch=data.generation
        identity=data
        const file=adapterRegistry[data.backend]
        adapter.setSource(Qt.resolvedUrl(file),{sessionContext:ctx})
    }
    Component.onCompleted: if (requested) {
        guard.start()
        verify.running=true
    }
    Process {
        id: verify
        command: [(Quickshell.env("ANANTA_PYTHON") || "python3"),"-I","-S","-B",Quickshell.shellPath("session_identity.py"),"--watch"]
        stdinEnabled: true
        stdout: SplitParser {
            onRead: line=>{
                if (!guard.running || !verify.running) return
                guard.stop()
                let report=null
                try { report=JSON.parse(line) } catch (_) {}
                ctx.accept(report)
            }
        }
        stderr: StdioCollector {}
        onExited:{
            if (guard.running || ctx.identityValid) {
                guard.stop()
                ctx.disconnectAdapter("peer-lost")
            }
        }
    }
    Timer {
        id: guard
        interval:3000
        onTriggered:{
            verify.running=false
            ctx.disconnectAdapter("probe-timeout")
        }
    }
    Loader { id: adapter; asynchronous:true }
}
