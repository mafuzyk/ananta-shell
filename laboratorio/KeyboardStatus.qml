pragma ComponentBehavior: Bound
import QtQuick
import Quickshell
import Quickshell.Io
import "IndicatorEvents.js" as Indications

Scope {
    id: status
    required property var tools
    readonly property var prefs: tools.prefs
    readonly property var host: tools.host
    readonly property var setup: prefs.setup
    readonly property bool wanted: (prefs.barVisible && prefs.enabledKeys.some(k=>k==="key-layout" || k==="key-locks")) ||
        (setup.osdEnabled && (setup.osdCaps || setup.osdNum || setup.osdScroll || setup.osdLayout))
    readonly property bool active: wanted && tools.services?.canChange === true && tools.page!=="lock-preview"
    readonly property bool hypr: host.compositor?.backend==="hyprland"
    readonly property string configured: active && tools.theme?.nativeEditor?.ready ?
        (tools.theme.nativeEditor.original?.keyboard_layout || "") : ""
    readonly property string label: Indications.layoutLabel(current?.layout, configured)
    readonly property string locks: Indications.locks(current)
    readonly property bool canSwitch: active && hypr && current?.canSwitch === true
    readonly property string detail: Indications.label(current?.name) || label || I18n.t("Teclado")
    readonly property string ledText: {
        const labels = []
        for (const [field, title] of [["caps","Caps Lock"],["num","Num Lock"],["scroll","Scroll Lock"]]) {
            if (typeof current?.[field] === "boolean")
                labels.push(title + " · " + (current[field] ? I18n.t("Ligado") : I18n.t("Desligado")))
        }
        return labels.join("  ") || I18n.t("Estado das teclas indisponível")
    }
    property var current: null
    property int epoch: 0
    property int request: 0
    property bool switching: false
    property bool pending: false
    property bool waiting: false
    property bool retiring: false
    readonly property int generation:host.compositor?.generation ?? 0
    onGenerationChanged: {
        stop()
        if (active) Qt.callLater(status.read)
    }
    function refresh(next:bool):void {
        if (!active || (next && !canSwitch)) return
        if (retiring || waiting) {
            pending=pending || (next && !switching && !retiring)
            return
        }
        interval.stop()
        switching=next
        request=epoch
        waiting=true
        watchdog.restart()
        if (reader.running) send()
        else reader.running=true
    }
    function send():void {
        if (active && !retiring && waiting && request===epoch)
            reader.write(switching?"next\n":"read\n")
    }
    function receive(line:string):void {
        if (!active || retiring || !waiting || request!==epoch) return
        watchdog.stop()
        waiting=false
        let result=null
        try { result=JSON.parse(line) } catch (_) {}
        if (result?.ok && result.backend===host.compositor.backend) {
            if (JSON.stringify(result)!==JSON.stringify(current)) current=result
        } else {
            current=null
            if (switching) host.notices.feedback(I18n.t("Não foi possível trocar o layout."),"")
        }
        switching=false
        const next=pending && canSwitch
        pending=false
        if (next) refresh(true)
        else interval.restart()
    }
    function access():void {
        if (canSwitch && setup.layoutCycle) refresh(true)
        else tools.action("keyboard-settings",true)
    }
    function stop():void {
        ++epoch
        interval.stop()
        watchdog.stop()
        pending=false
        current=null
        waiting=false
        switching=false
        if (reader.running) {retiring=true;reader.running=false}
    }
    onActiveChanged: {
        if (!active) stop()
        else Qt.callLater(status.read)
    }
    function read():void { refresh(false) }
    Component.onCompleted: if (active) Qt.callLater(status.read)
    Timer {
        id: interval
        interval: status.current ? status.setup.keyboardPoll || 2000 : 9000
        onTriggered: status.read()
    }
    Timer {
        id: watchdog
        interval: 4500
        onTriggered: {
            status.stop()
            if (status.active) interval.restart()
        }
    }
    Process {
        id: reader
        command:[(Quickshell.env("ANANTA_PYTHON") || "python3"),"-ISB",Quickshell.shellPath("keyboard_state.py"),"serve"]
        stdinEnabled:true
        onStarted:status.send()
        stdout:SplitParser {onRead:data=>status.receive(data)}
        onExited:{
            status.retiring=false
            status.waiting=false
            status.pending=false
            status.switching=false
            status.current=null
            watchdog.stop()
            if (!status.active) return
            // On a crash, retry the next observation only. Never repeat a
            // mutation whose completion wasn't observed.
            interval.restart()
        }
    }
}
