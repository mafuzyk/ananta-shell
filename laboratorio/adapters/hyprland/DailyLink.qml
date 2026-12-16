pragma ComponentBehavior: Bound
import QtQuick
import Quickshell
import Quickshell.Io
import Quickshell.Hyprland

// One-way liveness and configuration reload events for our supervisor.
// Never forward raw events, titles, clipboard contents or configuration.
Item {
    id: link
    visible: false
    readonly property bool online: stream.connected
    function pulse(value: string): void {
        if (!stream.connected) return
        stream.write(value)
        stream.flush()
    }
    Socket {
        id: stream
        path: Quickshell.env("ANANTA_DAILY_EVENTS") || ""
        connected: path.startsWith("/")
        onConnectionStateChanged: if (connected) link.pulse("p")
    }
    Timer {
        interval: 10000
        repeat: true
        running: link.online
        onTriggered: link.pulse("p")
    }
    Connections {
        target: Hyprland
        function onRawEvent(event): void {
            if (event.name === "configreloaded") link.pulse("c")
        }
    }
}
