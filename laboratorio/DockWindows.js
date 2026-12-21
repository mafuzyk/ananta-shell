// Pure window decisions shared by AppDock.qml and AppStrip.qml. Jay keeps its
// live Toplevel handles; Hyprland only receives the sanitized observation rows
// and opaque window IDs. No Qt objects, DOM, network, files, timers, IPC or
// commands live here so the rules run under `node --test` with HOME=/nonexistent.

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

// Permission to focus is distinct from permission to observe. Read-only dock
// rows still come from the snapshot when this is false.
function hasFocusPermission(context) {
    return isHyprland(context) && context.identityValid === true &&
        context.canFocusWindow === true && Array.isArray(context.windowIds)
}

function currentSnapshot(context, snapshot) {
    const value = snapshot === undefined ? (context && context.snapshot) : snapshot
    if (!isHyprland(context) || context.identityValid !== true ||
        !validGeneration(context.generation) || !value ||
        value.version !== 1 || value.backend !== context.backend ||
        value.generation !== context.generation || value.phase !== "ready" ||
        !Array.isArray(value.windows)) return null
    return value
}

// Adapt only contract fields into dock rows. A fresh array is returned so
// delegates track snapshot changes; IDs stay opaque and are never selectors.
function hyprlandWindows(context, snapshot) {
    const value = currentSnapshot(context, snapshot)
    if (!value) return []
    const seen = new Set()
    const rows = []
    for (let i = 0; i < value.windows.length; ++i) {
        const win = value.windows[i]
        if (!win || typeof win !== "object" || typeof win.id !== "string" || !win.id) continue
        if (seen.has(win.id)) continue
        seen.add(win.id)
        const row = {
            id: win.id,
            appId: text(win.appId),
            title: text(win.title),
            activated: win.active === true,
            active: win.active === true,
            outputIds: Array.isArray(win.outputIds) ? win.outputIds.filter(id => typeof id === "string") : [],
            spaceId: typeof win.spaceId === "string" ? win.spaceId : null,
            hyprland: true
        }
        if (win.fullscreen === true) row.fullscreen = true
        rows.push(row)
    }
    return rows
}

function activeWindow(windows) {
    const rows = list(windows)
    for (let i = 0; i < rows.length; ++i) {
        const win = rows[i]
        if (win && (win.activated === true || win.active === true)) return win
    }
    return null
}

function blocked(tools, guard) {
    return !!((tools && (tools.recording === true || tools.page === "lock-preview")) ||
        (guard && (guard.locked === true || guard.secure === true)))
}

// Effective focus capability at this instant, including pending operations
// and the same blocking conditions as the launcher/search and bar controls.
function canFocus(context, tools, guard) {
    if (!hasFocusPermission(context) || blocked(tools, guard)) return false
    if (context.windowPending === true || context.workspacePending === true) return false
    return !!currentSnapshot(context)
}

// Validate a click against the live context before asking SessionContext to
// focus. Returns {ok, reason, key, generation}; the caller never sees a native
// handle, address, selector or command.
function focusTarget(context, key, epoch, tools, guard) {
    function fail(reason) {
        return {ok: false, reason: reason, key: "", generation: 0}
    }
    if (!isHyprland(context) || context.identityValid !== true) return fail("stale")
    if (!validGeneration(epoch) || !validGeneration(context.generation) ||
        context.generation !== epoch) return fail("stale")
    if (context.canFocusWindow !== true || !Array.isArray(context.windowIds)) return fail("unsupported")
    if (blocked(tools, guard)) return fail("blocked")
    if (context.windowPending === true || context.workspacePending === true) return fail("busy")
    const snapshot = currentSnapshot(context)
    if (!snapshot) return fail("stale")
    if (typeof key !== "string" || !key) return fail("stale")
    if (!context.windowIds.includes(key)) return fail("stale")
    let found = false
    for (let i = 0; i < snapshot.windows.length; ++i) {
        const win = snapshot.windows[i]
        if (win && win.id === key) { found = true; break }
    }
    if (!found) return fail("stale")
    return {ok: true, reason: "", key: key, generation: epoch}
}

function indexOfWindow(windows, reference) {
    if (!reference) return -1
    const rows = list(windows)
    if (typeof reference === "string") {
        for (let i = 0; i < rows.length; ++i) {
            const row = rows[i]
            if (row && row.hyprland === true && row.id === reference) return i
        }
        return -1
    }
    for (let i = 0; i < rows.length; ++i) if (rows[i] === reference) return i
    if (reference.hyprland === true && typeof reference.id === "string") {
        for (let i = 0; i < rows.length; ++i) {
            const row = rows[i]
            if (row && row.hyprland === true && row.id === reference.id) return i
        }
    }
    return -1
}

function sameWindow(left, right) {
    if (!left || !right) return false
    if (left === right) return true
    if (typeof left === "string" || typeof right === "string") {
        const row = typeof left === "string" ? right : left
        const id = typeof left === "string" ? left : right
        return !!(row && row.hyprland === true && row.id === id)
    }
    return !!(left.hyprland === true && right.hyprland === true &&
        typeof left.id === "string" && left.id === right.id)
}

// Same wrap-around gesture as the Jay dock: a pending requested target wins
// until it becomes active or the short timer expires.
function nextWindow(windows, active, requested) {
    const rows = list(windows).filter(Boolean)
    if (!rows.length) return null
    let index = indexOfWindow(rows, requested)
    if (index < 0) index = indexOfWindow(rows, active)
    return rows[(index + 1) % rows.length]
}

// Attached Qt tooltips use AutoText. Escape window titles and app labels so a
// title is never interpreted as rich text or an external image reference.
function tooltip(value) {
    const valueText = value === undefined || value === null ? "" : String(value)
    if (valueText.indexOf("<") < 0) return valueText
    return "<span>" + valueText.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;") + "</span>"
}
