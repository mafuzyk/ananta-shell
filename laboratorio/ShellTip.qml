pragma ComponentBehavior: Bound
import QtQuick
import Quickshell
import "Looks.js" as Looks
import "Motion.js" as Motion

// Single shared Wayland tooltip popup per bar, tray or dock. Anchors outside
// the host window so it never covers neighboring icons or apps, and keeps zero
// per-button QObject overhead while idle.
Item {
    id: root
    visible: false
    width: 0
    height: 0
    property string edge: "top"
    property int gap: 8
    property var theme: null
    property var host: null

    property Item target: null
    property string text: ""
    property bool armed: false
    property point center: Qt.point(0, 0)

    readonly property bool blocked: !!host?.guard?.locked || !!host?.guard?.secure ||
        !!host?.expanded || !!host?.tools?.suppressTips || !!host?.tools?.page
    readonly property bool eligible: target !== null && target.visible && target.enabled && text.length > 0 && !blocked

    onEligibleChanged: if (!eligible) clear()

    function show(item: Item, label: string, ms: int): void {
        if (!item || !item.visible || !item.enabled || !label || blocked) {
            if (item === target) clear()
            return
        }
        target = item
        text = label
        center = item.mapToItem(null, item.width / 2, item.height / 2)
        if (armed) return
        if (ms <= 0) {
            showTimer.stop()
            armed = true
        } else {
            showTimer.interval = ms
            showTimer.restart()
        }
    }

    function hide(item: Item): void {
        if (!item || item === target) clear()
    }

    function clear(): void {
        showTimer.stop()
        armed = false
        target = null
    }

    Timer {
        id: showTimer
        interval: 420
        repeat: false
        onTriggered: {
            if (root.eligible) {
                root.center = root.target.mapToItem(null, root.target.width / 2, root.target.height / 2)
                root.armed = true
            }
        }
    }

    property real fade: armed && eligible ? 1 : 0
    Behavior on fade {
        id: fadeBehavior
        MotionNumber {
            prefs: root.host?.profile
            token: "elementMove"
            base: fadeBehavior.targetValue > 0 ? 135 : 85
            curveName: "expressiveFastEffects"
        }
    }

    readonly property int awayEdge: edge === "bottom" ? Edges.Top
        : edge === "left" ? Edges.Right
        : edge === "right" ? Edges.Left
        : Edges.Bottom
    readonly property color fill: Qt.alpha(Looks.popupSurface(theme), 0.96)
    readonly property color stroke: theme && theme.accent ? Qt.alpha(theme.accent, 0.28) : "#38ffffff"
    readonly property color ink: Looks.fitAccent(theme?.ink || "#f4f5f8", fill, 7)
    readonly property string family: theme && theme.family ? String(theme.family) : ""
    readonly property real radius: theme && theme.curve ? Math.min(12, Math.max(6, Math.round(theme.curve * 0.45))) : 10

    Loader {
        active: !root.blocked && root.fade > 0 && root.QsWindow.window !== null
        sourceComponent: PopupWindow {
            id: popup
            visible: true
            color: "transparent"
            mask: Region { item: null }

            anchor {
                window: root.QsWindow.window
                adjustment: PopupAdjustment.Slide
                rect.x: root.edge === "left" ? (root.QsWindow.window?.width ?? 0) + root.gap
                    : root.edge === "right" ? -root.gap
                    : Math.round(root.center.x)
                rect.y: root.edge === "top" ? (root.QsWindow.window?.height ?? 0) + root.gap
                    : root.edge === "bottom" ? -root.gap
                    : Math.round(root.center.y)
                rect.width: 1
                rect.height: 1
                edges: root.awayEdge
                gravity: root.awayEdge
            }

            implicitWidth: box.implicitWidth
            implicitHeight: box.implicitHeight

            Rectangle {
                id: box
                anchors.centerIn: parent
                implicitWidth: Math.ceil(label.width) + 22
                implicitHeight: Math.ceil(label.implicitHeight) + 12
                radius: root.radius
                color: root.fill
                border.width: 1
                border.color: root.stroke
                opacity: root.fade
                scale: 0.97 + 0.03 * root.fade
                transform: Translate {
                    x: root.edge === "left" ? -4 * (1 - root.fade) : root.edge === "right" ? 4 * (1 - root.fade) : 0
                    y: root.edge === "top" ? -4 * (1 - root.fade) : root.edge === "bottom" ? 4 * (1 - root.fade) : 0
                }

                TextMetrics {
                    id: metrics
                    font: label.font
                    text: root.text
                }

                Text {
                    id: label
                    anchors.centerIn: parent
                    width: Math.min(260, Math.ceil(metrics.boundingRect.width) + 2)
                    horizontalAlignment: Text.AlignHCenter
                    text: root.text
                    textFormat: Text.PlainText
                    color: root.ink
                    font.family: root.family
                    font.pixelSize: 13
                    font.weight: 540
                    maximumLineCount: 2
                    wrapMode: Text.Wrap
                    elide: Text.ElideRight
                    Accessible.ignored: true
                }
            }
        }
    }
}
