pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls as Controls

Item {
    id: panel
    required property var host
    required property var theme
    readonly property var prefs: host.profile
    function change(key: string, value: var): void {
        prefs[key] = value
        prefs.save()
    }
    component Label: DeskLabel { theme: panel.theme }
    component Choice: DeskButton { theme: panel.theme; title: text }
    component Toggle: Controls.AbstractButton {
        id: row
        required property string field
        required property string iconName
        width: 415; height: 47; hoverEnabled: true
        Accessible.name: text; Accessible.checkable: true
        readonly property bool chosen: panel.prefs[field]
        Accessible.checked: chosen
        onClicked: panel.change(field, !chosen)
        background: Rectangle {
            radius: 17
            color: Qt.alpha(panel.theme.ink,row.hovered?.115:.054)
            border.color: panel.theme.accent; border.width: row.visualFocus ? 2 : 0
        }
        contentItem: Item {
            Label { x: 14; height: parent.height; glyph: row.iconName; size: 21 }
            Label { x: 49; height: parent.height; text: row.text }
            Rectangle {
                width: 47; height: 27; radius: 14
                anchors.right: parent.right; anchors.rightMargin: 13
                anchors.verticalCenter: parent.verticalCenter
                color: row.chosen ? panel.theme.accent : panel.theme.chip
                Rectangle {
                    x: row.chosen ? 23 : 4; y: 3; width: 21; height: 21; radius: 11
                    color: row.chosen ? panel.theme.accentText : panel.theme.ink
                    Behavior on x {NumberAnimation {duration: panel.prefs.motion ? 160 : 0; easing.type:Easing.OutCubic}}
                }
            }
        }
    }
    component Range: Item {
        required property string field
        required property string title
        property int low: 0
        property int high: 100
        id: row
        width: 415; height: 38
        Label {height: parent.height; text: row.title}
        Controls.Slider {
            id: drag
            objectName: "lock-range-" + row.field
            Accessible.name: row.title
            x: 135; width: 219; height: parent.height
            from: row.low; to: row.high; stepSize: 1; value: panel.prefs[row.field]
            onMoved: { panel.prefs[row.field] = Math.round(value); panel.host.saveSoon() }
            background: Rectangle {
                x: drag.leftPadding; y:(drag.height-height)/2
                width: drag.availableWidth; height: 9; radius: 5; color: panel.theme.chip
                Rectangle {width: drag.visualPosition*parent.width; height: parent.height; radius: 5; color: panel.theme.accent}
            }
            handle: Rectangle {
                x: drag.leftPadding+drag.visualPosition*(drag.availableWidth-width)
                y: (drag.height-height)/2
                width: drag.pressed ? 11 : 7; height: 27; radius: 5; color: panel.theme.accent
                border.width: drag.visualFocus ? 1 : 0; border.color: "white"
            }
        }
        Label {anchors.right: parent.right; height: parent.height; text:panel.prefs[row.field]+"%"; color: panel.theme.accent}
    }
    Rectangle {
        width: 463; height: parent.height; radius: 24
        color: panel.theme.editorCard || panel.theme.cardColor
        Label {x: 22; y: 18; size: 23; weight: 670; text: I18n.t("Tela de bloqueio")}
        Rectangle {
            x: 20; y: 65; width: 423; height: 238; radius: 19
            color: panel.theme.base
            LockView {
                anchors.fill: parent
                theme: panel.theme.original || panel.theme; host: panel.host; preview: true; miniature: true
                enabled: false
            }
            MouseArea {
                anchors.fill: parent; cursorShape: Qt.PointingHandCursor
                onClicked: panel.host.tools.action("lock-preview", true)
            }
        }
        Label {
            objectName: "lock-availability"
            x: 22; y: 320; width: 420; height: 59
            color: panel.host.guard.problem ? panel.theme.tertiary : panel.theme.faint
            size: 15; wrapMode: Text.WordWrap; maximumLineCount: 3
            text: I18n.t(panel.host.guard.problem) || (panel.host.tools.services.externalLock ?
                I18n.t("A prévia é da Ananta. O bloqueio da sessão usa o Hyprlock.") :
                panel.host.tools.services.hasLock ?
                I18n.t("A prévia não pede senha. Para desbloquear a sessão, use a senha da sua conta.") :
                I18n.t("A prévia não protege sua sessão. Use o bloqueador de tela do seu desktop."))
        }
        Row {
            x: 21; y: 401; spacing: 10
            Choice {
                text: I18n.t("Ver prévia"); glyph: "visibility"; primary: true; width: 204; height: 49
                onClicked: panel.host.tools.action("lock-preview",true)
            }
            Choice {
                objectName: "lock-now"
                text: I18n.t("Bloquear agora")
                glyph: "lock"; width: 207; height: 49
                onClicked: panel.host.tools.action("lock",true)
                enabled: panel.host.tools.services.hasLock
            }
        }
    }
    Rectangle {
        anchors.right: parent.right
        width: 471; height: parent.height; radius: panel.theme.radius ?? 24; color: panel.theme.sidebarColor || Qt.alpha(panel.theme.colors.surface,.98)
        Label {x: 27; y: 22; text: I18n.t("Relógio"); weight: 635; size: 20}
        Row {
            x: 27; y: 61; spacing: 6
            Repeater {
                model: [["wide",I18n.t("Amplo")],["stack",I18n.t("Empilhado")],["slim",I18n.t("Leve")]]
                Choice {
                    required property var modelData
                    width: 134; height: 43
                    text: modelData[1]; primary: panel.prefs.lockClock === modelData[0]
                    Accessible.selected: primary
                    onClicked: panel.change("lockClock",modelData[0])
                }
            }
        }
        Column {
            x: 27; y: 118; spacing: 6
            Range {title:I18n.t("Desfoque");field:"lockBlur"}
            Range {title:I18n.t("Escurecer");field:"lockShade";low:20; high:85}
            Toggle {text:I18n.t("Cartões laterais");iconName:"view_sidebar";field:"lockPanels"}
            Toggle {text:I18n.t("Foto do perfil");iconName:"person";field:"lockAvatar"}
            Toggle {text:I18n.t("Cidade e clima");iconName:"partly_cloudy_day";field:"lockWeather";enabled:panel.prefs.lockPanels;opacity:enabled?1:.52}
            Toggle {text:I18n.t("Capa e nome da música");iconName:"music_note";field:"lockMedia";enabled:panel.prefs.lockPanels;opacity:enabled?1:.52}
        }
        Label {
            x: 29; y: 423; width: 415; height: 39; wrapMode: Text.WordWrap; maximumLineCount: 2
            text: I18n.t("Suas escolhas de clima e música valem para todos os estilos.")
            size: 13; color: panel.theme.faint
        }
    }
}
