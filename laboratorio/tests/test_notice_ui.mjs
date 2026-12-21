// Static contract and contrast checks for the themed notification surfaces.
import test from "node:test"
import assert from "node:assert/strict"
import {readFileSync} from "node:fs"
import {runInNewContext} from "node:vm"

const read = name => readFileSync(new URL("../" + name, import.meta.url), "utf8")
const style = read("NoticeStyle.qml")
const button = read("NoticeButton.qml")
const card = read("NoticeCard.qml")
const panel = read("NoticePanel.qml")
const banner = read("NoticeBanner.qml")

const looks = {}
runInNewContext(read("Looks.js"), looks)
const settings = read("SettingsStyle.qml")

function parseColor(value) {
    const match = /^#([0-9a-f]{2})?([0-9a-f]{6})$/i.exec(String(value).trim())
    assert.ok(match, "expected hex color, got " + value)
    const rgb = [0, 2, 4].map(i => parseInt(match[2].slice(i, i + 2), 16))
    return {r: rgb[0], g: rgb[1], b: rgb[2], a: match[1] ? parseInt(match[1], 16) / 255 : 1}
}
function formatColor(r, g, b, a) {
    const rgb = [r, g, b].map(v => Math.max(0, Math.min(255, Math.round(v))).toString(16).padStart(2, "0")).join("")
    return a < 1 ? "#" + Math.round(a * 255).toString(16).padStart(2, "0") + rgb : "#" + rgb
}
const QmlQt = {
    alpha(value, alpha) {
        const c = parseColor(value)
        return formatColor(c.r, c.g, c.b, alpha)
    },
    tint(base, overlay) {
        const b = parseColor(base), o = parseColor(overlay)
        return formatColor(o.r * o.a + b.r * (1 - o.a), o.g * o.a + b.g * (1 - o.a),
            o.b * o.a + b.b * (1 - o.a), 1)
    }
}
function propertyExpressions(source, names) {
    const out = {}
    for (const name of names) {
        const at = source.search(new RegExp(`readonly property (?:color|bool|int|real|string|var)\\s+${name}:`))
        assert.notEqual(at, -1, `missing property ${name}`)
        const start = source.indexOf(":", at) + 1
        const tail = source.slice(start)
        const end = tail.search(/\n\s*(?:readonly property|property\s|function\s|component\s|signal\s|\/\/|\})/)
        out[name] = (end < 0 ? tail : tail.slice(0, end)).trim()
    }
    return out
}

test("NoticeStyle uses popupSurface and fitAccent for Material light and dark contrast", () => {
    assert.match(style, /Looks\.popupSurface\(theme\)/)
    assert.match(style, /readonly property bool materialDark:\s*Looks\.luminance\(materialSurface\)\s*<\s*0\.5/)
    assert.match(style, /readonly property color text:\s*material \? Looks\.fitAccent\(theme\.ink, paper, 7\) : ink/)
    assert.match(style, /readonly property color hint:\s*material \? Looks\.fitAccent\(Qt\.tint\(paper, theme\.faint\), paper, 5\.5\) : muted/)
    assert.match(style, /readonly property color highlightText:\s*Looks\.fitAccent\(material \? theme\.accentText : accentText, highlight\)/)
    assert.match(style, /readonly property color tint:\s*Looks\.fitAccent\(material \? theme\.accent : accent, paper\)/)
    assert.match(style, /readonly property color danger:\s*Looks\.fitAccent\(material \? \(materialDark \? theme\.error \|\| error : "#ba1a1a"\) : error, paper\)/)

    // Simulate Material light palette over a dark custom panelColor.
    const lightSurface = looks.popupSurface({colors:{surface:"#fcf8ff"}, ink:"#1b1b1f", panelColor:"#191729"})
    assert.equal(lightSurface, "#fcf8ff")
    assert.ok(looks.contrastRatio(looks.fitAccent("#1b1b1f", lightSurface, 7), lightSurface) >= 7)
    assert.ok(looks.contrastRatio(looks.fitAccent("#4f5b92", lightSurface), lightSurface) >= 4.5)
    assert.ok(looks.contrastRatio(looks.fitAccent("#b11d32", lightSurface), lightSurface) >= 4.5)
})

test("NoticeButton and NoticeCard reuse s.danger instead of hardcoded dark error hexes", () => {
    assert.doesNotMatch(button, /#ffb4a[ab]/i)
    assert.doesNotMatch(card, /#ffb4a[ab]/i)
    assert.match(button, /readonly property color emphasis:\s*destructive \? s\.danger : s\.tint/)
    assert.match(button, /readonly property color labelColor:/)
    assert.match(card, /readonly property color mark:\s*message\?\.urgent \? s\.danger : s\.tint/)
})

test("NoticeCard adapts action columns and right-edge spacing for narrow widths", () => {
    assert.match(card, /readonly property int actionColumns:/)
    assert.match(card, /columns:card\.actionColumns/)
    assert.match(card, /id:cardControls/)
    assert.match(card, /x:cardControls\.x-width-6/)
    assert.match(card, /readonly property real rightEdgeGap:/)
    assert.match(card, /hover\.containsMouse && \(openable \|\| canExpand\)/)
})

test("NoticePanel has no duplicate footerZoneMax and guards empty/narrow states", () => {
    const footerMatches = panel.match(/readonly property int footerZoneMax:/g) || []
    assert.equal(footerMatches.length, 1)
    assert.equal(panel.match(/width:panel.footerHeight\?parent.width:implicitWidth/g)?.length, 3)
    assert.match(panel, /width:Math\.min\(panel\.footerRoom-clearZone\.width,panel\.asking\?cancelButton\.implicitWidth:quietButton\.implicitWidth\)/)
    assert.match(panel, /width:clearButton\.visible\?Math\.min\(panel\.footerZoneMax,clearButton\.implicitWidth\)/)
    assert.match(panel, /wrapMode:Text\.Wrap;maximumLineCount:2/)
    assert.match(banner, /visual\.materialDark/)
})

test("Notification actions account for the selected card and confirmation backgrounds", () => {
    const formula = button.match(/readonly property color labelColor:\s*([\s\S]+?)\n    property bool plain/)
    assert.ok(formula)
    const Qt = { tint: (underlay, fill) => {
        assert.equal(fill, "transparent")
        return underlay.value
    }}
    for (const [ink, background, opacity] of [
        ["#4f5b92", "#cecfe0", 1], ["#c1bfff", "#52506b", 1], ["#b11d32", "#ddccd5", .94]
    ]) {
        const color = runInNewContext(formula[1], { Looks: looks, preferredInk: ink, Qt,
            underlay: {a: opacity, value: background}, fill: {color: "transparent"} })
        assert.ok(looks.contrastRatio(color, background) >= 4.5)
    }
    assert.match(card, /underlay:\s*card\.color/)
})

test("NoticeStyle keeps readable text on all six themes in light and dark paper", () => {
    const styleExpressions = propertyExpressions(style,
        ["materialSurface", "materialDark", "opaqueSurface", "materialCard", "paper", "text", "hint", "tint", "danger"])
    const settingsExpressions = propertyExpressions(settings, ["ink", "muted", "error", "primary"])
    const skins = [
        {label: "Material", flags: {mac: false, kde: false, win: false, metro: false, ubuntu: false}},
        {label: "KDE Plasma (breeze)", flags: {mac: false, kde: true, win: false, metro: false, ubuntu: false}},
        {label: "Windows 11 (fluent)", flags: {mac: false, kde: false, win: true, metro: false, ubuntu: false}},
        {label: "Windows 8.1 Revamped (metro + fluent)", flags: {mac: false, kde: false, win: true, metro: true, ubuntu: false}},
        {label: "macOS (apple)", flags: {mac: true, kde: false, win: false, metro: false, ubuntu: false}},
        {label: "Ubuntu (yaru)", flags: {mac: false, kde: false, win: false, metro: false, ubuntu: true}}
    ]
    for (const skin of skins) {
        const material = skin.label === "Material"
        for (const dark of [false, true]) {
            const tokenContext = {...skin.flags, dark, Looks: looks, Qt: QmlQt,
                theme: {dynamicAccent: () => "#000000"}}
            for (const name of ["ink", "muted", "error", "primary"]) {
                tokenContext[name] = runInNewContext(settingsExpressions[name], tokenContext)
            }
            const context = {
                Looks: looks, Qt: QmlQt, dark, material, ...skin.flags,
                ink: tokenContext.ink, muted: tokenContext.muted, accent: tokenContext.primary,
                error: tokenContext.error, theme: null,
                materialSurface: "#000000", materialDark: dark, opaqueSurface: "#000000", materialCard: "#000000"
            }
            if (material) {
                const tokens = looks.themeTokens("material", dark)
                context.theme = {
                    ink: tokens.ink, accent: tokens.accent, accentText: tokens.accentText,
                    panelColor: tokens.surface, cardColor: tokens.surfaceContainer,
                    faint: dark ? "#c5c3da" : "#414149"
                }
                context.materialSurface = runInNewContext(styleExpressions.materialSurface, context)
                context.materialDark = runInNewContext(styleExpressions.materialDark, context)
                context.opaqueSurface = runInNewContext(styleExpressions.opaqueSurface, context)
                context.materialCard = runInNewContext(styleExpressions.materialCard, context)
            }
            for (const name of ["paper", "text", "hint", "tint", "danger"]) {
                context[name] = runInNewContext(styleExpressions[name], context)
            }
            const label = `${skin.label} ${dark ? "dark" : "light"}`
            assert.match(context.paper, /^#[0-9a-f]{6,8}$/i, `${label}: paper`)
            for (const [name, floor] of [["text", 7], ["hint", 4.5], ["tint", 4.5], ["danger", 4.5]]) {
                const ratio = looks.contrastRatio(context[name], context.paper)
                assert.ok(ratio >= floor - .02,
                    `${label}: ${name} ${context[name]} on paper ${context.paper} is ${ratio.toFixed(2)}, expected >= ${floor}`)
            }
        }
    }
})

test("Metro adds sharp geometry and tokens across notification surfaces", () => {
    assert.match(style,
        /dark \? \(metro \? "#1d222b" : kde \? "#31363b" : "#343437"\) : "#ffffff"/)
    assert.match(panel,
        /border\.color:s\.metro \? Qt\.alpha\(s\.tint, \.38\) : Qt\.alpha\(s\.text, s\.kde \? \.29 : \.16\)/)
    assert.match(panel, /radius:s\.material\?24:s\.metro\?4:s\.kde\?8:s\.win\?10:32/)
    assert.match(card, /radius:card\.s\.metro\?0:2/)
    assert.match(card, /radius:card\.s\.material\?height\/2:card\.s\.metro\?2:width\*\.24/)
    assert.match(card, /border\.color:selected\?s\.tint:card\.s\.metro\?Qt\.alpha\(card\.s\.tint,\.28\):s\.lineColor/)
    assert.match(button,
        /radius:button\.s\.material \|\| button\.s\.mac \|\| button\.plain \? height\/2 : button\.s\.metro \? 2 : button\.s\.kde \? 4 : button\.s\.win \? 5 : 9/)
    assert.match(banner, /blur: visual\.mac \? 34 : visual\.metro \? 14 : 24/)
    assert.match(banner, /radius:visual\.metro \? 0 : 2/)
})

test("NoticeButton hover follows highlight luminance instead of a fixed lighten", () => {
    const hover = button.match(/button\.hovered \? Qt\.tint\(button\.s\.highlight, Qt\.alpha\(Looks\.luminance\(button\.s\.highlight\)<\.5 \? "#ffffff" : "#000000", \.08\)\) : button\.s\.highlight/)
    assert.ok(hover)
    const evaluate = highlight => runInNewContext(hover[0],
        {button: {hovered: true, s: {highlight}}, Qt: QmlQt, Looks: looks})
    const darkHighlight = "#0067c0"
    const lightHighlight = "#c1c1ff"
    assert.ok(looks.luminance(evaluate(darkHighlight)) > looks.luminance(darkHighlight))
    assert.ok(looks.luminance(evaluate(lightHighlight)) < looks.luminance(lightHighlight))
})
