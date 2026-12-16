// Pure decisions and vector geometry for the Ananta display frame and rounded
// screen corners. Shared by DisplayFrame.qml through `import "DisplayFrameRules.js"
// as Rules`. No Qt objects, DOM, filesystem, network, IPC or timers live here, so
// the same rules run under `node --test` with HOME=/nonexistent.

const DEFAULTS = {
    screenCornersEnabled: false,
    screenCornerRadius: 24,
    screenCornersOverFullscreen: false,
    frameEnabled: false,
    frameThickness: 6,
    frameRounding: 24,
    frameMode: "all",
    frameColorMode: "surface",
    frameCustomColor: "#202125",
    frameOpacity: 100,
    frameShowOnOverview: true,
    frameConnected: false
}

const MODES = ["all", "sides", "horizontal", "panel"]
const COLOR_MODES = ["surface", "accent", "black", "custom"]
const EDGES = ["top", "bottom", "left", "right"]
const FALLBACK_SURFACE = "#131318"
const FALLBACK_ACCENT = "#c1c1ff"
const PRECISION = 1000000

function clamp(value, min, max) {
    return Math.min(max, Math.max(min, value))
}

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

function normalizeColor(value) {
    if (value === undefined || value === null) return ""
    let text = ""
    if (typeof value === "string") text = value.trim()
    else if (typeof value === "object" && typeof value.toString === "function") {
        try { text = String(value).trim() } catch (error) { return "" }
    } else return ""
    if (!/^#[0-9a-fA-F]+$/.test(text)) return ""
    const hex = text.slice(1).toLowerCase()
    if (hex.length === 3) {
        let expanded = "#"
        for (let i = 0; i < 3; ++i) expanded += hex.charAt(i) + hex.charAt(i)
        return expanded
    }
    if (hex.length === 6) return "#" + hex
    if (hex.length === 8) return "#" + hex.slice(2)
    return ""
}

function edgeOf(value) {
    const edge = String(value || "").toLowerCase()
    return EDGES.indexOf(edge) >= 0 ? edge : "top"
}

function modeOf(value) {
    const mode = String(value || "").toLowerCase()
    return MODES.indexOf(mode) >= 0 ? mode : DEFAULTS.frameMode
}

function colorModeOf(value) {
    const mode = String(value || "").toLowerCase()
    return COLOR_MODES.indexOf(mode) >= 0 ? mode : DEFAULTS.frameColorMode
}

function defaults() {
    return Object.assign({}, DEFAULTS)
}

function settings(setup) {
    const source = setup && typeof setup === "object" ? setup : {}
    return {
        screenCornersEnabled: flag(source.screenCornersEnabled, DEFAULTS.screenCornersEnabled),
        screenCornerRadius: metric(source.screenCornerRadius, DEFAULTS.screenCornerRadius, 0, 128),
        screenCornersOverFullscreen: flag(source.screenCornersOverFullscreen, DEFAULTS.screenCornersOverFullscreen),
        frameEnabled: flag(source.frameEnabled, DEFAULTS.frameEnabled),
        frameThickness: metric(source.frameThickness, DEFAULTS.frameThickness, 1, 64),
        frameRounding: metric(source.frameRounding, DEFAULTS.frameRounding, 0, 128),
        frameMode: modeOf(source.frameMode),
        frameColorMode: colorModeOf(source.frameColorMode),
        frameCustomColor: normalizeColor(source.frameCustomColor) || DEFAULTS.frameCustomColor,
        frameOpacity: metric(source.frameOpacity, DEFAULTS.frameOpacity, 0, 100),
        frameShowOnOverview: flag(source.frameShowOnOverview, DEFAULTS.frameShowOnOverview),
        frameConnected: flag(source.frameConnected, DEFAULTS.frameConnected)
    }
}

// Both barOutputs and frameOutputs use the profile's onDisplay filter when it
// exists, falling back to the comma-separated setup value without throwing.
function displayAllowed(profile, key, name) {
    const source = profile && typeof profile === "object" ? profile : {}
    const target = name === undefined || name === null ? "" : String(name)
    if (typeof source.onDisplay === "function") {
        try { return source.onDisplay(key, target) !== false } catch (error) {}
    }
    const setup = source.setup && typeof source.setup === "object" ? source.setup : {}
    const raw = setup[key]
    if (raw === undefined || raw === null) return true
    const names = String(raw).split(",").map(part => part.trim()).filter(part => part.length > 0)
    return !names.length || names.indexOf(target) >= 0
}

function outputAllowed(profile, name) {
    return displayAllowed(profile, "frameOutputs", name)
}

function isLocked(host) {
    const guard = host && host.guard ? host.guard : null
    return !!(guard && (guard.locked === true || guard.secure === true))
}

function dimension(value) {
    if (value === undefined || value === null || value === "") return 0
    const number = Number(value)
    return isFinite(number) && number > 0 ? number : 0
}

function panelState(profile, outputName) {
    const source = profile && typeof profile === "object" ? profile : {}
    const setup = source.setup && typeof source.setup === "object" ? source.setup : {}
    const edge = edgeOf(source.barEdge)
    const vertical = edge === "left" || edge === "right"
    const style = String(source.barStyle || "islands")
    const flush = style === "flush"
    const margin = flush ? 0 : metric(source.barMargin, 11, 0, 100000)
    const barHeight = metric(source.barHeight, 42, 0, 100000)
    const screenGap = metric(source.barScreenGap, margin, 0, 64)
    const windowGap = metric(source.barWindowGap, margin, 0, 64)
    const fallbackExtent = barHeight + screenGap + windowGap
    const extent = metric(source.barExtent, fallbackExtent, 0, 1000000)
    const effectiveMargin = Math.min(windowGap, extent)
    const innerEdge = Math.max(0, extent - effectiveMargin)
    const autoHide = flag(setup.barHide, false)
    const visible = flag(source.barVisible, true) && displayAllowed(source, "barOutputs", outputName)
    const reserved = visible && flag(source.reserveSpace, true) && !autoHide
    const lip = Math.min(3, extent)
    const visibleDepth = !visible ? 0 : autoHide ? lip : innerEdge
    return {
        edge: edge,
        vertical: vertical,
        visible: visible,
        reserved: reserved,
        autoHide: autoHide,
        extent: extent,
        margin: effectiveMargin,
        innerEdge: innerEdge,
        visibleDepth: visibleDepth
    }
}

function paletteOf(theme) {
    const source = theme && typeof theme === "object" ? theme : {}
    const colors = source.colors && typeof source.colors === "object" ? source.colors : {}
    return {
        surface: normalizeColor(colors.surface) || normalizeColor(source.base) || FALLBACK_SURFACE,
        accent: normalizeColor(source.accent) || normalizeColor(colors.primary) || FALLBACK_ACCENT
    }
}

function resolveColor(mode, custom, palette) {
    const source = palette && typeof palette === "object" ? palette : {}
    const surface = normalizeColor(source.surface) || FALLBACK_SURFACE
    const accent = normalizeColor(source.accent) || FALLBACK_ACCENT
    const selected = colorModeOf(mode)
    if (selected === "accent") return accent
    if (selected === "black") return "#000000"
    if (selected === "custom") return normalizeColor(custom) || DEFAULTS.frameCustomColor
    return surface
}

// SVG path helpers. All coordinates are absolute, arcs use equal radii and
// sweeps are clockwise in local space; reflections flip the sweep explicitly.
function fmt(value) {
    let rounded = Math.round(value * PRECISION) / PRECISION
    if (rounded === 0) rounded = 0
    return String(rounded)
}

function pair(x, y) {
    return fmt(x) + " " + fmt(y)
}

function arc(r, sweep, x, y) {
    return "A " + fmt(r) + " " + fmt(r) + " 0 0 " + (sweep ? 1 : 0) + " " + pair(x, y)
}

function roundRectPath(x, y, w, h, tl, tr, br, bl) {
    if (!(w > 0) || !(h > 0)) return ""
    const limit = Math.min(w, h) / 2
    const radius = [
        clamp(Number.isFinite(tl) ? tl : 0, 0, limit),
        clamp(Number.isFinite(tr) ? tr : 0, 0, limit),
        clamp(Number.isFinite(br) ? br : 0, 0, limit),
        clamp(Number.isFinite(bl) ? bl : 0, 0, limit)
    ]
    const rtl = radius[0], rtr = radius[1], rbr = radius[2], rbl = radius[3]
    const out = ["M " + pair(x + rtl, y)]
    if (w - rtl - rtr > 0) out.push("L " + pair(x + w - rtr, y))
    if (rtr > 0) out.push(arc(rtr, 1, x + w, y + rtr))
    if (h - rtr - rbr > 0) out.push("L " + pair(x + w, y + h - rbr))
    if (rbr > 0) out.push(arc(rbr, 1, x + w - rbr, y + h))
    if (w - rbr - rbl > 0) out.push("L " + pair(x + rbl, y + h))
    if (rbl > 0) out.push(arc(rbl, 1, x, y + h - rbl))
    if (h - rbl - rtl > 0) out.push("L " + pair(x, y + rtl))
    if (rtl > 0) out.push(arc(rtl, 1, x + rtl, y))
    out.push("Z")
    return out.join(" ")
}

function cornerPath(width, height, radius) {
    const w = dimension(width)
    const h = dimension(height)
    if (w < 2 || h < 2) return ""
    const r = clamp(Number(radius), 0, Math.min(w, h) / 2)
    if (!(r > 0) || !isFinite(r)) return ""
    const tl = "M 0 0 L " + pair(r, 0) + " " + arc(r, 0, 0, r) + " Z"
    const tr = "M " + pair(w, 0) + " L " + pair(w, r) + " " + arc(r, 0, w - r, 0) + " Z"
    const br = "M " + pair(w, h) + " L " + pair(w - r, h) + " " + arc(r, 0, w, h - r) + " Z"
    const bl = "M 0 " + fmt(h) + " L " + pair(0, h - r) + " " + arc(r, 0, r, h) + " Z"
    return [tl, tr, br, bl].join(" ")
}

// Builds a single band attached to one screen edge. In local space the band
// starts at v=0 with outer radius ro on both ends and may round the inner
// corners at v=depth with radius ri when there is room. The local top band is
// mapped to the requested edge; reflections flip the SVG arc sweep.
function bandPath(edge, w, h, depthWanted, roWanted, riWanted) {
    const e = edgeOf(edge)
    const horizontal = e === "top" || e === "bottom"
    const length = horizontal ? w : h
    const available = horizontal ? h : w
    const depth = clamp(depthWanted, 0, available)
    if (!(length > 0) || !(depth > 0)) return ""
    const ro = clamp(roWanted, 0, length / 2)
    const orientation = e === "top" ? 1 : -1

    function point(u, v) {
        if (e === "top") return [u, v]
        if (e === "bottom") return [u, h - v]
        if (e === "left") return [v, u]
        return [w - v, h - u]
    }
    function pt(u, v) {
        const p = point(u, v)
        return pair(p[0], p[1])
    }
    function move(u, v) { return "M " + pt(u, v) }
    function line(u, v) { return "L " + pt(u, v) }
    function curve(radius, sweep, u, v) {
        const s = orientation === 1 ? sweep : 1 - sweep
        return "A " + fmt(radius) + " " + fmt(radius) + " 0 0 " + (s ? 1 : 0) + " " + pt(u, v)
    }

    const out = []
    if (ro <= 0) {
        out.push(move(0, 0), line(length, 0), line(length, depth), line(0, depth), "Z")
        return out.join(" ")
    }
    if (depth < ro) {
        // The outer arc crosses the inner line before reaching the side edge.
        const delta = ro - depth
        const half = Math.sqrt(Math.max(0, ro * ro - delta * delta))
        const cut = clamp(ro - half, 0, length / 2)
        out.push(move(cut, depth))
        out.push(curve(ro, 1, ro, 0))
        if (length - 2 * ro > 0) out.push(line(length - ro, 0))
        out.push(curve(ro, 1, length - cut, depth))
        if (length - 2 * cut > 0) out.push(line(cut, depth))
    } else {
        const ri = clamp(riWanted, 0, Math.min(depth - ro, length / 2))
        out.push(move(0, ro))
        out.push(curve(ro, 1, ro, 0))
        if (length - 2 * ro > 0) out.push(line(length - ro, 0))
        out.push(curve(ro, 1, length, ro))
        if (depth - ri - ro > 0) out.push(line(length, depth - ri))
        if (ri > 0) out.push(curve(ri, 1, length - ri, depth))
        else if (!(depth - ri - ro > 0)) out.push(line(length, depth))
        if (length - 2 * ri > 0) out.push(line(ri, depth))
        if (ri > 0) out.push(curve(ri, 1, 0, depth - ri))
        out.push(line(0, ro))
    }
    out.push("Z")
    return out.join(" ")
}

function frameGeometry(width, height, config, panel) {
    const w = dimension(width)
    const h = dimension(height)
    if (w < 2 || h < 2 || !config) return null
    const thickness = Number(config.frameThickness)
    if (!isFinite(thickness) || thickness <= 0) return null
    const mode = modeOf(config.frameMode)
    const p = panel && typeof panel === "object" ? panel : {}
    const edge = edgeOf(p.edge)
    const depthAvailable = edge === "top" || edge === "bottom" ? h : w
    const barDepth = metric(p.visibleDepth, 0, 0, 100000)
    const canConnect = flag(config.frameConnected, false) && p.visible === true && barDepth > 0
    // A bar larger than the space must not seal the transparent center.
    const maxConnection = Math.max(thickness,
        Math.min(depthAvailable - thickness, depthAvailable * 0.45))
    const connection = canConnect ? clamp(barDepth, thickness, maxConnection) : thickness
    const connects = canConnect && connection > thickness
    const outer = clamp(config.frameRounding, 0, Math.min(w, h) / 2)
    const inner = Math.max(0, outer - thickness)

    if (mode === "all") {
        let left = thickness, right = thickness, top = thickness, bottom = thickness
        let connected = false
        if (connects) {
            if (edge === "left") { left = connection; connected = true }
            else if (edge === "right") { right = connection; connected = true }
            else if (edge === "top") { top = connection; connected = true }
            else if (edge === "bottom") { bottom = connection; connected = true }
        }
        const innerWidth = w - left - right
        const innerHeight = h - top - bottom
        if (!(innerWidth > 0) || !(innerHeight > 0)) return null
        const outside = roundRectPath(0, 0, w, h, outer, outer, outer, outer)
        const hole = roundRectPath(left, top, innerWidth, innerHeight, inner, inner, inner, inner)
        return {
            path: outside + " " + hole,
            fillRule: "evenodd",
            connected: connected,
            depth: connected ? connection : thickness,
            mode: mode
        }
    }

    if (mode === "panel") {
        const depth = connects ? connection : thickness
        if (!(depthAvailable - depth > 0)) return null
        const path = bandPath(edge, w, h, depth, outer, inner)
        if (!path) return null
        return {
            path: path,
            fillRule: "nonzero",
            connected: connects,
            depth: depth,
            mode: mode
        }
    }

    const parts = []
    let connected = false
    let depth = thickness
    if (mode === "sides") {
        const left = connects && edge === "left" ? connection : thickness
        const right = connects && edge === "right" ? connection : thickness
        connected = connects && (edge === "left" || edge === "right")
        if (connected) depth = connection
        if (!(w - left - right > 0)) return null
        parts.push(bandPath("left", w, h, left, outer, inner))
        parts.push(bandPath("right", w, h, right, outer, inner))
    } else {
        const top = connects && edge === "top" ? connection : thickness
        const bottom = connects && edge === "bottom" ? connection : thickness
        connected = connects && (edge === "top" || edge === "bottom")
        if (connected) depth = connection
        if (!(h - top - bottom > 0)) return null
        parts.push(bandPath("top", w, h, top, outer, inner))
        parts.push(bandPath("bottom", w, h, bottom, outer, inner))
    }
    const path = parts.filter(part => part.length > 0).join(" ")
    if (!path) return null
    return {
        path: path,
        fillRule: "nonzero",
        connected: connected,
        depth: depth,
        mode: mode
    }
}

function evaluate(input) {
    const source = input && typeof input === "object" ? input : {}
    const host = source.host && typeof source.host === "object" ? source.host : null
    const theme = source.theme && typeof source.theme === "object" ? source.theme : null
    const output = source.output !== undefined ? source.output : (host ? host.output : null)
    const profile = host && host.profile ? host.profile : null
    const setup = profile && profile.setup ? profile.setup : null
    const config = settings(setup)
    const outputName = output && typeof output.name === "string" ? output.name : ""
    const w = dimension(source.width)
    const h = dimension(source.height)
    const locked = isLocked(host)
    const allowed = outputAllowed(profile, outputName)
    const panel = panelState(profile, outputName)
    const palette = paletteOf(theme)
    const color = resolveColor(config.frameColorMode, config.frameCustomColor, palette)
    const opacity = config.frameOpacity / 100
    const validSize = w >= 2 && h >= 2
    const cornersVisible = validSize && !locked && allowed && config.screenCornersEnabled &&
        config.screenCornerRadius > 0 && opacity > 0 &&
        (!source.fullscreen || config.screenCornersOverFullscreen)
    const frameVisible = validSize && !locked && allowed && config.frameEnabled && opacity > 0 &&
        !source.fullscreen && !(source.overview === true && !config.frameShowOnOverview)
    const corners = cornersVisible ? cornerPath(w, h, config.screenCornerRadius) : ""
    const geometry = frameVisible ? frameGeometry(w, h, config, panel) : null
    const frame = geometry ? geometry.path : ""
    return {
        settings: config,
        width: w,
        height: h,
        locked: locked,
        outputAllowed: allowed,
        panel: panel,
        color: color,
        opacity: opacity,
        corners: {
            visible: corners.length > 0,
            path: corners
        },
        frame: {
            visible: frame.length > 0,
            path: frame,
            fillRule: geometry ? geometry.fillRule : "nonzero",
            connected: !!(geometry && geometry.connected),
            depth: geometry ? geometry.depth : 0,
            mode: config.frameMode
        }
    }
}
