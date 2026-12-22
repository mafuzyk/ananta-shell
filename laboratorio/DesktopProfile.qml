pragma ComponentBehavior: Bound

import QtQuick
import "Looks.js" as Looks
import "DockRules.js" as DockRules
import "Motion.js" as Motion
import "NoteRules.js" as NoteRules
import Qt.labs.folderlistmodel
import Quickshell
import Quickshell.Io

Scope {
    id: prefs
    required property var host
    property bool ready: false
    // Local, deliberately absent from shared looks, profile exports and undo.
    property bool welcomeSeen: false
    // Only visual changes travel with a look. Device-specific choices are
    // stored in a separate local section, never mixed into an imported theme.
    FileView {
        id: tuneSource
        path: Quickshell.shellPath("tuning.json")
        blockLoading: true
    }
    readonly property var tuneGroups: {
        const json=tuneSource.text()
        if (!json) return []
        try {return Looks.preferenceGroups(JSON.parse(json))} catch (e) {return []}
    }
    readonly property var tuneIndex: Looks.preferenceIndex(tuneGroups)
    property var tuning: ({})
    property var deviceOptions: ({})
    readonly property var setup: Looks.preferenceValues(tuneIndex,tuning,deviceOptions)
    function setTune(key:string, value:var):bool {
        const field=tuneIndex[key]
        if (!field || !Looks.validPreference(field,value)) return false
        if (JSON.stringify(setup[key])===JSON.stringify(value)) return true
        const local=!!field.local
        const next=Object.assign({},local?deviceOptions:tuning)
        if (JSON.stringify(field.value)===JSON.stringify(value)) delete next[key]
        else next[key]=Array.isArray(value)?value.slice():value
        if (local) deviceOptions=next
        else tuning=next
        save()
        return true
    }
    function listOption(key:string):var {
        return String(setup[key]||"").split(",").map(t=>t.trim()).filter(t=>t.length)
    }
    function onDisplay(key:string, name:string):bool {
        const screens=listOption(key)
        return !screens.length || screens.includes(name)
    }
    function clockBar(d:date):string {
        const format=setup.clockTime || (use24Hour?(setup.clockSeconds?"HH:mm:ss":"HH:mm"):
                                            (setup.clockSeconds?"h:mm:ss AP":"h:mm AP"))
        return I18n.locale.toString(d,format)
    }
    function cycleWallpaper(delta:int,shuffle:bool):void {
        const pool=collection.length ? collection : wallpaperFiles
        if (!pool.length || host.guard.locked || host.guard.secure || preparing || host.tools.recording) return
        const i=pool.indexOf(host.activePath)
        let next=(i<0?0:(i+(delta<0?-1:1)+pool.length)%pool.length)
        if (shuffle && pool.length>1) {
            next=Math.floor(Math.random()*(pool.length-(i>=0?1:0)))
            if (i>=0 && next>=i) ++next
        }
        if (host.activePath!==pool[next]) host.select(pool[next])
    }
    Timer {
        repeat:true
        interval:(prefs.setup.wallInterval || 30)*60000
        running:prefs.ready && !!prefs.setup.wallRotate && prefs.collection.length>1 &&
            !!prefs.host.desktopMode && !prefs.host.guard.locked && !prefs.host.guard.secure &&
            !prefs.host.expanded && !prefs.host.tools.page
        onTriggered:prefs.cycleWallpaper(1,prefs.setup.wallShuffle)
    }
    function barDate(d:date, format:string):string {
        return I18n.locale.toString(d,setup.clockDate || format)
    }
    property string language: "pt-BR"
    property string error: ""
    readonly property string stateDir: (Quickshell.env("XDG_STATE_HOME") ||
        Quickshell.env("HOME") + "/.local/state") + (host.dailyRequested ? "/ananta/daily" : "/ananta/editor")
    property string folder: host.distro.backgrounds || Quickshell.shellPath("paisagem")
    property var recent: []
    property int count: 8
    property int size: 100
    property int angle: 0
    property bool labels: true
    property bool colorful: false
    property bool reduceMotion: false
    property int animationSpeed: 100
    function millis(normal:real):int {
        return Motion.scaled(normal, prefs)
    }
    property bool showHints: true
    property bool titleOnly: false
    // Local privacy choice, never imported with a shared appearance.
    property bool showThumbnails: true
    property bool rememberPreviews: false
    property var city: ({name:"Cabedelo",lat:-6.98,lon:-34.83})
    property var forecast: ({})
    property var todos: []
    function toggleTask(uid:var):void {
        todos=todos.map(t=>t.uid===uid ? Object.assign({},t,{done:!t.done}) : t)
        save()
    }
    property var notes: []
    property int trailBest:0
    function recordTrail(points:int):void {
        if (points<=trailBest || points>10000) return
        trailBest=points
        save()
    }
    property var wellnessLog: []
    property var worldZones:["America/Sao_Paulo","Europe/Lisbon","Asia/Tokyo","Australia/Sydney"]
    property string portraitPath:""
    property string avatarPath:""
    property var presetPhotos: ({})
    readonly property string galleryAssets: (Quickshell.env("JAY_PREVIEW_GALLERY")
        || (Quickshell.env("XDG_CACHE_HOME") || Quickshell.env("HOME")+"/.cache")+"/mafu-shell/end4")+"/assets"
    function choosePhoto(field:string,path:string):void {
        if (field!=="avatar" && field!=="portrait") return
        prefs[field+"Path"]=path
        presetPhotos=Object.assign({},presetPhotos,{[field]:""})
        save()
    }
    property int canvasWidth:1920
    property int canvasHeight:1080
    property int clockSides:9
    property int frameSize:5
    property bool showFrame:false
    property bool widgetStats:false
    property bool widgetTimers:false
    property bool widgetWorld:false
    property bool widgetImage:false
    property bool widgetConvert:false
    property bool widgetNotes:false
    property bool widgetTasks:false
    property bool visualizer:false
    property bool statsVertical:false
    property bool timersVertical:false
    property string frameTone:"surface"
    property string bannerArt:"avatar"
    property string artShape:"arch"
    property string widgetTone:"tonal"
    property string playerBox:"large"
    property string calendarBox:"large"
    property string weatherBox:"compact"
    property string identityBox:"compact"
    readonly property var extraWidgets: Looks.extraWidgets(setup)
    readonly property bool anyWidget: extraWidgets.length>0 || Object.keys(Looks.widgetInfo).some(k=>prefs[Looks.widgetInfo[k][1]])
    readonly property var barGroups: Looks.barWithTray(bars[deckStyle],setup.trayEnabled)
    readonly property var enabledKeys: barGroups.reduce((a,b)=>a.concat(b),[])
    readonly property bool showMetrics: (widgetsVisible && (widgetStats || (widgetIdentity && identityBox!=="compact") ||
        extraWidgets.some(item=>item.action==="system"))) ||
        (barVisible && enabledKeys.some(k=>["traffic","system","ram","cpu","temperature","storage"].includes(k)))
    property var dashOrder: ["music","calendar","resources"]
    property string barTheme: "material"
    property string controlsTheme: "material"
    property string settingsTheme: "auto"
    property string settingsTone: "auto"
    function darkFor(skin:string):bool {
        return Looks.darkScheme(skin,settingsTone,host.now.getHours(),skin===barTheme && barStyle==="clear")
    }
    readonly property var barColors:Looks.barSkinColors(barTheme,barStyle==="clear",darkFor(barTheme),
        barTheme==="fluent" && lookId==="system:windows81")
    property string settingsAccent: "auto"
    property string settingsDensity: "normal"
    readonly property string settingsSkin: settingsTheme === "auto" ? barTheme : settingsTheme
    property string calendarTheme: "auto"
    readonly property string calendarSkin: calendarTheme === "auto" ? barTheme : calendarTheme
    property string desktopIcon: "off"
    property var desktopApps: []
    function validDesktopKey(key:var):bool {
        return validDockPinKey(key) && key.startsWith("app:") && !key.includes("/") && !key.includes("..")
    }
    function toggleDesktopApp(key:string):void {
        if (desktopApps.includes(key)) desktopApps=desktopApps.filter(id=>id!==key)
        else if (desktopApps.length<32 && validDesktopKey(key) && apps.some(app=>app.id===key))
            desktopApps=desktopApps.concat([key])
        else return
        save()
    }
    property bool useFavorites: false
    property string dockStyle: "cards"
    property string dockLayout: "compact"
    property string dockEdge: "auto"
    // Local dock pin overrides, never imported with a shared appearance.
    property var dockPinChanges: ({added:[], removed:[]})
    property var dockOrder: []
    function validDockPinKey(key:var):bool {
        if (typeof key!=="string" || !key.length || key.length>256 || /[\s\x00-\x1f\x7f]/.test(key)) return false
        return key.startsWith("app:") ? key.length>4 : builtin.some(item=>item.id===key)
    }
    function readDockPins(value:var):var {
        const empty={added:[], removed:[]}
        if (!value || typeof value!=="object" || Array.isArray(value) ||
                Object.keys(value).some(name=>name!=="added" && name!=="removed") ||
                !["added","removed"].every(side=>Array.isArray(value[side]) && value[side].length<=256 &&
                    value[side].every(validDockPinKey))) return empty
        return {added:value.added.slice(), removed:value.removed.slice()}
    }
    readonly property string dockSide: dockEdge === "auto" ? (barEdge === "bottom" ? "top" : "bottom") : dockEdge
    readonly property bool dockVertical: dockSide === "left" || dockSide === "right"
    readonly property int dockWidth: DockRules.restingDepth(dockSize, DockRules.settings(setup, prefs))
    readonly property int dockInset: reserveSpace && dockMode==="fixed" ? dockWidth : 0
    property string barEdge: "top"
    property string barStyle: "islands"
    property string spaceStyle: "dots"
    property string launcherMode: "radial"
    property string overviewGrid: "5x2"
    property string launcherIcon: "auto"
    property bool launcherIconTint: true
    property string launcherIconPath: ""
    function chooseLauncherFile(path:string):void {
        if (!path.startsWith("/") || path.includes("\0")) return
        if (!launcherIconPath) launcherIconTint=false
        launcherIconPath=path
        launcherIcon="custom"
        save()
    }
    property string dockMode: "off"
    property string controlPlace: "auto"
    property string panelPlace: "top"
    property string lockTheme: "auto"
    property string notificationsTheme: "auto"
    property string switcherTheme: "auto"
    property string wallpaperTheme: "auto"
    property string dashboardTheme: "auto"
    readonly property string wallpaperSkin: wallpaperTheme === "auto" ? barTheme : wallpaperTheme
    readonly property string dashboardSkin: dashboardTheme === "auto" ? barTheme : dashboardTheme
    property string notificationPlace: "auto"
    property bool doNotDisturb: false
    property bool showBanners: true
    property bool dynamicColors: false
    onDynamicColorsChanged: {
        if (dynamicColors && ready) host.follow = true
    }
    readonly property string lockSkin: lockTheme==="auto" ? barTheme : lockTheme
    readonly property string notificationSkin: notificationsTheme==="auto" ? barTheme : notificationsTheme
    readonly property string switcherSkin: switcherTheme==="auto" ? barTheme : switcherTheme
    property string lockClock: "wide"
    property bool lockPanels: true
    property bool lockMedia: false
    property bool lockAvatar: true
    property bool lockWeather: true
    property int lockShade: 44
    property int lockBlur: 32
    property string panelTone: "dark"
    property string panelCurve: "round"
    property string fontMode: "flex"
    property string clockFace: "stack"
    property string widgetLayout: "sides"
    property string workspaceOrder: "normal"
    property int widgetScale: 100
    property int dockSize: 48
    property int panelAlpha: 99
    property bool barBorder: true
    property bool reserveSpace: true
    property bool widgetCalendar: true
    property bool use24Hour: true
    property bool showDay: true
    property bool dockRunning: true
    property bool decorateIcons: true
    property var positions: ({})
    readonly property bool vertical: barEdge === "left" || barEdge === "right"
    // The window-side gap belongs to the compositor. Keep it out of our input region.
    readonly property int barDepth: barHeight + barScreenGap
    readonly property int barExtent: barDepth + barWindowGap
    readonly property int barReservation: barVisible && reserveSpace && !setup.barHide ? barExtent : 0
    readonly property int inset: barVisible ? (setup.barHide ? 3 : reserveSpace ? barExtent : barDepth) : 0
    // A hidden monitor must not leave an empty strip in app menus or widgets.
    function barSpace(screen:var):int {
        return !screen?.name || onDisplay("barOutputs",screen.name) ? inset : 0
    }
    function dockVisible(screen:var):bool {
        return dockMode!=="off" && (!screen?.name || onDisplay("dockOutputs",screen.name))
    }
    function frameDepth(screen:var):int {
        return showFrame && (!screen?.name || onDisplay("frameOutputs",screen.name)) ? frameSize : 0
    }
    // A borda externa pode ocupar o recuo configurado, sem somá-lo duas vezes.
    function barDepthFor(screen:var):int {
        return barHeight + Math.max(barScreenGap, frameDepth(screen))
    }
    function frameOffset(edge:string,screen:var):int {
        return barEdge===edge && reserveSpace && !setup.barHide ? barSpace(screen) : 0
    }
    function dockOffset(edge:string,screen:var):int {
        let bar = barEdge===edge ? barSpace(screen) : 0
        if (bar && !reserveSpace && !setup.barHide) bar = barDepthFor(screen)
        return Math.max(bar, frameOffset(edge,screen) + frameDepth(screen))
    }
    function reservedAt(edge:string,screen:var):int {
        return frameOffset(edge,screen) + frameDepth(screen) +
            (dockSide===edge && dockVisible(screen) ? dockInset : 0)
    }
    function spaceAt(edge:string,screen:var):int {
        return dockOffset(edge,screen) +
            (dockMode==="fixed" && dockSide===edge && dockVisible(screen) ? dockWidth : 0)
    }
    function panelInset(edge:string):int {return spaceAt(edge,host.tools?.output || host.output)}
    readonly property var moduleIds: host.modules.map(m=>m.id)
    readonly property var builtins: Looks.builtin
    property var customLooks: []
    property string lookId: "lilas"
    property var localLooks: []
    property var webLooks: []
    property string downloading:""
    property bool includeBackdrop:true
    property bool includeZones:false
    readonly property var ownLooks:customLooks.concat(builtins.map(item => {
        if (item.id !== "ananta") return item
        const candidate = darkFor("material") ? host.anantaNoitePath : host.anantaAuroraPath
        const validated = isSafeBundled(candidate) ? candidate : ""
        return Object.assign({}, item, {
            data: Looks.factory(3, initialBars),
            source: {name: item.name, wallpaper: validated, preview: validated, id: "ananta"},
            backdrop: {wallpaper: validated, scheme: "tonal-spot", colors: Looks.palette("ananta", darkFor("material") ? "dark" : "light"), follow: false}
        })
    }))
    property var systemFiles: ({})
    readonly property var systemLooks: Looks.systems.map(item => Looks.systemLook(item,systemFiles,initialBars))
    readonly property var looks: ownLooks.concat(localLooks,webLooks,systemLooks)
    readonly property var desktopCommand: [(Quickshell.env("ANANTA_PYTHON") || "python3"),"-B",Quickshell.shellPath("desktop_assets.py")]
    property var knownImages: []
    readonly property string bundledDir: Quickshell.shellPath("paisagem").replace(/\/+$/, "")
    property string pendingWallpaper: ""
    property bool imagesChecked: false
    property string pendingLook: ""
    function isBundledPath(path: string): bool {
        if (!bundledDir || !path || !path.startsWith("/")) return false
        const clean = path.replace(/\/+/g, "/")
        if (clean === bundledDir || clean.startsWith(bundledDir + "/")) return true
        const parts = []
        for (const seg of clean.split("/")) {
            if (!seg || seg === ".") continue
            if (seg === "..") parts.pop()
            else parts.push(seg)
        }
        const norm = "/" + parts.join("/")
        return norm === bundledDir || norm.startsWith(bundledDir + "/")
    }
    function isSafeBundled(path: string): bool {
        return knownImages.includes(path) || Object.values(systemFiles).includes(path)
    }
    readonly property var suggestions: [host.initialPath,host.nordPath,host.distroPath,host.lorePath,host.landscapePath,host.anantaNoitePath,host.anantaAuroraPath]
    function checkImages(): void {
        if (files.running) { files.refreshAfter = true; return }
        const candidates = [host.defaultAvatar].concat(suggestions, recent, rawCollection.filter(isBundledPath))
        if (pendingWallpaper) candidates.push(pendingWallpaper)
        files.checkingWallpaper = pendingWallpaper
        files.checkingLocal = true
        files.command = desktopCommand.concat(["--local"], candidates)
        files.running = true
    }
    onReadyChanged: if (ready) checkImages()
    Process {
        id: files
        property string pending: ""
        property string checkingWallpaper: ""
        property bool checkingLocal: false
        property bool refreshAfter: false
        stdout: StdioCollector { id: systemOutput; waitForEnd: true }
        onExited: (code, signal) => {
            const key = pending
            const checkedWallpaper = checkingWallpaper
            const wasLocal = checkingLocal
            pending = ""
            checkingWallpaper = ""
            checkingLocal = false
            let error = ""
            let localOk = false
            try {
                const result = JSON.parse(systemOutput.text)
                if (code === 0 && signal === 0 && result.ok && result.files) {
                    prefs.systemFiles = result.files
                    if (Array.isArray(result.local)) {
                        prefs.knownImages = result.local
                        localOk = true
                    } else if (wasLocal) {
                        error = "Não consegui ler os fundos dos sistemas."
                    }
                } else {
                    error = result.error || "Papel de parede indisponível."
                }
            } catch(e) {
                error = "Não consegui ler os fundos dos sistemas."
            }
            if (wasLocal && localOk && !error) prefs.imagesChecked = true
            if (checkedWallpaper && checkedWallpaper === prefs.pendingWallpaper) {
                prefs.pendingWallpaper = ""
                if (!error && prefs.isSafeBundled(checkedWallpaper) && !Quickshell.env("JAY_PREVIEW_WALLPAPER"))
                    prefs.host.select(checkedWallpaper)
            }
            if (wasLocal && prefs.pendingLook) {
                const lookTarget = prefs.pendingLook
                if (error || !localOk) {
                    prefs.pendingLook = ""
                    prefs.styleNotice = error || "Não consegui ler os fundos dos sistemas."
                } else {
                    Qt.callLater(() => {
                        if (prefs.pendingLook !== lookTarget) return
                        prefs.pendingLook = ""
                        prefs.useLook(lookTarget)
                    })
                }
            }
            prefs.lookupFinished("system:", key, error)
            if (refreshAfter) {
                refreshAfter = false
                Qt.callLater(prefs.checkImages)
            }
        }
    }
    function refreshLooks(): void {
        checkImages()
        if (!nativeLooks.running) nativeLooks.running=true
        if (!catalog.running) { catalog.command=galleryCommand;catalog.running=true }
    }
    readonly property var galleryCommand:[(Quickshell.env("ANANTA_PYTHON") || "python3"),"-B",Quickshell.shellPath("gallery.py")]
    Process {
        id:nativeLooks
        command:[(Quickshell.env("ANANTA_PYTHON") || "python3"),"-B",Quickshell.shellPath("end4_presets.py"),prefs.host.assets+"/.."]
        running:true
        stdout:StdioCollector {id:localOutput;waitForEnd:true}
        onExited:(code,signal)=>{
            try { prefs.localLooks=JSON.parse(localOutput.text).map(s=>Looks.end4Look(s,prefs.initialBars)) }
            catch(e) { prefs.styleNotice="Não consegui ler os estilos locais." }
        }
    }
    Process {
        id:catalog
        property string pending: ""
        command:prefs.galleryCommand
        running:true
        stdout:StdioCollector {id:catalogOutput;waitForEnd:true}
        onExited:(code,signal)=>{
            const key = pending
            pending = ""
            let error = ""
            try {
                const result=JSON.parse(catalogOutput.text)
                if (result.ok) prefs.webLooks=result.items.map(s=>Looks.end4Look(s,prefs.initialBars))
                else error = result.error || "Não consegui abrir a galeria."
            } catch(e) { error = "Não consegui abrir a galeria." }
            prefs.lookupFinished("web:", key, error)
        }
    }
    // Each helper can finish a refresh or a previous download. Keep only the
    // most recent click and let the matching helper resume it once idle.
    function lookupFinished(prefix: string, finished: string, error: string): void {
        const wanted = downloading
        if (!wanted.startsWith(prefix)) {
            if (!wanted && !finished && !preparing && error) styleNotice = error
            return
        }
        Qt.callLater(() => {
            if (downloading !== wanted) return
            const selected = looks.find(item => item.id === wanted)
            if (!selected || (finished === wanted && (error || !selected.backdrop?.wallpaper))) {
                downloading = ""
                styleNotice = error || "O papel de parede deste estilo não está disponível."
                return
            }
            useLook(wanted)
        })
    }
    readonly property var currentLook: looks.find(l=>l.id===lookId) ||
        (lookId==="profile" ? {id:lookId,name:I18n.t("Perfil personalizado")} : looks[0])
    property var previousLook: null
    property string styleNotice: ""
    readonly property string timeMask: use24Hour ? "HH:mm" : "h:mm AP"
    function minutes(d: date): string { return I18n.locale.toString(d,timeMask) }
    // Following the wallpaper and overriding the native chrome are separate options.
    function setPaletteFollowing(value: bool): void {
        if (!value && dynamicColors) dynamicColors = false
        host.follow = value
        save()
    }
    // Keep dependent layout options consistent in both settings interfaces.
    function setOption(key:string,value:var):void {
        if (prefs[key]===value) return
        if (key==="includeBackdrop") {
            cancelLook()
            styleNotice=""
        }
        if (key==="barStyle") {
            if (value==="concave") {
                barGapBeforeConcave=barScreenGap
                barScreenGap=0
            } else if (barStyle==="concave") {
                if (barGapBeforeConcave>=0) barScreenGap=barGapBeforeConcave
                barGapBeforeConcave=-1
            }
        }
        prefs[key]=value
        if ((key==="dockStyle" || key==="dockLayout") && dockMode==="off") dockMode="fixed"
        if (key==="dockEdge" && ["left","right"].includes(value) && dockStyle==="cards") dockStyle="rail"
        if (key==="widgetLayout") positions={}
        if (key==="dynamicColors" && value) host.follow = true
        if (key==="settingsTone" && lookId==="system:windows81" && !host.follow)
            host.holdPalette(Looks.palette("metro", darkFor("fluent") ? "dark" : "light"))
        if (key==="settingsTone" && lookId==="ananta" && !host.follow)
            host.holdPalette(Looks.palette("ananta", darkFor("material") ? "dark" : "light"))
        if (key==="settingsTone" && lookId.startsWith("system:") && !host.follow && lookId!=="system:windows81") {
            const style=Looks.systems.find(s=>"system:"+s.key===lookId)
            if (style) host.holdPalette(Looks.palette(style.theme,darkFor(style.theme)?"dark":"light"))
        }
        save()
    }
    function appearance(): var { return Looks.snapshot(prefs) }
    function useAppearance(data: var): void {
        const validated = Looks.clean(data,moduleIds,tuneIndex)
        validated.dockLayout = Looks.dockLayout(data)
        Object.assign(validated, Looks.barGaps(validated))
        for(const name of Object.keys(validated)) {
            if (name!=="groups") prefs[name]=validated[name]
        }
        if (validated.groups) {
            const layouts=bars.slice()
            layouts[deckStyle]=validated.groups
            bars=layouts
        }
    }
    function backdrop():var {
        return {wallpaper:host.activePath,avatar:avatarPath,portrait:portraitPath,colors:host.palette,
                follow:host.follow,oled:host.paletteOled,scheme:host.selectedScheme}
    }
    readonly property bool swapping: !!loader.staged && motion
    property real edgeOpacity: swapping ? 0 : 1
    Behavior on edgeOpacity {
        enabled:prefs.motion
        NumberAnimation {duration:prefs.millis(prefs.swapping?105:240);easing.type:Easing.InOutCubic}
    }
    readonly property bool preparing: !!loader.request || !!downloading || !!pendingLook
    function cancelLook(): void {
        if (loader.request) {
            loader.cancel()
            styleNotice = ""
        }
        if (downloading) {
            downloading = ""
            styleNotice = ""
        }
        if (pendingLook) {
            pendingLook = ""
            styleNotice = ""
        }
    }
    LookLoader {
        id: loader
        host: prefs.host
        onReady: (item, colors) => prefs.finishLook(item, colors)
        onFailed: prefs.styleNotice = "Não consegui abrir o fundo. O estilo atual foi mantido."
    }
    function useLook(id: string): void {
        const selected = looks.find(item => item.id === id)
        if (!selected) return
        cancelLook()
        pendingWallpaper = ""
        if (selected.system && includeBackdrop && !selected.backdrop.wallpaper) {
            downloading = id
            styleNotice = "Baixando o fundo de " + selected.name + "…"
            if (files.running) return
            files.pending = id
            files.checkingLocal = false
            files.command = desktopCommand.concat([selected.asset || selected.system])
            files.running = true
            return
        }
        if (selected.source && !selected.data) {
            downloading = id
            styleNotice = "Baixando " + selected.name + "…"
            if (catalog.running) return
            catalog.pending = id
            catalog.command = galleryCommand.concat([selected.source.id])
            catalog.running = true
            return
        }
        if (id === "ananta" && includeBackdrop && !selected.backdrop.wallpaper && !imagesChecked) {
            pendingLook = id
            styleNotice = "Preparando " + Looks.lookName(selected, I18n) + "…"
            checkImages()
            return
        }
        styleNotice = "Preparando " + Looks.lookName(selected,I18n) + "…"
        const rawBackdrop = Looks.selectBackdrop(selected.backdrop,includeBackdrop,host.schemes.map(s=>s.value))
        const backdrop = rawBackdrop && rawBackdrop.wallpaper && isBundledPath(rawBackdrop.wallpaper) && !isSafeBundled(rawBackdrop.wallpaper)
            ? Object.assign({}, rawBackdrop, { wallpaper: "" })
            : rawBackdrop
        loader.start({
            id, backdrop, gallery:!!selected.source, launcherIconPath:selected.launcherIconPath,
            data: selected.data || Looks.factory(builtins.findIndex(l => l.id === id), initialBars),
            worldZones: includeZones && selected.source?.zones?.length === 4 && selected.data?.widgetWorld ? selected.source.zones.slice() : null
        })
    }
    function finishLook(item: var, palette: var): void {
        const o = item.backdrop
        previousLook = item.undo ? null : { id:lookId, data:appearance(), backdrop:o ? backdrop() : null,
            bars:Looks.copy(bars), launcherIconPath, presetPhotos, barGapBeforeConcave,
            worldZones:item.worldZones ? worldZones.slice() : null }
        lookId = item.id
        // The palette of a stock preset must not reset an explicit mode.
        const stock = !item.undo && (item.id.startsWith("system:") || builtins.some(x=>x.id===item.id))
        // A style can change the arrangement, never opt back into exposing
        // banners, lock-screen content or window thumbnails.
        const options = Object.assign({},item.data,{showBanners,lockPanels,lockAvatar,titleOnly})
        if (stock) options.settingsTone=settingsTone
        // Apply the tone first so the preview palette matches the engine mode.
        const priorGap = barStyle==="concave" ? barGapBeforeConcave : barScreenGap
        useAppearance(options)
        barGapBeforeConcave = item.undo ? item.barGapBeforeConcave : (barStyle==="concave" ? priorGap : -1)
        if (item.worldZones) worldZones = item.worldZones
        if (item.undo || item.launcherIconPath) launcherIconPath = item.launcherIconPath || ""
        if (o) {
            const roots=[galleryAssets,host.assets]
            avatarPath = item.undo ? o.avatar : Looks.presetPhoto("avatar",avatarPath,o.avatar,looks,presetPhotos,roots)
            portraitPath = item.undo ? o.portrait : Looks.presetPhoto("portrait",portraitPath,o.portrait,looks,presetPhotos,roots)
            presetPhotos = item.undo ? item.presetPhotos : {
                avatar: item.gallery && o.avatar ? o.avatar : "",
                portrait: item.gallery && o.portrait ? o.portrait : ""
            }
            const follow = Looks.followsWallpaper(o, dynamicColors)
            const tone = darkFor("material") ? "dark" : "light"
            if (o.colors && (!follow || (item.undo && !palette))) {
                const metroLight = !item.undo && item.id === "system:windows81" && !darkFor("fluent")
                const anantaColors = !item.undo && item.id === "ananta" ? Looks.palette("ananta", tone) : null
                const systemColors = !item.undo && item.system && item.id!=="system:windows81" ?
                    Looks.palette(options.barTheme,darkFor(options.barTheme)?"dark":"light") : null
                host.holdPalette(systemColors || anantaColors || (metroLight ? Looks.palette("metro", "light") : o.colors))
            }
            host.paletteOled = !!o.oled
            host.selectedScheme = o.scheme
            if (follow) host.follow = true
            if (o.wallpaper) host.useDecodedWallpaper(o.wallpaper, palette, tone)
        }
        if (item.undo && item.bars) bars = item.bars
        if (item.undo && typeof item.dynamicColors==="boolean") {
            dynamicColors=item.dynamicColors
            if (!item.follow && item.palette) host.holdPalette(item.palette)
            else host.follow=item.follow
        }
        styleNotice = ""
        save()
    }
    function undoLook(): void {
        cancelLook()
        if (!previousLook) return
        styleNotice = "Restaurando o estilo anterior…"
        loader.start(Object.assign({}, previousLook, { undo:true }))
    }
    function storeLook(label: string, replace: bool): bool {
        const name=label.trim().slice(0,32)
        if (!name) { styleNotice="Dê um nome ao estilo."; return false }
        const prior = replace && customLooks.find(item=>item.id===lookId)
        if (!prior && customLooks.length>=60) { styleNotice="Remova um estilo para salvar outro."; return false }
        // Reserve both labels of each built-in, but keep an existing custom
        // title intact if it was saved before another language was available.
        const kept = prior && prior.name.toLowerCase()===name.toLowerCase()
        if (!kept && (builtins.some(p=>I18n.isAlias(p.name,name)) ||
                looks.some(p=>p.name.toLowerCase()===name.toLowerCase() && p.id!==prior?.id))) {
            styleNotice="Esse nome já existe."; return false
        }
        const item={id:prior?.id || "look-"+Date.now(), name, icon:"favorite", note:"Meu estilo", data:appearance(),launcherIconPath:launcherIcon==="custom"?launcherIconPath:"",backdrop:includeBackdrop?backdrop():null}
        customLooks=prior ? customLooks.map(p=>p.id===prior.id ? item:p) : [item].concat(customLooks)
        lookId=item.id
        styleNotice=""
        save()
        return true
    }
    function removeLook(): void {
        if (!customLooks.some(s=>s.id===lookId)) return
        const id=lookId
        customLooks=customLooks.filter(l=>l.id!==id)
        lookId="lilas"
        styleNotice="Estilo excluído. O visual foi mantido."
        save()
    }
    function placeWidget(key: string, px: real, py: real, scale: real): void {
        const next=Object.assign({},positions)
        next[key]={x:Math.max(0,Math.min(1,px)),y:Math.max(0,Math.min(1,py)),zoom:Math.max(.5,Math.min(1.6,scale))}
        positions=next
        save()
    }
    property int widgetAlpha: 87
    property bool widgetGlass: false
    property int deckStyle: 0
    property int barAlpha: 93
    property int barRadius: 25
    property int barHeight: 42
    property int barMargin: 11
    property int barScreenGap: 11
    property int barGapBeforeConcave: -1
    property int barWindowGap: 11
    readonly property var initialBars: [
        [["weather","now"],["menu","dashboard","dock","spaces"],["agenda","windows","controls","settings"]],
        [["menu","dashboard","spaces"],["agenda","now"],["windows","system","controls","settings"]],
        [["dashboard","menu","spaces"],["agenda"],["now","weather","controls","settings"]]
    ]
    property var bars: JSON.parse(JSON.stringify(initialBars))
    function assignBar(action: string, zone: int, at: int): void {
        const next = JSON.parse(JSON.stringify(bars))
        const model = barGroups.map(a=>a.filter(k=>k!==action))
        if(zone>=0 && zone<3) model[zone].splice(at>=0?at:model[zone].length,0,action)
        if (!model.some(z=>z.length)) return
        next[deckStyle] = model
        bars = next
        if (action==="tray" && zone<0 && setup.trayEnabled) setTune("trayEnabled",false)
        else save()
    }
    property bool barVisible: true
    property bool widgetsVisible: true
    property bool widgetClock: true
    property bool widgetWeather: true
    property bool widgetPlayer: true
    property bool widgetIdentity: true
    readonly property bool motion: !reduceMotion && Quickshell.env("JAY_PREVIEW_REDUCE_MOTION") !== "1"
    readonly property var initial: ["apps","files","terminal","media","wallpaper","games","editor","dashboard"]
    property var slots: initial.slice()
    readonly property var entries: DesktopEntries.applications.values
    readonly property var builtin: [
        {id:"apps",name:I18n.t("Aplicativos"),symbol:"apps"},
        {id:"trash",name:I18n.t("Lixeira"),symbol:"delete"},
        {id:"capture",name:I18n.t("Capturar tela"),symbol:"screenshot_monitor"},
        {id:"updates",name:I18n.t("Atualizações"),symbol:"sync"},
        {id:"privacy",name:I18n.t("Privacidade"),symbol:"visibility"},
        {id:"timer",name:I18n.t("Temporizadores"),symbol:"timer"},
        {id:"eyedropper",name:I18n.t("Conta-gotas"),symbol:"colors"},
        {id:"wellbeing",name:I18n.t("Bem-estar digital"),symbol:"favorite"},
        {id:"notepad",name:I18n.t("Bloco de notas"),symbol:"notes"},
        {id:"power-menu",name:I18n.t("Menu de energia"),symbol:"power_settings_new"},
        {id:"trail",name:I18n.t("Trilha das Constelações"),symbol:"games"},
        {id:"record-screen",name:I18n.t("Gravar tela"),symbol:"lens"},
        {id:"clipboard",name:I18n.t("Área de transferência"),symbol:"content_paste"},
        {id:"display",name:I18n.t("Brilho e cor"),symbol:"brightness_6"},
        {id:"notices",name:I18n.t("Notificações"),symbol:"notifications"},
        {id:"agenda",name:I18n.t("Calendário"),symbol:"calendar_month"},
        {id:"now",name:I18n.t("Reprodução"),symbol:"music_note"},
        {id:"notes",name:I18n.t("Notas"),symbol:"edit_note"},
        {id:"lock",name:host.tools?.services?.hasLock?I18n.t("Bloquear"):I18n.t("Tela de bloqueio"),symbol:host.tools?.services?.hasLock?"lock":"visibility"},
        {id:"wallpaper",name:I18n.t("Fundos"),symbol:"wallpaper"},
        {id:"dashboard",name:"Dashboard",symbol:"space_dashboard"},
        {id:"settings",name:I18n.t("Ajustes"),symbol:"tune"},
        {id:"windows",name:I18n.t("Janelas"),symbol:"filter_none"},
        {id:"customize",name:I18n.t("Personalizar o menu"),symbol:"palette",
            keywords:["personalização","customização","lançador","radial","launcher","customization","personalization"]},
        {id:"keys",name:I18n.t("Atalhos"),symbol:"keyboard"},
        {id:"files",name:I18n.t("Arquivos"),symbol:"folder",match:["org.kde.dolphin","org.gnome.Nautilus","thunar","pcmanfm"]},
        {id:"terminal",name:"Terminal",symbol:"terminal",match:["kitty","Alacritty","com.mitchellh.ghostty","org.wezfurlong.wezterm","org.kde.konsole","foot","org.gnome.Console"]},
        {id:"media",name:I18n.t("Música"),symbol:"music_note",match:["spotify","com.spotify.Client","org.kde.elisa","org.gnome.Music","vlc"]},
        {id:"games",name:I18n.t("Jogos"),symbol:"games",match:["steam","com.valvesoftware.Steam","org.prismlauncher.PrismLauncher","net.lutris.Lutris"]},
        {id:"editor",name:"Editor",symbol:"edit_note",match:["code","dev.zed.Zed","org.kde.kate","org.kde.kwrite","org.gnome.TextEditor"]},
        {id:"code",name:I18n.t("Código"),symbol:"deployed_code",match:["windsurf","antigravity","code","code-oss","dev.zed.Zed","com.t3tools.T3Code","org.kde.kate"]},
        {id:"browser",name:I18n.t("Navegador"),symbol:"web_asset",match:["helium","zen","firefox","org.mozilla.firefox","google-chrome","brave-browser","chromium"]},
        {id:"chat",name:I18n.t("Conversas"),symbol:"notifications",match:["discord","vesktop","dev.vencord.Vesktop","org.telegram.desktop"]},
        {id:"calc",name:I18n.t("Calculadora"),symbol:"grid_on",match:["org.kde.kalk","org.kde.kcalc","org.gnome.Calculator"]},
        {id:"images",name:I18n.t("Fotos"),symbol:"photo_library",match:["org.kde.gwenview","org.gnome.Loupe"]},
        {id:"blank",name:I18n.t("Vazio"),symbol:"add"}
    ]
    property var defaultApps: ({})
    readonly property var defaultAppCategories: ["terminal","files","browser","editor","code","media","images","chat","calc","games"]
    function readDefaultApps(value:var):var {
        const clean = {}
        if (!value || typeof value !== "object" || Array.isArray(value)) return clean
        for (const key of defaultAppCategories) {
            const raw = value[key]
            if (typeof raw !== "string" || !raw.length || raw.length > 200) continue
            if (raw !== raw.trim() || raw.includes("..") || raw.includes("/")) continue
            if (!/^[A-Za-z0-9._:@+ -]{1,200}$/.test(raw)) continue
            clean[key] = raw
        }
        return clean
    }
    function setDefaultApp(category:string, appId:string):void {
        if (!defaultAppCategories.includes(category)) return
        const next = Object.assign({}, defaultApps)
        const trimmed = String(appId || "").trim()
        if (!trimmed) delete next[category]
        else next[category] = trimmed
        defaultApps = readDefaultApps(next)
        if (typeof save === "function") save()
    }
    readonly property var apps: entries.filter(e => !e.noDisplay && e.name)
        .map(e => ({ id:"app:" + e.id, name:e.name, entry:e, symbol:"apps" }))
        .sort((a,b) => a.name.localeCompare(b.name))
    function findEntry(ids: var): var {
        for (const name of ids) {
            const entry = DesktopEntries.byId(name)
            if (entry && !entry.noDisplay) return entry
        }
        return null
    }
    function resolve(key: string): var {
        if (key.startsWith("app:")) {
            const app = DesktopEntries.byId(key.slice(4))
            return { id:key, name:app?.name || I18n.t("Indisponível"), symbol:"apps", entry:app, missing:!app }
        }
        const b = builtin.find(o => o.id === key)
        if (!b) return builtin[builtin.length-1]
        if (!b.match) return b
        const chosen = defaultApps && typeof defaultApps[key] === "string" ? defaultApps[key] : ""
        if (chosen) {
            const custom = DesktopEntries.byId(chosen) || DesktopEntries.byId(chosen.replace(/\.desktop$/, ""))
            if (custom && !custom.noDisplay) return Object.assign({}, b, {entry:custom, missing:false, customDefault:true})
        }
        const e = findEntry(b.match)
        return Object.assign({}, b, {entry:e, missing:!e, customDefault:false})
    }
    readonly property var menu: {
        const all = entries.length
        return slots.slice(0,count).map(s => resolve(s))
    }
    function setSlot(index: int, id: string): void {
        if (index < 0 || index >= slots.length) return
        const next = slots.slice()
        const old = next.indexOf(id)
        if (id !== "blank" && old >= 0) next[old] = next[index]
        next[index] = id
        slots = next
        save()
    }
    function remember(path: string): void {
        if (!path.startsWith("/")) return
        pendingWallpaper = ""
        recent = [path].concat(recent.filter(p => p !== path)).slice(0,12)
        if (!knownImages.includes(path)) checkImages()
        save()
    }
    function exportState(): var {
        return Object.assign(appearance(), {
            version: 1, reduceMotion, dynamicColors, lockWeather, lockMedia, avatarPath, portraitPath, launcherIconPath, bars, lookId,
            wallpaper: host.activePath, scheme: host.selectedScheme, follow: host.follow, oled: host.paletteOled, colors: host.palette
        })
    }
    function reloadFromDisk(): void {
        cancelLook()
        previousLook = null
        ready = false
        data.reload()
    }
    readonly property bool saving: stateWriter.busy
    readonly property bool conflicted: stateWriter.conflict
    signal notesSaved(bool ok)
    function saveNotes(next:var):bool { return stateWriter.saveNotes(next) }
    LocalState {
        id:stateWriter
        owner:prefs
        onNotesFinished: ok => prefs.notesSaved(ok)
        onNotesOutdated: data.reload()
        // Freeze migrated spacing when changing the old fields it depended on.
        derivedFields: ({"dockLayout":["lookId","barTheme","dockStyle"],
                         "barScreenGap":["barMargin","barStyle","barTheme","barEdge"],
                         "barWindowGap":["barMargin","barStyle","barTheme","barEdge"]})
    }
    // Background saves during a live appearance preview must keep the committed values.
    property var visualBase: null
    function snapshotLocal(): var {
        return Looks.copy(Object.assign(appearance(),{
            notes, wellnessLog, trailBest, doNotDisturb, deviceOptions, showThumbnails, rememberPreviews, welcomeSeen, language, dynamicColors, lockWeather, lockMedia, worldZones,
            avatarPath, portraitPath, presetPhotos, barGapBeforeConcave, launcherIconPath, includeBackdrop, includeZones,
            dockPinChanges, slots, dockOrder, desktopApps, reduceMotion, todos, city, forecast, bars, defaultApps,
            folder, recent, lookId, customLooks,
            wallpaper:host.activePath, scheme:host.selectedScheme, follow:host.follow, oled:host.paletteOled, colors:host.palette
        }, visualBase || {}))
    }
    function save(): void { stateWriter.schedule() }
    function load(src: string): void {
        try {
            const p = JSON.parse(src)
            if (p.version !== 1) throw Error("formato")
            // Existing installations have no marker. Do not surprise them.
            welcomeSeen = p.welcomeSeen !== false
            language = p.language === "en" ? "en" : "pt-BR"
            if (Array.isArray(p.slots) && p.slots.length === 8 && p.slots.every(s => typeof s === "string"))
                slots = p.slots.slice()
            rememberPreviews = p.rememberPreviews === true
            if (typeof p.showThumbnails==="boolean") showThumbnails=p.showThumbnails
            if (typeof p.doNotDisturb==="boolean") doNotDisturb=p.doNotDisturb
            if (typeof p.dynamicColors==="boolean") dynamicColors=p.dynamicColors
            if (typeof p.reduceMotion==="boolean") reduceMotion=p.reduceMotion
            if (Array.isArray(p.bars) && p.bars.length===3 && p.bars.every(z=>Looks.validGroups(z,moduleIds))) bars=p.bars
            deviceOptions=Looks.cleanPreferences(tuneIndex,p.deviceOptions,true)
            useAppearance(Object.assign({tuning:{}},p))
            // Upgrade only the exact old stock bar; keep user-edited groups.
            if (p.lookId==="system:windows81" && JSON.stringify(bars[deckStyle])===
                    JSON.stringify([["spaces"],["menu","dock","search"],["weather","controls","agenda"]])) {
                const next=bars.slice()
                next[deckStyle]=Looks.copy(Looks.systems.find(s=>s.key==="windows81").options.groups)
                bars=next
            }
            barGapBeforeConcave = barStyle==="concave" && Number.isInteger(p.barGapBeforeConcave)
                && p.barGapBeforeConcave>=0 && p.barGapBeforeConcave<=64 ? p.barGapBeforeConcave : -1
            presetPhotos = p.presetPhotos && typeof p.presetPhotos==="object" && !Array.isArray(p.presetPhotos)
                ? p.presetPhotos : {}
            dockPinChanges = readDockPins(p.dockPinChanges)
            desktopApps = Array.isArray(p.desktopApps) && p.desktopApps.length<=32 &&
                p.desktopApps.every((key,i)=>validDesktopKey(key) && p.desktopApps.indexOf(key)===i) ? p.desktopApps.slice() : []
            dockOrder = Array.isArray(p.dockOrder) && p.dockOrder.length <= 256 &&
                p.dockOrder.every(validDockPinKey) ? p.dockOrder.slice() : []
            defaultApps = readDefaultApps(p.defaultApps)
            customLooks=Looks.customData(p.customLooks,moduleIds,tuneIndex)
            if (p.lookId==="profile" || looks.some(l=>l.id===p.lookId) || (typeof p.lookId==="string" && /^(web|end4):/.test(p.lookId))) lookId=p.lookId
            if (typeof p.lockMedia==="boolean") lockMedia=p.lockMedia
            if (typeof p.lockWeather==="boolean") lockWeather=p.lockWeather
            if (typeof p.includeBackdrop==="boolean") includeBackdrop=p.includeBackdrop
            if (typeof p.includeZones==="boolean") includeZones=p.includeZones
            if (typeof p.launcherIconPath==="string" && (p.launcherIconPath==="" || p.launcherIconPath.startsWith("/")) &&
                    !p.launcherIconPath.includes("\0")) launcherIconPath=p.launcherIconPath
            if (typeof p.avatarPath==="string" && (p.avatarPath==="" || p.avatarPath.startsWith("/"))) avatarPath=p.avatarPath
            if (typeof p.portraitPath==="string" && (p.portraitPath==="" || p.portraitPath.startsWith("/"))) portraitPath=p.portraitPath
            trailBest=Number.isInteger(p.trailBest) && p.trailBest>=0 && p.trailBest<=10000?p.trailBest:0
            wellnessLog=Array.isArray(p.wellnessLog) ? p.wellnessLog.slice(-7) : []
            notes=NoteRules.readNotes(p.notes)
            if (Array.isArray(p.worldZones) && p.worldZones.length===4 && p.worldZones.every(z=>typeof z==="string")) worldZones=p.worldZones
            if (Array.isArray(p.todos)) todos = p.todos.filter(t=>t && typeof t.name==="string" && /^\d{4}-\d{2}-\d{2}$/.test(t.date)).slice(0,300)

            if (p.city && typeof p.city.name === "string" && p.city.name.trim().length>0 &&
                    Number.isFinite(p.city.lat) && Number.isFinite(p.city.lon) &&
                    Math.abs(p.city.lat)<=90 && Math.abs(p.city.lon)<=180)
                city={name:p.city.name.trim(),lat:p.city.lat,lon:p.city.lon}
            if (p.forecast?.daily && p.forecast?.current) forecast=p.forecast
            if (Array.isArray(p.recent)) recent = p.recent.filter(s => typeof s === "string" && s.startsWith("/")).slice(0,12)
            if (typeof p.folder === "string" && p.folder.startsWith("/")) folder = p.folder
            if (typeof p.oled === "boolean") host.paletteOled = p.oled
            if (host.schemes.some(s => s.value === p.scheme)) host.selectedScheme = p.scheme
            if (dynamicColors || p.follow === true) host.follow = true
            else if (p.follow === false) {
                const saved = Looks.safeBackdrop(p)
                if (saved.colors) host.holdPalette(saved.colors)
                else host.follow = false
            }
            pendingWallpaper = ""
            if (typeof p.wallpaper === "string" && p.wallpaper.startsWith("/") && !Quickshell.env("JAY_PREVIEW_WALLPAPER")) {
                if (isBundledPath(p.wallpaper)) {
                    if (!p.wallpaper.split("/").includes(".."))
                        pendingWallpaper = p.wallpaper.replace(/\/+/g, "/")
                } else {
                    host.select(p.wallpaper)
                }
            }
        } catch (e) {
            error = "Não consegui ler as preferências da shell."
            return
        }
        stateWriter.loaded(src)
        error = ""
        const wasReady = ready
        ready = true
        if (wasReady && pendingWallpaper) checkImages()
    }
    FileView {
        id: data
        path: prefs.stateDir + "/shell.json"
        printErrors: false
        onLoaded: {
            if (stateWriter.refreshingNotes) stateWriter.refreshNotes(text())
            else prefs.load(text())
        }
        onLoadFailed: reason => {
            if (stateWriter.refreshingNotes) { stateWriter.refreshNotes(""); return }
            if (reason === FileViewError.FileNotFound) {
                prefs.welcomeSeen = false
                if (prefs.host.dailyRequested) {
                    // First use only. Collection remains off until the user
                    // opts in from the clipboard panel or device settings.
                    prefs.deviceOptions = {trayEnabled:true, captureHyprland:true, clipHyprland:true}
                    prefs.bars = prefs.initialBars.map(zones => {
                        const next=Looks.copy(zones)
                        next[2].splice(Math.max(0,next[2].indexOf("controls")),0,"tray")
                        return next
                    })
                }
                stateWriter.loaded("")
                prefs.ready = true
            }
            else prefs.error = "Não consegui abrir as preferências da shell."
        }
    }
    FolderListModel {
        id: wallpapers
        folder: prefs.host.fileUrl(prefs.folder)
        nameFilters: ["*.jpg","*.jpeg","*.png","*.webp","*.JPG","*.JPEG","*.PNG","*.WEBP"]
        showDirs: false
        showDotAndDotDot: false
        showFiles: true
        sortField: FolderListModel.Name
        onStatusChanged: if (status === FolderListModel.Ready) prefs.updateCollection()
        onCountChanged: Qt.callLater(prefs.updateCollection)
    }
    property var rawCollection: []
    readonly property var collection: rawCollection.filter(path => !isBundledPath(path) || isSafeBundled(path))
    function updateCollection(): void {
        const files = []
        // The transparent branches are a foreground layer of the welcome scene.
        const foreground = Quickshell.shellPath("paisagem/cerejeira.webp")
        for (let i = 0; i < wallpapers.count; i++) {
            const path = String(wallpapers.get(i,"filePath"))
            if (path !== foreground) files.push(path)
        }
        const changed = files.length !== rawCollection.length || files.some((p, i) => p !== rawCollection[i])
        rawCollection = files
        if (changed && ready && files.some(isBundledPath)) checkImages()
    }
    // The end4 cache is optional. Keep the original order when present, but
    // never reserve a slot for an unknown path or a missing recent file.
    readonly property var wallpaperFiles: {
        const available = suggestions.concat(recent).filter(path => knownImages.includes(path))
        const sources = localLooks.concat(webLooks,systemLooks)
            .map(s => s.source?.wallpaper || "")
            .filter(path => path && (!isBundledPath(path) || isSafeBundled(path)))
        const paths = available.concat(collection,sources)
        if (host.activePath && (!isBundledPath(host.activePath) || isSafeBundled(host.activePath)) && !paths.includes(host.activePath))
            paths.unshift(host.activePath)
        return Array.from(new Set(paths.filter(s => s.startsWith("/"))))
    }
}
