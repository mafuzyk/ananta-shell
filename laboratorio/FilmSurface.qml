pragma ComponentBehavior: Bound

import QtQuick
import QtMultimedia
import "FilmRules.js" as FilmRules

// Reusable local film surface for the wallpaper/lock background and the video
// tile. Only sanitized local media URLs from FilmRules reach MediaPlayer.
// MediaPlayer.autoPlay stays false: `active` is the autoplay gate (play when
// true) and leaving it pauses playback and silences the audio output at once.
// Losing visibility or being destroyed also pauses/stops without resuming.
Item {
    id: surface
    clip: true
    property string path: ""
    property bool active: false
    property bool muted: true
    property bool loop: true
    property real volume: 0.6
    property bool cover: true

    property bool frameSeen: false
    property bool errorSeen: false

    readonly property string mediaPath: FilmRules.sanitizePath(path)
    readonly property bool validPath: mediaPath.length > 0
    readonly property string sourceUrl: FilmRules.sourceUrl(mediaPath)
    // QUrl normalizes the escaping of e.g. spaces and non-ASCII names.
    // Compare two QUrls using the same representation.
    readonly property url canonical: sourceUrl
    readonly property bool rejected: path.length > 0 && !validPath
    readonly property bool failed: rejected || (validPath && (errorSeen ||
        player.error !== MediaPlayer.NoError || player.mediaStatus === MediaPlayer.InvalidMedia))
    // Ready only after the current media actually delivered a decoded frame.
    readonly property bool ready: frameSeen && validPath && !failed
    readonly property bool playing: player.playbackState === MediaPlayer.PlayingState
    readonly property bool paused: player.playbackState === MediaPlayer.PausedState
    readonly property int position: player.position
    readonly property int duration: player.duration
    readonly property real progress: FilmRules.fraction(player.position, player.duration)
    readonly property string errorText: failed && validPath ? player.errorString || "" : ""

    function play(): void {
        if (!surface.active || !surface.validPath || surface.failed) return
        if (player.mediaStatus === MediaPlayer.EndOfMedia) player.position = 0
        if (player.playbackState !== MediaPlayer.PlayingState) player.play()
    }

    function pause(): void {
        if (player.playbackState === MediaPlayer.PlayingState) player.pause()
    }

    function stop(): void {
        player.stop()
        surface.frameSeen = false
    }

    function toggle(): void {
        if (surface.playing) surface.pause()
        else surface.play()
    }

    function seek(value: real): void {
        if (!surface.validPath || surface.failed) return
        if (player.mediaStatus === MediaPlayer.NoMedia || player.mediaStatus === MediaPlayer.InvalidMedia) return
        player.position = FilmRules.seekTarget(value, player.duration)
    }

    function seekFraction(amount: real): void {
        const total = player.duration
        const value = Number(amount)
        if (!(total > 0) || !isFinite(value)) return
        surface.seek(FilmRules.fraction(value, 1) * total)
    }

    function queuePlay(): void {
        Qt.callLater(function () {
            if (surface.active && surface.validPath && !surface.failed) surface.play()
        })
    }

    onActiveChanged: {
        if (active) surface.play()
        else surface.pause()
    }

    onMediaPathChanged: {
        surface.frameSeen = false
        surface.errorSeen = false
        if (!surface.validPath) {
            player.stop()
            return
        }
        if (surface.active) surface.queuePlay()
    }

    onVisibleChanged: if (!visible) surface.pause()
    Component.onCompleted: if (active) surface.play()
    Component.onDestruction: player.stop()

    MediaPlayer {
        id: player
        source: surface.sourceUrl
        autoPlay: false
        loops: surface.loop ? MediaPlayer.Infinite : 1
        videoOutput: output
        audioOutput: audio
        onErrorOccurred: function (error) {
            if (error !== MediaPlayer.NoError && surface.validPath &&
                player.source.toString() === surface.canonical.toString()) surface.errorSeen = true
        }
        onMediaStatusChanged: {
            if (player.mediaStatus === MediaPlayer.InvalidMedia && surface.validPath &&
                player.source.toString() === surface.canonical.toString()) surface.errorSeen = true
            else if (player.mediaStatus === MediaPlayer.EndOfMedia && !surface.loop) surface.frameSeen = false
        }
    }

    AudioOutput {
        id: audio
        muted: surface.muted || !surface.active || !surface.visible
        volume: FilmRules.clampVolume(surface.volume, 0.6)
    }

    VideoOutput {
        id: output
        anchors.fill: parent
        fillMode: surface.cover ? VideoOutput.PreserveAspectCrop : VideoOutput.PreserveAspectFit
        Connections {
            target: output.videoSink
            function onVideoFrameChanged(frame) {
                if (!surface.validPath || surface.failed) return
                if (player.playbackState === MediaPlayer.StoppedState) return
                if (player.source.toString() !== surface.canonical.toString()) return
                surface.frameSeen = true
            }
        }
    }
}
