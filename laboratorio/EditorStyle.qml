pragma ComponentBehavior: Bound
import QtQuick

// Only editor controls use the settings palette. The desktop and its
// miniature previews keep the actual shell colors while the editor is open.
SettingsStyle {
    id: style
    readonly property var model: host
    readonly property var original: theme
    readonly property var colors: theme.colors
    readonly property bool animate: theme.animate
    readonly property int curve: radius
    readonly property color panelColor: bg
    readonly property color cardColor: Qt.tint(bg,surface)
    readonly property color sidebarColor: win ? cardColor : Qt.tint(bg,side)
    readonly property color chip: button
    readonly property color base: Qt.tint(cardColor,Qt.alpha(accent,.16))
    readonly property color faint: muted
    readonly property color secondary: link
    readonly property color tertiary: link
    function dynamicAccent(light:bool):color { return theme.dynamicAccent(light) }
    function selectPage(page:string):void { theme.selectPage(page) }
    function chooseSystemParts():void { theme.chooseSystemParts() }
    function editLauncherIcon():void { theme.editLauncherIcon() }
    function settings():var { return theme.settings() }
}
