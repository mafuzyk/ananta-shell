// Run with node --test tests/test_audio_routes.mjs. Pure data and static checks only.
import test from "node:test"
import assert from "node:assert/strict"
import {readFileSync} from "node:fs"
import {runInNewContext} from "node:vm"

const jsSource = readFileSync(new URL("../AudioRoutes.js", import.meta.url), "utf8")
const qmlSource = readFileSync(new URL("../AudioMixer.qml", import.meta.url), "utf8")
const routes = {}
runInNewContext(jsSource, routes, {filename: "AudioRoutes.js"})

const PwNodeType = {
    Untracked: 0,
    Audio: 1,
    Video: 2,
    Stream: 4,
    Source: 8,
    Sink: 16,
    AudioSink: 1 | 16,
    AudioSource: 1 | 8,
    AudioDuplex: 1 | 8 | 16,
    AudioOutStream: 1 | 4 | 8,
    AudioInStream: 1 | 4 | 16,
    VideoSource: 2 | 8,
    VideoSink: 2 | 16
}

function makeNode(overrides) {
    return Object.assign({
        id: 1,
        name: "node",
        description: "",
        nickname: "",
        isSink: false,
        isStream: false,
        type: PwNodeType.AudioSink,
        properties: {},
        audio: { muted: false, volume: 0.5 },
        ready: true
    }, overrides)
}

test("Qt 6 pure JS compatibility and forbidden primitives guard", () => {
    for (const fn of [
        "clampVolume", "volumePercent", "isMonitorNode", "isTrackableAudioNode",
        "classifyNode", "displayName", "subtitleForNode", "iconForNode",
        "collectRoutes", "isNodeAlive"
    ]) {
        assert.equal(typeof routes[fn], "function", "missing " + fn)
    }
    assert.equal(/^\s*\.pragma\b/m.test(jsSource), false)
    assert.equal(/^\s*(?:export|import)\b/m.test(jsSource), false)
    assert.equal(/\beval\s*\(/.test(jsSource), false)
    assert.equal(/\bFunction\b/.test(jsSource), false)
})

test("Monitor sources are never confused with microphones", () => {
    const monitors = [
        makeNode({ id: 10, name: "alsa_output.pci.monitor", type: PwNodeType.AudioSource }),
        makeNode({ id: 11, name: "monitor.speakers", type: PwNodeType.AudioSource }),
        makeNode({ id: 12, description: "Monitor of Built-in Audio Analog Stereo", type: PwNodeType.AudioSource }),
        makeNode({ id: 13, nickname: "Monitor of HDMI Output", type: PwNodeType.AudioSource }),
        makeNode({ id: 14, properties: { "media.class": "Audio/Source/Monitor" }, type: PwNodeType.AudioSource }),
        makeNode({ id: 15, properties: { "node.monitor": "true" }, type: PwNodeType.AudioSource }),
        makeNode({ id: 16, properties: { "stream.monitor": true }, isStream: true, type: PwNodeType.AudioInStream }),
        makeNode({ id: 17, properties: { "device.class": "monitor" }, type: PwNodeType.AudioSource }),
        makeNode({ id: 18, properties: { "media.role": "Monitor" }, type: PwNodeType.AudioSource })
    ]
    for (const node of monitors) {
        assert.equal(routes.isMonitorNode(node), true, "expected monitor for id=" + node.id)
        assert.equal(routes.classifyNode(node, PwNodeType), null, "monitor must not classify id=" + node.id)
    }

    const realMic = makeNode({
        id: 20,
        name: "alsa_input.usb-Blue_Yeti-00.mono-fallback",
        description: "Blue Yeti Microphone",
        type: PwNodeType.AudioSource,
        properties: { "media.class": "Audio/Source" }
    })
    assert.equal(routes.isMonitorNode(realMic), false)
    assert.equal(routes.classifyNode(realMic, PwNodeType), "input")

    const hdmiMonitorSpeaker = makeNode({
        id: 21,
        name: "alsa_output.pci-0000_01_00.1.hdmi-stereo",
        description: "Monitor Dell U2723QE",
        isSink: true,
        type: PwNodeType.AudioSink,
        properties: { "media.class": "Audio/Sink" }
    })
    assert.equal(routes.isMonitorNode(hdmiMonitorSpeaker), false)
    assert.equal(routes.classifyNode(hdmiMonitorSpeaker, PwNodeType), "output")
})

test("Classifies outputs, inputs, playback and recording streams while ignoring video/non-audio", () => {
    const sink = makeNode({
        id: 1, name: "alsa_output.speakers", nickname: "Alto-falantes",
        isSink: true, type: PwNodeType.AudioSink,
        properties: { "media.class": "Audio/Sink" },
        audio: { muted: false, volume: 0.8 }
    })
    const headphones = makeNode({
        id: 2, name: "bluez_output.AA_BB", nickname: "Fone Bluetooth",
        isSink: true, type: PwNodeType.AudioSink,
        properties: { "media.class": "Audio/Sink", "device.bus": "bluetooth" },
        audio: { muted: true, volume: 0.4 }
    })
    const mic = makeNode({
        id: 3, name: "alsa_input.mic", nickname: "Microfone USB",
        isSink: false, type: PwNodeType.AudioSource,
        properties: { "media.class": "Audio/Source", "device.bus": "usb" },
        audio: { muted: false, volume: 0.65 }
    })
    const firefox = makeNode({
        id: 4, name: "Firefox", isStream: true, type: PwNodeType.AudioOutStream,
        properties: { "media.class": "Stream/Output/Audio", "application.name": "Firefox", "media.name": "YouTube" },
        audio: { muted: false, volume: 0.72 }
    })
    const obs = makeNode({
        id: 5, name: "OBS", isStream: true, type: PwNodeType.AudioInStream,
        properties: { "media.class": "Stream/Input/Audio", "application.name": "OBS Studio", "media.name": "Capture" },
        audio: { muted: false, volume: 1.0 }
    })
    const webcam = makeNode({
        id: 6, name: "v4l2_input.video0", type: PwNodeType.VideoSource,
        properties: { "media.class": "Video/Source" },
        audio: null
    })
    const monitor = makeNode({
        id: 7, name: "alsa_output.speakers.monitor", type: PwNodeType.AudioSource,
        properties: { "media.class": "Audio/Source/Monitor" }
    })

    const res = routes.collectRoutes(
        [sink, headphones, mic, firefox, obs, webcam, monitor],
        headphones,
        mic,
        PwNodeType,
        { output: "Saída de áudio", input: "Microfone", app: "Aplicativo" }
    )

    assert.deepEqual(Array.from(res.outputs, x => [x.id, x.isDefault, x.percent, x.muted]), [
        [2, true, 40, true],
        [1, false, 80, false]
    ])
    assert.deepEqual(Array.from(res.inputs, x => [x.id, x.isDefault, x.percent]), [
        [3, true, 65]
    ])
    assert.deepEqual(Array.from(res.apps, x => [x.id, x.kind, x.title, x.subtitle]), [
        [4, "playback", "Firefox", "YouTube"],
        [5, "recording", "OBS Studio", "Capture"]
    ])
    assert.equal(res.tracked.length, 5)
    assert.equal(res.tracked.includes(webcam), false)
    assert.equal(res.tracked.includes(monitor), false)
})

test("Handles disappearing devices, duplicates, volume clamping and icons", () => {
    assert.equal(routes.clampVolume(-0.2), 0)
    assert.equal(routes.clampVolume(1.5), 1)
    assert.equal(routes.clampVolume(NaN), 0)
    assert.equal(routes.clampVolume(0.42), 0.42)
    assert.equal(routes.volumePercent(0.754), 75)
    assert.equal(routes.volumePercent(-1), 0)
    assert.equal(routes.volumePercent(undefined), 0)

    const a = makeNode({ id: 42, isSink: true, type: PwNodeType.AudioSink })
    const b = makeNode({ id: 43, isSink: true, type: PwNodeType.AudioSink })
    assert.equal(routes.isNodeAlive(a, [a, b]), true)
    assert.equal(routes.isNodeAlive(a, [b]), false)
    assert.equal(routes.isNodeAlive(null, [a]), false)

    const dedup = routes.collectRoutes([a, a], a, null, PwNodeType)
    assert.equal(dedup.outputs.length, 1)
    assert.equal(dedup.tracked.length, 1)

    assert.equal(routes.iconForNode(a, "output", true), "volume_off")
    assert.equal(routes.iconForNode(a, "input", true), "mic_off")
    assert.equal(routes.iconForNode(makeNode({ properties: { "device.form-factor": "headphone" } }), "output", false), "headphones")
    assert.equal(routes.iconForNode(makeNode({ properties: { "device.bus": "bluetooth" } }), "output", false), "bluetooth")
    assert.equal(routes.iconForNode(makeNode({ name: "alsa_output.hdmi" }), "output", false), "monitor")
    assert.equal(routes.iconForNode(makeNode({ properties: { "device.form-factor": "headset" } }), "input", false), "headset")
})

test("AudioMixer.qml static contract: Quickshell 0.3.2 API, guards, no startup mutation, i18n", () => {
    assert.match(qmlSource, /pragma ComponentBehavior: Bound/)
    assert.match(qmlSource, /required property var tools/)
    assert.match(qmlSource, /signal back\(\)/)
    assert.match(qmlSource, /import Quickshell\.Services\.Pipewire/)
    assert.match(qmlSource, /Pipewire\.preferredDefaultAudioSink\s*=/)
    assert.match(qmlSource, /Pipewire\.preferredDefaultAudioSource\s*=/)
    assert.match(qmlSource, /PwObjectTracker/)
    assert.match(qmlSource, /tools\.services\?\.desktop/)
    assert.match(qmlSource, /host\.guard/)
    assert.equal(/Component\.onCompleted/.test(qmlSource), false)
    assert.equal(/\bQt\.formatTime\(/.test(qmlSource), false)
    assert.equal(/\bProcess\s*\{/.test(qmlSource), false)
    assert.equal(/\bIpcHandler\s*\{/.test(qmlSource), false)

    // Ensure no raw accented Portuguese literals bypass I18n.t
    for (const m of qmlSource.matchAll(/\b(?:text|title|label|caption|hint|placeholderText|Accessible\.(?:name|description)|Controls\.ToolTip\.text)\s*:\s*("(?:[^"\\]|\\.)*")/g)) {
        const value = JSON.parse(m[1])
        assert.equal(/[À-ÿ]/.test(value), false, "raw accented literal: " + value)
    }
})
