pragma ComponentBehavior: Bound
import QtQuick
import Quickshell

// Only the host contract is faked here. No lock/PAM object is instantiated.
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
    readonly property var tools: controller
    readonly property var guard: noLock
    readonly property var notices: feedback
    function info(key:string):var {return {name:key,symbol:"tune"}}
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
        readonly property var model:test
        property string family:"Noto Sans"
        property string symbolFamily:"Noto Sans"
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
        id:controller
        readonly property real retreat:0
        function triggerOffsetFor() { return {x:0,y:0} }
        function originFor(x,y,w,h,fallback) { return fallback }
        readonly property var prefs:preferences
        readonly property var host:test
        readonly property var theme:colors
        readonly property bool canLogout:false
        readonly property var services:policy
        property string controlDetail:""
        property string last:""
        function action(key:string,pointer:bool):void {last=key}
        function dismiss():void {last="closed"}
    }
    PanelServices {id:policy; host:test}
    Window {
        width:1920;height:1080;visible:true
        QuickControls {id:panel;anchors.fill:parent;tools:controller}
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
    function fail(why:string):void {
        console.error("SERVICE_FAILURE",test.row,why)
        timer.stop()
        Qt.exit(3)
    }
    function checkCompilation():bool {
        for (const file of ["DesktopProfile","ClassicLauncher",
                             "DesktopMenus","LockSettings","LockView","SessionGuard","SettingsBody"]) {
            const component=Qt.createComponent(Qt.resolvedUrl(file+".qml"),Component.PreferSynchronous)
            if (component.status!==Component.Ready) {
                fail(file+": "+component.errorString())
                return false
            }
        }
        return true
    }
    Timer {
        id:timer
        interval:110;repeat:true;running:true
        onTriggered:{
            if (!test.row && !test.checkCompilation()) return
            const en=test.row>=5
            const unavailable=en ? "Unavailable":"Indisponível"
            if (policy.sink || policy.mic || panel.device || panel.wifi || panel.wireless)
                return test.fail("unexpected service")
            for (const kind of ["wifi","bluetooth","output","mic"]) {
                const item=test.find(panel,"quick-"+kind)
                if (!item || item.enabled || !item.Accessible.name || item.Accessible.description!==unavailable ||
                        item.width<8 || item.height<8) return test.fail("service "+kind)
            }
            const button=test.find(panel,"quick-lock")
            if (!button || !button.enabled || button.Accessible.name!==I18n.t("Ver prévia do bloqueio"))
                return test.fail("preview identity")
            controller.last=""
            button.click()
            if (controller.last!=="lock-preview" || noLock.requests) return test.fail("preview route")
            controller.last=""
            noLock.problem=""
            policy.requestLock()
            if (controller.last!=="lock-settings" || noLock.requests || !noLock.problem ||
                    !I18n.t(noLock.problem).includes(en?"did not lock":"não bloqueou"))
                return test.fail("unsupported request became a preview")
            for (const isMic of [false,true]) {
                feedback.title=""
                policy.toggleMute(isMic)
                if (feedback.title!==(isMic?I18n.t("Microfone indisponível"):I18n.t("Áudio indisponível")))
                    return test.fail("audio")
            }
            ++test.row
            if (test.row===10) {
                stop()
                // This final route calls only the inert numeric counter above.
                noLock.canLock=true
                noLock.serviceDir="/nonexistent"
                policy.requestLock()
                if (noLock.requests!==1) return test.fail("managed request lost")
                console.info("SERVICES_OK 5x2")
                Qt.quit()
                return
            }
            I18n.language=test.row<5?"pt-BR":"en"
            preferences.controlsTheme=test.skins[test.row%5]
        }
    }
}
