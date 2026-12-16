pragma ComponentBehavior: Bound
import QtQuick
import "Motion.js" as Motion

// Port of end4-pC's AnimatedTabIndexPair: idx1 leads quickly (100ms OutSine)
// while idx2 follows slower (300ms OutSine), so sliders/indicators stretch on
// the way to a distant destination. Both durations follow prefs.motion/speed.
QtObject {
    id: root
    property real index: 0
    property bool enabled: true
    property var prefs: null
    property real idx1: index
    property real idx2: index
    property int idx1Duration: Motion.scaled(100, root.prefs)
    property int idx2Duration: Motion.scaled(300, root.prefs)

    Behavior on idx1 {
        enabled: root.enabled
        NumberAnimation {
            duration: root.idx1Duration
            easing.type: Easing.OutSine
        }
    }
    Behavior on idx2 {
        enabled: root.enabled
        NumberAnimation {
            duration: root.idx2Duration
            easing.type: Easing.OutSine
        }
    }
}
