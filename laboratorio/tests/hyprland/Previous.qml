// Stand-in for a running named QS configuration. No end4 code is loaded.
import Quickshell
import Quickshell.Io
import Quickshell.Hyprland
import Quickshell.Services.Notifications
import Quickshell.Services.SystemTray

ShellRoot {
    NotificationServer {}
    readonly property var tray: SystemTray.items.values
    GlobalShortcut { appid:"quickshell"; name:"settingsToggle" }
    GlobalShortcut { appid:"quickshell"; name:"regionScreenshot" }
    IpcHandler { target:"search"; function toggle(): string { return "previous" } }
}
