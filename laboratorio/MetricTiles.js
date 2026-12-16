// Pure presentation logic for MetricTile.qml. Real readings already exposed
// by SystemStats (wall.stats), EnergyService (tools.energy) and
// WellbeingService (tools.wellbeing) become text, chart series and
// responsive geometry. No Qt objects, timers, I/O, clock, randomness or
// globals live here, so the module runs unchanged under `node --test` and in
// the QML engine. MetricTile resolves message keys through I18n.

var METRICS = ["cpu", "ram", "temp", "disk", "battery", "uptime", "wellbeing", "network"]
var STYLES = ["graph", "ring", "minimal"]
var RANGE = { minWidth: 130, minHeight: 90, maxWidth: 400, maxHeight: 240 }
var DEFAULT_SIZE = { width: 230, height: 145 }
var TEMP = { warm: 65, hot: 85 }
var DAY_BARS = 7
var MAX_SAMPLES = 40
var MISSING = "–"

var TITLES = {
    cpu: "CPU", ram: "RAM", temp: "Temperatura", disk: "Disco",
    battery: "Bateria", uptime: "Tempo ligado", wellbeing: "Bem-estar", network: "Rede"
}

// Every glyph is present in the bundled symbol font (glyphs.txt).
var ICONS = {
    cpu: "speed", ram: "memory", temp: "thermostat", disk: "storage",
    battery: "battery_full", charging: "bolt", uptime: "schedule",
    wellbeing: "hourglass_top", network: "swap_vert"
}

// 0 accent, 1 secondary, 2 tertiary. The QML maps them only when the wall
// uses the varied tone; otherwise every tile keeps the accent.
var TONES = { cpu: 0, ram: 1, temp: 2, disk: 2, battery: 0, uptime: 1, wellbeing: 2, network: 0 }

// --- small pure helpers ---------------------------------------------------

function finite(value) {
    return typeof value === "number" && isFinite(value)
}

function numberOr(value, fallback) {
    return finite(value) ? value : fallback
}

function clamp(value, minimum, maximum) {
    return Math.max(minimum, Math.min(maximum, value))
}

function listOf(value) {
    if (value === undefined || value === null) return []
    if (Array.isArray(value)) return value
    const length = Number(value.length)
    if (!finite(length) || length <= 0) return []
    const out = []
    for (let i = 0; i < length && i < 4096; ++i) out.push(value[i])
    return out
}

// pt-BR and en number formatting: decimal comma/dot and thousands grouping.
function numberText(code, value, digits) {
    if (!finite(value)) return MISSING
    const precision = digits === undefined ? 0 : Math.round(clamp(digits, 0, 3))
    const whole = code === "en" ? "," : "."
    const decimal = code === "en" ? "." : ","
    const parts = Math.abs(value).toFixed(precision).split(".")
    const grouped = parts[0].replace(/\B(?=(\d{3})+(?!\d))/g, whole)
    const sign = value < 0 ? "-" : ""
    return sign + grouped + (parts[1] ? decimal + parts[1] : "")
}

function rateParts(bytes) {
    if (!finite(bytes) || bytes < 0) return null
    if (bytes >= 1073741824) return { value: bytes / 1073741824, digits: 1, unit: "GiB/s" }
    if (bytes >= 1048576) return { value: bytes / 1048576, digits: 1, unit: "MiB/s" }
    return { value: Math.round(bytes / 1024), digits: 0, unit: "KiB/s" }
}

function rateText(code, bytes) {
    const parts = rateParts(bytes)
    return parts ? numberText(code, parts.value, parts.digits) + " " + parts.unit : MISSING
}

// Uptime reads as "3 d 4 h", "4 h 12 min", "42 min" or "< 1 min".
function uptimeText(seconds) {
    if (!finite(seconds) || seconds <= 0) return MISSING
    const total = Math.floor(seconds)
    const days = Math.floor(total / 86400)
    const hours = Math.floor((total % 86400) / 3600)
    const minutes = Math.floor((total % 3600) / 60)
    if (days > 0) return hours > 0 ? days + " d " + hours + " h" : days + " d"
    if (hours > 0) return minutes > 0 ? hours + " h " + minutes + " min" : hours + " h"
    if (minutes > 0) return minutes + " min"
    return "< 1 min"
}

// Mirrors WellbeingService.durationText so the tile and the panel agree.
function wellbeingText(seconds) {
    const total = finite(seconds) && seconds > 0 ? Math.floor(seconds) : 0
    const hours = Math.floor(total / 3600)
    const minutes = Math.floor(total / 60) % 60
    const rest = total % 60
    if (hours > 0 && minutes > 0) return hours + " h " + minutes + " min"
    if (hours > 0) return hours + " h"
    if (minutes > 0) return minutes + " min"
    if (rest > 0) return rest + " s"
    return "0 min"
}

// --- readings -------------------------------------------------------------

function waiting() { return { state: "waiting", messageKey: "Aguardando dados" } }
function collecting() { return { state: "waiting", messageKey: "Coletando amostras" } }
function missing(key) { return { state: "unavailable", messageKey: key } }

function sparkValues(history, field) {
    const list = listOf(history)
    const out = []
    for (let i = 0; i < list.length; ++i) {
        const point = list[i]
        if (!point || typeof point !== "object") continue
        const value = point[field]
        if (!finite(value) || value < 0) continue
        out.push(value)
    }
    return out.length > MAX_SAMPLES ? out.slice(out.length - MAX_SAMPLES) : out
}

function readCpu(lang, stats) {
    if (!stats || stats.ready !== true) return waiting()
    const current = numberOr(stats.cpu, -1)
    if (current < 0) return collecting()
    const percent = clamp(current, 0, 100)
    const samples = sparkValues(stats.history, "cpu")
    const series = samples.length ? [{ id: "cpu", points: samples.map(function (v) { return clamp(v, 0, 100) / 100 }) }] : []
    let detailKey = "Coletando amostras"
    let detailArgs = []
    if (samples.length >= 2) {
        let sum = 0
        let peak = 0
        for (let i = 0; i < samples.length; ++i) {
            const value = clamp(samples[i], 0, 100)
            sum += value
            if (value > peak) peak = value
        }
        detailKey = "Média %1% · pico %2%"
        detailArgs = [numberText(lang, Math.round(sum / samples.length), 0), numberText(lang, Math.round(peak), 0)]
    }
    return {
        state: "ok",
        value: numberText(lang, Math.round(percent), 0) + "%",
        detailKey: detailKey,
        detailArgs: detailArgs,
        samples: samples.length,
        viz: { kind: "spark", series: series },
        ring: percent / 100
    }
}

function readRam(lang, stats) {
    if (!stats || stats.ready !== true) return waiting()
    const current = numberOr(stats.memory, -1)
    if (current < 0) return missing("Leitura indisponível")
    const percent = clamp(current, 0, 100)
    const samples = sparkValues(stats.history, "memory")
    const series = samples.length ? [{ id: "ram", points: samples.map(function (v) { return clamp(v, 0, 100) / 100 }) }] : []
    const used = numberOr(stats.memoryUsed, -1)
    const total = numberOr(stats.memoryTotal, -1)
    let detailKey = "Uso da memória"
    let detailArgs = []
    if (used >= 0 && total > 0) {
        detailKey = "%1 de %2 GiB"
        detailArgs = [numberText(lang, used, 1), numberText(lang, total, 1)]
    }
    return {
        state: "ok",
        value: numberText(lang, Math.round(percent), 0) + "%",
        detailKey: detailKey,
        detailArgs: detailArgs,
        samples: samples.length,
        viz: { kind: "spark", series: series },
        ring: percent / 100
    }
}

function readTemp(lang, stats) {
    if (!stats || stats.ready !== true) return waiting()
    const celsius = numberOr(stats.temperature, -1)
    // SystemStats uses -1 as its unavailable sentinel.
    if (!(celsius > -1)) return missing("Sensor indisponível")
    const fraction = clamp(celsius / 100, 0, 1)
    const detailKey = celsius >= TEMP.hot ? "Quente" : celsius >= TEMP.warm ? "Morna" : "Normal"
    return {
        state: "ok",
        value: numberText(lang, Math.round(celsius), 0) + " °C",
        detailKey: detailKey,
        detailArgs: [],
        viz: { kind: "gauge", fraction: fraction },
        ring: fraction
    }
}

function readDisk(lang, stats) {
    if (!stats || stats.ready !== true) return waiting()
    const used = numberOr(stats.diskUsed, -1)
    const total = numberOr(stats.diskTotal, -1)
    const parts = used >= 0 && total > 0
    let percent = numberOr(stats.disk, -1)
    if (percent < 0 && parts) percent = clamp(used / total * 100, 0, 100)
    if (percent < 0) return missing("Leitura indisponível")
    percent = clamp(percent, 0, 100)
    const detailKey = parts ? "%1 de %2 GiB" : "Uso do disco"
    const detailArgs = parts ? [numberText(lang, used, 1), numberText(lang, total, 1)] : []
    return {
        state: "ok",
        value: numberText(lang, Math.round(percent), 0) + "%",
        detailKey: detailKey,
        detailArgs: detailArgs,
        viz: { kind: "gauge", fraction: percent / 100 },
        ring: percent / 100
    }
}

function readBattery(lang, energy) {
    if (!energy || typeof energy !== "object") return missing("Bateria indisponível")
    const primary = energy.primary
    if (!primary) return missing(energy.desktop === true ? "Sem bateria" : "Bateria indisponível")
    const percent = numberOr(energy.percent, -1)
    if (percent < 0) return missing("Bateria indisponível")
    const level = clamp(percent, 0, 100)
    const charging = energy.charging === true
    const label = typeof energy.modeLabel === "string" ? energy.modeLabel.trim() : ""
    return {
        state: "ok",
        icon: charging ? ICONS.charging : ICONS.battery,
        value: numberText(lang, Math.round(level), 0) + "%",
        detailKey: "",
        detailArgs: [],
        detailText: label,
        viz: { kind: "gauge", fraction: level / 100 },
        ring: level / 100
    }
}

function readUptime(lang, stats, since) {
    if (!stats || stats.ready !== true) return waiting()
    const seconds = numberOr(stats.uptime, 0)
    if (!(seconds > 0)) return missing("Leitura indisponível")
    // One column per day of uptime, folded into seven columns for long runs.
    const totalDays = seconds / 86400
    const span = Math.max(1, Math.ceil(totalDays / DAY_BARS))
    const bars = []
    for (let i = 0; i < DAY_BARS; ++i) bars.push(clamp((totalDays - i * span) / span, 0, 1))
    const dayFraction = clamp((seconds % 86400) / 86400, 0, 1)
    return {
        state: "ok",
        value: uptimeText(seconds),
        detailKey: since ? "Desde %1" : "Tempo ligado",
        detailArgs: since ? [since] : [],
        viz: { kind: "days", values: bars, highlight: -1 },
        ring: dayFraction
    }
}

function readWellbeing(lang, wellbeing) {
    if (!wellbeing || typeof wellbeing !== "object") return missing("Bem-estar indisponível")
    if (wellbeing.optedIn !== true) return missing("Bem-estar desativado")
    const today = Math.max(0, numberOr(wellbeing.todaySeconds, 0))
    const limit = Math.max(0, numberOr(wellbeing.dailyLimitMinutes, 0))
    const rows = []
    let todayIndex = -1
    let maxWeek = 0
    let weekSum = 0
    const source = listOf(wellbeing.week)
    for (let i = 0; i < source.length && rows.length < 14; ++i) {
        const row = source[i]
        if (!row || typeof row !== "object") continue
        const seconds = Math.max(0, numberOr(row.seconds, 0))
        const isToday = row.isToday === true
        if (isToday) todayIndex = rows.length
        if (seconds > maxWeek) maxWeek = seconds
        weekSum += seconds
        rows.push({ seconds: seconds, fraction: finite(row.fraction) ? row.fraction : NaN, isToday: isToday })
    }
    const values = rows.map(function (row) {
        if (finite(row.fraction)) return clamp(row.fraction, 0, 1)
        return maxWeek > 0 ? clamp(row.seconds / maxWeek, 0, 1) : 0
    })
    const weekTotal = finite(wellbeing.weekTotalSeconds) && wellbeing.weekTotalSeconds >= 0
        ? wellbeing.weekTotalSeconds : weekSum
    const reached = wellbeing.dailyLimitReached === true || (limit > 0 && today >= limit * 60)
    let detailKey
    let detailArgs = []
    if (wellbeing.frozen === true) detailKey = "Pausado"
    else if (wellbeing.breakActive === true) detailKey = "Pausa em andamento"
    else if (reached) detailKey = "Limite diário atingido"
    else if (limit > 0) {
        detailKey = "Limite diário: %1"
        detailArgs = [wellbeingText(limit * 60)]
    } else {
        detailKey = "Semana: %1"
        detailArgs = [wellbeingText(weekTotal)]
    }
    const ring = limit > 0
        ? clamp(today / (limit * 60), 0, 1)
        : maxWeek > 0 ? clamp(today / maxWeek, 0, 1) : 0
    const viz = rows.length
        ? { kind: "week", values: values, highlight: todayIndex }
        : { kind: "gauge", fraction: ring }
    return {
        state: "ok",
        value: wellbeingText(today),
        detailKey: detailKey,
        detailArgs: detailArgs,
        viz: viz,
        ring: ring
    }
}

function readNetwork(lang, stats) {
    if (!stats || stats.ready !== true) return waiting()
    const down = numberOr(stats.down, -1)
    const up = numberOr(stats.up, -1)
    if (!(down >= 0 && up >= 0)) return collecting()
    const pairs = []
    const list = listOf(stats.history)
    for (let i = 0; i < list.length; ++i) {
        const point = list[i]
        if (!point || typeof point !== "object") continue
        if (finite(point.down) && point.down >= 0 && finite(point.up) && point.up >= 0)
            pairs.push({ down: point.down, up: point.up })
    }
    const recent = pairs.length > MAX_SAMPLES ? pairs.slice(pairs.length - MAX_SAMPLES) : pairs
    const series = []
    if (recent.length) {
        let scale = 0
        for (let i = 0; i < recent.length; ++i) scale = Math.max(scale, recent[i].down, recent[i].up)
        if (!(scale > 0)) scale = 1
        series.push({ id: "down", points: recent.map(function (p) { return clamp(p.down / scale, 0, 1) }) })
        series.push({ id: "up", points: recent.map(function (p) { return clamp(p.up / scale, 0, 1) }) })
    }
    const total = down + up
    return {
        state: "ok",
        value: rateText(lang, down),
        detailKey: "Enviando %1",
        detailArgs: [rateText(lang, up)],
        samples: recent.length,
        viz: { kind: "spark", series: series },
        ring: total > 0 ? clamp(down / total, 0, 1) : 0
    }
}

// --- public model ---------------------------------------------------------

function finish(key, lang, read) {
    const ok = read.state === "ok"
    return {
        metric: key,
        lang: lang,
        state: read.state,
        titleKey: TITLES[key],
        icon: read.icon || ICONS[key],
        tone: TONES[key],
        value: ok ? String(read.value) : MISSING,
        detailKey: ok && read.detailKey ? read.detailKey : "",
        detailArgs: ok && Array.isArray(read.detailArgs) ? read.detailArgs.slice() : [],
        detailText: ok && typeof read.detailText === "string" ? read.detailText : "",
        messageKey: ok ? "" : (read.messageKey || "Aguardando dados"),
        // Real history points behind a sparkline, for the chart description.
        samples: ok ? Math.max(0, Math.round(numberOr(read.samples, 0))) : 0,
        viz: ok && read.viz ? read.viz : { kind: "none" },
        ring: ok ? clamp(numberOr(read.ring, 0), 0, 1) : 0
    }
}

// code: "pt-BR" or "en". inputs: { stats, energy, wellbeing, since }.
function present(code, metric, inputs) {
    const lang = code === "en" ? "en" : "pt-BR"
    const key = METRICS.indexOf(metric) >= 0 ? metric : "cpu"
    const source = inputs && typeof inputs === "object" ? inputs : {}
    const stats = source.stats && typeof source.stats === "object" ? source.stats : null
    const energy = source.energy && typeof source.energy === "object" ? source.energy : null
    const wellbeing = source.wellbeing && typeof source.wellbeing === "object" ? source.wellbeing : null
    const since = typeof source.since === "string" ? source.since.trim() : ""
    let read
    if (key === "cpu") read = readCpu(lang, stats)
    else if (key === "ram") read = readRam(lang, stats)
    else if (key === "temp") read = readTemp(lang, stats)
    else if (key === "disk") read = readDisk(lang, stats)
    else if (key === "battery") read = readBattery(lang, energy)
    else if (key === "uptime") read = readUptime(lang, stats, since)
    else if (key === "wellbeing") read = readWellbeing(lang, wellbeing)
    else read = readNetwork(lang, stats)
    return finish(key, lang, read)
}

// --- responsive geometry --------------------------------------------------
// Returns every box and font size in logical pixels for a size inside
// 130x90..400x240 (default 230x145). Larger tiles keep their full area with
// capped type; smaller ones are laid out at the 130x90 floor. Three
// arrangements: stacked, wide (width >= 250 and at least 1.9:1) and tiny
// (short stacked tiles hide the detail line in graph/ring; the message takes
// its place when data is absent).

function box(x, y, w, h) {
    return { x: x, y: y, w: w, h: h }
}

function layout(width, height, style) {
    // Grow past 400x240 instead of leaving unused space in a larger tile.
    const w = Math.max(RANGE.minWidth, finite(width) ? width : DEFAULT_SIZE.width)
    const h = Math.max(RANGE.minHeight, finite(height) ? height : DEFAULT_SIZE.height)
    const st = STYLES.indexOf(style) >= 0 ? style : "graph"
    const s = clamp(Math.min(w / DEFAULT_SIZE.width, h / DEFAULT_SIZE.height), 0.56, 1.7)
    const pad = Math.round(clamp(13 * s, 9, 21))
    const gap = Math.max(2, Math.round(3 * s))
    const headerH = Math.round(clamp(24 * s, 18, 38))
    const chipGap = Math.max(4, Math.round(6 * s))
    const innerW = w - 2 * pad
    const innerH = h - 2 * pad
    const innerRight = pad + innerW
    const wide = w >= 250 && w / h >= 1.9
    const split = wide && st !== "minimal"
    const tiny = !wide && innerH < 86
    const textW = split ? Math.round(innerW * 0.5) : innerW
    const sideGap = split ? Math.max(4, Math.round(6 * s)) : 0
    const vizW = split ? innerW - textW - sideGap : innerW
    const titleSize = Math.round(clamp(11.5 * s + (wide ? 0.5 : 0), 10, 19))
    const detailSize = Math.round(clamp(10.5 * s + 1, 10, 17))
    const detailH = Math.round(detailSize * 1.4)
    const iconSize = Math.max(11, Math.round(headerH * 0.62))
    const contentTop = pad + headerH + gap
    const contentBottom = h - pad

    const head = box(pad, pad, textW, headerH)
    const chip = { x: pad, y: pad, size: headerH }
    const title = box(pad + headerH + chipGap, pad, Math.max(10, textW - headerH - chipGap), headerH)
    title.size = titleSize

    let value = box(0, 0, 1, 1)
    let detail = box(0, 0, 1, 1)
    let viz = { x: 0, y: 0, w: 0, h: 0, show: false }
    let ring = { x: 0, y: 0, d: 0, thickness: 0, show: false }

    if (wide && st === "minimal") {
        const availH = contentBottom - contentTop
        const valueW = Math.round(innerW * 0.46)
        value = box(pad, contentTop, valueW, availH)
        value.size = Math.round(clamp(Math.min(64 * s, availH * 0.78), 24, 88))
        const detailX = pad + Math.round(innerW * 0.5)
        detail = box(detailX, contentTop, innerRight - detailX, availH)
        detail.size = detailSize
        detail.show = true
        detail.align = "right"
    } else if (split) {
        const detailY = contentBottom - detailH
        const valueH = Math.max(1, detailY - gap - contentTop)
        value = box(pad, contentTop, textW, valueH)
        value.size = Math.round(clamp(Math.min(46 * s, valueH * 0.8), 22, 74))
        detail = box(pad, detailY, textW, detailH)
        detail.size = detailSize
        detail.show = true
        detail.align = "left"
        if (st === "ring") {
            const d = Math.round(clamp(Math.min(vizW, innerH), 36, 132))
            ring = {
                x: pad + textW + sideGap + Math.round((vizW - d) / 2),
                y: pad + Math.round((innerH - d) / 2),
                d: d,
                thickness: Math.round(clamp(d * 0.09, 3, 11)),
                show: true
            }
        } else {
            viz = { x: pad + textW + sideGap, y: pad, w: vizW, h: innerH, show: true }
        }
    } else if (st === "minimal") {
        const detailY = contentBottom - detailH
        const valueH = Math.max(1, detailY - gap - contentTop)
        value = box(pad, contentTop, innerW, valueH)
        value.size = Math.round(clamp(Math.min(48 * s, valueH * 0.92, innerW * 0.5), 26, 92))
        detail = box(pad, detailY, innerW, detailH)
        detail.size = detailSize
        detail.show = true
        detail.align = "left"
    } else if (st === "ring") {
        const availH = contentBottom - contentTop
        if (tiny) {
            const d = Math.round(clamp(Math.min(availH, innerW * 0.38), 34, 64))
            const colW = innerW - d - gap
            value = box(pad, contentTop, colW, availH)
            value.size = Math.round(clamp(34 * s, 20, 40))
            detail = box(pad, contentBottom - detailH, colW, detailH)
            detail.size = detailSize
            detail.show = false
            detail.align = "left"
            ring = {
                x: innerRight - d,
                y: contentTop + Math.round((availH - d) / 2),
                d: d,
                thickness: Math.round(clamp(d * 0.09, 3, 11)),
                show: true
            }
        } else {
            const d = Math.round(clamp(Math.min(availH, innerW * 0.42), 40, 132))
            const colW = innerW - d - gap
            const valueSize = Math.round(clamp(40 * s, 22, 68))
            value = box(pad, contentTop, colW, Math.round(valueSize * 1.1))
            value.size = valueSize
            detail = box(pad, contentBottom - detailH, colW, detailH)
            detail.size = detailSize
            detail.show = true
            detail.align = "left"
            ring = {
                x: innerRight - d,
                y: contentBottom - d,
                d: d,
                thickness: Math.round(clamp(d * 0.09, 3, 11)),
                show: true
            }
        }
    } else if (tiny) {
        const valueSize = Math.round(clamp(32 * s, 20, 36))
        const valueH = Math.round(valueSize * 1.1)
        value = box(pad, contentTop, innerW, valueH)
        value.size = valueSize
        const vizY = contentTop + valueH + gap
        viz = { x: pad, y: vizY, w: innerW, h: Math.max(1, contentBottom - vizY), show: true }
        detail = box(pad, contentBottom - detailH, innerW, detailH)
        detail.size = detailSize
        detail.show = false
        detail.align = "left"
    } else {
        const valueSize = Math.round(clamp(34 * s, 20, 58))
        const valueH = Math.round(valueSize * 1.1)
        value = box(pad, contentTop, innerW, valueH)
        value.size = valueSize
        const detailY = contentTop + valueH + Math.max(1, Math.round(s))
        detail = box(pad, detailY, innerW, detailH)
        detail.size = detailSize
        detail.show = true
        detail.align = "left"
        const vizY = detailY + detailH + gap
        viz = { x: pad, y: vizY, w: innerW, h: Math.max(1, contentBottom - vizY), show: true }
    }

    return {
        width: w,
        height: h,
        style: st,
        scale: s,
        pad: pad,
        wide: wide,
        tiny: tiny,
        content: box(pad, pad, innerW, innerH),
        head: head,
        chip: chip,
        iconSize: iconSize,
        title: title,
        value: value,
        detail: detail,
        viz: viz,
        ring: ring
    }
}
