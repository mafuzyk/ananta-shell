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
