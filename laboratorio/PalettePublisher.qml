pragma ComponentBehavior: Bound
import QtQuick
import Quickshell
import Quickshell.Io

// Preview and export use the same immutable payload. Editing the palette,
// destinations or templates voids the old preview. No application config,
// path supplied by a theme, reload command or remote service is involved.
Scope {
    id:publisher
    required property var host
    readonly property var setup:host.profile.setup
    readonly property string directory:setup.paletteFolder || ""
    readonly property bool hidden:!!host.guard?.locked || !!host.guard?.secure || host.tools?.page==="lock-preview"
    readonly property bool busy:worker.running || pending!==""
    readonly property bool canWrite:!busy && !hidden && directory.startsWith("/") &&
        lastPreview===signature && !!files.length
    readonly property bool canUndo:!busy && !hidden && !!backupLocation && backupLocation===directory
    property string pending:""
    property string sending:""
    property string lastPreview:""
    property string backupLocation:""
    property var files:[]
    property string sample:""
    property string problem:""
    property string outcome:""
    readonly property string signature: {
        const palette=host.palette || {}
        const colors={}
        const surface=String(palette.surface || "#111118")
        const rgb=parseInt(surface.slice(1),16)
        const dark=(.2126*(rgb>>16)+.7152*((rgb>>8)&255)+.0722*(rgb&255))<128
        const target=setup.appTone==="palette" || !setup.appTone ? dark : setup.appTone==="dark"
        for(const key of ["primary","secondary","tertiary","source_color","on_primary","primary_container",
                           "surface","surface_container_highest","on_surface","error"]) {
            if (target!==dark && !["primary","secondary","tertiary","source_color"].includes(key)) continue
            const color=String(palette[key] || "")
            if (/^#[a-fA-F0-9]{6}$/.test(color)) colors[key]=color
        }
        return JSON.stringify({directory:directory,colors:colors,dark:target,formats:setup.appFormats || [],
                               templates:setup.templateFolder || ""})
    }
    readonly property string message: {
        if (busy) return I18n.t("Aguarde…")
        if (problem) {
            const notes={
                invalid:I18n.t("Confira os formatos e o caminho da pasta."),
                missing:I18n.t("A pasta escolhida não existe."),
                unsafe:I18n.t("Escolha uma pasta própria, sem links simbólicos."),
                conflict:I18n.t("Arquivos editados fora da Ananta foram preservados."),
                template:I18n.t("Confira a pasta de modelos e os nomes das cores."),
                permission:I18n.t("Sem permissão para usar essa pasta."),
                limit:I18n.t("Os modelos ultrapassam o limite de tamanho."),
                backup:I18n.t("Nenhuma exportação para desfazer.")
            }
            return notes[problem] || I18n.t("Não foi possível exportar o tema.")
        }
        if (outcome==="undo") return I18n.t("Exportação desfeita.")
        if (outcome==="write") return I18n.t("%1 arquivos salvos em %2").arg(files.length).arg(directory+"/Ananta")
        if (outcome==="preview") return files.join("   ·   ")
        return I18n.t("Confira os arquivos antes de exportar.")
    }
    function clear():void {sample="";outcome="";problem="";files=[];lastPreview=""}
    onSignatureChanged:clear()
    onHiddenChanged:if (hidden) clear()
    function run(action:string):void {
        if (busy || hidden || !["preview","write","undo"].includes(action) ||
                (action==="write" && !canWrite) || (action==="undo" && !canUndo)) return
        sending=signature
        pending=action
        problem=""
        worker.stdinEnabled=true
        worker.running=true
    }
    Process {
        id:worker
        command:[(Quickshell.env("ANANTA_PYTHON") || "python3"),"-ISB",Quickshell.shellPath("palette_export.py")]
        stdout:StdioCollector {id:result;waitForEnd:true}
        stderr:StdioCollector {}
        onStarted:{
            const data=JSON.parse(publisher.sending)
            data.action=publisher.pending
            write(JSON.stringify(data)+"\n")
            stdinEnabled=false
        }
        onExited:code=>{
            const action=publisher.pending
            publisher.pending=""
            const valid=publisher.sending===publisher.signature && !publisher.hidden
            publisher.sending=""
            if (!valid) return
            let value
            try {value=JSON.parse(result.text)} catch(_) {}
            publisher.clear()
            publisher.backupLocation=value?.canUndo?publisher.directory:""
            if (code || !value?.ok) {publisher.problem=value?.reason || "failed";return}
            publisher.outcome=action
            publisher.files=value.files || []
            if (action==="preview") {
                publisher.lastPreview=publisher.signature
                publisher.sample=value.preview || ""
            }
        }
    }
}

