pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Controls as Controls
import Quickshell
import Quickshell.Io

// GitHub public-events widget for the wall. Preferred sizes come from
// wall.prefs.setup.forgeTile: "wide" (540x180) or "compact" (300x210); the
// layout also adapts to its own width/height. "off" disables the widget.
//
// Privacy contract: no request is ever started automatically (no Timer, no
// onCompleted/onAccountChanged fetch). Only an explicit activation of the
// "Atualizar" / "Tentar de novo" button sends one line {"account": ...} to
// python3 -B forge_activity.py through stdin. The backend re-checks the
// session gate before any network access and returns only a sample of at most
// 100 public events (UTC days, counts, total, partial), never repositories or
// titles. Losing permission stops the process and discards the response; a
// response from an older request or account is ignored.
Item {
    id: tile
    required property var wall

    // Preferred sizes for the desktop registry (wide 540x180, compact 300x210).
    readonly property int wideWidth: 540
    readonly property int wideHeight: 180
    readonly property int compactWidth: 300
    readonly property int compactHeight: 210
    implicitWidth: mode === "compact" ? compactWidth : wideWidth
    implicitHeight: mode === "compact" ? compactHeight : wideHeight

    readonly property var theme: wall ? wall.theme : null
    readonly property var host: wall ? wall.host || null : null
    readonly property var tools: host ? host.tools || null : null
    readonly property var guard: host ? host.guard || null : null
    readonly property var setup: wall && wall.prefs ? wall.prefs.setup || null : null
    readonly property color inkColor: wall ? wall.textColor : "#ffffff"
    readonly property color faintInk: theme && theme.faint !== undefined ? theme.faint : Qt.alpha(inkColor, 0.74)
    readonly property color toneColor: theme ? theme.accent : "#c1bfff"
    readonly property color errorColor: theme && theme.error !== undefined ? theme.error : toneColor
    readonly property bool motion: !!(wall && wall.prefs && wall.prefs.motion && !wall.editing)

    readonly property string account: setup && typeof setup.forgeAccount === "string" ? setup.forgeAccount : ""
    readonly property string mode: setup && typeof setup.forgeTile === "string" ? setup.forgeTile : "off"
    readonly property bool accountValid: validAccount(account)
    readonly property bool compact: width > 0 && height > width * 0.55

    // Active only in an authenticated desktop session, unlocked, not being
    // edited or recorded, and never in a lock preview, editor preview or lab.
    readonly property bool permitted: !!tools && tools.services?.desktop === true &&
        guard !== null && guard.locked === false && guard.secure === false &&
        tools.recording !== true && wall.editing !== true && host.profiles?.writing !== true &&
        tools.page !== "lock-preview" &&
        host.editorVisible !== true && host.expanded !== true &&
        host.compositor?.role !== "lab" &&
        Quickshell.env("MAFU_NESTED") !== "1" && !Quickshell.env("WAYLAND_SOCKET") &&
        (mode === "wide" || mode === "compact")

    property string phase: "idle"          // idle | loading | ok | error
    property var days: []                  // [{date:"YYYY-MM-DD", count:int}] UTC
    property int total: 0
    property bool partial: false
    property string failure: ""            // fixed backend reason code
    property string shownAccount: ""       // account that produced days/total
    property int serial: 0                 // invalidates stale responses
    property string requestAccount: ""
    readonly property bool busy: phase === "loading"

    readonly property bool canRefresh: permitted && accountValid && !busy && !worker.running
    readonly property string actionLabel: busy ? copy("Atualizando…")
        : phase === "error" ? copy("Tentar de novo") : copy("Atualizar")
    readonly property string actionGlyph: busy ? "sync" : "refresh"

    readonly property string accountLabel: account.length ? "@" + account : "—"
    readonly property string queryText: copy("Eventos públicos de @%1 · amostra da API (até 100), não o total do perfil.",
        [accountValid ? account : "—"])
    readonly property string statusLine: {
        if (phase === "loading") return copy("Atualizando…")
        if (phase === "error") return failureText(failure)
        if (phase === "idle" && !accountValid) return copy("Defina o usuário público nos ajustes.")
        if (phase === "idle" && !permitted) return I18n.t("Consulta disponível na sessão.")
        if (phase === "idle") return I18n.t("Atualize para carregar a atividade.")
        return ""
    }
    readonly property string sampleLine: copy("Amostra da API: até 100 eventos.") +
        (partial ? " · " + copy("Amostra parcial.") : "")
    readonly property string totalLabel: copy("eventos públicos (amostra)")
    readonly property string accessibleName: "GitHub · " + (phase === "ok"
        ? "@" + shownAccount + " · " + I18n.number(total, 0) + " " + totalLabel
        : queryText)

    function copy(key, args) { return I18n.t(key || "", args) }

    function validAccount(value) {
        return typeof value === "string" && value.length >= 1 && value.length <= 39 &&
            /^[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*$/.test(value)
    }
    function validDayKey(value) {
        if (typeof value !== "string") return false
        const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(value)
        if (!match) return false
        const month = Number(match[2]), day = Number(match[3])
        return month >= 1 && month <= 12 && day >= 1 && day <= 31
    }
    function pad2(value) { return value < 10 ? "0" + value : String(value) }
    function todayUtcKey() {
        const now = wall && wall.now instanceof Date ? wall.now : new Date()
        return now.getUTCFullYear() + "-" + pad2(now.getUTCMonth() + 1) + "-" + pad2(now.getUTCDate())
    }
    function failureText(reason) {
        switch (reason) {
        case "invalid":
        case "usage": return copy("Defina o usuário público nos ajustes.")
        default: return copy("Não foi possível consultar o GitHub.")
        }
    }
    function dayTooltip(day) {
        if (!day) return ""
        return day.date + " · " + I18n.n(day.count, "%1 evento público", "%1 eventos públicos")
    }

    // 14-day UTC window ending on the newest day in the sample (or today UTC
    // when the sample is empty). The total still reflects the whole sample.
    readonly property var heatDays: {
        const counts = {}
        let latest = ""
        const list = days || []
        for (let i = 0; i < list.length; ++i) {
            const item = list[i]
            if (!item || !validDayKey(item.date) || !Number.isInteger(item.count)) continue
            counts[item.date] = item.count
            if (item.date > latest) latest = item.date
        }
        if (!latest) latest = todayUtcKey()
        const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(latest)
        const end = match ? Date.UTC(Number(match[1]), Number(match[2]) - 1, Number(match[3])) : Date.now()
        const out = []
        let peak = 0
        for (let offset = 13; offset >= 0; --offset) {
            const moment = new Date(end - offset * 86400000)
            const key = moment.getUTCFullYear() + "-" + pad2(moment.getUTCMonth() + 1) + "-" + pad2(moment.getUTCDate())
            const count = counts[key] || 0
            if (count > peak) peak = count
            out.push({ date: key, count: count })
        }
        return out.map(entry => ({ date: entry.date, count: entry.count, level: peak > 0 ? entry.count / peak : 0 }))
    }

    function reset() {
        phase = "idle"
        days = []
        total = 0
        partial = false
        failure = ""
        shownAccount = ""
        requestAccount = ""
    }
    function cancel() {
        serial += 1
        if (worker.running) worker.running = false
        reset()
    }
    // Single explicit entry point: the widget's own button. Nothing calls it
    // on completion, on a timer or when the account or permission changes.
    function refresh() {
        if (!canRefresh) return
        serial += 1
        worker.requestSerial = serial
        worker.requestAccount = account
        requestAccount = account
        days = []
        total = 0
        partial = false
        shownAccount = ""
        failure = ""
        phase = "loading"
        worker.running = true
    }
    function fail(reason) {
        failure = typeof reason === "string" && reason.length ? reason : "error"
        days = []
        total = 0
        partial = false
        shownAccount = ""
        phase = "error"
    }
    function accept(data) {
        if (!data || typeof data !== "object" || Array.isArray(data) || data.ok !== true ||
                !Array.isArray(data.days) || data.days.length > 366 || typeof data.partial !== "boolean") {
            fail("protocol")
            return
        }
        const clean = []
        let sum = 0
        for (const item of data.days) {
            if (!item || typeof item !== "object" || Array.isArray(item) ||
                    !validDayKey(item.date) || !Number.isInteger(item.count) ||
                    item.count < 0 || item.count > 100) {
                fail("protocol")
                return
            }
            clean.push({ date: item.date, count: item.count })
            sum += item.count
        }
        if (sum > 100) {
            fail("protocol")
            return
        }
        days = clean
        total = sum
        partial = data.partial
        shownAccount = worker.requestAccount
        failure = ""
        phase = "ok"
    }
    function finish(code, exitStatus) {
        let data = null
        try { data = JSON.parse(response.text || "") } catch (_) { data = null }
        if (data && typeof data === "object" && !Array.isArray(data) && data.ok === false) {
            fail(data.reason)
            return
        }
        if (code !== 0 || exitStatus) {
            fail("error")
            return
        }
        if (!data || typeof data !== "object" || Array.isArray(data) || data.ok !== true) {
            fail("protocol")
            return
        }
        accept(data)
    }

    onAccountChanged: cancel()
    onPermittedChanged: if (!permitted) cancel()
    Component.onDestruction: {
        serial += 1
        if (worker.running) worker.running = false
    }

    // Fixed child process; -B keeps the backend from writing bytecode. One
    // JSON line goes to stdin and exactly one JSON line is read from stdout.
    Process {
        id: worker
        command: [(Quickshell.env("ANANTA_PYTHON") || "python3"), "-B", Quickshell.shellPath("forge_activity.py")]
        stdinEnabled: true
        property int requestSerial: 0
        property string requestAccount: ""
        stdout: StdioCollector { id: response; waitForEnd: true }
        stderr: StdioCollector {}
        onStarted: worker.write(JSON.stringify({ account: worker.requestAccount }) + "\n")
        onExited: (code, exitStatus) => {
            // Obsolete: another request, account or permission generation.
            if (worker.requestSerial !== tile.serial) return
            if (!tile.permitted || worker.requestAccount !== tile.account) return
            tile.finish(code, exitStatus)
        }
    }

    // ---- geometry (wide 540x180 / compact 300x210) -------------------------
    readonly property real pad: compact ? 16 : 20
    readonly property real chipSize: compact ? 36 : 42
    readonly property real headerTextX: pad + chipSize + (compact ? 10 : 12)
    readonly property real headerTextW: Math.max(1, buttonX - headerTextX - 8)
    readonly property real buttonW: compact ? 108 : 120
    readonly property real buttonH: compact ? 30 : 32
    readonly property real buttonX: width - pad - buttonW
    readonly property real descY: compact ? 58 : 70
    readonly property real descH: compact ? 30 : 32
    readonly property real descW: compact ? Math.max(1, width - 2 * pad) : 236
    readonly property real statusY: compact ? 92 : 104
    readonly property real statusH: compact ? 28 : 30
    readonly property real heatCell: compact ? 22 : 30
    readonly property real heatSpacing: compact ? 5 : 6
    readonly property int heatColumns: 7
    readonly property int heatRows: 2
    readonly property real heatGridW: heatColumns * heatCell + (heatColumns - 1) * heatSpacing
    readonly property real heatGridH: heatRows * heatCell + (heatRows - 1) * heatSpacing
    readonly property real heatGridX: compact ? (width - heatGridW) / 2 : width - pad - heatGridW
    readonly property real heatGridY: compact ? 126 : 66
    readonly property real heatFooterY: compact ? 179 : 144

    component Copy: Text {
        property int size: 13
        property int weight: 560
        property real tracking: 0
        property bool tabular: false
        font.family: tile.theme ? tile.theme.family : "Noto Sans"
        font.pixelSize: size
        font.weight: weight
        font.variableAxes: ({ "wght": weight })
        font.letterSpacing: tracking
        font.features: tabular ? ({ "tnum": 1 }) : ({})
        textFormat: Text.PlainText
        verticalAlignment: Text.AlignVCenter
        maximumLineCount: 1
        elide: Text.ElideRight
        color: tile.inkColor
        Accessible.ignored: true
    }

    component Glyph: Text {
        property int size: 16
        font.family: tile.theme ? tile.theme.symbolFamily : "Noto Sans"
        font.pixelSize: size
        font.features: ({ "liga": 1 })
        color: tile.toneColor
        horizontalAlignment: Text.AlignHCenter
        verticalAlignment: Text.AlignVCenter
        textFormat: Text.PlainText
        Accessible.ignored: true
    }

    component ActionButton: Rectangle {
        id: action
        width: tile.buttonW
        height: tile.buttonH
        radius: height / 2
        readonly property bool ready: tile.canRefresh
        color: !ready ? Qt.alpha(tile.toneColor, 0.14)
            : pointer.pressed ? Qt.darker(tile.toneColor, 1.14)
            : pointer.containsMouse ? Qt.lighter(tile.toneColor, 1.08)
            : tile.toneColor
        border.width: ready ? 0 : 1
        border.color: Qt.alpha(tile.toneColor, 0.26)
        opacity: ready ? 1 : (tile.busy ? 0.82 : 0.6)
        activeFocusOnTab: ready
        Accessible.role: Accessible.Button
        Accessible.name: tile.actionLabel
        Accessible.focusable: true
        Accessible.onPressAction: if (ready) tile.refresh()
        Keys.onReturnPressed: if (ready) tile.refresh()
        Keys.onEnterPressed: if (ready) tile.refresh()
        Keys.onSpacePressed: if (ready) tile.refresh()
        Behavior on color {
            enabled: tile.motion
            ColorAnimation { duration: 120; easing.type: Easing.OutCubic }
        }
        Row {
            anchors.centerIn: parent
            height: 18
            spacing: 6
            Glyph {
                height: parent.height
                size: tile.compact ? 14 : 15
                text: tile.actionGlyph
                color: action.ready ? tile.theme.accentText : tile.faintInk
            }
            Copy {
                height: parent.height
                size: tile.compact ? 12 : 12.5
                weight: 630
                text: tile.actionLabel
                color: action.ready ? tile.theme.accentText : tile.faintInk
            }
        }
        Rectangle {
            anchors.fill: parent
            radius: action.radius
            color: "transparent"
            border.width: 2
            border.color: tile.toneColor
            visible: action.activeFocus && action.ready
            z: 2
        }
        MouseArea {
            id: pointer
            anchors.fill: parent
            hoverEnabled: true
            enabled: action.ready
            cursorShape: action.ready ? Qt.PointingHandCursor : Qt.ArrowCursor
            acceptedButtons: Qt.LeftButton
            onClicked: {
                action.forceActiveFocus(Qt.MouseFocusReason)
                tile.refresh()
            }
        }
    }

    Rectangle {
        id: card
        anchors.fill: parent
        radius: Math.min(30, tile.theme ? tile.theme.curve : 22)
        color: wall ? wall.surface : "transparent"
        border.width: 1
        border.color: Qt.alpha(tile.theme ? tile.theme.ink : tile.inkColor, 0.07)
        antialiasing: true
    }

    Rectangle {
        x: tile.pad
        y: tile.pad
        width: tile.chipSize
        height: width
        radius: Math.round(width * 0.32)
        color: Qt.alpha(tile.toneColor, 0.16)
        Glyph {
            anchors.centerIn: parent
            size: tile.compact ? 19 : 22
            text: "public"
        }
    }

    Copy {
        x: tile.headerTextX
        y: tile.pad + (tile.compact ? 1 : 3)
        width: tile.headerTextW
        height: 16
        size: tile.compact ? 12 : 13
        weight: 630
        tracking: 0.7
        text: "GitHub"
        font.capitalization: Font.AllUppercase
        opacity: 0.88
    }

    Copy {
        x: tile.headerTextX
        y: tile.pad + (tile.compact ? 17 : 21)
        width: tile.headerTextW
        height: 18
        size: tile.compact ? 12.5 : 13.5
        weight: 620
        text: tile.accountLabel
        color: tile.accountValid ? tile.toneColor : tile.faintInk
    }

    ActionButton {
        id: actionButton
        objectName: "forge-action"
        x: tile.buttonX
        y: tile.pad
    }

    Copy {
        x: tile.pad
        y: tile.descY
        width: tile.descW
        height: tile.descH
        size: tile.compact ? 11 : 11.5
        weight: 520
        text: I18n.t("Eventos públicos · 14 dias em UTC")
        color: tile.faintInk
        wrapMode: Text.WordWrap
        maximumLineCount: 2
        elide: Text.ElideRight
        verticalAlignment: Text.AlignTop
    }

    Copy {
        visible: tile.statusLine.length > 0
        x: tile.pad
        y: tile.statusY
        width: tile.phase === "error" ? (tile.compact ? Math.max(1, tile.width - 2 * tile.pad) : 238)
            : (tile.compact ? Math.max(1, tile.width - 2 * tile.pad) : 232)
        height: tile.phase === "error" ? (tile.compact ? 54 : 50) : tile.statusH
        size: tile.phase === "error" ? 12.5 : 13
        weight: tile.phase === "error" ? 600 : 560
        text: tile.statusLine
        color: tile.phase === "error" ? tile.errorColor
            : tile.phase === "loading" ? tile.toneColor : tile.faintInk
        wrapMode: tile.phase === "error" ? Text.WordWrap : Text.NoWrap
        maximumLineCount: tile.phase === "error" ? 3 : 1
        elide: Text.ElideRight
        verticalAlignment: Text.AlignVCenter
    }

    Row {
        visible: tile.phase === "ok"
        x: tile.pad
        y: tile.compact ? 92 : 104
        height: tile.compact ? 30 : 36
        spacing: 8
        Copy {
            id: totalNumber
            height: parent.height
            size: tile.compact ? 30 : 34
            weight: 690
            tabular: true
            text: I18n.number(tile.total, 0)
            color: tile.toneColor
        }
        Copy {
            height: parent.height
            size: tile.compact ? 11 : 11.5
            weight: 540
            text: tile.totalLabel
            color: tile.faintInk
        }
    }

    Grid {
        id: heat
        visible: tile.phase !== "error"
        opacity: tile.phase==="ok" ? 1 : .45
        enabled:tile.phase==="ok"
        x: tile.heatGridX
        y: tile.heatGridY
        columns: tile.heatColumns
        rows: tile.heatRows
        columnSpacing: tile.heatSpacing
        rowSpacing: tile.heatSpacing
        Repeater {
            model: tile.heatDays
            delegate: Rectangle {
                id: cell
                required property var modelData
                width: tile.heatCell
                height: tile.heatCell
                radius: Math.max(4, Math.min(9, tile.heatCell * 0.28))
                color: cell.modelData.count > 0
                    ? Qt.alpha(tile.toneColor, 0.3 + 0.7 * cell.modelData.level)
                    : Qt.alpha(tile.inkColor, 0.09)
                border.width: 1
                border.color: cell.modelData.count > 0
                    ? Qt.alpha(tile.toneColor, 0.55)
                    : Qt.alpha(tile.inkColor, 0.07)
                MouseArea {
                    id: hover
                    anchors.fill: parent
                    hoverEnabled: true
                    acceptedButtons: Qt.NoButton
                }
                Controls.ToolTip.visible: hover.containsMouse
                Controls.ToolTip.delay: 120
                Controls.ToolTip.text: I18n.tooltip(tile.dayTooltip(cell.modelData))
            }
        }
    }

    Copy {
        visible: tile.phase !== "error"
        x: tile.pad
        y: tile.heatFooterY
        width: Math.max(1, tile.width - 2 * tile.pad)
        height: 14
        size: tile.compact ? 10 : 10.5
        weight: 520
        text: tile.sampleLine
        color: tile.partial ? tile.errorColor : tile.faintInk
    }

    Accessible.role: Accessible.Grouping
    Accessible.name: tile.accessibleName
}
