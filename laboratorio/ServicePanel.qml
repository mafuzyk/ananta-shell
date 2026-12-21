pragma ComponentBehavior: Bound
import QtQuick
import Quickshell
import Quickshell.Io

// Informational route, never an owner of a desktop service. A clipboard
// manager, portal or notification daemon isn't evidence of a usable action.
Item {
    id: panel
    required property var tools
    readonly property var ctx:tools.host.compositor
    readonly property var editor:tools.theme.nativeEditor
    readonly property string kind:parent?.objectName === "service-capture" ? tools.presented : tools.contentPage
    readonly property bool notices:kind==="notices"
    readonly property bool clipboard:kind==="clipboard"
    readonly property bool ready:!!tools.page && !tools.recording && ctx.hyprlandDesktop &&
        !tools.host.guard.locked && !tools.host.guard.secure
    readonly property bool canCheck:ready && ctx.role==="lab" &&
        /^[0-9a-f]{64}$/.test(ctx.identity?.workspaceStamp || "")
    readonly property bool editorReady:ready && editor?.hyprland===true && !!editor?.backendAvailable &&
        editor.ready && !editor.failure
    readonly property string shortcut:({notices:"Super+Shift+V",clipboard:"Super+V",capture:"Print",region:"Super+Shift+S"})[kind] || ""
    readonly property string keyState:editorReady ? editor.serviceKeys?.[kind] || "uncertain" : "uncertain"
    readonly property string title:notices?I18n.t("Notificações"):clipboard?I18n.t("Área de transferência"):
        kind==="region"?I18n.t("Selecionar região"):I18n.t("Capturar tela")
    readonly property string detail:notices ?
        I18n.t("Aqui aparecem apenas avisos da Ananta. Outros avisos dependem do serviço da sessão.") :
        clipboard ? I18n.t("A Ananta não lê nem salva suas cópias nesta sessão. Use seu gerenciador de histórico.") :
        I18n.t("Use a ferramenta de captura da sessão. A Ananta não iniciou uma captura.")
    readonly property string keyDetail:keyState==="occupied" ?
        I18n.t("%1 já está em uso. A Ananta preservou o atalho.",[shortcut]) :
        keyState==="unseen" ? I18n.t("%1 não apareceu na última leitura de atalhos.",[shortcut]) :
        I18n.t("Não foi possível confirmar o uso de %1.",[shortcut])
    property string result:"idle"
    readonly property string report: {
        if (result==="busy") return I18n.t("Verificando o serviço…")
        if (result==="external") return notices ? I18n.t("Outro serviço de avisos está registrado.") :
            clipboard ? I18n.t("Klipper detectado. O histórico não foi consultado.") :
            I18n.t("Portal detectado. A captura não foi testada.")
        if (result==="absent") return notices ? I18n.t("Nenhum serviço de avisos registrado.") :
            clipboard ? I18n.t("Klipper não detectado. Outros gerenciadores podem estar ativos.") :
            I18n.t("O portal da sessão não foi detectado.")
        if (result==="interrupted") return I18n.t("A verificação anterior não é mais válida.")
        return I18n.t("Serviço externo não confirmado.")
    }
    property string stamp:""
    property string target:""
    property int epoch:0
    property bool hadOwner:false
    function current():bool {
        return canCheck && target===kind && epoch===ctx.generation && stamp===ctx.identity.workspaceStamp
    }
    function reset():void {
        stamp=""
        hadOwner=false
        deadline.stop()
        probe.running=false
        result="idle"
    }
    onKindChanged: if (stamp) reset()
    readonly property string proofId:canCheck ? ctx.generation+":"+ctx.identity.workspaceStamp : ""
    onProofIdChanged: if (stamp && !current()) reset()
    function inspect():void {
        if (!canCheck || probe.running || result==="busy") return
        target=kind
        epoch=ctx.generation
        stamp=ctx.identity.workspaceStamp
        result="busy"
        deadline.start()
        probe.running=true
    }
    function answer(state:string):void {
        if (!current() || result!=="busy") return
        deadline.stop()
        result=hadOwner && state!=="external" ? "interrupted" : state
        hadOwner=state==="external"
    }
    Process {
        id:probe
        command:[(Quickshell.env("ANANTA_PYTHON") || "python3"),"-ISB",Quickshell.shellPath("adapters/hyprland/service_owner.py")]
        stdinEnabled:true
        stdout:StdioCollector { id:reply }
        stderr:StdioCollector {}
        onStarted: {
            if (!panel.current()) { running=false;return }
            write(JSON.stringify({target:panel.target,stamp:panel.stamp})+"\n")
        }
        onExited:(code,signal)=>{
            const state=reply.text.trim()
            panel.answer(!code && !signal && ["external","absent"].includes(state) ? state : "unknown")
        }
    }
    Timer {id:deadline;interval:1800;onTriggered:{probe.running=false;panel.answer("unknown")}}

    readonly property var buttons:[inspectButton,keys,close].filter(b=>b.visible && b.enabled)
    function enter():void { if (tools.page) close.forceActiveFocus(Qt.TabFocusReason) }
    function key(e:var):void {
        if (e.key===Qt.Key_Escape) {tools.dismiss();return}
        const index=buttons.findIndex(b=>b.activeFocus)
        if (e.key===Qt.Key_Tab || e.key===Qt.Key_Backtab) {
            const step=(e.key===Qt.Key_Backtab || (e.modifiers&Qt.ShiftModifier))?-1:1
            buttons[(index+step+buttons.length)%buttons.length]?.forceActiveFocus(Qt.TabFocusReason)
        } else if ([Qt.Key_Return,Qt.Key_Enter,Qt.Key_Space].includes(e.key) && !e.isAutoRepeat)
            buttons[index]?.click()
    }
    NoticeStyle {id:s;theme:panel.tools.theme;name:panel.notices?prefs.notificationSkin:prefs.controlsTheme}
    MouseArea {anchors.fill:parent;onClicked:panel.tools.dismiss()}
    Rectangle {
        width:Math.min(470,Math.max(260,panel.width-40))
        height:body.implicitHeight+42
        anchors.centerIn:parent
        radius:s.panelRadius
        color:s.backing
        border.color:s.lineColor
        scale: 1 - 0.035 * panel.tools.retreat
        transform: Translate { y: 10 * panel.tools.retreat }
        MouseArea {anchors.fill:parent}
        Column {
            id:body
            x:22;y:21;width:parent.width-44;spacing:12
            component Message:DeskLabel {
                theme:s.theme
                width:body.width;font.family:s.uiFont
                color:s.hint;size:14;weight:490
                wrapMode:Text.Wrap;maximumLineCount:5
                Accessible.role:Accessible.StaticText;Accessible.name:text
            }
            Message {objectName:"service-title";text:panel.title;size:s.titleSize;weight:650;color:s.text}
            Message {objectName:"service-detail";text:panel.detail;color:s.text;size:15}
            Rectangle {width:body.width;height:1;color:s.lineColor}
            Message {objectName:"service-owner";text:panel.report;color:s.text;weight:610}
            Message {objectName:"service-key";text:panel.keyDetail}
            Flow {
                width:body.width;spacing:8
                NoticeButton {
                    id:inspectButton;objectName:"service-check";paletteStyle:s
                    visible:panel.canCheck;enabled:panel.result!=="busy" && !probe.running
                    caption:I18n.t("Verificar serviço")
                    onClicked:panel.inspect()
                }
                NoticeButton {
                    id:keys;objectName:"service-keys";paletteStyle:s
                    visible:panel.editorReady;caption:I18n.t("Ver atalhos")
                    onClicked:if (panel.editorReady) panel.tools.action("keys",true)
                }
                NoticeButton {
                    id:close;objectName:"service-close";paletteStyle:s
                    caption:I18n.t("Fechar");filled:true
                    onClicked:panel.tools.dismiss()
                }
            }
        }
    }
}
