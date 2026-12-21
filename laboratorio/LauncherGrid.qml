import QtQuick
import QtQuick.Controls as Controls

// One-column lists and multi-column launchers share the same selection.
// The grid scrolls natively while the enclosing launcher handles keys and outside wheel input.
GridView {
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

    function scrollBy(deltaPx: real): bool {
        const maxY = Math.max(0, contentHeight - height)
        if (maxY <= 0 || !deltaPx) return false
        const nextY = Math.max(0, Math.min(maxY, contentY + deltaPx))
        if (nextY === contentY) return false
        contentY = nextY
        return true
    }
    function resetScroll(): void {
        contentY = 0
    }
    function settle(): void {
        if (currentIndex >= 0)
            positionViewAtIndex(currentIndex, GridView.Contain)
    }
    onCurrentIndexChanged: settle()
    onHighlightMoveDurationChanged: settle()
}
