pragma ComponentBehavior: Bound
import QtQuick
import Quickshell
import Quickshell.Io
import "ClipRules.js" as Rules

// Only the opt-in mode is a device preference. The contents stay in volatile
// memory for this compositor, never in a profile, preset or notification.
Scope {
    id: history
    required property var tools
    readonly property string binary: Quickshell.env("ANANTA_CLIPBOARD_HELPER") || ""
    readonly property var setup:tools.prefs.setup
    readonly property bool hyprland: tools.host.compositor.hyprlandDesktop === true
    readonly property bool attached:tools.services.desktop && hyprland &&
        tools.host.compositor.role==="attached" && !!setup.clipHyprland
    readonly property bool available: attached || (tools.host.jayServices && binary.startsWith("/"))
    readonly property bool locked: tools.host.guard.locked || tools.host.guard.secure
    readonly property bool suspended: locked || tools.page === "lock-preview"
    readonly property string focusedApp: tools.active?.appId ||
        tools.host.compositor.snapshot?.windows?.find(w=>w.active)?.appId || ""
    readonly property bool excluded: Rules.ignore(focusedApp, tools.prefs.listOption("clipApps"))
    readonly property string retention: [setup.clipAge,setup.clipLimit,setup.clipKeepPins].join("/")
    onRetentionChanged: if (entries?.length) {
        retain(null,[])
        checkpoint()
    }
    Timer {
        interval:15000;repeat:true
        running:history.active && history.entries.length>0 && history.setup.clipAge>0
        onTriggered:history.retain(null,[])
    }
    property string lastFilter:""
    readonly property string autoStartMode: String(setup?.clipAutoStart || "off")
    property bool optedIn: available && ["text","images"].includes(autoStartMode)
    property bool paused: false
    property bool restored: false
    property bool sessionMemory: false
    property bool erasing: false
    property var restoring: []
    readonly property bool requestImages: autoStartMode==="images" && canIncludeImages
    onAutoStartModeChanged: {
        failed = false
        if (autoStartMode==="off" && tools.prefs.ready) forget()
    }
    onRequestImagesChanged: {
        if (agent.running) disconnectReader()
        if (active) reconcile.restart()
    }
    onLockedChanged: if (locked && autoStartMode !== "off") forget()
    readonly property bool hyprlandOff: hyprland && !setup.clipHyprland
    onHyprlandOffChanged: if (hyprlandOff && tools.prefs.ready && autoStartMode !== "off") forget()
    property bool ready: false
    property bool failed: false
    property bool stopping: false
    property bool connected: false
    readonly property bool canIncludeImages: available && Quickshell.env("ANANTA_CLIP_IMAGES") === "1"
    property bool images: false
    readonly property bool active: available && optedIn && !suspended && !failed && !erasing
    readonly property bool listening: active && !paused && !excluded
    property var entries: []
    property int serial: 0
    property int lastToken: 0
    property int epoch: 0
    property string copying: ""
    property string issue: ""

    function send(message: string): void {
        if (connected && !stopping) agent.write(message + "\n")
    }
    function clear(): void {
        entries = []
        copying = issue = ""
        if (!active) return
        send(paused ? "clear paused" : "clear")
        // Invalidate partial transfers, including pending thumbnails.
        if (listening) sync()
    }
    function remove(id: int): void {
        const item = entries.find(row => row.id === id)
        if (item?.key) send("remove " + item.key)
        entries = entries.filter(row => row.id !== id)
    }
    function erase(plan:var,includingPins:bool):void {
        if (!optedIn || suspended || tools.page!=="clipboard") return
        const ids=Rules.removalIds(plan,entries,includingPins)
        if (!ids.length) return
        if (plan.all && ids.length===entries.length) {clear();return}
        for (const row of entries)
            if (row.key && ids.includes(row.id)) send("remove "+row.key)
        entries=entries.filter(r=>!ids.includes(r.id))
    }
    function retain(next:var, dropped:var):void {
        const list=Rules.collect(entries,next,dropped,setup,Date.now())
        const kept=list.filter(item=>item.key).map(item=>item.key)
        for (const row of entries) {
            if (row.key && !dropped.includes(row.key) && !kept.includes(row.key)) send("remove "+row.key)
        }
        if (next && !list.some(row=>row.id===next.id)) {
            if (next.key && !dropped.includes(next.key)) send("remove "+next.key)
            issue="full"
        }
        if (next || list.length!==entries.length) entries=list
    }
    function pin(id:int):void {
        if (!active) return
        const item=entries.find(row=>row.id===id)
        if (!item) return
        if (item.key) send((item.pinned?"unpin ":"pin ")+item.key)
        const next=entries.map(row=>row.id===id?Object.assign({},row,{pinned:!row.pinned}):row)
        entries=Rules.collect(next,null,[],setup,Date.now())
        // Unpinning can expire both this row and other entries near the deadline.
        for (const old of next)
            if (old.key && !entries.some(r=>r.key===old.key)) send("remove "+old.key)
    }
    function enable(value: bool, includeImages: bool): void {
        if (value && !available) return
        const mode = !value ? "off" : includeImages && canIncludeImages ? "images" : "text"
        tools.prefs.setTune("clipAutoStart",mode)
    }
    function checkpoint(): void {
        if (!active || !restored || !sessionMemory || stopping) return
        const rows=entries.map(r=>[r.token,r.time,!!r.pinned])
        send("keep " + JSON.stringify([rows,paused,60000*setup.clipAge,!!setup.clipKeepPins,lastToken]))
    }
    onEntriesChanged: checkpoint()
    function forget(): void {
        lastFilter = ""
        erasing = true
        paused = false
        failed = false
        if (!stopping && !eraser.running) eraser.running = true
    }
    function disconnectReader(): void {
        ready = restored = sessionMemory = false
        reconcile.stop()
        startup.stop()
        entries = []
        restoring = []
        lastToken = 0
        copying = issue = ""
        if (agent.running && !stopping) {
            stopping = true
            agent.running = false
        }
    }
    function receive(line: string): void {
        if (!active || stopping) return
        let result
        try { result = JSON.parse(line) } catch (_) { return }
        if (result.event === "locked") {
            startup.stop()
            return
        }
        if (result.event === "resumed" && !restored) {
            startup.stop()
            sessionMemory = result.volatile === true
            paused = result.paused === true
            entries = restoring
            restoring = []
            retain(null, [])
            restored = true
            checkpoint()
            sync()
            return
        }
        if (result.event === "copied") {
            if (!copying || result.key !== copying) return
            copying = ""
            if (!result.ok) issue = "copy"
            else if (tools.page === "clipboard") tools.dismiss()
            return
        }
        const saved = !restored && result.saved===true
        if (!saved && (!restored || !listening || result.epoch !== epoch)) return
        if (result.event === "failed") { failed = true; return }
        if (result.event === "ready") {
            images = result.images
            startup.stop()
            ready = true
            return
        }
        if (!ready && !saved) return
        if (result.event === "too-large" || result.event === "invalid") { issue = result.event; return }
        let item
        if (result.event === "image" && images && /^[a-f0-9]{64}$/.test(result.key) &&
                result.preview?.startsWith("data:image/webp;base64,") && result.size <= 16777216) {
            item = {id: ++serial, key: result.key, time: Date.now(), preview: result.preview,
                format: result.mime.slice(6).toUpperCase(), size: result.size,
                width: result.width, height: result.height}
        } else if (result.event === "text") {
            const text = result.text
            if (typeof text !== "string" || text.length > 65536 || !text.trim() || text.includes("\u0000")) return
            item = {id: ++serial, text: text, time: Date.now()}
        } else return
        lastToken = item.token = result.token
        if (saved) {
            item.time = result.time
            item.pinned = !!result.pinned
            restoring.push(item)
            return
        }
        issue = ""
        retain(item,Array.isArray(result.dropped)?result.dropped:[])
    }
    function restore(id: int): void {
        if (tools.page !== "clipboard" || !active || copying) return
        const row = entries.find(item => item.id === id)
        if (!row) return
        issue = ""
        if (row.key) {
            copying = row.key
            send("copy " + row.key)
            return
        }
        // Qt uses the focused seat. Never simulate paste or use command line data.
        Quickshell.clipboardText = row.text
        tools.dismiss()
    }
    function sync(): void {
        if (!restored) return
        epoch++
        ready = false
        startup.stop()
        if (!active || !connected || stopping) return
        if (paused || excluded) send("pause")
        else {
            send("listen " + epoch)
            startup.restart()
        }
    }
    onPausedChanged: { checkpoint(); sync() }
    onExcludedChanged: if (active) sync()
    onActiveChanged: {
        if (active) reconcile.restart()
        else disconnectReader()
    }
    Process {
        id: eraser
        command: [(Quickshell.env("ANANTA_PYTHON") || "python3"), "-B", Quickshell.shellPath("clipboard.py"), "--clear-session"]
        onExited: code => {
            history.failed = code !== 0
            history.erasing = false
        }
    }
    Timer {
        id: reconcile
        interval: 10
        onTriggered: {
            if (history.active && !history.stopping && !agent.running) {
                history.images = history.requestImages
                agent.running = true
                startup.restart()
            }
        }
    }
    Timer {
        id: startup
        interval: 5000
        onTriggered: if (history.active && (!history.restored || (history.listening && !history.ready))) history.failed = true
    }
    Process {
        id: agent
        command: [(Quickshell.env("ANANTA_PYTHON") || "python3"), "-B", Quickshell.shellPath("clipboard.py")].concat(history.images ? ["--images"] : [])
        stdinEnabled: true
        onStarted: {
            history.connected = true
            history.send("resume")
        }
        stdout: SplitParser { onRead: line => history.receive(line) }
        onExited: code => {
            startup.stop()
            history.ready = history.connected = false
            if (history.stopping) {
                history.stopping = false
                if (history.erasing) eraser.running = true
                else if (history.active) reconcile.restart()
            } else if (history.active && code===75) {
                history.disconnectReader()
                reconcile.restart()
            } else if (history.active) history.failed = true
        }
    }
}
