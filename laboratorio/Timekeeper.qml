pragma ComponentBehavior: Bound

import QtQuick
import Quickshell
import "TimeRules.js" as Rules

// Relógio local da shell: cronômetro com voltas, contagem regressiva,
// Pomodoro e alarmes semanais. O único estado persistido é a lista de
// alarmes (prefs.setTune("clockAlarms", ...)); tudo o mais vive enquanto a
// shell está aberta. O Timer só relê Date.now(): nenhum processo, I/O,
// áudio ou ação no host é usado para contar o tempo.
Scope {
    id: timekeeper
    required property var tools

    readonly property var prefs: tools ? tools.prefs : null
    readonly property var host: tools ? tools.host : null

    property real now: Date.now()
    property int prefRevision: 0
    property int countdownSetting: 5
    property var alarmList: []
    property var alarmTickState: Rules.alarmsCreate()
    property bool alarmWriteFailed: false
    property string ringSource: ""
    property string alertTitle: ""
    property string alertBody: ""

    property var stopwatch: Rules.stopwatchCreate()
    property var countdown: Rules.countdownCreate(5 * 60000)
    property var pomodoro: Rules.pomodoroCreate({
        focusMinutes: 25,
        breakMinutes: 5,
        longBreakMinutes: 15
    })

    readonly property int focusMinutes: {
        const rev = prefRevision
        return Rules.boundedMinutes(readPref("focusMinutes", 25), 25, 1, 180)
    }
    readonly property int breakMinutes: {
        const rev = prefRevision
        return Rules.boundedMinutes(readPref("breakMinutes", 5), 5, 1, 60)
    }
    readonly property int longBreakMinutes: {
        const rev = prefRevision
        return Rules.boundedMinutes(readPref("longBreakMinutes", 15), 15, 1, 120)
    }
    readonly property var pomodoroConfig: ({
        focusMinutes: focusMinutes,
        breakMinutes: breakMinutes,
        longBreakMinutes: longBreakMinutes
    })
    onPomodoroConfigChanged: refreshPomodoroConfig()

    readonly property var alarms: alarmList
    readonly property int alarmLimit: Rules.MAX_ALARMS

    // Contrato público para a barra e para o painel.
    readonly property bool stopwatchRunning: !!stopwatch && stopwatch.running === true
    readonly property bool countdownRunning: !!countdown && countdown.running === true
    readonly property bool countdownDone: !!countdown && countdown.done === true
    readonly property bool pomodoroRunning: !!pomodoro && pomodoro.running === true
    readonly property bool pomodoroDone: !!pomodoro && pomodoro.done === true
    readonly property string pomodoroPhase: pomodoro && pomodoro.phase ? pomodoro.phase : "focus"
    readonly property int pomodoroCycle: pomodoro && Number.isFinite(pomodoro.cycle) ? pomodoro.cycle : 0
    readonly property int countdownMinutes: countdownSetting
    readonly property int pomodoroDoneSessions: pomodoroPhase === "long" ? 4 : Math.max(0, Math.min(4, pomodoroCycle))
    property bool ringingState: false
    readonly property bool ringing: ringingState
    readonly property string lastAlertTitle: alertTitle
    readonly property string lastAlertBody: alertBody
    readonly property bool active: ringing || stopwatchRunning || countdownRunning || pomodoroRunning

    readonly property string symbol: {
        if (ringing && ringSource === "alarm") return "notifications_active"
        if (countdownRunning || (ringing && ringSource === "countdown")) return "hourglass_top"
        return "timer"
    }
    readonly property string label: {
        if (!active) return ""
        if (countdownRunning) return countdownDisplay
        if (pomodoroRunning) return pomodoroDisplay
        if (stopwatchRunning) return stopwatchDisplay
        if (ringSource === "countdown") return countdownDisplay
        if (ringSource === "pomodoro") return pomodoroDisplay
        return I18n.t("Alarme")
    }

    readonly property real stopwatchMs: stopwatchElapsed()
    readonly property string stopwatchDisplay: Rules.formatElapsed(stopwatchMs)
    readonly property var stopwatchLaps: stopwatch && stopwatch.laps ? stopwatch.laps : []
    readonly property bool canLap: {
        if (!stopwatchRunning) return false
        const laps = stopwatchLaps
        const last = laps.length ? laps[laps.length - 1].total : 0
        return stopwatchMs > last
    }
    readonly property bool stopwatchCanReset: stopwatchRunning || stopwatchMs > 0 || stopwatchLaps.length > 0

    readonly property real countdownRemainingMs: Rules.countdownRemaining(countdown, now)
    readonly property string countdownDisplay: Rules.formatRemaining(countdownRemainingMs)
    readonly property real countdownTotalMs: countdown && countdown.duration > 0 ? countdown.duration : 1
    readonly property real countdownFraction: Math.max(0, Math.min(1, countdownRemainingMs / countdownTotalMs))
    readonly property bool countdownCanReset: countdownRunning || countdownDone ||
        (!!countdown && countdown.remaining < countdown.duration)

    readonly property real pomodoroRemainingMs: Rules.pomodoroRemaining(pomodoro, now)
    readonly property string pomodoroDisplay: Rules.formatRemaining(pomodoroRemainingMs)
    readonly property real pomodoroTotalMs: pomodoro && pomodoro.duration > 0 ? pomodoro.duration : 1
    readonly property real pomodoroFraction: Math.max(0, Math.min(1, pomodoroRemainingMs / pomodoroTotalMs))

    signal alert(string title, string body)

    function readPref(key: string, fallback: var): var {
        const p = prefs
        if (!p) return fallback
        let value
        try {
            if (typeof p.option === "function") value = p.option(key, fallback)
        } catch (error) {
            value = undefined
        }
        if (value === undefined || value === null) {
            try {
                if (p.setup && p.setup[key] !== undefined) value = p.setup[key]
            } catch (error2) {
                value = undefined
            }
        }
        return value === undefined || value === null ? fallback : value
    }

    function reloadPrefs(): void {
        prefRevision += 1
        const raw = readPref("clockAlarms", [])
        const incoming = Rules.normalizeAlarms(Array.isArray(raw) ? raw : [])
        if (!alarmWriteFailed || JSON.stringify(incoming) === JSON.stringify(alarmList)) {
            alarmList = incoming
            if (alarmWriteFailed) alarmWriteFailed = false
        }
    }

    function refreshPomodoroConfig(): void {
        if (!pomodoro || pomodoro.running === true) return
        const cfg = pomodoroConfig || ({focusMinutes: 25, breakMinutes: 5, longBreakMinutes: 15})
        const next = Rules.pomodoroReset(cfg, pomodoro.phase, pomodoro.cycle)
        // Mudanças de outros ajustes não reiniciam uma pausa em andamento.
        if (pomodoro.duration !== next.duration) pomodoro = next
    }

    function stopwatchElapsed(): real {
        return Rules.stopwatchElapsed(stopwatch, now)
    }

    // --- Cronômetro ---------------------------------------------------------
    function toggleStopwatch(): void {
        now = Date.now()
        stopwatch = Rules.stopwatchToggle(stopwatch, now)
    }
    function lapStopwatch(): void {
        now = Date.now()
        stopwatch = Rules.stopwatchLap(stopwatch, now)
    }
    function resetStopwatch(): void {
        now = Date.now()
        stopwatch = Rules.stopwatchReset()
    }

    // --- Contagem regressiva ------------------------------------------------
    function toggleCountdown(): void {
        now = Date.now()
        if (ringing && ringSource === "countdown") silence()
        countdown = Rules.countdownToggle(countdown, now)
    }
    function resetCountdown(): void {
        now = Date.now()
        if (ringing && ringSource === "countdown") silence()
        countdown = Rules.countdownReset(countdown)
    }
    function setCountdownMinutes(value: var): void {
        const minutes = Rules.boundedMinutes(value, countdownSetting, 1, 600)
        now = Date.now()
        if (ringing && ringSource === "countdown") silence()
        countdownSetting = minutes
        countdown = Rules.countdownCreate(minutes * 60000)
    }
    function adjustCountdown(delta: var): void {
        setCountdownMinutes(countdownSetting + Rules.integer(delta, 0))
    }

    // --- Pomodoro -----------------------------------------------------------
    function togglePomodoro(): void {
        now = Date.now()
        if (ringing && ringSource === "pomodoro") silence()
        pomodoro = Rules.pomodoroToggle(pomodoro, pomodoroConfig, now)
    }
    function skipPomodoro(): void {
        now = Date.now()
        if (ringing && ringSource === "pomodoro") silence()
        pomodoro = Rules.pomodoroSkip(pomodoro, pomodoroConfig)
    }
    function resetPomodoro(): void {
        now = Date.now()
        if (ringing && ringSource === "pomodoro") silence()
        pomodoro = Rules.pomodoroReset(pomodoroConfig)
    }

    // --- Alarmes semanais ---------------------------------------------------
    function saveAlarms(next: var): bool {
        const clean = Rules.normalizeAlarms(next)
        if (JSON.stringify(clean) === JSON.stringify(alarmList)) return false
        alarmList = clean
        let ok = false
        try {
            if (prefs && typeof prefs.setTune === "function")
                ok = prefs.setTune("clockAlarms", clean) !== false
        } catch (error) {
            ok = false
        }
        alarmWriteFailed = !ok
        return true
    }
    function replaceAlarm(index: int, candidate: string): bool {
        if (index < 0 || index >= alarmList.length || !candidate) return false
        if (candidate === alarmList[index]) return false
        for (let i = 0; i < alarmList.length; ++i) {
            if (i !== index && alarmList[i] === candidate) return false
        }
        const next = alarmList.slice()
        next[index] = candidate
        return saveAlarms(next)
    }
    function addAlarm(): bool {
        if (alarmList.length >= Rules.MAX_ALARMS) return false
        const used = {}
        for (let i = 0; i < alarmList.length; ++i) {
            const parsed = Rules.parseAlarm(alarmList[i])
            if (parsed) used[parsed.minutes] = true
        }
        let start = 7 * 60
        if (alarmList.length) {
            const last = Rules.parseAlarm(alarmList[alarmList.length - 1])
            if (last) start = (last.minutes + 60) % 1440
        }
        let minutes = -1
        for (let step = 0; step < 24; ++step) {
            const candidate = (start + step * 60) % 1440
            if (!used[candidate]) {
                minutes = candidate
                break
            }
        }
        if (minutes < 0) return false
        const text = Rules.alarmString(minutes, true, [true, true, true, true, true, true, true])
        if (!text) return false
        return saveAlarms(alarmList.concat([text]))
    }
    function removeAlarm(index: int): bool {
        if (index < 0 || index >= alarmList.length) return false
        return saveAlarms(alarmList.slice(0, index).concat(alarmList.slice(index + 1)))
    }
    function toggleAlarm(index: int): bool {
        if (index < 0 || index >= alarmList.length) return false
        const parsed = Rules.parseAlarm(alarmList[index])
        if (!parsed) return false
        return replaceAlarm(index, Rules.alarmString(parsed.minutes, !parsed.enabled, parsed.days))
    }
    function toggleAlarmDay(index: int, day: int): bool {
        if (index < 0 || index >= alarmList.length || day < 0 || day > 6) return false
        const parsed = Rules.parseAlarm(alarmList[index])
        if (!parsed) return false
        const days = parsed.days.slice()
        days[day] = !days[day]
        return replaceAlarm(index, Rules.alarmString(parsed.minutes, parsed.enabled, days))
    }
    function shiftAlarm(index: int, deltaMinutes: var): bool {
        if (index < 0 || index >= alarmList.length) return false
        const parsed = Rules.parseAlarm(alarmList[index])
        const delta = Number(deltaMinutes)
        if (!parsed || !Number.isFinite(delta)) return false
        return replaceAlarm(index, Rules.alarmString(parsed.minutes + Math.round(delta), parsed.enabled, parsed.days))
    }
    function nextAlarmAt(): var {
        return Rules.nextAlarm(alarmList, now)
    }

    // --- Alerta e ciclo -----------------------------------------------------
    function silence(): void {
        ringingState = false
        ringSource = ""
    }
    function fireAlert(kind: string, title: string, body: string): void {
        ringSource = kind
        alertTitle = title
        alertBody = body
        ringingState = true
        alert(title, body)
    }
    function tick(): void {
        const t = Date.now()
        now = t
        if (countdown && countdown.running === true) {
            const before = countdown
            const after = Rules.countdownAdvance(before, t)
            if (after !== before) countdown = after
            if (before.done !== true && after.done === true)
                fireAlert("countdown", I18n.t("Contagem regressiva"), I18n.t("O tempo acabou."))
        }
        if (pomodoro && pomodoro.running === true) {
            const before = pomodoro
            const after = Rules.pomodoroAdvance(before, pomodoroConfig, t)
            if (after !== before) {
                pomodoro = after
                if (before.done !== true && after.done === true) {
                    if (before.phase === "focus") {
                        fireAlert("pomodoro", I18n.t("Pomodoro"), after.phase === "long"
                            ? I18n.t("Foco concluído. Faça uma pausa longa de %1 min.", [longBreakMinutes])
                            : I18n.t("Foco concluído. Faça uma pausa curta de %1 min.", [breakMinutes]))
                    } else {
                        fireAlert("pomodoro", I18n.t("Pomodoro"),
                            I18n.t("Pausa concluída. Hora de focar por %1 min.", [focusMinutes]))
                    }
                }
            }
        }
        if (alarmList.length > 0) {
            const result = Rules.alarmsTick(alarmTickState, alarmList, t)
            if (result.state !== alarmTickState) alarmTickState = result.state
            for (let i = 0; i < result.hits.length; ++i)
                fireAlert("alarm", I18n.t("Alarme"), I18n.t("Alarme das %1", [result.hits[i].time]))
        }
    }

    Component.onCompleted: {
        now = Date.now()
        reloadPrefs()
        refreshPomodoroConfig()
    }

    Connections {
        target: timekeeper.prefs
        enabled: !!timekeeper.prefs
        function onSetupChanged(): void {
            timekeeper.reloadPrefs()
        }
    }

    // Only run a clock when an interval or a weekly alarm needs it.
    readonly property bool counting: stopwatchRunning || countdownRunning || pomodoroRunning
    readonly property bool armed: Rules.enabledAlarmObjects(alarmList).length>0
    Timer {
        interval: timekeeper.counting ? 250 : 1000
        repeat: true
        running: timekeeper.counting || timekeeper.armed
        triggeredOnStart:true
        onTriggered: timekeeper.tick()
    }
}
