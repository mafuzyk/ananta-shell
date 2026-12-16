pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls as Controls
import Quickshell
import Quickshell.Wayland

PanelWindow {
    id:indicator
    required property var cast
    screen:cast.job?.screen || null
    anchors.top:cast.corner.startsWith("t")
    anchors.bottom:!cast.corner.startsWith("t")
    anchors.right:cast.corner.endsWith("r")
    anchors.left:!cast.corner.endsWith("r")
    margins.top:10+cast.prefs.panelInset("top")
    margins.bottom:10+cast.prefs.panelInset("bottom")
    margins.left:12+cast.prefs.panelInset("left")
    margins.right:12+cast.prefs.panelInset("right")
    implicitWidth:signalRow.implicitWidth+24
    implicitHeight:44
    color:"transparent"
    exclusionMode:ExclusionMode.Ignore
    WlrLayershell.layer:WlrLayer.Overlay
    WlrLayershell.keyboardFocus:WlrKeyboardFocus.None
    WlrLayershell.namespace:"ananta-recording"
    DesktopSurface {id:skin;theme:cast.tools.theme;name:cast.prefs.controlsTheme}
    ShellTip {
        id:recTip
        edge:cast.corner.startsWith("t")?"top":"bottom"
        theme:skin.ui
        host:cast.tools.host
    }
    Rectangle {
        anchors.fill:parent; radius:skin.material?height/2:skin.curve
        color:skin.ui.panelColor;border.color:Qt.alpha(skin.ui.ink,.2)
    }
    Row {
        id:signalRow
        anchors.centerIn:parent
        spacing:7
        Rectangle {
            anchors.verticalCenter:parent.verticalCenter;width:10;height:10;radius:5
            color:cast.active?"#f05c61":skin.ui.accent
        }
        Text {
            anchors.verticalCenter:parent.verticalCenter
            color:skin.ui.ink;font.family:skin.ui.family;font.pixelSize:15;font.weight:620
            font.features:({"tnum":1})
            text:cast.finishing?(cast.saving?I18n.t("Salvando…"):I18n.t("Cancelando…")):
                cast.remaining?I18n.t("Gravar em %1 s").arg(cast.remaining):cast.active?cast.time:I18n.t("Iniciando…")
        }
        Text {
            visible:!!cast.job?.audio
            anchors.verticalCenter:parent.verticalCenter
            color:skin.ui.ink;font.family:cast.tools.theme.symbolFamily;font.pixelSize:17
            font.features:({"liga":1});text:"mic"
        }
        Repeater {
            model:2
            delegate:Controls.AbstractButton {
                id:action
                required property int index
                visible:!cast.finishing && (index===1 || cast.active)
                width:32;height:32;hoverEnabled:true
                Accessible.name:index===0?I18n.t("Parar e salvar"):cast.active?I18n.t("Descartar gravação"):I18n.t("Cancelar")
                onHoveredChanged:if (hovered && !pressed) recTip.show(action,Accessible.name,420); else recTip.hide(action)
                onPressed:recTip.hide(action)
                onVisibleChanged:if (!visible) recTip.hide(action)
                Component.onDestruction:recTip.hide(action)
                background:Rectangle {radius:height/2;color:Qt.alpha(skin.ui.ink,action.hovered ? .22 : .09)}
                contentItem:Text {
                    horizontalAlignment:Text.AlignHCenter; verticalAlignment:Text.AlignVCenter
                    color:skin.ui.ink;font.family:cast.tools.theme.symbolFamily;font.pixelSize:19
                    font.features:({"liga":1});text:action.index===0?"square":"close"
                }
                onClicked:cast.finish(index===0)
            }
        }
    }
}
