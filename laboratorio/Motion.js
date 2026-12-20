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
