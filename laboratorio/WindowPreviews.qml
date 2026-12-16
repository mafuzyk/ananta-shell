pragma ComponentBehavior: Bound
import QtQuick
import Quickshell
import Quickshell.Io

// Loaded only for the switcher or the workspace grid in an opted-in nested Jay.
// The helper returns at most one frame per window, never a monitor stream.
Item {
    id: previews
    required property var tools
    property var deck: tools.sequence
    property int pivot: tools.current
    property bool watching: tools.page === "windows"
    readonly property int start: Math.max(0, Math.min(deck.length - 8,
        4 * Math.floor((pivot + 1) / 4) - 3))
    readonly property bool active: watching && !tools.recording && tools.previewMode
    property var requests: ({})
    property var frames: ({})
    readonly property int count: Object.keys(frames).filter(key=>valid(Number(key))).length
    // A title can change even when the manager keeps the same window list.
    // Never revive old pixels just because the title was restored.
    readonly property var identities: tools.windows.map(w=>[w?.appId,w?.title])
    onIdentitiesChanged: {
        for (const key of Object.keys(requests)) {
            if (valid(Number(key))) continue
            const keep = Object.assign({},requests), images = Object.assign({},frames)
            delete keep[key]
            delete images[key]
            requests = keep
            frames = images
        }
    }

    function valid(index: int): bool {
        const request = requests[index]
        const win = deck[index]
        return !!(active && win && request && request.win === win &&
            request.app === win.appId && request.title === win.title &&
            tools.windows.includes(win) && !tools.windows.some(other => other !== win &&
                other?.appId === request.app && other?.title === request.title))
    }
    function imageFor(index: int): string {
        return valid(index) ? (frames[index] || "") : ""
    }
    function reset(): void {
        requests = {}
        frames = {}
        worker.input = ""
        if (worker.running) worker.running = false
        if (active) debounce.restart()
        else debounce.stop()
    }
    function requestBatch(): void {
        if (!active) return
        if (worker.running) { debounce.restart(); return }
        const entries = {}, lines = []
        const windows = deck
        const indexes = windows.slice(start,start+8).map((win,i) => start+i)
        indexes.sort((a,b) => Math.abs(a-pivot)-Math.abs(b-pivot))
        for (const i of indexes) {
            const win = windows[i]
            const app = win?.appId || "", title = win?.title || ""
            if (!app || !title || app.length + title.length > 1450 || /[\x00-\x1f\x7f]/.test(app + title)) continue
            if (tools.windows.some(other => other !== win && other?.appId === app && other?.title === title)) continue
            entries[i] = {win,app,title}
            lines.push(i + "\t" + app + "\t" + title)
        }
        if (lines.length) {
            requests = entries
            worker.input = lines.join("\n") + "\n\n"
            worker.running = true
        }
    }
    function receive(line: string): void {
        const split = line.indexOf("\t")
        if (!active || split < 1 || split > 5 || line.length > 350000) return
        const index = Number(line.slice(0,split))
        if (!Number.isInteger(index) || !valid(index) || frames[index]) return
        const data = line.slice(split+1)
        if (!data.startsWith("iVBORw0KGgo") || /[^a-zA-Z0-9+/=]/.test(data)) return
        const next = Object.assign({},frames)
        next[index] = "data:image/png;base64," + data
        frames = next
    }

    onStartChanged: reset()
    onActiveChanged: reset()
    Component.onCompleted: reset()
    Component.onDestruction: {
        if (worker.running) worker.running = false
        worker.input = ""
        frames = {}
        requests = {}
    }
    onDeckChanged: reset()
    Timer {
        id: debounce
        interval: 40
        onTriggered: previews.requestBatch()
    }
    Process {
        id: worker
        property string input: ""
        command: [Quickshell.env("XDG_RUNTIME_DIR") + "/jay-miniaturas/window-preview"]
        stdinEnabled: true
        onStarted: {
            if (!previews.active || !input) running = false
            else write(input)
            input = ""
        }
        stdout: SplitParser {
            onRead: line => previews.receive(line)
        }
    }
}
