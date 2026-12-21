pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls as Controls

Item {
    id: edit
    required property var tools
    readonly property var host:tools.host
    readonly property var theme:tools.theme
    readonly property var prefs:tools.prefs
    DesktopSurface {id:skin;theme:edit.theme}
    readonly property var ui:skin.ui
    readonly property bool narrow:width-prefs.panelInset("left")-prefs.panelInset("right")<820
    function accept():void { layout.publish(); tools.dismiss() }
    function key(e:var):void {
        if (e.key===Qt.Key_Escape) { tools.dismiss();return }
        if ((e.modifiers & Qt.ControlModifier) && e.key===Qt.Key_Z) {
            if (e.modifiers & Qt.ShiftModifier) layout.redo(); else layout.undo()
            return
        }
        if ((e.modifiers & Qt.ControlModifier) && e.key===Qt.Key_Y) { layout.redo(); return }
        if ([Qt.Key_Return,Qt.Key_Enter].includes(e.key)) { accept();return }
        if ([Qt.Key_Tab,Qt.Key_Backtab].includes(e.key)) {
            layout.selectNext(e.modifiers & Qt.ShiftModifier?-1:1)
            return
        }
        if (!layout.picked) layout.selectNext(1)
        const n=e.modifiers & Qt.ShiftModifier?1:12
        if (e.key===Qt.Key_Left) layout.picked?.nudge(-n,0,0)
        else if (e.key===Qt.Key_Right) layout.picked?.nudge(n,0,0)
        else if (e.key===Qt.Key_Up) layout.picked?.nudge(0,-n,0)
        else if (e.key===Qt.Key_Down) layout.picked?.nudge(0,n,0)
        else if (e.key===Qt.Key_Plus || e.key===Qt.Key_Equal) layout.picked?.nudge(0,0,.05)
        else if (e.key===Qt.Key_Minus) layout.picked?.nudge(0,0,-.05)
    }
    Rectangle { anchors.fill:parent;color:edit.theme.base }
    Image {
        anchors.fill:parent
        source:edit.host.fileUrl(edit.host.activePath)
        sourceSize.width:Math.min(3200,Math.max(1280,edit.width))
        fillMode:Image.PreserveAspectCrop;autoTransform:true;asynchronous:true
    }
    Rectangle { anchors.fill:parent;color:"#43080715" }
    DesktopBar {
        enabled:false;visible:edit.prefs.barVisible
        x:edit.prefs.barEdge==="right"?parent.width-width:0
        y:edit.prefs.barEdge==="bottom"?parent.height-height:0
        width:edit.prefs.vertical?implicitWidth:parent.width
        height:edit.prefs.vertical?parent.height:implicitHeight
        output:edit.tools.output || edit.host.output
        host:edit.host;theme:edit.theme
    }
    DesktopWidgets {
        id:layout
        editing:true
        anchors.fill:parent;host:edit.host;theme:edit.theme
        Component.onCompleted:reset()
    }
    component Button:Controls.AbstractButton {
        id:button
        property bool primary:false
        hoverEnabled:true
        implicitWidth:label.implicitWidth+30;implicitHeight:skin.material?42:skin.mac?33:38
        Accessible.name:text
        background:Rectangle {
            radius:skin.buttonRadius;color:button.primary?edit.ui.accent:button.hovered?edit.ui.chip:
                skin.material?Qt.alpha(edit.ui.ink,.1):skin.button
            border.width:button.visualFocus?2:skin.kde||skin.mac?1:0
            border.color:button.visualFocus?edit.ui.ink:skin.border
        }
        contentItem:Text {
            id:label;horizontalAlignment:Text.AlignHCenter;verticalAlignment:Text.AlignVCenter
            font.family:edit.ui.family;font.pixelSize:skin.textSize;font.variableAxes:({"wght":600})
            text:button.text;color:button.primary?edit.ui.accentText:edit.ui.ink
        }
    }
    Rectangle {
        anchors.horizontalCenter:parent.horizontalCenter
        anchors.horizontalCenterOffset:(edit.prefs.panelInset("left")-edit.prefs.panelInset("right"))/2
        y:edit.prefs.barEdge==="bottom" || skin.ubuntu ? edit.prefs.panelInset("top")+14 :
            edit.height-height-edit.prefs.panelInset("bottom")-16
        width:actions.implicitWidth+(skin.kde?20:32);height:actions.implicitHeight+(skin.material?27:20)
        radius:skin.material?35:skin.curve
        scale:Math.min(1,(edit.width-24-edit.prefs.panelInset("left")-edit.prefs.panelInset("right"))/width) * (1 - .03 * edit.tools.retreat)
        transform: Translate { y: (edit.prefs.barEdge === "bottom" || skin.ubuntu ? -12 : 12) * edit.tools.retreat }
        color:Qt.alpha(edit.ui.panelColor,.99)
        border.width:1;border.color:Qt.alpha(edit.ui.ink,.18)
        Row {
            id:actions;spacing:8;anchors.centerIn:parent
            Text {
                color:edit.ui.ink;font.family:edit.ui.family;font.pixelSize:skin.textSize
                rightPadding:11;leftPadding:9
                anchors.verticalCenter:parent.verticalCenter
                text:edit.narrow ? I18n.t("Mover e redimensionar") : I18n.t("Arraste para mover · Role para redimensionar")
            }
            Button { text:I18n.t("Desfazer"); enabled:layout.history.past.length>0; onClicked:layout.undo() }
            Button { text:I18n.t("Refazer"); enabled:layout.history.future.length>0; onClicked:layout.redo() }
            Button { text:I18n.t("Restaurar");onClicked:layout.clearDraft() }
            Button { text:I18n.t("Cancelar");onClicked:edit.tools.dismiss() }
            Button { text:I18n.t("Concluir");primary:true;onClicked:edit.accept() }
        }
    }
}
