pragma ComponentBehavior: Bound
import QtQuick
import Quickshell
import Quickshell.Io

// Read-only diagnosis on open, and a confirmed action through the existing
// recovery CLI. The service never applies anything by itself.
Scope {
    id: service
    required property bool available
    readonly property bool busy: operation !== ""
    property string operation: ""
    property string activeStep: ""
    property string completed: ""
    property string error: ""
    property string failed: ""
    property var report: null

    function parseBounded(text: var, limit: int): var {
        if (typeof text !== "string" || text.length === 0 || text.length > limit) return null
        try { return JSON.parse(text) } catch (_) { return null }
    }

    function validReport(data: var): bool {
        const stepKeys = ["finish", "rollback", "repair", "profile"]
        const modes = ["editor", "repair", "rollback", "reinstall", "healthy"]
        const isObject = value => !!value && typeof value === "object" && !Array.isArray(value)
        const text = (value, max) => typeof value === "string" && value.length <= max
        const words = value => Array.isArray(value) && value.length <= 16 &&
            value.every(item => typeof item === "string" && item.length > 0 && item.length <= 128)
        if (!isObject(data) || typeof data.ok !== "boolean") return false
        if (!text(data.summary, 2048) || !data.summary || !text(data.error, 4096)) return false
        if (!modes.includes(data.safeMode)) return false
        const state = data.state
        if (!isObject(state)) return false
        const flags = ["pending", "journalValid", "installed", "currentVersionOk", "pinMatch",
            "configRepairable", "hyprlandRepairable", "profileUndoAvailable"]
        const labels = ["previous", "pin", "compositorMode", "profileUndoReason"]
        if (!flags.every(key => typeof state[key] === "boolean")) return false
        if (!labels.every(key => text(state[key], 256))) return false
        if (!words(state.compositors) || !words(state.portableRepairable)) return false
        const steps = data.steps
        if (!isObject(steps)) return false
        const keys = Object.keys(steps)
        if (keys.length !== stepKeys.length || !stepKeys.every(key => keys.includes(key))) return false
        return stepKeys.every(key => {
            const step = steps[key]
            return isObject(step) && typeof step.available === "boolean" &&
                typeof step.reason === "string" && step.reason.length > 0 && step.reason.length <= 2048
        })
    }

    function validApplyResult(data: var): bool {
        const stepKeys = ["finish", "rollback", "repair", "profile"]
        const isObject = value => !!value && typeof value === "object" && !Array.isArray(value)
        if (!isObject(data) || typeof data.ok !== "boolean") return false
        if (!validReport(data.report)) return false
        if (data.after !== undefined && !validReport(data.after)) return false
        const bounded = (value, max) => (typeof value === "string" || Array.isArray(value) ||
            isObject(value)) ? JSON.stringify(value).length <= max : value !== undefined
        if (!Array.isArray(data.applied) || data.applied.length > 8 ||
                !data.applied.every(item => isObject(item) && stepKeys.includes(item.action) &&
                    bounded(item.result, 2048))) return false
        if (!Array.isArray(data.skipped) || data.skipped.length > 8 ||
                !data.skipped.every(item => isObject(item) && stepKeys.includes(item.action) &&
                    typeof item.reason === "string" && item.reason.length > 0 &&
                    item.reason.length <= 2048)) return false
        if (!Array.isArray(data.errors) || data.errors.length > 8) return false
        return data.errors.every(item =>
            typeof item === "string" ? item.length > 0 && item.length <= 2048 :
                isObject(item) && stepKeys.includes(item.action) &&
                    typeof item.error === "string" && item.error.length > 0 &&
                    item.error.length <= 2048)
    }

    function effectiveError(data: var): string {
        const reasons = ["python", "unavailable", "managed", "nested", "invalid"]
        const reason = data?.reason
        if (typeof reason === "string" && reasons.includes(reason)) return reason
        const value = item => typeof item === "string" ? item : ""
        const errors = Array.isArray(data?.errors)
            ? data.errors.map(item => value(item) || (typeof item?.error === "string" ? item.error : "")).join(" ")
            : ""
        const combined = [value(data?.error), errors, value(data?.summary)].join(" ")
        if (/aninhado|convidado|root|conta comum/i.test(combined)) return "nested"
        if (/gerenciad|managed/i.test(combined)) return "managed"
        return ""
    }

    function blocked(): bool {
        return !available || ["managed", "nested", "unavailable"].includes(error)
    }

    function read(): bool {
        if (blocked() || busy) return false
        launch("read", ["recuperar", "--json"])
        return true
    }

    function apply(step: string): bool {
        if (blocked() || busy) return false
        const keys = ["finish", "rollback", "repair", "profile"]
        if (!keys.includes(step)) return false
        const current = report
        if (!current || current.ok !== true || current.steps?.[step]?.available !== true) return false
        // Profile undo is only done by an explicit restore_profile() call.
        if (step === "profile") return false
        launch(step, ["recuperar", "--json", "--aplicar"])
        return true
    }

    function launch(action: string, args: var): void {
        operation = action
        activeStep = action === "read" ? "" : action
        error = ""
        failed = ""
        completed = ""
        worker.command = [Quickshell.env("ANANTA_PYTHON") || "python3", "-ISB",
            Quickshell.shellPath("user_install.py"), ...args]
        worker.launched = false
        worker.running = true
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
            service.completed = ""
            service.operation = ""
            service.activeStep = ""
        }
        onExited: (code, signal) => {
            if (!service.busy) return
            const action = service.operation
            const step = service.activeStep
            const data = service.parseBounded(reply.text, 65536)
            if (action === "read") {
                if (signal === 0 && service.validReport(data) &&
                        ((code === 0 && data.ok === true) || (code === 1 && data.ok === false))) {
                    service.report = data
                    if (data.ok) {
                        service.completed = "read"
                        service.error = ""
                        service.failed = ""
                    } else {
                        service.completed = ""
                        service.error = service.effectiveError(data) || "failed"
                        service.failed = "read"
                    }
                } else {
                    service.failed = "read"
                    service.completed = ""
                    service.error = signal === 0 && code === 1 && data?.ok === false
                        ? (service.effectiveError(data) || "failed") : "invalid"
                }
            } else if (signal === 0 && (code === 0 || code === 1) && service.validApplyResult(data)) {
                if (data.ok === true && code === 0) {
                    const next = data.after !== undefined ? data.after : data.report
                    if (next.ok === true) {
                        service.report = next
                        const applied = data.applied.some(item => item.action === step)
                        const skipped = data.skipped.find(item => item.action === step)
                        if (applied) {
                            service.completed = step
                            service.error = ""
                            service.failed = ""
                        } else if (step === "profile" ||
                                (typeof skipped?.reason === "string" &&
                                    skipped.reason.indexOf("restauração de perfil") >= 0)) {
                            service.completed = ""
                            service.error = "explicit"
                            service.failed = step
                        } else {
                            service.completed = ""
                            service.error = "skipped"
                            service.failed = step
                        }
                    } else {
                        service.failed = step
                        service.completed = ""
                        service.error = "failed"
                    }
                } else {
                    service.failed = step
                    service.completed = ""
                    service.error = service.effectiveError(data) || "failed"
                }
            } else {
                service.failed = step
                service.completed = ""
                service.error = signal === 0 && code === 1 && data?.ok === false
                    ? (service.effectiveError(data) || "failed") : "invalid"
            }
            service.operation = ""
            service.activeStep = ""
        }
    }
}
