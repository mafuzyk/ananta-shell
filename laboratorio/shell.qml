//@ pragma UseQApplication
pragma ComponentBehavior: Bound

import QtQuick
import Quickshell
import Quickshell.Io
import Quickshell.Wayland
import "Looks.js" as Looks
import "DockRules.js" as DockRules

// O editor, as superfícies do desktop e os serviços do Jay têm ciclos distintos.
ShellRoot {
    id: root

    readonly property string assets: Quickshell.env("JAY_PREVIEW_ASSETS")
        || ((Quickshell.env("XDG_CACHE_HOME") || (Quickshell.env("HOME") + "/.cache"))
            + "/quickshell/presets/assets")
    readonly property string landscapePath: Quickshell.shellPath("paisagem/entardecer.webp")
    readonly property string anantaNoitePath: Quickshell.shellPath("paisagem/ananta-noite.webp")
    readonly property string anantaAuroraPath: Quickshell.shellPath("paisagem/ananta-aurora.webp")
    readonly property string metroRevampedPath: Quickshell.shellPath("paisagem/metro-revamped.webp")
    readonly property string initialPath: assets + "/yachiyo/26022521_upscayl_2x_ultrasharp-4x.png"
    readonly property string nordPath: assets + "/pctrade--nord/e73e56e6-d25c-485d-9367-57c1a09dadea_upscayl_4x_upscayl-standard-4x.png"
    readonly property string lorePath: assets + "/pctrade--nord/lore.webp"
    readonly property string distroPath: distro.defaultWallpaper || ""
    readonly property string defaultPath: Quickshell.env("JAY_PREVIEW_WALLPAPER") || landscapePath
    readonly property var schemes: [
        { value: "tonal-spot", label: "Tonal" },
        { value: "expressive", label: I18n.t("Expressivo") },
        { value: "vibrant", label: I18n.t("Vibrante") },
        { value: "fidelity", label: I18n.t("Fiel") },
        { value: "content", label: "Natural" },
        { value: "rainbow", label: I18n.t("Íris") },
        { value: "neutral", label: I18n.t("Neutro") },
        { value: "fruit-salad", label: I18n.t("Frutas") },
        { value: "monochrome", label: I18n.t("Monocromático") }
    ]
    property string selectedScheme: "tonal-spot"
    property bool follow: true
    property string activePath: ""
    property string requestedPath: defaultPath
    readonly property int wallpaperWidth: Math.min(3840, Math.max(1280, desktopMode ?
        Math.max(...Quickshell.screens.map(s => s.width)) : window.width))
    property string imageError: ""
    // Existing Jay services use this flag. A request to draw panels must never
    // enable login controls, notification ownership, capture or hardware access.
    readonly property bool session: false
    readonly property bool jayServices: false
    // Only the supervised handoff opts in to desktop service ownership. A
    // regular --hyprland process can coexist with the user's other services.
    readonly property bool dailyRequested: observation.desktopRequested &&
        Quickshell.env("ANANTA_DAILY")==="1" && Quickshell.env("ANANTA_SESSION_ROLE")==="attached" &&
        !Quickshell.env("MAFU_NESTED") && !Quickshell.env("JAY_SHELL_SESSION")
    readonly property bool hyprlandDaily: dailyRequested && observation.hyprlandDesktop &&
        observation.identityValid && observation.role==="attached" && observation.backend==="hyprland"
    readonly property bool portableDaily: dailyRequested && observation.portableDesktop && observation.role==="attached"
    readonly property bool supervised: hyprlandDaily || portableDaily
    readonly property bool dailyTray: supervised && options.ready && options.setup.trayEnabled===true
    // The end4 restart binding runs a second, unconfigured qs after 'qs kill'.
    // The supervisor starts the verified replacement. Don't flash the editor.
    readonly property bool unmanagedStart: !session && !observation.desktopRequested &&
        Quickshell.env("qsConfig")==="ananta-daily" && Quickshell.shellPath("shell.qml").endsWith("/quickshell/ananta-daily/shell.qml")
    readonly property bool desktopMode: session || observation.desktopActive
    readonly property bool waitingForDesktop: !session && observation.awaitingDesktop
    readonly property bool editorVisible: !desktopMode && !waitingForDesktop && !unmanagedStart && !dailyRequested
    onEditorVisibleChanged: {
        if (!editorVisible || !observation.desktopRequested) return
        desktop.dismiss()
        desktop.settle()
        desktop.output = null
        folderDialog = false
        expanded = true
    }

    // The private stock preview cannot rebind a Quickshell native singleton in
    // place. Only a deliberate action in a retired, idle editor can ask its
    // supervisor for a new UI. Never kill, reload or retry an attached session.
    readonly property var recovery: reconnect
    Scope {
        id: reconnect
        readonly property var editor: lab.nativeEditor
        readonly property bool visible: observation.retiredPreview && root.editorVisible
        readonly property bool onPage: visible && root.expanded && lab.section==="session"
        readonly property bool idle: onPage && !root.session && !lockService.canLock && !lockService.locked &&
            !lockService.secure && !lockService.waiting && !desktop.recording && !desktop.presented &&
            !desktop.capture.busy && !desktop.screencast.busy && !exportService.busy && !root.folderDialog && !lab.editingLook && !lab.loading &&
            options.ready && !options.error && !options.conflicted && !options.saving &&
            !options.preparing && !options.downloading && !saveLater.running && !exportPage.running &&
            !profileManager.busy && !profileManager.writing && !profileManager.pendingRefresh &&
            !deskService.converting && !deskService.clockBusy &&
            !desktop.devices.some(d=>d.active || d.starting || d.stopping || d.adjusting || d.lightBusy ||
                d.pendingStep || d.pendingValue>=0) &&
            (!lab.keepPreviewEditor || (!!editor?.hyprland && !!editor.revision && !editor.failure &&
                !editor.transactionBusy))
        readonly property bool draft: visible && !!editor?.hyprland && editor.modified>0
        readonly property bool safe: idle && !draft
        readonly property bool busy: preflight.running || pending
        property bool pending: false
        property bool refused: false
        onSafeChanged: if (!safe) pending=false
        function check():void {
            if (!safe || busy) return
            refused=false
            pending=true
            preflight.running=true
        }
        function undoLocal():void {
            // No backend operation, even if the last recorded step vanished.
            if (idle && draft && editor.history.length && !busy) editor.undoDraft()
        }
        Process {
            id: preflight
            command:[(Quickshell.env("ANANTA_PYTHON") || "python3"),"-ISB",Quickshell.shellPath("session_identity.py"),"--can-retry"]
            onExited:(code,signal)=>{
                const accepted=reconnect.pending && reconnect.safe && code===0 && signal===0
                reconnect.pending=false
                if (accepted) Qt.exit(75)
                else reconnect.refused=true
            }
        }
    }
    property bool paletteOled: false
    readonly property string currentTone: options.darkFor ? (options.darkFor("material") ? "dark" : "light") : "dark"
    readonly property var palette: engine.colors
    readonly property bool paletteIsCurrent: follow && !engine.busy && !engine.error &&
        engine.appliedPath === activePath && engine.appliedScheme === selectedScheme &&
        engine.appliedMode === currentTone && engine.appliedOled === paletteOled
    // Qt publishes a zero-size placeholder while Jay is connecting outputs.
    // Mapping even one layer against it disconnects the whole shell.
    readonly property var displays: Quickshell.screens.filter(s => s && s.width > 0 && s.height > 0 && !!s.name)
    readonly property var output: displays.find(s => s.name === window.screen?.name) || displays[0] || null
    readonly property var focusedOutput: (observation.focusedOutputId && displays.find(s => s.name === observation.focusedOutputId)) || output
    readonly property var compositor: observation
    SessionContext {
        id: observation
        screens: root.displays
        onWindowFinished: result=>{
            if (result==="unconfirmed" && root.desktopMode && !lockService.locked && !lockService.secure)
                messageCenter.feedback(I18n.t("O Hyprland não confirmou a troca de janela."),"")
        }
        onWorkspaceFinished: result=>{
            if (result==="unconfirmed" && root.desktopMode && !lockService.locked && !lockService.secure)
                messageCenter.feedback(I18n.t("O Hyprland não confirmou a troca de espaço."),"")
        }
    }
    readonly property var profile: options
    Binding { target: I18n; property: "language"; value: options.language }
    readonly property var profiles: profileManager
    readonly property var tools: desktop
    readonly property var notices: messageCenter
    NoticeCenter { id: messageCenter; host: root }
    readonly property var guard: lockService
    SessionGuard { id: lockService; host: root; theme: lab }
    Component.onCompleted: {
        if (unmanagedStart) { Qt.callLater(Qt.quit); return }
        if (session || observation.desktopRequested) Quickshell.watchFiles = false
    }
    Loader {
        id: dailyKeys
        active: root.hyprlandDaily
        source: active ? "adapters/hyprland/DailyShortcuts.qml" : ""
        onLoaded: item.tools = desktop
    }
    Loader {
        id: dailyLink
        active: root.supervised && !!Quickshell.env("ANANTA_DAILY_EVENTS")
        source: !active ? "" : root.portableDaily ? "WaylandLink.qml" : "adapters/hyprland/DailyLink.qml"
    }
    Loader {
        id: dailyWatcher
        active: root.dailyTray && !lockService.locked && !lockService.secure
        source: active ? "adapters/hyprland/DailyTray.qml" : ""
    }
    readonly property var shellUpdates: shellUpdater
    ShellUpdateService {
        id: shellUpdater
        available: root.expanded && lab.section === "shellUpdates" &&
            ((observation.desktopActive && observation.role === "attached") ||
                root.jayServices || (root.editorVisible && !observation.desktopRequested)) &&
            !lockService.locked && !lockService.secure && !Quickshell.env("MAFU_NESTED") &&
            !Quickshell.env("WAYLAND_SOCKET") && !Quickshell.env("ANANTA_GUEST") && !Quickshell.env("ANANTA_LAB_PIN")
    }
    readonly property var shellRecovery: shellRecoveryService
    RecoveryService {
        id: shellRecoveryService
        available: root.expanded && lab.section === "shellUpdates" &&
            ((observation.desktopActive && observation.role === "attached") ||
                root.jayServices || (root.editorVisible && !observation.desktopRequested)) &&
            !lockService.locked && !lockService.secure && !Quickshell.env("MAFU_NESTED") &&
            !Quickshell.env("WAYLAND_SOCKET") && !Quickshell.env("ANANTA_GUEST") && !Quickshell.env("ANANTA_LAB_PIN")
    }
    // Both the preview and a supervised handoff must wait for late palette
    // changes as well as the actual write, including backoff and profile I/O.
    readonly property bool settingsBusy: lab.loading || options.saving || !!options.downloading ||
        profileManager.busy || profileManager.writing || profileManager.pendingRefresh ||
        exportService.busy || exportPage.running || shellUpdater.busy || shellRecoveryService.busy ||
        !!lab.nativeEditor?.transactionBusy || lab.portableEditor.busy
    readonly property bool settingsDraft: !!options.visualBase || !!lab.nativeEditor?.modified || lab.portableEditor.modified || desktop.unsavedNote
    IpcHandler {
        enabled: root.dailyRequested
        target: "handoff"
        // No window titles, notes, notification contents or clipboard data.
        function status(): string {
            const editor = lab.nativeEditor
            const busy = lockService.locked || lockService.secure || desktop.recording ||
                desktop.capture.busy || desktop.screencast.busy || root.folderDialog || lab.editingLook ||
                settingsBusy || settingsDraft || options.conflicted || saveLater.running
            return JSON.stringify({
                pid:Quickshell.processId, desktop:root.supervised, busy:!!busy,
                ready:root.supervised && options.ready && !options.error && root.displays.length>0 &&
                    observation.snapshot.phase==="ready" && (root.portableDaily || dailyKeys.item?.ready===true) && dailyLink.item?.online===true,
                tray:root.dailyTray, trayCount:dailyWatcher.item?.items.length ?? 0, notices:messageCenter.canReceive,
                settings:root.portableDaily ? !!lab.portableEditor.revision : !!editor?.hyprland && !!editor?.ready,
                locked:lockService.locked, stats:telemetry.diagnostics
            })
        }
        // This only suppresses the UI while the external session locker runs.
        // It cannot acquire or release a Wayland lock or authorise sleep.
        function action(name: string): bool {
            if (!root.portableDaily || lockService.locked || lockService.secure || desktop.recording ||
                !["menu","controls","notices","settings","compositor","power-menu","lock","windows","dashboard","clipboard"].includes(name)) return false
            if (name === "compositor") lab.showSettings(observation.backend)
            else if (name === "settings") lab.showSettings("looks")
            else desktop.action(name, false)
            return true
        }
        function lockFailed(): void { if (root.supervised) desktop.services.lockFailure() }
        function privacy(active: bool): void {
            if (root.supervised) {
                if (!active) lockService.externalConfirmed = false
                lockService.external = active
            }
        }
        // Only raised after the supervisor reads locked=true from Hyprland.
        function lockConfirmed(active: bool): void {
            if (root.supervised) lockService.externalConfirmed = active && lockService.external
        }
    }
    readonly property var weather: climate
    readonly property string user: Quickshell.env("USER") || "Ananta"
    readonly property string defaultAvatar: assets + "/yachiyo/Yachiyo.jpg"
    readonly property string avatar: fileUrl(options.avatarPath || (options.knownImages.includes(defaultAvatar) ? defaultAvatar : ""))
    readonly property var locale: I18n.locale
    readonly property date now: clock.date
    SystemClock {
        id: clock
        precision: options.barVisible && options.enabledKeys.includes("agenda") &&
            (options.setup.clockTime ? options.setup.clockTime.includes("s") : options.setup.clockSeconds)
                ? SystemClock.Seconds : SystemClock.Minutes
    }
    Weather { id: climate; prefs:options }
    AgendaService {id:planner;host:root}
    readonly property var agenda:planner
    readonly property var publisher:exportService
    PalettePublisher {id:exportService;host:root}
    KdeThemeSync {id:kdeSync;host:root}
    readonly property var audioTrail: levels.item?.samples || []
    Loader {
        id:levels
        active: !!desktop.player?.isPlaying && (options.visualizer || options.enabledKeys.includes("wave"))
        source:"OutputLevels.qml"
    }
    readonly property var desk: deskService
    DeskService {id:deskService;host:root}
    readonly property var stats: telemetry
    SystemStats { id: telemetry; active: desktop.page==="dashboard" || options.showMetrics ||
        (desktop.page==="menu" && options.lookId==="system:windows81") ||
        (options.lockPanels && (lockService.locked || desktop.page==="lock-preview" || (root.expanded && lab.page==="lock"))) }
    property bool expanded: !session && !observation.desktopRequested
    property real settingsPresence: expanded ? 1 : 0
    Behavior on settingsPresence {
        MotionNumber {
            prefs: options
            token: "elementMove"
            base: root.expanded ? 220 : 150
            curveName: root.expanded ? "emphasizedDecel" : "emphasizedAccel"
        }
    }
    readonly property var modules: [
        {id:"trail",name:I18n.t("Trilha das Constelações"),symbol:"games"},
        {id:"power-menu",name:I18n.t("Menu de energia"),symbol:"power_settings_new"},
        {id:"custom-1",name:I18n.t("Botão 1"),symbol:"favorite"},
        {id:"custom-2",name:I18n.t("Botão 2"),symbol:"favorite"},
        {id:"custom-3",name:I18n.t("Botão 3"),symbol:"favorite"},
        {id:"custom-4",name:I18n.t("Botão 4"),symbol:"favorite"},
        {id:"custom-5",name:I18n.t("Botão 5"),symbol:"favorite"},
        {id:"custom-6",name:I18n.t("Botão 6"),symbol:"favorite"},
        {id:"key-layout",name:I18n.t("Layout do teclado"),symbol:"keyboard"},
        {id:"key-locks",name:I18n.t("Teclas de bloqueio"),symbol:"key"},
        {id:"notepad",name:I18n.t("Bloco de notas"),symbol:"notes"},
        {id:"wellbeing",name:I18n.t("Bem-estar digital"),symbol:"favorite"},
        {id:"eyedropper",name:I18n.t("Conta-gotas"),symbol:"colors"},
        {id:"timer",name:I18n.t("Temporizadores"),symbol:"timer"},
        {id:"record-screen",name:I18n.t("Gravar tela"),symbol:"lens"},
        {id:"updates",name:I18n.t("Atualizações"),symbol:"sync"},
        {id:"privacy",name:I18n.t("Privacidade"),symbol:"visibility"},
        {id:"night",name:I18n.t("Luz noturna"),symbol:"nightlight"},
        {id:"energy",name:I18n.t("Energia"),symbol:"bolt"},
        {id:"tray",name:I18n.t("Bandeja do sistema"),symbol:"apps"},
        {id:"audio",name:I18n.t("Volume"),symbol:"volume_up"},
        {id:"microphone",name:I18n.t("Microfone"),symbol:"mic"},
        {id:"wifi",name:"Wi-Fi",symbol:"wifi"},
        {id:"bluetooth",name:"Bluetooth",symbol:"bluetooth"},
        {id:"caffeine",name:I18n.t("Manter ativo"),symbol:"lightbulb"},
        {id:"dnd",name:I18n.t("Não perturbe"),symbol:"notifications_off"},
        {id:"themeMode",name:I18n.t("Tema escuro"),symbol:"dark_mode"},
        {id:"cpu",name:"CPU",symbol:"memory"},
        {id:"ram",name:"RAM",symbol:"developer_board"},
        {id:"storage",name:I18n.t("Disco"),symbol:"storage"},
        {id:"temperature",name:I18n.t("Temperatura"),symbol:"thermostat"},
        {id:"tuning",name:I18n.t("Ajustes finos"),symbol:"dashboard_customize"},
        {id:"separator",name:I18n.t("Separador"),symbol:"more_vert"},
        {id:"text",name:I18n.t("Texto"),symbol:"text_fields"},
        {id:"dashboard",name:"Dashboard",symbol:"auto_awesome"},{id:"menu",name:I18n.t("Lançador"),symbol:"apps"},
        {id:"weather",name:I18n.t("Tempo"),symbol:"partly_cloudy_day"},{id:"now",name:I18n.t("Música"),symbol:"music_note"},
        {id:"wallpaper",name:I18n.t("Fundos"),symbol:"wallpaper"},{id:"agenda",name:I18n.t("Relógio"),symbol:"schedule"},
        {id:"dock",name:I18n.t("Favoritos"),symbol:"view_module"},{id:"spaces",name:I18n.t("Espaços"),symbol:"workspaces"},
        {id:"capture",name:I18n.t("Capturar tela"),symbol:"screenshot_monitor"},
        {id:"clipboard",name:I18n.t("Área de transferência"),symbol:"content_paste"},
        {id:"display",name:I18n.t("Brilho e cor"),symbol:"brightness_6"},
        {id:"notices",name:I18n.t("Notificações"),symbol:"notifications"},
        {id:"windows",name:I18n.t("Janelas"),symbol:"filter_none"},{id:"controls",name:I18n.t("Controles"),symbol:"tune"},
        {id:"system",name:I18n.t("Desempenho"),symbol:"query_stats"},{id:"settings",name:I18n.t("Ajustes"),symbol:"settings"},
        {id:"keys",name:I18n.t("Atalhos"),symbol:"keyboard"},{id:"active",name:I18n.t("Janela ativa"),symbol:"web_asset"},
        {id:"avatar",name:I18n.t("Perfil"),symbol:"person"},{id:"traffic",name:I18n.t("Tráfego"),symbol:"swap_vert"},
        {id:"search",name:I18n.t("Buscar"),symbol:"search"},{id:"menubar",name:"Menus",symbol:"menu"},
        {id:"lock",name:root.tools?.services?.hasLock?I18n.t("Bloquear"):I18n.t("Tela de bloqueio"),symbol:root.tools?.services?.hasLock?"lock":"visibility"}, {id:"battery",name:I18n.t("Bateria"),symbol:"battery_full"},{id:"wave",name:I18n.t("Onda sonora"),symbol:"graphic_eq"}
    ]
    function info(key: string): var {
        return modules.find(v=>v.id===key) || options.builtin.find(v=>v.id===key) || null
    }
    signal previewLevel(string channel)
    property bool folderDialog: false
    function holdPalette(c: var): void {
        for (const key of Object.keys(engine.colors))
            if (!/^#[a-f0-9]{6}$/i.test(c[key])) return
        follow = false
        engine.colors = c
    }
    // Both the picker and look loader have already decoded this local file.
    function useDecodedWallpaper(path: string, colors: var, mode): void {
        imageError = ""
        requestedPath = path
        activePath = path
        if (colors && follow) engine.acceptPreview(colors, mode || root.currentTone)
    }
    function applyWallpaper(path: string, colors: var): void {
        options.cancelLook()
        useDecodedWallpaper(path, colors)
        options.remember(path)
    }
    property string pickMode:"image"
    function chooseFolder():void {chooseLocal("folder")}
    function browseCurrentPage(): void {
        if (profileManager.active && !profileManager.busy) chooseLocal("profile")
        else if (!profileManager.active) chooseLocal("image")
    }
    function chooseLocal(mode:string):void {
        if (desktop.page) desktop.dismiss()
        pickMode=mode
        folderDialog=true
        raisePanel()
    }
    function closePicker(path:string):void {
        const old=pickMode
        folderDialog=false
        if (path.startsWith("/")) {
            if(old==="image") {select(path);options.remember(path)}
            else if(old==="launcherIcon") options.chooseLauncherFile(path)
            else if(/^button[1-6]File$/.test(old)) options.setTune(old,path)
            else if(old==="avatar" || old==="portrait") options.choosePhoto(old,path)
            else if(old==="folder") {options.folder=path;options.save()}
            else if(old==="convert") deskService.convert([path])
            else if(["notificationSoundFile","widgetVideoPath","lockScreenVideoPath","videoWallpaperPath"].includes(old)) options.setTune(old,path)
            else if(/^searchFolder[1-6]$/.test(old) || old==="paletteFolder" || old==="templateFolder" || old==="captureFolder") options.setTune(old,path)
            else if(old==="calendar" || old==="calendarFolder") options.setTune("calendarPath",path)
            else if(old==="profile") {
                profileManager.input = path
                profileManager.inspect(path, false)
            }
        }
        if (old==="folder") Qt.callLater(function() {desktop.open("wallpaper",true)})
        else if (expanded || !desktopMode) lab.forceActiveFocus()
    }
    function raisePanel(): void {
        if (!desktopMode && window.contentItem.Window.window)
            window.contentItem.Window.window.requestActivate()
    }
    function saveSoon(): void { if (options.ready) saveLater.restart() }
    function closePreview(): void { window.requestClose() }
    Timer { id: saveLater; interval: 380; onTriggered: options.save() }
    onFollowChanged: saveSoon()
    onPaletteOledChanged: saveSoon()
    onSelectedSchemeChanged: saveSoon()
    onActivePathChanged: saveSoon()
    DesktopProfile { id: options; host: root }
    ProfileManager {
        id: profileManager
        host: root
        jay: lab.settings()
        active: root.expanded && lab.page === "profiles"
        onWritingChanged: if (writing) saveLater.stop()
    }
    DesktopTools { id: desktop; host: root; prefs: options; theme: lab }
    property bool showTime: true
    property bool showWeather: true

    readonly property var appThemes: applicationTheme
    ApplicationThemes { id: applicationTheme; host: root; entries: options.entries }
    property var iconFiles: ({})
    property var distro: ({name:"Linux",pretty:"Linux",logo:"",backgrounds:""})
    function appIconUrl(id:string):string {
        const key=Looks.iconKey(id)
        if (!key) return ""
        const override = appThemes.pathFor(key)
        if (override) return fileUrl(override)
        return Object.prototype.hasOwnProperty.call(iconFiles,key) ? fileUrl(iconFiles[key]) : ""
    }
    // Paths are accepted only from a known desktop entry, not a window ID.
    function iconUrl(name: string): string {
        return name.startsWith("/") ? fileUrl(name) : appIconUrl(name)
    }
    readonly property var appIcons: Array.from(new Set(options.entries.map(entry=>entry.icon)
        .filter(name=>name && !name.includes("/")).concat(lab.preferenceIcons)))
    onAppIconsChanged: iconsLater.restart()
    Timer {
        id:iconsLater
        interval:125; running:true
        onTriggered:{
            if (iconsScan.running) { restart();return }
            iconsScan.command=[(Quickshell.env("ANANTA_PYTHON") || "python3"),"-ISB",Quickshell.shellPath("app_icons.py"),"--desktop"].concat(root.appIcons)
            iconsScan.running=true
        }
    }
    Process {
        id:iconsScan
        stdout:StdioCollector { id:iconList;waitForEnd:true }
        onExited:(code,signal)=>{
            if (!code && !signal) {
                try {
                    const catalog = JSON.parse(iconList.text)
                    root.iconFiles = catalog.icons
                    root.distro = catalog.system
                } catch(e) { console.warn("Invalid application icon list") }
            }
        }
    }
    function fileUrl(path: string): string {
        if (!path.startsWith("/")) return ""
        return "file://" + path.split("/").map(s => encodeURIComponent(s)).join("/")
    }
    function localPath(url: string): string {
        return url.startsWith("file:///") ? decodeURIComponent(url.slice(7)) : ""
    }
    function nameOf(path: string): string {
        if (path === landscapePath) return I18n.t("Entardecer")
        if (path === initialPath) return "Yachiyo"
        if (path === nordPath) return "Nord"
        if (path && path === distroPath) return distro.name || I18n.t("Sistema")
        if (path === lorePath) return "Lore"
        const source=options.localLooks.concat(options.webLooks,options.systemLooks).find(s=>s.source?.wallpaper===path)
        if (source) return source.name
        return path.split("/").pop()?.replace(/\.(webp|png|jpg|jpeg)$/i,"").replace(/([a-z])([A-Z])/g,"$1 $2").replace(/_/g," ") || I18n.t("Escolher uma imagem")
    }
    function select(path: string): void {
        options.cancelLook()
        if (!path.startsWith("/")) {
            imageError = "Escolha uma imagem local."
            return
        }
        imageError = ""
        if (path === requestedPath) {
            if (path === activePath) {if(follow) engine.refresh()}
            else {
                requestedPath = ""
                requestedPath = path
            }
        } else {
            requestedPath = path
        }
    }

    FontLoader { id: bodyFont; source: "fontes/sans-web.woff2" }
    FontLoader { id: glyphFont; source: "fontes/icons.woff2" }

    Matugen {
        id: engine
        wallpaper: root.activePath
        scheme: root.selectedScheme
        mode: root.currentTone
        oled: root.paletteOled
        follow: root.follow
        onColorsChanged: root.saveSoon()
    }

    Variants {
        model: root.session ? root.displays : observation.desktopActive
            ? root.displays.filter(s => observation.logicalScreens.some(o => o.id === s.name)) : []
        delegate: Scope {
            id: monitor
            required property var modelData
            readonly property int barSpace:options.barSpace(modelData)
            readonly property int frame:fullscreen || root.guard.locked || root.guard.secure ? 0 : options.frameDepth(modelData)
            readonly property bool sameEdge:options.barEdge===options.dockSide && !!barSpace && options.dockVisible(modelData)
            readonly property bool sharedReservation:sameEdge && options.barReservation>0 && options.dockInset>0
            readonly property bool dockBar:options.dockLayout==="bar" && options.dockVisible(modelData)
            // Stretched surfaces meet at a corner. Reserve space separately so
            // the compositor never shortens whichever surface mapped last.
            readonly property bool separate:frame>0 || (dockBar && !fullscreen && !root.guard.locked && !root.guard.secure)
            readonly property var reservedEdges: {
                if (!separate) return []
                const edges = ["top","bottom","left","right"]
                return frame>0 ? edges : edges.filter(side=>options.reservedAt(side,modelData)>0)
            }
            // Fullscreen owns the edges of this output, even with a static
            // background and no frame. A hidden workspace must not claim them.
            readonly property bool fullscreen:observation.canUseJay ?
                desktop.windows.some(w=>w?.fullscreen && w.screens?.some(screen=>screen.name===monitor.modelData.name)):
                (observation.snapshot.windows||[]).some(w=>w.fullscreen &&
                    w.outputIds?.includes(monitor.modelData.name) &&
                    observation.snapshot.spaces.some(s=>s.active && s.id===w.spaceId))
            PanelWindow {
                id: scenery
                screen: monitor.modelData
                WlrLayershell.layer: WlrLayer.Background
                WlrLayershell.namespace: "mafu-desktop"
                WlrLayershell.keyboardFocus: WlrKeyboardFocus.None
                exclusionMode: ExclusionMode.Ignore
                anchors { top:true; bottom:true; left:true; right:true }
                color: lab.base
                IdleInhibitor {
                    enabled: desktop.services.keepAwake && desktop.services.canChange
                    window: scenery
                }
                WallpaperSurface { id:wallpaper; anchors.fill:parent; host:root; fullscreen:monitor.fullscreen
                    audioOwner: monitor.modelData === root.displays[0]
                }
                DesktopShortcut { anchors.fill:parent; host:root; theme:lab; output:monitor.modelData }
                WidgetLayer { host:root;theme:lab;output:monitor.modelData;transitionProgress:wallpaper.progress }
            }
            // Keep an unset frame free of overlay buffers. The empty input
            // region leaves clicks, pen input and touch to the surface below.
            LazyLoader {
                active:monitor.frame>0 || ((options.setup.frameEnabled || options.setup.screenCornersEnabled) &&
                    options.setup.frameOpacity>0 && options.onDisplay("frameOutputs",monitor.modelData.name) &&
                    !root.guard.locked && !root.guard.secure)
                PanelWindow {
                    id:edgeWindow
                    screen:monitor.modelData
                    readonly property bool fullscreen:monitor.fullscreen
                    readonly property bool overview:["windows","layout","dashboard"].includes(desktop.page) ||
                            (desktop.page==="menu" && desktop.menuView==="SpaceLauncher")
                    visible:monitor.frame>0 || (!fullscreen && options.setup.frameEnabled && (!overview || options.setup.frameShowOnOverview)) ||
                        (options.setup.screenCornersEnabled && (!fullscreen || options.setup.screenCornersOverFullscreen))
                    anchors {top:true;bottom:true;left:true;right:true}
                    color:"transparent"
                    mask:Region {}
                    exclusionMode:ExclusionMode.Ignore
                    WlrLayershell.layer:options.setup.screenCornersOverFullscreen?WlrLayer.Overlay:WlrLayer.Top
                    WlrLayershell.namespace:"ananta-frame"
                    WlrLayershell.keyboardFocus:WlrKeyboardFocus.None
                    DisplayFrame {
                        host:root;theme:lab;output:monitor.modelData
                        fullscreen:edgeWindow.fullscreen;overview:edgeWindow.overview
                    }
                    Rectangle {
                        visible:monitor.frame>0
                        anchors.fill:parent
                        color:"transparent"
                        border.width:monitor.frame
                        border.color:lab.frameColor
                    }
                }
            }
            PanelWindow {
                screen:monitor.modelData
                visible:level.showing
                anchors {top:true;bottom:true;left:true;right:true}
                margins {
                    left:options.spaceAt("left",monitor.modelData)
                    top:options.spaceAt("top",monitor.modelData)
                    right:options.spaceAt("right",monitor.modelData)
                    bottom:options.spaceAt("bottom",monitor.modelData)
                }
                color:"transparent"
                mask:Region {}
                exclusionMode:ExclusionMode.Ignore
                WlrLayershell.layer:WlrLayer.Overlay
                WlrLayershell.namespace:"ananta-osd"
                WlrLayershell.keyboardFocus:WlrKeyboardFocus.None
                LevelOsd {
                    id:level
                    tools:desktop
                    output:monitor.modelData
                    Connections {
                        target:root
                        function onPreviewLevel(channel:string):void {level.preview(channel)}
                    }
                }
            }
            // One reservation per edge. Hyprland adds zones and their margins
            // in map order, so a separate dock must not reserve the bar twice.
            // Paint only on the input-free layer above, independent of order.
            Variants {
                model: monitor.reservedEdges
                delegate: PanelWindow {
                    required property string modelData
                    readonly property bool horizontal: modelData==="top" || modelData==="bottom"
                    screen: monitor.modelData
                    anchors {
                        top: modelData!=="bottom"
                        bottom: modelData!=="top"
                        left: modelData!=="right"
                        right: modelData!=="left"
                    }
                    implicitHeight: horizontal ? 1 : 0
                    implicitWidth: horizontal ? 0 : 1
                    exclusiveZone: options.reservedAt(modelData,monitor.modelData)
                    color: "transparent"
                    mask: Region {}
                    WlrLayershell.layer: WlrLayer.Top
                    WlrLayershell.namespace: "ananta-moldura-" + modelData
                    WlrLayershell.keyboardFocus: WlrKeyboardFocus.None
                }
            }
            PanelWindow {
                id:barWindow
                screen:monitor.modelData
                visible:!monitor.fullscreen && options.barVisible && options.onDisplay("barOutputs",monitor.modelData.name)
                anchors {
                    top:options.barEdge!=="bottom"
                    bottom:options.barEdge!=="top"
                    left:options.barEdge!=="right"
                    right:options.barEdge!=="left"
                }
                implicitHeight:options.vertical?0:options.barDepthFor(monitor.modelData)
                implicitWidth:options.vertical?options.barDepthFor(monitor.modelData):0
                exclusiveZone:monitor.separate ? -1 : options.barReservation + (monitor.sharedReservation ? options.dockInset : 0)
                mask:Region {item:topBar.target}
                color:"transparent"
                WlrLayershell.layer:WlrLayer.Top
                WlrLayershell.namespace:"mafu-barra"
                WlrLayershell.keyboardFocus:WlrKeyboardFocus.None
                BarSurface { id:topBar; anchors.fill:parent; host:root;theme:lab;output:monitor.modelData
                    visible:barWindow.visible
                    property bool resizing: false
                    onWidthChanged: resizing = observation.hyprlandDesktop
                    onHeightChanged: resizing = observation.hyprlandDesktop
                }
                // A static bar can retain the scaled previous buffer after a
                // layer configure, including when the frame changes its depth.
                Connections {
                    target: observation.hyprlandDesktop ? topBar.Window.window : null
                    ignoreUnknownSignals: true // Qt < 6.11
                    function onDevicePixelRatioChanged():void { Qt.callLater(redraw) }
                    function onFrameSwapped():void {
                        if (!topBar.resizing) return
                        topBar.resizing = false
                        Qt.callLater(redraw)
                    }
                    function redraw():void { target?.update() }
                }
            }
            PanelWindow {
                id:dockWindow
                screen:monitor.modelData
                visible:!monitor.fullscreen && options.dockVisible(monitor.modelData)
                readonly property bool anchorTop:options.dockSide==="top" || (monitor.dockBar && options.dockVertical)
                readonly property bool anchorBottom:options.dockSide==="bottom" || (monitor.dockBar && options.dockVertical)
                readonly property bool anchorLeft:options.dockSide==="left" || (monitor.dockBar && !options.dockVertical)
                readonly property bool anchorRight:options.dockSide==="right" || (monitor.dockBar && !options.dockVertical)
                readonly property int marginTop:options.dockSide==="top" || options.dockVertical ? offset("top") : 0
                readonly property int marginLeft:options.dockSide==="left" || !options.dockVertical ? offset("left") : 0
                readonly property int marginBottom:options.dockSide==="bottom" || options.dockVertical ? offset("bottom") : 0
                readonly property int marginRight:options.dockSide==="right" || !options.dockVertical ? offset("right") : 0
                // DockMenu is a fullscreen overlay, so it needs the surface origin on screen.
                readonly property var screenOrigin:DockRules.surfaceOrigin({
                    anchors:{top:dockWindow.anchorTop,bottom:dockWindow.anchorBottom,left:dockWindow.anchorLeft,right:dockWindow.anchorRight},
                    margins:{top:dockWindow.marginTop,bottom:dockWindow.marginBottom,left:dockWindow.marginLeft,right:dockWindow.marginRight},
                    screenWidth:monitor.modelData.width,
                    screenHeight:monitor.modelData.height,
                    width:dockWindow.width,
                    height:dockWindow.height
                })
                anchors {
                    top:anchorTop
                    bottom:anchorBottom
                    left:anchorLeft
                    right:anchorRight
                }
                implicitWidth:monitor.dockBar && !options.dockVertical ? 0 : Math.ceil(shortcutDock.implicitWidth)
                implicitHeight:monitor.dockBar && options.dockVertical ? 0 : Math.ceil(shortcutDock.implicitHeight)
                function offset(side:string):int {
                    if (monitor.separate) return options.dockOffset(side,monitor.modelData)
                    if (side!==options.barEdge) return 0
                    if (monitor.sharedReservation || !options.reserveSpace) return monitor.barSpace
                    // Jay centres positive exclusive surfaces on the full output.
                    return root.session && options.dockInset ? monitor.barSpace : 0
                }
                margins {
                    top:marginTop
                    left:marginLeft
                    bottom:marginBottom
                    right:marginRight
                }
                exclusiveZone:monitor.separate || monitor.sharedReservation ? -1 : options.dockInset
                color:"transparent"
                WlrLayershell.layer:WlrLayer.Top
                WlrLayershell.namespace:"mafu-dock"
                WlrLayershell.keyboardFocus:WlrKeyboardFocus.None
                mask:Region { item:shortcutDock.target }
                DockHost {
                    id:shortcutDock
                    visible:dockWindow.visible
                    anchors.fill:parent
                    host:root;theme:lab;output:monitor.modelData
                    screenOrigin:dockWindow.screenOrigin
                    // Hyprland can resize the layer before Qt replaces the old
                    // buffer. Present the new aspect ratio after the layout.
                    property bool resizing: false
                    onWidthChanged: resizing = observation.hyprlandDesktop
                    onHeightChanged: resizing = observation.hyprlandDesktop
                    Connections {
                        target: shortcutDock.resizing ? shortcutDock.Window.window : null
                        function onFrameSwapped():void {
                            shortcutDock.resizing = false
                            shortcutDock.Window.window?.update()
                        }
                    }
                    limit:monitor.dockBar ? (options.dockVertical ? dockWindow.height : dockWindow.width) :
                        (options.dockVertical ? monitor.modelData.height-(options.vertical ? 0 : monitor.barSpace)
                                              : monitor.modelData.width-(options.vertical ? monitor.barSpace : 0)) - 2*monitor.frame
                }
            }
        }
    }
    PanelWindow {
        id: bannerOverlay
        screen: desktop.active?.screens[0] || root.focusedOutput || desktop.output || root.output || Quickshell.screens[0]
        visible: root.desktopMode && root.displays.length > 0 && bannerToast.activeOverlay
        anchors {
            top: !bannerToast.atBottom
            bottom: bannerToast.atBottom
            left: bannerToast.atLeft
            right: !bannerToast.atLeft && !bannerToast.centered
        }
        margins {
            top: !bannerToast.atBottom ? Math.max(0, bannerToast.yPad - bannerToast.shadowPad) : 0
            bottom: bannerToast.atBottom ? Math.max(0, bannerToast.yPad - bannerToast.shadowPad) : 0
            left: bannerToast.atLeft ? Math.max(0, bannerToast.xPad - bannerToast.shadowPad) : 0
            right: !bannerToast.atLeft && !bannerToast.centered ? Math.max(0, bannerToast.xPad - bannerToast.shadowPad) : 0
        }
        implicitWidth: Math.ceil(bannerToast.implicitWidth)
        implicitHeight: Math.ceil(bannerToast.implicitHeight)
        exclusionMode: ExclusionMode.Ignore
        color: "transparent"
        WlrLayershell.layer: options.setup.noticeLayer===false?WlrLayer.Top:WlrLayer.Overlay
        WlrLayershell.keyboardFocus: WlrKeyboardFocus.None
        WlrLayershell.namespace: "mafu-aviso"
        mask: Region { item: bannerToast.target }
        NoticeBanner {
            id: bannerToast
            availableWidth: bannerOverlay.screen?.width || 1920
            anchors.fill: parent
            host: root
            theme: lab
        }
    }
    PanelWindow {
        id: settingsOverlay
        screen: (desktop.output && root.displays.includes(desktop.output) ? desktop.output : null) || root.focusedOutput || root.output || Quickshell.screens[0]
        visible: root.desktopMode && root.displays.length > 0 && desktop.contentPage!=="menu" &&
            desktop.presented!=="annotate" && !(desktop.capturing && desktop.videoMode) &&
            (root.expanded || root.folderDialog || root.settingsPresence > 0.001)
        anchors { top:true; bottom:true;left:true;right:true }
        color: Qt.alpha("#030414", 0.173 * (root.folderDialog ? 1 : root.settingsPresence))
        exclusionMode:ExclusionMode.Ignore
        WlrLayershell.layer:WlrLayer.Overlay
        WlrLayershell.keyboardFocus: (root.expanded || root.folderDialog) && !desktop.page ? WlrKeyboardFocus.Exclusive : WlrKeyboardFocus.None
        WlrLayershell.namespace:"mafu-preferencias"
        mask: Region { item: settingsOverlayMask }
        Item {
            id: settingsOverlayMask
            width: (root.expanded || root.folderDialog) ? parent.width : 0
            height: (root.expanded || root.folderDialog) ? parent.height : 0
        }
        Shortcut { enabled:root.desktopMode && root.expanded && !desktop.page && !desktop.recording && !root.folderDialog;sequence:"Ctrl+O";onActivated:root.browseCurrentPage() }
        Shortcut { enabled:root.desktopMode && !desktop.recording && !desktop.page && !root.folderDialog && !lab.editingLook; sequence:"Esc"; onActivated:root.expanded=false }
    }
    PreviewWindow {
        id: window
        host: root
        theme: lab
        delayedSave: saveLater
        busy: root.settingsBusy
        hasDraft: root.settingsDraft
        shortcutEnabled: !desktop.recording && !desktop.page && !root.folderDialog && !lab.editingLook
        title: I18n.t("Ananta · Ajustes")
        implicitWidth: 1260
        implicitHeight: 770
        color: "#171627"
        // One Controls.ToolTip singleton per engine, including multi-head sessions.
        ToolTipSkin {
            id: sharedTip
            theme: lab
            active: root.desktopMode || window.visible
            suppressed: desktop.suppressTips
        }

        // Só troca o fundo após o Qt conseguir decodificá-lo.
        Image {
            id: candidate
            visible: false
            source: root.fileUrl(root.requestedPath)
            asynchronous: true
            autoTransform: true
            sourceSize.width: root.wallpaperWidth
            onStatusChanged: {
                if (status === Image.Ready) {
                    root.activePath = root.requestedPath
                    root.imageError = ""
                } else if (status === Image.Error) {
                    if (!root.activePath && root.requestedPath !== root.landscapePath && root.requestedPath !== root.distroPath)
                        root.select(root.landscapePath)
                    else if (!root.activePath && root.requestedPath === root.landscapePath && root.distroPath) root.select(root.distroPath)
                    else root.imageError = "Não consegui abrir a imagem. Tente outro arquivo."
                }
            }
        }

        WallpaperSurface {
            id:editorBackground
            anchors.fill: parent
            host: root
            visible: root.editorVisible
        }

        ThemeLab {
            id: lab
            enabled: !profileManager.writing
            wallpaperProgress:editorBackground.progress
            parent: root.editorVisible ? window.contentItem : settingsOverlay.contentItem
            anchors.fill: parent
            focus: true
            model: root
            colors: engine.colors
            family: options.fontMode==="system"?"Noto Sans":options.fontMode==="mono"?"monospace":bodyFont.name || "Noto Sans"
            symbolFamily: glyphFont.name
            loading: candidate.status === Image.Loading || engine.busy || options.preparing
            problem: I18n.message(root.imageError || engine.error)
            onBrowse: root.chooseLocal("image")
            onGenerate: engine.refresh()
            onExportRequested: exportPage.start()
            exporting: exportPage.running
            exportMessage: I18n.message(exportPage.status)
        }

        DropArea {
            enabled:root.expanded && !root.folderDialog
            anchors.fill: parent
            onDropped: event => {
                if (event.hasUrls && event.urls.length) {
                    const path = root.localPath(event.urls[0].toString())
                    if (profileManager.active) {
                        if (!/\.(json|toml)$/i.test(path) || profileManager.busy) return
                        profileManager.input = path
                        profileManager.inspect(path, false)
                    } else root.select(path)
                    event.acceptProposedAction()
                }
            }
        }
        Shortcut { enabled: window.shortcutEnabled && !window.confirmingClose; sequence: "Ctrl+O"; onActivated: root.browseCurrentPage() }
        Shortcut { enabled: window.shortcutEnabled && !window.confirmingClose; sequence: "Esc"; onActivated: root.expanded = !root.expanded }
    }

    Process {
        id: exportPage
        property string status: ""
        property string destination: ""
        function start(): void {
            if (running || engine.busy || !root.activePath) return
            status = ""
            command = [(Quickshell.env("ANANTA_PYTHON") || "python3"), "-ISB", Quickshell.shellPath("export_preview.py"),
                       root.activePath, root.selectedScheme,
                       root.follow ? "auto" : "fixa", JSON.stringify(engine.colors),
                       JSON.stringify(lab.settings().values), root.currentTone]
            running = true
        }
        stdout: StdioCollector { id: exportOutput }
        stderr: StdioCollector { id: exportError }
        onExited: (code, signal) => {
            if (code === 0 && !signal && exportOutput.text.trim().startsWith("/")) {
                destination = exportOutput.text.trim()
                if (!Qt.openUrlExternally(root.fileUrl(destination)))
                    status = "Prévia salva em " + destination
            } else {
                status = "Falha ao gerar a prévia. Confira o Matugen."
                console.warn(exportError.text.trim().slice(0, 160))
            }
        }
    }

    IpcHandler {
        target: "cores"
        function imagem(path: string): void { root.select(path) }
        function seguir(enabled: bool): void { options.setPaletteFollowing(enabled) }
        function estilo(value: string): void {
            if (root.schemes.some(s => s.value === value)) {
                root.selectedScheme = value
                options.setPaletteFollowing(true)
            }
        }
        function painel(visible: bool): void { root.expanded = visible }
        function perfis(visible: bool): void { if (visible) lab.showSettings("profiles"); else root.expanded = false }
        function jay(visible: bool): void { lab.openJay(visible) }
        function grupo(name: string): void { lab.openJay(true); lab.settings().selectGroup(name) }
        function preferencias(): string {
            const p = lab.settings()
            return JSON.stringify({ group: p.group.id, ready: p.ready, changes: p.modified, status: p.status,
                failed: p.failure, connector: p.usedConnector, draft: p.values })
        }
        function atualizar(): void { engine.refresh() }
        function estado(): string {
            return JSON.stringify({
                wallpaper: root.activePath,
                applied: engine.appliedPath,
                scheme: root.selectedScheme,
                follow: root.follow,
                busy: lab.loading,
                error: lab.problem,
                palette: engine.colors,
                screen: window.screen?.name,
                width: window.width,
                height: window.height
            })
        }
    }
}
