// Pure Qt 6 QML JS helpers for batteries, peripherals and power profiles.
// Imported via `import "EnergyReadings.js" as Readings`.
// No QML globals are required here, so the same code runs in plain Node tests.
// User-visible copy is returned as Portuguese source strings and always passes
// through I18n.t(...) at the QML call site.

// Enum orders copied from the local Quickshell UPower qmltypes.
var TYPE = {
    UNKNOWN: 0, LINE_POWER: 1, BATTERY: 2, UPS: 3, MONITOR: 4, MOUSE: 5, KEYBOARD: 6,
    PDA: 7, PHONE: 8, MEDIA_PLAYER: 9, TABLET: 10, COMPUTER: 11, GAMING_INPUT: 12,
    PEN: 13, TOUCHPAD: 14, MODEM: 15, NETWORK: 16, HEADSET: 17, SPEAKERS: 18,
    HEADPHONES: 19, VIDEO: 20, OTHER_AUDIO: 21, REMOTE_CONTROL: 22, PRINTER: 23,
    SCANNER: 24, CAMERA: 25, WEARABLE: 26, TOY: 27, BLUETOOTH_GENERIC: 28
}
var STATE = {
    UNKNOWN: 0, CHARGING: 1, DISCHARGING: 2, EMPTY: 3, FULLY_CHARGED: 4,
    PENDING_CHARGE: 5, PENDING_DISCHARGE: 6
}
var PROFILE = { POWER_SAVER: 0, BALANCED: 1, PERFORMANCE: 2 }
var PROFILE_IDS = ["power-saver", "balanced", "performance"]
var PROFILE_VALUES = [PROFILE.POWER_SAVER, PROFILE.BALANCED, PROFILE.PERFORMANCE]
var DEGRADATION = { NONE: 0, LAP_DETECTED: 1, HIGH_TEMPERATURE: 2 }

// powerAlerts only notifies when the setup field is explicitly true.
var DEFAULTS = { alerts: false, low: 20, critical: 8 }
var LIMITS = { low: [3, 60], critical: [1, 59] }
// Percentage points above a threshold before it can notify again.
var HYSTERESIS = 3

var PROFILE_LABELS = ["Economia de energia", "Equilibrado", "Desempenho"]
var PROFILE_DESCRIPTIONS = [
    "Reduz o desempenho para economizar bateria.",
    "Equilibra desempenho e consumo de energia.",
    "Prioriza o desempenho máximo."
]
var PROFILE_ICONS = ["power_settings_new", "tune", "bolt"]

var TYPE_LABELS = {
    0: "Dispositivo",
    1: "Fonte de energia",
    2: "Bateria",
    3: "Nobreak",
    4: "Monitor",
    5: "Mouse",
    6: "Teclado",
    7: "Dispositivo",
    8: "Celular",
    9: "Reprodutor de mídia",
    10: "Tablet",
    11: "Computador",
    12: "Controle de jogo",
    13: "Caneta",
    14: "Touchpad",
    15: "Modem",
    16: "Rede",
    17: "Fone de ouvido",
    18: "Caixa de som",
    19: "Fone de ouvido",
    20: "Vídeo",
    21: "Áudio",
    22: "Controle remoto",
    23: "Impressora",
    24: "Scanner",
    25: "Câmera",
    26: "Dispositivo vestível",
    27: "Brinquedo",
    28: "Dispositivo"
}

// Every glyph below is part of the bundled Ananta symbol font.
var TYPE_ICONS = {
    0: "devices",
    1: "power_settings_new",
    2: "battery_full",
    3: "power_settings_new",
    4: "monitor",
    5: "mouse",
    6: "keyboard",
    7: "devices",
    8: "devices",
    9: "music_note",
    10: "devices",
    11: "laptop_mac",
    12: "sports_esports",
    13: "edit",
    14: "mouse",
    15: "settings_ethernet",
    16: "settings_ethernet",
    17: "headset",
    18: "volume_up",
    19: "headphones",
    20: "monitor",
    21: "volume_up",
    22: "devices",
    23: "description",
    24: "devices",
    25: "photo_camera",
    26: "devices",
    27: "sports_esports",
    28: "devices"
}

// New copy introduced by the energy feature (pt-BR source -> English).
// Strings already present in Translations.js are intentionally absent here.
var TRANSLATIONS = {
    "Energia": "Power",
    "Energia indisponível": "Power information unavailable",
    "O estado da bateria e os perfis de energia só ficam disponíveis em uma sessão verificada do desktop.": "Battery status and power profiles need a verified desktop session.",
    "Perfis de energia": "Power profiles",
    "Perfis de energia bloqueados": "Power profiles locked",
    "Desbloqueie a tela e saia do editor para trocar o perfil de energia.": "Unlock the screen and leave the editor to change the power profile.",
    "Sem bateria": "No battery",
    "Nenhuma bateria foi encontrada nesta sessão. Os perfis de energia continuam disponíveis.": "No battery found in this session. You can still use power profiles.",
    "Saúde da bateria": "Battery health",
    "Não informada": "Not reported",
    "Baterias": "Batteries",
    "Bateria %1": "Battery %1",
    "Carregando": "Charging",
    "Carregando · %1 restantes": "Charging · %1 remaining",
    "Descarregando · %1 restantes": "Discharging · %1 remaining",
    "Na bateria": "On battery",
    "Aguardando carga": "Waiting to charge",
    "Aguardando descarga": "Waiting to discharge",
    "Bateria vazia": "Empty battery",
    "Carga completa": "Fully charged",
    "Ligado à tomada": "Plugged in",
    "Estado desconhecido": "Unknown status",
    "menos de 1 min": "under 1 min",
    "%1 min": "%1 min",
    "%1 h": "%1 h",
    "%1 h %2 min": "%1 h %2 min",
    "Dispositivos periféricos": "Peripherals",
    "Avisos de bateria fraca em %1% e crítica em %2%.": "Low battery at %1%, critical at %2%.",
    "Avisos de bateria desativados nos ajustes.": "Battery warnings are off in settings.",
    "Bateria fraca": "Low battery",
    "Bateria crítica": "Critical battery",
    "Restam %1%. Conecte o carregador.": "%1% left. Connect your charger.",
    "Restam %1%. Conecte o carregador agora.": "%1% left. Plug in now.",
    "Economia de energia": "Power saver",
    "Equilibrado": "Balanced",
    "Reduz o desempenho para economizar bateria.": "Reduces performance to extend battery life.",
    "Equilibra desempenho e consumo de energia.": "Balances performance and power use.",
    "Prioriza o desempenho máximo.": "Favors peak performance.",
    "Desempenho limitado: laptop no colo detectado.": "Performance limited while the laptop is on your lap.",
    "Desempenho limitado: temperatura alta.": "High temperature is limiting performance.",
    "Desempenho limitado pelo sistema.": "System limiting performance.",
    "Este computador não oferece o perfil de desempenho.": "This computer does not support the performance profile.",
    "O perfil de desempenho está indisponível no momento.": "The performance profile is temporarily unavailable.",
    "Em uso por: %1": "Used by %1",
    "Dispositivo": "Device",
    "Fonte de energia": "Power supply",
    "Nobreak": "UPS",
    "Mouse": "Mouse",
    "Celular": "Phone",
    "Reprodutor de mídia": "Media player",
    "Tablet": "Tablet",
    "Computador": "Computer",
    "Controle de jogo": "Game controller",
    "Caneta": "Stylus",
    "Touchpad": "Touchpad",
    "Modem": "Modem",
    "Rede": "Network",
    "Fone de ouvido": "Headphones",
    "Caixa de som": "Speaker",
    "Vídeo": "Video",
    "Controle remoto": "Remote control",
    "Impressora": "Printer",
    "Scanner": "Scanner",
    "Câmera": "Camera",
    "Dispositivo vestível": "Wearable",
    "Brinquedo": "Toy"
}

function isFiniteNumber(value) {
    return typeof value === "number" && isFinite(value)
}

function clamp(value, min, max) {
    if (!isFiniteNumber(value)) return min
    return Math.min(max, Math.max(min, value))
}

function intOption(value, min, max, fallback) {
    if (!isFiniteNumber(value)) return fallback
    return Math.min(max, Math.max(min, Math.round(value)))
}

function listOf(value) {
    if (!value) return []
    if (Array.isArray(value)) return value
    if (typeof value !== "string" && typeof value.length === "number") {
        const out = []
        for (let i = 0; i < value.length; ++i) out.push(value[i])
        return out
    }
    return []
}

function secondsOf(value) {
    return isFiniteNumber(value) && value > 0 ? value : -1
}

// UPower reports 0..100 doubles; negative or non-numeric values are unknown.
function percentOf(value) {
    if (!isFiniteNumber(value) || value < 0) return -1
    return Math.round(clamp(value, 0, 100))
}

function chargeFraction(percent) {
    if (!isFiniteNumber(percent) || percent < 0) return 0
    return clamp(percent / 100, 0, 1)
}

function healthOf(device) {
    if (!device || device.healthSupported !== true) return -1
    const value = device.healthPercentage
    if (!isFiniteNumber(value) || value <= 0) return -1
    const rounded = Math.round(value)
    return rounded < 1 ? -1 : Math.min(100, rounded)
}

function stateKey(state) {
    switch (state) {
    case STATE.CHARGING: return "charging"
    case STATE.DISCHARGING: return "discharging"
    case STATE.EMPTY: return "empty"
    case STATE.FULLY_CHARGED: return "full"
    case STATE.PENDING_CHARGE: return "pending-charge"
    case STATE.PENDING_DISCHARGE: return "pending-discharge"
    default: return "unknown"
    }
}

function typeLabel(type) {
    const key = isFiniteNumber(type) ? Math.round(type) : -1
    return Object.prototype.hasOwnProperty.call(TYPE_LABELS, key) ? TYPE_LABELS[key] : TYPE_LABELS[0]
}

function iconForType(type, reading) {
    const key = isFiniteNumber(type) ? Math.round(type) : -1
    if (key === TYPE.BATTERY) return iconForBattery(reading)
    return Object.prototype.hasOwnProperty.call(TYPE_ICONS, key) ? TYPE_ICONS[key] : TYPE_ICONS[0]
}

function iconForBattery(reading) {
    if (!reading || typeof reading !== "object") return "battery_full"
    if (reading.state === STATE.CHARGING || reading.state === STATE.PENDING_CHARGE) return "bolt"
    return "battery_full"
}

// Seconds -> structured parts; the QML side chooses the localized template.
function duration(seconds) {
    if (!isFiniteNumber(seconds) || seconds <= 0) return { key: "", hours: 0, minutes: 0 }
    if (seconds < 60) return { key: "under-minute", hours: 0, minutes: 0 }
    const total = Math.max(1, Math.round(seconds / 60))
    const hours = Math.floor(total / 60)
    const minutes = total % 60
    if (hours <= 0) return { key: "minutes", hours: 0, minutes: minutes }
    if (minutes === 0) return { key: "hours", hours: hours, minutes: 0 }
    return { key: "hours-minutes", hours: hours, minutes: minutes }
}

// Chooses what the battery status line should say. `onBattery` is only
// meaningful for battery-like readings; pass undefined for peripherals.
function statusOf(reading, onBattery) {
    if (!reading || !isFiniteNumber(reading.percent) || reading.percent < 0) {
        return { key: "", seconds: -1 }
    }
    const state = isFiniteNumber(reading.state) ? reading.state : STATE.UNKNOWN
    if (state === STATE.CHARGING) {
        if (isFiniteNumber(reading.timeToFull) && reading.timeToFull > 0) {
            return { key: "charging-time", seconds: reading.timeToFull }
        }
        return { key: "charging", seconds: -1 }
    }
    if (state === STATE.PENDING_CHARGE) return { key: "pending-charge", seconds: -1 }
    if (state === STATE.FULLY_CHARGED) return { key: "full", seconds: -1 }
    if (state === STATE.EMPTY) return { key: "empty", seconds: -1 }
    if (state === STATE.DISCHARGING) {
        if (isFiniteNumber(reading.timeToEmpty) && reading.timeToEmpty > 0) {
            return { key: "discharging-time", seconds: reading.timeToEmpty }
        }
        return { key: "discharging", seconds: -1 }
    }
    if (state === STATE.PENDING_DISCHARGE) return { key: "pending-discharge", seconds: -1 }
    if (onBattery === true) return { key: "on-battery", seconds: -1 }
    if (onBattery === false) return { key: "plugged", seconds: -1 }
    return { key: "unknown", seconds: -1 }
}

function isBatteryLike(type) {
    return type === TYPE.BATTERY || type === TYPE.UPS
}

function isPeripheralType(type) {
    return isFiniteNumber(type) && type >= TYPE.UPS && type <= TYPE.BLUETOOTH_GENERIC
}

// Normalizes one UPowerDevice into a plain, immutable-by-convention snapshot.
// Returns null for absent devices so callers can filter with one check.
function readDevice(device, index) {
    if (!device || typeof device !== "object") return null
    if (device.isPresent === false) return null
    const position = isFiniteNumber(index) ? index : 0
    const type = isFiniteNumber(device.type) ? Math.round(device.type) : TYPE.UNKNOWN
    const state = isFiniteNumber(device.state) ? Math.round(device.state) : STATE.UNKNOWN
    const model = typeof device.model === "string" ? device.model.trim() : ""
    const nativePath = typeof device.nativePath === "string" ? device.nativePath.trim() : ""
    const reading = {
        id: nativePath || model || "device-" + position,
        type: type,
        typeLabel: typeLabel(type),
        model: model,
        percent: percentOf(device.percentage),
        state: state,
        stateKey: stateKey(state),
        charging: state === STATE.CHARGING,
        discharging: state === STATE.DISCHARGING || state === STATE.EMPTY,
        timeToEmpty: secondsOf(device.timeToEmpty),
        timeToFull: secondsOf(device.timeToFull),
        healthPercent: healthOf(device),
        energy: isFiniteNumber(device.energy) ? device.energy : -1,
        energyCapacity: isFiniteNumber(device.energyCapacity) ? device.energyCapacity : -1,
        changeRate: isFiniteNumber(device.changeRate) ? device.changeRate : 0,
        ready: device.ready !== false,
        icon: TYPE_ICONS[0]
    }
    reading.icon = iconForType(type, reading)
    return reading
}

function readBattery(device, index) {
    const reading = readDevice(device, index)
    if (!reading || reading.type !== TYPE.BATTERY) return null
    return reading
}

function collectBatteries(devices) {
    const list = listOf(devices)
    const out = []
    for (let i = 0; i < list.length; ++i) {
        const reading = readBattery(list[i], i)
        if (reading) out.push(reading)
    }
    return out
}

// Peripherals are present UPower devices with a known non-line-power type:
// mice, keyboards, headsets, gamepads, phones, UPS units and similar.
function collectPeripherals(devices) {
    const list = listOf(devices)
    const out = []
    for (let i = 0; i < list.length; ++i) {
        const reading = readDevice(list[i], i)
        if (!reading || !isPeripheralType(reading.type)) continue
        out.push(reading)
    }
    return out
}

// The display device wins when it really is a battery/UPS; otherwise the first
// present battery from the device list is used. Line power is never a battery.
function primaryReading(displayDevice, devices) {
    const direct = readDevice(displayDevice, 0)
    if (direct && isBatteryLike(direct.type)) return direct
    const list = listOf(devices)
    for (let i = 0; i < list.length; ++i) {
        const reading = readBattery(list[i], i)
        if (reading) return reading
    }
    return null
}

function normalizeThresholds(lowInput, criticalInput) {
    const low = intOption(lowInput, LIMITS.low[0], LIMITS.low[1], DEFAULTS.low)
    let critical = intOption(criticalInput, LIMITS.critical[0], LIMITS.critical[1], DEFAULTS.critical)
    if (critical >= low) critical = Math.max(LIMITS.critical[0], low - 1)
    return { low: low, critical: critical }
}

// Reads setup.powerAlerts / setup.powerLow / setup.powerCritical defensively.
function config(setup) {
    const source = setup && typeof setup === "object" ? setup : {}
    const thresholds = normalizeThresholds(source.powerLow, source.powerCritical)
    return {
        alerts: source.powerAlerts === true,
        low: thresholds.low,
        critical: thresholds.critical,
        hysteresis: HYSTERESIS
    }
}

// Alert latches survive until the battery recovers past threshold + hysteresis
// or the system starts charging / reports AC power.
function initialAlertState() {
    return { lowLatched: false, criticalLatched: false }
}

// Pure transition: returns the next latches and which alert (if any) crossed
// on this sample. The caller decides whether notifications are allowed.
function stepAlert(state, sample, cfg) {
    const previous = state && typeof state === "object" ? state : initialAlertState()
    let lowLatched = previous.lowLatched === true
    let criticalLatched = previous.criticalLatched === true
    const source = cfg && typeof cfg === "object" ? cfg : {}
    const thresholds = normalizeThresholds(source.low, source.critical)
    const hysteresis = isFiniteNumber(source.hysteresis) && source.hysteresis >= 0
        ? source.hysteresis : HYSTERESIS
    const hold = { lowLatched: lowLatched, criticalLatched: criticalLatched }
    if (!sample || typeof sample !== "object") return { state: hold, fire: "" }

    const rawState = isFiniteNumber(sample.state) ? Math.round(sample.state) : STATE.UNKNOWN
    const charging = rawState === STATE.CHARGING || rawState === STATE.FULLY_CHARGED ||
        rawState === STATE.PENDING_CHARGE
    const onBattery = sample.onBattery
    if (charging || onBattery === false) {
        return { state: { lowLatched: false, criticalLatched: false }, fire: "" }
    }
    const discharging = onBattery === true || rawState === STATE.DISCHARGING ||
        rawState === STATE.EMPTY || rawState === STATE.PENDING_DISCHARGE
    if (!discharging) return { state: hold, fire: "" }

    const percent = sample.percent
    if (!isFiniteNumber(percent) || percent < 0 || percent > 100) return { state: hold, fire: "" }

    if (criticalLatched && percent >= thresholds.critical + hysteresis) criticalLatched = false
    if (lowLatched && percent >= thresholds.low + hysteresis) lowLatched = false

    let fire = ""
    if (percent <= thresholds.critical) {
        if (!criticalLatched) {
            fire = "critical"
            criticalLatched = true
            lowLatched = true
        }
    } else if (percent <= thresholds.low) {
        if (!lowLatched) {
            fire = "low"
            lowLatched = true
        }
    }
    return { state: { lowLatched: lowLatched, criticalLatched: criticalLatched }, fire: fire }
}

function profileValue(input) {
    if (isFiniteNumber(input) && Math.round(input) === input && input >= 0 && input <= 2) {
        return Math.round(input)
    }
    if (typeof input === "string") {
        const key = input.trim().toLowerCase()
        if (key === "power-saver" || key === "saver" || key === "power_saver") return PROFILE.POWER_SAVER
        if (key === "balanced") return PROFILE.BALANCED
        if (key === "performance") return PROFILE.PERFORMANCE
    }
    return -1
}

function profileId(value) {
    const profile = profileValue(value)
    return profile < 0 ? "" : PROFILE_IDS[profile]
}

function profileLabel(value) {
    const profile = profileValue(value)
    return profile < 0 ? "" : PROFILE_LABELS[profile]
}

function profileDescription(value) {
    const profile = profileValue(value)
    return profile < 0 ? "" : PROFILE_DESCRIPTIONS[profile]
}

function profileIcon(value) {
    const profile = profileValue(value)
    return profile < 0 ? "" : PROFILE_ICONS[profile]
}

function degradationReason(value) {
    return isFiniteNumber(value) && value > 0 ? Math.round(value) : 0
}

function degradationLabel(reason) {
    if (reason === DEGRADATION.LAP_DETECTED) return "Desempenho limitado: laptop no colo detectado."
    if (reason === DEGRADATION.HIGH_TEMPERATURE) return "Desempenho limitado: temperatura alta."
    if (isFiniteNumber(reason) && reason > 0) return "Desempenho limitado pelo sistema."
    return ""
}

function performanceNote(hasPerformance, degradation) {
    if (hasPerformance === true) return ""
    if (isFiniteNumber(degradation) && degradation > 0) return "O perfil de desempenho está indisponível no momento."
    return "Este computador não oferece o perfil de desempenho."
}

// Performance stays selectable only while the daemon advertises it, or when it
// is already the current profile and should still read as selected.
function collectProfiles(current, hasPerformance) {
    const chosen = profileValue(current)
    const performanceAvailable = hasPerformance === true || chosen === PROFILE.PERFORMANCE
    const out = []
    for (let i = 0; i < PROFILE_VALUES.length; ++i) {
        const value = PROFILE_VALUES[i]
        out.push({
            value: value,
            id: PROFILE_IDS[value],
            label: PROFILE_LABELS[value],
            description: PROFILE_DESCRIPTIONS[value],
            icon: PROFILE_ICONS[value],
            selected: chosen === value,
            available: value !== PROFILE.PERFORMANCE || performanceAvailable
        })
    }
    return out
}

function mapHolds(holds) {
    const list = listOf(holds)
    const out = []
    for (let i = 0; i < list.length; ++i) {
        const hold = list[i]
        if (!hold || typeof hold !== "object") continue
        out.push({
            profile: profileId(hold.profile),
            profileLabel: profileLabel(hold.profile),
            applicationId: typeof hold.applicationId === "string" ? hold.applicationId.trim() : "",
            reason: typeof hold.reason === "string" ? hold.reason.trim() : ""
        })
    }
    return out
}
