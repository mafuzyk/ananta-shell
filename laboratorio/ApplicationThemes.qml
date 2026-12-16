pragma ComponentBehavior: Bound
import QtQuick
import Quickshell
import Quickshell.Io
import "Looks.js" as Looks

// Local, reversible icon overrides. The helper authorizes its own roots and
// resolves the selected theme, parent themes and hicolor. System icons and
// Ananta's original mark are never written to or remapped on disk.
Scope {
    id: catalog
    required property var host
    required property var entries
    readonly property var context: host.compositor
    readonly property bool allowed: host.profile.ready && !host.guard.locked && !host.guard.secure &&
        (!!context?.identityValid || (!host.desktopMode && context?.requested === false && context?.role === "editor"))
    readonly property string authority: JSON.stringify([allowed, context?.backend, context?.role,
                                                       context?.generation, context?.identityValid])
    readonly property string selected: host.profile.setup?.appIconTheme || ""
    readonly property var names: allowed && Looks.themeId(selected) ?
        Looks.themeIconNames(entries) : []
    readonly property bool busy: debounce.running || request.active
    property bool ready: false
    property bool listed: false
    property var themes: []
    property var icons: ({})
    property string error: ""
    property var building: ({})
    property int offset: 0
    property var job: null

    function pathFor(name: string): string {
        return allowed && selected && Object.prototype.hasOwnProperty.call(icons, name) ? icons[name] : ""
    }
    function cancel(): void {
        debounce.stop()
        request.active = false
        job = null
        building = {}
        offset = 0
        error = ""
    }
    function resolve(): void {
        if (!ready) return
        cancel()
        icons = {}
        if (allowed && names.length) debounce.restart()
        else if (allowed && selected) error = "no-match"
    }
    function discover(): void {
        if (!allowed || busy) return
        error = ""
        job = {action:"list"}
        request.active = true
    }
    function fail(reason: string): void {
        const listing = job?.action === "list"
        cancel()
        if (listing) { themes = []; listed = false }
        else icons = {}
        error = reason
    }
    onAuthorityChanged: {
        listed = false
        themes = []
        resolve()
    }
    onNamesChanged: resolve()
    Component.onCompleted: { ready = true; resolve() }

    Timer {
        id: debounce
        interval: 110
        onTriggered: {
            if (!catalog.allowed || !catalog.names.length) return
            catalog.job = {action:"resolve", theme:catalog.selected,
                           names:catalog.names.slice(catalog.offset, catalog.offset + 128), size:48}
            request.active = true
        }
    }
    Timer {
        running: request.active
        interval: 6500
        onTriggered: catalog.fail("error")
    }
    Loader {
        id: request
        active: false
        onLoaded: item.running = true
        onStatusChanged: if (status === Loader.Error) catalog.fail("error")
        sourceComponent: Component {
            Process {
                id: worker
                command: [(Quickshell.env("ANANTA_PYTHON") || "python3"), "-ISB", Quickshell.shellPath("icon_themes.py")]
                stdinEnabled: true
                stdout: StdioCollector {id: reply; waitForEnd:true}
                onStarted: {
                    if (request.item === worker && catalog.allowed && catalog.job)
                        write(JSON.stringify(catalog.job) + "\n")
                    stdinEnabled = false
                }
                onExited: (code, signal) => {
                    if (request.item !== worker || !catalog.allowed || !catalog.job) return
                    let data = null
                    try { data = JSON.parse(reply.text) } catch (_) {}
                    if (code !== 0 || signal !== 0 || data?.ok !== true) {
                        catalog.fail(data?.reason === "theme-not-found" ? "missing" : "error")
                        return
                    }
                    const task = catalog.job
                    if (task.action === "list" && (!Array.isArray(data.icons) || data.icons.length > 256)) {
                        catalog.fail("error")
                        return
                    }
                    request.active = false
                    catalog.job = null
                    if (task.action === "list") {
                        const seen = new Set()
                        catalog.themes = data.icons.filter(t => {
                            if (!Looks.themeId(t?.id) || seen.has(t.id) || typeof t.name !== "string" ||
                                !t.name.trim() || t.name.length > 160) return false
                            seen.add(t.id)
                            return true
                        })
                        catalog.listed = true
                        if (!catalog.themes.length) catalog.error = "empty"
                        if (catalog.selected) {
                            if (catalog.themes.some(t => t.id === catalog.selected)) catalog.resolve()
                            else { catalog.icons = {}; catalog.error = "missing" }
                        }
                        return
                    }
                    const subset = Looks.iconBatch(data.paths, task.names)
                    if (!subset) { catalog.fail("error"); return }
                    Object.assign(catalog.building, subset)
                    catalog.offset += task.names.length
                    if (catalog.offset < catalog.names.length) { debounce.restart(); return }
                    catalog.icons = catalog.building
                    catalog.building = {}
                    if (!Object.keys(catalog.icons).length) catalog.error = "no-match"
                }
            }
        }
    }
}
