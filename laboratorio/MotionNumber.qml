pragma ComponentBehavior: Bound
import QtQuick
import "Motion.js" as Motion

// NumberAnimation driven by the ported end4-pC Material 3 Expressive tokens.
// `token` picks duration/curve/run-to-end defaults; `base` overrides only the
// normal millisecond duration and `curveName` overrides only the Bezier curve.
NumberAnimation {
    id: root
    property var prefs: null
    property string token: "elementMove"
    property real base: 0
    property string curveName: ""
    readonly property string resolvedToken: Motion.token(root.token) ? root.token : "elementMove"
    duration: root.base > 0 ? Motion.ms(root.base, root.prefs) : Motion.ms(root.resolvedToken, root.prefs)
    alwaysRunToEnd: Motion.runsToEnd(root.resolvedToken)
    easing.type: Easing.BezierSpline
    easing.bezierCurve: Motion.curveFor(root.resolvedToken, root.curveName, "expressiveDefaultSpatial")
}
