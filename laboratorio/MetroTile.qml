pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls.Basic as Controls

Controls.AbstractButton {
    id: button
    required property var menu
    required property var tile
    required property int position
    readonly property var app: tile.item
    readonly property var host: menu.host
    readonly property bool selected: menu.cursor===position
    readonly property bool photo: app.id==="wallpaper" && !!host.activePath
    readonly property bool installed: position>=menu.firstApp
    readonly property bool clippedLabel: label.truncated || detail.truncated
    readonly property string fullLabel: app.name+(value?" · "+value:"")
    readonly property string value: {
        switch(app.id) {
        case "dashboard": return menu.prefs.minutes(host.now)
        case "weather": return host.weather.available ? host.weather.temperature : host.weather.place
        case "system": return host.stats.cpu>=0 ? "CPU  "+Math.round(host.stats.cpu)+"%" : ""
        case "agenda": return String(host.now.getDate())
        case "now": return menu.tools.player?.trackTitle || ""
        case "apps": return String(menu.browser.apps.length)
        default: return ""
        }
    }
    padding:0; hoverEnabled:true; focusPolicy:Qt.NoFocus
    Accessible.name:fullLabel
    Accessible.focused:selected && menu.keyboardNavigation
    onClicked:{menu.cursor=position;menu.activate(position,true)}
    Controls.ToolTip.visible:hovered && clippedLabel
    Controls.ToolTip.text:Accessible.name; Controls.ToolTip.delay:450
    HoverHandler { cursorShape:Qt.PointingHandCursor }
    TapHandler {
        enabled:button.installed;acceptedButtons:Qt.RightButton
        onTapped:context.popup()
    }
    Controls.Menu {
        id:context
        Controls.MenuItem {
            readonly property bool pinned:button.menu.prefs.desktopApps.includes(button.app.id)
            text:pinned?I18n.t("Remover da área de trabalho"):I18n.t("Adicionar à área de trabalho")
            enabled:pinned || (button.menu.prefs.desktopApps.length<32 && button.menu.prefs.validDesktopKey(button.app.id))
            onTriggered:button.menu.prefs.toggleDesktopApp(button.app.id)
        }
    }
    background:Rectangle {
        color:button.installed ? button.menu.browser.metroTileColor(button.position,button.app.id)
            : ["#075cba","#00806b","#a92248","#6737a3","#155d89","#247222","#a8430a","#56339b"][button.position%8]
        Image {
            anchors.fill:parent;asynchronous:true;fillMode:Image.PreserveAspectCrop
            source:button.photo?button.host.fileUrl(button.host.activePath):""
            sourceSize.width:Math.ceil(width*1.3)
            Rectangle { anchors.fill:parent;visible:parent.status===Image.Ready;color:"#87000000" }
        }
        Rectangle {
            anchors.fill:parent;color:button.down?"#35000000":"transparent"
            border.width:button.selected?3:button.hovered?2:0
            border.color:button.selected?"white":"#caffffff"
        }
    }
    contentItem:Item {
        readonly property real side:Math.min(width,height)
        readonly property int pad:Math.max(7,Math.round(button.menu.pitch*.069))
        Item {
            id:art
            readonly property bool beside:button.tile.w>button.tile.h && !!button.value
            width:Math.round(parent.side*(beside?.34:.42));height:width
            x:beside?parent.pad*1.4:(parent.width-width)/2
            y:(parent.height-height-label.height*.75)/2
            Image {
                id:icon;anchors.fill:parent;sourceSize:Qt.size(width*2,height*2)
                asynchronous:true;fillMode:Image.PreserveAspectFit
                source:button.app.entry?button.menu.browser.iconFor(button.app):""
            }
            DeskLabel {
                visible:icon.status!==Image.Ready;anchors.centerIn:parent
                theme:button.menu.browser.theme;glyph:button.app.symbol || "apps";size:art.width;color:"white"
            }
        }
        Text {
            id:detail
            x:art.beside?art.x+art.width+parent.pad:parent.pad
            width:parent.width-x-parent.pad
            y:art.beside?art.y+(art.height-height)/2:parent.pad*.6
            horizontalAlignment:art.beside?Text.AlignLeft:Text.AlignRight
            text:button.value;color:"white";textFormat:Text.PlainText;elide:Text.ElideRight
            font.pixelSize:Math.round(button.menu.pitch*(art.beside?.21:.125));font.weight:art.beside?350:400
            fontSizeMode:Text.HorizontalFit;minimumPixelSize:12
        }
        Text {
            id:label
            x:parent.pad;width:parent.width-2*x;y:parent.height-height-parent.pad*.72
            text:button.app.name;textFormat:Text.PlainText;elide:Text.ElideRight
            wrapMode:Text.Wrap; maximumLineCount:button.height>=96 ? 2 : 1
            color:"white";font.pixelSize:Math.max(12,Math.round(button.menu.pitch*.094))
            font.family:button.menu.browser.theme.family
        }
    }
}
