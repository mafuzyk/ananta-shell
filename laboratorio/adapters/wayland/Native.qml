import QtQml
import Quickshell.Wayland

// This file alone may instantiate the process-wide ToplevelManager singleton,
// after context validation in Adapter.qml.
QtObject {
    readonly property var toplevels: ToplevelManager.toplevels.values
    readonly property var activeToplevel: ToplevelManager.activeToplevel
}
