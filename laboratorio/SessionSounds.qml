pragma ComponentBehavior: Bound

import QtQuick
import Quickshell
import Quickshell.Io
import "SoundRules.js" as Sounds

Scope {
    id: service
    required property var tools
    readonly property var prefs:tools.prefs
    readonly property var setup:prefs.setup
    readonly property bool ready:!!prefs.ready && tools.services?.desktop===true &&
        !Quickshell.env("MAFU_NESTED") && !Quickshell.env("WAYLAND_SOCKET")
    readonly property bool usable:ready && !!tools.services.canChange && !tools.recording && tools.page!=="lock-preview"
    readonly property bool active:usable && setup.soundEnabled===true
    readonly property var batteryState:active && setup.soundPower && tools.energy?.visibleBattery ? tools.energy.onBattery : null
    readonly property var sink:active && setup.soundVolume?tools.services.sink:null
    readonly property real volume:sink?.audio && !sink.audio.muted ? sink.audio.volume : -1
    readonly property bool playing:active && setup.soundMuteMedia!==false && !!tools.player?.isPlaying
    property var lastBattery:null
    property var lastSink:null
    property real lastVolume:-1
    property bool greeted:false
    property bool started:false
    property string previewResult:""
    property string current:""
    readonly property bool testing:current==="test"
    function play(event:string):void {
        const args=Sounds.plan(event,setup,{live:ready,locked:!usable,preview:tools.page==="lock-preview",
            playing:playing,quiet:prefs.doNotDisturb,busy:!!current || player.running})
        if (!args) return
        current=event
        previewResult=""
        player.command=[(Quickshell.env("ANANTA_PYTHON") || "python3"),"-ISB",Quickshell.shellPath("session_sound.py")].concat(args)
        player.running=true
    }
    function greet():void {
        if (!started || greeted || !ready) return
        greeted=true
        if (active && setup.soundLogin) welcome.start()
    }
    onReadyChanged:if (ready) Qt.callLater(greet)
    Component.onCompleted:{started=true;Qt.callLater(greet)}
    Timer {id:welcome;interval:800;onTriggered:service.play("login")}
    Timer {id:sample;interval:175;onTriggered:if (service.volume>0) service.play("volume")}
    onVolumeChanged:{
        if (volume>=0 && lastVolume>=0 && lastSink===sink && Math.abs(lastVolume-volume)>.0005)
            sample.restart()
        lastVolume=volume
        lastSink=sink
    }
    onBatteryStateChanged:{
        const change=Sounds.plug(lastBattery,batteryState)
        lastBattery=batteryState
        if (change) play(change)
    }
    Connections {
        target:service.active?service.tools.host.notices:null
        function onIncoming():void {service.play("notification")}
    }
    Process {
        id:player
        stdout:StdioCollector {id:answer}
        onExited:(code,signal)=>{
            let response=null
            try {response=JSON.parse(answer.text)} catch (_) {}
            if (service.testing) {
                service.previewResult=!!code || !!signal || !response?.ok ?
                    I18n.t("Não foi possível tocar o som. Verifique o arquivo e o PipeWire.") :
                    response.source==="internal" && service.setup.soundTheme!=="ananta" ?
                        I18n.t("Som do tema indisponível. Usando o som da Ananta."):""
            }
            service.current=""
        }
    }
}

