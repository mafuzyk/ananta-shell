pragma ComponentBehavior: Bound
import QtQuick

// A continuous scalloped silhouette, redrawn only when shape or tone changes.
Canvas {
    id: petal
    property color tone: "white"
    property int lobes: 11
    property real depth: .06
    onToneChanged: requestPaint()
    onLobesChanged: requestPaint()
    onDepthChanged: requestPaint()
    onPaint: {
        const c = getContext("2d")
        c.reset()
        c.beginPath()
        for (let i = 0; i <= 252; ++i) {
            const a = i * Math.PI / 126
            const r = 1 - depth * (1 - Math.cos(a * lobes))
            const x = width * .5 * (1 + r * Math.cos(a))
            const y = height * .5 * (1 + r * Math.sin(a))
            if (i === 0) c.moveTo(x, y)
            else c.lineTo(x, y)
        }
        c.closePath()
        c.fillStyle = tone
        c.fill()
    }
}
