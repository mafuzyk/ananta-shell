pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls as Controls
import Quickshell
import Quickshell.Io

Item {
    id: panel
    required property var tools
    readonly property var theme: tools.theme
    property bool accept: false
    property bool failed: false
    property bool busy: false

    function refused(): void {
        timeout.stop()
        failed = true
        busy = false
        accept = false
    }
    function choose(confirm: bool): void {
        if (busy || tools.recording || tools.page !== "logout") return
        if (!confirm) { tools.dismiss(); return }
        if (!tools.canLogout || leave.running) return
        busy = true
        failed = false
        timeout.restart()
        leave.running = true
    }
    function press(e: var): void {
        if (e.isAutoRepeat || busy) return
        if (e.key === Qt.Key_Escape) choose(false)
        else if (e.key === Qt.Key_Left) accept = false
        else if (e.key === Qt.Key_Right) accept = true
        else if (e.key === Qt.Key_Tab || e.key === Qt.Key_Backtab) accept = !accept
        else if ([Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space].includes(e.key)) choose(accept)
    }

    Process {
        id: leave
        command: [Quickshell.env("ANANTA_PYTHON") || "python3", "-ISB",
                  Quickshell.shellPath("session_exit.py"), "--confirmar"]
        onExited: (code, signal) => {
            if (panel.busy && (code !== 0 || signal !== 0)) panel.refused()
        }
    }
    // Jay may close the IPC socket while the quit command is still waiting.
    Timer {
        id: timeout
        interval: 3800
        onTriggered: panel.refused()
    }
    Rectangle {
        anchors.fill: parent
        color: "#62080911"
        MouseArea { anchors.fill: parent; onClicked: panel.choose(false) }
    }
    component Choice: Controls.AbstractButton {
        id: choice
        required property bool confirms
        objectName: confirms ? "logout-confirm" : "logout-cancel"
        readonly property bool selected: panel.accept === confirms
        width: (card.width - 58) / 2
        height: 44
        enabled: !panel.busy
        hoverEnabled: true
        focusPolicy: Qt.NoFocus
        Accessible.name: text
        Accessible.role: Accessible.Button
        onClicked: panel.choose(confirms)
        background: Rectangle {
            radius: 22
            color: choice.selected ? panel.theme.accent : Qt.alpha(panel.theme.ink, choice.hovered ? .18 : .09)
            border.color: panel.theme.accent
            border.width: choice.hovered ? 1 : 0
            Behavior on color { MotionColor { prefs: panel.tools.prefs; token: "elementMove"; base: 100; curveName: "expressiveFastEffects" } }
        }
        contentItem: Text {
            horizontalAlignment: Text.AlignHCenter
            verticalAlignment: Text.AlignVCenter
            text: choice.text
            font.family: panel.theme.family
            font.pixelSize: 15
            font.weight: 620
            color: choice.selected ? panel.theme.accentText : panel.theme.ink
        }
    }
    Rectangle {
        id: card
        anchors.centerIn: parent
        width: Math.min(428, parent.width - 32)
        height: content.height + 48
        radius: 28
        color: Qt.tint(Qt.darker(panel.theme.base, 2.6), "#bf121019")
        border.width: 1
        border.color: Qt.alpha(panel.theme.accent, .28)
        scale: 1 - .04 * panel.tools.retreat
        transform: Translate { y: 10 * panel.tools.retreat }
        MouseArea { anchors.fill: parent }
        Column {
            id: content
            x: 24
            y: 24
            width: parent.width - 48
            spacing: 14
            AnantaMark { theme: panel.theme; edge: 38; anchors.horizontalCenter: parent.horizontalCenter }
            Text {
                width: parent.width
                horizontalAlignment: Text.AlignHCenter
                text: I18n.t("Sair da sessão?")
                font.family: panel.theme.family
                font.weight: 640
                font.pixelSize: 25
                color: panel.theme.ink
            }
            Text {
                width: parent.width
                horizontalAlignment: Text.AlignHCenter
                text: panel.failed ? I18n.t("Não foi possível encerrar esta sessão.")
                                   : I18n.t("Salve seu trabalho antes de sair. Todos os aplicativos desta sessão serão fechados.")
                wrapMode: Text.WordWrap
                font.family: panel.theme.family
                font.pixelSize: 15
                color: Qt.alpha(panel.theme.ink, .82)
                bottomPadding: 8
            }
            Row {
                spacing: 10
                Choice { confirms: false; text: I18n.t("Cancelar") }
                Choice { confirms: true; text: panel.busy ? I18n.t("Saindo…") : I18n.t("Sair") }
            }
        }
    }
}
