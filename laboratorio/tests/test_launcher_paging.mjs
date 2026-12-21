// Run from laboratorio with:
//   env -i HOME=/nonexistent PATH=/usr/bin:/bin LC_ALL=C.UTF-8 MAFU_NESTED=1 \
//     node --jitless --max-old-space-size=48 --test tests/test_launcher_paging.mjs
// Behavioral check of the real radial-launcher paging/focus JS extracted from
// Launcher.qml. No Qt runtime, display, session, personal data, network or IPC.
import test from "node:test"
import assert from "node:assert/strict"
import {readFileSync, readdirSync} from "node:fs"

const source = readFileSync(new URL("../Launcher.qml", import.meta.url), "utf8")

function skipQuoted(text, start) {
    const quote = text[start]
    for (let i = start + 1; i < text.length; i++) {
        if (text[i] === "\\") { i++; continue }
        if (text[i] === quote) return i
    }
    throw new Error("unterminated string in Launcher.qml")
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
    throw new Error("unbalanced braces in Launcher.qml")
}

function readFunction(name) {
    const start = source.indexOf(`function ${name}(`)
    assert.notEqual(start, -1, `missing function ${name} in Launcher.qml`)
    const open = source.indexOf("{", start)
    return source.slice(start, matchingBrace(source, open) + 1)
}

function toFunctionExpression(name) {
    const text = readFunction(name)
    const signature = new RegExp(`^function\\s+${name}\\s*\\(([^)]*)\\)\\s*(?::\\s*[\\w$]+)?\\s*\\{`)
    assert.match(text, signature, `unexpected signature for ${name}`)
    return text.replace(signature, (_, params) => {
        const args = params.split(",").map(part => part.trim()).filter(Boolean)
            .map(part => part.split(":")[0].trim()).join(", ")
        return `const ${name} = function ${name}(${args}) {`
    }) + ";"
}

function readHandler(name) {
    const start = source.indexOf(`    ${name}:`)
    assert.notEqual(start, -1, `missing handler ${name} in Launcher.qml`)
    const colon = source.indexOf(":", start)
    const open = source.indexOf("{", colon)
    return source.slice(colon + 1, matchingBrace(source, open) + 1).trim()
}

function readNamedBlock(text, name) {
    const match = new RegExp(`\\b${name}\\s*\\{`).exec(text)
    assert.ok(match, `missing ${name} in Launcher.qml`)
    const open = text.indexOf("{", match.index)
    const close = matchingBrace(text, open)
    return {start: match.index, end: close, body: text.slice(open + 1, close)}
}

function readTrackBlock() {
    const id = source.indexOf("id: track")
    assert.notEqual(id, -1, "missing id: track in Launcher.qml")
    const open = source.indexOf("{", source.lastIndexOf("MouseArea", id))
    const close = matchingBrace(source, open)
    return {start: open, end: close, body: source.slice(open + 1, close)}
}

function readEnabled(body) {
    const match = /^\s*enabled:\s*(.+)$/m.exec(body)
    assert.ok(match, "missing enabled condition")
    return match[1].trim()
}

function readOnWheel(body) {
    const marker = "onWheel:"
    const index = body.indexOf(marker)
    assert.notEqual(index, -1, "missing onWheel in Launcher.qml")
    const rest = body.slice(index + marker.length).trimStart()
    const arrow = /^[A-Za-z_$][\w$]*\s*=>\s*\{/.exec(rest)
    if (arrow) {
        const open = rest.indexOf("{", rest.indexOf("=>"))
        return rest.slice(0, matchingBrace(rest, open) + 1)
    }
    const end = rest.indexOf("\n")
    return (end < 0 ? rest : rest.slice(0, end)).trim()
}

const FUNCTIONS = ["openApps", "back", "choose", "turn", "movePage", "handleWheel", "press", "reset"]
const declarations = FUNCTIONS.map(toFunctionExpression).join("\n")
const handlerText = readHandler("onMatchesChanged")
const handler = handlerText.startsWith("{")
    ? `function onMatchesChanged() ${handlerText}`
    : `function onMatchesChanged() { ${handlerText} }`

function compileLauncher(launcher, Qt, petals, tools, prefs) {
    const factory = new Function("launcher", "Qt", "petals", "tools", "prefs", `
        with (launcher) {
            ${declarations}
            ${handler}
            return {${FUNCTIONS.join(",")}, onMatchesChanged};
        }
    `)
    return factory(launcher, Qt, petals, tools, prefs)
}

function compileGetter(expression, launcher) {
    return new Function("launcher", `with (launcher) { return () => (${expression}); }`)(launcher)
}

function compileCallback(expression, launcher) {
    return new Function("launcher", `with (launcher) { return (${expression}); }`)(launcher)
}

const Qt = {
    Key_Comma: 0x2c, Key_Space: 0x20, Key_A: 0x41,
    Key_Escape: 0x01000000, Key_PageUp: 0x01000001, Key_PageDown: 0x01000002,
    Key_Tab: 0x01000003, Key_Backtab: 0x01000004, Key_Up: 0x01000005,
    Key_Down: 0x01000006, Key_Left: 0x01000007, Key_Right: 0x01000008,
    Key_Return: 0x01000009, Key_Enter: 0x0100000a, Key_Backspace: 0x0100000b,
    ControlModifier: 0x04000000, ShiftModifier: 0x02000000,
    AltModifier: 0x08000000, MetaModifier: 0x10000000
}
for (let i = 1; i <= 8; i++) Qt[`Key_${i}`] = 0x30 + i

const key = (code, extra = {}) => ({
    key: code, modifiers: extra.modifiers || 0, text: extra.text || "",
    isAutoRepeat: extra.isAutoRepeat === true
})
const ids = list => Array.from(list, item => item.id)

function makeLauncher({results: resultCount = 18, apps: appCount = 12, menu: menuCount = 6, visible = true} = {}) {
    const make = (prefix, count) => Array.from({length: count}, (_, i) => ({
        id: `${prefix}:${i}`, name: `${prefix} ${i}`, kind: "app", symbol: "apps"
    }))
    let results = make("result", resultCount)
    const calls = {activated: [], actions: [], dismissed: 0}
    const prefs = {apps: make("app", appCount), menu: make("fav", menuCount)}
    const finder = {
        search() { return results.slice() },
        activate(item, pointer) { calls.activated.push({id: item.id, pointer}) }
    }
    const tools = {
        prefs, finder, error: "", retreat: 0,
        action(name, pointer) { calls.actions.push([name, pointer]) },
        dismiss() { calls.dismissed++ }
    }
    const petals = {
        sector: -1,
        hit() { return typeof petals.sector === "function" ? petals.sector() : petals.sector }
    }
    let query = "", browsing = false, selected = -1, offset = 0, pointer = false, wheelAccum = 0
    let isVisible = visible, matches = null, api = null

    function rawMatches() {
        if (!isVisible) return []
        return query.trim() ? finder.search(query) : prefs.apps
    }
    function syncMatches() {
        const next = rawMatches()
        if (next === matches) return
        matches = next
        if (api) api.onMatchesChanged()
    }

    const launcher = {
        tools, prefs, petals,
        get selected() { return selected },
        set selected(value) { selected = value },
        get browsing() { return browsing },
        set browsing(value) { browsing = value },
        get query() { return query },
        set query(value) {
            const next = String(value)
            if (next === query) return
            query = next
            syncMatches()
        },
        get offset() { return offset },
        set offset(value) { offset = value },
        get pointer() { return pointer },
        set pointer(value) { pointer = value },
        get wheelAccum() { return wheelAccum },
        set wheelAccum(value) { wheelAccum = value },
        get visible() { return isVisible },
        set visible(value) {
            if (value === isVisible) return
            isVisible = value
            syncMatches()
        },
        get searchMode() { return browsing && query.length > 0 },
        get matches() { return matches },
        get choices() { return !browsing ? prefs.menu : matches.slice(offset, offset + 8) }
    }
    matches = rawMatches()
    api = compileLauncher(launcher, Qt, petals, tools, prefs)
    for (const name of Object.keys(api)) launcher[name] = api[name]

    return {
        launcher, api, calls, prefs, petals, tools,
        resizeResults(count) { results = make("result", count); syncMatches() },
        resizeApps(count) { prefs.apps = prefs.apps.slice(0, count); syncMatches() }
    }
}

function search(query = "a", options = {}) {
    const h = makeLauncher(options)
    h.api.openApps()
    for (const char of query) h.api.press(key(Qt.Key_A, {text: char}))
    return h
}

test("PgDown seleciona o 9º e ↓, Tab, ↑ atravessam a página", () => {
    const h = search("a")
    assert.equal(h.launcher.query, "a")
    assert.equal(h.launcher.offset, 0)
    assert.equal(h.launcher.selected, 0)
    assert.deepEqual(ids(h.launcher.choices), Array.from({length: 8}, (_, i) => `result:${i}`))

    h.api.press(key(Qt.Key_PageDown))
    assert.equal(h.launcher.offset, 8)
    assert.equal(h.launcher.selected, 0)
    assert.equal(h.launcher.choices[0].id, "result:8") // 9º

    h.api.press(key(Qt.Key_Down))
    assert.equal(h.launcher.offset, 8)
    assert.equal(h.launcher.selected, 1)
    assert.equal(h.launcher.choices[1].id, "result:9") // 10º

    h.api.press(key(Qt.Key_Up))
    assert.equal(h.launcher.offset, 8)
    assert.equal(h.launcher.selected, 0) // 9º

    h.api.press(key(Qt.Key_Up))
    assert.equal(h.launcher.offset, 0)
    assert.equal(h.launcher.selected, 7)
    assert.equal(h.launcher.choices[7].id, "result:7") // 8º

    h.api.press(key(Qt.Key_PageDown))
    assert.equal(h.launcher.offset, 8)
    assert.equal(h.launcher.selected, 0)
    h.api.press(key(Qt.Key_Tab))
    assert.equal(h.launcher.offset, 8)
    assert.equal(h.launcher.selected, 1)
    assert.equal(h.launcher.choices[1].id, "result:9") // 10º

    h.api.press(key(Qt.Key_Backtab))
    assert.equal(h.launcher.selected, 0)
    h.api.press(key(Qt.Key_Tab, {modifiers: Qt.ShiftModifier}))
    assert.equal(h.launcher.offset, 0)
    assert.equal(h.launcher.selected, 7)
    assert.equal(h.launcher.choices[7].id, "result:7")
    assert.equal(h.launcher.query, "a")
    assert.equal(h.launcher.searchMode, true)
})

test("Enter ativa o resultado da página atual sem limpar a busca", () => {
    const h = search("a")
    h.api.press(key(Qt.Key_PageDown))
    h.api.press(key(Qt.Key_Return))
    assert.deepEqual(h.calls.activated, [{id: "result:8", pointer: false}])
    assert.equal(h.launcher.query, "a")
    assert.equal(h.launcher.browsing, true)
    assert.equal(h.launcher.searchMode, true)
    assert.equal(h.launcher.offset, 8)
    assert.equal(h.launcher.selected, 0)
    assert.equal(h.calls.dismissed, 0)

    h.api.press(key(Qt.Key_Tab))
    h.api.press(key(Qt.Key_Enter))
    assert.deepEqual(h.calls.activated.at(-1), {id: "result:9", pointer: false})
    assert.equal(h.launcher.query, "a")

    h.api.press(key(Qt.Key_Return, {isAutoRepeat: true}))
    assert.equal(h.calls.activated.length, 2)
    assert.equal(h.launcher.query, "a")
})

test("última página, PgDown, PgUp e setas nas bordas mantêm seleção válida", () => {
    const h = search("a")
    h.api.press(key(Qt.Key_PageDown))
    h.api.press(key(Qt.Key_PageDown))
    assert.equal(h.launcher.offset, 16)
    assert.equal(h.launcher.selected, 0)
    assert.deepEqual(ids(h.launcher.choices), ["result:16", "result:17"])

    h.api.press(key(Qt.Key_Up))
    assert.equal(h.launcher.offset, 8)
    assert.equal(h.launcher.selected, 7)
    assert.equal(h.launcher.choices[7].id, "result:15")

    h.api.press(key(Qt.Key_PageDown))
    assert.equal(h.launcher.offset, 16)
    assert.equal(h.launcher.selected, 0)
    h.api.press(key(Qt.Key_Down))
    assert.equal(h.launcher.selected, 1)
    assert.equal(h.launcher.choices[1].id, "result:17")
    h.api.press(key(Qt.Key_Up))
    assert.equal(h.launcher.selected, 0)

    h.api.press(key(Qt.Key_PageDown))
    assert.equal(h.launcher.offset, 0)
    assert.equal(h.launcher.selected, 0)
    assert.equal(h.launcher.choices[0].id, "result:0")

    h.api.press(key(Qt.Key_PageUp))
    assert.equal(h.launcher.offset, 16)
    assert.equal(h.launcher.selected, 0)
    assert.equal(h.launcher.choices[0].id, "result:16")
    h.api.press(key(Qt.Key_Return))
    assert.equal(h.calls.activated.at(-1).id, "result:16")
    assert.equal(h.launcher.query, "a")

    h.api.press(key(Qt.Key_PageUp))
    assert.equal(h.launcher.offset, 8)
    assert.equal(h.launcher.selected, 0)
    assert.equal(h.launcher.choices[0].id, "result:8")
    h.api.press(key(Qt.Key_PageUp))
    assert.equal(h.launcher.offset, 0)
    assert.equal(h.launcher.selected, 0)
    assert.equal(h.launcher.choices[0].id, "result:0")
})

test("página única e busca sem resultados não quebram nem limpam a busca", () => {
    const five = search("a", {results: 5})
    five.api.press(key(Qt.Key_PageDown))
    assert.equal(five.launcher.offset, 0)
    assert.equal(five.launcher.selected, 1)
    five.api.press(key(Qt.Key_PageUp))
    assert.equal(five.launcher.selected, 0)
    five.api.press(key(Qt.Key_PageUp))
    assert.equal(five.launcher.selected, 4)
    five.api.press(key(Qt.Key_Return))
    assert.equal(five.calls.activated.at(-1).id, "result:4")
    assert.equal(five.launcher.query, "a")

    const empty = makeLauncher({results: 0})
    empty.api.openApps()
    empty.api.press(key(Qt.Key_A, {text: "z"}))
    assert.equal(empty.launcher.matches.length, 0)
    assert.equal(empty.launcher.selected, -1)
    assert.equal(empty.launcher.offset, 0)
    assert.deepEqual(ids(empty.launcher.choices), [])
    for (const code of [Qt.Key_PageDown, Qt.Key_PageUp, Qt.Key_Down, Qt.Key_Up, Qt.Key_Tab, Qt.Key_Backtab]) {
        empty.api.press(key(code))
        assert.equal(empty.launcher.query, "z")
        assert.equal(empty.launcher.selected, -1)
        assert.equal(empty.launcher.offset, 0)
    }
    empty.api.press(key(Qt.Key_Return))
    empty.api.press(key(Qt.Key_Enter))
    assert.equal(empty.calls.activated.length, 0)
    assert.equal(empty.calls.dismissed, 0)
    assert.equal(empty.launcher.query, "z")
    assert.equal(empty.launcher.browsing, true)

    empty.resizeResults(3)
    assert.equal(empty.launcher.offset, 0)
    assert.equal(empty.launcher.selected, 0)
    assert.equal(empty.launcher.choices[0].id, "result:0")
    empty.api.press(key(Qt.Key_Return))
    assert.equal(empty.calls.activated.at(-1).id, "result:0")
    assert.equal(empty.launcher.query, "z")
})

test("resultados que encolhem mantêm página/seleção válidas e Enter ativo", () => {
    const h = search("a")
    h.api.press(key(Qt.Key_PageDown))
    assert.equal(h.launcher.offset, 8)
    assert.equal(h.launcher.selected, 0)

    h.resizeResults(10) // o 9º ainda existe
    assert.equal(h.launcher.offset, 8)
    assert.equal(h.launcher.selected, 0)
    assert.deepEqual(ids(h.launcher.choices), ["result:8", "result:9"])
    h.api.press(key(Qt.Key_Down))
    assert.equal(h.launcher.selected, 1)
    h.api.press(key(Qt.Key_Return))
    assert.equal(h.calls.activated.at(-1).id, "result:9")
    assert.equal(h.launcher.query, "a")

    h.api.press(key(Qt.Key_PageDown))
    assert.equal(h.launcher.offset, 0)
    assert.equal(h.launcher.selected, 0)
    h.api.press(key(Qt.Key_PageUp))
    assert.equal(h.launcher.offset, 8)
    assert.equal(h.launcher.selected, 0)

    h.resizeResults(9) // o 9º é o último
    assert.equal(h.launcher.offset, 8)
    assert.equal(h.launcher.selected, 0)
    assert.deepEqual(ids(h.launcher.choices), ["result:8"])
    h.resizeResults(8) // o 9º sumiu
    assert.equal(h.launcher.offset, 0)
    assert.equal(h.launcher.selected, 0)
    assert.equal(h.launcher.choices[0].id, "result:0")

    h.resizeResults(18)
    h.api.press(key(Qt.Key_PageDown))
    h.api.press(key(Qt.Key_PageDown))
    h.api.press(key(Qt.Key_Down))
    assert.equal(h.launcher.offset, 16)
    assert.equal(h.launcher.selected, 1) // 18º
    h.resizeResults(17) // o 18º sumiu
    assert.equal(h.launcher.offset, 0)
    assert.equal(h.launcher.selected, 0)

    h.api.press(key(Qt.Key_PageDown))
    h.api.press(key(Qt.Key_PageDown))
    assert.equal(h.launcher.offset, 16)
    assert.equal(h.launcher.selected, 0)
    assert.deepEqual(ids(h.launcher.choices), ["result:16"])
    h.api.press(key(Qt.Key_Return))
    assert.equal(h.calls.activated.at(-1).id, "result:16")
    assert.equal(h.launcher.query, "a")

    h.resizeResults(10) // página 3 deixou de existir
    assert.equal(h.launcher.offset, 0)
    assert.equal(h.launcher.selected, 0)
    assert.equal(h.launcher.choices[0].id, "result:0")
    h.resizeResults(0)
    assert.equal(h.launcher.offset, 0)
    assert.equal(h.launcher.selected, -1)
    h.api.press(key(Qt.Key_PageDown))
    h.api.press(key(Qt.Key_Return))
    assert.equal(h.launcher.offset, 0)
    assert.equal(h.launcher.selected, -1)
    assert.equal(h.launcher.query, "a")
    assert.equal(h.launcher.browsing, true)
})

test("favoritos, gestos do anel e Ctrl+, continuam intactos", () => {
    const h = makeLauncher({apps: 12, menu: 6})
    const track = readTrackBlock()
    const trackWheel = compileCallback(readOnWheel(track.body), h.launcher)

    h.api.press(key(Qt.Key_Comma, {modifiers: Qt.ControlModifier, isAutoRepeat: true}))
    assert.deepEqual(h.calls.actions, [])
    h.api.press(key(Qt.Key_Comma, {modifiers: Qt.ControlModifier}))
    assert.deepEqual(h.calls.actions, [["customize", false]])
    assert.equal(h.launcher.browsing, false)
    assert.equal(h.launcher.query, "")
    assert.equal(h.launcher.selected, -1)
    assert.equal(h.launcher.offset, 0)
    assert.equal(h.calls.dismissed, 0)

    trackWheel({angleDelta: {y: -120}})
    assert.equal(h.launcher.selected, 0)
    assert.equal(h.launcher.offset, 0)
    assert.equal(h.launcher.choices[0].id, "fav:0")
    trackWheel({angleDelta: {y: -120}})
    assert.equal(h.launcher.selected, 1)
    trackWheel({angleDelta: {y: 120}})
    assert.equal(h.launcher.selected, 0)
    trackWheel({angleDelta: {y: 120}})
    assert.equal(h.launcher.selected, 5)
    assert.equal(h.launcher.choices[5].id, "fav:5")

    h.api.press(key(Qt.Key_PageUp))
    assert.equal(h.launcher.selected, 4)
    assert.equal(h.launcher.offset, 0)
    h.api.press(key(Qt.Key_PageDown))
    assert.equal(h.launcher.selected, 5)
    assert.equal(h.launcher.offset, 0)

    h.petals.sector = 2
    h.api.press(key(Qt.Key_Down))
    assert.equal(h.launcher.selected, 2)
    assert.equal(h.launcher.offset, 0)
    h.petals.sector = -1
    h.api.press(key(Qt.Key_Right))
    assert.equal(h.launcher.selected, 3)
    assert.equal(h.launcher.offset, 0)
    h.api.press(key(Qt.Key_Return))
    assert.equal(h.calls.activated.at(-1).id, "fav:3")
    assert.equal(h.launcher.query, "")

    h.api.openApps()
    assert.equal(h.launcher.browsing, true)
    assert.equal(h.launcher.selected, -1)
    assert.equal(h.launcher.offset, 0)
    trackWheel({angleDelta: {y: -120}})
    assert.equal(h.launcher.offset, 8)
    assert.equal(h.launcher.selected, 0)
    assert.equal(h.launcher.choices[0].id, "app:8")
    h.api.press(key(Qt.Key_Return))
    assert.equal(h.calls.activated.at(-1).id, "app:8")
    assert.equal(h.launcher.query, "")

    h.resizeApps(5)
    assert.equal(h.launcher.offset, 0)
    assert.equal(h.launcher.selected, -1)
    assert.deepEqual(ids(h.launcher.choices), ["app:0", "app:1", "app:2", "app:3", "app:4"])
})

test("roda do mouse pagina a busca, só nela, e não interfere em Ctrl+,", () => {
    const h = makeLauncher({results: 18, menu: 6})
    const track = readTrackBlock()
    const wheel = readNamedBlock(source, "WheelHandler")
    const trackEnabled = compileGetter(readEnabled(track.body), h.launcher)
    const wheelEnabled = compileGetter(readEnabled(wheel.body), h.launcher)
    const searchWheel = compileCallback(readOnWheel(wheel.body), h.launcher)

    assert.equal(trackEnabled(), true)
    assert.equal(wheelEnabled(), false)
    h.api.openApps()
    h.api.press(key(Qt.Key_A, {text: "a"}))
    assert.equal(h.launcher.searchMode, true)
    assert.equal(trackEnabled(), false)
    assert.equal(wheelEnabled(), true)

    searchWheel({angleDelta: {y: -120}})
    assert.equal(h.launcher.offset, 8)
    assert.equal(h.launcher.selected, 0)
    assert.equal(h.launcher.choices[0].id, "result:8")
    searchWheel({angleDelta: {y: -120}})
    assert.equal(h.launcher.offset, 16)
    assert.equal(h.launcher.selected, 0)
    assert.equal(h.launcher.choices[0].id, "result:16")
    searchWheel({angleDelta: {y: 120}})
    assert.equal(h.launcher.offset, 8)
    assert.equal(h.launcher.selected, 0)
    assert.equal(h.launcher.choices[0].id, "result:8")
    searchWheel({angleDelta: {y: 0}, pixelDelta: {y: 0}})
    assert.equal(h.launcher.offset, 8)
    assert.equal(h.launcher.selected, 0)
    searchWheel({angleDelta: {y: -120}})
    assert.equal(h.launcher.offset, 16)
    assert.equal(h.launcher.selected, 0)

    h.api.press(key(Qt.Key_Return))
    assert.equal(h.calls.activated.at(-1).id, "result:16")
    assert.equal(h.launcher.query, "a")
    h.api.press(key(Qt.Key_Comma, {modifiers: Qt.ControlModifier}))
    assert.deepEqual(h.calls.actions, [["customize", false]])
    assert.equal(h.launcher.query, "a")
    assert.equal(h.launcher.offset, 16)
    assert.equal(h.launcher.selected, 0)
})

function stripComments(text) {
    const lines = text.split(/\r?\n/)
    let inBlock = false
    return lines.map(line => {
        let out = ""
        for (let i = 0; i < line.length; i++) {
            if (inBlock) {
                const end = line.indexOf("*/", i)
                if (end < 0) return out
                i = end + 1
                inBlock = false
                continue
            }
            if (line[i] === "/" && line[i + 1] === "/") break
            if (line[i] === "/" && line[i + 1] === "*") { inBlock = true; i++; continue }
            out += line[i]
        }
        return out
    })
}

test("nenhum id: em laboratorio/*.qml sombreia function do mesmo arquivo", () => {
    const dir = new URL("../", import.meta.url)
    const names = readdirSync(dir).filter(name => name.endsWith(".qml")).sort()
    assert.ok(names.length > 0, "expected QML files in laboratorio/")
    for (const name of names) {
        const lines = stripComments(readFileSync(new URL(name, dir), "utf8"))
        const functions = new Set()
        for (const line of lines) {
            const match = /^\s*function\s+([A-Za-z_]\w*)\s*\(/.exec(line)
            if (match) functions.add(match[1])
        }
        for (let i = 0; i < lines.length; i++) {
            const match = /^\s*id\s*:\s*([A-Za-z_]\w*)\s*(?:;|$)/.exec(lines[i])
            if (!match) continue
            assert.ok(!functions.has(match[1]),
                `${name}:${i + 1} id: ${match[1]} shadows function ${match[1]} in the same file`)
        }
    }
})

test("Esc e clique central (choose(-1)) voltam de Aplicativos para Favoritos", () => {
    assert.doesNotMatch(source, /^\s*id\s*:\s*back\s*(?:;|$)/m)
    assert.match(source, /^\s*id\s*:\s*backButton\s*$/m)
    for (const name of ["choose", "press"]) {
        const fn = readFunction(name)
        assert.match(fn, /launcher\.back\(\)/, `${name} must call launcher.back()`)
        assert.doesNotMatch(fn, /(^|[^.\w])back\(\)/, `${name} must not call unqualified back()`)
    }

    const escape = makeLauncher()
    escape.api.openApps()
    assert.equal(escape.launcher.browsing, true)
    escape.api.press(key(Qt.Key_Escape))
    assert.equal(escape.launcher.browsing, false)
    assert.equal(escape.calls.dismissed, 0)

    const center = makeLauncher()
    center.api.openApps()
    assert.equal(center.launcher.browsing, true)
    center.api.choose(-1)
    assert.equal(center.launcher.browsing, false)
    assert.equal(center.calls.dismissed, 0)
})
