pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls.Basic as Controls

Controls.AbstractButton {
    id: tile
    required property var view
    required property string path
    property string mode:"wall"
    property string tone:"light"
    property var spec:view.prefs
    property string title:""
    property string hint:title
    property bool chosen:false
    property color fill:view.skin.accent
    property bool checkmark:false
    property int edge:view.skin.mac?6:8
    property bool pending:false
    readonly property int caption:title?24:0
    readonly property var skin:view.skin
    padding:0;hoverEnabled:true
    Accessible.name:hint
    Accessible.selected:chosen
    Controls.ToolTip.text:hint
    Controls.ToolTip.visible:hovered && (!!hint && hint!==title || label.truncated)
    Controls.ToolTip.delay:480
    scale:down && view.prefs.motion?.971:1
    Behavior on scale {NumberAnimation{duration:tile.view.prefs.motion?94:0;easing.type:Easing.OutCubic}}
    background:Rectangle {
        height:tile.height-tile.caption
        radius:tile.edge+3;color:"transparent"
        border.width:tile.chosen?(tile.skin.ubuntu?3:2):tile.visualFocus?2:tile.hovered?1:0
        border.color:tile.visualFocus?tile.skin.link:tile.chosen?tile.skin.accent:tile.skin.muted
    }
    contentItem:Item {
        DesktopSample {
            x:4;y:4;width:parent.width-8;height:parent.height-8-tile.caption
            view:tile.view;path:tile.path;mode:tile.mode;tone:tile.tone;spec:tile.spec
            fill:tile.fill;rounding:tile.edge
        }
        Rectangle {
            visible:tile.chosen && tile.checkmark || tile.pending
            x:parent.width-width-11
            y:parent.height-height-tile.caption-11
            width:24;height:24;radius:12
            color:tile.skin.accent
            border.color:"white";border.width:1
            DeskLabel {
                theme:tile.skin;anchors.centerIn:parent
                glyph:tile.pending?"download":"check";size:18;color:tile.skin.accentText
            }
        }
        DeskLabel {
            id:label;theme:tile.skin
            visible:!!tile.title
            width:parent.width;height:tile.caption;anchors.bottom:parent.bottom
            horizontalAlignment:Text.AlignHCenter
            text:tile.title;weight:tile.chosen?630:470;size:tile.skin.mac?12:tile.skin.ubuntu?15:13
        }
    }
}
