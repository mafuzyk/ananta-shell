pragma ComponentBehavior: Bound
import QtQuick
import Quickshell
import Quickshell.Io

// One owner for both Settings views. Applying a profile may replace the
// entire view while the result, warnings and undo are still in flight.
Scope {
    id: manager
    required property var host
    required property var jay
    required property bool active
    readonly property var prefs: host.profile
    property var items: []
    property string profilesDir: ""
    property bool canUndo: false
    property bool undoRequiresJay: false
    readonly property bool undoBlocked: undoRequiresJay && jayBlocked
    property string undoName: ""
    property var selected: null
    property bool reviewing: false
    property string name: ""
    property string input: ""
    property string notice: ""
    property var warnings: []
    property bool failed: false
    property bool includeAssets: true
    property bool includePersonalAssets: false
    property bool includeJayExport: false
    property bool applyBackdrop: true
    property bool applyJay: false
    property string pending: ""
    property string nextPath: ""
    property string confirmDelete: ""
    property bool pendingRefresh:false
    readonly property bool busy: !!pending || worker.running || prefs.saving
    readonly property bool writing: pending === "apply" || pending === "undo"
    readonly property bool jayDraft: jay.modified > 0
    readonly property bool jayBlocked: jayDraft || !jay.ready || jay.loading
    readonly property bool canApply: !busy && !undoBlocked && !prefs.conflicted && prefs.ready && !prefs.preparing &&
        !!selected?.planToken && !!selected?.diff?.length && !(applyJay && selected.hasJay && jayBlocked)
    readonly property string status: pending === "inspect" ? I18n.t("Comparando com seu desktop…") :
        pending === "apply" ? I18n.t("Aplicando perfil…") : pending === "export" ? I18n.t("Salvando perfil…") :
        pending === "undo" ? I18n.t("Restaurando aparência…") :
        warnings.length ? warnings.map(w=>I18n.message(w)).join(" ") : I18n.message(notice) ||
        (undoBlocked && !jayDraft ? I18n.t("O último perfil inclui ajustes do Jay. Restaure-o numa sessão Jay antes de trocar de perfil.") : "")

    Connections {
        target: manager.jay
        function onBackendAvailableChanged(): void {
            if (manager.jay.backendAvailable) return
            manager.includeJayExport = false
            if (manager.applyJay) {
                manager.applyJay = false
                // The plan included native edits. Require fresh visual review.
                manager.selected = null
                manager.reviewing = false
            }
        }
    }
    onActiveChanged: {
        confirmDelete = ""
        if (!active) {
            // Success messages describe the previous visit, not the next one.
            // Keep actionable warnings until they are resolved.
            if (!failed) tell("", false)
            includePersonalAssets = false
            includeJayExport = false
            return
        }
        if (!busy) refresh()
        else pendingRefresh=true
    }
    onBusyChanged: if (!busy && pendingRefresh) {
        pendingRefresh=false
        if (active) Qt.callLater(function(){if (manager.active && !manager.busy) manager.refresh()})
    }
    function tell(message: var, error: bool): void {
        warnings = Array.isArray(message) ? message : []
        notice = warnings.length ? warnings.join(" ") : message
        failed = error
    }
    function start(payload: var): void {
        if (busy) return
        confirmDelete = ""
        pending = payload.op
        // A list/preview may become stale before the worker gets the lock.
        // Always send the current permission, also for a visual-only undo.
        worker.line = JSON.stringify(Object.assign({},payload,{allowJay:!jayBlocked}))
        worker.running = true
        watchdog.restart()
    }
    function refresh(): void {
        if (busy) return
        nextPath = selected?.path || ""
        start({op:"list"})
    }
    function exportNow(): void {
        if (busy || !prefs.ready || (includeJayExport && jayBlocked)) return
        if (!name.trim()) { tell("Dê um nome ao perfil para salvá-lo.", true); return }
        tell("", false)
        start({op:"export", name:name.trim(), includeAssets, includePersonalAssets,
               includeJay:includeJayExport, connector:jay.usedConnector || "", snapshot:prefs.exportState()})
    }
    function plan(op: string, path: string): var {
        return {op, path, includeBackdrop:applyBackdrop, includeJay:applyJay,
                connector:jay.usedConnector || "", snapshot:prefs.exportState()}
    }
    function inspect(path: string, keep: bool): void {
        if (busy) return
        const clean = path.trim()
        if (!clean) { tell("Escolha um arquivo TOML ou JSON.", true); return }
        if (!keep) {
            tell("", false)
            applyBackdrop = true
            applyJay = false
            reviewing = true
            selected = null
        }
        start(plan("inspect", clean))
    }
    function updatePlan(backdrop: bool, compositor: bool): void {
        if (!selected || busy || (compositor && jayBlocked)) return
        tell("", false)
        applyBackdrop = backdrop
        applyJay = compositor
        inspect(selected.path, true)
    }
    function apply(): void {
        if (!canApply) return
        const request = plan("apply", selected.path)
        request.planToken = selected.planToken
        start(request)
    }
    function undo(): void {
        if (!busy && !prefs.conflicted && canUndo && prefs.ready && !prefs.preparing && !undoBlocked) start({op:"undo"})
    }
    function remove(path: string): void {
        if (busy || !items.some(it=>it.path===path && it.managed)) return
        if (confirmDelete !== path) { confirmDelete = path; return }
        start({op:"delete",path})
    }
    function fail(op: string, why: string): void {
        nextPath = ""
        if (op === "inspect" || op === "apply") {
            input = selected?.path || input
            selected = null
            reviewing = false
        }
        tell(why || "Não foi possível concluir. Atualize a lista e tente de novo.", true)
    }
    function result(op: string, res: var): void {
        const details = res.warnings || []
        if (typeof res.canUndo === "boolean") {
            canUndo = res.canUndo
            undoRequiresJay = !!res.undoRequiresJay
            undoName = res.undoName || ""
        }
        if (op === "list") {
            items = res.items || []
            profilesDir = res.profilesDir || ""
            if (nextPath) {
                const path = nextPath
                nextPath = ""
                inspect(path, true)
            }
        } else if (op === "export") {
            name = ""
            nextPath = res.path
            applyBackdrop = true
            applyJay = false
            reviewing = true
            tell(details.length ? details : "Perfil salvo. Para compartilhar, envie a pasta inteira.", !!details.length)
            start({op:"list"})
        } else if (op === "inspect") {
            selected = res
        } else if (op === "apply" || op === "undo") {
            selected = null
            reviewing = false
            applyJay = false
            tell(details.length ? details : (op === "undo" ? "Aparência anterior restaurada." :
                "Perfil aplicado. Você pode desfazer a alteração."), !!details.length)
            prefs.reloadFromDisk()
            if ((res.appliedJay || res.jayRestored) && !jayDraft) jay.request("read")
        } else if (op === "delete") {
            selected = null
            reviewing = false
            tell("Perfil excluído.", false)
            start({op:"list"})
        }
    }

    Timer {
        id: watchdog
        interval: 30000
        onTriggered: {
            // Never cut off an atomic save in the middle of its transaction.
            if (worker.running) {
                manager.tell("A operação está demorando. Aguarde a conclusão antes de tentar de novo.", true)
                return
            }
            const op = manager.pending
            manager.pending = ""
            manager.fail(op, "O gerenciador de perfis não iniciou. Verifique a instalação do Python.")
        }
    }
    Process {
        id: worker
        property string line: ""
        command: [(Quickshell.env("ANANTA_PYTHON") || "python3"), "-B", Quickshell.shellPath("shell_profile.py"), "-"]
        stdinEnabled: true
        onStarted: { write(line + "\n"); line = "" }
        stdout: StdioCollector { id: response; waitForEnd: true }
        stderr: StdioCollector {}
        onExited: (code, signal) => {
            watchdog.stop()
            const op = manager.pending
            let res = null
            try { res = JSON.parse(response.text) } catch (_) {}
            // Defer chaining list → inspect until the old Process has stopped.
            Qt.callLater(function() {
                manager.pending = ""
                if (code !== 0 || signal || !res?.ok) manager.fail(op, res?.error || "")
                else manager.result(op, res)
            })
        }
    }
}
