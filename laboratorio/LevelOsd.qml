pragma ComponentBehavior: Bound

import QtQuick
import "LevelReadings.js" as LevelReadings
import "Motion.js" as Motion
import "IndicatorEvents.js" as Events

// Purely visual level OSD for external output, microphone and monitor
// brightness changes. It never writes to a device, never reads input and never
// creates a window: the host mounts it inside its own fullscreen transparent
// overlay with an empty mask, one instance per screen, when needed.
Item {
    id: osd
    required property var tools
    required property var output

    anchors.fill: parent
    clip: true
    enabled: false
    visible: showing

    // Public contract: showing stays true while the exit animation runs, so
    // the host can bind its overlay window's visible property to it.
    readonly property bool showing: open || reveal > 0

    // Shows the current values on demand without changing any device.
    // Accepts "output", "mic" or "brightness"; empty/unknown kinds cycle
    // through the enabled kinds so a settings test button can call preview("").
    function preview(kindName: string): void {
        if (!allowed) return
        const previewTarget = LevelReadings.previewOutputName(
            tools ? tools.output : null,
            tools ? tools.active : null,
            host ? host.output : null,
            screenName)
        if (!LevelReadings.belongsToOutput(config.allOutputs, screenName, previewTarget)) return
        let target = LevelReadings.normalizeKind(kindName)
        if (!target) target = LevelReadings.nextPreviewKind(lastPreviewKind, {
            audio: config.audio, mic: config.mic, brightness: config.brightness
        })
        lastPreviewKind = target
        present(target, previewSnapshot(target))
    }

    // ---- host wiring -------------------------------------------------------
    readonly property var host: tools ? tools.host : null
    readonly property var prefs: tools ? tools.prefs : null
    readonly property var services: tools ? tools.services : null
    readonly property var theme: tools ? tools.theme : null
    readonly property var setup: prefs && prefs.setup ? prefs.setup : ({})
    readonly property var config: LevelReadings.config(setup)
    readonly property string screenName: LevelReadings.screenName(output)

    readonly property bool sessionActive: !!(host && host.desktopMode)
    readonly property bool locked: !!(host && host.guard && (host.guard.locked || host.guard.secure))
    readonly property bool previewing: !!(tools && tools.page === "lock-preview")
    readonly property bool recording: !!(tools && tools.recording)
    // No OSD in the editor, while locked, during lock preview or key capture.
    readonly property bool allowed: sessionActive && !locked && !previewing && !recording

    // Without osdAllOutputs only the active monitor shows the OSD. With it,
    // every mounted instance shows its own audio view and its own monitor's
    // brightness.
    readonly property string targetName: LevelReadings.activeOutputName(
        tools ? tools.active : null,
        tools ? tools.output : null,
        host ? host.output : null,
        screenName)
    readonly property bool belongs: LevelReadings.belongsToOutput(config.allOutputs, screenName, targetName)

    // While disabled, blocked or on a non-target output these bindings resolve
    // to null, so no Connections or signal handlers stay attached to PipeWire
    // nodes or display devices.
    readonly property bool observing: allowed && config.enabled && belongs
    readonly property var sinkNode: observing && services ? services.sink || null : null
    readonly property var micNode: observing && services ? services.mic || null : null
    readonly property var sinkAudio: sinkNode ? sinkNode.audio || null : null
    readonly property var micAudio: micNode ? micNode.audio || null : null

    readonly property var devices: {
        const list = tools ? tools.devices : null
        return list && typeof list.length === "number" ? list : []
    }
    readonly property var device: {
        if (!screenName) return null
        const list = devices
        for (let i = 0; i < list.length; ++i) {
            const item = list[i]
            if (item && item.name === screenName) return item
        }
        return null
    }

    // ---- presentation state ------------------------------------------------
    property bool open: false
    property real reveal: 0
    property string kind: ""
    property int valuePercent: 0
    property bool muted: false
    property bool sample: false
    property string lastPreviewKind: ""

    IndicatorWatch {
        id: events
        tools: osd.tools
        observing: osd.observing && !osd.quiet
        screenName: osd.screenName
        onChanged: (id, title, value, icon) => osd.messageEvent(id,title,value,icon)
        onPrivateTitlesChanged: if (!privateTitles && ["music","workspace"].includes(osd.kind)) osd.conceal()
        onActiveChanged: if (!active && osd.message) osd.conceal()
    }
    function messageEvent(id:string,title:string,value:string,icon:string):void {
        if (!observing || !setup[Events.channels[id]] || !title || !value) return
        if (["music", "workspace"].includes(id) && !events.privateTitles) return
        clearPending()
        eventTitle = title
        eventValue = value
        eventIcon = icon
        present(id,null)
    }
    // ---- observation state -------------------------------------------------
    property bool quiet: false
    property string pendingChannel: ""
    property var pendingSnapshot: null
    property var sinkSeen: null
    property var sinkAudioSeen: null
    property var micSeen: null
    property var micAudioSeen: null
    property var lightSeen: null
    property var sinkBaseline: null
    property var micBaseline: null
    property var lightBaseline: null
    property int shownTimeout: 0

    readonly property int enterMs: prefs ? prefs.millis(LevelReadings.ENTER_MS) : 0
    readonly property int exitMs: prefs ? prefs.millis(LevelReadings.EXIT_MS) : 0
    readonly property int fillMs: prefs ? prefs.millis(LevelReadings.FILL_MS) : 0

    // ---- look and typography ----------------------------------------------
    DesktopSurface {
        id: skin
        theme: osd.tools.theme
        name: osd.prefs ? osd.prefs.controlsTheme : "material"
    }
    readonly property string family: skin.mac ? "apple" : skin.kde ? "breeze"
        : skin.ubuntu ? "yaru" : skin.win ? "fluent" : "material"
    readonly property string fontFamily: skin.material ? theme.family : skin.family
    readonly property color plateBase: skin.material ? theme.panelColor : skin.bg
    readonly property color ink: LevelReadings.ensureContrast(skin.ui.ink, plateBase, 4.5)
    readonly property color accent: LevelReadings.fitAccent(skin.ui.accent, plateBase, 3.0)
    readonly property color onAccent: LevelReadings.foregroundFor(accent)
    readonly property color titleColor: LevelReadings.mix(ink, plateBase, 0.20)
    readonly property color plate: LevelReadings.withAlpha(plateBase,
        config.style === "minimal" ? 0.92 : family === "apple" ? 0.93 : 0.955)
    readonly property color edge: LevelReadings.withAlpha(ink,
        family === "breeze" ? 0.24 : family === "yaru" ? 0.14 : 0.10)
    readonly property color track: LevelReadings.mix(plateBase, ink, 0.16)
    readonly property color barColor: muted && kind !== "brightness"
        ? LevelReadings.mix(plateBase, ink, 0.42) : accent
    readonly property color chipColor: family === "material" ? accent
        : family === "apple" ? LevelReadings.mix(plateBase, ink, 0.12)
        : LevelReadings.mix(plateBase, accent, 0.16)
    readonly property color glyphColor: family === "material" ? onAccent : accent
    readonly property color chipEdge: LevelReadings.withAlpha(ink, family === "fluent" ? 0.10 : 0)
    readonly property var m: LevelReadings.metrics(config, family,
        width > 0 ? width : 800, height > 0 ? height : 600)
    readonly property var pos: LevelReadings.placement(config.place,
        width > 0 ? width : 800, height > 0 ? height : 600, m.width, m.height, config.margin)
    readonly property real offset: Math.min(config.margin, 12 * m.scale) * (1 - reveal)

    property string eventTitle: ""
    property string eventValue: ""
    property string eventIcon: ""
    readonly property bool message: !!eventIcon && !!Events.channels[kind]
    readonly property string titleText: message ? eventTitle : kind === "mic" ? I18n.t("Microfone")
        : kind === "brightness" ? I18n.t("Brilho") : I18n.t("Volume")
    readonly property string valueText: message ? eventValue : muted && kind !== "brightness" ? I18n.t("Silenciar")
        : config.percent ? Math.round(valuePercent) + "%" : ""
    readonly property string glyph: message ? eventIcon : LevelReadings.glyphFor(kind, valuePercent, muted)
    readonly property real barFactor: showing ? LevelReadings.fraction(valuePercent) : 0
    readonly property string accessibleText: message ? titleText + " · " + valueText : titleText + (muted && kind !== "brightness"
        ? " " + I18n.t("Silenciar") : config.percent ? " " + Math.round(valuePercent) + "%" : "")

    Accessible.role: Accessible.StaticText
    Accessible.name: showing && kind ? accessibleText : ""
    Accessible.ignored: !showing

    // ---- observation -------------------------------------------------------
    // PwNodeAudio notifies volume through volumesChanged (volumes and average
    // volume share that signal) and mute through mutedChanged.
    Connections {
        target: osd.observing ? osd.sinkAudio : null
        function onVolumesChanged(): void { osd.outputEvent() }
        function onMutedChanged(): void { osd.outputEvent() }
    }
    Connections {
        target: osd.observing ? osd.micAudio : null
        function onVolumesChanged(): void { osd.micEvent() }
        function onMutedChanged(): void { osd.micEvent() }
    }
    Connections {
        target: osd.observing ? osd.device : null
        function onBrightnessChanged(): void { osd.lightEvent() }
    }

    Timer {
        id: timeoutTimer
        interval: LevelReadings.DEFAULTS.timeout
        repeat: false
        onTriggered: osd.dismiss()
    }
    NumberAnimation {
        id: glide
        target: osd
        property: "reveal"
        easing.type: Easing.BezierSpline
        easing.bezierCurve: Motion.curve(to === 1 ? "expressiveDefaultSpatial" : "emphasizedAccel")
    }
    onEnterMsChanged: if (!enterMs) {
        glide.stop()
        reveal = open ? 1 : 0
    }
    Timer {
        id: confirmTimer
        repeat: false
        onTriggered: osd.confirmNow()
    }
    Timer {
        id: quietTimer
        repeat: false
        onTriggered: osd.quiet = false
    }

    onObservingChanged: {
        if (observing) arm()
        else disarm()
    }
    onSinkNodeChanged: if (observing) syncOutput(false)
    onSinkAudioChanged: if (observing) syncOutput(false)
    onMicNodeChanged: if (observing) syncMic(false)
    onMicAudioChanged: if (observing) syncMic(false)
    onDeviceChanged: if (observing) syncLight(false)
    onOutputChanged: if (observing) arm()
    onScreenNameChanged: if (observing) arm()
    onConfigChanged: applyConfigNow()

    function beginQuiet(): void {
        clearPending()
        quiet = true
        quietTimer.interval = LevelReadings.QUIET_MS
        quietTimer.restart()
    }

    function clearPending(): void {
        pendingChannel = ""
        pendingSnapshot = null
        confirmTimer.stop()
    }

    function arm(): void {
        conceal()
        quietTimer.stop()
        quiet = false
        pendingChannel = ""
        pendingSnapshot = null
        sinkBaseline = null
        micBaseline = null
        lightBaseline = null
        sinkSeen = null
        sinkAudioSeen = null
        micSeen = null
        micAudioSeen = null
        lightSeen = null
        shownTimeout = 0
        beginQuiet()
        syncOutput(true)
        syncMic(true)
        syncLight(true)
    }

    function disarm(): void {
        quietTimer.stop()
        quiet = false
        conceal()
        sinkBaseline = null
        micBaseline = null
        lightBaseline = null
        sinkSeen = null
        sinkAudioSeen = null
        micSeen = null
        micAudioSeen = null
        lightSeen = null
    }

    function conceal(): void {
        timeoutTimer.stop()
        confirmTimer.stop()
        glide.stop()
        pendingChannel = ""
        pendingSnapshot = null
        open = false
        reveal = 0
        kind = ""
        eventIcon = ""
        eventTitle = ""
        eventValue = ""
        sample = false
        shownTimeout = 0
    }

    // Repeated volume keys update the fill and timeout without restarting entry.
    function setOpen(next: bool): void {
        if (open === next) return
        glide.stop()
        open = next
        glide.to = next ? 1 : 0
        glide.duration = Math.round((next ? enterMs : exitMs) * Math.abs(glide.to - reveal))
        if (glide.duration > 0) glide.start()
        else reveal = glide.to
    }

    function dismiss(): void {
        timeoutTimer.stop()
        setOpen(false)
    }

    function present(nextKind: string, snapshot: var): void {
        kind = nextKind
        valuePercent = snapshot ? LevelReadings.sanitizePercent(snapshot.percent) : 0
        muted = !!(snapshot && snapshot.muted)
        sample = !!(snapshot && snapshot.sample)
        setOpen(true)
        shownTimeout = config.timeout
        timeoutTimer.interval = config.timeout
        timeoutTimer.restart()
    }

    function applyConfigNow(): void {
        if (!config.enabled) {
            if (showing) conceal()
            return
        }
        if (!observing) return
        if ((message && !setup[Events.channels[kind]]) || (kind === "output" && !config.audio) || (kind === "mic" && !config.mic)
                || (kind === "brightness" && !config.brightness)) {
            conceal()
            return
        }
        if (open && timeoutTimer.running && shownTimeout !== config.timeout) {
            shownTimeout = config.timeout
            timeoutTimer.interval = config.timeout
            timeoutTimer.restart()
        }
    }

    function channelEnabled(channel: string): bool {
        if (channel === "output") return config.audio
        if (channel === "mic") return config.mic
        if (channel === "brightness") return config.brightness
        return false
    }

    function setBaseline(channel: string, snapshot: var): void {
        if (channel === "output") sinkBaseline = snapshot
        else if (channel === "mic") micBaseline = snapshot
        else if (channel === "brightness") lightBaseline = snapshot
    }

    function readLive(channel: string): var {
        if (channel === "output") return LevelReadings.readAudio(sinkNode)
        if (channel === "mic") return LevelReadings.readAudio(micNode)
        if (channel === "brightness") return LevelReadings.readBrightness(device)
        return { valid: false, percent: 0, muted: false }
    }

    function syncOutput(force: bool): void {
        if (!observing) return
        const node = sinkNode
        const audio = sinkAudio
        const switched = force === true || sinkSeen !== node || sinkAudioSeen !== audio
        sinkSeen = node
        sinkAudioSeen = audio
        const snapshot = LevelReadings.readAudio(node)
        if (!snapshot.valid) {
            sinkBaseline = null
            if (pendingChannel === "output") clearPending()
            if (kind === "output" && showing) conceal()
            return
        }
        if (switched || !sinkBaseline) {
            sinkBaseline = snapshot
            if (pendingChannel === "output") clearPending()
            beginQuiet()
            if (kind === "output" && showing) conceal()
        }
    }

    function outputEvent(): void {
        if (!observing) return
        const snapshot = LevelReadings.readAudio(sinkNode)
        if (!snapshot.valid) { syncOutput(false); return }
        if (quiet || !sinkBaseline || !config.audio) {
            sinkBaseline = snapshot
            if (pendingChannel === "output") clearPending()
            return
        }
        processEvent("output", snapshot)
    }

    function syncMic(force: bool): void {
        if (!observing) return
        const node = micNode
        const audio = micAudio
        const switched = force === true || micSeen !== node || micAudioSeen !== audio
        micSeen = node
        micAudioSeen = audio
        const snapshot = LevelReadings.readAudio(node)
        if (!snapshot.valid) {
            micBaseline = null
            if (pendingChannel === "mic") clearPending()
            if (kind === "mic" && showing) conceal()
            return
        }
        if (switched || !micBaseline) {
            micBaseline = snapshot
            if (pendingChannel === "mic") clearPending()
            beginQuiet()
            if (kind === "mic" && showing) conceal()
        }
    }

    function micEvent(): void {
        if (!observing) return
        const snapshot = LevelReadings.readAudio(micNode)
        if (!snapshot.valid) { syncMic(false); return }
        if (quiet || !micBaseline || !config.mic) {
            micBaseline = snapshot
            if (pendingChannel === "mic") clearPending()
            return
        }
        processEvent("mic", snapshot)
    }

    function syncLight(force: bool): void {
        if (!observing) return
        const display = device
        const switched = force === true || lightSeen !== display
        lightSeen = display
        const snapshot = LevelReadings.readBrightness(display)
        if (!display || !snapshot.valid) {
            lightBaseline = null
            if (pendingChannel === "brightness") clearPending()
            if (kind === "brightness" && showing) conceal()
            return
        }
        if (switched || !lightBaseline) {
            lightBaseline = snapshot
            if (pendingChannel === "brightness") clearPending()
            beginQuiet()
            if (kind === "brightness" && showing) conceal()
        }
    }

    function lightEvent(): void {
        if (!observing) return
        const snapshot = LevelReadings.readBrightness(device)
        if (!snapshot.valid) {
            lightBaseline = null
            if (pendingChannel === "brightness") clearPending()
            if (kind === "brightness" && showing) conceal()
            return
        }
        if (quiet || !lightBaseline || !config.brightness) {
            lightBaseline = snapshot
            if (pendingChannel === "brightness") clearPending()
            return
        }
        processEvent("brightness", snapshot)
    }

    function processEvent(channel: string, snapshot: var): void {
        const base = channel === "output" ? sinkBaseline
            : channel === "mic" ? micBaseline : lightBaseline
        const result = LevelReadings.transition(base,
            pendingChannel === channel ? pendingSnapshot : null, snapshot)
        if (result.action === "ignore" || result.action === "wait") return
        if (result.action === "baseline") { setBaseline(channel, result.snapshot); return }
        if (result.action === "absorb") { clearPending(); return }
        if (result.action === "confirm") {
            pendingChannel = channel
            pendingSnapshot = result.snapshot
            confirmTimer.interval = LevelReadings.CONFIRM_MS
            confirmTimer.restart()
            return
        }
        if (result.action === "commit") {
            clearPending()
            setBaseline(channel, result.snapshot)
            present(channel, result.snapshot)
        }
    }

    function confirmNow(): void {
        const channel = pendingChannel
        const snapshot = pendingSnapshot
        pendingChannel = ""
        pendingSnapshot = null
        if (!observing || quiet || !channel || !snapshot) return
        const live = readLive(channel)
        if (!live.valid || !LevelReadings.sameSnapshot(live, snapshot)) return
        setBaseline(channel, snapshot)
        if (channelEnabled(channel)) present(channel, snapshot)
    }

    function previewSnapshot(target: string): var {
        let snapshot = { valid: false, percent: 0, muted: false }
        if (target === "output") snapshot = LevelReadings.readAudio(services ? services.sink : null)
        else if (target === "mic") snapshot = LevelReadings.readAudio(services ? services.mic : null)
        else if (target === "brightness") snapshot = LevelReadings.readBrightness(device)
        if (snapshot.valid) return { percent: snapshot.percent, muted: snapshot.muted, sample: false }
        return { percent: LevelReadings.PREVIEW_FALLBACK, muted: false, sample: true }
    }

    // ---- pieces ------------------------------------------------------------
    component OsdGlyph: Text {
        font.family: osd.theme ? osd.theme.symbolFamily : ""
        font.features: ({ "liga": 1 })
        font.pixelSize: osd.m.glyphSize
        color: osd.glyphColor
        text: osd.glyph
        textFormat: Text.PlainText
        horizontalAlignment: Text.AlignHCenter
        verticalAlignment: Text.AlignVCenter
        Accessible.ignored: true
    }
    component OsdTitle: Text {
        font.family: osd.fontFamily
        font.pixelSize: osd.m.titleSize
        font.weight: 600
        color: osd.titleColor
        text: osd.titleText
        textFormat: Text.PlainText
        elide: Text.ElideRight
        maximumLineCount: 1
        horizontalAlignment: Text.AlignLeft
        verticalAlignment: Text.AlignVCenter
        Accessible.ignored: true
    }
    component OsdValue: Text {
        font.family: osd.fontFamily
        font.pixelSize: osd.m.valueSize
        font.weight: 700
        font.features: ({ "tnum": 1 })
        color: osd.ink
        text: osd.valueText
        textFormat: Text.PlainText
        elide: Text.ElideRight
        maximumLineCount: 1
        horizontalAlignment: Text.AlignRight
        verticalAlignment: Text.AlignVCenter
        Accessible.ignored: true
    }

    // ---- stage -------------------------------------------------------------
    Item {
        id: stage
        x: osd.pos.x + (osd.config.place === "left" ? -osd.offset : osd.config.place === "right" ? osd.offset : 0)
        y: osd.pos.y + (osd.config.place === "top" ? -osd.offset : osd.config.place === "bottom" ? osd.offset : 0)
        width: osd.m.width
        height: osd.m.height
        opacity: Math.min(1, osd.reveal * 1.25)
        scale: .94 + .06 * osd.reveal
        transformOrigin: osd.config.place === "top" ? Item.Top : osd.config.place === "bottom" ? Item.Bottom
            : osd.config.place === "left" ? Item.Left : osd.config.place === "right" ? Item.Right : Item.Center

        Rectangle {
            anchors.fill: card
            anchors.topMargin: Math.round(2 * osd.m.scale)
            anchors.bottomMargin: -Math.round(4 * osd.m.scale)
            radius: card.radius
            color: "#000000"
            opacity: osd.family === "material" ? 0.32 : 0.24
            visible: osd.config.style !== "minimal"
            Accessible.ignored: true
        }

        Rectangle {
            id: card
            anchors.fill: parent
            radius: osd.m.radius
            color: osd.plate
            border.width: osd.m.borderWidth
            border.color: osd.edge

            Item {
                id: eventBody
                objectName: "osd-message"
                visible: osd.message
                anchors.fill: parent
                anchors.leftMargin: osd.m.padX
                anchors.rightMargin: osd.m.padX
                Rectangle {
                    id: eventGlyph
                    width: osd.m.iconBox; height: width
                    radius: osd.m.chipRadius
                    color: osd.m.chipVisible ? osd.chipColor : "transparent"
                    anchors.verticalCenter: parent.verticalCenter
                    OsdGlyph { anchors.centerIn: parent }
                }
                Column {
                    anchors.left: eventGlyph.right
                    anchors.right: parent.right
                    anchors.leftMargin: osd.m.gap
                    anchors.verticalCenter: parent.verticalCenter
                    Text {
                        width:parent.width
                        text:osd.titleText
                        textFormat:Text.PlainText
                        font.family:osd.fontFamily
                        font.pixelSize:osd.m.titleSize
                        color:osd.titleColor
                        elide:Text.ElideRight
                        maximumLineCount:1
                        visible:height + eventLabel.height < eventBody.height-4
                    }
                    Text {
                        id: eventLabel
                        objectName:"osd-message-value"
                        width:parent.width;text:osd.valueText
                        textFormat:Text.PlainText
                        color:osd.ink
                        elide:Text.ElideRight
                        font.family:osd.fontFamily
                        font.pixelSize:Math.min(osd.m.valueSize,Math.round(18*osd.m.scale))
                        font.weight:Font.DemiBold
                        maximumLineCount:1
                    }
                }
            }
            // Soft top highlight for the frosted Fluent and Apple families.
            Rectangle {
                visible: osd.family === "apple" || osd.family === "fluent"
                anchors.top: parent.top
                anchors.topMargin: 1
                anchors.horizontalCenter: parent.horizontalCenter
                width: Math.max(0, parent.width - 2 * Math.max(osd.m.radius, Math.round(12 * osd.m.scale)))
                height: 1
                color: osd.family === "fluent" ? LevelReadings.withAlpha(osd.ink, 0.10) : "#24ffffff"
                Accessible.ignored: true
            }

            // ---- pill ------------------------------------------------------
            Item {
                visible: !osd.message && osd.config.style === "pill"
                anchors.fill: parent
                anchors.leftMargin: osd.m.padX
                anchors.rightMargin: osd.m.padX
                anchors.topMargin: osd.m.padY
                anchors.bottomMargin: osd.m.padY

                Item {
                    id: pillIcon
                    width: osd.m.iconBox
                    height: width
                    anchors.verticalCenter: parent.verticalCenter
                    Rectangle {
                        anchors.fill: parent
                        radius: osd.m.chipRadius
                        color: osd.chipColor
                        border.width: osd.m.chipVisible && osd.chipEdge.a > 0 ? 1 : 0
                        border.color: osd.chipEdge
                        visible: osd.m.chipVisible
                    }
                    OsdGlyph { anchors.centerIn: parent }
                }
                Item {
                    x: pillIcon.width + osd.m.gap
                    width: Math.max(0, parent.width - x)
                    height: parent.height
                    Item {
                        id: pillHeader
                        width: parent.width
                        height: Math.max(0, parent.height - osd.m.barH - osd.m.barGap)
                        OsdTitle {
                            anchors.left: parent.left
                            anchors.verticalCenter: parent.verticalCenter
                            width: Math.max(0, parent.width - pillValue.width
                                - (pillValue.text.length > 0 ? osd.m.gap : 0))
                        }
                        OsdValue {
                            id: pillValue
                            anchors.right: parent.right
                            anchors.verticalCenter: parent.verticalCenter
                        }
                    }
                    Rectangle {
                        y: pillHeader.height + osd.m.barGap
                        width: parent.width
                        height: osd.m.barH
                        radius: height / 2
                        color: osd.track
                        Rectangle {
                            width: parent.width * osd.barFactor
                            height: parent.height
                            radius: height / 2
                            color: osd.barColor
                            Behavior on width {
                                MotionNumber { prefs: osd.prefs; token: "elementMove"; base: LevelReadings.FILL_MS; curveName: "expressiveFastEffects" }
                            }
                        }
                    }
                }
            }

            // ---- panel -----------------------------------------------------
            Item {
                visible: !osd.message && osd.config.style === "panel"
                anchors.fill: parent
                anchors.leftMargin: osd.m.padX
                anchors.rightMargin: osd.m.padX
                anchors.topMargin: osd.m.padY
                anchors.bottomMargin: osd.m.padY

                Item {
                    id: panelHead
                    width: parent.width
                    height: osd.m.iconBox
                    Item {
                        id: panelIcon
                        width: osd.m.iconBox
                        height: width
                        Rectangle {
                            anchors.fill: parent
                            radius: osd.m.chipRadius
                            color: osd.chipColor
                            border.width: osd.m.chipVisible && osd.chipEdge.a > 0 ? 1 : 0
                            border.color: osd.chipEdge
                            visible: osd.m.chipVisible
                        }
                        OsdGlyph { anchors.centerIn: parent }
                    }
                    OsdTitle {
                        x: panelIcon.width + osd.m.gap
                        anchors.verticalCenter: parent.verticalCenter
                        width: Math.max(0, parent.width - x - panelValue.width
                            - (panelValue.text.length > 0 ? osd.m.gap : 0))
                    }
                    OsdValue {
                        id: panelValue
                        anchors.right: parent.right
                        anchors.verticalCenter: parent.verticalCenter
                    }
                }
                Rectangle {
                    y: panelHead.height + osd.m.barGap
                    width: parent.width
                    height: osd.m.barH
                    radius: height / 2
                    color: osd.track
                    Rectangle {
                        width: parent.width * osd.barFactor
                        height: parent.height
                        radius: height / 2
                        color: osd.barColor
                        Behavior on width {
                            MotionNumber { prefs: osd.prefs; token: "elementMove"; base: LevelReadings.FILL_MS; curveName: "expressiveFastEffects" }
                        }
                    }
                }
            }

            // ---- minimal ---------------------------------------------------
            Item {
                visible: !osd.message && osd.config.style === "minimal"
                anchors.fill: parent
                anchors.leftMargin: osd.m.padX
                anchors.rightMargin: osd.m.padX
                anchors.topMargin: osd.m.padY
                anchors.bottomMargin: osd.m.padY

                Item {
                    id: minHead
                    width: parent.width
                    height: osd.m.iconBox
                    Item {
                        id: minIcon
                        width: osd.m.iconBox
                        height: width
                        anchors.verticalCenter: parent.verticalCenter
                        OsdGlyph { anchors.centerIn: parent }
                    }
                    OsdTitle {
                        x: minIcon.width + osd.m.gap
                        anchors.verticalCenter: parent.verticalCenter
                        width: Math.max(0, parent.width - x - minValue.width
                            - (minValue.text.length > 0 ? osd.m.gap : 0))
                    }
                    OsdValue {
                        id: minValue
                        anchors.right: parent.right
                        anchors.verticalCenter: parent.verticalCenter
                    }
                }
                Rectangle {
                    y: minHead.height + osd.m.barGap
                    width: parent.width
                    height: osd.m.barH
                    radius: height / 2
                    color: osd.track
                    Rectangle {
                        width: parent.width * osd.barFactor
                        height: parent.height
                        radius: height / 2
                        color: osd.barColor
                        Behavior on width {
                            MotionNumber { prefs: osd.prefs; token: "elementMove"; base: LevelReadings.FILL_MS; curveName: "expressiveFastEffects" }
                        }
                    }
                }
            }
        }
    }
}
