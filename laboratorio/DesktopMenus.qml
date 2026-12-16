pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Controls as Controls

// Shell commands only. Application menu export is not required on Wayland.
Item {
    id: popup
    required property var tools
    readonly property var prefs:tools.prefs
    DesktopSurface { id:skin; theme:popup.tools.theme }
    readonly property var theme:skin.ui
    readonly property int leftEdge:prefs.panelInset("left")+5
    readonly property int rightEdge:prefs.panelInset("right")+5
    readonly property var choices: ({
        "Sistema":[["system","Sobre este computador"],["settings","Ajustes do sistema…"],["looks","Estilos da mesa…"],
                   ["wallpaper","Papel de parede…",true],["controls","Central de controle"],[tools.services.lockAction,tools.services.hasLock?"Bloquear tela":"Ver prévia do bloqueio",true]],
        "Arquivo":[["files","Abrir arquivos"],["notes","Nova nota"],["terminal","Abrir terminal"],["trash","Abrir lixeira",true]],
        "Editar":[["bar-editor","Personalizar barra…"],["customize","Personalizar o menu"],["layout","Organizar widgets…"],["keys","Editar atalhos…",true]],
        "Visualizar":[["widgets",prefs.widgetsVisible?"Ocultar widgets":"Mostrar widgets"],["dashboard","Mostrar Dashboard"],["looks","Escolher estilo…",true],["wallpaper","Mudar fundo…"]],
        "Ir":[["files","Pasta pessoal"],["apps","Aplicativos"],["search","Buscar…"],["trash","Lixeira",true]],
        "Janela":[["windows","Alternar janelas"],["menu","Mostrar lançador"],["controls","Central de controle",true]],
        "Ajuda":[["keys","Atalhos de teclado"],["system","Informações do sistema"],["settings","Preferências…"]]
    })
    readonly property var titles:Object.keys(choices)
    readonly property var entries:choices[tools.desktopTab] || choices["Sistema"]
    property int selected:-1
    property bool shown:false
    Component.onCompleted:Qt.callLater(function(){popup.shown=true})
    function activate(index:int):void {
        if(index>=0 && entries[index]) tools.action(entries[index][0],true)
    }
    function key(event:var):void {
        const k=event.key,n=entries.length
        if (k===Qt.Key_Escape) {tools.dismiss();return}
        if ([Qt.Key_Left,Qt.Key_Right].includes(k)) {
            const i=titles.indexOf(tools.desktopTab)
            tools.desktopTab=titles[(i+titles.length+(k===Qt.Key_Right?1:-1))%titles.length]
            selected=0
        } else if(k===Qt.Key_Down || k===Qt.Key_Tab) selected=(selected+1)%n
        else if(k===Qt.Key_Up || k===Qt.Key_Backtab) selected=selected<0?n-1:(selected+n-1)%n
        else if([Qt.Key_Enter,Qt.Key_Return,Qt.Key_Space].includes(k)) activate(Math.max(0,selected))
    }
    MouseArea {anchors.fill:parent;acceptedButtons:Qt.LeftButton|Qt.RightButton;onClicked:popup.tools.dismiss()}
    Rectangle {
        id:body
        x:Math.max(popup.leftEdge,Math.min(parent.width-width-popup.rightEdge,popup.tools.menuX))
        y:popup.prefs.barEdge==="bottom" ? parent.height-popup.prefs.panelInset("bottom")-height-4 : popup.prefs.panelInset("top")+3
        width:Math.min(skin.mac?262:285,parent.width-popup.leftEdge-popup.rightEdge);height:commands.implicitHeight+10
        radius:skin.material?21:skin.mac?10:skin.curve
        color:Qt.alpha(popup.theme.panelColor,skin.mac?.96:.99)
        border.width:1;border.color:Qt.alpha(popup.theme.ink,.17)
        readonly property int edgeOrigin:popup.prefs.barEdge==="bottom"?Item.Bottom:
            popup.prefs.barEdge==="top"?Item.Top:popup.prefs.barEdge==="left"?Item.Left:Item.Right
        transformOrigin:edgeOrigin
        scale:popup.shown || !popup.prefs.motion?1:.85
        Behavior on scale { MotionNumber { prefs:popup.prefs; token:"elementMoveEnter" } }
        opacity:popup.shown || !popup.prefs.motion?1:0
        Behavior on opacity { MotionNumber { prefs:popup.prefs; token:"elementMoveFast" } }
        Column {
            id:commands;x:5;y:5;width:parent.width-10
            Repeater {
                model:popup.entries
                Item {
                    id:row
                    required property var modelData
                    required property int index
                    width:commands.width;height:skin.rowHeight+(modelData[2]?8:0)
                    Rectangle {visible:!!row.modelData[2];y:3;x:9;width:parent.width-18;height:1;color:Qt.alpha(popup.theme.ink,.15)}
                    Controls.AbstractButton {
                        width:parent.width;height:skin.rowHeight;anchors.bottom:parent.bottom
                        hoverEnabled:true;padding:0
                        Accessible.name:I18n.t(row.modelData[1])
                        Accessible.selected:popup.selected===row.index
                        onHoveredChanged:if(hovered)popup.selected=row.index
                        onClicked:popup.activate(row.index)
                        background:Rectangle {
                            radius:skin.material?16:skin.buttonRadius
                            color:popup.selected===row.index?popup.theme.accent:"transparent"
                        }
                        contentItem:Text {
                            leftPadding:14
                            verticalAlignment:Text.AlignVCenter
                            text:I18n.t(row.modelData[1])
                            color:popup.selected===row.index?popup.theme.accentText:popup.theme.ink
                            textFormat:Text.PlainText;elide:Text.ElideRight
                            font.family:popup.theme.family;font.pixelSize:skin.textSize
                        }
                    }
                }
            }
        }
    }
}
