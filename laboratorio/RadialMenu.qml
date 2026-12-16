pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Shapes
import Quickshell

// Uma única geometria alimenta o menu, os gestos direcionais e a miniatura do editor.
Item {
    id: ring
    required property var theme
    required property var prefs
    required property var choices
    property int selected: -1
    property bool editing: false
    property bool child: false
    property string centerTitle: I18n.t("Favoritos")
    property string centerNote: I18n.t("Todos os apps")
    property bool pointerMotion: false
    property real retreat:0
    readonly property int count: Math.max(4, choices.length)
    readonly property real arc: Math.PI*2 / count
    readonly property real rotationRad: prefs.angle * Math.PI/180
    readonly property var current: selected >= 0 ? choices[selected] : null
    readonly property color active: theme.accent
    readonly property color fill: Qt.tint(Qt.darker(theme.base, 2.8), "#4013101a")
    readonly property color dim: Qt.tint(fill, Qt.alpha(theme.ink, .08))
    readonly property bool animate: prefs.motion && (pointerMotion || !editing)
    readonly property bool shortLabels: count > 6
    readonly property real fit: Math.min(width,height) / 500
    implicitWidth: 500
    implicitHeight: 500

    function hit(dx: real, dy: real): int {
        if (Math.hypot(dx,dy) < 85*fit) return -1
        const a = Math.atan2(dy,dx) + Math.PI/2 - rotationRad
        return Math.floor((a + arc/2 + 4*Math.PI) / arc) % count
    }
    function xy(deg: real, r: real): string {
        return (250 + r*Math.sin(deg)).toFixed(3) + " " + (250 - r*Math.cos(deg)).toFixed(3)
    }
    function segment(): string {
        // O vão entre pétalas tem a mesma largura nas duas extremidades.
        const a = arc/2
        const inner = 94, outer = 238
        const i = a - .032, o = a - .014
        return "M"+xy(-i+.121,inner)+" A94 94 0 0 1 "+xy(i-.121,inner)
            +" Q"+xy(i,inner)+" "+xy(i,inner+15)
            +" L"+xy(o,outer-25)+" Q"+xy(o,outer)+" "+xy(o-.116,outer)
            +" A238 238 0 0 0 "+xy(-o+.116,outer)
            +" Q"+xy(-o,outer)+" "+xy(-o,outer-25)
            +" L"+xy(-i,inner+15)+" Q"+xy(-i,inner)+" "+xy(-i+.121,inner)+" Z"
    }
    function bloom(): string {
        let d = ""
        for (let j=0;j<176;++j) {
            const a = Math.PI*j/88
            d += (j===0 ? "M":" L")+xy(a,84+2.9*Math.cos(11*a))
        }
        return d+" Z"
    }
    component Caption: Text {
        property int weight: 570
        font.family: ring.theme.family
        font.weight: weight
        font.variableAxes: ({"wght":weight})
        font.pixelSize: 15
        textFormat: Text.PlainText
        color: ring.theme.ink
        horizontalAlignment: Text.AlignHCenter
        elide: Text.ElideRight
        maximumLineCount: 1
    }
    component Symbol: Text {
        font.family: ring.theme.symbolFamily
        font.features: ({ "liga":1 })
        font.pixelSize: 34
        font.weight: 450
        color: ring.active
        textFormat: Text.PlainText
        horizontalAlignment: Text.AlignHCenter
        verticalAlignment: Text.AlignVCenter
        Accessible.ignored: true
    }
    Item {
        width: 500; height: 500
        anchors.centerIn: parent
        scale: ring.fit
        Repeater {
            model: ring.choices
            Item {
                id: petal
                required property var modelData
                required property int index
                readonly property real a: ring.arc*index + ring.rotationRad
                readonly property bool chosen: ring.selected === index
                readonly property color ink: chosen ? ring.theme.accentText : ring.theme.ink
                readonly property color tone: index%3===1 ? ring.theme.tertiary : index%3===2 ? ring.theme.secondary : ring.active
                readonly property string sourceIcon: modelData.entry?.icon || ""
                anchors.fill: parent
                // Petals go out from the hub. The hit map stays at its final
                // size, so an immediate flick still selects the intended slot.
                property real emphasis: chosen ? 1.032 : 1
                scale: emphasis * (1 - ring.retreat * .135)
                Behavior on emphasis {
                    enabled:ring.animate && ring.visible
                    NumberAnimation { duration:ring.prefs.millis(140); easing.type:Easing.OutCubic }
                }
                Shape {
                    anchors.fill: parent
                    rotation: petal.a*180/Math.PI
                    preferredRendererType: Shape.CurveRenderer
                    ShapePath {
                        strokeWidth: 1
                        strokeColor: petal.chosen ? Qt.lighter(ring.active,1.1) : Qt.alpha(petal.tone,.26)
                        fillColor: petal.chosen ? ring.active : Qt.alpha(petal.index%2 ? ring.fill : ring.dim,.995)
                        PathSvg { path: ring.segment() }
                    }
                }
                Item {
                    x: 250 + Math.sin(petal.a) * 167
                    y: 250 - Math.cos(petal.a) * 167
                    Item {
                        width: 62; height: 62
                        x: -width/2; y: -height/2 - (ring.prefs.labels ? 11:0)
                        Rectangle {
                            anchors.fill: parent
                            radius: petal.index%2 === 0 ? 31 : 21
                            color: !petal.modelData.id ? 'transparent' : petal.chosen ? ring.theme.accentText : Qt.alpha(petal.tone,.13)
                        }
                        Image {
                            id: logo
                            width: 39; height: 39
                            anchors.centerIn: parent
                            visible: status === Image.Ready
                            source: (ring.child || ring.prefs.colorful) && petal.sourceIcon ?
                                ring.theme.model.iconUrl(petal.sourceIcon) : ""
                            sourceSize: Qt.size(70,70)
                            fillMode: Image.PreserveAspectFit
                            asynchronous: true
                        }
                        Symbol {
                            visible: !logo.visible
                            anchors.centerIn: parent
                            text: petal.modelData.symbol ?? "apps"
                            color: petal.chosen ? ring.active : petal.tone
                            font.pixelSize: 32
                        }
                    }
                    Caption {
                        visible: ring.prefs.labels
                        x: -width/2
                        y: 28
                        width: ring.shortLabels ? 103 : 126
                        text: petal.modelData.name
                        color: petal.ink
                        weight: petal.chosen ? 720 : 560
                        font.pixelSize: 15
                    }
                }
            }
        }
        Shape {
            anchors.fill: parent
            preferredRendererType: Shape.CurveRenderer
            ShapePath {
                strokeColor: Qt.alpha(ring.active,.32)
                strokeWidth: 1
                fillColor: ring.selected>=0 ? Qt.darker(ring.theme.base,1.53) : ring.active
                PathSvg { path: ring.bloom() }
            }
        }
        Column {
            anchors.centerIn: parent
            spacing: 3
            Symbol {
                anchors.horizontalCenter: parent.horizontalCenter
                text: ring.editing ? "edit" : ring.child ? "arrow_back" : "auto_awesome"
                color: ring.selected >= 0 ? ring.active : ring.theme.accentText
                font.pixelSize: 32
            }
            Caption {
                width: 141
                color: ring.selected >= 0 ? ring.theme.ink : ring.theme.accentText
                text: (!ring.prefs.labels || ring.editing) && ring.current?.name ? ring.current.name : ring.centerTitle
                weight: 710; font.pixelSize: text.length > 12 ? 16 : 19
            }
            Caption {
                width: 139
                color: Qt.alpha(ring.selected >= 0 ? ring.theme.ink : ring.theme.accentText,.83)
                text: ring.centerNote
                font.pixelSize: 13
            }
        }
    }
}
