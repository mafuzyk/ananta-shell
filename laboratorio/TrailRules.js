// Regras puras da Trilha das Constelações (Ananta). Sem Qt, DOM, relógio ou
// E/S: cada transição devolve um novo estado e nunca altera o estado recebido.
// A trilha cresce ao colher pontos; "growth" é a dívida de crescimento (o rabo
// fica parado nos próximos movimentos até ela zerar).

var COLS = 15
var ROWS = 11
var MIN_COLS = 3
var MIN_ROWS = 3
var MAX_COLS = 40
var MAX_ROWS = 40
var START_LENGTH = 4
var MAX_QUEUE = 2
var BLOOM_EVERY = 5
var SPEEDS = [
    { id: "slow", interval: 235 },
    { id: "normal", interval: 170 },
    { id: "fast", interval: 120 }
]
var POINTS = { star: 10, bloom: 25 }
var GROWTH = { star: 1, bloom: 2 }
var DIRECTIONS = {
    up: { x: 0, y: -1 },
    down: { x: 0, y: 1 },
    left: { x: -1, y: 0 },
    right: { x: 1, y: 0 }
}

function clampInt(value, min, max, fallback) {
    const n = Number(value)
    const chosen = Number.isFinite(n) ? Math.floor(n) : fallback
    return Math.max(min, Math.min(max, chosen))
}

function normalizeSeed(value) {
    const n = Number(value)
    if (!Number.isFinite(n)) return 1
    const seed = Math.floor(Math.abs(n)) >>> 0
    return seed === 0 ? 1 : seed
}

// LCG de 32 bits. O produto fica abaixo de 2^53, então o resto é exato em JS.
function nextSeed(seed) {
    const s = seed >>> 0
    return ((s * 1664525 + 1013904223) % 4294967296) >>> 0
}

function direction(value) {
    if (value && typeof value === "object") {
        const x = Number(value.x)
        const y = Number(value.y)
        if (x === 0 && y === -1) return { x: 0, y: -1 }
        if (x === 0 && y === 1) return { x: 0, y: 1 }
        if (x === -1 && y === 0) return { x: -1, y: 0 }
        if (x === 1 && y === 0) return { x: 1, y: 0 }
        return null
    }
    if (typeof value !== "string") return null
    const key = value.toLowerCase()
    if (!Object.prototype.hasOwnProperty.call(DIRECTIONS, key)) return null
    const dir = DIRECTIONS[key]
    return { x: dir.x, y: dir.y }
}

function itemPoints(item) {
    if (!item) return 0
    if (Number.isFinite(item.points)) return item.points
    return POINTS[item.kind] !== undefined ? POINTS[item.kind] : 0
}

function itemGrowth(item) {
    if (!item) return 0
    if (Number.isFinite(item.grow)) return item.grow
    return GROWTH[item.kind] !== undefined ? GROWTH[item.kind] : 0
}

function occupancy(state) {
    const occupied = new Array(state.cols * state.rows)
    const trail = state.trail || []
    for (let i = 0; i < trail.length; ++i) {
        const cell = trail[i]
        if (cell && cell.x >= 0 && cell.y >= 0 && cell.x < state.cols && cell.y < state.rows)
            occupied[cell.y * state.cols + cell.x] = true
    }
    return occupied
}

function freeCells(state) {
    if (!state) return []
    const occupied = occupancy(state)
    const out = []
    for (let y = 0; y < state.rows; ++y) {
        for (let x = 0; x < state.cols; ++x) {
            if (!occupied[y * state.cols + x]) out.push({ x: x, y: y })
        }
    }
    return out
}

// Sorteia a próxima estrela/flor apenas entre células livres. Devolve null
// quando a grade está cheia (vitória). O quinto item de cada ciclo é uma flor.
function spawnItem(cols, rows, trail, collected, seed) {
    const occupied = new Array(cols * rows)
    for (let i = 0; i < trail.length; ++i) {
        const cell = trail[i]
        if (cell && cell.x >= 0 && cell.y >= 0 && cell.x < cols && cell.y < rows)
            occupied[cell.y * cols + cell.x] = true
    }
    const free = []
    for (let y = 0; y < rows; ++y) {
        for (let x = 0; x < cols; ++x) {
            if (!occupied[y * cols + x]) free.push({ x: x, y: y })
        }
    }
    if (!free.length) return null
    const s = nextSeed(seed)
    const pick = free[s % free.length]
    const kind = ((collected + 1) % BLOOM_EVERY === 0) ? "bloom" : "star"
    return {
        seed: s,
        item: {
            x: pick.x, y: pick.y, kind: kind,
            points: POINTS[kind], grow: GROWTH[kind]
        }
    }
}

function create(options) {
    const o = options && typeof options === "object" ? options : {}
    const cols = clampInt(o.cols, MIN_COLS, MAX_COLS, COLS)
    const rows = clampInt(o.rows, MIN_ROWS, MAX_ROWS, ROWS)
    const speed = clampInt(o.speed, 0, SPEEDS.length - 1, 1)
    const borders = o.borders === undefined ? true : !!o.borders
    const headX = Math.floor(cols / 2)
    const headY = Math.floor(rows / 2)
    const maxStart = Math.min(cols, headX + 1)
    const startLength = clampInt(o.startLength, 2, maxStart, START_LENGTH)
    const trail = []
    for (let i = 0; i < startLength; ++i) trail.push({ x: headX - i, y: headY })
    const seed = normalizeSeed(o.seed)
    const spawned = spawnItem(cols, rows, trail, 0, seed)
    return {
        cols: cols, rows: rows, borders: borders, speed: speed,
        status: "idle", reason: "",
        trail: trail, dir: { x: 1, y: 0 }, pending: [],
        item: spawned ? spawned.item : null,
        seed: spawned ? spawned.seed : seed,
        initialSeed: seed, startLength: startLength,
        score: 0, collected: 0, growth: 0, tick: 0
    }
}

function start(state) {
    if (!state || state.status !== "idle") return state
    return Object.assign({}, state, { status: "playing", reason: "" })
}

function pause(state) {
    if (!state || state.status !== "playing") return state
    return Object.assign({}, state, { status: "paused" })
}

function resume(state) {
    if (!state || state.status !== "paused") return state
    return Object.assign({}, state, { status: "playing", reason: "" })
}

function togglePause(state) {
    if (!state) return state
    if (state.status === "playing") return pause(state)
    if (state.status === "paused") return resume(state)
    return state
}

// Volta à ilustração inicial com a mesma configuração; o seed avança para que
// a próxima partida não repita o mesmo primeiro item.
function reset(state) {
    if (!state) return state
    const fresh = create({
        cols: state.cols, rows: state.rows, borders: state.borders, speed: state.speed,
        seed: state.seed, startLength: state.startLength
    })
    fresh.initialSeed = state.initialSeed
    return fresh
}

function restart(state) {
    if (!state) return state
    return start(reset(state))
}

function setSpeed(state, speed) {
    if (!state) return state
    if (speed === null || speed === undefined || speed === "") return state
    const n = Number(speed)
    if (!Number.isFinite(n)) return state
    const next = Math.max(0, Math.min(SPEEDS.length - 1, Math.floor(n)))
    if (next === state.speed) return state
    return Object.assign({}, state, { speed: next })
}

function setBorders(state, borders) {
    if (!state) return state
    const on = !!borders
    if (on === state.borders) return state
    return Object.assign({}, state, { borders: on })
}

function interval(state) {
    if (!state) return SPEEDS[1].interval
    const index = clampInt(state.speed, 0, SPEEDS.length - 1, 1)
    return SPEEDS[index].interval
}

// Aceita "up"/"down"/"left"/"right" (maiúsculas também) ou {x,y} unitário.
// Enfileira até MAX_QUEUE curvas, comparando sempre com a última curva válida:
// repetir a direção ou inverter 180° é ignorado.
function turn(state, input) {
    if (!state || state.status !== "playing") return state
    const dir = direction(input)
    if (!dir) return state
    const queue = state.pending || []
    const last = queue.length ? queue[queue.length - 1] : state.dir
    if (dir.x === last.x && dir.y === last.y) return state
    if (dir.x === -last.x && dir.y === -last.y) return state
    if (queue.length >= MAX_QUEUE) return state
    return Object.assign({}, state, { pending: queue.concat([dir]) })
}

function tick(state) {
    if (!state || state.status !== "playing" || !state.trail || !state.trail.length) return state
    const pending = state.pending || []
    const dir = pending.length ? pending[0] : state.dir
    const restPending = pending.length ? pending.slice(1) : []
    const head = state.trail[0]
    let nx = head.x + dir.x
    let ny = head.y + dir.y

    if (state.borders) {
        if (nx < 0 || ny < 0 || nx >= state.cols || ny >= state.rows) {
            return Object.assign({}, state, { status: "over", reason: "wall", pending: [] })
        }
    } else {
        nx = ((nx % state.cols) + state.cols) % state.cols
        ny = ((ny % state.rows) + state.rows) % state.rows
    }

    const item = state.item || null
    const eaten = item && item.x === nx && item.y === ny ? item : null
    const growthBefore = state.growth > 0 ? state.growth : 0
    const debt = growthBefore + itemGrowth(eaten)
    const tailMoves = debt <= 0
    const bodyLimit = tailMoves ? state.trail.length - 1 : state.trail.length
    for (let i = 0; i < bodyLimit; ++i) {
        const cell = state.trail[i]
        if (cell.x === nx && cell.y === ny) {
            return Object.assign({}, state, { status: "over", reason: "self", pending: [] })
        }
    }

    const trail = [{ x: nx, y: ny }]
    for (let i = 0; i < state.trail.length; ++i) trail.push({ x: state.trail[i].x, y: state.trail[i].y })
    let growth = debt
    if (growth > 0) growth -= 1
    else trail.pop()

    let score = state.score || 0
    let collected = state.collected || 0
    let seed = state.seed
    let nextItem = item
    let status = "playing"
    let reason = ""
    if (eaten) {
        score += itemPoints(eaten)
        collected += 1
        const spawned = spawnItem(state.cols, state.rows, trail, collected, seed)
        if (!spawned) {
            nextItem = null
            status = "won"
            growth = 0
        } else {
            nextItem = spawned.item
            seed = spawned.seed
        }
    }

    return Object.assign({}, state, {
        trail: trail, dir: dir, pending: restPending,
        item: nextItem, seed: seed, score: score, collected: collected,
        growth: growth, status: status, reason: reason, tick: (state.tick || 0) + 1
    })
}
