// Pure privacy classification helpers for Quickshell.Services.Pipewire snapshots.
// Imported via `import "PrivacyRules.js" as PrivacyRules` and exercised by
// tests/test_privacy_rules.mjs with synthetic nodes and links only.
//
// The rules:
// - only trust PipeWire when it is ready and only count links in the Active state
//   whose source and target are still live (and ready);
// - treat microphone use as an active audio-capture stream fed by a non-monitor
//   microphone source (monitor sources and playback streams never count);
// - classify camera and screen capture from stream roles plus source hints, and
//   fall back to a generic video capture whenever the evidence is missing or
//   contradictory;
// - never read or expose media content (window titles, media.name, track data).
//   Only sanitized application/device names leave this module.

const LINK_ACTIVE = 6 // PwLinkState::Active in the installed Pipewire qmltypes
const MAX_NAME = 72

const CAMERA_ROLES = ["camera", "webcam"]
const SCREEN_ROLES = [
    "screen", "window", "desktop", "monitor", "remote",
    "screencast", "screen-capture", "screenshare", "screen-share", "window-capture"
]
const CAMERA_HINT = /(v4l2|libcamera|webcam|web camera|camera|facetime)/
const SCREEN_HINT = /(screen|screencast|screen[-_ ]?cast|screenshare|screen[-_ ]?share|desktop|monitor|display|portal|wayland|wlroots|hyprland|kwin|mutter|gnome-shell|sway|xdpw)/

function toList(value) {
    if (!value) return []
    if (Array.isArray(value)) return value
    const out = []
    if (typeof value.length === "number") {
        for (let i = 0; i < value.length; ++i) out.push(value[i])
    }
    return out
}

function asString(value) {
    return typeof value === "string" ? value.trim() : ""
}

function prop(node, key) {
    const props = node && node.properties
    if (!props || typeof props !== "object") return ""
    const value = props[key]
    if (value === undefined || value === null) return ""
    return String(value).trim()
}

function isTrueFlag(value) {
    if (value === true || value === 1) return true
    if (typeof value === "string") {
        const lower = value.trim().toLowerCase()
        return lower === "true" || lower === "1" || lower === "yes"
    }
    return false
}

function cleanName(value, max) {
    if (typeof value !== "string") return ""
    let text = value.replace(/[\u0000-\u001f\u007f-\u009f]/g, " ").replace(/\s+/g, " ").trim()
    if (!text) return ""
    const limit = typeof max === "number" && max > 1 ? max : MAX_NAME
    if (text.length > limit) {
        text = text.slice(0, limit - 1)
        if (/[\ud800-\udbff]$/.test(text)) text = text.slice(0, -1)
        text = text.replace(/\s+$/, "") + "…"
    }
    return text
}

function mediaClass(node) {
    return prop(node, "media.class").toLowerCase()
}

function hasFlag(value, flag) {
    return typeof value === "number" && typeof flag === "number" && flag > 0 && (value & flag) !== 0
}

function nodeFlags(node, types) {
    return types && node && typeof node.type === "number" ? node.type : 0
}

function isAudioMedia(node, types) {
    const cls = mediaClass(node)
    if (cls) {
        if (cls.indexOf("audio") >= 0) return true
        if (cls.indexOf("video") >= 0 || cls.indexOf("midi") >= 0) return false
    }
    const mediaType = prop(node, "media.type").toLowerCase()
    if (mediaType === "audio") return true
    if (mediaType === "video") return false
    if (types && node && typeof node.type === "number") {
        const flags = node.type
        return hasFlag(flags, types.Audio) || hasFlag(flags, types.AudioInStream) ||
            hasFlag(flags, types.AudioOutStream) || hasFlag(flags, types.AudioSource) ||
            hasFlag(flags, types.AudioSink) || hasFlag(flags, types.AudioDuplex)
    }
    return false
}

function isVideoMedia(node, types) {
    const cls = mediaClass(node)
    if (cls) {
        if (cls.indexOf("video") >= 0) return true
        if (cls.indexOf("audio") >= 0 || cls.indexOf("midi") >= 0) return false
    }
    const mediaType = prop(node, "media.type").toLowerCase()
    if (mediaType === "video") return true
    if (mediaType === "audio") return false
    if (types && node && typeof node.type === "number") {
        const flags = node.type
        return hasFlag(flags, types.Video) || hasFlag(flags, types.VideoSource) ||
            hasFlag(flags, types.VideoSink)
    }
    return false
}

// Loopback monitor sources represent playback, never a physical microphone.
function isMonitorNode(node) {
    if (!node || typeof node !== "object") return false
    const cls = mediaClass(node)
    if (cls === "audio/source/monitor" || /\/monitor$/.test(cls)) return true
    const props = node.properties && typeof node.properties === "object" ? node.properties : null
    if (props) {
        if (isTrueFlag(props["node.monitor"]) || isTrueFlag(props["stream.monitor"])) return true
    }
    if (prop(node, "device.class").toLowerCase() === "monitor") return true
    if (prop(node, "media.role").toLowerCase() === "monitor") return true

    const name = (asString(node.name) || prop(node, "node.name")).toLowerCase()
    if (name.endsWith(".monitor") || name.startsWith("monitor.") || name.indexOf(".monitor.") >= 0) return true

    const desc = (asString(node.description) || prop(node, "node.description")).toLowerCase()
    const nick = (asString(node.nickname) || prop(node, "node.nick")).toLowerCase()
    if (!cls || cls.indexOf("source") >= 0 || cls.indexOf("stream") >= 0) {
        if (desc.startsWith("monitor of ") || nick.startsWith("monitor of ")) return true
    }
    return false
}

function streamRoleKind(node) {
    const role = prop(node, "media.role").toLowerCase()
    if (!role) return null
    if (CAMERA_ROLES.indexOf(role) >= 0) return "camera"
    if (SCREEN_ROLES.indexOf(role) >= 0) return "screen"
    return null
}

function sourceText(node) {
    const parts = [
        asString(node.name), asString(node.description), asString(node.nickname),
        prop(node, "node.name"), prop(node, "node.description"), prop(node, "device.description"),
        prop(node, "device.nick"), prop(node, "device.api"), prop(node, "object.path"),
        prop(node, "api.v4l2.path")
    ]
    const props = node.properties && typeof node.properties === "object" ? node.properties : null
    if (props) {
        const keys = Object.keys(props)
        for (let i = 0; i < keys.length; ++i) {
            const key = keys[i].toLowerCase()
            if (key.indexOf("v4l2") >= 0 || key.indexOf("libcamera") >= 0) parts.push("v4l2")
            if (key.indexOf("screen") >= 0 || key.indexOf("screencast") >= 0) parts.push("screen")
        }
    }
    return parts.filter(part => typeof part === "string" && part.length > 0).join(" ").toLowerCase()
}

// Sources are producer devices: a v4l2/libcamera/webcam hint means camera, an
// explicit screen role or display/portal-like identity means screen. Anything
// else stays unknown on purpose.
function sourceKind(node, types) {
    if (!node || typeof node !== "object") return "unknown"
    const role = prop(node, "media.role").toLowerCase()
    const text = sourceText(node)
    if (CAMERA_HINT.test(text) || CAMERA_ROLES.indexOf(role) >= 0) return "camera"
    if (SCREEN_ROLES.indexOf(role) >= 0) return "screen"
    if (SCREEN_HINT.test(text)) return "screen"
    return "unknown"
}

function classifyNode(node, types) {
    if (!node || typeof node !== "object") return "other"
    const cls = mediaClass(node)
    const flags = nodeFlags(node, types)
    const stream = node.isStream === true || cls.indexOf("stream/") === 0 ||
        (types && typeof node.type === "number" && hasFlag(flags, types.Stream))
    const audio = isAudioMedia(node, types)
    const video = isVideoMedia(node, types)

    if (cls === "stream/input/audio" || (audio && (cls.indexOf("stream/input") === 0 || hasFlag(flags, types && types.AudioInStream)))) return "audio-capture"
    if (cls === "stream/output/audio" || (audio && (cls.indexOf("stream/output") === 0 || hasFlag(flags, types && types.AudioOutStream)))) return "audio-playback"
    if (cls.indexOf("audio/source") === 0) return isMonitorNode(node) ? "monitor" : "mic-source"
    if (cls.indexOf("audio/sink") === 0) return "audio-sink"
    if (cls === "audio/duplex" || hasFlag(flags, types && types.AudioDuplex)) return isMonitorNode(node) ? "monitor" : "mic-source"

    if (cls === "stream/input/video" || (video && cls.indexOf("stream/input") === 0)) return "video-capture"
    if (cls === "stream/output/video" || (video && cls.indexOf("stream/output") === 0)) return "video-playback"
    if (cls.indexOf("video/source") === 0) {
        const kind = sourceKind(node, types)
        return kind === "camera" ? "camera-source" : kind === "screen" ? "screen-source" : "video-source-unknown"
    }
    if (cls.indexOf("video/sink") === 0) return "video-sink"

    // Late fallback for nodes whose media.class has not been published yet.
    if (stream && audio && types) {
        if (hasFlag(flags, types.AudioInStream)) return "audio-capture"
        if (hasFlag(flags, types.AudioOutStream)) return "audio-playback"
        if (node.isSink === true) return "audio-playback"
        if (node.isSink === false) return "audio-capture"
    }
    if (stream && video && types) {
        if (node.isSink === true) return "video-playback"
        if (node.isSink === false) return "video-capture"
    }
    if (audio && types && !stream) {
        if (hasFlag(flags, types.AudioSource)) return isMonitorNode(node) ? "monitor" : "mic-source"
        if (hasFlag(flags, types.AudioSink)) return "audio-sink"
    }
    if (video && types && !stream) {
        if (hasFlag(flags, types.VideoSource)) {
            const kind = sourceKind(node, types)
            return kind === "camera" ? "camera-source" : kind === "screen" ? "screen-source" : "video-source-unknown"
        }
        if (hasFlag(flags, types.VideoSink)) return "video-sink"
    }
    if (isMonitorNode(node)) return "monitor"
    return "other"
}

function videoProducerKind(nodeType) {
    if (nodeType === "camera-source") return "camera"
    if (nodeType === "screen-source") return "screen"
    if (nodeType === "video-source-unknown" || nodeType === "video-playback") return "unknown"
    return null
}

function resolveVideoKind(roleKind, producerKind) {
    if (roleKind && producerKind !== "unknown") {
        if (roleKind === producerKind) return { kind: roleKind, confidence: "certain" }
        // Contradictory evidence: never promote it to camera or screen.
        return { kind: "video", confidence: "generic" }
    }
    if (roleKind) return { kind: roleKind, confidence: "certain" }
    if (producerKind !== "unknown") return { kind: producerKind, confidence: "certain" }
    return { kind: "video", confidence: "generic" }
}

function activeStateValue(linkStates) {
    if (linkStates && typeof linkStates.Active === "number") return linkStates.Active
    return LINK_ACTIVE
}

function isActiveLink(link, linkStates) {
    if (!link || typeof link !== "object") return false
    if (typeof link.state !== "number") return false
    return link.state === activeStateValue(linkStates)
}

function indexNodes(nodes) {
    const list = toList(nodes)
    const map = new Map()
    for (let i = 0; i < list.length; ++i) {
        const node = list[i]
        if (!node || typeof node !== "object") continue
        if (node.ready === false) continue
        map.set(typeof node.id === "number" ? node.id : node, node)
    }
    return map
}

function liveNode(map, ref) {
    if (!ref || typeof ref !== "object") return null
    return map.get(typeof ref.id === "number" ? ref.id : ref) || null
}

function nodeKey(node) {
    if (node && typeof node.id === "number") return String(node.id)
    if (node && typeof node.name === "string" && node.name) return "name:" + node.name
    return "anonymous"
}

// Only application identity fields are read here. media.name and window.title
// can carry document or page content and are deliberately never consulted.
function subjectName(node) {
    if (!node) return ""
    return cleanName(prop(node, "application.name") || prop(node, "application.process.binary") ||
        prop(node, "client.name") || asString(node.nickname) || prop(node, "node.nick") ||
        asString(node.name) || prop(node, "node.name"), MAX_NAME)
}

function sourceName(node) {
    if (!node) return ""
    return cleanName(prop(node, "device.description") || prop(node, "device.nick") ||
        asString(node.description) || prop(node, "node.description") ||
        asString(node.nickname) || prop(node, "node.nick") ||
        asString(node.name) || prop(node, "node.name"), MAX_NAME)
}

function firstDeviceName(sources) {
    const names = []
    for (let i = 0; i < sources.length; ++i) {
        const name = sourceName(sources[i])
        if (name && names.indexOf(name) < 0) names.push(name)
    }
    names.sort()
    return names.length ? names[0] : ""
}

function itemRank(kind) {
    if (kind === "microphone") return 0
    if (kind === "camera") return 1
    if (kind === "screen") return 2
    if (kind === "video") return 3
    if (kind === "recording") return 4
    return 5
}

function compareItems(a, b) {
    if (a.rank !== b.rank) return a.rank - b.rank
    const at = (a.subject || "").toLowerCase()
    const bt = (b.subject || "").toLowerCase()
    if (at < bt) return -1
    if (at > bt) return 1
    const ad = (a.device || "").toLowerCase()
    const bd = (b.device || "").toLowerCase()
    if (ad < bd) return -1
    if (ad > bd) return 1
    return a.id < b.id ? -1 : a.id > b.id ? 1 : 0
}

function emptySnapshot() {
    return {
        active: false,
        microphone: false,
        camera: false,
        sharing: false,
        symbol: "",
        labels: [],
        items: []
    }
}

function snapshot(input) {
    const data = input && typeof input === "object" ? input : {}
    const ready = data.ready === true
    const linkStates = data.linkState || null
    const types = data.nodeType || null
    const items = []
    const seen = new Set()

    if (ready) {
        const live = indexNodes(data.nodes)
        const links = toList(data.links)
        const groups = new Map()
        for (let i = 0; i < links.length; ++i) {
            const link = links[i]
            if (!isActiveLink(link, linkStates)) continue
            const source = liveNode(live, link.source)
            const target = liveNode(live, link.target)
            if (!source || !target || source === target) continue
            const targetType = classifyNode(target, types)
            const sourceType = classifyNode(source, types)
            let groupKind = null
            let producerKind = null
            if (targetType === "audio-capture") {
                if (sourceType !== "mic-source") continue
                groupKind = "microphone"
            } else if (targetType === "video-capture") {
                producerKind = videoProducerKind(sourceType)
                if (producerKind === null) continue
                groupKind = "video"
            } else {
                continue
            }
            let group = groups.get(target)
            if (!group) {
                group = { kind: groupKind, target: target, sources: [], producers: [] }
                groups.set(target, group)
            }
            if (group.kind !== groupKind) continue
            group.sources.push(source)
            if (producerKind !== null) group.producers.push(producerKind)
        }

        const grouped = []
        groups.forEach(group => grouped.push(group))
        grouped.sort((a, b) => {
            const ak = nodeKey(a.target), bk = nodeKey(b.target)
            return ak < bk ? -1 : ak > bk ? 1 : 0
        })

        for (let i = 0; i < grouped.length; ++i) {
            const group = grouped[i]
            const target = group.target
            const subject = subjectName(target)
            const device = firstDeviceName(group.sources)
            if (group.kind === "microphone") {
                const id = "mic:" + nodeKey(target)
                if (seen.has(id)) continue
                seen.add(id)
                items.push({
                    id: id, kind: "microphone", symbol: "mic",
                    subject: subject, subjectKey: "Aplicativo desconhecido",
                    detailKey: "Microfone", device: device,
                    origin: "app", confidence: "certain"
                })
                continue
            }
            const kinds = new Set(group.producers)
            let producerKind = "unknown"
            if (kinds.size === 1 && kinds.has("camera")) producerKind = "camera"
            else if (kinds.size === 1 && kinds.has("screen")) producerKind = "screen"
            const resolved = resolveVideoKind(streamRoleKind(target), producerKind)
            const id = resolved.kind + ":" + nodeKey(target)
            if (seen.has(id)) continue
            seen.add(id)
            const symbol = resolved.kind === "camera" ? "photo_camera"
                : resolved.kind === "screen" ? "screenshot_monitor" : "screenshot_region"
            const detailKey = resolved.kind === "camera" ? "Câmera"
                : resolved.kind === "screen" ? "Captura de tela" : "Captura de vídeo"
            items.push({
                id: id, kind: resolved.kind, symbol: symbol,
                subject: subject, subjectKey: "Aplicativo desconhecido",
                detailKey: detailKey, device: device,
                origin: resolved.kind === "screen" ? "monitor"
                    : resolved.kind === "camera" ? "app" : "unknown",
                confidence: resolved.confidence
            })
        }
    }

    if (data.screencastActive === true && !seen.has("local:screencast")) {
        seen.add("local:screencast")
        items.push({
            id: "local:screencast", kind: "recording", symbol: "capture",
            subject: "", subjectKey: "Gravação local da tela",
            detailKey: "Gravação da tela", device: "",
            origin: "local", confidence: "certain"
        })
    }

    for (let i = 0; i < items.length; ++i) items[i].rank = itemRank(items[i].kind)
    items.sort(compareItems)
    for (let i = 0; i < items.length; ++i) delete items[i].rank

    let microphone = false
    let camera = false
    let screen = false
    let video = false
    let recording = false
    for (let i = 0; i < items.length; ++i) {
        const kind = items[i].kind
        if (kind === "microphone") microphone = true
        else if (kind === "camera") camera = true
        else if (kind === "screen") screen = true
        else if (kind === "video") video = true
        else if (kind === "recording") recording = true
    }

    const labels = []
    if (microphone) labels.push("Microfone")
    if (camera) labels.push("Câmera")
    if (screen) labels.push("Tela compartilhada")
    if (video) labels.push("Captura de vídeo")
    if (recording) labels.push("Gravação da tela")

    let symbol = ""
    if (screen) symbol = "screenshot_monitor"
    else if (video) symbol = "screenshot_region"
    else if (recording) symbol = "capture"
    else if (camera) symbol = "photo_camera"
    else if (microphone) symbol = "mic"

    return {
        active: items.length > 0,
        microphone: microphone,
        camera: camera,
        sharing: screen || video || recording,
        symbol: symbol,
        labels: labels,
        items: items
    }
}

// PrivacyService prefers prefs.option(key, fallback) when the desktop profile
// provides it. DesktopProfile.qml currently has no option(): its real
// preference values live in prefs.setup (tuning.json defaults + local values)
// and are written with prefs.setTune(), so that path is the fallback.
function prefEnabled(prefs, key, fallback) {
    const def = fallback !== false
    if (!prefs || typeof prefs !== "object") return def
    if (typeof prefs.option === "function") {
        const value = prefs.option(key, def)
        if (typeof value === "boolean") return value
        return def
    }
    const setup = prefs.setup
    if (setup && typeof setup === "object" && typeof setup[key] === "boolean") return setup[key]
    if (typeof prefs[key] === "boolean") return prefs[key]
    return def
}
