// Only interpret events already delivered to the open overlay.
function pressed(controller,e) {
    if (controller.page !== "windows") return
    if (e.key===Qt.Key_Escape) { controller.dismiss(); return }
    if ([Qt.Key_Left,Qt.Key_Up,Qt.Key_Backtab].includes(e.key)) controller.step(-1)
    else if (e.key === Qt.Key_Tab) controller.step(e.modifiers & Qt.ShiftModifier ? -1:1)
    else if ([Qt.Key_Right,Qt.Key_Down].includes(e.key)) controller.step(1)
    else if ([Qt.Key_Return,Qt.Key_Enter,Qt.Key_Space].includes(e.key)) controller.confirm("")
    else if (e.key >= Qt.Key_1 && e.key <= Qt.Key_9 && e.key-Qt.Key_1 < controller.sequence.length) {
        controller.current = e.key - Qt.Key_1
        controller.confirm("")
    }
}

function released(controller,e) {
    if (controller.page !== "windows" || e.isAutoRepeat) return
    const held = ({ [Qt.Key_Alt]:"alt", [Qt.Key_Control]:"ctrl", [Qt.Key_Meta]:"logo",
                    [Qt.Key_Super_L]:"logo", [Qt.Key_Super_R]:"logo", [Qt.Key_Shift]:"shift" })[e.key]
    if (held && held === controller.held) controller.confirm(held)
}
