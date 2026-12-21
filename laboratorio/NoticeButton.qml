pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Controls as Controls
import "Looks.js" as Looks

Controls.AbstractButton {
    id: button
    required property var paletteStyle
    property string glyph: ""
    property string caption: ""
    property string hint: caption
    property bool filled: false
    property bool destructive: false
    readonly property color emphasis: destructive ? s.danger : s.tint
    readonly property color preferredInk: destructive ? emphasis : filled ? s.highlightText : s.material && !plain ? s.tint : s.text
    property color underlay: s.backing
    // Leave room for the wallpaper behind translucent panels.
    readonly property color labelColor: Looks.fitAccent(preferredInk, Qt.tint(underlay, fill.color),
                                                        underlay.a < 1 ? 5.1 : 4.55)
    property bool plain: !caption
    property int iconSize:18
    readonly property var s:paletteStyle
    opacity: enabled ? 1 : 0.48
    scale: button.down && button.enabled ? 0.96 : 1
    Behavior on scale {
        MotionNumber { prefs: button.s.prefs; token: "elementMove"; base: 105; curveName: "expressiveFastEffects" }
    }
    implicitWidth: caption ? messageLabel.implicitWidth + (glyph?iconSize+6:0) + (s.kde?18:24) : height
    implicitHeight: s.mac ? 28 : 31
    hoverEnabled:true
    padding:0
    HoverHandler {cursorShape:button.enabled?Qt.PointingHandCursor:Qt.ArrowCursor}
    focusPolicy:Qt.NoFocus
    Accessible.name:hint
    background:Rectangle {
        id:fill
        radius:button.s.material || button.s.mac || button.plain ? height/2 : button.s.metro ? 2 : button.s.kde ? 4 : button.s.win ? 5 : 9
        color:button.destructive ? Qt.alpha(button.emphasis,button.down?.28:button.hovered?.20:.12) :
            button.filled ? button.down ? Qt.darker(button.s.highlight,1.10) :
            button.hovered ? Qt.tint(button.s.highlight, Qt.alpha(Looks.luminance(button.s.highlight)<.5 ? "#ffffff" : "#000000", .08)) : button.s.highlight : button.down?Qt.alpha(button.s.text,.2):
            button.hovered?Qt.alpha(button.s.text,.12):button.plain?"transparent":button.s.material?
            Qt.alpha(button.s.highlight,.13):button.s.win || button.s.kde?button.s.button:Qt.alpha(button.s.text,.076)
        border.width:button.activeFocus?2:!button.plain && !button.filled && (button.s.win || button.s.kde)?1:0
        border.color:button.activeFocus ? (button.filled?button.s.text:button.emphasis) : button.s.lineColor
        Behavior on color { ColorAnimation {duration:button.s.prefs.millis(95)} }
    }
    contentItem:Item {
        clip:true
        Row {
            id:line
            anchors.centerIn:parent
            spacing:6
            DeskLabel {
                theme:button.s.theme
                glyph:button.glyph
                visible:!!glyph
                size:button.iconSize
                color:button.labelColor
                anchors.verticalCenter:parent.verticalCenter
            }
            DeskLabel {
                theme:button.s.theme
                id:messageLabel
                visible:!!button.caption
                text:button.caption
                size:button.s.mac?12:13
                font.family:button.s.uiFont
                weight:button.s.ubuntu || button.s.material?625:500
                color:button.labelColor
                anchors.verticalCenter:parent.verticalCenter
                width:Math.min(implicitWidth,Math.max(0,button.width-(button.glyph?button.iconSize+18:16)))
            }
        }
    }
    Controls.ToolTip.visible: (hovered || activeFocus) && !!hint && (!caption || messageLabel.truncated)
    Controls.ToolTip.text: String(hint)
    Controls.ToolTip.delay:550
}
