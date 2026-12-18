pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls.Basic as Controls
import QtQuick.Controls as QQC
import "Looks.js" as Looks

// The Material preview and the native settings use the same two destinations.
Item {
    id: tabs
    required property var theme
    required property var prefs
    required property bool favorites
    property string label: I18n.t("Lançador")
    signal requested(bool editFavorites)
    property real corner: height / 2
    implicitWidth: 360
    implicitHeight: 40
    Accessible.role: Accessible.PageTabList
    Accessible.name: tabs.label

    Rectangle {
        anchors.fill: parent
        radius: tabs.corner
        color: Qt.alpha(tabs.theme.ink, .07)
        Rectangle {
            width: (parent.width - 6) / 2
            height: parent.height - 6
            x: 3 + (tabs.favorites ? width : 0)
            y: 3
            radius: Math.max(3, tabs.corner - 3)
            color: tabs.theme.accent
            Behavior on x {
                enabled: tabs.visible && tabs.prefs.motion
                MotionNumber { prefs: tabs.prefs; token: "elementMoveFast"; base: 145 }
            }
        }
    }
    component Tab: Controls.AbstractButton {
        id: tab
        required property bool editFavorites
        readonly property bool active: tabs.favorites === editFavorites
        width: (tabs.width - 6) / 2
        height: tabs.height - 6
        x: 3 + (editFavorites ? width : 0)
        y: 3
        padding: 0
        hoverEnabled: true
        Accessible.role: Accessible.PageTab
        Accessible.name: text
        Accessible.selected: active
        activeFocusOnTab: true
        onClicked: tabs.requested(editFavorites)
        Keys.onReturnPressed: click()
        Keys.onEnterPressed: click()
        Keys.onPressed: event => {
            if (event.key === Qt.Key_Left || event.key === Qt.Key_Home) {
                tabs.choose(false)
                event.accepted = true
            } else if (event.key === Qt.Key_Right || event.key === Qt.Key_End) {
                tabs.choose(true)
                event.accepted = true
            }
        }
        QQC.ToolTip.visible: (hovered || activeFocus) && label.truncated
        QQC.ToolTip.delay: 500
        QQC.ToolTip.text: tab.text
        background: Rectangle {
            radius: Math.max(3, tabs.corner - 3)
            border.width: tab.visualFocus || tab.activeFocus ? 2 : 0
            border.color: label.color
            color: !tab.active && tab.hovered ? Qt.alpha(tabs.theme.ink, .08) : "transparent"
        }
        contentItem: Text {
            id: label
            text: tab.text
            textFormat: Text.PlainText
            font.family: tabs.theme.family
            font.pixelSize: 14
            font.weight: tab.active ? 650 : 500
            font.variableAxes: ({"wght": tab.active ? 650 : 500})
            color: tab.active ? Looks.fitAccent(tabs.theme.accentText, tabs.theme.accent, 5.5) : tabs.theme.ink
            horizontalAlignment: Text.AlignHCenter
            verticalAlignment: Text.AlignVCenter
            elide: Text.ElideRight
        }
    }
    function choose(editFavorites: bool): void {
        tabs.requested(editFavorites)
        const tab = editFavorites ? favoriteTab : customizeTab
        tab.forceActiveFocus(Qt.TabFocusReason)
    }
    Tab {
        id: customizeTab
        objectName: "launcher-personalization"
        editFavorites: false
        text: I18n.t("Personalização")
    }
    Tab {
        id: favoriteTab
        objectName: "launcher-favorites"
        editFavorites: true
        text: I18n.t("Favoritos")
    }
}
