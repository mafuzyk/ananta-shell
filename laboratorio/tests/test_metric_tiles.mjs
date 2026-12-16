// Run with: env -i HOME=/nonexistent PATH=/usr/bin:/bin LC_ALL=C.UTF-8 MAFU_NESTED=1 \
//   node --jitless --max-old-space-size=48 --test tests/test_metric_tiles.mjs
// Pure JS and static checks only: no display, hardware, session, IPC or network.
import test from "node:test"
import assert from "node:assert/strict"
import {readFileSync} from "node:fs"
import {runInNewContext} from "node:vm"

const read = path => readFileSync(new URL(path, import.meta.url), "utf8")
const jsSource = read("../MetricTiles.js")
const qmlSource = read("../MetricTile.qml")
const translations = {}
runInNewContext(read("../Translations.js"), translations, {filename: "Translations.js"})
const catalog = runInNewContext("en", translations)
const R = {}
runInNewContext(jsSource, R, {filename: "MetricTiles.js"})
const stripJs = source => source.replace(/\/\*[\s\S]*?\*\//g, "").replace(/\/\/[^\n]*/g, "")
const stripQml = source => source.replace(/\/\/[^\n]*/g, "")

// Static copy of /tmp/ananta-aw-kNaE0OJt/glyphs.txt (bundled symbol font).
const GLYPHS = new Set(["accessibility","accessibility_new","add","add_photo_alternate","air","animation","antigravity","apps","arrow_back","arrow_downward","arrow_forward","arrow_upward","auto_awesome","battery_full","bluetooth","blur_on","bolt","border_outer","brightness_4","brightness_6","build","calculate","calendar_month","capture","cards","chat","chat_bubble","check","check_box","check_box_outline_blank","check_circle","chevron_left","chevron_right","circle","clear","close","cloud","code","colors","content_copy","content_paste","crop","dark_mode","dashboard","dashboard_customize","delete","delete_outline","deployed_code","description","desktop_windows","developer_board","devices","dock","dock_to_bottom","done_all","download","drag_indicator","edit","edit_note","equal","equalizer","error","error_outline","expand_less","expand_more","explore","exposure","favorite","files","filter_none","fit_screen","folder","folder_open","format_paint","fullscreen","function","games","graphic_eq","grid_on","grid_view","groups","headphones","headset","height","history","home","hourglass_top","image","import_export","info","input","key","keyboard","keyboard_arrow_up","keyboard_return","label","landscape","language","laptop_mac","left_panel_close","lens","light","light_mode","lightbulb","link","list","list_alt","lock","login","logout","looks","memory","menu","mic","mic_off","monitor","more_vert","mouse","mouse_lock_off","music_note","music_off","my_location","nightlight","notes","notifications","notifications_active","notifications_none","notifications_off","opacity","open_in_full","open_in_new","open_with","overview","palette","partly_cloudy_day","pause","person","photo","photo_camera","photo_library","play_arrow","portrait","power_settings_new","public","public_off","query_stats","radio_button_unchecked","rainy","recycling","refresh","remove","remove_circle","restart_alt","restore","rotate_right","rounded_corner","save","schedule","screenshot_monitor","screenshot_region","search","search_off","settings","settings_ethernet","shift","shuffle","skip_next","skip_previous","space_dashboard","speed","sports_esports","square","stack","star","start","step","storage","style","sunny","swap_vert","switch","sync","task_alt","terminal","text_fields","thermostat","timer","title","today","traffic","tune","undo","unfold_less","unfold_more","upload","view_agenda","view_carousel","view_compact","view_module","view_sidebar","visibility","visibility_off","volume_down","volume_off","volume_up","wallpaper","water_drop","web_asset","widgets","wifi","window","workspaces"])

const clone = value => JSON.parse(JSON.stringify(value))

function makeStats(overrides = {}) {
    return Object.assign({
        ready: true, cpu: 37.6, memory: 41.2, disk: 63.4, temperature: 52.4,
        memoryUsed: 6.24, memoryTotal: 15.6, diskUsed: 220.4, diskTotal: 350,
        down: 13002342, up: 348160, uptime: 274320, cpuName: "Private CPU model",
        history: [
            {cpu: -1, memory: 40.2, down: -1, up: -1},
            {cpu: 20, memory: 41.0, down: 400000, up: 1000},
            {cpu: 50, memory: 42.0, down: 13002342, up: 348160}
        ]
    }, overrides)
}

function makeEnergy(overrides = {}) {
    return Object.assign({
        desktop: true, primary: {id: "BAT0", percent: 72}, percent: 72, charging: false,
        modeLabel: "Descarregando · 2 h 0 min restantes"
    }, overrides)
}

function makeWeek() {
    return [
        {day: "2026-12-09", seconds: 0, fraction: 0, isToday: false},
        {day: "2026-12-10", seconds: 1800, fraction: 0.3, isToday: false},
        {day: "2026-12-11", seconds: 3600, fraction: 0.6, isToday: false},
        {day: "2026-12-12", seconds: 5400, fraction: 0.9, isToday: false},
        {day: "2026-12-13", seconds: 0, fraction: 0, isToday: false},
        {day: "2026-12-14", seconds: 2400, fraction: 0.4, isToday: false},
        {day: "2026-12-15", seconds: 6000, fraction: 1, isToday: true}
    ]
}

function makeWellbeing(overrides = {}) {
    return Object.assign({
        optedIn: true, frozen: false, paused: false, breakActive: false, todaySeconds: 6000,
        dailyLimitMinutes: 0, dailyFraction: 0, dailyLimitReached: false,
        week: makeWeek(), weekTotalSeconds: 19200,
        appUsage: [{id: "org.example.Secret", label: "Private App", seconds: 6000, limitMinutes: 0, fraction: 0, overLimit: false}]
    }, overrides)
}

const resolveText = translations.translate

// ---------------------------------------------------------------------------

test("module stays pure Qt 6 QML JavaScript without spread or side channels", () => {
    const code = stripJs(jsSource)
    assert.equal(/^\s*\.pragma\b/m.test(code), false)
    assert.equal(/^\s*(?:export|import)\b/m.test(code), false)
    assert.equal(code.includes("..."), false, "no spread or ellipsis in MetricTiles.js")
    for (const banned of [/\bQt\./, /\bI18n\./, /\bDate\b/, /\bMath\.random\b/, /\bsetTimeout\b/, /\bsetInterval\b/,
        /\bTimer\b/, /\bProcess\b/, /\bXMLHttpRequest\b/, /\bfetch\b/, /\brequire\b/, /\bprocess\b/,
        /\breadFile\b/, /\bwriteFile\b/, /\bimport\b/, /\bexport\b/]) {
        assert.equal(banned.test(code), false, "MetricTiles.js must not contain " + banned)
    }
    for (const name of ["present", "layout", "numberText", "rateText", "uptimeText", "wellbeingText"]) {
        assert.equal(typeof R[name], "function", "missing " + name)
    }
    assert.deepEqual(Array.from(R.METRICS), ["cpu", "ram", "temp", "disk", "battery", "uptime", "wellbeing", "network"])
    assert.deepEqual(Array.from(R.STYLES), ["graph", "ring", "minimal"])
    assert.deepEqual(clone(R.RANGE), {minWidth: 130, minHeight: 90, maxWidth: 400, maxHeight: 240})
    assert.deepEqual(clone(R.DEFAULT_SIZE), {width: 230, height: 145})
})

test("QML declares the agreed API, paints only its own skin and has no timers or processes", () => {
    assert.ok(qmlSource.startsWith("pragma ComponentBehavior: Bound\n"))
    const imports = [...qmlSource.matchAll(/^import\s+(.+)$/gm)].map(m => m[1].trim())
    assert.deepEqual(imports, ["QtQuick", "\"MetricTiles.js\" as MetricTiles"])
    assert.equal(/\bItem\s*\{\s*\n\s*id:\s*tile\b/.test(qmlSource), true, "root must be an Item")
    for (const line of [
        "required property var wall",
        "required property string metric",
        "property string style: \"graph\"",
        "signal activated()"
    ]) assert.ok(qmlSource.includes(line), "missing declaration: " + line)
    assert.equal(stripQml(qmlSource).includes("..."), false, "no spread or ellipsis in MetricTile.qml")
    for (const banned of [/\bTimer\b/, /\bProcess\b/, /\bFileView\b/, /\bFolderListModel\b/, /\bXMLHttpRequest\b/,
        /\bWebSocket\b/, /\bQuickshell\b/, /\bMediaPlayer\b/, /\bShaderEffect\b/, /\bMultiEffect\b/,
        /\bDropShadow\b/, /\bFastBlur\b/, /\bLoader\b/, /\bConnections\b/]) {
        assert.equal(banned.test(stripQml(qmlSource)), false, "MetricTile.qml must not contain " + banned)
    }
    // Only wall theme/skin colors; the Tile wrapper has no background, so the
    // root paints a rounded card with the wall skin roles (surface/alternate/warm).
    assert.ok(qmlSource.includes("color: tile.cardColor"))
    assert.ok(qmlSource.includes("[wall.surface, wall.alternate, wall.warm][toneIndex]"))
    assert.ok(qmlSource.includes("radius: Math.min(30, tile.theme.curve)"))
    assert.ok(qmlSource.includes("theme.accent"))
    assert.ok(qmlSource.includes("theme.secondary"))
    assert.ok(qmlSource.includes("theme.tertiary"))
    assert.ok(qmlSource.includes("wall.varied"))
})

test("QML reads services only as data and never triggers or reconfigures them", () => {
    // Readings go through MetricTiles.present(...); QML itself only reads
    // stats.ready / stats.uptime for the uptime boot date and never calls or
    // assigns subsystem members.
    const qmlCode = stripQml(qmlSource)
    assert.equal(/(^|[^.\w])(stats|energy|wellbeing)\s*\.\s*[A-Za-z_]\w*\s*\(/.test(qmlCode), false,
        "MetricTile.qml must not call subsystem methods")
    assert.equal(/(^|[^.\w])(stats|energy|wellbeing)\s*\.\s*[A-Za-z_]\w*\s*=[^=]/.test(qmlCode), false,
        "MetricTile.qml must not assign subsystem members")
    assert.equal(/\bwall\.(stats|theme|surface|inset|alternate|warm|varied|textColor|now|host)\s*=[^=]/.test(qmlCode), false)
    assert.equal(/\b(wall|tile|stats|energy|wellbeing)\s*\.\s*[A-Za-z_]\w*\s*=[^=]/.test(qmlCode), false,
        "MetricTile.qml must not write to wall or service state")
    for (const banned of [/\bstart\s*\(/, /\bstop\s*\(/, /\bingest\s*\(/, /\bselectProfile\s*\(/,
        /\bevaluateAlerts\s*\(/, /\btouch\s*\(/, /\bstep\s*\(/, /\bsnooze\w*\s*\(/, /\bskip\w*\s*\(/,
        /\b(resetData|requestReset|confirmReset|cancelReset)\s*\(/, /\bpauseReminders\s*\(/, /\bresumeReminders\s*\(/,
        /\bresume\w*\s*\(/, /\btestTick\s*\(/, /\btestLoad\s*\(/, /\bpersist\w*\s*\(/,
        /\bactive\s*=[^=]/, /\bpage\s*=[^=]/]) {
        assert.equal(banned.test(qmlCode), false, "MetricTile.qml must not call " + banned)
    }
    // The pure module only reads fields from stats, energy and wellbeing.
    assert.equal(/\b(stats|energy|wellbeing)\s*\.\s*\w+\s*=[^=]/.test(jsSource), false)
    assert.ok(qmlSource.includes("MetricTiles.present(I18n.code, metric"))
    assert.ok(qmlSource.includes("MetricTiles.layout(width, height, style)"))
})

test("QML is keyboard and screen-reader accessible with localised copy", () => {
    for (const snippet of [
        "activeFocusOnTab: true",
        "Accessible.role: Accessible.Button",
        "Accessible.name: accessibleName",
        "Accessible.description: accessibleDetail",
        "I18n.n(count,one,other)",
        "plural(model.samples, \"%1 amostra no histórico\", \"%1 amostras no histórico\")",
        "Accessible.focusable: true",
        "Accessible.onPressAction: tile.activated()",
        "Keys.onReturnPressed: tile.activated()",
        "Keys.onEnterPressed: tile.activated()",
        "Keys.onSpacePressed: tile.activated()",
        "Accessible.ignored: true",
        "onClicked:",
        "tile.activated()",
        "visible: tile.activeFocus",
        "cursorShape: Qt.PointingHandCursor",
        "I18n.t(key || \"\",args)",
        "I18n.code === \"en\"",
        "model.titleKey",
        "model.messageKey"
    ]) assert.ok(qmlSource.includes(snippet), "missing accessibility/localisation snippet: " + snippet)
    // Decorative glyphs are hidden from assistive tech; the tile itself carries the name.
    assert.ok(qmlSource.includes("horizontalAlignment: tile.detailBox.align === \"right\" ? Text.AlignRight : Text.AlignLeft"))
    assert.ok(qmlSource.includes("minimumPixelSize: 11"))
    // Lightweight balance check for the QML source (strings and comments stripped).
    const stripped = qmlSource
        .replace(/\/\/[^\n]*/g, "")
        .replace(/"(?:\\.|[^"\\])*"/g, "\"\"")
    const stack = []
    const pairs = {"}": "{", ")": "(", "]": "["}
    for (const char of stripped) {
        if ("{([".includes(char)) stack.push(char)
        else if (")]}".includes(char)) assert.equal(stack.pop(), pairs[char], "unbalanced " + char)
    }
    assert.equal(stack.length, 0, "unbalanced brackets in MetricTile.qml")
})

test("only bundled glyphs are used as icons", () => {
    for (const [name, glyph] of Object.entries(R.ICONS)) {
        assert.ok(GLYPHS.has(glyph), name + " uses unknown glyph " + glyph)
    }
    for (const metric of R.METRICS) {
        const stats = makeStats()
        const model = R.present("pt-BR", metric, {stats, energy: makeEnergy(), wellbeing: makeWellbeing(), since: "hoje"})
        assert.ok(GLYPHS.has(model.icon), metric + " icon not bundled: " + model.icon)
    }
    assert.ok(GLYPHS.has(R.present("pt-BR", "battery", {energy: makeEnergy({charging: true})}).icon))
    assert.equal(qmlSource.includes("model.icon"), true)
    // Literal glyph names in QML would bypass the bundled set; every glyph
    // comes from the model.
    assert.equal(/text:\s*"[a-z_]+"/.test(qmlSource), false)
})

// --- CPU, RAM, temperatures, disk, network from wall.stats -----------------

test("cpu: waiting, first delta, percentage, average and peak from real history", () => {
    let m = R.present("pt-BR", "cpu", {stats: makeStats({ready: false})})
    assert.equal(m.state, "waiting")
    assert.equal(m.value, "–")
    assert.equal(m.messageKey, "Aguardando dados")
    assert.deepEqual(clone(m.viz), {kind: "none"})
    assert.equal(m.ring, 0)

    m = R.present("pt-BR", "cpu", {stats: makeStats({cpu: -1, history: [{cpu: -1, memory: 40, down: -1, up: -1}]})})
    assert.equal(m.state, "waiting")
    assert.equal(m.value, "–")
    assert.equal(m.messageKey, "Coletando amostras")
    assert.equal(m.detailKey, "")

    m = R.present("pt-BR", "cpu", {stats: makeStats()})
    assert.equal(m.state, "ok")
    assert.equal(m.value, "38%")
    assert.equal(m.detailKey, "Média %1% · pico %2%")
    assert.deepEqual(clone(m.detailArgs), ["35", "50"])
    assert.equal(m.metric, "cpu")
    assert.equal(m.titleKey, "CPU")
    assert.equal(m.tone, 0)
    assert.equal(m.viz.kind, "spark")
    assert.ok(Math.abs(m.ring - 0.376) < 1e-9)
    // Invalid -1 samples are dropped; valid samples are normalised to 0..1.
    assert.deepEqual(Array.from(m.viz.series[0].points).map(v => Math.round(v * 100)), [20, 50])
    assert.equal(m.samples, 2)

    m = R.present("pt-BR", "cpu", {stats: makeStats({cpu: 100, history: [{cpu: 12.5, memory: 0, down: 0, up: 0}]})})
    assert.equal(m.value, "100%")
    assert.equal(m.ring, 1)
    assert.equal(m.detailKey, "Coletando amostras")
    assert.equal(m.viz.series[0].points.length, 1)
    assert.equal(m.samples, 1)

    m = R.present("pt-BR", "cpu", {stats: makeStats({cpu: 0, history: []})})
    assert.equal(m.value, "0%")
    assert.deepEqual(clone(m.viz.series), [])
    assert.equal(m.ring, 0)
})

test("ram: percent, used/total detail in both locales and missing reading", () => {
    const pt = R.present("pt-BR", "ram", {stats: makeStats()})
    assert.equal(pt.state, "ok")
    assert.equal(pt.value, "41%")
    assert.equal(pt.detailKey, "%1 de %2 GiB")
    assert.deepEqual(clone(pt.detailArgs), ["6,2", "15,6"])
    assert.equal(pt.tone, 1)
    assert.equal(pt.viz.kind, "spark")
    assert.deepEqual(Array.from(pt.viz.series[0].points).map(v => Math.round(v * 1000) / 10), [40.2, 41, 42])
    assert.equal(pt.samples, 3)

    const en = R.present("en", "ram", {stats: makeStats()})
    assert.deepEqual(clone(en.detailArgs), ["6.2", "15.6"])

    const partial = R.present("pt-BR", "ram", {stats: makeStats({memoryUsed: -1})})
    assert.equal(partial.detailKey, "Uso da memória")
    assert.deepEqual(clone(partial.detailArgs), [])

    const absent = R.present("pt-BR", "ram", {stats: makeStats({memory: -1})})
    assert.equal(absent.state, "unavailable")
    assert.equal(absent.value, "–")
    assert.equal(absent.messageKey, "Leitura indisponível")

    assert.equal(R.present("pt-BR", "ram", {}).messageKey, "Aguardando dados")
})

test("temperature: sensor status words, bounded gauge and unavailable sentinel", () => {
    const cases = [[20, "20 °C", "Normal", 0.2], [52.4, "52 °C", "Normal", 0.524],
        [64.9, "65 °C", "Normal", 0.649], [65, "65 °C", "Morna", 0.65],
        [84.9, "85 °C", "Morna", 0.849], [85, "85 °C", "Quente", 0.85],
        [120, "120 °C", "Quente", 1], [0, "0 °C", "Normal", 0]]
    for (const [value, text, word, fraction] of cases) {
        const m = R.present("pt-BR", "temp", {stats: makeStats({temperature: value})})
        assert.equal(m.state, "ok")
        assert.equal(m.value, text)
        assert.equal(m.detailKey, word)
        assert.equal(m.viz.kind, "gauge")
        assert.ok(Math.abs(m.viz.fraction - fraction) < 1e-9, "gauge for " + value)
        assert.ok(Math.abs(m.ring - fraction) < 1e-9)
        assert.equal(m.icon, "thermostat")
    }
    for (const temperature of [-1, -5, undefined, NaN, "52"]) {
        const m = R.present("pt-BR", "temp", {stats: makeStats({temperature})})
        assert.equal(m.state, "unavailable")
        assert.equal(m.value, "–")
        assert.equal(m.messageKey, "Sensor indisponível")
        assert.deepEqual(clone(m.viz), {kind: "none"})
    }
    assert.equal(R.present("pt-BR", "temp", {stats: makeStats({ready: false})}).messageKey, "Aguardando dados")
})

test("disk: prefers measured percent, derives from used/total, rejects absence", () => {
    const pt = R.present("pt-BR", "disk", {stats: makeStats()})
    assert.equal(pt.value, "63%")
    assert.equal(pt.detailKey, "%1 de %2 GiB")
    assert.deepEqual(clone(pt.detailArgs), ["220,4", "350,0"])
    assert.equal(pt.viz.kind, "gauge")
    assert.ok(Math.abs(pt.viz.fraction - 0.634) < 1e-9)

    const derived = R.present("pt-BR", "disk", {stats: makeStats({disk: -1, diskUsed: 50, diskTotal: 200})})
    assert.equal(derived.state, "ok")
    assert.equal(derived.value, "25%")
    assert.ok(Math.abs(derived.ring - 0.25) < 1e-9)

    const noParts = R.present("pt-BR", "disk", {stats: makeStats({diskUsed: -1, diskTotal: -1})})
    assert.equal(noParts.state, "ok")
    assert.equal(noParts.detailKey, "Uso do disco")
    assert.deepEqual(clone(noParts.detailArgs), [])

    const absent = R.present("pt-BR", "disk", {stats: makeStats({disk: -1, diskUsed: -1, diskTotal: -1})})
    assert.equal(absent.state, "unavailable")
    assert.equal(absent.value, "–")
    assert.equal(absent.messageKey, "Leitura indisponível")
})

test("network: rates in both locales, two real series, download share and collecting state", () => {
    const pt = R.present("pt-BR", "network", {stats: makeStats()})
    assert.equal(pt.state, "ok")
    assert.equal(pt.value, "12,4 MiB/s")
    assert.equal(pt.detailKey, "Enviando %1")
    assert.deepEqual(clone(pt.detailArgs), ["340 KiB/s"])
    assert.equal(pt.viz.kind, "spark")
    assert.deepEqual(Array.from(pt.viz.series).map(s => s.id), ["down", "up"])
    // History points with -1 are ignored; remaining samples share a scale.
    assert.equal(pt.viz.series[0].points.length, 2)
    assert.equal(pt.samples, 2)
    assert.ok(Math.abs(pt.viz.series[0].points[0] - 400000 / 13002342) < 1e-9)
    assert.ok(Math.abs(pt.viz.series[1].points[0] - 1000 / 13002342) < 1e-9)
    assert.equal(pt.viz.series[0].points[1], 1)
    assert.ok(Math.abs(pt.ring - 13002342 / (13002342 + 348160)) < 1e-9)

    const en = R.present("en", "network", {stats: makeStats({down: 1572864, up: 2048, history: []})})
    assert.equal(en.value, "1.5 MiB/s")
    assert.deepEqual(clone(en.detailArgs), ["2 KiB/s"])
    assert.deepEqual(clone(en.viz.series), [])

    const idle = R.present("pt-BR", "network", {stats: makeStats({down: 0, up: 0, history: [{down: 0, up: 0}]})})
    assert.equal(idle.state, "ok")
    assert.equal(idle.value, "0 KiB/s")
    assert.equal(idle.ring, 0)
    assert.deepEqual(Array.from(idle.viz.series[0].points), [0])

    for (const stats of [makeStats({down: -1}), makeStats({up: -1})]) {
        const m = R.present("pt-BR", "network", {stats})
        assert.equal(m.state, "waiting")
        assert.equal(m.value, "–")
        assert.equal(m.messageKey, "Coletando amostras")
    }
    assert.equal(R.present("pt-BR", "network", {stats: makeStats({ready: false})}).messageKey, "Aguardando dados")
})

test("rate, number, uptime and wellbeing formatters are locale aware and bounded", () => {
    assert.equal(R.rateText("pt-BR", 0), "0 KiB/s")
    assert.equal(R.rateText("pt-BR", 1536), "2 KiB/s")
    assert.equal(R.rateText("pt-BR", 1048576), "1,0 MiB/s")
    assert.equal(R.rateText("en", 1048576), "1.0 MiB/s")
    assert.equal(R.rateText("pt-BR", 2.5 * 1073741824), "2,5 GiB/s")
    assert.equal(R.rateText("pt-BR", -1), "–")
    assert.equal(R.rateText("en", NaN), "–")
    assert.equal(R.numberText("pt-BR", 1234.56, 1), "1.234,6")
    assert.equal(R.numberText("en", 1234.56, 1), "1,234.6")
    assert.equal(R.numberText("pt-BR", 0, 0), "0")
    assert.equal(R.numberText("pt-BR", 99.6, 0), "100")

    assert.equal(R.uptimeText(30), "< 1 min")
    assert.equal(R.uptimeText(59.9), "< 1 min")
    assert.equal(R.uptimeText(60), "1 min")
    assert.equal(R.uptimeText(3599), "59 min")
    assert.equal(R.uptimeText(3600), "1 h")
    assert.equal(R.uptimeText(3660), "1 h 1 min")
    assert.equal(R.uptimeText(86399), "23 h 59 min")
    assert.equal(R.uptimeText(86400), "1 d")
    assert.equal(R.uptimeText(90000), "1 d 1 h")
    assert.equal(R.uptimeText(274320), "3 d 4 h")
    assert.equal(R.uptimeText(0), "–")
    assert.equal(R.uptimeText(-4), "–")

    assert.equal(R.wellbeingText(0), "0 min")
    assert.equal(R.wellbeingText(-10), "0 min")
    assert.equal(R.wellbeingText(45), "45 s")
    assert.equal(R.wellbeingText(60), "1 min")
    assert.equal(R.wellbeingText(3600), "1 h")
    assert.equal(R.wellbeingText(3660), "1 h 1 min")
    assert.equal(R.wellbeingText(8100), "2 h 15 min")
})

// --- battery, uptime, wellbeing from the other services ---------------------

test("battery: absence, desktop gating, charging icon, gauge and service status label", () => {
    let m = R.present("pt-BR", "battery", {energy: null})
    assert.equal(m.state, "unavailable")
    assert.equal(m.value, "–")
    assert.equal(m.messageKey, "Bateria indisponível")

    m = R.present("pt-BR", "battery", {energy: makeEnergy({desktop: false, primary: null, percent: -1, modeLabel: ""})})
    assert.equal(m.messageKey, "Bateria indisponível")

    m = R.present("pt-BR", "battery", {energy: makeEnergy({primary: null, percent: -1, modeLabel: ""})})
    assert.equal(m.state, "unavailable")
    assert.equal(m.messageKey, "Sem bateria")

    m = R.present("pt-BR", "battery", {energy: makeEnergy({primary: {id: "BAT0"}, percent: -1})})
    assert.equal(m.messageKey, "Bateria indisponível")

    m = R.present("pt-BR", "battery", {energy: makeEnergy()})
    assert.equal(m.state, "ok")
    assert.equal(m.value, "72%")
    assert.equal(m.detailText, "Descarregando · 2 h 0 min restantes")
    assert.equal(m.detailKey, "")
    assert.equal(m.icon, "battery_full")
    assert.equal(m.viz.kind, "gauge")
    assert.ok(Math.abs(m.viz.fraction - 0.72) < 1e-9)
    assert.ok(Math.abs(m.ring - 0.72) < 1e-9)

    m = R.present("pt-BR", "battery", {energy: makeEnergy({charging: true, percent: 100, modeLabel: "Carga completa"})})
    assert.equal(m.icon, "bolt")
    assert.equal(m.value, "100%")
    assert.equal(m.detailText, "Carga completa")
    assert.equal(m.ring, 1)

    m = R.present("pt-BR", "battery", {energy: makeEnergy({percent: 145})})
    assert.equal(m.value, "100%")
    assert.equal(m.ring, 1)
    m = R.present("pt-BR", "battery", {energy: makeEnergy({percent: 0, modeLabel: ""})})
    assert.equal(m.value, "0%")
    assert.equal(m.ring, 0)
    assert.equal(m.viz.fraction, 0)
})

test("uptime: boot time, days partition, day-cycle ring and missing readings", () => {
    const since = "seg., 15 dez · 04:12"
    let m = R.present("pt-BR", "uptime", {stats: makeStats(), since})
    assert.equal(m.state, "ok")
    assert.equal(m.value, "3 d 4 h")
    assert.equal(m.detailKey, "Desde %1")
    assert.deepEqual(clone(m.detailArgs), [since])
    assert.equal(m.viz.kind, "days")
    const bars = Array.from(m.viz.values)
    assert.equal(bars.length, R.DAY_BARS)
    assert.deepEqual(bars.map(v => Math.round(v * 100) / 100), [1, 1, 1, 0.17, 0, 0, 0])
    assert.equal(m.viz.highlight, -1)
    assert.ok(Math.abs(m.ring - (274320 % 86400) / 86400) < 1e-9)
    assert.equal(m.icon, "schedule")

    // Thirty days fold into seven columns of five days each.
    m = R.present("pt-BR", "uptime", {stats: makeStats({uptime: 30 * 86400})})
    assert.equal(m.value, "30 d")
    assert.deepEqual(Array.from(m.viz.values).map(v => Math.round(v * 100) / 100), [1, 1, 1, 1, 1, 1, 0])
    assert.equal(m.ring, 0)

    m = R.present("pt-BR", "uptime", {stats: makeStats({uptime: 7.5 * 86400})})
    assert.equal(m.value, "7 d 12 h")
    assert.deepEqual(Array.from(m.viz.values).map(v => Math.round(v * 100) / 100), [1, 1, 1, 0.75, 0, 0, 0])

    m = R.present("pt-BR", "uptime", {stats: makeStats({uptime: 43200}), since: ""})
    assert.equal(m.value, "12 h")
    assert.equal(m.detailKey, "Tempo ligado")
    assert.deepEqual(clone(m.detailArgs), [])
    assert.equal(m.ring, 0.5)

    for (const uptime of [0, -5, NaN]) {
        m = R.present("pt-BR", "uptime", {stats: makeStats({uptime})})
        assert.equal(m.state, "unavailable")
        assert.equal(m.value, "–")
        assert.equal(m.messageKey, "Leitura indisponível")
    }
    m = R.present("pt-BR", "uptime", {stats: makeStats({ready: false})})
    assert.equal(m.messageKey, "Aguardando dados")
})

test("wellbeing: opt-in gating, duration value, status precedence, week bars and limit ring", () => {
    assert.equal(R.present("pt-BR", "wellbeing", {}).messageKey, "Bem-estar indisponível")
    assert.equal(R.present("pt-BR", "wellbeing", {wellbeing: makeWellbeing({optedIn: false})}).messageKey, "Bem-estar desativado")
    let m = R.present("pt-BR", "wellbeing", {wellbeing: makeWellbeing({optedIn: false})})
    assert.equal(m.state, "unavailable")
    assert.equal(m.value, "–")
    assert.equal(m.viz.kind, "none")

    // No daily limit: week total in the detail, ring relative to the best day.
    m = R.present("pt-BR", "wellbeing", {wellbeing: makeWellbeing()})
    assert.equal(m.state, "ok")
    assert.equal(m.value, "1 h 40 min")
    assert.equal(m.detailKey, "Semana: %1")
    assert.deepEqual(clone(m.detailArgs), ["5 h 20 min"])
    assert.equal(m.viz.kind, "week")
    assert.equal(m.viz.values.length, 7)
    assert.equal(m.viz.highlight, 6)
    assert.deepEqual(Array.from(m.viz.values), [0, 0.3, 0.6, 0.9, 0, 0.4, 1])
    assert.equal(m.ring, 1)
    assert.equal(m.icon, "hourglass_top")

    // Today is not the best day: ring is today/max of the week.
    m = R.present("pt-BR", "wellbeing", {wellbeing: makeWellbeing({todaySeconds: 3000, weekTotalSeconds: 16200})})
    assert.ok(Math.abs(m.ring - 0.5) < 1e-9)
    assert.equal(m.value, "50 min")

    // Daily limit: limit text and ring against the limit, clamped to 100%.
    m = R.present("pt-BR", "wellbeing", {wellbeing: makeWellbeing({todaySeconds: 3600, dailyLimitMinutes: 120})})
    assert.equal(m.detailKey, "Limite diário: %1")
    assert.deepEqual(clone(m.detailArgs), ["2 h"])
    assert.ok(Math.abs(m.ring - 0.5) < 1e-9)

    m = R.present("pt-BR", "wellbeing", {wellbeing: makeWellbeing({todaySeconds: 9000, dailyLimitMinutes: 120})})
    assert.equal(m.detailKey, "Limite diário atingido")
    assert.equal(m.ring, 1)

    // Frozen wins over break, break over reached, reached over limit text.
    m = R.present("pt-BR", "wellbeing", {wellbeing: makeWellbeing({todaySeconds: 9000, dailyLimitMinutes: 120,
        breakActive: true, frozen: true})})
    assert.equal(m.detailKey, "Pausado")
    m = R.present("pt-BR", "wellbeing", {wellbeing: makeWellbeing({todaySeconds: 9000, dailyLimitMinutes: 120, breakActive: true})})
    assert.equal(m.detailKey, "Pausa em andamento")
    m = R.present("pt-BR", "wellbeing", {wellbeing: makeWellbeing({todaySeconds: 9000, dailyLimitMinutes: 120,
        dailyLimitReached: true})})
    assert.equal(m.detailKey, "Limite diário atingido")

    // Services that omit the week or fractions still produce a usable model.
    m = R.present("pt-BR", "wellbeing", {wellbeing: makeWellbeing({week: [], todaySeconds: 0, weekTotalSeconds: 0})})
    assert.equal(m.state, "ok")
    assert.equal(m.value, "0 min")
    assert.equal(m.viz.kind, "gauge")
    assert.equal(m.ring, 0)
    assert.equal(m.detailKey, "Semana: %1")
    assert.deepEqual(clone(m.detailArgs), ["0 min"])

    m = R.present("pt-BR", "wellbeing", {wellbeing: makeWellbeing({
        week: [{seconds: 600, isToday: false}, {seconds: 1200, isToday: true}], todaySeconds: 1200})})
    assert.deepEqual(Array.from(m.viz.values), [0.5, 1])
    assert.equal(m.viz.highlight, 1)

    // Fractions supplied by the service are trusted but clamped.
    m = R.present("pt-BR", "wellbeing", {wellbeing: makeWellbeing({
        week: [{seconds: 10, fraction: 2, isToday: true}, {seconds: 10, fraction: -1, isToday: false}]})})
    assert.deepEqual(Array.from(m.viz.values), [1, 0])
})

test("wellbeing never exposes app names even when the service carries them", () => {
    const model = R.present("pt-BR", "wellbeing", {wellbeing: makeWellbeing()})
    const text = JSON.stringify(model)
    assert.equal(text.includes("Secret"), false)
    assert.equal(text.includes("Private App"), false)
    assert.equal(text.includes("org.example"), false)
    // Other metrics ignore cpuName and unrelated payload fields too.
    const cpu = R.present("pt-BR", "cpu", {stats: makeStats(), energy: makeEnergy(), wellbeing: makeWellbeing()})
    assert.equal(JSON.stringify(cpu).includes("Private CPU model"), false)
})

test("invalid metrics and malformed inputs degrade to a waiting tile without throwing", () => {
    for (const inputs of [undefined, null, {}, {stats: 5, energy: "x", wellbeing: []}, {stats: {ready: true, history: "nope"}}]) {
        for (const metric of ["bogus", "", undefined, 42]) {
            const model = R.present("pt-BR", metric, inputs)
            assert.equal(model.metric, "cpu")
            assert.equal(model.value, "–")
            assert.ok(["waiting", "unavailable"].includes(model.state))
            assert.ok(model.messageKey.length > 0)
        }
    }
    // Unknown language falls back to Portuguese.
    const model = R.present("xx", "ram", {stats: makeStats()})
    assert.equal(model.lang, "pt-BR")
    assert.deepEqual(clone(model.detailArgs), ["6,2", "15,6"])
    // Array-like history (QVariantList) is accepted as well as plain arrays.
    const listLike = {length: 2, 0: {cpu: 10, memory: 20, down: 0, up: 0}, 1: {cpu: 30, memory: 40, down: 0, up: 0}}
    const cpu = R.present("pt-BR", "cpu", {stats: makeStats({history: listLike})})
    assert.equal(cpu.detailKey, "Média %1% · pico %2%")
    assert.deepEqual(clone(cpu.detailArgs), ["20", "30"])
})

// --- responsive geometry ----------------------------------------------------

function inside(rect, left, top, right, bottom) {
    assert.ok(rect.x >= left - 0.001, "x " + rect.x + " < " + left)
    assert.ok(rect.y >= top - 0.001, "y " + rect.y + " < " + top)
    assert.ok(rect.x + rect.w <= right + 0.001, "right " + (rect.x + rect.w) + " > " + right)
    assert.ok(rect.y + rect.h <= bottom + 0.001, "bottom " + (rect.y + rect.h) + " > " + bottom)
    assert.ok(rect.w > 0 && rect.h > 0, "empty rect")
}

function overlaps(a, b) {
    return a.x < b.x + b.w - 0.001 && b.x < a.x + a.w - 0.001 && a.y < b.y + b.h - 0.001 && b.y < a.y + a.h - 0.001
}

test("layout covers 130x90 to 400x240 in every style without overlap or overflow", () => {
    const widths = [130, 150, 160, 180, 200, 230, 249, 250, 280, 300, 340, 400]
    const heights = [90, 100, 110, 125, 145, 170, 200, 240]
    for (const w of widths) {
        for (const h of heights) {
            for (const style of ["graph", "ring", "minimal"]) {
                const f = R.layout(w, h, style)
                const where = w + "x" + h + " " + style
                assert.equal(f.width, w, where)
                assert.equal(f.height, h, where)
                assert.equal(f.style, style, where)
                assert.ok(f.scale >= 0.56 && f.scale <= 1.7, where + " scale")
                assert.equal(f.wide, w >= 250 && w / h >= 1.9, where + " wide")
                assert.equal(f.tiny, !f.wide && (h - 2 * f.pad) < 86, where + " tiny")
                const left = f.pad
                const top = f.pad
                const right = w - f.pad
                const bottom = h - f.pad
                assert.ok(left >= 9 && left <= 21, where + " pad")
                inside(f.head, left, top, right, bottom)
                assert.deepEqual(clone(f.chip), {x: f.head.x, y: f.head.y, size: f.head.h}, where + " chip")
                inside(f.title, left, top, right, top + f.head.h)
                assert.ok(f.title.x >= f.chip.x + f.chip.size, where + " title clears chip")
                inside(f.value, left, top, right, bottom)
                inside(f.detail, left, top, right, bottom)
                assert.ok(f.value.size >= 20, where + " value size floor")
                assert.ok(f.value.size <= 92, where + " value size ceiling")
                assert.ok(f.title.size >= 10 && f.title.size <= 19, where + " title size")
                assert.ok(f.detail.size >= 10 && f.detail.size <= 17, where + " detail size")
                assert.ok(f.iconSize >= 11 && f.iconSize <= 24, where + " icon size")
                // Value never collides with the header, detail or ring.
                assert.equal(overlaps(f.value, f.head), false, where + " value overlaps head")
                if (f.detail.show) {
                    assert.equal(overlaps(f.value, f.detail), false, where + " value overlaps detail")
                    assert.equal(overlaps(f.detail, f.head), false, where + " detail overlaps head")
                }
                if (style === "graph") {
                    assert.equal(f.viz.show, true, where + " graph shows viz")
                    assert.equal(f.ring.show, false, where)
                    inside(f.viz, left, top, right, bottom)
                    assert.equal(overlaps(f.viz, f.head), false, where + " viz overlaps head")
                    assert.equal(overlaps(f.viz, f.value), false, where + " viz overlaps value")
                    if (f.detail.show) assert.equal(overlaps(f.viz, f.detail), false, where + " viz overlaps detail")
                    assert.ok(f.viz.h >= 24, where + " graph height too small: " + f.viz.h)
                    assert.ok(f.viz.w >= 90, where + " graph width too small: " + f.viz.w)
                } else if (style === "ring") {
                    assert.equal(f.ring.show, true, where + " ring shows ring")
                    assert.equal(f.viz.show, false, where)
                    const circle = {x: f.ring.x, y: f.ring.y, w: f.ring.d, h: f.ring.d}
                    inside(circle, left, top, right, bottom)
                    assert.ok(f.ring.d >= 34, where + " ring too small")
                    assert.ok(f.ring.thickness >= 3 && f.ring.thickness <= 11, where + " ring thickness")
                    assert.ok(f.ring.thickness < f.ring.d / 4, where + " ring stroke")
                    assert.equal(overlaps(circle, f.head), false, where + " ring overlaps head")
                    assert.equal(overlaps(circle, f.value), false, where + " ring overlaps value")
                    if (f.detail.show) assert.equal(overlaps(circle, f.detail), false, where + " ring overlaps detail")
                } else {
                    assert.equal(f.viz.show, false, where)
                    assert.equal(f.ring.show, false, where)
                    assert.equal(f.detail.show, true, where + " minimal keeps detail")
                    if (f.wide) assert.equal(f.detail.align, "right", where)
                    assert.equal(overlaps(f.value, f.detail), false, where + " minimal columns overlap")
                }
                if (style === "minimal" && f.wide) {
                    assert.equal(overlaps(f.head, f.value), false, where)
                    assert.equal(overlaps(f.head, f.detail), false, where)
                }
                if ((style !== "graph" || f.tiny) && !(style === "minimal" && f.wide)) {
                    if (f.detail.show) assert.ok(f.detail.y >= f.value.y + f.value.h - 0.001, where + " detail must follow value")
                }
            }
        }
    }
})

test("layout defaults, clamping and the 230x145 target are stable", () => {
    const fallback = R.layout(undefined, undefined, "unknown")
    const target = R.layout(230, 145, "graph")
    assert.equal(fallback.width, 230)
    assert.equal(fallback.height, 145)
    assert.equal(fallback.style, "graph")
    assert.deepEqual(clone(fallback), clone(target))

    assert.equal(R.layout(40, 20, "graph").width, 130)
    assert.equal(R.layout(40, 20, "graph").height, 90)
    assert.equal(R.layout(400, 240, "ring").height, 240)
    assert.equal(R.layout("bad", null, "ring").width, 230)

    // A tile larger than 400x240 grows its boxes instead of leaving a gap,
    // while fonts stay at their caps and every box stays inside the card.
    for (const [w, h] of [[420, 120], [520, 160], [420, 300], [900, 700], [1200, 300]]) {
        for (const style of ["graph", "ring", "minimal"]) {
            const big = R.layout(w, h, style)
            const where = "oversize " + w + "x" + h + " " + style
            assert.equal(big.width, w, where)
            assert.equal(big.height, h, where)
            const right = w - big.pad
            const bottom = h - big.pad
            inside(big.value, big.pad, big.pad, right, bottom)
            inside(big.detail, big.pad, big.pad, right, bottom)
            if (style === "graph") inside(big.viz, big.pad, big.pad, right, bottom)
            if (style === "ring") inside({x: big.ring.x, y: big.ring.y, w: big.ring.d, h: big.ring.d}, big.pad, big.pad, right, bottom)
            assert.ok(big.value.size <= 92, where + " value size cap")
            assert.ok(big.title.size <= 19, where + " title size cap")
            // Graph areas reach the bottom edge of the card instead of stopping at 240 px.
            if (style === "graph") assert.ok(Math.abs(big.viz.y + big.viz.h - bottom) < 0.001, where + " viz reaches the bottom pad")
            if (style === "ring") assert.ok(big.ring.d <= 132 && big.ring.d >= 36, where + " ring diameter cap")
        }
    }

    // Target 230x145: title, value, detail and 34 px chart line up on a 13 px pad.
    assert.equal(target.pad, 13)
    assert.equal(target.tiny, false)
    assert.equal(target.wide, false)
    assert.deepEqual(clone(target.head), {x: 13, y: 13, w: 204, h: 24})
    assert.equal(target.title.size, 12)
    assert.equal(target.value.size, 34)
    assert.equal(target.value.y, 40)
    assert.equal(target.value.h, 37)
    assert.deepEqual(clone(target.detail), {x: 13, y: 78, w: 204, h: 17, size: 12, show: true, align: "left"})
    assert.equal(target.viz.y, 98)
    assert.equal(target.viz.h, 34)

    const ring = R.layout(230, 145, "ring")
    assert.equal(ring.value.size, 40)
    assert.equal(ring.ring.d, 86)
    assert.equal(ring.ring.y + ring.ring.d, 145 - 13)
    assert.equal(ring.ring.x + ring.ring.d, 230 - 13)
    assert.equal(ring.detail.y, 115)

    const minimal = R.layout(230, 145, "minimal")
    assert.equal(minimal.value.size, 48)
    assert.equal(minimal.viz.show, false)
    assert.equal(minimal.detail.y, 115)

    // Wide arrangements split text and chart when width is at least 250 and 1.9:1.
    const wideGraph = R.layout(400, 145, "graph")
    assert.equal(wideGraph.wide, true)
    assert.equal(wideGraph.viz.x > wideGraph.head.x + wideGraph.head.w, true)
    assert.equal(wideGraph.viz.h, 145 - 2 * wideGraph.pad)
    const wideRing = R.layout(400, 90, "ring")
    assert.equal(wideRing.wide, true)
    assert.equal(wideRing.ring.show, true)
    const wideMinimal = R.layout(400, 145, "minimal")
    assert.equal(wideMinimal.detail.align, "right")
    assert.ok(wideMinimal.detail.x >= wideMinimal.value.x + wideMinimal.value.w)
    assert.equal(R.layout(230, 240, "graph").wide, false)
    assert.equal(R.layout(400, 240, "graph").wide, false)

    // Short tiles drop the detail line in graph/ring and give the space to the chart.
    const tinyGraph = R.layout(130, 90, "graph")
    assert.equal(tinyGraph.tiny, true)
    assert.equal(tinyGraph.detail.show, false)
    assert.ok(tinyGraph.viz.h >= 24)
    const tinyRing = R.layout(130, 90, "ring")
    assert.equal(tinyRing.tiny, true)
    assert.equal(tinyRing.detail.show, false)
    assert.ok(tinyRing.ring.d >= 34)
    assert.equal(R.layout(130, 90, "minimal").detail.show, true)
    assert.equal(R.layout(130, 110, "graph").tiny, false)
    assert.equal(R.layout(130, 110, "graph").detail.show, true)
})

test("every metric renders in every style and size with a finite model", () => {
    const samples = {
        cpu: {stats: makeStats()}, ram: {stats: makeStats()}, temp: {stats: makeStats()},
        disk: {stats: makeStats()}, battery: {energy: makeEnergy()},
        uptime: {stats: makeStats(), since: "seg., 15 dez · 04:12"},
        wellbeing: {wellbeing: makeWellbeing()}, network: {stats: makeStats()}
    }
    function checkNumbers(value, where) {
        if (typeof value === "number") assert.ok(Number.isFinite(value), where + " has non-finite number")
        else if (Array.isArray(value)) value.forEach((item, i) => checkNumbers(item, where + "[" + i + "]"))
        else if (value && typeof value === "object") for (const [k, v] of Object.entries(value)) checkNumbers(v, where + "." + k)
    }
    for (const metric of R.METRICS) {
        for (const code of ["pt-BR", "en"]) {
            const model = R.present(code, metric, samples[metric])
            checkNumbers(model, code + " " + metric)
            assert.equal(model.state, "ok", code + " " + metric)
            assert.equal(model.metric, metric)
            assert.ok(model.value.length > 0 && model.value !== "–")
            assert.ok(["spark", "gauge", "week", "days"].includes(model.viz.kind), metric + " viz")
            assert.ok(GLYPHS.has(model.icon))
            assert.ok(model.tone >= 0 && model.tone <= 2)
            assert.ok(model.ring >= 0 && model.ring <= 1)
        }
        for (const style of R.STYLES) {
            for (const [w, h] of [[130, 90], [230, 145], [400, 240], [400, 90], [130, 240]]) {
                const f = R.layout(w, h, style)
                checkNumbers(f, metric + " " + style + " " + w + "x" + h)
            }
        }
    }
})

// --- copy and translation coverage ------------------------------------------

function scenarioMatrix() {
    const out = []
    const statsList = [
        null, makeStats({ready: false}), makeStats({cpu: -1, down: -1, up: -1}), makeStats(),
        makeStats({memory: -1, temperature: -1, disk: -1, uptime: 0}),
        makeStats({cpu: 99.6, history: []}), makeStats({down: 0, up: 0, history: [{down: 0, up: 0}]}),
        makeStats({down: 1073741824, up: 2048, history: []}),
        makeStats({memoryUsed: -1, memoryTotal: -1, diskUsed: -1, diskTotal: -1}),
        makeStats({temperature: 70}), makeStats({temperature: 90})
    ]
    const energyList = [
        null, makeEnergy(), makeEnergy({charging: true, percent: 15, modeLabel: "Carregando · 1 h restantes"}),
        makeEnergy({desktop: false, primary: null, percent: -1, modeLabel: ""}),
        makeEnergy({primary: null, percent: -1, modeLabel: ""})
    ]
    const wellbeingList = [
        null, makeWellbeing({optedIn: false, todaySeconds: 0}), makeWellbeing({todaySeconds: 0, weekTotalSeconds: 0}),
        makeWellbeing({todaySeconds: 9000, dailyLimitMinutes: 120, dailyLimitReached: true}),
        makeWellbeing({todaySeconds: 3600, dailyLimitMinutes: 120}),
        makeWellbeing({breakActive: true, todaySeconds: 9000, dailyLimitMinutes: 120}),
        makeWellbeing({frozen: true, todaySeconds: 9000, dailyLimitMinutes: 120}),
        makeWellbeing({todaySeconds: 30, week: []})
    ]
    for (const metric of R.METRICS) {
        for (const stats of statsList) for (const energy of energyList) for (const wellbeing of wellbeingList) {
            out.push({metric, inputs: {stats, energy, wellbeing, since: "seg., 15 dez · 04:12"}})
        }
    }
    return out
}

test("every visible key is covered by Translations.js", () => {
    const keys = new Set()
    for (const {metric, inputs} of scenarioMatrix()) {
        for (const code of ["pt-BR", "en"]) {
            const model = R.present(code, metric, inputs)
            assert.equal(model.titleKey, R.TITLES[metric])
            keys.add(model.titleKey)
            if (model.state !== "ok") {
                assert.equal(model.value, "–")
                assert.ok(model.messageKey.length > 0)
                assert.equal(model.detailKey, "")
                assert.equal(model.viz.kind, "none")
                assert.equal(model.ring, 0)
                keys.add(model.messageKey)
            } else {
                assert.notEqual(model.value, "")
                if (model.detailKey) {
                    keys.add(model.detailKey)
                    assert.deepEqual(clone(model.detailArgs), Array.from(model.detailArgs))
                }
            }
        }
    }
    assert.ok(keys.size >= 20, "scenario matrix should exercise most copy")
    for (const key of keys) {
        assert.ok(Object.prototype.hasOwnProperty.call(catalog, key),
            "missing translation for " + JSON.stringify(key))
        assert.ok(key.length > 0)
        const slots = s => (s.match(/%[1-9]\d*/g) || []).sort()
        assert.deepEqual(slots(key), slots(catalog[key]), "placeholder mismatch: " + key)
        // Every pair resolves to non-empty text in both languages.
        assert.ok(resolveText("pt-BR", key, ["1", "2"]).trim().length > 0)
        assert.ok(resolveText("en", key, ["1", "2"]).trim().length > 0)
    }
})

test("PT/EN pairs render the same real readings in both languages", () => {
    const stats = makeStats()
    const inputs = {stats, energy: makeEnergy(), wellbeing: makeWellbeing()}
    const render = (code, metric, extra = {}) => {
        const since = code === "en" ? "Mon, Dec 15 · 04:12" : "seg., 15 dez · 04:12"
        const model = R.present(code, metric, Object.assign({since}, inputs, extra))
        const title = resolveText(code, model.titleKey)
        const detail = model.state !== "ok" ? resolveText(code, model.messageKey)
            : model.detailKey ? resolveText(code, model.detailKey, model.detailArgs) : model.detailText
        return {title, value: model.value, detail, line: title + ": " + model.value + (detail ? ", " + detail : "")}
    }
    assert.deepEqual(render("pt-BR", "cpu"), {title: "CPU", value: "38%", detail: "Média 35% · pico 50%", line: "CPU: 38%, Média 35% · pico 50%"})
    assert.deepEqual(render("en", "cpu"), {title: "CPU", value: "38%", detail: "Average 35% · peak 50%", line: "CPU: 38%, Average 35% · peak 50%"})
    assert.deepEqual(render("pt-BR", "ram"), {title: "RAM", value: "41%", detail: "6,2 de 15,6 GiB", line: "RAM: 41%, 6,2 de 15,6 GiB"})
    assert.deepEqual(render("en", "ram"), {title: "RAM", value: "41%", detail: "6.2 of 15.6 GiB", line: "RAM: 41%, 6.2 of 15.6 GiB"})
    assert.deepEqual(render("pt-BR", "temp"), {title: "Temperatura", value: "52 °C", detail: "Normal", line: "Temperatura: 52 °C, Normal"})
    assert.deepEqual(render("en", "temp"), {title: "Temperature", value: "52 °C", detail: "Normal", line: "Temperature: 52 °C, Normal"})
    assert.deepEqual(render("pt-BR", "disk"), {title: "Disco", value: "63%", detail: "220,4 de 350,0 GiB", line: "Disco: 63%, 220,4 de 350,0 GiB"})
    assert.deepEqual(render("en", "disk"), {title: "Disk", value: "63%", detail: "220.4 of 350.0 GiB", line: "Disk: 63%, 220.4 of 350.0 GiB"})
    assert.equal(render("pt-BR", "uptime").title, "Tempo ligado")
    assert.equal(render("pt-BR", "uptime").detail, "Desde seg., 15 dez · 04:12")
    assert.equal(render("en", "uptime").title, "Uptime")
    assert.equal(render("en", "uptime").detail, "Since Mon, Dec 15 · 04:12")
    assert.equal(render("pt-BR", "wellbeing").title, "Bem-estar")
    assert.equal(render("pt-BR", "wellbeing").detail, "Semana: 5 h 20 min")
    assert.equal(render("en", "wellbeing").title, "Wellbeing")
    assert.equal(render("en", "wellbeing").detail, "Week: 5 h 20 min")
    assert.equal(render("pt-BR", "network").title, "Rede")
    assert.equal(render("pt-BR", "network").detail, "Enviando 340 KiB/s")
    assert.equal(render("en", "network").title, "Network")
    assert.equal(render("en", "network").detail, "Sending 340 KiB/s")
    assert.equal(render("pt-BR", "battery").detail, "Descarregando · 2 h 0 min restantes")
    assert.equal(render("pt-BR", "temp", {stats: makeStats({temperature: 70})}).detail, "Morna")
    assert.equal(render("en", "temp", {stats: makeStats({temperature: 70})}).detail, "Warm")
    assert.equal(render("en", "temp", {stats: makeStats({temperature: 90})}).detail, "Hot")
    // Absence messages
    assert.equal(render("pt-BR", "temp", {stats: makeStats({temperature: -1})}).line, "Temperatura: –, Sensor indisponível")
    assert.equal(render("en", "temp", {stats: makeStats({temperature: -1})}).line, "Temperature: –, Sensor unavailable")
    assert.equal(render("pt-BR", "battery", {energy: null}).line, "Bateria: –, Bateria indisponível")
    assert.equal(render("en", "battery", {energy: null}).line, "Battery: –, Battery unavailable")
    assert.equal(render("en", "battery", {energy: makeEnergy({primary: null, percent: -1, modeLabel: ""})}).line, "Battery: –, No battery")
    assert.equal(render("en", "wellbeing", {wellbeing: makeWellbeing({optedIn: false})}).line, "Wellbeing: –, Digital wellbeing is off")
    assert.equal(render("en", "wellbeing", {wellbeing: null}).line, "Wellbeing: –, Digital wellbeing unavailable")
    assert.equal(render("en", "cpu", {stats: makeStats({ready: false})}).line, "CPU: –, Waiting for data")
    assert.equal(render("en", "cpu", {stats: makeStats({cpu: -1, history: []})}).line, "CPU: –, Collecting samples")
    assert.equal(render("pt-BR", "network", {stats: makeStats({down: -1})}).line, "Rede: –, Coletando amostras")
    assert.equal(render("en", "wellbeing", {wellbeing: makeWellbeing({frozen: true})}).detail, "Paused")
    assert.equal(render("en", "wellbeing", {wellbeing: makeWellbeing({breakActive: true})}).detail, "Break in progress")
    assert.equal(render("en", "wellbeing", {wellbeing: makeWellbeing({todaySeconds: 9000, dailyLimitMinutes: 120})}).detail, "Daily limit reached")
    assert.equal(render("en", "wellbeing", {wellbeing: makeWellbeing({todaySeconds: 3600, dailyLimitMinutes: 120})}).detail, "Daily limit: 2 h")
    // Shared catalog strings stay delegated to I18n.t and are untouched.
    assert.equal(catalog["Temperatura"], "Temperature")
    assert.equal(catalog["Disco"], "Disk")
    assert.equal(catalog["Bateria"], "Battery")
    assert.equal(catalog["Bem-estar"], "Wellbeing")
    assert.equal(catalog["Rede"], "Network")
    assert.equal(catalog["Bem-estar desativado"], "Digital wellbeing is off")
    assert.equal(catalog["Sem bateria"], "No battery")
    assert.equal(catalog["Pausado"], "Paused")
    assert.equal(catalog["Limite diário: %1"], "Daily limit: %1")
    assert.equal(catalog["Coletando amostras"], "Collecting samples")
    assert.equal(translations.format("%1 de %2", ["a$&", "%2"]), "a$& de %2")
    assert.equal(translations.format("%1 de %2", ["one"]), "one de %2")
    assert.equal(translations.format("sem slots", ["x"]), "sem slots")
})

test("plural pairs resolve through the shared catalog", () => {
    const plural = translations.plural
    const one = "%1 amostra no histórico"
    const other = "%1 amostras no histórico"
    assert.equal(catalog[one], "%1 sample in history")
    assert.equal(catalog[other], "%1 samples in history")
    assert.equal(plural("pt-BR", 1, one, other), "1 amostra no histórico")
    assert.equal(plural("pt-BR", 40, one, other), "40 amostras no histórico")
    assert.equal(plural("en", 1, one, other), "1 sample in history")
    assert.equal(plural("en", 40, one, other), "40 samples in history")
    // Shared catalog pairs stay delegated (as I18n.n does).
    assert.equal(plural("en", 1, "%1 janela", "%1 janelas"), "1 window")
    assert.equal(plural("en", 3, "%1 janela", "%1 janelas"), "3 windows")
    assert.equal(plural("pt-BR", 3, "%1 janela", "%1 janelas"), "3 janelas")
    // Only charts with real samples describe their history.
    for (const metric of R.METRICS) {
        const inputs = {stats: makeStats(), energy: makeEnergy(), wellbeing: makeWellbeing(), since: "hoje"}
        const model = R.present("pt-BR", metric, inputs)
        const hasSamples = ["cpu", "ram", "network"].includes(metric)
        assert.equal(model.samples >= 2, hasSamples, metric + " samples")
    }
    assert.equal(R.present("pt-BR", "cpu", {stats: makeStats({ready: false})}).samples, 0)
})
