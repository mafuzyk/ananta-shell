// Run with: node --jitless --max-old-space-size=48 --test tests/test_level_readings.mjs
// Pure JS and static checks only: no compositor, devices, processes or network.
import test from "node:test"
import assert from "node:assert/strict"
import { readFileSync } from "node:fs"
import { runInNewContext } from "node:vm"

const read = path => readFileSync(new URL(path, import.meta.url), "utf8")
const jsSource = read("../LevelReadings.js")
const qmlSource = read("../LevelOsd.qml")
const translationsSource = read("../Translations.js")

const R = {}
runInNewContext(jsSource, R, { filename: "LevelReadings.js" })
const translations = {}
runInNewContext(translationsSource, translations, { filename: "Translations.js" })
const catalog = runInNewContext("en", translations)

const screens = [[800, 600], [1024, 768], [1920, 1080], [3840, 2160], [320, 240]]
const styles = ["pill", "panel", "minimal"]
const families = ["material", "breeze", "yaru", "fluent", "apple"]
const places = ["top", "bottom", "left", "right", "center"]

function setup(overrides) {
    return Object.assign({}, overrides)
}

test("helpers exist and stay plain Qt 6 QML JS", () => {
    for (const name of [
        "config", "screenName", "outputName", "activeOutputName", "previewOutputName", "belongsToOutput",
        "normalizeKind", "nextPreviewKind", "percentOfVolume", "sanitizePercent",
        "fraction", "readAudio", "readBrightness", "sameSnapshot", "transition",
        "glyphFor", "channels", "luminance", "contrastRatio", "foregroundFor",
        "fitAccent", "ensureContrast", "withAlpha", "mix", "metrics", "placement"
    ]) assert.equal(typeof R[name], "function", "missing " + name)
    assert.equal(/^\s*\.pragma\b/m.test(jsSource), false)
    assert.equal(/^\s*(?:export|import)\b/m.test(jsSource), false)
    assert.equal(/\beval\s*\(/.test(jsSource), false)
    assert.equal(/\bnew\s+Function\b/.test(jsSource), false)
    assert.equal(R.DEFAULTS.timeout, 1500)
    assert.equal(R.PREVIEW_FALLBACK, 50)
    for (const name of ["QUIET_MS", "CONFIRM_MS", "ENTER_MS", "EXIT_MS", "FILL_MS"])
        assert.ok(R[name] > 0 && R[name] <= 500, name)
    assert.ok(R.CONFIRM_DELTA > 0 && R.CONFIRM_DELTA < 100)
})

test("config reads every documented setup field with defaults and limits", () => {
    const defaults = R.config({})
    assert.deepEqual(JSON.parse(JSON.stringify(defaults)), {
        enabled: true, place: "bottom", style: "pill", margin: 38, timeout: 1500,
        scale: 100, percent: true, audio: true, mic: true, brightness: true, allOutputs: false
    })
    assert.deepEqual(JSON.parse(JSON.stringify(R.config(null))), JSON.parse(JSON.stringify(defaults)))
    assert.deepEqual(JSON.parse(JSON.stringify(R.config("broken"))), JSON.parse(JSON.stringify(defaults)))
    for (const key of ["osdEnabled", "osdPlace", "osdStyle", "osdMargin", "osdTimeout", "osdScale",
        "osdPercent", "osdAudio", "osdMic", "osdBrightness", "osdAllOutputs"])
        assert.ok(jsSource.includes(key), "LevelReadings.js must read " + key)

    const custom = R.config(setup({
        osdEnabled: false, osdPlace: "left", osdStyle: "panel", osdMargin: 12, osdTimeout: 3200,
        osdScale: 130, osdPercent: false, osdAudio: false, osdMic: false, osdBrightness: false,
        osdAllOutputs: true
    }))
    assert.deepEqual(JSON.parse(JSON.stringify(custom)), {
        enabled: false, place: "left", style: "panel", margin: 12, timeout: 3200,
        scale: 130, percent: false, audio: false, mic: false, brightness: false, allOutputs: true
    })
    for (const place of ["top", "bottom", "left", "right", "center"])
        assert.equal(R.config({ osdPlace: place }).place, place)
    for (const style of styles) assert.equal(R.config({ osdStyle: style }).style, style)

    assert.equal(R.config({ osdPlace: "diagonal" }).place, "bottom")
    assert.equal(R.config({ osdStyle: "fancy" }).style, "pill")
    assert.equal(R.config({ osdMargin: -5 }).margin, 0)
    assert.equal(R.config({ osdMargin: 999 }).margin, 120)
    assert.equal(R.config({ osdMargin: 38.6 }).margin, 39)
    assert.equal(R.config({ osdMargin: "40" }).margin, 38)
    assert.equal(R.config({ osdMargin: NaN }).margin, 38)
    assert.equal(R.config({ osdTimeout: 100 }).timeout, 500)
    assert.equal(R.config({ osdTimeout: 99000 }).timeout, 6000)
    assert.equal(R.config({ osdTimeout: 1500.4 }).timeout, 1500)
    assert.equal(R.config({ osdScale: 10 }).scale, 60)
    assert.equal(R.config({ osdScale: 500 }).scale, 160)
    assert.equal(R.config({ osdEnabled: "false" }).enabled, true)
    assert.equal(R.config({ osdPercent: 0 }).percent, true)
    assert.equal(R.config({ osdAllOutputs: 1 }).allOutputs, false)
    assert.equal(R.config({ osdEnabled: false, osdPercent: false, osdAudio: false }).enabled, false)
})

test("output routing follows the named output and the active monitor", () => {
    assert.equal(R.outputName(null), "")
    assert.equal(R.outputName("DP-1"), "DP-1")
    assert.equal(R.outputName({ name: "HDMI-A-1" }), "HDMI-A-1")
    assert.equal(R.outputName({ name: 7 }), "")
    assert.equal(R.screenName({ name: "eDP-1", width: 1920, height: 1080 }), "eDP-1")

    assert.equal(R.activeOutputName({ screens: [{ name: "DP-2" }] }, { name: "DP-1" },
        { name: "eDP-1" }, "DP-3"), "DP-2")
    assert.equal(R.activeOutputName(null, { name: "DP-1" }, { name: "eDP-1" }, "DP-3"), "DP-1")
    assert.equal(R.activeOutputName({ screens: [] }, null, { name: "eDP-1" }, "DP-3"), "eDP-1")
    assert.equal(R.activeOutputName(null, null, null, { name: "DP-3" }), "DP-3")
    assert.equal(R.activeOutputName(null, null, null, null), "")
    // Explicit previews prefer the shell's current output over the focused window.
    assert.equal(R.previewOutputName({ name: "DP-1" }, { screens: [{ name: "DP-2" }] }, { name: "eDP-1" }, "DP-3"), "DP-1")
    assert.equal(R.previewOutputName(null, { screens: [{ name: "DP-2" }] }, { name: "eDP-1" }, "DP-3"), "DP-2")
    assert.equal(R.previewOutputName(null, null, { name: "eDP-1" }, "DP-3"), "eDP-1")
    assert.equal(R.previewOutputName(null, null, null, { name: "DP-3" }), "DP-3")
    assert.equal(R.previewOutputName(null, null, null, null), "")

    assert.equal(R.belongsToOutput(true, "DP-2", "DP-1"), true)
    assert.equal(R.belongsToOutput(false, "DP-1", "DP-1"), true)
    assert.equal(R.belongsToOutput(false, "DP-2", "DP-1"), false)
    assert.equal(R.belongsToOutput(false, "DP-2", ""), true)
})

test("preview kinds accept aliases and cycle through the enabled ones", () => {
    for (const alias of ["output", "audio", "volume", "Volume", " speaker "]) assert.equal(R.normalizeKind(alias), "output")
    for (const alias of ["mic", "microphone", "microfone", "input"]) assert.equal(R.normalizeKind(alias), "mic")
    for (const alias of ["brightness", "light", "display", "brilho"]) assert.equal(R.normalizeKind(alias), "brightness")
    for (const alias of ["", "all", "wifi", null, 42]) assert.equal(R.normalizeKind(alias), "")

    const all = { audio: true, mic: true, brightness: true }
    assert.equal(R.nextPreviewKind("", all), "output")
    assert.equal(R.nextPreviewKind("output", all), "mic")
    assert.equal(R.nextPreviewKind("mic", all), "brightness")
    assert.equal(R.nextPreviewKind("brightness", all), "output")
    assert.equal(R.nextPreviewKind("output", { audio: true, mic: false, brightness: true }), "brightness")
    assert.equal(R.nextPreviewKind("brightness", { audio: true, mic: false, brightness: true }), "output")
    assert.equal(R.nextPreviewKind("", { audio: false, mic: true, brightness: false }), "mic")
    assert.equal(R.nextPreviewKind("mic", { audio: false, mic: false, brightness: false }), "brightness")
})

test("device snapshots are read-only and validate availability", () => {
    const valid = { ready: true, audio: { volume: 0.6, muted: false } }
    assert.deepEqual(JSON.parse(JSON.stringify(R.readAudio(valid))), { valid: true, percent: 60, muted: false })
    assert.equal(R.readAudio({ ready: true, audio: { volume: 1.25, muted: true } }).percent, 125)
    assert.equal(R.readAudio({ ready: true, audio: { volume: 1.25, muted: true } }).muted, true)
    assert.equal(R.readAudio({ audio: { volume: 0.3 } }).valid, true)
    assert.equal(R.readAudio({ ready: false, audio: { volume: 0.5, muted: false } }).valid, false)
    assert.equal(R.readAudio({ audio: { volume: NaN } }).valid, false)
    assert.equal(R.readAudio({ audio: { volume: "0.5" } }).valid, false)
    assert.equal(R.readAudio({}).valid, false)
    assert.equal(R.readAudio(null).valid, false)
    assert.equal(R.readAudio(undefined).valid, false)

    assert.equal(R.percentOfVolume(-1), 0)
    assert.equal(R.percentOfVolume(0.004), 0)
    assert.equal(R.percentOfVolume(0.456), 46)
    assert.equal(R.percentOfVolume(12), 999)
    assert.equal(R.percentOfVolume(undefined), 0)

    assert.deepEqual(JSON.parse(JSON.stringify(R.readBrightness({ brightness: 42.4 }))),
        { valid: true, percent: 42, muted: false })
    assert.equal(R.readBrightness({ brightness: 0 }).valid, true)
    assert.equal(R.readBrightness({ brightness: 0 }).percent, 0)
    assert.equal(R.readBrightness({ brightness: 150 }).percent, 100)
    assert.equal(R.readBrightness({ brightness: -1 }).valid, false)
    assert.equal(R.readBrightness({ brightness: "50" }).valid, false)
    assert.equal(R.readBrightness(null).valid, false)

    assert.equal(R.sanitizePercent(38.6), 39)
    assert.equal(R.sanitizePercent(-3), 0)
    assert.equal(R.sanitizePercent(1200), 999)
    assert.equal(R.sanitizePercent(NaN), 0)
    assert.equal(R.sameSnapshot({ percent: 40, muted: false }, { percent: 40, muted: false }), true)
    assert.equal(R.sameSnapshot({ percent: 40, muted: false }, { percent: 41, muted: false }), false)
    assert.equal(R.sameSnapshot({ percent: 40, muted: false }, { percent: 40, muted: true }), false)
    assert.equal(R.sameSnapshot(null, { percent: 40, muted: false }), false)

    for (const call of [() => R.readAudio(valid), () => R.readBrightness({ brightness: 10 })]) {
        const snapshot = call()
        assert.equal(snapshot.volume, undefined)
        assert.equal(snapshot.brightness, undefined)
    }
    assert.equal(valid.audio.volume, 0.6)
    assert.equal(valid.audio.muted, false)
    assert.equal(Object.keys(valid).length, 2)
})

test("peak attenuation absorbs transient jumps and confirms persistent ones", () => {
    const base = { valid: true, percent: 40, muted: false }
    const snapshot = (percent, muted = false) => ({ valid: true, percent, muted })

    assert.equal(R.transition(null, null, snapshot(40)).action, "baseline")
    assert.equal(R.transition(null, null, null).action, "ignore")
    assert.equal(R.transition(base, null, snapshot(40)).action, "ignore")
    assert.equal(R.transition(base, snapshot(95), snapshot(40)).action, "absorb")
    assert.equal(R.transition(base, null, snapshot(45)).action, "commit")
    assert.equal(R.transition(base, null, snapshot(80)).action, "commit")
    assert.equal(R.transition(base, null, snapshot(81)).action, "confirm")
    assert.equal(R.transition(base, null, snapshot(0)).action, "commit")
    assert.equal(R.transition(snapshot(90), null, snapshot(40)).action, "confirm")
    assert.equal(R.transition(base, null, snapshot(95, true)).action, "commit")
    assert.equal(R.transition(base, snapshot(95), snapshot(95)).action, "wait")
    assert.equal(R.transition(base, snapshot(95), snapshot(100)).action, "confirm")
    assert.equal(R.transition(base, snapshot(95), snapshot(50)).action, "commit")
    assert.equal(R.transition(base, snapshot(95), snapshot(60, true)).action, "commit")

    const confirmed = R.transition(base, null, snapshot(120.4, 0))
    assert.equal(confirmed.action, "confirm")
    assert.deepEqual(JSON.parse(JSON.stringify(confirmed.snapshot)), { valid: true, percent: 120, muted: false })
    const muteCommit = R.transition(base, null, snapshot(120.4, 1))
    assert.equal(muteCommit.action, "commit")
    assert.deepEqual(JSON.parse(JSON.stringify(muteCommit.snapshot)), { valid: true, percent: 120, muted: true })

    // A spike that reverts inside the confirmation window never commits.
    let baseline = snapshot(30)
    let pending = null
    const actions = []
    for (const value of [snapshot(30), snapshot(95), snapshot(95), snapshot(30), snapshot(30)]) {
        const result = R.transition(baseline, pending, value)
        actions.push(result.action)
        if (result.action === "confirm") pending = result.snapshot
        else if (result.action === "commit" || result.action === "baseline") { baseline = result.snapshot; pending = null }
        else if (result.action === "absorb") pending = null
    }
    assert.deepEqual(actions, ["ignore", "confirm", "wait", "absorb", "ignore"])
    assert.equal(baseline.percent, 30)

    // A persistent jump commits after the confirmation timer re-reads it.
    const jump = R.transition(baseline, null, snapshot(95))
    assert.equal(jump.action, "confirm")
    assert.equal(R.transition(baseline, jump.snapshot, snapshot(95)).action, "wait")
    baseline = jump.snapshot
    assert.equal(baseline.percent, 95)
})

test("glyphs map every kind and state to bundled symbol ligatures", () => {
    assert.equal(R.glyphFor("output", 70, false), "volume_up")
    assert.equal(R.glyphFor("output", 50, false), "volume_up")
    assert.equal(R.glyphFor("output", 49, false), "volume_down")
    assert.equal(R.glyphFor("output", 0, false), "volume_off")
    assert.equal(R.glyphFor("output", 70, true), "volume_off")
    assert.equal(R.glyphFor("mic", 70, false), "mic")
    assert.equal(R.glyphFor("mic", 70, true), "mic_off")
    assert.equal(R.glyphFor("brightness", 0, false), "brightness_6")
    assert.equal(R.glyphFor("brightness", 80, true), "brightness_6")
})

test("colors keep text and accent contrast over the OSD plate", () => {
    assert.deepEqual(Array.from(R.channels("#ff8000")), [255, 128, 0])
    assert.deepEqual(Array.from(R.channels("#80ff8000")), [255, 128, 0])
    assert.deepEqual(Array.from(R.channels("#f80")), [255, 136, 0])
    assert.deepEqual(Array.from(R.channels({ r: 0.5, g: 1, b: 0 })), [128, 255, 0])
    assert.deepEqual(Array.from(R.channels({ r: 255, g: 128, b: 0 })), [255, 128, 0])

    assert.ok(Math.abs(R.luminance("#ffffff") - 1) < 1e-9)
    assert.ok(Math.abs(R.luminance("#000000")) < 1e-9)
    assert.ok(Math.abs(R.contrastRatio("#ffffff", "#000000") - 21) < 1e-9)
    assert.equal(R.foregroundFor("#ffffff"), "#11151c")
    assert.equal(R.foregroundFor("#000000"), "#ffffff")
    for (const background of ["#08080d", "#202227", "#f0f4f9", "#292e31", "#eff0f1", "#777777", "#e95420"])
        assert.ok(R.contrastRatio(R.foregroundFor(background), background) >= 4.5, background)

    for (const [accent, plate] of [["#3daee9", "#eff0f1"], ["#e95420", "#131313"], ["#c5baff", "#08080d"],
        ["#60cdff", "#202227"], ["#0a84ff", "#202021"]]) {
        assert.ok(R.contrastRatio(R.fitAccent(accent, plate, 3), plate) >= 3, accent + " on " + plate)
        assert.equal(R.fitAccent(accent, plate, 3).length, 7)
    }
    assert.equal(R.fitAccent("#3daee9", "#292e31", 3), "#3daee9")
    assert.ok(R.contrastRatio(R.ensureContrast("#333333", "#202227", 4.5), "#202227") >= 4.5)
    assert.equal(R.ensureContrast("#f6f6f7", "#202227", 4.5), "#f6f6f7")

    assert.equal(R.withAlpha("#ff8000", 1), "#ffff8000")
    assert.equal(R.withAlpha("#ff8000", 0.5), "#80ff8000")
    assert.equal(R.withAlpha("#ff8000", 0), "#00ff8000")
    assert.equal(R.mix("#000000", "#ffffff", 0.5), "#808080")
    assert.equal(R.mix("#000000", "#ffffff", 0), "#000000")
    assert.equal(R.mix("#000000", "#ffffff", 1), "#ffffff")
})

test("metrics hold from 800x600 to 4K at every scale, style and family", () => {
    assert.equal(R.metrics(R.config({}), "material", 0, 0).width,
        R.metrics(R.config({}), "material", 800, 600).width)

    for (const style of styles) for (const family of families)
        for (const scale of [60, 80, 100, 130, 160]) for (const [aw, ah] of screens) {
            const cfg = R.config({ osdStyle: style, osdScale: scale })
            const m = R.metrics(cfg, family, aw, ah)
            const label = [style, family, scale, aw, ah].join("/")
            assert.equal(m.style, style, label)
            assert.equal(m.family, family, label)
            assert.ok(m.width >= 1 && m.width <= Math.max(80, aw - 24), label + " width " + m.width)
            assert.ok(m.height >= 1 && m.height <= Math.max(40, ah - 24), label + " height " + m.height)
            assert.ok(m.width <= aw && m.height <= ah, label + " fits output")
            assert.ok(m.radius >= 0 && m.radius <= Math.round(m.height / 2), label + " radius " + m.radius)
            assert.ok(m.titleSize >= 11 && m.valueSize >= 13 && m.glyphSize >= 13, label + " fonts")
            assert.ok(m.barH >= 3 && m.barGap >= 4, label + " bar")
            assert.ok(m.padX >= 1 && m.padY >= 1 && m.gap >= 1 && m.iconBox >= 1, label + " padding")
            assert.equal(m.borderWidth, family === "material" ? 0 : 1, label)
            assert.equal(m.chipVisible, family !== "breeze" && style !== "minimal", label)
            assert.ok(m.chipRadius >= 2 && m.chipRadius <= Math.round(m.iconBox / 2), label + " chip")
        }

    const at100 = (style, family) => R.metrics(R.config({ osdStyle: style }), family, 1920, 1080)
    assert.equal(at100("pill", "material").width, 356)
    assert.equal(at100("panel", "material").width, 392)
    assert.equal(at100("minimal", "material").width, 304)
    assert.equal(at100("pill", "material").radius, 36)
    assert.ok(at100("pill", "fluent").radius < at100("pill", "material").radius)
    assert.ok(at100("pill", "apple").radius < at100("pill", "material").radius)
    assert.ok(at100("panel", "material").radius > at100("panel", "breeze").radius)
    const big = R.metrics(R.config({ osdScale: 160 }), "material", 800, 600)
    assert.equal(big.width, 570)
    assert.equal(big.height, 115)
    assert.equal(R.metrics(R.config({}), "unknown-family", 1920, 1080).family, "material")
    assert.equal(R.metrics(R.config({}), "material", NaN, -5).width, 356)
})

test("placement stays inside the output for every edge, margin and resolution", () => {
    for (const place of places) for (const margin of [0, 38, 120]) for (const [aw, ah] of screens)
        for (const style of styles) for (const scale of [60, 160]) {
            const cfg = R.config({ osdStyle: style, osdScale: scale, osdPlace: place, osdMargin: margin })
            const m = R.metrics(cfg, "material", aw, ah)
            const pos = R.placement(place, aw, ah, m.width, m.height, margin)
            const label = [place, margin, aw, ah, style, scale].join("/")
            assert.ok(Number.isInteger(pos.x) && Number.isInteger(pos.y), label)
            assert.ok(pos.x >= 0 && pos.y >= 0, label + " origin " + JSON.stringify(pos))
            assert.ok(pos.x + m.width <= aw, label + " right " + JSON.stringify(pos))
            assert.ok(pos.y + m.height <= ah, label + " bottom " + JSON.stringify(pos))
            if (place === "top") assert.equal(pos.y, Math.min(margin, ah - m.height), label)
            if (place === "bottom") assert.equal(pos.y, Math.max(0, ah - m.height - margin), label)
            if (place === "left") assert.equal(pos.x, Math.min(margin, aw - m.width), label)
            if (place === "right") assert.equal(pos.x, Math.max(0, aw - m.width - margin), label)
            if (place === "top" || place === "bottom" || place === "center")
                assert.ok(Math.abs(pos.x - (aw - m.width) / 2) <= 0.5, label + " centered x")
            if (place === "left" || place === "right" || place === "center")
                assert.ok(Math.abs(pos.y - (ah - m.height) / 2) <= 0.5, label + " centered y")
        }

    const center = R.placement("center", 800, 600, 356, 72, 120)
    assert.deepEqual(JSON.parse(JSON.stringify(center)), { x: 222, y: 264 })
    const bottom = R.placement("bottom", 800, 600, 356, 72, 38)
    assert.deepEqual(JSON.parse(JSON.stringify(bottom)), { x: 222, y: 490 })
    const right = R.placement("right", 800, 600, 356, 72, 38)
    assert.deepEqual(JSON.parse(JSON.stringify(right)), { x: 406, y: 264 })
    assert.deepEqual(JSON.parse(JSON.stringify(R.placement("invalid", 800, 600, 356, 72, 38))),
        JSON.parse(JSON.stringify(bottom)))
    assert.deepEqual(JSON.parse(JSON.stringify(R.placement("top", 800, 600, 356, 72, 500))),
        JSON.parse(JSON.stringify(R.placement("top", 800, 600, 356, 72, 120))))
})

test("LevelOsd.qml keeps the visual-only contract", () => {
    const imports = [...qmlSource.matchAll(/^\s*import\s+(.+)$/gm)].map(m => m[1].trim())
    assert.deepEqual(imports, ["QtQuick", "\"LevelReadings.js\" as LevelReadings", "\"Motion.js\" as Motion", "\"IndicatorEvents.js\" as Events"])
    const watcher = readFileSync(new URL("../IndicatorWatch.qml", import.meta.url), "utf8")
    assert.doesNotMatch(watcher, /\b(?:Loader|Process|Shortcut|IpcHandler|MouseArea|PanelWindow|Quickshell)\b/)

    assert.match(qmlSource, /\brequired\s+property\s+var\s+tools\b/)
    assert.match(qmlSource, /\brequired\s+property\s+var\s+output\b/)
    assert.match(qmlSource, /\breadonly\s+property\s+bool\s+showing\s*:\s*open\s*\|\|\s*reveal\s*>\s*0\b/)
    assert.match(qmlSource, /\breadonly\s+property\s+bool\s+observing\b/)
    assert.match(qmlSource, /\bproperty\s+bool\s+sample\b/)
    assert.match(qmlSource, /\bproperty\s+string\s+kind\b/)
    assert.match(qmlSource, /\bfunction\s+preview\s*\(\s*\w+\s*:\s*string\s*\)\s*:\s*void\b/)

    assert.match(qmlSource, /\bDesktopSurface\s*\{/)
    assert.match(qmlSource, /theme:\s*osd\.tools\.theme/)
    assert.match(qmlSource, /name:\s*osd\.prefs\s*\?\s*osd\.prefs\.controlsTheme\s*:\s*"material"/)
    assert.equal((qmlSource.match(/\bprefs\.millis\(LevelReadings\./g) || []).length, 3)
    assert.match(qmlSource, /osd\.prefs\s*\?\s*osd\.prefs\.controlsTheme/)
    assert.match(qmlSource, /LevelReadings\.config\(setup\)/)
    assert.match(qmlSource, /LevelReadings\.placement\(/)
    assert.match(qmlSource, /I18n\.t\("Volume"\)/)
    assert.match(qmlSource, /I18n\.t\("Microfone"\)/)
    assert.match(qmlSource, /I18n\.t\("Brilho"\)/)
    assert.match(qmlSource, /I18n\.t\("Silenciar"\)/)

    for (const forbidden of [
        /\bProcess\s*\{/, /\bIpcHandler\b/, /\bPanelWindow\b/, /\bFloatingWindow\b/,
        /\bShellRoot\b/, /\bScope\s*\{/, /\bexecDetached\b/, /\bQuickshell\b/,
        /\bPipewire\b/, /\bPwObjectTracker\b/, /\bMouseArea\b/, /\bKeys\./,
        /\bShortcut\b/, /\bWlrLayershell\b/, /\bWlrLayer\b/, /\bRegion\s*\{/,
        /\bLazyLoader\b/, /\bLoader\s*\{/
    ]) assert.equal(forbidden.test(qmlSource), false, "forbidden construct " + forbidden)

    assert.equal(/\.volume\s*=[^=]/.test(qmlSource), false)
    assert.equal(/\.muted\s*=[^=]/.test(qmlSource), false)
    assert.equal(/\.light\s*\(/.test(qmlSource), false)
    assert.equal(/\.brightness\s*=[^=]/.test(qmlSource), false)
    assert.equal(/\.volume\s*=[^=]/.test(jsSource), false)
    assert.equal(/\.muted\s*=[^=]/.test(jsSource), false)
    assert.equal(/\.brightness\s*=[^=]/.test(jsSource), false)

    // PwNodeAudio notifies volume as volumesChanged; muted uses mutedChanged.
    assert.equal((qmlSource.match(/function onVolumesChanged\(\): void \{ osd\.(?:output|mic)Event\(\) \}/g) || []).length, 2)
    assert.equal(/onVolumeChanged/.test(qmlSource), false)
    assert.equal((qmlSource.match(/function onMutedChanged\(\): void \{ osd\.(?:output|mic)Event\(\) \}/g) || []).length, 2)
    assert.equal((qmlSource.match(/function onBrightnessChanged\(\): void \{ osd\.lightEvent\(\) \}/g) || []).length, 1)

    const targets = [...qmlSource.matchAll(/^\s*target:\s*([^\n]+)/gm)].map(m => m[1].trim())
    assert.deepEqual(targets, ["osd.observing ? osd.sinkAudio : null", "osd.observing ? osd.micAudio : null",
        "osd.observing ? osd.device : null", "osd"])
    for (const timer of ["timeoutTimer", "confirmTimer", "quietTimer"])
        assert.match(qmlSource, new RegExp("id:\\s*" + timer))

    // A JS function must never shadow the change signal of a property.
    const propNames = [...qmlSource.matchAll(/\bproperty\s+(?:bool|int|real|string|var|color)\s+(\w+)/g)].map(m => m[1])
    // Signal handlers inside the three Connections blocks may share names.
    const funcNames = [...qmlSource.matchAll(/\bfunction\s+(\w+)\s*\(/g)].map(m => m[1])
        .filter(name => !/^on[A-Z]/.test(name))
    for (const property of propNames)
        assert.equal(funcNames.includes(property + "Changed"), false, "shadows signal of " + property)
    assert.equal(new Set(funcNames).size, funcNames.length, "duplicate function name")
    for (const style of styles) assert.ok(qmlSource.includes('"' + style + '"'), "style " + style)
    for (const family of families) assert.ok(qmlSource.includes('"' + family + '"'), "family " + family)
    // No raw caption literals: every visible string goes through I18n.t or bindings.
    assert.equal(/\b(?:text|title|label|caption|hint|placeholderText|Accessible\.(?:name|description))\s*:\s*"/.test(qmlSource), false)
    assert.equal(/\bQt\.format(?:Time|Date)\b/.test(qmlSource), false)
})

test("translations cover every literal used by LevelOsd.qml", () => {
    for (const match of qmlSource.matchAll(/\bI18n\.t\(\s*("(?:[^"\\]|\\.)*")/g)) {
        const key = JSON.parse(match[1])
        assert.ok(Object.hasOwn(catalog, key), "missing English translation for " + JSON.stringify(key))
        assert.equal(translations.translate("pt-BR", key), key)
        assert.ok(catalog[key].trim().length > 0)
    }
    assert.equal(translations.translate("en", "Volume"), "Volume")
    assert.equal(translations.translate("en", "Microfone"), "Microphone")
    assert.equal(translations.translate("en", "Brilho"), "Brightness")
})

test("QML source has balanced delimiters outside strings and comments", () => {
    let depth = { "{": 0, "(": 0, "[": 0 }
    const closers = { "}": "{", ")": "(", "]": "[" }
    let inString = false, inLineComment = false, escaped = false
    for (let i = 0; i < qmlSource.length; ++i) {
        const ch = qmlSource[i], next = qmlSource[i + 1]
        if (inLineComment) { if (ch === "\n") inLineComment = false; continue }
        if (inString) {
            if (escaped) escaped = false
            else if (ch === "\\") escaped = true
            else if (ch === "\"") inString = false
            continue
        }
        if (ch === "/" && next === "/") { inLineComment = true; ++i; continue }
        if (ch === "\"") { inString = true; continue }
        if (Object.hasOwn(depth, ch)) depth[ch] += 1
        else if (Object.hasOwn(closers, ch)) {
            depth[closers[ch]] -= 1
            assert.ok(depth[closers[ch]] >= 0, "unbalanced " + ch + " at " + i)
        }
    }
    assert.equal(inString, false)
    assert.deepEqual(depth, { "{": 0, "(": 0, "[": 0 })
})
