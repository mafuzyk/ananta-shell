pragma ComponentBehavior: Bound
import QtQuick
import Quickshell
import Quickshell.Io

// The service outlives its settings page, including an in-progress commit.
// Only an explicit check or a confirmed install can contact GitHub.
Scope {
    id: service
    required property bool available
    readonly property bool busy: operation !== ""
    property string operation: ""
    property string completed: ""
    property string error: ""
    property var info: null
    readonly property bool canInstall: !!info?.revision && (info.different || !info.installed)
    readonly property bool canPin: !!info?.installed && !!info.pin && info.pin !== "unknown" &&
        info.pin !== info.installed

    function start(action: string): void {
        if (!available || busy) return
        const args = [action]
        if (action === "apply" && canInstall) args.push(info.key, info.revision)
        else if (action === "rollback" && info?.previous) args.push(info.key)
        else if (action === "pin" && canPin) args.push(info.key, info.pin)
        else if (action !== "info" && action !== "check") return
        operation = action
        error = ""
        completed = ""
        worker.command = [Quickshell.env("ANANTA_PYTHON") || "python3", "-ISB",
            Quickshell.shellPath("shell_update.py"), ...args]
        worker.launched = false
        worker.running = true
    }

    function valid(data: var): bool {
        const hash = value => typeof value === "string" && /^[a-f0-9]{64}$/.test(value)
        const label = value => typeof value === "string" && /^(?:[0-9][a-zA-Z0-9.+-]{0,63})?$/.test(value)
        return data?.ok === true && hash(data.key) && hash(data.running) &&
            (data.installed === "" || hash(data.installed)) && (data.previous === "" || hash(data.previous)) &&
            (data.pin === "" || data.pin === "unknown" || hash(data.pin)) &&
            label(data.version) && label(data.runningVersion) && (operation === "check" ?
                typeof data.revision === "string" && /^[0-9a-f]{40}$/.test(data.revision) &&
                label(data.remoteVersion) && !!data.remoteVersion && typeof data.different === "boolean" :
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
            service.error = "python"
            service.info = null
            service.operation = ""
        }
        onExited: (code, signal) => {
            if (!service.busy) return
            let data = null
            try { data = JSON.parse(reply.text) } catch (_) {}
            if (signal === 0 && code === 0 && service.valid(data)) {
                service.info = data
                service.completed = service.operation
            } else {
                // Keep local rollback available offline. Never reuse a stale offer.
                const reason = signal === 0 && code === 1 && data?.ok === false ? data.reason : ""
                service.error = ["git","network","changed","timeout","local","unavailable","managed"].includes(reason)
                    ? reason : "invalid"
                if (service.info && (service.operation === "check" ||
                        (service.operation === "apply" && ["git","network","timeout"].includes(reason))))
                    service.info = Object.assign({}, service.info, {revision:""})
                else service.info = null
            }
            service.operation = ""
        }
    }
}
