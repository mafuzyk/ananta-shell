import QtQuick

// One-column lists and multi-column launchers share the same selection.
// The enclosing launcher handles keys and wheel input, including favorites.
GridView {
    objectName: "launcher-results"
    required property var prefs
    required property int columns
    required property real rowHeight
    required property real gap

    clip: true
    interactive: false
    keyNavigationEnabled: false
    cacheBuffer: 0
    reuseItems: true
    cellWidth: width / columns
    cellHeight: rowHeight + gap
    highlightRangeMode: GridView.ApplyRange
    preferredHighlightBegin: Math.max(0, (height - rowHeight) / 2)
    preferredHighlightEnd: Math.min(height, preferredHighlightBegin + cellHeight)
    highlightMoveDuration: prefs.millis(140)

    function settle(): void {
        if (!highlightMoveDuration && currentIndex >= 0)
            positionViewAtIndex(currentIndex, GridView.Contain)
    }
    onCurrentIndexChanged: settle()
    onHighlightMoveDurationChanged: settle()
}
