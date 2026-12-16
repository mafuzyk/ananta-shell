// Run with: HOME=/nonexistent node --jitless --max-old-space-size=48 --test tests/test_energy_readings.mjs
// Pure JS and static checks only: no display, D-Bus, hardware, processes or network.
import test from "node:test"
import assert from "node:assert/strict"
import {readFileSync} from "node:fs"
import {runInNewContext} from "node:vm"

const read = path => readFileSync(new URL(path, import.meta.url), "utf8")
const jsSource = read("../EnergyReadings.js")
const serviceSource = read("../EnergyService.qml")
const panelSource = read("../EnergyPanel.qml")
const translationsSource = read("../Translations.js")

const R = {}
runInNewContext(jsSource, R, {filename: "EnergyReadings.js"})
const translations = {}
runInNewContext(translationsSource, translations, {filename: "Translations.js"})
const catalog = runInNewContext("en", translations)

function copy(value) {
    return JSON.parse(JSON.stringify(value))
}

// Static copy of /tmp/ananta-aw-kNaE0OJt/glyphs.txt (bundled symbol font).
const GLYPHS = new Set(["accessibility","accessibility_new","add","add_photo_alternate","air","animation","antigravity","apps","arrow_back","arrow_downward","arrow_forward","arrow_upward","auto_awesome","battery_full","bluetooth","blur_on","bolt","border_outer","brightness_4","brightness_6","build","calculate","calendar_month","capture","cards","chat","chat_bubble","check","check_box","check_box_outline_blank","check_circle","chevron_left","chevron_right","circle","clear","close","cloud","code","colors","content_copy","content_paste","crop","dark_mode","dashboard","dashboard_customize","delete","delete_outline","deployed_code","description","desktop_windows","developer_board","devices","dock","dock_to_bottom","done_all","download","drag_indicator","edit","edit_note","equal","equalizer","error","error_outline","expand_less","expand_more","explore","exposure","favorite","files","filter_none","fit_screen","folder","folder_open","format_paint","fullscreen","function","games","graphic_eq","grid_on","grid_view","groups","headphones","headset","height","history","home","hourglass_top","image","import_export","info","input","key","keyboard","keyboard_arrow_up","keyboard_return","label","landscape","language","laptop_mac","left_panel_close","lens","light","light_mode","lightbulb","link","list","list_alt","lock","login","logout","looks","memory","menu","mic","mic_off","monitor","more_vert","mouse","mouse_lock_off","music_note","music_off","my_location","nightlight","notes","notifications","notifications_active","notifications_none","notifications_off","opacity","open_in_full","open_in_new","open_with","overview","palette","partly_cloudy_day","pause","person","photo","photo_camera","photo_library","play_arrow","portrait","power_settings_new","public","public_off","query_stats","radio_button_unchecked","rainy","recycling","refresh","remove","remove_circle","restart_alt","restore","rotate_right","rounded_corner","save","schedule","screenshot_monitor","screenshot_region","search","search_off","settings","settings_ethernet","shift","shuffle","skip_next","skip_previous","space_dashboard","speed","sports_esports","square","stack","star","start","step","storage","style","sunny","swap_vert","switch","sync","task_alt","terminal","text_fields","thermostat","timer","title","today","traffic","tune","undo","unfold_less","unfold_more","upload","view_agenda","view_carousel","view_compact","view_module","view_sidebar","visibility","visibility_off","volume_down","volume_off","volume_up","wallpaper","water_drop","web_asset","widgets","wifi","window","workspaces"])

const FINAL_PROPERTY_NAMES = new Set([
    "parent", "data", "children", "resources", "state", "states", "transitions", "focus",
    "activeFocus", "enabled", "visible", "x", "y", "z", "width", "height", "implicitWidth",
    "implicitHeight", "opacity", "scale", "rotation", "transform", "transformOrigin", "clip",
    "layer", "smooth", "antialiasing", "anchors", "left", "right", "top", "bottom",
    "horizontalCenter", "verticalCenter", "baseline", "baselineOffset", "objectName", "id"
])

function makeBattery(overrides) {
    return Object.assign({
        nativePath: "BAT0", model: "BAT0", type: 2, powerSupply: true, isPresent: true, ready: true,
        percentage: 72, state: 2, timeToEmpty: 7200, timeToFull: 0, healthSupported: true,
        healthPercentage: 88, energy: 40, energyCapacity: 50, changeRate: -8,
        iconName: "battery-good-symbolic", isLaptopBattery: true
    }, overrides)
}

function makeDevice(overrides) {
    return Object.assign({
        nativePath: "", model: "", type: 0, powerSupply: false, isPresent: true, ready: true,
        percentage: 0, state: 0, timeToEmpty: 0, timeToFull: 0, healthSupported: false,
        healthPercentage: 0, energy: 0, energyCapacity: 0, changeRate: 0
    }, overrides)
}

function extractFunction(source, name) {
    const start = source.indexOf("function " + name)
    assert.ok(start >= 0, "missing function " + name)
    const end = source.indexOf("\n    }", start)
    assert.ok(end > start, "unterminated function " + name)
    return source.slice(start, end + 6)
}

function assertCovered(key, where) {
    assert.ok(Object.prototype.hasOwnProperty.call(catalog, key) || Object.prototype.hasOwnProperty.call(R.TRANSLATIONS, key),
        "missing translation for " + JSON.stringify(key) + " used by " + where)
}

function feed(state, percent, stateName, onBattery, cfg) {
    return R.stepAlert(state, {percent: percent, state: stateName, onBattery: onBattery},
        cfg || R.config({powerAlerts: true}))
}

test("helpers exist and stay plain Qt 6 QML JS", () => {
    for (const name of [
        "isFiniteNumber", "clamp", "intOption", "listOf", "secondsOf", "percentOf", "chargeFraction",
        "healthOf", "stateKey", "typeLabel", "iconForType", "iconForBattery", "duration", "statusOf",
        "isBatteryLike", "isPeripheralType", "readDevice", "readBattery", "collectBatteries",
        "collectPeripherals", "primaryReading", "normalizeThresholds", "config", "initialAlertState",
        "stepAlert", "profileValue", "profileId", "profileLabel", "profileDescription", "profileIcon",
        "degradationReason", "degradationLabel", "performanceNote", "collectProfiles", "mapHolds"
    ]) assert.equal(typeof R[name], "function", "missing " + name)
    assert.equal(/^\s*\.pragma\b/m.test(jsSource), false)
    assert.equal(/^\s*(?:export|import)\b/m.test(jsSource), false)
    assert.equal(/\beval\s*\(/.test(jsSource), false)
    assert.equal(/\bnew\s+Function\b|\bFunction\s*\(/.test(jsSource), false)
    assert.equal(/Math\.random|Date\.now|setInterval|setTimeout/.test(jsSource), false)
})

test("enum constants follow the local Quickshell UPower/PowerProfiles qmltypes", () => {
    assert.deepEqual(Object.values(R.TYPE).sort((a, b) => a - b),
        Array.from({length: 29}, (_, i) => i))
    assert.equal(R.TYPE.BATTERY, 2)
    assert.equal(R.TYPE.LINE_POWER, 1)
    assert.equal(R.TYPE.UPS, 3)
    assert.equal(R.TYPE.BLUETOOTH_GENERIC, 28)
    assert.deepEqual(copy(R.STATE), {
        UNKNOWN: 0, CHARGING: 1, DISCHARGING: 2, EMPTY: 3, FULLY_CHARGED: 4,
        PENDING_CHARGE: 5, PENDING_DISCHARGE: 6
    })
    assert.deepEqual(copy(R.PROFILE), {POWER_SAVER: 0, BALANCED: 1, PERFORMANCE: 2})
    assert.deepEqual(copy(R.DEGRADATION), {NONE: 0, LAP_DETECTED: 1, HIGH_TEMPERATURE: 2})
    assert.deepEqual(copy(R.PROFILE_IDS), ["power-saver", "balanced", "performance"])
    assert.deepEqual(copy(R.DEFAULTS), {alerts: false, low: 20, critical: 8})
    assert.ok(R.HYSTERESIS > 0 && R.HYSTERESIS < 10)
    assert.equal(R.config({}).hysteresis, R.HYSTERESIS)
})

test("config reads powerAlerts, powerLow and powerCritical defensively", () => {
    for (const key of ["powerAlerts", "powerLow", "powerCritical"])
        assert.ok(jsSource.includes(key), "EnergyReadings.js must read " + key)
    const defaults = copy(R.config({}))
    assert.deepEqual(defaults, {alerts: false, low: 20, critical: 8, hysteresis: R.HYSTERESIS})
    assert.deepEqual(copy(R.config(null)), defaults)
    assert.deepEqual(copy(R.config("broken")), defaults)
    assert.deepEqual(copy(R.config({powerAlerts: true})), Object.assign({}, defaults, {alerts: true}))
    assert.equal(R.config({powerAlerts: false}).alerts, false)
    assert.equal(R.config({powerAlerts: "true"}).alerts, false)
    assert.equal(R.config({powerAlerts: 1}).alerts, false)

    assert.deepEqual(copy(R.config({powerLow: 50, powerCritical: 2, powerAlerts: true})),
        {alerts: true, low: 50, critical: 2, hysteresis: R.HYSTERESIS})
    assert.equal(R.config({powerLow: 1}).low, 3)
    assert.equal(R.config({powerLow: 500}).low, 60)
    assert.equal(R.config({powerLow: 25.6}).low, 26)
    assert.equal(R.config({powerLow: "25"}).low, 20)
    assert.equal(R.config({powerLow: NaN}).low, 20)
    assert.equal(R.config({powerCritical: 0}).critical, 1)
    // The upper critical clamp still yields to the low threshold (default 20).
    assert.equal(R.config({powerCritical: 500}).critical, 19)
    assert.equal(R.config({powerLow: 60, powerCritical: 500}).critical, 59)
    assert.equal(R.config({powerCritical: 2.4}).critical, 2)
    assert.equal(R.config({powerCritical: "8"}).critical, 8)
    // Critical must always stay strictly below low.
    assert.equal(R.config({powerLow: 10, powerCritical: 15}).critical, 9)
    assert.equal(R.config({powerLow: 10, powerCritical: 10}).critical, 9)
    assert.equal(R.config({powerLow: 3, powerCritical: 59}).critical, 2)
    assert.equal(R.config({powerLow: 8, powerCritical: 7}).low, 8)
})

test("percent, fractions, durations and health normalize from UPower doubles", () => {
    assert.equal(R.percentOf(72.4), 72)
    assert.equal(R.percentOf(72.5), 73)
    assert.equal(R.percentOf(0), 0)
    assert.equal(R.percentOf(100), 100)
    assert.equal(R.percentOf(140), 100)
    assert.equal(R.percentOf(-0.1), -1)
    assert.equal(R.percentOf(NaN), -1)
    assert.equal(R.percentOf(Infinity), -1)
    assert.equal(R.percentOf("50"), -1)
    assert.equal(R.percentOf(undefined), -1)

    assert.equal(R.chargeFraction(-1), 0)
    assert.equal(R.chargeFraction(0), 0)
    assert.equal(R.chargeFraction(50), .5)
    assert.equal(R.chargeFraction(100), 1)
    assert.equal(R.chargeFraction(250), 1)
    assert.equal(R.chargeFraction(NaN), 0)

    assert.deepEqual(copy(R.duration(-5)), {key: "", hours: 0, minutes: 0})
    assert.deepEqual(copy(R.duration(0)), {key: "", hours: 0, minutes: 0})
    assert.deepEqual(copy(R.duration(NaN)), {key: "", hours: 0, minutes: 0})
    assert.deepEqual(copy(R.duration(30)), {key: "under-minute", hours: 0, minutes: 0})
    assert.deepEqual(copy(R.duration(59.9)), {key: "under-minute", hours: 0, minutes: 0})
    assert.deepEqual(copy(R.duration(60)), {key: "minutes", hours: 0, minutes: 1})
    assert.deepEqual(copy(R.duration(90)), {key: "minutes", hours: 0, minutes: 2})
    assert.deepEqual(copy(R.duration(1200)), {key: "minutes", hours: 0, minutes: 20})
    assert.deepEqual(copy(R.duration(3599)), {key: "hours", hours: 1, minutes: 0})
    assert.deepEqual(copy(R.duration(3600)), {key: "hours", hours: 1, minutes: 0})
    assert.deepEqual(copy(R.duration(5400)), {key: "hours-minutes", hours: 1, minutes: 30})
    assert.deepEqual(copy(R.duration(86400)), {key: "hours", hours: 24, minutes: 0})

    assert.equal(R.healthOf({healthSupported: true, healthPercentage: 88.4}), 88)
    assert.equal(R.healthOf({healthSupported: true, healthPercentage: 100.6}), 100)
    assert.equal(R.healthOf({healthSupported: true, healthPercentage: 0}), -1)
    assert.equal(R.healthOf({healthSupported: true, healthPercentage: 0.4}), -1)
    assert.equal(R.healthOf({healthSupported: true, healthPercentage: -5}), -1)
    assert.equal(R.healthOf({healthSupported: true, healthPercentage: NaN}), -1)
    assert.equal(R.healthOf({healthSupported: false, healthPercentage: 88}), -1)
    assert.equal(R.healthOf({healthPercentage: 88}), -1)
    assert.equal(R.healthOf(null), -1)
})

test("readDevice normalizes battery fields without mutating the source", () => {
    const source = makeBattery({percentage: 72.4, timeToEmpty: 5400, healthPercentage: 87.6, model: "  BAT0  "})
    const before = JSON.stringify(source)
    const reading = R.readDevice(source, 0)
    assert.equal(JSON.stringify(source), before)
    assert.deepEqual(copy(reading), {
        id: "BAT0", type: 2, typeLabel: "Bateria", model: "BAT0", percent: 72, state: 2,
        stateKey: "discharging", charging: false, discharging: true, timeToEmpty: 5400,
        timeToFull: -1, healthPercent: 88, energy: 40, energyCapacity: 50, changeRate: -8,
        ready: true, icon: "battery_full"
    })

    const charging = R.readBattery(makeBattery({state: 1}), 0)
    assert.equal(charging.charging, true)
    assert.equal(charging.discharging, false)
    assert.equal(charging.stateKey, "charging")
    assert.equal(charging.icon, "bolt")
    assert.equal(R.iconForBattery(charging), "bolt")
    assert.equal(R.readBattery(makeBattery({state: 5}), 0).icon, "bolt")
    assert.equal(R.readBattery(makeBattery({state: 5}), 0).stateKey, "pending-charge")
    assert.equal(R.readBattery(makeBattery({state: 4}), 0).icon, "battery_full")
    assert.equal(R.readBattery(makeBattery({state: 4}), 0).stateKey, "full")

    // Missing, negative or non-numeric UPower fields degrade honestly.
    const sparse = R.readBattery(makeBattery({
        percentage: undefined, timeToEmpty: -3, timeToFull: NaN, state: 42,
        healthSupported: false, energy: undefined, energyCapacity: "60", changeRate: null,
        ready: false, model: "   ", nativePath: ""
    }), 2)
    assert.equal(sparse.id, "device-2")
    assert.equal(sparse.model, "")
    assert.equal(sparse.percent, -1)
    assert.equal(sparse.stateKey, "unknown")
    assert.equal(sparse.timeToEmpty, -1)
    assert.equal(sparse.timeToFull, -1)
    assert.equal(sparse.healthPercent, -1)
    assert.equal(sparse.energy, -1)
    assert.equal(sparse.energyCapacity, -1)
    assert.equal(sparse.changeRate, 0)
    assert.equal(sparse.ready, false)

    assert.equal(R.readDevice(null), null)
    assert.equal(R.readDevice("BAT0"), null)
    assert.equal(R.readBattery(makeBattery({isPresent: false}), 0), null)
    assert.equal(R.readDevice(makeBattery({isPresent: false}), 0), null)
    const line = R.readDevice(makeDevice({nativePath: "AC", type: 1, powerSupply: true}), 0)
    assert.equal(line.typeLabel, "Fonte de energia")
    assert.equal(line.icon, "power_settings_new")
    assert.equal(R.readBattery(makeDevice({nativePath: "AC", type: 1}), 0), null)
    const empty = R.readDevice({}, 0)
    assert.equal(empty.type, 0)
    assert.equal(empty.percent, -1)
    assert.equal(empty.id, "device-0")
})

test("device collections keep present batteries, peripherals and a primary fallback", () => {
    const ac = makeDevice({nativePath: "AC", type: 1, powerSupply: true})
    const bat0 = makeBattery({nativePath: "BAT0", model: "BAT0", percentage: 64})
    const bat1 = makeBattery({nativePath: "BAT1", model: "BAT1", percentage: undefined, state: 0})
    const hidden = makeBattery({nativePath: "BAT2", isPresent: false, percentage: 99})
    const mouse = makeDevice({nativePath: "hid-mouse", model: "Mouse Sem Fio", type: 5, percentage: 80.2, state: 2})
    const keyboard = makeDevice({nativePath: "hid-kbd", model: "Teclado", type: 6, percentage: undefined})
    const headset = makeDevice({nativePath: "hid-hs", model: "Headset", type: 17, percentage: 50, isPresent: false})
    const phone = makeDevice({nativePath: "hid-phone", model: "", type: 8, percentage: 45, state: 1})
    const unknown = makeDevice({nativePath: "hid-x", model: "Mistério", type: 0, percentage: 30})
    const ups = makeDevice({nativePath: "ups0", model: "Nobreak", type: 3, percentage: 100, state: 4})
    const input = [ac, bat0, bat1, hidden, mouse, keyboard, headset, phone, unknown, ups]
    const before = JSON.stringify(input)

    const batteries = R.collectBatteries(input)
    assert.deepEqual(copy(batteries.map(b => b.id)), ["BAT0", "BAT1"])
    assert.deepEqual(copy(batteries.map(b => b.percent)), [64, -1])

    const peripherals = R.collectPeripherals(input)
    assert.deepEqual(copy(peripherals.map(p => p.id)), ["hid-mouse", "hid-kbd", "hid-phone", "ups0"])
    assert.deepEqual(copy(peripherals.map(p => p.percent)), [80, -1, 45, 100])
    assert.equal(peripherals[0].icon, "mouse")
    assert.equal(peripherals[1].icon, "keyboard")
    assert.equal(peripherals[2].icon, "devices")
    assert.equal(peripherals[2].stateKey, "charging")
    assert.equal(peripherals[2].charging, true)
    assert.equal(peripherals[2].typeLabel, "Celular")
    assert.equal(peripherals[3].typeLabel, "Nobreak")
    assert.equal(JSON.stringify(input), before, "collections must not mutate UPower devices")

    assert.deepEqual(copy(R.collectBatteries(null)), [])
    assert.deepEqual(copy(R.collectBatteries("x")), [])
    assert.deepEqual(copy(R.collectPeripherals(undefined)), [])
    // QObjectList-like array-likes are accepted.
    assert.deepEqual(copy(R.collectBatteries({length: 2, 0: mouse, 1: bat0}).map(b => b.id)), ["BAT0"])
    assert.deepEqual(copy(R.collectPeripherals({length: 2, 0: mouse, 1: bat0}).map(p => p.id)), ["hid-mouse"])

    assert.equal(R.primaryReading(bat1, input).id, "BAT1")
    assert.equal(R.primaryReading(ac, input).id, "BAT0")
    assert.equal(R.primaryReading(null, input).id, "BAT0")
    assert.equal(R.primaryReading(hidden, input).id, "BAT0")
    assert.equal(R.primaryReading(mouse, input).id, "BAT0")
    assert.equal(R.primaryReading(null, [ac, mouse, unknown]), null)
    assert.equal(R.primaryReading(ups, []).id, "ups0")
    assert.equal(R.primaryReading(ups, []).typeLabel, "Nobreak")
    assert.equal(R.primaryReading(undefined, undefined), null)
})

test("statusOf covers charging with time, remaining time and idle states", () => {
    const bat = (overrides) => R.readBattery(makeBattery(overrides), 0)
    assert.deepEqual(copy(R.statusOf(null, true)), {key: "", seconds: -1})
    assert.deepEqual(copy(R.statusOf({percent: -1, state: 1}, false)), {key: "", seconds: -1})
    assert.deepEqual(copy(R.statusOf(bat({state: 1, timeToFull: 5400}), false)), {key: "charging-time", seconds: 5400})
    assert.deepEqual(copy(R.statusOf(bat({state: 1, timeToFull: 0}), false)), {key: "charging", seconds: -1})
    assert.deepEqual(copy(R.statusOf(bat({state: 1, timeToFull: 42}), false)), {key: "charging-time", seconds: 42})
    assert.deepEqual(copy(R.statusOf(bat({state: 5, timeToFull: 900}), false)), {key: "pending-charge", seconds: -1})
    assert.deepEqual(copy(R.statusOf(bat({state: 4, timeToEmpty: 900}), false)), {key: "full", seconds: -1})
    assert.deepEqual(copy(R.statusOf(bat({state: 3, timeToEmpty: 900}), true)), {key: "empty", seconds: -1})
    assert.deepEqual(copy(R.statusOf(bat({state: 2, timeToEmpty: 3660}), true)), {key: "discharging-time", seconds: 3660})
    assert.deepEqual(copy(R.statusOf(bat({state: 2, timeToEmpty: 0}), true)), {key: "discharging", seconds: -1})
    assert.deepEqual(copy(R.statusOf(bat({state: 6, timeToEmpty: 900}), true)), {key: "pending-discharge", seconds: -1})
    assert.deepEqual(copy(R.statusOf(bat({state: 0}), true)), {key: "on-battery", seconds: -1})
    assert.deepEqual(copy(R.statusOf(bat({state: 0}), false)), {key: "plugged", seconds: -1})
    assert.deepEqual(copy(R.statusOf(bat({state: 0}), undefined)), {key: "unknown", seconds: -1})
})

test("state keys follow UPowerDeviceState enum order", () => {
    assert.deepEqual([0, 1, 2, 3, 4, 5, 6, 7, 8].map(R.stateKey), [
        "unknown", "charging", "discharging", "empty", "full", "pending-charge",
        "pending-discharge", "unknown", "unknown"
    ])
    assert.equal(R.isBatteryLike(2), true)
    assert.equal(R.isBatteryLike(3), true)
    assert.equal(R.isBatteryLike(1), false)
    assert.equal(R.isBatteryLike(5), false)
    assert.equal(R.isPeripheralType(3), true)
    assert.equal(R.isPeripheralType(28), true)
    assert.equal(R.isPeripheralType(2), false)
    assert.equal(R.isPeripheralType(1), false)
    assert.equal(R.isPeripheralType(0), false)
    assert.equal(R.isPeripheralType(29), false)
    assert.equal(R.isPeripheralType("5"), false)

    const expected = {
        0: "Dispositivo", 1: "Fonte de energia", 2: "Bateria", 3: "Nobreak", 4: "Monitor",
        5: "Mouse", 6: "Teclado", 8: "Celular", 9: "Reprodutor de mídia", 11: "Computador",
        12: "Controle de jogo", 17: "Fone de ouvido", 18: "Caixa de som", 21: "Áudio", 25: "Câmera"
    }
    for (let type = 0; type <= 28; ++type) {
        const label = R.typeLabel(type)
        assert.equal(typeof label, "string")
        assert.ok(label.length > 0, "label for type " + type)
        assertCovered(label, "typeLabel(" + type + ")")
        const icon = R.iconForType(type, null)
        assert.ok(GLYPHS.has(icon), "icon " + icon + " for type " + type + " must be a bundled glyph")
    }
    for (const [type, label] of Object.entries(expected)) assert.equal(R.typeLabel(Number(type)), label)
    assert.equal(R.typeLabel(99), "Dispositivo")
    assert.equal(R.typeLabel(-1), "Dispositivo")
    assert.equal(R.typeLabel("5"), "Dispositivo")
    assert.equal(R.iconForType(99, null), "devices")
    assert.equal(R.iconForType(5, null), "mouse")
    assert.equal(R.iconForType(6, null), "keyboard")
    assert.equal(R.iconForType(12, null), "sports_esports")
    assert.equal(R.iconForType(28, null), "devices")
    assert.equal(R.iconForType(2, {state: 1}), "bolt")
    assert.equal(R.iconForType(2, {state: 0}), "battery_full")
    assert.equal(R.iconForBattery(null), "battery_full")
    for (const icon of Object.values(R.TYPE_ICONS)) assert.ok(GLYPHS.has(icon), "TYPE_ICONS glyph " + icon)
})

test("power profiles map to PowerProfile order, labels and degradation notices", () => {
    assert.equal(R.profileValue(0), 0)
    assert.equal(R.profileValue(1), 1)
    assert.equal(R.profileValue(2), 2)
    assert.equal(R.profileValue("power-saver"), 0)
    assert.equal(R.profileValue("balanced"), 1)
    assert.equal(R.profileValue("performance"), 2)
    assert.equal(R.profileValue(" Balanced "), 1)
    assert.equal(R.profileValue("saver"), 0)
    assert.equal(R.profileValue(3), -1)
    assert.equal(R.profileValue(-1), -1)
    assert.equal(R.profileValue(1.5), -1)
    assert.equal(R.profileValue("turbo"), -1)
    assert.equal(R.profileValue(null), -1)
    assert.equal(R.profileValue(undefined), -1)
    assert.equal(R.profileId(0), "power-saver")
    assert.equal(R.profileId(1), "balanced")
    assert.equal(R.profileId(2), "performance")
    assert.equal(R.profileId(9), "")
    assert.equal(R.profileLabel(0), "Economia de energia")
    assert.equal(R.profileLabel(1), "Equilibrado")
    assert.equal(R.profileLabel(2), "Desempenho")
    assert.equal(R.profileLabel("balanced"), "Equilibrado")
    assert.equal(R.profileLabel(9), "")
    assert.equal(R.profileDescription(0), "Reduz o desempenho para economizar bateria.")
    assert.equal(R.profileDescription(1), "Equilibra desempenho e consumo de energia.")
    assert.equal(R.profileDescription(2), "Prioriza o desempenho máximo.")
    assert.equal(R.profileDescription(9), "")
    assert.deepEqual(copy([0, 1, 2].map(R.profileIcon)), ["power_settings_new", "tune", "bolt"])
    assert.equal(R.profileIcon(9), "")

    const full = copy(R.collectProfiles(1, true))
    assert.deepEqual(full.map(p => p.value), [0, 1, 2])
    assert.deepEqual(full.map(p => p.id), ["power-saver", "balanced", "performance"])
    assert.deepEqual(full.map(p => p.label), ["Economia de energia", "Equilibrado", "Desempenho"])
    assert.deepEqual(full.map(p => p.description), [
        "Reduz o desempenho para economizar bateria.",
        "Equilibra desempenho e consumo de energia.",
        "Prioriza o desempenho máximo."
    ])
    assert.deepEqual(full.map(p => p.icon), ["power_settings_new", "tune", "bolt"])
    assert.deepEqual(full.map(p => p.selected), [false, true, false])
    assert.deepEqual(full.map(p => p.available), [true, true, true])
    for (const icon of full.map(p => p.icon)) assert.ok(GLYPHS.has(icon))

    const degraded = copy(R.collectProfiles(0, false))
    assert.deepEqual(degraded.map(p => p.available), [true, true, false])
    assert.deepEqual(degraded.map(p => p.selected), [true, false, false])
    // Performance already active still reads as selected even if the daemon stops advertising it.
    const active = copy(R.collectProfiles(2, false))
    assert.deepEqual(active.map(p => p.available), [true, true, true])
    assert.deepEqual(active.map(p => p.selected), [false, false, true])
    assert.deepEqual(copy(R.collectProfiles(-1, false)).map(p => p.selected), [false, false, false])

    assert.equal(R.degradationReason(undefined), 0)
    assert.equal(R.degradationReason(NaN), 0)
    assert.equal(R.degradationReason(-1), 0)
    assert.equal(R.degradationReason(0), 0)
    assert.equal(R.degradationReason(1), 1)
    assert.equal(R.degradationReason(2), 2)
    assert.equal(R.degradationReason(7), 7)
    assert.equal(R.degradationReason("2"), 0)

    assert.equal(R.degradationLabel(0), "")
    assert.equal(R.degradationLabel(1), "Desempenho limitado: laptop no colo detectado.")
    assert.equal(R.degradationLabel(2), "Desempenho limitado: temperatura alta.")
    assert.equal(R.degradationLabel(7), "Desempenho limitado pelo sistema.")
    assert.equal(R.degradationLabel("1"), "")
    assert.equal(R.performanceNote(true, 0), "")
    assert.equal(R.performanceNote(true, 2), "")
    assert.equal(R.performanceNote(false, 0), "Este computador não oferece o perfil de desempenho.")
    assert.equal(R.performanceNote(false, 1), "O perfil de desempenho está indisponível no momento.")
    assert.equal(R.performanceNote(false, 7), "O perfil de desempenho está indisponível no momento.")

    const holds = copy(R.mapHolds([
        {profile: 1, applicationId: " org.gnome.Settings ", reason: ""},
        {profile: 2, applicationId: "", reason: "game"},
        null,
        {profile: 9, applicationId: "x", reason: ""}
    ]))
    assert.deepEqual(holds, [
        {profile: "balanced", profileLabel: "Equilibrado", applicationId: "org.gnome.Settings", reason: ""},
        {profile: "performance", profileLabel: "Desempenho", applicationId: "", reason: "game"},
        {profile: "", profileLabel: "", applicationId: "x", reason: ""}
    ])
    assert.deepEqual(copy(R.mapHolds(null)), [])
    assert.deepEqual(copy(R.mapHolds({length: 1, 0: {profile: 0}})),
        [{profile: "power-saver", profileLabel: "Economia de energia", applicationId: "", reason: ""}])
})

test("low alert fires once per crossing and re-arms only after hysteresis", () => {
    const cfg = R.config({powerAlerts: true})
    assert.deepEqual(copy(R.initialAlertState()), {lowLatched: false, criticalLatched: false})
    assert.notEqual(R.initialAlertState(), R.initialAlertState())
    let state = R.initialAlertState()
    const steps = [
        [25, ""], [20, "low"], [19, ""], [18, ""], [17, ""], [16, ""], [22, ""],
        [19, ""], [15, ""], [22, ""], [23, ""], [22, ""], [20, "low"], [19, ""]
    ]
    for (const [percent, expected] of steps) {
        const before = JSON.stringify(state)
        const step = feed(state, percent, R.STATE.DISCHARGING, true, cfg)
        assert.equal(JSON.stringify(state), before, "stepAlert must not mutate previous state")
        state = step.state
        assert.equal(step.fire, expected, "percent " + percent)
    }
    // 22 is above low (20) but below low + hysteresis (23), so it must not re-arm.
    let held = R.stepAlert(R.initialAlertState(), {percent: 20, state: 2, onBattery: true}, cfg)
    assert.equal(held.fire, "low")
    held = R.stepAlert(held.state, {percent: 22, state: 2, onBattery: true}, cfg)
    assert.equal(held.fire, "")
    assert.equal(held.state.lowLatched, true)
    held = R.stepAlert(held.state, {percent: 23, state: 2, onBattery: true}, cfg)
    assert.equal(held.fire, "")
    assert.equal(held.state.lowLatched, false)
})

test("critical alert fires once per crossing and supersedes low while descending", () => {
    const cfg = R.config({powerAlerts: true})
    let state = R.initialAlertState()
    const steps = [
        [25, ""], [20, "low"], [9, ""], [8, "critical"], [7, ""], [8, ""], [10, ""],
        [11, ""], [10, ""], [8, "critical"], [7, ""], [22, ""], [23, ""], [19, "low"], [7, "critical"]
    ]
    for (const [percent, expected] of steps) {
        const step = feed(state, percent, R.STATE.DISCHARGING, true, cfg)
        state = step.state
        assert.equal(step.fire, expected, "percent " + percent)
    }
    // Starting below critical fires only critical, and low stays latched until its own hysteresis.
    let step = feed(R.initialAlertState(), 5, R.STATE.DISCHARGING, true, cfg)
    assert.equal(step.fire, "critical")
    assert.deepEqual(copy(step.state), {lowLatched: true, criticalLatched: true})
    assert.equal(feed(step.state, 5, R.STATE.DISCHARGING, true, cfg).fire, "")
    step = feed(step.state, 12, R.STATE.DISCHARGING, true, cfg)
    assert.equal(step.fire, "")
    assert.deepEqual(copy(step.state), {lowLatched: true, criticalLatched: false})
    assert.equal(feed(step.state, 7, R.STATE.DISCHARGING, true, cfg).fire, "critical")
    step = feed(step.state, 23, R.STATE.DISCHARGING, true, cfg)
    assert.equal(step.fire, "")
    assert.deepEqual(copy(step.state), {lowLatched: false, criticalLatched: false})
    assert.equal(feed(step.state, 19, R.STATE.DISCHARGING, true, cfg).fire, "low")
})

test("charging, full charge or AC power reset the latches without notifying", () => {
    const cfg = R.config({powerAlerts: true})
    let step = feed(R.initialAlertState(), 19, R.STATE.DISCHARGING, true, cfg)
    assert.equal(step.fire, "low")
    assert.equal(feed(step.state, 18, R.STATE.DISCHARGING, true, cfg).fire, "")
    for (const stateCode of [R.STATE.CHARGING, R.STATE.PENDING_CHARGE, R.STATE.FULLY_CHARGED]) {
        const reset = feed({lowLatched: true, criticalLatched: true}, 5, stateCode, true, cfg)
        assert.equal(reset.fire, "")
        assert.deepEqual(copy(reset.state), {lowLatched: false, criticalLatched: false})
    }
    const ac = feed({lowLatched: true, criticalLatched: true}, 5, R.STATE.UNKNOWN, false, cfg)
    assert.equal(ac.fire, "")
    assert.deepEqual(copy(ac.state), {lowLatched: false, criticalLatched: false})

    // Plugging in resets, so unplugging at 18% is a fresh low crossing.
    let plugged = feed(step.state, 18, R.STATE.CHARGING, false, cfg)
    assert.deepEqual(copy(plugged.state), {lowLatched: false, criticalLatched: false})
    const unplugged = feed(plugged.state, 18, R.STATE.DISCHARGING, true, cfg)
    assert.equal(unplugged.fire, "low")
    assert.equal(feed(unplugged.state, 7, R.STATE.DISCHARGING, true, cfg).fire, "critical")
    // Unknown state with AC online and with the battery flag are both respected.
    assert.equal(feed({lowLatched: true, criticalLatched: true}, 7, R.STATE.UNKNOWN, false, cfg).fire, "")
    assert.equal(feed({lowLatched: false, criticalLatched: false}, 7, R.STATE.UNKNOWN, true, cfg).fire, "critical")
    // An invalid reading in charging state still resets latches.
    assert.deepEqual(copy(feed({lowLatched: true, criticalLatched: true}, NaN, R.STATE.CHARGING, true, cfg).state),
        {lowLatched: false, criticalLatched: false})
})

test("unknown states and invalid samples hold the latches", () => {
    const cfg = R.config({powerAlerts: true})
    let step = feed(R.initialAlertState(), 19, R.STATE.DISCHARGING, true, cfg)
    assert.equal(step.fire, "low")
    const latched = copy(step.state)
    // Unknown state without an onBattery flag, invalid percentages and null samples never fire.
    for (const sample of [
        {percent: 19, state: R.STATE.UNKNOWN, onBattery: undefined},
        {percent: 10, state: R.STATE.UNKNOWN},
        {percent: NaN, state: R.STATE.DISCHARGING, onBattery: true},
        {percent: -5, state: R.STATE.DISCHARGING, onBattery: true},
        {percent: 150, state: R.STATE.DISCHARGING, onBattery: true},
        null, undefined, "x"
    ]) {
        const held = R.stepAlert(step.state, sample, cfg)
        assert.equal(held.fire, "", JSON.stringify(sample))
        assert.deepEqual(copy(held.state), latched, JSON.stringify(sample))
    }
    // Still latched when discharging resumes, then re-arms after hysteresis.
    assert.equal(feed(step.state, 19, R.STATE.DISCHARGING, true, cfg).fire, "")
    step = feed(step.state, 23, R.STATE.DISCHARGING, true, cfg)
    assert.equal(step.fire, "")
    assert.equal(feed(step.state, 19, R.STATE.DISCHARGING, true, cfg).fire, "low")
    // Empty and PendingDischarge count as discharging zones when no AC flag overrides them.
    assert.equal(feed(R.initialAlertState(), 5, R.STATE.EMPTY, undefined, cfg).fire, "critical")
    assert.equal(feed(R.initialAlertState(), 19, R.STATE.PENDING_DISCHARGE, undefined, cfg).fire, "low")
    // An explicit AC-online flag always wins and resets instead.
    assert.equal(feed({lowLatched: true, criticalLatched: true}, 5, R.STATE.EMPTY, false, cfg).fire, "")
    assert.deepEqual(copy(feed({lowLatched: true, criticalLatched: true}, 5, R.STATE.EMPTY, false, cfg).state),
        {lowLatched: false, criticalLatched: false})
})

test("custom thresholds apply and stepAlert normalizes inverted limits", () => {
    const cfg = R.config({powerAlerts: true, powerLow: 30, powerCritical: 10})
    let state = R.initialAlertState()
    const steps = [[31, ""], [30, "low"], [29, ""], [11, ""], [10, "critical"], [9, ""],
        [12, ""], [13, ""], [10, "critical"], [32, ""], [33, ""], [30, "low"]]
    for (const [percent, expected] of steps) {
        const step = feed(state, percent, R.STATE.DISCHARGING, true, cfg)
        state = step.state
        assert.equal(step.fire, expected, "percent " + percent)
    }
    // Raw thresholds passed directly are normalized the same way as config().
    const raw = {low: 10, critical: 15, hysteresis: 2}
    let rawStep = feed(R.initialAlertState(), 9, R.STATE.DISCHARGING, true, raw)
    assert.equal(rawStep.fire, "critical")
    rawStep = feed(rawStep.state, 11, R.STATE.DISCHARGING, true, raw)
    assert.equal(rawStep.state.criticalLatched, false)
    // stepAlert reports the crossing; the service decides whether to notify.
    assert.equal(R.config({powerAlerts: false, powerLow: 30, powerCritical: 10}).alerts, false)
    assert.equal(feed(R.initialAlertState(), 5, R.STATE.DISCHARGING, true,
        R.config({powerAlerts: false, powerLow: 30, powerCritical: 10})).fire, "critical")
})

test("EnergyService.qml keeps the Scope contract and verified-session guards", () => {
    const imports = [...serviceSource.matchAll(/^\s*import\s+(.+)$/gm)].map(m => m[1].trim())
    assert.deepEqual(imports, ["QtQuick", "Quickshell", "Quickshell.Services.UPower", "\"EnergyReadings.js\" as Readings"])
    assert.match(serviceSource, /^Scope\s*\{/m)
    assert.match(serviceSource, /\brequired\s+property\s+var\s+tools\b/)
    assert.match(serviceSource, /readonly property bool desktop: tools\?\.services\?\.desktop === true/)
    assert.match(serviceSource, /readonly property var battery: desktop \? UPower\.displayDevice : null/)
    assert.match(serviceSource, /readonly property bool visibleBattery: primary !== null/)
    assert.match(serviceSource, /readonly property int percent: primary \? primary\.percent : -1/)
    assert.match(serviceSource, /readonly property string modeLabel: statusLabel\(primary\)/)
    assert.match(serviceSource, /readonly property var batteries: \{/)
    assert.match(serviceSource, /readonly property var peripherals: \{/)
    assert.match(serviceSource, /readonly property var profileOptions:/)
    assert.match(serviceSource, /readonly property int lowThreshold: alertConfig\.low/)
    assert.match(serviceSource, /readonly property int criticalThreshold: alertConfig\.critical/)
    assert.match(serviceSource, /readonly property bool alertsEnabled: alertConfig\.alerts === true/)
    assert.match(serviceSource, /readonly property var alertConfig: Readings\.config\(prefs \? prefs\.setup : null\)/)

    // No side-effectful or simulated constructs.
    for (const forbidden of [
        /\bProcess\s*\{/, /\bTimer\s*\{/, /\bIpcHandler\b/, /\bPanelWindow\b/, /\bShellRoot\b/,
        /\bexecDetached\b/, /\bComponent\.onCompleted\b/, /Math\.random/, /Date\.now/,
        /\b(fake|mock|demo|fixture|simulate|simulation)\b/i
    ]) assert.equal(forbidden.test(serviceSource), false, "forbidden construct " + forbidden)

    // System singletons are never touched without the verified desktop flag.
    const lines = serviceSource.split("\n")
    let guarded = 0
    for (const line of lines) {
        if (!/\b(?:UPower|PowerProfiles)\b/.test(line)) continue
        if (/^\s*import\s+/.test(line) || /^\s*\/\//.test(line)) continue
        if (/desktop\s*\?/.test(line)) { guarded += 1; continue }
        if (/PowerProfiles\.profile\s*=\s*value\s*$/.test(line)) continue
        assert.fail("unguarded system singleton access: " + line.trim())
    }
    assert.ok(guarded >= 8, "expected guarded UPower/PowerProfiles reads")
    assert.equal(/\bUPower\b/.test(panelSource), false)
    assert.equal(/\bPowerProfiles\b/.test(panelSource), false)

    // The single profile write lives inside selectProfile, after the canChange guard.
    const writes = [...serviceSource.matchAll(/PowerProfiles\.profile\s*=[^=]/g)]
    assert.equal(writes.length, 1, "exactly one profile write")
    const selectBody = extractFunction(serviceSource, "selectProfile")
    assert.ok(selectBody.includes("PowerProfiles.profile = value"), "profile write belongs to selectProfile")
    assert.match(selectBody, /function selectProfile\(input: var\): bool \{\s*if \(!canChange\) return false/)
    assert.match(selectBody, /if \(value === Readings\.PROFILE\.PERFORMANCE && !hasPerformanceProfile\) return false/)
    assert.match(serviceSource, /readonly property bool canChange: desktop && tools\?\.services\?\.canChange === true && !locked/)
    assert.match(serviceSource, /readonly property bool locked: !!\(host && host\.guard && \(host\.guard\.locked \|\| host\.guard\.secure\)\)/)
    // No automatic profile selection on any property change handler.
    for (const line of lines)
        if (/^\s*on[A-Z]\w*\s*:/.test(line) || /^\s*function on[A-Z]\w*/.test(line))
            assert.equal(/PowerProfiles\.profile\s*=/.test(line), false, "automatic profile change: " + line.trim())

    // Alerts only go through tools.host.notices.feedback in an unlocked verified session.
    const alertsBody = extractFunction(serviceSource, "evaluateAlerts")
    assert.match(alertsBody, /Readings\.stepAlert\(alertState, \{/)
    assert.match(alertsBody, /alertState = step\.state/)
    assert.match(alertsBody, /if \(!step\.fire \|\| !alertsEnabled \|\| !canNotify\) return/)
    assert.match(alertsBody, /const notices = tools && tools\.host \? tools\.host\.notices : null/)
    assert.match(alertsBody, /typeof notices\.feedback !== "function"/)
    assert.equal((alertsBody.match(/notices\.feedback\(/g) || []).length, 2)
    assert.equal((serviceSource.match(/\.feedback\(/g) || []).length, 2)
    assert.equal((serviceSource.match(/notices\.feedback\(/g) || []).length, 2)
    assert.match(serviceSource, /readonly property bool canNotify: desktop && !locked/)
    assert.match(serviceSource, /onPrimaryChanged: evaluateAlerts\(\)/)
    assert.match(serviceSource, /const _ac = onBattery \/\/ AC transitions also re-evaluate alerts/)
    assert.equal(/onOnBatteryChanged/.test(serviceSource), false)

    // Connections only observe the same verified, desktop-gated objects.
    const targets = [...serviceSource.matchAll(/^\s*target:\s*(.+)$/gm)].map(m => m[1].trim())
    assert.equal(targets.length, 2)
    for (const target of targets) assert.match(target, /^service\.desktop\s*\?/)
    for (const handler of ["onPercentageChanged", "onStateChanged", "onTimeToEmptyChanged",
        "onTimeToFullChanged", "onHealthPercentageChanged", "onHealthSupportedChanged",
        "onIsPresentChanged", "onReadyChanged", "onValuesChanged"]) {
        assert.ok(serviceSource.includes("function " + handler + "()"), "missing " + handler)
    }

    // QML custom property names must not collide with final built-in names.
    const declared = [...(serviceSource + "\n" + panelSource).matchAll(
        /\bproperty\s+(?:readonly\s+)?(?:var|bool|int|real|string|color)\s+(\w+)/g)].map(m => m[1])
    assert.ok(declared.length > 10)
    for (const name of declared) assert.equal(FINAL_PROPERTY_NAMES.has(name), false, "final property name " + name)
})

test("EnergyPanel.qml keeps the QuickControls detail-panel contract", () => {
    const imports = [...panelSource.matchAll(/^\s*import\s+(.+)$/gm)].map(m => m[1].trim())
    assert.deepEqual(imports, ["QtQuick", "QtQuick.Controls as Controls", "QtQuick.Layouts", "\"EnergyReadings.js\" as Readings"])
    assert.match(panelSource, /^Item\s*\{/m)
    assert.match(panelSource, /\bobjectName:\s*"energy-panel"/)
    assert.match(panelSource, /\brequired\s+property\s+var\s+tools\b/)
    assert.match(panelSource, /\bsignal back\(\)/)
    assert.match(panelSource, /\bimplicitWidth:\s*448\b/)
    assert.match(panelSource, /\bimplicitHeight:\s*582\b/)
    assert.match(panelSource, /readonly property var energy: tools \? tools\.energy : null/)
    assert.match(panelSource, /readonly property bool serviceReady: !!energy && energy\.desktop === true/)
    assert.match(panelSource, /readonly property bool canChange: serviceReady && energy\.canChange === true/)

    // enter() focuses the back button; Escape/Back/Backspace also return.
    assert.match(panelSource, /function enter\(\): void \{\s*backButton\.forceActiveFocus\(Qt\.TabFocusReason\)/)
    assert.match(panelSource, /id:\s*backButton\s*\n\s*objectName:\s*"energy-back"\s*\n\s*symbol:\s*"arrow_back"\s*\n\s*title:\s*I18n\.t\("Voltar"\)\s*\n\s*onClicked:\s*panel\.back\(\)/)
    assert.match(panelSource, /Keys\.onPressed:\s*event => key\(event\)/)
    assert.match(panelSource, /if \(pressed === Qt\.Key_Escape \|\| pressed === Qt\.Key_Back \|\| pressed === Qt\.Key_Backspace\) \{\s*event\.accepted = true\s*back\(\)\s*return\s*\}/)
    assert.match(panelSource, /pressed === Qt\.Key_Down \|\| pressed === Qt\.Key_Up/)
    assert.match(panelSource, /pressed === Qt\.Key_Tab \|\| pressed === Qt\.Key_Backtab/)
    assert.match(panelSource, /function cycleFocus\(delta: int\): bool \{/)
    assert.match(panelSource, /const ring = \[backButton\]\.concat\(profiles, \[closeButton\]\)/)
    assert.match(panelSource, /if \(profiles\.includes\(next\)\) reveal\(next\)/)
    assert.match(panelSource, /next\.forceActiveFocus\(Qt\.TabFocusReason\)/)
    assert.equal((panelSource.match(/Keys\.onReturnPressed: click\(\)/g) || []).length, 2)
    assert.equal((panelSource.match(/Keys\.onEnterPressed: click\(\)/g) || []).length, 2)
    assert.equal((panelSource.match(/focusPolicy: Qt\.StrongFocus/g) || []).length, 2)
    assert.match(panelSource, /Accessible\.checkable: true/)
    assert.match(panelSource, /Accessible\.checked: chosen/)
    assert.match(panelSource, /onClicked: if \(entry\) panel\.select\(entry\.id\)/)
    assert.equal((panelSource.match(/\.selectProfile\(/g) || []).length, 1)
    const selectBody = extractFunction(panelSource, "select")
    assert.match(selectBody, /if \(!serviceReady \|\| !canChange \|\| !energy\) return/)
    assert.ok(selectBody.includes("energy.selectProfile(id)"))
    assert.match(panelSource, /objectName:\s*"energy-close"[\s\S]{0,180}onClicked:\s*if \(panel\.tools\) panel\.tools\.dismiss\(\)/)

    // Theme surface follows the five controlsTheme skins like AudioMixer.
    assert.match(panelSource, /DesktopSurface \{\s*id: skin\s*theme: panel\.theme\s*name: panel\.prefs \? panel\.prefs\.controlsTheme : "material"\s*\}/)
    assert.match(panelSource, /readonly property var style: skin\.ui/)
    for (const skin of ["skin.material", "skin.mac", "skin.win", "skin.ubuntu", "skin.curve", "skin.buttonRadius"])
        assert.ok(panelSource.includes(skin), "missing skin hook " + skin)

    // Scrollable body.
    assert.match(panelSource, /Flickable \{\s*id: scrollArea/)
    assert.match(panelSource, /clip: true/)
    assert.match(panelSource, /boundsBehavior: Flickable\.StopAtBounds/)
    assert.match(panelSource, /flickableDirection: Flickable\.VerticalFlick/)
    assert.match(panelSource, /Controls\.ScrollBar\.vertical: Controls\.ScrollBar \{ policy: Controls\.ScrollBar\.AsNeeded \}/)
    assert.match(panelSource, /contentWidth: width/)
    assert.match(panelSource, /contentHeight: body\.implicitHeight \+ 4/)

    // Required states and sections.
    for (const literal of [
        "Energia indisponível", "O estado da bateria e os perfis de energia só ficam disponíveis em uma sessão verificada do desktop.",
        "Sem bateria", "Nenhuma bateria foi encontrada nesta sessão. Os perfis de energia continuam disponíveis.",
        "Saúde da bateria", "Perfis de energia", "Perfis de energia bloqueados",
        "Desbloqueie a tela e saia do editor para trocar o perfil de energia.",
        "Dispositivos periféricos", "Baterias", "Bateria %1"
    ]) assert.ok(panelSource.includes("I18n.t(" + JSON.stringify(literal)), "missing state copy " + literal)

    for (const forbidden of [
        /\bProcess\s*\{/, /\bTimer\s*\{/, /\bIpcHandler\b/, /\bPanelWindow\b/, /\bShellRoot\b/,
        /\bexecDetached\b/, /\bMouseArea\b/, /\bConnections\s*\{/, /\bQuickshell\b/,
        /\bPipewire\b/, /\bBluetooth\b/, /\bNetworking\b/, /\bPowerProfiles\b/, /\bUPower\b/,
        /Math\.random/, /Date\.now/, /\b(fake|mock|demo|fixture|simulate|simulation)\b/i
    ]) assert.equal(forbidden.test(panelSource), false, "forbidden construct " + forbidden)

    // No raw caption literals: visible strings go through I18n.t or bindings;
    // literal `text:` strings are only bundled glyph ligatures.
    for (const match of panelSource.matchAll(/\b(text|title|label|headline|detail|caption|placeholderText|Accessible\.(?:name|description))\s*:\s*"((?:[^"\\]|\\.)*)"/g)) {
        if (match[1] === "text" && GLYPHS.has(match[2])) continue
        if (match[2] === "") continue // default empty property value, never visible copy
        assert.fail("raw visible string literal: " + match[0])
    }
    assert.equal(/\bQt\.format(?:Time|Date)\b/.test(panelSource), false)
})

test("only bundled glyph ligatures are used by the energy feature", () => {
    const allowedNonGlyphs = new Set(["material", "liga", "transparent"])
    const literals = [...panelSource.matchAll(/"([a-z][a-z0-9_]*)"/g)].map(m => m[1])
    assert.ok(literals.length >= 12, "expected glyph literals in EnergyPanel.qml")
    for (const literal of literals) {
        if (allowedNonGlyphs.has(literal)) continue
        assert.ok(GLYPHS.has(literal), "glyph not in glyphs.txt: " + literal)
    }
    for (const icon of ["arrow_back", "close", "favorite", "check", "info", "error_outline",
        "notifications_active", "notifications_off", "power_settings_new", "lock", "devices",
        "battery_full", "tune"])
        assert.ok(literals.includes(icon), "expected glyph literal " + icon)
    // Every dynamic icon source in Readings.js is bundled too.
    for (const icon of [...Object.values(R.TYPE_ICONS), ...R.PROFILE_ICONS,
        R.iconForBattery({state: 1}), R.iconForBattery({state: 0}), R.iconForBattery(null),
        R.iconForType(0, null), R.iconForType(28, null)])
        assert.ok(GLYPHS.has(icon), "glyph not in glyphs.txt: " + icon)
})

test("translations cover every literal and helper label, and new copy is listed", () => {
    const qmlLiterals = []
    for (const source of [serviceSource, panelSource]) {
        for (const match of source.matchAll(/\bI18n\.t\(\s*("(?:[^"\\]|\\.)*")/g)) {
            const key = JSON.parse(match[1])
            qmlLiterals.push(key)
            assertCovered(key, "I18n.t literal")
        }
    }
    assert.ok(qmlLiterals.length >= 30, "expected I18n.t literals")

    const helperLabels = new Set([
        ...R.PROFILE_LABELS, ...R.PROFILE_DESCRIPTIONS, ...Object.values(R.TYPE_LABELS),
        R.degradationLabel(1), R.degradationLabel(2), R.degradationLabel(5),
        R.performanceNote(false, 0), R.performanceNote(false, 1)
    ])
    for (const label of helperLabels) assertCovered(label, "helper label")

    // Every new key carries a non-empty English translation.
    for (const [key, value] of Object.entries(R.TRANSLATIONS)) {
        assert.ok(key.trim().length > 0)
        assert.equal(typeof value, "string")
        assert.ok(value.trim().length > 0, "empty translation for " + key)
        if (Object.prototype.hasOwnProperty.call(catalog, key)) {
            assert.equal(typeof catalog[key], "string", "catalog entry for " + key)
            assert.ok(catalog[key].trim().length > 0, "empty catalog entry for " + key)
            assert.equal(translations.translate("en", key), catalog[key])
        } else {
            assert.equal(translations.translate("en", key), value)
        }
        assert.equal(translations.translate("pt-BR", key), key)
    }
    assert.equal(translations.translate("en", "Bateria"), "Battery")
    assert.equal(translations.translate("en", "Voltar"), "Back")
    assert.equal(translations.translate("en", "Desempenho"), "Performance")

    // No stale entry in the new-copy table: every key is actually used.
    const used = new Set([...qmlLiterals, ...helperLabels])
    const statusTemplates = ["Carregando · %1 restantes", "Descarregando · %1 restantes",
        "Aguardando carga", "Aguardando descarga", "Bateria vazia", "Carga completa",
        "Ligado à tomada", "Estado desconhecido", "Na bateria", "Carregando", "menos de 1 min",
        "%1 min", "%1 h", "%1 h %2 min"]
    for (const key of statusTemplates) used.add(key)
    for (const key of Object.keys(R.TRANSLATIONS)) {
        assert.ok(used.has(key), "new translation listed but unused: " + JSON.stringify(key))
    }
})

test("QML sources have balanced delimiters outside strings and comments", () => {
    for (const [name, source] of [["EnergyService.qml", serviceSource], ["EnergyPanel.qml", panelSource]]) {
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
})
