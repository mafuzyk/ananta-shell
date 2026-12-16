// Pure rules for the notepad overlay. Notes are only prefs.notes strings;
// nothing here reads files, talks to the network or runs commands.

var MAX_NOTES = 120;
var MAX_CHARS = 2400;
var AUTOSAVE_MS = 800;
var DEFAULTS = {
    monospace: false, font: "", size: 15, numbers: false, autosave: true,
    side: "center", opacity: 98, gap: 16, compact: false
};

function finiteNumber(value, fallback) {
    var n = Number(value);
    return typeof value !== "boolean" && value !== "" && value !== null && isFinite(n) ? n : fallback;
}

function clampInt(value, min, max, fallback) {
    var n = finiteNumber(value, fallback);
    n = Math.round(n);
    return n < min ? min : n > max ? max : n;
}

function appearance(setup) {
    var s = setup && typeof setup === "object" ? setup : {};
    var side = s.noteSide === "left" || s.noteSide === "right" ? s.noteSide : "center";
    var font = typeof s.noteFont === "string" ? s.noteFont.trim() : "";
    return {
        monospace: s.noteMonospace === true,
        font: font,
        size: clampInt(s.noteSize, 11, 24, DEFAULTS.size),
        numbers: s.noteNumbers === true,
        autosave: s.noteAutosave !== false,
        side: side,
        opacity: clampInt(s.noteOpacity, 40, 100, DEFAULTS.opacity),
        gap: clampInt(s.noteGap, 0, 80, DEFAULTS.gap),
        compact: s.noteCompact === true
    };
}

// Same limits and sanitising as the desktop profile loader.
function readNotes(value) {
    if (!Array.isArray(value)) return [];
    var out = [];
    for (var i = 0; i < value.length && out.length < MAX_NOTES; ++i) {
        if (typeof value[i] === "string") out.push(value[i].slice(0, MAX_CHARS));
    }
    return out;
}

function sameNotes(a, b) {
    if (!Array.isArray(a) || !Array.isArray(b) || a.length !== b.length) return false;
    for (var i = 0; i < a.length; ++i) if (a[i] !== b[i]) return false;
    return true;
}

function canonical(text) {
    return text === null || text === undefined ? "" : String(text).trim();
}

function titleOf(text, fallback) {
    var raw = text === null || text === undefined ? "" : String(text);
    var line = raw.split("\n")[0].trim();
    if (line) return line;
    return fallback === undefined ? "" : String(fallback);
}

function previewOf(text) {
    var raw = text === null || text === undefined ? "" : String(text);
    var cut = raw.indexOf("\n");
    if (cut < 0) return "";
    return raw.slice(cut + 1).replace(/\s+/g, " ").trim();
}

// Renames by replacing only the first line; the body is preserved.
function renameNote(text, title) {
    var raw = text === null || text === undefined ? "" : String(text);
    var cut = raw.indexOf("\n");
    var rest = cut < 0 ? "" : raw.slice(cut);
    var line = (title === null || title === undefined ? "" : String(title)).replace(/[\r\n]+/g, " ").trim();
    return canonical(line + rest);
}

function fold(value) {
    var raw = value === null || value === undefined ? "" : String(value);
    return raw.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
}

function terms(query) {
    var folded = fold(query).trim();
    return folded ? folded.split(/\s+/) : [];
}

function matches(text, query) {
    var wanted = terms(query);
    if (!wanted.length) return true;
    var haystack = fold(text);
    for (var i = 0; i < wanted.length; ++i)
        if (haystack.indexOf(wanted[i]) < 0) return false;
    return true;
}

function filterNotes(notes, query) {
    var list = Array.isArray(notes) ? notes : [];
    var out = [];
    for (var i = 0; i < list.length; ++i) {
        if (typeof list[i] !== "string" || !matches(list[i], query)) continue;
        out.push({
            index: i, text: list[i], title: titleOf(list[i], ""),
            preview: previewOf(list[i]), length: list[i].length
        });
    }
    return out;
}

function counts(text, cursor) {
    var raw = text === null || text === undefined ? "" : String(text);
    var trimmed = raw.trim();
    var lines = raw.split("\n").length;
    var limit = raw.length;
    var pos = finiteNumber(cursor, limit);
    pos = Math.max(0, Math.min(limit, Math.floor(pos)));
    var before = raw.slice(0, pos);
    var line = before.split("\n").length;
    var lastBreak = before.lastIndexOf("\n");
    var column = pos - (lastBreak + 1) + 1;
    var words = trimmed ? trimmed.split(/\s+/).length : 0;
    var tooLong = raw.length > MAX_CHARS;
    var empty = trimmed.length === 0;
    return {
        rawLength: raw.length, length: trimmed.length, chars: raw.length, words: words,
        lines: lines, line: line, column: column,
        tooLong: tooLong, empty: empty, valid: !tooLong && !empty
    };
}

function validate(text) {
    var raw = text === null || text === undefined ? "" : String(text);
    var value = raw.trim();
    var reason = raw.length > MAX_CHARS ? "limit" : value.length === 0 ? "empty" : "";
    return {
        ok: reason === "", reason: reason, value: reason === "" ? value : "",
        rawLength: raw.length, length: value.length
    };
}

// Trailing or leading outer whitespace is removed on save, so it never makes
// a note look dirty forever while the autosave debounce runs.
function isDirty(draft, base) {
    return canonical(draft) !== canonical(base);
}

function numberRange(from, to) {
    var a = Math.floor(Number(from));
    var b = Math.floor(Number(to));
    if (!isFinite(a) || !isFinite(b) || b < a) return "";
    if (a < 1) a = 1;
    if (b - a > 5000) b = a + 5000;
    var out = [];
    for (var i = a; i <= b; ++i) out.push(String(i));
    return out.join("\n");
}

// Saves at an index, or creates a new note at the front like DeskEditor.
function saveNote(notes, index, text) {
    var list = Array.isArray(notes) ? notes.slice() : [];
    var check = validate(text);
    var at = Math.floor(Number(index));
    if (!check.ok) return { ok: false, notes: list, index: index, error: check.reason, value: "" };
    if (!isFinite(at) || at < 0) {
        if (list.length >= MAX_NOTES) return { ok: false, notes: list, index: index, error: "limit-notes", value: "" };
        return { ok: true, notes: [check.value].concat(list), index: 0, error: "", value: check.value };
    }
    if (at >= list.length) return { ok: false, notes: list, index: index, error: "missing", value: "" };
    var next = list.slice();
    next[at] = check.value;
    return { ok: true, notes: next, index: at, error: "", value: check.value };
}

function duplicateNote(notes, index) {
    var list = Array.isArray(notes) ? notes.slice() : [];
    var at = Math.floor(Number(index));
    if (!isFinite(at) || at < 0 || at >= list.length) return { ok: false, notes: list, index: index, error: "missing" };
    if (list.length >= MAX_NOTES) return { ok: false, notes: list, index: index, error: "limit-notes" };
    var next = list.slice();
    next.splice(at + 1, 0, list[at]);
    return { ok: true, notes: next, index: at + 1, error: "" };
}

function removeNote(notes, index) {
    var list = Array.isArray(notes) ? notes.slice() : [];
    var at = Math.floor(Number(index));
    if (!isFinite(at) || at < 0 || at >= list.length) return { ok: false, notes: list, removed: null, error: "missing" };
    var removed = { text: list[at], index: at };
    var next = list.slice();
    next.splice(at, 1);
    return { ok: true, notes: next, removed: removed, error: "" };
}

function restoreNote(notes, removed, at) {
    var list = Array.isArray(notes) ? notes.slice() : [];
    if (!removed || typeof removed.text !== "string") return { ok: false, notes: list, index: -1, error: "missing" };
    var check = validate(removed.text);
    if (!check.ok) return { ok: false, notes: list, index: -1, error: "invalid" };
    if (list.length >= MAX_NOTES) return { ok: false, notes: list, index: -1, error: "limit-notes" };
    var wanted = at === undefined ? Number(removed.index) : Number(at);
    if (!isFinite(wanted)) wanted = list.length;
    var pos = Math.max(0, Math.min(list.length, Math.floor(wanted)));
    var next = list.slice();
    next.splice(pos, 0, removed.text);
    return { ok: true, notes: next, index: pos, error: "" };
}

// Finds where the note being edited went after the list changed outside.
// "same" and "moved" are safe to follow; "changed" and "missing" need care.
function locate(notes, index, baseText) {
    var list = Array.isArray(notes) ? notes : [];
    var at = Math.floor(Number(index));
    if (!isFinite(at) || at < 0) return { state: "missing", index: -1 };
    if (at < list.length && list[at] === baseText) return { state: "same", index: at };
    var best = -1, distance = Infinity;
    for (var j = 0; j < list.length; ++j) {
        if (list[j] !== baseText) continue;
        var d = Math.abs(j - at);
        if (d < distance) { best = j; distance = d; }
    }
    if (best >= 0) return { state: "moved", index: best };
    if (at < list.length) return { state: "changed", index: at };
    return { state: "missing", index: -1 };
}

function autosaveAllowed(options) {
    var o = options || {};
    if (o.autosave !== true) return false;
    if (o.dirty !== true) return false;
    if (o.conflict) return false;
    if (o.dialog) return false;
    if (o.valid === false) return false;
    var at = Math.floor(Number(o.index));
    if (!(at >= 0) && Number(o.count) >= MAX_NOTES) return false;
    return true;
}

// Decides what an open editor should do after prefs.notes changes elsewhere.
// Dirty drafts are never overwritten: changed or missing notes become a
// conflict that QML keeps in the editor until the person chooses an exit.
function reconcile(notes, index, baseText, draft) {
    var list = Array.isArray(notes) ? notes.slice() : [];
    var at = Math.floor(Number(index));
    if (!isFinite(at) || at < 0) return { action: "keep", index: -1, snapshot: list, conflict: "", dirty: isDirty(draft, baseText) };
    var dirty = isDirty(draft, baseText);
    var where = locate(list, at, baseText);
    if (where.state === "same" || where.state === "moved")
        return { action: "follow", index: where.index, snapshot: list, conflict: "", dirty: dirty };
    if (!dirty) {
        if (where.state === "missing")
            return { action: "reload-fallback", index: Math.min(at, list.length - 1), snapshot: list, conflict: "", dirty: false };
        return { action: "reload", index: where.index, snapshot: list, conflict: "", dirty: false };
    }
    return { action: "conflict", index: at, snapshot: list, conflict: where.state, dirty: true };
}
