pragma ComponentBehavior: Bound

import QtQuick
import QtTest
import Quickshell

// Genuine Quickshell core, per-output bar, labels and buttons.
// Only the surrounding host and compositor peer are fixtures.
ShellRoot {
    id:test
    TestEvent { id:events }
    property int round:0
    property string last:""
    property int epoch:0
    property string named:""
    property bool waiting:false
    readonly property var skins:["material","fluent","breeze","yaru","apple"]
    readonly property var outcomes:["unconfirmed","confirmed","confirmed","unconfirmed","stale"]
    readonly property var output:({name:"DP-1",x:0,y:0,width:1920,height:1080,devicePixelRatio:1})
    readonly property var compositor:ctx
    readonly property var guard:g
    readonly property var tools:toolsStub
    readonly property var profile:prefs
    readonly property date now:new Date(2024,10,1,12,15)
    readonly property var locale:Qt.locale("pt_BR")
    readonly property var weather:({})
    readonly property var stats:({})
    QtObject {id:g; property bool locked:false;property bool secure:false}
    QtObject {id:toolsStub;property bool recording:false;property string page:"";property string presented:""}
    QtObject {
        id:prefs
        property string barTheme:"material"
        property string barEdge:"top"
        property var barColors:({ink:"#ffffff",surface:"#241528",dark:true,accent:"#eab9f3"})
        property real edgeOpacity:1
        property bool vertical:false
        property int barHeight:43
        property int barMargin:5
        property int barRadius:14
        property int barAlpha:100
        property int barExtent:53
        property string barStyle:"islands"
        property string spaceStyle:"names"
        property bool barBorder:false
        property bool dynamicColors:false
        property bool motion:false
        property var enabledKeys:["spaces"]
        property var bars:({active:[["spaces"],[],[]]})
        property string deckStyle:"active"
        function millis(n:int):int { return 0 }
        function minutes(t:date):string { return "12:15" }
    }
    QtObject {
        id:colors
        property string family:"Noto Sans"
        property string symbolFamily:"Noto Sans"
        property color accent:"#eab9f3"
        property color accentText:"#201229"
        property color ink:"#f0ebfa"
        property color base:"#3f253f"
        property color secondary:"#ccc3dc"
        property color panelColor:"#241528"
    }
    SessionContext {
        id:ctx
        screens:[test.output]
        onWorkspaceFinished:result=>{
            if (!test.waiting || result!==test.outcomes[test.round]) return test.fail("wrong result "+result)
            console.info("AREA_RESULT",test.round,result)
            test.waiting=false
            test.last=result
        }
    }
    Window {
        width:1920;height:1080;visible:true
        DesktopBar { id:bar;host:test;theme:colors;width:1920;height:53 }
    }
    function button(node:var,key:string):var {
        if (!node?.visible) return null
        if (node.spaceKey===key) return node
        for (const child of node.children || []) {
            const match=button(child,key)
            if (match) return match
        }
        return null
    }
    function fail(reason:string):void {
        console.error("AREA_FAILURE",test.round,reason)
        tick.stop()
        Qt.exit(3)
    }
    Timer {
        id:tick
        interval:50;repeat:true;running:true
        onTriggered:{
            if (test.waiting) return
            const s=ctx.snapshot
            if (test.last) {
                if (test.last==="stale") {
                    if (ctx.identityValid || ctx.workspaceIds.length || ctx.workspacePending ||
                        ctx.switchWorkspace(test.named,test.epoch)!=="stale") return test.fail("retirement")
                    console.info("AREAS_OK")
                    tick.stop()
                    Qt.quit()
                    return
                }
                const expected=test.round===1?"escrita":"1"
                if (!s.spaces.some(w=>w.active && w.name===expected)) return
                test.last=""
                ++test.round
                prefs.barTheme=test.skins[test.round]
                return
            }
            if (!ctx.hyprlandDesktop || s.spaces.length!==2) return
            if (ctx.workspaceIds.length!==2 || !bar.canStep) return test.fail("inactive capability")
            const a=s.spaces.find(w=>w.name==="1"), b=s.spaces.find(w=>w.name==="escrita")
            const key=test.round===2?a.id:b.id
            const item=test.button(bar,key)
            if (!item || item.width<8 || !item.enabled || !item.Accessible.name) return test.fail("button")
            if (!test.round) {
                test.epoch=s.generation
                test.named=b.id
                if (ctx.switchWorkspace("escrita",s.generation)!=="stale" ||
                        ctx.switchWorkspace(b.id,s.generation+1)!=="stale" ||
                        ctx.switchWorkspace(a.id,s.generation)!=="unchanged") return test.fail("identity")
                g.locked=true
                bar.activateSpace(key)
                if (ctx.workspacePending || item.enabled) return test.fail("locked")
                g.locked=false
                toolsStub.recording=true
                bar.activateSpace(key)
                if (ctx.workspacePending || item.enabled) return test.fail("recording")
                toolsStub.recording=false
                gc()
            }
            test.waiting=true
            const ok=test.round===2 ?
                events.mouseWheel(item,item.width/2,item.height/2,Qt.NoButton,Qt.NoModifier,0,120,5) :
                events.mouseClick(item,item.width/2,item.height/2,Qt.LeftButton,Qt.NoModifier,5)
            if (!ok) return test.fail("Qt event lost")
            if (!ctx.workspacePending || ctx.switchWorkspace(key,s.generation)!=="busy")
                return test.fail("pending or duplicate")
        }
    }
}
