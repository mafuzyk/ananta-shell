pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls.Basic as Controls
import "Looks.js" as Looks

// One local choice for all skins. The endonyms stay legible in both languages.
Item {
    id: sheet
    required property var theme
    property var skin: null
    readonly property var prefs: theme.model.profile
    readonly property var visual: skin || theme
    readonly property bool material: !skin
    readonly property color ink: visual.ink
    readonly property color muted: Qt.alpha(ink, material ? .82 : .78)
    readonly property color link: material ? theme.accent : skin.link
    readonly property color panel: material ? Qt.tint("#111114",Qt.alpha(theme.base,.29)) : skin.surface
    // Fit the small status label against the tinted row, not the window.
    readonly property color selection: Qt.alpha(link, material ? .14 : .08)
    readonly property color checkInk: Looks.fitAccent(link,Qt.tint(material ? panel : Qt.tint(skin.bg,panel),selection))
    readonly property int radius: material ? Math.min(24,theme.curve) : skin.corner
    readonly property int bodySize: material ? 16 : skin.body
    readonly property bool editable: prefs.ready && !prefs.conflicted && !theme.model.profiles.writing
    readonly property string sampleDate: I18n.locale.toString(theme.model.now,
        I18n.t("dddd, d 'de' MMMM"))
    implicitHeight: list.implicitHeight
    objectName: "language-sheet"

    component Word: DeskLabel { theme: sheet.visual }
    component Choice: Controls.AbstractButton {
        id: row
        required property string code
        readonly property bool selected: I18n.code===code
        objectName: "language-" + code
        enabled: sheet.editable
        padding: 0
        width: parent.width
        height: sheet.material ? 78 : sheet.skin.mac ? 42 : sheet.skin.kde ? 52 : 64
        focusPolicy: Qt.StrongFocus
        hoverEnabled: true
        opacity: enabled ? 1 : .55
        Accessible.name: text
        Accessible.role: Accessible.RadioButton
        Accessible.checked: selected
        Accessible.checkable: true
        Accessible.selected: selected
        HoverHandler { cursorShape: Qt.PointingHandCursor }
        onClicked: if (enabled && !selected) sheet.prefs.setOption("language",code)
        Keys.onReturnPressed: e => { if (!e.isAutoRepeat) clicked() }
        Keys.onEnterPressed: e => { if (!e.isAutoRepeat) clicked() }
        background: Rectangle {
            radius: sheet.material ? Math.min(18,sheet.radius) : sheet.radius
            color: row.down ? Qt.alpha(sheet.link,.21) : row.selected ? sheet.selection :
                row.hovered ? Qt.alpha(sheet.link,.055) : "transparent"
            border.width: row.visualFocus ? 2 : row.selected && sheet.material ? 1 : 0
            border.color: row.visualFocus ? sheet.link : Qt.alpha(sheet.link,.4)
            Behavior on color { ColorAnimation { duration: sheet.prefs.millis(115) } }
        }
        contentItem: Item {
            Word {
                id: mark
                x: sheet.material ? 19 : 13
                height: parent.height
                glyph: row.selected ? "check_circle" : "circle"
                color: row.selected ? sheet.checkInk : sheet.muted
                size: sheet.material ? 26 : 20
            }
            Word {
                anchors.left: mark.right
                anchors.leftMargin: sheet.material ? 15 : 11
                anchors.right: current.left
                anchors.rightMargin: 8
                height: parent.height
                text: row.text
                size: sheet.bodySize + (sheet.material ? 3 : 0)
                weight: row.selected ? 670 : 530
            }
            Word {
                id: current
                anchors.right: parent.right
                anchors.rightMargin: sheet.material ? 21 : 15
                height: parent.height
                text: row.selected ? I18n.t("Em uso") : ""
                color: sheet.checkInk
                size: sheet.bodySize-1
                weight: 615
            }
        }
    }
    Rectangle {
        visible: sheet.material
        anchors.fill: parent
        radius: sheet.radius
        color: sheet.panel
    }
    Column {
        id: list
        width: sheet.material ? Math.min(670,parent.width-68) : parent.width
        x: (parent.width-width)/2
        y: sheet.material ? Math.max(0,(parent.height-height)/2) : 0
        spacing: sheet.material ? 21 : 13
        Row {
            width: parent.width
            spacing: sheet.material ? 15 : 9
            Word {
                id: globe
                glyph: "language"
                size: sheet.material ? 34 : 21
                color: sheet.link
                anchors.verticalCenter: parent.verticalCenter
            }
            Word {
                id: heading
                objectName: "language-heading"
                text: I18n.t("Idioma da interface")
                size: sheet.material ? 28 : sheet.bodySize+1
                weight: 675
                width: parent.width-globe.width-parent.spacing
                anchors.verticalCenter: parent.verticalCenter
            }
        }
        Word {
            width: parent.width
            text: I18n.t("A mudança aparece na hora e vale só para a Ananta.")
            size: sheet.bodySize
            color: sheet.muted
            maximumLineCount: 3
            wrapMode: Text.WordWrap
        }
        Rectangle {
            width: parent.width
            height: choices.height + (sheet.material ? 0 : 2)
            radius: sheet.radius
            color: sheet.material ? "transparent" : sheet.panel
            border.width: sheet.material ? 0 : 1
            border.color: sheet.material ? "transparent" : sheet.skin.border
            Column {
                id: choices
                x: sheet.material ? 0 : 1
                y: x
                width: parent.width-2*x
                spacing: sheet.material ? 8 : 1
                Choice { id: pt; code:"pt-BR"; text:"Português (Brasil)"; KeyNavigation.down:en }
                Choice { id: en; code:"en"; text:"English"; KeyNavigation.up:pt }
            }
        }
        Row {
            width: parent.width
            spacing: 9
            Word {
                id: calendar
                anchors.verticalCenter: parent.verticalCenter
                glyph: "calendar_month"
                size: sheet.bodySize+4
                color: sheet.muted
            }
            Word {
                anchors.verticalCenter: parent.verticalCenter
                width: parent.width-calendar.width-parent.spacing
                text: sheet.sampleDate + "  ·  " + I18n.locale.toString(sheet.theme.model.now,sheet.prefs.timeMask)
                size: sheet.bodySize
                color: sheet.muted
            }
        }
        Word {
            visible: !!sheet.prefs.error
            text: I18n.message(sheet.prefs.error)
            width: parent.width
            size: sheet.bodySize
            color: sheet.material ? "#ffb4ab" : sheet.skin.error
            maximumLineCount: 3
            wrapMode: Text.WordWrap
        }
    }
}
