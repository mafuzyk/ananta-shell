// Pure decisions for local film playback in the Ananta shell. Shared by
// FilmSurface.qml and VideoTile.qml through `import "FilmRules.js" as FilmRules`.
// No Qt objects, DOM, filesystem, network, IPC, timers or process execution
// live here, so the same rules run under `node --test` with HOME=/nonexistent.

const MEDIA_EXTENSIONS = ["mp4", "mkv", "mov", "webm", "m4v", "ogv"]
const DEFAULTS = {
    widgetVideoPath: "",
    widgetVideoMuted: true,
    widgetVideoLoop: true
}
const DEFAULT_VOLUME = 0.6
const MAX_PATH = 4096

function extensions() {
    return MEDIA_EXTENSIONS.slice()
}

function defaults() {
    return Object.assign({}, DEFAULTS)
}

function flag(value, fallback) {
    return value === undefined || value === null ? fallback : !!value
}

function extension(value) {
    if (typeof value !== "string") return ""
    const name = value.slice(value.lastIndexOf("/") + 1)
    const dot = name.lastIndexOf(".")
    if (dot <= 0) return ""
    return name.slice(dot + 1).toLowerCase()
}

// Accepts only absolute local files with one of the allowed container
// extensions. URLs, playlists, HTML, control characters, backslashes, empty
// segments and traversal segments are rejected before any URL is produced.
function sanitizePath(value) {
    if (typeof value !== "string") return ""
    const path = value
    if (!path.length || path.length > MAX_PATH) return ""
    if (path !== path.trim()) return ""
    if (path.charAt(0) !== "/" || path.charAt(1) === "/") return ""
    if (path.indexOf("\\") >= 0) return ""
    for (let i = 0; i < path.length; ++i) {
        const code = path.charCodeAt(i)
        if (code < 0x20 || (code >= 0x7f && code <= 0x9f)) return ""
    }
    const parts = path.split("/")
    if (parts[0] !== "") return ""
    for (let i = 1; i < parts.length; ++i) {
        const part = parts[i]
        if (!part.length || part === "." || part === "..") return ""
    }
    const name = parts[parts.length - 1]
    const dot = name.lastIndexOf(".")
    if (dot <= 0) return ""
    const ext = name.slice(dot + 1).toLowerCase()
    if (MEDIA_EXTENSIONS.indexOf(ext) < 0) return ""
    return path
}

function isAllowedMedia(value) {
    return sanitizePath(value).length > 0
}

function encodeSegment(part) {
    return encodeURIComponent(part).replace(/[!'()*]/g, function (character) {
        return "%" + character.charCodeAt(0).toString(16).toUpperCase()
    })
}

// Returns a percent-encoded local file URL, or an empty string when the path
// is not an allowed local media file. It never produces a network URL.
function sourceUrl(value) {
    const path = sanitizePath(value)
    if (!path.length) return ""
    const parts = path.split("/")
    const encoded = []
    for (let i = 1; i < parts.length; ++i) {
        try {
            encoded.push(encodeSegment(parts[i]))
        } catch (error) {
            return ""
        }
    }
    return "file:///" + encoded.join("/")
}

function clampVolume(value, fallback) {
    const base = typeof fallback === "number" && isFinite(fallback) ? fallback : DEFAULT_VOLUME
    const safeBase = Math.max(0, Math.min(1, base))
    if (value === undefined || value === null || value === "" || typeof value === "boolean")
        return safeBase
    const number = Number(value)
    if (!isFinite(number)) return safeBase
    return Math.max(0, Math.min(1, number))
}

function settings(setup) {
    const source = setup && typeof setup === "object" ? setup : {}
    const rawValue = source.widgetVideoPath
    const raw = typeof rawValue === "string" ? rawValue : ""
    const path = sanitizePath(raw)
    const badType = rawValue !== undefined && rawValue !== null && typeof rawValue !== "string"
    return {
        path: path,
        muted: flag(source.widgetVideoMuted, DEFAULTS.widgetVideoMuted),
        loop: flag(source.widgetVideoLoop, DEFAULTS.widgetVideoLoop),
        volume: DEFAULT_VOLUME,
        rejected: badType || (raw.length > 0 && path.length === 0)
    }
}

function isLocked(host) {
    const guard = host && host.guard ? host.guard : null
    return !!(guard && (guard.locked === true || guard.secure === true))
}

function isExiting(host) {
    const tools = host && host.tools ? host.tools : null
    return !!(tools && tools.page === "logout")
}

function gate(input) {
    const source = input && typeof input === "object" ? input : {}
    const locked = flag(source.locked, false)
    const editing = flag(source.editing, false)
    const visible = flag(source.visible, true)
    const exiting = flag(source.exiting, false)
    return {
        locked: locked,
        editing: editing,
        visible: visible,
        exiting: exiting,
        blocked: locked || editing || !visible || exiting
    }
}

// A block always clears the user's play intent. Leaving the block never turns
// it back on: only a new click can request playback again.
function afterBlock(previous, blocked) {
    return blocked ? false : !!previous
}

function intent(previous, blocked, playing, event) {
    if (event === "exit" || event === "block" || event === "stop") return false
    if (blocked) return false
    if (event === "play") return true
    if (event === "pause") return false
    if (event === "toggle") return playing ? false : true
    return !!previous
}

function shouldPlay(requested, blocked, broken, allowed) {
    return !!requested && !blocked && !broken && !!allowed
}

function fraction(position, duration) {
    const value = Number(position)
    const total = Number(duration)
    if (!isFinite(value) || !isFinite(total) || total <= 0) return 0
    return Math.max(0, Math.min(1, value / total))
}

function seekTarget(value, duration) {
    const ms = Number(value)
    if (!isFinite(ms)) return 0
    const total = Number(duration)
    const capped = isFinite(total) && total > 0 ? Math.min(ms, total) : ms
    return Math.max(0, Math.round(capped))
}

function clockText(value) {
    const ms = Number(value)
    if (!isFinite(ms) || ms <= 0) return "0:00"
    const total = Math.floor(ms / 1000)
    const minutes = Math.floor(total / 60)
    const seconds = total % 60
    return minutes + ":" + (seconds < 10 ? "0" : "") + seconds
}
