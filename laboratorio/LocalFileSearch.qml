pragma ComponentBehavior: Bound

import QtQuick
import Quickshell
import Quickshell.Io
import "FileProvider.js" as Files

// One outstanding helper at a time. A changed session, menu, query or set of
// folders invalidates both the displayed rows and any pending permission check.
Scope {
    id: local
    required property bool active
    required property string query
    required property var setup
    required property int generation
    signal validated(string path)

    readonly property bool direct: active && query.trim().startsWith("/")
    readonly property var request: active ? Files.request(query,setup) : null
    readonly property string key: active ? JSON.stringify([query,generation,request]) : ""
    property int epoch: 0
    property int pending: -1
    property string target: ""
    property var answer: null
    property var matches: []
    property string problem: ""
    property bool partial: false
    readonly property bool busy: debounce.running || pending===epoch

    onKeyChanged: {
        ++epoch
        debounce.stop()
        watchdog.stop()
        matches=[]
        answer=null
        target=""
        problem=""
        partial=false
        if (worker.running) worker.running=false
        if (request) debounce.start()
    }

    function rows(text:string):var {
        if (!active || text!==query) return []
        if (problem && (direct || problem==="open")) return [status(problem==="open"
            ? I18n.t("Não foi possível abrir este item.") : I18n.t("Confira as pastas de busca nos ajustes."))]
        if (!direct) return matches
        if (!Files.folders(setup).length) return [status(I18n.t("Escolha uma pasta nos ajustes da busca."))]
        if (!request) return [status(I18n.t("Digite pelo menos duas letras ou números."))]
        if (!matches.length && busy) return [status(I18n.t("Procurando arquivos…"))]
        if (partial) return matches.concat(status(I18n.t("Busca parcial. Refine o nome para ver outros itens.")))
        return matches
    }
    function status(text:string):var {
        return {id:"local:status",kind:"status",name:text,symbol:"info",subtitle:""}
    }
    function start(path:string):void {
        if (!active || !request || pending!==-1) return
        pending=epoch
        answer=null
        problem=""
        target=path
        worker.stdinEnabled=true
        worker.running=true
        watchdog.restart()
    }
    function open(row:var):void {
        if (!active || !request || busy) return
        const path=Files.selected(row,matches,epoch)
        if (path) start(path)
    }

    Timer {
        id:debounce
        interval:175
        onTriggered: {
            if (local.pending!==-1) restart()
            else local.start("")
        }
    }
    Timer {
        id:watchdog
        interval:2000
        onTriggered: {
            if (local.pending===local.epoch) local.problem=local.target?"open":"search"
            if (worker.running) worker.running=false
            else local.pending=-1
        }
    }
    Process {
        id:worker
        command:[(Quickshell.env("ANANTA_PYTHON") || "python3"),"-ISB",Quickshell.shellPath("launcher_files.py")]
        stdout:SplitParser {
            onRead:line=>{
                if (local.pending!==local.epoch || !local.active) return
                try {local.answer=JSON.parse(line)} catch (_) {local.answer=null}
            }
        }
        stderr:StdioCollector {}
        onStarted:{
            if (local.pending===local.epoch && local.request && local.active) {
                const payload=local.target?{folders:local.request.folders,target:local.target}:local.request
                write(JSON.stringify(payload)+"\n")
            }
            stdinEnabled=false
        }
        onExited:code=>{
            watchdog.stop()
            const current=local.pending===local.epoch && local.active && !!local.request && !local.problem
            const result=local.answer
            const path=local.target
            local.pending=-1
            local.answer=null
            local.target=""
            if (!current) return
            if (code || result?.ok!==true) {
                local.problem=path?"open":"search"
                return
            }
            if (path) {
                if (local.matches.some(item=>item.filePath===path && item.epoch===local.epoch))
                    local.validated(path)
                return
            }
            local.matches=Files.rows(result.items,local.request,local.epoch)
            local.partial=result.partial===true
        }
    }
}
