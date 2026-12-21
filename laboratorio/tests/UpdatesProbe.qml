pragma ComponentBehavior: Bound
import QtQuick
import Quickshell

// Synthetic host, production quick controls and updates process. The only
// "updates.py" in this private stage is the deterministic stdin fixture.
ShellRoot {
    id: test
    property int row: 0
    readonly property var skins: ["material","fluent","breeze","yaru","apple"]
    readonly property bool desktopMode: true
    readonly property bool follow: true
    readonly property string activePath: ""
    readonly property string selectedScheme: "tonal-spot"
    readonly property string user: "Sample"
    readonly property var palette: ({primary:"#eab9f3",source_color:"#eab9f3"})
    readonly property var profile: preferences
    readonly property var shellUpdates: ({})
    readonly property var tools: controller
    readonly property var guard: noLock
    readonly property var notices: feedback
    __MODULES__
    function info(key:string):var {return modules.find(item => item.id===key) ?? {name:key,symbol:"tune"}}
    readonly property var compositor: context
    QtObject {id:context;property int generation: 1}
    FontLoader {id:symbols;source:Qt.resolvedUrl("fontes/icons.woff2")}
    FontLoader {id:regular;source:Qt.resolvedUrl("fontes/sans-web.woff2")}
    QtObject {
        id:noLock
        property bool locked:false
        property bool secure:false
        property bool canLock:false
        property string serviceDir:""
        property string problem:""
        property int requests:0
        function start():void { ++requests }
    }
    QtObject {
        id:feedback
        property string title:""
        function feedback(a:string,b:string):void { title=a }
    }
    QtObject {
        id:preferences
        property var setup: ({controlActions:["capture","updates","display"]})
        property string controlsTheme:"material"
        property string settingsSkin:"material"
        property string settingsDensity:"normal"
        property string settingsAccent:"auto"
        property string barTheme:"material"
        property string barEdge:"top"
        property string controlPlace:"auto"
        property bool vertical:false
        property bool dynamicColors:false
        property bool motion:false
        property bool use24Hour:true
        property bool widgetsVisible:true
        property int inset:55
        function millis(n:int):int {return 0}
        function panelInset(edge:string):int {return edge==="top"?55:0}
        function darkFor(skin:string):bool {return true}
    }
    QtObject {
        id:colors
        property string requested: ""
        function showSettings(destination: string): void { requested = destination }
        readonly property var model:test
        property string family:regular.name || "Noto Sans"
        property string symbolFamily:symbols.name || "Noto Sans"
        property color accent:"#eab9f3"
        property color accentText:"#201229"
        property color ink:"#f0ebfa"
        property color base:"#3f253f"
        property color faint:"#ccc3dc"
        property color chip:"#463641"
        property color panelColor:"#241528"
        property int curve:21
        function dynamicAccent(light:bool):color {return accent}
    }
    QtObject {
        id:bar
        readonly property var tools:controller
        readonly property var output:({name:"Test-only"})
        // BAR_OPEN
    }
    QtObject {
        id:controller
        readonly property real retreat:0
        readonly property var controlsPage:({item:panel})
        function triggerOffsetFor() { return {x:0,y:0} }
        function originFor(x,y,w,h,fallback) { return fallback }
        readonly property var prefs:preferences
        readonly property var host:test
        readonly property var theme:colors
        readonly property bool canLogout:false
        readonly property var services:policy
        readonly property var powerMenu: permission
        readonly property var updates: inventory
        property string page: "controls"
        property string controlDetail:""
        property var preferredOutput:null
        property var output:null
        readonly property var utilities:[]
        readonly property bool recording:false
        function open(name:string,pointer:bool):void {page=name}
        // CONTROLS_DISPATCH
        function dismiss():void {page=""}
    }
    PanelServices {id:policy; host:test}
    QtObject {
        id:permission
        property bool desktop: false
        readonly property bool unlocked: desktop && !noLock.locked && !noLock.secure
    }
    UpdateService {id:inventory; tools:controller}
    Window {
        width:1920;height:1080;visible:true
        ToolTipSkin { theme: colors }
        Rectangle {
            id:plate
            anchors.fill:parent;color:"#241628"
            QuickControls {id:panel;anchors.fill:parent;tools:controller}
        }
    }
    function find(node:var,name:string):var {
        if (!node?.visible) return null
        if (node.objectName===name) return node
        for (const c of node.children||[]) {
            const match=find(c,name)
            if (match) return match
        }
        return null
    }
    readonly property string folder: Quickshell.env("ANANTA_SHOTS") || ""
    property bool saving: false
    property int step: 0
    function fail(reason:string):void {
        console.error("PANELS_FAIL",row,step,reason,inventory.error)
        tick.stop()
        Qt.exit(3)
    }
    function shot(name:string):void {
        if (!folder) return
        saving = true
        if (plate.width!==1920 || plate.height!==1080 || !plate.grabToImage(r=>{
            if (!r.saveToFile(folder+"/"+name+".png")) test.fail("save")
            test.saving=false
        })) fail("grab")
    }
    Timer {
        id:tick
        interval:64;running:true;repeat:true
        onTriggered:{
            if (test.saving) return
            if (policy.sink || policy.mic || policy.desktop || panel.device || panel.wifi || panel.wireless)
                return test.fail("unexpected service")
            const en=test.row>=5
            const detail=test.find(panel,"updates-panel")
            const trigger=test.find(panel,"quick-updates")
            const check=test.find(panel,"updates-refresh")
            switch(test.step) {
            case 0:
                if (!trigger?.enabled || trigger.Accessible.name!==(en?"Updates":"Atualizações"))
                    return test.fail("optional footer entry")
                if (test.row%2===0) {
                    controller.page=""
                    bar.open("updates")
                    if (controller.page!=="controls" || controller.controlDetail!=="updates" ||
                        controller.preferredOutput || controller.output?.name!=="Test-only")
                        return test.fail("bar route")
                } else trigger.click()
                break
            case 1:
                if (!detail || detail.available || check || detail.view.state!=="unavailable")
                    return test.fail("unverified session")
                inventory.refresh()
                permission.desktop=true
                break
            case 2:
                if (!check?.enabled || detail.view.state!=="never" ||
                    detail.stateHeadline!==(en?"No check yet":"Nenhuma consulta ainda"))
                    return test.fail("no automatic check")
                if (!detail.focusRing().includes(test.find(panel,"updates-shell")))
                    return test.fail("missing shell shortcut")
                if (test.row === 0 && !colors.requested) {
                    test.find(panel,"updates-shell").click()
                    if (controller.page || colors.requested !== "shellUpdates" || inventory.busy)
                        return test.fail("shell update navigation")
                    controller.page="controls"
                    controller.controlDetail="updates"
                    return
                }
                check.click()
                inventory.refresh()
                if (!inventory.busy) return test.fail("did not start")
                break
            case 3:
                if (inventory.busy) return
                if (!detail || !inventory.checkedAt || detail.view.state!=="ready" ||
                    detail.view.total!==3 || !detail.view.partial || detail.summaryGood ||
                    detail.stateHeadline!==(en?"3 updates found":"3 atualizações encontradas"))
                    return test.fail("partial inventory: "+detail?.view.state+" "+detail?.stateHeadline)
                if (test.row===0 || test.row===9) test.shot("updates-"+(en?"en":"br"))
                break
            case 4: {
                const field=test.find(panel,"updates-search")
                if (!field || !field.Accessible.name) return test.fail("search field")
                field.text="cafe"; field.textEdited()
                if (detail.view.shown!==1) return test.fail("accent-insensitive search")
                field.text="not-in-list"; field.textEdited()
                if (detail.view.state!=="filtered") return test.fail("empty filter")
                detail.clearSearch()
                field.text="stale"; field.textEdited()
                noLock.secure=true
                if (inventory.available || inventory.result || inventory.checkedAt || field.text || detail.query) return test.fail("lock retention")
                noLock.secure=false
                check.click()
                break
            }
            case 5:
                if (inventory.busy) return
                if (detail.view.state!=="failed" || detail.summaryGood || !detail.summaryAlert)
                    return test.fail("failed source shown as clean")
                check.click()
                break
            case 6:
                if (inventory.busy) return
                if (detail.view.state!=="empty" || detail.summaryGood)
                    return test.fail("unsupported manager shown as clean")
                check.click()
                break
            case 7:
                if (inventory.busy) return
                if (detail.view.state!=="clear" || !detail.summaryGood)
                    return test.fail("all-clear")
                ++context.generation
                if (inventory.result || inventory.checkedAt) return test.fail("stale generation")
                if (test.row===9) {
                    check.click()
                    test.step=10
                    return
                }
                if (test.row===0) {
                    check.click()
                    break
                }
                test.step=9
                return
            case 8:
                if (!inventory.busy) return test.fail("missing delayed request")
                controller.dismiss()
                if (inventory.busy || inventory.result || inventory.available) return test.fail("dismissal")
                controller.page="controls"
                break
            case 10:
                if (inventory.busy) return
                if (detail.stateHeadline!=="First 500 updates") return test.fail("cap: "+detail.stateHeadline)
                if (detail.view.shown!==500 || detail.pageCount!==25 ||
                    detail.pageGroups[0].items.length!==20) return test.fail("unbounded list")
                test.find(panel,"updates-next").click()
                if (detail.pageGroups[0].items[0].name!=="atlas-020") return test.fail("page 2")
                test.find(panel,"updates-previous").click()
                if (detail.pageIndex!==0) return test.fail("previous")
                detail.changePage(24)
                if (detail.pageGroups[0].items[19].name!=="atlas-499") return test.fail("last page")
                detail.query="atlas-180"
                if (detail.pageIndex!==0 || detail.pageGroups[0].items.length!==1)
                    return test.fail("filter outside first page")
                check.click()
                break
            case 11:
                if (inventory.busy) return
                if (detail.view.state!=="error" || detail.summaryGood)
                    return test.fail("invalid payload")
                check.click()
                break
            case 12:
                if (inventory.busy) return
                if (detail.view.state!=="failed" || detail.stateHeadline!=="Unverified session")
                    return test.fail("refused at backend")
                ++context.generation
                test.step=9
                return
            case 9: {
                if (inventory.result || inventory.checkedAt || inventory.busy || inventory.error)
                    return test.fail("late reply")
                const e={key:Qt.Key_Escape,accepted:false}
                detail.key(e)
                if (!e.accepted || controller.controlDetail!=="") return test.fail("escape")
                permission.desktop=false
                if (++test.row===10) {
                    stop()
                    console.info("PANELS_OK Updates 5x2 cache-only, retry, lock, dismiss, generation, Esc")
                    Qt.quit();return
                }
                I18n.language=test.row<5?"pt-BR":"en"
                preferences.controlsTheme=test.skins[test.row%5]
                test.step=0
                return
            }
            }
            ++test.step
        }
    }
}
