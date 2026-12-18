pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Controls as Controls
import QtQuick.Layouts
import "TimeRules.js" as Rules

// Painel de tempo no mesmo cartão 448 x 582 do EnergyPanel. Só lê o estado
// de tools.timekeeper; toda escrita passa pelas funções do Timekeeper.
Item {
    id: panel
    objectName: "time-panel"
    required property var tools
    signal back()
    implicitWidth: 448
    implicitHeight: 582

    readonly property var host: tools ? tools.host : null
    readonly property var prefs: tools ? tools.prefs : null
    readonly property var theme: tools ? tools.theme : null
    readonly property var timekeeper: tools ? tools.timekeeper : null
    readonly property var tk: timekeeper ? timekeeper : ({
        stopwatchDisplay: "00:00", stopwatchRunning: false, stopwatchLaps: [], stopwatchMs: 0,
        canLap: false, stopwatchCanReset: false,
        countdownDisplay: "00:00", countdownRunning: false, countdownDone: false,
        countdownCanReset: false, countdownMinutes: 5, countdownFraction: 1,
        countdownTotalMs: 1, countdownRemainingMs: 0,
        pomodoroDisplay: "25:00", pomodoroRunning: false, pomodoroDone: false,
        pomodoroPhase: "focus", pomodoroCycle: 0, pomodoroDoneSessions: 0,
        pomodoroFraction: 1, pomodoroTotalMs: 1, pomodoroRemainingMs: 0,
        focusMinutes: 25, breakMinutes: 5, longBreakMinutes: 15,
        alarms: [], alarmLimit: 32, alarmWriteFailed: false,
        ringing: false, lastAlertTitle: "", lastAlertBody: "", now: 0
    })
    property int tab: 0
    property int editingAlarm: -1

    readonly property var tabs: [
        { symbol: "timer", title: I18n.t("Cronômetro") },
        { symbol: "hourglass_top", title: I18n.t("Contagem") },
        { symbol: "lightbulb", title: I18n.t("Pomodoro") },
        { symbol: "notifications_active", title: I18n.t("Alarmes") }
    ]

    DesktopSurface {
        id: skin
        theme: panel.theme
        name: panel.prefs ? panel.prefs.controlsTheme : "material"
    }
    readonly property var style: skin.ui
    readonly property bool material: skin.material
    readonly property color ink: style.ink
    readonly property color soft: material && theme ? theme.faint : skin.muted
    readonly property color accent: style.accent
    readonly property color accentForeground: style.accentText
    readonly property color focusColor: material ? accent : style.link
    readonly property color cardBg: material ? Qt.alpha(ink, .085) : skin.cardColor
    readonly property color activeCardBg: Qt.alpha(accent, material ? .15 : .14)
    readonly property color controlBg: material ? Qt.alpha(ink, .11) : skin.button
    readonly property color borderLine: material ? Qt.alpha(ink, .14) : skin.border
    readonly property color trackBg: material ? theme.chip : Qt.alpha(ink, .20)
    readonly property int corner: material ? Math.min(20, theme.curve) : skin.curve
    readonly property int btnRadius: material ? 18 : skin.buttonRadius
    readonly property int pad: skin.mac ? 12 : skin.win ? 18 : skin.ubuntu ? 16 : 16
    readonly property bool compact: width > 0 && width < 380
    readonly property int bodySize: material ? 15 : skin.textSize
    readonly property int smallSize: material ? 13 : Math.max(11, skin.textSize - 2)
    readonly property int displaySize: compact ? 36 : 44
    readonly property int animMs: panel.prefs && typeof panel.prefs.millis === "function" ? panel.prefs.millis(120) : 0

    readonly property string pomodoroPhaseName: tk.pomodoroPhase === "focus" ? I18n.t("Foco") :
        tk.pomodoroPhase === "long" ? I18n.t("Pausa longa") : I18n.t("Pausa curta")
    readonly property string pomodoroPhaseGlyph: tk.pomodoroPhase === "focus" ? "timer" :
        tk.pomodoroPhase === "long" ? "lightbulb" : "hourglass_top"
    readonly property string pomodoroHint: tk.pomodoroPhase === "focus" ? I18n.t("Concentre-se em uma tarefa.") :
        tk.pomodoroPhase === "long" ? I18n.t("Faça uma pausa longa.") : I18n.t("Faça uma pausa curta.")
    readonly property string stopwatchStatus: tk.stopwatchRunning ? I18n.t("Em andamento") :
        tk.stopwatchMs > 0 ? I18n.t("Pausado") : I18n.t("Pronto")
    readonly property string countdownStatus: tk.countdownRunning ? I18n.t("Em andamento") :
        tk.countdownDone ? I18n.t("Tempo esgotado") :
        tk.countdownRemainingMs < tk.countdownTotalMs ? I18n.t("Pausado") : I18n.t("Pronto")
    readonly property string pomodoroStatus: tk.pomodoroRunning ? I18n.t("Em andamento") :
        tk.pomodoroDone ? I18n.t("Pronto") :
        tk.pomodoroRemainingMs < tk.pomodoroTotalMs ? I18n.t("Pausado") : I18n.t("Pronto")

    focus: true
    Keys.onPressed: event => key(event)

    function enter(): void {
        backButton.forceActiveFocus(Qt.TabFocusReason)
    }

    function key(event: var): void {
        if (!event) return
        const pressed = event.key
        if (pressed === Qt.Key_Escape || pressed === Qt.Key_Back || pressed === Qt.Key_Backspace) {
            event.accepted = true
            back()
            return
        }
        if (pressed === Qt.Key_Down || pressed === Qt.Key_Up) {
            if (cycleFocus(pressed === Qt.Key_Down ? 1 : -1)) event.accepted = true
            return
        }
        if (pressed === Qt.Key_Tab || pressed === Qt.Key_Backtab) {
            const backwards = pressed === Qt.Key_Backtab || (event.modifiers & Qt.ShiftModifier) !== 0
            if (cycleFocus(backwards ? -1 : 1)) event.accepted = true
            return
        }
        event.accepted = false
    }

    function isShown(item: var): bool {
        let node = item
        while (node && node !== panel) {
            if (node.visible === false) return false
            node = node.parent
        }
        return true
    }

    function gather(item: var, out: var, depth: int): void {
        if (!item || depth > 20) return
        if (item.ringItem === true && item.enabled !== false && isShown(item) &&
                typeof item.forceActiveFocus === "function" && out.indexOf(item) < 0)
            out.push(item)
        const children = item.children
        if (children) {
            for (let i = 0; i < children.length; ++i) gather(children[i], out, depth + 1)
        }
        if (item.contentItem && item.contentItem !== item) gather(item.contentItem, out, depth + 1)
    }

    function focusRing(): var {
        const out = []
        gather(panel, out, 0)
        return out
    }

    function cycleFocus(delta: int): bool {
        const ring = focusRing()
        if (!ring.length) return false
        let index = ring.findIndex(entry => entry.activeFocus)
        if (index < 0) index = delta > 0 ? -1 : 0
        const next = ring[(index + delta + ring.length) % ring.length]
        if (!next) return false
        next.forceActiveFocus(Qt.TabFocusReason)
        reveal(next)
        return true
    }

    function reveal(item: var): void {
        if (!item) return
        const top = item.mapToItem(body, 0, 0).y
        if (top < 0) return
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

    function hasRingFocus(): bool {
        return focusRing().some(entry => entry.activeFocus)
    }

    function showTab(index: int, focusIt: bool): void {
        if (index < 0 || index >= tabs.length) return
        tab = index
        if (focusIt) {
            const button = tabRepeater.itemAt(index)
            if (button) button.forceActiveFocus(Qt.TabFocusReason)
        }
    }

    function shiftTab(index: int, delta: int): void {
        const next = (index + delta + tabs.length) % tabs.length
        tab = next
        const button = tabRepeater.itemAt(next)
        if (button) button.forceActiveFocus(Qt.TabFocusReason)
    }

    function dayName(index: int): string {
        const day = index === 6 ? 0 : index + 1
        return I18n.locale.dayName(day, Locale.LongFormat)
    }

    function alarmSummary(parsed: var): string {
        if (!parsed) return ""
        if (!parsed.enabled) return I18n.t("Desativado")
        let count = 0
        const names = []
        for (let i = 0; i < 7; ++i) {
            if (parsed.days[i]) {
                count += 1
                names.push(I18n.weekdays[i])
            }
        }
        if (count === 0) return I18n.t("Nenhum dia")
        if (count === 7) return I18n.t("Todos os dias")
        return names.join(" ")
    }

    function formatNext(ts: var): string {
        if (!ts) return ""
        const text = I18n.locale.toString(new Date(ts), "ddd HH:mm")
        return text.charAt(0).toUpperCase() + text.slice(1)
    }

    function nextAlarmLabel(): string {
        const stamp = panel.tk.now
        const list = panel.tk.alarms
        if (!panel.timekeeper || !list || !list.length) return I18n.t("Nenhum alarme ativo.")
        const at = panel.timekeeper.nextAlarmAt()
        if (!at) return I18n.t("Nenhum alarme ativo.")
        return stamp >= 0 ? I18n.t("Próximo alarme: %1", [panel.formatNext(at)]) : ""
    }

    function stopwatchLapsNewestFirst(): var {
        const laps = panel.tk.stopwatchLaps || []
        const out = []
        for (let i = laps.length - 1; i >= 0; --i) out.push(laps[i])
        return out
    }

    function addAlarm(): void {
        if (!panel.timekeeper) return
        if (!panel.timekeeper.addAlarm()) return
        panel.editingAlarm = Math.max(0, panel.tk.alarms.length - 1)
        Qt.callLater(function() {
            scrollArea.contentY = Math.max(0, scrollArea.contentHeight - scrollArea.height)
        })
    }

    function toggleEditing(index: int): void {
        panel.editingAlarm = panel.editingAlarm === index ? -1 : index
    }

    function removeAlarm(index: int): void {
        if (!panel.timekeeper) return
        const wasEditing = panel.editingAlarm
        panel.timekeeper.removeAlarm(index)
        if (wasEditing === index) panel.editingAlarm = -1
        else if (wasEditing > index) panel.editingAlarm = wasEditing - 1
        Qt.callLater(function() {
            if (panel.hasRingFocus()) return
            if (addAlarmButton && addAlarmButton.enabled) addAlarmButton.forceActiveFocus(Qt.TabFocusReason)
            else backButton.forceActiveFocus(Qt.TabFocusReason)
        })
    }

    function silenceAlert(): void {
        if (panel.timekeeper) panel.timekeeper.silence()
        Qt.callLater(function() {
            if (!panel.hasRingFocus()) backButton.forceActiveFocus(Qt.TabFocusReason)
        })
    }

    Connections {
        target: panel.timekeeper
        function onAlarmsChanged(): void {
            if (panel.editingAlarm >= panel.tk.alarms.length) panel.editingAlarm = -1
        }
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
        property bool ringItem: true
        property int iconSize: 19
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
            color: btn.checked ? panel.activeCardBg
                : btn.hovered ? Qt.alpha(panel.ink, .16)
                : btn.flat ? "transparent" : panel.controlBg
            border.width: btn.visualFocus ? 2 : 0
            border.color: panel.focusColor
            Behavior on color { ColorAnimation { duration: panel.animMs } }
        }
        contentItem: Glyph {
            text: btn.symbol
            font.pixelSize: btn.iconSize
            color: btn.checked ? panel.accent : panel.ink
        }
    }

    component ActionButton: Controls.AbstractButton {
        id: actionBtn
        required property string symbol
        required text
        property bool filled: false
        property bool compactButton: false
        property bool ringItem: true
        readonly property bool tight: compactButton || panel.compact
        readonly property color fg: filled ? panel.accentForeground : panel.ink
        implicitHeight: compactButton ? 34 : 40
        implicitWidth: Math.max(compactButton ? 48 : panel.compact ? 62 : 84,
            actionRow.implicitWidth + (compactButton ? 20 : panel.compact ? 18 : 28))
        hoverEnabled: true
        focusPolicy: Qt.StrongFocus
        Accessible.name: text
        Keys.onReturnPressed: click()
        Keys.onEnterPressed: click()
        background: Rectangle {
            radius: skin.material || skin.ubuntu ? height / 2 : Math.min(10, panel.btnRadius)
            color: actionBtn.filled ? panel.accent
                : actionBtn.hovered ? Qt.alpha(panel.ink, .15) : panel.controlBg
            border.width: actionBtn.visualFocus ? 2 : (actionBtn.filled ? 0 : 1)
            border.color: actionBtn.visualFocus ? (actionBtn.filled ? panel.accentForeground : panel.focusColor) : panel.borderLine
            Behavior on color { ColorAnimation { duration: panel.animMs } }
        }
        contentItem: Item {
            RowLayout {
                id: actionRow
                anchors.centerIn: parent
                spacing: actionBtn.tight ? 4 : 6
                Glyph {
                    visible: !!actionBtn.symbol
                    text: actionBtn.symbol
                    font.pixelSize: actionBtn.tight ? 16 : 18
                    color: actionBtn.fg
                }
                Label {
                    text: actionBtn.text
                    font.pixelSize: actionBtn.tight ? panel.smallSize : panel.bodySize
                    font.weight: 620
                    color: actionBtn.fg
                }
            }
        }
    }

    component TabBtn: Controls.AbstractButton {
        id: tabBtn
        required property string symbol
        required property string title
        property int tabIndex: 0
        property bool ringItem: true
        readonly property bool selected: panel.tab === tabIndex
        implicitWidth: 96
        implicitHeight: 42
        hoverEnabled: true
        focusPolicy: Qt.StrongFocus
        Accessible.name: title
        Accessible.checkable: true
        Accessible.checked: selected
        Keys.onReturnPressed: click()
        Keys.onEnterPressed: click()
        Keys.onLeftPressed: panel.shiftTab(tabBtn.tabIndex, -1)
        Keys.onRightPressed: panel.shiftTab(tabBtn.tabIndex, 1)
        onClicked: panel.showTab(tabBtn.tabIndex, true)
        background: Rectangle {
            radius: Math.min(14, panel.corner)
            color: tabBtn.selected ? panel.activeCardBg
                : tabBtn.hovered ? Qt.alpha(panel.ink, .08) : panel.cardBg
            border.width: tabBtn.visualFocus ? 2 : (tabBtn.selected ? 1 : (skin.material ? 0 : 1))
            border.color: tabBtn.visualFocus ? panel.focusColor
                : (tabBtn.selected ? Qt.alpha(panel.accent, .52) : panel.borderLine)
            Behavior on color { ColorAnimation { duration: panel.animMs } }
        }
        contentItem: Item {
            RowLayout {
                anchors.centerIn: parent
                spacing: 4
                Glyph {
                    text: tabBtn.symbol
                    font.pixelSize: panel.compact ? 16 : 17
                    color: tabBtn.selected ? panel.accent : panel.ink
                }
                Label {
                    text: tabBtn.title
                    font.pixelSize: panel.compact ? 12 : 13
                    font.weight: tabBtn.selected ? 660 : 540
                    color: panel.ink
                }
            }
        }
    }

    component DayChip: Controls.AbstractButton {
        id: chip
        required property int dayIndex
        required property bool chosen
        property bool ringItem: true
        implicitWidth: 30
        implicitHeight: 30
        hoverEnabled: true
        focusPolicy: Qt.StrongFocus
        Accessible.name: panel.dayName(dayIndex)
        Accessible.checkable: true
        Accessible.checked: chosen
        Keys.onReturnPressed: click()
        Keys.onEnterPressed: click()
        background: Rectangle {
            radius: height / 2
            color: chip.chosen ? panel.accent
                : chip.hovered ? Qt.alpha(panel.ink, .14) : panel.controlBg
            border.width: chip.visualFocus ? 2 : 0
            border.color: chip.visualFocus ? (chip.chosen ? panel.accentForeground : panel.focusColor) : "transparent"
            Behavior on color { ColorAnimation { duration: panel.animMs } }
        }
        contentItem: Label {
            text: I18n.weekdays[chip.dayIndex]
            horizontalAlignment: Text.AlignHCenter
            verticalAlignment: Text.AlignVCenter
            font.pixelSize: 11
            font.weight: 660
            color: chip.chosen ? panel.accentForeground : panel.ink
        }
    }

    component SectionTitle: RowLayout {
        id: sec
        required property string symbol
        required property string title
        property int count: 0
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
        border.width: skin.material ? 0 : 1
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

    component AlarmRow: Rectangle {
        id: alarmCard
        required property string alarmText
        required property int alarmIndex
        readonly property var parsed: Rules.parseAlarm(alarmText) || ({
            time: "--:--", minutes: 0, enabled: false,
            days: [false, false, false, false, false, false, false],
            mask: "0000000", text: ""
        })
        readonly property bool editing: panel.editingAlarm === alarmIndex
        objectName: "time-alarm-" + alarmIndex
        width: parent ? parent.width : 0
        implicitHeight: alarmCol.implicitHeight + 20
        radius: Math.min(18, panel.corner)
        color: parsed.enabled ? panel.cardBg : Qt.alpha(panel.ink, .04)
        border.width: editing ? 1 : (panel.material ? 0 : 1)
        border.color: editing ? Qt.alpha(panel.accent, .52) : panel.borderLine
        Behavior on color { ColorAnimation { duration: panel.animMs } }

        Column {
            id: alarmCol
            x: 12
            y: 10
            width: parent.width - 24
            spacing: 8

            RowLayout {
                width: parent.width
                spacing: 6

                IconBtn {
                    symbol: alarmCard.parsed.enabled ? "notifications_active" : "notifications_off"
                    title: alarmCard.parsed.enabled ? I18n.t("Desativar alarme") : I18n.t("Ativar alarme")
                    checked: alarmCard.parsed.enabled
                    onClicked: if (panel.timekeeper) panel.timekeeper.toggleAlarm(alarmCard.alarmIndex)
                }

                Column {
                    Layout.fillWidth: true
                    spacing: 0
                    Label {
                        width: parent.width
                        text: alarmCard.parsed.time
                        font.pixelSize: panel.compact ? 22 : 24
                        font.weight: 700
                        color: alarmCard.parsed.enabled ? panel.ink : panel.soft
                    }
                    Label {
                        visible: !alarmCard.editing
                        width: parent.width
                        text: panel.alarmSummary(alarmCard.parsed)
                        font.pixelSize: panel.smallSize
                        font.weight: 460
                        color: panel.soft
                    }
                }

                IconBtn {
                    symbol: alarmCard.editing ? "expand_less" : "edit"
                    title: alarmCard.editing ? I18n.t("Concluir edição") : I18n.t("Editar alarme")
                    checked: alarmCard.editing
                    onClicked: panel.toggleEditing(alarmCard.alarmIndex)
                }

                IconBtn {
                    symbol: "delete_outline"
                    title: I18n.t("Remover alarme")
                    onClicked: panel.removeAlarm(alarmCard.alarmIndex)
                }
            }

            Column {
                visible: alarmCard.editing
                width: parent.width
                spacing: 8

                RowLayout {
                    width: parent.width
                    spacing: 3

                    Label {
                        Layout.fillWidth: true
                        text: I18n.t("Horário")
                        font.pixelSize: panel.smallSize
                        font.weight: 520
                        color: panel.soft
                    }

                    IconBtn {
                        symbol: "remove"
                        title: I18n.t("Diminuir hora")
                        iconSize: 17
                        implicitWidth: 28
                        implicitHeight: 28
                        onClicked: if (panel.timekeeper) panel.timekeeper.shiftAlarm(alarmCard.alarmIndex, -60)
                    }
                    Label {
                        text: alarmCard.parsed.time.slice(0, 2)
                        font.pixelSize: panel.compact ? 18 : 20
                        font.weight: 680
                        horizontalAlignment: Text.AlignHCenter
                        Layout.preferredWidth: 26
                    }
                    IconBtn {
                        symbol: "add"
                        title: I18n.t("Aumentar hora")
                        iconSize: 17
                        implicitWidth: 28
                        implicitHeight: 28
                        onClicked: if (panel.timekeeper) panel.timekeeper.shiftAlarm(alarmCard.alarmIndex, 60)
                    }

                    Item { Layout.preferredWidth: 2; Layout.preferredHeight: 1 }

                    IconBtn {
                        symbol: "remove"
                        title: I18n.t("Diminuir minuto")
                        iconSize: 17
                        implicitWidth: 28
                        implicitHeight: 28
                        onClicked: if (panel.timekeeper) panel.timekeeper.shiftAlarm(alarmCard.alarmIndex, -5)
                    }
                    Label {
                        text: alarmCard.parsed.time.slice(3, 5)
                        font.pixelSize: panel.compact ? 18 : 20
                        font.weight: 680
                        horizontalAlignment: Text.AlignHCenter
                        Layout.preferredWidth: 26
                    }
                    IconBtn {
                        symbol: "add"
                        title: I18n.t("Aumentar minuto")
                        iconSize: 17
                        implicitWidth: 28
                        implicitHeight: 28
                        onClicked: if (panel.timekeeper) panel.timekeeper.shiftAlarm(alarmCard.alarmIndex, 5)
                    }
                }

                RowLayout {
                    width: parent.width
                    spacing: 4
                    Repeater {
                        model: 7
                        delegate: DayChip {
                            required property int index
                            Layout.fillWidth: true
                            Layout.preferredWidth: 30
                            dayIndex: index
                            chosen: alarmCard.parsed.days[index]
                            onClicked: if (panel.timekeeper) panel.timekeeper.toggleAlarmDay(alarmCard.alarmIndex, index)
                        }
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
                objectName: "time-back"
                symbol: "arrow_back"
                title: I18n.t("Voltar")
                onClicked: panel.back()
            }

            Glyph {
                text: "timer"
                font.pixelSize: 20
                color: panel.accent
            }

            Label {
                Layout.fillWidth: true
                text: I18n.t("Temporizadores")
                font.pixelSize: skin.material ? 18 : 16
                font.weight: 660
            }

            IconBtn {
                id: closeButton
                objectName: "time-close"
                symbol: "close"
                title: I18n.t("Fechar")
                visible: !!panel.tools && typeof panel.tools.dismiss === "function"
                flat: !skin.material && !skin.ubuntu
                onClicked: if (panel.tools && typeof panel.tools.dismiss === "function") panel.tools.dismiss()
            }
        }

        Rectangle {
            id: ringingBanner
            visible: !!panel.timekeeper && panel.tk.ringing
            Layout.fillWidth: true
            implicitHeight: ringCol.implicitHeight + 20
            radius: Math.min(18, panel.corner)
            color: Qt.alpha(panel.accent, .14)
            border.width: 1
            border.color: Qt.alpha(panel.accent, .48)

            RowLayout {
                id: ringCol
                x: 12
                y: 10
                width: parent.width - 24
                spacing: 10

                Glyph {
                    text: "notifications_active"
                    font.pixelSize: 22
                    color: panel.accent
                }

                Column {
                    Layout.fillWidth: true
                    spacing: 1
                    Label {
                        width: parent.width
                        text: panel.tk.lastAlertTitle || I18n.t("Alerta")
                        font.weight: 660
                    }
                    Label {
                        visible: !!text
                        width: parent.width
                        text: panel.tk.lastAlertBody
                        font.pixelSize: panel.smallSize
                        font.weight: 460
                        color: panel.soft
                        wrapMode: Text.WordWrap
                        maximumLineCount: 3
                        elide: Text.ElideNone
                    }
                }

                ActionButton {
                    id: silenceButton
                    symbol: "notifications_off"
                    text: I18n.t("Silenciar")
                    compactButton: true
                    onClicked: panel.silenceAlert()
                }
            }
        }

        Grid {
            id: tabsGrid
            Layout.fillWidth: true
            columns: panel.compact ? 2 : 4
            spacing: 6
            Repeater {
                id: tabRepeater
                model: panel.tabs
                delegate: TabBtn {
                    required property var modelData
                    required property int index
                    width: Math.max(0, (tabsGrid.width - tabsGrid.spacing * (tabsGrid.columns - 1)) / tabsGrid.columns)
                    height: 42
                    symbol: modelData.symbol
                    title: modelData.title
                    tabIndex: index
                }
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
                    visible: !panel.timekeeper
                    symbol: "timer"
                    headline: I18n.t("Temporizadores indisponíveis")
                    detail: I18n.t("O relógio local da shell ainda não está pronto.")
                }

                // --- Cronômetro ---------------------------------------------
                Column {
                    id: stopwatchSection
                    visible: !!panel.timekeeper && panel.tab === 0
                    width: parent ? parent.width : 0
                    spacing: 10

                    Rectangle {
                        width: parent.width
                        implicitHeight: swCol.implicitHeight + 28
                        radius: Math.min(20, panel.corner)
                        color: panel.cardBg
                        border.width: panel.material ? 0 : 1
                        border.color: panel.borderLine

                        Column {
                            id: swCol
                            x: 14
                            y: 14
                            width: parent.width - 28
                            spacing: 8

                            Label {
                                width: parent.width
                                text: panel.stopwatchStatus
                                font.pixelSize: panel.smallSize
                                font.weight: 560
                                color: panel.soft
                            }
                            Label {
                                width: parent.width
                                text: panel.tk.stopwatchDisplay
                                horizontalAlignment: Text.AlignHCenter
                                font.pixelSize: panel.displaySize
                                font.weight: 700
                                fontSizeMode: Text.HorizontalFit
                                minimumPixelSize: 24
                            }
                            RowLayout {
                                width: parent.width
                                spacing: 8
                                ActionButton {
                                    objectName: "time-stopwatch-toggle"
                                    Layout.fillWidth: true
                                    symbol: panel.tk.stopwatchRunning ? "pause" : "play_arrow"
                                    text: panel.tk.stopwatchRunning ? I18n.t("Pausar") : I18n.t("Iniciar")
                                    filled: true
                                    onClicked: if (panel.timekeeper) panel.timekeeper.toggleStopwatch()
                                }
                                ActionButton {
                                    objectName: "time-stopwatch-lap"
                                    Layout.fillWidth: true
                                    symbol: "add"
                                    text: I18n.t("Volta")
                                    enabled: panel.tk.canLap
                                    onClicked: if (panel.timekeeper) panel.timekeeper.lapStopwatch()
                                }
                                ActionButton {
                                    objectName: "time-stopwatch-reset"
                                    Layout.fillWidth: true
                                    symbol: "restart_alt"
                                    text: I18n.t("Zerar")
                                    enabled: panel.tk.stopwatchCanReset
                                    onClicked: if (panel.timekeeper) panel.timekeeper.resetStopwatch()
                                }
                            }
                        }
                    }

                    SectionTitle {
                        width: parent.width
                        symbol: "history"
                        title: I18n.t("Voltas")
                        count: panel.tk.stopwatchLaps.length
                    }

                    EmptyNote {
                        visible: panel.tk.stopwatchLaps.length === 0
                        symbol: "history"
                        headline: I18n.t("Nenhuma volta ainda")
                        detail: I18n.t("Toque em Volta enquanto o cronômetro estiver rodando.")
                    }

                    Repeater {
                        model: panel.stopwatchLapsNewestFirst()
                        delegate: Rectangle {
                            id: lapRow
                            required property var modelData
                            required property int index
                            readonly property int lapNumber: panel.tk.stopwatchLaps.length - index
                            width: parent ? parent.width : 0
                            height: 46
                            radius: Math.min(14, panel.corner)
                            color: panel.cardBg
                            border.width: panel.material ? 0 : 1
                            border.color: panel.borderLine

                            RowLayout {
                                anchors.fill: parent
                                anchors.leftMargin: 12
                                anchors.rightMargin: 12
                                spacing: 8

                                Glyph {
                                    text: "history"
                                    font.pixelSize: 17
                                    color: panel.soft
                                }
                                Label {
                                    Layout.fillWidth: true
                                    text: I18n.t("Volta %1", [lapRow.lapNumber])
                                    font.weight: 600
                                }
                                Label {
                                    text: Rules.formatElapsed(lapRow.modelData.split)
                                    font.weight: 640
                                    color: panel.ink
                                }
                                Label {
                                    text: Rules.formatElapsed(lapRow.modelData.total)
                                    font.pixelSize: panel.smallSize
                                    font.weight: 480
                                    color: panel.soft
                                    horizontalAlignment: Text.AlignRight
                                    Layout.preferredWidth: 64
                                }
                            }
                        }
                    }
                }

                // --- Contagem regressiva ------------------------------------
                Column {
                    id: countdownSection
                    visible: !!panel.timekeeper && panel.tab === 1
                    width: parent ? parent.width : 0
                    spacing: 10

                    Rectangle {
                        width: parent.width
                        implicitHeight: cdCol.implicitHeight + 28
                        radius: Math.min(20, panel.corner)
                        color: panel.cardBg
                        border.width: panel.material ? 0 : 1
                        border.color: panel.borderLine

                        Column {
                            id: cdCol
                            x: 14
                            y: 14
                            width: parent.width - 28
                            spacing: 10

                            RowLayout {
                                width: parent.width
                                spacing: 8
                                Glyph {
                                    text: "hourglass_top"
                                    font.pixelSize: 18
                                    color: panel.accent
                                }
                                Label {
                                    Layout.fillWidth: true
                                    text: panel.countdownStatus
                                    font.weight: 560
                                    color: panel.soft
                                }
                                Label {
                                    text: I18n.t("%1 min", [panel.tk.countdownMinutes])
                                    font.weight: 560
                                    color: panel.soft
                                }
                            }
                            Label {
                                width: parent.width
                                text: panel.tk.countdownDisplay
                                horizontalAlignment: Text.AlignHCenter
                                font.pixelSize: panel.displaySize
                                font.weight: 700
                                color: panel.tk.countdownDone ? panel.accent : panel.ink
                                fontSizeMode: Text.HorizontalFit
                                minimumPixelSize: 24
                            }
                            Rectangle {
                                width: parent.width
                                height: 8
                                radius: height / 2
                                color: panel.trackBg
                                Rectangle {
                                    height: parent.height
                                    width: parent.width * panel.tk.countdownFraction
                                    radius: height / 2
                                    color: panel.accent
                                }
                            }
                            RowLayout {
                                width: parent.width
                                spacing: 8
                                ActionButton {
                                    objectName: "time-countdown-toggle"
                                    Layout.fillWidth: true
                                    symbol: panel.tk.countdownRunning ? "pause" : "play_arrow"
                                    text: panel.tk.countdownRunning ? I18n.t("Pausar") :
                                        panel.tk.countdownDone ? I18n.t("Reiniciar") : I18n.t("Iniciar")
                                    filled: true
                                    onClicked: if (panel.timekeeper) panel.timekeeper.toggleCountdown()
                                }
                                ActionButton {
                                    objectName: "time-countdown-reset"
                                    Layout.fillWidth: true
                                    symbol: "restart_alt"
                                    text: I18n.t("Zerar")
                                    enabled: panel.tk.countdownCanReset
                                    onClicked: if (panel.timekeeper) panel.timekeeper.resetCountdown()
                                }
                            }
                        }
                    }

                    Rectangle {
                        width: parent.width
                        implicitHeight: durationCol.implicitHeight + 24
                        radius: Math.min(18, panel.corner)
                        color: panel.cardBg
                        border.width: panel.material ? 0 : 1
                        border.color: panel.borderLine

                        Column {
                            id: durationCol
                            x: 14
                            y: 12
                            width: parent.width - 28
                            spacing: 10

                            RowLayout {
                                width: parent.width
                                spacing: 8
                                Label {
                                    Layout.fillWidth: true
                                    text: I18n.t("Duração")
                                    font.weight: 600
                                }
                                IconBtn {
                                    objectName: "time-countdown-less"
                                    symbol: "remove"
                                    title: I18n.t("Diminuir duração")
                                    enabled: !panel.tk.countdownRunning && panel.tk.countdownMinutes > 1
                                    onClicked: if (panel.timekeeper) panel.timekeeper.adjustCountdown(-1)
                                }
                                Label {
                                    text: I18n.t("%1 min", [panel.tk.countdownMinutes])
                                    font.pixelSize: panel.bodySize
                                    font.weight: 680
                                    horizontalAlignment: Text.AlignHCenter
                                    Layout.preferredWidth: 62
                                }
                                IconBtn {
                                    objectName: "time-countdown-more"
                                    symbol: "add"
                                    title: I18n.t("Aumentar duração")
                                    enabled: !panel.tk.countdownRunning && panel.tk.countdownMinutes < 600
                                    onClicked: if (panel.timekeeper) panel.timekeeper.adjustCountdown(1)
                                }
                            }

                            RowLayout {
                                width: parent.width
                                spacing: 6
                                Repeater {
                                    model: [1, 5, 10, 15]
                                    delegate: ActionButton {
                                        required property int modelData
                                        Layout.fillWidth: true
                                        compactButton: true
                                        symbol: ""
                                        text: I18n.t("%1 min", [modelData])
                                        filled: panel.tk.countdownMinutes === modelData && !panel.tk.countdownRunning
                                        enabled: !panel.tk.countdownRunning
                                        onClicked: if (panel.timekeeper) panel.timekeeper.setCountdownMinutes(modelData)
                                    }
                                }
                            }
                        }
                    }
                }

                // --- Pomodoro ------------------------------------------------
                Column {
                    id: pomodoroSection
                    visible: !!panel.timekeeper && panel.tab === 2
                    width: parent ? parent.width : 0
                    spacing: 10

                    Rectangle {
                        width: parent.width
                        implicitHeight: pomoCol.implicitHeight + 28
                        radius: Math.min(20, panel.corner)
                        color: panel.cardBg
                        border.width: panel.material ? 0 : 1
                        border.color: panel.borderLine

                        Column {
                            id: pomoCol
                            x: 14
                            y: 14
                            width: parent.width - 28
                            spacing: 10

                            RowLayout {
                                width: parent.width
                                spacing: 10

                                Rectangle {
                                    Layout.preferredWidth: 34
                                    Layout.preferredHeight: 34
                                    radius: 17
                                    color: Qt.alpha(panel.accent, .16)
                                    Glyph {
                                        anchors.centerIn: parent
                                        text: panel.pomodoroPhaseGlyph
                                        font.pixelSize: 19
                                        color: panel.accent
                                    }
                                }
                                Column {
                                    Layout.fillWidth: true
                                    spacing: 0
                                    Label {
                                        width: parent.width
                                        text: panel.pomodoroPhaseName
                                        font.pixelSize: panel.bodySize
                                        font.weight: 660
                                    }
                                    Label {
                                        width: parent.width
                                        text: panel.pomodoroHint
                                        font.pixelSize: panel.smallSize
                                        font.weight: 460
                                        color: panel.soft
                                    }
                                }
                                Label {
                                    text: panel.pomodoroStatus
                                    font.pixelSize: panel.smallSize
                                    font.weight: 540
                                    color: panel.soft
                                }
                            }
                            Label {
                                width: parent.width
                                text: panel.tk.pomodoroDisplay
                                horizontalAlignment: Text.AlignHCenter
                                font.pixelSize: panel.displaySize
                                font.weight: 700
                                fontSizeMode: Text.HorizontalFit
                                minimumPixelSize: 24
                            }
                            Rectangle {
                                width: parent.width
                                height: 8
                                radius: height / 2
                                color: panel.trackBg
                                Rectangle {
                                    height: parent.height
                                    width: parent.width * panel.tk.pomodoroFraction
                                    radius: height / 2
                                    color: panel.accent
                                }
                            }
                            RowLayout {
                                width: parent.width
                                spacing: 6
                                Repeater {
                                    model: 4
                                    delegate: Rectangle {
                                        required property int index
                                        Layout.fillWidth: true
                                        Layout.preferredHeight: 6
                                        radius: 3
                                        color: index < panel.tk.pomodoroDoneSessions ? panel.accent : panel.trackBg
                                    }
                                }
                            }
                            Label {
                                width: parent.width
                                text: I18n.t("%1 de %2 focos", [panel.tk.pomodoroDoneSessions, 4])
                                font.pixelSize: panel.smallSize
                                font.weight: 480
                                color: panel.soft
                            }
                            RowLayout {
                                width: parent.width
                                spacing: 8
                                ActionButton {
                                    objectName: "time-pomodoro-toggle"
                                    Layout.fillWidth: true
                                    symbol: panel.tk.pomodoroRunning ? "pause" : "play_arrow"
                                    text: panel.tk.pomodoroRunning ? I18n.t("Pausar") : I18n.t("Iniciar")
                                    filled: true
                                    onClicked: if (panel.timekeeper) panel.timekeeper.togglePomodoro()
                                }
                                ActionButton {
                                    objectName: "time-pomodoro-skip"
                                    Layout.fillWidth: true
                                    symbol: "skip_next"
                                    text: I18n.t("Pular")
                                    onClicked: if (panel.timekeeper) panel.timekeeper.skipPomodoro()
                                }
                                ActionButton {
                                    objectName: "time-pomodoro-reset"
                                    Layout.fillWidth: true
                                    symbol: "restart_alt"
                                    text: I18n.t("Reiniciar")
                                    onClicked: if (panel.timekeeper) panel.timekeeper.resetPomodoro()
                                }
                            }
                        }
                    }

                    Rectangle {
                        width: parent.width
                        implicitHeight: pomoInfoRow.implicitHeight + 22
                        radius: Math.min(18, panel.corner)
                        color: panel.cardBg
                        border.width: panel.material ? 0 : 1
                        border.color: panel.borderLine

                        RowLayout {
                            id: pomoInfoRow
                            x: 14
                            y: 10
                            width: parent.width - 28
                            spacing: 8
                            Glyph {
                                text: "tune"
                                font.pixelSize: 17
                                color: panel.soft
                            }
                            Label {
                                Layout.fillWidth: true
                                text: I18n.t("Foco %1 min · Pausa %2 min · Pausa longa %3 min",
                                    [panel.tk.focusMinutes, panel.tk.breakMinutes, panel.tk.longBreakMinutes])
                                font.pixelSize: panel.smallSize
                                font.weight: 480
                                color: panel.soft
                                wrapMode: Text.WordWrap
                                maximumLineCount: 2
                                elide: Text.ElideNone
                            }
                        }
                    }
                }

                // --- Alarmes ------------------------------------------------
                Column {
                    id: alarmSection
                    visible: !!panel.timekeeper && panel.tab === 3
                    width: parent ? parent.width : 0
                    spacing: 10

                    Rectangle {
                        width: parent.width
                        implicitHeight: nextRow.implicitHeight + 20
                        radius: Math.min(16, panel.corner)
                        color: panel.cardBg
                        border.width: panel.material ? 0 : 1
                        border.color: panel.borderLine

                        RowLayout {
                            id: nextRow
                            x: 12
                            y: 10
                            width: parent.width - 24
                            spacing: 8
                            Glyph {
                                text: "notifications_active"
                                font.pixelSize: 18
                                color: panel.tk.alarms.length > 0 ? panel.accent : panel.soft
                            }
                            Label {
                                Layout.fillWidth: true
                                text: panel.nextAlarmLabel()
                                font.pixelSize: panel.smallSize
                                font.weight: 500
                                wrapMode: Text.WordWrap
                                maximumLineCount: 2
                                elide: Text.ElideNone
                            }
                        }
                    }

                    Rectangle {
                        visible: panel.tk.alarmWriteFailed
                        width: parent.width
                        implicitHeight: saveWarnRow.implicitHeight + 18
                        radius: Math.min(16, panel.corner)
                        color: Qt.alpha(skin.error, .13)
                        border.width: 1
                        border.color: Qt.alpha(skin.error, .42)

                        RowLayout {
                            id: saveWarnRow
                            x: 12
                            y: 9
                            width: parent.width - 24
                            spacing: 8
                            Glyph {
                                text: "error_outline"
                                font.pixelSize: 17
                                color: skin.error
                            }
                            Label {
                                Layout.fillWidth: true
                                text: I18n.t("Não foi possível salvar os alarmes nos ajustes. Eles valem só nesta sessão.")
                                font.pixelSize: panel.smallSize
                                font.weight: 500
                                wrapMode: Text.WordWrap
                                maximumLineCount: 3
                                elide: Text.ElideNone
                            }
                        }
                    }

                    RowLayout {
                        width: parent.width
                        spacing: 8
                        SectionTitle {
                            Layout.fillWidth: true
                            symbol: "notifications_active"
                            title: I18n.t("Alarmes")
                            count: panel.tk.alarms.length
                        }
                        ActionButton {
                            id: addAlarmButton
                            objectName: "time-alarm-add"
                            symbol: "add"
                            text: I18n.t("Adicionar alarme")
                            compactButton: true
                            enabled: panel.tk.alarms.length < panel.tk.alarmLimit
                            onClicked: panel.addAlarm()
                        }
                    }

                    Label {
                        visible: panel.tk.alarms.length >= panel.tk.alarmLimit
                        width: parent.width
                        text: I18n.t("Limite de %1 alarmes atingido.", [panel.tk.alarmLimit])
                        font.pixelSize: panel.smallSize
                        font.weight: 480
                        color: panel.soft
                    }

                    Label {
                        width: parent.width
                        text: I18n.t("Alarmes semanais locais, enquanto a shell estiver aberta.")
                        font.pixelSize: panel.smallSize
                        font.weight: 460
                        color: panel.soft
                        wrapMode: Text.WordWrap
                        maximumLineCount: 2
                        elide: Text.ElideNone
                    }

                    EmptyNote {
                        visible: panel.tk.alarms.length === 0
                        symbol: "notifications_none"
                        headline: I18n.t("Nenhum alarme")
                        detail: I18n.t("Adicione um alarme semanal para tocar enquanto a shell estiver aberta.")
                    }

                    Repeater {
                        model: panel.tk.alarms
                        delegate: AlarmRow {
                            required property string modelData
                            required property int index
                            alarmText: modelData
                            alarmIndex: index
                        }
                    }
                }
            }
        }
    }
}
