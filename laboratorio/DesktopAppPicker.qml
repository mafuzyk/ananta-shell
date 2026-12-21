pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls.Basic as Controls

Column {
    id: picker
    required property var prefs
    required property color ink
    required property color surface
    required property color accent
    required property color accentText
    spacing: 6
    readonly property var items: prefs.desktopApps.map(key=>{
        const app=prefs.resolve(key)
        return app.missing ? Object.assign({},app,{name:app.name+" · "+key.slice(4)}) : app
    }).concat(
        prefs.apps.filter(app=>prefs.validDesktopKey(app.id) && !prefs.desktopApps.includes(app.id)))
    readonly property string key: apps.currentValue || ""
    readonly property bool pinned: prefs.desktopApps.includes(key)
    Text {
        id: title
        text: I18n.t("Área de trabalho")+"  ·  "+picker.prefs.desktopApps.length+" / 32"
        color: picker.ink
        font.pixelSize:14; font.weight:500
        width:picker.width; wrapMode:Text.WordWrap
    }
    Row {
    spacing:8; width:picker.width
    Controls.ComboBox {
        id: apps
        width: Math.max(70,picker.width-action.width-8); height:36
        palette.button:picker.surface; palette.buttonText:picker.ink
        palette.base:picker.surface; palette.text:picker.ink
        palette.window:picker.surface; palette.windowText:picker.ink
        palette.highlight:picker.accent; palette.highlightedText:picker.accentText
        background:Rectangle {
            color:picker.surface;radius:4;border.width:apps.visualFocus?2:1
            border.color:apps.visualFocus?picker.accent:Qt.alpha(picker.ink,.18)
        }
        model: picker.items
        textRole: "name"; valueRole: "id"
        Accessible.name: I18n.t("Área de trabalho")
        delegate: Controls.ItemDelegate {
            required property var modelData
            required property int index
            highlighted:apps.highlightedIndex===index
            width: apps.width
            text: (picker.prefs.desktopApps.includes(modelData.id)?"✓  ":"")+modelData.name
        }
    }
    Controls.Button {
        id: action
        height:36; horizontalPadding:16
        palette.button:picker.accent; palette.buttonText:picker.accentText
        background:Rectangle {
            radius:4;color:action.down?Qt.darker(picker.accent,1.12):action.hovered?Qt.lighter(picker.accent,1.08):picker.accent
            border.width:action.visualFocus?2:0; border.color:picker.ink
        }
        opacity:enabled?1:.55
        text: picker.pinned ? I18n.t("Remover") : I18n.t("Adicionar")
        enabled: !!picker.key && (picker.pinned || picker.prefs.desktopApps.length<32)
        onClicked: {
            const key=picker.key
            picker.prefs.toggleDesktopApp(key)
            apps.currentIndex=picker.items.findIndex(app=>app.id===key)
        }
    }
    }
}
