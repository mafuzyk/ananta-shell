.pragma library

function copy(value) {
    return JSON.parse(JSON.stringify(value))
}

function create(current) {
    return {current: copy(current), past: [], future: []}
}

function record(history, current) {
    return {
        current: copy(current),
        past: history.past.concat([copy(history.current)]),
        future: []
    }
}

function undo(history) {
    if (!history.past.length) return history
    const past = history.past.slice()
    const current = past.pop()
    return {current: copy(current), past, future: [copy(history.current)].concat(history.future)}
}

function redo(history) {
    if (!history.future.length) return history
    const future = history.future.slice()
    const current = future.shift()
    return {current: copy(current), past: history.past.concat([copy(history.current)]), future}
}
