// Compatibility entry point for shortcuts that open an end4 helper by path.
import Quickshell
import Quickshell.Io

ShellRoot {
    Process {
        command: [(Quickshell.env("ANANTA_QS") || "qs"),"-c","ananta-daily","ipc","call","shell","acao","settings"]
        running: true
        onExited: Qt.quit()
    }
}
