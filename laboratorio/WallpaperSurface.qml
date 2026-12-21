pragma ComponentBehavior: Bound

import QtQuick
import Quickshell
import Quickshell.Io

Item {
    id: viewer
    required property var host
    clip:true
    readonly property var setup: host.profile.setup || ({})
    readonly property string transition: setup.wallTransitions || "auto"
    property bool fullscreen: false
    property url shown: ""
    readonly property url desired: host.fileUrl(host.activePath)
    // Only one desktop output owns the soundtrack. The settings preview,
    // other monitors and the lock screen must never duplicate it.
    property bool audioOwner: false
    readonly property real videoVolume: Math.max(0, Math.min(100, setup.videoWallpaperVolume ?? 25)) / 100
    readonly property string videoSource: setup.videoWallpaperEnabled
        ? String(setup.videoWallpaperPath || "") : ""
    readonly property string videoQuality: String(setup.videoWallpaperQuality || "balanced")
    readonly property string videoKey: videoSource.length ? videoSource + "\n" + videoQuality : ""
    readonly property bool videoDiscard: !!host.guard?.locked || !!host.guard?.secure ||
        ["lock-preview","wallpaper"].includes(host.tools.page) ||
        (host.tools.page === "menu" && (["SpaceLauncher","Overview"].includes(host.tools.menuView) ||
            host.tools.currentMenu?.startScreen === true)) ||
        (fullscreen && setup.pauseVideoWhenFullscreen!==false) ||
        (setup.pauseVideoWallpaperOnBattery!==false && !!host.tools.energy?.onBattery)
    readonly property bool videoActive: visible && videoKey.length > 0 && host.profile.motion && !videoDiscard
    property string pendingKey: ""
    property string preparedKey: ""
    property string preparedPath: ""
    readonly property string filmPath: preparedKey === videoKey ? preparedPath : ""
    function stopEncoder(): void {
        if (encoder.running) {
            encoder.cancelled = true
            encoder.running = false
        }
    }
    function schedulePrepare(): void {
        // A file can be replaced at the same path while the decoder is off.
        // Recheck its disk identity before replaying any cached audio or frames.
        if (!videoActive) {
            preparedPath = ""
            preparedKey = ""
        }
        if (!videoActive || preparedKey === videoKey) {
            pendingKey = ""
            stopEncoder()
            return
        }
        pendingKey = videoKey
        if (encoder.busy) {
            if (encoder.key !== videoKey) stopEncoder()
            return
        }
        Qt.callLater(launchPrepare)
    }
    function launchPrepare(): void {
        if (encoder.running || encoder.busy || !videoActive || !videoKey.length ||
                preparedKey === videoKey || pendingKey !== videoKey) return
        encoder.key = videoKey
        encoder.busy = true
        encoder.cancelled = false
        encoder.command = [(Quickshell.env("ANANTA_PYTHON") || "python3"), "-ISB",
            Quickshell.shellPath("wallpaper_video.py"), "prepare", videoSource, videoQuality]
        encoder.running = true
    }
    onVideoKeyChanged: schedulePrepare()
    onVideoActiveChanged: schedulePrepare()
    Component.onCompleted: Qt.callLater(schedulePrepare)
    Process {
        id: encoder
        property string key: ""
        property bool busy: false
        property bool cancelled: false
        stdout: StdioCollector { id: encoderOut; waitForEnd: true }
        stderr: StdioCollector {}
        onExited: (code, signal) => {
            const finished = encoder.key
            const wasCancelled = encoder.cancelled
            encoder.key = ""
            encoder.busy = false
            encoder.cancelled = false
            if (wasCancelled || viewer.pendingKey !== finished) {
                if (viewer.videoActive && viewer.videoKey.length && viewer.preparedKey !== viewer.videoKey) {
                    viewer.pendingKey = viewer.videoKey
                    Qt.callLater(viewer.launchPrepare)
                }
                return
            }
            viewer.pendingKey = ""
            if (!viewer.videoActive || viewer.videoKey !== finished) return
            let reply = null
            try { reply = JSON.parse(encoderOut.text) } catch (_) {}
            // On any denial/bug fall back to the validated original so the
            // feature still works on systems without an H.264 ffmpeg build.
            const cachePath = reply?.ok === true && typeof reply.path === "string" &&
                reply.path.charAt(0) === "/" ? reply.path : ""
            viewer.preparedPath = cachePath || viewer.videoSource
            viewer.preparedKey = finished
        }
    }
    // Each monitor waits for its own incoming texture. The widget transition
    // follows the same clock instead of guessing disk and GPU latency.
    readonly property real progress: !animate || shown.toString()===desired.toString() || incoming.status===Image.Error ? 1 :
        incoming.status===Image.Ready && incoming.source.toString()===desired.toString() ? incoming.opacity:0
    readonly property bool animate: host.profile.motion && transition!=="none" && host.tools.page !== "wallpaper"
    component LayerImage: Image {
        anchors.fill: parent
        sourceSize.width: viewer.host.wallpaperWidth
        fillMode: ({fit:Image.PreserveAspectFit,stretch:Image.Stretch,center:Image.Pad,tile:Image.Tile})[viewer.setup.wallFit] ?? Image.PreserveAspectCrop
        autoTransform: true
        asynchronous: true
        retainWhileLoading: true
    }
    LayerImage { source: viewer.shown }
    LayerImage {
        id: incoming
        source: viewer.visible ? viewer.desired : ""
        opacity: 0
        scale: viewer.transition==="zoom" && dissolve.running ? 1+(1-opacity)*.055 : 1
        transform:Translate {
            x:viewer.transition==="slide" && dissolve.running?(1-incoming.opacity)*viewer.width*.052:0
        }
        onStatusChanged: {
            if (status !== Image.Ready) return
            dissolve.stop()
            if (!viewer.animate || !viewer.shown.toString() || viewer.shown === source) {
                viewer.shown = source
                opacity = 0
            } else dissolve.restart()
        }
        NumberAnimation on opacity {
            id: dissolve
            running: false
            from: 0; to: 1
            duration:viewer.host.profile.millis(viewer.transition==='auto'?330:viewer.setup.wallSpeed || 500)
            easing.type: Easing.InOutCubic
            onFinished: {
                if (incoming.status === Image.Ready) {
                    viewer.shown = incoming.source
                    incoming.opacity = 0
                }
            }
        }
    }
    LocalFilm {
        objectName: "wallpaper-film"
        anchors.fill:parent
        path:viewer.filmPath
        active:viewer.videoActive
        discard:!viewer.videoActive
        muted:!viewer.audioOwner || viewer.setup.videoWallpaperSound !== true || !viewer.videoActive || volume === 0
        volume:viewer.videoVolume
        cover:viewer.setup.wallFit!=="fit"
    }
    // The dim layer sits above both still images and video wallpapers.
    Rectangle {anchors.fill:parent;color:"#000";opacity:(viewer.setup.wallShade||0)/100;visible:opacity>0;z:2}
}
