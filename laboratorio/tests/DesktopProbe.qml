pragma ComponentBehavior: Bound
import QtQuick
import Quickshell

ShellRoot {
    id:test
    readonly property var profile:prefs
    readonly property var modules:["menu","spaces","controls","settings","dashboard","agenda","weather","now","dock","system","windows"].map(id=>({id}))
    readonly property var distro:({backgrounds:""})
    readonly property string initialPath:""
    readonly property string nordPath:""
    readonly property string distroPath:""
    readonly property string lorePath:""
    readonly property string landscapePath:""
    readonly property string defaultAvatar:""
    readonly property string assets:Quickshell.shellPath("paisagem")
    readonly property int wallpaperWidth:1920
    readonly property string activePath:""
    readonly property string selectedScheme:"tonal-spot"
    readonly property var schemes:[]
    readonly property var tools: controller
    readonly property bool session: false
    readonly property var output: ({name:"VO-1", width:plate.width, height:plate.height})
    readonly property var guard:lockState
    QtObject {id:lockState;property bool locked:false;property bool secure:false;property string problem:""}
    PowerService {id:realPower;tools:controller}
    QtObject {
        id:standIn
        signal updated()
        readonly property bool desktop:true
        readonly property bool busy:false
        readonly property bool checking:false
        readonly property string message:""
        readonly property bool lockFirst:true
        readonly property var entries:["lock","suspend","logout","hibernate","reboot","poweroff"]
        property var states:({lock:"yes",suspend:"yes",logout:"yes",hibernate:"na",reboot:"challenge",poweroff:"yes"})
        property string called:""
        function request(id:string,ok:bool):void {called=id+(ok?"-confirmed":"-direct")}
    }
    readonly property var compositor:context
    QtObject {
        id:context
        property string backend:""
        property bool identityValid:false
        readonly property bool canUseJay:false
        property int generation:3
        property bool canFocusWindow:false
        property bool workspacePending:false
        property bool windowPending:false
        property var windowIds:["first","second"]
        property string requested:""
        property int calls:0
        property var snapshot:({version:1,backend:"hyprland",generation:3,phase:"ready",windows:[
            {id:"first",appId:"org.ananta.Demo",title:"Same <title>",active:true,outputIds:["VO-1"]},
            {id:"second",appId:"org.ananta.Demo",title:"Same <title>",active:false,outputIds:["VO-1"]}
        ]})
        function focusWindow(key:string,epoch:int):string {
            if (epoch!==generation || !windowIds.includes(key)) return "stale"
            calls++
            requested=key
            return "pending"
        }
    }
    function appIconUrl(id:string):string { return "" }
    function iconUrl(id:string):string { return "" }
    QtObject {
        id:controller
        readonly property real presence:1
        readonly property real retreat:0
        readonly property bool pointerOpen:false
        function triggerOffsetFor() { return {x:0,y:0} }
        function originFor(x,y,w,h,fallback) { return fallback }
        property string page:""
        readonly property string presented:page
        readonly property string contentPage:presented
        readonly property bool covering:false
        readonly property var host:test
        readonly property var theme:colors
        readonly property var prefs:test.profile
        readonly property var output:test.output
        readonly property var services:({desktop:false,canChange:test.keys,hasLock:false})
        readonly property bool canLogout:false
        readonly property var powerMenu:test.step===22?realPower:standIn
        readonly property var windows:[]
        readonly property var active:null
        readonly property bool recording:false
        readonly property int deskIndex:0
        property string last:""
        function fromScreen(name:string, screen:var):void {last=name}
        function dismiss():void {page=""}
    }
    readonly property bool folderDialog:false
    property bool follow:true
    readonly property var palette:preview.colors
    Matugen {id:preview;follow:false}
    readonly property date now:new Date(2026,11,13,20,15,41)
    function fileUrl(path:string):string {return path ? "file://"+path : ""}
    DesktopProfile {id:prefs;host:test}
    FontLoader {id:symbols;source:Qt.resolvedUrl("fontes/icons.woff2")}
    FontLoader {id:regular;source:Qt.resolvedUrl("fontes/sans-web.woff2")}
    QtObject {
        id:colors
        readonly property var model:test
        property string family:regular.name || "Noto Sans"
        property string symbolFamily:symbols.name || "Noto Sans"
        property color accent:"#c1bfff"
        property color accentText:"#232258"
        property color cardColor:"#272633"
        property color secondary:"#cec8ec"
        property color tertiary:"#ecc3dd"
        property color error:"#ffbbbd"
        property color ink:"#f0ebfa"
        property color base:"#292558"
        property color faint:"#c5c3da"
        property color chip:"#393952"
        property color panelColor:"#16151e"
        property int curve:22
        function dynamicAccent(light:bool):color {return accent}
    }

    readonly property var skins:["material","apple","fluent","yaru","breeze"]
    readonly property var edges:["bottom","left","top","right","bottom"]
    readonly property string folder:Quickshell.env("ANANTA_SHOTS") || ""
    readonly property bool singleSkin: Quickshell.env("ANANTA_DESKTOP_TEST")==="1"
    readonly property int passIndex: singleSkin ? Number(Quickshell.env("ANANTA_PROBE_INDEX")) : 0
    property int index: passIndex % skins.length
    property int step:0
    property bool saving:false
    property int retries:0
    property real launcherEnd:0
    property bool keys:false
    property string readerPid:""
    KeyboardStatus {id:keyboard;tools:controller}
    Window {
        id:surface
        visible:true
        width:test.index===3 ? 800 : 1260
        height:test.index===3 ? 600 : 770
        Rectangle {
            id:plate;anchors.fill:parent
            gradient:Gradient {
                GradientStop {position:0;color:"#596f95"}
                GradientStop {position:1;color:"#9888a6"}
            }
            DockHost {
                id:dock
                host:test;theme:colors;output:test.output
                limit:prefs.dockVertical ? plate.height : plate.width
                width:implicitWidth;height:implicitHeight
                x:prefs.dockSide==="left" ? 0 : prefs.dockSide==="right" ? parent.width-width : (parent.width-width)/2
                y:prefs.dockSide==="top" ? 0 : prefs.dockSide==="bottom" ? parent.height-height : (parent.height-height)/2
            }
            AppStrip {
                id:strip
                host:test;theme:colors;skin:"fluent";output:test.output;side:34
                anchors.horizontalCenter:parent.horizontalCenter
                anchors.top:parent.top;anchors.topMargin:32
                visible:test.step>=18
                width:implicitWidth;height:implicitHeight
            }
            Loader {
                id:powerPage
                anchors.fill:parent;active:controller.page==="power-menu"
                sourceComponent:PowerMenu {tools:controller}
            }
            DisplayFrame {
                id:frame
                host:test;theme:colors;output:test.output
            }
            NotepadHost { id:editor;tools:controller }
        }
    }
    function find(node:var,name:string):var {
        if (!node?.visible) return null
        if (node.objectName===name) return node
        for (const c of node.children||[]) {
            const found=find(c,name)
            if (found) return found
        }
        return null
    }
    function fail(why:string):void {
        console.error("PANELS_FAIL",step,index,why)
        tick.stop()
        Qt.exit(3)
    }
    function shot(name:string):void {
        if (!folder) return
        saving=true
        if (!plate.grabToImage(r=>{
                if (!r.saveToFile(folder+"/"+name+".png")) test.fail("save")
                test.saving=false
                Qt.callLater(gc)
            })) fail("grab")
    }
    function click(name:string):void {
        const btn=find(editor.item,"notepad-"+name)
        if (!btn?.enabled) return fail("missing "+name)
        btn.click()
    }
    function prepareTasks():void {
        prefs.dockStyle="cards"
        prefs.dockEdge="bottom"
        prefs.setTune("dockLimit",18)
        context.backend="hyprland"
        context.identityValid=true
    }
    Timer {
        id:tick
        interval:95;repeat:true;running:true
        onTriggered:{
            if (prefs.error) return test.fail(prefs.error)
            if (!prefs.ready || test.saving) return
            const dockView=dock.target?.parent
            const book=editor.item
            if (test.step>=9 && test.step<=17 && (book?.saving || prefs.saving)) return
            const skin=test.skins[test.index]
            switch (test.step) {
            case 0:
                if (Quickshell.env("ANANTA_UI_TEST")!=="1") return test.fail("only in lab")
                prefs.reduceMotion=true
                prefs.barVisible=false
                prefs.dockMode="fixed"
                prefs.dockSize=48
                prefs.count=8
                prefs.useFavorites=true
                prefs.setTune("noteAutosave",false)
                prefs.tuning=Object.assign({},prefs.tuning,{noteNumbers:true,noteMonospace:true,dockMagnify:145,dockLimit:4,dockPadding:10,dockSpacing:9})
                prefs.notes=["Café da manhã\nPão com queijo\nManga e café","Receitas\nCuscuz","Lista de leitura\nO avesso da pele"]
                if (test.passIndex===test.skins.length) {
                    prefs.setTune("noteAutosave",true)
                    test.prepareTasks()
                    test.step=18
                    return
                }
                break
            case 1:
                prefs.dockLayout="compact"
                prefs.dockEdge=test.edges[test.index]
                prefs.dockStyle=["cards","glass","rail","rail","glass"][test.index]
                prefs.settingsTone=test.index%2 ? "light" : "dark"
                prefs.barTheme=skin
                I18n.language=test.index%2 ? "en" : "pt-BR"
                break
            case 2:
                if (dock.width<=1 || dock.height<=1 || dock.width>plate.width || dock.height>plate.height ||
                    (prefs.dockVertical ? dock.width : dock.height)!==prefs.dockWidth)
                    return test.fail("dock rest "+dock.width+"x"+dock.height+" "+prefs.dockWidth)
                if (!dockView?.visibleItems?.length) return test.fail("no pins")
                dockView.hoverItem(1)
                break
            case 3:
                if (dockView.visualScales[1]!==1.45) return test.fail("hover size")
                if (dockView.frame.scrollable) {
                    dockView.scrollBy(1)
                    if (!dockView.scrollOffset) return test.fail("dock scroll")
                    dockView.scrollBy(-1)
                }
                dockView.resetHover()
                prefs.setOption("dockLayout","bar")
                test.step=40
                return
            case 40: {
                const vertical=prefs.dockVertical
                const panel=test.find(dock,"dock-surface")
                if (!panel || panel.radius || (vertical ? panel.height!==plate.height : panel.width!==plate.width))
                    return test.fail("dock did not fill "+prefs.dockSide)
                if ((vertical ? dock.width : dock.height)!==prefs.dockWidth) return test.fail("bar depth")
                if (skin==="yaru" && !Qt.colorEqual(panel.color,Qt.alpha(prefs.darkFor(skin)?"#131313":"#f6f5f4",prefs.barAlpha/100)))
                    return test.fail("Ubuntu dock tint "+panel.color)
                if (prefs.dockStyle==="rail") {
                    const last=test.find(dock,"dock-item-menu")
                    if (!last || !dockView.frame.scrollable) return test.fail("missing launcher or overflow")
                    test.launcherEnd=vertical ? last.y : last.x
                    if (test.launcherEnd<dock.limit-prefs.dockWidth) return test.fail("launcher not at far end")
                    dockView.scrollBy(99)
                }
                test.shot(skin+"-dock-bar")
                break
            }
            case 41: {
                if (prefs.dockStyle==="rail") {
                    const last=test.find(dock,"dock-item-menu")
                    if (!last || (prefs.dockVertical ? last.y : last.x)!==test.launcherEnd ||
                        dockView.frame.after || !dockView.frame.before) return test.fail("launcher scrolled")
                    if (skin==="yaru") {
                        const trash=test.find(dock,"dock-item-pin:trash")
                        if (!trash) return test.fail("missing Ubuntu trash")
                        trash.click()
                        if (controller.last!=="trash") return test.fail("trash target")
                    }
                    last.click()
                    if (controller.last!=="menu") return test.fail("launcher target")
                    controller.last=""
                    dockView.scrollBy(-99)
                }
                prefs.setOption("dockLayout","compact")
                break
            }
            case 42:
                if ((prefs.dockVertical ? dock.height : dock.width)>=dock.limit) return test.fail("compact dock")
                controller.page="notepad"
                test.step=4
                return
            case 4:
                if (!book || book.draft!==prefs.notes[0]) return test.fail("note open")
                book.enter()
                book.editText("Café da manhã\nPão com queijo\nManga e café\n\nLevar o livro para a varanda.")
                if (!book.dirty) return test.fail("dirty")
                break
            case 5: {
                const panel=test.find(book,"notepad-panel")
                if (!panel || panel.x<0 || panel.y<0 || panel.x+panel.width>plate.width+1 || panel.y+panel.height>plate.height+1)
                    return test.fail("clipped page")
                test.shot(skin+"-notas")
                break
            }
            case 6:
                controller.dismiss()
                break
            case 7:
                if (!book?.dirty || editor.visible) return test.fail("draft lost on hide")
                controller.page="notepad"
                book.enter()
                book.requestClose()
                break
            case 8:
                if (book.dialog!=="close") return test.fail("close without confirmation")
                test.click("confirm-save")
                if (!book.saving || !book.dirty || !controller.page || prefs.notes[0].endsWith("varanda."))
                    return test.fail("premature note acknowledgement")
                break
            case 9:
                if (book || controller.page || !prefs.notes[0].endsWith("varanda.")) return test.fail("save + close")
                controller.page="notepad"
                break
            case 10:
                test.click("duplicate")
                break
            case 11:
                if (prefs.notes.length!==4) return test.fail("duplicate")
                test.click("delete")
                test.click("confirm-accept")
                break
            case 12:
                if (prefs.notes.length!==3) return test.fail("confirm delete")
                test.click("undo")
                break
            case 13:
                if (prefs.notes.length!==4) return test.fail("undo delete")
                test.click("close")
                if (controller.page) return test.fail("close")
                if (test.singleSkin && test.index<test.skins.length-1) {
                    tick.stop()
                    console.info("PANELS_OK",skin,"draft, save, duplicate, delete and undo on disk")
                    Qt.quit()
                    return
                }
                prefs.notes=["Café da manhã\nPão com queijo\nManga e café","Receitas\nCuscuz","Lista de leitura\nO avesso da pele"]
                if (++test.index<test.skins.length) {test.step=1;return}
                test.index=0
                prefs.setTune("noteAutosave",true)
                controller.page="notepad"
                break
            case 14:
                book.editText("Uma nota nova")
                break
            case 15:
                if (book.dirty && ++test.retries<25) return
                if (prefs.notes[0]!=="Uma nota nova") return test.fail("autosave")
                prefs.setTune("noteAutosave",false)
                book.editText("Rascunho local")
                prefs.notes=["Atualização externa"].concat(prefs.notes.slice(1))
                break
            case 16:
                if (!book.conflictKind || book.draft!=="Rascunho local") return test.fail("external conflict")
                test.click("conflict-save")
                break
            case 17:
                if (!prefs.notes.includes("Rascunho local") || !prefs.notes.includes("Atualização externa")) return test.fail("resolve conflict")
                test.click("close")
                prefs.setTune("noteAutosave",true)
                if (controller.page) return test.fail("close after conflict")
                if (test.singleSkin) {
                    tick.stop()
                    console.info("PANELS_OK","breeze draft, save, duplicate, delete, undo, autosave and conflict")
                    Qt.quit()
                    return
                }
                test.prepareTasks()
                break
            case 18: {
                const item=test.find(dock,"dock-item-window-second")
                const task=test.find(strip,"strip-item-window-second")
                if (!item || !task || !item.readOnly || !task.readOnly || !item.running || !task.running ||
                        !test.find(dock,"dock-item-window-first")?.activeWindow) return test.fail("Hyprland read-only")
                item.click()
                task.click()
                if (context.calls || controller.last) return test.fail("read-only action")
                context.canFocusWindow=true
                break
            }
            case 19: {
                const item=test.find(dock,"dock-item-window-second")
                const task=test.find(strip,"strip-item-window-first")
                item.click()
                if (context.calls!==1 || context.requested!=="second") return test.fail("dock target")
                context.workspacePending=true
                task.click()
                if (context.calls!==1) return test.fail("pending action")
                context.workspacePending=false
                task.click()
                if (context.calls!==2 || context.requested!=="first") return test.fail("strip target")
                test.shot("dock-hyprland")
                break
            }
            case 20:
                context.generation++
                break
            case 21:
                if (test.find(dock,"dock-item-window-second") || test.find(strip,"strip-item-window-first") ||
                        context.calls!==2 || controller.last) return test.fail("stale targets")
                controller.page="power-menu"
                prefs.controlsTheme="material"
                prefs.setTune("powerHold",500)
                break
            case 22:
                if (realPower.desktop || realPower.busy || realPower.checking || test.find(powerPage,"power-reboot")?.enabled)
                    return test.fail("power while isolated")
                realPower.request("reboot",true)
                if (realPower.busy || realPower.checking) return test.fail("real power job")
                break
            case 23:
                powerPage.item.enter()
                if (test.find(powerPage,"power-hibernate").enabled) return test.fail("unsupported")
                test.shot("material-energia")
                break
            case 24:
                test.find(powerPage,"power-reboot").click()
                if (!powerPage.item.confirming || powerPage.item.accepting || standIn.called) return test.fail("confirmation")
                powerPage.item.press({key:Qt.Key_Return})
                if (powerPage.item.confirming || standIn.called) return test.fail("default was not cancel")
                prefs.controlsTheme="fluent"
                break
            case 25:
                test.find(powerPage,"power-poweroff").click()
                powerPage.item.press({key:Qt.Key_Right})
                powerPage.item.press({key:Qt.Key_Return})
                powerPage.item.release({key:Qt.Key_Return})
                if (standIn.called || !powerPage.item.shortPress) return test.fail("short press")
                test.shot("fluent-desligar")
                break
            case 26:
                powerPage.item.press({key:Qt.Key_Return})
                powerPage.item.release({key:Qt.Key_Return,isAutoRepeat:true})
                if (!powerPage.item.holding) return test.fail("repeat confirms")
                break
            case 27:
                if (powerPage.item.fraction<1) return
                if (standIn.called) return test.fail("no release")
                powerPage.item.release({key:Qt.Key_Return})
                if (standIn.called!=="poweroff-confirmed") return test.fail("invalid confirmation")
                standIn.called=""
                prefs.setTune("powerMenuGrid",false)
                prefs.controlsTheme="apple"
                break
            case 28:
                if (powerPage.item.columns!==1) return test.fail("power list")
                test.shot("apple-energia")
                test.find(powerPage,"power-lock").click()
                if (standIn.called!=="lock-direct") return test.fail("lock route")
                break
            case 29:
                standIn.called=""
                test.find(powerPage,"power-suspend").click()
                standIn.states=({lock:"no-lock",suspend:"no-lock"})
                if (powerPage.item.confirming || standIn.called) return test.fail("stale approval")
                controller.page=""
                prefs.setTune("screenCornersEnabled",true)
                prefs.setTune("frameEnabled",true)
                prefs.setTune("frameColorMode","accent")
                prefs.setTune("frameThickness",9)
                prefs.setTune("frameRounding",42)
                break
            case 30:
                if (!frame.display.frame.visible || !frame.display.corners.visible ||
                        frame.display.color!==colors.accent.toString()) return test.fail("frame geometry "+frame.display.color)
                test.shot("moldura")
                break
            case 31:
                frame.fullscreen=true
                if (frame.display.frame.visible || frame.display.corners.visible) return test.fail("frame over fullscreen")
                prefs.setTune("screenCornersOverFullscreen",true)
                if (!frame.display.corners.visible || frame.display.frame.visible) return test.fail("only corners")
                frame.fullscreen=false
                prefs.setTune("frameOutputs","VO-Other")
                if (frame.display.frame.visible || frame.display.corners.visible) return test.fail("frame monitor")
                prefs.setTune("osdEnabled",true)
                prefs.setTune("osdCaps",true)
                test.retries=0
                break
            case 32:
                // Don't start the keyboard process during the profile write.
                if (prefs.saving) return
                test.keys=true
                if (!keyboard.canSwitch && ++test.retries<18) return
                if (!keyboard.canSwitch || keyboard.current.layout!=="us") return test.fail("keyboard read")
                test.readerPid=keyboard.current.name
                keyboard.access()
                break
            case 33:
                if (keyboard.waiting && ++test.retries<24) return
                if (keyboard.current?.layout!=="br" || test.readerPid!==keyboard.current?.name)
                    return test.fail("keyboard toggle and reuse")
                test.keys=false
                if (keyboard.current!==null || keyboard.canSwitch) return test.fail("keyboard retirement")
                break
            case 34:
                // Keyboard reads need not take longer than a debounced profile write.
                if (prefs.saving) return
                if (prefs.deviceOptions.frameOutputs!=="VO-Other") return test.fail("frame output lost")
                console.info("PANELS_OK",test.singleSkin?"desktop":"5 skins, 4 dock edges, draft, save, duplicate, undo, autosave + conflict",
                    "frame per screen, keyboard reader reuse, power menu and hold, Hyprland targets + guards")
                tick.stop()
                Qt.quit()
            }
            ++test.step
        }
    }
}
