pragma ComponentBehavior: Bound
import QtQuick
import Quickshell
import Quickshell.Io
import "FilmRules.js" as FilmRules

// Keep the static backdrop and all desktop controls available without the
// optional multimedia module. Only instantiate it for a verified local movie.
Item {
    id: movie
    property string path: ""
    property bool active: false
    property bool discard: false
    property bool cover: true
    property bool muted: true
    property bool loop: true
    property real volume: 0.6
    readonly property string file: FilmRules.sanitizePath(path)
    readonly property bool playable: active && visible && !discard && !!file
    readonly property bool failed: (!!path && !file) || (!!file && rejected===file) ||
        (!!decoder.source.toString() && (decoder.status===Loader.Error || !!decoder.item?.failed))
    readonly property bool ready: !!decoder.item?.ready
    readonly property bool playing: !!decoder.item?.playing
    readonly property int position: decoder.item?.position || 0
    readonly property int duration: decoder.item?.duration || 0
    readonly property real progress: decoder.item?.progress || 0
    property string rejected: ""
    property int epoch: 0

    function releaseMovie(): void {
        ++epoch
        decoder.source=""
        rejected=""
        if (inspect.running) inspect.running=false
    }
    function prepare(): void {
        if (!playable || failed || inspect.running || decoder.source.toString()) return
        inspect.ticket=epoch
        inspect.command=[(Quickshell.env("ANANTA_PYTHON") || "python3"),"-ISB",Quickshell.shellPath("local_video.py"),file]
        inspect.running=true
    }
    function play(): void {
        if (!playable) return
        if (decoder.item) decoder.item.play()
        else prepare()
    }
    function pause(): void { decoder.item?.pause() }
    function seekFraction(value: real): void { decoder.item?.seekFraction(value) }
    onFileChanged: { releaseMovie(); Qt.callLater(prepare) }
    onDiscardChanged: if (discard) releaseMovie()
    onPlayableChanged: if (playable) Qt.callLater(prepare)
    Component.onCompleted: Qt.callLater(prepare)
    Process {
        id: inspect
        property int ticket: -1
        onExited: (code,status) => {
            if (ticket!==movie.epoch || !movie.playable) {
                Qt.callLater(movie.prepare)
                return
            }
            if (code!==0 || status!==0) {
                movie.rejected=movie.file
                return
            }
            decoder.setSource("FilmSurface.qml",{
                path:movie.file,
                active:Qt.binding(()=>movie.playable),
                muted:Qt.binding(()=>movie.muted),
                loop:Qt.binding(()=>movie.loop),
                cover:Qt.binding(()=>movie.cover),
                volume:Qt.binding(()=>movie.volume)
            })
        }
    }
    Loader {
        id: decoder
        anchors.fill: parent
        opacity: movie.ready ? 1 : 0
    }
}

