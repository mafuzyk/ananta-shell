import QtQuick
import QtQuick.Controls as Controls

// One-column lists and multi-column launchers share the same selection.
// The grid scrolls natively while the enclosing launcher handles keys and outside wheel input.
GridView {
    id: launcher
    objectName: "launcher-results"
    required property var prefs
    required property int columns
    required property real rowHeight
    required property real gap

    clip: true
    interactive: true
    flickableDirection: Flickable.VerticalFlick
    boundsBehavior: Flickable.StopAtBounds
    keyNavigationEnabled: false
    cacheBuffer: 0
    reuseItems: true
    cellWidth: width / columns
    cellHeight: rowHeight + gap
    highlightRangeMode: GridView.NoHighlightRange
    highlightMoveDuration: prefs.millis(140)
    Controls.ScrollBar.vertical: Controls.ScrollBar {
        policy: Controls.ScrollBar.AsNeeded
    }

    function scrollBy(deltaPx: real, pixels: bool): bool {
        const maxY = Math.max(0, contentHeight - height)
        if (maxY <= 0 || !deltaPx) return false
        return wheelScroll.move(deltaPx,maxY,pixels)
    }
    function resetScroll(): void {
        wheelScroll.stop()
        cancelFlick()
        contentY = 0
    }
    function settle(): void {
        wheelScroll.stop()
        if (currentIndex >= 0)
            positionViewAtIndex(currentIndex, GridView.Contain)
    }
    WheelScroll {
        id: wheelScroll
        target: launcher
        property: "contentY"
        prefs: launcher.prefs
    }
    onMovementStarted: wheelScroll.stop()
    onContentHeightChanged: wheelScroll.stop()
    onHeightChanged: wheelScroll.stop()
    onCurrentIndexChanged: settle()
    onHighlightMoveDurationChanged: settle()
}
