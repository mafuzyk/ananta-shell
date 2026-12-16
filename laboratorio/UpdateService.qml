pragma ComponentBehavior: Bound
import QtQuick
import Quickshell
import Quickshell.Io
import "UpdateRows.js" as Rows

// Same session gate as the controls; updates.py independently checks the peer.
// No startup probe, background timer, package installation or network source.
Scope {
    id: check
    required property var tools
    readonly property int epoch: tools.host.compositor?.generation ?? 0
    readonly property bool available: epoch > 0 && tools.powerMenu.unlocked === true &&
        tools.page === "controls" && tools.controlDetail === "updates"
    readonly property bool online: false
    readonly property bool busy: request.active
    property var result: null
    property double checkedAt: 0
    property string error: ""

    function clear(): void {
        if (request) request.active = false
        result = null
        checkedAt = 0
        error = ""
    }
    onAvailableChanged: if (!available) clear()
    onEpochChanged: clear()

    function refresh(): void {
        if (!available || busy) return
        clear()
        request.active = true
    }
    function failed(): void {
        clear()
        error = I18n.t("Não foi possível consultar")
    }

    // One collector per request. Invalidate it along with the result on
    // dismissal, lock or generation change; never recycle old stdout.
    Loader {
        id: request
        active: false
        onStatusChanged: if (status === Loader.Error) check.failed()
        onLoaded: {
            item.epoch = check.epoch
            item.running = true
        }
        sourceComponent: Component {
            Process {
                id: worker
                property int epoch: -1
                command: [Quickshell.env("ANANTA_PYTHON") || "python3", "-ISB", Quickshell.shellPath("updates.py")]
                stdinEnabled: true
                stdout: StdioCollector { id: reply; waitForEnd: true }
                onStarted: {
                    if (check.available && request.item === worker && check.epoch === epoch)
                        write(JSON.stringify({online:false, flatpak:false, brew:false, aur:false, ignored:[]}) + "\n")
                    // The helper reads one bounded document to EOF.
                    stdinEnabled = false
                }
                onExited: (code, signal) => {
                    if (!check.available || request.item !== worker || check.epoch !== epoch) return
                    let data = null
                    try { data = JSON.parse(reply.text) } catch (_) {}
                    if (signal !== 0 || !Rows.localReply(data, code)) {
                        check.failed()
                        return
                    }
                    check.result = data
                    if (data.ok) check.checkedAt = Date.now()
                    request.active = false
                }
            }
        }
    }
    Timer {
        // Eight fixed local readers, each limited to three seconds by updates.py,
        // plus Python startup and JSON emission; fail closed after that window.
        interval: 36000
        running: check.busy
        onTriggered: check.failed()
    }
}
