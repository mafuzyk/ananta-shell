import QtQml
import Quickshell.Hyprland

// This file alone may instantiate the process-wide singleton, after validation.
QtObject {
    readonly property var monitors: Hyprland.monitors.values
    function refreshMonitors():void { Hyprland.refreshMonitors() }
    function refreshToplevels():void { Hyprland.refreshToplevels() }
    readonly property var workspaces: Hyprland.workspaces.values
    readonly property var toplevels: Hyprland.toplevels.values
    readonly property var focusedWorkspace: Hyprland.focusedWorkspace
    readonly property var activeToplevel: Hyprland.activeToplevel
}
