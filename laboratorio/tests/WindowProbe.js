// Same pointer events on the real title area of every window style.
function find(item, name) {
    if (!item?.visible) return null
    if (item.objectName === name) return item
    for (const child of item.children || []) {
        const match = find(child, name)
        if (match) return match
    }
    return null
}

function exercise(events, root, name, x, y) {
    const bar = find(root, name)
    if (!bar) return "missing " + name
    const frame = bar.frame, area = frame.parent
    const toggle = () => events.mouseDoubleClickSequence(bar, x, y, Qt.LeftButton, Qt.NoModifier, 5)
    function move(dx, dy) {
        const p = bar.mapToItem(area, x, y)
        events.mousePress(bar, x, y, Qt.LeftButton, Qt.NoModifier, 5)
        events.mouseMove(area, p.x+dx, p.y+dy, 16, Qt.LeftButton, Qt.NoModifier)
        events.mouseRelease(area, p.x+dx, p.y+dy, Qt.LeftButton, Qt.NoModifier, 5)
    }
    const initial = frame.x
    move(28, 17)
    if (bar.travelX > 60 && Math.abs(frame.x-initial-28) > 2) return "drag"
    const x0 = frame.x, y0 = frame.y
    toggle()
    if (!bar.maximized || frame.width*bar.zoom > bar.availableWidth+1) return "maximize"
    toggle()
    if (bar.maximized || Math.abs(frame.x-x0)>1 || Math.abs(frame.y-y0)>1) return "restore"
    toggle()
    move(-32, 30)
    if (bar.maximized) return "restore on drag"
    if (frame.x < bar.insetX-1 || frame.y < bar.insetY-1 ||
            frame.x > bar.insetX+bar.travelX+1 || frame.y > bar.insetY+bar.travelY+1) return "outside work area"
    return ""
}
