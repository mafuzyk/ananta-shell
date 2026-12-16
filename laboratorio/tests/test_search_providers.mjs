// Run with: HOME=/nonexistent node --jitless --max-old-space-size=48 --test tests/test_search_providers.mjs
// Pure data only: no Qt, display, network, clipboard, process or personal files.
import test from "node:test"
import assert from "node:assert/strict"
import {readFileSync} from "node:fs"
import {runInNewContext} from "node:vm"

const source = readFileSync(new URL("../SearchProviders.js", import.meta.url), "utf8")
const calcSource = readFileSync(new URL("../Calculate.js", import.meta.url), "utf8")
const sandbox = {}
runInNewContext(source, sandbox, {filename: "SearchProviders.js"})
const calc = {}
runInNewContext(calcSource, calc, {filename: "Calculate.js"})
const search = sandbox.search
const solve = text => calc.solve(text)

const entries = [
    {id: "firefox.desktop", name: "Firefox", genericName: "Navegador Web", comment: "Navegador rápido e privado", keywords: ["internet", "browser", "web"], categories: ["Network"]},
    {id: "org.kde.dolphin.desktop", name: "Dolphin", genericName: "Gerenciador de arquivos", comment: "Gerencie seus arquivos", keywords: ["files", "pastas"], categories: ["System", "FileTools"]},
    {id: "org.kde.konsole.desktop", name: "Konsole", genericName: "Terminal", comment: "Emulador de terminal", keywords: ["shell", "command line"], categories: ["System"]},
    {id: "org.telegram.desktop.desktop", name: "Telegram", genericName: "Mensageiro", comment: "Mensagens rápidas e seguras", keywords: ["chat", "mensagens"], categories: ["Network"]},
    {id: "code.desktop", name: "Visual Studio Code", genericName: "Editor de código", comment: "Editor leve e poderoso", keywords: ["programming", "IDE"], categories: ["Development"]},
    {id: "org.gnome.Calculator.desktop", name: "Calculadora", genericName: "Calculadora", comment: "Faça cálculos", keywords: ["math", "números"], categories: ["Utility"]},
    {id: "systemsettings.desktop", name: "Configurações do Sistema", genericName: "Ajustes", comment: "Preferências do sistema", keywords: ["settings", "preferences"], categories: ["Settings"]},
    {id: "cafe.desktop", name: "Café", genericName: "Cafeteria", comment: "Café e lanches", keywords: ["coffee", "café"], categories: ["Food"]}
]
const apps = entries.map(entry => ({id: "app:" + entry.id, name: entry.name, entry, symbol: "apps"}))
const actions = [
    {id: "settings", name: "Ajustes", subtitle: "Abrir configurações do sistema", detail: "Preferências", symbol: "settings"},
    {id: "lock", name: "Bloquear tela", subtitle: "Proteger a sessão", symbol: "lock"},
    {id: "terminal", name: "Terminal", subtitle: "Abrir emulador de terminal", symbol: "terminal"},
    {id: "dashboard", name: "Dashboard", subtitle: "Visão geral da shell", symbol: "space_dashboard"},
    {id: "reload", name: "Recarregar shell", hint: "Reiniciar a interface", symbol: "restart_alt", entry: {id: "reload", name: "Reload"}}
]
const windows = [
    {id: "win-101", title: "SearchProviders.js - Visual Studio Code", appId: "code", name: "Visual Studio Code"},
    {id: "win-102", title: "Início - Firefox", appId: "firefox", name: "Firefox"},
    {id: "win-103", title: "Telegram Web", appId: "org.telegram.desktop", name: ""},
    {id: "win-104", title: "Música", appId: "spotify", name: "Spotify"}
]
const favorites = [
    "app:org.kde.dolphin.desktop",
    {id: "app:code.desktop", entry: {id: "code.desktop"}},
    "settings",
    "dashboard",
    "win-102",
    "win-104"
]
const base = {apps, actions, windows, favorites, solve, web: "off", english: false}
const plain = value => JSON.parse(JSON.stringify(value))
// Results come from the vm realm; these helpers copy them into host-realm
// arrays so strict deep comparisons against literals are meaningful.
const items = list => Array.from(list)
const kinds = (list, kind) => items(list).filter(item => item.kind === kind)
const ids = list => items(list).map(item => item.id)
const texts = list => items(list).map(item => item.text)
const copyTexts = list => kinds(list, "copy").map(item => item.text)

function deepFreeze(value) {
    if (value && typeof value === "object" && !Object.isFrozen(value)) {
        Object.freeze(value)
        for (const key of Object.keys(value)) deepFreeze(value[key])
    }
    return value
}

test("Qt 6 pure JS compatibility and forbidden primitives guard", () => {
    assert.equal(typeof search, "function")
    assert.equal(/^\s*\.pragma\b/m.test(source), false)
    assert.equal(/^\s*(?:export|import)\b/m.test(source), false)
    assert.equal(/\beval\s*\(/.test(source), false)
    assert.equal(/\bFunction\b/.test(source), false)
    for (const forbidden of [
        /\brequire\s*\(/, /\bprocess\b/, /\bXMLHttpRequest\b/, /\bfetch\s*\(/, /\bWebSocket\b/,
        /\blocalStorage\b/, /\bsessionStorage\b/, /\bQt\./, /\bMath\.random\b/, /\bDate\b/,
        /\bclipboard\b/i, /\bchild_process\b/, /\bimportScripts\b/
    ]) {
        assert.equal(forbidden.test(source), false, "forbidden primitive: " + forbidden)
    }
    for (const name of ["require", "process", "window", "document", "fetch", "Qt"]) {
        assert.equal(typeof sandbox[name], "undefined", "sandbox leaked " + name)
    }
    // Every URL template in the file is https.
    const urls = source.match(/"https?:\/\/[^"]*"/g) || []
    assert.ok(urls.length >= 3)
    for (const url of urls) assert.ok(url.startsWith("\"https://"), url)
})

test("Empty query returns apps only, in order, limited and with favorites marked", () => {
    const list = search("", base)
    assert.deepEqual(ids(list), apps.map(app => app.id))
    for (let i = 0; i < list.length; i++) {
        const item = list[i]
        assert.equal(item.kind, "app")
        assert.equal(item.name, apps[i].name)
        assert.equal(item.symbol, "apps")
        assert.equal(item.text, "")
        assert.equal(item.entry, apps[i].entry)
        assert.equal(item.favorite, item.id === "app:org.kde.dolphin.desktop" || item.id === "app:code.desktop")
    }
    assert.match(list.find(item => item.id === "app:org.kde.dolphin.desktop").subtitle, /Favorito$/)
    assert.equal(list.find(item => item.id === "app:firefox.desktop").subtitle, "Navegador Web")
    assert.equal(kinds(list, "window").length + kinds(list, "action").length + kinds(list, "copy").length + kinds(list, "web").length, 0)

    assert.deepEqual(ids(search("   \t\n ", base)), apps.map(app => app.id))
    assert.deepEqual(ids(search("", {apps, limit: 2})), apps.slice(0, 2).map(app => app.id))
    assert.deepEqual(plain(search("", {apps, limit: 0})), [])
    assert.deepEqual(ids(search(null, {apps})), apps.map(app => app.id))
    assert.deepEqual(ids(search(undefined, {apps})), apps.map(app => app.id))
    assert.deepEqual(ids(search({nope: true}, {apps})), apps.map(app => app.id))
    assert.deepEqual(ids(search(Symbol("x"), {apps})), apps.map(app => app.id))
    assert.deepEqual(plain(search("", {})), [])
    assert.deepEqual(plain(search("", undefined)), [])
    assert.deepEqual(plain(search("", null)), [])
    assert.deepEqual(plain(search("", {apps: "not a list"})), [])
    assert.deepEqual(plain(search("", 42)), [])
    // Array-like list (for example a QML list model exposing length and indexes).
    const arrayLike = {length: 2, 0: apps[0], 1: apps[1]}
    assert.deepEqual(ids(search("", {apps: arrayLike})), apps.slice(0, 2).map(app => app.id))
})

test("Apps: accents, ids, entry keywords/categories, prefix ranking and subtitles", () => {
    const firefox = search("firefox", base)
    assert.equal(firefox[0].id, "app:firefox.desktop")
    assert.equal(firefox[0].kind, "app")
    assert.equal(firefox[0].symbol, "apps")
    assert.equal(firefox[0].text, "")
    assert.equal(firefox[0].subtitle, "Navegador Web")
    assert.equal(firefox[0].entry, entries[0])
    assert.equal(firefox[0].favorite, false)

    assert.equal(search("navegador", base)[0].id, "app:firefox.desktop")
    assert.equal(search("browser", base)[0].id, "app:firefox.desktop")
    assert.equal(search("filetools", base)[0].id, "app:org.kde.dolphin.desktop")
    // "coffee" is also an exact emoji shortcode, so the app is present but not first.
    assert.ok(search("coffee", base).some(item => item.id === "app:cafe.desktop"))
    assert.equal(search("cafe", base)[0].id, "app:cafe.desktop")
    assert.equal(search("café", base)[0].id, "app:cafe.desktop")
    assert.equal(search("configuracoes", base)[0].id, "app:systemsettings.desktop")
    assert.equal(search("configurações", base)[0].id, "app:systemsettings.desktop")
    assert.equal(search("codigo", base)[0].id, "app:code.desktop")
    assert.equal(search("código", base)[0].id, "app:code.desktop")
    assert.ok(search("konsole", base).some(item => item.id === "app:org.kde.konsole.desktop"))
    assert.equal(search("zzzz-nao-existe", base).length, 0)

    const ranked = [
        {id: "app:zebra", name: "Zebra", entry: {id: "zebra.desktop", name: "Zebra"}, symbol: "apps"},
        {id: "app:super", name: "Zebra Supermercado", entry: {id: "super.desktop", name: "Zebra Supermercado"}, symbol: "apps"},
        {id: "app:doce", name: "Zebra Doce", entry: {id: "doce.desktop", name: "Zebra Doce"}, symbol: "apps"}
    ]
    const order = ids(search("zebra", {apps: ranked}))
    assert.equal(order[0], "app:zebra")
    assert.equal(order.length, 3)
    assert.ok(order.indexOf("app:doce") < order.indexOf("app:super"), "shorter remaining name ranks first")
    // "Zebrinha" only matches fuzzily for "zebra".
    const fuzzy = ids(search("zebra", {apps: [{id: "app:zebrinha", name: "Zebrinha"}], emoji: false}))
    assert.deepEqual(fuzzy, ["app:zebrinha"])
    assert.deepEqual(ids(search("zebra", {apps: [{id: "app:zebrinha", name: "Zebrinha"}], emoji: false, fuzzy: false})), [])

    // Emojis are disabled in the tie tests so only the two apps compete.
    const twins = [{id: "app:n1", name: "Notes"}, {id: "app:n2", name: "Notes"}]
    assert.deepEqual(ids(search("notes", {apps: twins, emoji: false})), ["app:n1", "app:n2"])
    assert.deepEqual(ids(search("notes", {apps: twins, favorites: ["app:n2"], emoji: false})), ["app:n2", "app:n1"])
    // With emojis enabled, keyword matches such as 🎵 and 📓 follow the apps.
    const withEmoji = ids(search("notes", {apps: twins}))
    assert.deepEqual(withEmoji.slice(0, 2), ["app:n1", "app:n2"])
    assert.ok(withEmoji.slice(2).every(id => id.startsWith("emoji:")))
})

test("Fuzzy toggle, English labels, malformed apps and result limits", () => {
    assert.ok(search("frefox", {apps}).some(item => item.id === "app:firefox.desktop"))
    assert.equal(search("frefox", {apps, fuzzy: false}).some(item => item.id === "app:firefox.desktop"), false)
    assert.ok(search("vscode", {apps}).some(item => item.id === "app:code.desktop"))
    assert.equal(search("vscode", {apps, fuzzy: false}).some(item => item.id === "app:code.desktop"), false)
    assert.ok(search("fire", {apps, fuzzy: false}).some(item => item.id === "app:firefox.desktop"))
    assert.ok(search("editor de codigo", {apps, fuzzy: false}).some(item => item.id === "app:code.desktop"))

    const bare = [{id: "app:x", name: "Xylophone"}, {id: "app:y", name: "Xylophone Two"}]
    const pt = search("xylophone", {apps: bare, favorites: ["app:y"]})
    const ptX = pt.find(item => item.id === "app:x")
    const ptY = pt.find(item => item.id === "app:y")
    assert.equal(ptY.subtitle, "Aplicativo · Favorito")
    assert.equal(ptY.favorite, true)
    assert.equal(ptX.subtitle, "Aplicativo")
    assert.equal(ptX.favorite, false)
    assert.equal("entry" in ptY, false)
    assert.equal(ptY.symbol, "apps")
    const en = search("xylophone", {apps: bare, favorites: ["app:y"], english: true})
    assert.equal(en.find(item => item.id === "app:y").subtitle, "Application · Favorite")
    assert.equal(en.find(item => item.id === "app:x").subtitle, "Application")

    const weird = [
        null, 42, "text", [], {}, {id: "   "}, {id: null},
        {id: "app:ok", name: "Ok App", symbol: "star", entry: null},
        Object.assign(Object.create(null), {id: "app:proto", name: "Proto App"}),
        {id: "app:entry-string", name: "Entry String", entry: "raw-entry"},
        {id: "app:empty-entry", name: "Empty Entry", entry: {}}
    ]
    const robust = search("app", {apps: weird, emoji: false})
    assert.ok(robust.some(item => item.id === "app:ok"))
    assert.equal(robust.some(item => item.kind !== "app"), false)
    const okApp = robust.find(item => item.id === "app:ok")
    assert.equal(okApp.symbol, "star")
    assert.equal("entry" in okApp, false)
    assert.equal(robust.find(item => item.id === "app:entry-string").entry, "raw-entry")
    assert.equal(robust.find(item => item.id === "app:proto").subtitle, "Aplicativo")
    assert.equal(search("", {apps: weird}).length, 4)

    const many = []
    for (let i = 0; i < 120; i++) many.push({id: "app:bulk-" + i, name: "Bulk App " + String(i).padStart(3, "0")})
    assert.equal(search("", {apps: many}).length, 80)
    assert.equal(search("", {apps: many, limit: 5}).length, 5)
    assert.equal(search("", {apps: many, limit: "7"}).length, 7)
    assert.equal(search("", {apps: many, limit: 2.9}).length, 2)
    assert.equal(search("", {apps: many, limit: -3}).length, 0)
    assert.equal(search("", {apps: many, limit: "nope"}).length, 80)
    assert.equal(search("", {apps: many, limit: NaN}).length, 80)
    assert.equal(search("bulk", {apps: many, limit: 9}).length, 9)
    assert.equal(search("bulk", {apps: many, limit: 9, web: "duckduckgo"}).length, 9)
    assert.equal(kinds(search("bulk", {apps: many, limit: 9, web: "duckduckgo"}), "web").length, 0)

    // Long or hostile text never throws and never exceeds the limit.
    for (const query of ["a".repeat(5000), "ç".repeat(513) + "🔥", "<<<>>>:::///\\\\", "x\u0000y", "\uD800", "(((((", "]]]++--", ".*+?^${}()|[]\\"]) {
        const out = search(query, {apps, actions, windows, solve, web: "google", limit: 6})
        assert.ok(Array.isArray(out))
        assert.ok(out.length <= 6)
    }
    assert.equal(search(42, {apps: []}).length, 3, "bare number still offers base copies")
    assert.equal(search(true, {}).length, 0)
})

test("Action prefix (> and :) keeps original ids, entry and favorites", () => {
    const onlyLock = search("> bloquear", {...base, web: "google"})
    assert.equal(onlyLock.length, 1)
    assert.equal(onlyLock[0].id, "lock")
    assert.equal(onlyLock[0].kind, "action")
    assert.equal(onlyLock[0].name, "Bloquear tela")
    assert.equal(onlyLock[0].subtitle, "Proteger a sessão")
    assert.equal(onlyLock[0].symbol, "lock")
    assert.equal(onlyLock[0].text, "")
    assert.equal(onlyLock[0].favorite, false)
    assert.equal("entry" in onlyLock[0], false)

    const listing = search(">", base)
    assert.deepEqual(ids(listing), actions.map(action => action.id))
    assert.ok(listing.every(item => item.kind === "action"))
    const dashboard = listing.find(item => item.id === "dashboard")
    assert.equal(dashboard.favorite, true)
    assert.equal(dashboard.subtitle, "Visão geral da shell · Favorito")
    assert.ok(listing.find(item => item.id === "settings").favorite)
    assert.deepEqual(ids(search(">", {...base, limit: 2})), ["settings", "lock"])

    const reload = search(">recarregar", base)[0]
    assert.equal(reload.id, "reload")
    assert.equal(reload.subtitle, "Reiniciar a interface")
    assert.equal(reload.entry, actions[4].entry)
    assert.equal(reload.symbol, "restart_alt")

    const plainAction = search(">plain", {actions: [{id: "plain", name: "Plain Action"}]})[0]
    assert.equal(plainAction.symbol, "bolt")
    assert.equal(plainAction.subtitle, "Ação")
    assert.equal(search(">plain", {actions: [{id: "plain", name: "Plain Action"}], english: true})[0].subtitle, "Action")

    // ": term" always means actions, even when an emoji has that keyword.
    const spaced = search(": settings", base)
    assert.equal(spaced.length, 1)
    assert.equal(spaced[0].id, "settings")
    assert.equal(spaced[0].kind, "action")
    assert.deepEqual(ids(search(":", {...base, limit: 2})), ["settings", "lock"])

    // ":term" falls back to actions when no emoji matches.
    const fallback = search(":bloquear", base)
    assert.equal(fallback.length, 1)
    assert.equal(fallback[0].id, "lock")
    assert.equal(fallback[0].kind, "action")
    const fallbackTerminal = search(":terminal", base)
    assert.equal(fallbackTerminal[0].id, "terminal")
    assert.equal(fallbackTerminal[0].kind, "action")

    // Global search includes actions when commands is on, never when off.
    const global = search("bloquear", base)
    assert.deepEqual(plain(global.map(item => [item.id, item.kind])), [["lock", "action"]])
    assert.equal(kinds(search("bloquear", {...base, web: "google"}), "web").length, 1)
    assert.equal(search("bloquear", {...base, commands: false}).length, 0)
    assert.deepEqual(plain(search("> bloquear", {...base, commands: false})), [])
    assert.deepEqual(plain(search(": settings", {...base, commands: false})), [])
    assert.deepEqual(plain(search(":", {...base, commands: false})), [])

    assert.ok(search("> bloqear", {...base, fuzzy: true}).some(item => item.id === "lock"))
    assert.equal(search("> bloqear", {...base, fuzzy: false}).some(item => item.id === "lock"), false)
    assert.deepEqual(ids(search(">", {actions: [null, {name: "sem id"}, {id: "x"}], limit: 5})), ["x"])
})

test("Emojis: PT/EN names, shortcodes, direct glyphs, fuzzy and toggles", () => {
    const heart = search(":coração", {apps})
    assert.ok(heart.length > 0)
    assert.ok(heart.every(item => item.kind === "copy" && item.symbol === "emoji_emotions" && item.id.startsWith("emoji:")))
    assert.equal(heart[0].text, "❤️")
    assert.equal(heart[0].name, "Coração vermelho")
    assert.equal(heart[0].subtitle, "Emoji · Corações")

    const heartEn = search(":heart", {english: true})
    assert.equal(heartEn[0].text, "❤️")
    assert.equal(heartEn[0].name, "Red heart")
    assert.equal(heartEn[0].subtitle, "Emoji · Hearts")
    assert.equal(search(":coracao", {})[0].text, "❤️")
    assert.equal(search(":coração", {english: true})[0].text, "❤️")

    assert.equal(search(":fogo", {})[0].text, "🔥")
    assert.equal(search(":fire", {})[0].text, "🔥")
    assert.equal(search(":fogo", {english: true})[0].name, "Fire")
    assert.equal(search(":cachorro", {})[0].text, "🐶")
    assert.equal(search(":dog", {})[0].text, "🐶")
    assert.equal(search(":cafe", {})[0].text, "☕")
    assert.equal(search(":café", {})[0].text, "☕")
    assert.equal(search(":engrenagem", {})[0].text, "⚙️")
    assert.equal(search(":gear", {})[0].text, "⚙️")
    assert.equal(search(":triste", {})[0].text, "😞")
    assert.equal(search(":party", {})[0].text, "🎉")
    assert.equal(search(":brasil", {})[0].text, "🇧🇷")

    assert.equal(search(":smile:", {})[0].text, "😀")
    assert.ok(search(":smile:", {}).every(item => item.kind === "copy"))
    assert.deepEqual(plain(search(":zzzznotemoji:", base)), [])
    assert.ok(search(":thumbsup", {})[0].text === "👍")
    assert.ok(search(":+1", {})[0].text === "👍")

    // Direct glyph: exact copy result first, variation selectors ignored.
    const fire = search("🔥", {apps})
    assert.equal(fire[0].kind, "copy")
    assert.equal(fire[0].text, "🔥")
    assert.equal(fire[0].id, "emoji:1f525")
    assert.equal(fire[0].name, "Fogo")
    assert.equal(fire[0].subtitle, "Emoji · Natureza")
    assert.equal(search("❤️", {apps})[0].text, "❤️")
    assert.equal(search("❤", {apps})[0].text, "❤️")
    assert.equal(search(":❤️", {})[0].text, "❤️")
    assert.equal(search(":❤", {})[0].text, "❤️")
    assert.ok(search("fogo 🔥", {apps}).some(item => item.kind === "copy" && item.text === "🔥"))
    assert.equal(search("🧑‍💻", {})[0].text, "🧑‍💻")

    // Global search surfaces keyword matches below strong app matches.
    const globalFire = search("fogo", {apps})
    assert.ok(globalFire.some(item => item.kind === "copy" && item.text === "🔥"))
    const globalHeart = search("coração", {apps})
    assert.ok(globalHeart.some(item => item.kind === "copy" && item.text === "❤️"))
    assert.equal(search("a", {apps}).some(item => item.kind === "copy"), false, "single letters do not flood with emojis")

    // Toggles and fallbacks.
    assert.deepEqual(plain(search(":fogo", {emoji: false})), [])
    assert.deepEqual(plain(search("🔥", {apps, emoji: false})), [])
    assert.equal(search("fogo", {apps, emoji: false}).some(item => item.kind === "copy"), false)
    // Without emojis, ":fogo" falls back to actions; no action is named "fogo".
    assert.deepEqual(plain(search(":fogo", {emoji: false, actions})), [])
    // Fuzzy prefixed emoji.
    assert.ok(search(":fgo", {}).some(item => item.text === "🔥"))
    assert.deepEqual(plain(search(":fgo", {fuzzy: false})), [])
    // Limit inside emoji mode.
    assert.equal(search(":coração", {limit: 2}).length, 2)
    assert.ok(search(":o", {limit: 500}).length > 50)
    // Closed shortcode never falls back to actions.
    assert.deepEqual(plain(search(":naoexiste:", {actions})), [])

    // Custom emojis via options.emojis (merge, override, malformed ignored).
    const custom = [
        {char: "🫐", name: "blueberry", pt: "mirtilo", keywords: "fruta, fruta roxa", shortcodes: "blueberry", category: "food"},
        null, 7, {}, {char: " "}, {char: "x y", name: "bad"}
    ]
    const berry = search(":mirtilo", {emojis: custom})
    assert.equal(berry.length, 1)
    assert.equal(berry[0].text, "🫐")
    assert.equal(berry[0].name, "Mirtilo")
    assert.equal(berry[0].subtitle, "Emoji · Comidas e bebidas")
    assert.equal(search(":blueberry", {emojis: custom})[0].text, "🫐")
    assert.ok(search(":fruta roxa", {emojis: custom}).some(item => item.text === "🫐"))
    assert.equal(search(":mirtilo", {emojis: custom, english: true})[0].name, "Blueberry")
    assert.equal(search(":fogo", {emojis: custom})[0].text, "🔥", "custom list merges with built-ins")
    assert.deepEqual(plain(search(":mirtilo", {})), [])

    const override = [{char: "🔥", en: "flame", pt: "chama", keywords: ["labareda"], category: "mygroup"}]
    const overridden = search(":labareda", {emojis: override})
    assert.equal(overridden[0].text, "🔥")
    assert.equal(overridden[0].name, "Chama")
    assert.equal(overridden[0].subtitle, "Emoji · mygroup")
    // The overridden glyph no longer answers to "fogo" (other emojis may still mention fire).
    assert.equal(search(":fogo", {emojis: override, fuzzy: false}).some(item => item.text === "🔥"), false)
    assert.equal(search(":brasil", {emojis: override})[0].text, "🇧🇷")
})

test("Calculations use the injected solver only and return copy results", () => {
    const calcResult = search("2+2", {...base, web: "off"})
    assert.equal(calcResult.length, 1)
    assert.equal(calcResult[0].kind, "copy")
    assert.equal(calcResult[0].name, "4")
    assert.equal(calcResult[0].text, "4")
    assert.equal(calcResult[0].symbol, "calculate")
    assert.equal(calcResult[0].subtitle, "Cálculo · 2+2")
    assert.equal(calcResult[0].id, "calc:2+2")
    assert.equal(search("2+2", {solve, english: true})[0].subtitle, "Calculation · 2+2")
    assert.equal(search("0.1+0.2", {solve})[0].text, "0.3")
    assert.equal(search("=42", {solve})[0].text, "42")
    assert.equal(search("2 ^ 10", {solve})[0].text, "1024")
    assert.equal(search("10 / 4", {solve})[0].text, "2.5")
    assert.equal(search("2+2", {solve, calculations: false}).length, 0)
    assert.equal(search("2+2", {apps}).length, 0)
    assert.equal(search("2+2", {solve: "not a function"}).length, 0)

    // A throwing solver never breaks the search.
    const broken = search("firefox", {...base, solve: () => { throw new Error("boom") }})
    assert.equal(broken[0].id, "app:firefox.desktop")
    assert.equal(search("2+2", {solve: () => { throw new Error("boom") }}).length, 0)

    // Numeric zero and object results are accepted; NaN/Infinity/blank are rejected.
    const hasCalc = (query, fn) => search(query, {solve: fn}).some(item => String(item.id).startsWith("calc:"))
    assert.equal(search("zero", {solve: () => 0})[0].text, "0")
    assert.equal(search("obj", {solve: () => ({value: "42 kg"})})[0].text, "42 kg")
    assert.equal(hasCalc("nan", () => NaN), false)
    assert.equal(hasCalc("inf", () => Infinity), false)
    assert.equal(hasCalc("blank", () => "   "), false)

    // Solver receives the trimmed query and is not called in prefixed modes.
    let seen = ""
    search("  2+2  ", {solve: text => { seen = text; return "4" }})
    assert.equal(seen, "2+2")
    let calls = 0
    const counting = text => { calls++; return calc.solve(text) }
    search("> bloquear", {...base, solve: counting})
    search(": fogo", {...base, solve: counting})
    search(":fogo", {...base, solve: counting})
    search("", {...base, solve: counting})
    assert.equal(calls, 0)

    // Calculation result sorts before ordinary matches and honors the limit.
    const withApps = [{id: "app:calc", name: "2+2 Trainer"}]
    const both = search("2+2", {apps: withApps, solve})
    assert.equal(both[0].kind, "copy")
    assert.ok(both.some(item => item.kind === "app"))
    assert.equal(search("2+2", {apps: withApps, solve, limit: 1}).length, 1)
    assert.equal(search("2+2", {apps: withApps, solve, limit: 1})[0].kind, "copy")
})

test("Local unit conversions in Portuguese and English without network", () => {
    const convert = (query, extra = {}) => search(query, {solve, ...extra}).filter(item => item.id.startsWith("conv:"))
    const text = (query, extra = {}) => {
        const found = convert(query, extra)
        return found.length === 1 ? found[0].text : null
    }

    const tenKm = convert("10 km em mi")
    assert.equal(tenKm.length, 1)
    assert.equal(tenKm[0].kind, "copy")
    assert.equal(tenKm[0].symbol, "swap_horiz")
    assert.equal(tenKm[0].name, "6.21371 mi")
    assert.equal(tenKm[0].text, "6.21371 mi")
    assert.equal(tenKm[0].subtitle, "Conversão · 10 km em mi")
    assert.equal(tenKm[0].id, "conv:10:km>mi")
    assert.equal(search("10 km em mi", {solve, english: true})[0].subtitle, "Conversion · 10 km em mi")

    for (const query of [
        "10km to mi", "10 quilômetros em milhas", "10 quilometros para milhas", "10 km -> mi",
        "10 km => mi", "10 km → mi", "10 km in miles", "10 KM EM MI", "10 km > mi"
    ]) {
        assert.equal(text(query), "6.21371 mi", query)
    }

    assert.equal(text("100 c to f"), "212 °F")
    assert.equal(text("100°C em °F"), "212 °F")
    assert.equal(text("100 celsius para fahrenheit"), "212 °F")
    assert.equal(text("32 f em c"), "0 °C")
    assert.equal(text("0 c to k"), "273.15 K")
    assert.equal(text("300 k to c"), "26.85 °C")
    assert.equal(text("-40 c to f"), "-40 °F")
    assert.equal(text("-40 °F em °C"), "-40 °C")
    assert.equal(text("212 f to k"), "373.15 K")

    assert.equal(text("1 kg to lb"), "2.20462 lb")
    assert.equal(text("1 libra em gramas"), "453.592 g")
    assert.equal(text("500 g em kg"), "0.5 kg")
    assert.equal(text("2 l em ml"), "2000 mL")
    assert.equal(text("1 gb to mb"), "1000 MB")
    assert.equal(text("1 gib to mib"), "1024 MiB")
    assert.equal(text("1 byte to bits"), "8 bit")
    assert.equal(text("1 hora em minutos"), "60 min")
    assert.equal(text("2 h to min"), "120 min")
    assert.equal(text("1 dia em horas"), "24 h")
    assert.equal(text("1 semana to days"), "7 d")
    assert.equal(text("1 milha em km"), "1.60934 km")
    assert.equal(text("10 m/s to km/h"), "36 km/h")
    assert.equal(text("100 km/h to mph"), "62.1371 mph")
    assert.equal(text("1 ha to m2"), "10000 m²")
    assert.equal(text("1 m² em cm²"), "10000 cm²")
    assert.equal(text("10 in to cm"), "25.4 cm")
    assert.equal(text("10 in in cm"), "25.4 cm")
    assert.equal(text("5 ft to cm"), "152.4 cm")
    assert.equal(text("1,5 km em m"), "1500 m")
    assert.equal(text("1.000,5 m em km"), "1.0005 km")
    assert.equal(text("1,000.5 m em km"), "1.0005 km")
    assert.equal(text("1 fl oz em ml"), "29.5735 mL")
    assert.equal(text("1 kwh to kj"), "3600 kJ")
    assert.equal(text("1 atm to psi"), "14.6959 psi")
    assert.equal(text("1 ano em dias"), "365 d")

    for (const [query, pt, en] of [
        ["7 days to wk", "1 sem", "1 wk"],
        ["30 days to mo", "1 mês", "1 mo"],
        ["365 days to yr", "1 ano", "1 yr"],
        ["7 dias para sem", "1 sem", "1 wk"],
        ["30 dias em mês", "1 mês", "1 mo"],
        ["365 dias em ano", "1 ano", "1 yr"]
    ]) {
        assert.equal(text(query), pt, "pt: " + query)
        assert.equal(text(query, {english: true}), en, "en: " + query)
    }

    for (const query of ["10 km to kg", "10 bananas to km", "10 km to", "to km", "10 to km", "abc km to mi", "10 km to zzz", "100 km em"]) {
        assert.equal(convert(query).length, 0, query)
    }
    assert.equal(search("10 km em mi", {solve, conversions: false}).some(item => item.kind === "copy"), false)
    // With the web provider opted in, a successful local match is still followed by the web row.
    const withWeb = search("10 km em mi", {solve, web: "duckduckgo"})
    assert.equal(withWeb[0].kind, "copy")
    assert.equal(withWeb[withWeb.length - 1].kind, "web")
})

test("Numbers, hex and colors are converted locally into copyable results", () => {
    // Emojis are disabled here: text such as "-10" or "0" can also match emoji keywords.
    const copies = (query, extra = {}) => copyTexts(search(query, {solve, emoji: false, ...extra}))

    assert.deepEqual(copies("255"), ["0xFF", "0b11111111", "0o377"])
    const first = search("255", {solve})[0]
    assert.equal(first.kind, "copy")
    assert.equal(first.symbol, "numbers")
    assert.equal(first.name, "0xFF")
    assert.equal(first.text, "0xFF")
    assert.equal(first.subtitle, "Hexadecimal · 255")
    assert.equal(first.id, "num:hex:255")
    assert.equal(search("255", {solve, english: true})[1].subtitle, "Binary · 255")
    assert.deepEqual(ids(search("255", {solve})), ["num:hex:255", "num:bin:255", "num:oct:255"])

    assert.deepEqual(copies("0xff"), ["255", "0b11111111", "0o377"])
    assert.deepEqual(copies("0b1010"), ["10", "0xA", "0o12"])
    assert.deepEqual(copies("0o17"), ["15", "0xF", "0b1111"])
    assert.deepEqual(copies("-10"), ["-0xA", "-0b1010", "-0o12"])
    assert.deepEqual(copies("0x2A"), ["42", "0b101010", "0o52"])
    assert.deepEqual(copies("0"), ["0x0", "0b0", "0o0"])

    assert.deepEqual(copies("255 to hex"), ["0xFF"])
    assert.deepEqual(copies("255 em hexadecimal"), ["0xFF"])
    assert.deepEqual(copies("255 hex"), ["0xFF"])
    assert.deepEqual(copies("255 to bin"), ["0b11111111"])
    assert.deepEqual(copies("255 para octal"), ["0o377"])
    assert.deepEqual(copies("255 to base 16"), ["0xFF"])
    assert.deepEqual(copies("0xFF to decimal"), ["255"])

    for (const query of ["0xZZ", "#12345", "rgb(300, 0, 0)", "rgb(1, 2)", "hsl(0, 150%, 50%)", "hsl(x, 1%, 2%)", "99999999999999999999", "0x20000000000000"]) {
        assert.deepEqual(copies(query), [], query)
    }

    const hex = search("#ff8800", {solve})
    assert.deepEqual(texts(hex), ["rgb(255, 136, 0)", "hsl(32, 100%, 50%)"])
    assert.equal(hex[0].kind, "copy")
    assert.equal(hex[0].symbol, "palette")
    assert.equal(hex[0].subtitle, "Cor · RGB")
    assert.equal(hex[1].subtitle, "Cor · HSL")
    assert.equal(hex[0].id, "color:rgb:#ff8800")
    assert.equal(hex[1].id, "color:hsl:#ff8800")
    assert.equal(search("#f80", {solve, english: true})[0].subtitle, "Color · RGB")
    assert.deepEqual(copies("#f80"), ["rgb(255, 136, 0)", "hsl(32, 100%, 50%)"])
    assert.deepEqual(copies("#fff"), ["rgb(255, 255, 255)", "hsl(0, 0%, 100%)"])
    assert.deepEqual(copies("rgb(255, 136, 0)"), ["#ff8800", "hsl(32, 100%, 50%)"])
    assert.deepEqual(copies("rgb(255 0 128)"), ["#ff0080", "hsl(330, 100%, 50%)"])
    assert.deepEqual(copies("hsl(0, 100%, 50%)"), ["#ff0000", "rgb(255, 0, 0)"])
    assert.deepEqual(copies("hsl(400, 100%, 50%)"), ["#ffaa00", "rgb(255, 170, 0)"])
    assert.deepEqual(copies("hsl(120, 100%, 25%)"), ["#008000", "rgb(0, 128, 0)"])

    assert.deepEqual(copies("255", {conversions: false}), [])
    assert.deepEqual(copies("#ff8800", {conversions: false}), [])
    assert.equal(kinds(search("#ff8800", {solve}), "web").length, 0)
})

test("Open windows are searchable, marked and carry the matching app entry", () => {
    const firefox = search("firefox", base)
    assert.equal(firefox[0].id, "app:firefox.desktop")
    const window = firefox.find(item => item.kind === "window")
    assert.equal(window.id, "win-102")
    assert.equal(window.name, "Início - Firefox")
    assert.equal(window.kind, "window")
    assert.equal(window.symbol, "web_asset")
    assert.equal(window.text, "")
    assert.equal(window.favorite, true)
    assert.equal(window.subtitle, "Janela aberta · Firefox · Favorito")
    assert.equal(window.entry, entries[0])
    assert.ok(firefox.indexOf(window) > 0, "window ranks below the exact app match")

    const telegram = search("telegram", {apps, windows})
    assert.equal(telegram[0].id, "app:org.telegram.desktop.desktop")
    const telegramWindow = telegram.find(item => item.kind === "window")
    assert.equal(telegramWindow.id, "win-103")
    assert.equal(telegramWindow.name, "Telegram Web")
    assert.equal(telegramWindow.subtitle, "Janela aberta · Telegram")
    assert.equal(telegramWindow.entry, entries[3])
    assert.equal(telegramWindow.favorite, false)

    const spotify = search("spotify", base)
    assert.equal(spotify.length, 1, JSON.stringify(plain(spotify).map(item => [item.id, item.kind, item.name, item.subtitle])))
    assert.equal(spotify[0].id, "win-104")
    assert.equal(spotify[0].name, "Música")
    assert.equal(spotify[0].subtitle, "Janela aberta · Spotify · Favorito")
    assert.equal("entry" in spotify[0], false)

    const accent = search("musica", {windows, favorites})
    assert.equal(accent[0].id, "win-104")
    assert.equal(accent[0].favorite, true)

    const oddWindows = [
        {id: 55, title: "", appId: "", name: "Sem Título"},
        {id: "  ", title: "Ignorada", name: "Ignorada"},
        null,
        {id: "win-code", title: "Código aberto", appId: "code.desktop", name: ""}
    ]
    const semTitulo = search("sem titulo", {windows: oddWindows})
    assert.equal(semTitulo.length, 1)
    assert.equal(semTitulo[0].id, 55)
    assert.equal(semTitulo[0].name, "Sem Título")
    assert.equal(semTitulo[0].subtitle, "Janela aberta · Sem Título")
    const codeWindow = search("codigo aberto", {windows: oddWindows, apps, english: true})[0]
    assert.equal(codeWindow.kind, "window")
    assert.equal(codeWindow.id, "win-code")
    assert.equal(codeWindow.subtitle, "Open window · Visual Studio Code")
    assert.equal(codeWindow.entry, entries[4])

    // A window without title, name or appId still gets a localized label.
    const nameless = {id: "win-empty", title: "", name: "", appId: ""}
    const ptNamed = search("janela", {windows: [nameless], english: false})[0]
    assert.equal(ptNamed.name, "Janela")
    assert.equal(ptNamed.subtitle, "Janela aberta")
    const enNamed = search("window", {windows: [nameless], english: true})[0]
    assert.equal(enNamed.id, "win-empty")
    assert.equal(enNamed.name, "Window")
    assert.equal(enNamed.subtitle, "Open window")
})

test("Web suggestion is opt-in, fixed, https and always last", () => {
    assert.deepEqual(plain(search("zqxjv", {})), [])
    assert.deepEqual(plain(search("zqxjv", {web: "off"})), [])
    for (const bad of ["bing", "startpage", "duckduckgo.evil", "https://evil.example/?q=", true, 1, null, {}]) {
        assert.deepEqual(plain(search("zqxjv", {web: bad})), [], String(bad))
    }

    const ddg = search("zqxjv", {web: "duckduckgo"})
    assert.equal(ddg.length, 1)
    assert.equal(ddg[0].kind, "web")
    assert.equal(ddg[0].id, "web:duckduckgo:zqxjv")
    assert.equal(ddg[0].name, "Pesquisar no DuckDuckGo: \"zqxjv\"")
    assert.equal(ddg[0].subtitle, "Pesquisa na web · duckduckgo.com")
    assert.equal(ddg[0].symbol, "public")
    assert.equal(ddg[0].text, "https://duckduckgo.com/?q=zqxjv")
    assert.equal("entry" in ddg[0], false)

    const enc = search("c++ & café", {web: "duckduckgo", emoji: false, conversions: false})
    assert.equal(enc[0].text, "https://duckduckgo.com/?q=c%2B%2B%20%26%20caf%C3%A9")
    assert.equal(search("rust lang", {web: "google", emoji: false})[0].text, "https://www.google.com/search?q=rust%20lang")
    assert.equal(search("rust lang", {web: "brave", emoji: false})[0].text, "https://search.brave.com/search?q=rust%20lang")
    assert.equal(search("rust lang", {web: " Google ", emoji: false})[0].text, "https://www.google.com/search?q=rust%20lang")
    assert.equal(search("zqxjv", {web: "brave", english: true})[0].name, "Search Brave: \"zqxjv\"")
    assert.equal(search("zqxjv", {web: "google", english: true})[0].subtitle, "Web search · www.google.com")

    const hostile = search("javascript:alert(\"x\") & #1\nnext", {web: "google", emoji: false, conversions: false})
    assert.equal(hostile.length, 1)
    assert.equal(hostile[0].text, "https://www.google.com/search?q=javascript%3Aalert(%22x%22)%20%26%20%231%0Anext")
    assert.ok(hostile[0].text.startsWith("https://"))
    assert.equal(hostile[0].text.includes("javascript:"), false)

    // Unpaired surrogates are replaced instead of making URL encoding throw.
    const lone = search("ok\uD800x", {web: "google", emoji: false, conversions: false})
    assert.equal(lone.length, 1)
    assert.equal(lone[0].text, "https://www.google.com/search?q=ok%EF%BF%BDx")
    assert.equal(search("\uDC00", {web: "brave", emoji: false, conversions: false})[0].text, "https://search.brave.com/search?q=%EF%BF%BD")

    const firefox = search("firefox", {...base, web: "duckduckgo"})
    assert.equal(firefox.length, 3, "app, open window and web suggestion")
    assert.equal(firefox[0].id, "app:firefox.desktop")
    assert.equal(firefox[1].kind, "window")
    assert.equal(firefox[2].kind, "web")
    assert.equal(firefox[2].text, "https://duckduckgo.com/?q=firefox")

    assert.ok(kinds(search("> bloquear", {...base, web: "google"}), "web").length === 0)
    assert.ok(kinds(search(":fogo", {...base, web: "google"}), "web").length === 0)
    assert.equal(kinds(search("", {...base, web: "google"}), "web").length, 0)
    const tiny = search("fi", {...base, web: "duckduckgo", limit: 1})
    assert.equal(tiny.length, 1)
    assert.equal(tiny[0].kind, "app")
    const onlyWeb = search("zqxjv", {web: "duckduckgo", limit: 1})
    assert.equal(onlyWeb.length, 1)
    assert.equal(onlyWeb[0].kind, "web")
})

test("Inputs are never mutated, results are deterministic and ids stay unique", () => {
    const snapshot = JSON.stringify(plain({apps, actions, windows, favorites}))
    const frozen = deepFreeze({
        apps: apps.map(app => ({...app, entry: {...app.entry}})),
        actions: actions.map(action => ({...action})),
        windows: windows.map(win => ({...win})),
        favorites: plain(favorites),
        solve,
        web: "duckduckgo",
        english: false,
        limit: 40
    })
    for (const query of ["firefox", "> bloquear", ":fogo", "255", "10 km em mi", "#ff8800", "2+2", "coração", "", "telegram", "settings"]) {
        const first = search(query, frozen)
        const second = search(query, frozen)
        assert.deepEqual(first, second, query)
        assert.ok(first.length <= 40)
        const ids = first.map(item => String(item.id))
        assert.equal(new Set(ids).size, ids.length, "duplicate id for " + query)
        for (const item of first) {
            for (const key of ["id", "name", "subtitle", "symbol", "kind", "text"]) {
                assert.equal(key in item, true, "missing " + key + " in " + query)
            }
            assert.equal(typeof item.name, "string")
            assert.equal(typeof item.subtitle, "string")
            assert.equal(typeof item.symbol, "string")
            assert.ok(item.symbol.length > 0)
            assert.equal(typeof item.text, "string")
            assert.ok(["app", "action", "window", "copy", "web"].includes(item.kind))
            const needsText = item.kind === "copy" || item.kind === "web"
            assert.equal(needsText ? item.text.length > 0 : item.text === "", true, "text rule for " + query + ":" + item.kind)
        }
    }
    assert.equal(JSON.stringify(plain({apps, actions, windows, favorites})), snapshot)
    for (const query of ["o", "a", "e", "coração", "smile"]) {
        const wide = search(":" + query, {limit: 500})
        const ids = wide.map(item => item.id)
        assert.equal(new Set(ids).size, ids.length, "emoji ids unique for " + query)
        assert.ok(wide.every(item => item.kind === "copy" && item.text.length > 0))
    }
    // Results are plain JSON-serializable data (no undefined holes, cycles or functions).
    const sample = plain(search("firefox", base))
    assert.deepEqual(JSON.parse(JSON.stringify(sample)), sample)
})
