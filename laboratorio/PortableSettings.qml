pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls.Basic as C
import QtQuick.Layouts

FocusScope {
    id: page
    required property var theme
    property var skin: null
    readonly property var editor: theme.portableEditor
    readonly property var ui: skin || theme
    readonly property color muted: skin ? skin.muted : theme.faint
    readonly property color surface: skin ? skin.surface : Qt.alpha(ui.ink,.055)
    readonly property color edge: skin ? skin.border : Qt.alpha(ui.ink,.15)
    readonly property color accent: skin ? skin.link : theme.accent
    readonly property int corner: skin ? skin.corner : Math.min(theme.curve, 12)
    readonly property int size: skin ? skin.body : 15
    property string confirm: ""
    readonly property string columnMode: {
        const mode=editor.fields.find(f=>f.key==="column_default_width_mode")
        return mode ? editor.value(mode) : ""
    }
    function fieldLabel(field:var):string {
        const parts = /^(Escala de|Rotação de|Layout da tag|Regra de .+?) (.+)$/.exec(field.label)
        if (parts && field.key.startsWith("rule_")) {
            const split=field.label.lastIndexOf(" ")
            return I18n.t(field.label.slice(0,split))+field.label.slice(split)
        }
        return parts ? I18n.t(parts[1])+" "+parts[2] : I18n.t(field.label)
    }
    objectName: "portable-settings"
    Component.onCompleted: if (!editor.modified) editor.run("read")
    Component.onDestruction: if (editor?.confirming) editor.respond(false)
    Shortcut {
        sequence: "Ctrl+S"
        enabled: page.visible && page.enabled && page.editor.modified && !page.confirm &&
                 !page.theme.model.tools.page && !page.theme.model.folderDialog && !page.theme.model.tools.recording
        onActivated: page.editor.run("save")
    }
    component Label: Text {
        font.family: page.theme.family
        font.pixelSize: page.size
        color: page.ui.ink
        textFormat: Text.PlainText
        wrapMode: Text.Wrap
    }
    component Action: C.AbstractButton {
        id: button
        property bool selected: false
        implicitWidth: contentItem.implicitWidth + 24
        implicitHeight: 36
        horizontalPadding: 12
        opacity: enabled ? 1 : .45
        hoverEnabled: true
        Accessible.name: text
        contentItem: Label {
            text: button.text
            horizontalAlignment: Text.AlignHCenter
            verticalAlignment: Text.AlignVCenter
            font.weight: button.selected ? Font.DemiBold : Font.Medium
            color: button.selected ? page.ui.accentText : page.ui.ink
        }
        background: Rectangle {
            radius: page.corner
            color: button.selected ? page.ui.accent : Qt.alpha(page.ui.ink, button.down ? .24 : button.hovered ? .11 : .055)
            border.width: button.visualFocus ? 2 : 0
            border.color: button.selected ? page.ui.ink : page.accent
        }
    }
    ColumnLayout {
        anchors.fill: parent
        spacing: 10
        RowLayout {
            Layout.fillWidth: true
            visible: !page.editor.confirming
            Label { text: page.editor.name; font.pixelSize: page.size + 7; font.bold: true }
            Label { text: page.editor.filename; color: page.muted; Layout.fillWidth: true }
            Action {
                text: I18n.t("Recarregar")
                enabled: !page.editor.busy && !page.confirm
                onClicked: if (page.editor.modified) page.confirm="read"; else page.editor.run("read")
            }
        }
        Flow {
            Layout.fillWidth: true
            visible: !page.editor.confirming
            spacing: 5
            Repeater {
                model: page.editor.groups
                delegate: Action {
                    required property string modelData
                    text: I18n.t(modelData)
                    selected: page.editor.group === modelData
                    onClicked: page.editor.group = modelData
                }
            }
        }
        Label {
            visible: page.editor.confirming
            Layout.fillWidth: true
            text: I18n.t("Manter os ajustes da tela? Reversão em %1 s.",[page.editor.seconds])
            font.bold:true
        }
        Flow {
            visible: page.editor.confirming
            Layout.fillWidth:true; spacing:6
            Action { text:I18n.t("Reverter"); onClicked:page.editor.respond(false) }
            Action { text:I18n.t("Manter"); selected:true; onClicked:page.editor.respond(true) }
        }
        ListView {
            id: list
            Layout.fillHeight: true; Layout.fillWidth: true
            clip: true; spacing: 4
            boundsBehavior: Flickable.StopAtBounds
            enabled: !page.editor.busy && !page.confirm
            model: page.editor.fields.filter(f => f.group === page.editor.group &&
                (f.key!=="column_default_fixed" || page.columnMode==="Fixo") &&
                (f.key!=="column_default_proportion" || page.columnMode==="Proporção"))
            onModelChanged: positionViewAtBeginning()
            C.ScrollBar.vertical: C.ScrollBar { width: 5 }
            delegate: Rectangle {
                id: line
                required property var modelData
                readonly property var field: modelData
                readonly property var current: page.editor.value(field)
                readonly property bool stacked: width < 440 && field.type !== "bool"
                width: list.width - 9
                height: Math.max(60, caption.height + 24 + (stacked ? 48 : 0))
                radius: page.corner
                color: page.surface
                border.width: current !== field.value ? 1 : 0
                border.color: page.accent
                Column {
                    id: caption
                    x: 16; y: line.stacked ? 12 : Math.round((parent.height-height)/2)
                    width: line.width - 32 - (line.stacked ? 0 : control.width+14)
                    spacing: 3
                    Label { width: parent.width; text: page.fieldLabel(line.field); font.weight: Font.Medium }
                    Label {
                        width: parent.width; font.pixelSize: page.size-2; color: page.muted
                        text: [line.field.hint ? I18n.t(line.field.hint) : "",
                               line.field.min!==undefined && line.field.max!==undefined ? line.field.min+" – "+line.field.max : ""].filter(Boolean).join(" · ")
                        visible: !!text
                    }
                }
                Loader {
                    id: control
                    width: line.field.type === "bool" ? 54 : line.stacked ? parent.width-32 : Math.min(240,parent.width*.43)
                    height: 38
                    x: parent.width-width-16
                    y: line.stacked ? parent.height-height-12 : (parent.height-height)/2
                    sourceComponent: line.field.type === "bool" ? toggle : line.field.type === "choice" ? choices : input
                    Component {
                        id: toggle
                        C.Switch {
                            objectName: line.field.key
                            Accessible.name: page.fieldLabel(line.field)
                            checked: line.current
                            palette.highlight: page.accent
                            onClicked: page.editor.edit(line.field, checked)
                        }
                    }
                    Component {
                        id: choices
                        C.ComboBox {
                            objectName: line.field.key
                            Accessible.name: page.fieldLabel(line.field)
                            model: line.field.options.map(option=>I18n.t(option))
                            currentIndex: line.field.options.indexOf(line.current)
                            palette.button: page.surface; palette.buttonText: page.ui.ink
                            palette.text: page.ui.ink; palette.highlight: page.accent
                            palette.window: page.skin ? page.skin.bg : page.theme.editorPanel
                            onActivated: index => page.editor.edit(line.field,line.field.options[index])
                        }
                    }
                    Component {
                        id: input
                        C.TextField {
                            id: fieldInput
                            objectName: line.field.key
                            Accessible.name: page.fieldLabel(line.field)
                            readonly property bool number: ["int","float"].includes(line.field.type)
                            Binding on text {
                                when: !fieldInput.activeFocus
                                value: String(line.current)
                                restoreMode: Binding.RestoreNone
                            }
                            color: page.ui.ink; selectionColor: page.accent
                            leftPadding: 10; rightPadding: 10; maximumLength: 512
                            font.family: page.theme.family; font.pixelSize: page.size
                            background: Rectangle {
                                radius: page.corner; color: Qt.alpha(page.ui.ink,.04)
                                border.color: page.editor.invalid.includes(line.field) ? "#df655e" :
                                              fieldInput.activeFocus ? page.accent : page.edge
                                border.width: fieldInput.activeFocus ? 2 : 1
                            }
                            onTextEdited: {
                                const raw = text.replace(",", ".")
                                page.editor.edit(line.field,number && /^-?\d+(\.\d+)?$/.test(raw) ? Number(raw) : text)
                            }
                        }
                    }
                }
            }
        }
        Label {
            Layout.fillWidth: true
            color: page.editor.failed && page.editor.message ? page.ui.ink : page.muted
            text: page.confirm === "restore" ? I18n.t("Restaurar a cópia anterior e descartar as edições?") :
                  page.confirm === "read" ? I18n.t("Descartar as edições e reler o arquivo?") :
                  page.editor.busy ? I18n.t("Aguarde…") : page.editor.message ? I18n.t(page.editor.message) :
                  page.editor.invalid.length ? I18n.t("Confira os valores dos campos alterados.")+" "+page.fieldLabel(page.editor.invalid[0]) :
                  page.editor.modified ? I18n.t("Uma cópia será salva antes de aplicar.") : ""
            visible: !!text && !page.editor.confirming
        }
        Flow {
            Layout.fillWidth: true; spacing: 6
            visible: !page.editor.confirming
            enabled: !page.editor.busy
            Action {
                text: I18n.t("Restaurar cópia")
                visible: !page.confirm && page.editor.backup
                onClicked: page.confirm="restore"
            }
            Action {
                text: page.confirm ? I18n.t("Cancelar") : I18n.t("Descartar")
                enabled: !!page.confirm || page.editor.modified
                onClicked: {
                    if (page.confirm) page.confirm=""
                    else { page.editor.changes=({}); page.editor.message="" }
                }
            }
            Action {
                objectName: "portable-apply"
                text: page.confirm ? I18n.t("Confirmar") : I18n.t("Aplicar")
                selected: true
                enabled: !!page.confirm || (page.editor.modified && !page.editor.invalid.length)
                onClicked: { page.editor.run(page.confirm || "save"); page.confirm="" }
            }
        }
    }
}
