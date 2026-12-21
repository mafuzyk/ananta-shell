import assert from "node:assert/strict"
import fs from "node:fs"
import path from "node:path"
import test from "node:test"
import vm from "node:vm"

const snapshotPath = path.resolve(import.meta.dirname, "../adapters/wayland/Snapshot.js")
const snapshotSource = fs.readFileSync(snapshotPath, "utf8")

function loadSnapshot() {
    const context = { Map, Set, Array, Number, Object, JSON, String, RegExp }
    vm.runInNewContext(snapshotSource, context, { filename: snapshotPath })
    return context
}

function baseCtx(overrides = {}) {
    return {
        backend: "wayland",
        identityValid: true,
        role: "lab",
        generation: 1,
        outputs: [
            { id: "DP-1", name: "DP-1", x: 0, y: 0, width: 1920, height: 1080, scale: 1 }
        ],
        ...overrides
    }
}

test("rejects invalid or detached contexts and permanently retires", () => {
    const { createSession } = loadSnapshot()
    const session = createSession()

    const bad = session.project(baseCtx({ backend: "x11" }), { toplevels: [] }, false)
    assert.equal(bad.phase, "detached")
    assert.equal(bad.capabilities.observeWindows.state, "unavailable")
    assert.equal(bad.capabilities.observeSpaces.state, "unavailable")

    // Once retired, even a valid context is rejected.
    const after = session.project(baseCtx(), { toplevels: [] }, false)
    assert.equal(after.phase, "detached")
    assert.equal(session.accepts(baseCtx()), false)
})

test("retires on generation or backend mismatch", () => {
    const { createSession } = loadSnapshot()
    const session = createSession()
    const win = { appId: "org.gnome.Terminal", title: "Shell", screens: [{ name: "DP-1" }], activated: true }

    const ok = session.project(baseCtx({ backend: "niri", generation: 2 }), { toplevels: [win], activeToplevel: win }, false)
    assert.equal(ok.phase, "ready")
    assert.equal(ok.windows.length, 1)

    const mismatch = session.project(baseCtx({ backend: "labwc", generation: 2 }), { toplevels: [win] }, false)
    assert.equal(mismatch.phase, "detached")
    assert.equal(session.perform(baseCtx({ backend: "niri", generation: 2 }), 2), "stale")
})

test("preserves opaque window IDs across title/order changes and retires closed windows", () => {
    const { createSession } = loadSnapshot()
    const session = createSession()
    const w1 = { appId: "firefox", title: "<b>Literal</b> & raw", screens: [{ name: "DP-1" }], activated: false }
    const w2 = { appId: "code", title: "editor.qml", screens: [{ name: "DP-1" }], activated: true }

    const s1 = session.project(baseCtx(), { toplevels: [w1, w2], activeToplevel: w2 }, false)
    assert.equal(s1.phase, "ready")
    assert.equal(s1.windows.length, 2)
    assert.equal(s1.windows[0].title, "<b>Literal</b> & raw")
    const id1 = s1.windows[0].id
    const id2 = s1.windows[1].id
    assert.match(id1, /^w:1:w:\d+$/)
    assert.notEqual(id1, id2)

    // Change title and order; IDs stay stable.
    w1.title = "Updated title"
    const s2 = session.project(baseCtx(), { toplevels: [w2, w1], activeToplevel: w1 }, false)
    assert.equal(s2.windows[0].id, id2)
    assert.equal(s2.windows[1].id, id1)
    assert.equal(s2.windows[1].active, true)

    // Close w2; it disappears and its target is retired.
    w2.closed = true
    const s3 = session.project(baseCtx(), { toplevels: [w1, w2], activeToplevel: w1 }, false)
    assert.equal(s3.windows.length, 1)
    assert.equal(s3.windows[0].id, id1)
    const targets = session.windowTargets(baseCtx(), { toplevels: [w1, w2] }, 1)
    assert.equal(targets.has(id1), true)
    assert.equal(targets.has(id2), false)
})

test("dockEntries groups open windows by appId", () => {
    const { createSession } = loadSnapshot()
    const session = createSession()
    const w1 = { appId: "kitty", title: "tab 1", screens: [{ name: "DP-1" }], activated: false }
    const w2 = { appId: "kitty", title: "tab 2", screens: [{ name: "DP-1" }], activated: true }
    const w3 = { appId: "", title: "untitled", screens: [], activated: false }

    const snap = session.project(baseCtx(), { toplevels: [w1, w2, w3], activeToplevel: w2 }, false)
    const dock = session.dockEntries(snap)
    assert.equal(dock.length, 2)
    const kitty = dock.find(g => g.appId === "kitty")
    assert.ok(kitty)
    assert.equal(kitty.active, true)
    assert.equal(kitty.windowIds.length, 2)
    const unknown = dock.find(g => g.appId === "unknown")
    assert.ok(unknown)
    assert.equal(unknown.active, false)
})

test("projects Niri and MangoWC workspaces via safe IPC state and drops invalid selectors", () => {
    const { createSession } = loadSnapshot()
    const session = createSession()
    const ctx = baseCtx({ backend: "niri" })
    const wsState = {
        available: true,
        spaces: [
            { selector: 1, name: "main", output: "DP-1", active: true, focused: true, urgent: false },
            { selector: -5, name: "bad", output: "DP-1" },
            { selector: "ok\nnewline", name: "bad2", output: "DP-1" }
        ]
    }
    const snap = session.project(ctx, { toplevels: [] }, false, wsState)
    assert.equal(snap.phase, "ready")
    assert.equal(snap.capabilities.observeSpaces.state, "available")
    assert.equal(snap.spaces.length, 1)
    assert.equal(snap.spaces[0].name, "main")
    assert.deepEqual(Array.from(snap.spaces[0].outputIds), ["DP-1"])
    const targets = session.spaceTargets(ctx, 1)
    assert.equal(targets.size, 1)
    assert.equal(targets.get(snap.spaces[0].id).selector, 1)
})

test("labwc only exposes workspaces after ext-workspace sends a batch", () => {
    const { createSession } = loadSnapshot()
    const session = createSession()
    const ctx = baseCtx({ backend: "labwc" })
    const snap = session.project(ctx, { toplevels: [] }, false, null)
    assert.equal(snap.version, 1)
    assert.equal(snap.backend, "labwc")
    assert.equal(snap.capabilities.observeSpaces.state, "unavailable")
    assert.equal(snap.spaces.length, 0)
    assert.ok(Array.isArray(snap.limitations) && snap.limitations.length > 0)
    const live = session.project(ctx, { toplevels: [] }, false, { available: true, spaces: [{ selector: 1, name: "1" }] })
    assert.equal(live.spaces.length, 1)
    assert.deepEqual(Array.from(live.spaces[0].outputIds), ['DP-1'])
})

test("perform returns unsupported for valid generation and stale for wrong generation", () => {
    const { createSession } = loadSnapshot()
    const session = createSession()
    const ctx = baseCtx({ generation: 7 })
    session.project(ctx, { toplevels: [] }, false)
    assert.equal(session.perform(ctx, 7), "unsupported")
    assert.equal(session.perform(ctx, 6), "stale")
})
