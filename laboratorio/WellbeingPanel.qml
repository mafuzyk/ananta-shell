pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Controls as Controls
import QtQuick.Layouts

// Painel de bem-estar digital (448 x 582, no mesmo cartão de detalhe do
// centro de controle). Lê apenas tools.wellbeing: não acessa janelas, prefs,
// relógio ou arquivos diretamente. Toda ação passa pelo serviço.
Item {
    id: panel
    objectName: "wellbeing-panel"
    required property var tools
    signal back()
    implicitWidth: 448
    implicitHeight: 582

    readonly property var host: tools ? tools.host : null
    readonly property var prefs: tools ? tools.prefs : null
    readonly property var theme: tools ? tools.theme : null
    readonly property var wellbeing: tools ? tools.wellbeing : null
    readonly property bool hasService: !!wellbeing
    readonly property bool optedIn: hasService && wellbeing.optedIn === true
    readonly property bool running: optedIn && wellbeing.active === true
    readonly property bool frozen: optedIn && !running
    readonly property bool breaksOn: optedIn && wellbeing.breaksEnabled === true
    readonly property bool pausedReminders: breaksOn && wellbeing.remindersPaused === true
    readonly property bool breakActive: breaksOn && !pausedReminders && wellbeing.breakActive === true
    readonly property bool breakSnoozed: breaksOn && !pausedReminders && wellbeing.breakSnoozed === true
    readonly property bool workPhase: breaksOn && !pausedReminders &&
        wellbeing.breakActive !== true && wellbeing.breakSnoozed !== true
    readonly property bool resetOpen: optedIn && wellbeing.resetPending === true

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
    readonly property color trackBg: material ? theme.chip : Qt.alpha(ink, .20)
    readonly property color errorColor: skin.error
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

    function focusResetCancel(): void {
        if (cancelButton && cancelButton.visible) cancelButton.forceActiveFocus(Qt.TabFocusReason)
    }

    function focusResetButton(): void {
        if (resetButton && resetButton.visible && resetButton.enabled)
            resetButton.forceActiveFocus(Qt.TabFocusReason)
        else
            backButton.forceActiveFocus(Qt.TabFocusReason)
    }

    function duration(seconds: var): string {
        return panel.wellbeing ? panel.wellbeing.durationText(Number(seconds) || 0) : ""
    }

    function weekdayShort(day: string): string {
        const parts = day.split("-")
        if (parts.length !== 3) return ""
        const d = new Date(Number(parts[0]), Number(parts[1]) - 1, Number(parts[2]), 12)
        return I18n.locale.dayName(d.getDay(), Locale.NarrowFormat).toUpperCase()
    }

    function focusables(): var {
        const ring = [backButton]
        const middle = [settingsButton, snoozeButton, skipButton, pauseButton, resetButton, cancelButton, confirmButton]
        for (let i = 0; i < middle.length; ++i) {
            const item = middle[i]
            if (item && item.visible && item.enabled) ring.push(item)
        }
        if (closeButton && closeButton.visible && closeButton.enabled) ring.push(closeButton)
        return ring
    }

    function cycleFocus(delta: int): bool {
        const ring = focusables()
        if (!ring.length) return false
        const index = ring.findIndex(entry => entry.activeFocus)
        const next = index < 0 ? ring[0] : ring[(index + delta + ring.length) % ring.length]
        if (!next) return false
        next.forceActiveFocus(Qt.TabFocusReason)
        return true
    }

    function reveal(item: var): void {
        if (!item || item === backButton || item === closeButton) return
        const top = item.mapToItem(body, 0, 0).y
        const bottom = top + item.height
        const visibleTop = scrollArea.contentY
        const visibleBottom = visibleTop + scrollArea.height
        if (top < visibleTop) {
            scrollArea.contentY = Math.max(0, top - 8)
        } else if (bottom > visibleBottom) {
            const limit = Math.max(0, scrollArea.contentHeight - scrollArea.height)
            scrollArea.contentY = Math.min(limit, bottom - scrollArea.height + 8)
        }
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

    component ActionButton: Controls.AbstractButton {
        id: action
        property string symbol: ""
        property bool primary: false
        property bool danger: false
        implicitWidth: 120
        implicitHeight: 36
        hoverEnabled: true
        focusPolicy: Qt.StrongFocus
        Accessible.name: text
        Keys.onReturnPressed: click()
        Keys.onEnterPressed: click()
        onActiveFocusChanged: if (activeFocus) panel.reveal(action)
        background: Rectangle {
            radius: Math.min(18, panel.btnRadius)
            color: !action.enabled ? Qt.alpha(panel.ink, .06)
                : action.primary ? (action.hovered ? Qt.lighter(panel.accent, 1.08) : panel.accent)
                : action.danger ? (action.hovered ? Qt.alpha(panel.errorColor, .28) : Qt.alpha(panel.errorColor, .15))
                : action.hovered ? Qt.alpha(panel.ink, .16) : panel.controlBg
            border.width: action.visualFocus ? 2 : (action.primary ? 0 : 1)
            border.color: action.visualFocus ? panel.focusColor
                : (action.danger ? Qt.alpha(panel.errorColor, .45) : panel.borderLine)
            Behavior on color { ColorAnimation { duration: panel.animMs } }
        }
        contentItem: Item {
            RowLayout {
                anchors.fill: parent
                anchors.leftMargin: 9
                anchors.rightMargin: 9
                spacing: 5
                Glyph {
                    visible: !!action.symbol
                    text: action.symbol
                    font.pixelSize: 17
                    color: action.primary ? panel.accentForeground : panel.ink
                }
                Label {
                    id: actionLabel
                    Layout.fillWidth: true
                    horizontalAlignment: Text.AlignHCenter
                    text: action.text
                    font.weight: 600
                    color: action.primary ? panel.accentForeground : panel.ink
                    elide: Text.ElideNone
                }
            }
        }
    }

    component SectionTitle: RowLayout {
        id: sec
        required property string symbol
        required property string title
        property string trailing: ""
        width: parent ? parent.width : 0
        spacing: 6
        Glyph {
            text: sec.symbol
            font.pixelSize: 17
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
            visible: !!sec.trailing
            text: sec.trailing
            font.pixelSize: 11
            color: panel.soft
            elide: Text.ElideNone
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
                elide: Text.ElideNone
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

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: panel.pad
        spacing: 10

        RowLayout {
            Layout.fillWidth: true
            spacing: 8

            IconBtn {
                id: backButton
                objectName: "wellbeing-back"
                symbol: "arrow_back"
                title: I18n.t("Voltar")
                onClicked: panel.back()
            }

            Label {
                Layout.fillWidth: true
                text: I18n.t("Bem-estar digital")
                font.pixelSize: skin.material ? 18 : 16
                font.weight: 660
            }

            IconBtn {
                id: closeButton
                objectName: "wellbeing-close"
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
                    visible: !panel.hasService
                    symbol: "info"
                    headline: I18n.t("Bem-estar indisponível")
                    detail: I18n.t("O acompanhamento de bem-estar só fica disponível quando o serviço está ativo.")
                }

                EmptyNote {
                    visible: panel.hasService && !panel.optedIn
                    symbol: "accessibility"
                    headline: I18n.t("Bem-estar desativado")
                    detail: I18n.t("Ative o bem-estar digital nos ajustes para acompanhar o tempo de uso e receber lembretes de pausa.")
                }

                ActionButton {
                    id: settingsButton
                    objectName: "wellbeing-settings"
                    visible: panel.hasService && !panel.frozen
                    width: parent.width
                    primary: !panel.optedIn
                    text: I18n.t("Configurar bem-estar")
                    symbol: "settings"
                    onClicked: {
                        panel.tools.dismiss()
                        panel.theme.showTuning("wellbeingEnabled")
                    }
                }

                EmptyNote {
                    visible: panel.frozen
                    symbol: "lock"
                    headline: I18n.t("Bem-estar pausado")
                    detail: I18n.t("O acompanhamento fica congelado durante o bloqueio da tela, o editor e a gravação.")
                }

                Rectangle {
                    id: breakCard
                    objectName: "wellbeing-break"
                    visible: panel.optedIn
                    width: parent ? parent.width : 0
                    implicitHeight: breakCol.implicitHeight + 26
                    radius: Math.min(20, panel.corner)
                    color: panel.breakActive ? panel.activeCardBg : panel.cardBg
                    border.width: panel.breakActive || !skin.material ? 1 : 0
                    border.color: panel.breakActive ? Qt.alpha(panel.accent, .5) : panel.borderLine
                    Behavior on color { ColorAnimation { duration: panel.animMs } }

                    Column {
                        id: breakCol
                        x: 13
                        y: 12
                        width: parent.width - 26
                        spacing: 8

                        RowLayout {
                            width: parent.width
                            spacing: 10

                            Rectangle {
                                Layout.preferredWidth: 38
                                Layout.preferredHeight: 38
                                radius: 19
                                color: panel.breakActive ? panel.accent : Qt.alpha(panel.accent, .16)
                                Glyph {
                                    anchors.centerIn: parent
                                    text: "hourglass_top"
                                    font.pixelSize: 20
                                    color: panel.breakActive ? panel.accentForeground : panel.accent
                                }
                            }

                            Label {
                                Layout.fillWidth: true
                                text: I18n.t("Pausas")
                                font.pixelSize: panel.bodySize
                                font.weight: 650
                            }

                            Label {
                                visible: panel.breakActive || panel.breakSnoozed || panel.workPhase
                                text: panel.wellbeing ? panel.wellbeing.breakCountdown : ""
                                font.pixelSize: panel.bodySize
                                font.weight: 660
                                color: panel.breakActive ? panel.accent : panel.ink
                                elide: Text.ElideNone
                            }
                        }

                        Label {
                            visible: !panel.breaksOn
                            width: parent.width
                            text: I18n.t("Lembretes de pausa desativados nos ajustes.")
                            font.weight: 460
                            color: panel.soft
                            wrapMode: Text.WordWrap
                            maximumLineCount: 2
                            elide: Text.ElideNone
                        }

                        Column {
                            visible: panel.breaksOn
                            width: parent.width
                            spacing: 2

                            Label {
                                visible: panel.breakActive
                                width: parent.width
                                text: !!panel.wellbeing && panel.wellbeing.breakLong
                                    ? I18n.t("Pausa longa") : I18n.t("Hora de pausar")
                                font.pixelSize: panel.compact ? 16 : 18
                                font.weight: 660
                                color: panel.ink
                                wrapMode: Text.WordWrap
                                maximumLineCount: 2
                                elide: Text.ElideNone
                            }
                            Label {
                                visible: panel.breakActive
                                width: parent.width
                                text: I18n.t("Tempo restante: %1", [panel.wellbeing ? panel.wellbeing.breakCountdown : ""])
                                font.weight: 460
                                color: panel.soft
                            }
                            Label {
                                visible: panel.breakSnoozed
                                width: parent.width
                                text: I18n.t("Pausa adiada")
                                font.pixelSize: panel.bodySize
                                font.weight: 640
                            }
                            Label {
                                visible: panel.breakSnoozed
                                width: parent.width
                                text: I18n.t("A pausa recomeça em %1.", [panel.wellbeing ? panel.wellbeing.breakCountdown : ""])
                                font.weight: 460
                                color: panel.soft
                            }
                            Label {
                                visible: panel.pausedReminders
                                width: parent.width
                                text: I18n.t("Lembretes pausados")
                                font.pixelSize: panel.bodySize
                                font.weight: 640
                            }
                            Label {
                                visible: panel.pausedReminders
                                width: parent.width
                                text: I18n.t("As pausas ficam suspensas até você retomar.")
                                font.weight: 460
                                color: panel.soft
                                wrapMode: Text.WordWrap
                                maximumLineCount: 2
                                elide: Text.ElideNone
                            }
                            Label {
                                visible: panel.workPhase
                                width: parent.width
                                text: I18n.t("Próxima pausa")
                                font.pixelSize: panel.bodySize
                                font.weight: 640
                            }
                            Label {
                                visible: panel.workPhase
                                width: parent.width
                                text: I18n.t("Faltam %1.", [panel.wellbeing ? panel.wellbeing.breakCountdown : ""])
                                font.weight: 460
                                color: panel.soft
                            }
                            Label {
                                visible: panel.workPhase
                                width: parent.width
                                text: I18n.t("Ciclo %1 de %2", [
                                    panel.wellbeing ? panel.wellbeing.breakCycleNumber : 1,
                                    panel.wellbeing ? panel.wellbeing.breakEvery : 1
                                ])
                                font.pixelSize: panel.smallSize - 1
                                font.weight: 460
                                color: panel.soft
                            }
                        }

                        RowLayout {
                            visible: panel.breaksOn && (panel.pausedReminders || panel.workPhase ||
                                (panel.breakActive && !!panel.wellbeing &&
                                    (panel.wellbeing.canSnoozeBreak === true || panel.wellbeing.canSkipBreak === true)))
                            width: parent.width
                            spacing: 8

                            ActionButton {
                                id: snoozeButton
                                objectName: "wellbeing-snooze"
                                visible: panel.breakActive && !!panel.wellbeing &&
                                    panel.wellbeing.canSnoozeBreak === true
                                enabled: panel.running && !!panel.wellbeing &&
                                    panel.wellbeing.canSnoozeBreak === true
                                Layout.fillWidth: true
                                symbol: "schedule"
                                text: I18n.t("Adiar 5 min")
                                onClicked: if (panel.wellbeing) panel.wellbeing.snoozeBreak()
                            }

                            ActionButton {
                                id: skipButton
                                objectName: "wellbeing-skip"
                                visible: panel.breakActive && !!panel.wellbeing &&
                                    panel.wellbeing.canSkipBreak === true
                                enabled: panel.running && !!panel.wellbeing &&
                                    panel.wellbeing.canSkipBreak === true
                                Layout.fillWidth: true
                                symbol: "skip_next"
                                text: I18n.t("Pular pausa")
                                onClicked: if (panel.wellbeing) panel.wellbeing.skipBreak()
                            }

                            ActionButton {
                                id: pauseButton
                                objectName: "wellbeing-pause"
                                visible: panel.breaksOn && !panel.breakActive && !panel.breakSnoozed
                                enabled: panel.running
                                Layout.fillWidth: true
                                symbol: panel.pausedReminders ? "play_arrow" : "pause"
                                text: panel.pausedReminders ? I18n.t("Retomar lembretes") : I18n.t("Pausar lembretes")
                                onClicked: if (panel.wellbeing) panel.wellbeing.toggleReminders()
                            }
                        }
                    }
                }

                Rectangle {
                    id: summaryCard
                    objectName: "wellbeing-summary"
                    visible: panel.optedIn
                    width: parent ? parent.width : 0
                    implicitHeight: summaryCol.implicitHeight + 26
                    radius: Math.min(20, panel.corner)
                    color: panel.cardBg
                    border.width: skin.material ? 0 : 1
                    border.color: panel.borderLine

                    Column {
                        id: summaryCol
                        x: 13
                        y: 12
                        width: parent.width - 26
                        spacing: 8

                        RowLayout {
                            width: parent.width
                            spacing: 10

                            Rectangle {
                                Layout.preferredWidth: 38
                                Layout.preferredHeight: 38
                                radius: 19
                                color: Qt.alpha(panel.accent, .16)
                                Glyph {
                                    anchors.centerIn: parent
                                    text: "query_stats"
                                    font.pixelSize: 20
                                    color: panel.accent
                                }
                            }

                            Column {
                                Layout.fillWidth: true
                                spacing: 0
                                Label {
                                    width: parent.width
                                    text: I18n.t("Hoje")
                                    font.pixelSize: panel.smallSize
                                    font.weight: 540
                                    color: panel.soft
                                }
                                Label {
                                    width: parent.width
                                    text: panel.duration(panel.wellbeing ? panel.wellbeing.todaySeconds : 0)
                                    font.pixelSize: panel.compact ? 23 : 27
                                    font.weight: 700
                                    color: panel.ink
                                }
                            }
                        }

                        Column {
                            visible: !!panel.wellbeing && panel.wellbeing.dailyLimitMinutes > 0
                            width: parent.width
                            spacing: 5

                            RowLayout {
                                width: parent.width
                                spacing: 6
                                Glyph {
                                    text: "schedule"
                                    font.pixelSize: 16
                                    color: panel.soft
                                }
                                Label {
                                    Layout.fillWidth: true
                                    text: I18n.t("Limite diário: %1", [
                                        panel.duration(panel.wellbeing ? panel.wellbeing.dailyLimitMinutes * 60 : 0)
                                    ])
                                    font.weight: 480
                                    color: panel.soft
                                }
                                Label {
                                    visible: !!panel.wellbeing && panel.wellbeing.dailyLimitReached === true
                                    text: I18n.t("Limite diário atingido")
                                    font.pixelSize: panel.smallSize - 1
                                    font.weight: 620
                                    color: panel.errorColor
                                    elide: Text.ElideNone
                                }
                            }

                            Rectangle {
                                width: parent.width
                                height: 8
                                radius: 4
                                color: panel.trackBg
                                Rectangle {
                                    height: parent.height
                                    width: parent.width * (panel.wellbeing ? panel.wellbeing.dailyFraction : 0)
                                    radius: height / 2
                                    color: !!panel.wellbeing && panel.wellbeing.dailyLimitReached === true
                                        ? panel.errorColor : panel.accent
                                    Behavior on width { NumberAnimation { duration: panel.animMs; easing.type: Easing.OutCubic } }
                                }
                            }
                        }

                        RowLayout {
                            visible: !!panel.wellbeing && panel.wellbeing.hideNames === true
                            width: parent.width
                            spacing: 6
                            Glyph {
                                Layout.alignment: Qt.AlignTop
                                text: "visibility_off"
                                font.pixelSize: 16
                                color: panel.soft
                            }
                            Label {
                                Layout.fillWidth: true
                                text: I18n.t("Nomes de aplicativos ocultos nos ajustes.")
                                font.weight: 440
                                color: panel.soft
                                wrapMode: Text.WordWrap
                                maximumLineCount: 2
                                elide: Text.ElideNone
                            }
                        }

                        Label {
                            visible: !panel.wellbeing || panel.wellbeing.appUsage.length === 0
                            width: parent.width
                            text: I18n.t("Nenhum uso registrado hoje.")
                            font.weight: 440
                            color: panel.soft
                        }

                        Column {
                            visible: !!panel.wellbeing && panel.wellbeing.appUsage.length > 0
                            width: parent.width
                            spacing: 5

                            Repeater {
                                model: panel.wellbeing ? panel.wellbeing.appUsage : []
                                delegate: Rectangle {
                                    id: appRow
                                    required property var modelData
                                    width: parent ? parent.width : 0
                                    implicitHeight: appCol.implicitHeight + 14
                                    radius: Math.min(12, panel.corner)
                                    color: Qt.alpha(panel.ink, panel.material ? .055 : .04)
                                    border.width: 0

                                    Column {
                                        id: appCol
                                        x: 8
                                        y: 7
                                        width: parent.width - 16
                                        spacing: 4

                                        RowLayout {
                                            width: parent.width
                                            spacing: 7
                                            Glyph {
                                                text: "apps"
                                                font.pixelSize: 17
                                                color: panel.accent
                                            }
                                            Label {
                                                Layout.fillWidth: true
                                                text: appRow.modelData.label
                                                font.weight: 560
                                            }
                                            Label {
                                                text: panel.duration(appRow.modelData.seconds)
                                                font.weight: 640
                                                color: appRow.modelData.overLimit ? panel.errorColor : panel.ink
                                                elide: Text.ElideNone
                                            }
                                        }

                                        Rectangle {
                                            visible: appRow.modelData.limitMinutes > 0
                                            width: parent.width
                                            height: 5
                                            radius: 2.5
                                            color: panel.trackBg
                                            Rectangle {
                                                height: parent.height
                                                width: parent.width * (appRow.modelData.fraction || 0)
                                                radius: height / 2
                                                color: appRow.modelData.overLimit ? panel.errorColor : Qt.alpha(panel.accent, .85)
                                            }
                                        }

                                        Label {
                                            visible: appRow.modelData.limitMinutes > 0
                                            width: parent.width
                                            text: I18n.t("Limite: %1", [
                                                panel.duration(appRow.modelData.limitMinutes * 60)
                                            ])
                                            font.pixelSize: panel.smallSize - 2
                                            font.weight: 440
                                            color: appRow.modelData.overLimit ? panel.errorColor : panel.soft
                                        }
                                    }
                                }
                            }
                        }
                    }
                }

                Rectangle {
                    id: weekCard
                    objectName: "wellbeing-week"
                    visible: panel.optedIn
                    width: parent ? parent.width : 0
                    implicitHeight: weekCol.implicitHeight + 26
                    radius: Math.min(20, panel.corner)
                    color: panel.cardBg
                    border.width: skin.material ? 0 : 1
                    border.color: panel.borderLine

                    Column {
                        id: weekCol
                        x: 13
                        y: 12
                        width: parent.width - 26
                        spacing: 8

                        SectionTitle {
                            symbol: "today"
                            title: I18n.t("Últimos sete dias")
                            trailing: I18n.t("Total: %1", [
                                panel.duration(panel.wellbeing ? panel.wellbeing.weekTotalSeconds : 0)
                            ])
                        }

                        RowLayout {
                            id: chart
                            width: parent.width
                            spacing: 4

                            Repeater {
                                model: panel.wellbeing ? panel.wellbeing.week : []
                                delegate: Item {
                                    id: barCol
                                    required property var modelData
                                    Layout.fillWidth: true
                                    Layout.preferredWidth: 36
                                    implicitHeight: 96
                                    Accessible.name: I18n.t("%1: %2", [
                                        panel.weekdayShort(barCol.modelData.day),
                                        panel.duration(barCol.modelData.seconds)
                                    ])

                                    Rectangle {
                                        id: track
                                        anchors.horizontalCenter: parent.horizontalCenter
                                        y: 0
                                        width: 18
                                        height: 70
                                        radius: 7
                                        color: panel.trackBg

                                        Rectangle {
                                            anchors.bottom: parent.bottom
                                            anchors.horizontalCenter: parent.horizontalCenter
                                            width: parent.width
                                            height: barCol.modelData.seconds > 0
                                                ? Math.max(4, parent.height * (barCol.modelData.fraction || 0)) : 0
                                            radius: 7
                                            color: barCol.modelData.isToday ? panel.accent : Qt.alpha(panel.ink, .36)
                                            Behavior on height { NumberAnimation { duration: panel.animMs; easing.type: Easing.OutCubic } }
                                        }
                                    }

                                    Label {
                                        anchors.horizontalCenter: parent.horizontalCenter
                                        y: 76
                                        width: parent.width
                                        horizontalAlignment: Text.AlignHCenter
                                        text: panel.weekdayShort(barCol.modelData.day)
                                        font.pixelSize: 10
                                        font.weight: barCol.modelData.isToday ? 700 : 520
                                        color: barCol.modelData.isToday ? panel.accent : panel.soft
                                        elide: Text.ElideNone
                                    }
                                }
                            }
                        }
                    }
                }

                Column {
                    visible: panel.optedIn
                    width: parent ? parent.width : 0
                    spacing: 8

                    ActionButton {
                        id: resetButton
                        objectName: "wellbeing-reset"
                        visible: panel.optedIn && !panel.resetOpen
                        enabled: panel.running
                        width: parent ? parent.width : 120
                        symbol: "delete_outline"
                        danger: true
                        text: I18n.t("Apagar histórico")
                        onClicked: {
                            if (panel.wellbeing && panel.wellbeing.requestReset())
                                Qt.callLater(panel.focusResetCancel)
                        }
                    }

                    Rectangle {
                        id: resetCard
                        objectName: "wellbeing-reset-card"
                        visible: panel.resetOpen
                        width: parent ? parent.width : 0
                        implicitHeight: resetCol.implicitHeight + 24
                        radius: Math.min(18, panel.corner)
                        color: Qt.alpha(panel.errorColor, .12)
                        border.width: 1
                        border.color: Qt.alpha(panel.errorColor, .42)

                        Column {
                            id: resetCol
                            x: 12
                            y: 12
                            width: parent.width - 24
                            spacing: 8

                            RowLayout {
                                width: parent.width
                                spacing: 7
                                Glyph {
                                    text: "delete_outline"
                                    font.pixelSize: 19
                                    color: panel.errorColor
                                }
                                Label {
                                    Layout.fillWidth: true
                                    text: I18n.t("Apagar histórico?")
                                    font.weight: 640
                                }
                            }

                            Label {
                                width: parent.width
                                text: I18n.t("Todo o histórico de uso e os contadores de pausa serão apagados. Esta ação não pode ser desfeita.")
                                font.weight: 440
                                color: panel.soft
                                wrapMode: Text.WordWrap
                                maximumLineCount: 4
                                elide: Text.ElideNone
                            }

                            RowLayout {
                                width: parent.width
                                spacing: 8

                                ActionButton {
                                    id: cancelButton
                                    objectName: "wellbeing-reset-cancel"
                                    visible: panel.resetOpen
                                    Layout.fillWidth: true
                                    symbol: "close"
                                    text: I18n.t("Cancelar")
                                    onClicked: {
                                        if (panel.wellbeing) panel.wellbeing.cancelReset()
                                        Qt.callLater(panel.focusResetButton)
                                    }
                                }

                                ActionButton {
                                    id: confirmButton
                                    objectName: "wellbeing-reset-confirm"
                                    visible: panel.resetOpen
                                    enabled: panel.running
                                    Layout.fillWidth: true
                                    symbol: "check"
                                    primary: true
                                    text: I18n.t("Apagar")
                                    onClicked: {
                                        if (panel.wellbeing && panel.wellbeing.confirmReset())
                                            Qt.callLater(panel.focusResetButton)
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
    }
}
