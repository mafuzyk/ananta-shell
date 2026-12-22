import QtQuick

NumberAnimation {
    id: wheel
    required property var prefs
    duration: prefs.millis(145)
    easing.type: Easing.OutCubic

    function move(delta: real, limit: real, pixels: bool): bool {
        if (!delta) return false
        const current = target[property]
        // Only accumulate detents in the same direction. A reversal starts here.
        const pending = running && !pixels && (to-current)*delta > 0
        const next = Math.max(0, Math.min(limit, (pending ? to : current) + delta))
        if (pending && next === to) return false
        stop()
        target.cancelFlick()
        if (next === current) return false
        if (pixels || !prefs.motion) target[property] = next
        else {
            from = current
            to = next
            start()
        }
        return true
    }
}
