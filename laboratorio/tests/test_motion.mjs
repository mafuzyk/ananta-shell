// Run from laboratorio with:
//   env -i HOME=/nonexistent PATH=/usr/bin:/bin LC_ALL=C.UTF-8 MAFU_NESTED=1 \
//     node --jitless --max-old-space-size=48 --test tests/test_motion.mjs
// Pure rules: no Qt, display, session, filesystem data, network or IPC.
import test from "node:test"
import assert from "node:assert/strict"
import {readFileSync} from "node:fs"
import {runInNewContext} from "node:vm"

const source = readFileSync(new URL("../Motion.js", import.meta.url), "utf8")
const motion = {}
runInNewContext(source.replace(/^\.pragma library\r?\n/, ""), motion, {filename: "Motion.js"})

const plain = value => JSON.parse(JSON.stringify(value))

const CURVES = {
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

const TOKENS = {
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

test("Qt 6 pure JS compatibility and forbidden primitives guard", () => {
    for (const name of ["speed", "scaled", "token", "curve", "ms", "springRate", "curveFor", "runsToEnd"]) {
        assert.equal(typeof motion[name], "function", name)
    }
    assert.equal(/^\.pragma library\r?\n/.test(source), true)
    assert.equal(/^\s*\.pragma\b/m.test(source.replace(/^\.pragma library\r?\n/, "")), false)
    assert.equal(/^\s*(?:export|import)\b/m.test(source), false)
    assert.equal(/\beval\s*\(/.test(source), false)
    assert.equal(/\bFunction\b/.test(source), false)
    assert.equal(/XMLHttpRequest|WebSocket|require\s*\(/.test(source), false)
    assert.equal(/\b(?:setTimeout|setInterval|requestAnimationFrame)\s*\(/.test(source), false)
    assert.equal(/\b(?:document|window)\b/.test(source), false)
})

test("Exact end4-pC Material 3 Expressive Bezier curves", () => {
    assert.deepEqual(plain(motion.CURVES), CURVES)
    for (const [name, expected] of Object.entries(CURVES)) {
        assert.deepEqual(plain(motion.curve(name)), expected, name)
        assert.ok(expected.length === 6 || expected.length === 12, name + " control point count")
        assert.deepEqual(expected.slice(-2), [1, 1], name + " endpoint")
        for (const x of expected.slice(0, -1).filter((_, index) => index % 2 === 0)) {
            assert.ok(x >= 0 && x <= 1, name + " x in range")
        }
    }
    assert.equal(motion.curve("missing"), null)
    assert.equal(motion.curve("toString"), null)
    assert.equal(motion.curve(undefined), null)
    assert.equal(motion.curve(12), null)
})

test("Exact end4-pC motion tokens with curves, velocities and run-to-end flags", () => {
    assert.deepEqual(plain(motion.TOKENS), TOKENS)
    for (const [name, expected] of Object.entries(TOKENS)) {
        assert.deepEqual(plain(motion.token(name)), expected, name)
        assert.ok(motion.curve(expected.curve), name + " curve exists")
    }
    for (const token of Object.values(TOKENS)) {
        assert.ok(token.ms > 0 && token.ms <= 1000)
    }
    assert.equal(motion.token("missing"), null)
    assert.equal(motion.token("constructor"), null)
    assert.equal(motion.token(undefined), null)
})

test("Animation speed defaults to 100 and clamps to 50..200", () => {
    for (const prefs of [undefined, null, {}, {animationSpeed: undefined}, {animationSpeed: null},
        {animationSpeed: NaN}, {animationSpeed: Infinity}, {animationSpeed: "fast"},
        {animationSpeed: true}, {animationSpeed: {}}]) {
        assert.equal(motion.speed(prefs), 100, JSON.stringify(prefs))
    }
    assert.equal(motion.speed({animationSpeed: 0}), 50)
    assert.equal(motion.speed({animationSpeed: -20}), 50)
    assert.equal(motion.speed({animationSpeed: 49}), 50)
    assert.equal(motion.speed({animationSpeed: 50}), 50)
    assert.equal(motion.speed({animationSpeed: 100}), 100)
    assert.equal(motion.speed({animationSpeed: 150}), 150)
    assert.equal(motion.speed({animationSpeed: 200}), 200)
    assert.equal(motion.speed({animationSpeed: 201}), 200)
    assert.equal(motion.speed({animationSpeed: 999}), 200)
    assert.equal(motion.speed({animationSpeed: "150"}), 150)
})

test("scaled durations follow 50/100/200 speed and collapse to zero when disabled", () => {
    assert.equal(motion.scaled(350, undefined), 350)
    assert.equal(motion.scaled(350, {}), 350)
    assert.equal(motion.scaled(350, {animationSpeed: 100}), 350)
    assert.equal(motion.scaled(350, {animationSpeed: 50}), 700)
    assert.equal(motion.scaled(350, {animationSpeed: 200}), 175)
    assert.equal(motion.scaled(245, {animationSpeed: 200}), 123)
    assert.equal(motion.scaled(180, {animationSpeed: 200}), 90)
    assert.equal(motion.scaled(1, {animationSpeed: 200}), 1)
    assert.equal(motion.scaled(0.5, {animationSpeed: 200}), 1)
    assert.equal(motion.scaled(500, {animationSpeed: 999}), 250)
    assert.equal(motion.scaled(500, {animationSpeed: 10}), 1000)
    for (const normal of [0, -1, -500, NaN, Infinity, undefined, null, "", "fast", true]) {
        assert.equal(motion.scaled(normal, {animationSpeed: 100}), 0, String(normal))
    }
    assert.equal(motion.scaled(350, {motion: false, animationSpeed: 200}), 0)
    assert.equal(motion.scaled(350, {motion: 0, animationSpeed: 200}), 0)
    assert.equal(motion.scaled(350, {motion: -1, animationSpeed: 200}), 0)
    assert.equal(motion.scaled(350, {motion: true, animationSpeed: 200}), 175)
})

test("ms resolves token names, raw milliseconds and safe fallbacks", () => {
    assert.equal(motion.ms("elementMove", undefined), 500)
    assert.equal(motion.ms("elementMoveSmall", {animationSpeed: 50}), 700)
    assert.equal(motion.ms("elementMoveEnter", {animationSpeed: 200}), 200)
    assert.equal(motion.ms("elementMoveFast", {animationSpeed: 200}), 100)
    assert.equal(motion.ms("elementMoveFast", {motion: false}), 0)
    assert.equal(motion.ms("scroll", {animationSpeed: 100}), 200)
    assert.equal(motion.ms("sidebarSlideExit", {animationSpeed: 200}), 125)
    assert.equal(motion.ms(180, {animationSpeed: 200}), 90)
    assert.equal(motion.ms("180", {animationSpeed: 200}), 90)
    assert.equal(motion.ms(200, {animationSpeed: 100}), 200)
    for (const bad of ["missing", "toString", "", null, undefined, {}, [], NaN, Infinity, -5]) {
        assert.equal(motion.ms(bad, {animationSpeed: 100}), 0, String(bad))
    }
})

test("springRate scales with animation speed and disables with motion off", () => {
    assert.equal(motion.springRate(3.4, undefined), 3.4)
    assert.equal(motion.springRate(3.4, {animationSpeed: 100}), 3.4)
    assert.equal(motion.springRate(3.4, {animationSpeed: 50}), 1.7)
    assert.equal(motion.springRate(3.4, {animationSpeed: 200}), 6.8)
    assert.equal(motion.springRate(3.4, {animationSpeed: 999}), 6.8)
    assert.equal(motion.springRate(3.4, {motion: false, animationSpeed: 200}), 0)
    for (const bad of [0, -1, NaN, Infinity, undefined, null, "x"]) {
        assert.equal(motion.springRate(bad, {animationSpeed: 100}), 0, String(bad))
    }
})

test("MotionNumber and MotionColor bind alwaysRunToEnd to Motion.runsToEnd(resolvedToken)", () => {
    for (const file of ["MotionNumber.qml", "MotionColor.qml"]) {
        const qml = readFileSync(new URL("../" + file, import.meta.url), "utf8")
        assert.match(qml, /^\s*alwaysRunToEnd:\s*Motion\.runsToEnd\(root\.resolvedToken\)\s*$/m, file)
        assert.match(qml, /readonly property string resolvedToken:\s*Motion\.token\(root\.token\)\s*\?/, file)
    }
    for (const [name, token] of Object.entries(TOKENS)) {
        assert.equal(motion.runsToEnd(name), token.runToEnd === true, name)
    }
    for (const bad of ["missing", "constructor", "", null, undefined, 12]) {
        assert.equal(motion.runsToEnd(bad), false, String(bad))
    }
})

test("Novos tokens seguem Caelestia e respeitam movimento e velocidade", () => {
    assert.deepEqual(plain(motion.curve("expressiveFastEffects")), [0.31, 0.94, 0.34, 1, 1, 1])
    assert.deepEqual(plain(motion.curve("expressiveSlowEffects")), [0.34, 0.88, 0.34, 1, 1, 1])
    assert.equal(motion.ms("standardSmall", {animationSpeed: 200}), 100)
    assert.equal(motion.ms("standardSmall", {animationSpeed: 50}), 400)
    assert.equal(motion.ms("standardExtraLarge", {animationSpeed: 50}), 2000)
    assert.equal(motion.ms("expressiveFastEffects", {animationSpeed: 200}), 75)
    assert.equal(motion.ms("expressiveSlowEffects", {animationSpeed: 200}), 150)
    assert.deepEqual(plain(motion.token("standardNormal")), {ms: 400, curve: "standard", runToEnd: true})
    for (const name of ["standardSmall", "standardNormal", "standardLarge", "standardExtraLarge",
        "expressiveFastEffects", "expressiveSlowEffects"]) {
        assert.ok(motion.curveFor(name, "", "standard"), name)
        assert.equal(motion.ms(name, {motion: false}), 0, name)
    }
})

test("Superfícies principais usam MotionNumber/MotionColor em vez de OutCubic ad-hoc", () => {
    for (const file of ["AppDock.qml", "AppStrip.qml", "ConnectionPicker.qml", "ShellTip.qml", "SettingsButton.qml", "CompositorSettings.qml", "HyprPreviewCard.qml"]) {
        const qml = readFileSync(new URL("../" + file, import.meta.url), "utf8")
        assert.doesNotMatch(qml, /Easing\.OutCubic/, file)
        assert.match(qml, /Motion(?:Number|Color)/, file)
    }
    const tip = readFileSync(new URL("../ShellTip.qml", import.meta.url), "utf8")
    const timing = tip.match(/base:\s*fadeBehavior\.targetValue > 0 \? (\d+) : (\d+)/)
    assert.ok(timing && Number(timing[2]) < Number(timing[1]), "ShellTip exit must be faster than enter")
    const note = readFileSync(new URL("../../docs/superpowers/notes/2026-12-20-motion-research.md", import.meta.url), "utf8")
    for (const needle of ["caelestia-dots/shell", "2b5eb204", "noctalia-dev/noctalia-shell", "e56a9db5",
        "expressiveFastEffects", "75/150/300/450/750"]) assert.ok(note.includes(needle), needle)
})

test("ThemeLab nine-scheme selector wraps in two rows inside the 540x233 plate", () => {
    const source = readFileSync(new URL("../ThemeLab.qml", import.meta.url), "utf8")
    const schemes = ["tonal-spot", "expressive", "vibrant", "fidelity", "content", "rainbow", "neutral", "fruit-salad", "monochrome"]
    const labels = {
        "tonal-spot": ["Tonal", "Tonal"],
        "expressive": ["Expressivo", "Expressive"],
        "vibrant": ["Vibrante", "Vibrant"],
        "fidelity": ["Fiel", "Faithful"],
        "content": ["Natural", "Natural"],
        "rainbow": ["Íris", "Iris"],
        "neutral": ["Neutro", "Neutral"],
        "fruit-salad": ["Frutas", "Fruits"],
        "monochrome": ["Monocromático", "Monochrome"]
    }
    const map = source.match(/readonly property var schemeWidths:\s*\(\{([\s\S]*?)\}\)/)
    assert.ok(map, "schemeWidths map")
    const widths = {}
    for (const value of schemes) {
        const entry = map[1].match(new RegExp('"' + value + '"\\s*:\\s*(\\d+)'))
        assert.ok(entry, "width for " + value)
        widths[value] = Number(entry[1])
    }
    function block(needle) {
        let from = 0
        while (true) {
            const at = source.indexOf("Flow {", from)
            assert.notEqual(at, -1, "Flow block containing " + needle)
            let depth = 0
            for (let i = at + "Flow {".length - 1; i < source.length; ++i) {
                if (source[i] === "{") depth++
                else if (source[i] === "}" && --depth === 0) {
                    const text = source.slice(at, i + 1)
                    if (text.includes(needle)) return text
                    break
                }
            }
            from = at + "Flow {".length
        }
    }
    const flow = block("ui.schemeWidths[modelData.value]")
    assert.match(flow, /x:\s*14;\s*y:\s*158;\s*width:\s*512;\s*spacing:\s*4\b/)
    assert.match(flow, /model:\s*ui\.model\.schemes\b/)
    assert.match(flow, /title:\s*modelData\.label;\s*label:\s*title\b/)
    assert.match(flow, /active:\s*ui\.model\.selectedScheme\s*===\s*modelData\.value\b/)
    assert.match(flow, /width:\s*ui\.schemeWidths\[modelData\.value\]\s*\|\|\s*94\b/)
    assert.match(flow, /height:\s*32\b/)
    assert.match(flow, /ui\.model\.selectedScheme\s*=\s*modelData\.value/)
    assert.match(flow, /ui\.preferences\.setPaletteFollowing\(true\)/)
    assert.doesNotMatch(flow, /label:\s*"/, "labels stay sourced from ui.model.schemes")

    // Flow arithmetic: x=14, y=158, width=512, spacing=4, height=32 inside 540x233.
    const X = 14, Y = 158, WIDTH = 512, GAP = 4, HEIGHT = 32
    let x = 0, y = 0
    const placed = []
    for (const value of schemes) {
        const w = widths[value]
        assert.ok(Number.isInteger(w) && w > 0, value)
        for (const label of labels[value]) {
            assert.ok(w >= Math.ceil(label.length * 8.5 + 24), value + " fits " + label)
        }
        if (x > 0 && x + GAP + w > WIDTH) { x = 0; y += HEIGHT + GAP }
        if (x > 0) x += GAP
        placed.push({value, x: X + x, y: Y + y, w, h: HEIGHT})
        x += w
    }
    assert.deepEqual([...new Set(placed.map(item => item.y))], [158, 194])
    assert.equal(placed.filter(item => item.y === 158).length, 5)
    assert.equal(placed.filter(item => item.y === 194).length, 4)
    for (const rowY of [158, 194]) {
        const row = placed.filter(item => item.y === rowY)
        assert.equal(row[0].x, X)
        assert.equal(row.at(-1).x + row.at(-1).w, X + WIDTH)
    }
    for (const item of placed) {
        assert.ok(item.x >= 0 && item.y >= 0, item.value)
        assert.ok(item.x + item.w <= 540, item.value + " inside plate width")
        assert.ok(item.y + item.h <= 233, item.value + " inside plate height")
    }
    for (let i = 0; i < placed.length; ++i) {
        for (let j = i + 1; j < placed.length; ++j) {
            const a = placed[i], b = placed[j]
            const overlap = a.x < b.x + b.w && b.x < a.x + a.w && a.y < b.y + b.h && b.y < a.y + a.h
            assert.equal(overlap, false, a.value + " overlaps " + b.value)
        }
    }
})
