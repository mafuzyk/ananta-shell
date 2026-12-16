pragma ComponentBehavior: Bound
import QtQuick
import Quickshell
import Quickshell.Wayland

// Disposable private Wayland client. Never requests a login or receives input.
ShellRoot {
    id: fixture
    readonly property bool isolated: Quickshell.env("ANANTA_GUEST")==="1" &&
        Quickshell.env("MAFU_NESTED")==="1" && !Quickshell.env("WAYLAND_SOCKET") &&
        Quickshell.env("XDG_RUNTIME_DIR")==="/tmp/mafu-g" &&
        Quickshell.env("WAYLAND_DISPLAY")==="wayland-1" &&
        Quickshell.env("HOME")==="/tmp/mafu-g/home" &&
        Quickshell.shellPath("TestLock.qml")==="/opt/ananta/TestLock.qml"
    WlSessionLock {
        id: locker
        WlSessionLockSurface { color: "#281529" }
    }
    Component.onCompleted: if (isolated) locker.locked=true; else Qt.callLater(Qt.quit)
    Timer {
        running: fixture.isolated && locker.secure
        interval: 2000
        onTriggered: {
            locker.locked=false
            finish.start()
        }
    }
    Timer { id: finish; interval:180; onTriggered:Qt.quit() }
}
