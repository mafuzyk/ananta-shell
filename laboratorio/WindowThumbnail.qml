pragma ComponentBehavior: Bound
import QtQuick

// No pixmap cache and no retained image between two selections.
Image {
    id: thumb
    required property var tools
    required property int position
    source: tools.previews?.imageFor(position) || ""
    cache: false
    asynchronous: false
    retainWhileLoading: false
    fillMode: Image.PreserveAspectFit
    smooth: true
    scale: tools.current===position ? 1 : .96
    Behavior on scale {
        enabled: thumb.visible && thumb.tools.prefs.motion
        NumberAnimation { duration:thumb.tools.prefs.millis(120); easing.type:Easing.OutCubic }
    }
    visible: status === Image.Ready && !!tools.previews
    Accessible.ignored: true
    opacity: visible ? 1 : 0
    Behavior on opacity {
        enabled: thumb.visible && thumb.tools.prefs.motion
        NumberAnimation { duration:thumb.tools.prefs.millis(100); easing.type:Easing.OutCubic }
    }
}
