pragma ComponentBehavior: Bound

import QtQuick
import "Looks.js" as Looks

// The visible profile stays untouched until its wallpaper and palette agree.
Item {
    id: loader
    required property var host
    property var request: null
    readonly property string path: request?.backdrop?.wallpaper || ""
    readonly property string scheme: request?.backdrop?.scheme || "tonal-spot"
    readonly property var profile: host && host.profile ? host.profile : null
    readonly property string hostTone: profile && profile.darkFor ?
        (profile.darkFor("material") ? "dark" : "light") : "dark"
    readonly property bool stock: !request?.undo && !!request?.id && (String(request.id).startsWith("system:") ||
        !!(profile && profile.builtins && profile.builtins.some(x => x.id === request.id)))
    readonly property string mode: Looks.presetTone(request?.data?.settingsTone, stock, hostTone)
    readonly property bool oled: !!request?.backdrop?.oled
    readonly property bool sample: !!path && (!!request?.backdrop?.follow || !!host.profile?.dynamicColors)
    property bool expired: false
    property var staged: null
    signal ready(var selection, var colors)
    signal failed()
    visible: false

    function cancel(): void {
        deadline.stop()
        loadDeadline.stop()
        leave.stop()
        staged = null
        request = null
        expired = false
    }
    function start(selection: var): void {
        cancel()
        if (!selection.backdrop?.wallpaper) {
            ready(selection, null)
            return
        }
        request = selection
        deadline.restart()
        loadDeadline.restart()
        Qt.callLater(loader.check)
    }
    function check(): void {
        if (staged || !request || host.localPath(picture.source.toString()) !== path) return
        if (picture.status === Image.Error) {
            cancel()
            failed()
            return
        }
        if (picture.status !== Image.Ready) return
        loadDeadline.stop()
        const sampled = sample && !sampler.busy && !sampler.error &&
            sampler.appliedPath === path && sampler.appliedScheme === scheme &&
            sampler.appliedMode === mode && sampler.appliedOled === oled
        if (sample && !sampled && !expired && !sampler.error) return
        // Only fade a desktop after its replacement has decoded successfully.
        // While the old layout leaves the scene, preserve both image and colors.
        deadline.stop()
        staged = {selection: request, palette: sampled ? sampler.colors : null}
        if (host.profile.motion && host.activePath && path !== host.activePath) leave.restart()
        else publish()
    }
    function publish(): void {
        const job = staged
        if (!job || job.selection !== request) return
        ready(job.selection, job.palette)
        if (request === job.selection) cancel()
    }
    Timer { id: leave; interval: loader.host.profile.millis(105)+21; onTriggered: loader.publish() }
    Image {
        id: picture
        source: loader.host.fileUrl(loader.path)
        asynchronous: true
        autoTransform: true
        sourceSize.width: loader.host.wallpaperWidth
        onStatusChanged: Qt.callLater(loader.check)
    }
    Matugen {
        id: sampler
        follow: loader.sample
        wallpaper: loader.path
        scheme: loader.scheme
        mode: loader.mode
        oled: loader.oled
        debounceMs: 45
        onBusyChanged: Qt.callLater(loader.check)
        onErrorChanged: Qt.callLater(loader.check)
    }
    // On slow machines the desktop remains usable while Matugen finishes.
    Timer {
        id: deadline
        interval: 2100
        onTriggered: { loader.expired = true; loader.check() }
    }
    Timer {
        id: loadDeadline
        interval: 12000
        onTriggered: {
            if (!loader.request || loader.staged) return
            loader.cancel()
            loader.failed()
        }
    }
}
