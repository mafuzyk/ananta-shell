// Pure Qt 6 QML JS helpers for PipeWire audio routing and device classification.
// Imported via `import "AudioRoutes.js" as AudioRoutes`.

const MAX_VOLUME = 1.0

function asString(value) {
    return typeof value === "string" ? value.trim() : ""
}

function prop(node, key) {
    const props = node && node.properties
    if (!props || typeof props !== "object") return ""
    const val = props[key]
    if (val === undefined || val === null) return ""
    return String(val).trim()
}

function isTrueFlag(value) {
    if (value === true || value === 1) return true
    if (typeof value === "string") {
        const lower = value.trim().toLowerCase()
        return lower === "true" || lower === "1" || lower === "yes"
    }
    return false
}

function clampVolume(value, maxVolume) {
    const limit = typeof maxVolume === "number" && isFinite(maxVolume) && maxVolume > 0 ? maxVolume : MAX_VOLUME
    if (typeof value !== "number" || !isFinite(value)) return 0
    if (value < 0) return 0
    if (value > limit) return limit
    return value
}

function volumePercent(value) {
    if (typeof value !== "number" || !isFinite(value) || value <= 0) return 0
    return Math.round(value * 100)
}

function isMonitorNode(node) {
    if (!node || typeof node !== "object") return false
    const mediaClass = prop(node, "media.class").toLowerCase()
    if (mediaClass === "audio/source/monitor" || mediaClass.endsWith("/monitor")) return true
    if (isTrueFlag(node.properties && node.properties["node.monitor"])) return true
    if (isTrueFlag(node.properties && node.properties["stream.monitor"])) return true
    if (prop(node, "device.class").toLowerCase() === "monitor") return true
    if (prop(node, "media.role").toLowerCase() === "monitor") return true

    const name = asString(node.name).toLowerCase()
    if (name.endsWith(".monitor") || name.startsWith("monitor.")) return true

    const desc = asString(node.description).toLowerCase()
    const nick = asString(node.nickname).toLowerCase()
    if (!mediaClass || mediaClass.indexOf("source") >= 0 || mediaClass.indexOf("stream") >= 0) {
        if (desc.startsWith("monitor of ") || nick.startsWith("monitor of ")) return true
    }
    return false
}

function isVideoOrNonAudio(node, types) {
    if (!node || typeof node !== "object") return true
    const mediaClass = prop(node, "media.class").toLowerCase()
    if (mediaClass.startsWith("video/") || mediaClass.startsWith("midi/")) return true
    if (types && typeof node.type === "number") {
        if (typeof types.Video === "number" && types.Video !== 0 && (node.type & types.Video) !== 0) return true
        if (typeof types.VideoSource === "number" && node.type === types.VideoSource) return true
        if (typeof types.VideoSink === "number" && node.type === types.VideoSink) return true
        if (typeof types.Untracked === "number" && node.type === types.Untracked && !mediaClass) return true
    }
    return false
}

function isTrackableAudioNode(node, types) {
    if (!node || typeof node !== "object") return false
    if (!node.audio) return false
    if (isVideoOrNonAudio(node, types)) return false
    if (isMonitorNode(node)) return false
    return true
}

function classifyNode(node, types) {
    if (!isTrackableAudioNode(node, types)) return null

    const mediaClass = prop(node, "media.class").toLowerCase()
    if (mediaClass) {
        if (mediaClass === "audio/sink" || mediaClass === "audio/sink/virtual") return "output"
        if (mediaClass === "audio/source" || mediaClass === "audio/source/virtual") return "input"
        if (mediaClass === "stream/output/audio") return "playback"
        if (mediaClass === "stream/input/audio") return "recording"
        if (mediaClass === "audio/duplex") return node.isSink ? "output" : "input"
        if (mediaClass.indexOf("audio") < 0) return null
    }

    if (types && typeof node.type === "number") {
        if (typeof types.AudioOutStream === "number" && node.type === types.AudioOutStream) return "playback"
        if (typeof types.AudioInStream === "number" && node.type === types.AudioInStream) return "recording"
        if (typeof types.AudioSink === "number" && node.type === types.AudioSink) return "output"
        if (typeof types.AudioSource === "number" && node.type === types.AudioSource) return "input"
        if (typeof types.AudioDuplex === "number" && node.type === types.AudioDuplex) {
            return node.isSink ? "output" : "input"
        }
    }

    if (node.isStream === true) {
        if (node.isSink === true) return "playback"
        if (node.isSink === false) return "recording"
        return null
    }
    if (node.isStream === false) {
        if (node.isSink === true) return "output"
        if (node.isSink === false) return "input"
    }
    return null
}

function displayName(node, kind, fallback) {
    const fb = asString(fallback) || "Audio"
    if (!node || typeof node !== "object") return fb
    if (kind === "playback" || kind === "recording") {
        return prop(node, "application.name")
            || asString(node.nickname)
            || asString(node.description)
            || prop(node, "media.name")
            || asString(node.name)
            || fb
    }
    return asString(node.nickname)
        || asString(node.description)
        || prop(node, "node.description")
        || prop(node, "device.description")
        || asString(node.name)
        || fb
}

function subtitleForNode(node, kind, title) {
    if (!node || typeof node !== "object") return ""
    const primary = asString(title).toLowerCase()
    let candidate = ""
    if (kind === "playback" || kind === "recording") {
        candidate = prop(node, "media.name")
    } else {
        candidate = prop(node, "device.profile.description") || prop(node, "device.nick")
    }
    if (!candidate) return ""
    return candidate.toLowerCase() === primary ? "" : candidate
}

function iconForNode(node, kind, muted) {
    if (muted) return (kind === "input" || kind === "recording") ? "mic_off" : "volume_off"
    const hints = [
        prop(node, "device.icon-name"),
        prop(node, "device.form-factor"),
        prop(node, "device.bus"),
        asString(node && node.name),
        asString(node && node.description)
    ].join(" ").toLowerCase()

    if (kind === "input") {
        if (hints.indexOf("headset") >= 0 || hints.indexOf("headphone") >= 0) return "headset"
        if (hints.indexOf("bluetooth") >= 0 || hints.indexOf("bluez") >= 0) return "bluetooth"
        return "mic"
    }
    if (kind === "recording") return "mic"
    if (kind === "playback") return "music_note"

    if (hints.indexOf("headphone") >= 0 || hints.indexOf("headset") >= 0 || hints.indexOf("earbud") >= 0) {
        return "headphones"
    }
    if (hints.indexOf("bluetooth") >= 0 || hints.indexOf("bluez") >= 0) return "bluetooth"
    if (hints.indexOf("hdmi") >= 0 || hints.indexOf("displayport") >= 0 || hints.indexOf("tv") >= 0) return "monitor"
    if (hints.indexOf("usb") >= 0) return "devices"
    return "volume_up"
}

function sameNode(a, b) {
    if (!a || !b) return false
    if (a === b) return true
    if (typeof a.id === "number" && typeof b.id === "number") return a.id === b.id
    return false
}

function compareEntries(a, b) {
    if (a.isDefault !== b.isDefault) return a.isDefault ? -1 : 1
    if (a.kind !== b.kind) {
        if (a.kind === "playback") return -1
        if (b.kind === "playback") return 1
    }
    const at = a.title.toLowerCase()
    const bt = b.title.toLowerCase()
    if (at < bt) return -1
    if (at > bt) return 1
    return (a.id || 0) - (b.id || 0)
}

function collectRoutes(nodes, defaultSink, defaultSource, types, fallbacks) {
    const fb = fallbacks || {}
    const outputs = []
    const inputs = []
    const apps = []
    const tracked = []
    const seenIds = new Set()
    const seenRefs = new Set()

    function addTracked(node) {
        if (!node || typeof node !== "object") return
        if (seenRefs.has(node)) return
        seenRefs.add(node)
        tracked.push(node)
    }

    const list = Array.isArray(nodes) ? nodes : (nodes && typeof nodes.length === "number" ? Array.from(nodes) : [])
    for (let i = 0; i < list.length; ++i) {
        const node = list[i]
        if (!node || typeof node !== "object") continue
        if (typeof node.id === "number") {
            if (seenIds.has(node.id)) continue
            seenIds.add(node.id)
        }
        const kind = classifyNode(node, types)
        if (!kind) continue
        addTracked(node)

        const fallbackLabel = kind === "output" ? (fb.output || "Output")
            : kind === "input" ? (fb.input || "Input")
            : (fb.app || "App")
        const title = displayName(node, kind, fallbackLabel)
        const subtitle = subtitleForNode(node, kind, title)
        const isDefault = kind === "output" ? sameNode(node, defaultSink)
            : kind === "input" ? sameNode(node, defaultSource)
            : false
        const audio = node.audio
        const muted = !!(audio && audio.muted)
        const rawVolume = audio && typeof audio.volume === "number" && isFinite(audio.volume) ? audio.volume : 0

        const entry = {
            id: typeof node.id === "number" ? node.id : i,
            node: node,
            kind: kind,
            title: title,
            subtitle: subtitle,
            isDefault: isDefault,
            muted: muted,
            volume: clampVolume(rawVolume, MAX_VOLUME),
            percent: volumePercent(rawVolume),
            ready: node.ready !== false
        }
        if (kind === "output") outputs.push(entry)
        else if (kind === "input") inputs.push(entry)
        else apps.push(entry)
    }

    if (isTrackableAudioNode(defaultSink, types)) addTracked(defaultSink)
    if (isTrackableAudioNode(defaultSource, types)) addTracked(defaultSource)

    outputs.sort(compareEntries)
    inputs.sort(compareEntries)
    apps.sort(compareEntries)

    return {
        outputs: outputs,
        inputs: inputs,
        apps: apps,
        tracked: tracked
    }
}

function isNodeAlive(node, liveNodes) {
    if (!node || typeof node !== "object") return false
    if (!Array.isArray(liveNodes) && !(liveNodes && typeof liveNodes.length === "number")) return false
    for (let i = 0; i < liveNodes.length; ++i) {
        if (sameNode(liveNodes[i], node)) return true
    }
    return false
}
