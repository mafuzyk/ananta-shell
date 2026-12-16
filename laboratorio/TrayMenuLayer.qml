pragma ComponentBehavior: Bound
import QtQuick
import Quickshell
import Quickshell.Wayland

// A layer-shell bar cannot parent a grabbing xdg popup. On Jay, keep
// keyboard and pointer input on the originating output until dismissal.
PanelWindow {
    id: layer
    required property var menu
    screen: menu.barWindow?.screen ?? null
    anchors { top: true; bottom: true; left: true; right: true }
    color: "transparent"
    exclusionMode: ExclusionMode.Ignore
    WlrLayershell.layer: WlrLayer.Overlay
    WlrLayershell.namespace: "ananta-tray"
    WlrLayershell.keyboardFocus: WlrKeyboardFocus.Exclusive
    MouseArea {
        anchors.fill: parent
        acceptedButtons: Qt.AllButtons
        onPressed: layer.menu.dismissed(false)
    }
}
