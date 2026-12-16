// Run with: env -i HOME=/nonexistent PATH=/usr/bin:/bin LC_ALL=C.UTF-8 MAFU_NESTED=1 \
//   node --jitless --max-old-space-size=48 --test tests/test_wellbeing.mjs
// Pure module and static checks only: no display, files, processes, network,
// hardware or personal data.
import test from "node:test"
import assert from "node:assert/strict"
import {readFileSync} from "node:fs"
import {runInNewContext} from "node:vm"

const read = path => readFileSync(new URL(path, import.meta.url), "utf8")
const jsSource = read("../WellbeingRules.js")
const serviceSource = read("../WellbeingService.qml")
const panelSource = read("../WellbeingPanel.qml")
const translationsSource = read("../Translations.js")

const R = {}
runInNewContext(jsSource, R, {filename: "WellbeingRules.js"})
const translations = {}
runInNewContext(translationsSource, translations, {filename: "Translations.js"})
const catalog = runInNewContext("en", translations)

// Static copy of /tmp/ananta-aw-kNaE0OJt/glyphs.txt (bundled symbol font).
const GLYPHS = new Set(["accessibility","accessibility_new","add","add_photo_alternate","air","animation","antigravity","apps","arrow_back","arrow_downward","arrow_forward","arrow_upward","auto_awesome","battery_full","bluetooth","blur_on","bolt","border_outer","brightness_4","brightness_6","build","calculate","calendar_month","capture","cards","chat","chat_bubble","check","check_box","check_box_outline_blank","check_circle","chevron_left","chevron_right","circle","clear","close","cloud","code","colors","content_copy","content_paste","crop","dark_mode","dashboard","dashboard_customize","delete","delete_outline","deployed_code","description","desktop_windows","developer_board","devices","dock","dock_to_bottom","done_all","download","drag_indicator","edit","edit_note","equal","equalizer","error","error_outline","expand_less","expand_more","explore","exposure","favorite","files","filter_none","fit_screen","folder","folder_open","format_paint","fullscreen","function","games","graphic_eq","grid_on","grid_view","groups","headphones","headset","height","history","home","hourglass_top","image","import_export","info","input","key","keyboard","keyboard_arrow_up","keyboard_return","label","landscape","language","laptop_mac","left_panel_close","lens","light","light_mode","lightbulb","link","list","list_alt","lock","login","logout","looks","memory","menu","mic","mic_off","monitor","more_vert","mouse","mouse_lock_off","music_note","music_off","my_location","nightlight","notes","notifications","notifications_active","notifications_none","notifications_off","opacity","open_in_full","open_in_new","open_with","overview","palette","partly_cloudy_day","pause","person","photo","photo_camera","photo_library","play_arrow","portrait","power_settings_new","public","public_off","query_stats","radio_button_unchecked","rainy","recycling","refresh","remove","remove_circle","restart_alt","restore","rotate_right","rounded_corner","save","schedule","screenshot_monitor","screenshot_region","search","search_off","settings","settings_ethernet","shift","shuffle","skip_next","skip_previous","space_dashboard","speed","sports_esports","square","stack","star","start","step","storage","style","sunny","swap_vert","switch","sync","task_alt","terminal","text_fields","thermostat","timer","title","today","traffic","tune","undo","unfold_less","unfold_more","upload","view_agenda","view_carousel","view_compact","view_module","view_sidebar","visibility","visibility_off","volume_down","volume_off","volume_up","wallpaper","water_drop","web_asset","widgets","wifi","window","workspaces"])

const FINAL_PROPERTY_NAMES = new Set([
    "parent", "data", "children", "resources", "state", "states", "transitions", "focus",
    "activeFocus", "enabled", "visible", "x", "y", "z", "width", "height", "implicitWidth",
    "implicitHeight", "opacity", "scale", "rotation", "transform", "transformOrigin", "clip",
    "layer", "smooth", "antialiasing", "anchors", "left", "right", "top", "bottom",
    "horizontalCenter", "verticalCenter", "baseline", "baselineOffset", "objectName", "id"
])

const plain = value => JSON.parse(JSON.stringify(value))

function localAt(year, month, day, hour = 12, minute = 0, second = 0) {
    return new Date(year, month - 1, day, hour, minute, second, 0).getTime()
}

function assertCovered(key, where) {
    assert.ok(Object.prototype.hasOwnProperty.call(catalog, key) ||
        Object.prototype.hasOwnProperty.call(R.TRANSLATIONS, key),
        "missing translation for " + JSON.stringify(key) + " used by " + where)
}

function makeConfig(overrides = {}, lists = {}) {
    const setup = Object.assign({
        wellbeingEnabled: true,
        wellbeingHideNames: false,
        dailyMinutes: 0,
        wellbeingBreaks: false,
        breakInterval: 50,
        breakDuration: 5,
        breakLong: 15,
        breakEvery: 4,
        breakWarning: 20,
        breakFullscreen: false,
        breakMeetings: true,
        breakSnooze: true,
        breakSkip: true
    }, overrides)
    return R.readConfig({
        setup,
        listOption(key) {
            return lists[key] === undefined ? [] : lists[key]
        }
    })
}

function runTicks(state, cfg, startMs, count, stepMs, appId, extra = {}) {
    let current = state
    let at = startMs
    const events = []
    const persists = []
    for (let i = 0; i < count; ++i) {
        at += stepMs
        const sample = Object.assign({now: at, appId}, extra)
        const result = R.tick(current, sample, cfg)
        current = result.state
        for (const ev of result.events) events.push(Object.assign({at}, ev))
        if (result.persist !== null) persists.push({at, data: result.persist})
    }
    return {state: current, events, persists, end: at}
}

function startTracking(cfg, nowMs, appId = "org.kde.kate", extra = {}) {
    const base = R.createState([], nowMs)
    const result = R.tick(base, Object.assign({now: nowMs, appId}, extra), cfg)
    assert.equal(result.events.length, 0)
    assert.equal(result.persist, null)
    return result.state
}

test("helpers exist and stay plain pure Qt 6 QML JS", () => {
    for (const name of [
        "isFiniteNumber", "intIn", "pad2", "pad4", "cleanId", "listOf", "dayKey", "isValidDay",
        "dayKeys", "optionList", "parseIgnore", "parseLimits", "limitFor", "isIgnored", "readConfig",
        "normalizeData", "toInternal", "cloneDays", "exportData", "weekTotals", "todaySummary",
        "breakCreate", "createState", "cloneState", "pruneInternal", "addUsage", "loadData",
        "rebase", "resetTransient", "advanceBreak", "snoozeBreak", "skipBreak", "breakStatus",
        "checkLimits", "tick", "flush", "resetData", "clockText", "durationParts"
    ]) assert.equal(typeof R[name], "function", "missing " + name)
    assert.equal(/^\s*\.pragma\b/m.test(jsSource), false)
    assert.equal(/^\s*(?:export|import)\b/m.test(jsSource), false)
    assert.equal(/\beval\s*\(/.test(jsSource), false)
    assert.equal(/\bnew\s+Function\b|\bFunction\s*\(/.test(jsSource), false)
    assert.equal(/Math\.random|Date\.now|setInterval|setTimeout/.test(jsSource), false)
    assert.equal(/\b(?:Process|FileView|IpcHandler|XMLHttpRequest|WebSocket|fetch)\b/.test(jsSource), false)
})

test("prefs.setup defaults and ranges follow the contract", () => {
    const def = R.readConfig(null)
    assert.deepEqual(plain(def), {
        enabled: false, hideNames: false, dailyMinutes: 0, breaks: false,
        breakInterval: 50, breakDuration: 5, breakLong: 15, breakEvery: 4,
        breakWarning: 20, breakFullscreen: false, breakMeetings: true,
        breakSnooze: true, breakSkip: true, ignore: [], limits: []
    })
    const clamped = makeConfig({
        dailyMinutes: 9999, breakInterval: 1, breakDuration: 99, breakLong: 0,
        breakEvery: 99, breakWarning: 200, breakFullscreen: true,
        breakMeetings: false, breakSnooze: false, breakSkip: false,
        wellbeingHideNames: true
    }, {wellbeingIgnore: ["org.kde.kate", "*.game"], wellbeingLimits: ["org.kde.kate=50"]})
    assert.equal(clamped.enabled, true)
    assert.equal(clamped.hideNames, true)
    assert.equal(clamped.dailyMinutes, 1440)
    assert.equal(clamped.breakInterval, 5)
    assert.equal(clamped.breakDuration, 30)
    assert.equal(clamped.breakLong, 1)
    assert.equal(clamped.breakEvery, 12)
    assert.equal(clamped.breakWarning, 90)
    assert.equal(clamped.breakFullscreen, true)
    assert.equal(clamped.breakMeetings, false)
    assert.equal(clamped.breakSnooze, false)
    assert.equal(clamped.breakSkip, false)
    assert.deepEqual(plain(clamped.ignore), ["org.kde.kate", "*.game"])
    assert.deepEqual(plain(clamped.limits), [{id: "org.kde.kate", minutes: 50}])
    const lower = makeConfig({dailyMinutes: -5, breakInterval: -1, breakDuration: 0,
        breakLong: -3, breakEvery: 1, breakWarning: -9})
    assert.equal(lower.dailyMinutes, 0)
    assert.equal(lower.breakInterval, 5)
    assert.equal(lower.breakDuration, 1)
    assert.equal(lower.breakLong, 1)
    assert.equal(lower.breakEvery, 2)
    assert.equal(lower.breakWarning, 0)
    const nonBool = R.readConfig({setup: {wellbeingEnabled: "true", wellbeingBreaks: 1,
        breakMeetings: "no", breakSnooze: 0}})
    assert.equal(nonBool.enabled, false)
    assert.equal(nonBool.breaks, false)
    assert.equal(nonBool.breakMeetings, true)
    assert.equal(nonBool.breakSnooze, true)
    // DesktopProfile.qml shape with no listOption falls back to setup lists.
    const direct = R.readConfig({setup: {wellbeingLimits: ["firefox=5"], wellbeingIgnore: "kate"}})
    assert.deepEqual(plain(direct.limits), [{id: "firefox", minutes: 5}])
    assert.deepEqual(plain(direct.ignore), ["kate"])
})

test("limits and ignored apps are parsed, normalized and case-insensitive", () => {
    const limits = R.parseLimits(["org.kde.kate=50", "bad", "firefox=0", "x=9999",
        "org.kde.kate=40", "y=-2", "=30", "z=abc"])
    assert.deepEqual(plain(limits), [{id: "org.kde.kate", minutes: 40}, {id: "x", minutes: 1440}])
    assert.equal(R.limitFor(limits, "ORG.KDE.KATE"), 40)
    assert.equal(R.limitFor(limits, "missing"), 0)
    const ignore = R.parseIgnore(["Org.KDE.Kate", " org.kde.kate ", "*.game", "", "a*"])
    assert.deepEqual(plain(ignore), ["Org.KDE.Kate", "*.game", "a*"])
    assert.equal(R.isIgnored(ignore, "org.kde.kate"), true)
    assert.equal(R.isIgnored(ignore, "org.foo.game"), true)
    assert.equal(R.isIgnored(ignore, "abc"), true)
    assert.equal(R.isIgnored(ignore, "org.kde.kate2"), false)
    assert.equal(R.isIgnored(ignore, ""), false)
    assert.equal(R.isIgnored(["a.b"], "axb"), false)
    assert.equal(R.cleanId("  x\u0000y\t "), "x y")
    assert.equal(R.cleanId("a".repeat(150)).length, 100)
    assert.equal(R.cleanId(42), "")
})

test("local day keys and seven-day windows cross month, year and leap boundaries", () => {
    assert.equal(R.dayKey(localAt(2026, 12, 15)), "2026-12-15")
    assert.deepEqual(plain(R.dayKeys(localAt(2026, 12, 15), 7)),
        ["2026-12-09", "2026-12-10", "2026-12-11", "2026-12-12", "2026-12-13", "2026-12-14", "2026-12-15"])
    assert.deepEqual(plain(R.dayKeys(localAt(2027, 1, 2), 7)),
        ["2026-12-27", "2026-12-28", "2026-12-29", "2026-12-30", "2026-12-31", "2027-01-01", "2027-01-02"])
    assert.deepEqual(plain(R.dayKeys(localAt(2024, 3, 2), 7)),
        ["2024-02-25", "2024-02-26", "2024-02-27", "2024-02-28", "2024-02-29", "2024-03-01", "2024-03-02"])
    assert.equal(R.isValidDay("2024-02-29"), true)
    assert.equal(R.isValidDay("2026-02-30"), false)
    assert.equal(R.isValidDay("2026-13-01"), false)
    assert.equal(R.isValidDay("2026-1-1"), false)
    assert.equal(R.isValidDay(""), false)
    assert.deepEqual(plain(R.weekTotals([], localAt(2026, 12, 15))).map(row => row.seconds),
        [0, 0, 0, 0, 0, 0, 0])
    const totals = R.weekTotals([{day: "2026-12-15", apps: [{id: "a", seconds: 30}, {id: "b", seconds: 40}]},
        {day: "2026-12-01", apps: [{id: "old", seconds: 999}]}], localAt(2026, 12, 15))
    assert.equal(totals.length, 7)
    assert.equal(totals[6].seconds, 70)
    assert.equal(totals[0].seconds, 0)
})

test("saved data is sanitized to the exact bounded shape", () => {
    const now = localAt(2026, 12, 15)
    const input = []
    for (let i = 0; i < 10; ++i) {
        input.push({day: R.dayKey(localAt(2026, 12, 15 - i)), extra: "drop", apps: [{id: "a", seconds: 10, title: "secret"}]})
    }
    input.push({day: "2026-02-30", apps: [{id: "bad", seconds: 50}]})
    input.push({day: "2026-12-16", apps: [{id: "future", seconds: 50}]})
    input.push({day: "2026-12-15", apps: [{id: "a", seconds: 15}, {id: "a", seconds: 5}, {id: "zero", seconds: 0},
        {id: "neg", seconds: -4}, {id: "float", seconds: 12.9}, {id: "nan", seconds: "abc"},
        {id: "a".repeat(150), seconds: 1}, {id: "__proto__", seconds: 3}]})
    const many = []
    for (let i = 0; i < 100; ++i) many.push({id: "app-" + i, seconds: 100 - i})
    input.push({day: "2026-12-14", apps: many})
    input.push({day: "2026-12-13", apps: [{id: "a", seconds: 60000}, {id: "b", seconds: 60000}, {id: "c", seconds: 10000}]})
    const clean = R.normalizeData(input, now)
    assert.equal(Array.isArray(clean), true)
    assert.ok(clean.length <= 7 && clean.length >= 1)
    const days = clean.map(row => row.day)
    assert.deepEqual(plain(days), [...days].sort())
    assert.equal(days.includes("2026-02-30"), false)
    assert.equal(days.includes("2026-12-16"), false)
    assert.equal(days[0] >= "2026-12-09", true)
    for (const row of clean) {
        assert.deepEqual(Object.keys(row).sort(), ["apps", "day"])
        assert.equal(R.isValidDay(row.day), true)
        assert.ok(row.apps.length <= 80)
        let total = 0
        for (const app of row.apps) {
            assert.deepEqual(Object.keys(app).sort(), ["id", "seconds"])
            assert.equal(typeof app.id, "string")
            assert.ok(app.id.length > 0 && app.id.length <= 100)
            assert.equal(Number.isInteger(app.seconds), true)
            assert.ok(app.seconds >= 0 && app.seconds <= 86400)
            total += app.seconds
        }
        assert.ok(total <= 86400, "day total above 86400")
    }
    const today = clean.find(row => row.day === "2026-12-15")
    assert.ok(today)
    assert.equal(today.apps.some(app => app.id === "zero" || app.id === "neg" || app.id === "nan"), false)
    assert.equal(today.apps.find(app => app.id === "float").seconds, 12)
    assert.equal(today.apps.find(app => app.id === "a").seconds, 30)
    assert.equal(today.apps.some(app => app.id.length === 100), true)
    const huge = R.normalizeData([{day: "2026-12-15", apps: [{id: "huge", seconds: 999999}]}], now)
    assert.equal(huge[0].apps[0].seconds, 86400)
    assert.equal(today.apps.some(app => app.id === "__proto__"), true)
    const capped = clean.find(row => row.day === "2026-12-13")
    assert.equal(capped.apps.reduce((sum, app) => sum + app.seconds, 0), 86400)
    assert.equal(capped.apps[0].id, "a")
    const manyDay = clean.find(row => row.day === "2026-12-14")
    assert.equal(manyDay.apps.length, 80)
    assert.equal(manyDay.apps[0].id, "app-0")
    assert.equal(manyDay.apps[79].id, "app-79")
    const sorted = today.apps.every((app, i, list) => i === 0 || list[i - 1].seconds > app.seconds ||
        (list[i - 1].seconds === app.seconds && list[i - 1].id <= app.id))
    assert.equal(sorted, true)
    assert.deepEqual(plain(R.normalizeData(clean, now)), plain(clean))
    assert.deepEqual(plain(R.normalizeData(null)), [])
    assert.deepEqual(plain(R.normalizeData("bad")), [])
    assert.deepEqual(plain(R.normalizeData([{day: "2026-12-15", apps: []}], now)), [])
})

test("tick aggregates seconds per app and local day, ignoring excluded apps and long jumps", () => {
    const cfg = makeConfig({}, {wellbeingIgnore: ["*.game"]})
    const t0 = localAt(2026, 12, 15)
    let state = startTracking(cfg, t0)
    let run = runTicks(state, cfg, t0, 5, 1000, "org.kde.kate")
    state = run.state
    let summary = R.todaySummary(state, run.end, cfg)
    assert.equal(summary.totalSeconds, 5)
    assert.equal(summary.apps[0].id, "org.kde.kate")
    assert.equal(summary.apps[0].seconds, 5)
    assert.equal(run.persists.length, 1)
    assert.equal(run.persists[0].at, t0 + 1000)
    assert.deepEqual(plain(run.persists[0].data), [{day: "2026-12-15", apps: [{id: "org.kde.kate", seconds: 1}]}])

    // Excluded app: no read/accumulation and tracking baseline restarts later.
    const excluded = R.tick(state, {now: run.end + 1000, appId: "org.foo.game"}, cfg)
    assert.equal(excluded.persist, null)
    assert.deepEqual(plain(R.exportData(excluded.state, run.end + 1000)), plain(R.exportData(state, run.end)))
    const afterExcluded = R.tick(excluded.state, {now: run.end + 2000, appId: "org.kde.kate"}, cfg)
    assert.equal(R.exportData(afterExcluded.state, run.end + 2000)[0].apps[0].seconds, 5)
    const afterExcluded2 = R.tick(afterExcluded.state, {now: run.end + 3000, appId: "org.kde.kate"}, cfg)
    assert.equal(R.exportData(afterExcluded2.state, run.end + 3000)[0].apps[0].seconds, 6)

    // Long jump: whole gap ignored, next short interval counts normally.
    const jumpedAt = run.end + 3000 + R.MAX_GAP_MS + 5000
    const jumped = R.tick(afterExcluded2.state, {now: jumpedAt, appId: "org.kde.kate"}, cfg)
    assert.equal(R.exportData(jumped.state, jumpedAt)[0].apps[0].seconds, 6)
    const resumed = R.tick(jumped.state, {now: jumpedAt + 1000, appId: "org.kde.kate"}, cfg)
    assert.equal(R.exportData(resumed.state, jumpedAt + 1000)[0].apps[0].seconds, 7)

    // Clock moving backwards is ignored and rebaselined.
    const back = R.tick(resumed.state, {now: jumpedAt - 5000, appId: "org.kde.kate"}, cfg)
    assert.equal(R.exportData(back.state, jumpedAt + 1000)[0].apps[0].seconds, 7)
    const backNext = R.tick(back.state, {now: jumpedAt - 4000, appId: "org.kde.kate"}, cfg)
    assert.equal(R.exportData(backNext.state, jumpedAt - 4000)[0].apps[0].seconds, 8)

    // Empty app id pauses tracking without crediting the gap.
    const idle = R.tick(backNext.state, {now: jumpedAt - 3000, appId: "   "}, cfg)
    const idleNext = R.tick(idle.state, {now: jumpedAt - 2000, appId: "org.kde.kate"}, cfg)
    assert.equal(R.exportData(idleNext.state, jumpedAt - 2000)[0].apps[0].seconds, 8)
    // rebase avoids crediting frozen time as well.
    const rebased = R.rebase(idleNext.state)
    assert.equal(rebased.lastMs, null)
    assert.equal(R.exportData(rebased, jumpedAt - 2000)[0].apps[0].seconds, 8)
})

test("ticks split usage across local days and keep only the last seven days", () => {
    const cfg = makeConfig()
    const t0 = localAt(2026, 12, 15, 23, 59, 30)
    let state = startTracking(cfg, t0)
    let run = runTicks(state, cfg, t0, 2, 10000, "org.kde.kate")
    state = run.state
    const beforeMidnight = R.tick(state, {now: localAt(2026, 12, 16, 0, 0, 20), appId: "org.kde.kate"}, cfg)
    const clean = R.normalizeData(R.exportData(beforeMidnight.state, localAt(2026, 12, 16, 0, 0, 20)), localAt(2026, 12, 16, 0, 0, 20))
    assert.deepEqual(plain(clean.map(row => row.day)), ["2026-12-15", "2026-12-16"])
    assert.equal(clean[0].apps[0].seconds, 20)
    assert.equal(clean[1].apps[0].seconds, 30)
    // Old days fall out when the window moves.
    const old = R.createState([], localAt(2026, 12, 20))
    const loaded = R.loadData(old, [{day: "2026-12-10", apps: [{id: "a", seconds: 10}]},
        {day: "2026-12-14", apps: [{id: "a", seconds: 20}]}], localAt(2026, 12, 20))
    assert.deepEqual(plain(R.exportData(loaded, localAt(2026, 12, 20)).map(row => row.day)), ["2026-12-14"])
    // Ticking across seven days drops pruned data and persists the change.
    let pruned = startTracking(cfg, localAt(2026, 12, 10))
    pruned = R.loadData(pruned, [{day: "2026-12-10", apps: [{id: "a", seconds: 60}]}], localAt(2026, 12, 10))
    const base = R.tick(pruned, {now: localAt(2026, 12, 20), appId: "org.kde.kate"}, cfg)
    assert.deepEqual(plain(R.exportData(base.state, localAt(2026, 12, 20))), [])
})

test("persist is emitted at most once per minute and explicit flush/reset works", () => {
    const cfg = makeConfig()
    const t0 = localAt(2026, 12, 15)
    let state = startTracking(cfg, t0)
    const run = runTicks(state, cfg, t0, 130, 1000, "org.kde.kate")
    assert.ok(run.persists.length >= 2 && run.persists.length <= 3, "persist count " + run.persists.length)
    for (let i = 1; i < run.persists.length; ++i) {
        assert.ok(run.persists[i].at - run.persists[i - 1].at >= R.PERSIST_MS)
    }
    const flushed = R.flush(run.state, run.end)
    assert.equal(flushed.data[0].apps[0].seconds, 130)
    assert.deepEqual(plain(R.normalizeData(flushed.data, run.end)), plain(flushed.data))
    const reset = R.resetData(flushed.state, run.end)
    assert.deepEqual(plain(reset.data), [])
    assert.deepEqual(plain(R.exportData(reset.state, run.end)), [])
    assert.equal(reset.state.savedJson, "[]")
    assert.equal(reset.state.lastMs, null)
    assert.equal(reset.state.break.cycle, 0)
    assert.equal(reset.state.alerts.daily, 0)
    // Sub-second ticks accumulate internally and only persist whole seconds.
    const t1 = localAt(2026, 12, 15, 14)
    let fine = startTracking(cfg, t1)
    for (let i = 1; i <= 4; ++i) {
        fine = R.tick(fine, {now: t1 + i * 250, appId: "org.kde.kate"}, cfg).state
    }
    assert.equal(R.todaySummary(fine, t1 + 1000, cfg).totalSeconds, 1)
})

test("daily and per-app limits alert once per threshold and re-arm on the next day", () => {
    const cfg = makeConfig({dailyMinutes: 1}, {wellbeingLimits: ["org.kde.kate=2"]})
    const t0 = localAt(2026, 12, 15, 10)
    let state = startTracking(cfg, t0)
    let run = runTicks(state, cfg, t0, 1, 60000, "org.kde.kate")
    assert.equal(run.events.length, 1)
    assert.equal(run.events[0].kind, "limit-daily")
    assert.equal(run.events[0].minutes, 1)
    state = run.state
    run = runTicks(state, cfg, t0 + 60000, 1, 60000, "org.kde.kate")
    assert.equal(run.events.length, 1)
    assert.equal(run.events[0].kind, "limit-app")
    assert.equal(run.events[0].id, "org.kde.kate")
    assert.equal(run.events[0].minutes, 2)
    state = run.state
    run = runTicks(state, cfg, t0 + 120000, 3, 60000, "org.kde.kate")
    assert.equal(run.events.length, 0)
    state = run.state
    // Another app with no app limit never triggers the per-app alert.
    const otherCfg = makeConfig({dailyMinutes: 0}, {wellbeingLimits: ["org.kde.kate=1"]})
    const clock = localAt(2026, 12, 15, 11)
    let other = startTracking(otherCfg, clock, "firefox")
    const otherRun = runTicks(other, otherCfg, clock, 5, 60000, "firefox")
    assert.equal(otherRun.events.length, 0)
    // Day change re-arms both alerts.
    const nextDayCfg = makeConfig({dailyMinutes: 1}, {wellbeingLimits: ["org.kde.kate=1"]})
    let next = R.loadData(R.createState([], localAt(2026, 12, 16, 9)),
        [{day: "2026-12-15", apps: [{id: "org.kde.kate", seconds: 3600}]}], localAt(2026, 12, 16, 9))
    next = R.tick(next, {now: localAt(2026, 12, 16, 9), appId: "org.kde.kate"}, nextDayCfg).state
    const nextRun = runTicks(next, nextDayCfg, localAt(2026, 12, 16, 9), 1, 60000, "org.kde.kate")
    assert.deepEqual(plain(nextRun.events.map(ev => ev.kind)).sort(), ["limit-app", "limit-daily"])
    // Hide names only changes alert copy at the QML layer; rules never emit titles.
    assert.equal(JSON.stringify(nextRun.events).includes("title"), false)
    // Raising or lowering a limit re-arms that specific latch.
    const raised = makeConfig({dailyMinutes: 0}, {wellbeingLimits: ["org.kde.kate=5"]})
    let change = startTracking(raised, t0)
    let changeRun = runTicks(change, raised, t0, 2, 60000, "org.kde.kate")
    change = changeRun.state
    const loweredCfg = makeConfig({dailyMinutes: 0}, {wellbeingLimits: ["org.kde.kate=1"]})
    const lowered = R.tick(change, {now: t0 + 120000, appId: "org.kde.kate"}, loweredCfg)
    assert.equal(lowered.events.some(ev => ev.kind === "limit-app" && ev.minutes === 1), true)
})

test("break reminders warn, start short/long breaks, snooze, skip and pause", () => {
    const cfg = makeConfig({wellbeingBreaks: true, breakInterval: 5, breakDuration: 1,
        breakLong: 2, breakEvery: 2, breakWarning: 10})
    const t0 = localAt(2026, 12, 15, 9)
    let state = startTracking(cfg, t0)
    let run = runTicks(state, cfg, t0, 30, 10000, "org.kde.kate")
    state = run.state
    const warning = run.events.find(ev => ev.kind === "break-warning")
    assert.ok(warning, "missing break warning")
    assert.equal(warning.at, t0 + 290000)
    assert.equal(warning.seconds, 10)
    const started = run.events.find(ev => ev.kind === "break-start")
    assert.ok(started)
    assert.equal(started.long, false)
    assert.equal(started.minutes, 1)
    assert.equal(started.at, t0 + 300000)
    let status = R.breakStatus(state, cfg)
    assert.equal(status.active, true)
    assert.equal(status.remainingSeconds, 60)
    assert.equal(status.canSnooze, true)
    assert.equal(status.canSkip, true)

    // Snooze postpones for five minutes and then starts the same short break.
    const snoozed = R.snoozeBreak(state, cfg)
    assert.equal(snoozed.changed, true)
    state = snoozed.state
    status = R.breakStatus(state, cfg)
    assert.equal(status.snoozed, true)
    assert.equal(status.active, false)
    assert.equal(status.remainingSeconds, 300)
    run = runTicks(state, cfg, t0 + 300000, 31, 10000, "org.kde.kate")
    state = run.state
    assert.equal(run.events.filter(ev => ev.kind === "break-start").length, 1)
    assert.equal(run.events.find(ev => ev.kind === "break-start").at, t0 + 600000)
    assert.equal(run.events.find(ev => ev.kind === "break-start").long, false)
    // Skipping ends the break and starts the next work cycle immediately.
    const skipped = R.skipBreak(state, cfg)
    assert.equal(skipped.changed, true)
    state = skipped.state
    status = R.breakStatus(state, cfg)
    assert.equal(status.phase, "work")
    assert.equal(status.cycle, 1)
    assert.equal(status.cycleNumber, 2)
    // Second completed work cycle gives the long break.
    run = runTicks(state, cfg, t0 + 610000, 30, 10000, "org.kde.kate")
    state = run.state
    const longStart = run.events.find(ev => ev.kind === "break-start")
    assert.ok(longStart)
    assert.equal(longStart.long, true)
    assert.equal(longStart.minutes, 2)
    assert.equal(longStart.at, t0 + 910000)
    status = R.breakStatus(state, cfg)
    assert.equal(status.active, true)
    assert.equal(status.long, true)
    assert.equal(status.remainingSeconds, 120)
    // Natural end of the long break returns to work.
    run = runTicks(state, cfg, t0 + 910000, 12, 10000, "org.kde.kate")
    assert.equal(R.breakStatus(run.state, cfg).phase, "work")
    assert.equal(R.breakStatus(run.state, cfg).cycle, 2)
    assert.equal(R.breakStatus(run.state, cfg).cycleNumber, 1)

    // Snooze/skip flags in setup disable the actions.
    const noActions = makeConfig({wellbeingBreaks: true, breakInterval: 5, breakDuration: 1,
        breakSnooze: false, breakSkip: false})
    const duringBreak = runTicks(startTracking(noActions, t0), noActions, t0, 5, 60000, "org.kde.kate").state
    assert.equal(R.breakStatus(duringBreak, noActions).canSnooze, false)
    assert.equal(R.breakStatus(duringBreak, noActions).canSkip, false)
    assert.equal(R.snoozeBreak(duringBreak, noActions).changed, false)
    assert.equal(R.skipBreak(duringBreak, noActions).changed, false)
    // Outside a break both actions are no-ops.
    const working = startTracking(cfg, t0 + 5000000)
    assert.equal(R.snoozeBreak(working, cfg).changed, false)
    assert.equal(R.skipBreak(working, cfg).changed, false)
})

test("breaks freeze in meetings, fullscreen, user pause and long jumps", () => {
    const base = {wellbeingBreaks: true, breakInterval: 5, breakDuration: 1, breakWarning: 0}
    const cfg = makeConfig(base)
    const t0 = localAt(2026, 12, 15, 10)
    const state = startTracking(cfg, t0)
    // Snapshot at 4 min 50 s (no break yet) then check 60 s of suppression.
    const before = runTicks(state, cfg, t0, 29, 10000, "org.kde.kate").state
    assert.equal(R.breakStatus(before, cfg).remainingSeconds, 10)
    const fullscreen = runTicks(before, makeConfig(Object.assign({}, base, {breakFullscreen: true})),
        t0 + 290000, 6, 10000, "org.kde.kate", {fullscreen: true})
    assert.equal(fullscreen.events.length, 0)
    assert.equal(R.breakStatus(fullscreen.state, cfg).remainingSeconds, 10)
    const meeting = runTicks(before, cfg, t0 + 290000, 6, 10000, "org.kde.kate", {mic: true})
    assert.equal(meeting.events.length, 0)
    assert.equal(R.breakStatus(meeting.state, cfg).remainingSeconds, 10)
    const sharing = runTicks(before, cfg, t0 + 290000, 6, 10000, "org.kde.kate", {sharing: true})
    assert.equal(sharing.events.length, 0)
    assert.equal(R.breakStatus(sharing.state, cfg).remainingSeconds, 10)
    const paused = runTicks(before, cfg, t0 + 290000, 6, 10000, "org.kde.kate", {paused: true})
    assert.equal(paused.events.length, 0)
    assert.equal(R.breakStatus(paused.state, cfg).remainingSeconds, 10)
    // Allowing fullscreen, disabling meeting skip or unpausing lets the break start.
    const fullAllowed = runTicks(before, makeConfig(Object.assign({}, base, {breakFullscreen: false})),
        t0 + 290000, 2, 10000, "org.kde.kate", {fullscreen: true})
    assert.equal(fullAllowed.events.some(ev => ev.kind === "break-start"), true)
    const meetingsOff = makeConfig(Object.assign({}, base, {breakMeetings: false}))
    const micAllowed = runTicks(before, meetingsOff, t0 + 290000, 2, 10000, "org.kde.kate", {mic: true})
    assert.equal(micAllowed.events.some(ev => ev.kind === "break-start"), true)
    const resumed = runTicks(before, cfg, t0 + 290000, 2, 10000, "org.kde.kate", {paused: false})
    assert.equal(resumed.events.some(ev => ev.kind === "break-start"), true)
    // A long gap never skips into a break.
    const jump = R.tick(before, {now: t0 + 290000 + R.MAX_GAP_MS + 30000, appId: "org.kde.kate"}, cfg)
    assert.equal(jump.events.length, 0)
    assert.equal(R.breakStatus(jump.state, cfg).remainingSeconds, 10)
    // Disabled breaks never emit and report an off status.
    const off = makeConfig({wellbeingBreaks: false})
    const offStatus = R.breakStatus(before, off)
    assert.equal(offStatus.enabled, false)
    assert.equal(offStatus.active, false)
    const offRun = runTicks(startTracking(off, t0), off, t0, 10, 30000, "org.kde.kate")
    assert.equal(offRun.events.length, 0)
})

test("resetTransient/rebase keep data and clear only live counters", () => {
    const cfg = makeConfig({dailyMinutes: 1})
    const t0 = localAt(2026, 12, 15, 11)
    let state = startTracking(cfg, t0)
    state = runTicks(state, cfg, t0, 3, 1000, "org.kde.kate").state
    const cleaned = R.resetTransient(state)
    assert.equal(cleaned.lastMs, null)
    assert.equal(R.exportData(cleaned, t0 + 3000)[0].apps[0].seconds, 3)
    assert.equal(cleaned.break.cycle, 0)
    assert.equal(cleaned.savedJson, state.savedJson)
    const rebased = R.rebase(R.resetData(state, t0 + 3000).state)
    assert.equal(rebased.lastMs, null)
    assert.equal(R.clockText(0), "00:00")
    assert.equal(R.clockText(65), "01:05")
    assert.equal(R.clockText(3661), "1:01:01")
    assert.deepEqual(plain(R.durationParts(3661)), {hours: 1, minutes: 1, seconds: 1})
    assert.deepEqual(plain(R.durationParts(-4)), {hours: 0, minutes: 0, seconds: 0})
})

test("WellbeingService.qml stays a read-only gated Scope with the persistence contract", () => {
    assert.match(serviceSource, /^Scope\s*\{/m)
    assert.match(serviceSource, /\brequired\s+property\s+var\s+tools\b/)
    assert.match(serviceSource, /\bproperty\s+string\s+appId:\s*""/)
    assert.match(serviceSource, /\bproperty\s+bool\s+fullscreen:\s*false/)
    assert.match(serviceSource, /\bproperty\s+var\s+saved:\s*\[\]/)
    assert.match(serviceSource, /\bsignal\s+alert\(string\s+title,\s*string\s+body\)/)
    assert.match(serviceSource, /\bsignal\s+persist\(var\s+data\)/)
    assert.match(serviceSource, /\bservices\?\.desktop\s*===\s*true/)
    assert.match(serviceSource, /wellbeingEnabled|cfg\.enabled/)
    assert.match(serviceSource, /guard\.locked\s*===\s*true\s*\|\|\s*guard\.secure\s*===\s*true/)
    assert.match(serviceSource, /tools\.page\s*===\s*"lock-preview"/)
    assert.match(serviceSource, /tools\.recording\s*===\s*true/)
    assert.match(serviceSource, /\bproperty\s+var\s+objectNames\b/)
    assert.match(serviceSource, /\bfunction\s+testTick\(/)
    assert.match(serviceSource, /\bfunction\s+testSnapshot\(/)
    assert.match(serviceSource, /\bfunction\s+step\(/)
    assert.match(serviceSource, /\bTimer\s*\{[\s\S]{0,200}interval:\s*1000[\s\S]{0,200}running:\s*service\.active/)
    assert.match(serviceSource, /sample\.mic\s*=\s*privacy\.microphone\s*===\s*true/)
    assert.match(serviceSource, /sample\.sharing\s*=\s*privacy\.sharing\s*===\s*true/)
    assert.match(serviceSource, /\bpaused:\s*paused\s*===\s*true/)
    assert.match(serviceSource, /function\s+requestReset\(\): bool/)
    assert.match(serviceSource, /function\s+confirmReset\(\): bool/)
    assert.match(serviceSource, /function\s+cancelReset\(\)/)
    assert.match(serviceSource, /function\s+snoozeBreak\(\): bool/)
    assert.match(serviceSource, /function\s+skipBreak\(\): bool/)
    assert.match(serviceSource, /function\s+toggleReminders\(\): bool/)
    assert.match(serviceSource, /writeSaved\(/)
    for (const forbidden of [
        /\bProcess\s*\{/, /\bFileView\s*\{/, /\bIpcHandler\b/, /\bPanelWindow\b/, /\bShellRoot\b/,
        /\bexecDetached\b/, /\bXMLHttpRequest\b/, /\bfetch\s*\(/, /\bWebSocket\b/, /\bQuickshell\.Io\b/,
        /\bToplevelManager\b/, /\bHyprland\b/, /\bMath\.random\b/
    ]) assert.equal(forbidden.test(serviceSource), false, "forbidden service construct " + forbidden)
    // No title/content fields anywhere in the feature.
    for (const source of [jsSource, serviceSource, panelSource]) {
        assert.equal(/\bwindowTitle\b|\bactiveTitle\b|\bappTitle\b/.test(source), false)
    }
    const expectedNames = ["wellbeing-panel", "wellbeing-back", "wellbeing-close", "wellbeing-pause",
        "wellbeing-snooze", "wellbeing-skip", "wellbeing-reset", "wellbeing-reset-confirm",
        "wellbeing-reset-cancel", "wellbeing-summary", "wellbeing-week", "wellbeing-break",
        "wellbeing-reset-card"]
    for (const name of expectedNames) {
        assert.ok(serviceSource.includes(JSON.stringify(name)), "service objectNames missing " + name)
        assert.ok(panelSource.includes('objectName: "' + name + '"'), "panel missing objectName " + name)
    }
    assert.ok(serviceSource.includes("wellbeingIgnore") === false)
    assert.ok(jsSource.includes("wellbeingIgnore") && jsSource.includes("wellbeingLimits") &&
        jsSource.includes("listOption"))
    assert.ok(jsSource.includes("wellbeingEnabled") && jsSource.includes("wellbeingHideNames"))
    for (const key of ["dailyMinutes", "breakInterval", "breakDuration", "breakLong", "breakEvery",
        "breakWarning", "breakFullscreen", "breakMeetings", "breakSnooze", "breakSkip"])
        assert.ok(jsSource.includes(key), "missing setup key " + key)
})

test("WellbeingPanel.qml keeps the QuickControls detail-panel contract", () => {
    const imports = [...panelSource.matchAll(/^\s*import\s+(.+)$/gm)].map(m => m[1].trim())
    assert.deepEqual(imports, ["QtQuick", "QtQuick.Controls as Controls", "QtQuick.Layouts"])
    assert.match(panelSource, /^Item\s*\{/m)
    assert.match(panelSource, /\bobjectName:\s*"wellbeing-panel"/)
    assert.match(panelSource, /\brequired\s+property\s+var\s+tools\b/)
    assert.match(panelSource, /\bsignal back\(\)/)
    assert.match(panelSource, /\bimplicitWidth:\s*448\b/)
    assert.match(panelSource, /\bimplicitHeight:\s*582\b/)
    assert.match(panelSource, /readonly property var wellbeing: tools \? tools\.wellbeing : null/)
    assert.match(panelSource, /readonly property bool hasService: !!wellbeing/)
    assert.match(panelSource, /readonly property bool running: optedIn && wellbeing\.active === true/)
    assert.match(panelSource, /function enter\(\): void \{\s*backButton\.forceActiveFocus\(Qt\.TabFocusReason\)/)
    assert.match(panelSource, /id:\s*backButton\s*\n\s*objectName:\s*"wellbeing-back"\s*\n\s*symbol:\s*"arrow_back"\s*\n\s*title:\s*I18n\.t\("Voltar"\)\s*\n\s*onClicked:\s*panel\.back\(\)/)
    assert.match(panelSource, /component IconBtn: Controls\.AbstractButton/)
    assert.match(panelSource, /Keys\.onPressed:\s*event => key\(event\)/)
    assert.match(panelSource, /if \(pressed === Qt\.Key_Escape \|\| pressed === Qt\.Key_Back \|\| pressed === Qt\.Key_Backspace\) \{\s*event\.accepted = true\s*back\(\)\s*return\s*\}/)
    assert.match(panelSource, /pressed === Qt\.Key_Down \|\| pressed === Qt\.Key_Up/)
    assert.match(panelSource, /pressed === Qt\.Key_Tab \|\| pressed === Qt\.Key_Backtab/)
    assert.match(panelSource, /function cycleFocus\(delta: int\): bool \{/)
    assert.match(panelSource, /next\.forceActiveFocus\(Qt\.TabFocusReason\)/)
    assert.equal((panelSource.match(/Keys\.onReturnPressed: click\(\)/g) || []).length, 2)
    assert.equal((panelSource.match(/Keys\.onEnterPressed: click\(\)/g) || []).length, 2)
    assert.equal((panelSource.match(/focusPolicy: Qt\.StrongFocus/g) || []).length, 2)
    assert.match(panelSource, /DesktopSurface \{\s*id: skin\s*theme: panel\.theme\s*name: panel\.prefs \? panel\.prefs\.controlsTheme : "material"\s*\}/)
    assert.match(panelSource, /readonly property var style: skin\.ui/)
    for (const skin of ["skin.material", "skin.mac", "skin.win", "skin.ubuntu", "skin.curve", "skin.buttonRadius"])
        assert.ok(panelSource.includes(skin), "missing skin hook " + skin)
    assert.match(panelSource, /Flickable \{\s*id: scrollArea/)
    assert.match(panelSource, /clip: true/)
    assert.match(panelSource, /boundsBehavior: Flickable\.StopAtBounds/)
    assert.match(panelSource, /flickableDirection: Flickable\.VerticalFlick/)
    assert.match(panelSource, /Controls\.ScrollBar\.vertical: Controls\.ScrollBar \{ policy: Controls\.ScrollBar\.AsNeeded \}/)
    assert.match(panelSource, /contentWidth: width/)
    assert.match(panelSource, /contentHeight: body\.implicitHeight \+ 4/)
    for (const id of ["snoozeButton", "skipButton", "pauseButton", "resetButton", "cancelButton", "confirmButton", "backButton"])
        assert.ok(panelSource.includes("id: " + id), "missing button " + id)
    assert.match(panelSource, /panel\.wellbeing\.requestReset\(\)/)
    assert.match(panelSource, /panel\.wellbeing\.confirmReset\(\)/)
    assert.match(panelSource, /panel\.wellbeing\.cancelReset\(\)/)
    assert.match(panelSource, /panel\.wellbeing\.snoozeBreak\(\)/)
    assert.match(panelSource, /panel\.wellbeing\.skipBreak\(\)/)
    assert.match(panelSource, /panel\.wellbeing\.toggleReminders\(\)/)
    assert.match(panelSource, /Repeater \{\s*model: panel\.wellbeing \? panel\.wellbeing\.week : \[\]/)
    assert.match(panelSource, /Repeater \{\s*model: panel\.wellbeing \? panel\.wellbeing\.appUsage : \[\]/)
    for (const literal of [
        "Bem-estar digital", "Voltar", "Bem-estar indisponível", "Bem-estar desativado",
        "Bem-estar pausado", "Pausas", "Próxima pausa", "Pausar lembretes", "Adiar 5 min",
        "Pular pausa", "Hoje", "Últimos sete dias", "Apagar histórico", "Apagar histórico?",
        "Cancelar", "Apagar"
    ]) assert.ok(panelSource.includes("I18n.t(" + JSON.stringify(literal)), "missing panel copy " + literal)

    for (const forbidden of [
        /\bProcess\s*\{/, /\bTimer\s*\{/, /\bIpcHandler\b/, /\bPanelWindow\b/, /\bShellRoot\b/,
        /\bexecDetached\b/, /\bMouseArea\b/, /\bConnections\s*\{/, /\bQuickshell\b/,
        /\bPipewire\b/, /\bBluetooth\b/, /\bNetworking\b/, /\bPowerProfiles\b/, /\bUPower\b/,
        /Math\.random/, /Date\.now/, /\b(fake|mock|demo|fixture|simulate|simulation)\b/i
    ]) assert.equal(forbidden.test(panelSource), false, "forbidden panel construct " + forbidden)
    // No raw visible literals: copy comes from I18n.t or bindings; literal text
    // is only a bundled glyph ligature or an empty default.
    for (const match of panelSource.matchAll(/\b(text|title|label|headline|detail|caption|placeholderText|Accessible\.(?:name|description))\s*:\s*"((?:[^"\\]|\\.)*)"/g)) {
        if (match[1] === "text" && GLYPHS.has(match[2])) continue
        if (match[2] === "") continue
        assert.fail("raw visible string literal: " + match[0])
    }
    assert.equal(/\bQt\.format(?:Time|Date)\b/.test(panelSource), false)
    // No direct profile or preference writes from the panel.
    assert.equal(/setTune|prefs\.setup\s*=|\.option\(/.test(panelSource), false)
})

test("only bundled glyph ligatures are used by the wellbeing feature", () => {
    const allowedNonGlyphs = new Set(["material", "liga", "transparent"])
    const literals = [...panelSource.matchAll(/"([a-z][a-z0-9_]*)"/g)].map(m => m[1])
    assert.ok(literals.length >= 12, "expected glyph literals in WellbeingPanel.qml")
    for (const literal of literals) {
        if (allowedNonGlyphs.has(literal)) continue
        assert.ok(GLYPHS.has(literal), "glyph not in glyphs.txt: " + literal)
    }
    for (const icon of ["arrow_back", "close", "info", "accessibility", "lock", "hourglass_top",
        "schedule", "skip_next", "play_arrow", "pause", "query_stats", "visibility_off", "apps",
        "today", "delete_outline", "check"])
        assert.ok(literals.includes(icon), "expected glyph literal " + icon)
})

test("translations cover every literal and the PT-BR to EN table only lists used new copy", () => {
    const qmlLiterals = []
    for (const source of [serviceSource, panelSource]) {
        for (const match of source.matchAll(/\bI18n\.t\(\s*("(?:[^"\\]|\\.)*")/g)) {
            const key = JSON.parse(match[1])
            qmlLiterals.push(key)
            assertCovered(key, "I18n.t literal")
        }
    }
    assert.ok(qmlLiterals.length >= 35, "expected I18n.t literals, got " + qmlLiterals.length)
    for (const [key, value] of Object.entries(R.TRANSLATIONS)) {
        assert.ok(key.trim().length > 0)
        assert.equal(typeof value, "string")
        assert.ok(value.trim().length > 0, "empty translation for " + key)
        assert.equal(translations.translate("pt-BR", key), key)
        if (Object.prototype.hasOwnProperty.call(catalog, key)) {
            assert.equal(typeof catalog[key], "string", "catalog entry for " + key)
            assert.ok(catalog[key].trim().length > 0, "empty catalog entry for " + key)
        }
        assert.ok(qmlLiterals.includes(key), "translation listed but unused: " + JSON.stringify(key))
    }
    assert.equal(translations.translate("en", "Voltar"), "Back")
    assert.equal(translations.translate("en", "Fechar"), "Close")
    assert.equal(translations.translate("en", "Cancelar"), "Cancel")
})

test("QML sources have balanced delimiters outside strings and comments", () => {
    for (const [name, source] of [["WellbeingService.qml", serviceSource], ["WellbeingPanel.qml", panelSource]]) {
        const depth = {"{": 0, "(": 0, "[": 0}
        const closers = {"}": "{", ")": "(", "]": "["}
        let inString = false, inLineComment = false, escaped = false
        for (let i = 0; i < source.length; ++i) {
            const ch = source[i], next = source[i + 1]
            if (inLineComment) { if (ch === "\n") inLineComment = false; continue }
            if (inString) {
                if (escaped) escaped = false
                else if (ch === "\\") escaped = true
                else if (ch === "\"") inString = false
                continue
            }
            if (ch === "/" && next === "/") { inLineComment = true; ++i; continue }
            if (ch === "\"") { inString = true; continue }
            if (Object.prototype.hasOwnProperty.call(depth, ch)) depth[ch] += 1
            else if (Object.prototype.hasOwnProperty.call(closers, ch)) {
                depth[closers[ch]] -= 1
                assert.ok(depth[closers[ch]] >= 0, name + ": unbalanced " + ch + " at " + i)
            }
        }
        assert.equal(inString, false, name + ": unterminated string")
        assert.deepEqual(depth, {"{": 0, "(": 0, "[": 0}, name + ": unbalanced delimiters")
    }
    // Custom declared properties must not collide with final QML names.
    const declared = [...(serviceSource + "\n" + panelSource).matchAll(
        /\bproperty\s+(?:readonly\s+)?(?:var|bool|int|real|string|color)\s+(\w+)/g)].map(m => m[1])
    assert.ok(declared.length > 15)
    for (const name of declared) assert.equal(FINAL_PROPERTY_NAMES.has(name), false, "final property name " + name)
})
