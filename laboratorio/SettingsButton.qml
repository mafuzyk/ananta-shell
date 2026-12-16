pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls.Basic as Controls
import "Motion.js" as Motion

Controls.AbstractButton {
    id: button
    required property var skin
    property string glyph: ""
    property string hint: text
    property bool plain: false
    property bool primary: false
    property int iconSize: 18
    readonly property int defaultRadius: skin.kde || skin.win ? 4 : skin.mac ? 6 : 9
    property real controlRadius: defaultRadius
    property color fg: primary ? skin.accentText : skin.ink
    property int textSize: skin.mac?13:14
    padding:0
    implicitHeight: skin.mac?26:skin.ubuntu?34:32
    implicitWidth: Math.max(implicitHeight,body.implicitWidth+(text?24:9))
    opacity:enabled?1:.45
    hoverEnabled:true
    focusPolicy:Qt.StrongFocus
    Accessible.name:hint
    Controls.ToolTip.text:hint
    Controls.ToolTip.visible:(hovered || visualFocus) && hint!==text
    Controls.ToolTip.delay:450
    background:Rectangle {
        radius:button.controlRadius
        border.width:button.visualFocus?2:button.plain || button.primary || button.skin.ubuntu?0:1
        border.color:button.visualFocus ? (button.primary ? button.skin.accentText : button.skin.link) : button.skin.border
        color: button.primary ? button.down ? Qt.darker(button.skin.accent,1.14) :
            button.hovered?Qt.lighter(button.skin.accent,1.12):button.skin.accent :
            button.down ? Qt.alpha(button.skin.ink,.15) : button.hovered ? button.skin.hovered :
            button.plain ? "transparent":button.skin.button
        Behavior on color {
            ColorAnimation {
                duration: Motion.ms(120, button.skin.prefs)
                easing.type: Easing.BezierSpline
                easing.bezierCurve: Motion.curve("expressiveEffects")
            }
        }
    }
    contentItem:Item {
        Row {
            id:body
            anchors.centerIn:parent
            spacing:5
            DeskLabel {
                visible:!!button.glyph
                theme:button.skin;glyph:button.glyph;color:button.fg;size:button.iconSize
                anchors.verticalCenter:parent.verticalCenter
            }
            DeskLabel {
                visible:!!button.text
                theme:button.skin;text:button.text;color:button.fg;size:button.textSize
                weight:button.skin.ubuntu?650:490
                anchors.verticalCenter:parent.verticalCenter
            }
        }
    }
}
