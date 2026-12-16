pragma ComponentBehavior: Bound
import QtQuick
import Quickshell
import Quickshell.Io
import "RecordRules.js" as Rules

Scope {
    id: cast
    required property var tools
    readonly property var prefs: tools.prefs
    readonly property var host: tools.host
    readonly property var context: host.compositor
    readonly property string helper: Quickshell.env("ANANTA_RECORDER") || ""
    readonly property bool allowed: Rules.allowed({
        backend:context?.backend,role:context?.role,valid:context?.identityValid,
        desktop:tools.services.desktop,attached:tools.capture.attached,
        helper:helper, nested:!!Quickshell.env("MAFU_NESTED"),
        locked:host.guard.locked || host.guard.secure || tools.page==="lock-preview"
    })
    readonly property bool available: allowed && !tools.recording && !tools.capture.busy && !busy
    readonly property bool busy: job!==null || worker.running
    readonly property bool active: startedAt>0 && worker.running
    readonly property bool validScreen: !job || Quickshell.screens.some(s=>s===job.screen && Rules.matches(job,s))
    readonly property string corner:prefs.setup.recordCorner || "tr"
    readonly property string time:Rules.duration(elapsed)
    readonly property string explanation: !helper ? I18n.t("Instale wf-recorder e reinicie a shell.") :
        !allowed ? I18n.t("Gravação indisponível nesta sessão.") :
        tools.capture.busy ? I18n.t("Aguarde a captura terminar.") :
        I18n.t("Vídeos / Ananta") + "   ·   " + (tools.output?.name || "")
    property var job:null
    property int remaining:0
    property double startedAt:0
    property int elapsed:0
    property bool finishing:false
    property bool saving:false
    property var reply:null
    property string lastFile:""

    // A menu or IPC invocation only opens the picker. The button or the
    // selection in that picker is the sole entry point for a recording.
    function take(box:var):void {
        if (!available || !tools.videoMode || !["capture","region"].includes(tools.page)) return
        if ((tools.page==="region") !== (box!==null)) return
        const plan=Rules.plan(tools.output,box,prefs.setup,
            "Ananta-"+Qt.formatDateTime(new Date(),"yyyyMMdd-HHmmss-zzz"))
        if (!plan) return
        job=plan
        remaining=tools.capture.delay
        elapsed=0
        startedAt=0
        finishing=saving=false
        reply=null
        tools.forgetCaptureOrigin()
        tools.dismiss()
        tools.settle()
        host.notices.hideBanner()
        if (remaining>0) timer.restart()
        else unmap.restart()
    }
    function finish(save:bool):void {
        if (!job || finishing) return
        unmap.stop()
        timer.stop()
        remaining=0
        if (!worker.running) {
            job=null
            return
        }
        finishing=true
        saving=save && active
        if (worker.processId>0) worker.write(saving?"stop\n":"cancel\n")
    }
    function receive(line:string):void {
        let data
        try {data=JSON.parse(line)} catch(e) {finish(false);return}
        if (!data || !job) return
        if (data.event==="started" && !finishing) {
            startedAt=Date.now()
            timer.restart()
        } else if (data.event==="done") reply=data
    }
    onAllowedChanged: if (!allowed && job) finish(false)
    onValidScreenChanged: if (!validScreen && job) finish(active)
    Timer {
        id:unmap;interval:200
        onTriggered: {
            if (!cast.job || !cast.allowed || !cast.validScreen || cast.tools.page || cast.host.expanded ||
                cast.tools.recording || cast.tools.capture.busy) {cast.finish(false);return}
            worker.command=[(Quickshell.env("ANANTA_PYTHON") || "python3"),"-B",Quickshell.shellPath("screen_record.py")].concat(cast.job.args)
            worker.running=true
        }
    }
    Timer {
        id:timer
        interval:1000;repeat:true
        onTriggered: {
            if (cast.remaining>0) {
                if (--cast.remaining===0) { stop();unmap.restart() }
                return
            }
            cast.elapsed=Math.max(0, Math.floor((Date.now()-cast.startedAt)/1000))
            if (cast.elapsed >= 60 * (cast.prefs.setup.recordLimit || 119)) cast.finish(true)
        }
    }
    Process {
        id:worker
        stdinEnabled:true
        onStarted: if (cast.finishing) write("cancel\n")
        stdout:SplitParser {onRead:line=>cast.receive(line)}
        stderr:StdioCollector {}
        onExited: {
            timer.stop()
            const result=cast.reply || {}
            cast.job=null
            cast.finishing=cast.saving=false
            cast.elapsed=cast.startedAt=cast.remaining=0
            if (!cast.allowed || result.reason==="cancelled") return
            cast.lastFile=result.ok && result.path || ""
            const why=result.reason==="save"?I18n.t("Verifique a pasta de vídeos."):
                result.reason==="busy"?I18n.t("Já existe uma gravação ativa."):
                result.reason==="timeout"?I18n.t("Limite de gravação atingido."):
                I18n.t("Verifique o wf-recorder e a permissão de captura.")
            cast.host.notices.feedback(result.ok?I18n.t("Gravação salva"):I18n.t("Falha ao gravar"),
                result.ok?cast.lastFile.split("/").slice(-2).join("/"):why)
        }
    }
    Loader {
        active:cast.allowed && !!cast.job && cast.validScreen && (cast.remaining>0 || worker.running)
        onActiveChanged:if (active) setSource("RecordingIndicator.qml",{cast:cast}); else source=""
        onStatusChanged:if (status===Loader.Error) cast.finish(false)
    }
}
