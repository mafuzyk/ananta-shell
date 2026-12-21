pragma ComponentBehavior: Bound
import QtQuick
import Quickshell
import Quickshell.Io

// A second writer with the same LocalState, not an emulation of the backend.
// The test copies this file into the temporary lab, next to LocalState.qml.
ShellRoot {
    id: peer
    readonly property string runtime: Quickshell.env("XDG_RUNTIME_DIR")
    readonly property string root: runtime.slice(0,-8)
    readonly property bool isolated: Quickshell.env("MAFU_NESTED") === "1" &&
        /^\/tmp\/validar-jay-[\w-]+\/runtime$/.test(runtime) &&
        Quickshell.env("XDG_STATE_HOME") === root + "/state" &&
        Quickshell.screens.length === 1 && Quickshell.screens[0].name === "VO-Lab"
    readonly property var host: ({profiles:{writing:false}})
    property bool ready: false
    property string error: ""
    property var notes: []
    property string density: "normal"
    function snapshotLocal(): var {
        return {notes:notes.slice(), settingsDensity:density}
    }
    function reloadFromDisk(): void {
        ready = false
        state.reload()
    }
    LocalState { id: saved; owner: peer }
    FileView {
        id: state
        path: peer.isolated ? peer.root + "/state/ananta/editor/shell.json" : ""
        onLoaded: {
            if (!peer.isolated) return
            const raw = text(), data = JSON.parse(raw)
            peer.notes = data.notes || []
            peer.density = data.settingsDensity || "normal"
            saved.loaded(raw)
            peer.error = ""
            peer.ready = true
        }
    }
    IpcHandler {
        enabled: peer.isolated
        target: "vizinho"
        function editar(mode: string): void {
            if (!peer.isolated || !peer.ready || saved.busy) return
            if (mode === "reload") { peer.reloadFromDisk(); return }
            if (mode === "density") peer.density = "compact"
            else if (mode === "note") peer.notes = ["Nota C"]
            else return
            saved.schedule()
        }
        function estado(): string {
            return JSON.stringify({busy:saved.busy || !peer.ready, conflict:saved.conflict, error:peer.error,
                sample:peer.notes[0] || "", density:peer.density})
        }
    }
}
