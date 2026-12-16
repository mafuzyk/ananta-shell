pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls as Controls

Controls.AbstractButton {
    id:key
    required property var theme
    required property string title
    property string glyph:""
    property bool primary:false
    property bool outline:false
    property bool bare:false
    property int glyphSize:21
    property real glyphAngle:0
    property int roundness:height/2
    readonly property color ink:primary?theme.accentText:theme.ink
    readonly property var motionProfile: key.theme?.model?.profile ?? null
    // Without a profile, fall back to the theme's animate flag: the 140ms base
    // at 140% speed resolves to the legacy 100ms, or 0ms when motion is off.
    readonly property var motionPrefs: key.motionProfile ?? ({
        motion: !!key.theme?.animate,
        animationSpeed: key.theme?.animate ? 140 : 100
    })
    readonly property bool motionOn: key.theme?.animate === false ? false :
        key.motionProfile ? key.motionProfile.motion !== false : !!key.theme?.animate
    implicitWidth:Math.max(height,body.implicitWidth+21)
    implicitHeight:40
    hoverEnabled:true
    padding:0
    opacity:enabled?1:.46
    Accessible.name:title
    HoverHandler {cursorShape:Qt.PointingHandCursor}
    scale:down && key.motionOn ? .94:1
    Behavior on scale {MotionNumber {prefs:key.motionPrefs;base:140;curveName:"expressiveFastSpatial"}}
    background:Rectangle {
        color:key.primary?(key.hovered?Qt.lighter(key.theme.accent,1.09):key.theme.accent):
            key.hovered?Qt.alpha(key.ink,.19):key.bare||key.outline?"transparent":Qt.alpha(key.theme.accentText,.34)
        border.color:key.visualFocus?"white":Qt.alpha(key.theme.ink,.68)
        border.width:key.visualFocus?2:key.outline?1:0
        radius:key.roundness
        Behavior on color {MotionColor {prefs:key.motionPrefs;token:"elementMoveFast";base:140}}
    }
    contentItem:Item {
        Row {
            id:body;anchors.centerIn:parent;spacing:6
            DeskLabel {theme:key.theme;visible:!!glyph;glyph:key.glyph;size:key.glyphSize;rotation:key.glyphAngle;color:key.ink;anchors.verticalCenter:parent.verticalCenter}
            DeskLabel {theme:key.theme;visible:!!text;text:key.text;size:15;color:key.ink;weight:610;anchors.verticalCenter:parent.verticalCenter}
        }
    }
    Controls.ToolTip.visible:hovered && !text
    Controls.ToolTip.text:title;Controls.ToolTip.delay:500
}
