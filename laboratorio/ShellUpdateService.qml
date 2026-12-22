pragma ComponentBehavior: Bound
import QtQuick
import Quickshell
import Quickshell.Io

// The service outlives its settings page, including an in-progress commit.
// Only an explicit check or a confirmed install can contact GitHub.
Scope {
    id: service
    required property bool available
    readonly property var channels: ["stable", "beta", "nightly"]
    readonly property bool busy: operation !== ""
    readonly property string channel: channelValid(info?.channel) ? info.channel : ""
    readonly property bool canInstall: !!info?.revision && (info.different || !info.installed) &&
        channelValid(info?.channel)
    readonly property bool canPin: !!info?.installed && !!info.pin && info.pin !== "unknown" &&
        info.pin !== info.installed
    readonly property bool notesLimited: info?.notesTruncated === true
    property string operation: ""
    property string completed: ""
    property string error: ""
    property string failed: ""
    property string changingChannel: ""
    property var info: null

    function channelValid(value: var): bool {
        return typeof value === "string" && channels.includes(value)
    }
    function utf8Length(text: string): int {
        let bytes = 0
        for (let i = 0; i < text.length; i++) {
            const code = text.charCodeAt(i)
            if (code < 0x80) bytes += 1
            else if (code < 0x800) bytes += 2
            else if (code >= 0xd800 && code <= 0xdbff && i + 1 < text.length) { bytes += 4; ++i }
            else bytes += 3
        }
        return bytes
    }
    function notesValid(value: var): bool {
        return typeof value === "string" && utf8Length(value) <= 8192
    }
    function start(action: string): void {
        if (!available || busy) return
        const args = [action]
        if (action === "apply" && canInstall) args.push(info.key, info.revision, info.channel)
        else if (action === "rollback" && info?.previous) args.push(info.key)
        else if (action === "pin" && canPin) args.push(info.key, info.pin)
        else if (action !== "info" && action !== "check") return
        changingChannel = ""
        launch(action, args)
    }
    function setChannel(name: string): void {
        if (!available || busy || !channelValid(name) || !info?.key || name === info.channel) return
        changingChannel = name
        launch("channel", ["channel", info.key, name])
    }
    function launch(action: string, args: var): void {
        operation = action
        error = ""
        failed = ""
        completed = ""
        worker.command = [Quickshell.env("ANANTA_PYTHON") || "python3", "-ISB",
            Quickshell.shellPath("shell_update.py"), ...args]
        worker.launched = false
        worker.running = true
    }

    function valid(data: var): bool {
        const hash = value => typeof value === "string" && /^[a-f0-9]{64}$/.test(value)
        const label = value => typeof value === "string" && /^(?:[0-9][a-zA-Z0-9.+-]{0,63})?$/.test(value)
        const notes = data?.notes
        const notesOk = notes === undefined || notesValid(notes)
        const truncatedOk = data?.notesTruncated === undefined || typeof data?.notesTruncated === "boolean"
        return data?.ok === true && hash(data.key) && hash(data.running) &&
            (data.installed === "" || hash(data.installed)) && (data.previous === "" || hash(data.previous)) &&
            (data.pin === "" || data.pin === "unknown" || hash(data.pin)) &&
            label(data.version) && label(data.runningVersion) && channelValid(data.channel) &&
            notesOk && truncatedOk &&
            (operation === "check" ?
                typeof data.revision === "string" && /^[0-9a-f]{40}$/.test(data.revision) &&
                label(data.remoteVersion) && !!data.remoteVersion && typeof data.different === "boolean" &&
                typeof data.notes === "string" :
                operation === "apply" ? typeof data.notes === "string" && data.revision === undefined :
                data.revision === undefined)
    }

    Process {
        id: worker
        property bool launched: false
        stdout: StdioCollector { id: reply; waitForEnd: true }
        onStarted: launched = true
        onRunningChanged: {
            // FailedToStart can leave a Process without an exited signal.
            if (running || launched || !service.busy) return
            service.failed = service.operation
            service.error = "python"
            service.info = null
            service.changingChannel = ""
            service.operation = ""
        }
        onExited: (code, signal) => {
            if (!service.busy) return
            let data = null
            try { data = JSON.parse(reply.text) } catch (_) {}
            const action = service.operation
            if (signal === 0 && code === 0 && service.valid(data)) {
                service.info = data
                service.completed = action
            } else {
                // Keep local rollback available offline. Never reuse a stale offer.
                const reason = signal === 0 && code === 1 && data?.ok === false ? data.reason : ""
                service.error = ["git","network","changed","timeout","local","unavailable","managed","nochannel"].includes(reason)
                    ? reason : "invalid"
                service.failed = action
                if (service.info && (action === "channel" || action === "check" || action === "apply"))
                    service.info = action === "channel" ? service.info :
                        Object.assign({}, service.info, {revision:"", notes:"", notesTruncated:false})
                else service.info = null
            }
            service.changingChannel = ""
            service.operation = ""
        }
    }
}
