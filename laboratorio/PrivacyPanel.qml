pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Controls as Controls
import QtQuick.Layouts

// Privacy detail panel for the control center (448 x 582, inside the same
// detail card as EnergyPanel). It only reflects tools.privacy (a
// PrivacyService): it never reads PipeWire directly, never writes and never
// shows captured content.
Item {
    id: panel
    objectName: "privacy-panel"
    required property var tools
    signal back()
    implicitWidth: 448
    implicitHeight: 582

    readonly property var host: tools ? tools.host : null
    readonly property var prefs: tools ? tools.prefs : null
    readonly property var theme: tools ? tools.theme : null
    readonly property var privacy: tools ? tools.privacy : null
    readonly property bool available: !!privacy && privacy.desktop === true
    readonly property bool indicatorsEnabled: !privacy || privacy.indicatorsEnabled !== false
    readonly property bool allowed: available && privacy.allowed === true
    readonly property bool inUse: allowed && privacy.active === true
    readonly property string stateSymbol: inUse && privacy.symbol ? privacy.symbol : "visibility"
    readonly property string stateHeadline: inUse ? (privacy.label || "") : I18n.t("Nada em uso")
    readonly property string stateSummary: allowed && privacy.summary ? privacy.summary : ""
    readonly property var items: allowed && privacy && privacy.items ? privacy.items : []
    readonly property var sections: {
        const list = items
        const defs = [
            {kind: "microphone", title: I18n.t("Microfone"), symbol: "mic"},
            {kind: "camera", title: I18n.t("Câmera"), symbol: "photo_camera"},
            {kind: "screen", title: I18n.t("Captura de tela"), symbol: "screenshot_monitor"},
            {kind: "video", title: I18n.t("Captura de vídeo"), symbol: "screenshot_region"},
            {kind: "recording", title: I18n.t("Gravação da tela"), symbol: "capture"}
        ]
        const out = []
        for (let i = 0; i < defs.length; ++i) {
            const rows = []
            for (let j = 0; j < list.length; ++j) {
                if (list[j] && list[j].kind === defs[i].kind) rows.push(list[j])
            }
            if (rows.length) out.push({kind: defs[i].kind, title: defs[i].title, symbol: defs[i].symbol, rows: rows})
        }
        return out
    }
    readonly property var pills: [
        {id: "microphone", symbol: "mic", title: I18n.t("Microfone"), on: available && privacy.microphone === true},
        {id: "camera", symbol: "photo_camera", title: I18n.t("Câmera"), on: available && privacy.camera === true},
        {id: "sharing", symbol: "screenshot_monitor", title: I18n.t("Tela e vídeo"), on: available && privacy.sharing === true}
    ]

    DesktopSurface {
        id: skin
        theme: panel.theme
        name: panel.prefs ? panel.prefs.controlsTheme : "material"
    }
    readonly property var style: skin.ui
    readonly property bool material: skin.material
    readonly property color ink: style.ink
    readonly property color soft: material ? theme.faint : skin.muted
    readonly property color accent: style.accent
    readonly property color accentForeground: style.accentText
    readonly property color focusColor: material ? accent : style.link
    readonly property color cardBg: material ? Qt.alpha(ink, .085) : skin.cardColor
    readonly property color activeCardBg: Qt.alpha(accent, material ? .15 : .14)
    readonly property color controlBg: material ? Qt.alpha(ink, .11) : skin.button
    readonly property color borderLine: material ? Qt.alpha(ink, .14) : skin.border
    readonly property int corner: material ? Math.min(20, theme.curve) : skin.curve
    readonly property int btnRadius: material ? 18 : skin.buttonRadius
    readonly property int pad: skin.mac ? 12 : skin.win ? 18 : skin.ubuntu ? 16 : 16
    readonly property bool compact: width > 0 && width < 380
    readonly property int bodySize: material ? 15 : skin.textSize
    readonly property int smallSize: material ? 13 : Math.max(11, skin.textSize - 2)
    readonly property int animMs: prefs ? prefs.millis(120) : 0

    focus: true
    Keys.onPressed: event => key(event)

    function enter(): void {
        backButton.forceActiveFocus(Qt.TabFocusReason)
    }

    function closePanel(): void {
        if (panel.tools && panel.tools.dismiss) panel.tools.dismiss()
    }

    function key(event: var): void {
        if (!event) return
        const pressed = event.key
        if (pressed === Qt.Key_Escape || pressed === Qt.Key_Back || pressed === Qt.Key_Backspace) {
            event.accepted = true
            back()
            return
        }
        if (pressed === Qt.Key_Tab || pressed === Qt.Key_Backtab) {
            const backwards = pressed === Qt.Key_Backtab || (event.modifiers & Qt.ShiftModifier) !== 0
            if (cycleFocus(backwards ? -1 : 1)) event.accepted = true
            return
        }
        if (pressed === Qt.Key_Down || pressed === Qt.Key_Up) {
            const limit = Math.max(0, scrollArea.contentHeight - scrollArea.height)
            const next = Math.max(0, Math.min(limit, scrollArea.contentY + (pressed === Qt.Key_Down ? 56 : -56)))
            if (next !== scrollArea.contentY) {
                scrollArea.contentY = next
                event.accepted = true
                return
            }
        }
        event.accepted = false
    }

    // Tab and Shift+Tab wrap inside the panel: back, close.
    function cycleFocus(delta: int): bool {
        const ring = [backButton, closeButton]
        const index = ring.findIndex(entry => entry.activeFocus)
        if (index < 0) return false
        const next = ring[(index + delta + ring.length) % ring.length]
        if (!next) return false
        next.forceActiveFocus(Qt.TabFocusReason)
        return true
    }

    component Label: Text {
        font.family: panel.style.family
        font.pixelSize: panel.smallSize
        font.weight: 520
        color: panel.ink
        textFormat: Text.PlainText
        elide: Text.ElideRight
        maximumLineCount: 1
        verticalAlignment: Text.AlignVCenter
    }

    component Glyph: Text {
        font.family: panel.theme ? panel.theme.symbolFamily : ""
        font.features: ({"liga": 1})
        font.pixelSize: 19
        color: panel.ink
        horizontalAlignment: Text.AlignHCenter
        verticalAlignment: Text.AlignVCenter
        Accessible.ignored: true
    }

    component IconBtn: Controls.AbstractButton {
        id: btn
        required property string symbol
        required property string title
        property bool flat: false
        implicitWidth: 34
        implicitHeight: 34
        hoverEnabled: true
        focusPolicy: Qt.StrongFocus
        Accessible.name: title
        Controls.ToolTip.visible: hovered && !!title
        Controls.ToolTip.text: title
        Controls.ToolTip.delay: 420
        Keys.onReturnPressed: click()
        Keys.onEnterPressed: click()
        background: Rectangle {
            radius: skin.material || skin.ubuntu ? height / 2 : Math.min(8, panel.btnRadius)
            color: btn.hovered ? Qt.alpha(panel.ink, .16)
                : btn.flat ? "transparent" : panel.controlBg
            border.width: btn.visualFocus ? 2 : 0
            border.color: panel.focusColor
            Behavior on color { ColorAnimation { duration: panel.animMs } }
        }
        contentItem: Glyph {
            text: btn.symbol
            font.pixelSize: 19
            color: panel.ink
        }
    }

    component SectionTitle: RowLayout {
        id: sec
        required property string symbol
        required property string title
        property int count: 0
        width: parent ? parent.width : 0
        height: 24
        spacing: 6
        Glyph {
            text: sec.symbol
            font.pixelSize: 16
            color: panel.accent
        }
        Label {
            Layout.fillWidth: true
            text: sec.title
            font.pixelSize: 12
            font.weight: 660
            color: panel.soft
        }
        Label {
            visible: sec.count > 0
            text: String(sec.count)
            font.pixelSize: 11
            color: panel.soft
        }
    }

    component EmptyNote: Rectangle {
        id: emptyCard
        required property string symbol
        required property string headline
        property string detail: ""
        width: parent ? parent.width : 0
        implicitHeight: noteCol.implicitHeight + 24
        radius: Math.min(16, panel.corner)
        color: panel.cardBg
        border.width: 1
        border.color: panel.borderLine
        Column {
            id: noteCol
            x: 14
            y: 12
            width: parent.width - 28
            spacing: 5
            Glyph {
                anchors.horizontalCenter: parent.horizontalCenter
                text: emptyCard.symbol
                font.pixelSize: 24
                color: panel.soft
            }
            Label {
                width: parent.width
                horizontalAlignment: Text.AlignHCenter
                text: emptyCard.headline
                font.weight: 600
                wrapMode: Text.WordWrap
                maximumLineCount: 2
            }
            Label {
                visible: !!emptyCard.detail
                width: parent.width
                horizontalAlignment: Text.AlignHCenter
                text: emptyCard.detail
                font.pixelSize: panel.smallSize
                font.weight: 440
                color: panel.soft
                wrapMode: Text.WordWrap
                maximumLineCount: 4
                elide: Text.ElideNone
            }
        }
    }

    component StatusPill: Rectangle {
        id: pill
        required property string symbol
        required property string title
        required property bool on
        Layout.fillWidth: true
        implicitHeight: pillRow.implicitHeight + 18
        radius: Math.min(16, panel.corner)
        color: pill.on ? panel.activeCardBg : panel.cardBg
        border.width: 1
        border.color: pill.on ? Qt.alpha(panel.accent, .5) : panel.borderLine
        Accessible.name: pill.title + ": " + (pill.on ? I18n.t("Em uso") : I18n.t("Inativo"))
        Behavior on color { ColorAnimation { duration: panel.animMs } }
        RowLayout {
            id: pillRow
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.verticalCenter: parent.verticalCenter
            anchors.leftMargin: 10
            anchors.rightMargin: 10
            spacing: 8
            Rectangle {
                Layout.preferredWidth: 28
                Layout.preferredHeight: 28
                radius: 14
                color: pill.on ? panel.accent : Qt.alpha(panel.ink, .08)
                Glyph {
                    anchors.centerIn: parent
                    text: pill.symbol
                    font.pixelSize: 17
                    color: pill.on ? panel.accentForeground : panel.ink
                }
            }
            Column {
                Layout.fillWidth: true
                spacing: 0
                Label {
                    width: parent.width
                    text: pill.title
                    font.pixelSize: panel.compact ? panel.smallSize : panel.bodySize - 1
                    font.weight: 580
                    color: panel.ink
                }
                Label {
                    width: parent.width
                    text: pill.on ? I18n.t("Em uso") : I18n.t("Inativo")
                    font.pixelSize: panel.smallSize - 1
                    font.weight: pill.on ? 620 : 440
                    color: pill.on ? panel.accent : panel.soft
                }
            }
        }
    }

    component PrivacyRow: Rectangle {
        id: rowCard
        required property var entry
        readonly property bool generic: !!entry && entry.confidence === "generic"
        width: parent ? parent.width : 0
        implicitHeight: rowLayout.implicitHeight + 18
        radius: Math.min(16, panel.corner)
        color: panel.cardBg
        border.width: skin.material ? 0 : 1
        border.color: panel.borderLine
        RowLayout {
            id: rowLayout
            x: 12
            y: 9
            width: parent.width - 24
            spacing: 10
            Rectangle {
                Layout.preferredWidth: 34
                Layout.preferredHeight: 34
                radius: 17
                color: Qt.alpha(panel.accent, .16)
                Glyph {
                    anchors.centerIn: parent
                    text: rowCard.entry && rowCard.entry.symbol ? rowCard.entry.symbol : "visibility"
                    font.pixelSize: 19
                    color: panel.accent
                }
            }
            Column {
                Layout.fillWidth: true
                spacing: 2
                Label {
                    width: parent.width
                    text: rowCard.entry ? rowCard.entry.title : ""
                    font.pixelSize: panel.bodySize
                    font.weight: 580
                    wrapMode: Text.WordWrap
                    maximumLineCount: 2
                    elide: Text.ElideRight
                    color: panel.ink
                }
                Label {
                    width: parent.width
                    text: rowCard.entry ? rowCard.entry.detail : ""
                    font.pixelSize: panel.smallSize
                    font.weight: 440
                    color: panel.soft
                    wrapMode: Text.WordWrap
                    maximumLineCount: 3
                    elide: Text.ElideRight
                }
                Rectangle {
                    visible: rowCard.generic
                    width: Math.min(parent.width, badgeLabel.implicitWidth + 14)
                    height: 20
                    radius: 10
                    color: Qt.alpha(panel.ink, .08)
                    Label {
                        id: badgeLabel
                        anchors.centerIn: parent
                        text: I18n.t("Tipo não identificado")
                        font.pixelSize: Math.max(10, panel.smallSize - 2)
                        font.weight: 560
                        color: panel.soft
                        elide: Text.ElideNone
                    }
                }
            }
        }
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: panel.pad
        spacing: 10

        RowLayout {
            Layout.fillWidth: true
            spacing: 8

            IconBtn {
                id: backButton
                objectName: "privacy-back"
                symbol: "arrow_back"
                title: I18n.t("Voltar")
                onClicked: panel.back()
            }

            Label {
                Layout.fillWidth: true
                text: I18n.t("Privacidade")
                font.pixelSize: skin.material ? 18 : 16
                font.weight: 660
            }

            IconBtn {
                id: closeButton
                objectName: "privacy-close"
                symbol: "close"
                title: I18n.t("Fechar")
                flat: !skin.material && !skin.ubuntu
                onClicked: panel.closePanel()
            }
        }

        Flickable {
            id: scrollArea
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
            contentWidth: width
            contentHeight: body.implicitHeight + 4
            boundsBehavior: Flickable.StopAtBounds
            flickableDirection: Flickable.VerticalFlick
            Controls.ScrollBar.vertical: Controls.ScrollBar { policy: Controls.ScrollBar.AsNeeded }

            Column {
                id: body
                width: Math.max(0, scrollArea.width - (scrollArea.contentHeight > scrollArea.height ? 8 : 0))
                spacing: 10

                EmptyNote {
                    visible: !panel.available
                    symbol: "visibility_off"
                    headline: I18n.t("Indicadores indisponíveis")
                    detail: I18n.t("Os indicadores de privacidade só ficam disponíveis em uma sessão verificada do desktop.")
                }

                EmptyNote {
                    visible: panel.available && !panel.indicatorsEnabled
                    symbol: "visibility_off"
                    headline: I18n.t("Indicadores desativados")
                    detail: I18n.t("Ative os indicadores de privacidade nos ajustes para acompanhar o uso de microfone, câmera e tela.")
                }

                EmptyNote {
                    visible: panel.available && panel.indicatorsEnabled && !panel.allowed
                    symbol: "lock"
                    headline: I18n.t("Indicadores pausados")
                    detail: I18n.t("Os indicadores ficam pausados durante o bloqueio da tela e no editor.")
                }

                Rectangle {
                    id: statusCard
                    visible: panel.allowed
                    width: parent ? parent.width : 0
                    implicitHeight: statusRow.implicitHeight + 28
                    radius: Math.min(20, panel.corner)
                    color: panel.inUse ? panel.activeCardBg : panel.cardBg
                    border.width: panel.inUse ? 1 : (skin.material ? 0 : 1)
                    border.color: panel.inUse ? Qt.alpha(panel.accent, .48) : panel.borderLine
                    Behavior on color { ColorAnimation { duration: panel.animMs } }

                    RowLayout {
                        id: statusRow
                        x: 14
                        y: 14
                        width: parent.width - 28
                        spacing: 12

                        Rectangle {
                            Layout.preferredWidth: 54
                            Layout.preferredHeight: 54
                            radius: 27
                            color: panel.inUse ? Qt.alpha(panel.accent, .18) : Qt.alpha(panel.ink, .08)
                            Glyph {
                                anchors.centerIn: parent
                                text: panel.stateSymbol
                                font.pixelSize: 27
                                color: panel.inUse ? panel.accent : panel.soft
                            }
                        }

                        Column {
                            Layout.fillWidth: true
                            spacing: 2
                            Label {
                                width: parent.width
                                text: panel.stateHeadline
                                font.pixelSize: panel.compact ? 17 : 19
                                font.weight: 660
                                wrapMode: Text.WordWrap
                                maximumLineCount: 2
                                elide: Text.ElideRight
                                color: panel.ink
                            }
                            Label {
                                width: parent.width
                                visible: !!panel.stateSummary
                                text: panel.stateSummary
                                font.pixelSize: panel.smallSize
                                font.weight: 460
                                color: panel.soft
                                wrapMode: Text.WordWrap
                                maximumLineCount: 3
                                elide: Text.ElideNone
                            }
                        }
                    }
                }

                GridLayout {
                    visible: panel.allowed
                    width: body.width
                    uniformCellWidths: true
                    columns: panel.compact ? 1 : 3
                    columnSpacing: 8
                    rowSpacing: 8
                    Repeater {
                        model: panel.pills
                        delegate: StatusPill {
                            required property var modelData
                            objectName: "privacy-pill-"+modelData.id
                            Layout.preferredWidth: 120
                            symbol: modelData.symbol
                            title: modelData.title
                            on: modelData.on === true
                        }
                    }
                }

                EmptyNote {
                    visible: panel.allowed && panel.items.length === 0
                    symbol: "visibility"
                    headline: I18n.t("Nenhum acesso ativo")
                    detail: I18n.t("Nenhum aplicativo está usando microfone, câmera ou captura de tela pelo PipeWire neste momento.")
                }

                Repeater {
                    model: panel.sections
                    delegate: Column {
                        id: sectionCol
                        required property var modelData
                        width: parent ? parent.width : 0
                        spacing: 6

                        SectionTitle {
                            symbol: sectionCol.modelData.symbol
                            title: sectionCol.modelData.title
                            count: sectionCol.modelData.rows.length
                        }

                        Repeater {
                            model: sectionCol.modelData.rows
                            delegate: PrivacyRow {
                                required property var modelData
                                entry: modelData
                            }
                        }
                    }
                }

                Rectangle {
                    visible: panel.allowed
                    width: parent ? parent.width : 0
                    implicitHeight: limitsRow.implicitHeight + 20
                    radius: Math.min(16, panel.corner)
                    color: panel.cardBg
                    border.width: skin.material ? 0 : 1
                    border.color: panel.borderLine

                    RowLayout {
                        id: limitsRow
                        x: 12
                        y: 10
                        width: parent.width - 24
                        spacing: 8

                        Glyph {
                            Layout.alignment: Qt.AlignTop
                            text: "info"
                            font.pixelSize: 17
                            color: panel.soft
                        }
                        Label {
                            Layout.fillWidth: true
                            text: I18n.t("Os indicadores leem apenas os vínculos ativos do PipeWire e não mostram o conteúdo capturado. Acessos fora do PipeWire, como câmera direta por V4L2 ou áudio direto por ALSA, podem não aparecer.")
                            font.pixelSize: panel.smallSize
                            font.weight: 440
                            color: panel.soft
                            wrapMode: Text.WordWrap
                            maximumLineCount: 5
                            elide: Text.ElideNone
                        }
                    }
                }
            }
        }
    }
}
