pragma ComponentBehavior: Bound

import QtQuick
import Quickshell
import "WellbeingRules.js" as Rules

// Bem-estar digital opt-in: agrega segundos por app/dia local na memória,
// sem ler títulos de janela, arquivos, rede ou hardware. O serviço só lê
// appId/fullscreen (ligados pelo pai) e, para pular pausas em reuniões,
// tools.privacy.microphone/sharing. A persistência é delegada ao pai via
// `persist(data)`; `saved` guarda a última cópia sanitizada.
Scope {
    id: service
    required property var tools

    // Entradas ligadas pelo pai: id do app ativo da janela em foco e tela cheia.
    property string appId: ""
    property bool fullscreen: false

    // Última cópia sanitizada: [{day, apps:[{id, seconds}]}].
    property var saved: []
    property var tracker: Rules.createState([], undefined)
    property real lastNow: Date.now()
    property bool paused: false
    property bool resetPending: false
    property bool writingSaved: false
    property var lastEvents: []
    property string lastAlertTitle: ""
    property string lastAlertBody: ""

    signal breakStarted()
    signal alert(string title, string body)
    signal persist(var data)

    readonly property var host: tools ? tools.host : null
    readonly property var prefs: tools ? tools.prefs : null
    readonly property var cfg: Rules.readConfig(prefs)
    readonly property bool desktop: tools?.services?.desktop === true
    readonly property bool configEnabled: !!(prefs && prefs.setup && prefs.setup.wellbeingEnabled === true)
    readonly property bool optedIn: desktop && configEnabled && cfg.enabled === true
    readonly property bool frozen: {
        const guard = host && host.guard ? host.guard : null
        if (guard && (guard.locked === true || guard.secure === true)) return true
        if (tools && tools.page === "lock-preview") return true
        if (tools && tools.recording === true) return true
        return false
    }
    readonly property bool active: optedIn && !frozen

    readonly property bool hideNames: cfg.hideNames === true
    readonly property int dailyLimitMinutes: cfg.dailyMinutes
    readonly property bool breaksEnabled: cfg.breaks === true
    readonly property bool remindersPaused: paused

    function durationText(value: real): string {
        const parts = Rules.durationParts(value)
        if (parts.hours > 0 && parts.minutes > 0) return I18n.t("%1 h %2 min", [parts.hours, parts.minutes])
        if (parts.hours > 0) return I18n.t("%1 h", [parts.hours])
        if (parts.minutes > 0) return I18n.t("%1 min", [parts.minutes])
        if (parts.seconds > 0) return I18n.t("%1 s", [parts.seconds])
        return I18n.t("%1 min", [0])
    }

    readonly property var summary: Rules.todaySummary(tracker, lastNow, cfg)
    readonly property int todaySeconds: summary.totalSeconds || 0
    readonly property var week: {
        const totals = summary.week || []
        let max = 0
        for (let i = 0; i < totals.length; ++i) {
            if (totals[i] && totals[i].seconds > max) max = totals[i].seconds
        }
        const today = summary.day || ""
        const out = []
        for (let i = 0; i < totals.length; ++i) {
            const row = totals[i] || {day: "", seconds: 0}
            out.push({
                day: row.day,
                seconds: row.seconds || 0,
                fraction: max > 0 ? (row.seconds || 0) / max : 0,
                isToday: row.day === today
            })
        }
        return out
    }
    readonly property int weekTotalSeconds: {
        let total = 0
        for (let i = 0; i < week.length; ++i) total += week[i].seconds || 0
        return total
    }
    readonly property var appUsage: {
        const list = summary.apps || []
        const hidden = cfg.hideNames === true
        const out = []
        for (let i = 0; i < list.length; ++i) {
            const app = list[i]
            const limit = app.limitMinutes || 0
            const limitSeconds = limit * 60
            out.push({
                id: hidden ? "" : app.id,
                label: hidden ? I18n.t("Aplicativo %1", [i + 1]) : app.id,
                seconds: app.seconds,
                limitMinutes: limit,
                fraction: limitSeconds > 0 ? Math.min(1, app.seconds / limitSeconds) : 0,
                overLimit: limitSeconds > 0 && app.seconds >= limitSeconds
            })
        }
        return out
    }
    readonly property real dailyFraction: dailyLimitMinutes > 0
        ? Math.min(1, todaySeconds / (dailyLimitMinutes * 60)) : 0
    readonly property bool dailyLimitReached: dailyLimitMinutes > 0 &&
        todaySeconds >= dailyLimitMinutes * 60

    readonly property var breakInfo: Rules.breakStatus(tracker, cfg)
    readonly property bool breakActive: breakInfo.active === true
    readonly property bool breakSnoozed: breakInfo.snoozed === true
    readonly property bool breakLong: breakInfo.long === true
    readonly property bool breakWarningActive: breakInfo.warning === true
    readonly property int breakRemainingSec: breakInfo.remainingSeconds || 0
    readonly property string breakCountdown: Rules.clockText(breakRemainingSec)
    readonly property int breakCycleNumber: breakInfo.cycleNumber || 1
    readonly property int breakEvery: cfg.breakEvery
    readonly property int breakInterval: cfg.breakInterval
    readonly property int breakDuration: cfg.breakDuration
    readonly property int breakLongDuration: cfg.breakLong
    readonly property int breakWarning: cfg.breakWarning
    readonly property bool canSnoozeBreak: active && !paused && breaksEnabled && breakInfo.canSnooze === true
    readonly property bool canSkipBreak: active && !paused && breaksEnabled && breakInfo.canSkip === true

    readonly property string label: {
        if (!optedIn) return I18n.t("Bem-estar desativado")
        if (frozen) return I18n.t("Bem-estar pausado")
        if (paused) return I18n.t("Lembretes pausados")
        if (breakActive) return I18n.t("Pausa em andamento")
        return I18n.t("Hoje: %1", [durationText(todaySeconds)])
    }

    readonly property var objectNames: buildObjectNames()

    function buildObjectNames(): var {
        const list = [
            "wellbeing-panel", "wellbeing-back", "wellbeing-close", "wellbeing-pause",
            "wellbeing-snooze", "wellbeing-skip", "wellbeing-reset", "wellbeing-reset-confirm",
            "wellbeing-reset-cancel", "wellbeing-summary", "wellbeing-week", "wellbeing-break",
            "wellbeing-reset-card"
        ]
        list.panel = "wellbeing-panel"
        list.back = "wellbeing-back"
        list.close = "wellbeing-close"
        list.pause = "wellbeing-pause"
        list.snooze = "wellbeing-snooze"
        list.skip = "wellbeing-skip"
        list.reset = "wellbeing-reset"
        list.resetConfirm = "wellbeing-reset-confirm"
        list.resetCancel = "wellbeing-reset-cancel"
        list.summary = "wellbeing-summary"
        list.week = "wellbeing-week"
        list.breakCard = "wellbeing-break"
        list.resetCard = "wellbeing-reset-card"
        return list
    }

    function writeSaved(data: var): void {
        const clean = Rules.normalizeData(data, lastNow)
        // The parent owns the stored log. Never overwrite its QML binding.
        persist(clean)
    }

    function announce(events: var): void {
        if (!Array.isArray(events)) return
        for (let i = 0; i < events.length; ++i) {
            const ev = events[i]
            if (!ev) continue
            let title = ""
            let body = ""
            if (ev.kind === "break-warning") {
                title = I18n.t("Pausa em breve")
                body = I18n.t("A pausa começa em %1 s.", [ev.seconds])
            } else if (ev.kind === "break-start") {
                breakStarted()
                title = ev.long ? I18n.t("Pausa longa") : I18n.t("Pausa curta")
                body = I18n.t("Faça uma pausa de %1 min.", [ev.minutes])
            } else if (ev.kind === "limit-daily") {
                title = I18n.t("Limite diário atingido")
                body = I18n.t("Você atingiu o limite diário de %1.", [durationText(ev.minutes * 60)])
            } else if (ev.kind === "limit-app") {
                title = I18n.t("Limite do aplicativo atingido")
                body = hideNames
                    ? I18n.t("Um aplicativo atingiu o limite de %1.", [durationText(ev.minutes * 60)])
                    : I18n.t("%1 atingiu o limite de %2.", [ev.id, durationText(ev.minutes * 60)])
            }
            if (!title) continue
            lastAlertTitle = title
            lastAlertBody = body
            alert(title, body)
        }
    }

    // Amostra única (Timer de 1 s ou API de testes). Retorna {ok, events, persisted}.
    function step(nowMs: var, nextAppId: var, nextFullscreen: var): var {
        const rejected = {ok: false, events: [], persisted: false}
        if (!active || !tracker) return rejected
        const at = Number(nowMs)
        if (!isFinite(at)) return rejected
        const inputId = nextAppId === undefined ? appId : nextAppId
        const inputFull = nextFullscreen === undefined ? fullscreen === true : nextFullscreen === true
        const sample = {
            now: at,
            appId: inputId === undefined || inputId === null ? "" : String(inputId),
            fullscreen: inputFull,
            mic: false,
            sharing: false,
            paused: paused === true
        }
        if (cfg.breaks && cfg.breakMeetings && !paused) {
            const privacy = tools ? tools.privacy : null
            if (privacy) {
                sample.mic = privacy.microphone === true
                sample.sharing = privacy.sharing === true
            }
        }
        const result = Rules.tick(tracker, sample, cfg)
        lastNow = at
        tracker = result.state
        lastEvents = result.events || []
        if (lastEvents.length) announce(lastEvents)
        let persisted = false
        if (result.persist !== null && result.persist !== undefined) {
            writeSaved(result.persist)
            persisted = true
        }
        return {ok: true, events: lastEvents, persisted: persisted}
    }

    Timer {
        id: ticker
        interval: 1000
        repeat: true
        running: service.active
        onTriggered: service.step(Date.now())
    }

    onCfgChanged: if (cfg && !cfg.breaks) paused = false

    onOptedInChanged: {
        if (!optedIn) {
            paused = false
            resetPending = false
            if (tracker) tracker = Rules.resetTransient(tracker)
        } else {
            lastNow = Date.now()
        }
    }

    onActiveChanged: {
        if (tracker) tracker = Rules.rebase(tracker)
        if (active) lastNow = Date.now()
    }

    onSavedChanged: {
        if (writingSaved || !tracker) return
        // Compara sem recorte de data para reconhecer a própria gravação.
        const stored = Rules.normalizeData(saved, undefined)
        const current = Rules.normalizeData(Rules.exportData(tracker, undefined), undefined)
        if (JSON.stringify(stored) === JSON.stringify(current)) return
        const reference = optedIn ? Date.now() : undefined
        const clean = Rules.normalizeData(saved, reference)
        tracker = Rules.loadData(tracker, clean, reference)
        if (isFinite(reference)) lastNow = reference
    }

    // --- Ações explícitas -------------------------------------------------
    function requestReset(): bool {
        if (!optedIn || frozen || resetPending) return false
        resetPending = true
        return true
    }
    function reset(): bool {
        return requestReset()
    }
    function cancelReset(): void {
        resetPending = false
    }
    function confirmReset(): bool {
        if (!resetPending || !active || !tracker) return false
        resetPending = false
        paused = false
        const at = Date.now()
        lastNow = at
        const result = Rules.resetData(tracker, at)
        tracker = result.state
        lastEvents = []
        writeSaved(result.data)
        return true
    }

    function pauseReminders(): bool {
        if (!active || !cfg.breaks || paused) return false
        paused = true
        return true
    }
    function resumeReminders(): bool {
        if (!paused) return false
        paused = false
        return true
    }
    function toggleReminders(): bool {
        if (!active || !cfg.breaks) return false
        paused = !paused
        return paused
    }
    function pause(): bool {
        return pauseReminders()
    }
    function resume(): bool {
        return resumeReminders()
    }

    function snoozeBreak(): bool {
        if (!active || paused || !tracker) return false
        const result = Rules.snoozeBreak(tracker, cfg)
        if (!result.changed) return false
        lastNow = Date.now()
        tracker = result.state
        return true
    }
    function snooze(): bool {
        return snoozeBreak()
    }
    function skipBreak(): bool {
        if (!active || paused || !tracker) return false
        const result = Rules.skipBreak(tracker, cfg)
        if (!result.changed) return false
        lastNow = Date.now()
        tracker = result.state
        return true
    }
    function skip(): bool {
        return skipBreak()
    }

    // --- API de testes (sem Timer nem relógio implícito) ------------------
    function testTick(nowMs: var, nextAppId: var, nextFullscreen: var): var {
        return step(nowMs, nextAppId, nextFullscreen)
    }
    function testLoad(data: var, nowMs: var): void {
        const at = Number(nowMs)
        const reference = isFinite(at) ? at : (optedIn ? Date.now() : undefined)
        const clean = Rules.normalizeData(data, reference)
        tracker = Rules.loadData(tracker, clean, reference)
        if (isFinite(at)) lastNow = at
        writingSaved = true
        saved = clean
        writingSaved = false
        lastEvents = []
        resetPending = false
    }
    function testSnapshot(): var {
        const info = breakInfo
        return {
            optedIn: optedIn,
            active: active,
            frozen: frozen,
            paused: paused,
            resetPending: resetPending,
            todaySeconds: todaySeconds,
            weekTotalSeconds: weekTotalSeconds,
            breakPhase: info.phase,
            breakActive: info.active,
            breakSnoozed: info.snoozed,
            breakLong: info.long,
            breakRemainingSec: info.remainingSeconds,
            breakCycle: info.cycle,
            breakWarning: info.warning,
            saved: saved,
            lastEvents: lastEvents,
            label: label
        }
    }
}
