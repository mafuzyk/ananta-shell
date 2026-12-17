pragma ComponentBehavior: Bound
import QtQuick

// Material shares the same page and controller as the four native skins.
Item {
    id: sheet
    required property var theme
    readonly property var host: theme.model
    readonly property var prefs: host.profile
    readonly property var jay: theme.settings()
    readonly property var skin: theme.original ? theme : material
    QtObject {
        id: material
        readonly property var prefs: sheet.prefs
        readonly property bool mac: false
        readonly property bool ubuntu: false
        readonly property bool win: false
        readonly property bool kde: false
        readonly property bool dark: true
        readonly property int body: 14
        readonly property int corner: Math.min(22, sheet.theme.curve)
        readonly property string family: sheet.theme.family
        readonly property string symbolFamily: sheet.theme.symbolFamily
        readonly property color accent: sheet.theme.accent
        readonly property color accentText: sheet.theme.accentText
        readonly property color ink: sheet.theme.ink
        readonly property color muted: sheet.theme.faint
        readonly property color surface: sheet.theme.sidebarColor || Qt.tint("#101014", Qt.alpha(sheet.theme.base, .29))
        readonly property color button: sheet.theme.chip
        readonly property color border: Qt.alpha(ink, .15)
        readonly property color hovered: Qt.alpha(ink, .11)
        readonly property color link: accent
        readonly property color error: "#ffb4ab"
    }
    SettingsProfiles { anchors.fill: parent; view: sheet; material: sheet.skin===material }
}
