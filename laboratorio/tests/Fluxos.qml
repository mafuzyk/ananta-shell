pragma ComponentBehavior: Bound
import QtQuick
import QtTest
import Quickshell
import Quickshell.Io
import Quickshell.Wayland
import Quickshell.WindowManager

// Included only in the throwaway copy of the private UI harness.
Item {
    id: probe
    required property var host
    required property var theme
    readonly property var p: host.profile
    readonly property var m: host.profiles
    readonly property bool isolated: Quickshell.env("MAFU_NESTED") === "1" &&
        /^\/tmp\/validar-jay-[\w-]+\/runtime$/.test(Quickshell.env("XDG_RUNTIME_DIR")) &&
        host.output?.name === "VO-Lab"
    property bool windowsOpen: false
    property bool duplicateTitle: false
    property string problem: ""
    TestEvent { id: events }

    // Test-only counters. Never expose pixels, titles or IDs in measurements.
    property double started: 0
    property int firstFrame: -1
    Connections {
        target: probe.started && probe.firstFrame < 0 ? probe.host.tools.testWindow : null
        function onFrameSwapped(): void {
            if (probe.started && probe.host.tools.page)
                probe.firstFrame = Date.now() - probe.started
        }
    }

    // Observe production transitions instead of relying on guessed delays or
    // a particular framerate on a software-rendered virtual output.
    property bool sampleMotion: false
    property int vinylUpdates: 0
    Connections {
        target: probe.isolated ? probe.host.tools.testDash : null
        function onRecordPhaseChanged(): void {
            const phase=probe.host.tools.testDash.recordPhase
            if (phase>0 && phase<1) ++probe.vinylUpdates
        }
    }
    property bool entered: false
    property bool exited: false
    property bool resumed: false
    property bool reverse: false
    Connections {
        target: probe.host.tools
        enabled: probe.isolated && probe.sampleMotion
        function onPresenceChanged(): void {
            const t = probe.host.tools
            if (t.presence <= .13 || t.presence >= .99) return
            if (t.page) probe.entered = true
            else if (t.closing === "dashboard") {
                probe.exited = true
                if (!probe.reverse) return
                probe.reverse = false
                Qt.callLater(probe.reopen)
            }
        }
    }
    function reopen(): void {
        const t = host.tools
        if (!isolated || t.closing !== "dashboard" || t.page || t.previews || t.sequence.length) return
        const progress = t.presence
        t.action("dashboard", false)
        resumed = t.page === "dashboard" && !t.closing && Math.abs(t.presence - progress) < .01
    }
    // Mount the production buttons on a short, private test surface. The only
    // pin is one group of test windows. This host cannot launch any program.
    property bool groupMode: false
    z: 8000
    PanelWindow {
        id: layer
        visible: probe.isolated && probe.groupMode && probe.windowsOpen
        screen: probe.host.output
        implicitWidth: 180; implicitHeight: 180
        exclusionMode: ExclusionMode.Ignore
        WlrLayershell.layer: WlrLayer.Overlay
        WlrLayershell.keyboardFocus: WlrKeyboardFocus.None
        WlrLayershell.namespace: "teste-grupos"
        color: "transparent"
        Loader {
            id: fixture
            active: probe.isolated && probe.groupMode && probe.windowsOpen
            sourceComponent: Item {
                id: group
                width: 180; height: 180
                readonly property var output: probe.host.output
                readonly property bool session: false
                readonly property var now: probe.host.now
                readonly property var locale: probe.host.locale
                function iconUrl(key:string):string { return "" }
                function appIconUrl(key:string):string { return "" }
                readonly property QtObject tools: QtObject {
                    readonly property var windows: probe.host.tools.windows
                    readonly property var active: probe.host.tools.active
                    function fromScreen(key:string, screen:var):void {
                        probe.problem = "O clique tentou iniciar outro aplicativo"
                    }
                }
                readonly property var pin: ({id:"app:"+tools.windows[0]?.appId, symbol:"apps", name:"Laboratório"})
                function resolve(key:string):var { return pin }
                readonly property var profile: ({
                    entries:[], slots:[pin.id], count:1, menu:[pin], useFavorites:true, resolve:resolve,
                    dockRunning:true, dockSide:"bottom", dockMode:"fixed", dockSize:38, panelCurve:"soft",
                    barBorder:true, panelAlpha:100, colorful:false, motion:false
                })
                AppStrip {
                    id: strip
                    output:group.output; host:group; theme:probe.theme; skin:"fluent"; side:36
                }
                AppDock {
                    id: shelf
                    y:80; host:group; theme:probe.theme
                }
                function button(node:var):var {
                    if (node?.multiple && node?.siblings?.length===3) return node
                    for (const child of node?.children || []) {
                        const found=button(child)
                        if (found) return found
                    }
                    return null
                }
                function press(kind:string):void {
                    const control=button(kind==="strip"?strip:shelf)
                    if (!control || !control.visible || !control.enabled ||
                            !events.mouseClick(control,control.width/2,control.height/2,Qt.LeftButton,Qt.NoModifier,5))
                        probe.problem="Botão agrupado indisponível: "+kind
                }
            }
        }
    }

    function find(node: var, key: string): var {
        if (!node?.visible) return null
        if (node.objectName === key) return node
        for (const child of node.children || []) {
            const found = find(child, key)
            if (found) return found
        }
        return null
    }
    // A missing Material ligature renders its raw text (e.g. "forest").
    // Inspect the visible, laid-out labels instead of trusting a valid font.
    function iconFits(node:var):bool {
        if (!node?.visible || !node.opacity) return true
        if (node.glyph && node.text === node.glyph && node.font && node.implicitWidth>node.font.pixelSize*1.55) {
            probe.problem = "Ligatura ausente: "+node.glyph
            return false
        }
        for (const child of node.children || []) if (!iconFits(child)) return false
        return true
    }
    function inView(item:var):bool {
        if (!item?.visible || item.width<1 || item.height<1) return false
        for (let parent=item.parent;parent;parent=parent.parent) {
            if (parent.clip) {
                const pt=item.mapToItem(parent,item.width/2,item.height/2)
                if (pt.x<0 || pt.y<0 || pt.x>=parent.width || pt.y>=parent.height) return false
            }
        }
        return true
    }
    function markReady(node:var):bool {
        const image=find(node,"ananta-mark")
        return inView(image) && image.status===Image.Ready && image.width===image.height &&
            image.fillMode===Image.PreserveAspectFit && Qt.resolvedUrl(image.source).toString()===Qt.resolvedUrl("icons/ananta-symbolic.svg").toString()
    }
    function click(key: string): void {
        const control = find(key.startsWith("space-") || key.startsWith("workspace-") ? host.tools.testOverlay :
            key==="bar-launcher" || key==="bar-button-dashboard" ? host.testTopBar :
            key === "languages-tab" && theme.themed ? find(theme,"settings-nav") :
            key.startsWith("quick-") || key.startsWith("utility-") ? host.tools.testOverlay :
            key.startsWith("notice-") ? host.tools.testPanel :
            key.startsWith("intro-") ? host.tools.testWelcome : theme, key)
        if (!control?.enabled || control.width < 2 || control.height < 2 ||
                !events.mouseClick(control, control.width/2, control.height/2, Qt.LeftButton, Qt.NoModifier, 5))
            problem = "Controle inacessível: " + key
    }
    Repeater {
        model: probe.windowsOpen ? ["Aurora", "Íris", "Órbita"] : []
        Item {
            id: owner
            required property string modelData
            required property int index
            FloatingWindow {
                title: probe.duplicateTitle && owner.index < 2 ? "Sem título" : owner.modelData
                visible: true
                implicitWidth: 430
                implicitHeight: 280
                color: ["#402433","#123a46","#31234d"][owner.index]
                Rectangle {
                    anchors.centerIn: parent
                    width: Math.min(parent.width*.80,parent.height*.62)
                    height: width
                    radius: owner.index === 2 ? width/2 : width/6
                    rotation: owner.index === 1 ? -12 : 0
                    color: ["#ffb4a0","#7ae0d0","#cfb1ff"][owner.index]
                    Text {
                        anchors.centerIn: parent; rotation:-parent.rotation
                        text:owner.modelData.charAt(0)
                        font.pixelSize: parent.width*.54; font.bold:true
                        color:"#221932"
                    }
                }
                Text {
                    anchors.horizontalCenter:parent.horizontalCenter; y:parent.height*.83
                    font.pixelSize:Math.min(parent.width*.11,parent.height*.08)
                    font.bold:true; color:"#fefefe"; text:owner.modelData
                }
            }
        }
    }

    IpcHandler {
        enabled: probe.isolated
        target: "laboratorio"
        function medir(page:string):void {
            if (!probe.isolated || probe.host.tools.presented ||
                    !["menu","dashboard","wallpaper","windows"].includes(page)) return
            probe.firstFrame = -1
            probe.started = Date.now()
            probe.host.tools.action(page, false)
        }
        function amostra():string {
            const t = probe.host.tools
            return JSON.stringify({page:t.page, presented:t.presented, first:probe.firstFrame,
                shown:t.presence===1 && !t.waitingFrame, loaded:!!t.previews,
                frames:t.previews?.count || 0,
                encoded:Object.values(t.previews?.frames || {}).reduce((a,s)=>a+s.length,0)})
        }
        function miniatura(index:int): string {
            // The discarded test copy is the only code that can inspect pixels.
            // Reject other windows, duplicate titles and every other shell surface.
            if (!probe.isolated || !probe.windowsOpen || probe.duplicateTitle) return ""
            const tools = probe.host.tools
            const allowed = ["Aurora","Íris","Órbita"]
            if (tools.page!=="windows" || tools.sequence.length!==3 || !tools.previews ||
                !tools.sequence.every(w=>allowed.includes(w?.title))) return ""
            return tools.previews.imageFor(index)
        }
        function utilitarios(): string {
            if (!probe.isolated) return "{}"
            const t = probe.host.tools, c = t.clip, d = t.devices[0]
            return JSON.stringify({page:t.page, busy:t.capture.busy, capture:t.capture.available, copied:t.capture.result,
                delay:t.capture.delay,remaining:t.capture.remaining,destination:t.capture.destination,
                images:c.images, pictures:c.entries.filter(entry => !!entry.key).length, issue:c.issue,
                enlarged:!!t.testUtility?.preview, shown:probe.find(t.testUtility,"utility-full-image")?.status===Image.Ready,
                opt:c.optedIn, ready:c.ready, paused:c.paused, count:c.entries.length, failed:c.failed, available:c.available,
                output:d?.name, hardware:d?.hardware, preview:d?.kelvin, status:d?.status, focused:t.testUtility?.pasting,
                regionWidth:t.testUtility?.selectionWidth,matches:t.testUtility?.rows.length, problem:probe.problem})
        }
        function lancador():string {
            if (!probe.isolated) return "{}"
            const t=probe.host.tools, p=probe.p, menu=t.currentMenu
            const spaces=p.launcherMode==="spaces" && t.page==="menu"
            const key=probe.find(t.testOverlay,"space-input")
            const board=probe.find(t.testOverlay,"space-board")
            const file=probe.find(probe.theme,"local-images-lab")
            const bar=probe.find(probe.host.testTopBar,"bar-launcher")
            return JSON.stringify({
                page:t.page, ready:!p.saving && !probe.host.testSaving && p.ready,
                issue:probe.problem || p.error || t.error || (spaces?menu.issue:""),
                mode:p.launcherMode, grid:p.overviewGrid, kind:p.launcherIcon, tinted:p.launcherIconTint,
                columns:spaces?menu.columnCount:0, lines:spaces?menu.rowCount:0,
                file:p.launcherIconPath.split("/").pop(), folder:probe.host.folderDialog,
                imageReady:file?.canAccept ?? false, opened:!!bar, expanded:probe.host.expanded,
                surfaces:WindowManager.windowsets.map(w=>[w?.name,w?.active,w?.projection?.screens?.map(s=>s.name)]),
                field:!!key?.activeFocus, cols:spaces?menu.names.length:0,
                bounds:board?[board.x,board.y,board.width,board.height]:[],
                workspace:spaces?menu.workspace:"", selected:spaces?menu.selected:-1,
                tiles:spaces?menu.tileCount:0, frames:spaces?menu.frameCount:0,
                remember:p.rememberPreviews,kept:spaces?menu.kept:0,
                query:spaces?menu.query:"", answer:spaces?menu.answer:"", count:spaces?menu.matches.length:0,
                testApp:spaces && menu.matches[menu.selected]?.id==="app:org.ananta.WorkspaceTest",
                showing:t.page?t.presence===1 && !t.waitingFrame:!t.presented, iconTab:!!probe.find(probe.theme,"icon-option-auto")
            })
        }
        function atalhos():string {
            if (!probe.isolated) return "{}"
            const host=probe.host, t=host.tools, jay=probe.theme.settings()
            const logout=probe.find(t.testOverlay,"quick-logout")
            const safeLock=probe.find(t.testOverlay,"quick-lock")
            const warning=probe.find(probe.theme,"lock-availability")
            const preview=probe.find(t.testOverlay,"preview-indicator")
            const devices=["wifi","bluetooth","output","mic"].map(k=>probe.find(t.testOverlay,"quick-"+k))
            const unavailable=I18n.t("Indisponível")
            const controls=["top","bottom","left","right"].map(side=>probe.find(probe.theme,"bar-edge-"+side))
            const c=host.compositor, snap=c.snapshot
            const viewer=probe.find(probe.theme,"session-overview")
            const space=probe.find(viewer,"filter-space-1")
            const native=WindowManager.windowsets.find(w=>w.active && w.projection?.screens?.some(s=>s.name==="VO-Lab"))
            return JSON.stringify({
                page:t.page, expanded:host.expanded, panel:probe.theme.Window.window?.visible,
                ready:jay.ready, recording:t.recording, key:jay.recordingKey, color:jay.pickingColor,
                jayError:jay.status, jayLoading:jay.loading, fields:jay.fields.length,
                limited:host.guard.canLock===false && !host.guard.secure && !host.guard.locked && !host.guard.serviceDir,
                report:probe.inView(warning) && !!host.guard.problem && warning.text===I18n.t(host.guard.problem)
                    && !warning.truncated && !probe.find(probe.theme,"lock-now")?.enabled,
                demo:!!preview && preview.text===I18n.t("Prévia  ·  Tela desbloqueada  ·  Esc para voltar"),
                demoButton:probe.inView(safeLock) && safeLock.Accessible.name===I18n.t("Ver prévia do bloqueio"),
                noDevices:devices.every(d=>probe.inView(d) && !d.enabled && !!d.Accessible.name &&
                    d.Accessible.description===unavailable),
                noAudio:host.notices.banner?.summary===I18n.t("Áudio indisponível"),
                noMic:host.notices.banner?.summary===I18n.t("Microfone indisponível"),
                work:native?.name || "",
                observer:c.backend, verified:c.identityValid, role:c.role, phase:snap.phase,
                outputs:snap.outputs.length, current:!!native && snap.spaces.some(
                    s=>s.active && s.name===native.name && s.outputIds.includes("VO-Lab")),
                overview:!!viewer && viewer.connected && viewer.compositor==="Jay" &&
                    viewer.windows.length===snap.windows.length && viewer.outputs.length===1 &&
                    viewer.windows.every(w=>w.spaceId===null) && !!space && !space.enabled && probe.iconFits(viewer),
                hasWindow:snap.windows.length>0, reason:snap.capabilities.observeOutputs.reason,
                clear:!jay.shortcut && !jay.colorField, side:probe.p.barEdge, language:probe.p.language,
                skin:probe.p.controlsTheme, idle:host.canDetach===true && host.uiHealthy===true,
                mark:probe.find(t.testOverlay,"quick-revision-B")?"B":probe.find(t.testOverlay,"quick-revision-A")?"A":"",
                vertical:probe.p.vertical, saving:host.testSaving || probe.p.saving,
                open:controls.every(c=>probe.inView(c)) && controls.filter(c=>c?.selected).length===1,
                visible:probe.inView(logout), fit:!!logout && logout.contentItem.size<=logout.width &&
                    logout.contentItem.size<=logout.height && !!logout.Accessible.name,
                problem:probe.problem, shown:!t.closing && !t.waitingFrame && (!t.page || t.presence===1)
            })
        }
        function passo(action: string): void {
            if (!probe.isolated) return
            probe.problem = ""
            const p = probe.p, m = probe.m
            if (action==="hide-jay") probe.host.expanded=false
            else if (action==="request-without-provider") {
                if (probe.host.guard.canLock || probe.host.guard.locked || probe.host.guard.secure ||
                    probe.host.guard.serviceDir || probe.host.compositor.role!=="lab") {
                    probe.problem="A ação de teste exige um laboratório sem serviço de bloqueio."
                    return
                }
                probe.host.tools.action("lock",false)
            }
            else if (action==="session-tab") probe.click("session-tab")
            else if (action==="show-jay") probe.theme.openJay(true)
            else if (action==="show-key") {
                const j=probe.theme.settings()
                j.recordFor(j.fields.find(f=>f.id==="shell_terminal"))
            } else if (action==="show-color") {
                const j=probe.theme.settings()
                j.pickColor(j.fields.find(f=>f.kind==="color"))
            } else if (action==="stale-key") probe.theme.settings().shortcut=({id:"shell_terminal"})
            else if (action==="bar-edge-panel") {probe.theme.showSettings("bar");probe.theme.studio("bar")}
            else if (action.startsWith("edge-key:")) {
                const button=probe.find(probe.theme,"bar-edge-"+p.barEdge)
                if (!button || !probe.inView(button) || !button.Accessible.checked || !button.Accessible.name)
                    probe.problem="Posição da barra sem nome ou seleção acessível"
                else {
                    button.forceActiveFocus(Qt.TabFocusReason)
                    events.keyClick(({end:Qt.Key_End,home:Qt.Key_Home,right:Qt.Key_Right,left:Qt.Key_Left})[action.slice(9)],Qt.NoModifier,5)
                }
            }
            else if (action.startsWith("edge-skin:")) p.setOption("controlsTheme",action.slice(10))
            else if (action==="quick-gear" || action.startsWith("bar-edge-")) probe.click(action)
            else if (action.startsWith("edge-lang:")) p.setOption("language",action.slice(10))
            else if (action==="launcher-folder") {p.folder=Quickshell.env("HOME")+"/Emblemas";p.save()}
            else if (action==="launcher-chars" || action==="launcher-math" || action==="launcher-find") {
                for (const ch of action==="launcher-math"?"120/4":action==="launcher-find"?"quasarenia":"dash")
                    if (!events.keyClickChar(ch,Qt.NoModifier,5)) probe.problem="Digitação sem foco"
            } else if (action==="launcher-down") events.keyClick(Qt.Key_Down,Qt.NoModifier,5)
            else if (action==="launcher-first") events.keyClick(Qt.Key_1,Qt.ControlModifier,5)
            else if (action==="launcher-end") events.keyClick(Qt.Key_End,Qt.NoModifier,5)
            else if (action==="launcher-start") events.keyClick(Qt.Key_Home,Qt.NoModifier,5)
            else if (action==="launcher-saved") p.storeLook("Meu ícone",false)
            else if (action==="launcher-restored") p.useLook(p.customLooks[0].id)
            else if (action==="launcher-undo") p.undoLook()
            else if (/^(bar-tab-|bar-launcher|bar-button-|icon-|menu-|space-|workspace-)/.test(action)) probe.click(action)
            else if (action === "motion-watch") {
                probe.entered = probe.exited = probe.resumed = probe.reverse = false
                probe.sampleMotion = true
            } else if (action === "motion-reverse") {
                probe.reverse = true
                probe.host.tools.dismiss()
            } else if (action === "motion-end") probe.sampleMotion = false
            else if (action === "note-a" || action === "note-b") {
                p.notes = [action === "note-a" ? "Nota A" : "Nota B"]
                p.save()
            } else if (action === "discard-state") p.reloadFromDisk()
            else if (action === "reset-state") {
                p.notes = []
                p.settingsDensity = "normal"
                p.save()
            } else if (action === "private" || action === "defaults") {
                const allow = action === "defaults"
                p.showBanners = allow
                p.lockAvatar = allow
                p.lockPanels = allow
                p.titleOnly = !allow
                p.showThumbnails = allow
                p.save()
            } else if (action === "name") {
                probe.click("profile-name")
                for (const ch of "aurora") {
                    if (!events.keyClickChar(ch, Qt.NoModifier, 5)) probe.problem = "digitação sem foco"
                }
            } else if (action === "picker-close") {
                events.keyClick(Qt.Key_Escape, Qt.NoModifier, 5)
            } else if (action === "mix") {
                p.setOption("barEdge","left")
                p.setOption("barTheme","apple")
                p.setOption("launcherMode","start")
                p.setOption("dockEdge","right")
                p.setOption("dockStyle","rail")
                p.setOption("dockMode","fixed")
                p.setOption("controlsTheme","yaru")
                p.setOption("notificationsTheme","apple")
                p.setOption("settingsTheme","breeze")
                p.setOption("switcherTheme","fluent")
                p.setOption("wallpaperTheme","breeze")
                p.setOption("dashboardTheme","yaru")
                p.setOption("dynamicColors",true)
            } else if (action === "draft") {
                const j = probe.theme.settings()
                j.change("show_bar", !j.values.show_bar, true)
            } else if (action === "discard") probe.theme.settings().undoDraft()
            else if (action === "notes") {
                p.notes = ["Anotação feita depois de aplicar"]
                p.save()
            } else if (action === "open-windows") probe.windowsOpen = true
            else if (action === "groups-on") probe.groupMode = true
            else if (action === "groups-off") probe.groupMode = false
            else if (action === "group-strip" || action === "group-dock") fixture.item.press(action.slice(6))
            else if (action === "close-windows") { probe.windowsOpen = false; probe.duplicateTitle = false }
            else if (action === "duplicate") probe.duplicateTitle = true
            else if (action === "unique") probe.duplicateTitle = false
            else if (action === "open-folder") events.keyClick(Qt.Key_O, Qt.ControlModifier, 5)
            else if (action === "open-profile") probe.host.chooseLocal("profile")
            else if (action === "open-avatar") probe.host.chooseLocal("avatar")
            else if (action === "grid") p.setOption("launcherMode","grid")
            else if (action === "end") events.keyClick(Qt.Key_End, Qt.NoModifier, 5)
            else if (action === "home") events.keyClick(Qt.Key_Home, Qt.NoModifier, 5)
            else if (action === "search-a") events.keyClickChar("a", Qt.NoModifier, 5)
            else if (action === "icons") p.setOption("showThumbnails",false)
            else if (action === "photos") p.setOption("showThumbnails",true)
            else if (action === "compact") p.setOption("titleOnly",true)
            else if (action === "normal") p.setOption("titleOnly",false)
            else if (action === "dark") p.setOption("settingsTone","dark")
            else if (/^tone-(auto|light|dark)$/.test(action)) p.setOption("settingsTone",action.substring(5))
            else if (action === "next") events.keyClick(Qt.Key_Right, Qt.NoModifier, 5)
            else if (action === "prev") events.keyClick(Qt.Key_Left, Qt.NoModifier, 5)
            else if (action === "space") events.keyClick(Qt.Key_Space, Qt.NoModifier, 5)
            else if (action === "scroll") events.keyClick(Qt.Key_PageDown, Qt.NoModifier, 5)
            else if (/^switch-(breeze|apple|fluent|yaru|material)$/.test(action)) p.setOption("switcherTheme", action.substring(7))
            else if (action === "quiet") {
                p.doNotDisturb = !p.doNotDisturb
                p.save()
            } else if (action === "clear") probe.host.notices.clear()
            else if (action === "reduce") p.setOption("reduceMotion", !p.reduceMotion)
            else if (action === "alert-place") p.setOption("notificationPlace","bottomLeft")
            else if (action === "auto-place") p.setOption("notificationPlace","auto")
            else if (/^settings-(colors|bar|menu)$/.test(action)) probe.theme.showSettings(action.slice(9))
            else if (action==="bar-end" || action==="bar-home") {
                const option=probe.find(probe.theme,action==="bar-end"?"bar-option-dashboard":"bar-option-wave")
                if (!option) { probe.problem="Catálogo da barra ausente";return }
                option.forceActiveFocus(Qt.TabFocusReason)
                events.keyClick(action==="bar-end"?Qt.Key_End:Qt.Key_Home,Qt.NoModifier,5)
            } else if (action==="bar-drag") {
                const tile=probe.find(probe.theme,"bar-option-wave")
                const group=probe.find(probe.theme,"bar-strip-0")
                if (!probe.inView(tile) || !probe.inView(group)) { probe.problem="Módulo ou grupo recortado";return }
                events.mousePress(tile,tile.width/2,tile.height/2,Qt.LeftButton,Qt.NoModifier,10)
                events.mouseMove(tile,6,tile.height/2,28,Qt.LeftButton,Qt.NoModifier)
                events.mouseMove(group,372,36,25,Qt.LeftButton,Qt.NoModifier)
                events.mouseMove(group,337,36,25,Qt.LeftButton,Qt.NoModifier)
                events.mouseRelease(group,337,36,Qt.LeftButton,Qt.NoModifier,10)
            } else if (action==="bar-undo") p.assignBar("wave",-1,-1)
            else if (action==="language-scroll") {
                const nav = probe.find(probe.theme,"settings-nav")
                const index = nav?.model.findIndex(entry=>entry.id==="languages") ?? -1
                if (index<0) probe.problem="Sem Idiomas na navegação"
                else nav.positionViewAtIndex(index,ListView.Center)
            } else if (action==="language-keys") {
                const current = probe.find(probe.theme,"language-en")
                if (!current) probe.problem="Opção de idioma ausente"
                else {
                    current.forceActiveFocus(Qt.TabFocusReason)
                    events.keyClick(Qt.Key_Up, Qt.NoModifier, 5)
                    events.keyClick(Qt.Key_Space, Qt.NoModifier, 5)
                }
            } else if (action==="languages-tab" || action.startsWith("language-")) probe.click(action)
            else if (action==="layout-undo") probe.host.profile.undoLook()
            else if (action.startsWith("quick-") || action.startsWith("utility-")) probe.click(action)
            else if (action==="tools-rapid") {
                probe.host.tools.clip.paused = true
                probe.host.tools.clip.paused = false
            }
            else if (action==="tools-input") events.keyClick(Qt.Key_R, Qt.NoModifier, 5)
            else if (action==="tools-remove") events.keyClick(Qt.Key_Delete, Qt.NoModifier, 5)
            else if (action==="tools-next") events.keyClick(Qt.Key_Down, Qt.NoModifier, 5)
            else if (action==="tools-png") {
                for (const k of [Qt.Key_P,Qt.Key_N,Qt.Key_G]) events.keyClick(k, Qt.NoModifier, 5)
            } else if (action==="tools-large") events.keyClick(Qt.Key_Space, Qt.ControlModifier, 5)
            else if (action==="tools-search") {
                for (const k of [Qt.Key_D,Qt.Key_I,Qt.Key_A]) events.keyClick(k, Qt.NoModifier, 5)
            } else if (action==="tools-drag-start") {
                const scene=probe.host.tools.testOverlay
                events.mousePress(scene,521,355,Qt.LeftButton,Qt.NoModifier,5)
                events.mouseMove(scene,497,342,20,Qt.LeftButton,Qt.NoModifier)
                events.mouseMove(scene,366,243,20,Qt.LeftButton,Qt.NoModifier)
                events.mouseMove(scene,161,115,20,Qt.LeftButton,Qt.NoModifier)
            } else if (action==="tools-drag-end") {
                events.mouseRelease(probe.host.tools.testOverlay,161,115,Qt.LeftButton,Qt.NoModifier,5)
            } else if (action==="intro-enter") events.keyClick(Qt.Key_Return, Qt.NoModifier, 5)
            else if (action==="intro-esc") events.keyClick(Qt.Key_Escape, Qt.NoModifier, 5)
            else if (action==="intro-tab") events.keyClick(Qt.Key_Tab, Qt.NoModifier, 5)
            else if (action.startsWith("intro-") || action==="welcome-replay") probe.click(action)
            else if (action === "alerts") probe.theme.showSettings("alerts")
            else if (/^(profile|notice|alerts)-/.test(action)) probe.click(action)
            else probe.problem = "Passo desconhecido: " + action
        }
        function idioma(): string {
            if (!probe.isolated) return "{}"
            const p=probe.p, sheet=probe.find(probe.theme,"language-sheet")
            const heading=probe.find(sheet,"language-heading")
            const button=probe.find(sheet,"language-"+I18n.code)
            const nav=probe.find(probe.theme,"settings-nav")
            const tab=probe.find(probe.theme.themed ? nav : probe.theme,"languages-tab")
            const sample=probe.find(probe.host.tools.testWelcome,"intro-sample")
            const banner=probe.host.testToast.target.children.find(c=>c.demo)
            return JSON.stringify({
                nav:!!nav,tab:!!tab?.enabled && probe.inView(tab),
                title:heading?.text,code:I18n.code,active:button?.selected?button.code:"",
                replayMark:probe.markReady(probe.find(probe.theme,"welcome-replay")),
                fits:!!heading && !heading.truncated && probe.iconFits(sheet),
                inView:[heading,button,probe.find(sheet,"language-pt-BR"),probe.find(sheet,"language-en")].every(n=>probe.inView(n)),
                first:I18n.weekdays[0],number:I18n.number(1.5,1),
                example:I18n.n(2,"%1 tarefa","%1 tarefas"),single:I18n.n(1,"%1 tarefa","%1 tarefas"),
                fallback:I18n.t("⟪literal⟫"),demo:banner?.headline,sample:sample?sample.Accessible.name:"",
                step:probe.host.tools.testWelcome?.step ?? -1,
                error:probe.problem || p.error, busy:!p.ready || p.saving || probe.host.testSaving || probe.m.busy
            })
        }
        function estado(): string {
            const m = probe.m, p = probe.p, panel = probe.host.tools.testPanel
            const board = probe.find(panel, "notice-board"), toast = probe.host.testToast
            const current = probe.host.tools
            const welcome = current.testWelcome
            const selectedTile=probe.find(current.currentMenu,"selected-grid-tile")
            const grid=selectedTile?.parent
            const top=selectedTile ? selectedTile.y+grid.y : -1
            const catalog=probe.theme.page==="bar"?probe.find(probe.theme,"bar-catalog"):null
            const entry=catalog && probe.find(probe.theme,catalog.contentY>0?"bar-option-wave":"bar-option-dashboard")
            const edge=entry ? entry.mapToItem(catalog,0,0).y : -1
            return JSON.stringify({
                entered:probe.entered, exited:probe.exited, resumed:probe.resumed,
                vinyl:probe.vinylUpdates,vinylPosition:current.testDash?.recordPhase ?? 0,vinylReady:current.testDash?.canCarry ?? false,
                presented:current.presented, shown:!!current.page && current.presence===1 && !current.waitingFrame,
                gridFits:!!selectedTile && top>=-1 && top+selectedTile.height<=grid.parent.height+1,
                private:!p.showBanners && !p.lockPanels && !p.lockAvatar && p.titleOnly && !p.showThumbnails,
                groupMounted:!!fixture.item, groupOrder:current.windows.map(w=>w?.title),
                switching:current.testSwitching, pickerMode:probe.host.pickMode,
                searchValue:current.currentMenu?.query || "",
                wallpaperSkin:probe.host.tools.testGallery?.skin || p.wallpaperSkin, dashboardSkin:probe.host.tools.testDash?.skin || p.dashboardSkin,
                startupChecked:current.startupChecked, welcomeSeen:p.welcomeSeen,
                iconsFit:probe.iconFits(welcome), intro:welcome?.step ?? -1, introStyle:welcome?.style, introDemo:welcome?.demo,
                introCommit:welcome?.commitStyle,introTint:welcome?.tint, revealed:welcome?.rise===1, introMotion:welcome?.animate,
                introFocus:!!welcome && ["intro-skip","intro-next"].some(name=>probe.find(welcome,name)?.activeFocus),
                introMark:probe.markReady(welcome),
                replayAvailable:probe.markReady(probe.find(probe.theme,"welcome-replay")),
                barFocus:entry && entry.activeFocus && edge>=-1 && edge+entry.height<=catalog.height+1?entry.objectName:"",
                waveGroup:p.bars[p.deckStyle].findIndex(group=>group.includes("wave")),
                pagesLoaded:probe.theme.pagesLoaded, mode:p.settingsTone,barDark:p.barColors.dark,wallDark:probe.host.tools.testGallery?.dark ?? p.darkFor(p.wallpaperSkin),
                dashDark:probe.host.tools.testDash?.dark ?? p.darkFor(p.dashboardSkin),
                wallReady:probe.host.tools.testGallery?.valid, deck:probe.host.tools.testGallery?.revealed,
                wallReuse:probe.host.tools.testGallery?.useActivePalette,
                wallSample:probe.host.tools.testGallery?.hasSample,
                wallCurrent:probe.host.tools.testGallery?.path===probe.host.activePath,
                canReuse:probe.host.paletteIsCurrent,
                telemetryActive:probe.host.stats.active, sampleAt:probe.host.stats.sampledAt,
                choices:p.wallpaperFiles.length, path:probe.host.activePath, currentSkin:p.switcherSkin,
                previewReady:probe.host.tools.previewCapable, previewOpen:!!probe.host.tools.previews,
                frames:probe.host.tools.previews?.count || 0,
                distinctFrames:new Set(Object.values(probe.host.tools.previews?.frames || {})).size,
                alertPage:!!probe.find(probe.theme, "alerts-test"), alertTheme:p.notificationsTheme,
                alertPlace:p.notificationPlace, quiet:p.doNotDisturb, banners:p.showBanners,
                sent:!!probe.host.notices.banner, atLeft:toast.atLeft, atBottom:toast.atBottom,
                feedCount:probe.host.notices.items.length, asking:!!panel?.asking, boardReady:!!board,
                boardX:board?.x, boardEnd:board ? board.x+board.width : -1,
                leftLimit:toast.style.leftPad, rightLimit:panel ? panel.width-toast.style.rightPad : -1,
                groupCount:panel?.stream.filter(group=>group.count>0).length || 0,
                error: probe.problem || p.error || (m.failed ? m.notice : ""),
                busy: m.busy || p.saving || !p.ready || p.preparing,
                conflict:p.conflicted, sample:p.notes[0] || "", density:p.settingsDensity,
                active:m.active, name:m.name, count:m.items.length, undo:m.canUndo,
                ready: !!m.selected, reviewing: m.reviewing, confirm: !!m.confirmDelete,
                changes: m.selected?.diff?.length ?? -1, apply:m.canApply, backdrop:m.applyBackdrop,
                jay:m.applyJay, personal:m.includePersonalAssets, jayDraft:m.jayDraft,
                jayReady:probe.theme.settings().ready, notes:p.notes.length, picker:probe.host.folderDialog,
                raw:!!probe.find(probe.theme, "profile-page")?.raw,
                visible:!!probe.find(probe.theme, "profile-page"),
                nameFocused:!!probe.find(probe.theme, "profile-name")?.activeFocus,
                warning:m.notice, selectedTheme:m.selected?.effectiveShell?.barTheme || ""
            })
        }
    }
}
