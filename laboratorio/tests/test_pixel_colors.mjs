import test from "node:test"
import assert from "node:assert/strict"
import vm from "node:vm"
import {readFileSync} from "node:fs"

const source = readFileSync(new URL("../PixelColors.js", import.meta.url), "utf8")
const api = {}
vm.runInNewContext(source, api)
const close = (a, b, eps = 1e-9) => assert.ok(Math.abs(a - b) <= eps, `${a} != ${b}`)
// Objects created inside vm have a different prototype; compare plain copies.
const plain = value => value === null || value === undefined ? value : JSON.parse(JSON.stringify(value))

test("frozen selection maps both edges to the captured output, including fractional scale", () => {
    const screen = {x:-1536, y:180, width:1536, height:864}
    const image = {width:1920, height:1080}
    const crop = (x,y,width,height) => plain(api.frozenRegion({x,y,width,height}, screen, image))
    assert.deepEqual(crop(0,0,1536,864), [0,0,1920,1080])
    assert.deepEqual(crop(1,1,5,5), [1,1,7,7])
    assert.deepEqual(crop(6,6,1530,858), [8,8,1912,1072])
    assert.deepEqual(crop(1534,862,2,2), [1918,1078,2,2])
    for (const bad of [[0,0,1,42], [-1,0,3,3], [1500,855,12,10], [NaN,0,2,2], [0,0,Infinity,3]])
        assert.equal(crop(...bad), null)
})

test("module is pure data: no module syntax, hosts, timers, I/O or dynamic code", () => {
    assert.equal(typeof api.formatColor, "function")
    assert.equal(typeof api.layout, "function")
    const code = source.replace(/\/\/[^\n]*/g, "")
    for (const pattern of [
        /\brequire\s*\(/, /\bimport\s+[\w{*"'`]/, /\bexport\s+(default|const|function|var|let|\{)/,
        /\bprocess\./, /\bchild_process\b/, /\bfetch\s*\(/, /XMLHttpRequest/,
        /\bsetTimeout\s*\(/, /\bsetInterval\s*\(/, /\beval\s*\(/, /new\s+Function\b/,
        /\bwriteFile/, /\bQuickshell\b/, /\bQt\./
    ]) assert.equal(pattern.test(code), false, `forbidden ${pattern}`)
})

test("hex parsing normalises case, shorthand and invalid values", () => {
    assert.equal(api.normalizeHex("#FF0080"), "#ff0080")
    assert.equal(api.normalizeHex(" #AbCdEf "), "#abcdef")
    assert.equal(api.normalizeHex("336699"), "#336699")
    assert.equal(api.normalizeHex("#f08"), "#ff0088")
    for (const bad of ["", "#12", "#12345", "#1234567", "#gggggg", "red", null, undefined, 123, {}])
        assert.equal(api.normalizeHex(bad), "")
    assert.deepEqual(plain(api.hexToRgb("#336699")), {r: 51, g: 102, b: 153})
    assert.equal(api.hexToRgb("#nope"), null)
    assert.equal(api.rgbToHex(255.4, -3, 15.6), "#ff0010")
})

test("RGB, HSL and formatted text match the selected format", () => {
    assert.equal(api.formatColor("#336699", "hex"), "#336699")
    assert.equal(api.formatColor("#336699", "rgb"), "rgb(51, 102, 153)")
    assert.equal(api.formatColor("#336699", "hsl"), "hsl(210, 50%, 40%)")
    assert.equal(api.formatColor("#ff0080", "hsl"), "hsl(330, 100%, 50%)")
    assert.equal(api.formatColor("#ff0080", "rgb"), "rgb(255, 0, 128)")
    assert.equal(api.formatColor("#000000", "hsl"), "hsl(0, 0%, 0%)")
    assert.equal(api.formatColor("#ffffff", "hsl"), "hsl(0, 0%, 100%)")
    assert.equal(api.formatColor("#808080", "hsl"), "hsl(0, 0%, 50%)")
    assert.equal(api.formatColor("#ff0000", "hsl"), "hsl(0, 100%, 50%)")
    assert.equal(api.formatColor("#00ff00", "hsl"), "hsl(120, 100%, 50%)")
    assert.equal(api.formatColor("#0000ff", "hsl"), "hsl(240, 100%, 50%)")
    assert.equal(api.formatColor("nope", "hex"), "")
    // Unknown formats fall back to hex.
    assert.equal(api.normalizeFormat(" RGB "), "rgb")
    assert.equal(api.normalizeFormat("cmyk"), "hex")
    assert.equal(api.formatColor("#abcdef", "cmyk"), "#abcdef")
    assert.equal(api.formatColor("#abcdef", null), "#abcdef")
    const info = api.colorInfo("#336699", "hsl")
    assert.equal(info.hex, "#336699")
    assert.equal(info.format, "hsl")
    assert.equal(info.text, "hsl(210, 50%, 40%)")
    assert.deepEqual(plain(info.rgb), {r: 51, g: 102, b: 153})
    assert.equal(api.colorInfo("bad", "hex"), null)
})

test("HSL round trip stays within one 8-bit step across the gamut", () => {
    const samples = ["#336699", "#ff0080", "#00ff00", "#0000ff", "#808080", "#ffffff", "#000000",
        "#123456", "#fedcba", "#7f7f00", "#00ffff", "#ff00ff", "#a1b2c3", "#010203", "#fefdfc"]
    for (let i = 0; i < samples.length; i++) {
        const rgb = api.hexToRgb(samples[i])
        const hsl = api.rgbToHsl(rgb.r, rgb.g, rgb.b)
        const back = api.hslToRgb(hsl.h, hsl.s, hsl.l)
        const expected = api.hexToRgb(samples[i])
        assert.ok(Math.abs(back.r - expected.r) <= 1)
        assert.ok(Math.abs(back.g - expected.g) <= 1)
        assert.ok(Math.abs(back.b - expected.b) <= 1)
    }
    assert.deepEqual(plain(api.hslToRgb(210, 50, 40)), {r: 51, g: 102, b: 153})
    assert.deepEqual(plain(api.hslToRgb(330, 100, 50)), {r: 255, g: 0, b: 128})
    assert.deepEqual(plain(api.hslToRgb(0, 0, 50)), {r: 128, g: 128, b: 128})
    assert.deepEqual(plain(api.hslToRgb(-30, 100, 50)), {r: 255, g: 0, b: 128})
    assert.deepEqual(plain(api.hslToRgb(720, 100, 50)), {r: 255, g: 0, b: 0})
})

test("history cleans, normalises, deduplicates and caps at twelve", () => {
    assert.deepEqual(plain(api.cleanHistory(["#FF0000", "bad", "#00ff00", "#ff0000", null, "#123456"])),
        ["#ff0000", "#00ff00", "#123456"])
    const many = Array.from({length: 20}, (_, i) => "#" + (i + 1).toString(16).padStart(6, "0"))
    const clean = plain(api.cleanHistory(many))
    assert.equal(clean.length, 12)
    assert.equal(clean[0], "#000001")
    assert.equal(clean[11], "#00000c")
    assert.equal(api.previousColor(many), "#000001")
    assert.equal(api.previousColor(["bad", "#ABCDEF"]), "#abcdef")
    assert.equal(api.previousColor([]), "")
    assert.equal(api.previousColor(null), "")
    assert.deepEqual(plain(api.cleanHistory(null)), [])
})

test("RGBA helpers and high-DPI getImageData mapping keep exact pixel colours", () => {
    assert.deepEqual(plain(api.pixelFromRgba([1, 2, 3, 4, 5], 0)), {r: 1, g: 2, b: 3, a: 4})
    assert.equal(api.hexFromRgba([0x33, 0x66, 0x99, 255], 0), "#336699")
    assert.equal(api.pixelFromRgba([1, 2, 3], 0), null)
    assert.equal(api.hexFromRgba(null, 0), "")
    assert.equal(api.hexFromRgba([1, 2, 3, 4], -4), "")

    assert.equal(api.sampleOffset(0, 0, 15, 15, 15, 15), 0)
    assert.equal(api.sampleOffset(1, 0, 15, 15, 15, 15), 4)
    assert.equal(api.sampleOffset(2, 3, 15, 15, 15, 15), (3 * 15 + 2) * 4)

    // Reproduce what a 1:1 ROI blit looks like when the canvas buffer is
    // larger than its logical rectangle (fractional/high-DPI scaling).
    const sw = 15, sh = 11
    for (const [dw, dh] of [[15, 11], [18, 14], [23, 17], [30, 22], [19, 13]]) {
        const data = new Uint8ClampedArray(dw * dh * 4)
        for (let y = 0; y < dh; y++) {
            for (let x = 0; x < dw; x++) {
                const sx = Math.floor((x + 0.5) * sw / dw)
                const sy = Math.floor((y + 0.5) * sh / dh)
                const i = (y * dw + x) * 4
                data[i] = (sx * 17 + sy * 3) & 255
                data[i + 1] = (sx * 5 + sy * 29) & 255
                data[i + 2] = (sx * 11 + sy * 7) & 255
                data[i + 3] = 255
            }
        }
        const seen = new Set()
        for (let sy = 0; sy < sh; sy++) {
            for (let sx = 0; sx < sw; sx++) {
                const off = api.sampleOffset(sx, sy, sw, sh, dw, dh)
                assert.equal(off % 4, 0)
                assert.ok(off >= 0 && off + 3 < data.length)
                assert.equal(seen.has(off), false, `duplicate offset at scale ${dw}/${sw}`)
                seen.add(off)
                const hex = api.hexFromImageData(data, sx, sy, sw, sh, dw, dh)
                assert.equal(hex, api.rgbToHex((sx * 17 + sy * 3) & 255, (sx * 5 + sy * 29) & 255, (sx * 11 + sy * 7) & 255))
            }
        }
    }
})

test("fitTransform preserves aspect ratio, padding, border and fractional scale", () => {
    const exact = api.fitTransform(1280, 720, 1920, 1080, 0, 0)
    assert.equal(exact.valid, true)
    close(exact.x, 0); close(exact.y, 0); close(exact.w, 1280); close(exact.h, 720)
    close(exact.scale, 2 / 3)

    const padded = api.fitTransform(1000, 600, 1920, 1080, 12, 2)
    close(padded.pad, 12); close(padded.border, 2); close(padded.innerX, 14); close(padded.innerY, 14)
    close(padded.innerW, 972); close(padded.innerH, 572)
    close(padded.scale, 972 / 1920)
    close(padded.w, 972); close(padded.h, 1080 * 972 / 1920)
    close(padded.x, 14); close(padded.y, 14 + (572 - padded.h) / 2)
    close(padded.w / padded.h, 1920 / 1080, 1e-9)
    assert.ok(padded.x >= 14 - 1e-9 && padded.y >= 14 - 1e-9)
    assert.ok(padded.x + padded.w <= 1000 - 14 + 1e-9)
    assert.ok(padded.y + padded.h <= 600 - 14 + 1e-9)

    // A small image is upscaled uniformly and stays centred.
    const tiny = api.fitTransform(500, 400, 25, 10, 8, 1)
    close(tiny.innerW, 482); close(tiny.innerH, 382)
    close(tiny.scale, 482 / 25)
    close(tiny.x, 9); close(tiny.y, 9 + (382 - tiny.h) / 2)
    assert.ok(tiny.scale > 1)

    // Extreme padding shrinks instead of producing a negative image box.
    const squeezed = api.fitTransform(10, 10, 100, 100, 50, 50)
    assert.equal(squeezed.valid, true)
    assert.ok(squeezed.pad >= 0 && squeezed.border >= 0)
    assert.ok(squeezed.pad + squeezed.border <= 4)
    assert.ok(squeezed.innerW >= 1 && squeezed.innerH >= 1)
    assert.ok(squeezed.w > 0 && squeezed.h > 0)
    assert.ok(squeezed.x >= 0 && squeezed.y >= 0)
    assert.ok(squeezed.x + squeezed.w <= 10 + 1e-9 && squeezed.y + squeezed.h <= 10 + 1e-9)

    for (const bad of [api.fitTransform(0, 100, 10, 10), api.fitTransform(100, 0, 10, 10),
        api.fitTransform(100, 100, 0, 10), api.fitTransform(100, 100, 10, 0),
        api.fitTransform(NaN, 100, 10, 10), api.fitTransform(100, 100, 10.4, -5)]) {
        assert.equal(bad.valid, false)
        assert.equal(bad.w, 0); assert.equal(bad.h, 0); assert.equal(bad.scale, 0)
    }
})

test("pixel mapping is exact at fractional scale, borders and right/bottom edges", () => {
    const view = api.fitTransform(1000, 600, 1920, 1080, 12, 2)
    assert.equal(api.pixelAt(view.x - 1e-6, view.y, view), null)
    assert.equal(api.pixelAt(view.x, view.y - 1e-6, view), null)
    assert.equal(api.pixelAt(view.x + view.w, view.y, view), null)
    assert.equal(api.pixelAt(view.x, view.y + view.h, view), null)
    assert.equal(api.pixelAt(NaN, view.y, view), null)
    assert.deepEqual(plain(api.pixelAt(view.x, view.y, view)), {x: 0, y: 0})
    assert.deepEqual(plain(api.pixelAt(view.x + view.w - 1e-7, view.y + view.h - 1e-7, view)),
        {x: 1919, y: 1079})
    assert.deepEqual(plain(api.pixelAt(view.x + view.w / 2, view.y + view.h / 2, view)), {x: 960, y: 540})

    // Every pixel centre of a small screenshot maps back to the same index
    // under downscale, upscale and fractional scales.
    for (const [w, h, pad, border] of [[311, 197, 3, 1], [640, 480, 7, 2], [95, 61, 1, 1], [1000, 600, 12, 2]]) {
        const v = api.fitTransform(w, h, 37, 23, pad, border)
        for (let y = 0; y < 23; y++) {
            for (let x = 0; x < 37; x++) {
                const c = api.pixelCenter(v, x, y)
                assert.ok(c.x > v.x && c.x < v.x + v.w && c.y > v.y && c.y < v.y + v.h)
                const back = plain(api.pixelAt(c.x, c.y, v))
                assert.deepEqual(back, {x, y})
                const r = api.pixelRect(v, x, y)
                close(r.w, v.w / 37); close(r.h, v.h / 23)
                close(r.x + r.w / 2, c.x); close(r.y + r.h / 2, c.y)
                assert.deepEqual(plain(api.pixelAt(r.x + r.w / 2, r.y + r.h / 2, v)), {x, y})
                assert.ok(r.x >= v.x - 1e-9 && r.y >= v.y - 1e-9)
                assert.ok(r.x + r.w <= v.x + v.w + 1e-9)
                assert.ok(r.y + r.h <= v.y + v.h + 1e-9)
            }
        }
    }
    assert.equal(api.pixelRect(api.fitTransform(0, 100, 10, 10), 0, 0), null)
    assert.deepEqual(plain(api.pixelCenter({x: 0, y: 0, w: 0, h: 0, natW: 0, natH: 0}, 3, 4)), {x: 0, y: 0})
})

test("arrow navigation clamps to the screenshot and Shift moves ten pixels", () => {
    assert.deepEqual(plain(api.movePixel(10, 10, 1, 0, 100, 80, false)), {x: 11, y: 10})
    assert.deepEqual(plain(api.movePixel(10, 10, -1, 1, 100, 80, false)), {x: 9, y: 11})
    assert.deepEqual(plain(api.movePixel(10, 10, 1, 0, 100, 80, true)), {x: 20, y: 10})
    assert.deepEqual(plain(api.movePixel(3, 75, -1, 1, 100, 80, true)), {x: 0, y: 79})
    assert.deepEqual(plain(api.movePixel(97, 2, 1, -1, 100, 80, true)), {x: 99, y: 0})
    assert.deepEqual(plain(api.movePixel(50, 50, 0, 0, 100, 80, true)), {x: 50, y: 50})
    assert.deepEqual(plain(api.movePixel(5, 5, 1, 1, 0, 80, false)), {x: 0, y: 0})
    assert.equal(api.NAV_FAST, 10)
})

test("loupe ROI clips at borders without moving the centre cell", () => {
    const mid = api.loupeRoi(50, 40, 100, 100, 15)
    assert.deepEqual({x: mid.x, y: mid.y, w: mid.w, h: mid.h, col: mid.col, row: mid.row, half: mid.half},
        {x: 43, y: 33, w: 15, h: 15, col: 0, row: 0, half: 7})
    const topLeft = api.loupeRoi(0, 0, 100, 100, 15)
    assert.deepEqual([topLeft.x, topLeft.y, topLeft.w, topLeft.h, topLeft.col, topLeft.row], [0, 0, 8, 8, 7, 7])
    const bottomRight = api.loupeRoi(99, 99, 100, 100, 15)
    assert.deepEqual([bottomRight.x, bottomRight.y, bottomRight.w, bottomRight.h, bottomRight.col, bottomRight.row],
        [92, 92, 8, 8, 0, 0])
    const topRight = api.loupeRoi(99, 0, 100, 100, 15)
    assert.deepEqual([topRight.x, topRight.y, topRight.w, topRight.h, topRight.col, topRight.row], [92, 0, 8, 8, 0, 7])
    const small = api.loupeRoi(2, 1, 5, 3, 15)
    assert.deepEqual([small.x, small.y, small.w, small.h, small.col, small.row], [0, 0, 5, 3, 5, 6])
    assert.equal(small.col + 2, small.half)
    assert.equal(small.row + 1, small.half)
    const even = api.loupeRoi(10, 10, 100, 100, 14)
    assert.equal(even.grid, 15)
    assert.equal(even.half, 7)
    const odd = api.loupeRoi(10, 10, 100, 100, 2)
    assert.equal(odd.grid, 15)
    assert.equal(api.loupeRoi(10, 10, 0, 100, 15).valid, false)
    const clamped = api.loupeRoi(-10, 999, 100, 100, 15)
    assert.equal(clamped.col + 0, clamped.half)
    assert.equal(clamped.y + clamped.h - 1, 99)

    for (let y = 0; y < 7; y++) {
        for (let x = 0; x < 9; x++) {
            const roi = api.loupeRoi(x, y, 9, 7, 15)
            const cellX = roi.col + (x - roi.x)
            const cellY = roi.row + (y - roi.y)
            assert.equal(cellX, roi.half)
            assert.equal(cellY, roi.half)
            assert.ok(roi.x <= x && x < roi.x + roi.w)
            assert.ok(roi.y <= y && y < roi.y + roi.h)
            for (let sy = roi.y; sy < roi.y + roi.h; sy++) {
                for (let sx = roi.x; sx < roi.x + roi.w; sx++) {
                    const cx = roi.col + sx - roi.x
                    const cy = roi.row + sy - roi.y
                    assert.ok(cx >= 0 && cx < roi.grid && cy >= 0 && cy < roi.grid)
                    assert.ok(Math.abs(sx - x) <= roi.half && Math.abs(sy - y) <= roi.half)
                }
            }
        }
    }
})

test("loupe placement flips and clamps inside bounds, including small screens", () => {
    const bounds = {x: 0, y: 0, w: 800, h: 600}
    assert.deepEqual(plain(api.loupePosition(400, 300, 200, 160, bounds, 24, 24)), {x: 424, y: 324})
    assert.deepEqual(plain(api.loupePosition(700, 300, 200, 160, bounds, 24, 24)), {x: 476, y: 324})
    assert.deepEqual(plain(api.loupePosition(400, 560, 200, 160, bounds, 24, 24)), {x: 424, y: 376})
    assert.deepEqual(plain(api.loupePosition(790, 590, 200, 160, bounds, 24, 24)), {x: 566, y: 406})
    assert.deepEqual(plain(api.loupePosition(-50, -50, 200, 160, bounds, 24, 24)), {x: 0, y: 0})
    const inner = api.loupePosition(120, 80, 80, 60, {x: 100, y: 50, w: 200, h: 150}, 12, 12)
    assert.ok(inner.x >= 100 && inner.x + 80 <= 300)
    assert.ok(inner.y >= 50 && inner.y + 60 <= 200)
    assert.deepEqual(plain(api.loupePosition(10, 20, 200, 160, {x: 10, y: 20, w: 100, h: 100}, 24, 24)),
        {x: 10, y: 20})
    assert.deepEqual(plain(api.loupePosition(100.4, 100.6, 150, 120, bounds, 10, 10)), {x: 110, y: 111})
    const withWidth = api.loupePosition(700, 300, 200, 160, {x: 0, y: 0, width: 800, height: 600}, 24, 24)
    assert.deepEqual(plain(withWidth), {x: 476, y: 324})
    // Negative offsets behave like zero offset, never pushing out of bounds.
    const neg = api.loupePosition(790, 590, 200, 160, bounds, -30, -30)
    assert.ok(neg.x >= 0 && neg.x + 200 <= 800 && neg.y >= 0 && neg.y + 160 <= 600)
})

test("history swatches shrink to fit the available row", () => {
    assert.equal(api.swatchSize(600, 0, 24, 4, 10), 0)
    assert.equal(api.swatchSize(600, 12, 24, 4, 10), 24)
    assert.equal(api.swatchSize(300, 12, 24, 4, 10), 21)
    assert.equal(api.swatchSize(100, 12, 24, 4, 10), 10)
    assert.equal(api.swatchSize(100, 12, 8, 4, 10), 8)
    assert.equal(api.swatchSize(-50, 3, 24, 4, 10), 10)
    assert.equal(api.swatchSize(NaN, 3, 24, 4, 10), 10)
    assert.equal(api.swatchSize(10, 2, 24, 0, 0), 5)
})

test("layout respects chrome, image padding, borders and small monitors", () => {
    const cases = [
        [1920, 1080, 1920, 1080, false],
        [2560, 1440, 3840, 2160, false],
        [3840, 2160, 1920, 1080, false],
        [1366, 768, 1920, 1080, false],
        [1280, 720, 1920, 1080, false],
        [1024, 600, 1920, 1080, false],
        [800, 600, 3840, 2160, false],
        [640, 480, 1920, 1080, true],
        [640, 480, 37, 23, true]
    ]
    for (const [w, h, nw, nh, compact] of cases) {
        const f = api.layout(w, h, nw, nh)
        assert.equal(f.width, w)
        assert.equal(f.height, h)
        assert.ok(f.u >= 0.35 && f.u <= 1.35)
        assert.equal(f.compact, compact, `${w}x${h}`)
        for (const key of ["x", "y", "w", "h"]) assert.ok(Number.isFinite(f.stage[key]))
        assert.ok(f.stage.x >= 0 && f.stage.y >= 0)
        assert.ok(f.stage.w > 0 && f.stage.h > 0)
        close(f.stage.y, f.margin + f.headerH + f.gap)
        close(f.footerH, f.footerPad * 2 + f.rowH + f.footerGap + f.historyH)
        close(f.height - f.margin - f.footerH, f.stage.y + f.stage.h + f.gap)
        assert.ok(f.stage.y + f.stage.h >= f.margin + f.headerH)
        // Strictly ordered bands: header, gap, stage, gap, footer.
        const headerBottom = f.margin + f.headerH
        const footerTop = f.height - f.margin - f.footerH
        assert.ok(headerBottom <= f.stage.y + 1e-9)
        assert.ok(f.stage.y + f.stage.h <= footerTop + 1e-9)
        assert.ok(footerTop + f.footerH <= f.height + 1e-9)

        const v = f.view
        assert.equal(v.valid, true, `${w}x${h}`)
        const inset = f.pad + f.border
        assert.ok(inset >= 0)
        close(v.x, f.stage.x + inset + (f.stage.w - 2 * inset - v.w) / 2, 1e-7)
        close(v.y, f.stage.y + inset + (f.stage.h - 2 * inset - v.h) / 2, 1e-7)
        assert.ok(v.x >= f.stage.x - 1e-9 && v.y >= f.stage.y - 1e-9)
        assert.ok(v.x + v.w <= f.stage.x + f.stage.w + 1e-9)
        assert.ok(v.y + v.h <= f.stage.y + f.stage.h + 1e-9)
        assert.ok(v.x >= f.stage.x + inset - 1e-9)
        assert.ok(v.y >= f.stage.y + inset - 1e-9)
        assert.ok(v.x + v.w <= f.stage.x + f.stage.w - inset + 1e-9)
        assert.ok(v.y + v.h <= f.stage.y + f.stage.h - inset + 1e-9)
        close(v.w / v.h, nw / nh, 1e-9)
        close(v.scale, v.w / nw, 1e-12)
        close(v.scale, v.h / nh, 1e-12)

        // Corners and centre of the fitted image map to the real pixel grid.
        assert.deepEqual(plain(api.pixelAt(v.x + 1e-7, v.y + 1e-7, v)), {x: 0, y: 0})
        assert.deepEqual(plain(api.pixelAt(v.x + v.w - 1e-7, v.y + v.h - 1e-7, v)),
            {x: nw - 1, y: nh - 1})
        const centre = api.pixelCenter(v, Math.floor(nw / 2), Math.floor(nh / 2))
        assert.deepEqual(plain(api.pixelAt(centre.x, centre.y, v)),
            {x: Math.floor(nw / 2), y: Math.floor(nh / 2)})

        const lg = f.loupe
        assert.ok(Number.isInteger(lg.cell) && lg.cell >= 4)
        assert.equal(lg.pixels, lg.grid * lg.cell)
        assert.equal(lg.w, lg.pixels + lg.pad * 2)
        assert.equal(lg.h, lg.pixels + lg.pad * 2 + lg.gap + lg.infoH)
        assert.ok(lg.w <= f.stage.w + 1e-9, `loupe width at ${w}x${h}`)
        assert.ok(lg.h <= f.stage.h + 1e-9, `loupe height at ${w}x${h}`)
        const lp = api.loupePosition(v.x + v.w / 2, v.y + v.h / 2, lg.w, lg.h, f.stage, lg.offset, lg.offset)
        assert.ok(lp.x >= f.stage.x && lp.x + lg.w <= f.stage.x + f.stage.w + 1e-6)
        assert.ok(lp.y >= f.stage.y && lp.y + lg.h <= f.stage.y + f.stage.h + 1e-6)
    }
})

test("fractional viewports and very small windows keep a valid usable stage", () => {
    const fractional = api.layout(1366.5, 768.25, 1920, 1080)
    assert.equal(fractional.width, 1366.5)
    assert.equal(fractional.height, 768.25)
    assert.equal(fractional.view.valid, true)
    assert.ok(fractional.stage.w > 0 && fractional.stage.h > 0)
    const v = fractional.view
    for (const [x, y] of [[0, 0], [1, 1], [960, 540], [1919, 1079], [17, 811], [1400, 333], [959, 1078]]) {
        const c = api.pixelCenter(v, x, y)
        assert.deepEqual(plain(api.pixelAt(c.x, c.y, v)), {x, y})
    }
    assert.equal(api.pixelAt(v.x, v.y + v.h - 1e-6, v).y, 1079)

    for (const [w, h, nw, nh] of [[320, 180, 1920, 1080], [240, 135, 800, 600], [200, 120, 64, 48], [400, 300, 1920, 1080]]) {
        const f = api.layout(w, h, nw, nh)
        assert.ok(f.u >= 0.35 && f.u <= 1.35)
        assert.ok(f.stage.w > 0 && f.stage.h > 0, `${w}x${h} stage ${f.stage.w}x${f.stage.h}`)
        assert.ok(f.stage.x >= 0 && f.stage.y >= 0)
        assert.ok(f.stage.y + f.stage.h <= h - f.margin - f.footerH + 1e-9)
        assert.equal(f.view.valid, true)
        assert.ok(f.view.x >= f.stage.x - 1e-9 && f.view.x + f.view.w <= f.stage.x + f.stage.w + 1e-9)
        assert.ok(f.view.y >= f.stage.y - 1e-9 && f.view.y + f.view.h <= f.stage.y + f.stage.h + 1e-9)
        const c = api.pixelCenter(f.view, 0, 0)
        assert.ok(api.pixelAt(c.x, c.y, f.view) !== null)
        const lg = f.loupe
        assert.ok(lg.pixels >= 0 && lg.w > 0 && lg.h > 0)
    }
    // Invalid natural size still produces finite chrome geometry and an invalid view.
    const noImage = api.layout(1280, 720, 0, 0)
    assert.equal(noImage.view.valid, false)
    assert.equal(noImage.view.w, 0)
    assert.ok(noImage.stage.w > 0 && noImage.stage.h > 0)
})
