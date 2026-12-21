// Static contract and contrast checks for QuickControls, SystemControls,
// UtilityStrip and DeviceLinks across the 5 themes and light/dark palettes.
import test from "node:test"
import assert from "node:assert/strict"
import {readFileSync} from "node:fs"
import {runInNewContext} from "node:vm"

const read = name => readFileSync(new URL("../" + name, import.meta.url), "utf8")
const quick = read("QuickControls.qml")
const system = read("SystemControls.qml")
const strip = read("UtilityStrip.qml")
const links = read("DeviceLinks.qml")

const looks = {}
runInNewContext(read("Looks.js"), looks)

function parseHex(color) {
    const raw = String(color).trim().replace(/^#/, "")
    if (raw.length === 8) {
        return {
            a: parseInt(raw.slice(0, 2), 16) / 255,
            r: parseInt(raw.slice(2, 4), 16),
            g: parseInt(raw.slice(4, 6), 16),
            b: parseInt(raw.slice(6, 8), 16),
        }
    }
    return {
        a: 1,
        r: parseInt(raw.slice(0, 2), 16),
        g: parseInt(raw.slice(2, 4), 16),
        b: parseInt(raw.slice(4, 6), 16),
    }
}

function toHex(rgb) {
    return "#" + [rgb.r, rgb.g, rgb.b]
        .map(v => Math.max(0, Math.min(255, Math.round(v))).toString(16).padStart(2, "0"))
        .join("")
}

function alpha(color, a) {
    const c = parseHex(color)
    return { ...c, a }
}

function tint(base, over) {
    const b = typeof base === "string" ? parseHex(base) : base
    const o = typeof over === "string" ? parseHex(over) : over
    const a = o.a ?? 1
    return toHex({
        r: b.r * (1 - a) + o.r * a,
        g: b.g * (1 - a) + o.g * a,
        b: b.b * (1 - a) + o.b * a,
    })
}

const materialPalettes = [
    {
        name: "material-dark",
        colors: { surface: "#16151e" },
        panelColor: "#16151e",
        ink: "#f0ebfa",
        faint: alpha("#f0ebfa", 0.77),
        accent: "#c1bfff",
        accentText: "#232258",
        chip: "#282736",
    },
    {
        name: "material-light-dark-panel",
        colors: { surface: "#fcf8ff" },
        panelColor: "#41435e",
        ink: "#1b1b1f",
        faint: alpha("#1b1b1f", 0.77),
        accent: "#4f5b92",
        accentText: "#ffffff",
        chip: "#e3e1ec",
    },
]

test("QuickControls resolves Material popupSurface for both card and detailCard", () => {
    assert.match(quick, /import "Looks\.js" as Looks/)
    assert.match(quick, /readonly property color panelBg: material \? Qt\.alpha\(Looks\.popupSurface\(theme\), 1\) : surface\.panelColor/)
    assert.match(quick, /color:quick\.panelBg/)
    assert.match(quick, /color:surface\.material\?quick\.panelBg:surface\.panelColor/)
    assert.doesNotMatch(quick, /color:surface\.ui\.panelColor/)
    assert.doesNotMatch(quick, /color:quick\.theme\.panelColor/)

    for (const p of materialPalettes) {
        const panelBg = looks.popupSurface(p)
        const ink = looks.fitAccent(p.ink, panelBg, 7)
        const faint = looks.fitAccent(tint(panelBg, p.faint), panelBg, 5.0)
        const inactiveBg = tint(panelBg, alpha(ink, 0.095))
        const inactiveFg = looks.fitAccent(p.ink, inactiveBg, 7)
        const accentInk = looks.fitAccent(p.accentText, p.accent, 4.5)
        const noteActive = looks.fitAccent(tint(p.accent, alpha(accentInk, 0.82)), p.accent, 4.5)
        const noteInactive = looks.fitAccent(tint(inactiveBg, alpha(inactiveFg, 0.82)), inactiveBg, 4.5)
        const focusRing = looks.fitAccent(p.accent, panelBg, 4.5)

        assert.ok(looks.contrastRatio(ink, panelBg) >= 7, `${p.name} ink`)
        assert.ok(looks.contrastRatio(faint, panelBg) >= 5.0, `${p.name} faint`)
        assert.ok(looks.contrastRatio(inactiveFg, inactiveBg) >= 7, `${p.name} inactiveFg`)
        assert.ok(looks.contrastRatio(accentInk, p.accent) >= 4.5, `${p.name} accentInk`)
        assert.ok(looks.contrastRatio(noteActive, p.accent) >= 4.5, `${p.name} noteActive`)
        assert.ok(looks.contrastRatio(noteInactive, inactiveBg) >= 4.5, `${p.name} noteInactive`)
        assert.ok(looks.contrastRatio(focusRing, panelBg) >= 4.5, `${p.name} focusRing`)
    }
})

test("QuickControls replaces hardcoded white focus and hover borders", () => {
    assert.doesNotMatch(quick, /border\.color:.*"white"/)
    assert.match(quick, /border\.color:b\.selected\?quick\.accentInk:quick\.focusRing/)
    assert.match(quick, /border\.color:tile\.active\?tile\.fg:quick\.focusRing/)
    assert.match(quick, /border\.color:drag\.visualFocus\?quick\.accentInk:quick\.panelBg/)
    assert.match(quick, /color:tile\.bgColor/)
    assert.match(quick, /Looks\.fitAccent\(quick\.accentInk,bgColor,4\.5\)/)
    for (const fill of ["#4f5b92", "#c1bfff", "#777777", "#0067c0"]) {
        const ink = looks.foregroundFor(fill)
        const hover = tint(fill, alpha(looks.luminance(fill) < .5 ? "#ffffff" : "#000000", .075))
        const focus = looks.fitAccent(ink, hover, 4.5)
        assert.ok(looks.contrastRatio(focus, hover) >= 4.5)
    }
})

test("SystemControls avoids opacity fade on disabled toggle text and bright dark-mode hover", () => {
    assert.match(system, /DesktopSurface \{id:chromePalette;theme:center\.theme;name:center\.skin\}/)
    assert.doesNotMatch(system, /opacity:button\.enabled\?1:\.57/)
    assert.doesNotMatch(system, /"#6fffffff"/)
    assert.doesNotMatch(system, /"#263b4350"/)
    assert.doesNotMatch(system, /"#13353a46"/)
    assert.match(system, /border\.color:button\.visualFocus\?center\.focusColor/)
    assert.match(system, /border\.color:slider\.visualFocus\?center\.focusColor/)
    assert.match(system, /color:center\.mac && chromePalette\.dark\?"white":center\.primary/)

    const nativeThemes = [
        ["apple-dark", "#2b2b2d", "#f6f6f7", "#c2c2c9", "#0a84ff"],
        ["apple-light", "#ededee", "#212124", "#656569", "#007aff"],
        ["fluent-dark", "#212329", "#f6f6f7", "#c2c2c9", "#60cdff"],
        ["fluent-light", "#eff3f9", "#191a1d", "#565a60", "#0067c0"],
        ["yaru-dark", "#414142", "#f6f6f7", "#c2c2c9", "#e95420"],
        ["yaru-light", "#e5e5e6", "#262626", "#606061", "#e95420"],
        ["breeze-dark", "#232629", "#eff0f1", "#c2c2c9", "#3daee9"],
        ["breeze-light", "#fcfcfc", "#232629", "#565a60", "#3daee9"],
        ["metro-dark", "#1d222b", "#f6f6f7", "#c2c2c9", "#4cc2ff"],
        ["metro-light", "#f3f5f8", "#191a1d", "#565a60", "#0067c0"],
    ]
    for (const [name, plate, ink, soft, accent] of nativeThemes) {
        const dark = name.endsWith("-dark")
        const hover = tint(plate, alpha(ink, dark ? 0.14 : 0.08))
        const disabledText = looks.fitAccent(soft, plate, 4.5)
        const focus = looks.fitAccent(accent, plate, 4.5)
        assert.ok(looks.contrastRatio(ink, hover) >= 4.5, `${name} hover ink`)
        assert.ok(looks.contrastRatio(disabledText, plate) >= 4.5, `${name} disabledText`)
        assert.ok(looks.contrastRatio(focus, plate) >= 4.5, `${name} focus`)
    }
})

test("UtilityStrip and DeviceLinks stay legible across Material light/dark and all states", () => {
    for (const [label, src] of [["UtilityStrip", strip], ["DeviceLinks", links]]) {
        assert.match(src, /import "Looks\.js" as Looks/)
        assert.match(src, /controlsTheme/)
        assert.match(src, /Looks\.popupSurface/)
        assert.match(src, /Looks\.fitAccent/)
    }
    assert.match(links, /\(hovered \|\| visualFocus\) && !pressed && !links\.tools\.suppressTips/)

    for (const p of materialPalettes) {
        const base = looks.popupSurface(p)
        for (const a of [0.105, 0.19, 0.35]) {
            const fill = tint(base, alpha(p.accent, a))
            const text = looks.fitAccent(p.ink, fill, 4.5)
            const icon = looks.fitAccent(p.accent, fill, 4.5)
            assert.ok(looks.contrastRatio(text, fill) >= 4.5, `${p.name} strip ${a}`)
            assert.ok(looks.contrastRatio(icon, fill) >= 4.5, `${p.name} icon ${a}`)
        }
        for (const tintSpec of [alpha(p.ink, 0.045), alpha(p.ink, 0.12), alpha(p.accent, 0.25)]) {
            const fill = tint(base, tintSpec)
            const fg = looks.fitAccent(p.ink, fill, 4.5)
            assert.ok(looks.contrastRatio(fg, fill) >= 4.5, `${p.name} link fg`)
        }
    }
})

test("Quick settings theme details preserve layout fit and legibility", () => {
    assert.match(system, /radius:center\.ubuntu\?height\/2:chromePalette\.metro\?2:6/)
    assert.match(system, /spacing:\(center\.controls\.sessionMenu \|\| center\.tools\.canLogout\)\?6:12/)
    assert.ok(8 * 34 + 7 * 6 <= 330, "8 macOS footer buttons fit at spacing 6")
    assert.ok(7 * 34 + 6 * 12 <= 330, "7 macOS footer buttons fit at spacing 12")
    assert.match(system, /x:12;y:390\+center\.offset;width:330;height:53;radius:13;color:center\.plate\s*\n\s*border\.width:1;border\.color:chromePalette\.border/)

    assert.match(system, /Word \{x:17;y:13;width:Math\.max\(0,plasmaActions\.x-24\);text:I18n\.t\("Controles rápidos"\)/)
    assert.match(system, /Row \{\s*id:plasmaActions/)
    assert.match(system, /bottomLeftRadius:chromePalette\.metro\?4:9;bottomRightRadius:chromePalette\.metro\?4:9/)
    assert.match(system, /Word \{x:22;width:Math\.max\(0,fluentActions\.x-30\);[^}]*text:center\.tools\.host\.user/)
    assert.match(system, /Row \{\s*id:fluentActions/)

    assert.ok(system.includes('Controls.ToolTip.text:(entry?.title?entry.title+" · ":"")+stateText'))
    assert.match(system, /on && center\.kde\?Looks\.fitAccent\(center\.ink,tileBg,4\.5\)/)
    for (const accent of ["#000000", "#ffffff", "#4cc2ff", "#ffd700"]) {
        const tileBg = tint("#1d222b", alpha(accent, 0.24))
        const text = looks.fitAccent("#f6f6f7", tileBg, 4.5)
        assert.ok(looks.contrastRatio(text, tileBg) >= 4.5, `kde active text vs ${accent}`)
    }

    assert.match(strip, /radius: skin\.material \? 7 : skin\.ubuntu \? 18 : skin\.mac \? 12 : skin\.metro \? 2 : 5/)
    assert.match(strip, /x: 4; width: Math\.max\(0, parent\.width - 8\)/)
    assert.match(links, /width:Math\.max\(0,parent\.width-26\)/)

    assert.match(quick, /Label \{id:tileTitle;text:tile\.text;width:Math\.max\(0,tile\.width-60\)/)
    assert.match(quick, /Label \{id:tileNote;text:tile\.note;width:Math\.max\(0,tile\.width-60\)/)
    assert.match(quick, /Controls\.ToolTip\.visible:\(hovered \|\| visualFocus\) && \(tileTitle\.truncated \|\| tileNote\.truncated\)/)
    assert.match(quick, /Controls\.ToolTip\.delay:500/)
    assert.ok(quick.includes('Controls.ToolTip.text:tile.text + " · " + tile.note'))
    assert.match(quick, /border\.color:surface\.metro\?Qt\.alpha\(surface\.link,\.38\):Qt\.alpha\(surface\.material\?quick\.ink:surface\.ui\.ink,\.17\)/)
})

test("No color property identifiers start with on + uppercase (QML signal handler collision)", () => {
    for (const [label, src] of [
        ["QuickControls", quick],
        ["SystemControls", system],
        ["UtilityStrip", strip],
        ["DeviceLinks", links],
    ]) {
        const matches = src.match(/property\s+color\s+on[A-Z]\w*/g) || []
        assert.deepEqual(matches, [], `${label} has on[A-Z] color property`)
    }
})
