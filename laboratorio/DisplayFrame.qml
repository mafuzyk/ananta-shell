pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Shapes
import "DisplayFrameRules.js" as Rules

// Declarative display frame and rounded screen corners. The caller places it
// per output, above the wallpaper and below the bar. Only the ring and corner
// wedges are filled: the central area stays transparent with no opaque mask.
Item {
    id: root
    required property var host
    required property var theme
    property var output: host.output
    property bool fullscreen: false
    property bool overview: false

    readonly property var display: Rules.evaluate({
        host: root.host,
        theme: root.theme,
        output: root.output,
        fullscreen: root.fullscreen,
        overview: root.overview,
        width: root.width,
        height: root.height
    })

    width: parent ? parent.width : 0
    height: parent ? parent.height : 0
    visible: display.corners.visible || display.frame.visible
    Accessible.ignored: true

    Shape {
        id: cornerLayer
        x: 0
        y: 0
        width: root.width
        height: root.height
        visible: root.display.corners.visible
        opacity: root.display.opacity
        antialiasing: true
        asynchronous: false
        preferredRendererType: Shape.CurveRenderer
        ShapePath {
            fillColor: root.display.color
            strokeColor: "transparent"
            strokeWidth: 0
            fillRule: ShapePath.WindingFill
            PathSvg { path: root.display.corners.path }
        }
    }

    Shape {
        id: frameLayer
        x: 0
        y: 0
        width: root.width
        height: root.height
        visible: root.display.frame.visible
        opacity: root.display.opacity
        antialiasing: true
        asynchronous: false
        preferredRendererType: Shape.CurveRenderer
        ShapePath {
            fillColor: root.display.color
            strokeColor: "transparent"
            strokeWidth: 0
            fillRule: root.display.frame.fillRule === "evenodd" ? ShapePath.OddEvenFill : ShapePath.WindingFill
            PathSvg { path: root.display.frame.path }
        }
    }
}
