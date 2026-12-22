// Settings sidebar selection checks: exactly one row is highlighted and
// Windows' Personalization group never stays selected with a subpage.
import test from "node:test"
import assert from "node:assert/strict"
import {readFileSync} from "node:fs"
import {runInNewContext} from "node:vm"

const read = name => readFileSync(new URL("../" + name, import.meta.url), "utf8")
const load = name => {
    const module = {}
    runInNewContext(read(name), module, {filename: name})
    return module
}

const sidebar = read("SettingsSidebar.qml")
const selectedStart = sidebar.indexOf("readonly property bool selected:")
const selectedEnd = sidebar.indexOf("\n            readonly property bool heading", selectedStart)
assert.notEqual(selectedStart, -1, "missing selected binding")
assert.notEqual(selectedEnd, -1, "missing delegate heading property")
const selectedExpr = sidebar.slice(sidebar.indexOf(":", selectedStart) + 1, selectedEnd).trim()

const selected = ({searching = false, skin = {win: false}, section, current = section,
    index = 0, currentIndex = 0, id}) => runInNewContext(selectedExpr, {
    nav: {searching, skin, view: {section, current}},
    index, list: {currentIndex}, modelData: {id}
})

test("sidebar highlights only the exact section and never Personalization beside its subpages", () => {
    assert.doesNotMatch(sidebar, /nav\.skin\.win\s*&&\s*modelData\.id==="colors"/)
    assert.doesNotMatch(sidebar, /\["bar","wallpaper","looks","lock","widgets","theme","panels"\]\.includes\(nav\.view\.current\)/)
    const subpages = ["looks", "wallpaper", "bar", "panels", "lock", "widgets", "theme", "menu"]
    const ids = ["overview", "colors", ...subpages, "account", "tuning"]
    for (const skin of [{win: true, mac: false, kde: false, ubuntu: false}, {win: false, mac: true, kde: false, ubuntu: false}]) {
        for (const section of [...subpages, "colors", "account", "tuning"]) {
            const matches = ids.filter(id => selected({skin, section, current: section, id}))
            assert.deepEqual(matches, [section], `${skin.win ? "win" : "mac"} ${section}`)
        }
    }
    // Favorites is rendered by the menu section in SettingsWindow.
    assert.equal(selected({skin: {win: true}, section: "menu", current: "favorites", id: "menu"}), true)
    assert.equal(selected({skin: {win: true}, section: "menu", current: "favorites", id: "colors"}), false)
    // Navigation into a compositor child row selects only that child.
    const hypr = ["hyprland", "colors", "hypr/shortcuts", "hypr/theme"]
    assert.deepEqual(hypr.filter(id => selected({section: "hypr/shortcuts", current: "hypr/shortcuts", id})),
        ["hypr/shortcuts"])
})

test("sidebar stays single-select across every shipped skin navigation and in search mode", () => {
    const catalog = load("SettingsCatalog.js")
    for (const skin of ["breeze", "fluent", "apple", "yaru"]) {
        const nav = catalog.nav(skin, text => text, true, null, "")
        const ids = nav.map(item => item.id)
        for (const section of ["colors", "looks", "wallpaper", "bar", "panels", "menu", "lock"]) {
            if (!ids.includes(section)) continue
            const matches = ids.filter((id, index) => selected({
                skin: {win: skin === "fluent", mac: skin === "apple", kde: skin === "breeze", ubuntu: skin === "yaru"},
                section, current: section, index, currentIndex: 0, id
            }))
            assert.deepEqual([...new Set(matches)], [section], `${skin} ${section}`)
        }
    }
    // Search results use the roving list currentIndex, regardless of the page.
    const resultIds = ["colors", "looks", "wallpaper"]
    for (const currentIndex of [0, 1, 2]) {
        const matches = resultIds.filter((id, index) => selected({
            searching: true, skin: {win: true}, section: "colors", current: "colors",
            index, currentIndex, id
        }))
        assert.deepEqual(matches, [resultIds[currentIndex]], `search currentIndex ${currentIndex}`)
    }
    const window = read("SettingsWindow.qml")
    assert.match(window, /readonly property string section:\s*current === "favorites" \? "menu" : current/)
})
