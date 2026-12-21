pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls.Basic as Controls
import "SettingsCatalog.js" as Catalog

Loader {
    id: appearance
    required property var view
    readonly property var skin:view.skin
    readonly property var prefs:view.prefs
    readonly property var host:view.host
    readonly property var choices:Catalog.modes
    sourceComponent:view.current==="panels"?colorPanel:skin.win?fluent:skin.mac?apple:skin.ubuntu?yaru:breeze
    component Word:DeskLabel {theme:appearance.skin;size:appearance.skin.body}
    component Button:SettingsButton {skin:appearance.skin}
    component Swatches:SettingsSwatches {view:appearance.view}
    component Option:SettingsField {view:appearance.view;grouped:false;first:true;last:true}
    component Tone:SettingsTile {
        id:sample
        required property var modelData
        view:appearance.view
        path:appearance.host.activePath
        title:(appearance.skin.kde?"Breeze ":"")+I18n.t(modelData[1])
        hint:tone==="auto"?I18n.t("Segue o estilo e o horário"):title
        chosen:appearance.prefs.settingsTone===tone
        tone:modelData[0];mode:"tone"
        checkmark:appearance.skin.ubuntu
        onClicked:appearance.prefs.setOption("settingsTone",tone)
    }
    Component {
        id:fluent
        Column {
            spacing:9
            Row {
                width:parent.width;spacing:23
                Controls.AbstractButton {
                    id:monitor
                    width:Math.floor((appearance.width-23)*.437);height:Math.round(width*.634)
                    anchors.verticalCenter:parent.verticalCenter
                    padding:0;hoverEnabled:true
                    Accessible.name:I18n.t("Escolher tela de fundo")
                    background:Rectangle {
                        radius:9;color:"#1b2026"
                        border.color:monitor.hovered || monitor.visualFocus?appearance.skin.accent:"#65556677"
                        border.width:monitor.hovered || monitor.visualFocus?3:1
                    }
                    contentItem:Item {
                        DesktopSample {
                            anchors.fill:parent;anchors.margins:5
                            path:appearance.host.activePath;rounding:5
                            view:appearance.view;mode:"desktop"
                        }
                    }
                    onClicked:appearance.view.go("wallpaper","")
                }
                Column {
                    width:appearance.width-23-monitor.width
                    spacing:7
                    Word {
                        text:I18n.t("Selecionar um tema para aplicar")
                        size:14;weight:620;width:parent.width
                    }
                    Grid {
                        columns:3;spacing:4
                        Repeater {
                            model:appearance.prefs.ownLooks.filter(item => item.id === "ananta").concat(appearance.prefs.systemLooks).slice(0,6)
                            LookThumbnail {
                                required property var modelData
                                width:Math.floor((appearance.width-23-monitor.width-8)/3)
                                height:Math.floor(width*.674)
                                view:appearance.view;item:modelData;captions:false
                            }
                        }
                    }
                }
            }
            Word {
                visible:!!text;text:I18n.message(appearance.prefs.styleNotice)
                color:appearance.skin.muted;size:13;width:parent.width
            }
        }
    }
    Component {
        id:apple
        Rectangle {
            height:166;radius:10
            color:appearance.skin.surface;border.color:appearance.skin.border;border.width:1
            Word {x:13;y:17;text:I18n.t("Aparência");weight:510}
            Row {
                anchors.right:parent.right;anchors.rightMargin:10;y:10;spacing:9
                Repeater {
                    model:appearance.choices
                    Tone {
                        width:Math.min(91,(appearance.width-131)/3)
                        height:88;edge:5
                    }
                }
            }
            Rectangle {x:13;y:105;width:parent.width-26;height:1;color:appearance.skin.border}
            Word {x:13;y:106;height:59;text:I18n.t("Cor de destaque");weight:510}
            Swatches {anchors.right:parent.right;anchors.rightMargin:14;y:124}
        }
    }
    Component {
        id:yaru
        Column {
            spacing:13
            Word {text:I18n.t("Estilo");size:16;weight:700}
            Row {
                anchors.horizontalCenter:parent.horizontalCenter
                spacing:16
                Repeater {
                    model:appearance.choices.slice(0,2)
                    Tone {
                        width:Math.min((appearance.width-16)/2,270)
                        height:Math.round(width*.575)+24
                        edge:11
                    }
                }
            }
            Swatches {anchors.horizontalCenter:parent.horizontalCenter}
        }
    }
    Component {
        id:breeze
        Column {
            spacing:15
            readonly property int rail:Math.floor(appearance.width*.318)
            Row {
                spacing:12
                Word {
                    width:parent.parent.rail;text:I18n.t("Tema visual:")
                    horizontalAlignment:Text.AlignRight;y:8
                }
                Repeater {
                    model:appearance.choices.slice(0,2)
                    Tone {
                        width:Math.min(197,Math.floor((appearance.width*.682-36)/2))
                        height:Math.round(width*.605)+24
                        edge:4
                    }
                }
            }
            Row {
                spacing:15
                Word {
                    width:parent.parent.rail;text:I18n.t("Cor de destaque:")
                    height:26;horizontalAlignment:Text.AlignRight
                }
                Swatches {}
            }
            Row {
                spacing:14
                Word {
                    width:parent.parent.rail;text:I18n.t("Papel de parede:")
                    horizontalAlignment:Text.AlignRight;height:32
                }
                Button {text:I18n.t("Alterar papel de parede…");glyph:"wallpaper";onClicked:appearance.view.go("wallpaper","")}
            }
            Rectangle {width:parent.width;color:appearance.skin.border;height:1}
            Column {
                width:Math.min(parent.width,580)
                anchors.horizontalCenter:parent.horizontalCenter
                Option {width:parent.width;field:Catalog.toggle("dynamicColors","Cores dinâmicas do papel de parede","palette","Puxa a paleta do wallpaper mesmo em presets de sistema ou end4")}
                Option {width:parent.width;field:Catalog.scale("animationSpeed","Velocidade da animação",50,200,"%", "speed",10)}
                Option {width:parent.width;field:Catalog.pick("settingsTheme","Estilo dos ajustes",Catalog.linked,"settings")}
            }
            Rectangle {width:parent.width;color:appearance.skin.border;height:1}
            Word {text:I18n.t("Acesso rápido");size:16;weight:635}
            Row {
                anchors.horizontalCenter:parent.horizontalCenter
                spacing:7
                Repeater {
                    model:["wallpaper","monitors","shortcuts","input","bar"]
                    Controls.AbstractButton {
                        id:shortcut
                        required property string modelData
                        readonly property var dataItem:Catalog.entry(modelData,"breeze")
                        width:Math.min(127,Math.floor((appearance.width-28)/5));height:98
                        padding:0;hoverEnabled:true
                        Accessible.name:I18n.t(dataItem.label)
                        background:Rectangle {
                            radius:5;color:shortcut.hovered?appearance.skin.hovered:"transparent"
                            border.width:shortcut.visualFocus?2:0;border.color:appearance.skin.accent
                        }
                        contentItem:Column {
                            topPadding:6;spacing:6
                            SettingsIcon {
                                skin:appearance.skin;entry:shortcut.dataItem
                                width:42;height:42;anchors.horizontalCenter:parent.horizontalCenter
                            }
                            Word {
                                text:I18n.t(shortcut.dataItem.label);width:shortcut.width
                                horizontalAlignment:Text.AlignHCenter;wrapMode:Text.WordWrap
                                maximumLineCount:2;size:13
                            }
                        }
                        onClicked:appearance.view.go(modelData,"")
                    }
                }
            }
        }
    }
    Component {
        id:colorPanel
        Column {
            spacing:12
            Word {
                text:I18n.t("Cor de destaque");size:appearance.skin.body+1;weight:650
            }
            Swatches {}
            Word {
                text:appearance.prefs.settingsTone==="auto"?I18n.t("Acompanha o estilo e escurece à noite."):""
                visible:!!text;color:appearance.skin.muted;size:13
            }
        }
    }
}
