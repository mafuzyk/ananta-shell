pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls as Controls
import "Looks.js" as Looks

Row {
    id: strip
    required property var tools
    required property var controls
    DesktopSurface { id: skin; theme: strip.tools.theme; name: strip.tools.prefs.controlsTheme }
    readonly property var style: skin.ui
    readonly property color baseSurface: skin.material ? Qt.alpha(Looks.popupSurface(strip.tools.theme), 1) : skin.bg
    readonly property color accentFill: strip.style.accent
    readonly property color focusColor: skin.material ? Looks.fitAccent(strip.style.accent, baseSurface, 4.5) : skin.link
    spacing: skin.material ? 5 : skin.ubuntu ? 8 : 6
    height: skin.material ? 59 : 52
    readonly property var shortcuts:tools.prefs.setup?.controlActions || ["capture","clipboard","display"]
    Repeater {
        model: strip.shortcuts
        Controls.AbstractButton {
            id: button
            required property string modelData
            required property int index
            readonly property var entry: strip.tools.host.info(modelData)
            objectName: "quick-" + modelData
            width: (strip.width - (strip.shortcuts.length-1)*strip.spacing)/strip.shortcuts.length; height: strip.height
            hoverEnabled: true; focusPolicy: Qt.StrongFocus
            Accessible.name: entry.name
            Controls.ToolTip.visible: enabled && (hovered || visualFocus) && !pressed && !strip.tools.suppressTips
            Controls.ToolTip.text: entry.name
            Controls.ToolTip.delay: 650
            Keys.onReturnPressed: click()
            Keys.onEnterPressed: click()
            onClicked: {
                if (["audio","updates","wellbeing","timer","privacy","energy","wifi","bluetooth"].includes(modelData)) strip.controls.details(modelData,button)
                else strip.tools.action(modelData==="lock"?strip.tools.services.lockAction:modelData,true)
            }
            readonly property color fillTint: button.down ? Qt.alpha(strip.accentFill,.35) :
                button.hovered ? Qt.alpha(strip.accentFill,.19) :
                skin.material ? Qt.alpha(strip.accentFill,.105) : skin.cardColor
            readonly property color fillColor: Qt.tint(strip.baseSurface, fillTint)
            readonly property color textColor: Looks.fitAccent(strip.style.ink, fillColor, 4.5)
            readonly property color iconColor: skin.material ? Looks.fitAccent(strip.style.accent, fillColor, 4.5) : textColor
            background: Rectangle {
                radius: skin.material ? 7 : skin.ubuntu ? 18 : skin.mac ? 12 : skin.metro ? 2 : 5
                topLeftRadius: skin.material && button.index === 0 ? 21 : radius
                bottomLeftRadius: topLeftRadius
                topRightRadius: skin.material && button.index === strip.shortcuts.length-1 ? 21 : radius
                bottomRightRadius: topRightRadius
                color: button.fillTint
                border.width: button.visualFocus ? 2 : skin.kde || skin.win || skin.mac ? 1 : 0
                border.color: button.visualFocus ? strip.focusColor : skin.border
                Behavior on color { ColorAnimation { duration: strip.tools.prefs.millis(110) } }
            }
            contentItem: Column {
                topPadding: skin.material ? 8 : 6
                spacing: 3
                Text {
                    anchors.horizontalCenter: parent.horizontalCenter
                    text: button.entry.symbol
                    color: button.iconColor
                    font.family: strip.tools.theme.symbolFamily; font.features: ({"liga":1})
                    font.pixelSize: skin.material ? 23 : 19
                    Accessible.ignored: true
                }
                Text {
                    x: 4; width: Math.max(0, parent.width - 8); horizontalAlignment: Text.AlignHCenter; elide: Text.ElideRight
                    text: ({"power-menu":I18n.t("Sessão"),capture:I18n.t("Capturar"),clipboard:I18n.t("Histórico"),display:I18n.t("Brilho e cor"),timer:I18n.t("Temporizador"),wellbeing:I18n.t("Bem-estar")})[button.modelData] || button.entry.name
                    minimumPixelSize:10;fontSizeMode:Text.HorizontalFit
                    font.family: strip.style.family; font.pixelSize: skin.material ? 13 : 12; font.weight: 550
                    color: button.textColor
                }
            }
        }
    }
}
