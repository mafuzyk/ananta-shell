pragma ComponentBehavior: Bound
import QtQuick

// Use the existing thumbnail's size and aspect crop. On a software scene
// graph the canvas draws the clipped pixels itself. On the GPU it can also
// supply a white silhouette to MultiEffect for custom portrait shapes.
Canvas {
    id: canvas
    required property Image picture
    property bool maskOnly: false
    signal outline(var ctx)

    antialiasing: true
    visible: !maskOnly
    layer.enabled: maskOnly

    property string loadedPath: ""
    property size loadedSize: Qt.size(0, 0)
    function sync(): void {
        if (!available || !picture) return
        const path = !maskOnly && picture.status === Image.Ready ? picture.source.toString() : ""
        const size = picture.sourceSize
        if (loadedPath !== path || loadedSize !== size) {
            if (loadedPath) unloadImage(loadedPath)
            loadedPath = path
            loadedSize = size
            if (path) loadImage(path, size)
        }
        requestPaint()
    }
    onAvailableChanged: sync()
    onMaskOnlyChanged: sync()
    onImageLoaded: requestPaint()
    Connections {
        target: canvas.picture
        enabled: !canvas.maskOnly
        function onSourceChanged(): void { canvas.sync() }
        function onSourceSizeChanged(): void { canvas.sync() }
        function onStatusChanged(): void { canvas.sync() }
    }
    onPaint: {
        const ctx = getContext("2d")
        ctx.reset()
        ctx.beginPath()
        outline(ctx)
        ctx.closePath()
        if (maskOnly) {
            ctx.fillStyle = "white"
            ctx.fill()
        } else if (loadedPath && isImageLoaded(loadedPath)) {
            const w = picture.paintedWidth, h = picture.paintedHeight
            ctx.clip()
            ctx.drawImage(loadedPath, (width - w) / 2, (height - h) / 2, w, h)
        }
    }
}
