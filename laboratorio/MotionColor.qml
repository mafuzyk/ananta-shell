pragma ComponentBehavior: Bound
import QtQuick
import "Motion.js" as Motion

// ColorAnimation driven by the ported end4-pC Material 3 Expressive tokens.
// Same overrides as MotionNumber: `base` (normal ms) and `curveName`.
ColorAnimation {
    id: root
    property var prefs: null
    property string token: "elementMoveFast"
    property real base: 0
    property string curveName: ""
    readonly property string resolvedToken: Motion.token(root.token) ? root.token : "elementMoveFast"
    duration: root.base > 0 ? Motion.ms(root.base, root.prefs) : Motion.ms(root.resolvedToken, root.prefs)
    alwaysRunToEnd: Motion.runsToEnd(root.resolvedToken)
    easing.type: Easing.BezierSpline
    easing.bezierCurve: Motion.curveFor(root.resolvedToken, root.curveName, "expressiveEffects")
}
