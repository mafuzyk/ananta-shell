pragma ComponentBehavior: Bound

import QtQuick
import "Looks.js" as Looks

// A full-size, disposable composition. App icons and bar colours are shared
// with the shell. None of the demo windows, notifications or songs are real.
Item {
    id: screen
    required property var presentation
    required property real availableHeight
    readonly property var spec:presentation.spec
    readonly property var host:presentation.tools.host
    readonly property string skin:spec.barTheme
    readonly property string styleId:presentation.styles[presentation.style].id
    readonly property bool metro:styleId==="system:windows81"
    readonly property bool signatureAnanta:styleId==="ananta"
    readonly property bool material:skin==="material"
    readonly property bool breeze:skin==="breeze"
    readonly property bool yaru:skin==="yaru"
    readonly property bool apple:skin==="apple"
    readonly property bool windows:skin==="fluent"
    readonly property bool small:width<900 || height<700
    readonly property bool low:spec.barEdge==="bottom"
    readonly property int unit:small?33:Math.round(42*presentation.unit)
    readonly property int bottomSpace:low?unit+8:apple || signatureAnanta?unit+29:0
    readonly property int barBottom:low?0:material?unit+13:unit-5
    readonly property string time:presentation.prefs.minutes(host.now)
    readonly property string date:I18n.locale.toString(host.now,I18n.t("dddd, d 'de' MMMM"))
    readonly property int mode:presentation.step===2?presentation.demo:-1
    property color highlight:presentation.sample
    readonly property color tile:Qt.tint("#17101f",Qt.alpha(highlight,.095))
    readonly property var skinColors:Looks.barSkinColors(skin,false,apple || yaru || metro,metro)
    readonly property color panel:material?Qt.alpha(tile,.91):apple?"#60140c1e":Qt.alpha(skinColors.surface,.95)
    readonly property color ink:material || apple || yaru?"#fff8fc":skinColors.ink
    readonly property var apps:["files","browser","terminal","images","now","agenda","settings","trash"]
    readonly property var metroTiles:["#0067c0","#007c70","#6f3596","#a82d46","#235391","#1e6e42","#9e480e","#4e4484"]
    readonly property bool animate:presentation.animate && presentation.rise===1
    readonly property int speed:animate?presentation.prefs.millis(260):0
    readonly property int centerY:Math.floor((availableHeight+barBottom)/2)
    readonly property real zoom: Math.max(.4,Math.min(presentation.unit*1.23,(availableHeight-barBottom-14)/291,(width-(yaru?140:36))/638))
    objectName:"intro-sample"
    Accessible.role:Accessible.Graphic
    Accessible.name:presentation.styles[presentation.style].name+": "+
        (mode>=0?presentation.demos[mode].name:
         signatureAnanta?I18n.t("Barra côncava, dock em vidro e cartões da Ananta"):
         metro?I18n.t("Barra Metro embaixo e grade de Live Tiles"):
         material?I18n.t("Barra em ilhas, relógio e música"):
         breeze?I18n.t("Barra de aplicativos embaixo"):yaru?I18n.t("Barra em cima e dock à esquerda"):
         apple?I18n.t("Menus no topo e dock embaixo"):I18n.t("Aplicativos no centro da barra"))
    Behavior on highlight {ColorAnimation {duration:screen.speed}}
    component Word:DeskLabel {theme:screen.presentation;Accessible.ignored:true}
    component Move:NumberAnimation {duration:screen.speed;easing.type:Easing.OutCubic}
    component Symbol:Word {color:screen.ink;size:19;anchors.verticalCenter:parent.verticalCenter}
    component App:SystemIcon {
        id:app
        host:screen.host;theme:screen.presentation;skin:screen.skin
        width:screen.unit*.71;height:width
    }
    component Strip:Rectangle {
        height:screen.material?screen.unit:screen.barBottom || screen.bottomSpace
        radius:screen.material?height/2:0
        color:screen.panel
        y:screen.material?12:screen.low?screen.height-height:0
        Behavior on y {Move {}}
        Behavior on width {Move {}}
        Behavior on radius {Move {}}
        Rectangle { visible:screen.metro; width:parent.width; height:2; color:"#4cc2ff" }
    }
    // Use a warmer foreground tint for the preview, without changing the wallpaper.
    Rectangle {
        anchors.fill:parent
        color:screen.tile
        opacity:screen.mode>=0?.46:.13
        Behavior on opacity { Move {} }
    }
    Strip {
        x:screen.material?15:0
        width:screen.material?Math.min(202,leading.implicitWidth+34):screen.width
        Row {
            id:leading;x:screen.material?17:19;spacing:12;anchors.verticalCenter:parent.verticalCenter
            App {visible:screen.breeze || screen.apple;name:"menu";width:screen.apple?20:screen.unit*.72;anchors.verticalCenter:parent.verticalCenter}
            Symbol {visible:screen.material || screen.windows;glyph:screen.material?"music_note":"partly_cloudy_day";color:screen.material?screen.highlight:screen.ink}
            Word {
                visible:screen.width>565
                anchors.verticalCenter:parent.verticalCenter;color:screen.ink;size:14;weight:610
                text:screen.material?I18n.t("Música"):screen.apple?"Finder":screen.yaru?I18n.t("Atividades"):screen.windows?I18n.t("Tempo"):""
            }
            Repeater {
                model:screen.apple && !screen.small?[I18n.t("Arquivo"),I18n.t("Editar"),I18n.t("Janela")]:[]
                Word { required property string modelData;text:modelData;size:14;color:screen.ink;anchors.verticalCenter:leading.verticalCenter }
            }
        }
    }
    Strip {
        id:middle
        visible:!screen.apple && screen.width>515
        color:screen.material?screen.panel:"transparent"
        width:central.implicitWidth+34
        x:screen.breeze?50:(screen.width-width)/2
        Behavior on x {Move {}}
        Row {
            id:central
            anchors.centerIn:parent;spacing:screen.material?12:screen.small?11:16
            Word {visible:screen.yaru;text:screen.time;size:15;weight:640;color:screen.ink}
            LauncherIcon {
                visible:screen.material;host:screen.host;theme:screen.presentation
                kind:"ananta";tinted:true;ink:screen.highlight
                width:24;height:width;anchors.verticalCenter:parent.verticalCenter
            }
            App {name:"menu";visible:screen.windows}
            Repeater {
                model:screen.yaru || screen.apple?0:screen.material?3:screen.small?4:6
                App {required property int index;name:screen.apps[index];width:screen.material?screen.unit*.59:screen.unit*.74}
            }
            Row {
                anchors.verticalCenter:parent.verticalCenter;visible:screen.material;spacing:5
                Repeater {
                    model:3
                    Rectangle {
                        required property int index
                        width:index===1?19:6;height:6;radius:3;color:screen.highlight;opacity:index===1?1:.53
                    }
                }
            }
        }
    }
    Strip {
        x:screen.width-width-(screen.material?15:0)
        width:status.implicitWidth+34
        color:screen.material?screen.panel:"transparent"
        Row {
            id:status
            anchors.centerIn:parent;spacing:13
            Symbol {glyph:"wifi";size:17}
            Symbol {glyph:"volume_up";size:18}
            Symbol {glyph:"battery_full";size:16}
            Word {text:screen.time;visible:!screen.yaru;size:14;weight:630;color:screen.ink;anchors.verticalCenter:parent.verticalCenter}
        }
    }
    Rectangle {
        id:dock
        visible:screen.yaru || screen.apple || screen.signatureAnanta
        width:screen.yaru?screen.unit+19:tray.implicitWidth+25
        height:screen.yaru?screen.height-screen.barBottom:screen.unit+19
        x:screen.yaru?0:(screen.width-width)/2
        y:screen.yaru?screen.barBottom:screen.height-height-9
        radius:screen.apple || screen.signatureAnanta?17:0
        color:screen.yaru?"#bb1d101d":"#52f9eaf6"
        border.color:screen.apple || screen.signatureAnanta?"#60ffffff":"transparent"
        Grid {
            id:tray
            anchors.centerIn:parent;columns:screen.yaru?1:screen.apps.length;spacing:12
            Repeater {
                model:screen.apps
                App {required property string modelData;name:modelData;width:screen.unit}
            }
        }
    }
    // The synthetic preview deliberately leaves real MPRIS and task data untouched.
    Item {
        id:example
        anchors.horizontalCenter:parent.horizontalCenter;anchors.horizontalCenterOffset:screen.yaru?screen.unit*.7:0
        y:screen.centerY-height/2
        width:638;height:288
        scale:screen.zoom
        opacity:screen.presentation.phase
        Behavior on y {Move {}}
        Rectangle {
            visible:screen.mode===-1 && (screen.material || screen.signatureAnanta)
            x:0;y:75;width:305;height:144;radius:28;color:Qt.alpha(screen.tile,.79)
            Word {x:22;y:8;size:75;weight:770;font.letterSpacing:-3;text:screen.time}
            Word {x:24;y:99;size:16;weight:545;text:screen.date;width:260;color:screen.highlight}
        }
        Rectangle {
            visible:screen.mode===-1 && (screen.material || screen.signatureAnanta)
            x:322;y:75;width:316;height:144;radius:28;color:Qt.alpha(screen.tile,.91)
            Rectangle {
                x:17;y:17;width:110;height:110;radius:55
                color:"#160f19";border.width:1;border.color:"#30ffffff"
                Repeater {
                    model:5
                    Rectangle {required property int index;anchors.centerIn:parent;width:95-index*9;height:width;radius:width/2;color:"transparent";border.color:"#25eabfdf"}
                }
                Rectangle {
                    width:49;height:49;radius:25;anchors.centerIn:parent;color:screen.highlight
                    Rectangle {anchors.centerIn:parent;width:10;height:10;radius:5;color:screen.tile}
                }
            }
            Word {x:145;y:25;text:I18n.t("Sua música");weight:630;size:18}
            Row {
                x:145;y:58;height:20;spacing:3
                Repeater {
                    model:[11,14,8,19,17,5,13,17,8,11,9,17,19,12,6,15,9,14,18,6,11,19,13]
                    Rectangle {required property int modelData;width:3;height:modelData;radius:1.5;color:screen.highlight;anchors.verticalCenter:parent.verticalCenter}
                }
            }
            Row {
                x:147;y:93;spacing:30
                Repeater {
                    model:["skip_previous","play_arrow","skip_next"]
                    Word {required property string modelData;glyph:modelData;color:screen.highlight;size:23}
                }
            }
        }
        Rectangle {
            visible:screen.mode===-1 && screen.metro
            anchors.centerIn:parent
            width:472;height:236;radius:4
            color:"#e614181f"
            border.width:1;border.color:"#734cc2ff"
            Rectangle { width:parent.width;height:2;radius:0;color:"#4cc2ff" }
            Word { x:16;y:12;text:I18n.t("Iniciar");size:15;weight:650;color:"#fff8fc" }
            Word {
                anchors.right:parent.right;anchors.rightMargin:16;y:13
                text:screen.time;size:13;weight:540;color:"#c7d6e6"
            }
            Grid {
                x:16;y:44;columns:4;columnSpacing:8;rowSpacing:8
                Repeater {
                    model:screen.metroTiles
                    Rectangle {
                        required property string modelData
                        required property int index
                        width:104;height:84;radius:2;color:modelData
                        App {anchors.centerIn:parent;name:screen.apps[parent.index % screen.apps.length];width:42}
                        Rectangle {
                            x:10;anchors.bottom:parent.bottom;anchors.bottomMargin:10
                            width:parent.width*.46;height:4;radius:0;color:"#d8ffffff"
                        }
                    }
                }
            }
        }
        Rectangle {
            visible:screen.mode===-1 && !screen.material && !screen.metro && !screen.signatureAnanta
            readonly property int curve:screen.breeze?5:screen.windows?9:screen.apple?13:18
            anchors.centerIn:parent;width:412;height:233;radius:curve
            color:screen.yaru?"#2a282e":screen.apple?"#f8e8e5ee":screen.windows?"#f5e8f1fb":"#f5f6f7"
            border.color:"#54ffffff"
            Row {
                x:screen.apple?17:parent.width-width-15;y:15;spacing:7
                Repeater {
                    model:screen.apple?["#ee6463","#ffbd45","#29c745"]:["#908893","#908893","#ee6565"]
                    Rectangle {required property string modelData;width:10;height:10;radius:screen.apple?5:3;color:modelData}
                }
            }
            Word {
                anchors.horizontalCenter:parent.horizontalCenter;y:12
                text:I18n.t("Aplicativos");size:15;weight:650;color:screen.yaru?"white":"#221e25"
            }
            Rectangle {x:13;y:44;width:parent.width-26;height:1;color:"#27858b96"}
            Grid {
                anchors.horizontalCenter:parent.horizontalCenter;y:70;columns:4;columnSpacing:43;rowSpacing:23
                Repeater {
                    model:screen.apps
                    App {required property string modelData;name:modelData;width:54}
                }
            }
            Rectangle {width:31;height:4;anchors.horizontalCenter:parent.horizontalCenter;y:218;radius:3;color:screen.highlight}
        }


        Rectangle {
            id:preview
            visible:screen.mode>=0
            readonly property bool ring:screen.mode===0 && screen.spec.launcherMode==="radial"
            anchors.centerIn:parent
            width:ring?278:screen.mode===3?535:screen.mode===1?456:391
            height:ring?278:screen.mode===3?165:screen.mode===1?213:211
            radius:ring?140:screen.metro?4:screen.breeze?6:screen.windows?10:screen.apple?18:24
            color:ring?"transparent":screen.tile
            border.width:ring?0:1;border.color:"#25ffffff"
            Word {
                visible:!preview.ring;text:screen.presentation.demos[Math.max(0,screen.mode)].name
                x:21;y:14;size:18;weight:655
            }
            Item {
                visible:screen.mode===0
                anchors.centerIn:parent
                Repeater {
                    model:8
                    Rectangle {
                        required property int index
                        width:screen.metro?68:76;height:width
                        radius:preview.ring?29:screen.metro?2:15
                        color:preview.ring?(index===0?screen.highlight:screen.tile):
                            screen.metro?screen.metroTiles[index]:"transparent"
                        x:(preview.ring?Math.sin(index*Math.PI/4)*104:((index%4)-1.5)*90)-width/2
                        y:(preview.ring?-Math.cos(index*Math.PI/4)*104:Math.floor(index/4)*70-13)-height/2
                        App {anchors.centerIn:parent;name:screen.apps[parent.index];width:45}
                    }
                }
                Rectangle {
                    anchors.centerIn:parent
                    visible:preview.ring
                    width:110;height:110;radius:55;color:screen.tile
                    Word {glyph:"apps";anchors.centerIn:parent;size:40;color:screen.highlight}
                }
            }
            Row {
                visible:screen.mode===1
                y:53;anchors.horizontalCenter:parent.horizontalCenter;spacing:10
                Repeater {
                    model:["calendar_month","headphones","query_stats"]
                    Rectangle {
                        required property string modelData
                        required property int index
                        width:132;height:141
                        radius:19;color:index===1?screen.highlight:Qt.alpha(screen.highlight,.13)
                        Word {
                            y:16;anchors.horizontalCenter:parent.horizontalCenter;glyph:parent.modelData
                            size:29;color:parent.index===1?screen.tile:screen.highlight
                        }
                        Word {
                            anchors.horizontalCenter:parent.horizontalCenter;y:53;size:44;weight:660
                            visible:parent.index===0;text:screen.host.now.getDate().toString()
                        }
                        Rectangle {
                            visible:parent.index===1;anchors.horizontalCenter:parent.horizontalCenter
                            y:56;width:69;height:69;radius:36;color:screen.tile
                            Rectangle {anchors.centerIn:parent;width:28;height:28;radius:14;color:screen.highlight}
                        }
                        Row {
                            y:58;height:58;spacing:5;anchors.horizontalCenter:parent.horizontalCenter;visible:parent.index===2
                            Repeater {
                                model:[25,36,23,45,22,31,56,47]
                                Rectangle {required property int modelData;width:7;height:modelData;anchors.bottom:parent.bottom;radius:3;color:screen.highlight}
                            }
                        }
                    }
                }
            }
            Row {
                visible:screen.mode===2 || screen.mode===3
                y:51;anchors.horizontalCenter:parent.horizontalCenter;spacing:11
                Repeater {
                    model:["#699bdb","#ff748a","#51b7a3"]
                    Rectangle {
                        required property int index
                        required property string modelData
                        width:screen.mode===2?110:157;height:screen.mode===2?139:92;radius:14
                        color:Qt.tint(screen.tile,Qt.alpha(modelData,.26))
                        App {visible:screen.mode===3;name:screen.apps[parent.index];anchors.centerIn:parent;width:53}
                        RoundedArt {
                            visible:screen.mode===2
                            anchors.fill:parent;anchors.margins:4;radius:10;sampleWidth:400
                            source:visible?"paisagem/entardecer.webp":""
                        }
                        Rectangle {
                            visible:screen.mode===2 && parent.index!==1;anchors.fill:parent;radius:parent.radius
                            color:Qt.alpha(parent.modelData,.46)
                        }
                        Rectangle {
                            anchors.fill:parent;radius:parent.radius
                            border.width:parent.index===1?3:0;border.color:screen.highlight;color:"transparent"
                        }
                    }
                }
            }
        }
    }
}
