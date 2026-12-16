pragma ComponentBehavior: Bound
import QtQuick

// Keep the restored position relative to the usable area of this output.
// Only the title strip catches drags. The frame still owns its geometry.
MouseArea {
    id: handle
    required property Item frame
    required property var prefs
    property var output: null
    property int margin: 13
    property real zoom: 1
    property real alignment: .5
    property bool maximized: false
    property real horizontal: .5
    property real vertical: .5
    readonly property real insetX: inset("left")
    readonly property real insetY: inset("top")
    readonly property real availableWidth: Math.max(1, frame.parent.width - insetX - inset("right"))
    readonly property real availableHeight: Math.max(1, frame.parent.height - insetY - inset("bottom"))
    readonly property real travelX: Math.max(0, availableWidth - frame.width * zoom)
    readonly property real travelY: Math.max(0, availableHeight - frame.height * zoom)
    readonly property real frameX: Math.round(insetX + travelX * (maximized ? .5 : horizontal))
    readonly property real frameY: Math.round(insetY + travelY * (maximized ? .5 : vertical))
    property point start
    property point grip
    property bool moving: false
    function inset(edge: string): int {
        return (maximized ? 2 : margin) + (output ? prefs.spaceAt(edge, output) : prefs.panelInset(edge))
    }
    onAlignmentChanged: horizontal = alignment
    onDoubleClicked: maximized = !maximized
    onPressed: event => {
        moving = false
        start = mapToItem(frame.parent, event.x, event.y)
        const local = mapToItem(frame, event.x, event.y)
        grip = Qt.point(local.x / frame.width, local.y)
    }
    onPositionChanged: event => {
        if (!pressed) return
        const p = mapToItem(frame.parent, event.x, event.y)
        if (!moving && Math.hypot(p.x-start.x, p.y-start.y) < Qt.styleHints.startDragDistance) return
        moving = true
        maximized = false
        // Restore under the pointer even when the width or scale changes.
        if (travelX > 0)
            horizontal = Math.max(0, Math.min(1, (p.x-insetX-grip.x*frame.width*zoom)/travelX))
        if (travelY > 0)
            vertical = Math.max(0, Math.min(1, (p.y-insetY-grip.y*zoom)/travelY))
    }
}
