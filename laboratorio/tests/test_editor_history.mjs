import test from "node:test"
import assert from "node:assert/strict"
import * as History from "../EditorHistory.js"

test("records edits and undoes them without mutating the draft", () => {
    let state = History.create({clock:{x:.1,y:.2,zoom:1}})
    state = History.record(state, {clock:{x:.3,y:.2,zoom:1}})
    const undone = History.undo(state)
    assert.deepEqual(undone.current, {clock:{x:.1,y:.2,zoom:1}})
    assert.equal(undone.past.length, 0)
    assert.deepEqual(state.current, {clock:{x:.3,y:.2,zoom:1}})
})

test("redo restores the undone edit and a new edit clears redo", () => {
    let state = History.create({clock:{x:0,y:0,zoom:1}})
    state = History.record(state, {clock:{x:.2,y:0,zoom:1}})
    state = History.undo(state)
    state = History.redo(state)
    assert.equal(state.current.clock.x, .2)
    state = History.undo(state)
    state = History.record(state, {clock:{x:.4,y:0,zoom:1}})
    assert.equal(state.future.length, 0)
})

test("reset starts a fresh history", () => {
    let state = History.create({a:1})
    state = History.record(state, {a:2})
    state = History.create({a:1})
    assert.equal(state.past.length, 0)
    assert.equal(state.future.length, 0)
})
