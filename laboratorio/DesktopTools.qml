pragma ComponentBehavior: Bound

import QtQuick
import "WindowKeys.js" as WindowKeys
import "Motion.js" as Motion
import "DesktopLaunch.js" as DesktopLaunch
import Quickshell
import Quickshell.Io
import Quickshell.Wayland
import Quickshell.Services.Mpris

Scope {
    id: controller
    required property var host
    required property var prefs
    required property var theme
    property string page: ""
    readonly property bool unsavedNote: !!memo.item?.dirty
    readonly property bool canLogout: !Quickshell.env("MAFU_NESTED") && (
            (host.jayServices && /^[1-9][0-9]+$/.test(Quickshell.env("ANANTA_SESSION_PID") || "")) ||
            ((host.hyprlandDaily === true || host.portableDaily === true) && Quickshell.env("ANANTA_DAILY") === "1" &&
             Quickshell.env("ANANTA_DESKTOP") === "1" && !Quickshell.env("WAYLAND_SOCKET")))
    readonly property var clip: history
    readonly property var capture: snapshots
    readonly property var screencast: screenVideo
    property bool videoMode:false
    ScreenRecorder { id:screenVideo; tools:controller }
    property string controlDetail: ""
    readonly property var finder: searchEngine
    LauncherSearch {id:searchEngine;tools:controller}
    readonly property var powerMenu: sessionPower
    PowerService { id: sessionPower; tools:controller }
    readonly property var services: panelServices
    PanelServices { id: panelServices; host:controller.host }
    readonly property var updates:updateCheck
    UpdateService {id:updateCheck;tools:controller}
    readonly property var privacy:privacyMonitor
    readonly property var timekeeper:clocks
    readonly property var wellbeing:habits
    readonly property var energy:power
    readonly property var keyboard:keyboardState
    KeyboardStatus {id:keyboardState;tools:controller}
    PrivacyService {id:privacyMonitor;tools:controller}
    property int clockTab:0
    readonly property var sounds: sessionSounds
    SessionSounds {id:sessionSounds;tools:controller}
    Timekeeper {
        id:clocks;tools:controller
        onAlert:(title,body)=>{
            sessionSounds.play("timer")
            controller.host.notices.feedback(title,body)
        }
    }
    WellbeingService {
        id: habits
        tools: controller
        readonly property var focusedWindow: !active ? null : controller.host.compositor.canUseJay
            ? controller.active : controller.host.compositor.snapshot.windows.find(w => w.active) || null
        appId: focusedWindow?.appId || ""
        fullscreen: focusedWindow?.fullscreen === true
        saved: controller.prefs.wellnessLog
        onBreakStarted: sessionSounds.play("break")
        onAlert: (title,body) => controller.host.notices.feedback(title,body)
        onPersist: data => {
            controller.prefs.wellnessLog = data
            controller.prefs.save()
        }
    }
    EnergyService {id:power;tools:controller}
    readonly property var devices: displays.instances
    readonly property var utilities: ["clipboard", "capture", "display", "region"]
    readonly property bool limitedServices: host.compositor.desktopRequested && !host.jayServices
    readonly property bool serviceInfo: limitedServices &&
        ((["capture","region"].includes(presented) && !capture.attached) || (presented==="clipboard" && !clip.attached) || (presented==="notices" && !host.notices.items.length && !host.notices.canReceive))
    ClipHistory { id: history; tools: controller }
    CaptureService { id: snapshots; tools: controller }
    Variants {
        id: displays
        model: controller.host.jayServices || controller.host.supervised ? controller.host.displays : []
        delegate: DisplayDevice { tools: controller }
    }
    // The input surface and preview worker follow page synchronously. Only
    // presentation may outlive it; reversing a dismissal keeps the same phase.
    property string closing: ""
    readonly property string presented: page || closing
    property string captureBackdrop: ""
    property Item returnFocus: null
    property bool returnPointer: false
    readonly property bool capturing: presented === "capture" || presented === "region"
    readonly property bool covering: capturing || presented === "annotate"
    // Hiding the picker re-enables the control under the pointer. Its delayed
    // tooltip must stay closed until the screenshot is in memory.
    readonly property bool suppressTips: capturing || (snapshots.busy && !snapshots.sourcePath) ||
        host.guard.locked || host.guard.secure || page === "lock-preview"
    // Hold one mounted view throughout picking, capture and review. In particular
    // a clipboard filter or unsaved note cannot be reconstructed from its page ID.
    readonly property string backdrop: captureBackdrop
    readonly property string contentPage: backdrop || presented
    // Position can settle just past its target. Opacity never overshoots.
    property real progress: 1
    readonly property real presence: Math.min(1, progress)
    readonly property real retreat: prefs.motion ? 1 - progress : 0
    property var triggerAnchor: ({ valid: false, x: 0, y: 0, width: 0, height: 0, edge: "" })
    function clearTrigger(): void {
        triggerAnchor = ({ valid: false, x: 0, y: 0, width: 0, height: 0, edge: "" })
    }
    function fromTrigger(key: string, screen: var, item: Item): void {
        if (item && item.width > 0 && item.height > 0 && screen && typeof item.mapToItem === "function") {
            const pt = item.mapToItem(null, 0, 0)
            const win = item.Window?.window || null
            let sx = pt.x || 0
            let sy = pt.y || 0
            if (win && win.width < screen.width && prefs.barEdge === "right") sx += screen.width - win.width
            if (win && win.height < screen.height && prefs.barEdge === "bottom") sy += screen.height - win.height
            triggerAnchor = ({ valid: true, x: sx, y: sy, width: item.width, height: item.height, edge: prefs.barEdge || "" })
        } else {
            clearTrigger()
        }
        fromScreen(key, screen)
    }
    function originFor(px: real, py: real, pw: real, ph: real, fallback: int): int {
        const vec = Motion.triggerVector(triggerAnchor, ({ x: px, y: py, width: pw, height: ph }), prefs.barEdge, 18)
        switch (vec.origin) {
        case "TopLeft": return Item.TopLeft
        case "Top": return Item.Top
        case "TopRight": return Item.TopRight
        case "Left": return Item.Left
        case "Center": return Item.Center
        case "Right": return Item.Right
        case "BottomLeft": return Item.BottomLeft
        case "Bottom": return Item.Bottom
        case "BottomRight": return Item.BottomRight
        default: return fallback
        }
    }
    function triggerOffsetFor(px: real, py: real, pw: real, ph: real, maxTravel: real): var {
        if (!pointerOpen || !triggerAnchor?.valid) return ({ x: 0, y: 0 })
        return Motion.triggerVector(triggerAnchor, ({ x: px, y: py, width: pw, height: ph }), prefs.barEdge, maxTravel)
    }
    readonly property bool flyout: ["controls","calendar","notices","menu","search"].includes(presented)
    property bool waitingFrame: false
    readonly property bool switching: presented === "windows"
    readonly property bool sizeable: presented === "dashboard" || presented === "wallpaper"
    function animated(name:string):bool {
        return prefs.motion && !recording && ["menu","dashboard","wallpaper","windows","welcome",
            "controls","power-menu","logout","search","desktop-menu","calendar","notices","clipboard","display","capture","notepad","trail",
            "notes","zones","layout"].includes(name)
    }
    function settle():void {
        waitingFrame = false
        glide.stop()
        closing = ""
        progress = 1
        if (!page) clearTrigger()
    }
    function appear():void {
        waitingFrame = false
        if (!page || !animated(page)) { settle(); return }
        glide.to = 1
        const duration = switching ? 110 : sizeable ? 210 : flyout ? (pointerOpen ? 235 : 175) : 155
        glide.duration = Motion.retargetMs(duration, progress, 1, prefs)
        glide.start()
    }
    // A freshly mapped layer may take longer than the old open animation.
    // Start at the first presented frame, not while the compositor creates it.
    Connections {
        target: controller.waitingFrame || snapshots.selecting ? overlayKeys.Window.window : null
        function onFrameSwapped():void {
            if (controller.waitingFrame) controller.appear()
            if (snapshots.selecting) snapshots.panelCleared()
        }
    }
    Timer { interval:65; running:controller.waitingFrame; onTriggered:controller.appear() }
    NumberAnimation {
        id: glide
        target:controller; property:"progress"
        easing.type: Easing.BezierSpline
        easing.bezierCurve: Motion.curve(to === 0 ? "emphasizedAccel" :
            (controller.pointerOpen && controller.flyout) ? "expressiveDefaultSpatial" : "emphasizedDecel")
        onFinished: if (!controller.page) { controller.closing = ""; controller.clearTrigger() }
    }
    onRecordingChanged: if (recording) {
        settle()
        if (host.guard.locked && page) dismiss()
    }
    Connections {
        target:controller.prefs
        function onMotionChanged() { if (!controller.prefs.motion) controller.settle() }
        function onLookIdChanged() { controller.settle() }
    }
    property bool pointerOpen: false
    property var output: null
    readonly property var liveOutput: (output && host.displays.includes(output) ? output : null) ||
        host.focusedOutput || host.output || Quickshell.screens[0]
    Connections {
        target: controller.host
        function onDisplaysChanged(): void {
            if (controller.output && !controller.host.displays.includes(controller.output))
                controller.output = controller.host.focusedOutput || controller.host.displays[0] || null
        }
    }
    property var preferredOutput:null
    property string error: ""
    property int current: -1
    property var recent: []
    property var sequence: []
    property string held: ""
    property var before: null
    readonly property bool traditional:["kickoff","start"].includes(prefs.launcherMode)
    readonly property bool overviewMode:["launchpad","overview"].includes(prefs.launcherMode)
    readonly property bool systemSearch:prefs.barTheme!=="material"
    // Super+Tab opens the workspace board for this invocation only.
    property bool workspaceMenu: false
    readonly property string menuView: menuViewFor(presented, workspaceMenu)
    readonly property string activeMenuView: menuViewFor(contentPage, workspaceMenu)
    function menuViewFor(kind: string, board: bool): string {
        if (kind === "search") return systemSearch ? "SystemSearch" : "AppBrowser"
        if (kind !== "menu") return ""
        if (board) return "SpaceLauncher"
        if (prefs.launcherMode === "radial") return "Launcher"
        if (prefs.launcherMode === "spaces") return "SpaceLauncher"
        if (traditional) return "ClassicLauncher"
        return overviewMode ? "Overview" : "AppBrowser"
    }
    readonly property var currentMenu: menuPane.item
    readonly property var gallery: galleryPane.item
    readonly property var dashboard: dashboardPane.item
    property string desktopTab:"Sistema"
    property real menuX:10
    function openLocalFile(path:string):bool {
        return !!services.canChange && ["menu","search"].includes(page) && path.startsWith("/") &&
            Qt.openUrlExternally(host.fileUrl(path))
    }
    function openDesktop(label:string,origin:real,screen:var):void {
        desktopTab=label
        menuX=origin
        fromScreen("menubar",screen)
    }
    PortableSwitcher { id: portable; tools: controller }
    readonly property var active: host.compositor.canUseJay ? ToplevelManager.activeToplevel : null
    readonly property var windows: host.compositor.canUseJay ? ToplevelManager.toplevels.values : []
    readonly property var players: Mpris.players.values
    readonly property var player: players.find(p => p.isPlaying) || players[0] || null
    // Only a visible editor may capture a shortcut. A cancelled popup or a
    // hidden settings surface must never disable the rest of the desktop.
    readonly property bool recording: host.guard.locked || host.guard.secure ||
        (host.expanded && (theme.nativeEditor?.recordingKey || theme.nativeEditor?.pickingColor || false))

    readonly property bool previewCapable: host.jayServices && Quickshell.env("MAFU_NESTED") === "1" &&
        Quickshell.env("JAY_WINDOW_PREVIEWS") === "1"
    readonly property bool previewMode: previewCapable && prefs.showThumbnails && !prefs.titleOnly
    readonly property var previews: previewLoader.item
    Loader {
        id: previewLoader
        active: controller.page === "windows" && !controller.recording && controller.previewMode &&
                controller.sequence.length > 0
        sourceComponent: WindowPreviews { tools: controller }
    }

    Connections {
        target: controller.host.compositor
        function onGenerationChanged(): void {
            controller.recent = []
            controller.before = null
            if (controller.switching) {
                controller.dismiss()
                controller.settle()
            }
            controller.releaseSwitcher()
        }
    }
    onActiveChanged: {
        if (active && page !== "windows")
            recent = [active].concat(recent.filter(w => w && w !== active && windows.includes(w)))
    }
    onWindowsChanged: {
        recent = recent.filter(w => w && windows.includes(w))
        if (page !== "windows" || !host.compositor.canUseJay) return
        const selected = sequence[current]
        sequence = sequence.filter(w => w && windows.includes(w))
        if (!sequence.length) { dismiss(); return }
        current = selected && sequence.includes(selected) ? sequence.indexOf(selected) : Math.min(sequence.length-1, current)
    }
    property int deskIndex:0
    function note(i:int, screen:var):void {deskIndex=i;preferredOutput=screen||preferredOutput;open("notes",true);preferredOutput=null}
    function zones(i:int, screen:var):void {deskIndex=i;preferredOutput=screen||preferredOutput;open("zones",true);preferredOutput=null}
    function open(name: string, pointer: bool): void {
        if (recording) return
        if (!pointer) clearTrigger()
        const picker = name === "capture" || name === "region"
        const fromCapturePanel = page === "capture"
        if (picker && (page === "annotate" || page === "lock-preview" || host.folderDialog ||
                powerMenu.busy || powerView.item?.holding || logout.item?.busy)) return
        const board = name === "workspace-overview"
        if (board) name = "menu"
        if (page === name && name !== "windows" && (name !== "menu" || workspaceMenu === board)) {
            dismiss()
            return
        }
        if (picker || name === "annotate") {
            if (!["capture","region"].includes(page)) {
                // Never replay a held shortcut or carry approval across a screenshot.
                // Keep the dialog itself visible, with Cancel selected on return.
                if (page === "logout" && logout.item) logout.item.accept = false
                if (page === "power-menu" && powerView.item) {
                    powerView.item.cancelHold()
                    powerView.item.accepting = false
                }
                captureBackdrop = !videoMode && !snapshots.sampling &&
                    !["lock-preview","windows","annotate"].includes(page) ? page : ""
                returnPointer = pointerOpen
                returnFocus = captureBackdrop ? overlayKeys.Window.window?.activeFocusItem ?? null : null
            }
        } else {
            forgetCaptureOrigin()
        }
        if (name === "menu") workspaceMenu = board
        if (host.notices.banner?.id === "ananta-feedback") host.notices.hideBanner()
        const mapped = overlay.visible, reversing = closing === name
        if (page === "windows" && name !== "windows") releaseSwitcher()
        waitingFrame = false
        glide.stop()
        if (!page && !(picker && host.expanded && output)) {
            before = active
            output = (pointer?preferredOutput:null) || active?.screens[0] || host.focusedOutput || host.output || Quickshell.screens[0]
        }
        error = ""
        pointerOpen = pointer
        if (!reversing) progress = !captureBackdrop && animated(name) ? (name==="windows" ? .35 : .16) : 1
        page = name
        closing = ""
        if (name === "region" && !videoMode && snapshots.canRegion && !snapshots.frozenFrame)
            snapshots.freeze(fromCapturePanel)
        if (page !== name) return
        if (reversing) progress = Math.min(1, Math.max(0, progress))
        if (reversing && name==="menu" && menuView==="Launcher") currentMenu?.reset()
        if (reversing && name==="wallpaper") gallery?.present()
        if (animated(name) && !captureBackdrop) {
            if (mapped) appear()
            else waitingFrame = true
        }
        Qt.callLater(controller.focusOverlay)
    }
    // Only the initial valid local profile may trigger a presentation.
    // A profile reload, a locked screen or an active window must never steal focus.
    property bool startupChecked: false
    Timer {
        interval: 240
        running: controller.host.jayServices && controller.host.displays.length > 0 && controller.prefs.ready && !controller.startupChecked
        onTriggered: {
            controller.startupChecked = true
            if (!controller.prefs.welcomeSeen && !controller.recording && !controller.page &&
                    !controller.host.expanded && !controller.host.folderDialog && !controller.active)
                controller.open("welcome",false)
        }
    }
    function replayWelcome(): void {
        if (!host.desktopMode || recording || host.profiles.writing || host.folderDialog || page) return
        host.expanded = false
        open("welcome",true)
    }
    function focusOverlay(): void {
        if (!page) return
        if (page==="trail") trailPane.item?.forceActiveFocus()
        else if (page==="controls" && controlDetail && controlsPage.item) controlsPage.item.focusDetail()
        else if (page==="notepad") memo.item?.enter()
        else if (page==="notes" || page==="zones") editor.item?.enter()
        else {
            overlayKeys.forceActiveFocus()
            if (page==="menu" && menuView==="SpaceLauncher") currentMenu?.enter()
            if (page==="annotate") annotation.item?.enter()
            if (capturing) capturePanel.item?.enter()
            else if (utilities.includes(page)) utilityPanel.item?.enter()
            else if (page==="notices" && serviceInfo) noticesPanel.item?.enter()
        }
    }
    function releaseSwitcher(): void {
        portable.epoch=0
        stale.stop()
        held = ""
        sequence = []
        current = -1
    }
    function forgetCaptureOrigin(): void {
        captureBackdrop = ""
        returnFocus = null
        returnPointer = false
    }
    function finishCaptureOverlay(): void {
        if (!["capture","region","annotate"].includes(page)) return
        const back = recording || !host.desktopMode ? "" : captureBackdrop
        const focusItem = returnFocus
        pointerOpen = returnPointer
        settle()
        page = back
        forgetCaptureOrigin()
        // enter() resets searches, clipboard previews and the text cursor.
        if (back) Qt.callLater(function() {
            if (page !== back || recording) return
            if (focusItem?.visible && focusItem.enabled) focusItem.forceActiveFocus()
            else overlayKeys.forceActiveFocus()
        })
    }
    function dismiss(): void {
        if (!page) return
        if (covering && captureBackdrop) {
            finishCaptureOverlay()
            return
        }
        forgetCaptureOrigin()
        waitingFrame = false
        glide.stop()
        closing = animated(page) ? page : ""
        page = ""
        releaseSwitcher()
        error = ""
        if (closing) {
            progress = Math.min(1, Math.max(0, progress))
            glide.to = 0
            glide.duration = Motion.retargetMs(switching ? 100 : sizeable ? 165 : 140, progress, 0, prefs)
            glide.start()
        }
        if (!closing) clearTrigger()
    }
    function fromScreen(key:string,screen:var):void {
        preferredOutput=screen
        output=screen
        action(key,true)
        preferredOutput=null
    }
    function action(key: string, pointer: bool): void {
        if (recording) return
        if (key === "welcome") { replayWelcome(); return }
        if (key === "power-menu") { open("power-menu",pointer); return }
        if (key === "logout") { if (canLogout) open("logout",pointer); return }
        if (key === "lock") { services.requestLock(); return }
        if (key === "lock-preview") { open("lock-preview",pointer); return }
        if (key === "lock-settings") {
            dismiss()
            theme.showSettings("lock")
            return
        }
        if (!pointer && !page && !host.expanded) output = active?.screens[0] || host.focusedOutput || host.output || Quickshell.screens[0]
        if (key==="eyedropper") {capture.pickColor();return}
        if (key==="record-screen" || key==="capture" || key==="region") {
            if (page === "lock-preview" || host.folderDialog) return
            if (screencast.busy) {
                if (screencast.active || !screencast.finishing) screencast.finish(screencast.active)
                return
            }
            videoMode=key==="record-screen"
            if (videoMode) key="capture"
        }
        if (utilities.includes(key)) {
            if (["capture","region"].includes(key)) {
                if (capture.busy) {
                    capture.cancel()
                    host.notices.feedback(I18n.t("Captura cancelada"), "")
                    return
                }
                if (key === "region" && !capture.canRegion && (!limitedServices || capture.attached)) key = "capture"
            }
            open(key, pointer)
            return
        }
        if (key==="night") {
            const target=devices.find(item=>item.name===output?.name)
            if (target?.canAdjust && services.canChange) target.toggleNight()
            else open("display",pointer)
            return
        }
        if (key === "brightness-up" || key === "brightness-down") {
            const monitor = devices.find(item => item.name === output?.name) || devices[0]
            monitor?.light("step", key === "brightness-up" ? 5 : -5)
            return
        }
        if (key==="trail") {open("trail",pointer);return}
        if (key==="notepad") {
            if (page==="notepad") memo.item?.requestClose()
            else { deskIndex=0;open("notepad",pointer) }
            return
        }
        if (key==="notes"){note(-1,preferredOutput);return}
        if (key==="zones"){zones(0,preferredOutput);return}
        if (key==="calendar") {
            if (prefs.calendarSkin !== "material") { open("calendar",pointer); return }
            key="agenda"
        }
        if (["dashboard","agenda","system","weather","now"].includes(key)) {
            const name = key === "dashboard" ? "home" : key === "now" ? "music" : key
            if (prefs.lookId==="system:windows81" && prefs.launcherMode==="grid") {
                if (page!=="menu" || workspaceMenu) open("menu",pointer)
                if (page==="menu") currentMenu?.showDashboard(name)
                return
            }
            if (page === "dashboard" && dashboard?.tab === name) { dismiss(); return }
            if (page !== "dashboard") open("dashboard",pointer)
            dashboard?.resetView(name)
            return
        }
        if (key === "layout") { open("layout",pointer); return }
        if (key === "apps") {
            if (page !== "menu") open("menu",pointer)
            currentMenu?.openApps()
            return
        }
        if (key === "trash") {
            dismiss()
            const chosenFiles = prefs.defaultApps?.files || ""
            const useDolphin = chosenFiles === "org.kde.dolphin" || chosenFiles === "org.kde.dolphin.desktop" ||
                (!chosenFiles && DesktopEntries.byId("org.kde.dolphin"))
            Quickshell.execDetached(useDolphin ? ["dolphin","trash:/"] : ["xdg-open","trash:///"])
            return
        }
        if (key === "search") {
            if (prefs.lookId==="system:windows81" && prefs.launcherMode==="grid") {
                if (page!=="menu" || workspaceMenu) open("menu",pointer)
                if (page==="menu" && currentMenu?.startScreen) currentMenu.searchRequested=true
            } else open("search",pointer)
            return
        }
        if (key === "menubar") { open("desktop-menu",pointer); return }
        if (key === "wallpaper") { open("wallpaper",pointer); return }
        if (key === "wallpaper-random") { prefs.cycleWallpaper(1, true); return }
        if (key === "bar-style-cycle") {
            const styles = ["islands", "floating", "flush", "clear", "inset", "concave"]
            const idx = styles.indexOf(prefs.barStyle)
            prefs.setOption("barStyle", styles[(idx + 1) % styles.length])
            return
        }
        if (key === "windows") {
            if (host.compositor.canUseJay || portable.available) switchWindow(0,"enter")
            else { dismiss(); theme.showSettings("session") }
            return
        }
        if (key === "workspace-overview" && (host.compositor.hyprlandDesktop || host.compositor.canSwitchWorkspace)) { open(key,pointer); return }
        if (key === "menu") { open("menu",pointer); return }
        if (key === "notices") { open("notices",pointer);return }
        if (key === "notice-test") { host.notices.test();return }
        if (key === "notification-settings") { dismiss(); theme.showSettings("alerts"); return }
        if (key === "dynamic") { prefs.setOption("dynamicColors", !prefs.dynamicColors); return }
        if (key==="timer" || key==="alarms") {
            clockTab=key==="alarms" || clocks.ringSource==="alarm"?3:
                clocks.countdownRunning || clocks.ringSource==="countdown"?1:
                clocks.pomodoroRunning || clocks.ringSource==="pomodoro"?2:0
            key="timer"
        }
        if (["controls","updates","wellbeing","timer","privacy","audio","wifi","bluetooth","energy"].includes(key)) {
            if (controlsPage.item) controlsPage.item.sender=null
            controlDetail=key==="controls"?"":key
            if (page!=="controls") open("controls",pointer)
            else if (key==="controls") dismiss()
            return
        }
        if (key==="keyboard-settings" || key==="key-layout" || key==="key-locks") {
            dismiss()
            theme.showSettings("jay")
            if (theme.nativeEditor?.backendAvailable) theme.nativeEditor.selectGroup("keyboard")
            return
        }
        if (key==="tuning") { dismiss();theme.showSettings("tuning");return }
        if (key==="volume-up" || key==="volume-down") {services.stepVolume(false,key==="volume-up"?1:-1);return}
        if (key==="caffeine") {services.toggleInhibit(); return}
        if (key==="dnd") {prefs.doNotDisturb=!prefs.doNotDisturb;prefs.save();return}
        if (key === "bar" || key === "widgets") {
            if (key === "bar") prefs.barVisible = !prefs.barVisible
            else prefs.widgetsVisible = !prefs.widgetsVisible
            prefs.save()
            return
        }
        if (key === "next" || key === "prev" || key === "toggle") {
            if (key === "next") player?.next()
            else if (key === "prev") player?.previous()
            else player?.togglePlaying()
            return
        }
        if (key === "mute" || key === "mic") {
            services.toggleMute(key === "mic")
            return
        }
        if (key === "looks") { dismiss();theme.showSettings("looks");return }
        if (key === "bar-editor") { contentPage="bar-editor";return }
        if (key === "settings" || key === "customize" || key === "keys" || key === "blank") {
            dismiss()
            theme.showSettings(key === "settings" ? "colors" : key === "keys" ? "jay" : "menu")
            if (key==="keys" && theme.nativeEditor?.backendAvailable) theme.nativeEditor.selectGroup("shortcuts")
            return
        }
        const choice = prefs.resolve(key)
        if (key === "terminal" && !prefs.defaultApps?.terminal && koral.available) {
            dismiss()
            Quickshell.execDetached([koral.program])
        } else if (choice.entry) {
            dismiss()
            launchEntry(choice.entry)
        } else {
            if (page !== "menu") open("menu",pointer)
            error = "Escolha outro aplicativo para esse atalho."
            currentMenu?.openApps()
        }
    }
    Process {
        id: koral
        readonly property string program: Quickshell.env("HOME") + "/.local/bin/koral"
        property bool available: false
        command: ["test","-x",program]
        running: true
        onExited: code => available = code === 0
    }
    function launchEntry(entry: var): void {
        if (!entry) return
        const needs = DesktopLaunch.needsHelper(entry, Quickshell.env("QT_QPA_PLATFORMTHEME") || "")
        if (needs && !!entry.execString) {
            const terminalCmd = entry.runInTerminal === true
                ? (koral.available ? koral.program : (prefs.resolve("terminal")?.entry?.command?.[0] || ""))
                : ""
            Quickshell.execDetached(DesktopLaunch.helperArgs(
                Quickshell.env("ANANTA_PYTHON") || "python3",
                Quickshell.shellPath("desktop_launch.py"),
                entry,
                terminalCmd))
        } else {
            entry.execute()
        }
    }
    function day(d: date, screen: var): void {
        preferredOutput=screen
        if (page !== "dashboard") open("dashboard",true)
        preferredOutput=null
        dashboard?.openDay(d)
    }
    function step(direction: int): void {
        const n = sequence.length
        if (n) current = (current + direction + n) % n
    }
    function switchWindow(delta: int, modifier: string): void {
        if (recording) return
        if (!host.compositor.canUseJay) {
            if (!portable.begin(delta,modifier)) return
        } else if (page === "windows") {
            step(delta)
            held = modifier
        } else {
            const order = []
            for (const w of [active].concat(recent,windows))
                if (w && windows.includes(w) && !order.includes(w)) order.push(w)
            sequence = order
            current = order.length ? 0 : -1
            held = modifier
            if (order.length > 1 && delta && (modifier === "enter" || active || delta < 0)) step(delta)
            open("windows",!!preferredOutput)
        }
        if (modifier !== "enter") stale.restart()
        else stale.stop()
    }
    function confirm(modifier: string): void {
        if (page !== "windows" || (modifier && modifier !== held)) return
        if (portable.epoch || !host.compositor.canUseJay) {
            portable.confirm(modifier)
            return
        }
        const target = sequence[current]
        dismiss()
        if (target && windows.includes(target)) {
            target.activate()
            recent = [target].concat(recent.filter(w => w && w !== target))
        }
    }
    Timer { id: stale; interval: 12000; onTriggered: if (controller.page==="windows") controller.dismiss() }
    // Jay can restore the old toplevel when an input layer finally unmaps.
    // Remove it synchronously on Alt release. Only this empty-input dimmer
    // fades; no title, thumbnail, keyboard grab or activation timer survives.
    PanelWindow {
        screen: controller.liveOutput
        visible: controller.host.displays.length > 0 && controller.switching && !controller.recording
        color: "transparent"
        anchors { top:true; bottom:true; left:true; right:true }
        exclusionMode: ExclusionMode.Ignore
        WlrLayershell.layer: WlrLayer.Top
        WlrLayershell.keyboardFocus: WlrKeyboardFocus.None
        WlrLayershell.namespace: "mafu-alternador-fundo"
        mask: Region {}
        Rectangle {
            anchors.fill: parent
            color: controller.prefs.switcherSkin!=="material" && switcherLoader.item?.backdropColor || "#48060814"
            opacity: controller.presence
        }
    }
    PanelWindow {
        id: overlay
        screen: controller.liveOutput
        visible: controller.host.displays.length > 0 && !!controller.presented && controller.closing !== "windows"
        color: "transparent"
        anchors { top:true; bottom:true; left:true; right:true }
        exclusionMode: ExclusionMode.Ignore
        WlrLayershell.layer: WlrLayer.Overlay
        WlrLayershell.keyboardFocus: controller.page?WlrKeyboardFocus.Exclusive:WlrKeyboardFocus.None
        readonly property bool barPassThrough: !!controller.page && controller.prefs.barVisible &&
            !!controller.prefs.onDisplay("barOutputs", overlay.screen?.name) &&
            !["region","annotate","lock-preview","power-menu","logout","welcome","layout","windows"].includes(controller.page) &&
            !(controller.page === "menu" && controller.prefs.launcherMode === "spaces") &&
            !(controller.page === "menu" && controller.menuView === "SpaceLauncher")
        readonly property int barCut: barPassThrough ? controller.prefs.barDepthFor(screen) : 0
        mask: Region {item:interactive}
        Item {
            id:interactive
            x: controller.prefs.barEdge === "left" ? overlay.barCut : 0
            y: controller.prefs.barEdge === "top" ? overlay.barCut : 0
            width:controller.page?Math.max(0,parent.width-(controller.prefs.vertical?overlay.barCut:0)):0
            height:controller.page?Math.max(0,parent.height-(controller.prefs.vertical?0:overlay.barCut)):0
        }
        WlrLayershell.namespace: "mafu-ferramentas"
        Item {
            id: overlayKeys
            // The opening wordmark must never crossfade across desktop text.
            opacity: controller.page==="welcome" ? 1 : controller.presence
            enabled:!!controller.page
            anchors.fill: parent
            focus: true
            Keys.priority: Keys.BeforeItem
            Keys.onPressed: e => {
                e.accepted = true
                if (controller.page==="trail") {trailPane.item?.key(e);return}
                if (controller.page==="notepad") {memo.item?.key(e);return}
                if (controller.page==="annotate") {annotation.item?.key(e);return}
                if (controller.capturing) { capturePanel.item?.key(e); return }
                if (controller.utilities.includes(controller.page)) { utilityPanel.item?.key(e); return }
                if (controller.page === "power-menu") { powerView.item?.press(e); return }
                if (controller.page === "logout") { logout.item?.press(e); return }
                if (controller.page === "welcome") { welcome.item?.press(e); return }
                if (controller.page === "lock-preview") {
                    if (e.key === Qt.Key_Escape) controller.dismiss()
                    else lockDemo.item?.demonstrate(e.key)
                    return
                }
                if (controller.page==="calendar") { dates.item?.key(e); return }
                if (controller.page==="notices") { noticesPanel.item?.key(e); return }
                if (controller.page==="desktop-menu") { desktopMenus.item?.key(e);return }
                if (controller.page === "layout") { layoutEditor.item?.key(e);return }
                if (controller.page === "dashboard") { controller.dashboard?.key(e); return }
                if (controller.page === "menu" || controller.page === "search") { controller.currentMenu?.press(e); return }
                if (controller.page === "wallpaper") { controller.gallery?.press(e); return }
                if (controller.page==="windows") { WindowKeys.pressed(controller,e); return }
                if (controller.page === "controls") {
                    if (e.key===Qt.Key_Escape || e.key===Qt.Key_Back) {
                        if (controller.controlDetail) controlsPage.item?.home()
                        else controller.dismiss()
                    } else e.accepted=false
                    return
                }
                if (e.key === Qt.Key_Escape) { controller.dismiss(); return }
            }
            Keys.onReleased: e => {
                if (controller.page==="power-menu") {powerView.item?.release(e);e.accepted=true}
                else WindowKeys.released(controller,e)
            }
            Loader {
                id:powerView
                anchors.fill:parent
                enabled: !controller.covering
                active: controller.contentPage === "power-menu" && !controller.recording
                sourceComponent:PowerMenu {tools:controller}
            }
            Loader {
                id: logout
                anchors.fill: parent
                enabled: !controller.covering
                active: controller.contentPage === "logout" && controller.canLogout && !controller.recording
                sourceComponent: SessionExit { tools: controller }
            }
            Loader {
                id: welcome
                anchors.fill: parent
                enabled: !controller.covering
                active: controller.contentPage === "welcome" && !controller.recording
                onActiveChanged: if (active) setSource("WelcomeScene.qml", {tools:controller}); else source = ""
                onStatusChanged: if (status === Loader.Error && controller.page === "welcome") controller.dismiss()
            }
            Loader {
                id:annotation
                anchors.fill:parent
                z: 30
                active:controller.page==="annotate" && !!snapshots.sourcePath && !controller.recording
                onActiveChanged: {
                    if (!active) {source="";return}
                    const args={tools:controller,sourcePath:snapshots.sourcePath}
                    if (snapshots.sampling) {
                        args.format=controller.prefs.setup.colorFormat
                        args.history=snapshots.keepColors?snapshots.colors:[]
                    }
                    setSource(Qt.resolvedUrl(snapshots.sampling?"ScreenColorPicker.qml":"CaptureEditor.qml"),args)
                }
                onLoaded: {
                    item.cancelled.connect(snapshots.cancel)
                    if (snapshots.sampling) item.picked.connect(snapshots.picked)
                    else item.submitted.connect(snapshots.submit)
                    if ("busy" in item) item.busy=Qt.binding(()=>snapshots.submitting)
                    item.enter()
                }
                onStatusChanged:if (status===Loader.Error) snapshots.cancel()
            }
            ToolView {
                id: utilityPanel
                objectName: "utility-base"
                enabled: !controller.covering
                tools: controller
                view: ["clipboard","display"].includes(controller.contentPage) && !controller.recording ?
                    (controller.contentPage==="clipboard" && controller.limitedServices && !controller.clip.attached ?
                     "ServicePanel" : "Utilities") : ""
            }
            ToolView {
                id: capturePanel
                objectName:"service-capture"
                z: 20
                tools: controller
                view: controller.capturing && !controller.recording ?
                    (controller.serviceInfo ? "ServicePanel" : "Utilities") : ""
            }
            ToolView {
                id: switcherLoader
                enabled: !controller.covering
                tools: controller
                view: (controller.switching || controller.backdrop==="windows") ? (controller.prefs.switcherSkin==="material" ? "WindowSwitcher" : "SystemSwitcher") : ""
            }
            ToolView { id: menuPane; enabled: !controller.covering; tools: controller; view: controller.activeMenuView }
            ToolView {
                id: desktopMenus
                enabled: !controller.covering
                tools: controller
                view: controller.contentPage === "desktop-menu" ? "DesktopMenus" : ""
            }
            ToolView { id: galleryPane; enabled: !controller.covering; tools: controller; view: controller.contentPage === "wallpaper" ? "WallpaperPicker" : "" }
            Loader {
                id: lockDemo
                anchors.fill: parent
                active: controller.presented === "lock-preview"
                sourceComponent: Component {
                    LockView { host: controller.host; theme: controller.theme; preview: true }
                }
            }
            ToolView {
                id: layoutEditor
                enabled: !controller.covering
                tools: controller
                view: controller.contentPage === "layout" ? "WidgetEditor" : ""
            }
            ToolView {
                id: barEditor
                enabled: !controller.covering
                tools: controller
                view: controller.contentPage === "bar-editor" ? "BarEditor" : ""
            }
            ToolView {
                id: controlsPage
                enabled: !controller.covering
                tools: controller
                view: controller.contentPage === "controls" ? "QuickControls" : ""
            }
            ToolView {
                id: dates
                enabled: !controller.covering
                tools: controller
                view: controller.contentPage === "calendar" ? "CalendarFlyout" : ""
            }
            ToolView {
                id: noticesPanel
                enabled: !controller.covering
                tools: controller
                view: controller.contentPage==="notices" ? (controller.limitedServices && !controller.host.notices.items.length &&
                    !controller.host.notices.canReceive ? "ServicePanel" : "NoticePanel") : ""
            }
            NotepadHost { id:memo; tools:controller }
            TrailHost {id:trailPane;tools:controller}
            ToolView {
                id: editor
                enabled: !controller.covering
                tools: controller
                view: ["notes","zones"].includes(controller.contentPage) ? "DeskEditor" : ""
            }
            ToolView { id: dashboardPane; enabled: !controller.covering; tools: controller; view: controller.contentPage === "dashboard" ? "Dashboard" : "" }
        }
    }
    IpcHandler {
        target: "shell"
        // Process-local health only. Do not include titles, state or clipboard data.
        function ponte():int { return Quickshell.processId }
        function menu(): void { controller.action("menu",false) }
        function bloquear(): void { controller.action("lock",false) }
        function bloqueio(): string {
            const g = controller.host.guard
            return JSON.stringify({locked:g.locked,secure:g.secure,native:g.canLock,available:!!g.serviceDir,problem:g.problem})
        }
        function fundos(): void { controller.action("wallpaper",false) }
        function painel(): void {
            if (controller.recording) return
            if (controller.page) { controller.dismiss(); return }
            if (!controller.host.expanded) controller.output=controller.active?.screens[0] || controller.host.focusedOutput || controller.host.output || Quickshell.screens[0]
            controller.host.expanded = !controller.host.expanded
            if (controller.host.expanded) controller.host.raisePanel()
        }
        function acao(name: string): void { controller.action(name,false) }
        function proxima(modifier: string): void { controller.switchWindow(1,modifier) }
        function anterior(modifier: string): void { controller.switchWindow(-1,modifier) }
        function confirmar(modifier: string): void { controller.confirm(modifier) }
        function fechar(): void { controller.dismiss() }
        function favorito(number: int): void {
            if (number >= 1 && number <= controller.prefs.count) controller.action(controller.prefs.slots[number-1],false)
        }
        function estilo(id: string): void { if(!controller.recording) controller.prefs.useLook(id) }
        function aparencia(): string { return JSON.stringify({id:controller.prefs.lookId,look:controller.prefs.appearance(),saved:controller.prefs.customLooks.map(l=>l.name)}) }
        function estado(): string {
            return JSON.stringify({page:controller.page, menuView:controller.menuView, screen:controller.output?.name || controller.host.output?.name, windows:controller.windows.length, current:controller.current,
                selected:controller.currentMenu?.selected ?? -1, index:controller.gallery?.current ?? 0,
                apps:controller.prefs.apps.length, slotCount:controller.prefs.slots.length, count:controller.prefs.count,
                view:controller.dashboard?.tab || "home", day:controller.page==="calendar" ? dates.item?.keyDate : (controller.dashboard?.dayKey || ""), notes:controller.prefs.notes.length, zoneCount:controller.prefs.worldZones.length, tasks:controller.prefs.todos.length, weather: controller.host.weather.available,
                notices:{available:controller.host.notices.available,unread:controller.host.notices.unread,count:controller.host.notices.items.length,banner:!!controller.host.notices.banner,quiet:controller.prefs.doNotDisturb},
                dynamicColors:controller.prefs.dynamicColors, motion:controller.prefs.motion, expanded:controller.host.expanded,
                dashboard:controller.theme.page, settingsPage:controller.theme.section, settingsSkin:controller.prefs.settingsSkin, ready:controller.prefs.ready, error:controller.error || controller.prefs.error})
        }
    }
}
