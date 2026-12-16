// Pure Qt 6 QML JS helpers for the visual level OSD (output, microphone, brightness).
// Imported via `import "LevelReadings.js" as LevelReadings`.
// No QML globals are required here, so the same code runs in plain Node tests.

var DEFAULTS = {
    enabled: true,
    place: "bottom",
    style: "pill",
    margin: 38,
    timeout: 1500,
    scale: 100,
    percent: true,
    audio: true,
    mic: true,
    brightness: true,
    allOutputs: false
}
var PLACES = ["top", "bottom", "left", "right", "center"]
var STYLES = ["pill", "panel", "minimal"]
var FAMILIES = ["material", "breeze", "yaru", "fluent", "apple"]
var KINDS = ["output", "mic", "brightness"]
var LIMITS = {
    margin: [0, 120],
    timeout: [500, 6000],
    scale: [60, 160]
}
// Timing constants in milliseconds. Quiet windows and confirmations are fixed;
// enter/exit/fill durations pass through prefs.millis in QML.
var QUIET_MS = 320
var CONFIRM_MS = 90
var CONFIRM_DELTA = 40
var ENTER_MS = 240
var EXIT_MS = 140
var FILL_MS = 170
var PREVIEW_FALLBACK = 50
var SAFE_INSET = 12

function isFiniteNumber(value) {
    return typeof value === "number" && isFinite(value)
}

function clamp(value, min, max) {
    if (!isFiniteNumber(value)) return min
    return Math.min(max, Math.max(min, value))
}

function intOption(value, min, max, fallback) {
    if (!isFiniteNumber(value)) return fallback
    return Math.min(max, Math.max(min, Math.round(value)))
}

function asBool(value, fallback) {
    return typeof value === "boolean" ? value : fallback
}

function pick(value, allowed, fallback) {
    if (typeof value !== "string") return fallback
    const key = value.trim()
    return allowed.indexOf(key) >= 0 ? key : fallback
}

// Reads the shell-owned setup fields defensively: absent, wrong-typed or
// out-of-range values fall back to the documented defaults.
function config(setup) {
    const source = setup && typeof setup === "object" ? setup : {}
    return {
        enabled: asBool(source.osdEnabled, DEFAULTS.enabled),
        place: pick(source.osdPlace, PLACES, DEFAULTS.place),
        style: pick(source.osdStyle, STYLES, DEFAULTS.style),
        margin: intOption(source.osdMargin, LIMITS.margin[0], LIMITS.margin[1], DEFAULTS.margin),
        timeout: intOption(source.osdTimeout, LIMITS.timeout[0], LIMITS.timeout[1], DEFAULTS.timeout),
        scale: intOption(source.osdScale, LIMITS.scale[0], LIMITS.scale[1], DEFAULTS.scale),
        percent: asBool(source.osdPercent, DEFAULTS.percent),
        audio: asBool(source.osdAudio, DEFAULTS.audio),
        mic: asBool(source.osdMic, DEFAULTS.mic),
        brightness: asBool(source.osdBrightness, DEFAULTS.brightness),
        allOutputs: asBool(source.osdAllOutputs, DEFAULTS.allOutputs)
    }
}

function outputName(value) {
    if (!value) return ""
    if (typeof value === "string") return value
    return typeof value.name === "string" ? value.name : ""
}

function screenName(output) {
    return outputName(output)
}

// The active monitor is the screen of the focused window, then the screen the
// shell last directed an action to, then the host output, then this instance.
function activeOutputName(active, toolOutput, hostOutput, fallback) {
    const screens = active && active.screens
    const focused = screens && screens.length ? screens[0] : null
    return outputName(focused) || outputName(toolOutput) || outputName(hostOutput) || outputName(fallback)
}

// Explicit previews follow the output the shell is currently presenting
// (the settings overlay or last action) before falling back to the focused
// window, so a test button on a secondary monitor shows the OSD there.
function previewOutputName(toolOutput, active, hostOutput, fallback) {
    const screens = active && active.screens
    const focused = screens && screens.length ? screens[0] : null
    return outputName(toolOutput) || outputName(focused) || outputName(hostOutput) || outputName(fallback)
}

function belongsToOutput(allOutputs, ownName, targetName) {
    if (allOutputs) return true
    if (!targetName) return true
    return ownName === targetName
}

function normalizeKind(kind) {
    if (typeof kind !== "string") return ""
    const key = kind.trim().toLowerCase()
    if (["output", "audio", "volume", "speaker", "som", "saida", "saída"].indexOf(key) >= 0) return "output"
    if (["mic", "microphone", "microfone", "input", "entrada"].indexOf(key) >= 0) return "mic"
    if (["brightness", "light", "display", "brilho", "luz", "tela"].indexOf(key) >= 0) return "brightness"
    return ""
}

// Unknown or empty preview requests cycle through the enabled kinds so a
// settings button can call preview("") repeatedly without touching devices.
function nextPreviewKind(previous, enabled) {
    const flags = enabled && typeof enabled === "object" ? enabled : {}
    const keys = { output: "audio", mic: "mic", brightness: "brightness" }
    const order = KINDS.filter(function(kind) {
        return flags[kind] !== false && flags[keys[kind]] !== false
    })
    const pool = order.length ? order : KINDS
    const index = pool.indexOf(previous)
    return pool[(index + 1 + pool.length) % pool.length]
}

function percentOfVolume(volume) {
    if (!isFiniteNumber(volume) || volume <= 0) return 0
    return Math.min(999, Math.round(volume * 100))
}

function sanitizePercent(value) {
    if (!isFiniteNumber(value)) return 0
    return Math.min(999, Math.max(0, Math.round(value)))
}

function fraction(percent) {
    if (!isFiniteNumber(percent)) return 0
    return clamp(percent / 100, 0, 1)
}

// Snapshots read device objects without writing to them.
function readAudio(node) {
    if (!node || !node.audio) return { valid: false, percent: 0, muted: false }
    if (node.ready === false) return { valid: false, percent: 0, muted: false }
    const volume = node.audio.volume
    if (!isFiniteNumber(volume)) return { valid: false, percent: 0, muted: false }
    return { valid: true, percent: percentOfVolume(volume), muted: node.audio.muted === true }
}

function readBrightness(device) {
    if (!device || !isFiniteNumber(device.brightness) || device.brightness < 0)
        return { valid: false, percent: -1, muted: false }
    return { valid: true, percent: Math.min(100, Math.round(device.brightness)), muted: false }
}

function flag(value) {
    return value === true || value === 1
}

function cleanSnapshot(snapshot) {
    return { valid: true, percent: sanitizePercent(snapshot.percent), muted: flag(snapshot.muted) }
}

function sameSnapshot(a, b) {
    if (!a || !b) return false
    return Math.round(a.percent) === Math.round(b.percent) && flag(a.muted) === flag(b.muted)
}

// Peak attenuation state machine.
// - The first reading only sets the baseline.
// - Mute changes and small level steps are committed at once.
// - A large unmuted jump waits CONFIRM_MS in "confirm"; if the value returns to
//   the baseline it is absorbed silently, if it persists it is committed.
function transition(baseline, pending, next) {
    if (!baseline) return next ? { action: "baseline", snapshot: cleanSnapshot(next) } : { action: "ignore" }
    if (!next) return { action: "ignore" }
    const base = cleanSnapshot(baseline)
    const candidate = cleanSnapshot(next)
    if (sameSnapshot(base, candidate)) return { action: pending ? "absorb" : "ignore" }
    if (pending) {
        const waiting = cleanSnapshot(pending)
        if (sameSnapshot(waiting, candidate)) return { action: "wait" }
        if (base.muted === candidate.muted && Math.abs(candidate.percent - base.percent) > CONFIRM_DELTA)
            return { action: "confirm", snapshot: candidate }
        return { action: "commit", snapshot: candidate }
    }
    if (base.muted !== candidate.muted) return { action: "commit", snapshot: candidate }
    if (Math.abs(candidate.percent - base.percent) > CONFIRM_DELTA)
        return { action: "confirm", snapshot: candidate }
    return { action: "commit", snapshot: candidate }
}

function glyphFor(kind, percent, muted) {
    if (kind === "mic") return muted ? "mic_off" : "mic"
    if (kind === "brightness") return "brightness_6"
    if (muted) return "volume_off"
    const value = isFiniteNumber(percent) ? percent : 0
    if (value <= 0) return "volume_off"
    if (value < 50) return "volume_down"
    return "volume_up"
}

function hexOf(rgb) {
    return "#" + rgb.map(function(value) {
        return value.toString(16).padStart(2, "0")
    }).join("")
}

// Accepts QML color objects ({r,g,b} in 0..1 or 0..255) and hex strings in
// #rgb, #rrggbb or #aarrggbb form (the ARGB form QML uses for alpha colors).
function channels(value) {
    if (value && typeof value === "object") {
        const r = value.r, g = value.g, b = value.b
        if (isFiniteNumber(r) && isFiniteNumber(g) && isFiniteNumber(b)) {
            const scale = (r > 1 || g > 1 || b > 1) ? 1 : 255
            return [r, g, b].map(function(channel) {
                return Math.max(0, Math.min(255, Math.round(channel * scale)))
            })
        }
    }
    const text = String(value === null || value === undefined ? "" : value).trim()
    let match = text.match(/^#([0-9a-f]{2})([0-9a-f]{6})$/i)
    if (match) return [0, 2, 4].map(function(i) { return parseInt(match[2].slice(i, i + 2), 16) })
    match = text.match(/^#([0-9a-f]{6})$/i)
    if (match) return [0, 2, 4].map(function(i) { return parseInt(match[1].slice(i, i + 2), 16) })
    match = text.match(/^#([0-9a-f])([0-9a-f])([0-9a-f])$/i)
    if (match) return [match[1] + match[1], match[2] + match[2], match[3] + match[3]].map(function(pair) {
        return parseInt(pair, 16)
    })
    return [0, 0, 0]
}

function luminance(value) {
    const linear = channels(value).map(function(channel) {
        const n = channel / 255
        return n <= 0.04045 ? n / 12.92 : Math.pow((n + 0.055) / 1.055, 2.4)
    })
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]
}

function contrastRatio(a, b) {
    const left = luminance(a), right = luminance(b)
    return (Math.max(left, right) + 0.05) / (Math.min(left, right) + 0.05)
}

function foregroundFor(background) {
    const white = contrastRatio("#ffffff", background)
    const dark = contrastRatio("#11151c", background)
    if (dark >= 4.5 && dark > white) return "#11151c"
    if (white >= 4.5) return "#ffffff"
    return "#000000"
}

// Keeps the source hue and blends it toward black or white only as far as the
// minimum contrast against the OSD plate requires.
function fitAccent(value, background, minimum) {
    const target = isFiniteNumber(minimum) && minimum > 0 ? minimum : 4.5
    if (contrastRatio(value, background) >= target) return hexOf(channels(value))
    const toward = contrastRatio("#000000", background) > contrastRatio("#ffffff", background) ? 0 : 255
    const rgb = channels(value)
    const blend = function(amount) {
        return hexOf(rgb.map(function(channel) {
            return Math.round(channel + (toward - channel) * amount)
        }))
    }
    let low = 0, high = 1
    for (let i = 0; i < 12; ++i) {
        const middle = (low + high) / 2
        if (contrastRatio(blend(middle), background) >= target) high = middle
        else low = middle
    }
    const result = blend(high)
    return contrastRatio(result, background) >= target ? result : foregroundFor(background)
}

function ensureContrast(foreground, background, minimum) {
    const target = isFiniteNumber(minimum) && minimum > 0 ? minimum : 4.5
    if (contrastRatio(foreground, background) >= target) return hexOf(channels(foreground))
    return foregroundFor(background)
}

function withAlpha(value, alpha) {
    const rgb = channels(value)
    const byte = Math.round(clamp(alpha, 0, 1) * 255)
    return hexOf([byte].concat(rgb))
}

function mix(a, b, amount) {
    const t = clamp(amount, 0, 1)
    const left = channels(a), right = channels(b)
    return hexOf([0, 1, 2].map(function(i) {
        return Math.round(left[i] + (right[i] - left[i]) * t)
    }))
}

function normalizeFamily(family) {
    return FAMILIES.indexOf(family) >= 0 ? family : "material"
}

// Pure layout metrics for 60..160 % scaling, clamped to the available output.
function metrics(cfg, family, availableWidth, availableHeight) {
    const c = cfg || config(null)
    const fam = normalizeFamily(family)
    const style = STYLES.indexOf(c.style) >= 0 ? c.style : "pill"
    const s = clamp(c.scale, LIMITS.scale[0], LIMITS.scale[1]) / 100
    const aw = isFiniteNumber(availableWidth) && availableWidth > 0 ? availableWidth : 800
    const ah = isFiniteNumber(availableHeight) && availableHeight > 0 ? availableHeight : 600
    const fitW = Math.max(80, Math.floor(aw - 2 * SAFE_INSET))
    const fitH = Math.max(40, Math.floor(ah - 2 * SAFE_INSET))
    const px = function(n) { return Math.max(1, Math.round(n * s)) }
    const half = function(height) { return Math.max(1, Math.round(height / 2)) }
    const radiusFor = function(values, height) {
        return Math.max(0, Math.min(half(height), Math.round(values[fam] * s)))
    }
    let width, height, radius, padX, padY, gap, iconBox, glyphSize, titleSize, valueSize, barH, barGap
    if (style === "panel") {
        width = Math.min(px(392), fitW)
        height = Math.min(px(88), fitH)
        const radii = { material: 26, apple: 16, yaru: 16, fluent: 8, breeze: 8 }
        radius = radiusFor(radii, height)
        padX = px(18)
        padY = px(14)
        gap = px(12)
        iconBox = px(40)
        glyphSize = Math.max(14, px(22))
        titleSize = Math.max(11, px(12))
        valueSize = Math.max(16, px(23))
        barH = Math.max(4, px(5))
        barGap = Math.max(5, px(10))
    } else if (style === "minimal") {
        width = Math.min(px(304), fitW)
        height = Math.min(px(56), fitH)
        const radii = { material: 16, apple: 12, yaru: 12, fluent: 6, breeze: 6 }
        radius = radiusFor(radii, height)
        padX = px(16)
        padY = px(10)
        gap = px(10)
        iconBox = px(22)
        glyphSize = Math.max(13, px(20))
        titleSize = Math.max(11, px(12))
        valueSize = Math.max(13, px(16))
        barH = Math.max(3, px(4))
        barGap = Math.max(4, px(7))
    } else {
        width = Math.min(px(356), fitW)
        height = Math.min(px(72), fitH)
        const radii = { material: 36, apple: 22, yaru: 19, fluent: 10, breeze: 12 }
        radius = radiusFor(radii, height)
        padX = px(14)
        padY = px(12)
        gap = px(12)
        iconBox = fam === "breeze" ? px(38) : px(44)
        glyphSize = Math.max(14, px(24))
        titleSize = Math.max(11, px(13))
        valueSize = Math.max(15, px(21))
        barH = Math.max(4, px(6))
        barGap = Math.max(4, px(7))
    }
    return {
        style: style,
        family: fam,
        scale: s,
        width: width,
        height: height,
        radius: radius,
        borderWidth: fam === "material" ? 0 : 1,
        chipVisible: fam !== "breeze" && style !== "minimal",
        chipRadius: fam === "fluent" ? Math.max(2, Math.round(7 * s)) : Math.round(iconBox / 2),
        padX: padX,
        padY: padY,
        gap: gap,
        iconBox: iconBox,
        glyphSize: glyphSize,
        titleSize: titleSize,
        valueSize: valueSize,
        barH: barH,
        barGap: barGap
    }
}

// Positions the card inside the output, clamped to the visible area for every
// placement and margin. "center" ignores the margin on purpose.
function placement(place, areaWidth, areaHeight, cardWidth, cardHeight, margin) {
    const validPlace = PLACES.indexOf(place) >= 0 ? place : DEFAULTS.place
    const aw = isFiniteNumber(areaWidth) && areaWidth > 0 ? areaWidth : 800
    const ah = isFiniteNumber(areaHeight) && areaHeight > 0 ? areaHeight : 600
    const cw = isFiniteNumber(cardWidth) && cardWidth > 0 ? cardWidth : 1
    const ch = isFiniteNumber(cardHeight) && cardHeight > 0 ? cardHeight : 1
    const gap = intOption(margin, LIMITS.margin[0], LIMITS.margin[1], DEFAULTS.margin)
    const maxX = Math.max(0, aw - cw)
    const maxY = Math.max(0, ah - ch)
    let x = maxX / 2
    let y = maxY / 2
    if (validPlace === "top") y = gap
    else if (validPlace === "bottom") y = ah - ch - gap
    else if (validPlace === "left") x = gap
    else if (validPlace === "right") x = aw - cw - gap
    return {
        x: Math.round(clamp(x, 0, maxX)),
        y: Math.round(clamp(y, 0, maxY))
    }
}
