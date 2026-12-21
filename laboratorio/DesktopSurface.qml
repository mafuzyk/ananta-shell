import QtQuick

// Secondary desktop tools follow the bar's resolved style. They must not
// force a visual preset, alter the palette or overwrite per-piece choices.
SettingsStyle {
    id: skin
    name: prefs.barTheme
    accentChoice: "auto"
    readonly property bool material: name==="material"
    readonly property var ui: material ? theme : skin
    readonly property color panelColor: bg
    readonly property color cardColor: Qt.tint(bg,surface)
    readonly property color faint: muted
    readonly property color chip: Qt.tint(bg,hovered)
    readonly property bool animate: prefs.motion
    readonly property int curve: metro ? 4 : mac ? 15 : win ? 11 : ubuntu ? 17 : 6
    readonly property int buttonRadius: material ? 24 : metro ? 2 : mac ? 7 : win ? 5 : ubuntu ? 11 : 4
    readonly property int rowHeight: material ? 43 : mac ? 33 : kde ? 35 : win ? 40 : 46
    readonly property int textSize: material ? 16 : body
    readonly property int titleSize: material ? 23 : win ? 21 : mac ? 15 : ubuntu ? 17 : 16
}
