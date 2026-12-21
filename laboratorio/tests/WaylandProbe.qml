import QtQuick
import Quickshell
import "adapters/wayland" as Wayland

ShellRoot {
    id: root
    readonly property string backend: Quickshell.env("ANANTA_SESSION_BACKEND")
    readonly property bool identityValid: true
    readonly property string role: "attached"
    readonly property int generation: 1
    readonly property var outputs: Quickshell.screens.map(s => ({id:s.name, name:s.name,
        x:s.x, y:s.y, width:s.width, height:s.height, scale:1}))
    property string windowId: ""
    property string spaceId: ""
    // Quickshell requires a last input device to issue an activate request.
    FloatingWindow {
        id: input
        visible: true
        title: "Probe input"
        implicitWidth: 160; implicitHeight: 80
        Item {
            focus: true
            Keys.onPressed: event => { input.visible = false }
        }
    }
    Wayland.Adapter { id: adapter; sessionContext: root }
    Timer {
        interval: 150
        running: true
        repeat: true
        onTriggered: {
            if (input.visible) return
            const wins = adapter.snapshot.windows.filter(w => w.appId.startsWith("ananta-"))
            const spaces = adapter.snapshot.spaces
            if (!root.windowId) {
                const win = wins.find(w => !w.active)
                if (wins.length < 2 || !win) return
                root.windowId = win.id
                console.warn("focus", win.id, adapter.perform("focusWindow", win.id, 1))
                return
            }
            if (!root.spaceId && !wins.some(w => w.id === root.windowId && w.active)) return
            {
                if (!root.spaceId) {
                    const space = spaces.find(s => !s.active)
                    if (!space) return
                    root.spaceId = space.id
                    console.warn("switch", space.id, adapter.perform("switchWorkspace", space.id, 1))
                    return
                }
                if (!spaces.some(s => s.id === root.spaceId && s.active)) return
            }
            console.warn("probe-success")
            Qt.quit()
        }
    }
    Timer {
        interval: 7000; running: true
        onTriggered: { console.warn(root.windowId,root.spaceId,JSON.stringify(adapter.snapshot.windows),adapter.lastReason); Qt.quit() }
    }
}
