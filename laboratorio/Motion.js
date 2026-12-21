.pragma library
// Material 3 Expressive motion system ported from end4-pC
// (modules/common/Appearance.qml) for Ananta.
//
// Pure Qt6-compatible stateless library: `.pragma library` ensures Qt shares a
// single JS engine scope across all MotionNumber/MotionColor/Ripple instances.
// Unit tests strip the pragma line and load it in a bare vm context.

var CURVES = {
    expressiveFastSpatial: [0.42, 1.67, 0.21, 0.90, 1, 1],
    expressiveDefaultSpatial: [0.38, 1.21, 0.22, 1.00, 1, 1],
    expressiveSlowSpatial: [0.39, 1.29, 0.35, 0.98, 1, 1],
    expressiveEffects: [0.34, 0.80, 0.34, 1.00, 1, 1],
    expressiveFastEffects: [0.31, 0.94, 0.34, 1, 1, 1],
    expressiveSlowEffects: [0.34, 0.88, 0.34, 1, 1, 1],
    emphasized: [0.05, 0, 2 / 15, 0.06, 1 / 6, 0.4, 5 / 24, 0.82, 0.25, 1, 1, 1],
    emphasizedAccel: [0.3, 0, 0.8, 0.15, 1, 1],
    emphasizedDecel: [0.05, 0.7, 0.1, 1, 1, 1],
    standard: [0.2, 0, 0, 1, 1, 1],
    standardAccel: [0.3, 0, 1, 1, 1, 1],
    standardDecel: [0, 0, 0, 1, 1, 1],
    switchThumb: [0.42, 1.5, 0.28, 0.95, 1, 1],
    smoothSidebar: [0.32, 0.72, 0, 1, 1, 1]
}

var TOKENS = {
    elementMove: {ms: 500, curve: "expressiveDefaultSpatial", velocity: 650},
    elementMoveSmall: {ms: 350, curve: "expressiveFastSpatial", velocity: 650},
    elementMoveEnter: {ms: 400, curve: "emphasizedDecel", velocity: 650, runToEnd: true},
    elementMoveExit: {ms: 200, curve: "emphasizedAccel", velocity: 650, runToEnd: true},
    elementMoveFast: {ms: 200, curve: "expressiveEffects", velocity: 850, runToEnd: true},
    elementResize: {ms: 300, curve: "emphasized", velocity: 650, runToEnd: true},
    clickBounce: {ms: 400, curve: "expressiveDefaultSpatial", velocity: 850, runToEnd: true},
    scroll: {ms: 200, curve: "standardDecel"},
    sidebarSlideEnter: {ms: 300, curve: "standardDecel", velocity: 650, runToEnd: true},
    sidebarSlideExit: {ms: 250, curve: "standardAccel", velocity: 650, runToEnd: true},
    standardSmall: {ms: 200, curve: "standardDecel"},
    standardNormal: {ms: 400, curve: "standard", runToEnd: true},
    standardLarge: {ms: 600, curve: "standard", runToEnd: true},
    standardExtraLarge: {ms: 1000, curve: "standard", runToEnd: true},
    expressiveFastEffects: {ms: 150, curve: "expressiveFastEffects", runToEnd: true},
    expressiveSlowEffects: {ms: 300, curve: "expressiveSlowEffects", runToEnd: true}
}

function clamp(value, min, max) {
    return Math.min(max, Math.max(min, value))
}

// 0 when motion is explicitly disabled, otherwise a finite positive number.
function moving(prefs) {
    if (!prefs || typeof prefs !== "object") return true
    if (prefs.motion === false) return false
    if (typeof prefs.motion === "number" && prefs.motion <= 0) return false
    return true
}

// Animation speed percentage, clamped to the 50..200 range from the profile.
// Missing, non-numeric or non-finite values fall back to 100%.
function speed(prefs) {
    var raw = prefs && typeof prefs === "object" ? prefs.animationSpeed : undefined
    if (raw === undefined || raw === null || raw === "" || typeof raw === "boolean" || typeof raw === "object") return 100
    var value = Number(raw)
    if (!isFinite(value)) return 100
    return clamp(value, 50, 200)
}

// Scale a normal duration by the configured animation speed. Zero means the
// caller must skip animating entirely (motion off or invalid duration).
function scaled(normal, prefs) {
    if (!moving(prefs)) return 0
    if (normal === undefined || normal === null || normal === "" || typeof normal === "boolean") return 0
    var value = Number(normal)
    if (!isFinite(value) || value <= 0) return 0
    return Math.max(1, Math.round(value * 100 / speed(prefs)))
}

function token(name) {
    return typeof name === "string" && Object.prototype.hasOwnProperty.call(TOKENS, name) ? TOKENS[name] : null
}

function curve(name) {
    return typeof name === "string" && Object.prototype.hasOwnProperty.call(CURVES, name) ? CURVES[name] : null
}

// Resolve either a token name or a raw millisecond count into a scaled duration.
function ms(nameOrMs, prefs) {
    if (typeof nameOrMs === "number") return scaled(nameOrMs, prefs)
    if (typeof nameOrMs === "string") {
        var spec = token(nameOrMs)
        if (spec) return scaled(spec.ms, prefs)
        var direct = Number(nameOrMs)
        if (nameOrMs.length > 0 && isFinite(direct)) return scaled(direct, prefs)
    }
    return 0
}

// Spring frequency/rate helper: faster animation settings make springs settle
// faster too. Zero disables spring motion cleanly.
function springRate(base, prefs) {
    if (!moving(prefs)) return 0
    var value = Number(base)
    if (!isFinite(value) || value <= 0) return 0
    return value * speed(prefs) / 100
}

function curveFor(tokenName, curveName, fallback) {
    var explicit = curve(curveName)
    if (explicit) return explicit
    var spec = token(tokenName)
    if (spec && spec.curve && curve(spec.curve)) return curve(spec.curve)
    return curve(fallback || "emphasized")
}

function runsToEnd(tokenName) {
    var spec = token(tokenName)
    return !!(spec && spec.runToEnd)
}

// True when the profile asks for reduced motion (motion off or unavailable).
function reduced(prefs) {
    return !moving(prefs)
}

// Shorten a mid-flight retarget in proportion to the remaining distance, so
// reversals near the target finish promptly instead of replaying the full open.
function retargetMs(baseMs, fromVal, toVal, prefs) {
    if (!moving(prefs)) return 0
    var inputs = [baseMs, fromVal, toVal]
    for (var i = 0; i < inputs.length; ++i) {
        var input = inputs[i]
        if (input === undefined || input === null || input === "" ||
            typeof input === "boolean" || typeof input === "object") return 0
    }
    var base = Number(baseMs)
    var from = Number(fromVal)
    var to = Number(toVal)
    if (!isFinite(base) || !isFinite(from) || !isFinite(to) || base <= 0) return 0
    return scaled(base * clamp(Math.abs(to - from), 0.18, 1), prefs)
}

// Geometry helper shared by panels, menus and overlays: travel toward the
// trigger and pick the transform origin quadrant from the trigger position.
function triggerVector(trigger, panel, edge, maxTravel) {
    if (!trigger || !trigger.valid || !panel || !(panel.width > 0) || !(panel.height > 0))
        return { x: 0, y: 0, origin: "" }
    if (!isFinite(trigger.x) || !isFinite(trigger.y)) return { x: 0, y: 0, origin: "" }
    var panelX = Number(panel.x) || 0
    var panelY = Number(panel.y) || 0
    var tx = Number(trigger.x) + (Number(trigger.width) || 0) / 2
    var ty = Number(trigger.y) + (Number(trigger.height) || 0) / 2
    var px = panelX + panel.width / 2
    var py = panelY + panel.height / 2
    var dx = tx - px
    var dy = ty - py
    var dist = Math.sqrt(dx * dx + dy * dy)
    var limit = (isFinite(maxTravel) && maxTravel > 0) ? maxTravel : 18
    var vx = 0
    var vy = 0
    if (dist > 0.001) {
        var scale = Math.min(limit, dist) / dist
        vx = dx * scale
        vy = dy * scale
    }
    var rx = (tx - panelX) / panel.width
    var ry = (ty - panelY) / panel.height
    var horizontal = rx < 0.33 ? "Left" : rx > 0.67 ? "Right" : ""
    var vertical = ry < 0.33 ? "Top" : ry > 0.67 ? "Bottom" : ""
    var origin = (vertical + horizontal) || "Center"
    return { x: vx, y: vy, origin: origin }
}

var COMPOSITOR_PRESETS = {
    custom: {
        name: "custom",
        curve: "expressiveDefaultSpatial",
        curves: {
            open: "expressiveDefaultSpatial",
            close: "emphasizedAccel",
            move: "smoothSidebar",
            layers: "emphasizedDecel",
            effects: "expressiveEffects"
        },
        spring: null,
        springs: null,
        animations: {
            windowsIn: { mode: "popin", curve: "expressiveDefaultSpatial", duration: 220, percent: 88, enabled: true },
            windowsOut: { mode: "popin", curve: "emphasizedAccel", duration: 170, percent: 90, enabled: true },
            windowsMove: { mode: "slide", curve: "smoothSidebar", duration: 320, enabled: true },
            workspaces: { mode: "slide", curve: "expressiveDefaultSpatial", duration: 320, enabled: true },
            specialWorkspace: { mode: "slide", curve: "expressiveDefaultSpatial", duration: 280, enabled: true },
            layersIn: { mode: "popin", curve: "emphasizedDecel", duration: 210, percent: 92, enabled: true },
            layersOut: { mode: "fade", curve: "emphasizedAccel", duration: 150, enabled: true },
            fadeIn: { mode: "fade", curve: "expressiveEffects", duration: 180, enabled: true },
            fadeOut: { mode: "fade", curve: "expressiveEffects", duration: 130, enabled: true }
        }
    },
    ananta: {
        name: "ananta",
        curve: "expressiveDefaultSpatial",
        curves: {
            open: "expressiveDefaultSpatial",
            close: "emphasizedAccel",
            move: "smoothSidebar",
            layers: "emphasizedDecel",
            effects: "expressiveEffects"
        },
        spring: { stiffness: 340, damping: 32, mass: 1.0 },
        springs: { stiffness: 340, damping: 32, mass: 1.0 },
        animations: {
            windowsIn: { mode: "popin", curve: "expressiveDefaultSpatial", duration: 240, percent: 86, enabled: true },
            windowsOut: { mode: "popin", curve: "emphasizedAccel", duration: 180, percent: 90, enabled: true },
            windowsMove: { mode: "slide", curve: "smoothSidebar", duration: 360, enabled: true },
            workspaces: { mode: "slide", curve: "expressiveDefaultSpatial", duration: 340, enabled: true },
            specialWorkspace: { mode: "slide", curve: "expressiveDefaultSpatial", duration: 300, enabled: true },
            layersIn: { mode: "popin", curve: "emphasizedDecel", duration: 220, percent: 92, enabled: true },
            layersOut: { mode: "fade", curve: "emphasizedAccel", duration: 160, enabled: true },
            fadeIn: { mode: "fade", curve: "expressiveEffects", duration: 190, enabled: true },
            fadeOut: { mode: "fade", curve: "expressiveEffects", duration: 140, enabled: true }
        }
    },
    snappy: {
        name: "snappy",
        curve: "expressiveDefaultSpatial",
        curves: {
            open: "expressiveDefaultSpatial",
            close: "emphasizedAccel",
            move: "smoothSidebar",
            layers: "emphasizedDecel",
            effects: "expressiveEffects"
        },
        spring: { stiffness: 440, damping: 38, mass: 1.0 },
        springs: { stiffness: 440, damping: 38, mass: 1.0 },
        animations: {
            windowsIn: { mode: "popin", curve: "expressiveDefaultSpatial", duration: 170, percent: 90, enabled: true },
            windowsOut: { mode: "popin", curve: "emphasizedAccel", duration: 130, percent: 94, enabled: true },
            windowsMove: { mode: "slide", curve: "smoothSidebar", duration: 220, enabled: true },
            workspaces: { mode: "slide", curve: "expressiveDefaultSpatial", duration: 220, enabled: true },
            specialWorkspace: { mode: "slide", curve: "expressiveDefaultSpatial", duration: 200, enabled: true },
            layersIn: { mode: "popin", curve: "emphasizedDecel", duration: 160, percent: 94, enabled: true },
            layersOut: { mode: "fade", curve: "emphasizedAccel", duration: 120, enabled: true },
            fadeIn: { mode: "fade", curve: "expressiveEffects", duration: 140, enabled: true },
            fadeOut: { mode: "fade", curve: "expressiveEffects", duration: 110, enabled: true }
        }
    },
    gentle: {
        name: "gentle",
        curve: "emphasizedDecel",
        curves: {
            open: "emphasizedDecel",
            close: "emphasizedAccel",
            move: "smoothSidebar",
            layers: "emphasizedDecel",
            effects: "expressiveEffects"
        },
        spring: { stiffness: 260, damping: 28, mass: 1.0 },
        springs: { stiffness: 260, damping: 28, mass: 1.0 },
        animations: {
            windowsIn: { mode: "popin", curve: "emphasizedDecel", duration: 300, percent: 92, enabled: true },
            windowsOut: { mode: "popin", curve: "emphasizedAccel", duration: 220, percent: 94, enabled: true },
            windowsMove: { mode: "slide", curve: "smoothSidebar", duration: 440, enabled: true },
            workspaces: { mode: "slide", curve: "emphasizedDecel", duration: 420, enabled: true },
            specialWorkspace: { mode: "slide", curve: "emphasizedDecel", duration: 360, enabled: true },
            layersIn: { mode: "popin", curve: "emphasizedDecel", duration: 280, percent: 95, enabled: true },
            layersOut: { mode: "fade", curve: "emphasizedAccel", duration: 190, enabled: true },
            fadeIn: { mode: "fade", curve: "expressiveEffects", duration: 230, enabled: true },
            fadeOut: { mode: "fade", curve: "expressiveEffects", duration: 170, enabled: true }
        }
    },
    reduced: {
        name: "reduced",
        curve: "expressiveEffects",
        curves: {
            open: "expressiveEffects",
            close: "expressiveEffects",
            move: "expressiveEffects",
            layers: "emphasizedDecel",
            effects: "expressiveEffects"
        },
        spring: null,
        springs: null,
        animations: {
            windowsIn: { mode: "fade", curve: "expressiveEffects", duration: 120, percent: 0, enabled: true },
            windowsOut: { mode: "fade", curve: "expressiveEffects", duration: 100, percent: 0, enabled: true },
            windowsMove: { mode: "fade", curve: "expressiveEffects", duration: 0, percent: 0, enabled: false },
            workspaces: { mode: "fade", curve: "expressiveEffects", duration: 120, percent: 0, enabled: true },
            specialWorkspace: { mode: "fade", curve: "expressiveEffects", duration: 120, percent: 0, enabled: true },
            layersIn: { mode: "fade", curve: "expressiveEffects", duration: 110, percent: 0, enabled: true },
            layersOut: { mode: "fade", curve: "expressiveEffects", duration: 90, percent: 0, enabled: true },
            fadeIn: { mode: "fade", curve: "expressiveEffects", duration: 120, percent: 0, enabled: true },
            fadeOut: { mode: "fade", curve: "expressiveEffects", duration: 90, percent: 0, enabled: true }
        }
    }
}

// Keep each leaf reachable both under `animations` and directly by name.
Object.keys(COMPOSITOR_PRESETS).forEach(function(presetName) {
    var preset = COMPOSITOR_PRESETS[presetName]
    Object.keys(preset.animations).forEach(function(leaf) {
        var spec = preset.animations[leaf]
        spec.bezier = CURVES[spec.curve]
        preset[leaf] = spec
    })
})

function compositorPreset(name) {
    return typeof name === "string" && Object.prototype.hasOwnProperty.call(COMPOSITOR_PRESETS, name)
        ? COMPOSITOR_PRESETS[name] : null
}
