pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls as Controls
import "Looks.js" as Looks

// Restyles Qt Quick Controls' engine-wide shared attached ToolTip singleton once
// a mapped host window is shown so hidden overlays never allocate extra popups.
Item {
    id: skin
    visible: false
    width: 0
    height: 0
    required property var theme
    property bool active: true
    property bool suppressed: false
    property var shared: null
    readonly property bool showing: !!shared?.visible
    onSuppressedChanged: if (suppressed) shared?.close()
    Connections {
        target: skin.shared
        function onAboutToShow(): void {
            if (skin.suppressed) Qt.callLater(function() {
                if (skin.suppressed) skin.shared?.close()
            })
        }
    }
    Binding {
        target: skin.shared
        when: !!skin.shared && skin.suppressed
        property: "opacity"
        value: 0
    }

    readonly property color fill: Qt.alpha(Looks.popupSurface(theme), 0.96)
    readonly property color stroke: theme && theme.accent ? Qt.alpha(theme.accent, 0.28) : "#38ffffff"
    readonly property color ink: Looks.fitAccent(theme?.ink || "#f4f5f8", fill, 7)
    readonly property string family: theme && theme.family ? String(theme.family) : ""
    readonly property real radius: theme && theme.curve ? Math.min(12, Math.max(6, Math.round(theme.curve * 0.45))) : 10

    Component {
        id: bgComp
        Rectangle {
            radius: skin.radius
            color: skin.fill
            border.width: 1
            border.color: skin.stroke
        }
    }

    Component {
        id: contentComp
        Text {
            id: label
            property var tip: null
            width: Math.min(280, Math.ceil(metrics.boundingRect.width) + 2)
            text: tip ? tip.text : ""
            textFormat: Text.PlainText
            color: skin.ink
            font.family: skin.family
            font.pixelSize: 13
            font.weight: 540
            wrapMode: Text.Wrap
            maximumLineCount: 4
            elide: Text.ElideRight
            TextMetrics {
                id: metrics
                font: label.font
                text: label.text
            }
        }
    }

    function apply(): void {
        if (shared || !active) return
        const tip = Controls.ToolTip.toolTip
        if (!tip) return
        shared = tip
        tip.padding = 7
        tip.leftPadding = 11
        tip.rightPadding = 11
        tip.margins = 10
        const hostItem = tip.popupItem || null
        tip.background = bgComp.createObject(hostItem)
        tip.contentItem = contentComp.createObject(hostItem, { tip: tip })
    }

    onActiveChanged: if (active && !shared) Qt.callLater(apply)
    Component.onCompleted: if (active) Qt.callLater(apply)
    Component.onDestruction: {
        // The singleton can outlive the last attached button during shutdown.
        if (shared) {
            shared.close()
            shared.parent = null
        }
    }
}
