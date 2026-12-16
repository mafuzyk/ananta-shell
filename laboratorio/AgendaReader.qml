pragma ComponentBehavior: Bound
import QtQuick
import Quickshell
import Quickshell.Io
import "Agenda.js" as Agenda

Scope {
    id:reader
    required property string period
    required property string path
    readonly property string key:path.startsWith("/") && period ? period+"|"+path:""
    property int version:0
    property int inFlight:-1
    property var rows:[]
    property string error:""
    property bool partial:false
    onKeyChanged:queue(false)
    function queue(refresh:bool):void {
        ++version
        if (!refresh) {rows=[];error="";partial=false}
        if (job.running) job.running=false
        if (key) settle.restart()
        else settle.stop()
    }
    Timer {
        id:settle
        interval:180
        onTriggered:{
            if (!reader.key) return
            if (job.running) {restart();return}
            const span=Agenda.range(reader.period)
            if (span.length!==2) return
            reader.inFlight=reader.version
            job.command=[(Quickshell.env("ANANTA_PYTHON") || "python3"),"-I","-S","-B",Quickshell.shellPath("calendar_events.py"),
                         "--local",reader.path,span[0],span[1]]
            job.running=true
            timeout.restart()
        }
    }
    Timer {
        id:timeout
        interval:8000
        onTriggered:if (job.running) {
            reader.inFlight=-1
            reader.error="timeout"
            job.running=false
        }
    }
    Process {
        id:job
        stdout:StdioCollector {id:reply;waitForEnd:true}
        stderr:StdioCollector {}
        onExited:code=>{
            timeout.stop()
            if (!reader.key || reader.inFlight!==reader.version) return
            let value
            try {value=JSON.parse(reply.text)} catch (_) {}
            if (code || !value?.ok || !Array.isArray(value.events)) {
                reader.error=value?.reason || "failed"
                reader.rows=[]
                return
            }
            reader.error=""
            reader.partial=!!value.partial
            reader.rows=value.events
        }
    }
}

