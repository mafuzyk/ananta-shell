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
    readonly property color menuColor: ink.hslLightness>.5 ? "#22252b" : "#fafafa"
    component AppLabel:Item {
        required property var app
        Image {
            width:22;height:22;anchors.verticalCenter:parent.verticalCenter
            source:parent.app?.entry?.icon ? picker.prefs.host.iconUrl(parent.app.entry.icon) : ""
            sourceSize:Qt.size(32,32);fillMode:Image.PreserveAspectFit
        }
        Text {
            anchors.fill:parent;leftPadding:31;verticalAlignment:Text.AlignVCenter
            text:parent.app?.name || "";textFormat:Text.PlainText;elide:Text.ElideRight
            font.pixelSize:14;color:picker.ink
        }
    }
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
        enabled:count>0
        leftPadding:10;rightPadding:32
        contentItem:AppLabel {app:picker.items[apps.currentIndex]}
        indicator:Text {
            x:apps.width-24;anchors.verticalCenter:parent.verticalCenter
            text:apps.popup.visible?"▴":"▾";font.pixelSize:16;color:picker.ink
        }
        textRole: "name"; valueRole: "id"
        Accessible.name: I18n.t("Área de trabalho")
        delegate: Controls.ItemDelegate {
            id:option
            required property var modelData
            required property int index
            readonly property bool chosen:apps.currentIndex===index
            readonly property bool fixedApp:picker.prefs.desktopApps.includes(modelData.id)
            Accessible.selected:chosen
            hoverEnabled:true
            highlighted:apps.highlightedIndex===index
            width:list.width-10;height:40
            text:modelData.name+(fixedApp?" · "+I18n.t("Fixados"):"")
            background:Rectangle {
                radius:5;color:option.chosen?Qt.alpha(picker.accent,.24):option.hovered||option.highlighted?Qt.alpha(picker.ink,.1):"transparent"
                border.color:option.highlighted?picker.accent:"transparent"
            }
            contentItem:Item {
                AppLabel {app:option.modelData;width:Math.max(0,parent.width-marker.width-12);height:parent.height}
                Text {
                    id:marker;anchors.right:parent.right;anchors.verticalCenter:parent.verticalCenter
                    text:(option.fixedApp?I18n.t("Fixados"):"")+(option.chosen?"   ✓":"")
                    color:picker.ink;font.pixelSize:13;font.weight:600
                }
            }
        }
        popup:Controls.Popup {
            y:apps.height+4;width:Math.max(250,apps.width);padding:5;margins:10
            implicitHeight:Math.min(330,apps.count*40+10)
            background:Rectangle {color:picker.menuColor;border.color:Qt.alpha(picker.ink,.25);radius:8}
            contentItem:ListView {
                id:list;clip:true;model:apps.popup.visible?apps.delegateModel:null
                currentIndex:apps.highlightedIndex;boundsBehavior:Flickable.StopAtBounds
                Controls.ScrollBar.vertical:Controls.ScrollBar {}
            }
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
