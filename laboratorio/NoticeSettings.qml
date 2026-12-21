pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls.Basic as Controls
import "SettingsCatalog.js" as Catalog

Item {
    id: sheet
    required property var theme
    readonly property var host: theme.model
    readonly property var prefs: host.profile
    readonly property var fields: Catalog.pages("breeze").alerts[0].items
    readonly property bool silent: prefs.doNotDisturb || !prefs.showBanners
    readonly property var sample: host.notices.example()
    NoticeStyle { id: style; theme: sheet.theme }

    component Label: DeskLabel { theme: sheet.theme }
    component Plate: Rectangle {
        color: sheet.theme.sidebarColor || Qt.tint("#111114", Qt.alpha(sheet.theme.base,.29))
        radius: Math.min(sheet.theme.curve,24)
    }
    component Action: DeskButton { theme: sheet.theme; title: text }
    component Toggle: Controls.AbstractButton {
        id: toggle
        required property string field
        required property string note
        required property string symbol
        readonly property bool on: !!sheet.prefs[field]
        width: parent.width
        height: 60
        hoverEnabled: true
        focusPolicy: Qt.StrongFocus
        Accessible.name: text
        Accessible.description: note
        Accessible.checkable: true
        Accessible.checked: on
        onClicked: sheet.prefs.setOption(field,!on)
        background: Rectangle {
            radius: 15
            color: toggle.hovered ? Qt.alpha(sheet.theme.ink,.07) : "transparent"
            border.color: sheet.theme.accent
            border.width: toggle.visualFocus ? 2 : 0
        }
        contentItem: Item {
            Label {
                anchors.verticalCenter: parent.verticalCenter
                glyph: toggle.symbol; size: 24
                color: toggle.on ? sheet.theme.accent : sheet.theme.faint
                x: 7; width: 27
            }
            Column {
                x: 46; width: parent.width-110
                anchors.verticalCenter: parent.verticalCenter
                spacing: 3
                Label { width: parent.width; text: toggle.text; size: 16; weight: 620 }
                Label { width: parent.width; text: toggle.note; size: 13; color: sheet.theme.faint }
            }
            Rectangle {
                anchors.right: parent.right; anchors.rightMargin: 7
                anchors.verticalCenter: parent.verticalCenter
                width: 46; height: 26; radius: 13
                color: toggle.on ? sheet.theme.accent : sheet.theme.chip
                border.width: toggle.on ? 0 : 1
                border.color: sheet.theme.faint
                Behavior on color { MotionColor { prefs: sheet.prefs; token: "elementMoveFast" } }
                Rectangle {
                    x: toggle.on ? parent.width-width-4 : 4
                    anchors.verticalCenter: parent.verticalCenter
                    width: 18; height: 18; radius: 9
                    color: toggle.on ? sheet.theme.accentText : sheet.theme.faint
                    Behavior on x { MotionNumber { prefs: sheet.prefs; base: 320; curveName: "switchThumb" } }
                }
            }
        }
    }
    component Choices: Column {
        id: group
        required property string field
        required property string title
        property bool byPlace: false
        readonly property var options: sheet.fields.find(item => item.id===field).choices
        readonly property var order: ["topLeft","topCenter","topRight","bottomLeft","bottomCenter","bottomRight"]
        readonly property var autoItem: group.byPlace ? group.options.find(item=>item.value==="auto") : null
        width: parent.width
        spacing: 8
        Label { text: group.title; weight: 640; size: 17 }
        Grid {
            columns: 3
            spacing: 6
            Repeater {
                model: group.byPlace ? group.order.map(key=>group.options.find(item=>item.value===key)) : group.options
                Action {
                    required property var modelData
                    readonly property string value: modelData.value
                    objectName: "alerts-" + group.field + "-" + value
                    readonly property bool chosen: sheet.prefs[group.field]===value
                    width: Math.floor((group.width-12)/3); height: 36
                    roundness: 13
                    primary: chosen
                    Accessible.selected: chosen
                    text: group.byPlace ? ({"topLeft":I18n.t("Topo esq."),"topCenter":I18n.t("Topo"),"topRight":I18n.t("Topo dir."),
                        "bottomCenter":I18n.t("Base"),"bottomLeft":I18n.t("Base esq."),"bottomRight":I18n.t("Base dir.")})[value] : I18n.t(modelData.label)
                    title: I18n.t(modelData.label)
                    glyph: group.byPlace ? "arrow_forward" : chosen ? "check" : ""
                    glyphAngle: ({"topLeft":-135,"topCenter":-90,"topRight":-45,
                        "bottomLeft":135,"bottomCenter":90,"bottomRight":45})[value] || 0
                    glyphSize: 17
                    onClicked: sheet.prefs.setOption(group.field,value)
                }
            }
        }
        Action {
            visible: group.byPlace && !!group.autoItem
            objectName: "alerts-" + group.field + "-auto"
            readonly property bool chosen: sheet.prefs[group.field]==="auto"
            width: group.width; height: 36
            roundness: 13
            primary: chosen
            Accessible.selected: chosen
            text: I18n.t("Automática")
            title: group.autoItem ? I18n.t(group.autoItem.label) : I18n.t("Automática")
            glyph: "auto_awesome"
            glyphSize: 17
            onClicked: sheet.prefs.setOption(group.field, "auto")
        }
    }
    Plate {
        anchors.left: parent.left
        height: parent.height
        width: 416
        Label { x: 23; y: 21; text: I18n.t("Notificações"); size: 23; weight: 670 }
        Item {
            id: display
            x: 20; y: 70; width: parent.width-40; height: width*.5625
            DesktopSample {
                anchors.fill: parent
                mode: "desktop"; profiling: true
                path: sheet.host.activePath; rounding: 16
                view: sheet; tone: sheet.prefs.settingsTone; fill: sheet.theme.accent
            }
            NoticeCard {
                id: example
                enabled: false
                Accessible.ignored: true
                width: 355
                scale: .54
                transformOrigin: Item.TopLeft
                x: style.centered ? (display.width-width*scale)/2 :
                    style.left ? display.leftPad : display.width-width*scale-display.rightPad
                y: style.bottom ? display.height-height*scale-display.bottomPad : display.topPad
                paletteStyle: style
                banner: true
                message: sheet.sample
                Behavior on x { NumberAnimation { duration: sheet.prefs.millis(180); easing.type: Easing.OutCubic } }
                Behavior on y { NumberAnimation { duration: sheet.prefs.millis(180); easing.type: Easing.OutCubic } }
            }
            readonly property real leftPad: 10+Math.min(24,style.insetFor("left")*.21)
            readonly property real rightPad: 10+Math.min(24,style.insetFor("right")*.21)
            readonly property real topPad: 10+Math.min(24,style.insetFor("top")*.21)
            readonly property real bottomPad: 10+Math.min(24,style.insetFor("bottom")*.21)
        }
        Column {
            x: 24; y: 302; width: parent.width-48
            spacing: 6
            Label {
                text: sheet.prefs.doNotDisturb ? I18n.t("Não perturbe ativado") :
                    !sheet.prefs.showBanners ? I18n.t("Banners desativados") : I18n.t("Prévia do aviso")
                weight: 640; size: 17
            }
            Label {
                width: parent.width
                size: 14; color: sheet.theme.faint
                maximumLineCount: 3; wrapMode: Text.Wrap
                text: sheet.host.tools?.limitedServices ?
                    I18n.t("Nesta sessão, estes ajustes afetam apenas os avisos da Ananta.") :
                    sheet.silent ? I18n.t("Os avisos ficam em silêncio. Abra a central para ver o teste.") :
                    I18n.t("Envie um teste para ver o tamanho e a animação do aviso na sua tela.")
            }
        }
        Row {
            x: 20; y: parent.height-66; spacing: 10
            Action {
                objectName: "alerts-test"
                width: 183; text: I18n.t("Enviar teste"); glyph: "notifications_active"; primary: true
                onClicked: sheet.host.notices.test()
            }
            Action {
                objectName: "alerts-open"
                width: 183; text: I18n.t("Abrir central"); glyph: "notifications"
                onClicked: { sheet.host.expanded=false; sheet.host.tools.action("notices",true) }
            }
        }
    }
    // DesktopSample consumes the same theme proxy as the native settings window.
    readonly property var skin: style
    Plate {
        anchors.right: parent.right
        width: parent.width-430; height: parent.height
        Flickable {
            id: rightFlick
            anchors.fill: parent
            anchors.margins: 16
            clip: true
            boundsBehavior: Flickable.StopAtBounds
            contentWidth: width
            contentHeight: rightCol.implicitHeight
            Controls.ScrollBar.vertical: Controls.ScrollBar {
                policy: Controls.ScrollBar.AsNeeded
            }
            Column {
                id: rightCol
                width: rightFlick.width
                bottomPadding: 8
                Toggle {
                    objectName: "alerts-dnd"
                    text: I18n.t("Não perturbe"); field: "doNotDisturb"; symbol: "notifications_off"
                    note: I18n.t("Guarda novos avisos na central sem interromper.")
                }
                Toggle {
                    objectName: "alerts-banners"
                    text: I18n.t("Exibir banners"); field: "showBanners"; symbol: "notifications"
                    note: sheet.prefs.doNotDisturb ? I18n.t("Pausados até você desligar Não perturbe.") : I18n.t("Mostra os avisos sobre os aplicativos.")
                }
                Rectangle {
                    width: parent.width; height: 1; color: Qt.alpha(sheet.theme.ink,.13)
                }
                Item { width: 1; height: 12 }
                Choices { title: I18n.t("Estilo dos avisos"); field: "notificationsTheme" }
                Item { width: 1; height: 14 }
                Choices { title: I18n.t("Posição dos avisos e da central"); field: "notificationPlace"; byPlace: true }
            }
        }
    }
}
