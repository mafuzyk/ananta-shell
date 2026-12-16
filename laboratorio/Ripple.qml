pragma ComponentBehavior: Bound
import QtQuick
import "Motion.js" as Motion

// Lightweight Material 3 press ripple (end4-pC RippleButton):
// radius expands over 1200ms and opacity fades over 2400ms, both using the
// standardDecel curve. Neither animation is ever started when motion is off.
Item {
    id: root
    property var prefs: null
    property color color: "#2effffff"
    property real maxRadius: 0
    property real spread: 0
    property real centerX: width / 2
    property real centerY: height / 2
    property bool active: false
    readonly property bool animated: Motion.scaled(1, root.prefs) > 0

    clip: true

    onAnimatedChanged: if (!root.animated) root.clear()

    function clear(): void {
        grow.stop()
        fade.stop()
        root.active = false
        root.spread = 0
        dot.opacity = 0
    }
    function press(x: real, y: real): void {
        if (!root.animated) { root.clear(); return }
        const px = isFinite(x) ? Math.max(0, Math.min(root.width, x)) : root.width / 2
        const py = isFinite(y) ? Math.max(0, Math.min(root.height, y)) : root.height / 2
        const dx = Math.max(px, root.width - px)
        const dy = Math.max(py, root.height - py)
        root.maxRadius = Math.sqrt(dx * dx + dy * dy)
        root.centerX = px
        root.centerY = py
        fade.stop()
        grow.stop()
        root.active = true
        root.spread = 0
        dot.opacity = 1
        grow.start()
    }
    function release(): void {
        if (!root.active) return
        if (!root.animated) { root.clear(); return }
        fade.restart()
    }

    Rectangle {
        id: dot
        visible: root.active
        width: root.spread * 2
        height: width
        radius: width / 2
        x: root.centerX - width / 2
        y: root.centerY - height / 2
        color: root.color
        opacity: 0
        antialiasing: true
    }
    MotionNumber {
        id: grow
        target: root
        property: "spread"
        from: 0
        to: root.maxRadius
        prefs: root.prefs
        base: 1200
        curveName: "standardDecel"
    }
    MotionNumber {
        id: fade
        target: dot
        property: "opacity"
        to: 0
        prefs: root.prefs
        base: 2400
        curveName: "standardDecel"
        onFinished: root.clear()
    }
}
