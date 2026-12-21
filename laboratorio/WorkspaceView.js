// Pure workspace/window decisions shared by Overview, WorkspaceMap and
// SpaceLauncher when the active backend is Hyprland. Only sanitized observation
// rows and opaque IDs cross this module: no Qt objects, DOM, network, files,
// timers, IPC or commands live here. Jay keeps its own WindowManager path.

function list(value) {
    if (value === undefined || value === null) return []
    if (Array.isArray(value)) return value
    const length = Number(value.length)
    if (!isFinite(length) || length <= 0) return []
    const out = []
    for (let i = 0; i < length; ++i) out.push(value[i])
    return out
}

function text(value) {
    return typeof value === "string" ? value : ""
}

function validGeneration(value) {
    return Number.isInteger(value) && value > 0 && value <= 2147483647
}

function isHyprland(context) {
    return !!context && context.canUseJay !== true && (context.backend === "hyprland" ||
        (context.portableDesktop === true && ["niri", "mangowc", "labwc"].includes(context.backend)))
}

function allowedRole(context) {
    return ["lab", "attached", "managed"].includes(context && context.role)
}

// Effective blocking conditions shared with the launcher, dock and bar.
function blocked(tools, guard) {
    return !!((tools && (tools.recording === true || tools.page === "lock-preview")) ||
        (guard && (guard.locked === true || guard.secure === true)))
}

function snapshotPhase(context) {
    if (!isHyprland(context) || context.identityValid !== true ||
        !validGeneration(context.generation) || !allowedRole(context)) return "detached"
    const value = context.snapshot
    if (!value || typeof value !== "object" || value.version !== 1 ||
        value.backend !== context.backend || value.generation !== context.generation ||
        !["starting", "ready", "detached"].includes(value.phase)) return "detached"
    return value.phase
}

// Only a current, verified, ready projection is renderable or actionable.
function currentSnapshot(context) {
    if (snapshotPhase(context) !== "ready") return null
    const value = context.snapshot
    if (!Array.isArray(value.spaces) || !Array.isArray(value.windows)) return null
    return value
}

function capabilityState(value, key) {
    const cap = value && value.capabilities ? value.capabilities[key] : null
    if (!cap || typeof cap !== "object" ||
        !["available", "unavailable", "denied", "pending"].includes(cap.state)) return "unavailable"
    return cap.state
}

function spacesState(context) {
    const phase = snapshotPhase(context)
    if (phase !== "ready") return phase
    const value = currentSnapshot(context)
    if (!value) return "detached"
    return capabilityState(value, "observeSpaces")
}

function windowsState(context) {
    const phase = snapshotPhase(context)
    if (phase !== "ready") return phase
    const value = currentSnapshot(context)
    if (!value) return "detached"
    return capabilityState(value, "observeWindows")
}

// Copy only contract fields into fresh rows. Names are labels, never IDs.
function spaces(context, outputName) {
    const value = currentSnapshot(context)
    if (!value || capabilityState(value, "observeSpaces") !== "available") return []
    const output = text(outputName)
    const seen = new Set()
    const rows = []
    for (const space of value.spaces) {
        if (!space || typeof space !== "object" || typeof space.id !== "string" || !space.id) continue
        if (seen.has(space.id)) continue
        if (space.kind !== "normal") continue
        if (!Array.isArray(space.outputIds) ||
            !space.outputIds.every(id => typeof id === "string" && !!id)) continue
        if (output && !space.outputIds.includes(output)) continue
        seen.add(space.id)
        rows.push({
            id: space.id,
            name: text(space.name),
            outputIds: space.outputIds.slice(),
            active: space.active === true,
            focused: space.focused === true,
            urgent: space.urgent === true,
            kind: "normal"
        })
    }
    return rows
}

// Windows are shown as icons and literal titles only; no geometry or native
// handles are invented from the observation snapshot.
function windows(context) {
    const value = currentSnapshot(context)
    if (!value || capabilityState(value, "observeWindows") !== "available") return []
    const seen = new Set()
    const rows = []
    for (const win of value.windows) {
        if (!win || typeof win !== "object" || typeof win.id !== "string" || !win.id) continue
        if (seen.has(win.id)) continue
        seen.add(win.id)
        const row = {
            id: win.id,
            appId: text(win.appId),
            title: text(win.title),
            active: win.active === true,
            spaceId: typeof win.spaceId === "string" && win.spaceId ? win.spaceId : null,
            outputIds: Array.isArray(win.outputIds)
                ? win.outputIds.filter(id => typeof id === "string" && !!id) : []
        }
        if (win.fullscreen === true) row.fullscreen = true
        rows.push(row)
    }
    return rows
}

function windowsForSpace(rows, spaceId) {
    if (typeof spaceId !== "string" || !spaceId) return []
    return list(rows).filter(row => row && row.spaceId === spaceId)
}

function fail(reason) {
    return {ok: false, reason: reason, key: "", generation: 0}
}

// Validate a click against the live context before the view asks
// SessionContext to perform it. The caller only ever receives an opaque ID
// already present in the adapter's authorized list and in the snapshot.
function spaceTarget(context, key, epoch, tools, guard) {
    if (!isHyprland(context) || context.identityValid !== true) return fail("stale")
    if (!validGeneration(epoch) || !validGeneration(context.generation) ||
        context.generation !== epoch) return fail("stale")
    if (context.canSwitchWorkspace !== true || !Array.isArray(context.workspaceIds))
        return fail("unsupported")
    if (blocked(tools, guard)) return fail("blocked")
    if (context.workspacePending === true || context.windowPending === true) return fail("busy")
    const value = currentSnapshot(context)
    if (!value || capabilityState(value, "observeSpaces") !== "available") return fail("stale")
    if (typeof key !== "string" || !key) return fail("stale")
    if (!context.workspaceIds.includes(key)) return fail("stale")
    let found = null
    for (const space of value.spaces) {
        if (space && space.id === key) { found = space; break }
    }
    if (!found || found.kind !== "normal" || !Array.isArray(found.outputIds) ||
        (found.outputIds.length !== 1 && context.backend !== "labwc") || typeof found.outputIds[0] !== "string" ||
        !found.outputIds[0]) return fail("stale")
    return {ok: true, reason: "", key: key, generation: epoch}
}

function windowTarget(context, key, epoch, tools, guard) {
    if (!isHyprland(context) || context.identityValid !== true) return fail("stale")
    if (!validGeneration(epoch) || !validGeneration(context.generation) ||
        context.generation !== epoch) return fail("stale")
    if (context.canFocusWindow !== true || !Array.isArray(context.windowIds))
        return fail("unsupported")
    if (blocked(tools, guard)) return fail("blocked")
    if (context.windowPending === true || context.workspacePending === true) return fail("busy")
    const value = currentSnapshot(context)
    if (!value || capabilityState(value, "observeWindows") !== "available") return fail("stale")
    if (typeof key !== "string" || !key) return fail("stale")
    if (!context.windowIds.includes(key)) return fail("stale")
    let found = false
    for (const win of value.windows) {
        if (win && win.id === key) { found = true; break }
    }
    if (!found) return fail("stale")
    return {ok: true, reason: "", key: key, generation: epoch}
}

// Snapshot tiles contain a list, not a scaled image. Size every tile to the
// busiest workspace on the current page, then let long lists scroll.
function boardMetrics(page, clients, scale, width, available) {
    const limit = Math.max(1, Math.floor(available))
    const dense = width < 165 * scale
    const pad = Math.max(2, Math.min(Math.round((dense ? 6 : 10) * scale), Math.floor(width / 9)))
    const header = Math.min(Math.round((dense ? 27 : 34) * scale), Math.floor(limit * .44))
    const gap = Math.max(1, Math.round(3 * scale))
    const row = Math.max(1, Math.min(Math.round((dense ? 30 : 36) * scale), limit - pad - header))
    let rows = 1
    for (const space of page)
        rows = Math.max(rows, Math.min(5, windowsForSpace(clients, space.id).length))
    return {header, row, pad, gap, dense,
            height: Math.min(limit, header + rows * row + (rows - 1) * gap + pad)}
}
