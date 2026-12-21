pragma ComponentBehavior: Bound

import QtQuick
import Quickshell
import Quickshell.Io

// Serviço local e não visual do Dashboard.
// Enquanto active=true existe no máximo um processo Python em streaming;
// em active=false ele é encerrado e nenhuma sondagem acontece.
Scope {
    id: root

    property bool active: false

    readonly property real cpu: metrics.cpu
    readonly property real memory: metrics.memory
    readonly property real disk: metrics.disk
    readonly property real memoryUsed: metrics.memoryUsed
    readonly property real memoryTotal: metrics.memoryTotal
    readonly property real diskUsed: metrics.diskUsed
    readonly property real diskTotal: metrics.diskTotal
    readonly property real down: metrics.down
    readonly property real up: metrics.up
    readonly property real temperature: metrics.temperature
    readonly property real uptime: metrics.uptime
    readonly property string cpuName: metrics.cpuName
    readonly property bool ready: metrics.ready
    readonly property var history: metrics.history

    // A quick reopen can still use the previous reading for the remainder
    // of its normal 1.5 s interval. Never hold the process open just in case.
    property double sampledAt: 0
    property int restartCount: 0
    property bool exhausted: false
    property int consecutiveSamples: 0
    property double lastFailure: 0
    readonly property var diagnostics: ({
        serviceState: !active ? "inactive" : exhausted ? "exhausted" : retry.running && restartCount ? "waiting" :
            restartCount ? "recovering" : ready ? "healthy" : "starting",
        restartCount, lastFailure:lastFailure || null,
        nextRetryAt: retry.running && restartCount ? lastFailure+retry.interval : null
    })
    readonly property int intervalMs: 1500
    function start(): void {
        if (!monitor || monitor.running || !active || exhausted || retry.running) return
        const age = Date.now() - sampledAt
        if (age >= 0 && age < intervalMs) {
            retry.interval = intervalMs - age
            retry.restart()
        } else {
            monitor.running = true
        }
    }

    function stop(): void {
        lastFailure = 0
        restartCount = 0
        consecutiveSamples = 0
        exhausted = false
        if (retry)
            retry.stop()
        if (monitor && monitor.running)
            monitor.running = false
    }

    function metric(value: var, fallback: real, minimum: real, maximum: real): real {
        if (typeof value !== "number" || !isFinite(value))
            return fallback
        return Math.max(minimum, Math.min(maximum, value))
    }

    function ingest(line: var): void {
        const text = String(line).trim()
        if (!text.startsWith("{"))
            return
        let payload
        try {
            payload = JSON.parse(text)
        } catch (error) {
            return
        }
        if (!active || !payload || typeof payload !== "object" || Array.isArray(payload))
            return

        metrics.cpu = metric(payload.cpu, -1, -1, 100)
        metrics.memory = metric(payload.memory, -1, -1, 100)
        metrics.disk = metric(payload.disk, -1, -1, 100)
        metrics.memoryUsed = metric(payload.memoryUsed, -1, -1, Number.MAX_VALUE)
        metrics.memoryTotal = metric(payload.memoryTotal, -1, -1, Number.MAX_VALUE)
        metrics.diskUsed = metric(payload.diskUsed, -1, -1, Number.MAX_VALUE)
        metrics.diskTotal = metric(payload.diskTotal, -1, -1, Number.MAX_VALUE)
        metrics.down = metric(payload.down, -1, -1, Number.MAX_VALUE)
        metrics.up = metric(payload.up, -1, -1, Number.MAX_VALUE)
        metrics.temperature = metric(payload.temperature, -1, -1, 150)
        metrics.uptime = metric(payload.uptime, 0, 0, Number.MAX_VALUE)
        metrics.cpuName = typeof payload.cpuName === "string" ? payload.cpuName : ""
        sampledAt = Date.now()
        metrics.ready = true
        if (consecutiveSamples < 4 && ++consecutiveSamples === 4) {
            restartCount = 0
            lastFailure = 0
        }

        const point = {
            cpu: metrics.cpu,
            memory: metrics.memory,
            down: metrics.down,
            up: metrics.up
        }
        metrics.history = metrics.history.concat([point]).slice(-40)
    }

    onActiveChanged: {
        if (active)
            start()
        else
            stop()
    }

    Component.onCompleted: {
        if (active)
            start()
    }

    QtObject {
        id: metrics
        property real cpu: -1
        property real memory: -1
        property real disk: -1
        property real memoryUsed: -1
        property real memoryTotal: -1
        property real diskUsed: -1
        property real diskTotal: -1
        property real down: -1
        property real up: -1
        property real temperature: -1
        property real uptime: 0
        property string cpuName: ""
        property bool ready: false
        property var history: []
    }

    Timer {
        id: retry
        interval: 5000
        repeat: false
        onTriggered: {
            if (root.active)
                root.start()
        }
    }

    Process {
        id: monitor
        command: [
            (Quickshell.env("ANANTA_PYTHON") || "python3"),
            Quickshell.shellPath("system_stats.py"),
            "--stream",
            "--interval", String(root.intervalMs / 1000),
            "--sample-ms", "120"
        ]
        running: false
        stdout: SplitParser {
            onRead: line => root.ingest(line)
        }
        stderr: StdioCollector {
            waitForEnd: true
        }
        onExited: (code, status) => {
            if (root.active) {
                root.lastFailure = Date.now()
                root.consecutiveSamples = 0
                root.sampledAt = 0
                metrics.ready = false
                if (root.restartCount >= 3) {
                    root.exhausted = true
                    return
                }
                retry.interval = 1000 * Math.pow(2,root.restartCount)
                root.restartCount++
                retry.restart()
            }
        }
    }
}
