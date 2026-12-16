pragma ComponentBehavior: Bound
import QtQuick
import Quickshell
import Quickshell.Io

// Keeps KDE 6 apps (including Dolphin) aligned with Ananta's live shell palette
// in real Hyprland daily sessions. Never touches user configs in nested previews,
// tests, editor mode or locked sessions.
Scope {
    id: syncer
    required property var host
    readonly property bool eligible: !!host.desktopMode && !!host.profile?.ready &&
        !host.guard?.locked && !host.guard?.secure &&
        host.tools?.page !== "lock-preview" &&
        Quickshell.env("ANANTA_DAILY") === "1" &&
        !Quickshell.env("MAFU_NESTED") &&
        !Quickshell.env("ANANTA_GUEST") &&
        Quickshell.env("QT_QPA_PLATFORMTHEME") === "kde"
    property string lastSynced: ""
    property string sending: ""
    property bool queued: false

    readonly property string signature: {
        if (!eligible) return ""
        const palette = host.palette || {}
        const colors = {}
        const surface = String(palette.surface || "")
        if (!/^#[a-fA-F0-9]{6}$/.test(surface)) return ""
        const rgb = parseInt(surface.slice(1), 16)
        const dark = (0.2126 * (rgb >> 16) + 0.7152 * ((rgb >> 8) & 255) + 0.0722 * (rgb & 255)) < 128
        for (const key of ["primary", "secondary", "tertiary", "source_color", "on_primary",
                           "primary_container", "surface", "surface_container_highest", "on_surface", "error"]) {
            const color = String(palette[key] || "")
            if (/^#[a-fA-F0-9]{6}$/.test(color)) colors[key] = color
        }
        if (!colors.primary || !colors.surface || !colors.on_surface) return ""
        return JSON.stringify({colors: colors, dark: dark})
    }

    Component.onCompleted: {
        if (eligible && signature && signature !== lastSynced) debounce.restart()
    }
    onSignatureChanged: {
        if (signature && signature !== lastSynced) debounce.restart()
    }
    onEligibleChanged: {
        if (eligible && signature && signature !== lastSynced) debounce.restart()
        else if (!eligible) debounce.stop()
    }

    function dispatch(): void {
        if (!eligible || !signature || signature === lastSynced) return
        if (worker.running) {
            queued = true
            return
        }
        queued = false
        sending = signature
        worker.stdinEnabled = true
        worker.running = true
    }

    Timer {
        id: debounce
        interval: 260
        onTriggered: syncer.dispatch()
    }

    Process {
        id: worker
        command: [(Quickshell.env("ANANTA_PYTHON") || "python3"), "-ISB", Quickshell.shellPath("kde_theme_sync.py")]
        stdout: StdioCollector { id: output; waitForEnd: true }
        stderr: StdioCollector {}
        onStarted: {
            write(syncer.sending + "\n")
            stdinEnabled = false
        }
        onExited: (code, signal) => {
            if (code === 0 && !signal) syncer.lastSynced = syncer.sending
            syncer.sending = ""
            if (syncer.queued || (syncer.eligible && syncer.signature && syncer.signature !== syncer.lastSynced)) {
                syncer.queued = false
                debounce.restart()
            }
        }
    }
}
