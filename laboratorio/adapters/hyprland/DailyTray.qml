pragma ComponentBehavior: Bound
import QtQuick
import Quickshell.Services.SystemTray

// The watcher must exist even before the first application registers and
// across changes of layout. The actual icons and menus live in TrayStrip.
Item {
    visible: false
    readonly property var items: SystemTray.items.values
}
