// Generic Wayland projection via Quickshell.Wayland ToplevelManager.
// Pure JS: no imports, IPC, persistence, or implicit commands.

const SUPPORTED_BACKENDS = new Set(["wayland", "niri", "mangowc", "labwc"])
const VALID_ROLES = new Set(["lab", "managed", "attached"])

const LIMITATIONS = {
    wayland: [
        "no-workspace-protocol: Quickshell 0.3.2 exposes zwlr_foreign_toplevel_manager_v1 only, not ext-workspace.",
        "ephemeral-window-ids: Toplevel has no persistent compositor handle ID; opaque IDs live only for the QObject lifetime."
    ],
    niri: [
        "workspace-via-ipc: Workspace observation and switching require a verified $NIRI_SOCKET Unix socket.",
        "ephemeral-window-ids: Window focus/close via ToplevelManager relies on live QObject identity; no cross-restart handle ID."
    ],
    mangowc: [
        "workspace-via-ipc: Tag/workspace observation and switching require a verified MangoWC IPC socket ($MANGO_INSTANCE_SIGNATURE).",
        "dwl-ipc-deprecated: dwl-ipc-unstable-v2 was deprecated in MangoWC v0.14.0; JSON socket IPC is used instead.",
        "ephemeral-window-ids: ToplevelManager provides no tag/workspace assignment per QObject."
    ],
    labwc: [
        "global-desktops: labwc shares ext-workspace desktops across all outputs."
    ]
}

function validGeneration(value) {
    return Number.isInteger(value) && value > 0 && value <= 2147483647
}

function list(value) {
    // Qt exposes model.values as a sequence, not necessarily an Array.
    return !!value && typeof value === "object" && Number.isInteger(value.length) && value.length >= 0
}

function text(value) {
    return typeof value === "string" ? value : ""
}

function normalizeBackend(value) {
    const raw = text(value).toLowerCase()
    return SUPPORTED_BACKENDS.has(raw) ? raw : "wayland"
}

function limitationsFor(backend) {
    const key = normalizeBackend(backend)
    return (LIMITATIONS[key] || LIMITATIONS.wayland).slice()
}

function validContext(ctx) {
    return !!ctx
        && SUPPORTED_BACKENDS.has(text(ctx.backend).toLowerCase())
        && ctx.identityValid === true
        && VALID_ROLES.has(ctx.role)
        && validGeneration(ctx.generation)
        && list(ctx.outputs)
}

function logicalOutputs(records) {
    const outputs = new Map()
    for (let i = 0; i < records.length; ++i) {
        const out = records[i]
        if (!out || out.isPlaceholder || out.placeholder || !text(out.name).trim()
            || out.id !== out.name) continue
        const {id, name, x, y, width, height, scale} = out
        if (outputs.has(name) || !Number.isInteger(x) || !Number.isInteger(y)
            || !Number.isInteger(width) || width <= 0 || !Number.isInteger(height) || height <= 0
            || !Number.isFinite(scale) || scale <= 0) {
            outputs.set(name, null)
            continue
        }
        outputs.set(name, {id, name, x, y, width, height, scale})
    }
    return Array.from(outputs.values()).filter(Boolean)
}

function distinct(objects) {
    const seen = new Set()
    for (let i = 0; i < objects.length; ++i) {
        const obj = objects[i]
        if (obj && typeof obj === "object") seen.add(obj)
    }
    return Array.from(seen)
}

function screenOutputIds(screens, validOutputIds) {
    if (!list(screens) || !validOutputIds.size) return []
    const found = []
    const seen = new Set()
    for (let i = 0; i < screens.length; ++i) {
        const screen = screens[i]
        const name = text(screen && screen.name)
        if (name && validOutputIds.has(name) && !seen.has(name)) {
            seen.add(name)
            found.push(name)
        }
    }
    return found
}

function validSpaceRecord(row) {
    if (!row || typeof row !== "object") return false
    if (typeof row.selector !== "string" && typeof row.selector !== "number") return false
    if (typeof row.selector === "string" && (!row.selector || row.selector.length > 128 || /[\x00-\x1f\x7f]/.test(row.selector))) return false
    if (typeof row.selector === "number" && (!Number.isInteger(row.selector) || row.selector < 0)) return false
    return true
}

function createSession() {
    let generation = null
    let backend = "wayland"
    let retired = false
    let seenWindow = false
    let seenSpace = false
    let serial = 0
    // Live Maps only: Qt's JS engine can crash on WeakMap lookups after QObject GC.
    let windowIds = new Map()
    let spaceIds = new Map()
    let spaceSelectors = new Map()

    function accepts(ctx) {
        if (!retired && validContext(ctx)) {
            const nextBackend = normalizeBackend(ctx.backend)
            if (generation === null) {
                generation = ctx.generation
                backend = nextBackend
            }
            if (ctx.generation === generation && nextBackend === backend) return true
        }
        // Never silently reattach a ToplevelManager singleton to a different session.
        retired = true
        windowIds.clear()
        spaceIds.clear()
        spaceSelectors.clear()
        return false
    }

    function project(ctx, source, failed, workspaceState) {
        const valid = accepts(ctx)
        const activeBackend = valid ? backend : (ctx ? normalizeBackend(ctx.backend) : "wayland")
        const outputs = valid ? logicalOutputs(ctx.outputs) : []
        const validOutputIds = new Set(outputs.map(o => o.id))
        const result = {
            version: 1,
            backend: activeBackend,
            generation: ctx && validGeneration(ctx.generation) ? ctx.generation : 0,
            phase: valid ? "starting" : "detached",
            outputs,
            spaces: [],
            windows: [],
            capabilities: {},
            limitations: limitationsFor(activeBackend)
        }
        const caps = result.capabilities
        caps.observeOutputs = !valid ? {state: "unavailable", reason: "detached"}
            : outputs.length ? {state: "available", reason: ""} : {state: "pending", reason: "outputs"}

        function finish(winState, winReason, spaceState, spaceReason) {
            caps.observeWindows = {state: winState, reason: winReason}
            caps.observeSpaces = {state: spaceState, reason: spaceReason}
            if (valid && winState !== "pending") result.phase = "ready"
            return result
        }

        if (!valid) return finish("unavailable", "detached", "unavailable", "detached")
        if (failed) return finish("unavailable", "module", "unavailable", "module")
        if (!source || !outputs.length) return finish("pending", "loading", "pending", "loading")
        if (!list(source.toplevels)) return finish("unavailable", "models", "unavailable", "models")

        // Windows via Quickshell.Wayland ToplevelManager
        const nextWindowIds = new Map()
        for (const win of distinct(source.toplevels)) {
            if (win.closed === true) continue
            const appId = text(win.appId)
            const title = text(win.title)
            const outIds = screenOutputIds(win.screens, validOutputIds)
            let id = windowIds.get(win)
            if (!id) {
                id = "w:" + generation + ":w:" + (++serial)
            }
            nextWindowIds.set(win, id)
            const row = {
                id,
                appId,
                title,
                outputIds: outIds,
                spaceId: null,
                active: source.activeToplevel === win || win.activated === true
            }
            if (win.fullscreen === true) row.fullscreen = true
            if (win.maximized === true) row.maximized = true
            if (win.minimized === true) row.minimized = true
            result.windows.push(row)
        }
        windowIds = nextWindowIds
        seenWindow = seenWindow || result.windows.length > 0

        // Workspaces via optional safe IPC (Niri / MangoWC only)
        const ipcSupportsSpaces = activeBackend !== "wayland"
        let spaceState = "unavailable"
        let spaceReason = ipcSupportsSpaces ? "no-ipc" : "no-ipc-protocol"
        if (ipcSupportsSpaces && workspaceState && typeof workspaceState === "object") {
            if (workspaceState.available === true && list(workspaceState.spaces)) {
                const nextSpaceIds = new Map()
                const nextSpaceSelectors = new Map()
                for (let i = 0; i < workspaceState.spaces.length; ++i) {
                    const row = workspaceState.spaces[i]
                    if (!validSpaceRecord(row)) continue
                    const key = JSON.stringify([activeBackend, row.output, row.selector])
                    let id = spaceIds.get(key)
                    if (!id) id = "w:" + generation + ":s:" + (++serial)
                    nextSpaceIds.set(key, id)
                    nextSpaceSelectors.set(id, {
                        id,
                        backend: activeBackend,
                        selector: row.selector,
                        name: text(row.name),
                        output: text(row.output)
                    })
                    const outputIds = activeBackend === "labwc" ? Array.from(validOutputIds) :
                        row.output && validOutputIds.has(row.output) ? [row.output] : []
                    result.spaces.push({
                        id,
                        name: text(row.name),
                        outputIds,
                        active: row.active === true,
                        focused: row.focused === true,
                        urgent: row.urgent === true,
                        kind: "normal"
                    })
                }
                spaceIds = nextSpaceIds
                spaceSelectors = nextSpaceSelectors
                seenSpace = seenSpace || result.spaces.length > 0
                spaceState = seenSpace ? "available" : "pending"
                spaceReason = seenSpace ? "" : "no-observation"
            } else if (workspaceState.reason) {
                spaceReason = text(workspaceState.reason)
            }
        } else {
            spaceIds.clear()
            spaceSelectors.clear()
        }

        result.phase = "ready"
        caps.observeWindows = seenWindow
            ? {state: "available", reason: ""}
            : {state: "pending", reason: "no-observation"}
        caps.observeSpaces = {state: spaceState, reason: spaceReason}
        return result
    }

    function perform(ctx, requestedGeneration) {
        return accepts(ctx) && requestedGeneration === generation ? "unsupported" : "stale"
    }

    function windowTargets(ctx, source, epoch) {
        const live = new Map()
        if (retired || !validContext(ctx) || ctx.generation !== generation || epoch !== generation
            || !source || !list(source.toplevels)) return live
        for (const win of distinct(source.toplevels)) {
            if (win.closed === true) continue
            const id = windowIds.get(win)
            if (!id) continue
            live.set(id, {
                id,
                toplevel: win,
                appId: text(win.appId),
                title: text(win.title),
                active: source.activeToplevel === win || win.activated === true
            })
        }
        return live
    }

    function spaceTargets(ctx, epoch) {
        const live = new Map()
        if (retired || !validContext(ctx) || ctx.generation !== generation || epoch !== generation) return live
        for (const [id, target] of spaceSelectors) {
            live.set(id, target)
        }
        return live
    }

    function dockEntries(snapshot) {
        if (!snapshot || !list(snapshot.windows)) return []
        const groups = new Map()
        for (let i = 0; i < snapshot.windows.length; ++i) {
            const win = snapshot.windows[i]
            if (!win || !text(win.id)) continue
            const key = text(win.appId) || "unknown"
            let group = groups.get(key)
            if (!group) {
                group = {appId: key, active: false, windowIds: [], windows: []}
                groups.set(key, group)
            }
            if (win.active === true) group.active = true
            group.windowIds.push(win.id)
            group.windows.push({id: win.id, title: text(win.title), active: win.active === true})
        }
        return Array.from(groups.values())
    }

    return {accepts, project, perform, windowTargets, spaceTargets, dockEntries, limitationsFor}
}
