pragma ComponentBehavior: Bound

import QtQuick
import Quickshell
import Quickshell.Io
import "PowerRules.js" as Rules

// Only this controller can retain a confirmed sleep request across the
// transition to the session lock. Dismissing the menu never confirms a row.
Scope {
    id: power
    required property var tools
    readonly property var guard: tools.host.guard
    readonly property var context: tools.host.compositor
    readonly property var setup: tools.prefs.setup
    readonly property bool desktop: !!tools.services.desktop && (!context?.portableDesktop || tools.services.externalLock) &&
        Rules.validSession(context,!!Quickshell.env("MAFU_NESTED"),!!Quickshell.env("WAYLAND_SOCKET"),
                           Quickshell.env("ANANTA_DESKTOP")==="1")
    readonly property bool unlocked: desktop && tools.services.canChange && !tools.recording
    readonly property bool menuVisible: tools.page==="power-menu" && unlocked
    readonly property int epoch: context?.generation ?? 0
    readonly property bool lockFirst: setup.lockBeforeSleep!==false
    readonly property var entries: Rules.order(setup.powerMenuActions)
    readonly property var states: {
        const status={}
        for (const id of entries)
            status[id]=Rules.availability(id,desktop,capabilities,
                tools.services.hasLock===true,
                tools.canLogout===true,lockFirst)
        return status
    }
    readonly property bool checking: probe.running
    readonly property bool busy: !!pending || job.running
    property var capabilities: ({})
    property var pending: null
    property string message:""
    property int checkedEpoch:0
    property int serial:0
    signal updated()

    function inspect():void {
        if (!menuVisible || !epoch || probe.running || busy) return
        capabilities={}
        checkedEpoch=0
        message=""
        probe.version=serial
        probe.session=epoch
        probe.running=true
    }
    function reset():void {
        ++serial
        checkedEpoch=0
        capabilities={}
        message=""
        pending=null
        deadline.stop()
        if (menuVisible) Qt.callLater(inspect)
    }
    onEpochChanged:reset()
    onDesktopChanged:if (!desktop) reset()
    onMenuVisibleChanged:{
        ++serial
        if (menuVisible) {message="";Qt.callLater(inspect)}
    }
    function report(problem:string):void {
        message=problem
        if (!menuVisible && problem && desktop) {
            if (guard.locked || guard.secure) deferred=problem
            else tools.host.notices.feedback(I18n.t("Menu de energia"),problem)
        }
    }
    property string deferred:""
    onUnlockedChanged:{
        if (unlocked && deferred) {
            const problem=deferred
            deferred=""
            report(problem)
        }
    }
    Process {
        id: probe
        property int version:0
        property int session:0
        command:[(Quickshell.env("ANANTA_PYTHON") || "python3"),"-ISB",Quickshell.shellPath("power_actions.py"),"capabilities"]
        stdout:StdioCollector {id:response}
        onExited:(code,signal)=>{
            if (!power.menuVisible) return
            if (session!==power.epoch || version!==power.serial) {
                Qt.callLater(power.inspect)
                return
            }
            let data
            try {data=JSON.parse(response.text)} catch (_) {}
            const statuses=Rules.readCapabilities(data,code,signal)
            if (statuses) {
                power.checkedEpoch=session
                power.capabilities=statuses
                if (!data.ok) power.message=I18n.t("Algumas ações de energia não puderam ser consultadas.")
            } else power.message=I18n.t("O sistema não informou as ações de energia.")
            power.updated()
        }
    }

    function request(key:string,accepted:bool):void {
        if (!menuVisible || !entries.includes(key) || !Rules.enabled(states[key]) || busy) return
        if (key==="lock") {tools.action("lock",true);return}
        if (key==="logout") {tools.action("logout",true);return}
        if (checking || !accepted || !Rules.systemAction(key) || epoch!==checkedEpoch || !epoch) return
        const protect=Rules.sleeping(key) && lockFirst
        message=""
        pending={key:key,epoch:epoch,protect:protect}
        if (!protect) {dispatch();return}
        // The compositor lock confirmation, not simply a successful request, must
        // arrive before sleep. Never fall through to suspend on failure.
        deadline.restart()
        if (tools.services.externalLock) {
            tools.services.requestLock()
            if (guard.locked && guard.secure) dispatch()
        } else {
            guard.start()
            if (!guard.locked) abandon()
            else if (guard.secure) dispatch()
        }
    }
    function abandon():void {
        if (!pending) return
        deadline.stop()
        pending=null
        report(I18n.t("Suspensão cancelada. O bloqueio não foi confirmado."))
    }
    function dispatch():void {
        const task=pending
        if (!task || job.running) return
        deadline.stop()
        pending=null
        if (!desktop || checkedEpoch!==epoch || (task.protect && !lockFirst) ||
            !Rules.authorised(task.key,entries,states,true,task.epoch,epoch,lockFirst,guard)) return
        job.session=epoch
        job.command=[(Quickshell.env("ANANTA_PYTHON") || "python3"),"-ISB",Quickshell.shellPath("power_actions.py"),"run",task.key,"--confirmed"]
        job.running=true
    }
    Timer {id:deadline;interval:4000;onTriggered:power.abandon()}
    Connections {
        target:power.guard
        function onSecureChanged():void {
            if (power.pending?.protect && power.guard.secure && power.guard.locked) power.dispatch()
        }
        function onLockedChanged():void {
            if (power.pending?.protect && !power.guard.locked) power.abandon()
        }
        function onProblemChanged():void {
            if (power.pending?.protect && power.guard.problem) power.abandon()
        }
    }
    Process {
        id: job
        property int session:0
        stdout:StdioCollector {id:result}
        onExited:(code,signal)=>{
            if (session!==power.epoch || !power.desktop) return
            let data
            try {data=JSON.parse(result.text)} catch (_) {}
            if (!code && !signal && data?.ok===true) {
                if (power.menuVisible) power.tools.dismiss()
                return
            }
            power.report(data?.reason==="timeout"?I18n.t("O sistema não respondeu. Verifique o estado antes de tentar de novo."):
                I18n.t("O sistema recusou a ação de energia."))
            power.updated()
        }
    }
}

