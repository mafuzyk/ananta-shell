pragma ComponentBehavior: Bound
import QtQuick
import QtTest
import Quickshell
import Quickshell.Io
import "WindowProbe.js" as WindowProbe

// Runs in one disposable profile per case. No real desktop, clipboard or bus.
ShellRoot {
    id: test
    readonly property int scenario: Number(Quickshell.env("ANANTA_PROBE_INDEX"))
    readonly property var profile: prefs
    readonly property var modules: []
    readonly property var distro: ({ backgrounds:"" })
    readonly property var guard: ({ locked:false, secure:false })
    readonly property bool desktopMode: false
    readonly property bool editorVisible: true
    property bool expanded: true
    QtObject { id: profileWriter; property bool writing: false }
    readonly property var profiles: profileWriter
    readonly property var tools: controller
    readonly property var output: ({ name:"VO-1" })
    readonly property string assets: Quickshell.shellPath("paisagem")
    readonly property int wallpaperWidth: 1280
    readonly property var desk: ({zones:[]})
    readonly property string defaultAvatar: ""
    readonly property string initialPath: ""
    readonly property string landscapePath: ""
    readonly property string lorePath: ""
    readonly property string nordPath: ""
    readonly property string distroPath: ""
    readonly property string activePath: ""
    readonly property string selectedScheme: "tonal-spot"
    readonly property var schemes: []
    property bool follow: true
    property bool paletteOled: false
    readonly property var palette: engine.colors
    readonly property date now: new Date(2026,11,16,10)
    function fileUrl(path:string):string { return path ? "file://"+path : "" }
    Matugen { id:engine; follow:false }
    DesktopProfile { id:prefs; host:test }
    QtObject {
        id: controller
        readonly property real presence:1
        readonly property real retreat:0
        readonly property bool pointerOpen:false
        function triggerOffsetFor() { return {x:0,y:0} }
        readonly property var host: test
        readonly property var prefs: test.profile
        readonly property var theme: themeStub
        readonly property var output: test.output
        readonly property int deskIndex: 0
        property string page: ""
        readonly property string contentPage: page
        function dismiss():void { page="" }
    }
    QtObject {
        id: themeStub
        readonly property var model:test
        readonly property string family:"Noto Sans"
        readonly property string symbolFamily:"Noto Sans"
        readonly property color ink:"#faf8ff"
        readonly property color faint:"#ccc6da"
        readonly property color chip:"#383743"
        readonly property color base:"#37316b"
        readonly property color panelColor:"#15151a"
        readonly property color cardColor:"#22212a"
        readonly property color accent:"#c4c1ff"
        readonly property color accentText:"#17162e"
        readonly property color error:"#ffa8ae"
        readonly property int curve:22
        function dynamicAccent(light:bool):color { return accent }
    }
    TestEvent { id: events }
    Timer { id: saveLater; interval:380; onTriggered:prefs.save() }
    PreviewWindow {
        id: window
        host: test
        theme: themeStub
        delayedSave: saveLater
        busy: false
        hasDraft: !!editor.item?.dirty
        shortcutEnabled: true
        implicitWidth: 920
        implicitHeight: 590
        NotepadHost { id:editor; tools:controller }
        ToolView { id:quick; tools:controller; view: controller.page==="notes" ? "DeskEditor" : "" }
    }
    Process {
        id: peer
        command: ["/usr/bin/python3","-B",Quickshell.shellPath("shell_profile.py"),"-"]
        stdinEnabled: true
        onStarted: write(JSON.stringify({op:"saveLocal",changes:{notes:{
            before:{present:true,value:["Original","B"]},
            after:{present:true,value:["Edição externa","B"]}}}})+"\n")
        stdout: StdioCollector { id:response; waitForEnd:true }
        onExited: (code,signal) => {
            if (code || signal || !JSON.parse(response.text).ok) test.fail("second writer")
            else test.peerDone=true
        }
    }
    property bool peerDone:false
    property int step:0
    Timer {
        interval:6000
        running:true
        onTriggered: test.fail("timeout, visible="+window.visible+" focus="+!!window.contentItem.Window.window?.active+
            " writer="+prefs.saving+" error="+!!prefs.error+" waiting="+window.closeRequested+" prompt="+window.confirmingClose)
    }
    function fail(message:string):void {
        tick.stop()
        console.error("PANELS_FAIL",scenario,step,message)
        Qt.exit(3)
    }
    function notes():void {
        const book=editor.item
        switch (step) {
        case 0:
            controller.page="notepad"
            editor.item.editText("Rascunho")
            peer.running=true
            break
        case 1:
            if (!peerDone) return
            const issue=WindowProbe.exercise(events, book, "notepad-title-drag", 19, 17)
            if (issue || book.draft!=="Rascunho") return fail("notepad window "+issue)
            book.requestClose()
            book.dialogSave()
            if (!book.saving || !book.dirty || book.flash || prefs.notes[0]!=="Original") return fail("optimistic save")
            break
        case 2:
            if (!book?.dirty || !book.conflict || book.draft!=="Rascunho" || book.flash ||
                    prefs.notes[0]!=="Edição externa" || prefs.conflicted) return fail("conflict lost draft")
            book.requestClose()
            if (book.dialog!=="close") return fail("silent close on conflict")
            book.cancelDialog()
            book.saveAsNew(null)
            if (!book.conflict || !book.dirty || book.flash) return fail("premature copy")
            break
        case 3:
            if (book.dirty || book.conflict || prefs.notes[0]!=="Rascunho" || prefs.notes.length!==3) return fail("copy")
            book.editText("Versão 2")
            book.requestClose()
            book.dialogSave()
            book.editText("Versão 3")
            break
        case 4:
            if (!book?.dirty || book.baseText!=="Versão 2" || book.draft!=="Versão 3" || book.flash)
                return fail("later typing lost")
            prefs.lockBlur=110 // Backend rejects the whole batch.
            book.saveNow()
            break
        case 5:
            if (!prefs.error || !book.dirty || book.issueCode!=="save" || book.flash || prefs.notes[0]!=="Versão 2")
                return fail("false success after failure")
            prefs.lockBlur=60
            book.editText("Cópia")
            book.requestClose()
            book.dialogSave()
            break
        case 6:
            if (book || controller.page || prefs.error || prefs.notes[0]!=="Cópia") return fail("confirmed close")
            controller.page="notes"
            quick.item.enter()
            quick.item.remove=true
            prefs.lockBlur=110
            quick.item.write()
            if (!quick.item?.saving || prefs.notes.length!==3) return fail("premature quick delete")
            break
        case 7:
            if (!quick.item?.failed || prefs.notes[0]!=="Cópia") return fail("quick editor failed to retain")
            prefs.lockBlur=60
            quick.item.remove=false
            quick.item.write()
            break
        case 8:
            if (controller.page || prefs.error) return fail("quick editor retry")
            tick.stop()
            console.info("PANELS_OK","notepad window gestures, real writer, concurrent conflict, save a copy, typing during write, rejected batch, retry, quick editor and close")
            Qt.quit()
            return
        }
        ++step
    }
    function preview():void {
        const native=window.contentItem.Window.window
        if (!native || !native.active) return
        if (scenario===3 && step===0) {
            prefs.lockBlur=110
            saveLater.restart()
            native.close()
            ++step
            return
        }
        if (scenario===3 && step===1) {
            if (!prefs.error || window.closeRequested || !window.confirmingClose) return
            if (!window.visible) return fail("preview left hidden on failure")
            events.keyClick(Qt.Key_Escape,Qt.NoModifier,5)
            ++step
            return
        }
        if (window.confirmingClose) return
        if (scenario===4 && step===0) {
            // A profile write starts inside the 380 ms debounce. The delayed
            // save is stopped, then the native preview close must keep the
            // pending change queued until the profile writer releases it.
            prefs.lockBlur=64
            prefs.lockShade=54
            saveLater.restart()
            profileWriter.writing=true
            saveLater.stop()
            native.close()
            ++step
            return
        }
        prefs.lockBlur=60+scenario
        prefs.lockShade=50+scenario
        saveLater.restart()
        if (scenario===1) native.close()
        else if (scenario===2) events.keyClick(Qt.Key_Q,Qt.ControlModifier,5)
        else window.requestClose()
        tick.stop()
        if (!window.closeRequested || !prefs.saving) return fail("missed pending save")
        console.info("PANELS_OK",["", "native close", "Ctrl+Q", "failed close, cancel and retry", "profile write race"][scenario])
    }
    Timer {
        id:tick
        interval:80
        running:true
        repeat:true
        onTriggered: {
            if (Quickshell.env("ANANTA_UI_TEST")!=="1") return test.fail("isolated only")
            if (test.scenario===4 && step===1 && window.closeRequested && prefs.saving && profileWriter.writing) {
                if (!window.visible) return fail("preview closed during profile write")
                profileWriter.writing=false
                ++step
                console.info("PANELS_OK","profile write race")
                return
            }
            if (!prefs.ready || prefs.saving) return
            if (test.scenario===0) test.notes()
            else test.preview()
        }
    }
}
