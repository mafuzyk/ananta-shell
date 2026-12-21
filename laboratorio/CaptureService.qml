pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls as Controls
import Quickshell
import Quickshell.Io
import Quickshell.Wayland
import "PixelColors.js" as PixelColors

Scope {
    id: capture
    required property var tools
    readonly property bool embedded: Quickshell.env("MAFU_NESTED") === "1" && !!Quickshell.env("ANANTA_PREVIEW_JAY")
    readonly property bool attached: tools.services.desktop && (tools.host.compositor.hyprlandDesktop ||
        (tools.host.compositor.portableDesktop && tools.host.compositor.backend !== "niri")) &&
        tools.host.compositor.role==="attached" && !!tools.prefs.setup.captureHyprland
    readonly property bool available: (tools.host.jayServices || attached) && (embedded ?
        Quickshell.screens.length === 1 && !!tools.output?.name?.startsWith("EmbeddedWindow-")
        : !!Quickshell.env("ANANTA_GRIM"))
    // Both grim and the embedded Jay screenshot provide a whole PNG.
    // Only the legacy CLI --region path uses FFmpeg for a Jay crop.
    readonly property bool canRegion: available
    readonly property bool canCopy: !!Quickshell.env("ANANTA_WL_COPY")
    // Only a user-confirmed screenshot started over the clipboard can include
    // that view. Never reveal clipboard contents to a previous timer or sampler.
    readonly property bool blocked: !available || tools.host.guard.locked || tools.host.guard.secure ||
        tools.recording || tools.page === "lock-preview" ||
        (tools.page === "clipboard" && request?.origin !== "clipboard")
    readonly property bool busy: request !== null || worker.running
    property string destination: tools.prefs.setup.captureDestination==="both" && !canCopy ? "save" :
                                  tools.prefs.setup.captureDestination || "save"
    property bool cursor: !embedded && !!tools.prefs.setup.capturePointer
    readonly property string fileFormat: embedded ? "png" : (tools.prefs.setup.captureFormat || "png")
    readonly property string folder: embedded ? "" : (tools.prefs.setup.captureFolder || "")
    property bool review: !!tools.prefs.setup.captureReview
    property int delay: tools.prefs.setup.captureDelay || 0
    property string sourcePath:""
    // The worker owns the PNG until cancellation or submission. The editor
    // only receives the cropped descriptor, never this full-screen image.
    property var frozenFrame: null
    property var pendingCrop: null
    property bool cropSent: false
    readonly property bool selecting: !!request?.freeze && !cropSent
    readonly property bool sameScreen: !request || Quickshell.screens.some(s =>
        s === request.screen && s.name === request.name && s.width === request.width &&
        s.height === request.height && s.x === request.x && s.y === request.y &&
        s.devicePixelRatio === request.scale)
    onSameScreenChanged: {
        if (sameScreen || !selecting) return
        // Cancelling clears request, which is itself a dependency of
        // sameScreen. Do it after this binding finishes, for this shot only.
        const job = request
        Qt.callLater(() => {
            if (job === request && selecting && !sameScreen) screenChanged()
        })
    }
    property bool submitting:false
    property var reply: ({})
    readonly property bool sampling: !!request?.sample
    readonly property bool keepColors: available && !tools.host.guard.locked && !tools.host.guard.secure &&
        tools.page!=="lock-preview" && !!tools.prefs.setup.colorHistory
    readonly property int colorLimit: tools.prefs.setup.colorCount || 12
    property var colors: []
    onKeepColorsChanged: if (!keepColors) colors=[]
    onColorLimitChanged: if (colors.length>colorLimit) colors=colors.slice(0,colorLimit)
    function picked(hex:string, text:string):void {
        if (!sampling || !sourcePath || !worker.running || submitting || blocked || tools.page!=="annotate") return
        const color=PixelColors.normalizeHex(hex)
        if (!color || !["hex","rgb","hsl"].some(fmt=>text===PixelColors.formatColor(color,fmt))) return
        submitting=true
        Quickshell.clipboardText=text
        if (keepColors) colors=PixelColors.cleanHistory([color].concat(colors)).slice(0,colorLimit)
        worker.write("close\n")
    }
    function submit(operations:var):void {
        if (sampling || !sourcePath || !worker.running || !request || submitting || blocked || tools.page!=="annotate") return
        submitting=true
        worker.write(JSON.stringify({operations:operations})+"\n")
    }
    function receive(line:string):void {
        if (!request || blocked) return
        let data
        try {data=JSON.parse(line)} catch (_) {cancel();return}
        const frozen = data.event === "frozen"
        if (!frozen && data.event!=="preview") {reply=data;return}
        const path=String(data.source || "")
        if ((frozen ? !selecting || !!frozenFrame : !request.edit || selecting) || !worker.processId ||
                !path.startsWith("/proc/"+worker.processId+"/fd/") || !/^\/proc\/\d+\/fd\/\d+$/.test(path) ||
                !sameScreen || !Number.isInteger(data.width) || !Number.isInteger(data.height) ||
                data.width < 1 || data.height < 1 || data.width * data.height > 40000000) {
            cancel()
            return
        }
        if (frozen) {
            frozenFrame = data
            if (request.deferred) {
                tools.preferredOutput = request.screen
                tools.open("region", true)
                tools.preferredOutput = null
            }
            if (tools.page !== "region" || tools.output !== request?.screen) cancel()
            else if (pendingCrop) take(pendingCrop)
            return
        }
        sourcePath=path
        tools.preferredOutput=request.screen
        tools.open("annotate",true)
        tools.preferredOutput=null
        if (tools.page!=="annotate") cancel()
    }
    Connections {
        target:capture.tools
        function onPageChanged():void {
            const job = capture.request
            if (!job) return
            const page = capture.tools.page
            if (capture.selecting) {
                const expected = job.deferred && !capture.frozenFrame ? job.origin : "region"
                if (page !== expected) capture.cancel()
            } else if (capture.sourcePath) {
                if (page !== "annotate") capture.cancel()
            } else if (job.origin && page !== job.origin) {
                // The user left the original panel while a delayed shot or
                // the review process was pending. Do not reopen it later.
                capture.cancel()
            }
        }
    }
    property int remaining: 0
    property var request: null
    property string lastFile: ""
    property string result: ""
    onBlockedChanged: if (blocked) cancel()

    function cancel(): void {
        const closeRegion = selecting && tools.page === "region"
        countdown.stop()
        remaining = 0
        wait.stop()
        request = null
        frozenFrame = null
        pendingCrop = null
        cropSent = false
        sourcePath=""
        submitting=false
        if (closeRegion) tools.finishCaptureOverlay()
        else if (tools.page==="annotate") tools.dismiss()
        if (worker.running) worker.running = false
    }
    function freeze(fromPanel:bool):void {
        begin(true, false, fromPanel)
        if (!selecting && tools.page === "region") tools.finishCaptureOverlay()
    }
    function cropPixels(rectangle:var):var {
        return PixelColors.frozenRegion(rectangle, request, frozenFrame)
    }
    function take(rectangle: var): void {
        if (tools.page === "capture" && !rectangle) {
            begin(false, false, false)
            return
        }
        if (tools.page !== "region" || !selecting || blocked) return
        if (!sameScreen || tools.output !== request.screen) { screenChanged(); return }
        // A very short drag can end while grim is still encoding the frame.
        if (!frozenFrame) { pendingCrop = rectangle; return }
        if (!worker.running) return
        const pixels = cropPixels(rectangle)
        if (!pixels) return
        cropSent = true
        frozenFrame = null
        pendingCrop = null
        worker.write(JSON.stringify({region:pixels})+"\n")
        tools.finishCaptureOverlay()
    }
    function pickColor():void {
        if (blocked || busy || tools.screencast?.busy || tools.host.folderDialog) {
            if (!tools.host.guard.locked && !tools.host.guard.secure && tools.page!=="lock-preview")
                tools.host.notices.feedback(I18n.t("Conta-gotas indisponível"),!available ?
                    I18n.t("Ative a captura de tela na sessão para escolher uma cor.") :
                    I18n.t("Espere a captura ou gravação terminar."))
            return
        }
        if (tools.host.expanded) tools.host.expanded=false
        begin(false, true, false)
    }
    function begin(freezeArea:bool, sample:bool, fromPanel:bool):void {
        // A region always belongs to the monitor that owns the selection
        // overlay, including a panel opened on a different monitor.
        const output = freezeArea ? tools.output :
            tools.preferredOutput || tools.output || tools.host.output || Quickshell.screens[0]
        if (tools.screencast?.busy || !available || !output?.name || busy || blocked) return
        if (!sample && destination==="copy" && !canCopy) {
            tools.host.notices.feedback(I18n.t("Não foi possível copiar a imagem."),I18n.t("Instale wl-copy ou escolha salvar."))
            return
        }
        reply=({})
        const command = [Quickshell.env("ANANTA_PYTHON") || "python3", "-B", Quickshell.shellPath("screenshot.py"),
                         output.name]
        if (sample) command.push("--sample")
        else {
            command.push("--destination",destination)
            if (review) command.push("--edit")
            if (!embedded && destination!=="copy") {
                command.push("--format", fileFormat, "--quality", String(tools.prefs.setup.captureQuality || 90))
                if (folder) command.push("--directory", folder)
            }
        }
        if (embedded) command.push("--preview-size", String(output.width), String(output.height))
        else if (!sample && cursor) command.push("--cursor")
        if (freezeArea) command.push("--freeze")
        remaining = sample ? 0 : delay
        request = {sample:sample, edit:sample || review, origin:sample ? "" : tools.backdrop,
                   freeze:freezeArea, deferred:remaining>0, scale:output.devicePixelRatio,
                   name: output.name, screen: output, width: output.width, height: output.height,
                   x: output.x, y: output.y, command: command}
        if (sample) {
            tools.dismiss()
            tools.settle()
        } else if (!freezeArea || remaining) {
            tools.finishCaptureOverlay()
        }
        if (tools.host.notices.banner?.id === "ananta-feedback")
            tools.host.notices.hideBanner()
        if (remaining) countdown.restart()
        else if (freezeArea && !fromPanel) startWorker()
        else wait.restart()
    }
    function screenChanged():void {
        cancel()
        if (!blocked) tools.host.notices.feedback(I18n.t("Captura cancelada"), I18n.t("A tela mudou. Selecione a área de novo."))
    }
    function startWorker():void {
        wait.stop()
        if (!request || blocked || worker.running) return
        if (!sameScreen) { screenChanged(); return }
        worker.command = request.command
        worker.running = true
    }
    function panelCleared():void {
        if (selecting && !request.deferred && wait.running) startWorker()
    }
    Timer {
        id: countdown
        interval: 1000
        repeat: true
        onTriggered: {
            if (--capture.remaining > 0) return
            stop()
            wait.restart()
        }
    }
    // A small, non-focus-stealing cancel target leaves apps usable during the delay.
    LazyLoader {
        active: capture.remaining > 0 && !capture.blocked && !!capture.request?.screen
        PanelWindow {
            id: timerWindow
            screen: capture.request?.screen || null
            anchors.top: true
            margins.top: 12 + capture.tools.prefs.panelInset("top")
            implicitWidth: cancelButton.implicitWidth
            implicitHeight: 46
            color: "transparent"
            exclusionMode: ExclusionMode.Ignore
            WlrLayershell.layer: WlrLayer.Overlay
            WlrLayershell.keyboardFocus: WlrKeyboardFocus.None
            WlrLayershell.namespace: "ananta-contagem"
            DesktopSurface { id: skin; theme: capture.tools.theme; name: capture.tools.prefs.controlsTheme }
            Controls.AbstractButton {
                id: cancelButton
                anchors.fill: parent
                implicitWidth: line.implicitWidth + 32
                hoverEnabled: true
                Accessible.name: I18n.t("Cancelar captura")
                background: Rectangle {
                    radius: skin.material ? height/2 : skin.curve
                    color: cancelButton.hovered ? skin.ui.accent : skin.ui.panelColor
                    border.color: Qt.alpha(skin.ui.ink, .22)
                }
                contentItem: Item {
                    Row {
                        id: line
                        anchors.centerIn: parent
                        spacing: 11
                        readonly property color ink: cancelButton.hovered ? skin.ui.accentText : skin.ui.ink
                        Text {
                            text: "timer"; font.family: capture.tools.theme.symbolFamily
                            font.features: ({"liga":1}); font.pixelSize: 20
                            color: cancelButton.hovered ? line.ink : skin.ui.accent
                            anchors.verticalCenter: parent.verticalCenter
                        }
                        Text {
                            text: I18n.t("Captura em %1 s").arg(capture.remaining)
                            font.family: skin.ui.family; font.weight: 580; font.pixelSize: 15
                            color: line.ink; anchors.verticalCenter: parent.verticalCenter
                        }
                        Text {
                            text: "close"; font.family: capture.tools.theme.symbolFamily; font.pixelSize: 18
                            font.features: ({"liga":1}); color: line.ink
                            anchors.verticalCenter: parent.verticalCenter
                        }
                    }
                }
                onClicked: capture.cancel()
            }
        }
    }
    Timer {
        id: wait
        // Fallback if the picker doesn't swap a frame. A direct region
        // shortcut starts synchronously and never waits for this timer.
        interval: capture.selecting ? 80 : capture.tools.prefs.motion ? 260 : 90
        onTriggered: capture.startWorker()
    }
    Process {
        id: worker
        stdinEnabled:true
        stdout: SplitParser { onRead: line=>capture.receive(line) }
        stderr: StdioCollector {}
        onExited: {
            if (!capture.request || capture.blocked) return
            const sample=capture.sampling, copied=sample && capture.submitting
            const closeRegion = capture.selecting && capture.tools.page === "region"
            capture.request = null
            capture.frozenFrame = null
            capture.pendingCrop = null
            capture.cropSent = false
            const data=capture.reply
            capture.sourcePath=""
            capture.submitting=false
            if (closeRegion) capture.tools.finishCaptureOverlay()
            else if (capture.tools.page==="annotate") capture.tools.dismiss()
            if (sample) {
                capture.result = copied ? I18n.t("Cor copiada") : I18n.t("Não foi possível capturar a tela.")
                capture.tools.host.notices.feedback(capture.result,"")
                return
            }
            capture.lastFile = data.path || ""
            capture.result = !data.ok && data.copied ? I18n.t("Captura copiada, mas não foi salva") :
                !data.ok ? I18n.t("Não foi possível capturar a tela.") :
                data.path && data.copied ? I18n.t("Captura salva e copiada") :
                data.path ? I18n.t("Captura salva") : I18n.t("Captura copiada")
            const note = data.reason === "review" ? I18n.t("Não foi possível aplicar as anotações. A imagem original foi descartada.") :
                data.reason === "format" ? I18n.t("Não foi possível converter a imagem. Confira o ImageMagick ou escolha PNG.") :
                data.reason === "save" ? I18n.t("Verifique a pasta de imagens.") :
                data.reason === "copy" ? I18n.t("Não foi possível copiar a imagem.") :
                !data.ok ? (capture.embedded ? I18n.t("Confira o tamanho da janela e tente de novo.") :
                    (capture.attached ? I18n.t("Confira o grim e a permissão do Hyprland.") : I18n.t("Confira o grim e a permissão do Jay."))) :
                data.path && capture.embedded ? I18n.t("O arquivo será apagado ao fechar a prévia.") :
                data.path ? data.path.split("/").slice(-2).join("/") : data.width + " × " + data.height
            capture.tools.host.notices.feedback(capture.result, note)
        }
    }
}
