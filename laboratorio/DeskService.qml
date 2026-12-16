pragma ComponentBehavior: Bound
import QtQuick
import Quickshell
import Quickshell.Io

// Timers survive a look change or a monitor being removed.
Scope {
    id:desk
    required property var host
    readonly property var prefs:host.profile
    // The widget and the four clock tabs always act on the same counters.
    readonly property var clock:host.tools?.timekeeper
    readonly property bool clockBusy:!!clock && (clock.active || clock.alarmWriteFailed ||
        clock.stopwatchCanReset || clock.countdownCanReset || clock.countdownSetting!==5 ||
        clock.pomodoroDone || clock.pomodoroPhase!=="focus" || clock.pomodoro.cycle!==0 ||
        clock.pomodoroRemainingMs!==clock.pomodoroTotalMs)
    readonly property var timers:[
        {start:!!clock?.pomodoroRunning,finished:!!clock?.pomodoroDone},
        {start:!!clock?.stopwatchRunning,finished:false},
        {start:!!clock?.countdownRunning,finished:!!clock?.countdownDone}
    ]
    property var cities:[]
    property var zones:[]
    readonly property string zoneKey: prefs.widgetWorld && prefs.widgetsVisible ?
        Qt.formatDateTime(host.now,"yyyyMMddHHmm")+prefs.worldZones.join(","):""
    property string format:"webp"
    property string conversion:""
    property string destination:""
    readonly property bool converting:converter.running
    function time(index:int):string {
        if (!clock) return "–"
        return [clock.pomodoroDisplay,clock.stopwatchDisplay,clock.countdownDisplay][index]
    }
    function modify(index:int,action:string):void {
        if (!clock || index<0 || index>2) return
        const delta=action==="add"?1:action==="less"?-1:0
        if (delta) {
            // Scrolling must never discard a running or paused interval.
            if (index===2 && !clock.countdownCanReset) clock.adjustCountdown(delta)
            if (index===0 && !clock.pomodoroRunning && clock.pomodoroRemainingMs===clock.pomodoro.duration) {
                const key=clock.pomodoroPhase==="focus"?"focusMinutes":
                    clock.pomodoroPhase==="long"?"longBreakMinutes":"breakMinutes"
                prefs.setTune(key,prefs.setup[key]+delta)
            }
        } else if (action==="reset") {
            if (!index) clock.resetPomodoro()
            else if (index===1) clock.resetStopwatch()
            else clock.resetCountdown()
        } else if (action==="switch") {
            if (!index) clock.togglePomodoro()
            else if (index===1) clock.toggleStopwatch()
            else clock.toggleCountdown()
        }
    }
    function updateZones():void {if(zoneKey) zoneRequest.restart()}
    onZoneKeyChanged:updateZones()
    Component.onCompleted:updateZones()
    Timer {
        id:zoneRequest;interval:60
        onTriggered:{
            if(!desk.zoneKey) return
            if(times.running) { restart(); return }
            times.command=[(Quickshell.env("ANANTA_PYTHON") || "python3"),"-B",Quickshell.shellPath("world_clock.py")].concat(desk.prefs.worldZones)
            times.running=true
        }
    }
    Process {
        id:times
        stdout:StdioCollector {id:timeOut;waitForEnd:true}
        onExited: {
            try {desk.cities=JSON.parse(timeOut.text)} catch(e) {desk.cities=[]}
        }
    }
    function listZones():void {if(!zones.length && !list.running) list.running=true}
    Process {
        id:list
        command:[(Quickshell.env("ANANTA_PYTHON") || "python3"),"-B",Quickshell.shellPath("world_clock.py"),"--list"]
        stdout:StdioCollector{id:zoneOut;waitForEnd:true}
        onExited:{try{desk.zones=JSON.parse(zoneOut.text)} catch(e){desk.zones=[]}}
    }
    function convert(files:var):void {
        if(converter.running || !files.length) return
        conversion="Convertendo…"
        destination=""
        converter.command=[(Quickshell.env("ANANTA_PYTHON") || "python3"),"-B",Quickshell.shellPath("convert_image.py"),format].concat(files)
        converter.running=true
    }
    Process {
        id:converter
        stdout:StdioCollector{id:converted;waitForEnd:true}
        onExited: {
            try {
                const r=JSON.parse(converted.text)
                if (r.files?.length) desk.destination=r.files[0].slice(0,r.files[0].lastIndexOf("/"))
                desk.conversion=r.ok ? (r.files.length===1?"Imagem em Convertidas":r.files.length+" em Convertidas") :
                    r.error||"Não consegui converter."
            } catch(e) {desk.conversion="Não consegui converter."}
        }
    }
}
