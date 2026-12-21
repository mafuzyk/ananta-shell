pragma ComponentBehavior: Bound
import QtQuick
import Quickshell
import Quickshell.Io

Item {
    visible: false
    readonly property bool online: stream.connected
    Socket {
        id: stream
        path: Quickshell.env("ANANTA_DAILY_EVENTS") || ""
        connected: path.startsWith("/")
        onConnectionStateChanged: if (connected) { write("p"); flush() }
    }
}
