// Pure JS checks for the daily Hyprland global-shortcut adapter.
// No Qt, display, compositor, IPC socket, network, personal config or hardware.
import test from "node:test"
import assert from "node:assert/strict"
import {readFileSync} from "node:fs"
import {runInNewContext} from "node:vm"

const routesUrl = new URL("../adapters/hyprland/DailyRoutes.js", import.meta.url)
const qmlUrl = new URL("../adapters/hyprland/DailyShortcuts.qml", import.meta.url)
const bridgeUrl = new URL("../adapters/hyprland/Shortcuts.qml", import.meta.url)
const routesSource = readFileSync(routesUrl, "utf8")
const qmlSource = readFileSync(qmlUrl, "utf8")
const bridgeSource = readFileSync(bridgeUrl, "utf8")
const R = {}
runInNewContext(routesSource, R, {filename: "DailyRoutes.js"})

const MANDATORY = [
    "overviewClipboardToggle", "overviewWorkspacesToggle", "overviewEmojiToggle",
    "settingsToggle", "sidebarLeftToggle", "sidebarRightToggle", "sessionToggle",
    "mediaControlsToggle", "regionScreenshot", "regionRecord",
    "wallpaperSelectorToggle", "toggleLightDark", "lock"
]
const OPTIONAL = ["barToggle", "overlayToggle", "cheatsheetToggle", "wallpaperSelectorRandom", "panelFamilyCycle", "launcherToggle"]

function makeTools(cfg = {}) {
    const calls = []
    const host = Object.assign({
        hyprlandDaily: true,
        expanded: false,
        folderDialog: false,
        compositor: {backend: "hyprland", role: "attached", identityValid: true, hyprlandDesktop: true},
        guard: {locked: false, secure: false}
    }, cfg.host || {})
    const prefs = Object.assign({
        barTheme: "material",
        dark: false,
        setOption(key, value) { calls.push(["setOption", key, value]); this[key] = value },
        darkFor(skin) { calls.push(["darkFor", skin]); return this.dark === true }
    }, cfg.prefs || {})
    const services = Object.assign({
        requestLock() { calls.push(["lock"]) }
    }, cfg.services || {})
    const tools = {
        calls, host, prefs, services,
        recording: cfg.recording === true,
        page: cfg.page || "",
        presented: cfg.presented || "",
        dashboard: cfg.dashboard === undefined ? null : cfg.dashboard,
        currentMenu: cfg.currentMenu === undefined ? null : cfg.currentMenu,
        unsavedNote: cfg.unsavedNote === true,
        action: cfg.action || function(key, pointer) { calls.push(["action", key, pointer]) },
        dismiss: cfg.dismiss || function() { calls.push(["dismiss"]); this.page = "" }
    }
    return tools
}

function noCalls(tools) {
    assert.deepEqual(tools.calls, [])
}

// Objects returned from the vm context have another realm's prototypes.
const plain = value => JSON.parse(JSON.stringify(value))

test("QML contract: invisible root, optional tools, objectName and ready gate", () => {
    assert.match(qmlSource, /pragma ComponentBehavior:\s*Bound/)
    assert.match(qmlSource, /\bItem\s*\{/)
    assert.match(qmlSource, /visible:\s*false/)
    assert.match(qmlSource, /property\s+var\s+tools\s*:\s*null/)
    assert.doesNotMatch(qmlSource, /required\s+property\s+var\s+tools/)
    assert.match(qmlSource, /objectName:\s*"daily-shortcuts"/)
    assert.match(qmlSource, /readonly\s+property\s+bool\s+ready:/)
    const readyStart = qmlSource.indexOf("readonly property bool ready")
    const readyEnd = qmlSource.indexOf("function trigger")
    assert.ok(readyStart > 0 && readyEnd > readyStart)
    const ready = qmlSource.slice(readyStart, readyEnd)
    assert.match(ready, /root\.registered/)
    assert.match(ready, /shortcuts\.count\s*===\s*Routes\.shortcuts\.length/)
    assert.match(ready, /searchHandler\.enabled/)
    assert.match(ready, /brightnessHandler\.enabled/)
    assert.match(qmlSource, /readonly\s+property\s+bool\s+registered:\s*Routes\.registered\(root\.tools\)/)
})

test("QML contract: GlobalShortcut appid quickshell only while daily flag is true", () => {
    assert.match(qmlSource, /import\s+QtQml\.Models/)
    assert.match(qmlSource, /import\s+Quickshell\.Hyprland/)
    assert.match(qmlSource, /import\s+"DailyRoutes\.js"\s+as\s+Routes/)
    assert.match(qmlSource, /Instantiator\s*\{/)
    assert.match(qmlSource, /delegate:\s*GlobalShortcut\s*\{/)
    assert.match(qmlSource, /appid:\s*"quickshell"/)
    assert.match(qmlSource, /name:\s*modelData\.name/)
    assert.match(qmlSource, /description:\s*modelData\.label/)
    assert.match(qmlSource, /model:\s*root\.registered\s*\?\s*Routes\.shortcuts\s*:\s*\[\]/)
    assert.match(qmlSource, /onPressed: if \(modelData.name !== "launcherToggle"\) root\.trigger\(modelData\.name\)/)
    assert.match(qmlSource, /name: "shell_launcher_tap"; onReleased: root.trigger\("launcherToggle"\)/)
    assert.equal(R.APPID, "quickshell")
    // No literal shortcut list or fallback registration inside the QML file.
    assert.doesNotMatch(qmlSource, /overviewClipboardToggle/)
    // Both IPC handlers are bound to the same registration gate.
    assert.equal((qmlSource.match(/enabled:\s*root\.registered/g) || []).length, 2)
})

test("QML contract: release tap toggles quickly without debounce or chord triggers", () => {
    const trigger = qmlSource.slice(
        qmlSource.indexOf("function trigger"),
        qmlSource.indexOf("function armEmoji")
    )
    assert.ok(trigger.length > 0)
    assert.doesNotMatch(trigger, /Date\.now|launcherShortcutAt|setTimeout|setInterval|\b800\b|\b250\b/)
    assert.match(qmlSource, /GlobalShortcut \{ appid: "ananta"; name: "shell_launcher_tap"; onReleased: root\.trigger\("launcherToggle"\) \}/)
    assert.match(qmlSource, /onPressed: if \(modelData\.name !== "launcherToggle"\) root\.trigger\(modelData\.name\)/)
    assert.match(qmlSource, /onReleased: if \(modelData\.name === "launcherToggle"\) root\.trigger\(modelData\.name\)/)
    let tools = makeTools()
    tools = makeTools({
        action(key, pointer) {
            tools.calls.push(["action", key, pointer])
            if (key === "menu") tools.page = "menu"
        },
        dismiss() {
            tools.calls.push(["dismiss"])
            tools.page = ""
        }
    })
    assert.equal(R.trigger(tools, "launcherToggle").ok, true)
    assert.equal(tools.page, "menu")
    assert.equal(R.trigger(tools, "launcherToggle").ok, true)
    assert.equal(tools.page, "")
    assert.deepEqual(tools.calls, [["action", "menu", false], ["dismiss"]])
})

test("QML contract: editor bridge skips the five daily-managed shortcuts", () => {
    const managed = ["shell_launcher", "shell_settings", "shell_wallpaper", "shell_bar", "shell_keys"]
    const guard = bridgeSource.match(
        /!\(bridge\.tools\.host\.hyprlandDaily && \[([^\]]*)\]\.includes\(f\.id\)\)/
    )
    assert.ok(guard, "missing daily duplicate guard")
    assert.deepEqual(JSON.parse("[" + guard[1] + "]"), managed)
    for (const name of managed) {
        assert.match(qmlSource, new RegExp(`name: "${name}"`))
    }
    const modelStart = bridgeSource.indexOf("model:(bridge.editor")
    const filter = bridgeSource.slice(modelStart, bridgeSource.indexOf("delegate:", modelStart))
    assert.match(filter, /bridge\.editor\?\.fields\.filter/)
    assert.match(filter, /originalCustomShortcuts/)
})

test("QML contract: launcher tap has a release receiver outside daily mode", () => {
    assert.match(bridgeSource, /model:\s*bridge\.tools\.host\.hyprlandDaily\s*\?\s*\[\]\s*:\s*\["shell_launcher_tap"\]/)
    assert.match(bridgeSource, /delegate:\s*GlobalShortcut\s*\{[\s\S]*?appid:\s*"ananta"[\s\S]*?name:\s*modelData[\s\S]*?onReleased:\s*bridge\.trigger\(bridge\.editor\?\.fields\.find\(f\s*=>\s*f\.id\s*===\s*"shell_launcher"\)\)/)
})

test("QML contract: IPC targets search.toggle and brightness increment/decrement", () => {
    assert.match(qmlSource, /import\s+Quickshell\.Io/)
    assert.match(qmlSource, /IpcHandler\s*\{[\s\S]*?target:\s*"search"[\s\S]*?function\s+toggle\(\)\s*:\s*void/)
    assert.match(qmlSource, /IpcHandler\s*\{[\s\S]*?target:\s*"brightness"[\s\S]*?function\s+increment\(\)\s*:\s*void/)
    assert.match(qmlSource, /IpcHandler\s*\{[\s\S]*?target:\s*"brightness"[\s\S]*?function\s+decrement\(\)\s*:\s*void/)
    assert.match(qmlSource, /Routes\.toggleSearch\(root\.tools\)/)
    assert.match(qmlSource, /Routes\.brightness\(root\.tools,\s*"increment"\)/)
    assert.match(qmlSource, /Routes\.brightness\(root\.tools,\s*"decrement"\)/)
})

test("Static safety: no TEST_ALIVE, processes, network, filesystem or compositor writes", () => {
    for (const source of [qmlSource, routesSource]) {
        assert.doesNotMatch(source, /TEST_ALIVE/)
        assert.doesNotMatch(source, /\bhyprctl\b|\/eval\b|hl\.bind|unbind|HL\.Dispatcher/)
        assert.doesNotMatch(source, /\bProcess\s*\{|execDetached|Quickshell\.exec|fetch\(|XMLHttpRequest|WebSocket/)
        assert.doesNotMatch(source, /HYPRLAND_INSTANCE_SIGNATURE|WAYLAND_DISPLAY|\.config\/hypr|\.cache\/quickshell/)
        assert.doesNotMatch(source, /readFile|writeFile|FileView|StdioCollector|Socket/)
    }
    assert.doesNotMatch(qmlSource, /Quickshell\.env\(/)
    assert.doesNotMatch(qmlSource, /\bShortcut\s*\{/) // only GlobalShortcut, no key grab
    assert.doesNotMatch(routesSource, /Qt\.|Quickshell|process\.|require\(|setTimeout|setInterval/)
    assert.doesNotMatch(routesSource, /^\s*(?:import|export)\s/m)
})

test("Shortcut table has every mandatory legacy name, unique valid identifiers and labels", () => {
    const names = R.shortcuts.map(s => s.name)
    assert.equal(new Set(names).size, names.length)
    for (const name of MANDATORY) assert.ok(names.includes(name), "missing " + name)
    for (const name of names) {
        assert.ok(MANDATORY.includes(name) || OPTIONAL.includes(name), "unexpected " + name)
        assert.match(name, /^[A-Za-z][A-Za-z0-9_]*$/)
        const spec = R.shortcuts.find(s => s.name === name)
        assert.equal(typeof spec.label, "string")
        assert.ok(spec.label.length >= 3 && spec.label.length <= 100)
    }
    for (const optional of OPTIONAL) assert.ok(names.includes(optional), "missing optional " + optional)
})

test("Registration is strictly gated on tools.host.hyprlandDaily === true", () => {
    const good = makeTools()
    assert.equal(R.registered(good), true)
    for (const value of [false, undefined, null, "true", 1, {}, []]) {
        const tools = makeTools()
        tools.host.hyprlandDaily = value
        assert.equal(R.registered(tools), false, "flag " + String(value))
    }
    assert.equal(R.registered(null), false)
    assert.equal(R.registered(undefined), false)
    assert.equal(R.registered({}), false)
    assert.equal(R.registered({host: null}), false)
    assert.equal(R.registered({host: {}}), false)
    // Identity is validated on activation, not used to register a shortcut.
    const invalid = makeTools()
    invalid.host.compositor.identityValid = false
    assert.equal(R.registered(invalid), true)
    assert.equal(R.allowed(invalid), false)
})

test("Trigger gate blocks lock, secure, preview, recording, invalid identity and missing host", () => {
    const cases = []
    let tools = makeTools(); tools.host.guard.locked = true; cases.push(["locked", tools])
    tools = makeTools(); tools.host.guard.secure = true; cases.push(["secure", tools])
    tools = makeTools(); tools.recording = true; cases.push(["recording", tools])
    tools = makeTools(); tools.page = "lock-preview"; cases.push(["lock-preview", tools])
    tools = makeTools(); tools.presented = "lock-preview"; cases.push(["lock-preview", tools])
    tools = makeTools(); tools.host.compositor.identityValid = false; cases.push(["identity", tools])
    tools = makeTools(); tools.host.compositor.identityValid = "true"; cases.push(["identity", tools])
    tools = makeTools(); tools.host.compositor = null; cases.push(["identity", tools])
    tools = makeTools(); tools.host.hyprlandDaily = false; cases.push(["daily", tools])
    tools = makeTools(); tools.host.guard = null; cases.push(["guard", tools])
    tools = makeTools(); delete tools.host; cases.push(["host", tools])
    cases.push(["tools", null])
    cases.push(["tools", undefined])
    for (const [reason, candidate] of cases) {
        assert.equal(R.blockedReason(candidate), reason)
        assert.equal(R.allowed(candidate), false)
        for (const spec of R.shortcuts) {
            const result = R.trigger(candidate, spec.name)
            assert.equal(result.ok, false, spec.name + " during " + reason)
            assert.equal(result.reason, reason)
        }
        assert.equal(R.toggleSearch(candidate).ok, false)
        assert.equal(R.brightness(candidate, "increment").ok, false)
        assert.equal(R.brightness(candidate, "decrement").ok, false)
        assert.equal(R.armEmoji(candidate), false)
        if (candidate && candidate.calls) noCalls(candidate)
    }
    // Guard values truthy in any form still block; booleans are not required.
    tools = makeTools(); tools.host.guard.locked = 1
    assert.equal(R.allowed(tools), false)
    tools = makeTools(); tools.host.guard.secure = "yes"
    assert.equal(R.allowed(tools), false)
})

test("Each mandatory shortcut maps to its real Ananta action", () => {
    const expected = {
        overviewClipboardToggle: ["action", "clipboard", false],
        overviewWorkspacesToggle: ["action", "workspace-overview", false],
        settingsToggle: ["action", "settings", false],
        sidebarLeftToggle: ["action", "controls", false],
        sidebarRightToggle: ["action", "notices", false],
        sessionToggle: ["action", "power-menu", false],
        mediaControlsToggle: ["action", "now", false],
        regionScreenshot: ["action", "region", false],
        regionRecord: ["action", "record-screen", false],
        wallpaperSelectorToggle: ["action", "wallpaper", false],
        wallpaperSelectorRandom: ["action", "wallpaper-random", false],
        panelFamilyCycle: ["action", "bar-style-cycle", false],
        lock: ["lock"],
        barToggle: ["action", "bar", false],
        overlayToggle: ["action", "dashboard", false],
        cheatsheetToggle: ["action", "keys", false],
        launcherToggle: ["action", "menu", false]
    }
    for (const [name, call] of Object.entries(expected)) {
        const tools = makeTools()
        const result = R.trigger(tools, name)
        assert.equal(result.ok, true, name)
        assert.equal(result.name, name)
        assert.equal(result.applied, 1)
        assert.deepEqual(tools.calls, [call], name)
    }
})

test("Emoji search opens the launcher search panel and defers the ':' prefix", () => {
    const tools = makeTools()
    const result = R.trigger(tools, "overviewEmojiToggle")
    assert.equal(result.ok, true)
    assert.equal(result.defer, "emoji")
    assert.deepEqual(tools.calls, [["action", "search", false]])
    // Before the panel is presented, arming is a harmless no-op.
    assert.equal(R.armEmoji(tools), false)
    tools.page = "search"
    tools.currentMenu = {query: ""}
    assert.equal(R.armEmoji(tools), true)
    assert.equal(tools.currentMenu.query, ":")
    // A repeated shortcut closes the same panel.
    tools.calls.length = 0
    const again = R.trigger(tools, "overviewEmojiToggle")
    assert.equal(again.ok, true)
    assert.deepEqual(tools.calls, [["dismiss"]])
    // QML schedules arming only for the deferred plan and rechecks the gate.
    assert.match(qmlSource, /result\.defer\s*===\s*"emoji"/)
    assert.match(qmlSource, /Qt\.callLater\(/)
    assert.match(qmlSource, /Routes\.armEmoji\(root\.tools\)/)
})

test("Deferred emoji arming revalidates gate, page and a writable query", () => {
    let tools = makeTools({page: "search", currentMenu: {query: ""}})
    tools.host.guard.secure = true
    assert.equal(R.armEmoji(tools), false)
    assert.equal(tools.currentMenu.query, "")
    tools = makeTools({page: "menu", currentMenu: {query: ""}})
    assert.equal(R.armEmoji(tools), false)
    assert.equal(tools.currentMenu.query, "")
    tools = makeTools({page: "search", currentMenu: null})
    assert.equal(R.armEmoji(tools), false)
    tools = makeTools({page: "search", currentMenu: {query: 7}})
    assert.equal(R.armEmoji(tools), false)
    const readonly = {}
    Object.defineProperty(readonly, "query", {get() { return "" }, set() { throw new Error("readonly") }})
    tools = makeTools({page: "search", currentMenu: readonly})
    assert.equal(R.armEmoji(tools), false)
    tools = makeTools({page: "search", recording: true, currentMenu: {query: ""}})
    assert.equal(R.armEmoji(tools), false)
    tools = makeTools({page: "search", currentMenu: {query: ""}})
    tools.page = "lock-preview"
    assert.equal(R.armEmoji(tools), false)
})

test("toggleLightDark follows the bar themeMode logic and toggles both directions", () => {
    let tools = makeTools({prefs: {dark: false}})
    let result = R.trigger(tools, "toggleLightDark")
    assert.equal(result.ok, true)
    assert.deepEqual(tools.calls, [["darkFor", "material"], ["setOption", "settingsTone", "dark"]])
    assert.equal(tools.prefs.settingsTone, "dark")

    tools = makeTools({prefs: {dark: true, barTheme: "fluent"}})
    result = R.trigger(tools, "toggleLightDark")
    assert.equal(result.ok, true)
    assert.deepEqual(tools.calls, [["darkFor", "fluent"], ["setOption", "settingsTone", "light"]])
    assert.equal(tools.prefs.settingsTone, "light")

    for (const prefs of [null, {}, {darkFor: () => true}, {setOption: () => {}}, {darkFor() { throw new Error("x") }, setOption() {}}]) {
        tools = makeTools()
        tools.prefs = prefs
        result = R.trigger(tools, "toggleLightDark")
        assert.equal(result.ok, false)
        assert.equal(result.reason, "unavailable")
        noCalls(tools)
    }
})

test("Super+Tab switches from a normal menu to workspaces and toggles only that board", () => {
    for (const view of ["Launcher", "SpaceLauncher"]) {
        const tools = makeTools({page:"menu", presented:"menu"})
        tools.menuView = view
        assert.equal(R.trigger(tools, "overviewWorkspacesToggle").ok, true)
        assert.deepEqual(tools.calls, view === "SpaceLauncher" ? [["dismiss"]] : [["action", "workspace-overview", false]])
    }
})

test("Repeated shortcut toggles panels closed with dismiss instead of reopening", () => {
    const panels = [
        ["overviewClipboardToggle", "clipboard"],
        ["sidebarLeftToggle", "controls"],
        ["sidebarRightToggle", "notices"],
        ["sessionToggle", "power-menu"],
        ["wallpaperSelectorToggle", "wallpaper"],
        ["overlayToggle", "dashboard"]
    ]
    for (const [name, page] of panels) {
        const tools = makeTools({page, presented: page})
        const result = R.trigger(tools, name)
        assert.equal(result.ok, true, name)
        assert.deepEqual(tools.calls, [["dismiss"]], name)
        assert.equal(tools.page, "", name)
    }
    // Media closes only when the dashboard is on its music tab.
    let tools = makeTools({page: "dashboard", dashboard: {tab: "music"}})
    assert.equal(R.trigger(tools, "mediaControlsToggle").ok, true)
    assert.deepEqual(tools.calls, [["dismiss"]])
    tools = makeTools({page: "dashboard", dashboard: {tab: "home"}})
    assert.equal(R.trigger(tools, "mediaControlsToggle").ok, true)
    assert.deepEqual(tools.calls, [["action", "now", false]])
    // Capture routes always go through DesktopTools' own cancel/finish/toggle.
    for (const [name, action] of [["regionScreenshot", "region"], ["regionRecord", "record-screen"]]) {
        tools = makeTools({page: "capture", presented: "capture"})
        assert.equal(R.trigger(tools, name).ok, true)
        assert.deepEqual(tools.calls, [["action", action, false]])
    }
})

test("Launcher shortcut closes menu or search and otherwise opens the menu", () => {
    const menu = makeTools({page: "menu", presented: "menu"})
    const menuResult = R.trigger(menu, "launcherToggle")
    assert.equal(menuResult.ok, true)
    assert.equal(menuResult.name, "launcherToggle")
    assert.equal(menuResult.applied, 1)
    assert.deepEqual(menu.calls, [["dismiss"]])
    const search = makeTools({page: "search", presented: "search"})
    const searchResult = R.trigger(search, "launcherToggle")
    assert.equal(searchResult.ok, true)
    assert.equal(searchResult.name, "launcherToggle")
    assert.equal(searchResult.applied, 1)
    assert.deepEqual(search.calls, [["dismiss"]])
})

test("Settings and cheatsheet toggle expanded carefully without discarding drafts", () => {
    for (const name of ["settingsToggle", "cheatsheetToggle"]) {
        const tools = makeTools({host: {expanded: true}})
        tools.host.draft = {values: {general_gaps_in: 9}, modified: 1}
        const result = R.trigger(tools, name)
        assert.equal(result.ok, true, name)
        assert.deepEqual(tools.calls, [], name)
        assert.equal(tools.host.expanded, false, name)
        assert.deepEqual(tools.host.draft, {values: {general_gaps_in: 9}, modified: 1})
        // Reopening goes through the existing action, never a reset.
        tools.host.expanded = false
        assert.equal(R.trigger(tools, name).ok, true, name)
        assert.deepEqual(tools.calls, [["action", name === "settingsToggle" ? "settings" : "keys", false]])
    }
    // An open file dialog is not dismissed by either shortcut.
    for (const name of ["settingsToggle", "cheatsheetToggle"]) {
        const tools = makeTools({host: {expanded: true, folderDialog: true}})
        const result = R.trigger(tools, name)
        assert.equal(result.ok, false)
        assert.equal(result.reason, "dialog")
        assert.equal(tools.host.expanded, true)
        noCalls(tools)
    }
    // An unrelated panel shortcut never dismisses an unsaved note editor.
    const note = makeTools({page: "notepad", presented: "notepad", unsavedNote: true})
    assert.equal(R.trigger(note, "overviewClipboardToggle").ok, true)
    assert.deepEqual(note.calls, [["action", "clipboard", false]])
    note.calls.length = 0
    assert.equal(R.toggleSearch(note).ok, true)
    assert.deepEqual(note.calls, [["action", "menu", false]])
})

test("lock calls the real requestLock route only when the gate allows", () => {
    const tools = makeTools()
    const result = R.trigger(tools, "lock")
    assert.equal(result.ok, true)
    assert.deepEqual(tools.calls, [["lock"]])
    const missing = makeTools()
    missing.services = {}
    assert.equal(R.trigger(missing, "lock").ok, false)
    assert.equal(R.trigger(missing, "lock").reason, "unavailable")
    const throwing = makeTools({services: {requestLock() { throw new Error("no lock") }}})
    const failed = R.trigger(throwing, "lock")
    assert.equal(failed.ok, false)
    assert.equal(failed.reason, "unavailable")
})

test("IPC search.toggle behaves like Super and respects the same gates", () => {
    let tools = makeTools()
    assert.equal(R.toggleSearch(tools).ok, true)
    assert.deepEqual(tools.calls, [["action", "menu", false]])
    for (const page of ["menu", "search"]) {
        tools = makeTools({page, presented: page})
        assert.equal(R.toggleSearch(tools).ok, true)
        assert.deepEqual(tools.calls, [["dismiss"]])
        assert.equal(tools.page, "")
    }
    tools = makeTools()
    tools.host.guard.locked = true
    assert.equal(R.toggleSearch(tools).ok, false)
    noCalls(tools)
    tools = makeTools({page: "lock-preview"})
    assert.equal(R.toggleSearch(tools).ok, false)
    noCalls(tools)
    tools = makeTools({recording: true})
    assert.equal(R.toggleSearch(tools).ok, false)
    noCalls(tools)
    tools = makeTools()
    tools.host.compositor.identityValid = false
    assert.equal(R.toggleSearch(tools).ok, false)
    noCalls(tools)
    assert.equal(R.toggleSearch(null).ok, false)
    assert.equal(R.toggleSearch({}).ok, false)
})

test("IPC brightness increments and decrements through the existing brightness actions", () => {
    let tools = makeTools({page: "controls"})
    assert.equal(R.brightness(tools, "increment").ok, true)
    assert.deepEqual(tools.calls, [["action", "brightness-up", false]])
    tools = makeTools({page: "controls"})
    assert.equal(R.brightness(tools, "decrement").ok, true)
    assert.deepEqual(tools.calls, [["action", "brightness-down", false]])
    tools = makeTools()
    for (const bad of ["", "up", "down", "increment ", null, undefined, 1]) {
        const result = R.brightness(tools, bad)
        assert.equal(result.ok, false)
        assert.equal(result.reason, "unknown")
    }
    noCalls(tools)
    for (const mutate of [
        t => { t.host.guard.secure = true },
        t => { t.recording = true },
        t => { t.page = "lock-preview" },
        t => { t.host.hyprlandDaily = false },
        t => { t.host.compositor.identityValid = false }
    ]) {
        tools = makeTools()
        mutate(tools)
        assert.equal(R.brightness(tools, "increment").ok, false)
        assert.equal(R.brightness(tools, "decrement").ok, false)
        noCalls(tools)
    }
})

test("Missing methods, throwing tool methods and malformed names fail closed without throwing", () => {
    for (const bad of [null, undefined, 0, "x", [], {}]) {
        assert.equal(R.registered(bad), false)
        assert.equal(R.allowed(bad), false)
        assert.equal(R.trigger(bad, "lock").ok, false)
        assert.equal(R.toggleSearch(bad).ok, false)
        assert.equal(R.brightness(bad, "increment").ok, false)
        assert.equal(R.armEmoji(bad), false)
    }
    for (const name of ["", null, undefined, 42, {}, "__proto__", "toString", "test_alive", "TEST_ALIVE"]) {
        const tools = makeTools()
        const result = R.trigger(tools, name)
        assert.equal(result.ok, false)
        assert.equal(result.reason, "unknown")
        noCalls(tools)
    }
    // Every effect fails closed if the corresponding tool method is absent or throws.
    let tools = makeTools()
    delete tools.action
    assert.equal(R.trigger(tools, "overviewClipboardToggle").ok, false)
    assert.equal(R.trigger(tools, "overviewClipboardToggle").reason, "unavailable")
    tools = makeTools({action() { throw new Error("action failed") }})
    assert.equal(R.trigger(tools, "overviewClipboardToggle").ok, false)
    tools = makeTools()
    delete tools.dismiss
    tools.page = "clipboard"
    assert.equal(R.trigger(tools, "overviewClipboardToggle").ok, false)
    tools = makeTools({dismiss() { throw new Error("dismiss failed") }, page: "clipboard"})
    assert.equal(R.trigger(tools, "overviewClipboardToggle").ok, false)
    tools = makeTools({prefs: {setOption() { throw new Error("save failed") }}})
    assert.equal(R.trigger(tools, "toggleLightDark").ok, false)
    tools = makeTools({action() { throw new Error("action failed") }})
    assert.equal(R.toggleSearch(tools).ok, false)
    assert.equal(R.brightness(tools, "increment").ok, false)
})

test("Pure planning does not mutate tools; execution applies exactly the planned effects", () => {
    const tools = makeTools({page: "dashboard", dashboard: {tab: "music"}})
    const planned = R.plan(tools, "mediaControlsToggle")
    assert.equal(planned.ok, true)
    assert.deepEqual(plain(planned.effects), [{kind: "dismiss"}])
    assert.deepEqual(tools.calls, [])
    const settings = makeTools({host: {expanded: true}})
    const closePlan = R.plan(settings, "settingsToggle")
    assert.deepEqual(plain(closePlan.effects), [{kind: "expanded", value: false}])
    assert.equal(settings.host.expanded, true)
    assert.deepEqual(settings.calls, [])
    // Trigger through a throwing lock never reports success after partial work.
    const locked = makeTools({services: {requestLock() { throw new Error("x") }}})
    const failed = R.trigger(locked, "lock")
    assert.equal(failed.ok, false)
    assert.equal(failed.applied, 0)
})
