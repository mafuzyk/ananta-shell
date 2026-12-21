pragma ComponentBehavior: Bound
import QtQuick
import QtTest
import Quickshell
import "WindowKeys.js" as WindowKeys

// Synthetic host + IPC only. No compositor, screenshots, real keys or desktop.
ShellRoot {
    id: test
    TestEvent { id: input }
    readonly property var guard:g
    readonly property var compositor:ctx
    readonly property var styles:["material","fluent","breeze","yaru","apple"]
    function appIconUrl(id:string):string {return ""}
    function iconUrl(id:string):string {return ""}
    QtObject { id:g;property bool locked:false;property bool secure:false }
    QtObject {
        id:colors
        readonly property var model:test
        property string family:"Noto Sans"
        property string symbolFamily:"Noto Sans"
        property color accent:"#eab9f3"
        property color accentText:"#201229"
        property color ink:"#f0ebfa"
        property color base:"#3f253f"
        property color secondary:"#ccc3dc"
        property color panelColor:"#241528"
    }
    QtObject {
        id:settings
        property string switcherSkin:"material"
        property bool titleOnly:false
        property bool dynamicColors:false
        property bool motion:false
        function millis(n:int):int { return 0 }
        function darkFor(skin:string):bool { return true }
    }
    QtObject {
        id:controller
        readonly property var host:test
        readonly property var portable:picker
        // SWITCH_WINDOW
        readonly property var prefs:settings
        readonly property var theme:colors
        readonly property var preferredOutput:null
        readonly property var previews:null
        readonly property bool previewMode:false
        readonly property real presence:1
        readonly property real retreat:0
        readonly property bool pointerOpen:false
        function triggerOffsetFor() { return {x:0,y:0} }
        function originFor(x,y,w,h,fallback) { return fallback }
        property bool recording:false
        property string page:""
        property string held:""
        property var sequence:[]
        property int current:-1
        function step(delta:int):void {
            const n=sequence.length
            if (n) current=(current+n+delta)%n
        }
        function open(name:string,pointer:bool):void {page=name;keys.forceActiveFocus()}
        function dismiss():void {page="";held="";sequence=[];current=-1;picker.epoch=0}
        function confirm(modifier:string):void {test.request=picker.confirm(modifier)}
    }
    PortableSwitcher { id:picker;tools:controller }
    Timer { id:stale;interval:12000;onTriggered:controller.dismiss() }
    QtObject { id:faux;signal rawEvent(var event) }
    QtObject {
        id:editor
        readonly property var fields:__SHORTCUT_FIELDS__
        readonly property var compositor:faux
        readonly property bool backendAvailable:ctx.hyprlandDesktop
        readonly property bool ready:backendAvailable
        property bool transactionBusy:false
        property var original:({})
        readonly property var custom:({shell_next:"alt-Tab",shell_previous:"alt-shift-Tab"})
        property int reloads:0
        function configurationReloaded():void {
            ++reloads
            original=Object.assign({},custom)
        }
    }
    TestBridge { id:bridge;editor:editor;tools:controller }
    SessionContext {
        id:ctx
        screens:[{name:"DP-1",x:0,y:0,width:1920,height:1080,devicePixelRatio:1}]
        onWindowFinished:result=>{
            if (test.outcome || result!==test.results[test.dispatch])
                return test.fail("result "+result)
            test.outcome=result
            console.info("WINDOW_RESULT",test.dispatch,result)
        }
    }
    Window {
        width:1920;height:1080;visible:true
        Item {
            id:keys
            anchors.fill:parent
            focus:true
            Keys.priority:Keys.BeforeItem
            Keys.onPressed:e=>{e.accepted=true;WindowKeys.pressed(controller,e)}
            Keys.onReleased:e=>WindowKeys.released(controller,e)
            WindowSwitcher { id:material; tools:controller;anchors.fill:parent;visible:settings.switcherSkin==="material" }
            Loader {
                id:alternate
                active:settings.switcherSkin!=="material" && controller.page==="windows"
                anchors.fill:parent
                sourceComponent:Component {SystemSwitcher { tools:controller }}
            }
        }
    }
    property string stage:"single"
    property int waitingTicks:0
    property int skin:0
    property int epoch:0
    property string first:""
    property string second:""
    property string third:""
    property int dispatch:0
    property string outcome:""
    property string request:""
    readonly property var results:["unconfirmed","confirmed","unconfirmed","unconfirmed","unconfirmed"]
    function fail(reason:string):void {
        console.error("WINDOW_FAILURE",stage,skin,dispatch,reason)
        tick.stop()
        Qt.exit(3)
    }
    function card(node:var):var {
        if (!node?.visible) return null
        if (node.modelData?.id && node.selected) return node
        for (const child of node.children || []) {
            const found=card(child)
            if (found) return found
        }
        return null
    }
    function clean():bool {
        return !controller.page && !controller.sequence.length && !controller.held && controller.current===-1 && !picker.epoch
    }
    Timer {
        id:tick
        interval:50;running:true;repeat:true
        onTriggered:{
            const s=ctx.snapshot, rows=s.windows, active=rows.find(w=>w.active)?.id
            const selected=controller.sequence[controller.current]?.id
            switch (test.stage) {
            case "single":
                if (!ctx.hyprlandDesktop || rows.length!==1 || ctx.windowIds.length!==1) return
                console.info("WINDOW_SINGLE")
                test.stage="pair"
                return
            case "pair":
                if (rows.length!==2 || ctx.windowIds.length!==2) return
                console.info("WINDOW_PAIR")
                test.stage="model"
                return
            case "model":
                if (rows.length!==3 || ctx.windowIds.length!==3) {
                    if (++test.waitingTicks>25) test.fail("openwindow "+rows.length+" / "+ctx.windowIds.length)
                    return
                }
                if (!ctx.canFocusWindow || ctx.windowIds.length!==3 || JSON.stringify(s).includes("0x123"))
                    return test.fail("targets "+ctx.windowIds.length)
                test.epoch=ctx.generation
                console.info("WINDOW_MODEL")
                test.stage="verify"
                return
            case "verify":
                if (!active) return
                test.first=active
                test.second=ctx.windowIds[1]
                test.third=ctx.windowIds[2]
                if (ctx.focusWindow("Mesmo título",test.epoch)!=="stale" ||
                        ctx.focusWindow(test.second,test.epoch+1)!=="stale" ||
                        ctx.focusWindow(test.first,test.epoch)!=="unchanged") return test.fail("guards")
                if (bridge.handles()!==0 || bridge.fire("shell_next")) return test.fail("implicit shortcut")
                editor.original=editor.custom
                test.stage="routes"
                return
            case "routes":
                if (bridge.handles()!==2 || !bridge.fire("shell_next") ||
                    controller.page!=="windows" || controller.held!=="alt" || controller.current!==1 ||
                    ctx.windowPending) return test.fail("trigger release is not Alt release")
                input.keyClick(Qt.Key_Escape,Qt.NoModifier,1)
                if (!test.clean()) return test.fail("cancel by Esc")
                editor.original=({})
                test.stage="disabled"
                return
            case "disabled":
                if (bridge.handles()!==0 || bridge.fire("shell_previous")) return test.fail("retained shortcut")
                faux.rawEvent({name:"configreloaded"})
                faux.rawEvent({name:"configreloaded"})
                test.stage="reloaded"
                return
            case "reloaded":
                if (bridge.handles()!==2 || editor.reloads!==2) return test.fail("duplicate handles")
                editor.transactionBusy=true
                bridge.fire("shell_next")
                if (!test.clean()) return test.fail("save in progress")
                editor.transactionBusy=false
                g.locked=true
                bridge.fire("shell_next")
                if (!test.clean()) return test.fail("blocked switch")
                if (picker.begin(1,"alt")) return test.fail("lock")
                g.locked=false
                controller.recording=true
                bridge.fire("shell_previous")
                if (picker.begin(1,"alt") || !test.clean()) return test.fail("recording")
                controller.recording=false
                if (!picker.begin(1,"alt")) return test.fail("open")
                g.secure=true
                if (!test.clean()) return test.fail("sensitive")
                g.secure=false
                test.stage="skin"
                return
            case "skin":
                settings.switcherSkin=test.styles[test.skin]
                settings.titleOnly=test.skin%2===1
                if (!bridge.fire("shell_next") || controller.page!=="windows") return test.fail("start")
                test.stage="card"
                return
            case "card": {
                const view=test.skin?alternate.item:material
                const item=test.card(view)
                if (!item || !item.Accessible.name.includes("· 2") || item.modelData.id!==test.second ||
                        view.target.id!==selected || selected!==test.second) return test.fail("homonyms "+item?.Accessible.name)
                if (picker.confirm("logo")!=="ignored") return test.fail("wrong release")
                input.keyClick(Qt.Key_Backtab,Qt.NoModifier,2)
                if (controller.current!==0) return test.fail("backtab")
                input.keyClick(Qt.Key_Tab,Qt.NoModifier,2)
                if (controller.current!==1) return test.fail("tab")
                input.keyClick(Qt.Key_Escape,Qt.NoModifier,2)
                if (!test.clean() || ctx.windowPending || active!==test.first) return test.fail("cancel")
                if (!bridge.fire("shell_previous") || controller.held!=="alt" ||
                         controller.sequence[controller.current]?.id!==test.third) return test.fail("reverse")
                controller.dismiss()
                if (++test.skin<test.styles.length) test.stage="skin"
                else {
                    console.info("WINDOW_STYLES_OK")
                    settings.switcherSkin="material"
                    test.stage="open"
                }
                return
            }
            case "open":
                if (!bridge.fire("shell_next") || controller.page!=="windows") return test.fail("start action")
                test.stage="dispatch"
                return
            case "dispatch": {
                const expected=test.dispatch<2?test.second:test.dispatch<4?test.first:test.third
                if (selected!==expected) return test.fail("MRU")
                test.request=""
                if (!test.dispatch) {
                    const item=test.card(material)
                    if (!item || !input.mouseClick(item,item.width/2,item.height/2,Qt.LeftButton,Qt.NoModifier,3))
                        return test.fail("click")
                } else if (test.dispatch===1) input.keyRelease(Qt.Key_Alt,Qt.NoModifier,2)
                else input.keyClick(Qt.Key_Return,Qt.NoModifier,2)
                if (test.request!=="pending" || !test.clean() || !ctx.windowPending ||
                    ctx.focusWindow(selected,test.epoch)!=="busy" ||
                    ctx.switchWorkspace(s.spaces[0].id,test.epoch)!=="busy" || picker.begin(1,"alt"))
                    return test.fail("duplicate "+test.request)
                test.stage="result"
                return
            }
            case "result":
                if (!test.outcome || ctx.windowPending) return
                if (test.dispatch===0 && active!==test.first) return test.fail("false focus")
                if (test.dispatch===1 && active!==test.second) return test.fail("missing focus")
                test.outcome=""
                ++test.dispatch
                if (test.dispatch===4) {
                    console.info("WINDOW_RESET")
                    test.stage="reset"
                } else test.stage=test.dispatch===5?"retire":"open"
                return
            case "reset":
                if (active!==test.first) return
                if (!picker.begin(1,"alt") || controller.sequence[controller.current].id!==test.second) return test.fail("MRU after change")
                console.info("WINDOW_CLOSE")
                test.stage="closed"
                return
            case "closed":
                if (rows.length!==2 || !test.clean()) return
                if (ctx.focusWindow(test.second,test.epoch)!=="stale" || ctx.windowPending) return test.fail("closed")
                test.stage="open"
                return
            case "retire":
                if (rows.length!==1 || active!==test.first) return
                if (!picker.begin(0,"enter")) return test.fail("last")
                console.info("WINDOW_WITHDRAW")
                test.stage="withdrawn"
                return
            case "withdrawn":
                if (ctx.identityValid || !test.clean()) return
                if (ctx.canFocusWindow || ctx.windowIds.length || picker.recent.length ||
                    ctx.focusWindow(test.first,test.epoch)!=="stale") return test.fail("revocation")
                bridge.fire("shell_next")
                if (!test.clean() || ctx.windowPending) return test.fail("retired shortcut")
                console.info("WINDOWS_OK")
                tick.stop()
                Qt.quit()
                return
            }
        }
    }
}
