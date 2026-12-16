pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Controls as Controls
import Quickshell
import "Looks.js" as Looks
import "Motion.js" as Motion

Item {
    id: switcher
    required property var tools
    readonly property var theme: tools.theme
    readonly property var items: tools.sequence
    readonly property var target: items[tools.current] || null
    readonly property bool entered: tools.page==="windows" && tools.presence>=.995
    readonly property bool motion:tools.prefs.motion
    property bool shown:false
    property real enterScale:shown || !motion ? 1 : .92
    Behavior on enterScale { enabled: switcher.shown; MotionNumber { prefs: switcher.tools.prefs; token: "elementMoveEnter" } }
    Component.onCompleted: {
        if (tools.page==="windows" && motion) Qt.callLater(function(){ if (switcher.tools.page==="windows") switcher.shown=true })
        else shown = tools.page==="windows" || !motion
    }
    Connections {
        target: switcher.tools
        function onPageChanged() {
            if (switcher.tools.page==="windows" && switcher.motion) {
                switcher.shown=false
                Qt.callLater(function(){ if (switcher.tools.page==="windows") switcher.shown=true })
            } else {
                switcher.shown = switcher.tools.page==="windows" || !switcher.motion
            }
        }
    }
    readonly property bool compact: tools.prefs.titleOnly
    readonly property int previewExtra: tools.previewMode ? Math.max(0,Math.min(64,Math.round(height*.22)-82)) : 0
    readonly property int cardWidth: tools.previewMode ? 205 : 155
    readonly property int columns: Math.min(7, Math.max(1,Math.floor((width-70)/cardWidth)))
    readonly property int cell: Math.min(cardWidth, Math.floor((width-60)/columns))
    readonly property color plate: Qt.tint(Qt.darker(theme.base,3.05),"#620c0913")
    readonly property string headline: target ? (target.title || appName(target)) : I18n.t("Nenhuma janela disponível")
    readonly property real scaleFactor: Math.min(1, (width-20)/390)

    function appName(win: var): string {
        const id = win?.appId || ""
        if (id === "org.quickshell" || id === "quickshell") return "Quickshell"
        return (id ? DesktopEntries.heuristicLookup(id)?.name : "") || id.split(".").pop() || I18n.t("Janela")
    }
    function appIcon(win: var): string {
        const id = win?.appId || ""
        if (!id) return ""
        const icon = DesktopEntries.heuristicLookup(id)?.icon
        return icon ? theme.model.iconUrl(icon) : theme.model.appIconUrl(id)
    }
    component Label: Text {
        property int weight: 530
        font.family: switcher.theme.family
        font.weight: weight
        font.variableAxes: ({"wght":weight})
        font.pixelSize: 15
        color: switcher.theme.ink
        textFormat: Text.PlainText
        elide: Text.ElideRight
        maximumLineCount: 1
        verticalAlignment: Text.AlignVCenter
    }
    component Glyph: Text {
        font.family: switcher.theme.symbolFamily
        font.pixelSize: 26
        font.weight: 450
        font.features: ({"liga":1})
        color: switcher.theme.accent
        Accessible.ignored: true
    }
    MouseArea { anchors.fill: parent; onClicked: switcher.tools.dismiss() }
    Rectangle {
        id: plate
        anchors.centerIn: parent
        width: Math.max(385, Math.min(switcher.columns,switcher.items.length)*switcher.cell + 26)
        height: switcher.items.length > 0 ? (switcher.compact ? 135 : 222+switcher.previewExtra) : 97
        visible: switcher.tools.page==="windows" || switcher.tools.presented==="windows"
        opacity: switcher.shown || !switcher.motion ? 1 : 0
        Behavior on opacity { MotionNumber { prefs: switcher.tools.prefs; token: "elementMoveFast" } }
        scale: switcher.scaleFactor*switcher.enterScale*(1-.036*switcher.tools.retreat)
        transform: Translate { y: 9*switcher.tools.retreat }
        radius: 36
        color: Qt.alpha(switcher.plate,.978)
        border.width: 1
        border.color: Qt.alpha(switcher.theme.accent,.38)
        MouseArea { anchors.fill: parent }
        Row {
            x: 24; y: 19; height: 33; spacing: 12
            Glyph { text: "filter_none"; font.pixelSize: 23; anchors.verticalCenter: parent.verticalCenter }
            Label {
                text: switcher.headline
                width: plate.width - 152; weight: 620; font.pixelSize: 18
                anchors.verticalCenter: parent.verticalCenter
                Accessible.role: Accessible.StaticText
            }
        }
        Rectangle {
            visible: switcher.items.length > 0
            width: 69; height: 30
            x: plate.width - 91; y: 19
            radius: 16
            color: Qt.alpha(switcher.theme.accent,.12)
            Label {
                anchors.centerIn: parent; weight: 580
                text: (switcher.tools.current+1) + " / " + switcher.items.length
                font.pixelSize: 14
                color: switcher.theme.accent
            }
        }
        ListView {
            id: cards
            anchors.horizontalCenter: parent.horizontalCenter
            width: Math.min(switcher.columns, switcher.items.length)*switcher.cell
            height: switcher.compact ? 60 : 144+switcher.previewExtra
            y: 62
            clip: true
            interactive: false
            orientation: ListView.Horizontal
            model: switcher.items
            currentIndex: switcher.tools.current
            highlightMoveDuration:switcher.entered ? Motion.ms(118, switcher.tools.prefs) : 0
            highlightMoveVelocity:-1
            highlight:Item {
                width:switcher.cell;height:cards.height
                Rectangle {anchors.fill:parent;anchors.margins:4;radius:switcher.compact?15:25;color:switcher.theme.accent}
            }
            onCurrentIndexChanged: if (currentIndex >= 0) positionViewAtIndex(currentIndex,ListView.Contain)
            delegate: Controls.AbstractButton {
                id: card
                required property int index
                required property var modelData
                readonly property bool selected: index === switcher.tools.current
                readonly property string name: switcher.appName(modelData)
                readonly property string caption: Looks.switchCaption(modelData,switcher.items,name,switcher.compact)
                width: switcher.cell; height: cards.height
                Accessible.name: caption===name ? (modelData?.title || name) : name + ": " + caption
                Accessible.selected: selected
                hoverEnabled: true
                onClicked: { switcher.tools.current = index; switcher.tools.confirm("") }
                background: Rectangle {
                    anchors.fill: parent; anchors.margins: 4
                    radius: switcher.compact ? 15 : 25
                    color:card.selected?"transparent":Qt.alpha(switcher.theme.ink,card.hovered ? .16 : .07)
                }
                contentItem: Item {
                    WindowThumbnail {
                        id: preview
                        tools: switcher.tools
                        position: card.index
                        anchors.horizontalCenter: parent.horizontalCenter
                        y: 13; height: 82+switcher.previewExtra; width: parent.width - 32
                    }
                    Item {
                        visible: !switcher.compact && !preview.visible
                        anchors.horizontalCenter: parent.horizontalCenter
                        width: 69; height: 69
                        y: (card.selected?17:21) + switcher.previewExtra/2
                        scale:card.selected?1.06:1
                        Behavior on y { MotionNumber { prefs:switcher.tools.prefs; token:"elementMoveFast" } }
                        Behavior on scale { MotionNumber { prefs:switcher.tools.prefs; token:"elementMoveFast" } }
                        Image {
                            id: app
                            anchors.fill: parent; anchors.margins: 2
                            source: switcher.appIcon(card.modelData)
                            sourceSize: Qt.size(92,92)
                            fillMode: Image.PreserveAspectFit
                            asynchronous: false
                            visible: status === Image.Ready
                        }
                        Rectangle {
                            visible: !app.visible
                            anchors.fill: parent
                            radius: 23
                            rotation: -7
                            color: card.selected ? switcher.theme.accentText :
                                card.index%2 ? switcher.theme.tertiary : switcher.theme.secondary
                            Label {
                                anchors.centerIn: parent; rotation: 7
                                text: card.caption.charAt(0).toUpperCase()
                                weight: 770; font.pixelSize: 35
                                color: Looks.foregroundFor(parent.color)
                            }
                        }
                    }
                    Label {
                        text: card.caption
                        width: parent.width - 22
                        height: 29
                        y: switcher.compact ? 15 : 97+switcher.previewExtra
                        anchors.horizontalCenter: parent.horizontalCenter
                        horizontalAlignment: Text.AlignHCenter
                        weight: card.selected ? 700 : 530
                        color: card.selected ? switcher.theme.accentText : switcher.theme.ink
                    }
                }
            }
        }
    }
    WheelHandler {
        acceptedDevices: PointerDevice.Mouse | PointerDevice.TouchPad
        onWheel: event => switcher.tools.step(event.angleDelta.y < 0 ? 1:-1)
    }
}
