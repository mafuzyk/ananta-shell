// Pure decisions for the Ananta dock: settings, grouping, navigation,
// scrolling and geometry. Shared by AppDock.qml/DockHost.qml through
// `import "DockRules.js" as DockRules`. No Qt objects, DOM, network, files or
// timers live here so the rules can run under `node --test` and HOME=/nonexistent.

const DEFAULTS = {
    spacing: 5, padding: 8, magnify: 100, cascade: true, limit: 14, scroll: true,
    showRunning: true, indicators: true, focusRunning: true, onlyScreen: false,
    background: true, opacity: 95, delay: 520, tooltips: true
}

const STRIP_DEFAULTS = {
    glass: ["files", "apps", "browser", "images", "agenda", "notes", "now", "wallpaper", "calc", "editor", "terminal", "settings"],
    rail: ["browser", "files", "editor", "images", "terminal", "games", "calc", "settings"]
}

function clamp(value, min, max) {
    return Math.min(max, Math.max(min, value))
}

function list(value) {
    if (value === undefined || value === null) return []
    if (Array.isArray(value)) return value
    if (typeof value === "string") return value.length ? [value] : []
    const length = Number(value.length)
    if (!isFinite(length) || length <= 0) return []
    const out = []
    for (let i = 0; i < length; ++i) out.push(value[i])
    return out
}

// `??` semantics: only undefined/null fall back. false and 0 are real values.
function flag(value, fallback) {
    return value === undefined || value === null ? fallback : !!value
}

function metric(value, fallback, min, max) {
    let number
    if (value === undefined || value === null || value === "") number = fallback
    else if (typeof value === "boolean") number = value ? 1 : 0
    else number = Number(value)
    if (!isFinite(number)) number = fallback
    return clamp(number, min, max)
}

function defaults() {
    return Object.assign({}, DEFAULTS)
}

function settings(setup, legacy) {
    const source = setup && typeof setup === "object" ? setup : {}
    const old = legacy && typeof legacy === "object" ? legacy : {}
    const showRunning = source.dockShowRunning === undefined || source.dockShowRunning === null
        ? flag(old.dockRunning, DEFAULTS.showRunning)
        : flag(source.dockShowRunning, DEFAULTS.showRunning)
    return {
        spacing: metric(source.dockSpacing, DEFAULTS.spacing, 0, 24),
        padding: metric(source.dockPadding, DEFAULTS.padding, 0, 24),
        magnify: metric(source.dockMagnify, DEFAULTS.magnify, 100, 180),
        cascade: flag(source.dockCascade, DEFAULTS.cascade),
        limit: Math.floor(metric(source.dockLimit, DEFAULTS.limit, 3, 40)),
        scroll: flag(source.dockScroll, DEFAULTS.scroll),
        showRunning: showRunning,
        indicators: flag(source.dockIndicators, DEFAULTS.indicators),
        focusRunning: flag(source.dockFocusRunning, DEFAULTS.focusRunning),
        onlyScreen: flag(source.dockOnlyScreen, DEFAULTS.onlyScreen),
        background: flag(source.dockBackground, DEFAULTS.background),
        opacity: metric(source.dockOpacity, DEFAULTS.opacity, 10, 100),
        delay: metric(source.dockDelay, DEFAULTS.delay, 0, 3000),
        tooltips: flag(source.dockTooltips, DEFAULTS.tooltips)
    }
}

// Reserve the resting thickness. Growing the exclusive zone on hover
// would resize tiled windows on every frame of the magnification.
function restingDepth(size, settings) {
    return Math.ceil(size + 2 * settings.padding + (settings.indicators ? 6 : 0))
}

// Animation speed percentage from the profile, clamped to 50..200. Missing
// or non-numeric values fall back to 100% so old three-argument callers keep
// their exact timings.
function motionSpeed(value) {
    if (value === undefined || value === null || value === "" || typeof value === "boolean") return 100
    const number = Number(value)
    if (!isFinite(number)) return 100
    return clamp(number, 50, 200)
}

function motionMs(motion, reduceMotion, normal, animationSpeed) {
    const value = Number(normal)
    if (motion === false || motion === 0 || reduceMotion === true || !isFinite(value) || value <= 0) return 0
    return Math.max(1, Math.round(value * 100 / motionSpeed(animationSpeed)))
}

function edge(value) {
    const side = String(value || "").toLowerCase()
    return side === "top" || side === "bottom" || side === "left" || side === "right" ? side : "bottom"
}

// Launch feedback timings: a short inward hop and settle scaled by the
// profile, plus a fixed crisp opacity pulse when motion is reduced/disabled.
function launchFeedbackMs(motion, reduceMotion, animationSpeed) {
    return {
        hop: motionMs(motion, reduceMotion, 155, animationSpeed),
        settle: motionMs(motion, reduceMotion, 210, animationSpeed),
        reducedPulse: 130
    }
}

// Unit-ish inward displacement for a launcher on the given edge.
function launchVector(side, magnitude) {
    const raw = magnitude === undefined || magnitude === null || magnitude === "" ||
        typeof magnitude === "boolean" ? 9 : Number(magnitude)
    const mag = isFinite(raw) && raw > 0 ? raw : 9
    const edgeSide = edge(side)
    if (edgeSide === "top") return {x: 0, y: mag}
    if (edgeSide === "left") return {x: mag, y: 0}
    if (edgeSide === "right") return {x: -mag, y: 0}
    return {x: 0, y: -mag}
}

function vertical(value) {
    const side = edge(value)
    return side === "left" || side === "right"
}

function finiteNumber(value) {
    const number = Number(value)
    return isFinite(number) ? number : 0
}

// Layer-shell places the surface from its anchored edges, centered on any
// unanchored axis, and applies margins only to anchored edges.
function surfaceOrigin(input) {
    const opts = input && typeof input === "object" ? input : {}
    const anchors = opts.anchors && typeof opts.anchors === "object" ? opts.anchors : {}
    const margins = opts.margins && typeof opts.margins === "object" ? opts.margins : {}
    const screenWidth = finiteNumber(opts.screenWidth)
    const screenHeight = finiteNumber(opts.screenHeight)
    const width = finiteNumber(opts.width)
    const height = finiteNumber(opts.height)
    const x = anchors.left ? finiteNumber(margins.left) :
        anchors.right ? screenWidth - width - finiteNumber(margins.right) :
        (screenWidth - width) / 2
    const y = anchors.top ? finiteNumber(margins.top) :
        anchors.bottom ? screenHeight - height - finiteNumber(margins.bottom) :
        (screenHeight - height) / 2
    return {x, y}
}

function pinList(menu) {
    return list(menu).filter(p => p && p.id !== "blank" && p.id !== "apps")
}

function defaultsFor(style) {
    const value = style === "glass" ? "glass" : style === "rail" ? "rail" : "cards"
    return value === "cards" ? [] : (STRIP_DEFAULTS[value] || []).slice()
}

function stripKeys(prefs, style) {
    if (style !== "glass" && style !== "rail") return []
    const source = prefs && typeof prefs === "object" ? prefs : {}
    const selected = source.useFavorites === true && Array.isArray(source.slots) && source.slots.length > 0
    const keys = selected ? source.slots.slice(0, Math.max(1, Number(source.count) || 8)) : defaultsFor(style)
    return keys.filter(k => typeof k === "string" && k !== "blank" && k !== "trash")
}

// First match wins: same desktop id or the heuristic lookup of the window.
function sameApp(pin, win, lookup) {
    const appId = pin?.entry?.id || (typeof pin?.id === "string" && pin.id.startsWith("app:") ? pin.id.slice(4) : "")
    if (!appId || !win || !win.appId) return false
    if (appId === win.appId) return true
    if (typeof lookup !== "function") return false
    const entry = lookup(win.appId)
    return !!entry && entry.id === appId
}

function activeOf(windows, active) {
    const rows = list(windows)
    if (active && rows.indexOf(active) >= 0) return active
    for (let i = 0; i < rows.length; ++i) if (rows[i] && (rows[i].activated || rows[i].active === true)) return rows[i]
    return null
}

function nameOf(value) {
    if (!value) return ""
    if (typeof value === "string") return value
    return typeof value.name === "string" ? value.name : ""
}

// Foreign-toplevel implementations differ: Toplevel exposes `screens`,
// Hyprland may report `monitor`/`workspace`. Missing data never hides a window.
function screenNames(win) {
    if (!win || typeof win !== "object") return []
    const names = []
    function add(value) {
        if (!value) return
        if (Array.isArray(value)) {
            for (let i = 0; i < value.length; ++i) add(value[i])
            return
        }
        if (typeof value === "object" && Number.isInteger(value.length) && typeof value !== "string") {
            for (let i = 0; i < value.length; ++i) add(value[i])
            return
        }
        const name = nameOf(value)
        if (name && names.indexOf(name) < 0) names.push(name)
    }
    add(win.screens)
    add(win.screen)
    add(win.monitor)
    add(win.output)
    // Observation/Hyprland rows carry logical output IDs (monitor names).
    add(win.outputIds)
    return names
}

function windowOnScreen(win, output, onlyScreen) {
    if (!onlyScreen) return true
    const names = screenNames(win)
    if (!names.length) return true
    const target = String(output || "")
    return !!target && names.indexOf(target) >= 0
}

function outputAllowed(prefs, name) {
    const source = prefs && typeof prefs === "object" ? prefs : {}
    if (typeof source.onDisplay === "function") {
        try { return source.onDisplay("dockOutputs", name || "") !== false } catch (error) {}
    }
    const setup = source.setup && typeof source.setup === "object" ? source.setup : {}
    const raw = setup.dockOutputs
    if (raw === undefined || raw === null) return true
    const names = String(raw).split(",").map(part => part.trim()).filter(part => part.length > 0)
    return !names.length || names.indexOf(String(name || "")) >= 0
}

function buildItems(pins, windows, options) {
    const opts = options && typeof options === "object" ? options : {}
    const lookup = typeof opts.lookup === "function" ? opts.lookup : null
    const showRunning = flag(opts.showRunning, true)
    const onlyScreen = opts.onlyScreen === true
    const output = typeof opts.output === "string" ? opts.output : nameOf(opts.output)
    const active = opts.active || null
    const usable = list(windows).filter(w => w && windowOnScreen(w, output, onlyScreen))
    const rows = list(pins).filter(p => !!p)
    const items = []
    if (opts.launcher === true) items.push({
        kind: "launcher", key: "launcher", pin: null, win: null, windows: [],
        active: null, count: 0, multiple: false, running: false
    })
    for (const pin of rows) {
        const matched = usable.filter(w => sameApp(pin, w, lookup))
        items.push({
            kind: pin.id === "trash" ? "trash" : "pin",
            key: "pin:" + String(pin.id || ""),
            pin: pin, win: null, windows: matched, active: activeOf(matched, active),
            count: matched.length, multiple: matched.length > 1,
            running: showRunning && matched.length > 0
        })
    }
    if (showRunning) {
        for (const win of usable) {
            if (rows.some(pin => sameApp(pin, win, lookup))) continue
            if (opts.session !== true && win.appId === "org.quickshell") continue
            items.push({
                kind: "window", key: null, pin: null, win: win, windows: [win],
                active: activeOf([win], active), count: 1, multiple: false, running: true
            })
        }
    }
    if (opts.trash) {
        const matched = usable.filter(w => sameApp(opts.trash, w, lookup))
        items.push({
            kind: "trash", key: "pin:" + String(opts.trash.id || "trash"),
            pin: opts.trash, win: null, windows: matched, active: activeOf(matched, active),
            count: matched.length, multiple: matched.length > 1,
            running: showRunning && matched.length > 0
        })
    }
    if (opts.menu === true) items.push({
        kind: "menu", key: "menu", pin: null, win: null, windows: [],
        active: null, count: 0, multiple: false, running: false
    })
    return items
}

// Neighbour falloff: hovered icon gets the chosen peak, neighbours follow in a
// short cascade (macOS-like). With cascade off only the hovered icon grows.
function weightAt(distance, cascade) {
    if (distance === 0) return 1
    if (!cascade || distance < 0) return 0
    if (distance === 1) return 0.5
    if (distance === 2) return 0.18
    return 0
}

function magnification(count, hover, percent, cascade, pinEnd) {
    const total = Math.max(0, Math.floor(Number(count) || 0))
    const peak = metric(percent, 100, 100, 180) / 100
    const on = cascade !== false
    const index = Number.isInteger(hover) ? hover : -1
    const scales = []
    for (let i = 0; i < total; ++i) {
        if (index < 0 || index >= total || peak <= 1) {
            scales.push(1)
            continue
        }
        const separate = pinEnd && (i === total - 1 || index === total - 1)
        const weight = weightAt(Math.abs(i - index), on && !separate)
        scales.push(Math.round((1 + (peak - 1) * weight) * 10000) / 10000)
    }
    return scales
}

function scaleAt(index, hover, count, percent, cascade) {
    return magnification(count, hover, percent, cascade)[index] ?? 1
}

// Wheel down/right advances; wheel up/left goes back.
function wheelStep(delta) {
    const value = Number(delta)
    if (!isFinite(value) || value === 0) return 0
    return value > 0 ? -1 : 1
}

function itemsPerSpan(available, size, spacing, padding) {
    const inner = Math.max(0, Number(available) - 2 * Number(padding))
    const step = Math.max(1, Number(size) + Number(spacing))
    return Math.max(1, Math.floor((inner + Number(spacing)) / step))
}

function clampOffset(offset, total, count) {
    const max = Math.max(0, Math.floor(Number(total) || 0) - Math.max(0, Math.floor(Number(count) || 0)))
    const value = Math.floor(Number(offset) || 0)
    return clamp(value, 0, max)
}

function frame(input) {
    const opts = input && typeof input === "object" ? input : {}
    const total = Math.max(0, Math.floor(metric(opts.total, 0, 0, 100000)))
    const limit = Math.floor(metric(opts.limit, DEFAULTS.limit, 3, 40))
    const scroll = flag(opts.scroll, true)
    const size = metric(opts.size, 48, 1, 512)
    const spacing = metric(opts.spacing, DEFAULTS.spacing, 0, 64)
    const padding = metric(opts.padding, DEFAULTS.padding, 0, 64)
    const available = Math.max(1, metric(opts.available, 0, 0, 1000000))
    const peak = metric(opts.magnify, DEFAULTS.magnify, 100, 180) / 100
    // Room for the magnified overhang outside the resting panel is not part of
    // the resting panel; it only limits how many items fit before scrolling.
    const headroom = peak > 1 ? 2 * Math.max(0, size * (peak - 1) / 2 - padding) : 0
    const usable = Math.max(1, available - headroom)
    if (total === 0) return {
        start: 0, count: 0, offset: 0, overflow: false, scrollable: false,
        fit: 1, total: 0, limit: limit, before: 0, after: 0, window: 0
    }
    if (!scroll) {
        const natural = 2 * padding + total * size + (total - 1) * spacing
        const fit = Math.min(1, usable / Math.max(1, natural))
        return {
            start: 0, count: total, offset: 0, overflow: false, scrollable: false,
            fit: fit, total: total, limit: limit, before: 0, after: 0, window: total
        }
    }
    const controls = metric(opts.controls, 0, 0, 512)
    let span = itemsPerSpan(usable, size, spacing, padding)
    let window = Math.max(1, Math.min(total, limit, span))
    if (window < total && controls > 0) {
        span = itemsPerSpan(Math.max(1, usable - controls), size, spacing, padding)
        window = Math.max(1, Math.min(total, limit, span))
    }
    const offset = clampOffset(opts.offset, total, window)
    return {
        start: offset, count: window, offset: offset, overflow: total > window,
        scrollable: total > window, fit: 1, total: total, limit: limit,
        before: offset, after: Math.max(0, total - (offset + window)), window: window
    }
}

// A full bar has fixed ends. Reserve enough space for the peak zoom up
// front, so moving the pointer never displaces the launcher or the arrows.
function barPadding(opts) {
    const padding = metric(opts.padding, DEFAULTS.padding, 0, 64)
    const zoom = metric(opts.magnify, DEFAULTS.magnify, 100, 180) / 100
    return Math.max(padding + (flag(opts.indicators,true) ? 3 : 0), metric(opts.size, 48, 1, 512) * (zoom - 1) / 2)
}

function barFrame(opts) {
    const total = Math.max(0, opts.total - (opts.pinEnd ? 1 : 0))
    const padding = barPadding(opts)
    const end = opts.pinEnd ? opts.size + padding * 2 + (total ? opts.spacing : 0) : 0
    const view = frame(Object.assign({}, opts, {
        total, padding, magnify:100, available:Math.max(1, opts.available - end)
    }))
    const controls = view.overflow ? opts.controls : 0
    const natural = view.count ? 2 * padding + view.count * opts.size + (view.count-1) * opts.spacing : 0
    view.fit = Math.min(1, opts.available / Math.max(1, end + natural + controls))
    return view
}

function layout(input) {
    const opts = input && typeof input === "object" ? input : {}
    const side = edge(opts.edge)
    const isVertical = vertical(side)
    const extent = metric(opts.extent, 0, 0, 1000000)
    const pinEnd = extent > 0 && opts.pinEnd === true
    const fit = metric(opts.fit, 1, extent ? 0.000001 : 0.05, 1)
    const restSize = metric(opts.size, 48, 1, 512)
    const size = extent ? restSize * fit : Math.max(1, restSize * fit)
    const spacing = metric(opts.spacing, DEFAULTS.spacing, 0, 64) * fit
    const restPadding = metric(opts.padding, DEFAULTS.padding, 0, 64)
    const padding = restPadding * fit
    const indicators = flag(opts.indicators, true)
    const markSize = indicators ? 4 * fit : 0
    const markGap = indicators ? 2 * fit : 0
    const markSpace = indicators ? markSize + markGap : 0
    const count = Math.max(0, Math.floor(metric(opts.count, 0, 0, 2000)))
    const lead = count > 0 ? metric(opts.lead, 0, 0, 256) * fit : 0
    const trail = count > 0 ? metric(opts.trail, 0, 0, 256) * fit : 0
    const hover = Number.isInteger(opts.hover) ? opts.hover : -1
    const active = Number.isInteger(opts.active) ? opts.active : -1
    const scales = magnification(count, hover, opts.magnify, flag(opts.cascade, true), pinEnd)
    const mainPadding = extent ? barPadding(opts) * fit : padding
    const centers = []
    for (let i = 0; i < count; ++i) centers.push(lead + mainPadding + size / 2 + i * (size + spacing))
    if (pinEnd && count) centers[count-1] = extent - mainPadding - size / 2
    const restMain = extent || (count > 0 ? lead + trail + 2 * padding + count * size + (count - 1) * spacing : 2 * padding)
    const restCross = extent ? restingDepth(restSize, {padding:restPadding,indicators}) :
        (count > 0 ? 2 * padding + markSpace + size : 2 * padding)
    const trailStart = restMain - trail - (pinEnd ? size + 2 * mainPadding + spacing : 0)
    let minMain = Infinity
    let maxMain = -Infinity
    let maxHalf = 0
    for (let i = 0; i < count; ++i) {
        const half = size * scales[i] / 2
        minMain = Math.min(minMain, centers[i] - half)
        maxMain = Math.max(maxMain, centers[i] + half)
        maxHalf = Math.max(maxHalf, half)
    }
    let deltaStart = 0
    let deltaEnd = 0
    let shiftCross = 0
    let mainLength = restMain
    let panelCross = restCross
    const baseCross = extent ? restCross / 2 : padding + markSpace + size / 2
    if (count > 0) {
        // Grow only when a magnified icon would actually leave the resting panel.
        deltaStart = extent ? 0 : Math.max(0, lead - minMain)
        deltaEnd = extent ? 0 : Math.max(0, maxMain - (restMain - trail))
        mainLength = restMain + deltaStart + deltaEnd
        // Cross axis: keep the icon inside the panel, shifting it inward first.
        shiftCross = Math.max(0, maxHalf - baseCross)
        let innerMax = 0
        for (let i = 0; i < count; ++i) {
            innerMax = Math.max(innerMax, baseCross + shiftCross + size * scales[i] / 2)
        }
        panelCross = Math.max(restCross, innerMax)
    }
    const panelWidth = isVertical ? panelCross : mainLength
    const panelHeight = isVertical ? mainLength : panelCross
    const crossCenter = baseCross + shiftCross
    const items = []
    for (let i = 0; i < count; ++i) {
        const scale = scales[i]
        const scaled = size * scale
        const mainCenter = centers[i] + deltaStart
        const centerX = isVertical ? (side === "left" ? crossCenter : panelCross - crossCenter) : mainCenter
        const centerY = isVertical ? mainCenter : (side === "top" ? crossCenter : panelCross - crossCenter)
        const half = scaled / 2
        const baseHalf = size / 2
        const markLength = (active === i ? 17 : 5) * fit
        const dotSize = 4 * fit
        const markStart = mainCenter - markLength / 2
        let mark = {x: 0, y: 0, width: 0, height: 0}
        let dot = {x: 0, y: 0, width: 0, height: 0}
        if (indicators) {
            const inset = extent ? Math.min(padding, 3) : padding
            if (!isVertical) {
                const my = side === "top" ? inset : panelCross - inset - markSize
                mark = {x: markStart, y: my, width: markLength, height: markSize}
                dot = {x: markStart + markLength + markGap, y: my, width: dotSize, height: markSize}
            } else {
                const mx = side === "left" ? inset : panelCross - inset - markSize
                mark = {x: mx, y: markStart, width: markSize, height: markLength}
                dot = {x: mx, y: markStart + markLength + markGap, width: markSize, height: dotSize}
            }
        }
        items.push({
            index: i,
            scale: Math.round(scale * 10000) / 10000,
            centerX: centerX,
            centerY: centerY,
            rect: {x: centerX - half, y: centerY - half, width: scaled, height: scaled},
            base: {x: centerX - baseHalf, y: centerY - baseHalf, width: size, height: size},
            mark: mark,
            dot: dot
        })
    }
    return {
        edge: side, vertical: isVertical, count: count, fit: fit,
        size: size, spacing: spacing, padding: padding,
        indicators: indicators, markSize: markSize, markGap: markGap, markSpace: markSpace,
        scales: scales, trailStart: trailStart,
        panel: {width: panelWidth, height: panelHeight},
        rest: {width: isVertical ? restCross : restMain, height: isVertical ? restMain : restCross},
        items: items
    }
}

// A built-in shortcut and a running window can represent the same desktop file.
function pinKey(pin) {
    return pin.entry?.id ? "app:" + pin.entry.id : pin.id
}

function pinChange(changes, pin, keep) {
    const key = pinKey(pin)
    const added = list(changes?.added).filter(id => id !== key)
    const removed = list(changes?.removed).filter(id => id !== key)
    if (keep) added.push(key)
    else removed.push(key)
    return {added, removed}
}

function withPins(base, changes, resolve) {
    if (!changes?.added?.length && !changes?.removed?.length) return base
    const removed = list(changes.removed)
    const result = base.filter(item => !removed.includes(pinKey(item)))
    for (const key of list(changes.added)) {
        if (result.some(item => pinKey(item) === key)) continue
        const item = resolve(key)
        if (item && !item.missing) result.push(item)
    }
    return result
}

// Apply a user order without losing new defaults or accepting duplicate IDs.
function orderPins(items, order) {
    const rows = list(items)
    const requested = list(order)
    const byKey = new Map(rows.map(item => [pinKey(item), item]))
    const result = []
    const used = new Set()
    for (const key of requested) {
        if (!byKey.has(key) || used.has(key)) continue
        result.push(byKey.get(key)); used.add(key)
    }
    for (const item of rows) {
        const key = pinKey(item)
        if (!used.has(key)) { result.push(item); used.add(key) }
    }
    return result
}
