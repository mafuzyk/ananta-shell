pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls.Basic as Controls

Row {
    id: picker
    required property var prefs
    required property color ink
    spacing: 8
    readonly property var items: prefs.desktopApps.map(key=>prefs.resolve(key)).concat(
        prefs.apps.filter(app=>prefs.validDesktopKey(app.id) && !prefs.desktopApps.includes(app.id)))
    readonly property string key: apps.currentValue || ""
    readonly property bool pinned: prefs.desktopApps.includes(key)
    Text {
        id: title
        visible: picker.width >= 450
        text: I18n.t("Área de trabalho")
        color: picker.ink
        anchors.verticalCenter: parent.verticalCenter
    }
    Controls.ComboBox {
        id: apps
        width: Math.max(70,picker.width-action.width-8-(title.visible?title.width+8:0))
        model: picker.items
        textRole: "name"; valueRole: "id"
        Accessible.name: I18n.t("Área de trabalho")
        delegate: Controls.ItemDelegate {
            required property var modelData
            width: apps.width
            text: (picker.prefs.desktopApps.includes(modelData.id)?"✓  ":"")+modelData.name
        }
    }
    Controls.Button {
        id: action
        text: picker.pinned ? I18n.t("Remover") : I18n.t("Adicionar")
        enabled: !!picker.key && (picker.pinned || picker.prefs.desktopApps.length<32)
        onClicked: {
            const key=picker.key
            picker.prefs.toggleDesktopApp(key)
            apps.currentIndex=picker.items.findIndex(app=>app.id===key)
        }
    }
}
