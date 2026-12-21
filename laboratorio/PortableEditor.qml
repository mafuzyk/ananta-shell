pragma ComponentBehavior: Bound
import QtQuick
import Quickshell
import Quickshell.Io
import "SettingsCatalog.js" as Catalog

// One draft per attached session, shared by Material and the themed windows.
Scope {
    id: editor
    required property var theme
    readonly property string backend: theme.portableBackend
    readonly property string name: backend ? Catalog.entry(backend, "material").label : ""
    readonly property bool busy: worker.running
    readonly property bool modified: Object.keys(changes).length > 0
    readonly property var invalid: fields.filter(f => {
        if (!["int","float"].includes(f.type) || !Object.prototype.hasOwnProperty.call(changes,f.key)) return false
        const n=changes[f.key]
        return !Number.isFinite(n) || (f.type==="int" && !Number.isInteger(n)) || n<f.min || n>f.max
    })
    readonly property var groups: Array.from(new Set(fields.map(f => f.group)))
    property string group: ""
    property var fields: []
    property var changes: ({})
    property string revision: ""
    property string filename: ""
    property bool backup: false
    property string message: ""
    property bool failed: false
    property var request: null
    property bool confirming: false
    property int seconds: 15
    Timer {
        running: editor.confirming && editor.seconds > 0; interval:1000; repeat:true
        onTriggered: --editor.seconds
    }
    function respond(keep:bool):void {
        if (!confirming) return
        confirming=false
        worker.write(keep ? "keep\n" : "cancel\n")
    }

    function value(field: var): var {
        return Object.prototype.hasOwnProperty.call(changes, field.key) ? changes[field.key] : field.value
    }
    function edit(field: var, value: var): void {
        if (busy) return
        const next = Object.assign({}, changes)
        if (field.key === "column_default_width_mode") {
            if (value !== "Fixo") delete next.column_default_fixed
            if (value !== "Proporção") delete next.column_default_proportion
        }
        if (value === field.value) delete next[field.key]
        else next[field.key] = value
        changes = next
        message = ""
    }
    function run(action: string): void {
        if (busy || !backend || !theme.model.compositor.canEditPortableSettings ||
            (action === "save" && (!modified || invalid.length))) return
        request = {backend, action, revision, changes, outputs:theme.model.compositor.outputs.map(o=>o.name)}
        message = ""
        worker.running = true
    }
    function complete(text: string): void {
        if (request.backend !== backend) return
        let result
        try { result = JSON.parse(text) } catch (_) { result = null }
        failed = !result?.ok
        if (failed) {
            message = result?.error || "Não foi possível acessar ou validar a configuração."
            return
        }
        fields = result.fields
        if (!groups.includes(group)) group = groups[0] || ""
        changes = ({})
        revision = result.revision
        filename = result.filename
        backup = result.backup
        message = request.action === "read" ? "" : result.reverted ?
            (result.live ? "Alterações revertidas." : "Arquivo restaurado. Entre na sessão novamente para aplicar.") : result.live ? "Configuração salva." :
            "Arquivo salvo. Entre na sessão novamente para aplicar."
    }
    Process {
        id: worker
        stdinEnabled: true
        command: [Quickshell.env("ANANTA_PYTHON") || "python3", "-ISB",
                  Quickshell.shellPath("adapters/wayland/settings.py")]
        onStarted: write(JSON.stringify(editor.request) + "\n")
        property string reply: ""
        stdout: SplitParser {
            onRead: line => {
                if (line === '{"confirm":true}') {
                    editor.seconds=15
                    editor.confirming=true
                } else worker.reply=line
            }
        }
        onExited: {
            editor.confirming=false
            editor.complete(reply)
            reply=""
        }
    }
}
