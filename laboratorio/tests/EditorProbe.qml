pragma ComponentBehavior: Bound
import QtQuick
import QtTest
import Quickshell
import "WindowProbe.js" as WindowProbe

ShellRoot {
    id:test
    __MODULES__
    readonly property var profile:prefs
    readonly property var shellUpdates: ({available:false, busy:false, info:null})
    readonly property bool launcherTest: Quickshell.env("ANANTA_LAUNCHER_TEST") === "1"
    property string actionName: ""
    property string activatedResult: ""
    readonly property var tools:({page:"",recording:false,action:key=>{test.actionName=key},
        previewMode:false,previewCapable:false})
    readonly property var distro:({name:"Linux",backgrounds:"",icon:""})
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
    readonly property string avatar:""
    readonly property string user:"Ananta"
    readonly property var guard:({locked:false,secure:false})
    readonly property bool session:false
    readonly property bool desktopMode:true
    readonly property bool folderDialog:false
    property bool expanded:true
    property bool follow:true
    readonly property var palette:preview.colors
    Matugen {id:preview;follow:false}
    readonly property date now:new Date(2026,11,13,20,15,41)
    function saveSoon():void {prefs.save()}
    function iconUrl(icon:string):string {return ""}
    function appIconUrl(id:string):string {return ""}
    function fileUrl(path:string):string {return path ? "file://"+path : ""}
    function info(key:string):var {return modules.find(m=>m.id===key) || prefs.builtin.find(m=>m.id===key) || null}
    DesktopProfile {id:prefs;host:test}
    FontLoader {id:symbols;source:Qt.resolvedUrl("fontes/icons.woff2")}
    QtObject {
        id:colors
        readonly property var model:test
        readonly property string symbolFamily:symbols.name
        readonly property color base:"#292558"
        readonly property string family:"Noto Sans"
        readonly property color accent:"#c1bfff"
        readonly property color accentText:"#232258"
        readonly property color secondary:"#d1c9e9"
        readonly property color tertiary:"#ffbfe0"
        readonly property var colors:({surface:"#16151e"})
        readonly property color ink:"#f0ebfa"
        readonly property color faint:"#c5c3da"
        readonly property color chip:"#393952"
        readonly property int curve:36
        readonly property bool animate:false
        function dynamicAccent(light:bool):color {return light?"#493b96":"#c1bfff"}
        readonly property bool jayPage:false
        readonly property bool compositorPage:false
        readonly property bool portablePage:false
        readonly property string portableBackend:""
        readonly property bool hasHyprland:false
        readonly property var nativeEditor:null
        property string page:"modules"
        function studio(target:string):void {test.fail("wrong theme "+target)}
    }
    readonly property var skins:["fluent","breeze","apple","yaru"]
    readonly property int index:Number(Quickshell.env("ANANTA_PROBE_INDEX") || "0")
    property int step:0
    property bool saving:false
    readonly property string folder: Quickshell.env("ANANTA_SHOTS") || ""
    readonly property string skin:index<skins.length?skins[index]:"material"
    readonly property var settings:settingsLoader.item
    Window {
        id:surface
        visible:true;width:1260;height:800
        Rectangle {
            id:plate;anchors.fill:parent;color:"#796c99"
            Loader {
                id:settingsLoader
                active:test.index<test.skins.length
                visible:!material.active
                anchors.fill:parent
                sourceComponent:SettingsWindow {
                    anchors.fill:parent
                    theme:colors
                    jay:({backendAvailable:false,groups:[]})
                }
            }
            Loader {
                id:material
                active:false
                anchors.centerIn:parent
                width:946;height:476
                sourceComponent:BarSettings {theme:colors;prefs:test.profile}
            }
            Loader {
                id:looks
                active:false
                anchors.centerIn:parent
                width:946;height:476
                sourceComponent:LookSettings {theme:colors;prefs:test.profile}
            }
            Loader {
                id:menuEditor
                active:false
                anchors.centerIn:parent
                width:946;height:476
                sourceComponent:MenuSettings {theme:colors;prefs:test.profile}
            }
            Loader {
                id:radial
                active:false
                anchors.fill:parent
                sourceComponent:Launcher {
                    id: menu
                    Keys.onPressed: event => { menu.press(event); event.accepted=true }
                    tools:({prefs:test.profile,theme:colors,retreat:0,error:"",action:test.tools.action,
                        pointerOpen:false,triggerOffsetFor:()=>({x:0,y:0}),
                            finder:{
                                search:query=>query.length>1 ? [] :
                                    Array.from({length:18},(_,i)=>({id:"app:"+(i+1),name:"Item "+(i+1)})),
                                activate:choice=>test.activatedResult=choice.id
                            }})
                }
            }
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
    function target(name:string):var {
        const control=find(settings,name)
        if (!control) fail("missing "+name)
        return control
    }
    function shot(name:string):void {
        if (!folder) return
        saving=true
        const file=folder+"/"+name+"-"+skin+".png"
        if (!plate.grabToImage(r=>{
                if (!r.saveToFile(file)) test.fail("save")
                test.saving=false
                Qt.callLater(gc)
            })) fail("grab")
    }
    function fail(why:string):void {console.error("PANELS_FAIL",skin,step,why);Qt.exit(3)}
    TestEvent {id:events}
    function checkPaging():bool {
        const menu=radial.item
        menu.forceActiveFocus()
        for (const [key,expected] of [
                [Qt.Key_A,1],[Qt.Key_PageDown,9],[Qt.Key_Return,9],
                [Qt.Key_Down,10],[Qt.Key_Up,9],[Qt.Key_Up,8],[Qt.Key_Tab,9],
                [Qt.Key_Tab,10],[Qt.Key_PageDown,17],[Qt.Key_Down,18],
                [Qt.Key_PageUp,9],[Qt.Key_A,0],[Qt.Key_Return,0]]) {
            if (!events.keyClick(key,Qt.NoModifier,5) || !menu.searchMode) return false
            if (expected ? menu.choices[menu.selected]?.id!=="app:"+expected :
                    menu.selected!==-1 || menu.choices.length) return false
        }
        menu.reset()
        if (activatedResult!=="app:9") return false
        console.info("PANELS_OK","radial keyboard with 18 results, page boundaries, Enter and empty search")
        return true
    }
    function checkLauncher():void {
        const materialSkin = test.skin === "material"
        const panel = materialSkin ? menuEditor : settings
        switch (step) {
        case 0:
            prefs.reduceMotion = true
            prefs.settingsTheme = skin
            prefs.settingsTone = ["fluent","apple"].includes(skin) ? "light" : "dark"
            prefs.launcherMode = "radial"
            prefs.showHints = true
            if (materialSkin) radial.active = true
            else settings.go("menu", "")
            break
        case 1:
            if (materialSkin) {
                const hint = find(radial,"radial-hint")
                if (!hint || Math.abs(hint.x + hint.width/2 - radial.width/2) > 1) return fail("hint position")
                shot("radial")
            } else {
                const issue = WindowProbe.exercise(events,settings,"settings-title-drag",510,15)
                if (issue) return fail("window "+issue)
                console.info("PANELS_OK",skin,"drag, maximize, restore and drag from maximized")
            }
            break
        case 2:
            if (materialSkin) {
                prefs.showHints = false
                if (find(radial,"radial-hint")) return fail("hidden hint")
                prefs.showHints = true
                if (!checkPaging()) return fail("radial keyboard paging")
                radial.item.press({key:Qt.Key_Comma,modifiers:Qt.ControlModifier,isAutoRepeat:true})
                if (actionName) return fail("repeated shortcut")
                radial.item.press({key:Qt.Key_Comma,modifiers:Qt.ControlModifier,isAutoRepeat:false})
                if (actionName !== "customize" || radial.item.query) return fail("customize route")
                radial.active = false
                menuEditor.active = true
            }
            break
        case 3: {
            const tab = find(panel,"launcher-personalization")
            if (!tab?.active || tab.width < 126) return fail("personalization tab")
            tab.forceActiveFocus(Qt.TabFocusReason)
            shot("launcher")
            break
        }
        case 4:
            if (!events.keyClick(Qt.Key_Right, Qt.NoModifier, 5)) return fail("right")
            break
        case 5: {
            const tab = find(panel,"launcher-favorites")
            if (!tab?.active || !tab.activeFocus || (materialSkin ? !menuEditor.item.choosing : !find(panel,"settings-favorites")))
                return fail("favorites tab")
            shot("launcher-favorites")
            break
        }
        case 6: {
            const tab = find(panel,"launcher-personalization")
            if (!events.mouseClick(tab,tab.width/2,tab.height/2,Qt.LeftButton,Qt.NoModifier,5)) return fail("switch back")
            break
        }
        default:
            if (prefs.saving) return
            if (!find(panel,"launcher-personalization")?.active || prefs.slots.join() !== prefs.initial.join())
                return fail("changed favorites or lost page")
            tick.stop()
            console.info("PANELS_OK",skin,"launcher customization, keyboard, favorites and return")
            Qt.quit()
            return
        }
        ++step
    }
    Timer {
        id:tick;interval:124;repeat:true;running:true
        onTriggered:{
            if(!prefs.ready || test.saving) return
            if(prefs.error) return test.fail(prefs.error)
            if (test.launcherTest) return test.checkLauncher()
            if (test.index>=test.skins.length) {
                switch(test.step) {
                case 0:
                    prefs.reduceMotion=true
                    prefs.barVisible=true
                    prefs.barTheme="material"
                    material.active=true
                    break
                case 1: {
                    const tab=test.find(material,"bar-tab-1")
                    if (!tab) return test.fail("shape tab")
                    tab.click()
                    break
                }
                case 2: {
                    for (const [key,target] of [["barScreenGap",4],["barWindowGap",19]]) {
                        const s=test.find(material,"bar-slider-"+key)
                        if (!s?.enabled || !s.handle || s.availableWidth<64) return test.fail("material "+key)
                        const x=s.leftPadding+s.handle.width/2+(s.availableWidth-s.handle.width)*(target-s.from)/(s.to-s.from)
                        events.mouseClick(s,x,s.height/2,Qt.LeftButton,Qt.NoModifier,5)
                    }
                    break
                }
                case 3: {
                    if (prefs.barScreenGap!==4 || prefs.barWindowGap!==19 || prefs.barHeight!==42 ||
                            prefs.barDepth!==46 || prefs.barReservation!==65) return test.fail("material geometry")
                    test.shot("material-gaps")
                    prefs.setTune("barHide",true)
                    break
                }
                case 4: {
                    if (test.find(material,"bar-slider-barWindowGap").enabled ||
                            !test.find(material,"bar-slider-barScreenGap").enabled || prefs.barReservation!==0)
                        return test.fail("material auto-hide")
                    prefs.setTune("barHide",false)
                    const toggle=test.find(material,"bar-concave")
                    if (!toggle) return test.fail("missing bar shape")
                    toggle.click()
                    break
                }
                case 5: {
                    if (prefs.barStyle!=="concave" || prefs.barScreenGap || prefs.barWindowGap!==19)
                        return test.fail("concave spacing")
                    test.shot("bar-concave")
                    break
                }
                case 6: {
                    test.find(material,"bar-concave").click()
                    if (prefs.barStyle==="concave" || prefs.barScreenGap!==4) return test.fail("restore shape")
                    material.active=false
                    looks.active=true
                    break
                }
                case 7: {
                    const layout=test.find(looks,"look-layout")
                    if (!layout) return test.fail("layout mode")
                    layout.click()
                    if (prefs.includeBackdrop) return test.fail("layout still includes wallpaper")
                    break
                }
                case 8: {
                    test.shot("preset-modes")
                    break
                }
                case 9: {
                    prefs.styleNotice="O papel de parede deste estilo não está disponível."
                    const full=test.find(looks,"look-full")
                    if (!full) return test.fail("missing full mode after error")
                    full.click()
                    if (!prefs.includeBackdrop) return test.fail("full mode ignored")
                    looks.item.section=5
                    break
                }
                case 10: {
                    test.find(looks,"look-dockLayout-bar").click()
                    if (prefs.dockLayout!=="bar") return test.fail("editor dock length")
                    test.find(looks,"look-dockLayout-compact").click()
                    if (prefs.dockLayout!=="compact") return test.fail("compact dock")
                    break
                }
                default:
                    if(prefs.saving) return
                    tick.stop()
                    console.info("PANELS_OK","Material clicks, auto-hide, concave corners and preset modes")
                    Qt.quit()
                    return
                }
                ++test.step
                return
            }
            switch(test.step) {
            case 0:
                prefs.reduceMotion=true
                prefs.settingsTheme=test.skin
                prefs.settingsTone=["fluent","apple"].includes(test.skin)?"light":"dark"
                prefs.deckStyle=0
                prefs.barEdge=test.skin==="apple"?"left":"top"
                settings.go("modules","")
                break
            case 1: {
                const editor=test.target("settings-modules")
                if(!editor) return
                editor.restore()
                break
            }
            case 2: {
                const token=test.target("module-token-menu")
                const group=test.target("module-strip-0")
                if (!token || !group) return
                events.mousePress(token,token.width/2,token.height/2,Qt.LeftButton,Qt.NoModifier,10)
                events.mouseMove(token,2,2,24,Qt.LeftButton,Qt.NoModifier)
                events.mouseMove(group,150,28,24,Qt.LeftButton,Qt.NoModifier)
                events.mouseMove(group,124,26,24,Qt.LeftButton,Qt.NoModifier)
                events.mouseRelease(group,124,26,Qt.LeftButton,Qt.NoModifier,10)
                break
            }
            case 3:
                if (!prefs.bars[0][0].includes("menu")) return test.fail("drag "+JSON.stringify(prefs.bars[0]))
                test.shot("modules")
                break
            case 4:
                settings.go("favorites","")
                break
            case 5: {
                const favorites=test.target("settings-favorites")
                if(!favorites) return
                favorites.setCount(6)
                favorites.openPicker(1)
                break
            }
            case 6: {
                const field=test.target("favorites-search")
                if (!field) return
                field.text="gravar tela"
                break
            }
            case 7: {
                const favorites=test.target("settings-favorites")
                if (!favorites || !favorites.candidates.some(c=>c.id==="record-screen")) return test.fail("search")
                test.shot("favorites")
                break
            }
            case 8:
                test.target("settings-favorites").assign("record-screen")
                if (prefs.slots[1]!=="record-screen" || prefs.count!==6) return test.fail("slot")
                settings.go("launcherIcon","")
                break
            case 9:{
                const logo=test.target("icon-option-windows")
                if (!logo) return
                logo.click()
                if (prefs.launcherIcon!=="windows") return test.fail("logo")
                test.shot("icon")
                break
            }
            case 10:
                settings.travel(true)
                if (settings.current!=="favorites") return test.fail("back")
                settings.go("bar","barScreenGap")
                break
            case 11: {
                const outer=test.target("settings-slider-barScreenGap")
                const inner=test.target("settings-slider-barWindowGap")
                if (!outer?.enabled || !inner?.enabled) return test.fail("gap controls")
                outer.value=2+test.index
                outer.moved()
                inner.value=18+test.index
                inner.moved()
                if (prefs.barScreenGap!==2+test.index || prefs.barWindowGap!==18+test.index)
                    return test.fail("independent gaps")
                prefs.reserveSpace=false
                if (inner.enabled || !outer.enabled) return test.fail("overlay gap controls")
                prefs.reserveSpace=true
                const length=test.target("settings-choice-dockLayout")
                if (!length) return test.fail("missing dock length")
                length.activated(1)
                if (prefs.dockLayout!=="bar") return test.fail("dock length")
                length.activated(0)
                if (prefs.dockLayout!=="compact") return test.fail("reset dock length")
                test.shot("bar-gaps")
                break
            }
            case 12:
                settings.go("shellUpdates","")
                break
            case 13:
                if (!test.find(settings,"shell-updates") || test.find(settings,"shell-update-check"))
                    return test.fail("update page in nested editor")
                settings.travel(true)
                if (settings.current!=="bar") return test.fail("back from updates")
                settings.go("looks","")
                break
            case 14:
            case 15: {
                const mode=test.target("settings-choice-includeBackdrop")
                if (!mode) return
                const full=test.step===15
                mode.activated(full?0:1)
                if (prefs.includeBackdrop!==full) return test.fail("preset image mode")
                break
            }
            default:
                if (prefs.saving) return
                tick.stop()
                console.info("PANELS_OK", test.skin, "drag, 6 favorites, search, icon, back, bar gaps, shell updates, preset modes")
                Qt.quit()
                return
            }
            ++test.step
        }
    }
}

