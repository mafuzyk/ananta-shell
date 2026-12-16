pragma ComponentBehavior: Bound
import QtQuick
import Quickshell
import Quickshell.Io
import "NoteRules.js" as NoteRules

// Coalesce user edits while one local operation is running. A shared
// profile lock in the backend serializes writers. Only touched top-level
// values are sent over stdin, based on the exact raw values we read.
Scope {
    id: store
    required property var owner
    property var derivedFields: ({})
    property var disk: ({})
    property var baseline: ({})
    property string revision: ""
    property bool stale: false
    property bool conflict: false
    property int retries: 0
    property bool queued: false
    property var batch: null
    // A submitted note is private to the writer until its exact batch commits.
    // A previous operation can still be in flight when the editor submits it.
    property var pendingNotes: null
    property bool refreshingNotes: false
    signal notesFinished(bool ok)
    signal notesOutdated()
    readonly property bool busy: queued || !!batch || writer.running || defer.running || !!pendingNotes

    function loaded(raw:string):void {
        revision=Qt.md5(raw)
        disk=raw ? JSON.parse(raw) : {}
        baseline=raw ? owner.snapshotLocal() : {}
        stale=false
        conflict=false
        retries=0
    }
    function waitingProfile():bool {
        return !!owner.host.profiles?.writing
    }
    function schedule():bool {
        if (!owner.ready || conflict) return false
        queued=true
        resume()
        return true
    }
    function resume():void {
        if (!queued || batch || refreshingNotes || defer.running || writer.running || conflict || !owner.ready || waitingProfile()) return
        defer.start()
    }
    Connections {
        target: store.owner.host.profiles || null
        function onWritingChanged():void { if (!store.owner.host.profiles?.writing) store.resume() }
    }
    Connections {
        target: store.owner
        function onReadyChanged():void { if (store.owner.ready) store.resume() }
    }
    function saveNotes(next:var):bool {
        if (pendingNotes || !schedule()) return false
        pendingNotes=next.slice()
        return true
    }
    function completeNotes(ok:bool):void {
        if (!pendingNotes) return
        if (ok) owner.notes=pendingNotes
        pendingNotes=null
        notesFinished(ok)
    }
    // Rebase only this field. Reloading the whole profile here would discard
    // unrelated, possibly unsaved settings from this window.
    function refreshNotes(raw:string):void {
        try {
            const current=JSON.parse(raw)
            if (current.version!==1 || ("notes" in current && !Array.isArray(current.notes)))
                throw Error("invalid notes")
            if ("notes" in current) disk.notes=current.notes
            else delete disk.notes
            baseline.notes=NoteRules.readNotes(current.notes)
            owner.notes=baseline.notes
            owner.error=""
        } catch (_) {
            conflict=true
            owner.error="Não consegui ler as preferências da shell."
            queued=false
        }
        refreshingNotes=false
        if (queued) defer.start()
        completeNotes(false)
    }
    function flush():void {
        if (batch || writer.running || conflict || refreshingNotes) return
        if (!queued) {
            if (stale) owner.reloadFromDisk()
            return
        }
        if (!owner.ready || waitingProfile()) return
        queued=false
        const next=owner.snapshotLocal(), changes={}
        if (pendingNotes) next.notes=pendingNotes
        for (const field of Object.keys(next)) {
            const missingDerived = derivedFields[field] && !Object.prototype.hasOwnProperty.call(disk,field)
                && derivedFields[field].some(key => next[key] !== baseline[key])
            if (!(field==="notes" && pendingNotes) && !missingDerived && JSON.stringify(next[field])===JSON.stringify(baseline[field])) continue
            const before=Object.prototype.hasOwnProperty.call(disk,field)
                ? {present:true,value:disk[field]} : {present:false}
            changes[field]={before,after:{present:true,value:next[field]}}
        }
        if (!Object.keys(changes).length) {
            if (stale) owner.reloadFromDisk()
            return
        }
        batch={next,changes,notes:pendingNotes}
        writer.running=true
    }
    function finish(result:var):void {
        if (!batch) return
        if (result?.busy && retries<5) {
            retries++
            queued=true
            batch=null
            defer.start()
            return
        }
        if (!result?.ok) {
            retries=0
            if (batch.notes && result?.conflict && result.conflictKeys?.length===1 && result.conflictKeys[0]==="notes") {
                refreshingNotes=true
                queued=queued || Object.keys(batch.changes).length>1
                batch=null
                notesOutdated()
                return
            }
            queued=false
            conflict=!!result?.conflict
            owner.error=conflict ? "Outra janela alterou a mesma preferência. Seu rascunho está aqui, mas não foi salvo." :
                result?.error || "Não foi possível salvar as preferências."
            completeNotes(false)
            batch=null
            return
        }
        stale=stale || revision!==result.previousRevision
        revision=result.revision
        baseline=batch.next
        for (const field of Object.keys(batch.changes)) disk[field]=batch.next[field]
        owner.error=""
        retries=0
        if (batch.notes) completeNotes(true)
        if (queued || stale) defer.start()
        batch=null
    }
    Timer {
        id:defer
        interval:store.retries ? 45*(1<<store.retries) : 32
        onTriggered:store.flush()
    }
    Process {
        id:writer
        stdinEnabled:true
        command:[(Quickshell.env("ANANTA_PYTHON") || "python3"),"-B",Quickshell.shellPath("shell_profile.py"),"-"]
        onStarted:write(JSON.stringify({op:"saveLocal",changes:store.batch.changes})+"\n")
        stdout:StdioCollector {id:response;waitForEnd:true}
        stderr:StdioCollector {}
        onExited:(code,signal)=>{
            let result=null
            try { result=JSON.parse(response.text) } catch (_) {}
            if (signal || (code!==0 && result?.ok)) result=null
            Qt.callLater(function(){store.finish(result)})
        }
    }
}
