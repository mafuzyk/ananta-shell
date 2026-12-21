pragma ComponentBehavior: Bound

import QtQuick
import Quickshell

// Isolated WallpaperSurface proof: the real QML helper process transcodes an
// MP4 fixture into the cache, the film plays only the cached copy, and the
// decoder is released for fullscreen/overview, battery, motion off and disable.
ShellRoot {
    id: test
    readonly property string movie: Quickshell.env("ANANTA_TEST_VIDEO") || ""
    readonly property var profile: prefs
    readonly property var guard: gate
    readonly property var tools: controller
    property string activePath: Quickshell.shellPath("paisagem/entardecer.webp")
    readonly property int wallpaperWidth: 1280
    function fileUrl(path: string): string { return path ? "file://" + path : "" }
    QtObject {
        id: prefs
        property bool motion: true
        property var setup: ({videoWallpaperEnabled:false, videoWallpaperPath:"", videoWallpaperQuality:"balanced",
            wallFit:"cover", pauseVideoWallpaperOnBattery:true, pauseVideoWhenFullscreen:true})
        function millis(normal: real): int { return Math.max(0, Math.round(normal)) }
    }
    QtObject { id: gate; property bool locked:false; property bool secure:false }
    QtObject { id: energy; property bool onBattery:false }
    QtObject { id: controller; property string page:""; property string menuView:""; property var energy: energy; property var currentMenu:null }
    Window {
        id: plate
        width: 1152; height: 744; visible: true
        Rectangle {
            anchors.fill: parent; color: "#141821"
            WallpaperSurface { id: surface; anchors.fill: parent; host: test; audioOwner: true }
        }
    }
    function find(node: var, name: string): var {
        if (!node) return null
        if (node.objectName === name) return node
        for (const child of node.children || []) {
            const found = find(child, name)
            if (found) return found
        }
        return null
    }
    function fail(why: string): void {
        console.error("PANELS_FAIL", "wallpaper", step, why)
        tick.stop()
        Qt.exit(3)
    }
    function setSetup(patch: var): void {
        prefs.setup = Object.assign({}, prefs.setup, patch)
    }
    property int step: 0
    property int wait: 0
    property string lowPath: ""
    property string highPath: ""
    Timer {
        id: tick
        interval: 90; repeat: true; running: true
        onTriggered: {
            if (Quickshell.env("ANANTA_UI_TEST") !== "1") return test.fail("isolated only")
            const film = test.find(surface, "wallpaper-film")
            if (!film) return test.fail("missing LocalFilm")
            const ready = () => test.wait++
            const reset = () => { test.wait = 0 }
            switch (test.step) {
            case 0:
                if (!test.movie) return test.fail("missing fixture movie")
                if (surface.videoKey !== "" || film.playing || film.path !== "")
                    return test.fail("unexpected initial video")
                test.setSetup({videoWallpaperEnabled:true, videoWallpaperPath:test.movie, videoWallpaperQuality:"low"})
                reset(); ++test.step
                break
            case 1:
                if (surface.preparedKey !== surface.videoKey || !surface.preparedPath.length) {
                    if (ready() > 120) return test.fail("low transcode timeout")
                    return
                }
                if (!surface.preparedPath.includes("/ananta/wallpapers/") ||
                        !surface.preparedPath.endsWith(".mp4") ||
                        surface.preparedPath === test.movie)
                    return test.fail("not using cache " + surface.preparedPath)
                if (surface.filmPath !== surface.preparedPath) return test.fail("film path mismatch")
                test.lowPath = surface.preparedPath
                reset(); ++test.step
                break
            case 2:
                if (!film.ready || !film.playing || film.failed) {
                    if (ready() > 120) return test.fail("low cached film did not play " + JSON.stringify([film.ready, film.playing, film.failed]))
                    return
                }
                if (!film.muted || film.volume !== .25) return test.fail("wallpaper audio defaults")
                test.setSetup({videoWallpaperSound:true, videoWallpaperVolume:37})
                if (film.muted || film.volume !== .37 || !film.playing || surface.pendingKey)
                    return test.fail("audio change restarted the wallpaper")
                surface.audioOwner = false
                if (!film.muted) return test.fail("second audio owner")
                surface.audioOwner = true
                test.setSetup({videoWallpaperVolume:0})
                if (!film.muted || film.volume !== 0) return test.fail("zero volume reset")
                test.setSetup({videoWallpaperVolume:37})
                controller.menuView = "Launcher"
                controller.page = "menu"
                if (!surface.videoActive || film.muted) return test.fail("radial menu paused film")
                controller.menuView = "SpaceLauncher"
                reset(); ++test.step
                break
            case 3:
                if (!film.muted || surface.preparedKey) return test.fail("overview retained audio or stale key")
                if (surface.videoActive || film.playing || film.ready) {
                    if (ready() > 120) return test.fail("overview did not release film")
                    return
                }
                controller.page = ""
                reset(); ++test.step
                break
            case 4:
                if (!film.ready || !film.playing) {
                    if (ready() > 120) return test.fail("film did not resume from cache")
                    return
                }
                if (surface.preparedPath !== test.lowPath || film.muted || film.volume !== .37)
                    return test.fail("cache or sound changed on resume")
                if (controller.menuView === "SpaceLauncher") {
                    controller.menuView = "Overview"
                    controller.page = "menu"
                    reset(); --test.step
                    return
                }
                if (controller.menuView === "Overview") {
                    controller.menuView = "AppBrowser"
                    controller.currentMenu = {startScreen:true}
                    controller.page = "menu"
                    reset(); --test.step
                    return
                }
                controller.currentMenu = null
                controller.menuView = ""
                prefs.motion = false
                reset(); ++test.step
                break
            case 5:
                if (surface.videoActive || film.playing || film.ready) {
                    if (ready() > 120) return test.fail("reduced motion did not release film")
                    return
                }
                prefs.motion = true
                reset(); ++test.step
                break
            case 6:
                if (!film.ready || !film.playing) {
                    if (ready() > 120) return test.fail("film did not resume after motion")
                    return
                }
                energy.onBattery = true
                reset(); ++test.step
                break
            case 7:
                if (surface.videoActive || film.playing || film.ready) {
                    if (ready() > 120) return test.fail("battery did not release film")
                    return
                }
                energy.onBattery = false
                reset(); ++test.step
                break
            case 8:
                if (!film.ready || !film.playing) {
                    if (ready() > 120) return test.fail("film did not resume after battery")
                    return
                }
                test.setSetup({videoWallpaperQuality:"high"})
                reset(); ++test.step
                break
            case 9:
                if (surface.preparedKey !== surface.videoKey || !surface.preparedPath.length) {
                    if (ready() > 160) return test.fail("high transcode timeout")
                    return
                }
                if (surface.preparedPath === test.lowPath || !surface.preparedPath.endsWith(".mp4"))
                    return test.fail("quality did not select a new cache file")
                test.highPath = surface.preparedPath
                reset(); ++test.step
                break
            case 10:
                if (!film.ready || !film.playing || surface.filmPath !== test.highPath) {
                    if (ready() > 120) return test.fail("high cached film did not play")
                    return
                }
                test.setSetup({videoWallpaperEnabled:false})
                reset(); ++test.step
                break
            case 11:
                if (surface.videoActive || surface.filmPath !== "" || film.playing || film.ready || !film.muted) {
                    if (ready() > 120) return test.fail("disable did not release film")
                    return
                }
                tick.stop()
                console.info("PANELS_OK", "MP4 cache low/high, mute, volume, single audio owner, playback, overview, motion, battery and disable")
                Qt.quit()
                break
            }
        }
    }
}
