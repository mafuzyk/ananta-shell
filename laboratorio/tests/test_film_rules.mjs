// Run from laboratorio with:
//   env -i HOME=/nonexistent PATH=/usr/bin:/bin LC_ALL=C.UTF-8 MAFU_NESTED=1 \
//     node --jitless --max-old-space-size=48 --test tests/test_film_rules.mjs
// Pure rules and static contracts only: no Qt, display, session, user data,
// network, process execution or IPC.
import test from "node:test"
import assert from "node:assert/strict"
import {readFileSync} from "node:fs"
import {runInNewContext} from "node:vm"

const read = path => readFileSync(new URL(path, import.meta.url), "utf8")
const rulesSource = read("../FilmRules.js")
const surfaceSource = read("../FilmSurface.qml")
const tileSource = read("../VideoTile.qml")
const rules = {}
runInNewContext(rulesSource, rules, {filename: "FilmRules.js"})
const lang = {}
runInNewContext(read("../Translations.js"), lang, {filename: "Translations.js"})
const catalog = runInNewContext("en", lang)

const plain = value => JSON.parse(JSON.stringify(value))

// Strip comments while preserving string literals (file:/// must survive).
function stripComments(source) {
    let out = ""
    let i = 0
    let quote = ""
    while (i < source.length) {
        const c = source.charAt(i)
        const n = source.charAt(i + 1)
        if (quote) {
            out += c
            if (c === "\\") {
                out += source.charAt(i + 1)
                i += 2
                continue
            }
            if (c === quote) quote = ""
            i++
            continue
        }
        if (c === "\"" || c === "'" || c === "`") {
            quote = c
            out += c
            i++
            continue
        }
        if (c === "/" && n === "/") {
            while (i < source.length && source.charAt(i) !== "\n") i++
            continue
        }
        if (c === "/" && n === "*") {
            i += 2
            while (i < source.length && !(source.charAt(i) === "*" && source.charAt(i + 1) === "/")) i++
            i += 2
            continue
        }
        out += c
        i++
    }
    return out
}

// Static copy of the bundled symbol font glyph names.
const GLYPHS = new Set(["accessibility","accessibility_new","add","add_photo_alternate","air","animation","antigravity","apps","arrow_back","arrow_downward","arrow_forward","arrow_upward","auto_awesome","battery_full","bluetooth","blur_on","bolt","border_outer","brightness_4","brightness_6","build","calculate","calendar_month","capture","cards","chat","chat_bubble","check","check_box","check_box_outline_blank","check_circle","chevron_left","chevron_right","circle","clear","close","cloud","code","colors","content_copy","content_paste","crop","dark_mode","dashboard","dashboard_customize","delete","delete_outline","deployed_code","description","desktop_windows","developer_board","devices","dock","dock_to_bottom","done_all","download","drag_indicator","edit","edit_note","equal","equalizer","error","error_outline","expand_less","expand_more","explore","exposure","favorite","files","filter_none","fit_screen","folder","folder_open","format_paint","fullscreen","function","games","graphic_eq","grid_on","grid_view","groups","headphones","headset","height","history","home","hourglass_top","image","import_export","info","input","key","keyboard","keyboard_arrow_up","keyboard_return","label","landscape","language","laptop_mac","left_panel_close","lens","light","light_mode","lightbulb","link","list","list_alt","lock","login","logout","looks","memory","menu","mic","mic_off","monitor","more_vert","mouse","mouse_lock_off","music_note","music_off","my_location","nightlight","notes","notifications","notifications_active","notifications_none","notifications_off","opacity","open_in_full","open_in_new","open_with","overview","palette","partly_cloudy_day","pause","person","photo","photo_camera","photo_library","play_arrow","portrait","power_settings_new","public","public_off","query_stats","radio_button_unchecked","rainy","recycling","refresh","remove","remove_circle","restart_alt","restore","rotate_right","rounded_corner","save","schedule","screenshot_monitor","screenshot_region","search","search_off","settings","settings_ethernet","shift","shuffle","skip_next","skip_previous","space_dashboard","speed","sports_esports","square","stack","star","start","step","storage","style","sunny","swap_vert","switch","sync","task_alt","terminal","text_fields","thermostat","timer","title","today","traffic","tune","undo","unfold_less","unfold_more","upload","view_agenda","view_carousel","view_compact","view_module","view_sidebar","visibility","visibility_off","volume_down","volume_off","volume_up","wallpaper","water_drop","web_asset","widgets","wifi","window","workspaces"])

// New copy authored here; the integrator adds these keys to Translations.js.
// Existing keys are read straight from the catalog.
const NEW_COPY = {
    "Nenhum vídeo selecionado": "No video selected",
    "Escolha um vídeo local": "Choose a local video",
    "Vídeo indisponível": "Video unavailable",
    "Repetir": "Loop"
}

test("FilmRules stays pure Qt 6 QML JavaScript without spread or side channels", () => {
    const code = stripComments(rulesSource)
    assert.equal(/^\s*\.pragma\b/m.test(code), false)
    assert.equal(/^\s*(?:export|import)\b/m.test(code), false)
    assert.equal(code.includes("..."), false, "no spread or ellipsis in FilmRules.js")
    for (const banned of [/\bQt\b/, /\bI18n\b/, /\bDate\b/, /\bMath\.random\b/, /\bsetTimeout\b/,
        /\bsetInterval\b/, /\bTimer\b/, /\bProcess\b/, /\bXMLHttpRequest\b/, /\bWebSocket\b/,
        /\bfetch\b/, /\brequire\b/, /\bprocess\b/, /\breadFile\b/, /\bwriteFile\b/, /\bexec\b/,
        /\bexecDetached\b/, /\bIpcHandler\b/, /\beval\b/, /\bFunction\b/, /\bimport\b/,
        /\bexport\b/, /\bplaylist\b/i, /\bhtml\b/i]) {
        assert.equal(banned.test(code), false, "FilmRules.js must not contain " + banned)
    }
    for (const name of ["extensions", "defaults", "extension", "sanitizePath", "isAllowedMedia",
        "sourceUrl", "clampVolume", "settings", "isLocked", "isExiting", "gate", "afterBlock",
        "intent", "shouldPlay", "fraction", "seekTarget", "clockText"]) {
        assert.equal(typeof rules[name], "function", "missing " + name)
    }
    assert.deepEqual(Array.from(rules.extensions()), ["mp4", "mkv", "mov", "webm", "m4v", "ogv"])
    assert.deepEqual(plain(rules.defaults()), {widgetVideoPath: "", widgetVideoMuted: true, widgetVideoLoop: true})
    assert.notEqual(rules.defaults(), rules.defaults())
    const list = rules.extensions()
    list.push("html")
    assert.equal(rules.extensions().includes("html"), false)
})

test("Only absolute local media files with allowed extensions are accepted", () => {
    const valid = [
        "/tmp/filme.mp4",
        "/home/pessoa/Vídeo 1.mkv",
        "/mnt/Media/CLIP.MOV",
        "/tmp/a.webm",
        "/tmp/a.m4v",
        "/tmp/a.ogv",
        "/tmp/.oculto.mp4",
        "/tmp/Meu Vídeo #1 100%.mp4",
        "/tmp/a?b.mp4",
        "/tmp/a(1)'s.mp4"
    ]
    for (const path of valid) {
        assert.equal(rules.sanitizePath(path), path, path)
        assert.equal(rules.isAllowedMedia(path), true, path)
        const url = rules.sourceUrl(path)
        assert.ok(url.startsWith("file:///"), url)
        assert.equal(decodeURIComponent(url.slice(7)), path, url)
        assert.equal(/[\s#?]/.test(url), false, "URL must be percent-encoded: " + url)
        assert.equal(/%(?![0-9A-F]{2})/.test(url), false, "invalid percent escape: " + url)
        assert.equal(url.includes(".."), false, url)
    }
    assert.equal(rules.sourceUrl("/tmp/Meu Vídeo #1 100% (a)'b.mp4"),
        "file:///tmp/Meu%20V%C3%ADdeo%20%231%20100%25%20%28a%29%27b.mp4")
    assert.equal(rules.sourceUrl("/tmp/á/ç.mp4"), "file:///tmp/%C3%A1/%C3%A7.mp4")
    assert.equal(rules.extension("/a/b/CLIP.MP4"), "mp4")
    assert.equal(rules.extension("/a/b/arquivo"), "")
    assert.equal(rules.extension("/a/.mp4"), "")
    assert.equal(rules.extension(42), "")

    const invalid = [
        "", "   ", "relative.mp4", "~/video.mp4", "file:///tmp/a.mp4", "http://example.com/a.mp4",
        "https://example.com/a.mp4", "ftp://example.com/a.mp4", "//server/share/a.mp4",
        "/tmp/../etc/a.mp4", "/tmp/./a.mp4", "/tmp//a.mp4", "/tmp/a.mp4/", "/tmp/a\\b.mp4",
        "/tmp/a.mp4\0", "/tmp/a\nb.mp4", "/tmp/a\tb.mp4", "/tmp/a.html", "/tmp/a.htm",
        "/tmp/a.m3u", "/tmp/a.m3u8", "/tmp/a.pls", "/tmp/a.xspf", "/tmp/a.mp3", "/tmp/a.avi",
        "/tmp/a.mp4.exe", "/tmp/a", "/tmp/.mp4", "/tmp/a.", "/tmp/a.mp4?url=http://x/y.mp4",
        "/tmp/a.mp4#frag", " /tmp/a.mp4", "/tmp/a.mp4 ", "/" + "a/".repeat(2100) + "x.mp4",
        null, undefined, 42, {}, ["/tmp/a.mp4"]
    ]
    for (const path of invalid) {
        assert.equal(rules.sanitizePath(path), "", JSON.stringify(path))
        assert.equal(rules.isAllowedMedia(path), false, JSON.stringify(path))
        assert.equal(rules.sourceUrl(path), "", JSON.stringify(path))
    }
})

test("Setup defaults and booleans are read without mutation", () => {
    const empty = {path: "", muted: true, loop: true, volume: 0.6, rejected: false}
    assert.deepEqual(plain(rules.settings(undefined)), empty)
    assert.deepEqual(plain(rules.settings(null)), empty)
    assert.deepEqual(plain(rules.settings({})), empty)
    assert.deepEqual(plain(rules.settings("setup")), empty)

    const setup = {widgetVideoPath: "/tmp/Filme.mp4", widgetVideoMuted: false, widgetVideoLoop: false}
    const snapshot = JSON.stringify(setup)
    assert.deepEqual(plain(rules.settings(setup)),
        {path: "/tmp/Filme.mp4", muted: false, loop: false, volume: 0.6, rejected: false})
    assert.equal(JSON.stringify(setup), snapshot)
    assert.deepEqual(plain(rules.settings({widgetVideoPath: "/tmp/Filme.mp4", widgetVideoMuted: null, widgetVideoLoop: undefined})),
        {path: "/tmp/Filme.mp4", muted: true, loop: true, volume: 0.6, rejected: false})
    assert.deepEqual(plain(rules.settings({widgetVideoPath: "/tmp/Filme.mp4", widgetVideoMuted: 0, widgetVideoLoop: "yes"})),
        {path: "/tmp/Filme.mp4", muted: false, loop: true, volume: 0.6, rejected: false})

    const url = rules.settings({widgetVideoPath: "https://example.com/a.mp4", widgetVideoMuted: false})
    assert.equal(url.path, "")
    assert.equal(url.rejected, true)
    assert.equal(url.muted, false)
    assert.equal(rules.settings({widgetVideoPath: "/tmp/lista.m3u8"}).rejected, true)
    assert.equal(rules.settings({widgetVideoPath: "   "}).rejected, true)
    assert.equal(rules.settings({widgetVideoPath: ""}).rejected, false)
    assert.equal(rules.settings({widgetVideoPath: 42}).rejected, true)
    assert.equal(rules.settings({widgetVideoPath: null}).rejected, false)
})

test("Lock, exit and visibility blocks clear play intent without implicit resume", () => {
    assert.equal(rules.isLocked(null), false)
    assert.equal(rules.isLocked({}), false)
    assert.equal(rules.isLocked({guard: null}), false)
    assert.equal(rules.isLocked({guard: {locked: false, secure: false}}), false)
    for (const guard of [{locked: true, secure: false}, {locked: false, secure: true}, {locked: true, secure: true}]) {
        assert.equal(rules.isLocked({guard}), true)
    }
    assert.equal(rules.isExiting({tools: {page: "logout"}}), true)
    assert.equal(rules.isExiting({tools: {page: "dashboard"}}), false)
    assert.equal(rules.isExiting({tools: null}), false)
    assert.equal(rules.isExiting(null), false)

    const clean = {locked: false, editing: false, visible: true, exiting: false}
    assert.deepEqual(plain(rules.gate(clean)),
        {locked: false, editing: false, visible: true, exiting: false, blocked: false})
    assert.equal(rules.gate(null).blocked, false)
    assert.equal(rules.gate(undefined).blocked, false)
    for (const [key, patch] of [["locked", {locked: true}], ["editing", {editing: true}],
        ["visible", {visible: false}], ["exiting", {exiting: true}]]) {
        const result = rules.gate(Object.assign({}, clean, patch))
        assert.equal(result[key], key === "visible" ? false : true, key)
        assert.equal(result.blocked, true, key)
    }
    assert.equal(rules.gate({visible: 0}).blocked, true)
    assert.equal(rules.gate({editing: 1}).blocked, true)
    assert.equal(rules.gate({locked: "yes"}).blocked, true)

    assert.equal(rules.afterBlock(true, true), false)
    assert.equal(rules.afterBlock(true, false), true)
    assert.equal(rules.afterBlock(false, false), false)
    // Block while wanted, then unblock: stays false, so no implicit resume.
    let wanted = rules.intent(false, false, false, "toggle")
    assert.equal(wanted, true)
    wanted = rules.afterBlock(wanted, true)
    assert.equal(wanted, false)
    wanted = rules.afterBlock(wanted, false)
    assert.equal(wanted, false)
    assert.equal(rules.intent(false, false, false, "toggle"), true)
    assert.equal(rules.intent(true, false, true, "toggle"), false)
    assert.equal(rules.intent(true, false, false, "toggle"), true)
    assert.equal(rules.intent(false, false, false, "play"), true)
    assert.equal(rules.intent(true, false, true, "pause"), false)
    assert.equal(rules.intent(true, false, true, "sync"), true)
    assert.equal(rules.intent(true, false, true, "unknown"), true)
    for (const event of ["toggle", "sync", "play", "pause", "unknown"]) {
        assert.equal(rules.intent(true, true, false, event), false, event)
    }
    for (const event of ["exit", "block", "stop"]) {
        assert.equal(rules.intent(true, false, true, event), false, event)
    }
    assert.equal(rules.shouldPlay(true, false, false, true), true)
    for (const args of [[false, false, false, true], [true, true, false, true],
        [true, false, true, true], [true, false, false, false], [1, 0, 0, 1]]) {
        assert.equal(rules.shouldPlay.apply(null, args), args[0] === 1, JSON.stringify(args))
    }
})

test("Volume, progress, seek and clock helpers stay bounded and finite", () => {
    assert.equal(rules.clampVolume(undefined), 0.6)
    assert.equal(rules.clampVolume(null), 0.6)
    assert.equal(rules.clampVolume(""), 0.6)
    assert.equal(rules.clampVolume(true), 0.6)
    assert.equal(rules.clampVolume(NaN), 0.6)
    assert.equal(rules.clampVolume(Infinity), 0.6)
    assert.equal(rules.clampVolume(-2), 0)
    assert.equal(rules.clampVolume(2), 1)
    assert.equal(rules.clampVolume("0.25"), 0.25)
    assert.equal(rules.clampVolume(-1, 0.6), 0)
    assert.equal(rules.clampVolume(5, 0.35), 1)
    assert.equal(rules.clampVolume("bad", 0.35), 0.35)
    assert.equal(rules.clampVolume(NaN, 3), 1)
    assert.equal(rules.clampVolume(0.5, NaN), 0.5)

    assert.equal(rules.fraction(0, 0), 0)
    assert.equal(rules.fraction(500, 1000), 0.5)
    assert.equal(rules.fraction(-5, 1000), 0)
    assert.equal(rules.fraction(2000, 1000), 1)
    assert.equal(rules.fraction(NaN, 1000), 0)
    assert.equal(rules.fraction(100, NaN), 0)
    assert.equal(rules.fraction("250", "1000"), 0.25)

    assert.equal(rules.seekTarget(-50, 1000), 0)
    assert.equal(rules.seekTarget(5000, 1000), 1000)
    assert.equal(rules.seekTarget(250.4, 0), 250)
    assert.equal(rules.seekTarget(NaN, 1000), 0)
    assert.equal(rules.seekTarget(500, NaN), 500)
    assert.equal(rules.seekTarget("750", 1000), 750)

    assert.equal(rules.clockText(0), "0:00")
    assert.equal(rules.clockText(-10), "0:00")
    assert.equal(rules.clockText(NaN), "0:00")
    assert.equal(rules.clockText(999), "0:00")
    assert.equal(rules.clockText(1000), "0:01")
    assert.equal(rules.clockText(61000), "1:01")
    assert.equal(rules.clockText(3600000), "60:00")
    assert.equal(rules.clockText(3661000), "61:01")
})

test("FilmSurface.qml exposes the reusable contract and only local MediaPlayer sources", () => {
    assert.ok(surfaceSource.startsWith("pragma ComponentBehavior: Bound\n"))
    const imports = [...surfaceSource.matchAll(/^import\s+(.+)$/gm)].map(match => match[1].trim())
    assert.deepEqual(imports, ["QtQuick", "QtMultimedia", "\"FilmRules.js\" as FilmRules"])
    assert.equal(/\bItem\s*\{\s*\n\s*id:\s*surface\b/.test(surfaceSource), true, "root must be an Item")
    for (const line of [
        "property string path: \"\"",
        "property bool active: false",
        "property bool muted: true",
        "property bool loop: true",
        "property real volume: 0.6",
        "property bool cover: true",
        "readonly property bool failed: rejected || (validPath && (errorSeen ||",
        "readonly property bool ready: frameSeen && validPath && !failed",
        "readonly property string mediaPath: FilmRules.sanitizePath(path)",
        "readonly property string sourceUrl: FilmRules.sourceUrl(mediaPath)",
        "readonly property bool playing: player.playbackState === MediaPlayer.PlayingState",
        "readonly property real progress: FilmRules.fraction(player.position, player.duration)",
        "function play(): void",
        "function pause(): void",
        "function stop(): void",
        "function toggle(): void",
        "function seek(value: real): void",
        "function seekFraction(amount: real): void",
        "autoPlay: false",
        "source: surface.sourceUrl",
        "loops: surface.loop ? MediaPlayer.Infinite : 1",
        "onActiveChanged:",
        "if (active) surface.play()",
        "else surface.pause()",
        "onMediaPathChanged:",
        "onVisibleChanged: if (!visible) surface.pause()",
        "Component.onCompleted: if (active) surface.play()",
        "Component.onDestruction: player.stop()",
        "muted: surface.muted || !surface.active || !surface.visible",
        "volume: FilmRules.clampVolume(surface.volume, 0.6)",
        "fillMode: surface.cover ? VideoOutput.PreserveAspectCrop : VideoOutput.PreserveAspectFit",
        "target: output.videoSink",
        "function onVideoFrameChanged(frame)",
        "surface.frameSeen = true"
    ]) {
        assert.ok(surfaceSource.includes(line), "FilmSurface.qml missing: " + line)
    }
    const code = stripComments(surfaceSource)
    assert.equal(code.includes("..."), false, "no spread or ellipsis in FilmSurface.qml")
    // ready turns true in one place only: the decoded-frame signal handler.
    const frameHandler = code.indexOf("function onVideoFrameChanged(frame)")
    const readyWrite = code.indexOf("surface.frameSeen = true")
    const handlerEnd = code.indexOf("}\n        }", frameHandler)
    assert.ok(frameHandler >= 0 && readyWrite > frameHandler && handlerEnd > readyWrite)
    assert.equal((code.match(/frameSeen\s*=\s*true/g) || []).length, 1)
    for (const banned of [/\bProcess\b/, /\bTimer\b/, /\bIpcHandler\b/, /\bQuickshell\b/,
        /\bXMLHttpRequest\b/, /\bWebSocket\b/, /\bfetch\b/, /\bopenUrlExternally\b/,
        /\bexec\w*\s*\(/, /\bQt\.createQmlObject\b/, /autoPlay:\s*true/, /\bplaylist\b/i,
        /\bhtml\b/i, /https?:\/\//, /\brtsp:/, /\bftp:/, /\bdata:/, /\bqrc:/, /\bFileView\b/,
        /\bFolderListModel\b/, /\bFileDialog\b/, /\bCamera\b/, /\bAudioInput\b/]) {
        assert.equal(banned.test(code), false, "FilmSurface.qml must not contain " + banned)
    }
})

test("VideoTile.qml is a 380x245 click-only tile gated by lock, editor, visibility and exit", () => {
    assert.ok(tileSource.startsWith("pragma ComponentBehavior: Bound\n"))
    const imports = [...tileSource.matchAll(/^import\s+(.+)$/gm)].map(match => match[1].trim())
    assert.deepEqual(imports, ["QtQuick", "QtQuick.Controls as Controls", "\"FilmRules.js\" as FilmRules"])
    assert.equal(/\bItem\s*\{\s*\n\s*id:\s*tile\b/.test(tileSource), true, "root must be an Item")
    for (const line of [
        "required property var wall",
        "anchors.fill: parent",
        "implicitWidth: 380",
        "implicitHeight: 245",
        "FilmRules.settings(wall && wall.prefs ? wall.prefs.setup : null)",
        "locked: FilmRules.isLocked(wall ? wall.host : null)",
        "editing: !!(wall && wall.editing)",
        "visible: !!wall && wall.visible !== false && wall.enabled !== false",
        "exiting: FilmRules.isExiting(wall ? wall.host : null)",
        "readonly property bool blocked: gateState.blocked",
        "readonly property bool broken: film.failed || filmConfig.rejected",
        "readonly property bool canPlay: FilmRules.shouldPlay(true, tile.blocked, tile.broken, tile.mediaPath.length > 0)",
        "enabled: !tile.blocked",
        "property bool wanted: false",
        "onFilmConfigChanged: tile.applyPreferences()",
        "onBlockedChanged: tile.wanted = FilmRules.afterBlock(tile.wanted, tile.blocked)",
        "onBrokenChanged: if (tile.broken) tile.wanted = false",
        "onMediaPathChanged: tile.wanted = false",
        "Component.onCompleted: tile.applyPreferences()",
        "const next = FilmRules.intent(tile.wanted, tile.blocked, film.playing, \"toggle\")",
        "LocalFilm {",
        "discard: tile.blocked",
        "path: tile.mediaPath",
        "active: FilmRules.shouldPlay(tile.wanted, tile.blocked, tile.broken, tile.mediaPath.length > 0)",
        "muted: tile.muted",
        "loop: tile.loop",
        "volume: tile.volume",
        "cover: true",
        "onClicked: tile.togglePlayback()",
        "onClicked: tile.muted = !tile.muted",
        "onClicked: tile.loop = !tile.loop",
        "film.seekFraction(px / Math.max(1, seekArea.width))",
        "Math.round(volume.width * FilmRules.clampVolume(tile.volume, 0.6))",
        "tile.volume = FilmRules.clampVolume(px / Math.max(1, volumeArea.width), 0.6)",
        "text: FilmRules.clockText(film.position) + \" / \" + FilmRules.clockText(film.duration)",
        "Accessible.role: Accessible.Slider"
    ]) {
        assert.ok(tileSource.includes(line), "VideoTile.qml missing: " + line)
    }
    const code = stripComments(tileSource)
    assert.equal(code.includes("..."), false, "no spread or ellipsis in VideoTile.qml")
    // The only play entry points are the click handler and the FilmSurface
    // autoplay binding driven by `wanted`, which starts false.
    assert.equal(/Component\.onCompleted[^\n]*\bplay\b/.test(code), false, "no autostart on completion")
    const clicks = [...tileSource.matchAll(/onClicked:\s*([^\n]+)/g)].map(match => match[1].trim())
    assert.ok(clicks.length >= 4)
    for (const action of clicks) {
        assert.ok(action === "tile.togglePlayback()" || action === "tile.muted = !tile.muted" ||
            action === "tile.loop = !tile.loop", "unexpected click action: " + action)
    }
    assert.equal(/\bComponent\.onCompleted\s*:\s*[^\n]*film\.play\s*\(/.test(code), false)
    assert.equal(/\b(play|toggle)\s*\(\s*\)/.test(code.replace(/film\.(play|pause)\(\)/g, "")), false,
        "VideoTile must not start playback on load")
    for (const token of ["wall.theme", "wall.surface", "wall.textColor", "tile.theme.accent",
        "tile.theme.accentText", "theme.curve", "tile.theme.family", "tile.theme.symbolFamily",
        "tile.theme.base", "tile.theme.tertiary", "Qt.alpha(tile.theme.ink, 0.07)"]) {
        assert.ok(tileSource.includes(token), "palette role missing: " + token)
    }
    for (const disabled of [
        "enabled: tile.canPlay",
        "enabled: !tile.blocked && !tile.broken && tile.mediaPath.length > 0",
        "enabled: parent.enabled",
        "enabled: !tile.blocked && !tile.broken && film.duration > 0"
    ]) assert.ok(tileSource.includes(disabled), "missing disabled guard: " + disabled)
    for (const banned of [/\bProcess\b/, /\bTimer\b/, /\bIpcHandler\b/, /\bQuickshell\b/,
        /\bXMLHttpRequest\b/, /\bWebSocket\b/, /\bfetch\b/, /\bopenUrlExternally\b/,
        /\bexec\w*\s*\(/, /\bQt\.createQmlObject\b/, /autoPlay:\s*true/, /\bplaylist\b/i,
        /https?:\/\//, /\bFileView\b/, /\bFolderListModel\b/, /\bMediaPlayer\b/, /\bVideoOutput\b/,
        /\bAudioOutput\b/, /\bFileDialog\b/, /\bWebView\b/]) {
        assert.equal(banned.test(code), false, "VideoTile.qml must not contain " + banned)
    }
})

test("Icons come from the bundled symbol font and copy is localised or explicitly listed", () => {
    const expectedGlyphs = ["play_arrow", "pause", "volume_off", "volume_up", "sync", "error_outline", "image"]
    for (const glyph of expectedGlyphs) {
        assert.ok(GLYPHS.has(glyph), glyph + " is not in glyphs.txt")
        assert.ok(tileSource.includes("\"" + glyph + "\""), "VideoTile.qml missing glyph " + glyph)
    }
    for (const match of tileSource.matchAll(/\bglyph:\s*"([a-z0-9_]+)"/g)) {
        assert.ok(GLYPHS.has(match[1]), "unknown glyph " + match[1])
    }
    for (const match of tileSource.matchAll(/\?\s*"([a-z0-9_]+)"\s*:\s*"([a-z0-9_]+)"/g)) {
        assert.ok(GLYPHS.has(match[1]) && GLYPHS.has(match[2]), "unknown conditional glyph " + match[0])
    }

    const used = new Set()
    for (const source of [surfaceSource, tileSource]) {
        for (const match of source.matchAll(/\bI18n\.t\(\s*("(?:[^"\\]|\\.)*")/g)) used.add(JSON.parse(match[1]))
    }
    assert.ok(used.size >= 8, "expected localised controls")
    for (const key of used) {
        const inCatalog = Object.prototype.hasOwnProperty.call(catalog, key)
        if (!inCatalog) assert.ok(Object.prototype.hasOwnProperty.call(NEW_COPY, key), "untranslated literal: " + JSON.stringify(key))
        if (Object.prototype.hasOwnProperty.call(NEW_COPY, key)) {
            assert.equal(lang.translate("en", key), inCatalog ? catalog[key] : NEW_COPY[key], key)
        }
    }
    for (const key of Object.keys(NEW_COPY)) assert.ok(used.has(key), "unused new copy: " + key)

    // Raw string literals in caption properties must not bypass I18n.t.
    const invariant = new Set(["", "100%", "%"])
    for (const [file, source] of [["FilmSurface.qml", surfaceSource], ["VideoTile.qml", tileSource]]) {
        for (const match of source.matchAll(/\b(?:text|title|label|caption|hint|placeholderText|Accessible\.(?:name|description)|Controls\.ToolTip\.text)\s*:\s*("(?:[^"\\]|\\.)*")/g)) {
            const value = JSON.parse(match[1])
            if (invariant.has(value)) continue
            assert.ok(!Object.prototype.hasOwnProperty.call(catalog, value) && !/[À-ÿ]/.test(value),
                file + ": raw caption " + JSON.stringify(value))
        }
    }
})
