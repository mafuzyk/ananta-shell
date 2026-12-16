pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls.Basic as Controls
import "Looks.js" as Looks

Row {
    id:row
    required property var view
    readonly property var skin:view.skin
    readonly property int dot:skin.ubuntu?30:skin.mac?17:skin.kde?22:26
    spacing:skin.ubuntu?14:skin.mac?8:11
    Repeater {
        model:row.skin.swatches
        Controls.AbstractButton {
            id:button
            required property string modelData
            readonly property bool chosen: row.view.prefs.settingsAccent===modelData
            readonly property color fill:row.skin.paint(modelData)
            readonly property bool rainbow:row.skin.mac && modelData==="auto"
            width:row.dot+4;height:width
            padding:0;hoverEnabled:true
            Accessible.name:row.skin.colorName(modelData)
            Accessible.selected:chosen
            Controls.ToolTip.text:Accessible.name
            Controls.ToolTip.visible:hovered || visualFocus
            Controls.ToolTip.delay:260
            background:Rectangle {
                radius:width/2;color:"transparent"
                border.width:button.visualFocus || (button.chosen && !row.skin.mac)?2:0
                border.color:button.visualFocus?row.skin.link:button.fill
            }
            contentItem:Item {
                Rectangle {
                    anchors.centerIn:parent
                    width:row.dot-(button.chosen && !row.skin.mac?4:0);height:width
                    radius:width/2;color:button.fill;border.color:"#1c000000";border.width:1
                    scale:button.hovered && row.view.prefs.motion?1.09:1
                    Behavior on scale {NumberAnimation{duration:row.view.prefs.motion?100:0}}
                    gradient:button.rainbow?tints:undefined
                    Gradient {
                        id:tints
                        GradientStop {position:0;color:"#f8494e"}
                        GradientStop {position:.22;color:"#ffb63c"}
                        GradientStop {position:.42;color:"#6bc552"}
                        GradientStop {position:.66;color:"#249eff"}
                        GradientStop {position:1;color:"#be3bc7"}
                    }
                    Rectangle {
                        anchors.centerIn:parent;visible:row.skin.mac && button.chosen
                        width:6;height:6;radius:3;color:"white"
                    }
                    DeskLabel {
                        anchors.centerIn:parent
                        visible:button.chosen && !row.skin.mac || button.modelData==="wallpaper" && !button.chosen
                        theme:row.skin;glyph:button.chosen?"check":"wallpaper"
                        size:row.skin.mac?13:row.skin.ubuntu?20:16
                        color:Looks.foregroundFor(button.fill)
                    }
                }
            }
            onClicked:row.view.prefs.setOption("settingsAccent",modelData)
        }
    }
}
