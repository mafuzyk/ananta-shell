import test from "node:test"
import assert from "node:assert/strict"
import vm from "node:vm"
import {readFileSync} from "node:fs"

const R = vm.createContext({})
vm.runInContext(readFileSync(new URL("../TrailRules.js", import.meta.url), "utf8"), R)

const snap = value => JSON.parse(JSON.stringify(value))
const cells = trail => snap(trail).map(cell => [cell.x, cell.y])
const head = state => {
    const cell = snap(state.trail[0])
    return [cell.x, cell.y]
}
const empty = state => ({...state, item: null})
const playing = options => R.start(R.create(options))
const withItem = (state, x, y, kind) => ({
    ...state,
    item: {x, y, kind, points: R.POINTS[kind], grow: R.GROWTH[kind]}
})
const move = (state, dir) => R.tick(R.turn(state, dir))

test("create builds an idle garden and only start begins playing", () => {
    const c = R.create({seed: 11})
    assert.equal(c.status, "idle")
    assert.equal(c.cols, 15)
    assert.equal(c.rows, 11)
    assert.equal(c.borders, true)
    assert.equal(c.speed, 1)
    assert.equal(c.score, 0)
    assert.equal(c.collected, 0)
    assert.equal(c.growth, 0)
    assert.equal(c.tick, 0)
    assert.deepEqual(snap(c.trail), [{x: 7, y: 5}, {x: 6, y: 5}, {x: 5, y: 5}, {x: 4, y: 5}])
    assert.deepEqual(snap(c.dir), {x: 1, y: 0})
    assert.deepEqual(snap(c.pending), [])
    assert.ok(c.item && c.item.kind === "star" && c.item.points === 10 && c.item.grow === 1)
    assert.equal(c.trail.some(cell => cell.x === c.item.x && cell.y === c.item.y), false)

    assert.equal(R.tick(c), c)
    assert.equal(R.turn(c, "up"), c)
    assert.equal(R.pause(c), c)
    assert.equal(R.resume(c), c)
    assert.equal(R.togglePause(c), c)

    const s = R.start(c)
    assert.equal(s.status, "playing")
    assert.notEqual(s, c)
    assert.equal(c.status, "idle")
    assert.equal(R.start(s), s)
    assert.equal(R.pause(s).status, "paused")
    assert.equal(R.resume(R.pause(s)).status, "playing")
})

test("tick advances the head, drops the tail and follows one queued turn", () => {
    const s = empty(playing({cols: 8, rows: 8, seed: 3, startLength: 4}))
    const frozen = JSON.stringify(snap(s))
    const a = R.tick(s)
    assert.deepEqual(cells(a.trail), [[5, 4], [4, 4], [3, 4], [2, 4]])
    assert.equal(a.trail.length, 4)
    assert.equal(a.tick, 1)
    assert.equal(a.status, "playing")
    assert.equal(JSON.stringify(snap(s)), frozen)

    const b = move(a, "up")
    assert.deepEqual(cells(b.trail), [[5, 3], [5, 4], [4, 4], [3, 4]])
    assert.deepEqual(snap(b.dir), {x: 0, y: -1})
    assert.equal(b.tick, 2)

    const c = move(b, "left")
    assert.deepEqual(cells(c.trail), [[4, 3], [5, 3], [5, 4], [4, 4]])
    assert.deepEqual(snap(c.dir), {x: -1, y: 0})
})

test("fast input buffers two turns, filters reversals/duplicates and ignores overflow", () => {
    const s = empty(playing({cols: 9, rows: 9, seed: 4}))
    assert.equal(R.turn(s, "right"), s)
    assert.equal(R.turn(s, "left"), s)
    assert.equal(R.turn(s, "diagonal"), s)
    assert.equal(R.turn(s, null), s)
    assert.equal(R.turn(s, {x: 0, y: 0}), s)
    assert.equal(R.turn(s, {x: 2, y: 0}), s)

    const up = R.turn(s, "up")
    assert.deepEqual(snap(up.pending), [{x: 0, y: -1}])
    assert.equal(R.turn(up, "down"), up)
    assert.equal(R.turn(up, "up"), up)

    const quick = R.turn(up, "left")
    assert.deepEqual(snap(quick.pending), [{x: 0, y: -1}, {x: -1, y: 0}])
    assert.equal(R.turn(quick, "down"), quick)

    const t1 = R.tick(quick)
    assert.deepEqual(snap(t1.dir), {x: 0, y: -1})
    assert.deepEqual(snap(t1.pending), [{x: -1, y: 0}])
    assert.equal(t1.trail[0].y, s.trail[0].y - 1)
    const t2 = R.tick(t1)
    assert.deepEqual(snap(t2.dir), {x: -1, y: 0})
    assert.deepEqual(snap(t2.pending), [])
    assert.equal(t2.trail[0].x, t1.trail[0].x - 1)

    // Pausar preserva a fila; retomar aplica a curva pendente.
    const paused = R.pause(quick)
    assert.equal(R.turn(paused, "down"), paused)
    assert.deepEqual(snap(R.tick(R.resume(paused)).dir), {x: 0, y: -1})

    // Curva em sequência válida (sobe e depois vira à direita) e entradas alternativas.
    assert.deepEqual(snap(R.turn(up, "right").pending), [{x: 0, y: -1}, {x: 1, y: 0}])
    assert.deepEqual(snap(R.turn(s, "DOWN").pending), [{x: 0, y: 1}])
    assert.deepEqual(snap(R.turn(s, {x: 0, y: 1}).pending), [{x: 0, y: 1}])
})

test("stars and blooms award points, grow the trail and never spawn on it", () => {
    const base = empty(playing({cols: 8, rows: 8, seed: 5, startLength: 4}))

    const star = R.tick(withItem(base, 5, 4, "star"))
    assert.equal(star.score, 10)
    assert.equal(star.collected, 1)
    assert.equal(star.trail.length, 5)
    assert.equal(star.growth, 0)
    assert.deepEqual(cells(star.trail), [[5, 4], [4, 4], [3, 4], [2, 4], [1, 4]])
    assert.equal(star.item.kind, "star")
    assert.equal(star.item.points, 10)
    assert.equal(star.item.grow, 1)
    assert.equal(star.trail.some(cell => cell.x === star.item.x && cell.y === star.item.y), false)

    // Flor: +25 pontos e +2 de crescimento (1 imediato, 1 no próximo movimento).
    const bloom = R.tick(withItem(base, 5, 4, "bloom"))
    assert.equal(bloom.score, 25)
    assert.equal(bloom.collected, 1)
    assert.equal(bloom.trail.length, 5)
    assert.equal(bloom.growth, 1)
    assert.equal(bloom.item.kind, "star")
    const after = R.tick({...bloom, item: null})
    assert.equal(after.score, 25)
    assert.equal(after.trail.length, 6)
    assert.equal(after.growth, 0)
    assert.deepEqual(cells(after.trail), [[6, 4], [5, 4], [4, 4], [3, 4], [2, 4], [1, 4]])

    // Item sem points/grow explícitos deriva do kind.
    const plain = R.tick({...base, item: {x: 5, y: 4, kind: "bloom"}})
    assert.equal(plain.score, 25)
    assert.equal(plain.growth, 1)
    assert.equal(R.POINTS.star, 10)
    assert.equal(R.GROWTH.bloom, 2)

    // O quinto item do ciclo é uma flor.
    let cycle = empty(playing({cols: 12, rows: 5, seed: 2, startLength: 4}))
    const kinds = []
    for (let i = 0; i < 5; ++i) {
        const h = cycle.trail[0]
        cycle = R.tick(withItem(cycle, h.x + 1, h.y, "star"))
        kinds.push(cycle.item.kind)
        assert.equal(cycle.trail.some(cell => cell.x === cycle.item.x && cell.y === cycle.item.y), false)
    }
    assert.deepEqual(kinds, ["star", "star", "star", "bloom", "star"])
    assert.equal(cycle.score, 50)
    assert.equal(cycle.collected, 5)
    assert.equal(cycle.trail.length, 9)

    // Item desconhecido é consumido, mas não pontua nem cresce.
    const odd = R.tick({...base, item: {x: 5, y: 4, kind: "seed"}})
    assert.equal(odd.score, 0)
    assert.equal(odd.growth, 0)
    assert.equal(odd.collected, 1)
    assert.equal(odd.trail.length, 4)
})

test("solid borders end the trail at every edge; open borders wrap around", () => {
    const delta = {up: [0, -1], down: [0, 1], left: [-1, 0], right: [1, 0]}
    for (const dir of ["up", "down", "left", "right"]) {
        let s = empty(playing({cols: 6, rows: 6, seed: 8, startLength: 3}))
        // A trilha começa para a direita; virar à esquerda de imediato seria
        // reversão (ignorada), então sobe primeiro para encarar a esquerda.
        if (dir === "left") {
            s = move(s, "up")
            s = move(s, "left")
        }
        let steps = 0
        while (s.status === "playing" && steps < 20) {
            s = move(s, dir)
            ++steps
        }
        assert.equal(s.status, "over", dir)
        assert.equal(s.reason, "wall", dir)
        assert.equal(s.score, 0, dir)
        const [dx, dy] = delta[dir]
        const h = head(s)
        assert.ok(h[0] + dx < 0 || h[0] + dx >= 6 || h[1] + dy < 0 || h[1] + dy >= 6, dir)
        assert.equal(R.tick(s), s)
    }

    let up = empty(playing({cols: 6, rows: 6, seed: 8, startLength: 3}))
    for (let i = 0; i < 3; ++i) up = move(up, "up")
    assert.equal(up.trail[0].y, 0)
    assert.equal(up.status, "playing")
    const beforeWall = cells(up.trail)
    const hit = move(up, "up")
    assert.equal(hit.status, "over")
    assert.equal(hit.reason, "wall")
    assert.deepEqual(cells(hit.trail), beforeWall)
    assert.equal(hit.score, 0)

    // A fila de curvas é limpa ao colidir com a borda.
    const queued = R.turn(R.turn(up, "left"), "up")
    const sideways = R.tick(queued)
    assert.equal(sideways.status, "playing")
    assert.deepEqual(snap(sideways.pending), [{x: 0, y: -1}])
    const crashed = R.tick(sideways)
    assert.equal(crashed.status, "over")
    assert.equal(crashed.reason, "wall")
    assert.deepEqual(snap(crashed.pending), [])

    const wraps = {
        right: [[3, 2], [4, 2], [0, 2]],
        left: [[0, 1], [4, 1], [3, 1]],
        up: [[2, 1], [2, 0], [2, 4]],
        down: [[2, 3], [2, 4], [2, 0]]
    }
    for (const dir of ["right", "left", "up", "down"]) {
        let s = empty(playing({cols: 5, rows: 5, seed: 6, startLength: 3, borders: false}))
        if (dir === "left") {
            s = move(s, "up")
            s = move(s, "left")
        }
        const seen = []
        for (let i = 0; i < 3; ++i) {
            s = move(s, dir)
            seen.push([s.trail[0].x, s.trail[0].y])
        }
        assert.deepEqual(seen, wraps[dir], dir)
        assert.equal(s.status, "playing", dir)
    }

    const solid = playing({cols: 5, rows: 5, seed: 6})
    const open = R.setBorders(solid, false)
    assert.equal(open.borders, false)
    assert.equal(solid.borders, true)
    assert.equal(R.setBorders(open, false), open)
    assert.equal(R.setBorders(open, true).borders, true)
})

test("self collision allows chasing the moving tail but not a growing tail, and detects loops", () => {
    const s = empty(playing({cols: 8, rows: 8, seed: 5, startLength: 4}))
    const loop = {...s, trail: [{x: 4, y: 4}, {x: 4, y: 5}, {x: 3, y: 5}, {x: 3, y: 4}], dir: {x: -1, y: 0}, pending: [], growth: 0}

    const chased = R.tick(loop)
    assert.equal(chased.status, "playing")
    assert.deepEqual(cells(chased.trail), [[3, 4], [4, 4], [4, 5], [3, 5]])

    const frozen = R.tick({...loop, growth: 1})
    assert.equal(frozen.status, "over")
    assert.equal(frozen.reason, "self")
    assert.deepEqual(cells(frozen.trail), [[4, 4], [4, 5], [3, 5], [3, 4]])
    assert.equal(frozen.growth, 1)

    let lap = empty(playing({cols: 8, rows: 7, seed: 5, startLength: 5}))
    lap = move(lap, "up")
    lap = move(lap, "left")
    assert.equal(lap.status, "playing")
    lap = move(lap, "down")
    assert.equal(lap.status, "over")
    assert.equal(lap.reason, "self")
    assert.deepEqual(head(lap), [3, 2])
    assert.equal(R.tick(lap), lap)
    assert.equal(R.turn(lap, "left"), lap)
})

test("filling the grid ends the run as won and ignores further input", () => {
    let s = R.start(R.create({cols: 4, rows: 4, seed: 1, startLength: 3}))
    assert.deepEqual(cells(s.trail), [[2, 2], [1, 2], [0, 2]])
    const turns = ["up", "left", "left", "up", "right", "right", "right", "down", "down", "down", "left", "left", "left"]
    const targets = [[2, 1], [1, 1], [0, 1], [0, 0], [1, 0], [2, 0], [3, 0], [3, 1], [3, 2], [3, 3], [2, 3], [1, 3], [0, 3]]
    for (let i = 0; i < targets.length; ++i) {
        const [x, y] = targets[i]
        const last = i === targets.length - 1
        s = R.turn(s, turns[i])
        s = R.tick(withItem(s, x, y, last ? "bloom" : "star"))
        assert.deepEqual(head(s), [x, y])
        assert.equal(s.trail.length, 3 + i + 1)
        if (!last) {
            assert.equal(s.status, "playing")
            assert.equal(s.score, 10 * (i + 1))
        }
    }
    assert.equal(s.status, "won")
    assert.equal(s.reason, "")
    assert.equal(s.score, 145)
    assert.equal(s.collected, 13)
    assert.equal(s.growth, 0)
    assert.equal(s.item, null)
    assert.equal(s.trail.length, 16)
    assert.equal(new Set(cells(s.trail).map(cell => cell.join(","))).size, 16)
    assert.equal(R.freeCells(s).length, 0)

    assert.equal(R.tick(s), s)
    assert.equal(R.turn(s, "up"), s)
    assert.equal(R.pause(s), s)
    assert.equal(R.resume(s), s)
    assert.equal(R.togglePause(s), s)

    const again = R.restart(s)
    assert.equal(again.status, "playing")
    assert.equal(again.score, 0)
    assert.equal(again.collected, 0)
    assert.equal(again.growth, 0)
    assert.equal(again.tick, 0)
    assert.equal(again.cols, 4)
    assert.equal(again.rows, 4)
    assert.equal(again.borders, true)
    assert.equal(again.speed, 1)
    assert.deepEqual(cells(again.trail), [[2, 2], [1, 2], [0, 2]])
    assert.ok(again.item && again.item.kind === "star")
})

test("pause/resume, speed, borders, reset and restart keep the chosen configuration", () => {
    const started = empty(playing({cols: 9, rows: 7, seed: 9, borders: false, speed: 2, startLength: 3}))
    assert.deepEqual(cells(started.trail), [[4, 3], [3, 3], [2, 3]])
    assert.equal(started.initialSeed, 9)
    const s = R.tick(started)
    assert.equal(s.tick, 1)

    const paused = R.pause(s)
    assert.equal(paused.status, "paused")
    assert.equal(R.tick(paused), paused)
    assert.equal(R.turn(paused, "up"), paused)
    assert.equal(R.pause(paused), paused)
    assert.equal(R.start(paused), paused)
    assert.equal(R.resume(paused).status, "playing")
    assert.equal(R.togglePause(s).status, "paused")
    assert.equal(R.togglePause(paused).status, "playing")
    assert.equal(R.resume(s), s)
    assert.equal(R.pause(R.create({})).status, "idle")
    assert.equal(R.togglePause(R.create({})).status, "idle")

    assert.equal(R.setSpeed(s, 0).speed, 0)
    assert.equal(R.setSpeed(s, 1).speed, 1)
    assert.equal(R.setSpeed(s, 99).speed, 2)
    assert.equal(R.setSpeed(s, -4).speed, 0)
    assert.equal(R.setSpeed(s, "0").speed, 0)
    assert.equal(R.setSpeed(s, NaN), s)
    assert.equal(R.setSpeed(s, null), s)
    assert.equal(R.setSpeed(s, ""), s)
    assert.equal(R.setSpeed(s, 2), s)
    assert.equal(R.interval({speed: 0}), 235)
    assert.equal(R.interval({speed: 1}), 170)
    assert.equal(R.interval({speed: 2}), 120)
    assert.equal(R.interval({speed: 42}), 120)
    assert.equal(R.interval(null), 170)
    const slower = R.setSpeed(s, 0)
    assert.deepEqual(cells(slower.trail), cells(s.trail))
    assert.equal(slower.tick, s.tick)
    assert.equal(slower.score, s.score)

    const original = JSON.stringify(snap(s))
    const idle = R.reset(s)
    assert.equal(idle.status, "idle")
    assert.equal(idle.cols, 9)
    assert.equal(idle.rows, 7)
    assert.equal(idle.borders, false)
    assert.equal(idle.speed, 2)
    assert.equal(idle.startLength, 3)
    assert.equal(idle.initialSeed, 9)
    assert.notEqual(idle.seed, s.seed)
    assert.equal(idle.score, 0)
    assert.equal(idle.collected, 0)
    assert.equal(idle.growth, 0)
    assert.equal(idle.tick, 0)
    assert.deepEqual(cells(idle.trail), [[4, 3], [3, 3], [2, 3]])
    assert.deepEqual(snap(idle.dir), {x: 1, y: 0})
    assert.deepEqual(snap(idle.pending), [])
    assert.ok(idle.item && !idle.trail.some(cell => cell.x === idle.item.x && cell.y === idle.item.y))
    assert.equal(JSON.stringify(snap(s)), original)

    const restarted = R.restart(paused)
    assert.equal(restarted.status, "playing")
    assert.equal(restarted.cols, 9)
    assert.equal(restarted.rows, 7)
    assert.equal(restarted.borders, false)
    assert.equal(restarted.speed, 2)
    assert.equal(restarted.score, 0)
    assert.equal(restarted.tick, 0)
    assert.equal(restarted.initialSeed, 9)
    assert.deepEqual(cells(restarted.trail), [[4, 3], [3, 3], [2, 3]])
    assert.ok(restarted.item)
})

test("edge cases: invalid options clamp, invalid input is ignored and null states are safe", () => {
    const d = R.create()
    assert.deepEqual([d.cols, d.rows, d.borders, d.speed, d.startLength], [15, 11, true, 1, 4])
    const weird = R.create({cols: 0, rows: -4, speed: 99, seed: -7, startLength: 999, borders: 0})
    assert.deepEqual([weird.cols, weird.rows, weird.speed, weird.startLength, weird.borders], [3, 3, 2, 2, false])
    assert.equal(weird.initialSeed, 7)
    assert.deepEqual(cells(weird.trail), [[1, 1], [0, 1]])
    assert.ok(weird.item && !weird.trail.some(cell => cell.x === weird.item.x && cell.y === weird.item.y))
    const sameSeed = R.create({cols: 3, rows: 3, seed: -7})
    assert.deepEqual(snap(sameSeed.item), snap(weird.item))
    assert.equal(sameSeed.seed, weird.seed)
    const zeroSeed = R.create({cols: 3, rows: 3, seed: 0, startLength: 1})
    assert.equal(zeroSeed.initialSeed, 1)
    assert.equal(zeroSeed.startLength, 2)
    const nanSeed = R.create({cols: 3, rows: 3, seed: "abc", startLength: null})
    assert.equal(nanSeed.initialSeed, 1)
    assert.equal(nanSeed.startLength, 2)
    const huge = R.create({cols: 99, rows: 99, speed: -5, startLength: 2})
    assert.deepEqual([huge.cols, huge.rows, huge.speed], [40, 40, 0])
    assert.equal(R.create(null).cols, 15)
    assert.equal(R.create(undefined).rows, 11)

    for (const fn of ["start", "pause", "resume", "togglePause", "reset", "restart"]) assert.equal(R[fn](null), null)
    assert.equal(R.tick(null), null)
    assert.equal(R.turn(null, "up"), null)
    assert.equal(R.setSpeed(null, 1), null)
    assert.equal(R.setBorders(null, true), null)
    assert.equal(R.interval(null), 170)
    assert.deepEqual(snap(R.freeCells(null)), [])

    const s = playing({cols: 7, rows: 7, seed: 13, startLength: 3})
    for (const bad of ["banana", "", null, undefined, 5, {x: 2, y: 0}, {x: 0, y: 0}, "constructor", "toString", "__proto__"])
        assert.equal(R.turn(s, bad), s)

    const occupied = new Set(cells(s.trail).map(cell => cell.join(",")))
    assert.equal(occupied.size, s.trail.length)
    assert.equal(R.freeCells(s).length, 49 - s.trail.length)
    assert.equal(R.freeCells(s).some(cell => cell.x === s.item.x && cell.y === s.item.y), true)

    for (let seed = 1; seed <= 24; ++seed) {
        const garden = playing({cols: 6, rows: 5, seed: seed, startLength: 3})
        assert.equal(R.freeCells(garden).some(cell => cell.x === garden.item.x && cell.y === garden.item.y), true, "seed " + seed)
        assert.equal(garden.item.kind, "star")
        assert.equal(garden.item.points, 10)
        assert.equal(garden.item.grow, 1)
    }
})

test("transitions never mutate the previous state", () => {
    const s = playing({cols: 8, rows: 8, seed: 21, startLength: 4})
    const before = JSON.stringify(snap(s))
    const turned = R.turn(s, "up")
    R.tick(turned)
    R.setSpeed(s, 0)
    R.setBorders(s, false)
    R.pause(s)
    R.reset(s)
    R.restart(s)
    assert.equal(JSON.stringify(snap(s)), before)

    const withStar = {...s, item: {x: s.trail[0].x + 1, y: s.trail[0].y, kind: "star", points: 10, grow: 1}}
    const starBefore = JSON.stringify(snap(withStar))
    R.tick(withStar)
    assert.equal(JSON.stringify(snap(withStar)), starBefore)
})
