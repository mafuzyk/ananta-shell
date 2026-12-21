pragma ComponentBehavior: Bound
import QtQuick
import Quickshell
import Quickshell.Io

Item {
    id:probe
    required property var tools
    signal fail(string reason)
    signal passed()
    signal snapshot(string name)
    required property bool saving
    property int step:0
    property string path:""
    property bool exported:false
    property string colorResult:""
    property bool finished:false
    QtObject {
        id:mock
        readonly property var host:probe.tools.host
        readonly property var prefs:probe.tools.prefs
        readonly property var theme:probe.tools.theme
        readonly property var services:probe.tools.services
        readonly property var output:probe.tools.output
        readonly property var devices:[]
        readonly property var active:null
        readonly property bool recording:false
        readonly property real retreat:0
        readonly property bool pointerOpen:false
        function triggerOffsetFor() { return {x:0,y:0} }
        property string page:"clipboard"
        readonly property string presented:page
        readonly property var clip:items
        readonly property var capture:camera
        readonly property var screencast:video
        property bool videoMode:false
        function dismiss():void {page=""}
    }
    ClipHistory {id:items;tools:mock}
    ScreenRecorder {id:video;tools:mock}
    // No layer surfaces on the offscreen platform. Exercise the real PNG
    // subprocess and editor below, with a noncapturing controls model.
    QtObject {
        id:camera
        readonly property bool available:true
        readonly property bool embedded:false
        readonly property bool canRegion:true
        readonly property bool canCopy:true
        readonly property string destination:"both"
        readonly property string fileFormat:"png"
        readonly property string folder:""
        readonly property int delay:3
        readonly property bool cursor:false
        readonly property bool review:true
        function take(box:var):void {probe.fail("unexpected capture")}
    }
    Process {
        id:sample
        command:["/usr/bin/python3","-B",Quickshell.shellPath("screen_frame.py")]
        stdinEnabled:true
        stdout:SplitParser {
            onRead:line=>{
                const obj=JSON.parse(line)
                if (obj.event==="preview") probe.path=obj.source
                if (obj.event==="exported") probe.exported=true
            }
        }
        onExited:code=>{
            if (code!==0 || !probe.exported) probe.fail("edited image export")
            probe.finished=true
        }
    }
    Utilities {id:panel; anchors.fill:parent;tools:mock;visible:!["annotate","sample"].includes(mock.page)}
    Loader {
        id:pipette
        anchors.fill:parent
        active:mock.page==="sample" && !!probe.path
        sourceComponent:ScreenColorPicker {
            tools:mock;sourcePath:probe.path;history:["#aabbcc","#e98d7c","#fcdba1"]
            onPicked:(hex,text)=>{probe.colorResult=text}
            onCancelled:probe.fail("cancelled eyedropper")
        }
    }
    Loader {
        id:editor
        anchors.fill:parent
        active:mock.page==="annotate" && !!probe.path
        sourceComponent:CaptureEditor {
            tools:mock;sourcePath:probe.path
            onSubmitted:ops=>sample.write(JSON.stringify({operations:ops})+"\n")
            onCancelled:probe.fail("editor cancelled")
        }
    }
    Timer {
        id:tick
        running:true;interval:135;repeat:true
        onTriggered:{
            if(probe.saving) return
            switch(probe.step) {
            case 0:
                if (items.available || items.active || items.connected) return probe.fail("service ownership")
                mock.prefs.controlsTheme="material"
                items.optedIn=true
                items.images=true
                items.retain({id:1,time:Date.now(),text:"Amanhã, às 10h · Café com a equipe",pinned:true},[])
                items.retain({id:2,time:Date.now(),text:"Ananta"},[])
                items.retain({id:3,time:Date.now(),text:"Códigos de cor · #c1bfff · #232258"},[])
                items.entries=[Object.assign({},items.entries[0],{pinned:true})].concat(items.entries.slice(1))
                panel.enter()
                break
            case 1:
                if (panel.rows.length!==3) return probe.fail("clip list")
                probe.snapshot("clipboard")
                break
            case 2:
                panel.key({key:Qt.Key_Space,modifiers:Qt.NoModifier})
                if (panel.reading?.text!=="Códigos de cor · #c1bfff · #232258") return probe.fail("clipboard text")
                panel.key({key:Qt.Key_R,modifiers:Qt.ControlModifier})
                probe.step=50
                return
            case 50:
                if (!panel.shareCode?.ready) {
                    if (panel.shareCode?.issue) return probe.fail("clipboard QR "+panel.shareCode.issue)
                    return
                }
                probe.snapshot("qr-code")
                break
            case 51:
                panel.key({key:Qt.Key_Escape})
                panel.askRemoval(null)
                if (!panel.removal || panel.removal.pins!==1) return probe.fail("clipboard confirm")
                probe.snapshot("clip-clear")
                break
            case 52:
                panel.refuseRemoval()
                if (items.entries.length!==3) return probe.fail("clipboard cancel")
                panel.askRemoval(null)
                items.retain({id:4,time:Date.now(),text:"Mais recente"},[])
                panel.confirmRemoval(false)
                if (items.entries.length!==2 || items.entries[1].id!==4) return probe.fail("clipboard keep new")
                panel.key({key:Qt.Key_F,modifiers:Qt.ControlModifier})
                if (panel.rows.length!==1 || panel.filterKind!=="pins") return probe.fail("pins")
                mock.page="capture"
                probe.step=3
                return
            case 3:
                probe.snapshot("capture")
                probe.step=29
                break
            case 30:
                panel.key({key:Qt.Key_V,modifiers:Qt.NoModifier})
                if (!mock.videoMode || video.allowed || video.available) return probe.fail("video gate")
                panel.key({key:Qt.Key_Return,modifiers:Qt.NoModifier})
                if (video.busy || mock.page!=="capture") return probe.fail("video guard")
                break
            case 31:
                probe.snapshot("video")
                break
            case 32:
                mock.videoMode=false
                probe.step=3
                sample.running=true
                break
            case 4:
                if (!probe.path) return
                mock.page="sample"
                probe.step=40
                return
            case 40:
                if (!pipette.item || pipette.item.failed) return probe.fail("picker preview")
                if (!pipette.item.ready) return
                pipette.item.enter()
                const view=pipette.item.view
                pipette.item.pointerAt(view.x+61.5*view.w/720,view.y+57.5*view.h/440)
                break
            case 41:
                if (!pipette.item.sampleValid) return
                if (pipette.item.currentHex.toLowerCase()!=="#c4b9eb")
                    return probe.fail("inside "+pipette.item.currentHex)
                probe.snapshot("pipette")
                break
            case 42:
                pipette.item.key({key:Qt.Key_Left,modifiers:Qt.ShiftModifier})
                pipette.item.chooseFormat("rgb")
                pipette.item.confirm()
                break
            case 43:
                if (probe.colorResult!=="rgb(71, 74, 132)") return probe.fail("outside "+probe.colorResult)
                pipette.item.chooseFormat("hex")
                pipette.item.copyPrevious()
                if (probe.colorResult.toLowerCase()!=="#aabbcc") return probe.fail("previous color")
                mock.page="annotate"
                probe.step=5
                return
            case 5:
                if (!editor.item || editor.item.failed) return probe.fail("memfd preview")
                if (!editor.item.ready) return
                editor.item.enter()
                for (const op of [
                    {kind:"crop",x:24,y:28,x2:684,y2:408},
                    {kind:"box",x:48,y:42,x2:460,y2:145},
                    {kind:"redact",x:144,y:113,x2:358,y2:126},
                    {kind:"point",x:495,y:62,x2:495,y2:62,text:"1"},
                    {kind:"arrow",x:570,y:270,x2:404,y2:166},
                    {kind:"text",x:96,y:267,x2:96,y2:267,text:"Café às 10h"}
                ]) editor.item.add(Object.assign({width:5,color:"#ffdbad"},op))
                editor.item.undo()
                editor.item.redo()
                break
            case 6:
                probe.snapshot("annotate")
                break
            case 7:
                editor.item.submit()
                break
            case 8:
                if (!probe.finished) return
                if (!probe.exported) return probe.fail("export size")
                mock.page=""
                items.clear()
                tick.stop()
                probe.passed()
                return
            }
            ++probe.step
        }
    }
}
