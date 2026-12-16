pragma ComponentBehavior: Bound
import QtQuick

// The window never resizes on hover. Its input region follows the exposed
// strip so apps under a hidden bar receive clicks all the way to the lip.
Item {
    id:surface
    required property var host
    required property var theme
    required property var output
    readonly property var prefs:host.profile
    readonly property var target:hit
    readonly property var content:contents
    readonly property bool automatic:!!prefs.setup.barHide
    readonly property bool start:["top","left"].includes(prefs.barEdge)
    readonly property bool vertical:prefs.vertical
    property bool revealed:false
    readonly property bool expanded:!automatic || revealed || contents.trayMenuOpen
    readonly property real depth:vertical?width:height
    property real fold:expanded ? depth : Math.min(3,depth)
    Behavior on fold {
        enabled:surface.automatic && surface.prefs.motion
        NumberAnimation {duration:surface.prefs.millis(165);easing.type:Easing.OutCubic}
    }
    clip:true
    onAutomaticChanged: { show.stop();hide.stop();revealed=visible && automatic && hover.hovered }
    onVisibleChanged: if (!visible) {
        show.stop()
        hide.stop()
        revealed=false
    }
    Timer {id:show;interval:surface.prefs.setup.barRevealDelay;onTriggered:if (hover.hovered) surface.revealed=true}
    Timer {id:hide;interval:surface.prefs.setup.barHideDelay;onTriggered:if (!hover.hovered) surface.revealed=false}
    Item {
        id:hit
        width:surface.vertical?surface.fold:parent.width
        height:surface.vertical?parent.height:surface.fold
        x:surface.vertical && !surface.start?parent.width-width:0
        y:!surface.vertical && !surface.start?parent.height-height:0
        HoverHandler {
            id:hover
            onHoveredChanged:{
                show.stop()
                hide.stop()
                if (!surface.visible || !surface.automatic) return
                if (hovered) show.restart()
                else hide.restart()
            }
        }
    }
    DesktopBar {
        id:contents
        host:surface.host;theme:surface.theme;output:surface.output
        width:parent.width;height:parent.height
        x:surface.vertical?(surface.fold-width)*(surface.start?1:-1):0
        y:surface.vertical?0:(surface.fold-height)*(surface.start?1:-1)
        enabled:surface.expanded
    }
}
