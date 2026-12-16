// PixelColors.js — pure color, pixel and layout rules for the Ananta screen
// color picker (ScreenColorPicker.qml). Runs both in Qt 6 QML JavaScript
// (import "PixelColors.js" as PixelColors) and in node:vm tests.
// No module syntax, I/O, timers, globals or dynamic code.
//
// Coordinate contract:
//   * Screenshot pixels are integer indices: x in 0..natW-1, y in 0..natH-1.
//   * view = fitTransform(stageWidth, stageHeight, natW, natH, pad, border)
//     gives the drawn image rectangle relative to its container in logical
//     pixels. The aspect ratio is preserved; fractional scale is never rounded.
//   * pixelAt() uses half-open bounds [x, x+w) x [y, y+h) and floor() so
//     pixel centres and boundaries map consistently under fractional scale.
//   * A loupe grid is odd (15x15 by default). The sampled pixel always sits in
//     the central cell (half, half); pixels outside the image stay empty near
//     the borders instead of wrapping or clamping colours.

var FORMATS = ["hex", "rgb", "hsl"]
var MAX_HISTORY = 12
var NAV_FAST = 10
var LOUPE_GRID = 15
var MIN_U = 0.62
var MAX_U = 1.35

function clamp(value, lo, hi) {
    return value < lo ? lo : value > hi ? hi : value
}

// The frozen PNG is local to a single output. Round both edges in its
// coordinate system so adjacent selections share the same physical boundary.
function frozenRegion(box, screen, image) {
    if (!box || !screen || !image ||
            ![screen.width, screen.height, image.width, image.height].every(n => Number.isInteger(n) && n > 0) ||
            ![box.x, box.y, box.width, box.height].every(Number.isFinite) ||
            box.x < 0 || box.y < 0 || box.width < 2 || box.height < 2 ||
            box.x + box.width > screen.width || box.y + box.height > screen.height) return null
    const x = v => Math.round(v * image.width / screen.width)
    const y = v => Math.round(v * image.height / screen.height)
    const left = x(box.x), top = y(box.y)
    const w = x(box.x + box.width) - left, h = y(box.y + box.height) - top
    return w > 0 && h > 0 ? [left, top, w, h] : null
}

function number(value, fallback) {
    if (value === null || value === undefined || value === "" || typeof value === "boolean") return fallback
    var n = typeof value === "number" ? value : Number(value)
    return isFinite(n) ? n : fallback
}

function toInt(value, fallback) {
    return Math.round(number(value, fallback === undefined ? 0 : fallback))
}

function normalizeFormat(value) {
    var s = typeof value === "string" ? value.trim().toLowerCase() : ""
    return FORMATS.indexOf(s) === -1 ? "hex" : s
}

function normalizeHex(value) {
    if (typeof value !== "string") return ""
    var s = value.trim().toLowerCase()
    if (/^#[0-9a-f]{6}$/.test(s)) return s
    if (/^[0-9a-f]{6}$/.test(s)) return "#" + s
    if (/^#[0-9a-f]{3}$/.test(s)) {
        return "#" + s.charAt(1) + s.charAt(1) + s.charAt(2) + s.charAt(2) + s.charAt(3) + s.charAt(3)
    }
    return ""
}

function hexToRgb(value) {
    var hex = normalizeHex(value)
    if (!hex) return null
    return {
        r: parseInt(hex.slice(1, 3), 16),
        g: parseInt(hex.slice(3, 5), 16),
        b: parseInt(hex.slice(5, 7), 16)
    }
}

function channelByte(value) {
    return Math.round(clamp(number(value, 0), 0, 255))
}

function rgbToHex(r, g, b) {
    var out = "#"
    var parts = [channelByte(r), channelByte(g), channelByte(b)]
    for (var i = 0; i < 3; i++) {
        var s = parts[i].toString(16)
        out += s.length < 2 ? "0" + s : s
    }
    return out
}

function rgbToHsl(r, g, b) {
    var rr = channelByte(r) / 255
    var gg = channelByte(g) / 255
    var bb = channelByte(b) / 255
    var max = Math.max(rr, gg, bb)
    var min = Math.min(rr, gg, bb)
    var l = (max + min) / 2
    var d = max - min
    var h = 0
    var s = 0
    if (d > 0) {
        s = l > 0.5 ? d / (2 - max - min) : d / (max + min)
        if (max === rr) h = (gg - bb) / d + (gg < bb ? 6 : 0)
        else if (max === gg) h = (bb - rr) / d + 2
        else h = (rr - gg) / d + 4
        h *= 60
        if (h >= 360) h -= 360
    }
    return {h: h, s: s * 100, l: l * 100}
}

function hslToRgb(h, s, l) {
    var hue = number(h, 0) % 360
    if (hue < 0) hue += 360
    var sat = clamp(number(s, 0), 0, 100) / 100
    var lum = clamp(number(l, 0), 0, 100) / 100
    if (sat === 0) {
        var gray = Math.round(lum * 255)
        return {r: gray, g: gray, b: gray}
    }
    var c = (1 - Math.abs(2 * lum - 1)) * sat
    var hp = hue / 60
    var x = c * (1 - Math.abs(hp % 2 - 1))
    var m = lum - c / 2
    var rp = 0, gp = 0, bp = 0
    if (hp < 1) { rp = c; gp = x }
    else if (hp < 2) { rp = x; gp = c }
    else if (hp < 3) { gp = c; bp = x }
    else if (hp < 4) { gp = x; bp = c }
    else if (hp < 5) { rp = x; bp = c }
    else { rp = c; bp = x }
    return {
        r: Math.round(clamp((rp + m) * 255, 0, 255)),
        g: Math.round(clamp((gp + m) * 255, 0, 255)),
        b: Math.round(clamp((bp + m) * 255, 0, 255))
    }
}

function textFor(hex, rgb, hsl, format) {
    var fmt = normalizeFormat(format)
    if (fmt === "rgb") return "rgb(" + rgb.r + ", " + rgb.g + ", " + rgb.b + ")"
    if (fmt === "hsl") {
        var h = Math.round(hsl.h) % 360
        if (h < 0) h += 360
        var s = Math.round(clamp(hsl.s, 0, 100))
        var l = Math.round(clamp(hsl.l, 0, 100))
        return "hsl(" + h + ", " + s + "%, " + l + "%)"
    }
    return hex
}

function colorInfo(value, format) {
    var hex = normalizeHex(value)
    if (!hex) return null
    var rgb = hexToRgb(hex)
    var hsl = rgbToHsl(rgb.r, rgb.g, rgb.b)
    var fmt = normalizeFormat(format)
    return {hex: hex, format: fmt, rgb: rgb, hsl: hsl, text: textFor(hex, rgb, hsl, fmt)}
}

function formatColor(value, format) {
    var info = colorInfo(value, format)
    return info ? info.text : ""
}

// Keeps only valid six-digit colours, normalises case, removes duplicates and
// caps the list at twelve entries. The first entry is the most recent colour.
function cleanHistory(list) {
    var out = []
    if (!list || typeof list.length !== "number") return out
    for (var i = 0; i < list.length && out.length < MAX_HISTORY; i++) {
        var hex = normalizeHex(list[i])
        if (hex && out.indexOf(hex) === -1) out.push(hex)
    }
    return out
}

function previousColor(list) {
    var clean = cleanHistory(list)
    return clean.length ? clean[0] : ""
}

function pixelFromRgba(data, offset) {
    var i = toInt(offset, 0)
    if (!data || typeof data.length !== "number" || i < 0 || i + 3 >= data.length) return null
    return {
        r: clamp(toInt(data[i], 0), 0, 255),
        g: clamp(toInt(data[i + 1], 0), 0, 255),
        b: clamp(toInt(data[i + 2], 0), 0, 255),
        a: clamp(toInt(data[i + 3], 0), 0, 255)
    }
}

function hexFromRgba(data, offset) {
    var p = pixelFromRgba(data, offset)
    return p ? rgbToHex(p.r, p.g, p.b) : ""
}

// Canvas getImageData() may expose a backing store larger than the logical
// rectangle on fractional/high-DPI screens. Maps a source pixel (x,y) of a
// sw x sh rectangle to the byte offset of its centre in a dw x dh buffer.
function sampleOffset(x, y, sw, sh, dw, dh) {
    var w = Math.max(1, toInt(sw, 1))
    var h = Math.max(1, toInt(sh, 1))
    var bw = Math.max(w, toInt(dw, w))
    var bh = Math.max(h, toInt(dh, h))
    var ix = clamp(toInt(x, 0), 0, w - 1)
    var iy = clamp(toInt(y, 0), 0, h - 1)
    var px = clamp(Math.floor((ix + 0.5) * bw / w), 0, bw - 1)
    var py = clamp(Math.floor((iy + 0.5) * bh / h), 0, bh - 1)
    return (py * bw + px) * 4
}

function hexFromImageData(data, x, y, sw, sh, dw, dh) {
    return hexFromRgba(data, sampleOffset(x, y, sw, sh, dw, dh))
}

// Fits natW x natH inside width x height using a single uniform scale. The
// padding and border are kept inside the container and shrink only if the
// container is too small to hold them; the image never leaves the inner box.
function fitTransform(width, height, natW, natH, padding, border) {
    var w = number(width, 0)
    var h = number(height, 0)
    var iw = toInt(natW, 0)
    var ih = toInt(natH, 0)
    var valid = w > 0 && h > 0 && iw > 0 && ih > 0
    if (!valid) {
        return {
            x: 0, y: 0, w: 0, h: 0, scale: 0, scaleX: 0, scaleY: 0,
            pad: 0, border: 0, innerX: 0, innerY: 0, innerW: 0, innerH: 0,
            natW: Math.max(0, iw), natH: Math.max(0, ih), valid: false
        }
    }
    var pad = Math.max(0, number(padding, 0))
    var brd = Math.max(0, number(border, 0))
    var maxInset = Math.max(0, Math.floor((Math.min(w, h) - 1) / 2))
    if (pad + brd > maxInset) {
        var k = maxInset / (pad + brd)
        pad = Math.floor(pad * k)
        brd = Math.floor(brd * k)
        if (pad + brd > maxInset) {
            if (brd > 0) brd = Math.max(0, maxInset - pad)
            else pad = maxInset
        }
    }
    var inset = pad + brd
    var innerW = Math.max(1, w - inset * 2)
    var innerH = Math.max(1, h - inset * 2)
    var scale = Math.min(innerW / iw, innerH / ih)
    var dw = iw * scale
    var dh = ih * scale
    return {
        x: inset + (innerW - dw) / 2,
        y: inset + (innerH - dh) / 2,
        w: dw, h: dh, scale: scale, scaleX: dw / iw, scaleY: dh / ih,
        pad: pad, border: brd, innerX: inset, innerY: inset, innerW: innerW, innerH: innerH,
        natW: iw, natH: ih, valid: true
    }
}

function pixelAt(x, y, view) {
    if (!view || !view.valid || !view.w || !view.h || !view.natW || !view.natH) return null
    var px = number(x, NaN)
    var py = number(y, NaN)
    if (!isFinite(px) || !isFinite(py)) return null
    if (px < view.x || py < view.y || px >= view.x + view.w || py >= view.y + view.h) return null
    var ix = Math.floor((px - view.x) * view.natW / view.w)
    var iy = Math.floor((py - view.y) * view.natH / view.h)
    return {
        x: clamp(ix, 0, view.natW - 1),
        y: clamp(iy, 0, view.natH - 1)
    }
}

function pixelCenter(view, x, y) {
    if (!view) return {x: 0, y: 0}
    var nw = number(view.natW, 0)
    var nh = number(view.natH, 0)
    if (!(nw > 0) || !(nh > 0)) return {x: number(view.x, 0), y: number(view.y, 0)}
    var ix = clamp(toInt(x, 0), 0, nw - 1)
    var iy = clamp(toInt(y, 0), 0, nh - 1)
    return {
        x: view.x + (ix + 0.5) * view.w / nw,
        y: view.y + (iy + 0.5) * view.h / nh
    }
}

function pixelRect(view, x, y) {
    if (!view || !view.valid || !view.natW || !view.natH) return null
    return {
        x: view.x + x * view.w / view.natW,
        y: view.y + y * view.h / view.natH,
        w: view.w / view.natW,
        h: view.h / view.natH
    }
}

function movePixel(x, y, dx, dy, natW, natH, fast) {
    var w = toInt(natW, 0)
    var h = toInt(natH, 0)
    if (w < 1 || h < 1) return {x: 0, y: 0}
    var step = fast ? NAV_FAST : 1
    return {
        x: clamp(toInt(x, 0) + toInt(dx, 0) * step, 0, w - 1),
        y: clamp(toInt(y, 0) + toInt(dy, 0) * step, 0, h - 1)
    }
}

function normalizeGrid(grid) {
    var n = toInt(grid, LOUPE_GRID)
    if (n < 3) return LOUPE_GRID
    if (n % 2 === 0) n += 1
    return n
}

// Returns the clipped source rectangle of the magnifier around (cx, cy), plus
// the grid cell (col,row) where the first source pixel (x,y) is drawn. The
// centre cell is always (half, half).
function loupeRoi(cx, cy, natW, natH, grid) {
    var w = toInt(natW, 0)
    var h = toInt(natH, 0)
    var g = normalizeGrid(grid)
    if (w < 1 || h < 1) {
        return {x: 0, y: 0, w: 0, h: 0, col: 0, row: 0, grid: g, half: Math.floor(g / 2), valid: false}
    }
    var half = Math.floor(g / 2)
    var px = clamp(toInt(cx, 0), 0, w - 1)
    var py = clamp(toInt(cy, 0), 0, h - 1)
    var x1 = Math.max(0, px - half)
    var x2 = Math.min(w - 1, px + half)
    var y1 = Math.max(0, py - half)
    var y2 = Math.min(h - 1, py + half)
    return {
        x: x1, y: y1, w: x2 - x1 + 1, h: y2 - y1 + 1,
        col: half + x1 - px, row: half + y1 - py,
        grid: g, half: half, valid: true
    }
}

// Places a loupe near the anchor, flipping to the opposite side before
// clamping inside bounds. If the loupe is wider/taller than bounds it is
// pinned to the bounds origin.
function loupePosition(ax, ay, pw, ph, bounds, offsetX, offsetY) {
    var b = bounds || {}
    var bx = number(b.x, 0)
    var by = number(b.y, 0)
    var bw = Math.max(0, number(b.w !== undefined ? b.w : b.width, 0))
    var bh = Math.max(0, number(b.h !== undefined ? b.h : b.height, 0))
    var w = Math.max(0, number(pw, 0))
    var h = Math.max(0, number(ph, 0))
    var ox = Math.max(0, number(offsetX, 22))
    var oy = Math.max(0, number(offsetY, 22))
    var px = number(ax, bx)
    var py = number(ay, by)
    var x, y
    if (bw <= w) {
        x = bx
    } else {
        x = px + ox
        if (x + w > bx + bw) x = px - ox - w
        x = clamp(x, bx, bx + bw - w)
    }
    if (bh <= h) {
        y = by
    } else {
        y = py + oy
        if (y + h > by + bh) y = py - oy - h
        y = clamp(y, by, by + bh - h)
    }
    x = Math.round(x)
    y = Math.round(y)
    if (bw > w + 1) x = clamp(x, Math.ceil(bx), Math.floor(bx + bw - w))
    if (bh > h + 1) y = clamp(y, Math.ceil(by), Math.floor(by + bh - h))
    return {x: x, y: y}
}

function swatchSize(available, count, maxSize, gap, minSize) {
    var n = Math.max(0, Math.floor(number(count, 0)))
    if (!n) return 0
    var max = Math.max(0, number(maxSize, 0))
    var min = Math.max(0, number(minSize, 0))
    var g = Math.max(0, number(gap, 0))
    var room = (Math.max(0, number(available, 0)) - g * (n - 1)) / n
    return Math.max(0, Math.floor(Math.min(max, Math.max(min, room))))
}

// Whole-screen geometry shared by QML and tests. Chrome shrinks on small
// viewports so the stage always keeps a positive area; the screenshot is then
// fitted inside the stage with its padding and border.
function layout(width, height, natW, natH) {
    var w = Math.max(1, number(width, 1))
    var h = Math.max(1, number(height, 1))
    var base = Math.min(w / 1280, h / 800)
    var u = clamp(base, MIN_U, MAX_U)
    if (h > 60) u = Math.min(u, Math.max(0.35, (h - 60) / 190))
    if (w > 20) u = Math.min(u, Math.max(0.35, (w - 20) / 500))
    u = Math.max(0.35, Math.min(MAX_U, u))

    var margin = Math.round(12 * u)
    var gap = Math.round(8 * u)
    var headerH = Math.round(52 * u)
    var buttonH = Math.round(34 * u)
    var footerPad = Math.round(9 * u)
    var footerGap = Math.round(7 * u)
    var rowH = Math.round(34 * u)
    var historyH = Math.round(24 * u)
    var footerH = footerPad * 2 + rowH + footerGap + historyH
    var stage = {
        x: margin,
        y: margin + headerH + gap,
        w: Math.max(0, w - margin * 2),
        h: Math.max(0, h - margin * 2 - headerH - footerH - gap * 2)
    }
    var pad = Math.round(10 * u)
    var border = Math.max(1, Math.round(1 * u))
    var rel = fitTransform(stage.w, stage.h, natW, natH, pad, border)
    var view = {
        x: stage.x + rel.x, y: stage.y + rel.y, w: rel.w, h: rel.h,
        scale: rel.scale, scaleX: rel.scaleX, scaleY: rel.scaleY,
        pad: rel.pad, border: rel.border, natW: rel.natW, natH: rel.natH, valid: rel.valid
    }

    var grid = LOUPE_GRID
    var loupePad = Math.round(9 * u)
    var loupeGap = Math.round(6 * u)
    var loupeInfoH = Math.round(24 * u)
    var overhead = loupePad * 2 + loupeGap + loupeInfoH
    var cell = clamp(Math.round(12 * u), 5, 14)
    if (stage.h > 0) {
        var fitCell = Math.floor((stage.h - 2 - overhead) / grid)
        if (fitCell < cell) cell = Math.max(4, fitCell)
    }
    var loupePixels = grid * cell
    var loupeW = loupePixels + loupePad * 2
    var loupeH = loupePixels + overhead
    var loupeOffset = Math.round(22 * u)
    return {
        width: w, height: h, u: u, margin: margin, gap: gap,
        headerH: headerH, buttonH: buttonH,
        footerPad: footerPad, footerGap: footerGap, rowH: rowH, historyH: historyH, footerH: footerH,
        stage: stage, view: view, pad: rel.pad, border: rel.border,
        loupe: {
            grid: grid, cell: cell, pixels: loupePixels, pad: loupePad, gap: loupeGap,
            infoH: loupeInfoH, w: loupeW, h: loupeH, offset: loupeOffset
        },
        compact: w < 760 || h < 520
    }
}
