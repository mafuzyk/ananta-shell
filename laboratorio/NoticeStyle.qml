pragma ComponentBehavior: Bound

import QtQuick
import "Looks.js" as Looks

SettingsStyle {
    id: style
    name: prefs.notificationSkin
    accentChoice: "auto"
    readonly property bool material: name==="material"
    readonly property color materialSurface: Looks.popupSurface(theme)
    readonly property bool materialDark: Looks.luminance(materialSurface) < 0.5
    readonly property string uiFont: material ? theme.family : family
    readonly property color backing: material ? Qt.alpha(materialSurface,.984) : mac ? Qt.alpha(side,.94) :
        metro ? bg : win ? (dark?"#f726282e":"#f8eef3fc") : bg
    readonly property color opaqueSurface: Qt.alpha(materialSurface, 1)
    readonly property color materialCard: Qt.tint(opaqueSurface, theme.cardColor)
    function glyphOn(inkColor:color, tintColor:color, surfaceColor:color):color {
        return Looks.fitAccent(inkColor, Qt.tint(surfaceColor, tintColor))
    }
    readonly property color paper: material ? Qt.tint(
        materialDark && Looks.contrastRatio(theme.ink, materialCard) >= 4.5 ? materialCard : opaqueSurface,
        Qt.alpha(materialDark ? theme.accent : theme.ink, materialDark ? .066 : .045)) :
        mac ? (dark?"#f6363638":"#f6fcfcfd") : dark ? (metro ? "#1d222b" : kde ? "#31363b" : "#343437") : "#ffffff"
    readonly property color text: material ? Looks.fitAccent(theme.ink, paper, 7) : ink
    readonly property color hint: material ? Looks.fitAccent(Qt.tint(paper, theme.faint), paper, 5.5) : muted
    readonly property color highlight: material ? theme.accent : accent
    readonly property color highlightText: Looks.fitAccent(material ? theme.accentText : accentText, highlight)
    readonly property color tint: Looks.fitAccent(material ? theme.accent : accent, paper)
    readonly property color danger: Looks.fitAccent(material ? (materialDark ? theme.error || error : "#ba1a1a") : error, paper)
    readonly property color lineColor: Qt.alpha(text, material ? .14 : mac ? .09 : kde ? .20 : .10)
    readonly property int panelRadius: material ? theme.curve : metro ? 4 : mac ? 23 : ubuntu ? 20 : win ? 10 : 6
    readonly property int cardRadius: material ? Math.min(theme.curve,21) : metro ? 2 : mac ? 17 : ubuntu ? 13 : win ? 7 : 4
    readonly property int panelWidth: material ? 426 : mac ? 362 : win ? 386 : kde ? 430 : 410
    readonly property int gutter: material ? 14 : kde ? 9 : mac ? 9 : 12
    readonly property int padX: material ? 15 : mac ? 13 : 12
    readonly property int titleSize: material ? 24 : mac ? 18 : win ? 17 : 16
    readonly property int labelSize: material || ubuntu ? 15 : mac ? 13 : 14
    readonly property string where: prefs.notificationPlace!=="auto" ? prefs.notificationPlace :
        ubuntu ? "topCenter" : win || kde ? "bottomRight" : "topRight"
    readonly property bool left: where.endsWith("Left")
    readonly property bool bottom: where.startsWith("bottom")
    readonly property bool centered: where.endsWith("Center")
    // Both windows ignore the compositor's exclusive region. Reserve visible
    // chrome ourselves, even for a fixed dock with reserveSpace switched off.
    function insetFor(edge:string):int {
        return prefs.panelInset(edge)
    }
    readonly property int gap: kde || win ? 10 : 14
    readonly property int topPad: insetFor("top") + gap
    readonly property int bottomPad: insetFor("bottom") + gap
    readonly property int leftPad: insetFor("left") + gap
    readonly property int rightPad: insetFor("right") + gap
    readonly property int yPad: bottom ? bottomPad : topPad
    readonly property int xPad: left ? leftPad : rightPad
    readonly property var center: host.notices
    function activate(message:var, action:string):void {
        if (!message) return
        if (message.id==="demo-notice" && action==="view") {
            center.hideBanner()
            host.tools.action("notification-settings",true)
            return
        }
        if (action!=="default" || message.actions.some(a=>a.id==="default")) {
            center.invoke(message.id,action)
            if (host.tools.page==="notices" && message.id!=="demo-notice") host.tools.dismiss()
        } else if (host.tools.page!=="notices") host.tools.action("notices",true)
    }
}
