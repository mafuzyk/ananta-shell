pragma ComponentBehavior: Bound
import QtQuick
import QtTest
import Quickshell

// The private fixture contains only a synthetic helper, no hardware backend.
ShellRoot {
    id: probe
    property int phase: 0
    property string page: "display"
    readonly property var host: probe
    readonly property var prefs: ({ready: false, setup: {nightMode: "off", clipQR:false, clipPreview:false}, controlsTheme: "breeze",
        settingsDensity: "normal", motion: false, darkFor: skin=>true, dynamicColors: false, millis: n=>0, panelInset: side=>0})
    readonly property var profile: prefs
    readonly property string activePath: ""
    readonly property string selectedScheme: "tonal-spot"
    readonly property bool follow: true
    readonly property var palette: ({})
    readonly property var theme: ({model: probe, symbolFamily: "Noto Sans", base:"#18121b"})
    readonly property string presented: page
    readonly property bool videoMode: false
    readonly property real retreat: 0
    readonly property bool pointerOpen:false
    function triggerOffsetFor() { return {x:0,y:0} }
    readonly property var output: ({name: "VO-1"})
    readonly property var devices: [d]
    readonly property var screencast: ({available: false})
    readonly property var clip: ({entries:[], images:false, available:false, optedIn:false, ready:false,
        canIncludeImages:false, excluded:false, paused:false, copying:false, suspended:false, attached:false, failed:false})
    readonly property var capture: ({available:false, canRegion:false, canCopy:false, cursor:false, review:false, delay:0})
    function fileUrl(path: string): string { return "" }
    Window {
        width: 900; height: 660; visible: true
        Utilities { id: panel; anchors.fill: parent; tools: probe }
    }
    TestEvent {id: events}
    function slider(node: var):var {
        if (node.objectName === "utility-brightness-slider") return node
        for (const c of node.children || []) {
            const match = slider(c)
            if (match) return match
        }
        return null
    }
    function drag(value: int): void {
        const s = slider(panel)
        if (!s || !s.enabled) return fail("disabled")
        s.forceActiveFocus(Qt.TabFocusReason)
        const length = s.availableWidth - s.handle.width
        const left = s.leftPadding + s.handle.width / 2
        const x = left + length * (value - s.from) / (s.to - s.from)
        const y = s.height / 2
        events.mousePress(s, left + length*s.position, y, Qt.LeftButton, Qt.NoModifier, 5)
        events.mouseMove(s, x, y, 8, Qt.LeftButton, Qt.NoModifier)
        events.mouseMove(s, x, y, 8, Qt.LeftButton, Qt.NoModifier)
        events.mouseRelease(s, x, y, Qt.LeftButton, Qt.NoModifier, 5)
        if (!d.lightBusy) fail("no command on release")
    }
    readonly property bool jayServices: false
    readonly property bool hyprlandDaily: false
    readonly property var guard: gate
    readonly property var notices: probe
    property var messages: []
    function feedback(title: string, body: string): void { messages.push(body) }
    QtObject { id: gate; property bool locked: false; property bool secure: false }
    FixtureDevice { id: d; tools: probe; modelData: ({name: "VO-1"}) }

    property int queuedGaps: 0
    property int gammaWait: 0
    Connections {
        target: d
        function onLightBusyChanged():void {
            if (!d.lightBusy && (d.pendingValue >= 0 || d.pendingStep)) ++probe.queuedGaps
        }
    }
    function fail(why: string): void {
        console.error("PANELS_FAIL", "brightness", phase, why)
        phase = 99
        Qt.callLater(()=>Qt.exit(3))
    }
    Timer {
        id: pump
        // TestEvent spins a nested event loop. Only arm another tick once
        // the complete synthetic gesture has returned to the caller.
        interval: 35; running: true; repeat: false
        onTriggered: {
            if (!d.lightBusy) runPhase()
            if (probe.phase <= 10) restart()
        }
        function runPhase(): void {
            switch (probe.phase++) {
            case 0:
                if (d.brightness !== -1 || !d.canAdjust || !d.hardware) return probe.fail("initial")
                panel.enter()
                break
            case 1:
                if (d.brightness !== 40 || d.lightStatus !== "DDC/CI") return probe.fail("read")
                probe.drag(51)
                break
            case 2:
                if (d.brightness !== 40 || d.reason !== "unconfirmed" ||
                        d.lightStatus.includes("indisponível")) return probe.fail("lost confirmation " + d.reason + " " + d.brightness + " " + d.lightStatus)
                if (probe.slider(panel).value !== 40) return probe.fail("thumb recovery")
                probe.drag(62)
                break
            case 3:
                if (d.brightness !== 62 || probe.slider(panel).value !== 62 || d.reason || probe.messages.length) return probe.fail("recovered")
                probe.drag(73)
                probe.drag(32)
                if (d.pendingValue !== 32 || probe.slider(panel).value !== 32) return probe.fail("queued drag")
                break
            case 4:
                if (d.brightness !== 32 || probe.slider(panel).value !== 32 || d.reason || d.pendingValue !== -1)
                    return probe.fail("late reply overwrote drag")
                probe.page = ""
                d.light("step", 5)
                d.light("step", 5)
                d.light("step", 5)
                break
            case 5:
                if (d.brightness !== 47 || probe.messages.join() !== "47%") return probe.fail("burst")
                if (probe.queuedGaps) return probe.fail("idle signal between queued writes")
                d.light("set", 73)
                d.light("set", 32)
                gate.secure = true
                d.light("step", 5)
                if (d.pendingValue !== -1 || d.pendingStep) return probe.fail("lock kept a queued write")
                gate.secure = false
                break
            case 6:
                if (d.brightness !== 73 || d.reason) return probe.fail("lock replayed discarded write")
                gate.secure = true
                d.light("step", 5)
                if (d.lightBusy) return probe.fail("locked")
                gate.secure = false
                probe.page = "display"
                if (!d.canAdjust) return probe.fail("gamma capability")
                d.gamma = 1.2
                d.kelvin = 3800
                d.dim = 80
                d.apply()
                break
            case 7:
                if (d.starting || d.adjusting) {
                    if (++probe.gammaWait > 80) return probe.fail("gamma timeout")
                    probe.phase = 7
                    return
                }
                if (!d.active || d.failure || d.status.indexOf("Ativo") !== 0)
                    return probe.fail("gamma apply " + d.failure + " " + d.status)
                d.gamma = 1.1
                d.kelvin = 3200
                d.dim = 70
                d.update()
                probe.gammaWait = 0
                break
            case 8:
                if (++probe.gammaWait < 20) {
                    probe.phase = 8
                    return
                }
                if (!d.active || d.starting || d.adjusting || d.failure || d.kelvin !== 3200 ||
                        Math.abs(d.gamma - 1.1) > .001)
                    return probe.fail("gamma update " + d.failure + " " + d.status)
                d.toggleNight()
                probe.gammaWait = 0
                break
            case 9:
                if (++probe.gammaWait < 20) {
                    probe.phase = 9
                    return
                }
                if (!d.active || d.starting || d.adjusting || d.failure || d.lit ||
                        d.kelvin !== 6500 || d.dim !== 100)
                    return probe.fail("gamma night toggle " + d.failure + " " + d.status)
                d.reset()
                probe.gammaWait = 0
                break
            case 10:
                if (d.stopping || d.active || d.starting) {
                    if (++probe.gammaWait > 80) return probe.fail("gamma reset timeout")
                    probe.phase = 10
                    return
                }
                if (d.failure || d.gamma !== 1 || d.kelvin !== 6500 || d.dim !== 100)
                    return probe.fail("gamma reset " + d.failure + " " + d.status)
                console.info("PANELS_OK", "brightness slider drag, lost confirmation, overlapping drags, recovery, burst, lock, gamma apply/update/toggle/reset")
                Qt.callLater(Qt.quit)
            }
        }
    }
}
