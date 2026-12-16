// Run with: HOME=/nonexistent node --jitless --max-old-space-size=48 --test tests/test_ink.mjs
// Pure rules, static contract checks and a Canvas recorder. No display, files written,
// IPC, timers, network or third-party modules.
import test from "node:test"
import assert from "node:assert/strict"
import {readFileSync} from "node:fs"
import {runInNewContext} from "node:vm"

const jsSource = readFileSync(new URL("../Ink.js", import.meta.url), "utf8")
const qmlSource = readFileSync(new URL("../CaptureEditor.qml", import.meta.url), "utf8")
const translationsSource = readFileSync(new URL("../Translations.js", import.meta.url), "utf8")
const Ink = {}
runInNewContext(jsSource, Ink, {filename: "Ink.js"})
const catalog = runInNewContext(translationsSource + "\n;en", {}, {filename: "Translations.js"})

// Static copy of the bundled /tmp/ananta-aw-kNaE0OJt/glyphs.txt tokens.
const GLYPHS = new Set(("accessibility accessibility_new add add_photo_alternate air animation antigravity apps " +
    "arrow_back arrow_downward arrow_forward arrow_upward auto_awesome battery_full bluetooth blur_on bolt " +
    "border_outer brightness_4 brightness_6 build calculate calendar_month capture cards chat chat_bubble check " +
    "check_box check_box_outline_blank check_circle chevron_left chevron_right circle clear close cloud code colors " +
    "content_copy content_paste crop dark_mode dashboard dashboard_customize delete delete_outline deployed_code " +
    "description desktop_windows developer_board devices dock dock_to_bottom done_all download drag_indicator edit " +
    "edit_note equal equalizer error error_outline expand_less expand_more explore exposure favorite files filter_none " +
    "fit_screen folder folder_open format_paint fullscreen function games graphic_eq grid_on grid_view groups " +
    "headphones headset height history home hourglass_top image import_export info input key keyboard " +
    "keyboard_arrow_up keyboard_return label landscape language laptop_mac left_panel_close lens light light_mode " +
    "lightbulb link list list_alt lock login logout looks memory menu mic mic_off monitor more_vert mouse " +
    "mouse_lock_off music_note music_off my_location nightlight notes notifications notifications_active " +
    "notifications_none notifications_off opacity open_in_full open_in_new open_with overview palette " +
    "partly_cloudy_day pause person photo photo_camera photo_library play_arrow portrait power_settings_new public " +
    "public_off query_stats radio_button_unchecked rainy recycling refresh remove remove_circle restart_alt restore " +
    "rotate_right rounded_corner save schedule screenshot_monitor screenshot_region search search_off settings " +
    "settings_ethernet shift shuffle skip_next skip_previous space_dashboard speed sports_esports square stack star " +
    "start step storage style sunny swap_vert switch sync task_alt terminal text_fields thermostat timer title today " +
    "traffic tune undo unfold_less unfold_more upload view_agenda view_carousel view_compact view_module view_sidebar " +
    "visibility visibility_off volume_down volume_off volume_up wallpaper water_drop web_asset widgets wifi window " +
    "workspaces").split(" "))

// Copy used by CaptureEditor.qml, as merged into Translations.js. The last five
// already existed for other surfaces; the first 28 were added for this editor.
const NEW_COPY = {
    "Editar captura": "Edit screenshot",
    "Exportar": "Export",
    "Exportando…": "Exporting…",
    "Carregando imagem…": "Loading image…",
    "Não foi possível abrir a captura.": "Could not open screenshot.",
    "Volte e tente capturar de novo.": "Go back and try capturing again.",
    "Corte: %1 × %2 px": "Crop: %1 × %2 px",
    "Lápis": "Pencil",
    "Seta": "Arrow",
    "Retângulo": "Rectangle",
    "Oval": "Oval",
    "Marcador numerado": "Numbered marker",
    "Ocultar": "Redact",
    "Cortar": "Crop",
    "Refazer": "Redo",
    "Cor": "Color",
    "Arraste para desenhar.": "Drag to draw.",
    "Arraste para traçar a seta.": "Drag to draw the arrow.",
    "Arraste para contornar a área.": "Drag to outline the area.",
    "Clique para numerar.": "Click to add a number.",
    "Arraste para cobrir a área.": "Drag to cover the area.",
    "Clique na imagem para escrever.": "Click the image to enter text.",
    "Arraste para definir o corte.": "Drag to set the crop.",
    "Enter confirma · Esc cancela": "Enter confirms · Esc cancels",
    "Limite de %1 operações atingido.": "Reached the limit of %1 edits.",
    "Limite de %1 pontos atingido.": "Reached the limit of %1 points.",
    "Limite de %1 caracteres atingido.": "Reached the %1-character limit.",
    "Imagem da captura": "Screenshot"
}
const EXISTING_COPY = {
    "Cancelar": "Cancel", "Voltar": "Back", "Texto": "Text", "Desfazer": "Undo", "Espessura": "Thickness"
}

const W = 1920
const H = 1080
const plain = value => JSON.parse(JSON.stringify(value))
const keysOf = op => Object.keys(op).join(",")
const draft = (overrides = {}) => ({
    kind: "pen", color: "#E73E3A", width: 4, x: 10, y: 20, x2: 30, y2: 40, ...overrides
})

function mockContext() {
    const calls = []
    const ctx = {
        calls, font: "", fillStyle: "", strokeStyle: "", lineWidth: 1, lineCap: "", lineJoin: "",
        globalAlpha: 1, textAlign: "", textBaseline: "",
        save() { calls.push(["save"]) },
        restore() { calls.push(["restore"]) },
        beginPath() { calls.push(["beginPath"]) },
        closePath() { calls.push(["closePath"]) },
        moveTo(x, y) { calls.push(["moveTo", x, y]) },
        lineTo(x, y) { calls.push(["lineTo", x, y]) },
        arc(x, y, r, a, b) { calls.push(["arc", x, y, r, a, b]) },
        fill() { calls.push(["fill", ctx.fillStyle]) },
        stroke() { calls.push(["stroke", ctx.strokeStyle, ctx.lineWidth]) },
        fillRect(x, y, w, h) { calls.push(["fillRect", x, y, w, h, ctx.fillStyle]) },
        strokeRect(x, y, w, h) { calls.push(["strokeRect", x, y, w, h, ctx.strokeStyle, ctx.lineWidth, ctx.lineJoin]) },
        fillText(t, x, y) { calls.push(["fillText", t, x, y, ctx.font, ctx.fillStyle, ctx.textAlign, ctx.textBaseline]) },
        translate(x, y) { calls.push(["translate", x, y]) },
        scale(x, y) { calls.push(["scale", x, y]) }
    }
    return ctx
}
const only = (ctx, name) => ctx.calls.filter(call => call[0] === name)

test("Qt 6 pure JS compatibility and forbidden primitives guard", () => {
    for (const fn of ["normalizeOperation", "finishDraft", "exportOperations", "createState", "addOperation",
        "undo", "redo", "activeCrop", "outputSize", "fitTransform", "toPixel", "drawOperation",
        "fontPx", "lineHeight", "textAnchor", "markerRadius", "markerRing", "markerFontPx", "contrastInk",
        "arrowGeometry", "rectGeometry", "ovalGeometry", "nextNumber", "cleanText", "limitText", "bounds"])
        assert.equal(typeof Ink[fn], "function", "missing " + fn)
    assert.equal(/^\s*\.pragma\b/m.test(jsSource), false)
    assert.equal(/^\s*(?:export|import)\b/m.test(jsSource), false)
    assert.equal(/\beval\s*\(/.test(jsSource), false)
    assert.equal(/\bFunction\b/.test(jsSource), false)
    assert.equal(/\b(?:require|process|window|document|XMLHttpRequest|fetch|setTimeout|setInterval|console)\b/.test(jsSource), false)
    assert.deepEqual(Array.from(Ink.KINDS), ["pen", "arrow", "box", "oval", "redact", "point", "text", "crop"])
    assert.equal(Ink.MAX_OPS, 128)
    assert.equal(Ink.MAX_POINTS, 2048)
    assert.equal(Ink.MAX_TEXT, 160)
    assert.equal(Ink.MAX_WIDTH, 32)
    assert.equal(Ink.MIN_WIDTH, 1)
    for (const color of Ink.COLORS) assert.match(color, /^#[0-9a-f]{6}$/)
    assert.equal(new Set(Ink.COLORS).size, Ink.COLORS.length)
})

test("CaptureEditor.qml exposes the agreed host contract", () => {
    assert.match(qmlSource, /^pragma ComponentBehavior: Bound\n\nimport QtQuick\nimport QtQuick\.Controls as Controls\nimport "Ink\.js" as Ink\n/)
    assert.match(qmlSource, /\nItem \{\n {4}id: root\n {4}required property var tools\n {4}required property string sourcePath\n/)
    for (const line of [
        "property bool busy: false", "property string problem: \"\"",
        "signal cancelled()", "signal submitted(var operations)",
        "function enter(): void", "function key(event: var): bool",
        "function paintBoard(ctx: var): void"
    ]) assert.ok(qmlSource.includes(line), line)
    assert.equal(/\bimport Quickshell\b/.test(qmlSource), false)
    // Only one file reader: the Image bound to tools.host.fileUrl(sourcePath).
    const sources = Array.from(qmlSource.matchAll(/\bsource\s*:\s*([^\n]+)/g), m => m[1])
    assert.equal(sources.length, 1)
    assert.match(sources[0], /^root\.host && root\.sourcePath \? root\.host\.fileUrl\(root\.sourcePath\) : ""$/)
    assert.equal((qmlSource.match(/^\s*Image\s*\{/gm) || []).length, 1)
    for (const banned of ["Process", "XMLHttpRequest", "FileDialog", "FolderListModel", "readFile", "writeFile",
        "execDetached", "openUrlExternally", "IpcHandler", "Clipboard", "fetch(", "spawn", "import(",
        "createObject", "WebSocket"])
        assert.equal(qmlSource.includes(banned), false, banned)
    // No hard-coded glyph literals in text/icon bindings beyond glyphs.txt.
    const glyphTokens = []
    for (const m of qmlSource.matchAll(/\b(?:glyph|titleGlyph|errorGlyph)\s*:\s*"([^"]+)"/g)) glyphTokens.push(m[1])
    for (const m of qmlSource.matchAll(/^\s*text:\s*(.+)$/gm)) {
        for (const lit of m[1].matchAll(/"([^"]+)"/g))
            if (/^[a-z][a-z_0-9]+$/.test(lit[1])) glyphTokens.push(lit[1])
    }
    for (const token of glyphTokens) {
        assert.ok(GLYPHS.has(token), "glyph not in glyphs.txt: " + token)
        assert.ok(qmlSource.includes('"' + token + '"'), token)
    }
    assert.ok(glyphTokens.length >= 12, "glyphs found: " + glyphTokens.length)
    // Every tool in the model has a unique bundled glyph and all eight tools exist.
    const modelGlyphs = Array.from(qmlSource.matchAll(/\{id: "([a-z]+)", glyph: "([a-z_]+)", label: I18n\.t\("([^"]+)"\)\}/g))
    assert.deepEqual(modelGlyphs.map(m => m[1]), ["pen", "arrow", "box", "oval", "point", "redact", "text", "crop"])
    assert.equal(new Set(modelGlyphs.map(m => m[2])).size, 8)
    for (const m of modelGlyphs) assert.ok(GLYPHS.has(m[2]), m[2])
    // The palette shown by the editor comes from Ink.COLORS, not from literals in QML.
    assert.ok(qmlSource.includes("model: Ink.COLORS"))
    // Structural sanity: strings and // comments removed, every bracket closes in order.
    const pairs = {"}": "{", ")": "(", "]": "["}
    const stack = []
    for (let i = 0; i < qmlSource.length; i++) {
        const ch = qmlSource[i]
        if (ch === '"') {
            for (i++; i < qmlSource.length && qmlSource[i] !== '"'; i++) if (qmlSource[i] === "\\") i++
            continue
        }
        if (ch === "/" && qmlSource[i + 1] === "/") {
            while (i < qmlSource.length && qmlSource[i] !== "\n") i++
            continue
        }
        if ("{([".includes(ch)) stack.push(ch)
        else if ("})]".includes(ch)) assert.equal(stack.pop(), pairs[ch], "unbalanced " + ch + " at offset " + i)
    }
    assert.deepEqual(stack, [], "unclosed brackets in CaptureEditor.qml")
})

test("CaptureEditor copy is translated, catalogued and free of raw captions", () => {
    const invariant = new Set(["", "Interface", "Widgets", "Mouse"])
    const used = []
    for (const m of qmlSource.matchAll(/\bI18n\.t\(\s*("(?:[^"\\]|\\.)*")/g)) used.push(JSON.parse(m[1]))
    // Same rule as tests/test_i18n.mjs: captions must not be raw literals.
    for (const m of qmlSource.matchAll(/\b(?:text|title|label|caption|hint|placeholderText|Accessible\.(?:name|description)|Controls\.ToolTip\.text)\s*:\s*("(?:[^"\\]|\\.)*")/g)) {
        const value = JSON.parse(m[1])
        assert.ok(invariant.has(value), "CaptureEditor.qml: raw caption literal " + JSON.stringify(value))
    }
    const unique = Array.from(new Set(used)).sort()
    for (const key of unique)
        assert.ok(Object.hasOwn(NEW_COPY, key) || Object.hasOwn(EXISTING_COPY, key), "missing translation: " + key)
    for (const key of Object.keys(EXISTING_COPY))
        assert.equal(catalog[key], EXISTING_COPY[key], "existing catalog changed: " + key)
    const slots = s => (s.match(/%[1-9]\d*/g) || []).sort()
    for (const [source, target] of Object.entries(NEW_COPY)) {
        assert.ok(source.trim() && target.trim(), source)
        assert.deepEqual(slots(source), slots(target), source)
        assert.ok(Object.hasOwn(catalog, source), "missing from Translations.js: " + source)
        assert.equal(catalog[source], target, "catalog conflict: " + source)
    }
    // Every new string is actually used, and the five reused strings are requested as-is.
    for (const key of Object.keys(NEW_COPY)) assert.ok(unique.includes(key), "unused new string: " + key)
    for (const key of Object.keys(EXISTING_COPY)) assert.ok(unique.includes(key), "expected reuse of " + key)
})

test("Colours, widths and text are clamped to the contract", () => {
    assert.equal(Ink.normalizeColor("#E73E3A"), "#e73e3a")
    assert.equal(Ink.normalizeColor("  #00AAff "), "#00aaff")
    assert.equal(Ink.normalizeColor("#fff", "#123456"), "#123456")
    assert.equal(Ink.normalizeColor("red", "#123456"), "#123456")
    assert.equal(Ink.normalizeColor(null, ""), "")
    assert.equal(Ink.normalizeColor("#12345g", ""), "")
    assert.deepEqual([-5, 0, 0.4, 1, 4.6, 32, 33, 999, "8", "x", null, undefined, true].map(v => Ink.clampWidth(v)),
        [1, 1, 1, 1, 5, 32, 32, 32, 8, 4, 4, 4, 4])
    assert.equal(Ink.fontPx(1), 16)
    assert.equal(Ink.fontPx(4), 28)
    assert.equal(Ink.fontPx(8), 44)
    assert.equal(Ink.fontPx(32), 140)
    assert.equal(Ink.fontPx(99), 140)
    assert.equal(Ink.lineHeight(4), 35)
    assert.equal(Ink.cleanText("  olá\n\tmundo  "), "olá mundo")
    assert.equal(Ink.cleanText("a\u0000b\u200bc\u202ed"), "a bcd")
    assert.equal(Ink.cleanText("   \n  "), "")
    assert.equal(Ink.cleanText(null), "")
    const long = "á".repeat(200)
    assert.equal(Ink.charCount(Ink.cleanText(long)), 160)
    const emoji = "😀".repeat(170)
    assert.equal(Ink.charCount(Ink.cleanText(emoji)), 160)
    assert.equal(Ink.cleanText(emoji), "😀".repeat(160))
    assert.equal(Ink.charCount("😀a"), 2)
    assert.equal(Ink.limitText("ab\ncd"), "ab cd")
})

test("Pen keeps pure integer points, dedupes neighbours and caps at 2048", () => {
    const op = Ink.normalizeOperation({
        kind: "pen", color: "#31B353", width: 7.4, x: 5, y: 6, x2: 9, y2: 9,
        points: [[5, 6], [5, 6], [5.6, 6.2], [6, 7], [-4, 5000], ["9", "9"]]
    }, W, H)
    assert.deepEqual(plain(op), {
        kind: "pen", color: "#31b353", width: 7, x: 5, y: 6, x2: 9, y2: 9,
        points: [[5, 6], [6, 6], [6, 7], [0, 1079], [9, 9]]
    })
    assert.equal(keysOf(op), "kind,color,width,x,y,x2,y2,points")
    const dot = Ink.normalizeOperation({kind: "pen", color: "#ffffff", width: 2, points: [[100, 100]]}, W, H)
    assert.deepEqual(plain(dot), {kind: "pen", color: "#ffffff", width: 2, x: 100, y: 100, x2: 100, y2: 100, points: [[100, 100]]})
    assert.equal(Ink.normalizeOperation({kind: "pen", points: []}, W, H), null)
    assert.equal(Ink.normalizeOperation({kind: "pen"}, W, H), null)
    const many = Array.from({length: 5000}, (_, i) => [i % 1900, (i * 7) % 1000])
    const capped = Ink.normalizeOperation({kind: "pen", points: many}, W, H)
    assert.equal(capped.points.length, 2048)
    assert.equal(capped.x, capped.points[0][0])
    assert.equal(capped.y2, capped.points[2047][1])
    assert.equal(JSON.stringify(plain(capped)), JSON.stringify(capped))
    // Every number in the canonical operation is an integer.
    for (const p of capped.points) for (const v of p) assert.ok(Number.isInteger(v))
    assert.ok(Number.isInteger(capped.width) && Number.isInteger(capped.x) && Number.isInteger(capped.y2))
})

test("Arrow keeps direction, normalises nothing and rejects zero length", () => {
    const forward = Ink.normalizeOperation({kind: "arrow", color: "#2F7FF0", width: 4, x: 100, y: 100, x2: 50, y2: 20}, W, H)
    assert.deepEqual(plain(forward), {kind: "arrow", color: "#2f7ff0", width: 4, x: 100, y: 100, x2: 50, y2: 20})
    assert.equal(keysOf(forward), "kind,color,width,x,y,x2,y2")
    assert.equal(Ink.normalizeOperation({kind: "arrow", x: 10, y: 10, x2: 10, y2: 10}, W, H), null)
    const edge = Ink.normalizeOperation({kind: "arrow", x: -50, y: 5000, x2: 99999, y2: -3}, W, H)
    assert.deepEqual([edge.x, edge.y, edge.x2, edge.y2], [0, 1079, 1919, 0])
    assert.equal(Ink.normalizeOperation({kind: "arrow", x: 1, y: 1, x2: 9, y2: 9, points: [[1, 1]]}, W, H).points, undefined)
})

test("Box, oval, redact and crop normalise both drag directions to inclusive pixels", () => {
    for (const kind of ["box", "oval"]) {
        const reverse = Ink.normalizeOperation({kind, color: "#FFBE19", width: 9, x: 300, y: 400, x2: 100, y2: 150}, W, H)
        assert.deepEqual(plain(reverse), {kind, color: "#ffbe19", width: 9, x: 100, y: 150, x2: 300, y2: 400})
        assert.equal(keysOf(reverse), "kind,color,width,x,y,x2,y2")
        const diagonal = Ink.normalizeOperation({kind, color: "#ffffff", width: 2, x: 300, y: 1, x2: 300, y2: 80}, W, H)
        assert.deepEqual([diagonal.x, diagonal.y, diagonal.x2, diagonal.y2], [300, 1, 300, 80])
        assert.equal(Ink.normalizeOperation({kind, x: 40, y: 40, x2: 40, y2: 40}, W, H), null)
        const clamped = Ink.normalizeOperation({kind, x: -9, y: 99999, x2: 5555, y2: -77}, W, H)
        assert.deepEqual([clamped.x, clamped.y, clamped.x2, clamped.y2], [0, 0, 1919, 1079])
    }
    const redact = Ink.normalizeOperation({kind: "redact", color: "#ff0000", width: 31, x: 900, y: 50, x2: 400, y2: 800}, W, H)
    assert.deepEqual(plain(redact), {kind: "redact", color: "#000000", width: 1, x: 400, y: 50, x2: 900, y2: 800})
    const crop = Ink.normalizeOperation({kind: "crop", color: "#ffffff", width: 20, x: 700, y: 600, x2: 200, y2: 100}, W, H)
    assert.deepEqual(plain(crop), {kind: "crop", color: "#000000", width: 1, x: 200, y: 100, x2: 700, y2: 600})
    assert.equal(Ink.normalizeOperation({kind: "crop", x: 5, y: 5, x2: 5, y2: 5}, W, H), null)
})

test("Text and numbered markers follow the agreed keys and limits", () => {
    const text = Ink.normalizeOperation({kind: "text", color: "#FFFFFF", width: 4, x: 50, y: 60, x2: 0, y2: 0,
        text: "  Olá\nmundo  "}, W, H)
    assert.equal(keysOf(text), "kind,color,width,x,y,x2,y2,text")
    assert.equal(text.text, "Olá mundo")
    assert.equal(text.x, 50)
    assert.equal(text.y, 60)
    assert.equal(text.x2, Math.min(W - 1, 50 + Ink.textWidth("Olá mundo", 4) - 1))
    assert.equal(text.y2, 60 + Ink.lineHeight(4) - 1)
    assert.equal(Ink.normalizeOperation({kind: "text", x: 5, y: 5, text: " \n\t "}, W, H), null)
    const edge = Ink.normalizeOperation({kind: "text", width: 32, x: 1919, y: 1079, text: "fim"}, W, H)
    assert.deepEqual([edge.x, edge.y, edge.x2, edge.y2], [1919, 1079, 1919, 1079])
    const truncated = Ink.normalizeOperation({kind: "text", x: 0, y: 0, width: 1, text: "x".repeat(300)}, W, H)
    assert.equal(Ink.charCount(truncated.text), 160)

    const point = Ink.normalizeOperation({kind: "point", color: "#FFBE19", width: 4, x: 70, y: 80, x2: 999, y2: 999, text: 7}, W, H)
    assert.deepEqual(plain(point), {kind: "point", color: "#ffbe19", width: 4, x: 70, y: 80, x2: 70, y2: 80, text: "7"})
    assert.equal(keysOf(point), "kind,color,width,x,y,x2,y2,text")
    assert.equal(Ink.normalizeOperation({kind: "point", x: 1, y: 1, text: "0"}, W, H), null)
    assert.equal(Ink.normalizeOperation({kind: "point", x: 1, y: 1, text: "abc"}, W, H), null)
    assert.equal(Ink.normalizeOperation({kind: "point", x: 1, y: 1, text: "1000"}, W, H), null)
    assert.equal(Ink.normalizeOperation({kind: "point", x: 1, y: 1, text: "007"}, W, H).text, "7")
    assert.equal(Ink.nextNumber([]), 1)
    assert.equal(Ink.nextNumber([point, {kind: "arrow", text: "99"}, {kind: "point", text: "4"}]), 8)
    assert.equal(Ink.nextNumber([{kind: "point", text: "999"}]), 999)
    assert.equal(Ink.normalizeOperation({kind: "blur", x: 1, y: 1, x2: 2, y2: 2}, W, H), null)
    assert.equal(Ink.normalizeOperation({kind: "arrow", x: 1, y: 1, x2: 2, y2: 2}, 0, H), null)
    const once = Ink.normalizeOperation(draft({x: 5000, y: -2, points: [[5000, -2], [30, 40]]}), W, H)
    assert.deepEqual([once.x, once.y, once.x2, once.y2], [1919, 0, 30, 40])
})

test("History supports 128 operations, undo, redo and pure exports", () => {
    let state = Ink.createState()
    assert.deepEqual(plain(state), {ops: [], undone: []})
    for (let i = 0; i < 128; i++) {
        const next = Ink.addOperation(state, {kind: "arrow", color: "#e73e3a", width: 4, x: i, y: i, x2: i + 10, y2: i + 5})
        assert.ok(next, "op " + i)
        state = next
    }
    assert.equal(state.ops.length, 128)
    assert.equal(Ink.addOperation(state, {kind: "arrow", x: 1, y: 1, x2: 9, y2: 9}), null)
    state = Ink.undo(state)
    assert.equal(state.ops.length, 127)
    assert.equal(state.undone.length, 1)
    const branched = Ink.addOperation(state, {kind: "pen", points: [[3, 3]]})
    assert.equal(branched.ops.length, 128)
    assert.equal(branched.undone.length, 0)
    assert.equal(branched.ops[127].kind, "pen")
    // A new operation clears the redo branch, so redo has nothing to restore.
    const afterRedo = Ink.redo(branched)
    assert.equal(afterRedo.ops.length, 128)
    assert.equal(afterRedo.undone.length, 0)
    assert.equal(afterRedo.ops[127].kind, "pen")
    state = afterRedo
    const empty = Ink.createState()
    assert.equal(Ink.undo(empty), empty)
    assert.equal(Ink.redo(empty), empty)
    // Redo stack unwinds in order.
    let s = Ink.createState()
    s = Ink.addOperation(s, {kind: "pen", points: [[1, 1], [2, 2]], color: "#ffffff", width: 3})
    s = Ink.addOperation(s, {kind: "redact", x: 10, y: 10, x2: 20, y2: 20})
    s = Ink.undo(s)
    s = Ink.undo(s)
    assert.equal(s.ops.length, 0)
    assert.equal(s.undone.length, 2)
    s = Ink.redo(s)
    assert.equal(s.ops[0].kind, "pen")
    assert.deepEqual(plain(s.ops[0].points), [[1, 1], [2, 2]])
    s = Ink.redo(s)
    assert.equal(s.ops[1].kind, "redact")
    // Export is a deep, plain, JSON-safe copy detached from the history.
    const exported = Ink.exportOperations(s)
    assert.equal(JSON.stringify(plain(exported)), JSON.stringify(exported))
    assert.equal(Object.values(exported[0]).some(v => typeof v === "function"), false)
    assert.ok(Array.isArray(exported[0].points))
    exported[0].points[0][0] = 999
    exported.push({kind: "arrow"})
    assert.deepEqual(plain(s.ops[0].points[0]), [1, 1])
    assert.equal(Ink.exportOperations(s).length, 2)
    assert.equal(JSON.stringify(Ink.exportOperations(s)), JSON.stringify(Ink.exportOperations(s)))
    assert.equal(Ink.exportOperations(null).length, 0)
    assert.equal(Ink.exportOperations({ops: [{kind: "blur"}]}).length, 0)
})

test("Crop only limits the output: the last crop wins and coordinates stay original", () => {
    let state = Ink.createState()
    state = Ink.addOperation(state, Ink.normalizeOperation({kind: "crop", x: 100, y: 100, x2: 900, y2: 700}, W, H))
    state = Ink.addOperation(state, Ink.normalizeOperation({kind: "pen", color: "#ffffff", width: 3, points: [[50, 60], [1500, 900]]}, W, H))
    assert.deepEqual(plain(Ink.activeCrop(state.ops)), {x: 100, y: 100, x2: 900, y2: 700})
    assert.deepEqual(plain(Ink.outputSize(state.ops, W, H)), {x: 100, y: 100, width: 801, height: 601})
    state = Ink.addOperation(state, Ink.normalizeOperation({kind: "crop", x: 1700, y: 900, x2: 250, y2: 200}, W, H))
    assert.deepEqual(plain(Ink.activeCrop(state.ops)), {x: 250, y: 200, x2: 1700, y2: 900})
    assert.deepEqual(plain(Ink.outputSize(state.ops, W, H)), {x: 250, y: 200, width: 1451, height: 701})
    // Drawing after the crop is still recorded in original PNG pixels.
    state = Ink.addOperation(state, {kind: "box", color: "#31b353", width: 6, x: 20, y: 30, x2: 60, y2: 70})
    const box = state.ops[3]
    assert.equal(box.kind, "box")
    assert.deepEqual([box.x, box.y, box.x2, box.y2], [20, 30, 60, 70])
    assert.deepEqual(plain(Ink.activeCrop(state.ops)), {x: 250, y: 200, x2: 1700, y2: 900})
    // Undoing the box and the second crop brings the first crop back.
    state = Ink.undo(state)
    state = Ink.undo(state)
    assert.deepEqual(plain(Ink.outputSize(state.ops, W, H)), {x: 100, y: 100, width: 801, height: 601})
    state = Ink.undo(state)
    state = Ink.undo(state)
    assert.equal(Ink.activeCrop(state.ops), null)
    assert.deepEqual(plain(Ink.outputSize(state.ops, W, H)), {x: 0, y: 0, width: 1920, height: 1080})
    // A single-pixel crop still yields one output pixel.
    assert.deepEqual(plain(Ink.outputSize([{kind: "crop", x: 7, y: 8, x2: 7, y2: 8}], W, H)), {x: 7, y: 8, width: 1, height: 1})
    assert.equal(Ink.activeCrop([]), null)
})

test("Display transform preserves aspect ratio and picks original pixels", () => {
    const cases = [[1920, 1080], [3840, 2160], [1080, 2400], [100, 100], [1366, 768]]
    for (const [iw, ih] of cases) {
        for (const [aw, ah] of [[778, 440], [3000, 1600], [500, 900], [800, 600]]) {
            const view = Ink.fitTransform(aw, ah, iw, ih)
            assert.ok(Math.abs(view.w / view.h - iw / ih) < 1e-9, iw + "x" + ih)
            assert.ok(view.w <= aw + 1e-9 && view.h <= ah + 1e-9)
            assert.ok(Math.abs(view.w - aw) < 1e-6 || Math.abs(view.h - ah) < 1e-6)
            assert.ok(Math.abs(view.x + view.w / 2 - aw / 2) < 1e-9)
            assert.ok(Math.abs(view.y + view.h / 2 - ah / 2) < 1e-9)
            // Every original pixel centre maps back to itself, including the edges
            // (toPixel receives coordinates local to the fitted image rect, like MouseArea.x).
            for (const [px, py] of [[0, 0], [iw - 1, 0], [0, ih - 1], [iw - 1, ih - 1], [iw >> 1, ih >> 1]]) {
                const lx = (px + 0.5) * view.scale
                const ly = (py + 0.5) * view.scale
                assert.deepEqual(plain(Ink.toPixel(lx, ly, view)), {x: px, y: py})
            }
        }
    }
    const view = Ink.fitTransform(800, 600, 1920, 1080)
    assert.equal(view.scale, 800 / 1920)
    assert.equal(view.x, 0)
    assert.equal(view.y, 75)
    assert.equal(view.w, 800)
    assert.equal(view.h, 450)
    // Outside the image clamps to the nearest edge pixel, never out of range.
    assert.deepEqual(plain(Ink.toPixel(-500, -500, view)), {x: 0, y: 0})
    assert.deepEqual(plain(Ink.toPixel(99999, 99999, view)), {x: 1919, y: 1079})
    assert.deepEqual(plain(Ink.toPixel(-0.01, 0, view)), {x: 0, y: 0})
    // Integer pixel boundaries pick the pixel to the right/below the boundary.
    assert.deepEqual(plain(Ink.toPixel(view.scale, 0, view)), {x: 1, y: 0})
    const zero = Ink.fitTransform(0, 600, 1920, 1080)
    assert.equal(zero.w, 0)
    assert.deepEqual(plain(Ink.toPixel(10, 10, zero)), {x: 0, y: 0})
    assert.equal(Ink.fitTransform(800, 600, 0, 0).w, 0)
})

test("Stroke tip, text size and marker formulas match the backend brief", () => {
    // Text: bold (12 + 4*width) px sans-serif; baseline = y + round(0.8*fontPx).
    assert.deepEqual(plain(Ink.textAnchor({x: 10, y: 20, width: 4})), {x: 10, y: 42, size: 28})
    assert.deepEqual(plain(Ink.textAnchor({x: 0, y: 0, width: 1})), {x: 0, y: 13, size: 16})
    assert.deepEqual(plain(Ink.textAnchor({x: 1919, y: 1000, width: 32})), {x: 1919, y: 1112, size: 140})
    assert.deepEqual(plain(Ink.textBox("abc", 4)), {width: Math.round(3 * 28 * 0.6), height: 35})
    // Markers: radius, ring, font size and contrast ink.
    assert.deepEqual([1, 2, 3, 4, 5, 8, 16, 32].map(Ink.markerRadius), [12, 13, 16, 18, 21, 28, 48, 88])
    assert.deepEqual([4, 8, 16, 32].map(Ink.markerRing), [2, 3, 6, 11])
    assert.equal(Ink.markerFontPx(4, "1"), 21)
    assert.equal(Ink.markerFontPx(4, "12"), 17)
    assert.equal(Ink.markerFontPx(4, "123"), 13)
    assert.equal(Ink.markerFontPx(4, "1234"), 11)
    assert.equal(Ink.markerFontPx(1, "1"), 14)
    assert.equal(Ink.markerFontPx(32, "8"), 101)
    assert.equal(Ink.contrastInk("#000000"), "#ffffff")
    assert.equal(Ink.contrastInk("#ffffff"), "#111111")
    assert.equal(Ink.contrastInk("#ffbe19"), "#111111")
    assert.equal(Ink.contrastInk("#e73e3a"), "#ffffff")
    assert.equal(Ink.contrastInk("#31b353"), "#111111")
    assert.equal(Ink.contrastInk("#2f7ff0"), "#ffffff")
    // Arrow: head = min(3*width+6, distance), half-width = head/2, tip at pixel centre.
    const flat = Ink.arrowGeometry({kind: "arrow", width: 4, x: 10, y: 10, x2: 110, y2: 10})
    assert.equal(flat.head, 18)
    assert.equal(flat.halfWidth, 9)
    assert.deepEqual([flat.tipX, flat.tipY], [110.5, 10.5])
    assert.deepEqual([flat.baseX, flat.baseY], [92.5, 10.5])
    assert.deepEqual([flat.leftX, flat.leftY, flat.rightX, flat.rightY], [92.5, 19.5, 92.5, 1.5])
    assert.equal(flat.shaft, true)
    const diagonal = Ink.arrowGeometry({kind: "arrow", width: 7, x: 10, y: 20, x2: 310, y2: 420})
    assert.equal(diagonal.head, 27)
    const tipToLeft = Math.hypot(diagonal.leftX - diagonal.tipX, diagonal.leftY - diagonal.tipY)
    const tipToRight = Math.hypot(diagonal.rightX - diagonal.tipX, diagonal.rightY - diagonal.tipY)
    assert.ok(Math.abs(tipToLeft - tipToRight) < 1e-9)
    assert.ok(Math.abs(tipToLeft - Math.hypot(27, 13.5)) < 1e-9)
    // Left/right corners sit on the perpendicular through the base midpoint.
    assert.ok(Math.abs((diagonal.leftX + diagonal.rightX) / 2 - diagonal.baseX) < 1e-9)
    assert.ok(Math.abs((diagonal.leftY + diagonal.rightY) / 2 - diagonal.baseY) < 1e-9)
    assert.ok(Math.abs((diagonal.leftX - diagonal.rightX) * (diagonal.tipX - diagonal.baseX) +
        (diagonal.leftY - diagonal.rightY) * (diagonal.tipY - diagonal.baseY)) < 1e-6)
    const short = Ink.arrowGeometry({kind: "arrow", width: 4, x: 0, y: 0, x2: 2, y2: 0})
    assert.equal(short.head, 2)
    assert.equal(short.shaft, false)
    assert.deepEqual([short.baseX, short.baseY], [0.5, 0.5])
    assert.equal(Ink.arrowGeometry({kind: "arrow", width: 4, x: 5, y: 5, x2: 5, y2: 5}), null)
    for (const w of [1, 2, 4, 9, 32]) {
        const g = Ink.arrowGeometry({kind: "arrow", width: w, x: 0, y: 0, x2: 1700, y2: 700})
        assert.equal(g.head, Math.min(3 * w + 6, Math.hypot(1700, 700)))
    }
    // Box and oval centre lines sit on pixel centres.
    assert.deepEqual(plain(Ink.rectGeometry({x: 300, y: 40, x2: 100, y2: 20})), {x1: 100.5, y1: 20.5, x2: 300.5, y2: 40.5})
    assert.deepEqual(plain(Ink.ovalGeometry({x: 100, y: 20, x2: 300, y2: 40})), {cx: 200.5, cy: 30.5, rx: 100, ry: 10})
})

test("Canvas painter uses the same geometry as the backend (pen, arrow, box, oval)", () => {
    const pen = {kind: "pen", color: "#e73e3a", width: 6, x: 10, y: 20, x2: 50, y2: 40,
        points: [[10, 20], [30, 25], [50, 40]]}
    let ctx = mockContext()
    Ink.drawOperation(ctx, pen)
    assert.equal(only(ctx, "save").length, 1)
    assert.equal(only(ctx, "restore").length, 1)
    assert.deepEqual(ctx.calls.filter(c => ["beginPath", "moveTo", "lineTo", "stroke"].includes(c[0])), [
        ["beginPath"], ["moveTo", 10.5, 20.5], ["lineTo", 30.5, 25.5], ["lineTo", 50.5, 40.5],
        ["stroke", "#e73e3a", 6]
    ])
    assert.equal(only(ctx, "fill").length, 0)
    // A single pen point is a filled round dot of radius width/2 at the pixel centre.
    ctx = mockContext()
    Ink.drawOperation(ctx, {kind: "pen", color: "#ffffff", width: 9, points: [[7, 8]]})
    assert.deepEqual(only(ctx, "arc")[0].slice(1, 5), [7.5, 8.5, 4.5, 0])
    assert.equal(only(ctx, "fill").length, 1)
    assert.equal(only(ctx, "stroke").length, 0)
    // Arrow: shaft to base centre with round cap, then filled triangle tip/left/right.
    ctx = mockContext()
    Ink.drawOperation(ctx, {kind: "arrow", color: "#2f7ff0", width: 4, x: 10, y: 10, x2: 110, y2: 10})
    assert.deepEqual(ctx.calls.filter(c => ["moveTo", "lineTo", "closePath", "stroke", "fill"].includes(c[0])), [
        ["moveTo", 10.5, 10.5], ["lineTo", 92.5, 10.5], ["stroke", "#2f7ff0", 4],
        ["moveTo", 110.5, 10.5], ["lineTo", 92.5, 19.5], ["lineTo", 92.5, 1.5], ["closePath"], ["fill", "#2f7ff0"]
    ])
    // Box: square centre-line rectangle, miter joins, width in original pixels.
    ctx = mockContext()
    Ink.drawOperation(ctx, {kind: "box", color: "#ffbe19", width: 8, x: 300, y: 40, x2: 100, y2: 20})
    assert.deepEqual(ctx.calls.filter(c => c[0] === "strokeRect"), [["strokeRect", 100.5, 20.5, 200, 20, "#ffbe19", 8, "miter"]])
    ctx = mockContext()
    Ink.drawOperation(ctx, {kind: "oval", color: "#31b353", width: 5, x: 100, y: 20, x2: 300, y2: 60})
    assert.deepEqual(ctx.calls.filter(c => ["translate", "scale", "arc", "stroke"].includes(c[0])), [
        ["translate", 200.5, 40.5], ["scale", 100, 20], ["arc", 0, 0, 1, 0, Math.PI * 2],
        ["stroke", "#31b353", 5]
    ])
    // Oval on a single row/column degrades to a round-capped line; a dot fills.
    ctx = mockContext()
    Ink.drawOperation(ctx, {kind: "oval", color: "#ffffff", width: 3, x: 50, y: 80, x2: 50, y2: 120})
    assert.deepEqual(ctx.calls.filter(c => ["moveTo", "lineTo", "stroke"].includes(c[0])), [
        ["moveTo", 50.5, 80.5], ["lineTo", 50.5, 120.5], ["stroke", "#ffffff", 3]
    ])
    ctx = mockContext()
    Ink.drawOperation(ctx, {kind: "oval", color: "#ffffff", width: 3, x: 50, y: 80, x2: 50, y2: 80})
    assert.equal(only(ctx, "fill").length, 1)
})

test("Canvas painter: opaque redact, numbered marker, text and crop no-op", () => {
    let ctx = mockContext()
    Ink.drawOperation(ctx, {kind: "redact", color: "#ff0000", width: 1, x: 300, y: 400, x2: 100, y2: 150})
    // Full pixels 100..300 x 150..400 inclusive, always opaque black.
    assert.deepEqual(only(ctx, "fillRect"), [["fillRect", 100, 150, 201, 251, "#000000"]])
    // Numbered marker: fill circle, contrast ring, centred number with formula font.
    ctx = mockContext()
    Ink.drawOperation(ctx, {kind: "point", color: "#ffbe19", width: 4, x: 400, y: 300, x2: 400, y2: 300, text: "12"})
    const arcs = only(ctx, "arc")
    assert.deepEqual(arcs[0].slice(1, 5), [400.5, 300.5, 18, 0])
    assert.deepEqual(arcs[1].slice(1, 5), [400.5, 300.5, 17, 0])
    assert.deepEqual(only(ctx, "fill")[0], ["fill", "#ffbe19"])
    assert.deepEqual(only(ctx, "stroke")[0], ["stroke", "#111111", 2])
    assert.deepEqual(only(ctx, "fillText")[0], ["fillText", "12", 400.5, 300.5 + 17 * 0.36, "bold 17px sans-serif", "#111111", "center", "alphabetic"])
    ctx = mockContext()
    Ink.drawOperation(ctx, {kind: "point", color: "#e73e3a", width: 8, x: 10, y: 10, x2: 10, y2: 10, text: "1"}, "Noto Sans")
    assert.equal(only(ctx, "arc")[0][3], 28)
    assert.deepEqual(only(ctx, "stroke")[0], ["stroke", "#ffffff", 3])
    assert.deepEqual(only(ctx, "fillText")[0], ["fillText", "1", 10.5, 10.5 + 32 * 0.36, "bold 32px Noto Sans", "#ffffff", "center", "alphabetic"])
    // Text: bold (12+4w) px, left aligned on the baseline y + round(0.8*fontPx).
    ctx = mockContext()
    Ink.drawOperation(ctx, {kind: "text", color: "#2f7ff0", width: 4, x: 120, y: 80, text: "  Nota\nfinal  "})
    assert.deepEqual(only(ctx, "fillText"), [["fillText", "Nota final", 120, 80 + 22, "bold 28px sans-serif", "#2f7ff0", "left", "alphabetic"]])
    ctx = mockContext()
    Ink.drawOperation(ctx, {kind: "text", color: "#ffffff", width: 4, x: 0, y: 0, text: "   "})
    assert.equal(ctx.calls.some(c => c[0] === "fillText" || c[0] === "stroke"), false)
    // Crop paints nothing on the image itself.
    ctx = mockContext()
    Ink.drawOperation(ctx, {kind: "crop", color: "#000000", width: 1, x: 0, y: 0, x2: 10, y2: 10})
    assert.deepEqual(ctx.calls, [["save"], ["restore"]])
    // Unknown kinds never touch the context.
    ctx = mockContext()
    Ink.drawOperation(ctx, {kind: "blur"})
    Ink.drawOperation(ctx, null)
    assert.deepEqual(ctx.calls, [])
    // Every operation leaves save/restore balanced.
    for (const op of [
        {kind: "pen", color: "#e73e3a", width: 4, points: [[1, 2], [3, 4]]},
        {kind: "arrow", color: "#e73e3a", width: 4, x: 1, y: 2, x2: 30, y2: 40},
        {kind: "box", color: "#e73e3a", width: 4, x: 1, y: 2, x2: 30, y2: 40},
        {kind: "oval", color: "#e73e3a", width: 4, x: 1, y: 2, x2: 30, y2: 40},
        {kind: "redact", color: "#000000", width: 1, x: 1, y: 2, x2: 30, y2: 40},
        {kind: "point", color: "#e73e3a", width: 4, x: 1, y: 2, x2: 1, y2: 2, text: "1"},
        {kind: "text", color: "#e73e3a", width: 4, x: 1, y: 2, text: "oi"}
    ]) {
        const probe = mockContext()
        Ink.drawOperation(probe, op)
        assert.equal(only(probe, "save").length, only(probe, "restore").length, op.kind)
        assert.ok(only(probe, "save").length >= 1, op.kind)
    }
})

test("Bounds cover what each operation paints", () => {
    assert.deepEqual(plain(Ink.bounds({kind: "box", color: "#ffffff", width: 4, x: 300, y: 40, x2: 100, y2: 20})),
        {x: 98, y: 18, x2: 302, y2: 42})
    assert.deepEqual(plain(Ink.bounds({kind: "redact", x: 100, y: 20, x2: 300, y2: 40})),
        {x: 100, y: 20, x2: 300, y2: 40})
    assert.deepEqual(plain(Ink.bounds({kind: "crop", x: 100, y: 20, x2: 300, y2: 40})),
        {x: 100, y: 20, x2: 300, y2: 40})
    assert.deepEqual(plain(Ink.bounds({kind: "pen", color: "#ffffff", width: 2, points: [[10, 20], [30, 5]]})),
        {x: 9, y: 4, x2: 31, y2: 21})
    assert.deepEqual(plain(Ink.bounds({kind: "point", color: "#ffffff", width: 4, x: 100, y: 100, x2: 100, y2: 100, text: "1"})),
        {x: 82, y: 82, x2: 118, y2: 118})
    assert.deepEqual(plain(Ink.bounds({kind: "text", color: "#ffffff", width: 4, x: 10, y: 20, text: "abc"})),
        {x: 10, y: 20, x2: 10 + Ink.textWidth("abc", 4) - 1, y2: 20 + 35 - 1})
    const arrow = Ink.bounds({kind: "arrow", color: "#ffffff", width: 4, x: 10, y: 10, x2: 110, y2: 10})
    assert.ok(arrow.x <= 10 && arrow.x2 >= 110 && arrow.y <= 1 && arrow.y2 >= 19)
    assert.equal(Ink.bounds(null), null)
})

test("A full session exports exactly the payload agreed with the Python backend", () => {
    let state = Ink.createState()
    const drafts = [
        {kind: "pen", color: "#e73e3a", width: 4, points: [[10, 10], [20, 15], [30, 40]]},
        {kind: "arrow", color: "#2f7ff0", width: 6, x: 400, y: 300, x2: 150, y2: 100},
        {kind: "box", color: "#ffbe19", width: 3, x: 700, y: 500, x2: 300, y2: 200},
        {kind: "oval", color: "#31b353", width: 5, x: 1200, y: 150, x2: 900, y2: 450},
        {kind: "redact", color: "#e73e3a", width: 9, x: 1500, y: 600, x2: 1700, y2: 800},
        {kind: "point", color: "#a14ebc", width: 4, x: 640, y: 360, text: "1"},
        {kind: "text", color: "#ffffff", width: 4, x: 100, y: 900, text: "  Nota final  "},
        {kind: "crop", color: "#ffffff", width: 4, x: 1800, y: 1000, x2: 50, y2: 60}
    ]
    for (const raw of drafts) {
        const op = Ink.finishDraft(raw, W, H)
        assert.ok(op, raw.kind)
        state = Ink.addOperation(state, op)
        assert.ok(state, raw.kind)
    }
    const payload = plain(Ink.exportOperations(state))
    assert.deepEqual(payload.map(op => op.kind), ["pen", "arrow", "box", "oval", "redact", "point", "text", "crop"])
    for (const op of payload) {
        for (const key of ["x", "y", "x2", "y2"]) {
            const limit = key.charAt(0) === "x" ? W : H
            assert.ok(Number.isInteger(op[key]) && op[key] >= 0 && op[key] <= limit - 1, op.kind + "." + key)
        }
        assert.match(op.color, /^#[0-9a-f]{6}$/)
        assert.ok(Number.isInteger(op.width) && op.width >= 1 && op.width <= 32)
    }
    assert.deepEqual(Object.keys(payload[0]), ["kind", "color", "width", "x", "y", "x2", "y2", "points"])
    for (const index of [1, 2, 3, 4, 7])
        assert.deepEqual(Object.keys(payload[index]), ["kind", "color", "width", "x", "y", "x2", "y2"])
    for (const index of [5, 6])
        assert.deepEqual(Object.keys(payload[index]), ["kind", "color", "width", "x", "y", "x2", "y2", "text"])
    assert.equal("points" in payload[1] || "text" in payload[1], false)
    assert.equal("points" in payload[5] || "points" in payload[6], false)
    assert.deepEqual(payload[1], {kind: "arrow", color: "#2f7ff0", width: 6, x: 400, y: 300, x2: 150, y2: 100})
    assert.deepEqual(payload[2], {kind: "box", color: "#ffbe19", width: 3, x: 300, y: 200, x2: 700, y2: 500})
    assert.deepEqual(payload[3], {kind: "oval", color: "#31b353", width: 5, x: 900, y: 150, x2: 1200, y2: 450})
    assert.deepEqual(payload[4], {kind: "redact", color: "#000000", width: 1, x: 1500, y: 600, x2: 1700, y2: 800})
    assert.deepEqual(payload[5], {kind: "point", color: "#a14ebc", width: 4, x: 640, y: 360, x2: 640, y2: 360, text: "1"})
    assert.equal(payload[6].text, "Nota final")
    assert.deepEqual(payload[7], {kind: "crop", color: "#000000", width: 1, x: 50, y: 60, x2: 1800, y2: 1000})
    // The JSON sent over the signal survives a round trip unchanged.
    const wire = JSON.stringify(Ink.exportOperations(state))
    assert.deepEqual(JSON.parse(wire), payload)
    // Output is limited by the last crop only; operation coordinates stay original.
    assert.deepEqual(plain(Ink.outputSize(payload, W, H)), {x: 50, y: 60, width: 1751, height: 941})
})

test("inline annotation keeps UTF-16 cursor and suffix on sanitization and paste", () => {
    const input = "a👋\n\u202eZ"
    const edit = Ink.editText(input, input.length - 1)
    assert.equal(edit.text, "a👋 Z")
    assert.equal(edit.cursor, 4)
    assert.equal(edit.truncated, false)
    const pasted = "x".repeat(161) + "👋bc"
    const limited = Ink.editText(pasted, 161)
    assert.equal(limited.text, "x".repeat(157) + "👋bc")
    assert.equal(limited.cursor, 157)
    assert.equal(limited.truncated, true)
    assert.equal(Ink.limitText("a\uD800b"), "ab")
})
