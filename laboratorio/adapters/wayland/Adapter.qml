pragma ComponentBehavior: Bound
import QtQuick
import Quickshell
import Quickshell.Io
import "Snapshot.js" as Snapshot

Item {
    id: root
    visible: false

    required property var sessionContext
    readonly property string pythonBin: Quickshell.env("ANANTA_PYTHON") || "python3"
    readonly property bool ipcCapable: ["niri", "mangowc", "labwc"].includes(root.sessionContext?.backend)

    property var workspaceState: null
    readonly property var scaleHints: []
    readonly property var snapshot: binding.model.project(
        sessionContext,
        native.item,
        native.status === Loader.Error,
        workspaceState
    )
    readonly property var limitations: snapshot.limitations || []
    readonly property bool settingsSupported: ipcCapable && sessionContext.identityValid && sessionContext.role === "attached"
    readonly property bool workspaceControl: ipcCapable && snapshot.phase === "ready" && snapshot.capabilities.observeSpaces?.state === "available"
    readonly property var workspaceIds: workspaceControl ? Array.from(binding.model.spaceTargets(sessionContext, snapshot.generation).keys()) : []
    readonly property bool windowControl: snapshot.phase === "ready" && snapshot.capabilities.observeWindows?.state === "available"
    readonly property var windowIds: windowControl ? Array.from(binding.model.windowTargets(sessionContext, native.item, snapshot.generation).keys()) : []

    property string lastReason: ""
    property var pending: null
    readonly property bool workspacePending: !!pending && !pending.window
    readonly property bool windowPending: !!pending && pending.window

    signal windowFinished(string result)
    signal workspaceFinished(string result)
    onSnapshotChanged: {
        if (!pending) return
        const rows = pending.window ? snapshot.windows : snapshot.spaces
        if (rows.some(row => row.id === pending.key && row.active)) finish("confirmed", "")
    }

    QtObject {
        id: binding
        readonly property var model: Snapshot.createSession()
    }

    function finish(result: string, reason: string): void {
        if (!pending) return
        lastReason = reason || result
        deadline.stop()
        const window = pending.window
        pending = null
        if (window) windowFinished(result)
        else workspaceFinished(result)
    }

    function perform(action: string, targetId: string, generation: int): string {
        const fallback = binding.model.perform(sessionContext, generation)
        if (fallback === "stale") return "stale"

        if (action === "focusWindow" || action === "activateWindow" || action === "closeWindow") {
            if (!windowControl) return "unsupported"
            if (pending || helper.running) return "busy"
            const target = binding.model.windowTargets(sessionContext, native.item, generation).get(targetId)
            if (!target || !target.toplevel) return "stale"
            if (action === "closeWindow") {
                target.toplevel.close()
                lastReason = ""
                windowFinished("confirmed")
                return "confirmed"
            }
            if (target.active) return "unchanged"
            pending = {window: true, key: targetId}
            deadline.start()
            target.toplevel.activate()
            return "pending"
        }

        if (action === "switchWorkspace") {
            if (!workspaceControl) return "unsupported"
            if (pending || helper.running) return "busy"
            const target = binding.model.spaceTargets(sessionContext, generation).get(targetId)
            if (!target) return "stale"
            if (snapshot.spaces.some(s => s.id === targetId && s.active)) return "unchanged"
            lastReason = ""
            pending = {window: false, key: targetId, epoch: generation, target}
            if (sessionContext.backend === "labwc") {
                deadline.start()
                watcher.write(JSON.stringify(target.selector) + "\n")
                return "pending"
            }
            helper.command = [root.pythonBin, "-ISB", Quickshell.shellPath("adapters/wayland/ipc_workspaces.py")]
            deadline.start()
            helper.running = true
            return "pending"
        }

        return fallback
    }

    Process {
        id: watcher
        stdinEnabled: true
        running: root.ipcCapable && root.sessionContext.identityValid
        command: [root.pythonBin, "-ISB", Quickshell.shellPath("adapters/wayland/ipc_workspaces.py"), "watch"]
        stdout: SplitParser {
            onRead: data => {
                try { root.workspaceState = JSON.parse(data) }
                catch (_) { root.workspaceState = null }
            }
        }
        onExited: root.workspaceState = null
    }

    Process {
        id: helper
        stdinEnabled: true
        onStarted: {
            if (root.pending) {
                write(JSON.stringify({
                    backend: root.sessionContext.backend,
                    action: "switchWorkspace",
                    selector: root.pending.target.selector
                }) + "\n")
            } else {
                write(JSON.stringify({
                    backend: root.sessionContext.backend,
                    action: "list"
                }) + "\n")
            }
        }
        stdout: StdioCollector { id: answer; waitForEnd: true }
        stderr: StdioCollector {}
        onExited: (code, status) => {
            if (status !== 0) {
                if (root.pending) return root.finish("unconfirmed", "helper-crash")
                root.workspaceState = {available: false, reason: "helper-crash"}
                return
            }
            let parsed = null
            try {
                parsed = JSON.parse(answer.text.trim())
            } catch (_e) {
                if (root.pending) return root.finish("unconfirmed", "bad-reply")
                root.workspaceState = {available: false, reason: "bad-reply"}
                return
            }
            if (root.pending) {
                if (code === 0 && parsed && parsed.ok === true) return // wait for compositor event
                const known = parsed && typeof parsed.reason === "string" && /^[a-z-]{1,32}$/.test(parsed.reason)
                    ? parsed.reason : "helper-failed"
                return root.finish("unconfirmed", known)
            }
        }
    }

    Timer {
        id: deadline
        interval: 1800
        onTriggered: {
            helper.running = false
            root.finish("unconfirmed", "helper-timeout")
        }
    }

    Loader {
        id: native
        active: binding.model.accepts(root.sessionContext)
        source: active ? Qt.resolvedUrl("Native.qml") : ""
    }
}
