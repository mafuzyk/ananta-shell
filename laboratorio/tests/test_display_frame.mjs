// Run from laboratorio with:
//   env -i HOME=/nonexistent PATH=/usr/bin:/bin LC_ALL=C.UTF-8 MAFU_NESTED=1 \
//     node --jitless --max-old-space-size=48 --test tests/test_display_frame.mjs
// Pure rules and vector geometry: no Qt, display, session, user data, network or IPC.
import test from "node:test"
import assert from "node:assert/strict"
import {readFileSync} from "node:fs"
import {runInNewContext} from "node:vm"

const rulesSource = readFileSync(new URL("../DisplayFrameRules.js", import.meta.url), "utf8")
const qmlSource = readFileSync(new URL("../DisplayFrame.qml", import.meta.url), "utf8")
const rules = {}
runInNewContext(rulesSource, rules, {filename: "DisplayFrameRules.js"})

const plain = value => JSON.parse(JSON.stringify(value))
const near = (actual, expected, epsilon = 1e-6) => {
    assert.ok(Math.abs(actual - expected) <= epsilon, `${actual} != ${expected}`)
}

const profile = (setup = {}, extra = {}) => Object.assign({
    setup,
    barEdge: "top",
    barVisible: true,
    barExtent: 64,
    barHeight: 42,
    barMargin: 11,
    barStyle: "islands",
    reserveSpace: true
}, extra)

const host = (setup = {}, extra = {}) => Object.assign({
    profile: profile(setup),
    guard: {locked: false, secure: false},
    output: {name: "DP-1", width: 1000, height: 600}
}, extra)

const theme = {colors: {surface: "#15161a", primary: "#c1c1ff"}, accent: "#7aa2f7", base: "#404178"}

const evaluate = (setup = {}, overrides = {}, profileExtra = {}, hostExtra = {}) => rules.evaluate(Object.assign({
    host: host(setup, Object.assign({profile: profile(setup, profileExtra)}, hostExtra)),
    theme,
    output: {name: "DP-1", width: 1000, height: 600},
    fullscreen: false,
    overview: false,
    width: 1000,
    height: 600
}, overrides))

// Minimal SVG path reader for the M/L/A/Z subset produced by DisplayFrameRules.js.
const tokenPattern = /[MLAZ]|-?\d+(?:\.\d+)?/g
function arcPoints(x1, y1, x2, y2, r, large, sweep) {
    if (x1 === x2 && y1 === y2) return []
    if (!(r > 0)) return [[x2, y2]]
    const dx = (x1 - x2) / 2
    const dy = (y1 - y2) / 2
    let rx = r, ry = r
    const lambda = dx * dx / (rx * rx) + dy * dy / (ry * ry)
    if (lambda > 1) {
        const scale = Math.sqrt(lambda)
        rx *= scale
        ry *= scale
    }
    const numerator = rx * rx * ry * ry - rx * rx * dy * dy - ry * ry * dx * dx
    const denominator = rx * rx * dy * dy + ry * ry * dx * dx
    const coefficient = (large === sweep ? -1 : 1) * Math.sqrt(Math.max(0, numerator / denominator))
    const cxp = coefficient * (rx * dy / ry)
    const cyp = coefficient * (-ry * dx / rx)
    const cx = cxp + (x1 + x2) / 2
    const cy = cyp + (y1 + y2) / 2
    const ux = (dx - cxp) / rx
    const uy = (dy - cyp) / ry
    const vx = (-dx - cxp) / rx
    const vy = (-dy - cyp) / ry
    const start = Math.atan2(uy, ux)
    let delta = Math.atan2(vy, vx) - start
    if (!sweep && delta > 0) delta -= Math.PI * 2
    else if (sweep && delta < 0) delta += Math.PI * 2
    const points = []
    const steps = 256
    for (let i = 1; i <= steps; ++i) {
        const angle = start + delta * i / steps
        points.push([cx + rx * Math.cos(angle), cy + ry * Math.sin(angle)])
    }
    points[points.length - 1] = [x2, y2]
    return points
}

function parsePath(path) {
    assert.equal(typeof path, "string")
    assert.equal(/NaN|Infinity|undefined/.test(path), false, path)
    const tokens = path.match(tokenPattern) || []
    let index = 0
    let x = 0, y = 0
    const subpaths = []
    let current = null
    const next = () => Number(tokens[index++])
    while (index < tokens.length) {
        const command = tokens[index++]
        if (command === "M") {
            x = next()
            y = next()
            current = {points: [[x, y]]}
            subpaths.push(current)
        } else if (command === "L") {
            assert.ok(current, "line before move")
            x = next()
            y = next()
            current.points.push([x, y])
        } else if (command === "A") {
            assert.ok(current, "arc before move")
            const radius = next()
            next()
            next()
            const large = next()
            const sweep = next()
            assert.ok(radius > 0, "zero radius arc")
            assert.ok(large === 0 || large === 1)
            assert.ok(sweep === 0 || sweep === 1)
            const x2 = next()
            const y2 = next()
            for (const point of arcPoints(x, y, x2, y2, radius, large, sweep)) current.points.push(point)
            x = x2
            y = y2
        } else if (command === "Z") {
            assert.ok(current, "close before move")
            x = current.points[0][0]
            y = current.points[0][1]
        } else {
            assert.fail(`unexpected path command ${command}`)
        }
    }
    assert.equal(index, tokens.length)
    return subpaths
}

function inside(subpaths, px, py, rule = "evenodd") {
    let crossings = 0
    let winding = 0
    for (const subpath of subpaths) {
        const points = subpath.points
        for (let i = 0; i < points.length; ++i) {
            const a = points[i]
            const b = points[(i + 1) % points.length]
            if ((a[1] > py) !== (b[1] > py)) {
                const x = a[0] + (py - a[1]) * (b[0] - a[0]) / (b[1] - a[1])
                if (x > px) {
                    crossings++
                    winding += b[1] > a[1] ? 1 : -1
                }
            }
        }
    }
    return rule === "evenodd" ? crossings % 2 !== 0 : winding !== 0
}

function pathBounds(subpaths) {
    const bounds = {minX: Infinity, minY: Infinity, maxX: -Infinity, maxY: -Infinity}
    for (const subpath of subpaths) {
        for (const point of subpath.points) {
            assert.ok(Number.isFinite(point[0]) && Number.isFinite(point[1]), "non-finite point")
            bounds.minX = Math.min(bounds.minX, point[0])
            bounds.minY = Math.min(bounds.minY, point[1])
            bounds.maxX = Math.max(bounds.maxX, point[0])
            bounds.maxY = Math.max(bounds.maxY, point[1])
        }
    }
    return bounds
}

function withinScreen(subpaths, width, height, epsilon = 1e-4) {
    const bounds = pathBounds(subpaths)
    assert.ok(bounds.minX >= -epsilon && bounds.minY >= -epsilon,
        `negative bounds ${JSON.stringify(bounds)}`)
    assert.ok(bounds.maxX <= width + epsilon && bounds.maxY <= height + epsilon,
        `overflow bounds ${JSON.stringify(bounds)} for ${width}x${height}`)
}

function area(subpaths) {
    let total = 0
    for (const subpath of subpaths) {
        const points = subpath.points
        let sum = 0
        for (let i = 0; i < points.length; ++i) {
            const a = points[i]
            const b = points[(i + 1) % points.length]
            sum += a[0] * b[1] - b[0] * a[1]
        }
        total += Math.abs(sum) / 2
    }
    return total
}

function filled(model, x, y) {
    const layer = model.frame
    const subpaths = parsePath(layer.path)
    return inside(subpaths, x, y, layer.fillRule === "evenodd" ? "evenodd" : "nonzero")
}

test("Qt 6 pure JS and declarative QML compatibility guards", () => {
    for (const name of ["defaults", "settings", "outputAllowed", "isLocked", "panelState",
        "paletteOf", "resolveColor", "cornerPath", "frameGeometry", "evaluate"]) {
        assert.equal(typeof rules[name], "function", name)
    }
    assert.equal(/^\s*\.pragma\b/m.test(rulesSource), false)
    assert.equal(/^\s*(?:export|import)\b/m.test(rulesSource), false)
    assert.equal(/\beval\s*\(/.test(rulesSource), false)
    assert.equal(/\bFunction\b/.test(rulesSource), false)
    assert.equal(/XMLHttpRequest|WebSocket|require\s*\(/.test(rulesSource), false)
    assert.equal(/\.\.\./.test(rulesSource), false)
    assert.equal(/\b(setTimeout|setInterval|Date|Math\.random)\b/.test(rulesSource), false)
    assert.equal(/\b(Process|IpcHandler|exec|execDetached|readFile|writeFile)\b/.test(rulesSource), false)

    assert.match(qmlSource, /^pragma ComponentBehavior: Bound$/m)
    assert.match(qmlSource, /required property var host\b/)
    assert.match(qmlSource, /required property var theme\b/)
    assert.match(qmlSource, /property var output:\s*host\.output\b/)
    assert.match(qmlSource, /property bool fullscreen:\s*false\b/)
    assert.match(qmlSource, /property bool overview:\s*false\b/)
    assert.match(qmlSource, /width:\s*parent\s*\?\s*parent\.width\s*:\s*0\b/)
    assert.match(qmlSource, /height:\s*parent\s*\?\s*parent\.height\s*:\s*0\b/)
    assert.match(qmlSource, /import QtQuick\b/)
    assert.match(qmlSource, /import QtQuick\.Shapes\b/)
    assert.match(qmlSource, /import "DisplayFrameRules\.js" as Rules\b/)
    assert.match(qmlSource, /preferredRendererType:\s*Shape\.CurveRenderer\b/)
    assert.match(qmlSource, /antialiasing:\s*true\b/)
    assert.match(qmlSource, /fillRule:\s*ShapePath\.WindingFill\b/)
    assert.match(qmlSource, /ShapePath\.OddEvenFill/)
    assert.match(qmlSource, /PathSvg\s*\{\s*path:/)
    assert.match(qmlSource, /fillColor:\s*root\.display\.color\b/)
    assert.equal(qmlSource.split("\n").filter(line => /^\s*import\s/.test(line)).length, 3)

    assert.equal(/\.\.\./.test(qmlSource), false)
    for (const forbidden of [
        /\bPanelWindow\b/, /\bMouseArea\b/, /\bTapHandler\b/, /\bHoverHandler\b/,
        /\bDragHandler\b/, /\bWheelHandler\b/, /\bKeys\./, /\bShortcut\b/,
        /\bTimer\b/, /\bProcess\b/, /\bIpcHandler\b/, /\bimport\s+Quickshell\b/,
        /\bRectangle\b/, /\bMultiEffect\b/, /\bImage\b/, /\blayer\.enabled\b/,
        /\bexec\s*\(/, /XMLHttpRequest|WebSocket|require\s*\(/, /\bQt\.createQmlObject\b/,
        /strokeWidth:\s*[1-9]/
    ]) assert.equal(forbidden.test(qmlSource), false, String(forbidden))
})

test("Defaults, ranges, booleans, enums and custom colors", () => {
    const defaults = {
        screenCornersEnabled: false, screenCornerRadius: 24, screenCornersOverFullscreen: false,
        frameEnabled: false, frameThickness: 6, frameRounding: 24, frameMode: "all",
        frameColorMode: "surface", frameCustomColor: "#202125", frameOpacity: 100,
        frameShowOnOverview: true, frameConnected: false
    }
    assert.deepEqual(plain(rules.defaults()), defaults)
    assert.deepEqual(plain(rules.settings(undefined)), defaults)
    assert.deepEqual(plain(rules.settings(null)), defaults)
    assert.deepEqual(plain(rules.settings({})), defaults)

    const custom = rules.settings({
        screenCornersEnabled: true, screenCornerRadius: 300, screenCornersOverFullscreen: true,
        frameEnabled: true, frameThickness: 0, frameRounding: 999, frameMode: "panel",
        frameColorMode: "custom", frameCustomColor: " #ABC ", frameOpacity: -4,
        frameShowOnOverview: false, frameConnected: true
    })
    assert.equal(custom.screenCornersEnabled, true)
    assert.equal(custom.screenCornerRadius, 128)
    assert.equal(custom.screenCornersOverFullscreen, true)
    assert.equal(custom.frameEnabled, true)
    assert.equal(custom.frameThickness, 1)
    assert.equal(custom.frameRounding, 128)
    assert.equal(custom.frameMode, "panel")
    assert.equal(custom.frameColorMode, "custom")
    assert.equal(custom.frameCustomColor, "#aabbcc")
    assert.equal(custom.frameOpacity, 0)
    assert.equal(custom.frameShowOnOverview, false)
    assert.equal(custom.frameConnected, true)

    const low = rules.settings({
        screenCornerRadius: -30, frameThickness: -10, frameRounding: -1, frameOpacity: 250
    })
    assert.equal(low.screenCornerRadius, 0)
    assert.equal(low.frameThickness, 1)
    assert.equal(low.frameRounding, 0)
    assert.equal(low.frameOpacity, 100)

    const garbage = rules.settings({
        screenCornerRadius: "oops", frameThickness: Infinity, frameRounding: NaN, frameOpacity: "",
        frameMode: "diagonal", frameColorMode: "neon", frameCustomColor: "red"
    })
    assert.equal(garbage.screenCornerRadius, 24)
    assert.equal(garbage.frameThickness, 6)
    assert.equal(garbage.frameRounding, 24)
    assert.equal(garbage.frameOpacity, 100)
    assert.equal(garbage.frameMode, "all")
    assert.equal(garbage.frameColorMode, "surface")
    assert.equal(garbage.frameCustomColor, "#202125")

    for (const bad of ["#12", "#12345", "#1234567", "#gggggg", "rgb(1,2,3)", "#+12345"]) {
        assert.equal(rules.settings({frameCustomColor: bad}).frameCustomColor, "#202125", bad)
    }
    assert.equal(rules.settings({frameCustomColor: "#ff112233"}).frameCustomColor, "#112233")
    assert.equal(rules.settings({frameCustomColor: "#ABCDEF"}).frameCustomColor, "#abcdef")

    const strings = rules.settings({
        screenCornerRadius: "12", frameThickness: "7", frameRounding: "8", frameOpacity: "55",
        frameMode: "SIDES", frameColorMode: "BLACK"
    })
    assert.equal(strings.screenCornerRadius, 12)
    assert.equal(strings.frameThickness, 7)
    assert.equal(strings.frameRounding, 8)
    assert.equal(strings.frameOpacity, 55)
    assert.equal(strings.frameMode, "sides")
    assert.equal(strings.frameColorMode, "black")

    const zero = rules.settings({
        screenCornerRadius: false, frameThickness: false, frameRounding: false, frameOpacity: false,
        screenCornersEnabled: 0, frameEnabled: ""
    })
    assert.equal(zero.screenCornerRadius, 0)
    assert.equal(zero.frameThickness, 1)
    assert.equal(zero.frameRounding, 0)
    assert.equal(zero.frameOpacity, 0)
    assert.equal(zero.screenCornersEnabled, false)
    assert.equal(zero.frameEnabled, false)
})

test("Per-output filter uses onDisplay('frameOutputs', output.name) for decorations", () => {
    const calls = []
    const filtered = {
        setup: {},
        onDisplay(key, name) {
            calls.push([key, name])
            return key === "frameOutputs" ? name === "DP-1" : true
        }
    }
    assert.equal(rules.outputAllowed(filtered, "DP-1"), true)
    assert.equal(rules.outputAllowed(filtered, "HDMI-A-1"), false)
    assert.deepEqual(calls[0], ["frameOutputs", "DP-1"])
    assert.deepEqual(calls[1], ["frameOutputs", "HDMI-A-1"])
    assert.equal(rules.outputAllowed({}, "DP-1"), true)
    assert.equal(rules.outputAllowed({onDisplay() { throw new Error("broken") }}, "DP-1"), true)
    assert.equal(rules.outputAllowed({setup: {frameOutputs: "DP-1, eDP-1"}}, "eDP-1"), true)
    assert.equal(rules.outputAllowed({setup: {frameOutputs: "DP-1, eDP-1"}}, "HDMI-A-1"), false)
    assert.equal(rules.outputAllowed({setup: {frameOutputs: ""}}, "HDMI-A-1"), true)

    const setup = {screenCornersEnabled: true, frameEnabled: true}
    const enabled = rules.evaluate({
        host: host(setup, {profile: Object.assign({}, filtered, {setup})}),
        theme,
        output: {name: "DP-1"},
        width: 1000, height: 600
    })
    assert.equal(enabled.outputAllowed, true)
    assert.equal(enabled.frame.visible, true)
    assert.equal(enabled.corners.visible, true)

    const callsBlocked = []
    const blocked = {
        setup,
        onDisplay(key, name) {
            callsBlocked.push([key, name])
            return key === "frameOutputs" ? false : true
        }
    }
    const excluded = rules.evaluate({
        host: host(setup, {profile: blocked}),
        theme,
        output: {name: "HDMI-A-1"},
        width: 1000, height: 600
    })
    assert.equal(excluded.outputAllowed, false)
    assert.equal(excluded.frame.visible, false)
    assert.equal(excluded.frame.path, "")
    assert.equal(excluded.corners.visible, false)
    assert.equal(excluded.corners.path, "")
    assert.ok(callsBlocked.some(call => call[0] === "frameOutputs" && call[1] === "HDMI-A-1"))
    assert.ok(callsBlocked.some(call => call[0] === "barOutputs" && call[1] === "HDMI-A-1"))
})

test("Lock state, fullscreen, overview, opacity and tiny dimensions", () => {
    const setup = {screenCornersEnabled: true, frameEnabled: true}

    const normal = evaluate(setup)
    assert.equal(normal.locked, false)
    assert.equal(normal.frame.visible, true)
    assert.equal(normal.corners.visible, true)

    for (const guard of [{locked: true, secure: false}, {locked: false, secure: true},
        {locked: true, secure: true}]) {
        const locked = evaluate(setup, {}, {}, {guard})
        assert.equal(locked.locked, true)
        assert.equal(locked.frame.visible, false)
        assert.equal(locked.frame.path, "")
        assert.equal(locked.corners.visible, false)
        assert.equal(locked.corners.path, "")
    }
    assert.equal(rules.isLocked(null), false)
    assert.equal(rules.isLocked({}), false)
    assert.equal(rules.isLocked({guard: {locked: true}}), true)
    assert.equal(evaluate(setup, {}, {}, {guard: null}).frame.visible, true)

    const full = evaluate(setup, {fullscreen: true})
    assert.equal(full.frame.visible, false)
    assert.equal(full.corners.visible, false)
    const fullCorners = evaluate(Object.assign({}, setup, {screenCornersOverFullscreen: true}), {fullscreen: true})
    assert.equal(fullCorners.frame.visible, false)
    assert.equal(fullCorners.corners.visible, true)

    assert.equal(evaluate(Object.assign({}, setup, {frameShowOnOverview: true}), {overview: true}).frame.visible, true)
    const hiddenOverview = evaluate(Object.assign({}, setup, {frameShowOnOverview: false}), {overview: true})
    assert.equal(hiddenOverview.frame.visible, false)
    assert.equal(hiddenOverview.frame.path, "")
    assert.equal(hiddenOverview.corners.visible, true)
    assert.equal(evaluate(Object.assign({}, setup, {frameShowOnOverview: false}), {overview: false}).frame.visible, true)

    const cornersOnly = evaluate({screenCornersEnabled: true, frameEnabled: false})
    assert.equal(cornersOnly.frame.visible, false)
    assert.equal(cornersOnly.corners.visible, true)
    const frameOnly = evaluate({screenCornersEnabled: false, frameEnabled: true})
    assert.equal(frameOnly.frame.visible, true)
    assert.equal(frameOnly.corners.visible, false)
    assert.equal(evaluate({screenCornersEnabled: true, screenCornerRadius: 0}).corners.visible, false)

    const clear = evaluate(Object.assign({}, setup, {frameOpacity: 0}))
    assert.equal(clear.opacity, 0)
    assert.equal(clear.frame.visible, false)
    assert.equal(clear.frame.path, "")
    assert.equal(clear.corners.visible, false)
    const half = evaluate(Object.assign({}, setup, {frameOpacity: 50}))
    assert.equal(half.opacity, .5)
    assert.equal(half.frame.visible, true)
    assert.equal(half.corners.visible, true)

    for (const [width, height] of [[0, 600], [1000, 0], [1, 600], [1000, 1], [-5, 600],
        [NaN, 600], [Infinity, 600], [undefined, undefined]]) {
        const empty = evaluate(setup, {width, height})
        assert.equal(empty.frame.visible, false, `${width}x${height}`)
        assert.equal(empty.frame.path, "", `${width}x${height}`)
        assert.equal(empty.corners.visible, false, `${width}x${height}`)
        assert.equal(empty.corners.path, "", `${width}x${height}`)
    }

    const tiny = evaluate(setup, {width: 8, height: 8})
    assert.equal(tiny.frame.visible, false)
    assert.equal(tiny.frame.path, "")
    assert.equal(tiny.corners.visible, true)
    const tinyCorners = parsePath(tiny.corners.path)
    assert.equal(tinyCorners.length, 4)
    withinScreen(tinyCorners, 8, 8)
    assert.equal(inside(tinyCorners, 4, 4, "nonzero"), false)

    const thin = evaluate(setup, {width: 5, height: 600})
    assert.equal(thin.frame.visible, false)
    assert.equal(thin.corners.visible, true)
    withinScreen(parsePath(thin.corners.path), 5, 600)

    const panelTiny = evaluate({frameEnabled: true, frameThickness: 6, frameMode: "panel"}, {width: 100, height: 10})
    assert.equal(panelTiny.frame.visible, true)
    const panelSubpaths = parsePath(panelTiny.frame.path)
    withinScreen(panelSubpaths, 100, 10)
    assert.equal(inside(panelSubpaths, 50, 3, "nonzero"), true)
    assert.equal(inside(panelSubpaths, 50, 8, "nonzero"), false)
    const tooThick = evaluate({frameEnabled: true, frameThickness: 10, frameMode: "panel"}, {width: 100, height: 10})
    assert.equal(tooThick.frame.visible, false)
})

test("Colors follow ThemeLab modes and fallbacks", () => {
    assert.deepEqual(plain(rules.paletteOf(theme)), {surface: "#15161a", accent: "#7aa2f7"})
    assert.deepEqual(plain(rules.paletteOf({colors: {surface: "#102030", primary: "#abcdef"}})),
        {surface: "#102030", accent: "#abcdef"})
    assert.deepEqual(plain(rules.paletteOf({base: "#404178", accent: "bad"})),
        {surface: "#404178", accent: "#c1c1ff"})
    assert.deepEqual(plain(rules.paletteOf(undefined)), {surface: "#131318", accent: "#c1c1ff"})

    const surface = evaluate({frameEnabled: true, frameColorMode: "surface"})
    assert.equal(surface.color, "#15161a")
    const accent = evaluate({frameEnabled: true, frameColorMode: "accent"})
    assert.equal(accent.color, "#7aa2f7")
    const black = evaluate({frameEnabled: true, frameColorMode: "black"})
    assert.equal(black.color, "#000000")
    const custom = evaluate({frameEnabled: true, frameColorMode: "custom", frameCustomColor: "#445566"})
    assert.equal(custom.color, "#445566")
    const invalidPalette = rules.evaluate({
        host: host({frameEnabled: true, frameColorMode: "surface"}),
        theme: {},
        output: {name: "DP-1"},
        width: 400, height: 300
    })
    assert.equal(invalidPalette.color, "#131318")
    assert.equal(rules.resolveColor("accent", "#000000", {}), "#c1c1ff")
    assert.equal(rules.resolveColor("custom", "nope", {}), "#202125")
    const themed = rules.evaluate({
        host: host({frameEnabled: true, frameColorMode: "accent"}, {profile: profile({frameEnabled: true, frameColorMode: "accent"})}),
        theme: {colors: {surface: "#111111", primary: "#00aa88"}},
        output: {name: "DP-1"},
        width: 500, height: 400
    })
    assert.equal(themed.color, "#00aa88")
})

test("Corner wedges are exact, bounded and leave the center untouched", () => {
    const path = rules.cornerPath(200, 100, 24)
    const subpaths = parsePath(path)
    assert.equal(subpaths.length, 4)
    withinScreen(subpaths, 200, 100)
    const wedgeArea = 24 * 24 * (1 - Math.PI / 4)
    near(area(subpaths), 4 * wedgeArea, .05)
    assert.equal(inside(subpaths, 100, 50, "nonzero"), false)
    assert.equal(inside(subpaths, 1, 1, "nonzero"), true)
    assert.equal(inside(subpaths, 199, 1, "nonzero"), true)
    assert.equal(inside(subpaths, 199, 99, "nonzero"), true)
    assert.equal(inside(subpaths, 1, 99, "nonzero"), true)
    assert.equal(inside(subpaths, 24, 24, "nonzero"), false)
    assert.equal(inside(subpaths, 30, 30, "nonzero"), false)
    assert.equal(inside(subpaths, 100, 1, "nonzero"), false)
    assert.equal(inside(subpaths, 1, 50, "nonzero"), false)

    const clamped = rules.cornerPath(100, 100, 128)
    const clampedSubpaths = parsePath(clamped)
    withinScreen(clampedSubpaths, 100, 100)
    const radius = 50
    near(area(clampedSubpaths), 4 * radius * radius * (1 - Math.PI / 4), .1)
    assert.equal(inside(clampedSubpaths, 50, 50, "nonzero"), false)
    assert.equal(inside(clampedSubpaths, 2, 2, "nonzero"), true)
    assert.equal(clamped, rules.cornerPath(100, 100, 50))

    const fractional = rules.cornerPath(1366.5, 767.25, 27.5)
    const fractionalSubpaths = parsePath(fractional)
    assert.equal(fractionalSubpaths.length, 4)
    withinScreen(fractionalSubpaths, 1366.5, 767.25)
    near(area(fractionalSubpaths), 4 * 27.5 * 27.5 * (1 - Math.PI / 4), .08)
    assert.equal(inside(fractionalSubpaths, 683.25, 383.625, "nonzero"), false)
    assert.equal(inside(fractionalSubpaths, .5, .5, "nonzero"), true)
    assert.equal(inside(fractionalSubpaths, 1366, 766.75, "nonzero"), true)

    assert.equal(rules.cornerPath(200, 100, 0), "")
    assert.equal(rules.cornerPath(200, 100, -10), "")
    assert.equal(rules.cornerPath(200, 100, NaN), "")
    assert.equal(rules.cornerPath(1, 1, 24), "")
    assert.equal(rules.cornerPath(0, 100, 24), "")
    assert.equal(rules.cornerPath(100, -1, 24), "")

    const tiny = rules.cornerPath(2, 2, 128)
    const tinySubpaths = parsePath(tiny)
    withinScreen(tinySubpaths, 2, 2)
    near(area(tinySubpaths), 4 * 1 * 1 * (1 - Math.PI / 4), .01)
    assert.equal(inside(tinySubpaths, 1, 1, "nonzero"), false)
})

test("Frame ring leaves a transparent center with concentric rounding", () => {
    const model = evaluate({frameEnabled: true, frameThickness: 6, frameRounding: 24, frameMode: "all"})
    assert.equal(model.frame.visible, true)
    assert.equal(model.frame.fillRule, "evenodd")
    assert.equal(model.frame.connected, false)
    const subpaths = parsePath(model.frame.path)
    assert.equal(subpaths.length, 2)
    withinScreen(subpaths, 1000, 600)
    assert.equal(inside(subpaths, 500, 300, "evenodd"), false)
    assert.equal(inside(subpaths, 500, 3, "evenodd"), true)
    assert.equal(inside(subpaths, 500, 597, "evenodd"), true)
    assert.equal(inside(subpaths, 3, 300, "evenodd"), true)
    assert.equal(inside(subpaths, 997, 300, "evenodd"), true)
    assert.equal(inside(subpaths, 500, 10, "evenodd"), false)
    assert.equal(inside(subpaths, 10, 300, "evenodd"), false)
    assert.equal(inside(subpaths, 2, 2, "evenodd"), false)
    assert.equal(inside(subpaths, 8, 8, "evenodd"), true)
    assert.equal(inside(subpaths, 12, 30, "evenodd"), false)
    assert.equal(inside(subpaths, 500, 590, "evenodd"), false)

    const square = evaluate({frameEnabled: true, frameThickness: 6, frameRounding: 0, frameMode: "all"})
    const squarePaths = parsePath(square.frame.path)
    assert.equal(inside(squarePaths, 500, 300, "evenodd"), false)
    assert.equal(inside(squarePaths, 3, 3, "evenodd"), true)
    assert.equal(inside(squarePaths, 7, 7, "evenodd"), false)

    const clamped = evaluate({frameEnabled: true, frameThickness: 6, frameRounding: 128, frameMode: "all"},
        {width: 300, height: 200})
    const clampedPaths = parsePath(clamped.frame.path)
    assert.equal(clampedPaths.length, 2)
    withinScreen(clampedPaths, 300, 200)
    assert.equal(inside(clampedPaths, 150, 100, "evenodd"), false)
    assert.equal(inside(clampedPaths, 150, 3, "evenodd"), true)
    assert.equal(inside(clampedPaths, 3, 100, "evenodd"), true)
    assert.equal(inside(clampedPaths, 150, 197, "evenodd"), true)

    const thick = evaluate({frameEnabled: true, frameThickness: 64, frameRounding: 24, frameMode: "all"})
    const thickPaths = parsePath(thick.frame.path)
    withinScreen(thickPaths, 1000, 600)
    assert.equal(inside(thickPaths, 500, 40, "evenodd"), true)
    assert.equal(inside(thickPaths, 500, 70, "evenodd"), false)
    assert.equal(inside(thickPaths, 40, 300, "evenodd"), true)
    assert.equal(inside(thickPaths, 70, 300, "evenodd"), false)
    assert.equal(evaluate({frameEnabled: true, frameThickness: 64, frameMode: "all"}, {width: 100, height: 100}).frame.visible, false)

    const fractional = evaluate({frameEnabled: true, frameThickness: 5.5, frameRounding: 23.25, frameMode: "all"},
        {width: 1366.4, height: 767.75})
    const fractionalPaths = parsePath(fractional.frame.path)
    withinScreen(fractionalPaths, 1366.4, 767.75)
    assert.equal(inside(fractionalPaths, 683.2, 383.875, "evenodd"), false)
    assert.equal(inside(fractionalPaths, 683.2, 2, "evenodd"), true)
    assert.equal(inside(fractionalPaths, 683.2, 765, "evenodd"), true)
    assert.equal(inside(fractionalPaths, 2, 383.875, "evenodd"), true)
    assert.equal(inside(fractionalPaths, 1364, 383.875, "evenodd"), true)
    assert.equal(inside(fractionalPaths, 683.2, 8, "evenodd"), false)
})

test("Frame modes draw only the requested edges", () => {
    const base = {frameEnabled: true, frameThickness: 6, frameRounding: 24}
    const sides = evaluate(Object.assign({}, base, {frameMode: "sides"}))
    assert.equal(sides.frame.visible, true)
    assert.equal(sides.frame.fillRule, "nonzero")
    const sidePaths = parsePath(sides.frame.path)
    withinScreen(sidePaths, 1000, 600)
    assert.equal(inside(sidePaths, 3, 300, "nonzero"), true)
    assert.equal(inside(sidePaths, 997, 300, "nonzero"), true)
    assert.equal(inside(sidePaths, 500, 300, "nonzero"), false)
    assert.equal(inside(sidePaths, 500, 3, "nonzero"), false)
    assert.equal(inside(sidePaths, 30, 300, "nonzero"), false)
    assert.equal(inside(sidePaths, 3, 2, "nonzero"), false)
    assert.equal(inside(sidePaths, 3, 50, "nonzero"), true)
    assert.equal(inside(sidePaths, 997, 550, "nonzero"), true)

    const horizontal = evaluate(Object.assign({}, base, {frameMode: "horizontal"}))
    const horizontalPaths = parsePath(horizontal.frame.path)
    withinScreen(horizontalPaths, 1000, 600)
    assert.equal(inside(horizontalPaths, 500, 3, "nonzero"), true)
    assert.equal(inside(horizontalPaths, 500, 597, "nonzero"), true)
    assert.equal(inside(horizontalPaths, 500, 300, "nonzero"), false)
    assert.equal(inside(horizontalPaths, 3, 300, "nonzero"), false)
    assert.equal(inside(horizontalPaths, 10, 3, "nonzero"), false)
    assert.equal(inside(horizontalPaths, 1, 1, "nonzero"), false)
    assert.equal(inside(horizontalPaths, 500, 10, "nonzero"), false)
    assert.equal(inside(horizontalPaths, 900, 50, "nonzero"), false)

    const panelTop = evaluate(Object.assign({}, base, {frameMode: "panel"}))
    const topPaths = parsePath(panelTop.frame.path)
    withinScreen(topPaths, 1000, 600)
    assert.equal(inside(topPaths, 500, 3, "nonzero"), true)
    assert.equal(inside(topPaths, 500, 10, "nonzero"), false)
    assert.equal(inside(topPaths, 3, 300, "nonzero"), false)
    assert.equal(inside(topPaths, 500, 597, "nonzero"), false)
    assert.equal(inside(topPaths, 1, 1, "nonzero"), false)

    const panelBottom = evaluate(Object.assign({}, base, {frameMode: "panel"}),
        {}, {barEdge: "bottom", barExtent: 64})
    const bottomPaths = parsePath(panelBottom.frame.path)
    withinScreen(bottomPaths, 1000, 600)
    assert.equal(inside(bottomPaths, 500, 597, "nonzero"), true)
    assert.equal(inside(bottomPaths, 500, 3, "nonzero"), false)
    assert.equal(inside(bottomPaths, 500, 300, "nonzero"), false)

    const panelLeft = evaluate(Object.assign({}, base, {frameMode: "panel"}),
        {}, {barEdge: "left", barExtent: 64})
    const leftPaths = parsePath(panelLeft.frame.path)
    withinScreen(leftPaths, 1000, 600)
    assert.equal(inside(leftPaths, 3, 300, "nonzero"), true)
    assert.equal(inside(leftPaths, 10, 300, "nonzero"), false)
    assert.equal(inside(leftPaths, 500, 300, "nonzero"), false)
    assert.equal(inside(leftPaths, 997, 300, "nonzero"), false)

    const panelRight = evaluate(Object.assign({}, base, {frameMode: "panel"}),
        {}, {barEdge: "right", barExtent: 64})
    const rightPaths = parsePath(panelRight.frame.path)
    withinScreen(rightPaths, 1000, 600)
    assert.equal(inside(rightPaths, 997, 300, "nonzero"), true)
    assert.equal(inside(rightPaths, 990, 300, "nonzero"), false)
    assert.equal(inside(rightPaths, 500, 300, "nonzero"), false)
    assert.equal(inside(rightPaths, 3, 300, "nonzero"), false)

    const invalid = evaluate(Object.assign({}, base, {frameMode: "diagonal"}))
    assert.equal(invalid.frame.mode, "all")
    assert.equal(invalid.frame.fillRule, "evenodd")
})

test("Panel state, reserved space, auto-hide and exit from connection", () => {
    const panel = rules.panelState(profile(), "DP-1")
    assert.equal(panel.edge, "top")
    assert.equal(panel.vertical, false)
    assert.equal(panel.visible, true)
    assert.equal(panel.reserved, true)
    assert.equal(panel.autoHide, false)
    assert.equal(panel.extent, 64)
    assert.equal(panel.margin, 11)
    assert.equal(panel.innerEdge, 53)
    assert.equal(panel.visibleDepth, 53)

    const flush = rules.panelState(profile({}, {barStyle: "flush", barExtent: 42, barMargin: 11}), "DP-1")
    assert.equal(flush.margin, 0)
    assert.equal(flush.innerEdge, 42)
    assert.equal(flush.visibleDepth, 42)

    const fallback = rules.panelState({setup: {}, barEdge: "left", barHeight: 40, barMargin: 10}, "DP-1")
    assert.equal(fallback.edge, "left")
    assert.equal(fallback.vertical, true)
    assert.equal(fallback.extent, 60)
    assert.equal(fallback.innerEdge, 50)
    assert.equal(fallback.visibleDepth, 50)

    const hidden = rules.panelState(profile({}, {barVisible: false}), "DP-1")
    assert.equal(hidden.visible, false)
    assert.equal(hidden.reserved, false)
    assert.equal(hidden.visibleDepth, 0)

    const autoHide = rules.panelState(profile({barHide: true}), "DP-1")
    assert.equal(autoHide.visible, true)
    assert.equal(autoHide.autoHide, true)
    assert.equal(autoHide.reserved, false)
    assert.equal(autoHide.visibleDepth, 3)
    assert.equal(autoHide.innerEdge, 53)

    const floating = rules.panelState(profile({}, {reserveSpace: false}), "DP-1")
    assert.equal(floating.visible, true)
    assert.equal(floating.reserved, false)
    assert.equal(floating.visibleDepth, 53)

    const filtered = {
        setup: {},
        onDisplay(key, name) { return key === "barOutputs" ? name === "DP-1" : true }
    }
    assert.equal(rules.panelState(Object.assign({}, filtered, {barEdge: "top"}), "HDMI-A-1").visible, false)
    assert.equal(rules.panelState(Object.assign({}, filtered, {barEdge: "top"}), "DP-1").visible, true)
    assert.equal(rules.panelState({setup: {barOutputs: "DP-1"}, barEdge: "top"}, "HDMI-A-1").visible, false)
    assert.equal(rules.panelState(null, "DP-1").edge, "top")
    assert.equal(rules.panelState(profile({}, {barEdge: "diagonal"}), "DP-1").edge, "top")
})

test("Connected frame passes under the bar to its inner edge and rounds inside", () => {
    const setup = {
        frameEnabled: true, frameConnected: true, frameThickness: 6,
        frameRounding: 24, frameMode: "all"
    }
    const connected = evaluate(setup)
    assert.equal(connected.frame.visible, true)
    assert.equal(connected.frame.connected, true)
    assert.equal(connected.frame.depth, 53)
    const paths = parsePath(connected.frame.path)
    assert.equal(paths.length, 2)
    withinScreen(paths, 1000, 600)
    assert.equal(inside(paths, 500, 300, "evenodd"), false)
    assert.equal(inside(paths, 500, 5, "evenodd"), true)
    assert.equal(inside(paths, 500, 40, "evenodd"), true)
    assert.equal(inside(paths, 500, 52, "evenodd"), true)
    assert.equal(inside(paths, 500, 54, "evenodd"), false)
    assert.equal(inside(paths, 3, 300, "evenodd"), true)
    assert.equal(inside(paths, 3, 40, "evenodd"), true)
    assert.equal(inside(paths, 30, 300, "evenodd"), false)
    assert.equal(inside(paths, 7, 54, "evenodd"), true)
    assert.equal(inside(paths, 24, 71, "evenodd"), false)

    const sharp = evaluate(Object.assign({}, setup, {frameRounding: 0}))
    const sharpPaths = parsePath(sharp.frame.path)
    assert.equal(inside(sharpPaths, 7, 54, "evenodd"), false)
    assert.equal(inside(sharpPaths, 500, 40, "evenodd"), true)
    assert.equal(inside(sharpPaths, 500, 54, "evenodd"), false)

    const notConnected = rules.frameGeometry(1000, 600, rules.settings(setup),
        {edge: "top", visible: true, visibleDepth: 53})
    assert.equal(notConnected.connected, true)
    const disabled = rules.frameGeometry(1000, 600,
        rules.settings(Object.assign({}, setup, {frameConnected: false})),
        {edge: "top", visible: true, visibleDepth: 53})
    assert.equal(disabled.connected, false)
    assert.equal(disabled.depth, 6)

    const hiddenBar = evaluate(setup, {}, {barVisible: false})
    assert.equal(hiddenBar.frame.connected, false)
    assert.equal(hiddenBar.frame.depth, 6)
    assert.equal(inside(parsePath(hiddenBar.frame.path), 500, 40, "evenodd"), false)
    assert.equal(inside(parsePath(hiddenBar.frame.path), 500, 3, "evenodd"), true)

    const autoHide = evaluate(setup, {}, {setup: Object.assign({}, setup, {barHide: true})})
    assert.equal(autoHide.panel.autoHide, true)
    assert.equal(autoHide.frame.connected, false)
    assert.equal(autoHide.frame.depth, 6)
    assert.equal(inside(parsePath(autoHide.frame.path), 500, 40, "evenodd"), false)
    assert.equal(inside(parsePath(autoHide.frame.path), 500, 3, "evenodd"), true)

    const floating = evaluate(setup, {}, {reserveSpace: false})
    assert.equal(floating.panel.reserved, false)
    assert.equal(floating.frame.connected, true)
    assert.equal(inside(parsePath(floating.frame.path), 500, 40, "evenodd"), true)
    assert.equal(inside(parsePath(floating.frame.path), 500, 54, "evenodd"), false)

    const hiddenFrameProfile = evaluate(setup, {}, {barVisible: false})
    assert.equal(hiddenFrameProfile.panel.visible, false)

    const left = evaluate(setup, {}, {barEdge: "left"})
    assert.equal(left.frame.connected, true)
    assert.equal(left.frame.depth, 53)
    const leftPaths = parsePath(left.frame.path)
    withinScreen(leftPaths, 1000, 600)
    assert.equal(inside(leftPaths, 40, 300, "evenodd"), true)
    assert.equal(inside(leftPaths, 54, 300, "evenodd"), false)
    assert.equal(inside(leftPaths, 997, 300, "evenodd"), true)
    assert.equal(inside(leftPaths, 54, 7, "evenodd"), true)

    const bottom = evaluate(setup, {}, {barEdge: "bottom"})
    assert.equal(bottom.frame.connected, true)
    const bottomPaths = parsePath(bottom.frame.path)
    withinScreen(bottomPaths, 1000, 600)
    assert.equal(inside(bottomPaths, 500, 560, "evenodd"), true)
    assert.equal(inside(bottomPaths, 500, 546, "evenodd"), false)
    assert.equal(inside(bottomPaths, 500, 594, "evenodd"), true)

    const right = evaluate(setup, {}, {barEdge: "right"})
    const rightPaths = parsePath(right.frame.path)
    withinScreen(rightPaths, 1000, 600)
    assert.equal(inside(rightPaths, 960, 300, "evenodd"), true)
    assert.equal(inside(rightPaths, 946, 300, "evenodd"), false)
    assert.equal(inside(rightPaths, 3, 300, "evenodd"), true)
})

test("Connected modes merge the bar edge with inner rounding only there", () => {
    const setup = {
        frameEnabled: true, frameConnected: true, frameThickness: 6,
        frameRounding: 24, frameMode: "panel"
    }
    const panel = evaluate(setup)
    assert.equal(panel.frame.connected, true)
    assert.equal(panel.frame.depth, 53)
    const panelPaths = parsePath(panel.frame.path)
    withinScreen(panelPaths, 1000, 600)
    assert.equal(inside(panelPaths, 500, 40, "nonzero"), true)
    assert.equal(inside(panelPaths, 500, 52, "nonzero"), true)
    assert.equal(inside(panelPaths, 500, 54, "nonzero"), false)
    assert.equal(inside(panelPaths, 10, 45, "nonzero"), true)
    assert.equal(inside(panelPaths, 1, 52, "nonzero"), false)
    assert.equal(inside(panelPaths, 1, 30, "nonzero"), true)
    assert.equal(inside(panelPaths, 1, 5, "nonzero"), false)
    assert.equal(inside(panelPaths, 3, 300, "nonzero"), false)
    assert.equal(inside(panelPaths, 500, 300, "nonzero"), false)

    const horizontal = evaluate(Object.assign({}, setup, {frameMode: "horizontal"}))
    assert.equal(horizontal.frame.connected, true)
    const horizontalPaths = parsePath(horizontal.frame.path)
    withinScreen(horizontalPaths, 1000, 600)
    assert.equal(inside(horizontalPaths, 500, 40, "nonzero"), true)
    assert.equal(inside(horizontalPaths, 500, 54, "nonzero"), false)
    assert.equal(inside(horizontalPaths, 500, 597, "nonzero"), true)
    assert.equal(inside(horizontalPaths, 500, 560, "nonzero"), false)
    assert.equal(inside(horizontalPaths, 1, 52, "nonzero"), false)
    assert.equal(inside(horizontalPaths, 500, 300, "nonzero"), false)

    const sidesTop = evaluate(Object.assign({}, setup, {frameMode: "sides"}))
    assert.equal(sidesTop.frame.connected, false)
    const sidesTopPaths = parsePath(sidesTop.frame.path)
    assert.equal(inside(sidesTopPaths, 3, 300, "nonzero"), true)
    assert.equal(inside(sidesTopPaths, 500, 40, "nonzero"), false)

    const sidesLeft = evaluate(Object.assign({}, setup, {frameMode: "sides"}), {}, {barEdge: "left"})
    assert.equal(sidesLeft.frame.connected, true)
    assert.equal(sidesLeft.frame.depth, 53)
    const sidesLeftPaths = parsePath(sidesLeft.frame.path)
    withinScreen(sidesLeftPaths, 1000, 600)
    assert.equal(inside(sidesLeftPaths, 40, 300, "nonzero"), true)
    assert.equal(inside(sidesLeftPaths, 54, 300, "nonzero"), false)
    assert.equal(inside(sidesLeftPaths, 997, 300, "nonzero"), true)
    assert.equal(inside(sidesLeftPaths, 500, 300, "nonzero"), false)

    const sidesLeftDisconnected = evaluate(Object.assign({}, setup, {frameMode: "sides", frameConnected: false}),
        {}, {barEdge: "left"})
    assert.equal(sidesLeftDisconnected.frame.connected, false)
    assert.equal(inside(parsePath(sidesLeftDisconnected.frame.path), 40, 300, "nonzero"), false)
    assert.equal(inside(parsePath(sidesLeftDisconnected.frame.path), 3, 300, "nonzero"), true)

    const panelBottom = evaluate(Object.assign({}, setup, {frameMode: "panel"}), {}, {barEdge: "bottom"})
    assert.equal(panelBottom.frame.connected, true)
    const panelBottomPaths = parsePath(panelBottom.frame.path)
    withinScreen(panelBottomPaths, 1000, 600)
    assert.equal(inside(panelBottomPaths, 500, 560, "nonzero"), true)
    assert.equal(inside(panelBottomPaths, 500, 546, "nonzero"), false)
    assert.equal(inside(panelBottomPaths, 500, 300, "nonzero"), false)

    const panelLeft = evaluate(Object.assign({}, setup, {frameMode: "panel"}), {}, {barEdge: "left"})
    const panelLeftPaths = parsePath(panelLeft.frame.path)
    withinScreen(panelLeftPaths, 1000, 600)
    assert.equal(inside(panelLeftPaths, 40, 300, "nonzero"), true)
    assert.equal(inside(panelLeftPaths, 54, 300, "nonzero"), false)
    assert.equal(inside(panelLeftPaths, 500, 300, "nonzero"), false)
})

test("Fractional scale and extreme preferences stay bounded and finite", () => {
    const configs = [
        {frameEnabled: true, screenCornersEnabled: true, frameThickness: 1, frameRounding: 0},
        {frameEnabled: true, screenCornersEnabled: true, frameThickness: 64, frameRounding: 128, screenCornerRadius: 128},
        {frameEnabled: true, screenCornersEnabled: true, frameThickness: 3.3, frameRounding: 17.7,
            frameMode: "panel", frameConnected: true},
        {frameEnabled: true, screenCornersEnabled: true, frameThickness: 2.5, frameRounding: 40,
            frameMode: "sides", frameConnected: true},
        {frameEnabled: true, screenCornersEnabled: true, frameThickness: 2.5, frameRounding: 40,
            frameMode: "horizontal", frameConnected: true}
    ]
    const sizes = [[1920, 1080], [1366.5, 768.25], [1279.75, 719.5], [64.5, 48.25], [12, 8]]
    for (const config of configs) {
        for (const [width, height] of sizes) {
            for (const barEdge of ["top", "bottom", "left", "right"]) {
                const model = evaluate(config, {width, height}, {barEdge, barExtent: 64})
                if (model.frame.visible) {
                    const subpaths = parsePath(model.frame.path)
                    withinScreen(subpaths, width, height)
                    const mode = config.frameMode || "all"
                    const half = barEdge === "top" || barEdge === "bottom" ? height / 2 : width / 2
                    const centerCanBeFrame = mode === "panel" && model.frame.depth >= half
                    if (!centerCanBeFrame) assert.equal(inside(subpaths, width / 2, height / 2,
                        model.frame.fillRule === "evenodd" ? "evenodd" : "nonzero"), false,
                        `center painted ${width}x${height} ${barEdge} ${mode}`)
                }
                if (model.corners.visible) withinScreen(parsePath(model.corners.path), width, height)
                assert.equal(/NaN|Infinity|undefined|-0\b/.test(model.frame.path + model.corners.path), false)
            }
        }
    }
})

test("Evaluation is pure and never mutates the input setup", () => {
    const setup = {frameEnabled: true, screenCornersEnabled: true, frameThickness: 8, frameOpacity: 77}
    const snapshot = JSON.stringify(setup)
    const first = evaluate(setup)
    const second = evaluate(setup)
    assert.deepEqual(plain(first), plain(second))
    assert.equal(JSON.stringify(setup), snapshot)
    assert.notEqual(first.settings, setup)
    assert.notEqual(first.settings, second.settings)
})

test("A moldura encosta na barra e mantém a distância das janelas livre",()=>{
    for(const barEdge of ["top","bottom","left","right"]) {
        for(const barStyle of ["islands","flush"]) {
            const p=profile({}, {barEdge,barStyle,barHeight:42,barScreenGap:3,barWindowGap:24,barExtent:69})
            const frame=rules.panelState(p,"DP-1")
            assert.equal(frame.innerEdge,45)
            assert.equal(frame.visibleDepth,45)
            assert.equal(rules.panelState({...p,barExtent:45,barWindowGap:0},"DP-1").visibleDepth,45)
        }
    }
})

test("A moldura legada do end4 fica na borda externa da tela, ao redor da barra",()=>{
    for(const [file, pattern] of [
        ["../shell.qml", /Rectangle\s*\{\s*visible:monitor\.frame>0[\s\S]*?\n\s*\}/],
        ["../DesktopWidgets.qml", /Rectangle\s*\{\s*anchors\.fill:parent;visible:wall\.prefs\.frameDepth\(wall\.output\)>0[\s\S]*?\n\s*\}/],
    ]) {
        const source=readFileSync(new URL(file, import.meta.url), "utf8")
        const block=source.match(pattern)
        assert.ok(block, `${file}: bloco da moldura não encontrado`)
        assert.doesNotMatch(block[0], /frameOffset/, `${file}: moldura não deve ser deslocada para dentro da barra`)
        assert.match(block[0], /anchors\.fill:parent/, `${file}: moldura deve preencher a tela`)
    }
})
