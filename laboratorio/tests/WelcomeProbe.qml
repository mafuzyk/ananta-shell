pragma ComponentBehavior: Bound
import QtQuick
import Quickshell

// Real welcome chips, fake read-only editor. No desktop or profile writes.
ShellRoot {
    id:fixture
    property int stage:0
    property string backend:"jay"
    readonly property var compositor:({canUseJay:backend==="jay",hyprlandDesktop:backend==="hyprland"})
    readonly property var profiles:({writing:false})
    readonly property var profile:({launcherIcon:"auto",launcherIconTint:true,launcherIconPath:"",barTheme:"material"})
    readonly property var locale:I18n.locale
    function appIconUrl(name:string):string {return ""}
    readonly property date now:new Date(2024,10,1,12,15)
    property int saves:0
    function info(key:string):var { return {name:key,symbol:"apps"} }
    QtObject {
        id:controller
        readonly property var host:fixture
        readonly property var theme:colors
        readonly property var prefs:options
        property bool waitingFrame:false
        property bool recording:false
        property string page:"welcome"
        function focusOverlay():void {}
        function dismiss():void { page="" }
    }
    QtObject {
        id:options
        property bool ready:true
        property bool conflicted:false
        property bool dynamicColors:false
        property bool motion:false
        property bool reduceMotion:true
        property bool welcomeSeen:false
        property var initialBars:[[[],[],[]]]
        property var systemLooks:[]
        function minutes(d:date):string { return "12:15" }
        function millis(n:int):int { return 0 }
        function save():void { ++fixture.saves }
    }
    QtObject {
        id:colors
        property string family:"Noto Sans"
        property string symbolFamily:"Noto Sans"
        property color accent:"#ffb6cb"
        property var nativeEditor:editor
        function settings():var { return staleJay }
    }
    QtObject {
        id:staleJay
        readonly property bool ready:false
        readonly property var original:({shell_next:"old-key"})
    }
    QtObject {
        id:editor
        property bool hyprland:false
        property bool loading:false
        property bool failure:false
        property bool backendAvailable:true
        readonly property bool ready:backendAvailable && !loading
        readonly property var fields:hyprland?__HYPR_FIELDS__:__JAY_FIELDS__
        readonly property var values:({shell_launcher:"unsaved"})
        readonly property var original:hyprland ?
            ({shell_launcher:"",shell_wallpaper:"logo-c",shell_dashboard:"",shell_next:I18n.code==="en"?"alt-Tab":""}):
            ({shell_launcher:"",shell_wallpaper:"",shell_dashboard:"",shell_next:"alt-Tab"})
        function keyLabel(value:string):string {
            return value==="logo-c"?"Super + C":value==="alt-Tab"?"Alt + Tab":"unexpected"
        }
    }
    function find(node:var,key:string):var {
        if (!node || !node.visible) return null
        if (node.objectName===key) return node
        for (const sub of node.children || []) {
            const match=find(sub,key)
            if (match) return match
        }
        return null
    }
    Window {
        width:1920;height:1080;visible:true
        Loader {id:scene;anchors.fill:parent;sourceComponent:WelcomeScene{tools:controller}}
    }
    function check(expect:var):bool {
        for (let i=0;i<4;++i) {
            const chip=find(scene.item,"intro-action-"+i)
            if (!chip || chip.badge!==expect[i] || !chip.Accessible.name.endsWith(expect[i])) {
                console.error("INTRO_FAILURE",stage,i,chip?.badge,expect[i])
                return false
            }
        }
        return true
    }
    Timer {
        id:tick
        interval:65;repeat:true;running:true
        onTriggered:{
            const en=I18n.code==="en"
            const none=en?"No shortcut":"Sem atalho", missing=en?"Unavailable":"Indisponível"
            const loading=en?"Loading…":"Carregando…"
            const off=[missing,missing,missing,missing]
            switch (fixture.stage%8) {
            case 0:
                if (scene.item?.step!==0 || !scene.item.rise) return
                scene.item.step=2
                break
            case 1:
                if (!fixture.check([none,none,none,"Alt + Tab"])) return Qt.exit(2)
                scene.item.leave(false,false)
                if (!options.welcomeSeen || fixture.saves!==1) return Qt.exit(3)
                scene.active=false
                break
            case 2:
                fixture.backend="hyprland"
                controller.page="welcome"
                editor.loading=true
                editor.hyprland=true
                scene.active=true
                scene.item.step=2
                break
            case 3:
                if (!fixture.check([loading,loading,loading,loading])) return Qt.exit(4)
                editor.loading=false
                break
            case 4:
                if (!fixture.check([none,none,"Super + C",en?"Alt + Tab":none])) return Qt.exit(5)
                editor.failure=true
                break
            case 5:
                if (!fixture.check(off)) return Qt.exit(6)
                editor.failure=false
                fixture.backend="none"
                break
            case 6:
                if (!fixture.check(off)) return Qt.exit(7)
                fixture.backend="hyprland"
                editor.hyprland=false
                break
            case 7:
                if (!fixture.check(off)) return Qt.exit(8)
                if (en) {
                    console.info("INTRO_OK")
                    tick.stop()
                    return Qt.quit()
                }
                I18n.language="en"
                fixture.backend="jay"
                scene.active=false
                scene.active=true
                break
            }
            ++fixture.stage
        }
    }
}
