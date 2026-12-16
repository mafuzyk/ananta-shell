pragma ComponentBehavior: Bound
import QtQuick
import QtTest
import Quickshell

ShellRoot {
    id:test
    readonly property bool follow:true
    readonly property string activePath:""
    readonly property string selectedScheme:"tonal-spot"
    readonly property var palette:({primary:"#eab9f3"})
    readonly property var profile:settings
    readonly property var compositor:ctx
    readonly property var guard:g
    readonly property var notices:({items:[]})
    readonly property var styles:["material","breeze","fluent","apple","yaru"]
    readonly property var kinds:["notices","clipboard","capture","region"]
    readonly property var combos:["Super+Shift+V","Super+V","Print","Super+Shift+S"]
    readonly property var states:["external","interrupted","absent","unknown"]
    readonly property var actions:["notices","clipboard","capture","region"]
    property int sample:0
    property int check:0
    property string stage:"views"
    QtObject {id:g;property bool locked:false;property bool secure:false}
    QtObject {
        id:ctx
        property string role:"attached"
        property bool hyprlandDesktop:true
        property int generation:3
        property var identity:({workspaceStamp:"a".repeat(64)})
    }
    QtObject {
        id:settings
        property string controlsTheme:"material"
        property string notificationSkin:controlsTheme
        property string notificationPlace:"auto"
        property string settingsSkin:"material"
        property string settingsDensity:"normal"
        property bool dynamicColors:false
        property bool motion:false
        function panelInset(edge:string):int {return 0}
        function millis(n:int):int {return 0}
        function darkFor(id:string):bool {return true}
    }
    QtObject {
        id:editor
        property bool hyprland:true
        property bool backendAvailable:true
        property bool ready:true
        property bool failure:false
        property var serviceKeys:({clipboard:"occupied",notices:"occupied",capture:"uncertain",region:"unseen"})
    }
    QtObject {
        id:colors
        readonly property var nativeEditor:editor
        readonly property var model:test
        property string family:"Noto Sans"
        property string symbolFamily:"Noto Sans"
        property color accent:"#eab9f3"
        property color accentText:"#201229"
        property color ink:"#f0ebfa"
        property color base:"#3f253f"
        property color faint:"#ccc3dc"
        property color cardColor:"#423543"
        property color panelColor:"#241528"
        property int curve:22
        function dynamicAccent(light:bool):color {return accent}
    }
    QtObject {
        id:controller
        readonly property var host:test
        readonly property var theme:colors
        readonly property var prefs:settings
        property bool recording:false
        property string page:"notices"
        readonly property string presented:page
        readonly property string contentPage:presented
        property int shortcuts:0
        function action(key:string,pointer:bool):void {
            if (key!=="keys") return test.fail("external action")
            ++shortcuts
        }
        function dismiss():void {page=""}
    }
    TestEvent {id:input}
    Window {
        width:1920;height:1080;visible:true
        Item {
            anchors.fill:parent;focus:true
            Keys.priority:Keys.BeforeItem
            Keys.onPressed:e=>{e.accepted=true;panel.key(e)}
            ServicePanel {id:panel;tools:controller;anchors.fill:parent}
        }
    }
    function find(node:var,name:string):var {
        if (node?.objectName===name) return node
        for (let n of node?.children || []) {
            const match=find(n,name)
            if (match) return match
        }
        return null
    }
    function fail(why:string):void {
        console.error("PROVIDER_FAILURE",stage,sample,check,why)
        timer.stop()
        Qt.exit(3)
    }
    Timer {
        id:timer
        interval:28;running:true;repeat:true
        onTriggered:{
            const ask=test.find(panel,"service-check")
            const close=test.find(panel,"service-close")
            const keys=test.find(panel,"service-keys")
            const shortcut=test.find(panel,"service-key")
            const status=test.find(panel,"service-owner")
            switch (test.stage) {
            case "views":
                if (test.sample>=40) {
                    panel.inspect()
                    if (panel.result!=="idle") return test.fail("personal probe")
                    editor.failure=true
                    if (keys.visible || panel.keyState!=="uncertain") return test.fail("old key")
                    editor.failure=false
                    ctx.role="lab"
                    test.stage="ask"
                    return
                }
                I18n.language=test.sample%2?"en":"pt-BR"
                settings.controlsTheme=test.styles[Math.floor(test.sample/8)]
                controller.page=test.kinds[Math.floor(test.sample/2)%4]
                test.stage="visible"
                return
            case "visible": {
                const k=Math.floor(test.sample/2)%4
                if (ask.visible || !keys.visible || panel.result!=="idle" || panel.shortcut!==test.combos[k] ||
                    !shortcut.text.includes(test.combos[k]) || status.text!==(test.sample%2?
                    "External service not confirmed.":"Serviço externo não confirmado.")) return test.fail("state")
                for (let field of ["service-title","service-detail","service-owner","service-key"]) {
                    const item=test.find(panel,field)
                    if (!item.visible || item.truncated || item.Accessible.name!==item.text ||
                        item.text.includes("Jay") || item.text.includes("grim")) return test.fail(field)
                }
                if (panel.keyState!==["occupied","occupied","uncertain","unseen"][k]) return test.fail("bindings")
                panel.enter()
                if (!close.activeFocus) return test.fail("default")
                input.keyClick(Qt.Key_Tab,Qt.NoModifier,1)
                if (!keys.activeFocus || !keys.Accessible.name || keys.width<40) return test.fail("tab")
                input.keyClick(Qt.Key_Return,Qt.NoModifier,1)
                if (controller.shortcuts!==test.sample+1) return test.fail("keyboard")
                test.sample++
                test.stage="views"
                return
            }
            case "ask":
                if (test.check>=16) {
                    controller.page="clipboard"
                    g.locked=true
                    panel.inspect()
                    if (ask.visible || panel.result!=="idle") return test.fail("lock")
                    g.locked=false
                    panel.inspect()
                    if (panel.result!=="busy") return test.fail("probe start")
                    ctx.hyprlandDesktop=false
                    if (panel.result!=="idle" || ask.visible || keys.visible) return test.fail("revocation")
                    input.keyClick(Qt.Key_Escape,Qt.NoModifier,1)
                    if (controller.page) return test.fail("esc")
                    test.stage="finish"
                    return
                }
                controller.page=test.actions[Math.floor(test.check/4)]
                I18n.language=test.check%2===0?"en":"pt-BR"
                if (!ask.visible || !ask.enabled) return test.fail("unavailable button")
                ask.click()
                panel.inspect()
                if (panel.result!=="busy") return test.fail("no request")
                test.stage="answer"
                return
            case "answer":
                if (panel.result==="busy") return
                if (panel.result!==test.states[test.check%4] || status.truncated ||
                        (test.check===8 && !status.text.includes("not been tested"))) return test.fail("answer "+panel.result)
                if (test.check===7) {
                    ++ctx.generation
                    if (panel.result!=="idle" || !ask.visible) return test.fail("changed generation")
                }
                if (test.check===11) {
                    ctx.identity=({workspaceStamp:"b".repeat(64)})
                    if (panel.result!=="idle" || !ask.visible) return test.fail("changed identity")
                    ctx.identity=({workspaceStamp:"a".repeat(64)})
                }
                ++test.check
                test.stage="ask"
                return
            case "finish":
                if (panel.result!=="idle") return test.fail("late reply")
                console.info("PROVIDERS_OK")
                timer.stop()
                Qt.quit()
            }
        }
    }
}
