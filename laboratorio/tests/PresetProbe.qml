pragma ComponentBehavior: Bound
import QtQuick
import Quickshell

ShellRoot {
    id: test
    readonly property var profile: prefs
    readonly property var modules: []
    readonly property var distro: ({ backgrounds:"" })
    readonly property var guard: ({ locked:false, secure:false })
    readonly property bool desktopMode: false
    readonly property bool dailyRequested: false
    readonly property bool expanded: true
    readonly property var tools: ({ page:"", recording:false })
    readonly property string assets: Quickshell.shellPath("paisagem")
    readonly property int wallpaperWidth: 320
    readonly property string defaultAvatar: ""
    readonly property string initialPath: ""
    readonly property string landscapePath: ""
    readonly property string lorePath: ""
    readonly property string nordPath: ""
    readonly property string distroPath: ""
    property string activePath: ""
    property string selectedScheme: "tonal-spot"
    readonly property var schemes: [{value:"tonal-spot"}]
    property bool follow: false
    property bool paletteOled: false
    readonly property var palette: colors.colors
    readonly property date now: new Date(2026,11,16,10)
    function fileUrl(path:string):string {return path ? "file://" + path.split("/").map(s => encodeURIComponent(s)).join("/") : ""}
    function localPath(url:string):string {return url.startsWith("file:///") ? decodeURIComponent(url.slice(7)) : ""}
    function holdPalette(value:var):void {follow=false; colors.colors=value}
    function useDecodedWallpaper(path:string, value:var, tone:string):void {activePath=path}
    function select(path:string):void {activePath=path}
    Matugen { id:colors; follow:false }
    DesktopProfile { id:prefs; host:test }
    Window {
        visible:true; width:320; height:180
        WallpaperSurface { id:paper; host:test; anchors.fill:parent }
    }
    readonly property int scenario:Number(Quickshell.env("ANANTA_PROBE_INDEX"))
    property int step:0
    property int waiting:0
    function fail(msg:string):void {
        console.error("PANELS_FAIL preset",scenario,step,msg,"look",prefs.lookId,"active",activePath,"shown",paper.shown,"status",prefs.styleNotice,"downloading",prefs.downloading)
        tick.stop()
        Qt.exit(3)
    }
    function same(key:string,name:string):bool {
        const path=Quickshell.shellPath(name+" #1.svg")
        return prefs.lookId===key && activePath===path && localPath(paper.shown.toString())===path &&
            paper.progress===1 && !prefs.saving && !prefs.preparing && !prefs.downloading
    }
    Timer {
        id: tick
        repeat:true; running:true; interval:40
        onTriggered:{
            if (++test.waiting>100) return test.fail("timeout")
            if (!prefs.ready || prefs.webLooks.length!==2) return
            if (prefs.error) return test.fail(prefs.error)
            if (test.step===0) {
                prefs.dynamicColors=false
                if([0,4].includes(test.scenario)) {
                    prefs.useLook("web:one")
                    prefs.useLook("web:two")
                } else if(test.scenario===1) {
                    prefs.useLook("system:plasma")
                    prefs.useLook("system:windows")
                } else if(test.scenario===2) {
                    prefs.refreshLooks()
                    prefs.useLook("system:windows")
                } else {
                    prefs.refreshLooks()
                    prefs.useLook("web:two")
                }
            } else if(test.step===1) {
                if(!test.same([0,3,4].includes(test.scenario)?"web:two":"system:windows","Blue")) return
                if(test.scenario!==0) {
                    console.info("PANELS_OK preset",test.scenario,"after refresh or download",prefs.lookId)
                    stop()
                    Qt.quit()
                    return
                }
                if(!prefs.avatarPath.endsWith("Green #1.svg") || !prefs.portraitPath.endsWith("Red #1.svg"))
                    return test.fail("missing preset images")
                prefs.setOption("includeBackdrop",false)
                prefs.useLook("system:macos")
            } else if(test.step===2) {
                if(!test.same("system:macos","Blue")) return
                if(!prefs.avatarPath || !prefs.portraitPath) return test.fail("layout replaced images")
                prefs.setOption("includeBackdrop",true)
                prefs.useLook("system:macos")
            } else if(test.step===3) {
                if(!test.same("system:macos","Green")) return
                if(prefs.avatarPath || prefs.portraitPath) return test.fail("inherited gallery art")
                prefs.avatarPath=Quickshell.shellPath("Personal #1.svg")
                prefs.useLook("system:windows")
            } else if(test.step===4) {
                if(!test.same("system:windows","Blue")) return
                if(!prefs.avatarPath.endsWith("Personal #1.svg")) return test.fail("lost personal image")
                prefs.useLook("system:plasma")
                prefs.useLook("system:macos")
            } else if(test.step===5) {
                if(!test.same("system:macos","Green")) return
                prefs.undoLook()
            } else if(test.step===6) {
                if(!test.same("system:windows","Blue")) return
                prefs.useLook("web:one")
                prefs.useLook("web:two")
            } else if(test.step===7) {
                if(!test.same("web:two","Blue")) return
                prefs.useLook("web:two")
                prefs.cancelLook()
            } else {
                if(!test.same("web:two","Blue")) return
                console.info("PANELS_OK preset",test.scenario,"full, layout only, stale reply, undo and cancel")
                stop()
                Qt.quit()
            }
            test.waiting=0
            test.step++
        }
    }
}
