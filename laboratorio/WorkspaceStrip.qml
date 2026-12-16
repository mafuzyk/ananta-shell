pragma ComponentBehavior: Bound

import QtQuick

// Keep the actual buttons alive across snapshot replacements. A title change,
// for example, must not replay the arrival of every workspace or drop focus.
Item {
    id: strip
    required property var sourceBar
    required property Component marker
    readonly property var keys: sourceBar.workspaces.map(space => space.id)
    readonly property bool vertical: sourceBar.vertical
    readonly property var prefs: sourceBar.prefs
    property alias spacing: row.spacing
    property bool themed: false
    required property color highlight
    implicitWidth: row.implicitWidth
    implicitHeight: row.implicitHeight

    // Follow real button centers, including unequal workspace names. The pill
    // moves independently so switching focus never moves the click targets.
    // The two buttons rebind in sequence. Reading their active flags can
    // briefly deselect both and interrupt the animation going forward.
    readonly property var activeKey: sourceBar.workspaces.find(space => space.active)?.id
    readonly property Item current: activeKey == null ? null :
        Array.from(row.children).find(item => item.spaceKey === activeKey) ?? null
    readonly property bool dots: prefs.spaceStyle === "dots"
    readonly property string outputName: sourceBar.output?.name ?? ""
    property bool ready: false
    function arm(): void {
        ready = false
        if (current) Qt.callLater(function() { strip.ready = !!strip.current })
    }
    onOutputNameChanged: arm()
    onVerticalChanged: arm()
    onDotsChanged: arm()
    onCurrentChanged: if (!current || !ready) arm()

    function center(button: Item): real {
        if (!button) return 0
        return vertical ? button.y + button.height / 2 : button.x + button.width / 2
    }
    function covered(button: Item): bool {
        const at = center(button)
        return pill.visible && at >= pill.start && at <= pill.end
    }
    MotionIndexPair {
        id: slide
        index: strip.center(strip.current)
        prefs: strip.prefs
        enabled: strip.ready && !!strip.current && strip.prefs.motion
    }
    Rectangle {
        id: pill
        objectName: "workspace-indicator"
        readonly property real available: strip.vertical ? row.height : row.width
        readonly property real cell: !strip.current ? 0 : strip.vertical ? strip.current.height : strip.current.width
        readonly property real size: Math.max(0, cell - (strip.dots && !strip.themed ? 3 : 0))
        readonly property real first: slide.enabled ? Math.min(slide.idx1, slide.idx2) : slide.index
        readonly property real last: slide.enabled ? Math.max(slide.idx1, slide.idx2) : slide.index
        readonly property real start: Math.max(0, Math.min(first - size/2, available - size))
        readonly property real end: Math.min(available, Math.max(last + size/2, size))
        readonly property real cross: strip.dots ? (strip.themed ? 8 : 9)
            : strip.themed ? Math.min(30,row.height-4) : strip.vertical ? row.width : row.height
        visible: !!strip.current && available > 0
        x: strip.vertical ? (row.width - width)/2 : start
        y: strip.vertical ? start : (row.height - height)/2
        width: strip.vertical ? cross : end - start
        height: strip.vertical ? end - start : cross
        radius: strip.dots ? 5 : Math.min(15, cross*.38)
        color: strip.themed && !strip.dots ? Qt.alpha(strip.highlight,.15) : strip.highlight
        Behavior on color { enabled: slide.enabled; MotionColor { prefs: strip.prefs } }
    }

    ListModel { id: order }
    function reconcile(): void {
        const wanted = new Set(keys)
        for (let i = order.count - 1; i >= 0; --i) {
            if (!wanted.has(order.get(i).spaceKey)) order.remove(i)
        }
        for (let i = 0; i < keys.length; ++i) {
            let j = i
            while (j < order.count && order.get(j).spaceKey !== keys[i]) ++j
            if (j === order.count) order.insert(i, {spaceKey: keys[i]})
            else if (j !== i) order.move(j, i, 1)
        }
    }
    onKeysChanged: Qt.callLater(reconcile)
    Component.onCompleted: { reconcile(); arm() }

    Grid {
        id: row
        objectName: "workspace-strip"
        columns: strip.vertical ? 1 : Math.max(1, order.count)
        Repeater { model: order; delegate: strip.marker }
        // No populate transition. Existing workspaces start at rest.
        add: Transition {
            enabled: strip.prefs.motion
            MotionNumber {
                property: "reveal"
                from: 0
                to: 1
                prefs: strip.prefs
                base: 170
                token: "elementMoveFast"
            }
        }
    }
}
