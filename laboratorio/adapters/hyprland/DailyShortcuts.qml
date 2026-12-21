pragma ComponentBehavior: Bound

import QtQuick
import QtQml.Models
import Quickshell
import Quickshell.Hyprland
import Quickshell.Io
import "DailyRoutes.js" as Routes

// Global shortcuts for the opt-in daily Hyprland session. The Loader loads
// this item only when host.hyprlandDaily is true and then assigns `tools`.
// The compositor keeps all key bindings; this item only exposes named global
// shortcuts (appid "quickshell") and the "search"/"brightness" IPC targets.
// Every named shortcut and IPC call revalidates identity, lock, lock preview
// and shortcut recording before touching the shell.
Item {
    id: root
    visible: false
    objectName: "daily-shortcuts"

    property var tools: null

    readonly property bool registered: Routes.registered(root.tools)
    // True only when every shortcut delegate exists and both IPC handlers are active.
    readonly property bool ready: root.registered &&
        shortcuts.count === Routes.shortcuts.length &&
        searchHandler.enabled && brightnessHandler.enabled

    function trigger(name: string): void {
        const now = Date.now()
        if (name === "launcherToggle" && root.tools?.host) {
            if (now - root.tools.host.launcherShortcutAt < 800) return
            root.tools.host.launcherShortcutAt = now
        }
        const result = Routes.trigger(root.tools, name)
        if (result && result.ok && result.defer === "emoji")
            Qt.callLater(function() { root.armEmoji(0) })
    }

    function armEmoji(tries: int): void {
        if (Routes.armEmoji(root.tools)) return
        if (tries >= 8 || !Routes.allowed(root.tools) || root.tools?.page !== "search") return
        Qt.callLater(function() { root.armEmoji(tries + 1) })
    }

    Instantiator {
        id: shortcuts
        model: root.registered ? Routes.shortcuts : []
        delegate: GlobalShortcut {
            required property var modelData
            appid: "quickshell"
            name: modelData.name
            description: modelData.label
            onPressed: root.trigger(modelData.name)
        }
    }

    // Hyprland Lua uses the stable `ananta:<managed-name>` namespace for the
    // repaired Super_L and personal application bindings. Keep the legacy
    // quickshell shortcuts above for existing installations and accept both
    // names without asking Hyprland to reload user keybinds.
    GlobalShortcut { appid: "ananta"; name: "shell_launcher"; onPressed: root.trigger("launcherToggle") }
    GlobalShortcut { appid: "ananta"; name: "shell_settings"; onPressed: root.trigger("settingsToggle") }
    GlobalShortcut { appid: "ananta"; name: "shell_wallpaper"; onPressed: root.trigger("wallpaperSelectorToggle") }
    GlobalShortcut { appid: "ananta"; name: "shell_bar"; onPressed: root.trigger("barToggle") }
    GlobalShortcut { appid: "ananta"; name: "shell_keys"; onPressed: root.trigger("cheatsheetToggle") }

    IpcHandler {
        id: searchHandler
        enabled: root.registered
        target: "search"
        function toggle(): void { Routes.toggleSearch(root.tools) }
    }

    IpcHandler {
        id: brightnessHandler
        enabled: root.registered
        target: "brightness"
        function increment(): void { Routes.brightness(root.tools, "increment") }
        function decrement(): void { Routes.brightness(root.tools, "decrement") }
    }
}
