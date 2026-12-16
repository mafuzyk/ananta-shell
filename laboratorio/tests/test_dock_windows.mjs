// Run from laboratorio with:
//   env -i HOME=/nonexistent PATH=/usr/bin:/bin LC_ALL=C.UTF-8 MAFU_NESTED=1 \
//     node --jitless --max-old-space-size=48 --test tests/test_dock_windows.mjs
// Pure rules: no Qt, display, session, user data, network or IPC.
import test from "node:test"
import assert from "node:assert/strict"
import {readFileSync} from "node:fs"
import {runInNewContext} from "node:vm"

const source = readFileSync(new URL("../DockWindows.js", import.meta.url), "utf8")
const dockWindows = {}
runInNewContext(source, dockWindows, {filename: "DockWindows.js"})
const plain = value => JSON.parse(JSON.stringify(value))

const output = (id, name) => ({id, name, x: 0, y: 0, width: 1920, height: 1080, scale: 1})
const windows = () => [
    {
        id: "h:7:w:1", appId: "org.Contas", title: "<b>Olá</b> & $(not-a-command)",
        active: false, spaceId: "h:7:s:1", outputIds: ["DP-1"],
        address: "0xf00", pid: 321, activate() { throw new Error("opaque activate") }
    },
    {
        id: "h:7:w:2", appId: "Calculadora", title: "<img src=x>",
        active: true, spaceId: "h:7:s:2", outputIds: ["HDMI-A-1"], fullscreen: true
    }
]
const snapshot = (fields = {}) => ({
    version: 1, backend: "hyprland", generation: 7, phase: "ready",
    outputs: [output("DP-1", "DP-1"), output("HDMI-A-1", "HDMI-A-1")], spaces: [],
    windows: windows(),
    capabilities: {
        observeOutputs: {state: "available", reason: ""},
        observeSpaces: {state: "available", reason: ""},
        observeWindows: {state: "available", reason: ""}
    },
    ...fields
})
const context = (fields = {}) => ({
    backend: "hyprland", role: "lab", identityValid: true, generation: 7,
    canUseJay: false, canFocusWindow: true,
    windowPending: false, workspacePending: false,
    windowIds: ["h:7:w:1", "h:7:w:2"],
    snapshot: snapshot(),
    ...fields
})
const guard = (fields = {}) => ({locked: false, secure: false, ...fields})
const tools = (fields = {}) => ({recording: false, page: "", ...fields})

test("Qt 6 pure JS compatibility and forbidden action primitives guard", () => {
    for (const name of ["isHyprland", "hasFocusPermission", "hyprlandWindows", "activeWindow",
        "blocked", "canFocus", "focusTarget", "indexOfWindow", "sameWindow", "nextWindow",
        "tooltip", "list", "validGeneration"]) {
        assert.equal(typeof dockWindows[name], "function", name)
    }
    assert.equal(/^\s*\.pragma\b/m.test(source), false)
    assert.equal(/^\s*(?:export|import)\b/m.test(source), false)
    assert.equal(/\beval\s*\(/.test(source), false)
    assert.equal(/\bFunction\b/.test(source), false)
    assert.equal(/XMLHttpRequest|WebSocket|require\s*\(/.test(source), false)
    assert.equal(/\.activate\s*\(/.test(source), false)
    assert.equal(/\.focusWindow\s*\(/.test(source), false)
    assert.equal(/closeWindow|execDetached|Hyprland\.dispatch/.test(source), false)
})

test("Hyprland detection never claims Jay or editor contexts", () => {
    assert.equal(dockWindows.isHyprland(context()), true)
    assert.equal(dockWindows.isHyprland(context({canUseJay: undefined})), true)
    assert.equal(dockWindows.isHyprland(context({canUseJay: true})), false)
    assert.equal(dockWindows.isHyprland(context({backend: "jay"})), false)
    assert.equal(dockWindows.isHyprland(context({backend: "none"})), false)
    assert.equal(dockWindows.isHyprland(null), false)
    assert.equal(dockWindows.isHyprland(undefined), false)
})

test("Hyprland rows copy only contract fields and keep opaque IDs distinct", () => {
    const ctx = context()
    const rows = dockWindows.hyprlandWindows(ctx, ctx.snapshot)
    assert.equal(rows.length, 2)
    assert.deepEqual(plain(rows[0]), {
        id: "h:7:w:1", appId: "org.Contas", title: "<b>Olá</b> & $(not-a-command)",
        activated: false, active: false, outputIds: ["DP-1"],
        spaceId: "h:7:s:1", hyprland: true
    })
    assert.deepEqual(plain(rows[1]), {
        id: "h:7:w:2", appId: "Calculadora", title: "<img src=x>",
        activated: true, active: true, outputIds: ["HDMI-A-1"],
        spaceId: "h:7:s:2", hyprland: true, fullscreen: true
    })
    assert.notEqual(rows[0], ctx.snapshot.windows[0])
    assert.notEqual(rows[0].outputIds, ctx.snapshot.windows[0].outputIds)
    const serialized = JSON.stringify(rows)
    assert.doesNotMatch(serialized, /0xf00|321|"activate"|"address"|"pid"/)
    // Malformed, duplicate and extra rows never survive projection.
    const extra = context({
        snapshot: snapshot({
            windows: [
                null,
                {id: "", appId: "x", title: "x", active: false, outputIds: []},
                {id: 4, appId: "x", title: "x", active: false, outputIds: []},
                {id: "h:7:w:1", appId: "a", title: "a", active: false, outputIds: ["DP-1"], extra: "drop"},
                {id: "h:7:w:1", appId: "b", title: "b", active: true, outputIds: ["DP-1"]},
                {id: "h:7:w:2", appId: 7, title: {rich: true}, active: 1, outputIds: ["DP-1", 2, "HDMI-A-1"]}
            ]
        })
    })
    const projected = dockWindows.hyprlandWindows(extra, extra.snapshot)
    assert.equal(projected.length, 2)
    assert.deepEqual(plain(projected[0]), {
        id: "h:7:w:1", appId: "a", title: "a", activated: false, active: false,
        outputIds: ["DP-1"], spaceId: null, hyprland: true
    })
    assert.deepEqual(plain(projected[1]), {
        id: "h:7:w:2", appId: "", title: "", activated: false, active: false,
        outputIds: ["DP-1", "HDMI-A-1"], spaceId: null, hyprland: true
    })
    assert.equal(JSON.stringify(projected).includes("extra"), false)
})

test("Read-only rows still appear without focus permission, but focus is refused", () => {
    const ctx = context({canFocusWindow: false, windowIds: []})
    const rows = dockWindows.hyprlandWindows(ctx, ctx.snapshot)
    assert.equal(rows.length, 2)
    assert.equal(rows.some(row => row.active), true)
    assert.equal(dockWindows.activeWindow(rows), rows[1])
    assert.equal(dockWindows.hasFocusPermission(ctx), false)
    assert.equal(dockWindows.canFocus(ctx, tools(), guard()), false)
    assert.equal(dockWindows.focusTarget(ctx, "h:7:w:1", 7, tools(), guard()).reason, "unsupported")
})

test("Windows only come from a current, verified, ready snapshot", () => {
    assert.deepEqual(plain(dockWindows.hyprlandWindows(context({identityValid: false}))), [])
    assert.deepEqual(plain(dockWindows.hyprlandWindows(context({backend: "jay"}))), [])
    assert.deepEqual(plain(dockWindows.hyprlandWindows(context({canUseJay: true}))), [])
    assert.deepEqual(plain(dockWindows.hyprlandWindows(context({generation: 0}))), [])
    assert.deepEqual(plain(dockWindows.hyprlandWindows(context({generation: 7.5}))), [])
    for (const bad of [
        null, undefined,
        snapshot({version: 2}),
        snapshot({backend: "jay"}),
        snapshot({generation: 8}),
        snapshot({phase: "starting"}),
        snapshot({phase: "detached"}),
        snapshot({windows: null})
    ]) {
        const ctx = context({snapshot: bad})
        assert.deepEqual(plain(dockWindows.hyprlandWindows(ctx, bad)), [])
        assert.deepEqual(plain(dockWindows.hyprlandWindows(ctx)), [])
    }
    const ctx = context()
    assert.equal(dockWindows.hyprlandWindows(ctx).length, 2)
    const next = context({generation: 8, windowIds: ["h:8:w:1"],
        snapshot: snapshot({generation: 8, windows: [{
            id: "h:8:w:1", appId: "org.Contas", title: "new", active: true, outputIds: ["DP-1"]
        }]})})
    assert.deepEqual(plain(dockWindows.hyprlandWindows(next)).map(w => w.id), ["h:8:w:1"])
})

test("canFocus mirrors permission, pending, locking, shortcut capture and snapshot guards", () => {
    assert.equal(dockWindows.canFocus(context(), tools(), guard()), true)
    assert.equal(dockWindows.canFocus(context(), undefined, undefined), true)
    for (const [name, ctx, t, g] of [
        ["identity", context({identityValid: false}), tools(), guard()],
        ["jay", context({canUseJay: true}), tools(), guard()],
        ["unsupported", context({canFocusWindow: false}), tools(), guard()],
        ["windowIds", context({windowIds: null}), tools(), guard()],
        ["window pending", context({windowPending: true}), tools(), guard()],
        ["workspace pending", context({workspacePending: true}), tools(), guard()],
        ["locked", context(), tools(), guard({locked: true})],
        ["secure", context(), tools(), guard({secure: true})],
        ["recording", context(), tools({recording: true}), guard()],
        ["lock preview", context(), tools({page: "lock-preview"}), guard()],
        ["stale snapshot", context({snapshot: snapshot({generation: 8})}), tools(), guard()],
        ["starting", context({snapshot: snapshot({phase: "starting"})}), tools(), guard()]
    ]) {
        assert.equal(dockWindows.canFocus(ctx, t, g), false, name)
    }
    assert.equal(dockWindows.canFocus(context(), tools({page: "windows"}), guard()), true)
    assert.equal(dockWindows.canFocus(context(), tools({page: "menu"}), guard()), true)
})

test("focusTarget validates generation, live ID, permission, pending and blocking", () => {
    const ok = dockWindows.focusTarget(context(), "h:7:w:1", 7, tools(), guard())
    assert.deepEqual(plain(ok), {ok: true, reason: "", key: "h:7:w:1", generation: 7})
    const reason = (...args) => dockWindows.focusTarget(...args).reason
    assert.equal(reason(context(), "h:7:w:1", 6, tools(), guard()), "stale")
    assert.equal(reason(context(), "h:7:w:1", 7.5, tools(), guard()), "stale")
    assert.equal(reason(context({generation: 8, snapshot: snapshot({generation: 8})}),
        "h:7:w:1", 7, tools(), guard()), "stale")
    assert.equal(reason(context(), "h:7:w:1", 7, tools({recording: true}), guard()), "blocked")
    assert.equal(reason(context(), "h:7:w:1", 7, tools({page: "lock-preview"}), guard()), "blocked")
    assert.equal(reason(context(), "h:7:w:1", 7, tools(), guard({locked: true})), "blocked")
    assert.equal(reason(context(), "h:7:w:1", 7, tools(), guard({secure: true})), "blocked")
    assert.equal(reason(context({windowPending: true}), "h:7:w:1", 7, tools(), guard()), "busy")
    assert.equal(reason(context({workspacePending: true}), "h:7:w:1", 7, tools(), guard()), "busy")
    assert.equal(reason(context({canFocusWindow: false}), "h:7:w:1", 7, tools(), guard()), "unsupported")
    assert.equal(reason(context({windowIds: undefined}), "h:7:w:1", 7, tools(), guard()), "unsupported")
    assert.equal(reason(context({windowIds: ["h:7:w:1"]}), "h:7:w:2", 7, tools(), guard()), "stale", "key not in windowIds")
    assert.equal(reason(context({windowIds: ["h:7:w:9"]}), "h:7:w:9", 7, tools(), guard()), "stale", "missing snapshot row")
    assert.equal(reason(context({windowIds: ["org.Contas"]}), "org.Contas", 7, tools(), guard()), "stale", "title/app never target")
    assert.equal(reason(context(), "<b>Olá</b>", 7, tools(), guard()), "stale")
    assert.equal(reason(context(), "", 7, tools(), guard()), "stale")
    assert.equal(reason(context(), null, 7, tools(), guard()), "stale")
    assert.equal(reason(context(), 1, 7, tools(), guard()), "stale")
    assert.equal(reason(context({snapshot: snapshot({phase: "starting"})}), "h:7:w:1", 7, tools(), guard()), "stale")
    assert.equal(reason(context({canUseJay: true}), "h:7:w:1", 7, tools(), guard()), "stale")
    // Target disappearing from a newer snapshot invalidates even a previous ID.
    const gone = context({snapshot: snapshot({windows: [windows()[1]]}), windowIds: ["h:7:w:1"]})
    assert.equal(reason(gone, "h:7:w:1", 7, tools(), guard()), "stale")
})

test("Cycling follows opaque Hyprland IDs and preserves Jay object identity", () => {
    const rows = dockWindows.hyprlandWindows(context())
    assert.equal(dockWindows.activeWindow(rows), rows[1])
    assert.equal(dockWindows.activeWindow([rows[0]]), null)
    assert.equal(dockWindows.nextWindow(rows, rows[1], null), rows[0])
    assert.equal(dockWindows.nextWindow(rows, rows[0], null), rows[1])
    assert.equal(dockWindows.nextWindow(rows, rows[0], rows[1]), rows[0])
    assert.equal(dockWindows.nextWindow(rows, rows[0], "h:7:w:2"), rows[0])
    assert.equal(dockWindows.nextWindow(rows, rows[1], "h:7:w:1"), rows[1])
    assert.equal(dockWindows.nextWindow(rows, rows[0], rows[1].id), rows[0])
    assert.equal(dockWindows.nextWindow(rows, rows[0], {hyprland: true, id: "h:7:w:1"}), rows[1])
    assert.equal(dockWindows.nextWindow(rows, null, null), rows[0])
    assert.equal(dockWindows.nextWindow([], rows[0], null), null)
    assert.equal(dockWindows.nextWindow(null, null, null), null)
    assert.equal(dockWindows.indexOfWindow(rows, rows[0]), 0)
    assert.equal(dockWindows.indexOfWindow(rows, "h:7:w:2"), 1)
    assert.equal(dockWindows.indexOfWindow(rows, "missing"), -1)
    assert.equal(dockWindows.sameWindow(rows[0], rows[0]), true)
    assert.equal(dockWindows.sameWindow(rows[0], {hyprland: true, id: rows[0].id}), true)
    assert.equal(dockWindows.sameWindow(rows[0], rows[1]), false)
    assert.equal(dockWindows.sameWindow(rows[0], rows[0].id), true)
    assert.equal(dockWindows.sameWindow(rows[0], "h:7:w:2"), false)
    assert.equal(dockWindows.sameWindow(null, rows[0]), false)
    // Jay handles keep object identity, never ID or title matching.
    const jayA = {appId: "org.Contas", title: "Mesmo título", activated: false}
    const jayB = {appId: "org.Contas", title: "Mesmo título", activated: true}
    const jayC = {appId: "Calculadora", title: "Mesmo título", activated: false}
    assert.equal(dockWindows.nextWindow([jayA, jayB, jayC], jayB, null), jayC)
    assert.equal(dockWindows.nextWindow([jayA, jayB, jayC], jayA, jayB), jayC)
    assert.equal(dockWindows.nextWindow([jayA, jayB, jayC], jayC, null), jayA)
    assert.equal(dockWindows.sameWindow(jayA, jayA), true)
    assert.equal(dockWindows.sameWindow(jayA, {...jayA}), false)
    assert.equal(dockWindows.sameWindow(jayA, jayA.id), false)
    // Homonymous project windows stay separate because IDs differ.
    const homonyms = [
        {id: "h:7:w:3", appId: "x", title: "Mesmo título", active: true, hyprland: true},
        {id: "h:7:w:4", appId: "x", title: "Mesmo título", active: false, hyprland: true}
    ]
    assert.equal(dockWindows.nextWindow(homonyms, homonyms[0], null), homonyms[1])
    assert.equal(dockWindows.nextWindow(homonyms, homonyms[1], null), homonyms[0])
    assert.equal(dockWindows.sameWindow(homonyms[0], homonyms[1]), false)
})

test("Titles are escaped for AutoText tooltips and plain strings stay unchanged", () => {
    assert.equal(dockWindows.tooltip("Arquivo"), "Arquivo")
    assert.equal(dockWindows.tooltip("A & B"), "A & B")
    assert.equal(dockWindows.tooltip("<b>Olá</b> & $(not-a-command)"),
        "<span>&lt;b&gt;Olá&lt;/b&gt; &amp; $(not-a-command)</span>")
    assert.equal(dockWindows.tooltip("<img src=x onerror=alert(1)>"),
        "<span>&lt;img src=x onerror=alert(1)&gt;</span>")
    assert.equal(dockWindows.tooltip(null), "")
    assert.equal(dockWindows.tooltip(undefined), "")
    assert.equal(dockWindows.tooltip(42), "42")
})

test("QML integration uses the guarded SessionContext path and test objectNames", () => {
    const appDock = readFileSync(new URL("../AppDock.qml", import.meta.url), "utf8")
    const appStrip = readFileSync(new URL("../AppStrip.qml", import.meta.url), "utf8")
    for (const source of [appDock, appStrip]) {
        assert.match(source, /DockWindows\.hyprlandWindows\(compositor,snapshot\)/)
        assert.match(source, /DockWindows\.canFocus\(compositor,tools,host\?\.guard\)/)
        assert.match(source, /DockWindows\.focusTarget\(context,key,epoch,tools,host\?\.guard\)/)
        assert.match(source, /context\.focusWindow\(target\.key,target\.generation\)/)
        assert.match(source, /DockWindows\.tooltip\(/)
        assert.match(source, /DockWindows\.sameWindow\(/)
        assert.match(source, /DockWindows\.nextWindow\(/)
        assert.doesNotMatch(source, /Hyprland\.dispatch|execDetached|closeWindow|\.close\(/)
    }
    assert.match(appDock, /objectName:"app-dock"/)
    assert.match(appDock, /objectName:itemName/)
    assert.match(appDock, /objectName:"dock-indicator-"\+index/)
    assert.match(appStrip, /objectName: "app-strip"/)
    assert.match(appStrip, /objectName: itemName/)
    assert.match(appStrip, /objectName: "strip-indicator-"\+button\.index/)
    assert.match(appStrip, /objectName: "strip-dot-"\+button\.index/)
})
