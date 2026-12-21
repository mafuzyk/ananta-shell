pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls.Basic as C
import "Looks.js" as Looks

Row {
    id:links
    required property var controls
    readonly property var tools:controls.tools
    readonly property var prefs:controls.prefs
    DesktopSurface {id:skin;theme:links.tools.theme;name:links.prefs.controlsTheme}
    readonly property color baseSurface:skin.material?Qt.alpha(Looks.popupSurface(links.tools.theme),1):skin.bg
    readonly property color baseInk:skin.material?Looks.fitAccent(skin.ui.ink,baseSurface,7):skin.ui.ink
    readonly property color accentFill:skin.ui.accent
    readonly property color focusColor:skin.material?Looks.fitAccent(skin.ui.accent,baseSurface,4.5):skin.link
    height:38
    spacing:skin.material?5:7
    Repeater {
        model:[
            ["audio",I18n.t("Mixer de áudio"),I18n.t("Áudio"),"equalizer"],
            ["wifi","Wi-Fi","Wi-Fi","wifi"],
            ["bluetooth","Bluetooth","Bluetooth","bluetooth"]
        ]
        C.AbstractButton {
            id:key
            required property var modelData
            objectName:"quick-detail-"+modelData[0]
            width:(links.width-2*links.spacing)/3
            height:links.height
            text:modelData[1]
            focusPolicy:Qt.StrongFocus
            hoverEnabled:true
            Keys.onReturnPressed:click()
            Keys.onEnterPressed:click()
            onClicked:links.controls.details(modelData[0],key)
            Accessible.name:text
            C.ToolTip.visible:(hovered || visualFocus) && !pressed && !links.tools.suppressTips;C.ToolTip.text:text;C.ToolTip.delay:430
            readonly property color fillTint:key.down?Qt.alpha(links.accentFill,.25):key.hovered?Qt.alpha(links.baseInk,.12):Qt.alpha(links.baseInk,.045)
            readonly property color fillColor:Qt.tint(links.baseSurface,fillTint)
            readonly property color fg:Looks.fitAccent(links.baseInk,fillColor,4.5)
            background:Rectangle {
                radius:skin.material?18:skin.buttonRadius
                color:key.fillTint
                border.width:key.visualFocus?2:1
                border.color:key.visualFocus?links.focusColor:Qt.alpha(links.baseInk,.13)
            }
            contentItem:Item {
                Text {
                    id:textLabel
                    x:8;width:Math.max(0,parent.width-26);height:parent.height
                    text:key.modelData[2];font.family:skin.ui.family;font.pixelSize:skin.material?14:13
                    font.weight:550;minimumPixelSize:10;fontSizeMode:Text.HorizontalFit
                    elide:Text.ElideRight;horizontalAlignment:Text.AlignHCenter;verticalAlignment:Text.AlignVCenter
                    color:key.fg
                }
                Text {
                    x:textLabel.x+textLabel.width;width:17;height:parent.height
                    text:"chevron_right";font.family:links.tools.theme.symbolFamily;font.features:({"liga":1})
                    font.pixelSize:16;color:key.fg;verticalAlignment:Text.AlignVCenter
                    Accessible.ignored:true
                }
            }
        }
    }
}
