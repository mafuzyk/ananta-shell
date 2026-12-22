// Focused static and contrast checks for the themed launcher surfaces.
// Run from laboratorio with:
//   env -i HOME=/nonexistent PATH=/usr/bin:/bin LC_ALL=C.UTF-8 MAFU_NESTED=1 \
//     node --jitless --test tests/test_launcher_ui.mjs
// No Qt runtime, display, session, network, IPC or personal data.
import test from "node:test"
import assert from "node:assert/strict"
import {readFileSync} from "node:fs"
import {runInNewContext} from "node:vm"

const read = name => readFileSync(new URL("../" + name, import.meta.url), "utf8")
const owned = ["ClassicLauncher", "AppBrowser", "Launcher", "LauncherSearch", "LauncherGrid",
    "LauncherTabs", "Overview", "SpaceLauncher", "SystemSearch"]
const files = Object.fromEntries(owned.map(name => [name, read(name + ".qml")]))
const looks = {}
runInNewContext(read("Looks.js"), looks)

// Minimal opaque/alpha hex color helpers matching Qt.alpha/Qt.tint on the
// opaque palette colors used by the shell and the TH04 matrix.
function parse(value) {
    const m = /^#([0-9a-f]{2})?([0-9a-f]{6})$/i.exec(String(value).trim())
    assert.ok(m, "expected hex color, got " + value)
    const rgb = [0, 2, 4].map(i => parseInt(m[2].slice(i, i + 2), 16))
    return {r: rgb[0], g: rgb[1], b: rgb[2], a: m[1] ? parseInt(m[1], 16) / 255 : 1}
}
function format(r, g, b, a) {
    const rgb = [r, g, b].map(v => Math.max(0, Math.min(255, Math.round(v))).toString(16).padStart(2, "0")).join("")
    return a < 1 ? "#" + Math.round(a * 255).toString(16).padStart(2, "0") + rgb : "#" + rgb
}
function opaque(value) {
    const c = parse(value)
    return format(c.r, c.g, c.b, 1)
}
const Qt = {
    alpha(value, alpha) {
        const c = parse(value)
        return format(c.r, c.g, c.b, alpha)
    },
    tint(base, overlay) {
        const b = parse(base), o = parse(overlay)
        return format(o.r * o.a + b.r * (1 - o.a), o.g * o.a + b.g * (1 - o.a),
            o.b * o.a + b.b * (1 - o.a), 1)
    }
}
function contrast(fg, bg) {
    const a = opaque(fg), b = opaque(bg)
    return looks.contrastRatio(a, b)
}
function atLeast(label, fg, bg, minimum) {
    const value = contrast(fg, bg)
    assert.ok(value >= minimum - .02, `${label}: ${fg} on ${bg} is ${value.toFixed(2)}, expected >= ${minimum}`)
}

const matrixDark = {
    ink: "#f0ebfa", faint: "#c5c3da", accent: "#c1bfff", accentText: "#232258",
    base: "#292558", panelColor: "#16151e", cardColor: "#292736", chip: "#393952",
    error: "#ffb4ab",
    colors: {surface: "#131318", on_surface: "#e5e1e9", primary: "#c1c1ff", on_primary: "#292a60",
        surface_container_highest: "#35343a", primary_container: "#404178"}
}
const matrixLight = {
    ink: "#1b1b1f", faint: "#414149", accent: "#4f5b92", accentText: "#ffffff",
    base: "#dde1ff", panelColor: "#41435e", cardColor: "#8f91a5", chip: "#e3e2e9",
    error: "#ffb4ab",
    colors: {surface: "#faf8ff", on_surface: "#1b1b1f", primary: "#4f5b92", on_primary: "#ffffff",
        surface_container_highest: "#e3e2e9", primary_container: "#dde1ff"}
}

function propertyExpressions(source, names) {
    const out = {}
    for (const name of names) {
        const match = new RegExp(`readonly property (?:color|bool|real|var) ${name}:\\s*([^\\n]+)`).exec(source)
        assert.ok(match, `missing property ${name}`)
        out[name] = match[1].trim()
    }
    return out
}
function evaluateBindings(source, names, base) {
    const expressions = propertyExpressions(source, names)
    const context = {...base}
    for (const name of names) context[name] = runInNewContext(expressions[name], context)
    return context
}
function skipQuoted(text, start) {
    const quote = text[start]
    for (let i = start + 1; i < text.length; i++) {
        if (text[i] === "\\") { i++; continue }
        if (text[i] === quote) return i
    }
    throw new Error("unterminated string")
}
function matchingBrace(text, open) {
    let depth = 0
    for (let i = open; i < text.length; i++) {
        const c = text[i]
        if (c === '"' || c === "'" || c === "`") { i = skipQuoted(text, i); continue }
        if (c === "/" && text[i + 1] === "/") {
            const end = text.indexOf("\n", i)
            if (end < 0) throw new Error("unterminated line comment")
            i = end
            continue
        }
        if (c === "/" && text[i + 1] === "*") {
            const end = text.indexOf("*/", i + 2)
            if (end < 0) throw new Error("unterminated block comment")
            i = end + 1
            continue
        }
        if (c === "{") depth++
        else if (c === "}") {
            depth--
            if (depth === 0) return i
        }
    }
    throw new Error("unbalanced braces")
}
function blockFollowing(source, marker) {
    const at = source.indexOf(marker)
    assert.notEqual(at, -1, `missing ${marker}`)
    const open = source.indexOf("{", at + marker.length - 1)
    assert.notEqual(open, -1, `missing block for ${marker}`)
    return source.slice(at, matchingBrace(source, open) + 1)
}
function blockForId(source, id) {
    const match = new RegExp(`\\bid:\\s*${id}\\b`).exec(source)
    assert.ok(match, `missing id:${id}`)
    const open = source.lastIndexOf("{", match.index)
    assert.notEqual(open, -1, `missing block for id:${id}`)
    return source.slice(open, matchingBrace(source, open) + 1)
}
function qmlFunction(source, name) {
    const start = source.search(new RegExp(`function\\s+${name}\\s*\\(`))
    assert.notEqual(start, -1, `missing function ${name}`)
    const open = source.indexOf("{", start)
    const text = source.slice(start, matchingBrace(source, open) + 1)
    return text.replace(new RegExp(`^function\\s+${name}\\s*\\(([^)]*)\\)\\s*(?::\\s*[\\w$]+)?\\s*\\{`),
        (_, params) => {
            const args = params.split(",").map(part => part.trim().split(":")[0].trim())
                .filter(Boolean).join(", ")
            return `function ${name}(${args}) {`
        })
}

function wheelHarness(target, property, prefs) {
    const ctx = {running: false, from: 0, to: 0, target, property, prefs, starts: 0, stops: 0, cancels: 0}
    ctx.stop = () => { ctx.running = false; ctx.stops++ }
    ctx.start = () => { ctx.running = true; ctx.starts++ }
    ctx.target.cancelFlick = () => { ctx.cancels++ }
    runInNewContext(qmlFunction(read("WheelScroll.qml"), "move"), ctx)
    return ctx
}

test("Material AppBrowser paper, field, hints and actions keep contrast in light and dark", () => {
    const names = ["surface", "materialLight", "paper", "panelColor", "textColor", "mutedColor",
        "accentOnPaper", "accentFill", "accentTextOnFill", "fieldColor", "fieldInk", "fieldHint",
        "hoverColor", "chipColor", "keycapColor", "keycapInk", "hairline", "dangerColor", "errorBg", "errorInk"]
    for (const [label, theme] of [["dark", matrixDark], ["light", matrixLight]]) {
        const c = evaluateBindings(files.AppBrowser, names, {Looks: looks, Qt, theme})
        assert.equal(c.materialLight, label === "light", `${label} surface tone`)
        assert.equal(parse(c.paper).a, 1, "paper must be opaque")
        atLeast(`${label} body`, c.textColor, c.paper, 7)
        atLeast(`${label} secondary`, c.mutedColor, c.paper, 5.5)
        atLeast(`${label} secondary hover`, c.mutedColor, c.hoverColor, 4.5)
        atLeast(`${label} secondary chip`, c.mutedColor, c.chipColor, 4.5)
        atLeast(`${label} accent`, c.accentOnPaper, c.paper, 5)
        atLeast(`${label} selected label`, c.accentTextOnFill, c.accentFill, 5.5)
        atLeast(`${label} field`, c.fieldInk, c.fieldColor, 7)
        atLeast(`${label} placeholder`, c.fieldHint, c.fieldColor, 5.5)
        atLeast(`${label} chip label`, c.textColor, c.chipColor, 4.5)
        atLeast(`${label} hover label`, c.textColor, c.hoverColor, 4.5)
        atLeast(`${label} keycap`, c.keycapInk, c.keycapColor, 5.5)
        atLeast(`${label} error`, c.errorInk, c.errorBg, 5.5)
        // Personalizar focus ring uses its fitted foreground over the button fill.
        for (const [state, amount] of [["idle", 0], ["hover", .10], ["down", .18]]) {
            const fill = amount ? Qt.tint(c.accentFill, Qt.alpha(c.accentTextOnFill, amount)) : c.accentFill
            const fore = looks.fitAccent(theme.accentText, fill, 5)
            atLeast(`${label} personalize focus ${state}`, fore, fill, 4.5)
        }
    }
    // The light decision surface must ignore the dark custom panelColor.
    const light = evaluateBindings(files.AppBrowser, ["surface", "materialLight", "paper"], {Looks: looks, Qt, theme: matrixLight})
    assert.ok(looks.luminance(light.paper) > .5, "Material light paper stays light")
    const dark = evaluateBindings(files.AppBrowser, ["surface", "materialLight", "paper"], {Looks: looks, Qt, theme: matrixDark})
    assert.ok(looks.luminance(dark.paper) < .2, "Material dark paper stays dark")
})

test("Material radial Launcher results, hints and description chip keep contrast", () => {
    const names = ["surface", "lightSurface", "paper", "ink", "faintInk", "accentOnPaper",
        "accentFill", "accentInk", "chip", "rowHover"]
    for (const [label, theme] of [["dark", matrixDark], ["light", matrixLight]]) {
        const c = evaluateBindings(files.Launcher, names, {Looks: looks, Qt, theme})
        assert.equal(parse(c.paper).a, 1, "radial paper must be opaque")
        assert.equal(c.lightSurface, label === "light")
        atLeast(`${label} result`, c.ink, c.paper, 7)
        atLeast(`${label} result muted`, c.faintInk, c.paper, 5.5)
        atLeast(`${label} result muted hover`, c.faintInk, c.rowHover, 4.5)
        atLeast(`${label} result hover`, c.ink, c.rowHover, 4.5)
        atLeast(`${label} accent icon`, c.accentOnPaper, c.paper, 5)
        atLeast(`${label} selected row`, c.accentInk, c.accentFill, 5.5)
        atLeast(`${label} chip label`, c.ink, c.chip, 5.5)
    }
})

test("ClassicLauncher Kickoff and Start fix pill contrast and fit labels in PT/EN", () => {
    const cl = files.ClassicLauncher
    const expressions = propertyExpressions(cl, ["pillBg", "accentInk", "accentForeground"])
    const evaluateAccent = (accentHi, iceTop, iceBottom) => {
        const context = {Looks: looks, Qt, accentHi, iceTop, iceBottom}
        for (const name of ["pillBg", "accentInk", "accentForeground"]) {
            context[name] = runInNewContext(expressions[name], context)
        }
        return context
    }
    const staticPalettes = [
        ["breeze light", "#166da6", "#f2f3f5", "#e8eaed", "#26292d", "#4d575e", "#576577", "#fdfeff"],
        ["fluent light", "#0969c0", "#f3f8ff", "#e2edfa", "#151920", "#525a61", "#576577", "#fdfeff"],
        ["breeze dark", "#74ccfa", "#2b3034", "#222629", "#f4f5f7", "#cdd3da", "#bdc6cf", "#32363b"],
        ["fluent dark", "#60cdff", "#25272b", "#1d2025", "#f4f5f7", "#cdd3da", "#bdc6cf", "#32363b"]
    ]
    for (const [label, accentHi, iceTop, iceBottom, ink, subInk, faintInk, field] of staticPalettes) {
        const c = evaluateAccent(accentHi, iceTop, iceBottom)
        atLeast(`${label} lock pill`, c.accentInk, c.pillBg, 4.5)
        atLeast(`${label} accent ink top`, c.accentInk, iceTop, 4.5)
        atLeast(`${label} accent ink bottom`, c.accentInk, iceBottom, 4.5)
        atLeast(`${label} view pill hover`, c.accentInk, Qt.tint(iceBottom, Qt.alpha(accentHi, .14)), 4.5)
        atLeast(`${label} hover fill`, c.accentForeground, accentHi, 4.5)
        atLeast(`${label} ink`, ink, iceBottom, 7)
        atLeast(`${label} sub ink`, subInk, iceBottom, 5.5)
        atLeast(`${label} field placeholder`, faintInk, field, 5.5)
    }
    // Dynamic accents use theme.dynamicAccent and tinted gradients.
    for (const raw of ["#e73e3a", "#ffbe19", "#31b353", "#007aff", "#e95420", "#a14ebc"]) {
        for (const dark of [false, true]) {
            const accentHi = looks.fitAccent(raw, dark ? "#242427" : "#e8e8e9")
            const baseTop = dark ? "#2b3034" : "#f2f3f5", baseBottom = dark ? "#222629" : "#e8eaed"
            const tintAccent = looks.fitAccent(raw, dark ? "#242427" : "#e8e8e9")
            const iceTop = Qt.tint(baseTop, Qt.alpha(tintAccent, .08))
            const iceBottom = Qt.tint(baseBottom, Qt.alpha(tintAccent, .12))
            const c = evaluateAccent(accentHi, iceTop, iceBottom)
            atLeast(`dynamic ${raw} ${dark ? "dark" : "light"} pill`, c.accentInk, c.pillBg, 4.5)
            atLeast(`dynamic ${raw} ${dark ? "dark" : "light"} hover`, c.accentForeground, accentHi, 4.5)
            atLeast(`dynamic ${raw} ${dark ? "dark" : "light"} panel`, c.accentInk, iceBottom, 4.5)
        }
    }
    // Static layout guards for the Start title/tile clipping reported by TH04.
    assert.match(cl, /kickoff \? 594 \* k : 680 \* k/)
    assert.match(cl, /startPad: Math\.max\(14, Math\.round\(30 \* k\)\)/)
    assert.match(cl, /startCellGap: Math\.max\(4, Math\.round\(6 \* k\)\)/)
    assert.match(cl, /fontSizeMode:\s*Text\.HorizontalFit/)
    assert.match(cl, /minimumPixelSize:\s*Math\.max\(7,\s*Math\.round\(launcher\.small \* \.8\)\)/)
    assert.match(cl, /width:\s*Math\.max\(0, parent\.width - viewToggle\.width - launcher\.gap\)/)
    assert.match(cl, /limit:\s*Math\.max\(Math\.round\(84 \* launcher\.k\), parent\.width \* \.52\)/)
    assert.match(cl, /Looks\.fitAccent\(accentHi,\s*pillBg,\s*5\.0\)/)
    // Keyboard contract stays intact.
    assert.match(cl, /Qt\.Key_Return,\s*Qt\.Key_Enter/)
    assert.match(cl, /function press\(e: var\): void/)
})

test("Overview Launchpad and Ubuntu Overview palettes keep contrast in light and dark", () => {
    const makePalette = runInNewContext("(" + qmlFunction(files.Overview, "makePalette") + ")",
        {Looks: looks, Qt})
    const mac = makePalette(true, true, "")
    const macLightTone = makePalette(true, false, "")
    assert.deepEqual(macLightTone, mac, "Launchpad keeps the dark scrim in both tones")
    atLeast("launchpad selection border", mac.accent, mac.backdrop, 4.5)
    atLeast("launchpad selection border over space", mac.accent, mac.space, 3)
    // Worst case: scrim over a pure white blurred wallpaper.
    const worstWallpaper = Qt.tint("#ffffff", mac.scrim)
    atLeast("launchpad label over light wallpaper", mac.ink, worstWallpaper, 4.5)
    atLeast("launchpad muted over light wallpaper", mac.muted, worstWallpaper, 4.5)
    atLeast("launchpad field text", mac.fieldInk, mac.field, 7)
    atLeast("launchpad placeholder", mac.placeholder, mac.field, 5.5)
    atLeast("launchpad field border", mac.fieldBorder, mac.field, 3)
    atLeast("launchpad dot", mac.dot, worstWallpaper, 4.5)
    assert.match(files.Overview, /scrim:"#b3101420"/)

    for (const [label, dark] of [["Ubuntu dark", true], ["Ubuntu light", false]]) {
        const p = makePalette(false, dark, "")
        assert.equal(p.mac, false)
        atLeast(`${label} selection border over space`, p.accent, p.space, 3)
        atLeast(`${label} ink`, p.ink, p.backdrop, 7)
        atLeast(`${label} muted`, p.muted, p.backdrop, 5.5)
        atLeast(`${label} field`, p.fieldInk, p.field, 7)
        atLeast(`${label} placeholder`, p.placeholder, p.field, 5.5)
        atLeast(`${label} border`, p.fieldBorder, p.field, 3)
        atLeast(`${label} active border`, p.fieldActive, p.field, 4.5)
        atLeast(`${label} accent`, p.accent, p.backdrop, 4.5)
        atLeast(`${label} space border`, p.spaceBorder, p.space, 3)
        atLeast(`${label} hover label`, p.ink, Qt.tint(p.backdrop, p.hover), 4.5)
        atLeast(`${label} chosen label`, p.ink, Qt.tint(p.backdrop, p.chosen), 4.5)
        atLeast(`${label} dots`, p.dot, p.backdrop, 4.5)
        // Snapshot content uses white text over the scrimmed tile, even on a white preview.
        atLeast(`${label} snapshot text`, "#ffffff", Qt.tint("#ffffff", p.snapshot), 4.5)
    }
    assert.match(files.Overview, /darkTone:mac \|\| prefs\.darkFor\("yaru"\)/)
    assert.match(files.Overview, /color:view\.palette\.field/)
    assert.match(files.Overview, /color:view\.palette\.ink/)
    assert.doesNotMatch(files.Overview, /Qt\.alpha\(view\.theme\.base/)
    assert.doesNotMatch(files.Overview, /color:"white"/)
})

test("Overview dynamic colors drive Launchpad and Ubuntu selection borders with fitted contrast", () => {
    const makePalette = runInNewContext("(" + qmlFunction(files.Overview, "makePalette") + ")",
        {Looks: looks, Qt})
    const paletteExpr = propertyExpressions(files.Overview, ["palette"]).palette
    assert.match(paletteExpr, /prefs\.dynamicColors \? theme\.dynamicAccent\(!darkTone\) : ""/)
    assert.match(qmlFunction(files.Overview, "makePalette"),
        /const requestedAccent=dynamicAccent \? dynamicAccent : p\.accent/)
    assert.match(qmlFunction(files.Overview, "makePalette"),
        /p\.accent=Looks\.fitAccent\(requestedAccent,p\.backdrop,4\.5\)/)
    const cases = [
        {label: "launchpad", mac: true, dark: true, light: false, raw: "#26304f"},
        {label: "ubuntu dark", mac: false, dark: true, light: false, raw: "#5b3524"},
        {label: "ubuntu light", mac: false, dark: false, light: true, raw: "#f0c9b8"}
    ]
    for (const c of cases) {
        const asked = []
        const theme = {dynamicAccent(light) { asked.push(light); return c.raw }}
        const palette = runInNewContext(paletteExpr, {makePalette, mac: c.mac, darkTone: c.dark,
            prefs: {dynamicColors: true}, theme})
        assert.deepEqual(asked, [c.light], `${c.label}: uses the dynamic accent for its surface tone`)
        atLeast(`${c.label} dynamic selection border`, palette.accent, palette.backdrop, 4.5)
        atLeast(`${c.label} dynamic selection border over space`, palette.accent, palette.space, 3)
        assert.notEqual(palette.accent, c.raw, `${c.label}: low-contrast dynamic accent is fitted`)
    }
    // A dynamic accent already legible on the backdrop is preserved.
    const kept = makePalette(false, true, "#ffb37a")
    atLeast("ubuntu dark legible dynamic accent", kept.accent, kept.backdrop, 4.5)
    assert.equal(kept.accent, "#ffb37a")
    // With dynamic colors off, the static palette never asks the theme for a
    // wallpaper accent and keeps the fixed Launchpad/Ubuntu selection color.
    let asked = 0
    const staticPalette = runInNewContext(paletteExpr, {makePalette, mac: false, darkTone: false,
        prefs: {dynamicColors: false}, theme: {dynamicAccent() { asked++; return "#000000" }}})
    assert.equal(asked, 0, "dynamicColors off keeps the static accent")
    assert.equal(staticPalette.accent, makePalette(false, false, "").accent)
})

test("SpaceLauncher board, miniatures, search and results keep contrast in light and dark", () => {
    const makePalette = runInNewContext("(" + qmlFunction(files.SpaceLauncher, "makePalette") + ")",
        {Looks: looks, Qt})
    const scenarios = [
        ["matrix dark", matrixDark],
        ["matrix light", matrixLight],
        ["light theme light panel", {...matrixLight, panelColor: "#fcf8ff", colors: {surface: "#fcf8ff"}}],
        ["dark theme tinted panel", {...matrixDark, panelColor: "#2b2a3a", accent: "#c1bfff", accentText: "#232258"}]
    ]
    for (const [label, theme] of scenarios) {
        const tones = makePalette(looks.popupSurface(theme), theme.ink, theme.faint, theme.accent, theme.accentText)
        assert.equal(parse(tones.paper).a, 1, `${label}: paper opaque`)
        assert.equal(parse(tones.tile).a, 1, `${label}: tile opaque`)
        atLeast(`${label} tile ink`, tones.ink, tones.tile, 7)
        atLeast(`${label} tile muted`, tones.muted, tones.tile, 5.5)
        const tileHover = Qt.tint(tones.tile, Qt.alpha(tones.accentFill, .10))
        atLeast(`${label} tile number`, tones.accentOnTile, tileHover, 5)
        // Snapshot headers sit on the tile itself: active uses the accent ink,
        // idle uses tile ink, never white over a light tile.
        atLeast(`${label} snapshot header active`, tones.accentOnTile, tones.tile, 4.5)
        atLeast(`${label} snapshot header active hover`, tones.accentOnTile, tileHover, 4.5)
        atLeast(`${label} snapshot header idle`, tones.ink, tones.tile, 4.5)
        atLeast(`${label} snapshot header idle hover`, tones.ink, tileHover, 4.5)
        atLeast(`${label} selected result`, tones.accentInk, tones.accentFill, 5.5)
        atLeast(`${label} result hover`, tones.hoverInk, tones.chip, 7)
        atLeast(`${label} action hover`, tones.accentOnChip, tones.chip, 5)
        atLeast(`${label} mini ink`, tones.miniInk, tones.mini, 7)
        atLeast(`${label} mini glyph`, tones.accentOnMini, tones.mini, 5)
        const miniIdle = Qt.tint(tones.mini, Qt.alpha(tones.accentFill, .07))
        const miniActive = Qt.tint(tones.mini, Qt.alpha(tones.accentFill, .18))
        atLeast(`${label} idle mini ink`, tones.miniInk, miniIdle, 4.5)
        atLeast(`${label} idle mini glyph`, tones.accentOnMini, miniIdle, 4.5)
        atLeast(`${label} active mini ink`, tones.miniActiveInk, miniActive, 7)
        atLeast(`${label} active mini glyph`, tones.accentOnMiniActive, miniActive, 5)
        atLeast(`${label} shell ink`, tones.shellInk, tones.paper, 7)
        atLeast(`${label} shell muted`, tones.shellMuted, tones.paper, 5.5)
        atLeast(`${label} shell accent`, tones.shellAccent, tones.paper, 5)
        atLeast(`${label} search`, tones.searchInk, tones.searchBg, 5)
        const rowHover = Qt.tint(tones.tile, Qt.alpha(tones.accentFill, .18))
        atLeast(`${label} window hover title`, tones.ink, rowHover, 4.5)
        atLeast(`${label} window hover secondary`, tones.muted, rowHover, 4.5)
    }
    assert.match(files.SpaceLauncher, /makePalette\(Looks\.popupSurface\(theme\)/)
    assert.doesNotMatch(files.SpaceLauncher, /prefs\.panelTone==="dark"/)
    assert.doesNotMatch(files.SpaceLauncher, /Qt\.alpha\(view\.theme\.ink/)
    // Snapshot header labels no longer hardcode white over a light tile.
    const snapshotStart = files.SpaceLauncher.indexOf("visible:space.fromSnapshot && space.hasWindows")
    const snapshotHeader = files.SpaceLauncher.slice(snapshotStart,
        files.SpaceLauncher.indexOf("text:view.metrics.dense", snapshotStart))
    assert.match(snapshotHeader, /color:space\.active \? view\.accentOnTile : view\.ink/)
    assert.doesNotMatch(snapshotHeader, /#ffffff/)
    // Idle results and hints sit on the shell, so they use shell inks.
    const resultBlock = blockForId(files.SpaceLauncher, "result")
    assert.match(resultBlock,
        /readonly property color ink:chosen\?view\.accentInk:result\.hovered\|\|result\.activeFocus\?view\.hoverInk:view\.shellInk/)
    assert.match(resultBlock,
        /readonly property color subInk:chosen\?view\.accentInk:result\.hovered\|\|result\.activeFocus\?view\.hoverInk:view\.shellMuted/)
    // Active miniatures use their own fitted text and glyph colors over the
    // 18% accent tint.
    assert.match(files.SpaceLauncher,
        /color:Qt\.tint\(view\.miniFill,Qt\.alpha\(view\.accent,win\?\.activated\?\.18:\.07\)\)/)
    assert.match(files.SpaceLauncher, /color:win\?\.activated \? view\.accentOnMiniActive : view\.accentOnMini/)
    assert.match(files.SpaceLauncher, /color:win\?\.activated \? view\.miniActiveInk : view\.miniInk/)
})

test("SystemSearch box, heading and row states keep contrast across the five skins", () => {
    const makeFg = accent => looks.foregroundFor(accent)
    const skins = {
        "apple light": {name: "apple", dark: false, mac: true, kde: false, win: false, ubuntu: false,
            ink: "#212124", muted: "#656569", accent: "#007aff", accentText: makeFg("#007aff"),
            bg: "#f6f6f7", cardColor: "#f6f6f7"},
        "apple dark": {name: "apple", dark: true, mac: true, kde: false, win: false, ubuntu: false,
            ink: "#f6f6f7", muted: "#c2c2c9", accent: "#0a84ff", accentText: makeFg("#0a84ff"),
            bg: "#202021", cardColor: "#202021"},
        "breeze light": {name: "breeze", dark: false, mac: false, kde: true, win: false, ubuntu: false,
            ink: "#232629", muted: "#565a60", accent: "#3daee9", accentText: makeFg("#3daee9"),
            bg: "#eff0f1", cardColor: "#fcfcfc"},
        "breeze dark": {name: "breeze", dark: true, mac: false, kde: true, win: false, ubuntu: false,
            ink: "#eff0f1", muted: "#c2c2c9", accent: "#3daee9", accentText: makeFg("#3daee9"),
            bg: "#292e31", cardColor: "#232629"},
        "fluent light": {name: "fluent", dark: false, mac: false, kde: false, win: true, ubuntu: false,
            ink: "#191a1d", muted: "#565a60", accent: "#0067c0", accentText: makeFg("#0067c0"),
            bg: "#f0f4f9", cardColor: "#eef3f8"},
        "fluent dark": {name: "fluent", dark: true, mac: false, kde: false, win: true, ubuntu: false,
            ink: "#f6f6f7", muted: "#c2c2c9", accent: "#60cdff", accentText: makeFg("#60cdff"),
            bg: "#202227", cardColor: "#262930"},
        "yaru light": {name: "yaru", dark: false, mac: false, kde: false, win: false, ubuntu: true,
            ink: "#262626", muted: "#606061", accent: "#e95420", accentText: makeFg("#e95420"),
            bg: "#fafafa", cardColor: "#ffffff"},
        "yaru dark": {name: "yaru", dark: true, mac: false, kde: false, win: false, ubuntu: true,
            ink: "#f6f6f7", muted: "#c2c2c9", accent: "#e95420", accentText: makeFg("#e95420"),
            bg: "#242424", cardColor: "#313132"}
    }
    const rootExpressions = propertyExpressions(files.SystemSearch,
        ["surface", "boxSurface", "textColor", "placeholderColor", "headingColor"])
    const delegateStart = files.SystemSearch.indexOf("delegate:Controls.AbstractButton {")
    assert.notEqual(delegateStart, -1)
    const delegateRegion = files.SystemSearch.slice(delegateStart, files.SystemSearch.indexOf("width:list.width", delegateStart))
    const rowExpressions = {}
    const propPattern = /readonly property (?:bool|color) (\w+):([\s\S]*?)(?=readonly property (?:bool|color) \w+:|$)/g
    let match
    while ((match = propPattern.exec(delegateRegion))) rowExpressions[match[1]] = match[2].trim()
    for (const name of ["selected", "selectedFill", "rowBg", "accentInk", "labelInk", "hintInk"]) {
        assert.ok(rowExpressions[name], "missing row property " + name)
    }
    for (const [label, skin] of Object.entries(skins)) {
        const context = {Looks: looks, Qt, skin, search: {theme: {panelColor: skin.bg, cardColor: skin.cardColor}, mac: skin.mac}}
        for (const name of ["surface", "boxSurface", "textColor", "placeholderColor", "headingColor"]) {
            context[name] = runInNewContext(rootExpressions[name], context)
            context.search[name] = context[name]
        }
        assert.equal(parse(context.surface).a, 1, `${label}: card surface opaque`)
        assert.equal(parse(context.boxSurface).a, 1, `${label}: search box opaque`)
        atLeast(`${label} query`, context.textColor, context.boxSurface, 7)
        atLeast(`${label} placeholder`, context.placeholderColor, context.boxSurface, 5.5)
        atLeast(`${label} heading`, context.headingColor, context.surface, 5.5)
        for (const state of [{selected: false, hovered: false}, {selected: false, hovered: true}, {selected: true, hovered: false}, {selected: true, hovered: true}]) {
            const rowContext = {...context, index: 0, row: {hovered: state.hovered, activeFocus: false, visualFocus: false}}
            rowContext.search = {...context.search, selected: state.selected ? 0 : 1}
            rowContext.selected = state.selected
            for (const name of ["selectedFill", "rowBg", "accentInk", "labelInk", "hintInk"]) {
                rowContext[name] = runInNewContext(rowExpressions[name], rowContext)
            }
            const stateLabel = `${label} ${state.selected ? "selected" : state.hovered ? "hover" : "idle"}`
            assert.equal(parse(rowContext.rowBg).a, 1, `${stateLabel}: row background opaque`)
            atLeast(`${stateLabel} title`, rowContext.labelInk, rowContext.rowBg, 4.5)
            atLeast(`${stateLabel} hint`, rowContext.hintInk, rowContext.rowBg, 4.5)
            atLeast(`${stateLabel} accent/focus`, rowContext.accentInk, rowContext.rowBg, 4.5)
        }
    }
    assert.doesNotMatch(files.SystemSearch, /Qt\.alpha\(search\.theme\.panelColor,\.981\)/)
    assert.doesNotMatch(files.SystemSearch, /opacity:\.77/)
    assert.match(files.SystemSearch, /Looks\.fitAccent\(selected && search\.mac \? skin\.accentText : skin\.ink, rowBg, 5\.0\)/)
    assert.match(files.SystemSearch, /Controls\.ToolTip\.visible/)
})

test("Launcher controls expose hover/focus states and preserve routes, keys and preferences", () => {
    // AppBrowser header actions are real buttons, not raw MouseAreas.
    assert.match(files.AppBrowser, /Controls\.AbstractButton \{\s*\n\s*id: personalize/)
    assert.match(files.AppBrowser, /focusPolicy:\s*Qt\.StrongFocus/)
    assert.match(files.AppBrowser, /Keys\.onReturnPressed:\s*click\(\)/)
    const personalizeBlock = blockForId(files.AppBrowser, "personalize")
    assert.match(personalizeBlock, /readonly property color fore: Looks\.fitAccent\(browser\.theme\.accentText, fill, 5\)/)
    assert.match(personalizeBlock, /border\.width: personalize\.activeFocus \|\| personalize\.visualFocus \? 2 : 0/)
    assert.match(personalizeBlock, /border\.color: personalize\.fore/)
    assert.doesNotMatch(personalizeBlock, /border\.color:\s*browser\.accentOnPaper/)
    assert.doesNotMatch(files.AppBrowser, /id:\s*personalizeArea/)
    assert.doesNotMatch(files.AppBrowser, /#ffb4a9|#ffc9c2/)
    assert.match(files.AppBrowser, /emptyH:/)
    assert.match(files.AppBrowser, /listH:\s*Math\.max\(1, footY - listY - gap\)/)
    assert.match(files.AppBrowser, /readonly property bool gridMode: prefs\.launcherMode === "grid" && !query/)
    // ClassicLauncher keeps its own native mode selection and keyboard contract.
    assert.match(files.ClassicLauncher, /readonly property bool kickoff: prefs\.launcherMode !== "start"/)
    assert.match(files.ClassicLauncher, /function toggleView\(\): void/)
    assert.match(files.ClassicLauncher, /function selectCategory\(index: int\): void/)
    // Radial launcher keeps paging/search and uses fitted paper surfaces.
    assert.match(files.Launcher, /Looks\.popupSurface\(theme\)/)
    assert.doesNotMatch(files.Launcher, /Qt\.darker\(launcher\.theme\.base/)
    assert.match(files.Launcher, /objectName: "radial-hint"/)
    // Overview keeps its slide pages and search contract with themed palettes.
    assert.match(files.Overview, /function flip\(delta:int\):void/)
    assert.match(files.Overview, /objectName:"app-page-"/)
    assert.match(files.Overview, /readonly property int pageSize:columns\*rows/)
    // SpaceLauncher keeps its sample reuse and input object names.
    assert.match(files.SpaceLauncher, /objectName:"space-input"/)
    assert.match(files.SpaceLauncher, /objectName:"space-board"/)
    assert.match(files.SpaceLauncher, /function enter\(\):void/)
    assert.match(files.SpaceLauncher, /Keys\.onPressed:e=>e\.accepted=view\.handle\(e\)/)
    // SystemSearch keeps its magnifier/launch contract.
    assert.match(files.SystemSearch, /function launch\(index:int\):void/)
    assert.match(files.SystemSearch, /function openApps\(\):void \{query="";selected=0\}/)
    // Launcher tabs keep focus/arrow keys and add truncation tooltips.
    assert.match(files.LauncherTabs, /QQC\.ToolTip\.visible: \(hovered \|\| activeFocus\) && label\.truncated/)
    assert.match(files.LauncherTabs, /Keys\.onPressed: event =>/)
    assert.match(files.LauncherTabs, /Looks\.fitAccent\(tabs\.theme\.accentText, tabs\.theme\.accent, 5\.5\)/)
    // Shared search/grid helpers remain routed to the same providers/views.
    assert.match(files.LauncherSearch, /function search\(query:string\):var/)
    assert.match(files.LauncherGrid, /objectName: "launcher-results"/)
})

test("SpaceLauncher and Overview keep pointer controls out of the central keyboard focus", () => {
    const blocks = [
        ["Kickoff category", blockForId(files.ClassicLauncher, "categoryButton")],
        ["Overview page dot", blockForId(files.Overview, "pageDot")],
        ["SpaceLauncher Button", blockFollowing(files.SpaceLauncher, "component Button: Controls.AbstractButton {")],
        ["SpaceLauncher winRow", blockForId(files.SpaceLauncher, "winRow")],
        ["Overview space", blockForId(files.Overview, "space")],
        ["Overview overviewWindow", blockForId(files.Overview, "overviewWindow")]
    ]
    for (const [label, block] of blocks) {
        assert.match(block, /focusPolicy\s*:\s*Qt\.NoFocus/, `${label}: pointer control keeps NoFocus`)
        assert.doesNotMatch(block, /activeFocusOnTab\s*:\s*true/, `${label}: must not join the Tab chain`)
        assert.doesNotMatch(block, /focusPolicy\s*:\s*Qt\.StrongFocus/, `${label}: StrongFocus removed`)
    }
    assert.match(blockForId(files.Overview, "clearSearch"), /focusPolicy\s*:\s*Qt\.StrongFocus/)
    assert.match(blockForId(files.AppBrowser, "personalize"), /focusPolicy:\s*Qt\.StrongFocus/)
    assert.match(blockForId(files.AppBrowser, "personalize"), /activeFocusOnTab:\s*true/)
    assert.match(blockForId(files.AppBrowser, "close"), /activeFocusOnTab:\s*true/)
    // Central key handlers stay in charge of Tab, Space, Enter and typing.
    assert.match(files.SpaceLauncher, /key===Qt\.Key_Tab/)
    assert.match(files.SpaceLauncher, /!listing && key===Qt\.Key_Space/)
    assert.match(files.SpaceLauncher, /e\.text && !\(e\.modifiers&\(Qt\.ControlModifier\|Qt\.MetaModifier\|Qt\.AltModifier\)\)/)
    assert.match(files.Overview, /Qt\.Key_Tab,Qt\.Key_Backtab/)
    assert.match(files.Overview, /k===Qt\.Key_Space && !query/)
    assert.match(files.Overview, /function press\(e:var\):void/)
})

test("Launcher literals stay translated in the existing PT/EN catalog", () => {
    const lang = {}
    runInNewContext(read("Translations.js"), lang)
    const catalog = runInNewContext("en", lang)
    const invariant = new Set(["", "Interface", "Widgets", "Mouse", "Mission Control", "Launchpad",
        "Ubuntu Desktop", "Material", "Plasma", "Windows 11", "Ubuntu", "Radial", "Kickoff", "GNOME",
        "Alt+Tab", "Super+C", "Tonal", "Dashboard", "Dock", "Digital", "Super", "Alt", "Ctrl", "Manual",
        "macOS", "English", "Português (Brasil)"])
    for (const name of owned) {
        const literal = /I18n\.t\("((?:[^"\\]|\\.)*)"/g
        let hit
        while ((hit = literal.exec(files[name]))) {
            const value = JSON.parse('"' + hit[1] + '"')
            if (!value || invariant.has(value)) continue
            assert.ok(Object.hasOwn(catalog, value), `${name}: missing translation for ${JSON.stringify(value)}`)
        }
    }
})

test("Launchers, bars and docks support mouse/touchpad scrolling and bound-safe wheel routing", () => {
    // Shared LauncherGrid enables native vertical flicking with ScrollBar and no range locking.
    assert.match(files.LauncherGrid, /import QtQuick\.Controls as Controls/)
    assert.match(files.LauncherGrid, /interactive:\s*true/)
    assert.match(files.LauncherGrid, /flickableDirection:\s*Flickable\.VerticalFlick/)
    assert.match(files.LauncherGrid, /boundsBehavior:\s*Flickable\.StopAtBounds/)
    assert.match(files.LauncherGrid, /highlightRangeMode:\s*GridView\.NoHighlightRange/)
    assert.doesNotMatch(files.LauncherGrid, /preferredHighlightBegin|preferredHighlightEnd/)
    assert.match(files.LauncherGrid, /Controls\.ScrollBar\.vertical:\s*Controls\.ScrollBar/)
    assert.match(files.LauncherGrid, /function scrollBy\(deltaPx:\s*real,\s*pixels:\s*bool\):\s*bool/)
    assert.match(files.LauncherGrid, /function resetScroll\(\):\s*void/)
    assert.match(files.LauncherGrid, /positionViewAtIndex\(currentIndex,\s*GridView\.Contain\)/)
    assert.match(files.LauncherGrid, /WheelScroll\s*\{/)

    // AppBrowser routes native scroll inside resultsGrid and guards bound bounce.
    assert.match(files.AppBrowser, /LauncherGrid \{\s*\n\s*id: resultsGrid/)
    assert.match(files.AppBrowser, /onQueryChanged:\s*if \(resultsGrid\) resultsGrid\.resetScroll\(\)/)
    assert.match(files.AppBrowser, /acceptedDevices:\s*PointerDevice\.Mouse \| PointerDevice\.TouchPad/)
    assert.match(files.AppBrowser, /resultsGrid\.contains\(resultsGrid\.mapFromItem\(browser,\s*event\.x,\s*event\.y\)\)/)
    assert.match(files.AppBrowser, /browser\.stepFavorite\(direction\)/)
    assert.match(files.AppBrowser, /resultsGrid\.scrollBy\(px,\s*!!event\.pixelDelta\.y\)/)

    // ClassicLauncher scrolls resultsGrid and Kickoff category rail, stepping rows on wheelStep.
    assert.match(files.ClassicLauncher, /LauncherGrid \{\s*\n\s*id: resultsGrid/)
    assert.match(files.ClassicLauncher, /function wheelStep\(direction:\s*int\):\s*void \{\s*\n\s*moveGrid\(0,\s*direction\)/)
    assert.match(files.ClassicLauncher, /Flickable \{\s*\n\s*id: kickRail/)
    assert.match(files.ClassicLauncher, /contentHeight:\s*kickCategories\.implicitHeight/)
    assert.match(files.ClassicLauncher, /acceptedDevices:\s*PointerDevice\.Mouse \| PointerDevice\.TouchPad/)
    assert.match(files.ClassicLauncher, /resultsGrid\.contains\(resultsGrid\.mapFromItem\(launcher,\s*event\.x,\s*event\.y\)\)/)
    assert.match(files.ClassicLauncher, /kickRail\.contains\(kickRail\.mapFromItem\(launcher,\s*event\.x,\s*event\.y\)\)/)
    assert.match(files.ClassicLauncher, /resultsGrid\.scrollBy\(px,\s*!!event\.pixelDelta\.y\)/)
    assert.match(read("MetroStart.qml"), /readonly property real wheelFactor:\s*1\.65/)
    assert.match(read("MetroStart.qml"), /WheelScroll\s*\{id:wheel;target:strip;property:"contentX";prefs:start\.prefs\}/)

    // Overview handles vertical and horizontal touchpad/mouse wheels separately.
    assert.match(files.Overview, /function handleWheel\(delta:real\):void/)
    assert.match(files.Overview, /orientation:\s*Qt\.Vertical\s*\n\s*acceptedDevices:\s*PointerDevice\.Mouse \| PointerDevice\.TouchPad/)
    assert.match(files.Overview, /orientation:\s*Qt\.Horizontal\s*\n\s*acceptedDevices:\s*PointerDevice\.Mouse \| PointerDevice\.TouchPad/)
    assert.match(files.Overview, /preferredHighlightBegin:0/)

    // Launcher and SpaceLauncher accept touchpad wheels and reset accumulators.
    assert.match(files.Launcher, /function handleWheel\(delta:\s*real\):\s*void/)
    assert.match(files.Launcher, /acceptedDevices:\s*PointerDevice\.Mouse \| PointerDevice\.TouchPad/)
    assert.match(files.SpaceLauncher, /function handleBoardWheel\(delta:real\):void/)
    assert.match(files.SpaceLauncher, /orientation:\s*Qt\.Vertical\s*\n\s*acceptedDevices:\s*PointerDevice\.Mouse \| PointerDevice\.TouchPad/)
    assert.match(files.SpaceLauncher, /orientation:\s*Qt\.Horizontal\s*\n\s*acceptedDevices:\s*PointerDevice\.Mouse \| PointerDevice\.TouchPad/)
    assert.match(files.SpaceLauncher, /onCurrentIndexChanged:\s*if \(currentIndex >= 0\) positionViewAtIndex\(currentIndex,\s*ListView\.Contain\)/)

    // Docks and bars accept touchpad wheels (and horizontal wheels on AppDock).
    const appDock = read("AppDock.qml")
    assert.equal((appDock.match(/orientation:\s*Qt\.Vertical/g) || []).length, 2)
    assert.equal((appDock.match(/orientation:\s*Qt\.Horizontal/g) || []).length, 2)
    assert.equal((appDock.match(/acceptedDevices:\s*PointerDevice\.Mouse \| PointerDevice\.TouchPad/g) || []).length, 4)

    const systemBar = read("SystemBar.qml")
    assert.equal((systemBar.match(/acceptedDevices:\s*PointerDevice\.Mouse \| PointerDevice\.TouchPad/g) || []).length, 2)
    assert.equal((read("DesktopBar.qml").match(/acceptedDevices:\s*PointerDevice\.Mouse \| PointerDevice\.TouchPad/g) || []).length, 2)
    assert.match(read("BarAccessory.qml"), /acceptedDevices:\s*PointerDevice\.Mouse \| PointerDevice\.TouchPad/)
})

test("Built-in themes keep Metro geometry, light-mode legibility and live tone sync", () => {
    // AppBrowser uses tighter Metro radii when panelCurve === "square".
    assert.match(files.AppBrowser, /readonly property bool squareCurve:\s*prefs\.panelCurve === "square"/)
    assert.match(files.AppBrowser, /readonly property real tileRadius:/)
    assert.match(files.AppBrowser, /readonly property real subRadius:/)
    assert.match(files.AppBrowser, /radius:\s*browser\.tileRadius/)
    assert.match(files.AppBrowser, /radius:\s*browser\.subRadius/)

    // SystemBar avoids hardcoded white Control Center icon and gray slim button.
    const systemBar = read("SystemBar.qml")
    assert.doesNotMatch(systemBar, /width:16;height:6;radius:4;color:"white"/)
    assert.match(systemBar, /width:16;height:6;radius:4;color:strip\.ink/)
    assert.match(systemBar, /color:strip\.dark\?"#3a424e":Qt\.alpha\(strip\.surface,1\)/)
    assert.doesNotMatch(systemBar, /"#506e86a2"|"#99c3c9cf"|"#70717e8a"|"#737c86"/)

    // DesktopSurface, NoticeStyle, SystemControls and CalendarFlyout honor Metro.
    const desktopSurface = read("DesktopSurface.qml")
    assert.match(desktopSurface, /readonly property int curve:\s*metro \? 4 :/)
    assert.match(desktopSurface, /readonly property int buttonRadius:\s*material \? 24 : metro \? 2 :/)

    const noticeStyle = read("NoticeStyle.qml")
    assert.match(noticeStyle, /metro \? bg :/)
    assert.match(noticeStyle, /panelRadius:\s*material \? theme\.curve : metro \? 4 :/)
    assert.match(noticeStyle, /cardRadius:\s*material \? Math\.min\(theme\.curve,21\) : metro \? 2 :/)

    const systemControls = read("SystemControls.qml")
    assert.match(systemControls, /chromePalette\.metro\?2:center\.win\?5:4/)
    assert.match(systemControls, /chromePalette\.metro\?4:center\.win\?9:8/)
    assert.doesNotMatch(systemControls, /Qt\.lighter\(center\.plate,1\.08\)/)
    assert.equal((systemControls.match(/Qt\.tint\(center\.plate,center\.tileHover\)/g) || []).length, 3)

    const calendarFlyout = read("CalendarFlyout.qml")
    assert.match(calendarFlyout, /readonly property int curve:\s*style\.metro \? 4 :/)
    assert.match(calendarFlyout, /radius:style\.metro\?2:pop\.kde\?4:pop\.win\?6:16/)

    // DesktopProfile updates Metro palette immediately when toggling light/dark tone.
    const desktopProfile = read("DesktopProfile.qml")
    assert.match(desktopProfile, /key==="settingsTone" && lookId==="system:windows81" && !host\.follow/)
    assert.match(desktopProfile, /host\.holdPalette\(Looks\.palette\("metro",\s*darkFor\("fluent"\) \? "dark" : "light"\)\)/)
    assert.doesNotMatch(files.AppBrowser, /#ffb4ab/i)
    assert.match(files.AppBrowser, /theme\.error \|\| "#ffa2a4"/)
})

test("LauncherGrid, Overview and wheel handlers honor pixelDelta, clamping and propagation", () => {
    const extractOnWheel = (source, from = 0) => {
        const idx = source.indexOf("WheelHandler {", from)
        assert.notEqual(idx, -1, "missing WheelHandler")
        const open = source.indexOf("{", idx)
        const block = source.slice(open, matchingBrace(source, open) + 1)
        const onWheelAt = block.indexOf("onWheel:")
        assert.notEqual(onWheelAt, -1, "missing onWheel")
        const rest = block.slice(onWheelAt + "onWheel:".length).trimStart()
        const arrowOpen = rest.indexOf("{", rest.indexOf("=>"))
        return rest.slice(0, matchingBrace(rest, arrowOpen) + 1)
    }

    // 1. LauncherGrid delegates to WheelScroll, clamps, applies pixelDelta directly and interrupts.
    const gridCtx = {
        contentHeight: 500, height: 200, contentY: 0, currentIndex: 2,
        prefs: {motion: true, millis: n => n}, GridView: {Contain: 1}, positioned: []
    }
    gridCtx.positionViewAtIndex = (index, mode) => gridCtx.positioned.push([index, mode])
    gridCtx.wheelScroll = wheelHarness(gridCtx, "contentY", gridCtx.prefs)
    runInNewContext(qmlFunction(files.LauncherGrid, "scrollBy") + "\n" +
        qmlFunction(files.LauncherGrid, "resetScroll") + "\n" +
        qmlFunction(files.LauncherGrid, "settle"), gridCtx)
    assert.equal(gridCtx.scrollBy(0, false), false)
    assert.equal(gridCtx.scrollBy(120, true), true)
    assert.equal(gridCtx.contentY, 120)
    assert.equal(gridCtx.scrollBy(500, true), true)
    assert.equal(gridCtx.contentY, 300)
    assert.equal(gridCtx.scrollBy(10, true), false)
    assert.equal(gridCtx.contentY, 300)
    assert.equal(gridCtx.scrollBy(-500, true), true)
    assert.equal(gridCtx.contentY, 0)
    assert.equal(gridCtx.scrollBy(-10, true), false)
    assert.equal(gridCtx.contentY, 0)
    assert.equal(gridCtx.wheelScroll.starts, 0, "pixelDelta never animates")
    // Wheel detents animate and accumulate while the target is still moving.
    assert.equal(gridCtx.scrollBy(80, false), true)
    assert.equal(gridCtx.wheelScroll.running, true)
    assert.equal(gridCtx.wheelScroll.to, 80)
    assert.equal(gridCtx.contentY, 0)
    gridCtx.contentY = 30
    assert.equal(gridCtx.scrollBy(40, false), true)
    assert.equal(gridCtx.wheelScroll.from, 30)
    assert.equal(gridCtx.wheelScroll.to, 120)
    assert.equal(gridCtx.contentY, 30)
    const cancels = gridCtx.wheelScroll.cancels
    gridCtx.contentY = 60
    gridCtx.resetScroll()
    assert.equal(gridCtx.wheelScroll.running, false)
    assert.equal(gridCtx.contentY, 0)
    assert.ok(gridCtx.wheelScroll.cancels > cancels, "reset cancels the native flick")
    assert.equal(gridCtx.wheelScroll.starts, 2)
    assert.equal(gridCtx.scrollBy(60, false), true)
    assert.equal(gridCtx.wheelScroll.running, true)
    gridCtx.currentIndex = 4
    gridCtx.settle()
    assert.equal(gridCtx.wheelScroll.running, false)
    assert.deepEqual(gridCtx.positioned, [[4, 1]])
    const smallGrid = {contentHeight: 150, height: 200, contentY: 0, prefs: {motion: true, millis: n => n}}
    smallGrid.wheelScroll = wheelHarness(smallGrid, "contentY", smallGrid.prefs)
    runInNewContext(qmlFunction(files.LauncherGrid, "scrollBy"), smallGrid)
    assert.equal(smallGrid.scrollBy(40, true), false)
    assert.equal(smallGrid.wheelScroll.starts, 0)

    // 2. Overview.handleWheel accumulates small pixel deltas and resets on direction reversal.
    const flips = []
    const overviewCtx = {wheel: 0, flip: dir => flips.push(dir)}
    runInNewContext(qmlFunction(files.Overview, "handleWheel"), overviewCtx)
    overviewCtx.handleWheel(-40)
    overviewCtx.handleWheel(-30)
    assert.deepEqual(flips, [1])
    assert.equal(overviewCtx.wheel, 0)
    overviewCtx.handleWheel(-50)
    overviewCtx.handleWheel(40)
    assert.deepEqual(flips, [1])
    assert.equal(overviewCtx.wheel, 40)
    overviewCtx.handleWheel(30)
    assert.deepEqual(flips, [1, -1])
    assert.equal(overviewCtx.wheel, 0)
    overviewCtx.handleWheel(0)
    assert.deepEqual(flips, [1, -1])

    // 3. AppBrowser wheel propagates inside resultsGrid (no bound-bounce hijacking), steps favorites, scrolls outside.
    const browserWheelSrc = extractOnWheel(files.AppBrowser)
    const scrolled = []
    const favSteps = []
    let inGrid = true
    let inFav = false
    const browserState = {
        wheelAccum: 0, favorites: [{id: "a"}, {id: "b"}], gridMode: true, cellH: 100, rowH: 50,
        stepFavorite: dir => favSteps.push(dir),
    }
    const browserWheel = new Function("browser", "resultsGrid", "favoritesBlock", `return (${browserWheelSrc})`)(
        browserState,
        {mapFromItem: (_, x, y) => ({x, y}), contains: () => inGrid,
            scrollBy: (px, pixels) => scrolled.push([px, pixels])},
        {visible: true, mapFromItem: (_, x, y) => ({x, y}), contains: () => inFav},
    )
    let evt = {x: 10, y: 10, angleDelta: {y: -120, x: 0}, pixelDelta: {y: 0, x: 0}, accepted: false}
    browserWheel(evt)
    assert.equal(evt.accepted, true)
    assert.deepEqual(scrolled, [])
    assert.deepEqual(favSteps, [])

    inGrid = false
    evt = {x: 10, y: 10, angleDelta: {y: 0, x: 0}, pixelDelta: {y: -40, x: 0}, accepted: false}
    browserWheel(evt)
    assert.equal(evt.accepted, true)
    assert.deepEqual(scrolled, [[40, true]])
    evt = {x: 10, y: 10, angleDelta: {y: -120, x: 0}, pixelDelta: {y: 0, x: 0}, accepted: false}
    browserWheel(evt)
    assert.equal(evt.accepted, true)
    assert.deepEqual(scrolled[1], [75, false])

    inFav = true
    browserWheel({x: 10, y: 10, angleDelta: {y: 0, x: 0}, pixelDelta: {y: -40, x: 0}, accepted: false})
    browserWheel({x: 10, y: 10, angleDelta: {y: 0, x: 0}, pixelDelta: {y: 40, x: 0}, accepted: false})
    assert.deepEqual(favSteps, [])
    browserWheel({x: 10, y: 10, angleDelta: {y: 0, x: 0}, pixelDelta: {y: 25, x: 0}, accepted: false})
    assert.deepEqual(favSteps, [-1])
    browserWheel({x: 10, y: 10, angleDelta: {y: -120, x: 0}, pixelDelta: {y: 0, x: 0}, accepted: false})
    assert.deepEqual(favSteps, [-1, 1])

    // 4. ClassicLauncher guards both resultsGrid and visible kickRail, and scrolls outside them.
    const classicWheelSrc = extractOnWheel(files.ClassicLauncher)
    const classicScrolled = []
    let classicInGrid = true
    let classicInRail = false
    const classicWheel = new Function("launcher", "resultsGrid", "kickRail", `return (${classicWheelSrc})`)(
        {kickoff: true, kickoffCellH: 80, startCellH: 90},
        {mapFromItem: (_, x, y) => ({x, y}), contains: () => classicInGrid,
            scrollBy: (px, pixels) => classicScrolled.push([px, pixels])},
        {visible: true, mapFromItem: (_, x, y) => ({x, y}), contains: () => classicInRail},
    )
    evt = {x: 5, y: 5, angleDelta: {y: -120}, pixelDelta: {y: 0}, accepted: false}
    classicWheel(evt)
    assert.equal(evt.accepted, true)
    assert.deepEqual(classicScrolled, [])
    classicInGrid = false
    classicInRail = true
    evt = {x: 5, y: 5, angleDelta: {y: 0}, pixelDelta: {y: -30}, accepted: false}
    classicWheel(evt)
    assert.equal(evt.accepted, true)
    assert.deepEqual(classicScrolled, [])
    classicInRail = false
    evt = {x: 5, y: 5, angleDelta: {y: 0}, pixelDelta: {y: -30}, accepted: false}
    classicWheel(evt)
    assert.equal(evt.accepted, true)
    assert.deepEqual(classicScrolled, [[30, true]])
    evt = {x: 5, y: 5, angleDelta: {y: -120}, pixelDelta: {y: 0}, accepted: false}
    classicWheel(evt)
    assert.equal(evt.accepted, true)
    assert.deepEqual(classicScrolled[1], [60, false])

    // 5. BarAccessory, SystemBar and DesktopBar honor pixelDelta and ignore zero delta.
    const barAccCalls = []
    const barAccWheel = new Function("holder", `return (${extractOnWheel(read("BarAccessory.qml"))})`)(
        {mic: true, services: {stepVolume: (mic, dy) => barAccCalls.push([mic, dy])}}
    )
    for (const [ev, expected] of [
        [{angleDelta: {y: 0}, pixelDelta: {y: 25}, accepted: false}, [true, 25]],
        [{angleDelta: {y: 0}, pixelDelta: {y: -25}, accepted: false}, [true, -25]],
        [{angleDelta: {y: 0}, pixelDelta: {y: 0}, accepted: false}, null],
    ]) {
        barAccWheel(ev)
        assert.equal(ev.accepted, expected !== null)
    }
    assert.deepEqual(barAccCalls, [[true, 25], [true, -25]])

    const systemBarSrc = read("SystemBar.qml")
    const sysSteps = []
    const sysVols = []
    const sysSpaceWheel = new Function("strip", `return (${extractOnWheel(systemBarSrc, 0)})`)(
        {sourceBar: {step: dir => sysSteps.push(dir)}}
    )
    const secondWheelAt = systemBarSrc.indexOf("WheelHandler {", systemBarSrc.indexOf("WheelHandler {") + 1)
    const sysVolWheel = new Function("strip", `return (${extractOnWheel(systemBarSrc, secondWheelAt)})`)(
        {tools: {services: {stepVolume: (mic, dy) => sysVols.push([mic, dy])}}}
    )
    for (const ev of [
        {angleDelta: {y: 0}, pixelDelta: {y: 25}, accepted: false},
        {angleDelta: {y: 0}, pixelDelta: {y: -25}, accepted: false},
        {angleDelta: {y: 0}, pixelDelta: {y: 0}, accepted: false},
    ]) {
        sysSpaceWheel(ev)
        sysVolWheel(ev)
    }
    assert.deepEqual(sysSteps, [-1, 1])
    assert.deepEqual(sysVols, [[false, 25], [false, -25]])

    const deskSteps = []
    const deskWheel = new Function("bar", `return (${extractOnWheel(read("DesktopBar.qml"))})`)(
        {step: dir => deskSteps.push(dir)}
    )
    for (const ev of [
        {angleDelta: {y: 0}, pixelDelta: {y: 25}, accepted: false},
        {angleDelta: {y: 0}, pixelDelta: {y: -25}, accepted: false},
        {angleDelta: {y: 0}, pixelDelta: {y: 0}, accepted: false},
    ]) {
        deskWheel(ev)
    }
    assert.deepEqual(deskSteps, [-1, 1])

    const deskBarSrc = read("DesktopBar.qml")
    const secondDeskWheelAt = deskBarSrc.indexOf("WheelHandler {", deskBarSrc.indexOf("WheelHandler {") + 1)
    const barWheelActions = {spaces: [], volume: [], wallpaper: []}
    const barWheelBar = {
        setup: {barWheel: "spaces"},
        canStep: true,
        step: delta => barWheelActions.spaces.push(delta),
        tools: {services: {stepVolume: (mic, delta) => barWheelActions.volume.push([mic, delta])}},
        prefs: {cycleWallpaper: (delta, notify) => barWheelActions.wallpaper.push([delta, notify])},
    }
    const barWheel = new Function("bar", `return (${extractOnWheel(deskBarSrc, secondDeskWheelAt)})`)(barWheelBar)
    for (const mode of ["spaces", "volume", "wallpaper"]) {
        barWheelBar.setup.barWheel = mode
        for (const ev of [
            {angleDelta: {y: 0}, pixelDelta: {y: 25}, accepted: false},
            {angleDelta: {y: 0}, pixelDelta: {y: -25}, accepted: false},
            {angleDelta: {y: 0}, pixelDelta: {y: 0}, accepted: false},
        ]) {
            barWheel(ev)
        }
    }
    assert.deepEqual(barWheelActions, {
        spaces: [-1, 1],
        volume: [[false, 1], [false, -1]],
        wallpaper: [[-1, false], [1, false]],
    })
})

test("Metro AppBrowser carries square controls, compact actions, tooltips and legible papers", () => {
    const source = files.AppBrowser
    assert.match(source, /readonly property bool metro:\s*prefs\.lookId === "system:windows81"/)
    assert.equal(evaluateBindings(source, ["metro"], {prefs: {lookId: "system:windows81"}}).metro, true)
    assert.equal(evaluateBindings(source, ["metro"], {prefs: {lookId: "lilas"}}).metro, false)

    const personalizeBlock = blockForId(source, "personalize")
    assert.match(personalizeBlock,
        /radius:\s*browser\.squareCurve \? browser\.subRadius : height \/ 2/)
    assert.match(personalizeBlock,
        /width:\s*personalizeLabel\.visible \? personalizeRow\.implicitWidth \+ Math\.round\(30 \* browser\.k\) : personalize\.height/)
    const closeBlock = blockForId(source, "close")
    assert.match(closeBlock,
        /radius:\s*browser\.squareCurve \? browser\.subRadius : height \/ 2/)
    const clearBlock = blockForId(source, "clear")
    assert.match(clearBlock,
        /radius:\s*browser\.squareCurve \? browser\.subRadius : width \/ 2/)
    const bannerBlock = blockForId(source, "errorBanner")
    assert.match(bannerBlock,
        /radius:\s*browser\.squareCurve \? browser\.subRadius : Math\.round\(13 \* Math\.max\(\.9, browser\.k\)\)/)
    const keycapBlock = blockFollowing(source, "component Keycap: Rectangle {")
    assert.match(keycapBlock, /radius:\s*browser\.squareCurve \? 3 : Math\.round\(7 \* browser\.k\)/)
    const rowBlock = blockFollowing(source, "component AppRow: Controls.AbstractButton {")
    assert.match(rowBlock,
        /radius:\s*browser\.squareCurve \? browser\.subRadius : Math\.round\(13 \* browser\.k\)/)
    const favoriteKeyBlock = blockFollowing(source, "component FavoriteKey: Controls.AbstractButton {")
    assert.match(favoriteKeyBlock, /Controls\.ToolTip\.visible:\s*hovered \|\| activeFocus/)
    assert.match(favoriteKeyBlock, /Controls\.ToolTip\.delay:\s*500/)
    assert.match(favoriteKeyBlock, /Controls\.ToolTip\.text:\s*modelData\.name/)

    const panelBlock = blockForId(source, "panel")
    assert.match(panelBlock,
        /border\.color:\s*Qt\.alpha\(browser\.accentOnPaper, browser\.metro \? \.46 : browser\.prefs\.panelTone === "glass" \? \.42 : \.30\)/)
    assert.match(panelBlock,
        /width:\s*browser\.metro \? parent\.width : Math\.min\(parent\.width \* \.58, 560 \* browser\.k\)/)
    assert.match(panelBlock, /radius:\s*browser\.metro \? 0 : height \/ 2/)
    assert.match(panelBlock, /color:\s*browser\.metro \? browser\.accentOnPaper : "transparent"/)

    const names = ["surface", "materialLight", "paper", "panelColor", "textColor", "mutedColor",
        "accentOnPaper", "accentFill", "accentTextOnFill", "fieldColor", "fieldInk", "fieldHint",
        "hoverColor", "chipColor", "keycapColor", "keycapInk", "hairline", "dangerColor", "errorBg", "errorInk"]
    const metroTheme = mode => {
        const p = looks.palette("metro", mode)
        return {...p, ink: p.on_surface, faint: Qt.alpha(p.on_surface, .77), accent: p.primary,
            accentText: p.on_primary, error: mode === "light" ? "#b11d32" : "#ffa2a4",
            panelColor: p.surface, cardColor: p.surface, colors: p}
    }
    for (const mode of ["light", "dark"]) {
        const c = evaluateBindings(source, names, {Looks: looks, Qt, theme: metroTheme(mode)})
        const label = `metro ${mode}`
        assert.equal(c.materialLight, mode === "light", `${label} surface tone`)
        assert.equal(parse(c.paper).a, 1, `${label} paper must be opaque`)
        atLeast(`${label} body`, c.textColor, c.paper, 7)
        atLeast(`${label} secondary`, c.mutedColor, c.paper, 5.5)
        atLeast(`${label} secondary hover`, c.mutedColor, c.hoverColor, 4.5)
        atLeast(`${label} secondary chip`, c.mutedColor, c.chipColor, 4.5)
        atLeast(`${label} accent`, c.accentOnPaper, c.paper, 5)
        atLeast(`${label} selected label`, c.accentTextOnFill, c.accentFill, 5.5)
        atLeast(`${label} field`, c.fieldInk, c.fieldColor, 7)
        atLeast(`${label} placeholder`, c.fieldHint, c.fieldColor, 5.5)
        atLeast(`${label} chip label`, c.textColor, c.chipColor, 4.5)
        atLeast(`${label} hover label`, c.textColor, c.hoverColor, 4.5)
        atLeast(`${label} keycap`, c.keycapInk, c.keycapColor, 5.5)
        atLeast(`${label} error`, c.errorInk, c.errorBg, 5.5)
        for (const [state, amount] of [["idle", 0], ["hover", .10], ["down", .18]]) {
            const fill = amount ? Qt.tint(c.accentFill, Qt.alpha(c.accentTextOnFill, amount)) : c.accentFill
            const fore = looks.fitAccent(metroTheme(mode).accentText, fill, 5)
            atLeast(`${label} personalize focus ${state}`, fore, fill, 4.5)
        }
    }
})

test("ClassicLauncher caps profile and lock pills and guards narrow text widths", () => {
    const cl = files.ClassicLauncher
    assert.match(cl, /width:\s*Math\.max\(0, launcher\.railW - x\)/)
    const suggestionWidths = cl.match(
        /width:\s*Math\.max\(0, parent\.width - x - Math\.round\(8 \* launcher\.k\)\)/g) || []
    assert.equal(suggestionWidths.length, 2, "suggestion name and detail widths are clamped")
    const profileBlock = blockForId(cl, "profile")
    assert.match(profileBlock,
        /readonly property real maxWidth:\s*Math\.max\(60, launcher\.startInnerW - Math\.round\(48 \* launcher\.k\)\)/)
    assert.match(profileBlock,
        /width:\s*Math\.min\(profileAvatar\.side \+ rowGap \+ profileName\.width \+ horizontalPad, maxWidth\)/)
    assert.doesNotMatch(profileBlock, /profileRow\.implicitWidth/)
    assert.match(profileBlock, /contentItem:\s*Item \{\s*\n\s*clip:\s*true/)
    assert.match(profileBlock, /id:\s*profileName/)
    assert.match(profileBlock,
        /width:\s*Math\.min\(implicitWidth, Math\.max\(0, profile\.maxWidth - profile\.horizontalPad - profileAvatar\.side - profile\.rowGap\)\)/)
    assert.doesNotMatch(profileBlock, /profile\.width/)
    assert.match(profileBlock, /Controls\.ToolTip\.visible:\s*\(hovered \|\| activeFocus \|\| visualFocus\) && !pressed/)
    assert.match(profileBlock,
        /Controls\.ToolTip\.text:\s*profileName\.truncated \? profileName\.text : I18n\.t\("Ajustes"\)/)

    const lockBlock = blockForId(cl, "lockPill")
    assert.match(lockBlock,
        /readonly property real maxWidth:\s*Math\.max\(60, launcher\.innerW - Math\.round\(112 \* launcher\.k\)\)/)
    assert.match(lockBlock,
        /width:\s*Math\.min\(lockGlyph\.implicitWidth \+ rowGap \+ lockCopy\.width \+ horizontalPad, maxWidth\)/)
    assert.doesNotMatch(lockBlock, /pillRow\.implicitWidth/)
    assert.match(lockBlock, /contentItem:\s*Item \{\s*\n\s*clip:\s*true/)
    assert.match(lockBlock, /id:\s*lockCopy/)
    assert.match(lockBlock,
        /width:\s*Math\.min\(implicitWidth, Math\.max\(0, lockPill\.maxWidth - lockPill\.horizontalPad - lockGlyph\.implicitWidth - lockPill\.rowGap\)\)/)
    assert.doesNotMatch(lockBlock, /lockPill\.width/)

    // Long labels on narrow panels keep content width <= button width <= maxWidth without cycles.
    const profileCtx = evaluateBindings(profileBlock, ["maxWidth", "horizontalPad", "rowGap"], {
        launcher: {startInnerW: 180, k: 1}
    })
    const avatarSide = 24
    const profileNameW = Math.min(400, Math.max(0, profileCtx.maxWidth - profileCtx.horizontalPad - avatarSide - profileCtx.rowGap))
    const profileBtnW = Math.min(avatarSide + profileCtx.rowGap + profileNameW + profileCtx.horizontalPad, profileCtx.maxWidth)
    assert.ok(avatarSide + profileCtx.rowGap + profileNameW <= profileBtnW)
    assert.ok(profileBtnW <= profileCtx.maxWidth)

    const lockCtx = evaluateBindings(lockBlock, ["maxWidth", "horizontalPad", "rowGap"], {
        launcher: {innerW: 200, k: 1}
    })
    const lockGlyphW = 15
    const lockCopyW = Math.min(300, Math.max(0, lockCtx.maxWidth - lockCtx.horizontalPad - lockGlyphW - lockCtx.rowGap))
    const lockBtnW = Math.min(lockGlyphW + lockCtx.rowGap + lockCopyW + lockCtx.horizontalPad, lockCtx.maxWidth)
    assert.ok(lockGlyphW + lockCtx.rowGap + lockCopyW <= lockBtnW)
    assert.ok(lockBtnW <= lockCtx.maxWidth)
})

test("Overview guards narrow search text and only shows app tooltips when labels truncate", () => {
    const ov = files.Overview
    assert.match(ov, /width:Math\.min\(implicitWidth,Math\.max\(20,search\.width-90\)\)/)
    const appBlock = blockForId(ov, "app")
    assert.match(appBlock, /Text \{\s*\n\s*id:appLabel/)
    assert.match(appBlock,
        /Controls\.ToolTip\.visible:hovered && \(!view\.prefs\.labels \|\| appLabel\.truncated\)/)
    assert.doesNotMatch(ov, /Accessible\.name\.length>15/)
})

test("SystemSearch guards narrow text widths and keeps Metro contrast", () => {
    const source = files.SystemSearch
    assert.match(source, /width:Math\.max\(0,parent\.width-x-19\)/)
    const rowWidths = source.match(/width:Math\.max\(0,parent\.width-x-14\)/g) || []
    assert.equal(rowWidths.length, 2, "row name and hint widths are clamped")

    const rootExpressions = propertyExpressions(source,
        ["surface", "boxSurface", "textColor", "placeholderColor", "headingColor"])
    const delegateStart = source.indexOf("delegate:Controls.AbstractButton {")
    assert.notEqual(delegateStart, -1)
    const delegateRegion = source.slice(delegateStart, source.indexOf("width:list.width", delegateStart))
    const rowExpressions = {}
    const propPattern = /readonly property (?:bool|color) (\w+):([\s\S]*?)(?=readonly property (?:bool|color) \w+:|$)/g
    let match
    while ((match = propPattern.exec(delegateRegion))) rowExpressions[match[1]] = match[2].trim()
    for (const mode of ["light", "dark"]) {
        const p = looks.palette("metro", mode)
        const skin = {name: "fluent", dark: mode === "dark", mac: false, kde: false, win: true,
            ubuntu: false, ink: p.on_surface, muted: p.secondary, accent: p.primary,
            accentText: p.on_primary, bg: p.surface, cardColor: p.surface}
        const label = `metro ${mode}`
        const context = {Looks: looks, Qt, skin, search: {theme: {panelColor: skin.bg, cardColor: skin.cardColor}, mac: skin.mac}}
        for (const name of ["surface", "boxSurface", "textColor", "placeholderColor", "headingColor"]) {
            context[name] = runInNewContext(rootExpressions[name], context)
            context.search[name] = context[name]
        }
        assert.equal(parse(context.surface).a, 1, `${label}: card surface opaque`)
        assert.equal(parse(context.boxSurface).a, 1, `${label}: search box opaque`)
        atLeast(`${label} query`, context.textColor, context.boxSurface, 7)
        atLeast(`${label} placeholder`, context.placeholderColor, context.boxSurface, 5.5)
        atLeast(`${label} heading`, context.headingColor, context.surface, 5.5)
        for (const state of [{selected: false, hovered: false}, {selected: false, hovered: true},
            {selected: true, hovered: false}, {selected: true, hovered: true}]) {
            const rowContext = {...context, index: 0,
                row: {hovered: state.hovered, activeFocus: false, visualFocus: false}}
            rowContext.search = {...context.search, selected: state.selected ? 0 : 1}
            rowContext.selected = state.selected
            for (const name of ["selectedFill", "rowBg", "accentInk", "labelInk", "hintInk"]) {
                rowContext[name] = runInNewContext(rowExpressions[name], rowContext)
            }
            const stateLabel = `${label} ${state.selected ? "selected" : state.hovered ? "hover" : "idle"}`
            assert.equal(parse(rowContext.rowBg).a, 1, `${stateLabel}: row background opaque`)
            atLeast(`${stateLabel} title`, rowContext.labelInk, rowContext.rowBg, 4.5)
            atLeast(`${stateLabel} hint`, rowContext.hintInk, rowContext.rowBg, 4.5)
            atLeast(`${stateLabel} accent/focus`, rowContext.accentInk, rowContext.rowBg, 4.5)
        }
    }
})

test("SystemLock password field ink stays legible over white and black wallpapers", () => {
    const lock = read("SystemLock.qml")
    const expressions = propertyExpressions(lock, ["fieldBase", "fieldInk"])
    for (const skin of ["mac", "win", "kde", "ubuntu"]) {
        const context = {mac: skin === "mac", win: skin === "win", kde: skin === "kde", ubuntu: skin === "ubuntu"}
        const base = runInNewContext(expressions.fieldBase, context)
        const ink = runInNewContext(expressions.fieldInk, context)
        for (const wallpaper of ["#ffffff", "#000000"]) {
            const field = Qt.tint(wallpaper, base)
            atLeast(`${skin} field over ${wallpaper}`, ink, field, 4.5)
        }
    }
})

test("Metro Live Tiles palette, geometry, sheen and bar/strip styling pass contrast and motion rules", () => {
    const source = files.AppBrowser
    assert.match(source, /readonly property real gridGap:\s*metro \? Math\.max\(5, Math\.round\(7 \* k\)\) : Math\.max\(6, Math\.round\(10 \* k\)\)/)
    assert.match(source, /readonly property real tileRadius:\s*metro \? 2 : squareCurve \? Math\.max\(3, Math\.round\(4 \* Math\.max\(\.9, k\)\)\) : Math\.round\(20 \* Math\.max\(\.9, k\)\)/)
    assert.equal(evaluateBindings(source, ["gridGap"], {metro: true, k: 1}).gridGap, 7)
    assert.equal(evaluateBindings(source, ["gridGap"], {metro: false, k: 1}).gridGap, 10)
    assert.equal(evaluateBindings(source, ["tileRadius"], {metro: true, squareCurve: true, k: 1}).tileRadius, 2)
    assert.equal(evaluateBindings(source, ["tileRadius"], {metro: false, squareCurve: true, k: 1}).tileRadius, 4)

    // Minimal Qt HSV lighter() matching QColor::lighter(factor * 100) for contrast checks.
    const rgbToHsv = (r, g, b) => {
        r /= 255; g /= 255; b /= 255
        const max = Math.max(r, g, b), min = Math.min(r, g, b), d = max - min
        let h = 0
        if (d) {
            if (max === r) h = ((g - b) / d) % 6
            else if (max === g) h = (b - r) / d + 2
            else h = (r - g) / d + 4
            h *= 60
            if (h < 0) h += 360
        }
        return [h, max ? d / max : 0, max]
    }
    const hsvToHex = (h, s, v) => {
        const c = v * s, x = c * (1 - Math.abs((h / 60) % 2 - 1)), m = v - c
        let r = 0, g = 0, b = 0
        if (h < 60) { r = c; g = x }
        else if (h < 120) { r = x; g = c }
        else if (h < 180) { g = c; b = x }
        else if (h < 240) { g = x; b = c }
        else if (h < 300) { r = x; b = c }
        else { r = c; b = x }
        return format((r + m) * 255, (g + m) * 255, (b + m) * 255, 1)
    }
    const qtLighter = (value, factor) => {
        const c = parse(value)
        const [h, s, v] = rgbToHsv(c.r, c.g, c.b)
        const nextV = v * factor
        return nextV <= 1 ? hsvToHex(h, s, nextV) : hsvToHex(h, Math.max(0, s - (nextV - 1)), 1)
    }

    for (const [label, materialLight] of [["light", true], ["dark", false]]) {
        const palette = evaluateBindings(source, ["metroPalette"], {materialLight}).metroPalette
        assert.ok(Array.isArray(palette) && palette.length >= 6, `${label} metroPalette`)
        for (const baseBg of palette) {
            for (const [state, factor] of [["idle", 1], ["hover", 1.08], ["active", 1.12]]) {
                const bg = factor === 1 ? baseBg : qtLighter(baseBg, factor)
                const ink = looks.fitAccent("#ffffff", bg, 5)
                atLeast(`metro ${label} tile ${baseBg} ${state}`, ink, bg, 5)
                atLeast(`metro ${label} tile ${baseBg} ${state} sheen`, ink, Qt.tint(bg, Qt.alpha("#ffffff", .10)), 5)
            }
        }
        const tileColor = runInNewContext(
            "(" + qmlFunction(source, "metroTileColor") + ")",
            {metroPalette: palette}
        )
        assert.equal(tileColor(0, "agenda"), tileColor(5, "agenda"))
        assert.equal(tileColor(2, ""), palette[2])
        assert.equal(tileColor(-1, ""), palette[1])
    }

    const liveFn = runInNewContext("(" + qmlFunction(source, "liveTileValue") + ")", {
        prefs: {minutes: date => "14:29"},
        theme: {model: {now: new Date(0), weather: {temperature: "28°"}}},
        tools: {player: {trackTitle: "Midnight"}},
        apps: [{id: "a"}, {id: "b"}, {id: "c"}]
    })
    assert.equal(liveFn({id: "agenda"}), "14:29")
    assert.equal(liveFn({id: "dashboard"}), "14:29")
    assert.equal(liveFn({id: "weather"}), "28°")
    assert.equal(liveFn({id: "media"}), "Midnight")
    assert.equal(liveFn({id: "now"}), "Midnight")
    assert.equal(liveFn({id: "apps"}), "3")
    assert.equal(liveFn({id: "other"}), "")
    const liveMissing = runInNewContext("(" + qmlFunction(source, "liveTileValue") + ")", {
        prefs: {minutes: () => "unexpected"},
        theme: {},
        tools: {},
        apps: []
    })
    assert.equal(liveMissing({id: "agenda"}), "")
    assert.equal(liveMissing({id: "weather"}), "")
    assert.equal(liveMissing({id: "media"}), "")
    assert.equal(liveMissing({id: "apps"}), "")
    assert.doesNotMatch(qmlFunction(source, "liveTileValue"), /I18n\.t\(/)
    assert.doesNotMatch(source, /ColorAnimation/)

    const favTile = blockFollowing(source, "component FavoriteTile: Controls.AbstractButton {")
    const appTile = blockFollowing(source, "component AppTile: Controls.AbstractButton {")
    for (const [name, block] of [["FavoriteTile", favTile], ["AppTile", appTile]]) {
        assert.match(block, /tileInk:\s*browser\.metro\s*\n\s*\? Looks\.fitAccent\("#ffffff", tileHoverBg, 5\)/, name)
        assert.match(block, /horizontalAlignment:\s*browser\.metro \? Text\.AlignLeft : Text\.AlignHCenter/, name)
        assert.match(block, /scale:\s*tile\.down && browser\.motion \? 0\.97 : 1/, name)
        assert.match(block, /Behavior on scale \{ MotionNumber \{ prefs: browser\.prefs; token: "elementMove"; base: 105; curveName: "expressiveFastEffects" \} \}/, name)
        assert.match(block, /GradientStop \{ position: 0; color: Qt\.alpha\("#ffffff", \.10\) \}/, name)
    }
    assert.match(favTile, /liveValue:\s*browser\.metro \? browser\.liveTileValue\(modelData\) : ""/)
    assert.match(appTile, /visible:\s*browser\.metro && tile\.active/)

    const systemBar = read("SystemBar.qml")
    assert.match(systemBar, /readonly property bool metro:\s*win && prefs\.lookId==="system:windows81"/)
    assert.match(systemBar, /height:\s*strip\.metro\?2:1/)
    assert.match(systemBar, /radius:\s*strip\.ubuntu\?height\/2:strip\.metro\?2:5/)
    assert.match(systemBar, /radius:\s*strip\.metro\?2:height\/2/)
    assert.match(systemBar, /radius:\s*strip\.metro\?0:3/)
    assert.match(systemBar, /strip\.metro\?strip\.accent:strip\.win\?"#0078d4"/)

    const appStrip = read("AppStrip.qml")
    assert.match(appStrip, /readonly property bool metro:\s*skin === "fluent" && prefs\.lookId === "system:windows81"/)
    assert.match(appStrip, /radius:\s*strip\.rail\?10:strip\.metro\?2:5/)
    assert.match(appStrip, /radius:\s*strip\.metro \? 0 : 4/)
    assert.match(appStrip, /radius:\s*strip\.metro\?0:2/)
    assert.match(appStrip, /strip\.metro \? \(strip\.prefs\.darkFor\("fluent"\) \? \(button\.lit \? "#4cc2ff" : "#9fb3c8"\) : \(button\.lit \? "#0067c0" : "#5c6d80"\)\)/)
})

test("WheelScroll accumulates detents, reverses visibly, clamps and honors pixelDelta and reduced motion", () => {
    const source = read("WheelScroll.qml")
    assert.match(source, /import QtQuick/)
    assert.match(source, /NumberAnimation\s*\{/)
    assert.match(source, /required property var prefs/)
    assert.match(source, /duration:\s*prefs\.millis\(145\)/)
    assert.match(source, /easing\.type:\s*Easing\.OutCubic/)
    assert.match(source, /function move\(delta:\s*real,\s*limit:\s*real,\s*pixels:\s*bool\):\s*bool/)

    const movingPrefs = {motion: true, millis: n => n}
    const target = {contentY: 0}
    const wheel = wheelHarness(target, "contentY", movingPrefs)
    assert.equal(wheel.move(0, 300, false), false)
    assert.equal(wheel.starts, 0)

    // Same-direction detents accumulate toward one target; reversal starts from the visible position.
    assert.equal(wheel.move(50, 300, false), true)
    assert.equal(wheel.starts, 1)
    assert.equal(wheel.running, true)
    assert.equal(wheel.from, 0)
    assert.equal(wheel.to, 50)
    assert.equal(target.contentY, 0)
    target.contentY = 25
    assert.equal(wheel.move(30, 300, false), true)
    assert.equal(wheel.from, 25)
    assert.equal(wheel.to, 80)
    assert.equal(target.contentY, 25)
    assert.equal(wheel.starts, 2)
    target.contentY = 70
    assert.equal(wheel.move(-100, 300, false), true)
    assert.equal(wheel.from, 70)
    assert.equal(wheel.to, 0)
    assert.equal(target.contentY, 70)
    assert.equal(wheel.starts, 3)

    // Limits clamp detents and ignore movement past an edge.
    const boundedTarget = {contentY: 0}
    const bounded = wheelHarness(boundedTarget, "contentY", movingPrefs)
    assert.equal(bounded.move(250, 300, false), true)
    boundedTarget.contentY = 100
    assert.equal(bounded.move(100, 300, false), true)
    assert.equal(bounded.to, 300)
    assert.equal(bounded.starts, 2)
    assert.equal(bounded.move(50, 300, false), false)
    assert.equal(bounded.starts, 2)
    assert.equal(bounded.running, true)
    boundedTarget.contentY = 300
    bounded.running = false
    const cancels = bounded.cancels
    assert.equal(bounded.move(10, 300, false), false)
    assert.equal(bounded.starts, 2)
    assert.ok(bounded.cancels > cancels)
    assert.equal(bounded.move(-400, 300, false), true)
    assert.equal(bounded.to, 0)
    boundedTarget.contentY = 0
    bounded.running = false
    assert.equal(bounded.move(-10, 300, false), false)
    assert.equal(bounded.move(40, 0, false), false)

    // pixelDelta jumps directly without starting an animation, even mid-flight.
    const pixelTarget = {contentY: 0}
    const pixel = wheelHarness(pixelTarget, "contentY", movingPrefs)
    assert.equal(pixel.move(45, 300, true), true)
    assert.equal(pixelTarget.contentY, 45)
    assert.equal(pixel.starts, 0)
    assert.equal(pixel.running, false)
    assert.equal(pixel.move(20, 300, false), true)
    pixelTarget.contentY = 12
    assert.equal(pixel.move(30, 300, true), true)
    assert.equal(pixelTarget.contentY, 42)
    assert.equal(pixel.running, false)
    assert.equal(pixel.starts, 1)
    assert.equal(pixel.move(1000, 300, true), true)
    assert.equal(pixelTarget.contentY, 300)
    assert.equal(pixel.move(10, 300, true), false)

    // Reduced motion sets the clamped position immediately for wheel detents too.
    const reducedTarget = {contentY: 0}
    const reduced = wheelHarness(reducedTarget, "contentY", {motion: false, millis: () => 0})
    assert.equal(reduced.move(75, 300, false), true)
    assert.equal(reducedTarget.contentY, 75)
    assert.equal(reduced.starts, 0)
    assert.equal(reduced.running, false)
    assert.equal(reduced.move(-100, 300, false), true)
    assert.equal(reducedTarget.contentY, 0)
    assert.equal(reduced.move(-10, 300, false), false)
})

test("MetroStart and LauncherGrid interrupt animating scroll on drag, navigation, reset and resize", () => {
    const metro = read("MetroStart.qml")
    assert.match(metro, /readonly property real wheelFactor:\s*1\.65/)
    assert.match(metro, /onMovementStarted:\{wheel\.stop\(\);start\.keyboardNavigation=false\}/)
    assert.match(metro, /onVisibleChanged:if \(!visible\) \{wheel\.stop\(\);cancelFlick\(\)\}/)
    assert.match(metro, /onContentWidthChanged:wheel\.stop\(\)/)
    assert.match(metro, /onWidthChanged:wheel\.stop\(\)/)
    const extractOnWheel = source => {
        const at = source.indexOf("WheelHandler {")
        assert.notEqual(at, -1, "missing WheelHandler")
        const open = source.indexOf("{", at)
        const block = source.slice(open, matchingBrace(source, open) + 1)
        const wheelAt = block.indexOf("onWheel:")
        assert.notEqual(wheelAt, -1, "missing onWheel")
        const rest = block.slice(wheelAt + "onWheel:".length).trimStart()
        const arrowOpen = rest.indexOf("{", rest.indexOf("=>"))
        return rest.slice(0, matchingBrace(rest, arrowOpen) + 1)
    }
    const calls = []
    const startState = {keyboardNavigation: true, pitch: 100, wheelFactor: 1.65}
    const stripState = {contentWidth: 1000, width: 400}
    const metroWheel = new Function("start", "strip", "wheel", `return (${extractOnWheel(metro)})`)(
        startState, stripState, {move: (...args) => calls.push(args)}
    )
    let event = {pixelDelta: {x: -40, y: 0}, angleDelta: {x: 0, y: 0}, accepted: false}
    metroWheel(event)
    assert.equal(event.accepted, true)
    assert.equal(startState.keyboardNavigation, false)
    assert.deepEqual(calls[0], [66, 600, true])
    event = {pixelDelta: {x: 0, y: 0}, angleDelta: {x: 0, y: 120}, accepted: false}
    metroWheel(event)
    assert.equal(event.accepted, true)
    assert.deepEqual(calls[1], [-165, 600, false])
    assert.equal(startState.wheelFactor, 1.65)

    const resetCtx = {
        stopped: 0, cancelled: 0, cursor: 4, keyboardNavigation: true, tab: "home",
        wheel: {stop: () => resetCtx.stopped++},
        strip: {contentX: 140, cancelFlick: () => resetCtx.cancelled++}
    }
    runInNewContext(qmlFunction(metro, "resetScroll"), resetCtx)
    resetCtx.resetScroll()
    assert.equal(resetCtx.stopped, 1)
    assert.equal(resetCtx.cancelled, 1)
    assert.equal(resetCtx.strip.contentX, 0)
    assert.equal(resetCtx.cursor, 0)
    assert.equal(resetCtx.keyboardNavigation, false)
    assert.equal(resetCtx.tab, "")
    const revealCtx = {
        stopped: 0, cancelled: 0, cursor: 0, pitch: 100, inset: 20, width: 400,
        tiles: [{x: 0, w: 2}],
        wheel: {stop: () => revealCtx.stopped++},
        strip: {contentX: 500, width: 400, contentWidth: 1200, cancelFlick: () => revealCtx.cancelled++}
    }
    runInNewContext(qmlFunction(metro, "reveal"), revealCtx)
    revealCtx.reveal()
    assert.equal(revealCtx.stopped, 1)
    assert.equal(revealCtx.cancelled, 1)
    assert.equal(revealCtx.strip.contentX, 0)

    assert.match(files.LauncherGrid, /onMovementStarted:\s*wheelScroll\.stop\(\)/)
    assert.match(files.LauncherGrid, /onContentHeightChanged:\s*wheelScroll\.stop\(\)/)
    assert.match(files.LauncherGrid, /onHeightChanged:\s*wheelScroll\.stop\(\)/)
    assert.match(files.LauncherGrid, /onCurrentIndexChanged:\s*settle\(\)/)
    assert.match(files.LauncherGrid, /onHighlightMoveDurationChanged:\s*settle\(\)/)
})

test("DesktopAppPicker presents icons, long names, pinned state and one clear selection in both callers", () => {
    const source = read("DesktopAppPicker.qml")
    for (const [type, name] of [["var", "prefs"], ["color", "ink"], ["color", "surface"],
        ["color", "accent"], ["color", "accentText"]]) {
        assert.match(source, new RegExp(`required property ${type} ${name}\\b`))
    }
    assert.equal((source.match(/Controls\.ComboBox\s*\{/g) || []).length, 1)
    assert.equal((source.match(/popup:Controls\.Popup\s*\{/g) || []).length, 1)
    assert.match(source, /model:\s*picker\.items/)
    assert.match(source, /enabled:count>0/)
    assert.match(source, /contentItem:AppLabel \{app:picker\.items\[apps\.currentIndex\]\}/)
    assert.match(source, /textRole:\s*"name";\s*valueRole:\s*"id"/)
    assert.match(source, /text:apps\.popup\.visible\?"▴":"▾"/)
    const label = blockFollowing(source, "component AppLabel:Item {")
    assert.match(label, /parent\.app\?\.entry\?\.icon \? picker\.prefs\.host\.iconUrl\(parent\.app\.entry\.icon\) : ""/)
    assert.match(label, /text:parent\.app\?\.name \|\| ""/)
    assert.match(label, /textFormat:Text\.PlainText;elide:Text\.ElideRight/)
    assert.match(label, /font\.pixelSize:14;color:picker\.ink/)

    const delegate = blockFollowing(source, "delegate: Controls.ItemDelegate {")
    assert.match(delegate, /readonly property bool chosen:apps\.currentIndex===index/)
    assert.match(delegate, /readonly property bool fixedApp:picker\.prefs\.desktopApps\.includes\(modelData\.id\)/)
    assert.match(delegate, /Accessible\.selected:chosen/)
    assert.match(delegate, /hoverEnabled:true/)
    assert.match(delegate, /highlighted:apps\.highlightedIndex===index/)
    assert.match(delegate, /background:Rectangle/)
    assert.match(delegate, /option\.chosen\?Qt\.alpha\(picker\.accent,\.24\):option\.hovered\|\|option\.highlighted\?Qt\.alpha\(picker\.ink,\.1\)/)
    assert.match(delegate, /border\.color:option\.highlighted\?picker\.accent/)
    assert.match(delegate, /option\.fixedApp\?I18n\.t\("Fixados"\)/)
    assert.match(delegate, /option\.chosen\?"   ✓"/)
    assert.match(delegate, /AppLabel \{app:option\.modelData;width:Math\.max\(0,parent\.width-marker\.width-12\)/)
    const popup = blockFollowing(source, "popup:Controls.Popup {")
    assert.match(popup, /implicitHeight:Math\.min\(330,apps\.count\*40\+10\)/)
    assert.match(popup, /contentItem:ListView \{[\s\S]*model:apps\.popup\.visible\?apps\.delegateModel:null/)
    assert.match(popup, /currentIndex:apps\.highlightedIndex/)
    assert.match(popup, /boundsBehavior:Flickable\.StopAtBounds/)
    assert.match(popup, /Controls\.ScrollBar\.vertical:Controls\.ScrollBar/)

    const itemsAt = source.indexOf("readonly property var items:")
    const itemsEnd = source.indexOf("\n    readonly property string key", itemsAt)
    assert.notEqual(itemsAt, -1)
    assert.notEqual(itemsEnd, -1)
    const itemsExpr = source.slice(source.indexOf(":", itemsAt) + 1, itemsEnd).trim()
    const evaluateItems = prefs => runInNewContext(itemsExpr, {prefs})
    const installed = [
        {id: "app:org.kde.ark", name: "Ark", entry: {icon: "ark"}},
        {id: "app:org.kde.dolphin", name: "Dolphin", entry: {icon: "system-file-manager"}},
        {id: "app:org.example.long", name: "Aplicativo com um nome excepcionalmente longo para testar a reticência", entry: {icon: "long"}},
        {id: "not-an-app", name: "Invalid", entry: {icon: "invalid"}}
    ]
    const makePrefs = desktopApps => ({
        desktopApps,
        apps: installed,
        validDesktopKey: key => typeof key === "string" && key.startsWith("app:") && key.length > 4,
        resolve: key => {
            const found = installed.find(app => app.id === key)
            return found ? {...found, missing: false}
                : {id: key, name: "Indisponível", symbol: "apps", entry: null, missing: true}
        },
        host: {iconUrl: icon => "image://icons/" + icon}
    })
    assert.deepEqual(evaluateItems(makePrefs([])), installed.filter(app => app.id.startsWith("app:")))
    const items = evaluateItems(makePrefs(["app:org.example.gone", "app:org.kde.ark", "app:org.example.long"]))
    assert.deepEqual(items.map(app => app.id), [
        "app:org.example.gone", "app:org.kde.ark", "app:org.example.long", "app:org.kde.dolphin"
    ])
    assert.equal(items[0].name, "Indisponível · org.example.gone")
    assert.equal(items[1].name, "Ark")
    assert.match(items[2].name, /excepcionalmente longo/)
    // A full 32-item pinned list stays complete and unique.
    const fullApps = Array.from({length: 40}, (_, i) => ({
        id: "app:example.app" + i, name: "Aplicativo " + i, entry: {icon: "icon" + i}
    }))
    const fullPrefs = makePrefs(fullApps.slice(0, 32).map(app => app.id))
    fullPrefs.apps = fullApps
    const fullItems = evaluateItems(fullPrefs)
    assert.equal(fullItems.length, 40)
    assert.equal(new Set(fullItems.map(app => app.id)).size, 40)
    assert.deepEqual(fullItems.slice(0, 32).map(app => app.id), fullApps.slice(0, 32).map(app => app.id))
    const translations = {}
    runInNewContext(read("Translations.js"), translations)
    const catalog = runInNewContext("en", translations)
    for (const match of source.matchAll(/I18n\.t\("((?:[^"\\]|\\.)*)"\)/g)) {
        assert.ok(Object.hasOwn(catalog, match[1]), `DesktopAppPicker: missing translation for ${match[1]}`)
    }

    const keyExpr = /readonly property string key:\s*([^\n]+)/.exec(source)[1]
    const pinnedExpr = /readonly property bool pinned:\s*([^\n]+)/.exec(source)[1]
    assert.equal(runInNewContext(keyExpr, {apps: {currentValue: "app:org.kde.ark"}}), "app:org.kde.ark")
    assert.equal(runInNewContext(keyExpr, {apps: {}}), "")
    assert.equal(runInNewContext(pinnedExpr, {prefs: makePrefs(["app:org.kde.ark"]), key: "app:org.kde.ark"}), true)
    assert.equal(runInNewContext(pinnedExpr, {prefs: makePrefs(["app:org.kde.ark"]), key: "app:org.kde.dolphin"}), false)
    assert.match(source, /enabled:\s*!!picker\.key && \(picker\.pinned \|\| picker\.prefs\.desktopApps\.length<32\)/)

    // Both callers pass every required property and keep the picker visible without extra wrappers.
    for (const caller of ["SettingsLooks.qml", "LookSettings.qml"]) {
        const text = read(caller)
        const at = text.indexOf("DesktopAppPicker {")
        assert.notEqual(at, -1, `${caller}: missing DesktopAppPicker`)
        const block = text.slice(at, matchingBrace(text, text.indexOf("{", at)) + 1)
        for (const property of ["width", "prefs", "ink", "surface", "accent", "accentText"]) {
            assert.match(block, new RegExp(`\\b${property}:`), `${caller}: missing ${property}`)
        }
    }
})

test("Embedded Dashboard uses its own bounds, center alignment and no popup anchor translation", () => {
    const dash = read("Dashboard.qml")
    assert.match(dash, /readonly property real leftPad:\s*embedded \? 0 : prefs\.panelInset\("left"\)\+10/)
    assert.match(dash, /readonly property real topPad:\s*embedded \? 0 : prefs\.panelInset\("top"\)\+10/)
    assert.match(dash, /readonly property real availableWidth:\s*Math\.max\(1,embedded \? width : width-leftPad-prefs\.panelInset\("right"\)-10\)/)
    assert.match(dash, /readonly property real availableHeight:\s*Math\.max\(1,embedded \? height : height-topPad-prefs\.panelInset\("bottom"\)-10\)/)
    assert.match(dash, /readonly property bool anchored:\s*!dash\.embedded && dash\.tools\.pointerOpen && dash\.tools\.triggerAnchor\.valid/)
    assert.match(dash, /readonly property var triggerShift:\s*anchored \? dash\.tools\.triggerOffsetFor\(x, y, width \* scale, height \* scale, 14\) : null/)
    assert.match(dash, /y:\s*dash\.topPad \+ Math\.max\(0,dash\.availableHeight-height\*scale\) \*\s*\n\s*\(dash\.embedded \? \.5 : /)
    assert.match(dash, /y:\s*dash\.embedded \? 0 : board\.anchored \? board\.triggerShift\.y \* dash\.tools\.retreat :/)
    assert.match(read("MetroStart.qml"), /Dashboard \{\s*\n\s*tools:start\.tools; embedded:true/)
})

test("cancelled widget drags restore the exact draft and history from pointer-down", () => {
    const source = read("WidgetFrame.qml")
    const frame = {
        mouse: {
            fromDraft: {clock: {x: 0.1, y: 0.2, zoom: 1}},
            fromHistory: {current: {clock: {x: 0.1, y: 0.2, zoom: 1}}, past: [], future: []}
        },
        canvas: {
            draft: {clock: {x: 0.7, y: 0.8, zoom: 1.2}},
            history: {current: {clock: {x: 0.7, y: 0.8, zoom: 1.2}}, past: [{}], future: []},
            finished: 0,
            placementFinished() { this.finished++ }
        }
    }
    const beforeDraft = frame.mouse.fromDraft
    const beforeHistory = frame.mouse.fromHistory
    const scope = {tile: frame, mouse: frame.mouse}
    runInNewContext(qmlFunction(source, "cancelPlacement"), scope)
    scope.cancelPlacement()

    assert.equal(frame.canvas.draft, beforeDraft)
    assert.equal(frame.canvas.history, beforeHistory)
    assert.equal(frame.canvas.finished, 1)
    assert.match(source, /fromDraft\s*=\s*tile\.canvas\.draft/)
    assert.match(source, /fromHistory\s*=\s*tile\.canvas\.history/)
    assert.match(source, /onCanceled:\s*tile\.cancelPlacement\(\)/)
})
