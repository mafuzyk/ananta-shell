// Run from laboratorio with:
//   node --test tests/test_exportar.mjs
// Exercises exportar.mjs against a fake matugen executable and a throwaway
// copy of the script, so no real Matugen, user data, cache or browser runs.
import test from "node:test"
import assert from "node:assert/strict"
import {spawnSync} from "node:child_process"
import {createHash} from "node:crypto"
import {chmodSync, mkdirSync, mkdtempSync, readFileSync, readdirSync, realpathSync, rmSync, statSync, writeFileSync} from "node:fs"
import {tmpdir} from "node:os"
import {dirname, join} from "node:path"
import {fileURLToPath} from "node:url"
import {styles, toneOf, extract} from "../exportar.mjs"

const KEYS = ["primary", "secondary", "tertiary", "primary_container", "on_primary", "on_surface",
    "surface", "surface_container_highest", "source_color"]
const NINE = ["tonal-spot", "expressive", "vibrant", "fidelity", "content", "rainbow", "neutral", "fruit-salad", "monochrome"]
const SOURCE = readFileSync(new URL("../exportar.mjs", import.meta.url), "utf8")
const PNG = Buffer.concat([Buffer.from("89504e470d0a1a0a", "hex"), Buffer.from("previa-local")])
const BASE_HTML = '<!doctype html>\n<!-- wallpaper-slot -->\n<script>\nconst nativeSeed=null;\n</script>\n'
const HOLD = Object.fromEntries(KEYS.map((key, index) => [key, "#" + (index + 1).toString(16).padStart(2, "0").repeat(3)]))

const FAKE_MATUGEN = `#!/usr/bin/env node
const fs = require("node:fs")
const crypto = require("node:crypto")
const args = process.argv.slice(2)
if (process.env.FAKE_MATUGEN_LOG)
    fs.appendFileSync(process.env.FAKE_MATUGEN_LOG, JSON.stringify(args) + "\\n")
function value(flag) { const i = args.indexOf(flag); return i >= 0 ? args[i + 1] : "" }
const mode = value("--mode")
const style = value("--type").replace(/^scheme-/, "")
const keys = ${JSON.stringify(KEYS)}
const colors = {}
for (const key of keys) {
    const make = tone => ({color: "#" + crypto.createHash("sha256").update([style, key, tone].join("|")).digest("hex").slice(0, 6)})
    colors[key] = {light: make("light"), dark: make("dark"), default: make("default")}
}
process.stdout.write(JSON.stringify({mode, colors}))
`

function expectedPalette(style, tone) {
    return Object.fromEntries(KEYS.map(key => [key,
        "#" + createHash("sha256").update([style, key, tone].join("|")).digest("hex").slice(0, 6)]))
}

function makeSandbox({base = BASE_HTML} = {}) {
    const root = mkdtempSync(join(tmpdir(), "ananta-exportar-"))
    const lab = join(root, "laboratorio")
    const bin = join(root, "bin")
    const cache = join(root, "cache")
    mkdirSync(lab)
    mkdirSync(bin)
    mkdirSync(cache)
    const script = join(lab, "exportar.mjs")
    writeFileSync(script, SOURCE)
    writeFileSync(join(lab, "matugen.toml"), "# stub\n")
    if (base !== null) writeFileSync(join(root, "dashboard.html"), base)
    writeFileSync(join(bin, "matugen"), FAKE_MATUGEN)
    chmodSync(join(bin, "matugen"), 0o755)
    const image = join(root, "wall.png")
    writeFileSync(image, PNG)
    return {
        root, lab, bin, cache, script, image,
        log: join(root, "matugen.log"),
        destination: join(cache, "ananta", "preview", "dashboard.html"),
        path: [bin, dirname(process.execPath), "/usr/bin", "/bin"].join(":"),
        cleanup() { rmSync(root, {recursive: true, force: true}) }
    }
}

function readLog(sb) {
    try {
        return readFileSync(sb.log, "utf8").split("\n").filter(Boolean).map(line => JSON.parse(line))
    } catch (err) {
        if (err.code === "ENOENT") return []
        throw err
    }
}

function seedFromHtml(html) {
    const line = html.split("\n").find(item => item.startsWith("const nativeSeed="))
    assert.ok(line, "nativeSeed line present")
    assert.ok(line.endsWith("};"), "nativeSeed statement ends with };")
    return JSON.parse(line.slice("const nativeSeed=".length, -1))
}

function spawnCli(sb, args, extraEnv = {}) {
    rmSync(sb.log, {force: true})
    return spawnSync(process.execPath, [sb.script, ...args], {
        encoding: "utf8", timeout: 20000,
        env: {...process.env, PATH: sb.path, XDG_CACHE_HOME: sb.cache, FAKE_MATUGEN_LOG: sb.log, ...extraEnv}
    })
}

function assertMatugenArgs(calls, {tone, config, image}) {
    assert.equal(calls.length, NINE.length)
    for (let index = 0; index < calls.length; ++index) {
        const args = calls[index]
        assert.equal(args[0], "--dry-run")
        assert.deepEqual(args.slice(1, 5), ["-c", config, "--source-color-index", "0"])
        assert.deepEqual(args.slice(5, 11), ["--mode", tone, "--type", "scheme-" + NINE[index], "--json", "hex"])
        assert.deepEqual(args.slice(11), ["image", realpathSync(image)])
    }
}

test("styles lists all nine Matugen schemes in display order", () => {
    assert.deepEqual(Array.from(styles), NINE)
})

test("toneOf validates the sixth argument, then settingsTone, then falls back to dark", () => {
    assert.equal(toneOf("light", "{}"), "light")
    assert.equal(toneOf("dark", '{"settingsTone":"light"}'), "dark")
    assert.equal(toneOf("light", "not json"), "light")
    assert.equal(toneOf("", '{"settingsTone":"light"}'), "light")
    assert.equal(toneOf(undefined, '{"settingsTone":"dark"}'), "dark")
    assert.equal(toneOf("auto", '{"settingsTone":"light"}'), "light")
    assert.equal(toneOf("invalid", '{"settingsTone":"dark"}'), "dark")
    for (const [tone, settings] of [
        ["", "{}"], ["auto", "{}"], ["", '{"settingsTone":"auto"}'], ["", '{"settingsTone":"blue"}'],
        ["", '{"settingsTone":true}'], ["", "null"], ["", "[]"], ["", "5"], ["", "not json"],
        [null, "{}"], [null, "not json"], [undefined, undefined]
    ]) {
        assert.equal(toneOf(tone, settings), "dark", JSON.stringify([tone, settings]))
    }
    assert.equal(toneOf(null, '{"settingsTone":"light"}'), "light")
    assert.equal(toneOf(undefined, '{"settingsTone":"light"}'), "light")
})

test("extract passes validated --mode and selects the requested Matugen tone", () => {
    const sb = makeSandbox()
    const saved = {PATH: process.env.PATH, FAKE_MATUGEN_LOG: process.env.FAKE_MATUGEN_LOG}
    const config = fileURLToPath(new URL("../matugen.toml", import.meta.url))
    try {
        process.env.PATH = sb.path
        process.env.FAKE_MATUGEN_LOG = sb.log

        rmSync(sb.log, {force: true})
        assert.deepEqual(extract(realpathSync(sb.image), "vibrant", "light"), expectedPalette("vibrant", "light"))
        assert.equal(readLog(sb)[0][6], "light")
        assert.equal(readLog(sb)[0][8], "scheme-vibrant")

        for (const [style, mode, tone] of [
            ["monochrome", undefined, "dark"], ["fruit-salad", "bogus", "dark"],
            ["neutral", "dark", "dark"], ["neutral", "light", "light"], ["tonal-spot", "", "dark"]
        ]) {
            rmSync(sb.log, {force: true})
            assert.deepEqual(extract(realpathSync(sb.image), style, mode), expectedPalette(style, tone), style + ":" + mode)
            const args = readLog(sb)[0]
            assert.deepEqual(args.slice(0, 5), ["--dry-run", "-c", config, "--source-color-index", "0"])
            assert.deepEqual(args.slice(5, 11), ["--mode", tone, "--type", "scheme-" + style, "--json", "hex"])
            assert.deepEqual(args.slice(11), ["image", realpathSync(sb.image)])
        }
    } finally {
        if (saved.PATH === undefined) delete process.env.PATH
        else process.env.PATH = saved.PATH
        if (saved.FAKE_MATUGEN_LOG === undefined) delete process.env.FAKE_MATUGEN_LOG
        else process.env.FAKE_MATUGEN_LOG = saved.FAKE_MATUGEN_LOG
        sb.cleanup()
    }
})

test("five-argument CLI build keeps compatibility and uses settingsTone for light mode", () => {
    const sb = makeSandbox()
    try {
        rmSync(sb.log, {force: true})
        const settings = {settingsTone: "light", keep: true}
        const result = spawnCli(sb, [sb.image, "expressive", "auto", JSON.stringify(HOLD), JSON.stringify(settings)])
        assert.equal(result.status, 0, result.stderr)
        assert.equal(result.stderr, "")
        assert.equal(result.stdout, sb.destination + "\n")
        assert.equal(readFileSync(sb.destination, "utf8").includes("<!-- wallpaper-slot -->"), false)
        assert.ok(readFileSync(sb.destination, "utf8").includes("data:image/png;base64," + PNG.toString("base64")))
        const seed = seedFromHtml(readFileSync(sb.destination, "utf8"))
        assert.deepEqual(Object.keys(seed).sort(), ["follow", "hold", "id", "jay", "schemes", "style"])
        assert.equal(seed.style, "expressive")
        assert.equal(seed.follow, true)
        assert.deepEqual(seed.hold, HOLD)
        assert.deepEqual(seed.jay, settings)
        assert.match(seed.id, /^[0-9a-f]{16}$/)
        assert.deepEqual(Object.keys(seed.schemes), NINE)
        for (const style of NINE) assert.deepEqual(seed.schemes[style], expectedPalette(style, "light"), style)
        assertMatugenArgs(readLog(sb), {tone: "light", config: join(sb.lab, "matugen.toml"), image: sb.image})
        // Atomic output: only dashboard.html in ananta/preview, no leftover .export-* dirs.
        const folder = join(sb.cache, "ananta", "preview")
        assert.deepEqual(readdirSync(folder), ["dashboard.html"])
        assert.equal(statSync(folder).mode & 0o777, 0o700)
        assert.equal(statSync(sb.destination).mode & 0o777, 0o600)
        // A second run replaces the destination without leaving temporary files.
        const second = spawnCli(sb, [sb.image, "monochrome", "fixa", JSON.stringify(HOLD), "{}", "light"])
        assert.equal(second.status, 0, second.stderr)
        assert.deepEqual(readdirSync(folder), ["dashboard.html"])
        const replaced = seedFromHtml(readFileSync(sb.destination, "utf8"))
        assert.equal(replaced.style, "monochrome")
        assert.equal(replaced.follow, false)
        assert.deepEqual(replaced.schemes.monochrome, expectedPalette("monochrome", "light"))
        assert.equal(readLog(sb).filter(args => args[6] === "light").length, NINE.length)
    } finally {
        sb.cleanup()
    }
})

test("tone precedence: sixth argument wins over settingsTone and defaults to dark", () => {
    const sb = makeSandbox()
    const cases = [
        {tone: undefined, settings: {settingsTone: "light"}, expected: "light"},
        {tone: undefined, settings: {settingsTone: "dark"}, expected: "dark"},
        {tone: undefined, settings: {}, expected: "dark"},
        {tone: undefined, settings: {settingsTone: "auto"}, expected: "dark"},
        {tone: "light", settings: {}, expected: "light"},
        {tone: "light", settings: {settingsTone: "dark"}, expected: "light"},
        {tone: "dark", settings: {settingsTone: "light"}, expected: "dark"},
        {tone: "auto", settings: {settingsTone: "light"}, expected: "light"},
        {tone: "blue", settings: {settingsTone: "dark"}, expected: "dark"}
    ]
    try {
        for (const item of cases) {
            const args = [sb.image, "vibrant", "auto", JSON.stringify(HOLD), JSON.stringify(item.settings)]
            if (item.tone !== undefined) args.push(item.tone)
            const result = spawnCli(sb, args)
            assert.equal(result.status, 0, JSON.stringify(item) + ": " + result.stderr)
            const calls = readLog(sb)
            assert.equal(calls.length, NINE.length, JSON.stringify(item))
            assert.ok(calls.every(call => call[6] === item.expected), JSON.stringify(item))
            const seed = seedFromHtml(readFileSync(sb.destination, "utf8"))
            assert.deepEqual(Object.keys(seed.schemes), NINE)
            for (const style of NINE) assert.deepEqual(seed.schemes[style], expectedPalette(style, item.expected), style)
            assert.equal(seed.follow, true)
            assert.deepEqual(seed.jay, item.settings)
        }
    } finally {
        sb.cleanup()
    }
})

test("CLI keeps error handling for invalid inputs and missing dashboard base", () => {
    const sb = makeSandbox()
    try {
        for (const [args, message] of [
            [[sb.image, "bogus", "auto", JSON.stringify(HOLD), "{}"], "Confira a imagem e o estilo."],
            [[sb.image, "tonal-spot", "invalido", JSON.stringify(HOLD), "{}"], "Confira a imagem e o estilo."],
            [["", "tonal-spot", "auto", JSON.stringify(HOLD), "{}"], "Confira a imagem e o estilo."],
            [[sb.image, "tonal-spot", "auto", "{}", "{}"], "Paleta incompleta."]
        ]) {
            const result = spawnCli(sb, args)
            assert.equal(result.status, 1, JSON.stringify(args))
            assert.equal(result.stdout, "")
            assert.ok(result.stderr.startsWith("Falha ao gerar o Dashboard."), result.stderr)
            assert.ok(result.stderr.includes(message), result.stderr)
            assert.equal(readdirSync(sb.cache).length, 0)
            assert.equal(readLog(sb).length, 0)
        }
        const badImage = join(sb.root, "not-image.txt")
        writeFileSync(badImage, "texto")
        const invalidImage = spawnCli(sb, [badImage, "tonal-spot", "auto", JSON.stringify(HOLD), "{}"])
        assert.equal(invalidImage.status, 1)
        assert.ok(invalidImage.stderr.includes("Formato de imagem inválido."), invalidImage.stderr)
        const invalidSettings = spawnCli(sb, [sb.image, "tonal-spot", "auto", JSON.stringify(HOLD), "{bad"])
        assert.equal(invalidSettings.status, 1)
        assert.ok(invalidSettings.stderr.startsWith("Falha ao gerar o Dashboard."), invalidSettings.stderr)
    } finally {
        sb.cleanup()
    }
    const noBase = makeSandbox({base: null})
    try {
        const result = spawnCli(noBase, [noBase.image, "tonal-spot", "auto", JSON.stringify(HOLD), "{}"])
        assert.equal(result.status, 1)
        assert.ok(result.stderr.startsWith("Falha ao gerar o Dashboard."), result.stderr)
        assert.equal(readdirSync(noBase.cache).length, 0)
    } finally {
        noBase.cleanup()
    }
    const markerMissing = makeSandbox({base: "<html>sem marcadores</html>\n"})
    try {
        const result = spawnCli(markerMissing, [markerMissing.image, "tonal-spot", "auto", JSON.stringify(HOLD), "{}"])
        assert.equal(result.status, 1)
        assert.ok(result.stderr.includes("Falta a base do Dashboard."), result.stderr)
    } finally {
        markerMissing.cleanup()
    }
})
