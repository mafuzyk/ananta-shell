// Run from laboratorio with:
//   env -i HOME=/nonexistent PATH=/usr/bin:/bin LC_ALL=C.UTF-8 MAFU_NESTED=1 \
//     node --jitless --max-old-space-size=48 --test tests/test_workspace_view.mjs
// Pure rules: no Qt, display, session, user data, network or IPC.
import test from "node:test"
import assert from "node:assert/strict"
import {readFileSync} from "node:fs"
import {runInNewContext} from "node:vm"

const source = readFileSync(new URL("../WorkspaceView.js", import.meta.url), "utf8")
const view = {}
runInNewContext(source, view, {filename: "WorkspaceView.js"})
const plain = value => JSON.parse(JSON.stringify(value))

const output = (id, name) => ({id, name, x: 0, y: 0, width: 1920, height: 1080, scale: 1})
const spaces = () => [
    {
        id: "h:7:s:1", name: "escrita", outputIds: ["DP-1"],
        active: true, focused: true, urgent: false, kind: "normal",
        address: "0xabc", x: 10, y: 20, w: 300, h: 200
    },
    {
        id: "h:7:s:2", name: "2", outputIds: ["HDMI-A-1"],
        active: false, focused: false, urgent: true, kind: "normal"
    },
    {
        id: "h:7:s:3", name: "special:teste", outputIds: ["DP-1"],
        active: false, focused: false, urgent: false, kind: "special"
    }
]
const windows = () => [
    {
        id: "h:7:w:1", appId: "org.Contas", title: "<b>Olá</b> & $(not-a-command)",
        active: false, spaceId: "h:7:s:1", outputIds: ["DP-1"],
        address: "0xf00", pid: 321, x: 1, y: 2, w: 30, h: 40,
        activate() { throw new Error("opaque activate") }
    },
    {
        id: "h:7:w:2", appId: "Calculadora", title: "<img src=x>",
        active: true, spaceId: "h:7:s:2", outputIds: ["HDMI-A-1"], fullscreen: true
    }
]
const snapshot = (fields = {}) => ({
    version: 1, backend: "hyprland", generation: 7, phase: "ready",
    outputs: [output("DP-1", "DP-1"), output("HDMI-A-1", "HDMI-A-1")],
    spaces: spaces(), windows: windows(),
    capabilities: {
        observeOutputs: {state: "available", reason: ""},
        observeSpaces: {state: "available", reason: ""},
        observeWindows: {state: "available", reason: ""}
    },
    ...fields
})
const context = (fields = {}) => ({
    backend: "hyprland", role: "lab", identityValid: true, generation: 7,
    canUseJay: false, canSwitchWorkspace: true, canFocusWindow: true,
    workspacePending: false, windowPending: false,
    workspaceIds: ["h:7:s:1", "h:7:s:2"],
    windowIds: ["h:7:w:1", "h:7:w:2"],
    snapshot: snapshot(),
    ...fields
})
const guard = (fields = {}) => ({locked: false, secure: false, ...fields})
const tools = (fields = {}) => ({recording: false, page: "", ...fields})

test("Qt 6 pure JS compatibility and forbidden action primitives guard", () => {
    for (const name of ["isHyprland", "validGeneration", "blocked", "snapshotPhase",
        "currentSnapshot", "spacesState", "windowsState", "spaces", "windows",
        "windowsForSpace", "spaceTarget", "windowTarget", "list", "text"]) {
        assert.equal(typeof view[name], "function", name)
    }
    assert.equal(/^\s*\.pragma\b/m.test(source), false)
    assert.equal(/^\s*(?:export|import)\b/m.test(source), false)
    assert.equal(/\beval\s*\(/.test(source), false)
    assert.equal(/\bFunction\b/.test(source), false)
    assert.equal(/XMLHttpRequest|WebSocket|require\s*\(/.test(source), false)
    assert.equal(/\.activate\s*\(/.test(source), false)
    assert.equal(/\.focusWindow\s*\(/.test(source), false)
    assert.equal(/\.switchWorkspace\s*\(/.test(source), false)
    assert.equal(/closeWindow|execDetached|Hyprland\.dispatch|Process|IpcHandler/.test(source), false)
})

test("Hyprland detection never claims Jay, none or editor contexts", () => {
    assert.equal(view.isHyprland(context()), true)
    assert.equal(view.isHyprland(context({canUseJay: undefined})), true)
    assert.equal(view.isHyprland(context({canUseJay: true})), false)
    assert.equal(view.isHyprland(context({backend: "jay"})), false)
    assert.equal(view.isHyprland(context({backend: "none"})), false)
    assert.equal(view.isHyprland(null), false)
    assert.equal(view.isHyprland(undefined), false)
})

test("Only a current, verified, ready projection is observed", () => {
    const good = view.currentSnapshot(context())
    assert.equal(good.version, 1)
    for (const bad of [
        null, undefined,
        context({identityValid: false}),
        context({role: "editor"}),
        context({backend: "jay"}),
        context({generation: 0}),
        context({generation: 7.5}),
        context({generation: 2147483648}),
        context({snapshot: null}),
        context({snapshot: snapshot({version: 2})}),
        context({snapshot: snapshot({backend: "jay"})}),
        context({snapshot: snapshot({generation: 8})}),
        context({snapshot: snapshot({phase: "starting"})}),
        context({snapshot: snapshot({phase: "detached"})}),
        context({snapshot: snapshot({spaces: null})}),
        context({snapshot: snapshot({windows: null})})
    ]) {
        assert.equal(view.currentSnapshot(bad), null)
    }
    assert.equal(view.spacesState(context()), "available")
    assert.equal(view.windowsState(context()), "available")
    assert.equal(view.spacesState(context({identityValid: false})), "detached")
    assert.equal(view.spacesState(context({snapshot: snapshot({phase: "starting"})})), "starting")
    for (const state of ["pending", "unavailable", "denied"]) {
        const ctx = context({snapshot: snapshot({capabilities: {
            observeOutputs: {state: "available", reason: ""},
            observeSpaces: {state, reason: "reason"},
            observeWindows: {state, reason: "reason"}
        }})})
        assert.equal(view.spacesState(ctx), state)
        assert.equal(view.windowsState(ctx), state)
        assert.deepEqual(plain(view.spaces(ctx)), [])
        assert.deepEqual(plain(view.windows(ctx)), [])
    }
})

test("Spaces copy only contract fields, keep opaque IDs and filter by normal output", () => {
    const rows = view.spaces(context())
    assert.equal(rows.length, 2)
    assert.deepEqual(plain(rows[0]), {
        id: "h:7:s:1", name: "escrita", outputIds: ["DP-1"],
        active: true, focused: true, urgent: false, kind: "normal"
    })
    assert.deepEqual(plain(rows[1]), {
        id: "h:7:s:2", name: "2", outputIds: ["HDMI-A-1"],
        active: false, focused: false, urgent: true, kind: "normal"
    })
    assert.notEqual(rows[0], context().snapshot.spaces[0])
    assert.notEqual(rows[0].outputIds, context().snapshot.spaces[0].outputIds)
    assert.doesNotMatch(JSON.stringify(rows), /0xabc|"address"|"x"|"w"|"h"/)
    assert.deepEqual(plain(view.spaces(context(), "DP-1")).map(row => row.id), ["h:7:s:1"])
    assert.deepEqual(plain(view.spaces(context(), "HDMI-A-1")).map(row => row.id), ["h:7:s:2"])
    assert.deepEqual(plain(view.spaces(context(), "missing")), [])
    const malformed = context({snapshot: snapshot({
        spaces: [
            null,
            {id: "", name: "x", outputIds: ["DP-1"], active: false, focused: false, urgent: false, kind: "normal"},
            {id: 7, name: "x", outputIds: ["DP-1"], active: false, focused: false, urgent: false, kind: "normal"},
            {id: "h:7:s:1", name: "first", outputIds: ["DP-1"], active: true, focused: false, urgent: false, kind: "normal"},
            {id: "h:7:s:1", name: "dup", outputIds: ["DP-1"], active: false, focused: false, urgent: false, kind: "normal"},
            {id: "h:7:s:4", name: "bad", outputIds: ["DP-1", 2], active: false, focused: false, urgent: false, kind: "normal"},
            {id: "h:7:s:5", name: 42, outputIds: ["DP-1"], active: 1, focused: "yes", urgent: 0, kind: "normal"}
        ]
    })})
    const projected = view.spaces(malformed)
    assert.deepEqual(plain(projected), [
        {id: "h:7:s:1", name: "first", outputIds: ["DP-1"],
            active: true, focused: false, urgent: false, kind: "normal"},
        {id: "h:7:s:5", name: "", outputIds: ["DP-1"],
            active: false, focused: false, urgent: false, kind: "normal"}
    ])
})

test("Windows keep literal titles, opaque IDs and no invented geometry", () => {
    const rows = view.windows(context())
    assert.equal(rows.length, 2)
    assert.deepEqual(plain(rows[0]), {
        id: "h:7:w:1", appId: "org.Contas", title: "<b>Olá</b> & $(not-a-command)",
        active: false, spaceId: "h:7:s:1", outputIds: ["DP-1"]
    })
    assert.deepEqual(plain(rows[1]), {
        id: "h:7:w:2", appId: "Calculadora", title: "<img src=x>",
        active: true, spaceId: "h:7:s:2", outputIds: ["HDMI-A-1"], fullscreen: true
    })
    const serialized = JSON.stringify(rows)
    assert.doesNotMatch(serialized, /0xf00|321|"x"|"y"|"w"|"h"|"activate"|"address"|"pid"/)
    assert.deepEqual(plain(view.windowsForSpace(rows, "h:7:s:1")).map(row => row.id), ["h:7:w:1"])
    assert.deepEqual(plain(view.windowsForSpace(rows, "h:7:s:2")).map(row => row.id), ["h:7:w:2"])
    assert.deepEqual(plain(view.windowsForSpace(rows, "")), [])
    assert.deepEqual(plain(view.windowsForSpace(rows, null)), [])
    const extra = context({snapshot: snapshot({
        windows: [
            null,
            {id: "", appId: "x", title: "x", active: false, spaceId: null, outputIds: []},
            {id: 4, appId: "x", title: "x", active: false, spaceId: null, outputIds: []},
            {id: "h:7:w:1", appId: "a", title: "a", active: false, spaceId: "h:7:s:1", outputIds: ["DP-1"], extra: "drop"},
            {id: "h:7:w:1", appId: "b", title: "b", active: true, spaceId: null, outputIds: []},
            {id: "h:7:w:3", appId: 7, title: {rich: true}, active: 1, spaceId: "elsewhere", outputIds: ["DP-1", 2, "HDMI-A-1"]}
        ]
    })})
    const projected = view.windows(extra)
    assert.deepEqual(plain(projected), [
        {id: "h:7:w:1", appId: "a", title: "a", active: false,
            spaceId: "h:7:s:1", outputIds: ["DP-1"]},
        {id: "h:7:w:3", appId: "", title: "", active: false,
            spaceId: "elsewhere", outputIds: ["DP-1", "HDMI-A-1"]}
    ])
    assert.equal(JSON.stringify(projected).includes("extra"), false)
})

test("spaceTarget validates generation, phase, opaque IDs, lock, pending and identity", () => {
    const ok = view.spaceTarget(context(), "h:7:s:1", 7, tools(), guard())
    assert.deepEqual(plain(ok), {ok: true, reason: "", key: "h:7:s:1", generation: 7})
    const reason = (...args) => view.spaceTarget(...args).reason
    assert.equal(reason(context(), "h:7:s:1", 6, tools(), guard()), "stale")
    assert.equal(reason(context(), "h:7:s:1", 7.5, tools(), guard()), "stale")
    assert.equal(reason(context({generation: 8, snapshot: snapshot({generation: 8})}),
        "h:7:s:1", 7, tools(), guard()), "stale")
    assert.equal(reason(context({identityValid: false}), "h:7:s:1", 7, tools(), guard()), "stale")
    assert.equal(reason(context({role: "editor"}), "h:7:s:1", 7, tools(), guard()), "stale")
    assert.equal(reason(context({backend: "jay"}), "h:7:s:1", 7, tools(), guard()), "stale")
    assert.equal(reason(context(), "h:7:s:1", 7, tools({recording: true}), guard()), "blocked")
    assert.equal(reason(context(), "h:7:s:1", 7, tools({page: "lock-preview"}), guard()), "blocked")
    assert.equal(reason(context(), "h:7:s:1", 7, tools(), guard({locked: true})), "blocked")
    assert.equal(reason(context(), "h:7:s:1", 7, tools(), guard({secure: true})), "blocked")
    assert.equal(reason(context({workspacePending: true}), "h:7:s:1", 7, tools(), guard()), "busy")
    assert.equal(reason(context({windowPending: true}), "h:7:s:1", 7, tools(), guard()), "busy")
    assert.equal(reason(context({canSwitchWorkspace: false}), "h:7:s:1", 7, tools(), guard()), "unsupported")
    assert.equal(reason(context({workspaceIds: undefined}), "h:7:s:1", 7, tools(), guard()), "unsupported")
    assert.equal(reason(context({workspaceIds: ["h:7:s:2"]}), "h:7:s:1", 7, tools(), guard()), "stale")
    assert.equal(reason(context({workspaceIds: ["h:7:s:9"]}), "h:7:s:9", 7, tools(), guard()), "stale")
    assert.equal(reason(context(), "escrita", 7, tools(), guard()), "stale")
    assert.equal(reason(context(), "1", 7, tools(), guard()), "stale")
    assert.equal(reason(context(), "", 7, tools(), guard()), "stale")
    assert.equal(reason(context(), null, 7, tools(), guard()), "stale")
    assert.equal(reason(context(), 1, 7, tools(), guard()), "stale")
    assert.equal(reason(context({snapshot: snapshot({phase: "starting"})}), "h:7:s:1", 7, tools(), guard()), "stale")
    assert.equal(reason(context({snapshot: snapshot({capabilities: {
        observeOutputs: {state: "available", reason: ""},
        observeSpaces: {state: "unavailable", reason: "module"},
        observeWindows: {state: "available", reason: ""}
    }})}), "h:7:s:1", 7, tools(), guard()), "stale")
    const special = context({snapshot: snapshot({
        spaces: [{id: "h:7:s:3", name: "special:teste", outputIds: ["DP-1"],
            active: false, focused: false, urgent: false, kind: "special"}]
    }), workspaceIds: ["h:7:s:3"]})
    assert.equal(reason(special, "h:7:s:3", 7, tools(), guard()), "stale")
    assert.equal(view.spaceTarget(context({workspaceIds: ["h:7:s:2"]}),
        "h:7:s:2", 7, tools(), guard()).ok, true)
})

test("windowTarget validates generation, phase, opaque IDs, lock, pending and identity", () => {
    const ok = view.windowTarget(context(), "h:7:w:1", 7, tools(), guard())
    assert.deepEqual(plain(ok), {ok: true, reason: "", key: "h:7:w:1", generation: 7})
    const reason = (...args) => view.windowTarget(...args).reason
    assert.equal(reason(context(), "h:7:w:1", 6, tools(), guard()), "stale")
    assert.equal(reason(context(), "h:7:w:1", 7.5, tools(), guard()), "stale")
    assert.equal(reason(context({generation: 8, snapshot: snapshot({generation: 8})}),
        "h:7:w:1", 7, tools(), guard()), "stale")
    assert.equal(reason(context({identityValid: false}), "h:7:w:1", 7, tools(), guard()), "stale")
    assert.equal(reason(context({role: "editor"}), "h:7:w:1", 7, tools(), guard()), "stale")
    assert.equal(reason(context(), "h:7:w:1", 7, tools({recording: true}), guard()), "blocked")
    assert.equal(reason(context(), "h:7:w:1", 7, tools({page: "lock-preview"}), guard()), "blocked")
    assert.equal(reason(context(), "h:7:w:1", 7, tools(), guard({locked: true})), "blocked")
    assert.equal(reason(context(), "h:7:w:1", 7, tools(), guard({secure: true})), "blocked")
    assert.equal(reason(context({windowPending: true}), "h:7:w:1", 7, tools(), guard()), "busy")
    assert.equal(reason(context({workspacePending: true}), "h:7:w:1", 7, tools(), guard()), "busy")
    assert.equal(reason(context({canFocusWindow: false}), "h:7:w:1", 7, tools(), guard()), "unsupported")
    assert.equal(reason(context({windowIds: undefined}), "h:7:w:1", 7, tools(), guard()), "unsupported")
    assert.equal(reason(context({windowIds: ["h:7:w:1"]}), "h:7:w:2", 7, tools(), guard()), "stale")
    assert.equal(reason(context({windowIds: ["h:7:w:9"]}), "h:7:w:9", 7, tools(), guard()), "stale")
    assert.equal(reason(context({windowIds: ["org.Contas"]}), "org.Contas", 7, tools(), guard()), "stale")
    assert.equal(reason(context(), "<b>Olá</b>", 7, tools(), guard()), "stale")
    assert.equal(reason(context(), "", 7, tools(), guard()), "stale")
    assert.equal(reason(context(), null, 7, tools(), guard()), "stale")
    assert.equal(reason(context(), 1, 7, tools(), guard()), "stale")
    assert.equal(reason(context({snapshot: snapshot({phase: "starting"})}), "h:7:w:1", 7, tools(), guard()), "stale")
    assert.equal(reason(context({snapshot: snapshot({capabilities: {
        observeOutputs: {state: "available", reason: ""},
        observeSpaces: {state: "available", reason: ""},
        observeWindows: {state: "unavailable", reason: "module"}
    }})}), "h:7:w:1", 7, tools(), guard()), "stale")
    const gone = context({snapshot: snapshot({windows: [windows()[1]]}), windowIds: ["h:7:w:1"]})
    assert.equal(reason(gone, "h:7:w:1", 7, tools(), guard()), "stale")
})

test("QML integration uses snapshot rows, opaque SessionContext actions and PlainText", () => {
    const overview = readFileSync(new URL("../Overview.qml", import.meta.url), "utf8")
    const map = readFileSync(new URL("../WorkspaceMap.qml", import.meta.url), "utf8")
    const launcher = readFileSync(new URL("../SpaceLauncher.qml", import.meta.url), "utf8")
    for (const text of [overview, map, launcher]) {
        assert.doesNotMatch(text, /Hyprland\.dispatch|execDetached|closeWindow/)
        assert.doesNotMatch(text, /WorkspaceView\.(spaceTarget|windowTarget)[\s\S]{0,200}\.activate\(\)/)
    }
    assert.match(overview, /WorkspaceView\.spaces\(context,tools\.output\?\.name \|\| ""\)/)
    assert.match(overview, /WorkspaceView\.windows\(context\)/)
    assert.match(overview, /WorkspaceView\.spaceTarget\(context,row\.id,context\?\.generation,tools,host\?\.guard\)/)
    assert.match(overview, /WorkspaceView\.windowTarget\(context,row\.id,context\?\.generation,tools,host\?\.guard\)/)
    assert.match(overview, /context\.switchWorkspace\(target\.key,target\.generation\)/)
    assert.match(overview, /context\.focusWindow\(target\.key,target\.generation\)/)
    assert.match(overview, /textFormat:Text\.PlainText/)
    assert.match(overview, /objectName:modelData \? \(view\.hyprland \? "overview-space-"\+modelData\.id : "overview-space-"\+modelData\.name\) : "overview-desktop"/)
    assert.match(overview, /objectName:"overview-window-"\+modelData\.id/)
    assert.match(map, /WorkspaceView\.spaces\(context, output\)/)
    assert.match(map, /WorkspaceView\.windows\(context\)/)
    assert.match(map, /WorkspaceView\.spaceTarget\(context,row\.id,context\.generation,tools,tools\.host\?\.guard\)/)
    assert.match(map, /WorkspaceView\.windowTarget\(context,win\.id,context\.generation,tools,tools\.host\?\.guard\)/)
    assert.match(map, /context\.switchWorkspace\(target\.key,target\.generation\)/)
    assert.match(map, /context\.focusWindow\(target\.key,target\.generation\)/)
    assert.match(map, /if \(hyprland\) return/)
    assert.match(map, /canCreate: live && !hyprland/)
    assert.match(map, /remembering: !sample && !hyprland/)
    assert.match(launcher, /if \(layout\.hyprland\) layout\.selectSpace\(index\)/)
    assert.match(launcher, /objectName:"workspace-window-"\+modelData\.id/)
    assert.match(launcher, /onClicked:layout\.focusWindow\(modelData\)/)
    assert.match(launcher, /layout\.hyprlandWindows\.filter\(w=>w\.spaceId===row\.id\)/)
})

test("workspace list uses only visible rows and leaves room for the first window", () => {
    const rows = [{id:"a"},{id:"b"},{id:"c"}]
    const clients = [ {spaceId:"a"}, ...Array.from({length:16},()=>({spaceId:"b"})) ]
    const single = view.boardMetrics(rows.slice(0,1),clients,1,390,400)
    assert.ok(single.height < 108 && single.row >= 32)
    assert.ok(single.header + single.row + single.pad <= single.height)
    assert.ok(view.boardMetrics(rows,clients,1,390,400).height > single.height)
    for (const scale of [.82,1,1.25,1.65])
        for (const width of [68,105,144,360,550]) {
            const dense = view.boardMetrics(rows,clients,scale,width,94)
            assert.ok(dense.height <= 94)
            assert.ok(dense.header + dense.row + dense.pad <= dense.height)
            assert.ok(dense.pad * 2 < width)
        }
    assert.ok(view.boardMetrics(rows,clients,1,390,400).height <= 260)
    assert.ok(view.boardMetrics([],[],1,390,400).height > 0)
})
