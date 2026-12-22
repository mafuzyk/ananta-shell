// Run from laboratorio with:
//   env -i HOME=/nonexistent PATH=/usr/bin:/bin LC_ALL=C.UTF-8 MAFU_NESTED=1 \
//     node --jitless --max-old-space-size=48 --test tests/test_dock_rules.mjs
// Pure rules: no Qt, display, session, filesystem data, network or IPC.
import test from "node:test"
import assert from "node:assert/strict"
import {readFileSync} from "node:fs"
import {runInNewContext} from "node:vm"

const source = readFileSync(new URL("../DockRules.js", import.meta.url), "utf8")
const dock = {}
runInNewContext(source, dock, {filename: "DockRules.js"})

const plain = value => JSON.parse(JSON.stringify(value))
const near = (actual, expected, epsilon = 1e-6) => {
    assert.ok(Math.abs(actual - expected) <= epsilon, `${actual} != ${expected}`)
}
const inside = (rect, panel) => {
    assert.ok(rect.x >= -1e-6 && rect.y >= -1e-6, `negative origin ${JSON.stringify(rect)}`)
    assert.ok(rect.x + rect.width <= panel.width + 1e-6, `x overflow ${JSON.stringify(rect)} > ${panel.width}`)
    assert.ok(rect.y + rect.height <= panel.height + 1e-6, `y overflow ${JSON.stringify(rect)} > ${panel.height}`)
}
const overlap = (a, b) =>
    a.x < b.x + b.width - 1e-6 && b.x < a.x + a.width - 1e-6 &&
    a.y < b.y + b.height - 1e-6 && b.y < a.y + a.height - 1e-6

const lookup = id => id === "org.example.mail" ? {id: "org.gnome.Evolution"} : null
const win = (appId, extra = {}) => ({appId, title: appId, activated: false, ...extra})

test("Qt 6 pure JS compatibility and forbidden primitives guard", () => {
    for (const name of ["settings", "defaults", "pinList", "stripKeys", "defaultsFor", "sameApp",
        "activeOf", "screenNames", "windowOnScreen", "outputAllowed", "buildItems", "magnification",
        "scaleAt", "wheelStep", "itemsPerSpan", "clampOffset", "frame", "layout", "edge", "vertical",
        "surfaceOrigin", "motionMs", "motionSpeed"]) assert.equal(typeof dock[name], "function", name)
    assert.equal(/^\s*\.pragma\b/m.test(source), false)
    assert.equal(/^\s*(?:export|import)\b/m.test(source), false)
    assert.equal(/\beval\s*\(/.test(source), false)
    assert.equal(/\bFunction\b/.test(source), false)
    assert.equal(/XMLHttpRequest|WebSocket|require\s*\(/.test(source), false)
})

test("Settings read prefs.setup with ?? fallbacks and defaults preserved", () => {
    assert.deepEqual(plain(dock.settings(undefined)), plain(dock.defaults()))
    assert.deepEqual(plain(dock.settings({})), {
        spacing: 5, padding: 8, magnify: 100, cascade: true, limit: 14, scroll: true,
        showRunning: true, indicators: true, focusRunning: true, onlyScreen: false,
        background: true, opacity: 95, delay: 520, tooltips: true
    })
    const custom = dock.settings({
        dockSpacing: 0, dockPadding: 24, dockMagnify: 180, dockCascade: false, dockLimit: 40,
        dockScroll: false, dockShowRunning: false, dockIndicators: false, dockFocusRunning: false,
        dockOnlyScreen: true, dockBackground: false, dockOpacity: 10, dockDelay: 0, dockTooltips: false
    })
    assert.equal(custom.spacing, 0)
    assert.equal(custom.padding, 24)
    assert.equal(custom.magnify, 180)
    assert.equal(custom.cascade, false)
    assert.equal(custom.limit, 40)
    assert.equal(custom.scroll, false)
    assert.equal(custom.showRunning, false)
    assert.equal(custom.indicators, false)
    assert.equal(custom.focusRunning, false)
    assert.equal(custom.onlyScreen, true)
    assert.equal(custom.background, false)
    assert.equal(custom.opacity, 10)
    assert.equal(custom.delay, 0)
    assert.equal(custom.tooltips, false)
})

test("Settings clamp ranges, keep zero valid and accept false as zero only when numeric", () => {
    const clamped = dock.settings({
        dockSpacing: 99, dockPadding: -3, dockMagnify: 99, dockLimit: 1, dockOpacity: 0,
        dockDelay: 9999, dockScroll: 0, dockCascade: null, dockTooltips: undefined
    })
    assert.equal(clamped.spacing, 24)
    assert.equal(clamped.padding, 0)
    assert.equal(clamped.magnify, 100)
    assert.equal(clamped.limit, 3)
    assert.equal(clamped.opacity, 10)
    assert.equal(clamped.delay, 3000)
    assert.equal(clamped.scroll, false)
    assert.equal(clamped.cascade, true)
    assert.equal(clamped.tooltips, true)
    const zero = dock.settings({dockSpacing: 0, dockPadding: 0, dockDelay: 0, dockMagnify: false, dockCascade: false})
    assert.equal(zero.spacing, 0)
    assert.equal(zero.padding, 0)
    assert.equal(zero.delay, 0)
    assert.equal(zero.magnify, 100)
    assert.equal(zero.cascade, false)
    const garbage = dock.settings({dockSpacing: "nope", dockPadding: "", dockLimit: "12", dockOpacity: Infinity})
    assert.equal(garbage.spacing, 5)
    assert.equal(garbage.padding, 8)
    assert.equal(garbage.limit, 12)
    assert.equal(garbage.opacity, 95)
})

test("Legacy dockRunning stays honoured when dockShowRunning is absent, new key wins otherwise", () => {
    assert.equal(dock.settings({}, {dockRunning: false}).showRunning, false)
    assert.equal(dock.settings({}, {dockRunning: true}).showRunning, true)
    assert.equal(dock.settings({dockShowRunning: false}, {dockRunning: true}).showRunning, false)
    assert.equal(dock.settings({dockShowRunning: true}, {dockRunning: false}).showRunning, true)
})

test("Per-output filter uses prefs.onDisplay('dockOutputs', name) and never hides without data", () => {
    const calls = []
    const prefs = {
        onDisplay(key, name) {
            calls.push([key, name])
            return name === "DP-1"
        }
    }
    assert.equal(dock.outputAllowed(prefs, "DP-1"), true)
    assert.equal(dock.outputAllowed(prefs, "HDMI-A-1"), false)
    assert.deepEqual(calls[0], ["dockOutputs", "DP-1"])
    assert.equal(dock.outputAllowed({}, "DP-1"), true)
    assert.equal(dock.outputAllowed({onDisplay() { throw new Error("broken") }}, "DP-1"), true)
    assert.equal(dock.outputAllowed({setup: {dockOutputs: "DP-1, eDP-1"}}, "eDP-1"), true)
    assert.equal(dock.outputAllowed({setup: {dockOutputs: "DP-1, eDP-1"}}, "HDMI-A-1"), false)
    assert.equal(dock.outputAllowed({setup: {dockOutputs: ""}}, "HDMI-A-1"), true)
})

test("Edges accept four sides and default safely", () => {
    assert.equal(dock.edge("top"), "top")
    assert.equal(dock.edge("bottom"), "bottom")
    assert.equal(dock.edge("left"), "left")
    assert.equal(dock.edge("right"), "right")
    assert.equal(dock.edge("diagonal"), "bottom")
    assert.equal(dock.edge(undefined), "bottom")
    assert.equal(dock.vertical("left"), true)
    assert.equal(dock.vertical("right"), true)
    assert.equal(dock.vertical("top"), false)
    assert.equal(dock.vertical("bottom"), false)
    assert.equal(dock.vertical("nope"), false)
})

test("Dock surface origin mirrors layer-shell anchors and margins on every edge", () => {
    const screen = {screenWidth: 1920, screenHeight: 1080, width: 400, height: 64}
    const anchors = (left, right, top, bottom) => ({left, right, top, bottom})
    const margins = {left: 5, right: 7, top: 11, bottom: 13}
    // Compact: one edge anchored, centered on the cross axis; only anchored margins count.
    assert.deepEqual(plain(dock.surfaceOrigin({...screen, anchors: anchors(false, false, false, true), margins})),
        {x: (1920 - 400) / 2, y: 1080 - 64 - 13})
    assert.deepEqual(plain(dock.surfaceOrigin({...screen, anchors: anchors(false, false, true, false), margins})),
        {x: (1920 - 400) / 2, y: 11})
    assert.deepEqual(plain(dock.surfaceOrigin({...screen, anchors: anchors(true, false, false, false), margins})),
        {x: 5, y: (1080 - 64) / 2})
    assert.deepEqual(plain(dock.surfaceOrigin({...screen, anchors: anchors(false, true, false, false), margins})),
        {x: 1920 - 400 - 7, y: (1080 - 64) / 2})
    // Full bar: stretched along the anchored edge and flush to its margin.
    assert.deepEqual(plain(dock.surfaceOrigin({...screen, anchors: anchors(true, true, false, true), margins})),
        {x: 5, y: 1080 - 64 - 13})
    assert.deepEqual(plain(dock.surfaceOrigin({...screen, anchors: anchors(true, true, true, false), margins})),
        {x: 5, y: 11})
    assert.deepEqual(plain(dock.surfaceOrigin({...screen, anchors: anchors(true, false, true, true), margins})),
        {x: 5, y: 11})
    assert.deepEqual(plain(dock.surfaceOrigin({...screen, anchors: anchors(false, true, true, true), margins})),
        {x: 1920 - 400 - 7, y: 11})
    // No anchors: centered on both axes, ignoring margins on unanchored axes.
    assert.deepEqual(plain(dock.surfaceOrigin({...screen, anchors: anchors(false, false, false, false), margins})),
        {x: (1920 - 400) / 2, y: (1080 - 64) / 2})
    assert.deepEqual(plain(dock.surfaceOrigin({...screen})), {x: (1920 - 400) / 2, y: (1080 - 64) / 2})
    // Malformed input stays finite and safe for previews/tests.
    for (const bad of [null, undefined, {}, "x", {screenWidth: NaN, screenHeight: Infinity, width: -1, height: "bad"}]) {
        const origin = dock.surfaceOrigin(bad)
        assert.ok(Number.isFinite(origin.x) && Number.isFinite(origin.y), String(bad))
    }
    assert.deepEqual(plain(dock.surfaceOrigin(null)), {x: 0, y: 0})
})

test("Dock auto-hide tracks pointer hover over the raised surface, not only the resting handle", () => {
    const appDock = readFileSync(new URL("../AppDock.qml", import.meta.url), "utf8")
    assert.equal((appDock.match(/HoverHandler\s*\{/g) || []).length, 2, "handle + raised ancestor hover handlers")
    const surfaceHandler = appDock.indexOf("id:surfaceHovering")
    const hit = appDock.indexOf("id:hit")
    assert.ok(surfaceHandler >= 0, "missing surfaceHovering handler")
    assert.ok(hit > surfaceHandler, "surfaceHovering must live on an ancestor outside hit")
    assert.match(appDock, /property bool surfaceHovered:\s*false/)
    assert.match(appDock, /readonly property bool raised:[^\n]*hovering\.hovered[^\n]*surfaceHovered[^\n]*closing\.running/)
    const updateClosing = appDock.match(/function updateClosing\(\):\s*void\s*\{([\s\S]*?)\n    \}/)
    assert.ok(updateClosing, "missing updateClosing helper")
    assert.match(updateClosing[1], /if \(hovering\.hovered \|\| surfaceHovered \|\| !visible\) closing\.stop\(\)/)
    assert.match(updateClosing[1], /else if \(automatic\) closing\.restart\(\)/)
    assert.doesNotMatch(updateClosing[1], /automatic && raised/) // leaving must start the hide delay even after raised recalculates to false
    const surfaceBlock = appDock.slice(surfaceHandler, hit)
    assert.match(surfaceBlock, /onHoveredChanged:[\s\S]*?if \(!dock\.raised\) return[\s\S]*?dock\.surfaceHovered = hovered[\s\S]*?dock\.updateClosing\(\)/)
    assert.match(appDock, /onRaisedChanged:\s*\{[\s\S]*?if \(raised\)[\s\S]*?surfaceHovered = surfaceHovering\.hovered[\s\S]*?else \{[\s\S]*?surfaceHovered = false/)
    assert.match(appDock, /onVisibleChanged:if \(!visible\) \{[\s\S]*?surfaceHovered = false[\s\S]*?closing\.stop\(\)/)
})

test("Grouping keeps pinned apps first, groups their windows and lists unpinned windows", () => {
    const pins = [{id: "app:org.gnome.Evolution", name: "Mail"}, {id: "files", name: "Files"}]
    const windows = [
        win("org.example.mail", {screens: [{name: "DP-1"}]}),
        win("org.gnome.Evolution"),
        win("org.quickshell"),
        win("org.example.other"),
        win("org.example.mail", {screens: [{name: "HDMI-A-1"}]})
    ]
    const items = dock.buildItems(pins, windows, {active: windows[0], lookup, session: false, showRunning: true})
    assert.deepEqual(plain(items.map(i => i.kind)), ["pin", "pin", "window"])
    assert.equal(items[0].key, "pin:app:org.gnome.Evolution")
    assert.equal(items[0].count, 3)
    assert.equal(items[0].multiple, true)
    assert.equal(items[0].running, true)
    assert.equal(items[0].windows[0], windows[0])
    assert.equal(items[0].windows[1], windows[1])
    // Lookup matches the heuristic id for the first window, direct appId for the other two.
    assert.equal(items[0].active, windows[0])
    assert.equal(items[1].count, 0)
    assert.equal(items[1].running, false)
    assert.equal(items[1].multiple, false)
    assert.equal(items[2].win, windows[3])
    assert.equal(items[2].active, null)
    assert.equal(items[2].running, true)
    // org.quickshell windows stay hidden outside a session, unless the session flag is true.
    assert.equal(items.some(i => i.win && i.win.appId === "org.quickshell"), false)
    const session = dock.buildItems(pins, windows, {lookup, session: true})
    assert.equal(session.filter(i => i.kind === "window").length, 2)
    assert.ok(session.some(i => i.win && i.win.appId === "org.quickshell"))
})

test("Grouping hides running apps when showRunning is off but keeps siblings for focus", () => {
    const pins = [{id: "app:org.example.mail"}]
    const windows = [win("org.example.mail"), win("org.example.other")]
    const hidden = dock.buildItems(pins, windows, {lookup, showRunning: false})
    assert.equal(hidden.length, 1)
    assert.equal(hidden[0].kind, "pin")
    assert.equal(hidden[0].windows.length, 1)
    assert.equal(hidden[0].running, false)
    const launcher = dock.buildItems([], windows, {lookup, launcher: true, trash: {id: "trash"}, menu: true, showRunning: true})
    assert.deepEqual(plain(launcher.map(i => i.kind)), ["launcher", "window", "window", "trash", "menu"])
    assert.equal(launcher[0].windows.length, 0)
    assert.equal(launcher[3].key, "pin:trash")
    assert.equal(launcher[4].key, "menu")
})

test("Active window prefers the compositor active, then the activated window", () => {
    const a = win("a"), b = win("b", {activated: true}), c = win("c")
    assert.equal(dock.activeOf([a, b, c], c), c)
    assert.equal(dock.activeOf([a, b], c), b)
    assert.equal(dock.activeOf([a], null), null)
    assert.equal(dock.activeOf([], a), null)
})

test("Per-screen window filtering uses real screen data and keeps windows with unknown screens", () => {
    const onLeft = win("a", {screens: [{name: "DP-1"}, {name: "DP-2"}]})
    const onRight = win("b", {screens: [{name: "HDMI-A-1"}]})
    const monitor = win("c", {monitor: {name: "DP-1"}})
    const plainWin = win("d")
    const stringScreen = win("e", {screen: "HDMI-A-1"})
    assert.deepEqual(plain(dock.screenNames(onLeft)), ["DP-1", "DP-2"])
    assert.deepEqual(plain(dock.screenNames(monitor)), ["DP-1"])
    assert.deepEqual(plain(dock.screenNames(plainWin)), [])
    assert.equal(dock.windowOnScreen(onRight, "DP-1", false), true)
    assert.equal(dock.windowOnScreen(onRight, "DP-1", true), false)
    assert.equal(dock.windowOnScreen(onLeft, "DP-1", true), true)
    assert.equal(dock.windowOnScreen(monitor, "DP-1", true), true)
    assert.equal(dock.windowOnScreen(plainWin, "DP-1", true), true)
    assert.equal(dock.windowOnScreen(stringScreen, "DP-1", true), false)
    assert.equal(dock.windowOnScreen(onRight, "", true), false)
    const items = dock.buildItems([{id: "app:a"}], [onLeft, onRight, plainWin], {
        lookup, onlyScreen: true, output: "DP-1"
    })
    assert.equal(items[0].windows.length, 1)
    assert.equal(items[0].windows[0], onLeft)
    const windows = items.filter(i => i.kind === "window")
    assert.equal(windows.length, 1)
    assert.equal(windows[0].win, plainWin)
})

test("Observation windows filter by outputIds and expose the active flag without changing Jay rows", () => {
    const left = {id: "h:7:w:1", appId: "org.example.mail", title: "Mail", active: false, outputIds: ["DP-1"]}
    const right = {id: "h:7:w:2", appId: "org.example.mail", title: "Mail", active: true, outputIds: ["HDMI-A-1"]}
    assert.deepEqual(plain(dock.screenNames(left)), ["DP-1"])
    assert.equal(dock.windowOnScreen(left, "DP-1", true), true)
    assert.equal(dock.windowOnScreen(left, "HDMI-A-1", true), false)
    assert.equal(dock.windowOnScreen({id: "h:7:w:3", appId: "x", title: "x", active: false}, "DP-1", true), true)
    assert.equal(dock.activeOf([left, right], null), right)
    const items = dock.buildItems([{id: "app:org.example.mail", name: "Mail"}], [left, right], {
        active: right, lookup, onlyScreen: true, output: "DP-1"
    })
    assert.deepEqual(plain(items.map(i => i.kind)), ["pin"])
    assert.deepEqual(items[0].windows, [left])
    assert.equal(items[0].active, null)
    assert.equal(items[0].running, true)
})

test("Strip model follows favorites or style defaults without duplicating blanks or trash", () => {
    assert.deepEqual(plain(dock.stripKeys({}, "rail")), ["browser", "files", "editor", "images", "terminal", "games", "calc", "settings"])
    assert.equal(dock.stripKeys({}, "glass").length, 12)
    assert.ok(dock.stripKeys({}, "glass").includes("apps"))
    assert.deepEqual(plain(dock.stripKeys({useFavorites: true, slots: ["blank", "terminal", "trash", "app:x"], count: 4}, "glass")), ["terminal", "app:x"])
    assert.deepEqual(plain(dock.stripKeys({useFavorites: true, slots: []}, "rail")), plain(dock.defaultsFor("rail")))
    assert.deepEqual(plain(dock.pinList([{id: "apps"}, {id: "blank"}, null, {id: "app:x"}])), [{id: "app:x"}])
})

test("Magnification is macOS-like, clamps to 100..180 and cascades only when enabled", () => {
    const none = dock.magnification(5, -1, 180, true)
    assert.deepEqual(plain(none), [1, 1, 1, 1, 1])
    assert.deepEqual(plain(dock.magnification(0, 0, 180, true)), [])
    const cascaded = dock.magnification(5, 2, 150, true)
    near(cascaded[2], 1.5)
    near(cascaded[1], 1.25)
    near(cascaded[3], 1.25)
    near(cascaded[0], 1.09)
    near(cascaded[4], 1.09)
    const isolated = dock.magnification(5, 2, 150, false)
    assert.deepEqual(plain(isolated), [1, 1, 1.5, 1, 1])
    const edge = dock.magnification(4, 0, 180, true)
    near(edge[0], 1.8)
    near(edge[1], 1.4)
    near(edge[2], 1.144)
    near(edge[3], 1)
    const clamped = dock.magnification(3, 1, 999, true)
    near(clamped[1], 1.8)
    assert.deepEqual(plain(dock.magnification(3, 1, 50, true)), [1, 1, 1])
    assert.equal(dock.scaleAt(1, 0, 3, 150, true), 1.25)
    assert.equal(dock.scaleAt(9, 0, 3, 150, true), 1)
})

test("Motion durations collapse to zero with reduceMotion, motion off or invalid input", () => {
    assert.equal(dock.motionMs(true, false, 160), 160)
    assert.equal(dock.motionMs(true, true, 160), 0)
    assert.equal(dock.motionMs(false, false, 160), 0)
    assert.equal(dock.motionMs(undefined, undefined, 160), 160)
    assert.equal(dock.motionMs(true, false, -5), 0)
    assert.equal(dock.motionMs(true, false, "x"), 0)
})

test("Motion durations respect animationSpeed clamped to 50..200", () => {
    assert.equal(dock.motionSpeed(undefined), 100)
    assert.equal(dock.motionSpeed(50), 50)
    assert.equal(dock.motionSpeed(200), 200)
    assert.equal(dock.motionSpeed(10), 50)
    assert.equal(dock.motionSpeed(999), 200)
    assert.equal(dock.motionSpeed("x"), 100)
    assert.equal(dock.motionSpeed(NaN), 100)
    assert.equal(dock.motionSpeed(true), 100)
    assert.equal(dock.motionMs(true, false, 160, 100), 160)
    assert.equal(dock.motionMs(true, false, 160, 200), 80)
    assert.equal(dock.motionMs(true, false, 160, 50), 320)
    assert.equal(dock.motionMs(true, false, 240, 150), 160)
    assert.equal(dock.motionMs(true, false, 1, 200), 1)
    assert.equal(dock.motionMs(true, false, 240, 999), 120)
    assert.equal(dock.motionMs(true, false, 240, 10), 480)
    assert.equal(dock.motionMs(true, false, 160, "x"), 160)
    assert.equal(dock.motionMs(false, false, 160, 200), 0)
    assert.equal(dock.motionMs(0, false, 160, 200), 0)
    assert.equal(dock.motionMs(true, true, 160, 200), 0)
})

test("Scroll frame shows up to dockLimit when items overflow and clamps offset", () => {
    const base = {total: 30, limit: 14, scroll: true, available: 1920, size: 48, spacing: 5, padding: 8}
    const first = dock.frame({...base, offset: 0})
    assert.equal(first.count, 14)
    assert.equal(first.start, 0)
    assert.equal(first.overflow, true)
    assert.equal(first.scrollable, true)
    assert.equal(first.before, 0)
    assert.equal(first.after, 16)
    assert.equal(first.fit, 1)
    const moved = dock.frame({...base, offset: 10})
    assert.equal(moved.start, 10)
    assert.equal(moved.count, 14)
    assert.equal(moved.before, 10)
    assert.equal(moved.after, 6)
    const end = dock.frame({...base, offset: 999})
    assert.equal(end.start, 16)
    assert.equal(end.offset, 16)
    assert.equal(end.after, 0)
    assert.equal(dock.frame({...base, offset: -5}).start, 0)
    assert.equal(dock.frame({...base, total: 5}).count, 5)
    assert.equal(dock.frame({...base, total: 5}).overflow, false)
    assert.equal(dock.frame({...base, total: 0}).count, 0)
    assert.equal(dock.frame({...base, total: 0}).overflow, false)
})

test("Scroll frame narrows the visible window to the available extent and honours dockLimit range", () => {
    const narrow = dock.frame({total: 20, limit: 14, scroll: true, available: 300, size: 48, spacing: 5, padding: 8})
    assert.equal(narrow.count, 5)
    assert.equal(narrow.overflow, true)
    assert.ok(dock.itemsPerSpan(300, 48, 5, 8) === 5)
    assert.equal(narrow.after, 15)
    const limit3 = dock.frame({total: 20, limit: 3, scroll: true, available: 1920, size: 48, spacing: 5, padding: 8})
    assert.equal(limit3.count, 3)
    assert.equal(dock.frame({total: 2, limit: 3, scroll: true, available: 1920, size: 48, spacing: 5, padding: 8}).count, 2)
    // Magnification headroom only limits how many items fit before scrolling.
    const magnified = dock.frame({total: 20, limit: 14, scroll: true, available: 780, size: 48, spacing: 5, padding: 8, magnify: 180})
    const plainFit = dock.frame({total: 20, limit: 14, scroll: true, available: 780, size: 48, spacing: 5, padding: 8})
    assert.ok(magnified.count <= plainFit.count)
    assert.ok(magnified.count >= 1)
})

test("With scroll disabled all items stay visible and shrink to fit without cutting", () => {
    const fitted = dock.frame({total: 30, limit: 14, scroll: false, available: 600, size: 48, spacing: 5, padding: 8})
    assert.equal(fitted.count, 30)
    assert.equal(fitted.overflow, false)
    assert.equal(fitted.scrollable, false)
    assert.ok(fitted.fit > 0 && fitted.fit < 1)
    const geo = dock.layout({count: fitted.count, size: 48, spacing: 5, padding: 8, fit: fitted.fit, edge: "bottom"})
    assert.ok(geo.panel.width <= 600 + 1e-6)
    assert.equal(geo.items.length, 30)
    for (let i = 0; i < geo.items.length; ++i) inside(geo.items[i].rect, geo.panel)
    const roomy = dock.frame({total: 5, limit: 14, scroll: false, available: 600, size: 48, spacing: 5, padding: 8})
    assert.equal(roomy.fit, 1)
    assert.equal(dock.clampOffset(5, 30, 14), 5)
    assert.equal(dock.clampOffset(99, 30, 14), 16)
    assert.equal(dock.clampOffset(-2, 30, 14), 0)
    assert.equal(dock.wheelStep(-120), 1)
    assert.equal(dock.wheelStep(120), -1)
    assert.equal(dock.wheelStep(0), 0)
})

test("Navigation: clicking cycles siblings and wraps around", () => {
    const windows = [win("a"), win("a"), win("a")]
    const row = dock.buildItems([{id: "app:a"}], windows, {session: true})[0]
    const next = (current, requested) => {
        const siblings = row.windows
        const active = siblings.includes(requested) ? requested : current
        return siblings[(siblings.indexOf(active) + 1) % siblings.length]
    }
    assert.equal(next(row.active, null), windows[0])
    assert.equal(next(windows[0], null), windows[1])
    assert.equal(next(windows[1], null), windows[2])
    assert.equal(next(windows[2], null), windows[0])
    assert.equal(next(windows[0], windows[2]), windows[0])
    assert.equal(next(null, null), windows[0])
    const single = dock.buildItems([], [win("b")], {session: true})[0]
    assert.equal(single.kind, "window")
    assert.equal(single.windows.length, 1)
    assert.equal(single.multiple, false)
})

test("Resting geometry equals content plus padding: no extra area reserved", () => {
    for (const side of ["top", "bottom", "left", "right"]) {
        for (const indicators of [true, false]) {
            const geo = dock.layout({count: 6, size: 48, spacing: 5, padding: 8, edge: side, indicators, magnify: 180, hover: -1})
            const vertical = dock.vertical(side)
            const main = 2 * 8 + 6 * 48 + 5 * 5
            const cross = 2 * 8 + 48 + (indicators ? 6 : 0)
            near(geo.panel.width, vertical ? cross : main)
            near(geo.panel.height, vertical ? main : cross)
            assert.deepEqual(plain(geo.panel), plain({width: geo.rest.width, height: geo.rest.height}))
            for (let i = 0; i < geo.count; ++i) {
                const item = geo.items[i]
                near(item.rect.width, 48)
                near(item.rect.height, 48)
                near(item.rect.x, item.base.x)
                near(item.rect.y, item.base.y)
                inside(item.rect, geo.panel)
                if (i > 0) {
                    const previous = geo.items[i - 1].rect
                    if (!vertical) near(item.rect.x - (previous.x + previous.width), 5)
                    else near(item.rect.y - (previous.y + previous.height), 5)
                    assert.equal(overlap(previous, item.rect), false)
                }
            }
        }
    }
})

test("Magnification expands the panel just enough and never cuts icons on any edge", () => {
    for (const side of ["top", "bottom", "left", "right"]) {
        for (const hover of [0, 2, 5]) {
            for (const cascade of [true, false]) {
                const geo = dock.layout({
                    count: 6, size: 48, spacing: 5, padding: 8, edge: side,
                    magnify: 180, hover, cascade, indicators: true, active: 1
                })
                assert.ok(geo.panel.width >= geo.rest.width - 1e-6)
                assert.ok(geo.panel.height >= geo.rest.height - 1e-6)
                assert.ok(geo.panel.width > (dock.vertical(side) ? geo.rest.width : geo.rest.height) - 1e-6)
                for (let i = 0; i < geo.count; ++i) {
                    const item = geo.items[i]
                    inside(item.rect, geo.panel)
                    const half = 48 * geo.scales[i] / 2
                    near(item.rect.x + item.rect.width / 2, item.centerX)
                    near(item.rect.y + item.rect.height / 2, item.centerY)
                    near(item.rect.width, half * 2)
                    inside(item.base, geo.panel)
                    assert.ok(item.mark.x >= -1e-6 && item.mark.y >= -1e-6)
                    assert.ok(item.mark.x + item.mark.width <= geo.panel.width + 1e-6)
                    assert.ok(item.mark.y + item.mark.height <= geo.panel.height + 1e-6)
                    assert.ok(item.dot.x + item.dot.width <= geo.panel.width + 1e-6)
                    assert.ok(item.dot.y + item.dot.height <= geo.panel.height + 1e-6)
                }
                // Neighbours overlap slightly at most; centres stay ordered and inside.
                for (let i = 1; i < geo.count; ++i) {
                    const a = geo.items[i - 1], b = geo.items[i]
                    if (dock.vertical(side)) assert.ok(a.centerY < b.centerY)
                    else assert.ok(a.centerX < b.centerX)
                }
            }
        }
    }
})

test("Panel only grows when the magnified icon overhangs beyond existing padding", () => {
    const rest = dock.layout({count: 5, size: 48, spacing: 5, padding: 24, edge: "bottom", magnify: 120, hover: 2, cascade: false})
    // peak scale 1.2 -> overhang 4.8px, smaller than padding 24.
    near(rest.panel.width, rest.rest.width)
    near(rest.panel.height, rest.rest.height)
    const growing = dock.layout({count: 5, size: 48, spacing: 5, padding: 0, edge: "bottom", magnify: 180, hover: 2, cascade: true})
    assert.ok(growing.panel.width > growing.rest.width)
    assert.ok(growing.panel.height > growing.rest.height)
    for (const item of growing.items) inside(item.rect, growing.panel)
    const single = dock.layout({count: 1, size: 48, spacing: 5, padding: 8, edge: "top", magnify: 100, hover: 0, cascade: true})
    near(single.panel.width, single.rest.width)
    near(single.panel.height, single.rest.height)
})

test("Indicators sit on the outer edge and the active mark is longer", () => {
    for (const side of ["top", "bottom", "left", "right"]) {
        const geo = dock.layout({count: 3, size: 48, spacing: 5, padding: 8, edge: side, active: 1, indicators: true})
        const first = geo.items[0], active = geo.items[1]
        if (side === "bottom") assert.ok(first.mark.y > geo.panel.height / 2 + 6)
        if (side === "top") assert.ok(first.mark.y < geo.panel.height / 2)
        if (side === "left") assert.ok(first.mark.x < geo.panel.width / 2)
        if (side === "right") assert.ok(first.mark.x > geo.panel.width / 2)
        if (!dock.vertical(side)) {
            assert.ok(active.mark.width > first.mark.width)
            assert.equal(active.mark.height, 4)
            assert.equal(first.mark.height, 4)
        } else {
            assert.ok(active.mark.height > first.mark.height)
            assert.equal(active.mark.width, 4)
            assert.equal(first.mark.width, 4)
        }
        assert.ok(first.dot.width > 0 && first.dot.height > 0)
    }
    const hidden = dock.layout({count: 2, size: 48, spacing: 5, padding: 8, edge: "bottom", indicators: false})
    assert.equal(hidden.markSize, 0)
    assert.equal(hidden.items[0].mark.width, 0)
    near(hidden.panel.height, 2 * 8 + 48)
})

test("Geometry scales with fit and keeps equal thickness for cards defaults", () => {
    const regular = dock.layout({count: 4, size: 48, spacing: 5, padding: 8, edge: "bottom"})
    const half = dock.layout({count: 4, size: 48, spacing: 5, padding: 8, edge: "bottom", fit: 0.5})
    near(half.panel.width, regular.panel.width * 0.5)
    near(half.panel.height, regular.panel.height * 0.5)
    // Default padding 8 + indicator 6 + icon reproduces the previous cards height (size + 22).
    near(regular.panel.height, 48 + 22)
    assert.equal(regular.items.length, 4)
})

test("Scroll controls reserve main-axis space only while overflowing", () => {
    const plainFrame = dock.frame({total: 30, limit: 14, scroll: true, available: 700, size: 48, spacing: 5, padding: 8, controls: 40})
    const without = dock.frame({total: 30, limit: 14, scroll: true, available: 700, size: 48, spacing: 5, padding: 8})
    assert.ok(plainFrame.count <= without.count)
    const geo = dock.layout({count: plainFrame.count, size: 48, spacing: 5, padding: 8, edge: "bottom", lead: 18, trail: 18})
    assert.equal(geo.panel.width, geo.rest.width)
    near(geo.panel.width, 36 + 16 + plainFrame.count * 48 + (plainFrame.count - 1) * 5)
    assert.ok(geo.items[0].base.x >= 18 + 8 - 1e-6)
    for (const item of geo.items) inside(item.rect, geo.panel)
    const magnified = dock.layout({count: 4, size: 48, spacing: 5, padding: 8, edge: "left", magnify: 180, hover: 0, lead: 18, trail: 18})
    for (const item of magnified.items) inside(item.rect, magnified.panel)
    assert.ok(magnified.items[0].base.y >= 18 + 8 - 1e-6)
})

test("Bar fills the available edge and keeps the Ubuntu launcher at the far end", () => {
    for (const edge of ["top","bottom","left","right"]) {
        const vertical = dock.vertical(edge)
        const opts = {edge, size:39, spacing:5, padding:8, indicators:true, extent:1050, count:5, pinEnd:true}
        const geo = dock.layout(opts)
        near(vertical ? geo.panel.height : geo.panel.width,1050)
        near(vertical ? geo.panel.width : geo.panel.height,61)
        const centers = geo.items.map(i => vertical ? i.centerY : i.centerX)
        near(centers[0],30.5)
        near(centers[1]-centers[0],44)
        near(centers[4],1050-30.5)
        for (const item of geo.items) {
            inside(item.rect,geo.panel)
            near(vertical ? item.centerX : item.centerY,30.5)
        }
        const unpinned = dock.layout({...opts,pinEnd:false})
        near(vertical ? unpinned.items[4].centerY : unpinned.items[4].centerX,30.5+4*44)
        const compact = dock.layout({...opts,extent:0,pinEnd:false})
        near(vertical ? compact.panel.height : compact.panel.width,2*8+5*39+4*5)
    }
})

test("Pinned launcher stays outside scrolling and magnification on a crowded edge", () => {
    for (const extent of [148,330,710,1080]) for (const scroll of [true,false]) {
        const opts = {edge:"left",total:26,limit:8,size:60,spacing:10,padding:6,magnify:180,
            indicators:true,available:extent,pinEnd:true,scroll,controls:48,offset:99}
        const frame = dock.barFrame(opts)
        assert.equal(frame.total,25)
        assert.equal(frame.after,0)
        assert.equal(frame.overflow,scroll)
        assert.ok(frame.count>=1)
        assert.equal(frame.count+frame.offset,25)
        const arrow = frame.overflow ? 24 : 0
        for (const hover of [-1,0,frame.count-1,frame.count]) {
            const geo=dock.layout({...opts,extent,hover,count:frame.count+1,lead:arrow,trail:arrow,fit:frame.fit})
            near(geo.panel.height,extent)
            near(geo.rest.width,dock.restingDepth(opts.size,opts))
            for (const item of geo.items) inside(item.rect,geo.panel)
            const last=geo.items.at(-1), previous=geo.items.at(-2)
            assert.ok(!overlap(last.rect,previous.rect))
            assert.ok(previous.rect.y+previous.rect.height <= geo.trailStart+1e-6)
            assert.ok(last.rect.y >= geo.trailStart+arrow*frame.fit-1e-6)
            if (hover===frame.count) assert.equal(previous.scale,1)
            else assert.equal(last.scale,1)
        }
    }
})

test("Empty dock and malformed input never throw", () => {
    const empty = dock.layout({count: 0})
    assert.equal(empty.items.length, 0)
    near(empty.panel.width, 16)
    near(empty.panel.height, 16)
    assert.deepEqual(plain(dock.buildItems(null, null, null)), [])
    assert.equal(dock.buildItems([{id: "app:x"}], [null, undefined], {}).length, 1)
    assert.equal(dock.windowOnScreen(null, "DP-1", true), true)
    assert.equal(dock.outputAllowed(null, "DP-1"), true)
    assert.equal(dock.layout(null).count, 0)
    assert.equal(dock.frame(null).count, 0)
})

test("fixed reservation equals the resting panel on every edge", () => {
    for (const edge of ["top","right","bottom","left"]) {
        for (const padding of [0,8,24]) for (const indicators of [true,false]) {
            const cfg = dock.settings({dockPadding:padding,dockIndicators:indicators,dockMagnify:180})
            const {panel} = dock.layout({...cfg, size:48, edge, count:4, hover:-1})
            assert.equal(dock.restingDepth(48, cfg), dock.vertical(edge) ? panel.width : panel.height)
        }
    }
})

test("Pin changes survive theme changes and match desktop IDs without mutating favorites",()=>{
    const browser={id:"browser",entry:{id:"firefox"}}
    const firefox={id:"app:firefox",entry:{id:"firefox"}}
    const base=[browser,{id:"settings"}]
    const resolve=id=>id===firefox.id ? firefox : {id,missing:true}
    const removed=dock.pinChange({},browser,false)
    assert.deepEqual(plain(dock.withPins(base,removed,resolve)),[{id:"settings"}])
    assert.equal(dock.withPins([firefox],removed,resolve).length,0)
    const back=dock.pinChange(removed,firefox,true)
    assert.equal(dock.withPins(base,back,resolve).length,2)
    assert.deepEqual(plain(dock.withPins([],back,resolve)),[firefox])
    assert.equal(dock.withPins([],dock.pinChange(back,browser,false),resolve).length,0)
    assert.equal(base.length,2)
    assert.deepEqual(plain(dock.withPins([],{added:["app:gone"]},resolve)),[])
})

test("dock editor reorders known pins and appends unknown pins safely",()=>{
    const items=[{id:"files"},{id:"settings"},{id:"terminal"}]
    const ordered=dock.orderPins(items,["terminal","missing","files","terminal"])
    assert.deepEqual(plain(ordered),[{id:"terminal"},{id:"files"},{id:"settings"}])
})

test("Launch feedback timings scale with motion settings and keep a crisp reduced pulse", () => {
    assert.equal(typeof dock.launchFeedbackMs, "function")
    assert.deepEqual(plain(dock.launchFeedbackMs(true, false)), {hop: 155, settle: 210, reducedPulse: 130})
    assert.deepEqual(plain(dock.launchFeedbackMs(undefined, undefined)), {hop: 155, settle: 210, reducedPulse: 130})
    assert.deepEqual(plain(dock.launchFeedbackMs(true, false, 200)), {hop: 78, settle: 105, reducedPulse: 130})
    assert.deepEqual(plain(dock.launchFeedbackMs(true, false, 50)), {hop: 310, settle: 420, reducedPulse: 130})
    assert.deepEqual(plain(dock.launchFeedbackMs(true, false, 150)), {hop: 103, settle: 140, reducedPulse: 130})
    assert.deepEqual(plain(dock.launchFeedbackMs(false, false, 200)), {hop: 0, settle: 0, reducedPulse: 130})
    assert.deepEqual(plain(dock.launchFeedbackMs(true, true, 200)), {hop: 0, settle: 0, reducedPulse: 130})
    assert.deepEqual(plain(dock.launchFeedbackMs(0, false, 100)), {hop: 0, settle: 0, reducedPulse: 130})
})

test("Launch vectors point inward from every edge and default safely", () => {
    assert.equal(typeof dock.launchVector, "function")
    assert.deepEqual(plain(dock.launchVector("bottom", 9)), {x: 0, y: -9})
    assert.deepEqual(plain(dock.launchVector("top", 9)), {x: 0, y: 9})
    assert.deepEqual(plain(dock.launchVector("left", 7)), {x: 7, y: 0})
    assert.deepEqual(plain(dock.launchVector("right", 7)), {x: -7, y: 0})
    assert.deepEqual(plain(dock.launchVector("bottom")), {x: 0, y: -9})
    assert.deepEqual(plain(dock.launchVector("TOP", 4)), {x: 0, y: 4})
    assert.deepEqual(plain(dock.launchVector("diagonal", 5)), {x: 0, y: -5})
    assert.deepEqual(plain(dock.launchVector(undefined, 9)), {x: 0, y: -9})
    for (const bad of [0, -3, NaN, Infinity, "x", "", null, undefined, true]) {
        const vector = dock.launchVector("left", bad)
        assert.deepEqual(plain(vector), {x: 9, y: 0}, String(bad))
    }
})

test("Dock launch feedback and indicator motion wiring stays GPU-friendly and interruptible", () => {
    const appDock = readFileSync(new URL("../AppDock.qml", import.meta.url), "utf8")
    const appStrip = readFileSync(new URL("../AppStrip.qml", import.meta.url), "utf8")
    for (const [source, label] of [[appDock, "AppDock.qml"], [appStrip, "AppStrip.qml"]]) {
        assert.match(source, /import "Motion\.js" as Motion/, label)
        assert.match(source, /DockRules\.launchFeedbackMs\(/, label)
        assert.match(source, /function triggerLaunchFeedback\(\):\s*void/, label)
        assert.match(source, /SequentialAnimation \{/, label)
        assert.match(source, /Motion\.curve\("emphasizedDecel"\)/, label)
        assert.match(source, /Motion\.curve\("expressiveDefaultSpatial"\)/, label)
        assert.match(source, /Motion\.curve\("expressiveFastEffects"\)/, label)
        assert.match(source, /from:\s*0\.74;\s*to:\s*1/, label)
        assert.match(source, /launchOpacity\s*=\s*0\.74/, label)
        if (label === "AppDock.qml") {
            assert.match(source, /opacity:\s*btn\.launchOpacity/, label)
            assert.match(source, /x:\s*btn\.launchVec\.x\s*\*\s*btn\.launchLift/, label)
            assert.match(source, /y:\s*btn\.launchVec\.y\s*\*\s*btn\.launchLift/, label)
        } else {
            assert.match(source, /opacity:\s*button\.launchOpacity/, label)
            assert.match(source, /x:\s*button\.launchVec\.x\s*\*\s*button\.launchLift/, label)
            assert.match(source, /y:\s*button\.launchVec\.y\s*\*\s*button\.launchLift/, label)
        }
        assert.doesNotMatch(source, /Easing\.OutCubic/, label)
        const animations = Array.from(source.matchAll(/Motion(?:Number|Color)\s*\{([^}]*)\}/g))
        assert.ok(animations.length > 0, label + " uses MotionNumber/MotionColor")
        for (const match of animations) {
            assert.match(match[1], /token:\s*"elementMove"/, label + " animation token")
            assert.match(match[1], /base:\s*\d+/, label + " animation base")
            assert.match(match[1], /curveName:\s*"[A-Za-z]+"/, label + " animation curveName")
        }
    }

    // AppDock launch feedback and trigger origins.
    assert.match(appDock, /DockRules\.launchVector\(dock\.edge,\s*9\)/)
    assert.match(appDock, /DockRules\.launchFeedbackMs\(dock\.prefs\?\.motion,\s*dock\.prefs\?\.reduceMotion,\s*dock\.prefs\?\.animationSpeed\)/)
    assert.match(appDock, /dock\.tools\.fromTrigger\s*\?\s*dock\.tools\.fromTrigger\("menu",\s*dock\.output,\s*btn\)\s*:\s*dock\.tools\.fromScreen\("menu",\s*dock\.output\)/)
    assert.equal((appDock.match(/btn\.triggerLaunchFeedback\(\)/g) || []).length, 3)
    assert.match(appDock, /DockRules\.launchVector\(/) // guard stays intact
    // Hover lift uses a GPU transform instead of mutating layout y.
    assert.doesNotMatch(appDock, /\(parent\.height-height\)\/2\+\(visible && btn\.hovered/)
    assert.match(appDock, /transform:Translate \{\s*y:cardRect\.visible && btn\.hovered && !dock\.vertical \? \(dock\.atTop \? 4 : -4\) : 0/)
    // Slot glide is gated and interrupted while scrolling.
    assert.equal((appDock.match(/enabled:\s*dock\.raised && dock\.prefs\.motion && !dock\.scrolling && !!btn\.geo/g) || []).length, 2)
    assert.match(appDock, /scrolling = true/)
    assert.match(appDock, /scrollSettle\.restart\(\)/)
    assert.match(appDock, /id:scrollSettle/)
    // Indicator mounts and animates mark/dot geometry, color, opacity and scale.
    assert.match(appDock, /opacity:indicator\.lit \? 1 : 0/)
    assert.match(appDock, /visible:opacity > 0\.001/)
    assert.match(appDock, /scale:indicator\.lit \? 1 : 0\.4/)
    assert.match(appDock, /opacity:\(indicator\.lit && indicator\.modelData\?\.multiple\) \? 1 : 0/)
    assert.match(appDock, /scale:\(indicator\.modelData\?\.multiple\) \? 1 : 0\.4/)
    assert.match(appDock, /MotionColor \{ prefs: dock\.prefs; token: "elementMove"; base: 145; curveName: "expressiveFastEffects" \}/)
    assert.match(appDock, /objectName:"dock-indicator-"\+index/)

    // AppStrip launch feedback, running mark and multi-window dot wiring.
    assert.match(appStrip, /DockRules\.launchVector\(strip\.prefs\.barEdge,\s*7\)/)
    assert.match(appStrip, /DockRules\.launchFeedbackMs\(strip\.prefs\?\.motion,\s*strip\.prefs\?\.reduceMotion,\s*strip\.prefs\?\.animationSpeed\)/)
    assert.equal((appStrip.match(/button\.triggerLaunchFeedback\(\)/g) || []).length, 2)
    assert.match(appStrip, /strip\.tools\.fromTrigger\s*\?\s*strip\.tools\.fromTrigger\(pin\.id,\s*strip\.output,\s*button\)\s*:\s*strip\.tools\.fromScreen\(pin\.id,\s*strip\.output\)/)
    assert.match(appStrip, /opacity:\s*button\.running \? 1 : 0/)
    assert.match(appStrip, /visible:\s*opacity > 0\.001/)
    assert.match(appStrip, /scale:\s*button\.running \? 1 : 0\.4/)
    assert.match(appStrip, /opacity:\s*button\.running && button\.multiple \? 1 : 0/)
    assert.match(appStrip, /scale:\s*button\.multiple \? 1 : 0\.4/)
    assert.match(appStrip, /MotionColor \{ prefs: strip\.prefs; token: "elementMove"; base: 145; curveName: "expressiveFastEffects" \}/)
    assert.match(appStrip, /objectName: "strip-indicator-"\+button\.index/)
    assert.match(appStrip, /objectName: "strip-dot-"\+button\.index/)
})
