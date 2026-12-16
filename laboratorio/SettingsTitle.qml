pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls.Basic as Controls

Item {
    id: bar
    required property var view
    readonly property var skin:view.skin
    readonly property int start:skin.sideWidth
    component Word:DeskLabel {theme:bar.skin}
    component Tool:SettingsButton {skin:bar.skin;plain:true;iconSize:20}
    // Each desktop has its own draggable title bar and window controls.
    Row {
        x:19;y:19;spacing:8
        visible:bar.skin.mac
        HoverHandler {id:lights}
        Repeater {
            model:["#ff5f57","#ffbd2e","#28c840"]
            Controls.AbstractButton {
                id:light
                required property int index
                required property string modelData
                width:13;height:13;padding:0
                Accessible.name:[I18n.t("Fechar"),I18n.t("Recolher"),bar.view.maximized?I18n.t("Restaurar"):I18n.t("Ampliar")][index]
                background:Rectangle {
                    radius:7;color:light.modelData
                    border.color:light.visualFocus?bar.skin.ink:"#24000000"
                    border.width:1
                }
                contentItem:Word {
                    text:["×","−","+"][light.index];size:12;color:"#5c380e";weight:740
                    horizontalAlignment:Text.AlignHCenter;visible:lights.hovered || light.visualFocus
                }
                onClicked:index===2?bar.view.maximize():bar.view.close(index===0)
            }
        }
    }
    Row {
        x:bar.start+13;y:9;spacing:1
        visible:bar.skin.mac
        Tool {hint:I18n.t("Voltar");glyph:"chevron_left";width:28;height:31;iconSize:23;enabled:!!bar.view.backStack.length;onClicked:bar.view.travel(true)}
        Tool {hint:I18n.t("Avançar");glyph:"chevron_right";width:28;height:31;iconSize:23;enabled:!!bar.view.forwardStack.length;onClicked:bar.view.travel(false)}
    }
    Word {
        x:bar.start+85;height:bar.skin.titleHeight;width:bar.width-x-45
        visible:bar.skin.mac;text:bar.view.title;size:15;weight:690
    }
    Tool {
        visible:bar.skin.win;x:8;y:5;hint:I18n.t("Voltar");glyph:"arrow_back"
        enabled:!!bar.view.backStack.length;onClicked:bar.view.travel(true)
    }
    Word {
        x:53;height:bar.skin.titleHeight;visible:bar.skin.win
        text:I18n.t("Configurações");size:13
    }
    Word {
        visible:bar.skin.win;x:bar.start+bar.skin.pad
        y:bar.skin.titleHeight-2;height:48;size:28;weight:615
        width:bar.width-x-20;text:bar.view.title
    }
    Word {
        visible:bar.skin.ubuntu
        x:bar.start+(parent.width-bar.start-width)/2
        height:bar.skin.titleHeight;size:16;weight:730
        width:parent.width-bar.start-230;text:bar.view.title;horizontalAlignment:Text.AlignHCenter
    }
    SettingsIcon {
        visible:bar.skin.kde;x:8;y:6;width:20;height:20
        entry:{return {icon:"preferences-system",glyph:"settings",tint:"#479cd4"}}
        skin:bar.skin
    }
    Word {
        visible:bar.skin.kde
        x:115;width:bar.width-230;height:bar.skin.titleHeight
        text:bar.view.title+I18n.t(" — Configurações do sistema")
        size:13;horizontalAlignment:Text.AlignHCenter
    }
    Row {
        visible:bar.skin.kde;spacing:3
        x:bar.start+10;y:bar.skin.titleHeight+7
        Tool {hint:I18n.t("Voltar");glyph:"arrow_back";enabled:!!bar.view.backStack.length;onClicked:bar.view.travel(true)}
        Tool {hint:I18n.t("Avançar");glyph:"arrow_forward";enabled:!!bar.view.forwardStack.length;onClicked:bar.view.travel(false)}
    }
    Word {
        visible:bar.skin.kde;x:bar.start+87;y:bar.skin.titleHeight
        height:bar.skin.heading;size:18;weight:630;text:bar.view.title
        width:bar.width-x-130
    }
    SettingsButton {
        visible:bar.skin.kde;skin:bar.skin
        anchors.right:parent.right;anchors.rightMargin:12
        y:bar.skin.titleHeight+7;text:I18n.t("Todos os temas");glyph:"style"
        onClicked:bar.view.go("looks","")
    }
    Rectangle {
        visible:bar.skin.kde || bar.skin.ubuntu
        width:parent.width;height:1;y:parent.height-1
        color:bar.skin.border
    }
    Row {
        visible:!bar.skin.mac
        anchors.right:parent.right;anchors.rightMargin:bar.skin.win?1:bar.skin.kde?5:12
        y:bar.skin.win?1:bar.skin.kde?2:12
        spacing:bar.skin.ubuntu?9:0
        Repeater {
            model:["remove","filter_none","close"]
            Controls.AbstractButton {
                id:control
                required property int index
                required property string modelData
                hoverEnabled:true;padding:0
                width:bar.skin.win?46:bar.skin.kde?28:25
                height:bar.skin.win?31:bar.skin.kde?27:25
                Accessible.name:[I18n.t("Recolher"),bar.view.maximized?I18n.t("Restaurar"):I18n.t("Ampliar"),I18n.t("Fechar")][index]
                background:Rectangle {
                    anchors.centerIn:parent
                    anchors.alignWhenCentered:false
                    width:bar.skin.kde?21:parent.width;height:bar.skin.kde?21:parent.height
                    radius:bar.skin.win?0:height/2
                    color:control.hovered && control.index===2?"#d62b3a":control.hovered?bar.skin.hovered:
                        bar.skin.ubuntu?Qt.alpha(bar.skin.ink,.10):"transparent"
                    border.width:control.visualFocus?2:0;border.color:bar.skin.link
                }
                contentItem:Item {
                    readonly property bool drawSquare:control.index===1 && !bar.skin.kde && !bar.view.maximized
                    Rectangle {
                        anchors.centerIn:parent;visible:parent.drawSquare
                        width:bar.skin.win?10:9;height:width;radius:1
                        border.color:bar.skin.ink;border.width:1;color:"transparent"
                    }
                    // Centre the strokes on the circle, independent of font bearings.
                    Item {
                        anchors.fill: parent
                        visible: control.index === 2
                        Repeater {
                            model: [45, -45]
                            Rectangle {
                                required property int modelData
                                anchors.centerIn: parent
                                anchors.alignWhenCentered: false
                                width: bar.skin.kde ? 12 : 13
                                height: bar.skin.win ? 1.3 : 1.65
                                radius: height / 2
                                antialiasing: true
                                rotation: modelData
                                color: control.hovered ? "#ffffff" : bar.skin.ink
                            }
                        }
                    }
                    Word {
                        anchors.centerIn:parent;visible:control.index !== 2 && !parent.drawSquare
                        glyph:bar.skin.kde && control.index<2 ? (control.index===0?"expand_more":bar.view.maximized?"unfold_less":"expand_less"):control.modelData
                        size:bar.skin.kde?20:control.index===1?14:17
                        color:control.hovered && control.index===2?"white":bar.skin.ink
                    }
                }
                onClicked:index===1?bar.view.maximize():bar.view.close(index===2)
            }
        }
    }
}
