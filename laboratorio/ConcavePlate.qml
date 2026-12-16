pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Shapes

// One continuous silhouette avoids seams where the translucent shoulders
// meet the body. The parent keeps its original size and input region.
Shape {
    id: plate
    required property string edge
    required property real radius
    required property color fill
    property real leading: radius
    property real trailing: radius
    property real outline: 0
    property color line: "transparent"
    readonly property bool vertical: edge === "left" || edge === "right"
    readonly property real length: vertical ? height : width
    readonly property real depth: vertical ? width : height
    readonly property real curve: Math.max(0, Math.min(radius, depth / 2, length / 2))
    readonly property real startCurve: Math.max(0, Math.min(curve, leading))
    readonly property real endCurve: Math.max(0, Math.min(curve, trailing))
    Accessible.ignored: true
    antialiasing: true

    // Coordinates run along the edge, then from the frame into the desktop.
    function point(u: real, v: real): string {
        if (edge === "left") return v + " " + u
        if (edge === "right") return (depth - v) + " " + u
        return u + " " + (edge === "bottom" ? depth - v : v)
    }
    function contour(): string {
        const a = startCurve, b = endCurve, w = length, h = depth - outline / 2
        const left = leading > 0 ? Math.min(curve, h - a) : 0
        const right = trailing > 0 ? Math.min(curve, h - b) : 0
        // Cubic quarter circles with a common tangent at the two joins.
        const k = 0.55228475
        return ["M", point(-a, 0),
                "C", point(-a*(1-k), 0), point(0, a*(1-k)), point(0, a),
                "L", point(0, h-left),
                "C", point(0, h-left*(1-k)), point(left*(1-k), h), point(left, h),
                "L", point(w-right, h),
                "C", point(w-right*(1-k), h), point(w, h-right*(1-k)), point(w, h-right),
                "L", point(w, b),
                "C", point(w, b*(1-k)), point(w+b*(1-k), 0), point(w+b, 0)].join(" ")
    }
    ShapePath {
        fillColor: plate.fill
        strokeColor: plate.line
        strokeWidth: plate.outline > 0 ? plate.outline : -1
        capStyle: ShapePath.FlatCap
        PathSvg { path: plate.contour() }
    }
}
