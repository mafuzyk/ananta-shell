// Ink.js — pure markup rules for the Ananta screenshot editor (CaptureEditor.qml).
// Runs both in Qt 6 QML JavaScript (import "Ink.js" as Ink) and in node:vm tests.
// No module syntax, I/O, timers, globals or dynamic code.
//
// Coordinate contract (shared with the Python/cairo backend):
//   * Integers are pixel indices of the ORIGINAL PNG: x in 0..W-1, y in 0..H-1,
//     x2/y2 inclusive. Canvas paths use pixel centres at (coord + 0.5).
//   * pen: points [[x,y],...] 1..2048 (consecutive duplicates removed); x,y = first
//     point, x2,y2 = last point. Line width = width, round caps/joins; one point = dot.
//   * arrow: shaft (x,y) -> arrow base, arrowhead tip at (x2,y2), direction kept.
//     head length = min(3*width + 6, distance) px, half-width = head/2.
//   * box/oval/redact/crop: x,y,x2,y2 normalised (x<=x2, y<=y2), width kept 1..32
//     (redact/crop: width 1, color #000000). box/oval stroke is centred on the
//     rectangle/ellipse through pixel centres; redact fills pixels x..x2,y..y2 opaque.
//   * point: numbered marker centred at (x+0.5,y+0.5); text = number string.
//     radius R = max(12, round(8 + 2.5*width)) px; ring = max(2, round(R*0.12)) px;
//     number font = round(R*(digits<=1 ? 1.15 : digits==2 ? 0.95 : digits==3 ? 0.72 : 0.6)),
//     bold, centred horizontally at cx, baseline at cy + fontPx*0.36; fill and ring
//     use contrastInk(color) (#111111 on light fills, #ffffff on dark fills).
//   * text: x,y = top-left in pixel-index space; bold (12 + 4*width) px sans-serif,
//     baseline at y + round(fontPx * 0.8), colour = color, plain single line <= 160 chars.
//   * crop: last crop wins; limits the exported region only, every operation keeps
//     original-image coordinates.

var MAX_OPS = 128
var MAX_POINTS = 2048
var MAX_TEXT = 160
var MIN_WIDTH = 1
var MAX_WIDTH = 32
var REDACT_COLOR = "#000000"
var DEFAULT_COLOR = "#e73e3a"
var DEFAULT_WIDTH = 4
var KINDS = ["pen", "arrow", "box", "oval", "redact", "point", "text", "crop"]
var COLORS = ["#e73e3a", "#fa8f16", "#ffbe19", "#31b353", "#2f7ff0", "#a14ebc", "#ffffff", "#111111"]

function clamp(value, lo, hi) {
    return value < lo ? lo : value > hi ? hi : value
}

function number(value, fallback) {
    if (value === null || value === undefined || value === "" || typeof value === "boolean") return fallback
    var n = typeof value === "number" ? value : Number(value)
    return isFinite(n) ? n : fallback
}

function toInt(value, fallback) {
    return Math.round(number(value, fallback === undefined ? 0 : fallback))
}

function clampWidth(value) {
    return clamp(toInt(value, DEFAULT_WIDTH), MIN_WIDTH, MAX_WIDTH)
}

function clampCoord(value, limit) {
    return clamp(toInt(value, 0), 0, Math.max(0, limit - 1))
}

function normalizeColor(value, fallback) {
    if (typeof value === "string") {
        var s = value.trim().toLowerCase()
        if (/^#[0-9a-f]{6}$/.test(s)) return s
    }
    var f = fallback === undefined ? DEFAULT_COLOR : fallback
    if (f === "" || f === null) return ""
    return normalizeColor(f, DEFAULT_COLOR)
}

function chars(value) {
    return Array.from(String(value == null ? "" : value))
}

function charCount(value) {
    return chars(value).length
}

// Single-line plain text: control characters become spaces, invisible bidi marks
// are dropped, at most 160 Unicode code points are kept (no trimming).
function printable(value) {
    var s = String(value == null ? "" : value)
    s = s.replace(/[\u0000-\u001f\u007f-\u009f\u2028\u2029]+/g, " ")
    s = s.replace(/[\u200b\u202a-\u202e\u2060\u2066-\u2069\ufeff]/g, "")
    return chars(s).filter(function(c) {
        return c.length === 2 || !/[\ud800-\udfff]/.test(c)
    })
}

function limitText(value) {
    return printable(value).slice(0, MAX_TEXT).join("")
}

// TextInput positions count UTF-16 units. Enforce the code point limit only
// on newly inserted text, so a long paste cannot erase the existing suffix.
function editText(value, position) {
    var s = String(value)
    var at = clamp(toInt(position, s.length), 0, s.length)
    var tail = printable(s.slice(at)).slice(0, MAX_TEXT)
    var head = printable(s.slice(0, at))
    var available = MAX_TEXT - tail.length
    var prefix = head.slice(0, available).join("")
    return {text: prefix + tail.join(""), cursor: prefix.length, truncated: head.length > available}
}

// Canonical text stored in operations: single line, collapsed spaces, trimmed.
function cleanText(value) {
    return limitText(value).replace(/\s+/g, " ").trim()
}

// Numbered marker label: positive integer 1..999, serialised as a string.
function pointLabel(value) {
    if (typeof value === "number") {
        if (!isFinite(value) || value < 1) return ""
        var rounded = Math.round(value)
        return rounded >= 1 && rounded <= 999 ? String(rounded) : ""
    }
    if (typeof value === "string") {
        var s = value.trim()
        if (!/^[0-9]{1,4}$/.test(s)) return ""
        var n = parseInt(s, 10)
        return n >= 1 && n <= 999 ? String(n) : ""
    }
    return ""
}

function nextNumber(ops) {
    var max = 0
    var list = ops || []
    for (var i = 0; i < list.length; i++) {
        var op = list[i]
        if (!op || op.kind !== "point") continue
        var n = parseInt(pointLabel(op.text), 10)
        if (isFinite(n) && n > max) max = n
    }
    return max < 999 ? max + 1 : 999
}

function normalizeRect(x, y, x2, y2, W, H) {
    return {
        x: clampCoord(Math.min(x, x2), W),
        y: clampCoord(Math.min(y, y2), H),
        x2: clampCoord(Math.max(x, x2), W),
        y2: clampCoord(Math.max(y, y2), H)
    }
}

function clampPoints(points, W, H) {
    if (!points || typeof points.length !== "number") return null
    var out = []
    for (var i = 0; i < points.length && out.length < MAX_POINTS; i++) {
        var p = points[i]
        if (!p || typeof p.length !== "number" || p.length < 2) continue
        var x = clampCoord(p[0], W)
        var y = clampCoord(p[1], H)
        var last = out.length ? out[out.length - 1] : null
        if (last && last[0] === x && last[1] === y) continue
        out.push([x, y])
    }
    return out.length ? out : null
}

// Validates and canonicalises a candidate operation against the original PNG size.
// Returns a plain object with only the agreed keys, or null when nothing should be
// recorded (unknown kind, zero-length arrow, click without drag, empty text...).
function normalizeOperation(raw, W, H) {
    if (!raw || typeof raw !== "object") return null
    var iw = toInt(W, 0)
    var ih = toInt(H, 0)
    if (iw < 1 || ih < 1) return null
    var kind = String(raw.kind == null ? "" : raw.kind)
    if (KINDS.indexOf(kind) === -1) return null
    var hidden = kind === "redact" || kind === "crop"
    var width = hidden ? 1 : clampWidth(raw.width)
    var color = hidden ? REDACT_COLOR : normalizeColor(raw.color, DEFAULT_COLOR)
    var x = clampCoord(raw.x, iw)
    var y = clampCoord(raw.y, ih)

    if (kind === "pen") {
        var pts = clampPoints(raw.points, iw, ih)
        if (!pts) return null
        return {
            kind: kind, color: color, width: width,
            x: pts[0][0], y: pts[0][1],
            x2: pts[pts.length - 1][0], y2: pts[pts.length - 1][1],
            points: pts
        }
    }
    if (kind === "text") {
        var text = cleanText(raw.text)
        if (!text) return null
        var box = textBox(text, width)
        return {
            kind: kind, color: color, width: width, x: x, y: y,
            x2: Math.max(x, Math.min(iw - 1, x + box.width - 1)),
            y2: Math.max(y, Math.min(ih - 1, y + box.height - 1)),
            text: text
        }
    }
    if (kind === "point") {
        var label = pointLabel(raw.text)
        if (!label) return null
        return {kind: kind, color: color, width: width, x: x, y: y, x2: x, y2: y, text: label}
    }

    var ex = clampCoord(raw.x2, iw)
    var ey = clampCoord(raw.y2, ih)
    if (kind === "arrow") {
        if (x === ex && y === ey) return null
        return {kind: kind, color: color, width: width, x: x, y: y, x2: ex, y2: ey}
    }
    if (x === ex && y === ey) return null
    var r = normalizeRect(x, y, ex, ey, iw, ih)
    return {kind: kind, color: color, width: width, x: r.x, y: r.y, x2: r.x2, y2: r.y2}
}

function finishDraft(raw, W, H) {
    return normalizeOperation(raw, W, H)
}

// Rebuilds a canonical plain copy (never shares arrays with the caller).
function plainOperation(op) {
    if (!op || typeof op !== "object") return null
    var kind = String(op.kind == null ? "" : op.kind)
    if (KINDS.indexOf(kind) === -1) return null
    var hidden = kind === "redact" || kind === "crop"
    var out = {
        kind: kind,
        color: hidden ? REDACT_COLOR : normalizeColor(op.color, DEFAULT_COLOR),
        width: hidden ? 1 : clampWidth(op.width),
        x: toInt(op.x), y: toInt(op.y), x2: toInt(op.x2), y2: toInt(op.y2)
    }
    if (kind === "pen") {
        var pts = []
        var src = Array.isArray(op.points) ? op.points : []
        for (var i = 0; i < src.length && pts.length < MAX_POINTS; i++) {
            var p = src[i]
            if (!p || typeof p.length !== "number" || p.length < 2) continue
            pts.push([toInt(p[0]), toInt(p[1])])
        }
        out.points = pts
    } else if (kind === "point") {
        out.text = pointLabel(op.text) || "1"
    } else if (kind === "text") {
        out.text = cleanText(op.text)
    }
    return out
}

function createState() {
    return {ops: [], undone: []}
}

function addOperation(state, op) {
    var ops = state && Array.isArray(state.ops) ? state.ops : []
    if (ops.length >= MAX_OPS) return null
    var copy = plainOperation(op)
    if (!copy) return null
    if (copy.kind === "pen") {
        var pts = clampPoints(copy.points, 1 << 30, 1 << 30)
        if (!pts) return null
        copy.points = pts
        copy.x = pts[0][0]
        copy.y = pts[0][1]
        copy.x2 = pts[pts.length - 1][0]
        copy.y2 = pts[pts.length - 1][1]
    } else if (copy.kind === "text" && !copy.text) {
        return null
    }
    return {ops: ops.concat([copy]), undone: []}
}

function undo(state) {
    var ops = state && Array.isArray(state.ops) ? state.ops : []
    var undone = state && Array.isArray(state.undone) ? state.undone : []
    if (!ops.length) return state
    return {ops: ops.slice(0, -1), undone: undone.concat([ops[ops.length - 1]])}
}

function redo(state) {
    var ops = state && Array.isArray(state.ops) ? state.ops : []
    var undone = state && Array.isArray(state.undone) ? state.undone : []
    if (!undone.length) return state
    return {ops: ops.concat([undone[undone.length - 1]]), undone: undone.slice(0, -1)}
}

// Public payload for submitted(operations): plain JSON-safe objects only.
function exportOperations(state) {
    var ops = state && Array.isArray(state.ops) ? state.ops : []
    var out = []
    for (var i = 0; i < ops.length && out.length < MAX_OPS; i++) {
        var op = plainOperation(ops[i])
        if (op && KINDS.indexOf(op.kind) !== -1) out.push(op)
    }
    return out
}

function activeCrop(ops) {
    var list = ops || []
    for (var i = list.length - 1; i >= 0; i--) {
        var op = list[i]
        if (op && op.kind === "crop")
            return normalizeRect(toInt(op.x), toInt(op.y), toInt(op.x2), toInt(op.y2), 1 << 30, 1 << 30)
    }
    return null
}

function outputSize(ops, W, H) {
    var w = Math.max(1, toInt(W, 1))
    var h = Math.max(1, toInt(H, 1))
    var crop = activeCrop(ops)
    if (!crop) return {x: 0, y: 0, width: w, height: h}
    var r = normalizeRect(crop.x, crop.y, crop.x2, crop.y2, w, h)
    return {x: r.x, y: r.y, width: r.x2 - r.x + 1, height: r.y2 - r.y + 1}
}

// ---- geometry shared with the backend --------------------------------------

function fontPx(width) {
    return 12 + 4 * clampWidth(width)
}

function lineHeight(width) {
    return Math.round(fontPx(width) * 1.25)
}

function textWidth(text, width) {
    return Math.max(1, Math.round(charCount(text) * fontPx(width) * 0.6))
}

function textBox(text, width) {
    return {width: textWidth(text, width), height: lineHeight(width)}
}

function textAnchor(op) {
    var size = fontPx(op.width)
    return {x: toInt(op.x), y: toInt(op.y) + Math.round(size * 0.8), size: size}
}

function markerRadius(width) {
    return Math.max(12, Math.round(8 + 2.5 * clampWidth(width)))
}

function markerRing(width) {
    return Math.max(2, Math.round(markerRadius(width) * 0.12))
}

function markerFontPx(width, text) {
    var r = markerRadius(width)
    var digits = String(text == null ? "" : text).length
    var factor = digits <= 1 ? 1.15 : digits === 2 ? 0.95 : digits === 3 ? 0.72 : 0.6
    return Math.max(8, Math.round(r * factor))
}

function luminance(hex) {
    var c = normalizeColor(hex, DEFAULT_COLOR)
    var r = parseInt(c.slice(1, 3), 16) / 255
    var g = parseInt(c.slice(3, 5), 16) / 255
    var b = parseInt(c.slice(5, 7), 16) / 255
    return 0.2126 * r + 0.7152 * g + 0.0722 * b
}

function contrastInk(hex) {
    return luminance(hex) >= 0.55 ? "#111111" : "#ffffff"
}

// Continuous coordinates (pixel centres at coord + 0.5) for a box-like operation.
function rectGeometry(op) {
    var x1 = Math.min(toInt(op.x), toInt(op.x2))
    var x2 = Math.max(toInt(op.x), toInt(op.x2))
    var y1 = Math.min(toInt(op.y), toInt(op.y2))
    var y2 = Math.max(toInt(op.y), toInt(op.y2))
    return {x1: x1 + 0.5, y1: y1 + 0.5, x2: x2 + 0.5, y2: y2 + 0.5}
}

function ovalGeometry(op) {
    var g = rectGeometry(op)
    return {cx: (g.x1 + g.x2) / 2, cy: (g.y1 + g.y2) / 2, rx: (g.x2 - g.x1) / 2, ry: (g.y2 - g.y1) / 2}
}

function arrowGeometry(op) {
    var w = clampWidth(op.width)
    var x1 = toInt(op.x) + 0.5
    var y1 = toInt(op.y) + 0.5
    var x2 = toInt(op.x2) + 0.5
    var y2 = toInt(op.y2) + 0.5
    var dx = x2 - x1
    var dy = y2 - y1
    var d = Math.sqrt(dx * dx + dy * dy)
    if (!(d > 0)) return null
    var head = Math.min(3 * w + 6, d)
    var ux = dx / d
    var uy = dy / d
    var nx = -uy
    var ny = ux
    var bx = x2 - ux * head
    var by = y2 - uy * head
    var half = head / 2
    return {
        x1: x1, y1: y1, x2: x2, y2: y2,
        tipX: x2, tipY: y2, baseX: bx, baseY: by,
        leftX: bx + nx * half, leftY: by + ny * half,
        rightX: bx - nx * half, rightY: by - ny * half,
        head: head, halfWidth: half, shaft: d > head
    }
}

// Inclusive pixel bounds of everything an operation paints (not clamped to the PNG).
function bounds(op) {
    if (!op || typeof op !== "object") return null
    var kind = op.kind
    if (kind === "pen") {
        var pts = op.points || []
        if (!pts.length) return null
        var minX = toInt(pts[0][0]), maxX = minX, minY = toInt(pts[0][1]), maxY = minY
        for (var i = 1; i < pts.length; i++) {
            var px = toInt(pts[i][0]), py = toInt(pts[i][1])
            if (px < minX) minX = px
            if (px > maxX) maxX = px
            if (py < minY) minY = py
            if (py > maxY) maxY = py
        }
        var pad = clampWidth(op.width) / 2
        return {x: Math.floor(minX + 0.5 - pad), y: Math.floor(minY + 0.5 - pad),
                x2: Math.ceil(maxX + 0.5 + pad) - 1, y2: Math.ceil(maxY + 0.5 + pad) - 1}
    }
    if (kind === "arrow") {
        var a = arrowGeometry(op)
        if (!a) return null
        var xs = [a.x1, a.tipX, a.leftX, a.rightX]
        var ys = [a.y1, a.tipY, a.leftY, a.rightY]
        var pad2 = clampWidth(op.width) / 2
        return {x: Math.floor(Math.min.apply(null, xs) - pad2), y: Math.floor(Math.min.apply(null, ys) - pad2),
                x2: Math.ceil(Math.max.apply(null, xs) + pad2) - 1, y2: Math.ceil(Math.max.apply(null, ys) + pad2) - 1}
    }
    if (kind === "box" || kind === "oval") {
        var g = rectGeometry(op)
        var p = clampWidth(op.width) / 2
        return {x: Math.floor(g.x1 - p), y: Math.floor(g.y1 - p),
                x2: Math.ceil(g.x2 + p) - 1, y2: Math.ceil(g.y2 + p) - 1}
    }
    if (kind === "redact" || kind === "crop") {
        return normalizeRect(op.x, op.y, op.x2, op.y2, 1 << 30, 1 << 30)
    }
    if (kind === "point") {
        var rad = markerRadius(op.width)
        var cx = toInt(op.x), cy = toInt(op.y)
        return {x: cx - rad, y: cy - rad, x2: cx + rad, y2: cy + rad}
    }
    if (kind === "text") {
        var box = textBox(cleanText(op.text), op.width)
        var tx = toInt(op.x), ty = toInt(op.y)
        return {x: tx, y: ty, x2: tx + box.width - 1, y2: ty + box.height - 1}
    }
    return null
}

// ---- display transform (aspect-preserving, integer pixel picking) ----------

function fitTransform(areaW, areaH, imgW, imgH) {
    var iw = Math.max(0, toInt(imgW, 0))
    var ih = Math.max(0, toInt(imgH, 0))
    var aw = number(areaW, 0)
    var ah = number(areaH, 0)
    if (iw < 1 || ih < 1 || !(aw > 0) || !(ah > 0))
        return {scale: 1, x: 0, y: 0, w: 0, h: 0, imgW: iw, imgH: ih}
    var scale = Math.min(aw / iw, ah / ih)
    var w = iw * scale
    var h = ih * scale
    return {scale: scale, x: (aw - w) / 2, y: (ah - h) / 2, w: w, h: h, imgW: iw, imgH: ih}
}

// View coordinates (inside the fitted image rect) -> original PNG pixel index.
function toPixel(vx, vy, view) {
    if (!view || !(view.imgW > 0) || !(view.imgH > 0) || !(view.w > 0) || !(view.h > 0)) return {x: 0, y: 0}
    var s = view.scale > 0 ? view.scale : 1
    return {
        x: clamp(Math.floor(number(vx, 0) / s), 0, view.imgW - 1),
        y: clamp(Math.floor(number(vy, 0) / s), 0, view.imgH - 1)
    }
}

// ---- Canvas 2D painter (QML Canvas and tests share it) ---------------------

function drawOperation(ctx, op, family) {
    if (!ctx || !op) return
    var kind = String(op.kind == null ? "" : op.kind)
    if (KINDS.indexOf(kind) === -1) return
    var color = normalizeColor(op.color, DEFAULT_COLOR)
    var w = clampWidth(op.width)
    var font = family || "sans-serif"
    ctx.save()
    ctx.globalAlpha = 1
    ctx.lineCap = "round"
    ctx.lineJoin = "round"
    if (kind === "pen") {
        var pts = op.points || []
        if (pts.length) {
            ctx.strokeStyle = color
            ctx.fillStyle = color
            ctx.lineWidth = w
            if (pts.length === 1) {
                ctx.beginPath()
                ctx.arc(toInt(pts[0][0]) + 0.5, toInt(pts[0][1]) + 0.5, w / 2, 0, Math.PI * 2)
                ctx.fill()
            } else {
                ctx.beginPath()
                ctx.moveTo(toInt(pts[0][0]) + 0.5, toInt(pts[0][1]) + 0.5)
                for (var i = 1; i < pts.length; i++) ctx.lineTo(toInt(pts[i][0]) + 0.5, toInt(pts[i][1]) + 0.5)
                ctx.stroke()
            }
        }
    } else if (kind === "arrow") {
        var a = arrowGeometry(op)
        if (a) {
            ctx.strokeStyle = color
            ctx.fillStyle = color
            ctx.lineWidth = w
            if (a.shaft) {
                ctx.beginPath()
                ctx.moveTo(a.x1, a.y1)
                ctx.lineTo(a.baseX, a.baseY)
                ctx.stroke()
            }
            ctx.beginPath()
            ctx.moveTo(a.tipX, a.tipY)
            ctx.lineTo(a.leftX, a.leftY)
            ctx.lineTo(a.rightX, a.rightY)
            ctx.closePath()
            ctx.fill()
        }
    } else if (kind === "box") {
        var b = rectGeometry(op)
        ctx.strokeStyle = color
        ctx.lineWidth = w
        ctx.lineJoin = "miter"
        ctx.strokeRect(b.x1, b.y1, b.x2 - b.x1, b.y2 - b.y1)
    } else if (kind === "oval") {
        var o = ovalGeometry(op)
        ctx.strokeStyle = color
        ctx.lineWidth = w
        if (o.rx < 0.5 && o.ry < 0.5) {
            ctx.fillStyle = color
            ctx.beginPath()
            ctx.arc(o.cx, o.cy, w / 2, 0, Math.PI * 2)
            ctx.fill()
        } else if (o.rx < 0.5) {
            ctx.beginPath()
            ctx.moveTo(o.cx, o.cy - o.ry)
            ctx.lineTo(o.cx, o.cy + o.ry)
            ctx.stroke()
        } else if (o.ry < 0.5) {
            ctx.beginPath()
            ctx.moveTo(o.cx - o.rx, o.cy)
            ctx.lineTo(o.cx + o.rx, o.cy)
            ctx.stroke()
        } else {
            ctx.save()
            ctx.translate(o.cx, o.cy)
            ctx.scale(o.rx, o.ry)
            ctx.beginPath()
            ctx.arc(0, 0, 1, 0, Math.PI * 2)
            ctx.restore()
            ctx.stroke()
        }
    } else if (kind === "redact") {
        var r = rectGeometry(op)
        ctx.fillStyle = REDACT_COLOR
        ctx.fillRect(r.x1 - 0.5, r.y1 - 0.5, r.x2 - r.x1 + 1, r.y2 - r.y1 + 1)
    } else if (kind === "point") {
        var radius = markerRadius(w)
        var ring = markerRing(w)
        var cx = toInt(op.x) + 0.5
        var cy = toInt(op.y) + 0.5
        var label = pointLabel(op.text) || "1"
        var ink = contrastInk(color)
        ctx.fillStyle = color
        ctx.beginPath()
        ctx.arc(cx, cy, radius, 0, Math.PI * 2)
        ctx.fill()
        ctx.strokeStyle = ink
        ctx.lineWidth = ring
        ctx.beginPath()
        ctx.arc(cx, cy, Math.max(0.5, radius - ring / 2), 0, Math.PI * 2)
        ctx.stroke()
        var msize = markerFontPx(w, label)
        ctx.fillStyle = ink
        ctx.font = "bold " + msize + "px " + font
        ctx.textAlign = "center"
        ctx.textBaseline = "alphabetic"
        ctx.fillText(label, cx, cy + msize * 0.36)
    } else if (kind === "text") {
        var text = cleanText(op.text)
        if (text) {
            var anchor = textAnchor(op)
            ctx.fillStyle = color
            ctx.font = "bold " + anchor.size + "px " + font
            ctx.textAlign = "left"
            ctx.textBaseline = "alphabetic"
            ctx.fillText(text, anchor.x, anchor.y)
        }
    }
    ctx.restore()
}
