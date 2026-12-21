// Pure data helpers for the system tray strip.
// Imported as `import "TrayOrder.js" as TrayOrder`. No Qt object is created here.
// Keep this file free of Qt, DOM, network and filesystem access so it can be
// exercised with `node --test` and HOME=/nonexistent.

const MAX_LIMIT = 12
const DEFAULT_LIMIT = 6

function text(value) {
    return value === undefined || value === null ? "" : String(value)
}

function list(value) {
    if (value === undefined || value === null) return []
    if (typeof value === "string") return value.length ? [value] : []
    if (Array.isArray(value)) return value.slice()
    const length = Number(value.length)
    if (!isFinite(length) || length <= 0) return []
    const out = []
    for (let i = 0; i < length; ++i) out.push(value[i])
    return out
}

function ids(value) {
    const seen = Object.create(null)
    const out = []
    for (const entry of list(value)) {
        const id = text(entry).trim()
        if (!id || seen[id]) continue
        seen[id] = true
        out.push(id)
    }
    return out
}

function clampLimit(value) {
    if (value === undefined || value === null || value === "") return DEFAULT_LIMIT
    const number = Math.floor(Number(value))
    if (!isFinite(number)) return DEFAULT_LIMIT
    return Math.min(MAX_LIMIT, Math.max(1, number))
}

// Opt-in daily Hyprland session. The explicit host.hyprlandDaily flag is not
// enough by itself: the verified context must also be an attached Hyprland
// desktop. Ordinary attached, lab, editor and unverified contexts stay closed.
function dailyDesktop(host) {
    if (!host || typeof host !== "object") return false
    const context = host.compositor
    if (!context || typeof context !== "object") return false
    if (context.identityValid !== true) return false
    if (text(context.role) !== "attached") return false
    if (["niri","mangowc","labwc"].includes(text(context.backend)))
        return host.portableDaily === true && context.portableDesktop === true
    if (host.hyprlandDaily !== true || text(context.backend) !== "hyprland") return false
    if (context.hyprlandDesktop !== true) return false
    return true
}

// Freedesktop notification ownership in the daily session. Locking must keep
// this true so the server keeps org.freedesktop.Notifications while banners,
// panel exposure and actions are blocked by NoticeCenter.
function notificationsAllowed(host) {
    return dailyDesktop(host)
}

// The only place that decides whether the SNI service may be created.
// Editor, lab, ordinary attached and locked sessions are refused. Jay needs a
// verified managed identity. Hyprland managed stays gated by enableHyprland;
// the daily attached mode uses hyprlandDaily + dailyTray and ignores the
// contradictory managed-only preference.
function serviceAllowed(host, enableHyprland) {
    if (!host || typeof host !== "object") return false
    const context = host.compositor
    const guard = host.guard
    if (!context || typeof context !== "object") return false
    if (!guard || typeof guard !== "object") return false
    if (context.identityValid !== true) return false
    if (guard.locked === true || guard.secure === true) return false
    const backend = text(context.backend)
    if (dailyDesktop(host) && host.dailyTray === true) return true
    if (backend === "jay") {
        if (text(context.role) !== "managed") return false
        if (host.jayServices === false) return false
        if (context.canUseJay === false) return false
        return true
    }
    if (backend === "hyprland") {
        if (context.hyprlandDesktop !== true) return false
        if (text(context.role) !== "managed") return false
        return enableHyprland === true
    }
    return false
}

// Whether the bar may instantiate the tray slot. Managed/Jay keeps requiring
// the local tray preference. The daily attached mode follows host.dailyTray,
// which already accounts for desktop activation/defaults.
function trayVisible(host, enabled) {
    if (!host || typeof host !== "object") return false
    const context = host.compositor
    if (!context || typeof context !== "object") return false
    if (dailyDesktop(host) && host.dailyTray === true) return true
    return enabled === true && text(context.role) === "managed"
}

// Whether the tray accessory may load. The load is independent of item count
// so the Quickshell tray singleton starts even with zero status notifier items.
function trayActive(host, enabled) {
    if (!host || typeof host !== "object") return false
    const context = host.compositor
    if (!context || typeof context !== "object") return false
    const daily = dailyDesktop(host) && host.dailyTray === true
    if (!daily && enabled !== true) return false
    if (!daily && text(context.role) !== "managed") return false
    return serviceAllowed(host, true)
}

function normalizedToken(value) {
    return text(value).trim().toLowerCase()
}

// Tokens match the SNI id or a human name: full id, title, tooltip title or
// the resolved display name, always trimmed and case-insensitive.
function matchesToken(item, token) {
    const needle = normalizedToken(token)
    if (!needle || !item) return false
    const fields = [item.id, item.title, item.tooltipTitle, nameOf(item)]
    for (const field of fields) {
        if (normalizedToken(field) === needle) return true
    }
    return false
}

// Stable tray order: visible items first, requested pins in their requested
// order, then every remaining item in service order. Unknown pins are ignored
// and hidden tokens remove every matching item.
function arrange(items, pinned, hidden) {
    const hiddenTokens = ids(hidden)
    const visible = []
    for (const item of list(items)) {
        if (!item) continue
        let hide = false
        for (const token of hiddenTokens) {
            if (matchesToken(item, token)) {
                hide = true
                break
            }
        }
        if (hide) continue
        visible.push(item)
    }
    const used = []
    const ordered = []
    for (const pin of ids(pinned)) {
        let found = -1
        for (let i = 0; i < visible.length; ++i) {
            if (!used[i] && matchesToken(visible[i], pin)) {
                found = i
                break
            }
        }
        if (found < 0) continue
        used[found] = true
        ordered.push(visible[found])
    }
    for (let i = 0; i < visible.length; ++i) {
        if (!used[i]) ordered.push(visible[i])
    }
    return ordered
}

// `limit` is the number of tray icons shown before the overflow control.
// Expanding never drops items; the overflow control becomes the collapse
// control while the strip shows every arranged item.
function layout(items, limit, expanded) {
    const all = list(items)
    const cap = clampLimit(limit)
    const open = expanded === true
    const shown = open ? all.slice() : all.slice(0, cap)
    const pending = open ? [] : all.slice(shown.length)
    return {
        shown: shown,
        hidden: pending,
        overflow: pending.length,
        expanded: open,
        hasOverflow: all.length > cap,
        total: all.length,
        limit: cap
    }
}

function slots(items, limit, expanded) {
    const state = layout(items, limit, expanded)
    const out = state.shown.slice()
    if (state.hasOverflow) {
        out.push({
            trayOverflow: true,
            count: state.expanded ? 0 : state.overflow,
            expanded: state.expanded
        })
    }
    return out
}

function nameOf(item, fallback) {
    if (!item) return text(fallback)
    return text(item.title).trim() || text(item.tooltipTitle).trim() ||
        text(item.id).trim() || text(fallback)
}

function descriptionOf(item) {
    return item ? text(item.tooltipDescription).trim() : ""
}

function tooltipOf(item, fallback) {
    const name = nameOf(item, fallback)
    const detail = descriptionOf(item)
    return detail ? name + "\n" + detail : name
}

function initial(value) {
    const clean = text(value).trim()
    if (!clean) return "?"
    const first = Array.from(clean)[0]
    return first ? first.toUpperCase() : "?"
}

// QtQuick.Controls.ToolTip uses AutoText. Escape the three markup characters
// before handing an application-provided title or description to it.
function escapeTooltip(value) {
    return text(value).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
}

// Convert a wheel event to the StatusNotifierItem.scroll(delta, horizontal)
// contract. Angle deltas are in eighths of a degree; one notch is 120.
// High-resolution wheels and touchpads fall back to the sign of the delta.
function scrollCommand(angleX, angleY, pixelX, pixelY) {
    const ax = Number(angleX) || 0
    const ay = Number(angleY) || 0
    const px = Number(pixelX) || 0
    const py = Number(pixelY) || 0
    let horizontal = false
    let amount = 0
    let fallback = 0
    if (Math.abs(ax) > Math.abs(ay)) {
        horizontal = true
        amount = ax
        fallback = px
    } else if (Math.abs(ay) > 0) {
        horizontal = false
        amount = ay
        fallback = py
    } else if (Math.abs(px) > Math.abs(py)) {
        horizontal = true
        amount = px
        fallback = px
    } else if (Math.abs(py) > 0) {
        horizontal = false
        amount = py
        fallback = py
    } else {
        return null
    }
    let delta = Math.round(amount / 120)
    if (delta === 0) delta = fallback < 0 ? -1 : 1
    return { delta: delta, horizontal: horizontal }
}
