pragma ComponentBehavior: Bound
import QtQuick
import Quickshell

ShellRoot {
    id:test
    // TUNING_PROFILE
    function fileUrl(path:string):string {return path ? "file://"+path : ""}
    readonly property bool dailyRequested:false
    readonly property bool jayServices:false
    readonly property var compositor:({hyprlandDesktop:true,role:"attached"})
    readonly property var guard:QtObject {property bool locked:test.index===9 || test.index===11;property bool secure:false}
    QtObject {
        id:mock
        readonly property var host:test
        readonly property var prefs:test.profile
        readonly property var theme:colors
        readonly property var services:({desktop:true})
        readonly property var output:null
        readonly property var devices:[]
        readonly property var active:({appId:"test"})
        readonly property bool recording:false
        readonly property real retreat:0
        readonly property bool pointerOpen:false
        function triggerOffsetFor() { return {x:0,y:0} }
        property string page:"clipboard"
        readonly property string presented:page
        readonly property var clip:history
        readonly property var capture:({available:false,canRegion:false,embedded:false,destination:"both",fileFormat:"png",delay:0,cursor:false,review:true})
        readonly property var screencast:({available:false,canRegion:false,explanation:""})
        readonly property bool videoMode:false
        function dismiss():void {page=""}
    }
    ClipHistory {id:history;tools:mock}
    Window {
        visible:true;width:660;height:580
        color:"#292558"
        Utilities {id:panel;anchors.fill:parent;tools:mock}
    }
    // FIND_AND_FAIL
    property int attempts:0
    function done(reason:string):void {
        if (prefs.saving || saving || history.erasing || history.stopping) return
        console.info("PANELS_OK",index,reason)
        tick.stop()
        Qt.quit()
    }
    function click(name:string):bool {
        const button=find(panel,"utility-"+name)
        if (!button?.enabled) {fail("missing "+name);return false}
        button.click()
        return true
    }
    function shot(name:string):void {
        if (!folder) return
        saving=true
        if (!panel.grabToImage(r=>{
            if (!r.saveToFile(folder+"/"+name+".png")) test.fail("save")
            test.saving=false
        })) fail("grab")
    }
    Timer {
        id:tick
        interval:110;running:true;repeat:true
        onTriggered:{
            if (++test.attempts>125 || (history.failed && test.index!==11)) return test.fail("timeout or reader failure "+[history.failed,history.active,history.restored,history.entries.length])
            if (!prefs.ready || test.saving || history.erasing || history.stopping) return
            if (prefs.error) return test.fail("profile error")
            const rows=history.entries
            const loaded=history.restored && history.sessionMemory
            switch(test.index) {
            case 0:
                if (test.step===0) {
                    if (history.optedIn || history.active) return test.fail("automatic capture before consent")
                    test.shot("clip-first")
                } else if (test.step===1) {
                    if (!test.click("enable")) return
                } else if (test.step===2) {
                    if (!history.ready || !loaded || rows.length!==2) return
                    if (!history.images || !rows[0].key || rows[1].text!=="Example 🐈\nsecond line") return test.fail("received entries")
                    history.pin(rows[1].id)
                    if (!test.click("pause")) return
                } else {
                    if (!history.paused || history.listening || !rows[0]?.pinned) return test.fail("pin & pause")
                    return test.done("images consent, text, PNG, pin, pause")
                }
                break
            case 1:
                if (test.step<3 && !loaded) return
                if (test.step===0) {
                    if (!history.paused || history.listening || !history.images || rows.length!==2 || !rows[0]?.pinned || !rows[1]?.key)
                        return test.fail("restored state")
                    test.shot("clip-restart")
                } else if (test.step===1) {
                    history.restore(rows[1].id)
                } else if (test.step===2) {
                    if (history.copying) return
                    if (history.issue || mock.page) return test.fail("image copy")
                    mock.page="clipboard"
                    if (!test.click("pause")) return
                } else if (test.step===3) {
                    if (!history.ready || history.paused) return
                    mock.page="lock-preview"
                } else if (test.step===4) {
                    if (history.active || rows.length) return test.fail("preview did not hide private content")
                    mock.page="clipboard"
                } else if (test.step===5) {
                    if (!history.ready) return
                    if (rows.length!==2) return test.fail("preview erased history")
                    test.guard.locked=true
                } else if (test.step===6) {
                    if (rows.length || history.connected || history.active) return test.fail("locked state")
                    test.guard.locked=false
                } else {
                    if (!history.ready) return
                    if (rows.length || !history.images) return test.fail("lock did not purge all entries")
                    return test.done("restart with pause, original image, preview, lock, unlock with empty list")
                }
                break
            case 2:
                if (!test.step) {
                    if (!loaded || !history.ready) return
                    if (rows.length || !history.images) return test.fail("empty after restart")
                    if (!test.click("disable")) return
                } else if (test.step===1) {
                    if (history.active || history.optedIn) return test.fail("disabled")
                    if (!test.click("text-only")) return
                } else {
                    if (!history.ready) return
                    if (history.images) return test.fail("text-only")
                    return test.done("disable, choose text only")
                }
                break
            case 3:
                if (!loaded || !history.ready || !rows.length) return
                if (rows.length!==1 || rows[0].key || history.images) return test.fail("text-only restart")
                return test.done("text-only after restart")
            case 4:
                if (!test.step) {
                    if (!loaded || !history.ready) return
                    if (rows.length!==1 || rows[0].text!=="Example 🐈\nsecond line") return test.fail("text-only restore")
                    prefs.setTune("clipAutoStart","images")
                } else if(test.step===1) {
                    if (!history.ready || !history.images) return
                    if (rows.length!==1) return test.fail("mode switch lost text")
                    prefs.setTune("clipAutoStart","off")
                } else {
                    if (history.active || history.optedIn || rows.length) return test.fail("settings stop")
                    return test.done("mode switch in settings, disable and forget")
                }
                break
            case 5:
                if (history.active || history.optedIn || history.connected || rows.length) return test.fail("unexpected consent")
                if (test.step>2) return test.done("manual mode retained, no agent")
                break
            case 6:
                if (!loaded || !history.ready) return
                if (rows.length!==1 || rows[0].text!=="Item antigo 6") return
                return test.done("seed stale holder for startup off")
            case 7:
                if (test.step===0) {
                    if (history.erasing || history.erasePending || history.optedIn || history.active || rows.length)
                        return test.fail("startup off did not erase "+[history.erasing,history.erasePending,history.optedIn,history.active,rows.length])
                    if (!test.click("text-only")) return
                } else {
                    if (!loaded || !history.ready) return
                    if (rows.length || history.images) return test.fail("startup off restored old items")
                    return test.done("startup off erased stale holder before capture")
                }
                break
            case 8:
                if (!loaded || !history.ready) return
                if (rows.length!==1 || rows[0].text!=="Item antigo 8") return
                return test.done("seed stale holder for locked startup")
            case 9:
                if (test.step===0) {
                    if (!history.locked) return test.fail("missing initial lock")
                    if (history.erasing || history.erasePending || history.active)
                        return test.fail("locked startup did not erase "+[history.erasing,history.erasePending,history.active])
                    test.guard.locked=false
                } else {
                    if (!loaded || !history.ready) return
                    if (rows.length) return test.fail("locked startup restored old items")
                    return test.done("locked startup erased holder before unlock")
                }
                break
            case 10:
                if (!loaded || !history.ready) return
                if (rows.length!==1 || rows[0].text!=="Item antigo 10") return
                return test.done("seed stale holder for failed clear retry")
            case 11:
                if (test.step===0) {
                    if (!history.locked) return test.fail("missing initial lock")
                    if (history.erasing) return
                    if (!history.failed || !history.erasePending || history.active || history.connected)
                        return test.fail("erase failure state "+[history.failed,history.erasePending,history.active,history.connected])
                    test.guard.locked=false
                } else if (test.step===1) {
                    if (!history.failed || !history.erasePending || history.active || history.connected)
                        return test.fail("unlock bypassed pending erase "+[history.failed,history.erasePending,history.active,history.connected])
                    if (!test.click("retry")) return
                } else {
                    if (!loaded || !history.ready) return
                    if (history.failed || history.erasePending) return test.fail("retry did not complete erase")
                    if (rows.length) return test.fail("retry restored old items")
                    return test.done("failed clear blocked capture and retry repeated erase")
                }
                break
            }
            ++test.step
        }
    }
}
