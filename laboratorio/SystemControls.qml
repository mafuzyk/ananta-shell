pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls as Controls
import "Looks.js" as Looks

// Layouts consume the services owned by QuickControls. Missing hardware
// remains clearly unavailable, including inside the virtual Jay desktop.
Item {
    id: center
    required property var controls
    readonly property var prefs:controls.prefs
    readonly property var tools:controls.tools
    readonly property var theme:controls.theme
    readonly property string skin:prefs.controlsTheme
    readonly property bool kde:skin==="breeze"
    readonly property bool mac:skin==="apple"
    readonly property bool win:skin==="fluent"
    readonly property bool ubuntu:skin==="yaru"
    DesktopSurface {id:chromePalette;theme:center.theme;name:center.skin}
    readonly property color ink:chromePalette.ink
    readonly property color soft:chromePalette.muted
    readonly property color primary:chromePalette.accent
    readonly property color panel:Qt.alpha(chromePalette.bg,mac?.934:.99)
    readonly property color plate:ubuntu?chromePalette.button:chromePalette.cardColor
    readonly property color focusColor:chromePalette.link
    readonly property color tileHover:buttonHover()
    function buttonHover():color {
        return Qt.alpha(ink,chromePalette.dark?.14:.08)
    }
    readonly property int pad:mac?12:win?21:ubuntu?19:14
    component Word:Text {
        font.family:chromePalette.family
        font.pixelSize:center.mac?13:14
        font.weight:center.ubuntu || center.mac?560:480
        color:center.ink
        textFormat:Text.PlainText;elide:Text.ElideRight;maximumLineCount:1
        verticalAlignment:Text.AlignVCenter
    }
    component Glyph:DeskLabel {
        theme:center.theme
        size:20;color:center.ink
    }
    component Control:Controls.AbstractButton {
        id:action
        Keys.onReturnPressed:click()
        Keys.onEnterPressed:click()
        property string glyph:""
        property string label:""
        property bool filled:false
        width:center.ubuntu?38:34;height:width
        hoverEnabled:true;focusPolicy:Qt.StrongFocus
        Accessible.name:label
        Controls.ToolTip.text:label
        Controls.ToolTip.visible:(hovered || visualFocus) && !pressed
        Controls.ToolTip.delay:450
        background:Rectangle {
            radius:center.ubuntu?height/2:chromePalette.metro?2:6
            color:action.hovered?Qt.alpha(center.ink,.15):center.ubuntu || action.filled?center.plate:"transparent"
            border.width:action.visualFocus?2:0;border.color:center.focusColor
        }
        contentItem:Glyph {glyph:action.glyph;size:center.ubuntu?18:20}
    }
    component Shortcut:Control {
        id:quick
        required property string commandId
        readonly property var info:center.tools.host.info(commandId)
        readonly property bool isLock:commandId==="lock"
        objectName:isLock?"quick-lock":commandId==="settings"?"quick-settings":""
        glyph:isLock?center.tools.services.lockGlyph:info?.symbol || "edit"
        label:isLock?center.tools.services.lockLabel:info?.name||I18n.t("Editar barra")
        onClicked:center.tools.action(isLock?center.tools.services.lockAction:commandId,true)
    }
    component ExitControl:Control {
        objectName:center.controls.sessionMenu?"quick-power":"quick-logout"
        visible:center.controls.sessionMenu || center.tools.canLogout
        label:center.controls.sessionMenu?I18n.t("Menu de energia"):I18n.t("Sair da sessão")
        contentItem:Item {
            readonly property int size:center.ubuntu?18:20
            ExitIcon {visible:!center.controls.sessionMenu;ink:center.ink;size:parent.size;anchors.centerIn:parent}
            Text {
                visible:center.controls.sessionMenu;color:center.ink
                anchors.centerIn:parent;font.family:center.theme.symbolFamily;font.pixelSize:parent.size+1
                text:"power_settings_new"
            }
        }
        onClicked:center.tools.action(center.controls.sessionMenu?"power-menu":"logout",true)
    }
    component Toggle:Controls.AbstractButton {
        id:button
        Keys.onReturnPressed:click()
        Keys.onEnterPressed:click()
        required property int number
        readonly property string toggleKey:center.controls.order[number]
        objectName:"quick-"+toggleKey+(["mic","volume"].includes(toggleKey)?"-tile":"")
        readonly property var entry:center.controls.toggles[number]
        readonly property bool on:!!entry?.on
        readonly property bool round:center.mac
        readonly property color tileBg:button.round?(button.hovered?Qt.tint(center.plate,center.tileHover):center.plate):
            button.on?(center.kde?Qt.tint(center.plate,Qt.alpha(center.primary,.24)):center.primary):
            button.hovered?Qt.tint(center.plate,center.tileHover):center.plate
        readonly property color textColor:on && center.kde?Looks.fitAccent(center.ink,tileBg,4.5):
            on && center.ubuntu?Looks.fitAccent(chromePalette.accentText,center.primary,4.5):
            !button.enabled?Looks.fitAccent(center.soft,center.win?center.panel:tileBg,4.5):center.ink
        readonly property color noteColor:Looks.fitAccent(Qt.tint(tileBg,Qt.alpha(textColor,.83)),tileBg,4.5)
        readonly property color glyphColor:button.on && (center.win || center.mac)?Looks.fitAccent(chromePalette.accentText,center.primary,4.5):textColor
        readonly property string stateText:!enabled?I18n.t("Indisponível"):on?I18n.t("Ativado"):I18n.t("Desativado")
        padding:0;hoverEnabled:true;focusPolicy:Qt.StrongFocus
        enabled:!!entry?.ok
        Accessible.name:entry?.title || ""
        Accessible.description:stateText
        Accessible.checked:on;Accessible.checkable:true
        onClicked:center.controls.toggle(number)
        Controls.ToolTip.visible:(hovered || visualFocus) && !pressed;Controls.ToolTip.delay:350
        Controls.ToolTip.text:(entry?.title?entry.title+" · ":"")+stateText
        background:Item {
            Rectangle {
                width:parent.width
                height:center.win?47:parent.height
                radius:center.ubuntu?height/2:center.mac?11:chromePalette.metro?2:center.win?5:4
                color:button.round ? (button.hovered?center.tileHover:"transparent") :
                    button.on ? (center.kde?Qt.alpha(center.primary,.24):center.primary) :
                    button.hovered?Qt.tint(center.plate,center.tileHover):center.plate
                border.width:button.visualFocus?2:(center.win || center.kde)?1:0
                border.color:button.visualFocus?center.focusColor:button.on && center.kde?Qt.alpha(center.primary,.7):Qt.alpha(center.ink,.14)
                Behavior on color { MotionColor { prefs:center.prefs; token:"elementMove"; base:135; curveName:"expressiveFastEffects" } }
            }
        }
        contentItem:Item {
            Rectangle {
                id:icon
                width:button.round?30:26;height:width;radius:width/2
                x:center.win?(parent.width-width)/2:button.round?4:11
                y:center.win?10:(parent.height-height)/2
                color:button.round?(button.on?center.primary:Qt.alpha(center.ink,chromePalette.dark?.16:.10)):"transparent"
                Glyph {
                    anchors.centerIn:parent
                    glyph:button.entry?.glyph||"tune"
                    color:button.glyphColor
                    size:button.round?18:21
                }
            }
            Column {
                x:center.win?3:icon.x+icon.width+(button.round?8:7)
                y:center.win?52:(parent.height-height)/2
                width:center.win?Math.max(0,parent.width-6):parent.width-x-4
                Word {
                    width:parent.width
                    text:button.toggleKey==="palette" && !center.kde ? I18n.t("Cores") : button.entry?.title||""
                    color:button.textColor
                    horizontalAlignment:center.win?Text.AlignHCenter:Text.AlignLeft
                    font.pixelSize:center.win?12:13
                    fontSizeMode:center.win || center.mac?Text.HorizontalFit:Text.FixedSize
                    minimumPixelSize:10
                }
                Word {
                    visible:!center.win && (center.kde || !button.enabled)
                    width:parent.width;text:button.stateText
                    color:button.noteColor;font.pixelSize:11
                    font.weight:410
                }
            }
        }
    }
    component Volume:Item {
        id:level
        property bool mic:false
        visible:!mic || center.controls.showInput
        readonly property var node:mic?center.controls.mic:center.controls.sink
        readonly property var sound:node?.audio
        readonly property bool live:!!sound
        readonly property string title:mic?I18n.t("Microfone"):I18n.t("Som")
        readonly property string percent:live?Math.round((sound.volume||0)*100)+"%":I18n.t("Indisponível")
        height:center.mac?65:center.kde?66:45
        Rectangle {visible:center.mac;radius:12;anchors.fill:parent;color:center.plate;border.width:1;border.color:chromePalette.border}
        Word {
            visible:center.mac || center.kde
            x:center.mac?13:3;y:center.mac?8:0
            width:parent.width-24
            text:level.title+(level.live && center.kde?"  ·  "+(level.node?.description||I18n.t("Padrão")):"")
            font.weight:610
        }
        Row {
            x:center.mac?7:0;y:center.mac?25:center.kde?19:3
            width:parent.width-x*2;height:36;spacing:6
            Control {
                id:mute
                anchors.verticalCenter:parent.verticalCenter
                width:32;height:32;enabled:level.live;opacity:enabled?1:.6
                label:level.title+" · "+level.percent
                glyph:level.mic ? level.sound?.muted?"mic_off":"mic":level.sound?.muted?"volume_off":"volume_up"
                onClicked:center.tools.services.toggleMute(level.mic)
            }
            Controls.Slider {
                id:slider
                objectName:level.mic?"quick-mic":"quick-output"
                width:Math.max(30,parent.width-mute.width-amount.width-14);height:36
                enabled:level.live;from:0;to:level.mic?1:(center.tools.services.maxVolume || 1);stepSize:.01
                value:Math.min(to,level.sound?.volume||0)
                Accessible.name:level.title
                Accessible.description:level.percent
                onMoved:center.tools.services.setVolume(level.mic,value)
                background:Rectangle {
                    x:slider.leftPadding;width:slider.availableWidth
                    anchors.verticalCenter:parent.verticalCenter
                    height:center.mac?18:center.ubuntu?7:4
                    radius:height/2
                    color:Qt.alpha(center.ink,.21)
                    Rectangle {height:parent.height;width:slider.visualPosition*parent.width;radius:parent.radius;color:center.mac && chromePalette.dark?"white":center.primary}
                }
                handle:Rectangle {
                    visible:slider.enabled
                    x:slider.leftPadding+slider.visualPosition*(slider.availableWidth-width)
                    anchors.verticalCenter:parent.verticalCenter
                    width:18;height:width;radius:9;color:"white"
                    border.width:slider.visualFocus?2:1;border.color:slider.visualFocus?center.focusColor:"#64474648"
                    Rectangle {anchors.centerIn:parent;visible:center.win;width:10;height:10;radius:6;color:center.primary}
                }
            }
            Word {
                id:amount;width:level.live?40:Math.max(77,Math.ceil(implicitWidth));height:parent.height
                horizontalAlignment:Text.AlignRight
                text:level.percent;font.pixelSize:12;color:center.soft
            }
        }
    }
    readonly property int micOffset:controls.showInput?0:mac?75:kde?68:win?51:45
    readonly property int offset:(controls.showLinks?45:0)-micOffset
    Rectangle {
        id:box
        width:center.mac?354:center.ubuntu?395:center.kde?406:364
        height:(center.mac?455:center.ubuntu?441:center.kde?505:419)+center.offset
        objectName:"quick-card"
        scale:center.controls.openingScale * Math.min(1.35,Math.max(1,center.height/1536),
            center.controls.availableWidth/width,center.controls.availableHeight/height)
        transformOrigin:center.tools.originFor(x, y, width * scale, height * scale, Item.TopLeft)
        x:center.controls.panelX(width*scale)
        y:center.controls.panelY(height*scale)
        transform: Translate {
            x: center.tools.triggerOffsetFor(box.x, box.y, box.width * box.scale, box.height * box.scale, 14).x * center.tools.retreat
            y: center.tools.triggerOffsetFor(box.x, box.y, box.width * box.scale, box.height * box.scale, 14).y * center.tools.retreat
        }
        radius:center.ubuntu?28:center.mac?19:chromePalette.metro?4:center.win?9:8
        color:center.panel
        border.width:1;border.color:chromePalette.metro?Qt.alpha(center.primary,.36):chromePalette.border
        MouseArea {anchors.fill:parent}
        Loader {
            anchors.fill:parent
            sourceComponent:center.mac?apple:center.ubuntu?gnome:center.win?fluent:plasma
        }
        DeviceLinks {
            visible:center.controls.showLinks
            x:center.pad;width:parent.width-2*x
            y:utilities.y-45;controls:center.controls
        }
        UtilityStrip {
            controls:center.controls
            id:utilities
            x:center.pad; width:parent.width-2*x
            y:(center.win?298:center.ubuntu?371:center.mac?329:390)+center.offset
            tools:center.tools
        }
    }
    Component {
        id:gnome
        Item {
            Row {
                x:21;y:18;spacing:9
                Shortcut {commandId:"dashboard"}
                Shortcut {commandId:"wallpaper"}
            }
            Row {
                anchors.right:parent.right;anchors.rightMargin:20;y:18;spacing:8
                Shortcut {commandId:"settings"}
                ExitControl {}
                Shortcut {commandId:"lock"}
                Control {objectName:"quick-close";label:I18n.t("Fechar");glyph:"close";onClicked:center.tools.dismiss()}
            }
            Volume {x:20;y:66;width:parent.width-40}
            Volume {x:20;y:111;width:parent.width-40;mic:true}
            Grid {
                x:19;y:169-center.micOffset;columns:2;spacing:10
                Repeater {
                    model:6
                    Toggle {required property int index;number:index;width:173;height:56}
                }
            }
        }
    }
    Component {
        id:fluent
        Item {
            Grid {
                x:21;y:24;columns:3;columnSpacing:11;rowSpacing:11
                Repeater {
                    model:6
                    Toggle {required property int index;number:index;width:100;height:71}
                }
            }
            Volume {x:21;y:189;width:parent.width-42;mic:true}
            Volume {x:21;y:240-center.micOffset;width:parent.width-42}
            Rectangle {
                y:364+center.offset;width:parent.width;height:55
                bottomLeftRadius:chromePalette.metro?4:9;bottomRightRadius:chromePalette.metro?4:9
                color:Qt.alpha(center.ink,.052)
                Rectangle {height:1;width:parent.width;color:Qt.alpha(center.ink,.08)}
                Word {x:22;width:Math.max(0,fluentActions.x-30);anchors.verticalCenter:parent.verticalCenter;text:center.tools.host.user }
                Row {
                    id:fluentActions
                    anchors.right:parent.right;anchors.rightMargin:14;anchors.verticalCenter:parent.verticalCenter
                    spacing:6
                    Shortcut {commandId:"dashboard"}
                    Shortcut {commandId:"wallpaper"}
                    ExitControl {}
                    Shortcut {commandId:"lock"}
                    Shortcut {commandId:"settings"}
                }
            }
        }
    }
    Component {
        id:plasma
        Item {
            Word {x:17;y:13;width:Math.max(0,plasmaActions.x-24);text:I18n.t("Controles rápidos");font.pixelSize:18;font.weight:620}
            Row {
                id:plasmaActions
                anchors.right:parent.right;anchors.rightMargin:10;y:8;spacing:4
                ExitControl {}
                Shortcut {commandId:"settings"}
                Control {objectName:"quick-close";label:I18n.t("Fechar");glyph:"close";onClicked:center.tools.dismiss()}
            }
            Rectangle {
                x:1;y:49;width:parent.width-2;height:334-center.micOffset
                border.width:1;border.color:chromePalette.border;color:center.plate
                Grid {
                    x:15;y:14;columns:2;spacing:7
                    Repeater {
                        model:6
                        Toggle {required property int index;number:index;width:183;height:50}
                    }
                }
                Volume {x:15;y:190;width:parent.width-30}
                Volume {x:15;y:258;width:parent.width-30;mic:true}
            }
            Row {
                x:13;y:455+center.offset;spacing:9
                Repeater {
                    model:["dashboard","wallpaper","menu","notices","keys","system","lock","bar-editor","search"]
                    Shortcut {required property string modelData;commandId:modelData}
                }
            }
        }
    }
    Component {
        id:apple
        Item {
            Rectangle {
                x:12;y:12;width:170;height:149;radius:13;color:center.plate;border.width:1;border.color:chromePalette.border
                Column {
                    x:6;y:6;spacing:2
                    Repeater {
                        model:3
                        Toggle {required property int index;number:index;width:158;height:44}
                    }
                }
            }
            Rectangle {
                x:193;y:12;width:149;height:149;radius:13;color:center.plate;border.width:1;border.color:chromePalette.border
                Column {
                    x:6;y:6;spacing:2
                    Repeater {
                        model:3
                        Toggle {required property int index;number:index+3;width:137;height:44}
                    }
                }
            }
            Volume {x:12;y:172;width:330}
            Volume {x:12;y:247;width:330;mic:true}
            Rectangle {
                x:12;y:390+center.offset;width:330;height:53;radius:13;color:center.plate
                border.width:1;border.color:chromePalette.border
                Row {
                    anchors.centerIn:parent;spacing:(center.controls.sessionMenu || center.tools.canLogout)?6:12
                    ExitControl {}
                    Repeater {
                        model:["dashboard","now","wallpaper","keys","lock","settings","search"]
                        Shortcut {required property string modelData;commandId:modelData}
                    }
                }
            }
        }
    }
}
