pragma ComponentBehavior: Bound
import QtQuick
import Quickshell
import Quickshell.Io
import "DayCycle.js" as DayCycle

// One owner per output, retained when the panel closes. Unplugging a
// monitor destroys its Process and releases that output's Wayland LUT.
Scope {
    id: device
    required property var tools
    required property var modelData
    readonly property string name: modelData?.name || ""
    readonly property bool validOutput: !!name &&
        !/^(VO-|WL-|VIRTUAL|HEADLESS|WAYLAND-|X11-|WRITEBACK|NOOP|DUMMY|FALLBACK|UNKNOWN)/i.test(name)
    readonly property bool jayHardware: tools.host.jayServices && Quickshell.env("ANANTA_HARDWARE") === "1" &&
        !Quickshell.env("MAFU_NESTED")
    readonly property bool dailyHardware: tools.host.hyprlandDaily === true &&
        !tools.host.jayServices &&
        tools.host.compositor?.identityValid === true &&
        tools.host.compositor?.backend === "hyprland" &&
        tools.host.compositor?.role === "attached" &&
        tools.host.compositor?.hyprlandDesktop === true &&
        Quickshell.env("ANANTA_DAILY") === "1" &&
        Quickshell.env("ANANTA_HARDWARE") === "1" &&
        Quickshell.env("ANANTA_SESSION_BACKEND") === "hyprland" &&
        Quickshell.env("ANANTA_SESSION_ROLE") === "attached" &&
        Quickshell.env("ANANTA_DESKTOP") === "1" &&
        !Quickshell.env("MAFU_NESTED") && !Quickshell.env("WAYLAND_SOCKET") &&
        !Quickshell.env("JAY_SHELL_SESSION")
    readonly property bool hardware: (jayHardware || dailyHardware) && validOutput
    readonly property string helper: Quickshell.env("ANANTA_GAMMA_HELPER") || ""
    // Per-output gamma (wlr-gamma-control) requires opt-in hardware and a
    // verified helper binary. Nothing touches the LUT until the user acts.
    readonly property bool canAdjust: hardware && helper.startsWith("/")
    // Keep the request in flight until its complete stdout has been consumed.
    // Process.running can drop before the deferred handler processes a burst.
    property string lightAction: ""
    readonly property bool lightBusy: !!lightAction || backlight.running
    property int brightness: -1
    property string backend: ""
    property string reason: ""
    property int pendingStep: 0
    property int pendingValue: -1
    readonly property string lightStatus: {
        if (!hardware && tools.host.hyprlandDaily && validOutput && Quickshell.env("ANANTA_HARDWARE")!=="1")
            return I18n.t("Ative Telas e histórico no instalador e entre novamente no Hyprland.")
        if (!hardware) return I18n.t("O brilho físico só funciona na sessão dedicada.")
        if (lightBusy) return I18n.t("Consultando o monitor…")
        if (reason === "unconfirmed") return brightness >= 0 ?
            I18n.t("Sem confirmação. Última leitura: %1%.", [brightness]) :
            I18n.t("O monitor não confirmou o brilho.")
        if (reason === "permission") return I18n.t("Sem permissão para ajustar este monitor.")
        if (reason === "busy") return I18n.t("Monitor ocupado. Tente de novo.")
        if (reason === "timeout") return I18n.t("O monitor não respondeu a tempo.")
        if (brightness < 0 || reason) return I18n.t("Brilho indisponível. Confira o DDC/CI ou a luz de fundo.")
        return backend === "ddc" ? "DDC/CI" : I18n.t("Luz de fundo")
    }
    function light(action: string, value: int): void {
        if (tools.host.guard.locked || tools.host.guard.secure) return
        if (!hardware) {
            if (action !== "read") tools.host.notices.feedback(I18n.t("Brilho"), lightStatus)
            return
        }
        if (lightBusy) {
            if (action === "set") { pendingStep = 0; pendingValue = value }
            if (action === "step") pendingStep = Math.min(25,Math.max(-25,pendingStep + value))
            return
        }
        sendLight(action, value)
    }
    function dropPendingLight(): void {
        pendingStep = 0
        pendingValue = -1
    }
    function sendLight(action: string, value: int): void {
        if (!hardware || protectedScreen || backlight.running) return
        lightAction = action
        const command = [(Quickshell.env("ANANTA_PYTHON") || "python3"), "-B", Quickshell.shellPath("display_light.py"), action, name]
        if (action !== "read") command.push(String(value))
        backlight.command = command
        backlight.running = true
    }
    function finishLight(): void {
        const action = lightAction
        let reply = null
        try { reply = JSON.parse(response.text) } catch (_) {}
        const valid = reply?.ok === true && Number.isInteger(reply.value) &&
            reply.value >= 0 && reply.value <= 100 && ["ddc","backlight"].includes(reply.backend)
        reason = valid ? "" : reply?.reason || "unavailable"
        if (reason === "unavailable" && action !== "read" && brightness >= 0)
            reason = "unconfirmed"
        backend = reply?.backend || ""
        // The level is uncertain. Keep the last actual reading until the
        // next explicit request rather than inventing success or disabling the slider.
        if (valid) brightness = reply.value
        else if (reason !== "unconfirmed") brightness = -1
        // Keep the slider bound to the user's newest target for the full burst.
        // An idle transition here would briefly restore the intermediate value.
        const next = pendingValue, delta = pendingStep
        dropPendingLight()
        if (protectedScreen || !hardware) {
            lightAction = ""
            return
        }
        if (next >= 0 || delta) {
            if (next >= 0) sendLight("set", Math.max(5, Math.min(100, next + delta)))
            else sendLight("step", delta)
            return
        }
        lightAction = ""
        if (action === "step" && tools.page !== "display")
            tools.host.notices.feedback(I18n.t("Brilho") + " · " + name,
                reason || brightness < 0 ? lightStatus : brightness + "%")
    }
    Process {
        id: backlight
        stdout: StdioCollector { id: response; waitForEnd: true }
        stderr: StdioCollector {}
        onExited: Qt.callLater(device.finishLight)
    }

    // A hand-edited curve owns the current interval. A change of interval
    // or an explicit change of the schedule releases that override.
    readonly property var prefs:tools.prefs
    readonly property bool protectedScreen:tools.host.guard.locked || tools.host.guard.secure
    readonly property bool scheduled:canAdjust && prefs.ready && prefs.setup.nightMode!=="off" &&
        prefs.onDisplay("nightOutputs",name)
    readonly property string scheduleKey:scheduled ? JSON.stringify([prefs.setup.nightMode,prefs.setup.nightStart,
        prefs.setup.nightEnd,prefs.setup.nightFade,prefs.setup.nightTemp,prefs.setup.dayTemp,prefs.setup.nightDim]) : ""
    readonly property int minute:scheduled?tools.host.now.getHours()*60+tools.host.now.getMinutes():0
    readonly property string day:scheduled?Qt.formatDate(tools.host.now,"yyyy-MM-dd"):""
    readonly property var target:scheduled ? DayCycle.sample(prefs.setup,minute,day,
        tools.host.weather?.available?tools.host.weather.data.daily:null):null
    readonly property string intervalId:target?.enabled ? scheduleKey+target.phase:""
    property string overrideId:""
    property string failedInterval:""
    property bool automated:false
    readonly property string desired:intervalId && overrideId!==intervalId ?
        intervalId+"/"+target.temperature+"/"+target.dim:""
    readonly property bool lit:(active || starting) && (kelvin<6500 || dim<100)
    onDesiredChanged:Qt.callLater(reconcile)
    onIntervalIdChanged: {
        if (overrideId!==intervalId) overrideId=""
        failedInterval=""
    }
    onHardwareChanged: if (!hardware) dropPendingLight()
    onProtectedScreenChanged: {
        if (protectedScreen) dropPendingLight()
        else Qt.callLater(reconcile)
    }
    Component.onCompleted:Qt.callLater(reconcile)
    function manual():void {
        automated=false
        overrideId=intervalId
    }
    function reconcile():void {
        if (stopping || protectedScreen || !prefs.ready) return
        if (!desired) {
            if (automated) stopCurve()
            return
        }
        if (!canAdjust || failedInterval===intervalId) return
        if (target.temperature===6500 && target.dim===100 && gamma===1) {
            if (automated || active || starting) stopCurve()
            return
        }
        const changed=kelvin!==target.temperature || dim!==target.dim
        kelvin=target.temperature
        dim=target.dim
        automated=true
        if (active && changed) changes.restart()
        else if (!active && !starting) startCurve()
    }
    function toggleNight():void {
        if (!canAdjust || protectedScreen || starting || stopping) return
        manual()
        const wasOn=lit
        kelvin=wasOn?6500:prefs.setup.nightTemp
        dim=wasOn?100:prefs.setup.nightDim
        if (wasOn && gamma===1) stopCurve()
        else if (active) changes.restart()
        else startCurve()
    }

    property real gamma: 1
    property int kelvin: 6500
    property int dim: 100
    property bool active: false
    property bool starting: false
    property bool stopping: false
    property bool adjusting: false
    property string failure: ""
    readonly property string status: {
        if (!hardware) return I18n.t("Prévia local. Seu monitor não será alterado.")
        if (!canAdjust) return I18n.t("Controle de gamma indisponível nesta sessão.")
        if (starting || adjusting) return I18n.t("Aplicando ao monitor…")
        if (stopping) return I18n.t("Restaurando as cores…")
        if (failure === "busy") return I18n.t("O monitor está ocupado ou não aceita ajustes de gamma.")
        if (failure) return I18n.t("Não foi possível ajustar as cores deste monitor.")
        if (active && automated) return I18n.t("Luz noturna programada") + " · " + kelvin + " K"
        if (overrideId && overrideId===intervalId) return I18n.t("Programação pausada até o próximo horário.")
        return active ? I18n.t("Ativo até restaurar ou encerrar a sessão.") : I18n.t("Ajuste a prévia e aplique quando quiser.")
    }
    function update(): void {
        manual()
        if (active && !stopping && !protectedScreen) changes.restart()
    }
    function send(): void {
        if (!ramp.running || stopping || !canAdjust || protectedScreen) return
        adjusting = true
        ramp.write("GAMMA " + gamma.toFixed(2) + " " + kelvin + " " + dim + "\n")
    }
    function apply(): void { manual();startCurve() }
    function startCurve(): void {
        if (!canAdjust || protectedScreen || ramp.running || starting || stopping) return
        starting = true
        failure = ""
        ramp.command = [helper, "--output", name]
        ramp.running = true
        handshake.restart()
    }
    function reset(): void { manual();stopCurve() }
    function stopCurve(): void {
        automated=false
        changes.stop()
        handshake.stop()
        stopping = ramp.running
        starting = active = adjusting = false
        failure = ""
        if (stopping) ramp.running = false
        gamma = 1
        kelvin = 6500
        dim = 100
    }
    function handle(line: string): void {
        if (stopping) return
        let result
        try { result = JSON.parse(line) } catch (_) { return }
        if (result.event === "ready") send()
        if (result.event === "applied") {
            starting = adjusting = false
            active = true
            handshake.stop()
        }
        if (result.event === "failed") failure = result.reason || "protocol"
    }
    Timer {
        id: changes
        interval: 75
        onTriggered: if (device.active && !device.tools.host.guard.locked) device.send()
    }
    Timer {
        id: handshake
        interval: 10500
        onTriggered: if (device.starting) {
            device.failure = "timeout"
            device.starting = device.adjusting = false
            ramp.running = false
        }
    }
    Process {
        id: ramp
        stdinEnabled: true
        stdout: SplitParser { onRead: line => device.handle(line) }
        onExited: {
            if (!device.stopping && !device.failure) device.failure = "disconnected"
            handshake.stop()
            changes.stop()
            if (device.automated && !device.stopping) device.failedInterval=device.intervalId
            const retry=device.stopping
            device.stopping = device.starting = device.adjusting = device.active = false
            if (retry) Qt.callLater(device.reconcile)
        }
    }
}
