pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Controls as Controls
import Quickshell
import Quickshell.Networking
import Quickshell.Bluetooth
import "Looks.js" as Looks

Item {
    id: quick
    readonly property bool sessionMenu:!!tools.powerMenu?.desktop && setup.quickPowerMenu!==false
    required property var tools
    readonly property var theme:tools.theme
    readonly property var prefs:tools.prefs
    readonly property var sink:tools.services.sink
    readonly property var mic:tools.services.mic
    readonly property bool allowed: !!tools.services.canChange
    readonly property var device:allowed?Bluetooth.defaultAdapter:null
    readonly property var wifi:allowed?Networking.devices.values.find(d=>d.type===DeviceType.Wifi):null
    readonly property bool wireless:!!wifi && Networking.wifiHardwareEnabled
    readonly property color panelBg: material ? Qt.alpha(Looks.popupSurface(theme), 1) : surface.panelColor
    readonly property bool darkSurface: Looks.luminance(panelBg) < 0.5
    readonly property color ink: material ? Looks.fitAccent(theme.ink, panelBg, 7) : surface.ink
    readonly property color faint: material ? Looks.fitAccent(Qt.tint(panelBg, theme.faint), panelBg, 5.0) : surface.muted
    readonly property color accent: material ? Looks.fitAccent(theme.accent, panelBg, 4.5) : surface.accent
    readonly property color accentFill: material ? theme.accent : surface.accent
    readonly property color accentInk: Looks.fitAccent(material ? theme.accentText : surface.accentText, accentFill, 4.5)
    readonly property color focusRing: material ? Looks.fitAccent(theme.accent, panelBg, 4.5) : surface.link
    readonly property color inactive: Qt.alpha(ink, .095)
    readonly property color inactiveBg: Qt.tint(panelBg, inactive)
    readonly property color inactiveFg: material ? Looks.fitAccent(theme.ink, inactiveBg, 7) : surface.ink
    readonly property color chipBg: material ? Qt.tint(panelBg, Qt.alpha(theme.chip, 1)) : surface.chip
    readonly property color chipFg: material ? Looks.fitAccent(theme.ink, chipBg, 4.5) : surface.ink
    // Position both the home card and its details inside the usable area on this output.
    readonly property bool centered: prefs.controlPlace === "center"
    readonly property bool fromLeft: prefs.controlPlace === "left" ||
        (prefs.controlPlace === "auto" && prefs.barEdge === "left")
    function gap(side: string): real {
        const horizontal = side === "left" || side === "right"
        const pad = material ? (side === prefs.barEdge ? (horizontal ? 10 : 6) : (horizontal ? 14 : 12))
                             : (prefs.controlsTheme === "yaru" ? 7 : 9)
        return prefs.panelInset(side) + pad
    }
    readonly property real padLeft: gap("left")
    readonly property real padTop: gap("top")
    readonly property real availableWidth: Math.max(1, width - padLeft - gap("right"))
    readonly property real availableHeight: Math.max(1, height - padTop - gap("bottom"))
    function panelX(w: real): real {
        return padLeft + (availableWidth - w) * (centered ? .5 : fromLeft ? 0 : 1)
    }
    function panelY(h: real): real {
        return padTop + (availableHeight - h) * (centered ? .5 : prefs.barEdge === "bottom" ? 1 : 0)
    }
    // Both skins and the detail card grow from the same anchor, inside the frame.
    readonly property real openingScale: 1 - .048 * tools.retreat
    readonly property bool material:prefs.controlsTheme==="material"
    readonly property var setup:prefs.setup || ({})
    readonly property string detail:tools.controlDetail || ""
    readonly property bool showInput:setup.showInput!==false
    readonly property bool showLinks:setup.showDetailLinks!==false
    readonly property int extraHeight:(showLinks?46:0) - (showInput?0:59)
    property var sender:null
    function canFocus(item:var):bool {
        return !!item && item.visible && item.enabled && item.width>0 && item.height>0 && item.activeFocusOnTab===true
    }
    function findFocus(item:var,targetName:string,allowAny:bool):var {
        if (!item || !item.visible) return null
        const objName=item.objectName || ""
        if (canFocus(item)) {
            if (targetName && objName===targetName) return item
            if (allowAny && !["quick-power","quick-logout","quick-lock"].includes(objName)) return item
        }
        const kids=item.children || []
        for (let i=0;i<kids.length;++i) {
            const hit=findFocus(kids[i],targetName,allowAny)
            if (hit) return hit
        }
        return null
    }
    function homeTarget():var {
        if (canFocus(sender)) return sender
        const rootItem=material?card:systemLoader.item
        return findFocus(rootItem,"quick-close",false)
            || findFocus(rootItem,"quick-settings",false)
            || findFocus(rootItem,"",true)
    }
    function details(kind:string,button:var):void {
        sender=button
        if (kind==="timer") tools.clockTab=0
        tools.controlDetail=kind
    }
    function focusDetail():void {
        if (!detailLoader.activeFocus) detailLoader.item?.enter()
    }
    function home():void {
        tools.controlDetail=""
        const target=homeTarget()
        sender=null
        if (target) target.forceActiveFocus(Qt.TabFocusReason)
        else quick.forceActiveFocus()
    }
    readonly property var nightDevice:tools.devices?.find(d=>d.name===tools.output?.name)
    readonly property var actions: ({
        night:{title:I18n.t("Luz noturna"),glyph:"nightlight",ok:!!nightDevice?.canAdjust && allowed,on:!!nightDevice?.lit},
        wifi:{title:"Wi-Fi",glyph:"wifi",ok:wireless,on:wireless && Networking.wifiEnabled},
        bluetooth:{title:"Bluetooth",glyph:"bluetooth",ok:!!device,on:!!device?.enabled},
        widgets:{title:"Widgets",glyph:"widgets",ok:true,on:prefs.widgetsVisible},
        palette:{title:I18n.t("Cores dinâmicas"),glyph:"palette",ok:true,on:prefs.dynamicColors},
        motion:{title:I18n.t("Movimento"),glyph:"animation",ok:true,on:prefs.motion},
        clock:{title:I18n.t("24 horas"),glyph:"schedule",ok:true,on:prefs.use24Hour},
        dnd:{title:I18n.t("Não perturbe"),glyph:"notifications_off",ok:true,on:!!prefs.doNotDisturb},
        mic:{title:I18n.t("Microfone"),glyph:mic?.audio?.muted?"mic_off":"mic",ok:!!mic?.audio,on:!!mic?.audio && !mic.audio.muted},
        volume:{title:I18n.t("Volume"),glyph:sink?.audio?.muted?"volume_off":"volume_up",ok:!!sink?.audio,on:!!sink?.audio && !sink.audio.muted},
        dark:{title:I18n.t("Tema escuro"),glyph:"dark_mode",ok:true,on:prefs.darkFor(prefs.controlsTheme)},
        dock:{title:"Dock",glyph:"dock_to_bottom",ok:true,on:prefs.dockMode!=="off"},
        caffeine:{title:I18n.t("Manter ativo"),glyph:"lightbulb",ok:allowed,on:!!tools.services.keepAwake}
    })
    readonly property var order:setup.controlTiles || ["wifi","bluetooth","widgets","palette","motion","clock"]
    readonly property var toggles:order.map(key=>actions[key])
    function toggle(index:int):void {
        if(!toggles[index]?.ok || tools.host.guard.locked || tools.host.guard.secure) return
        const key=order[index]
        if(key==="wifi" && allowed) Networking.wifiEnabled=!Networking.wifiEnabled
        else if(key==="bluetooth" && allowed) device.enabled=!device.enabled
        else if(key==="night" && allowed) nightDevice?.toggleNight()
        else if(key==="widgets") tools.action("widgets",true)
        else if(key==="palette") prefs.setOption("dynamicColors", !prefs.dynamicColors)
        else if(key==="motion") prefs.setOption("reduceMotion", !prefs.reduceMotion)
        else if(key==="clock") prefs.setOption("use24Hour", !prefs.use24Hour)
        else if(key==="dnd") prefs.setOption("doNotDisturb", !prefs.doNotDisturb)
        else if(key==="mic" || key==="volume") tools.services.toggleMute(key==="mic")
        else if(key==="dark") prefs.setOption("settingsTone",toggles[index].on?"light":"dark")
        else if(key==="dock") prefs.setOption("dockMode",prefs.dockMode==="off"?"fixed":"off")
        else if(key==="caffeine") tools.services.toggleInhibit()
    }
    component Label:Text {
        font.family:quick.theme.family
        font.pixelSize:15; font.variableAxes:({"wght":550})
        color:quick.ink;verticalAlignment:Text.AlignVCenter
        textFormat:Text.PlainText;maximumLineCount:1;elide:Text.ElideRight
    }
    component Icon:Text {
        font.family:quick.theme.symbolFamily;font.features:({"liga":1})
        color:quick.accent;font.pixelSize:23
        horizontalAlignment:Text.AlignHCenter;verticalAlignment:Text.AlignVCenter
        Accessible.ignored:true
    }
    component Btn:Controls.AbstractButton {
        id:b
        required property string symbol
        property bool selected:false
        property string title:text
        implicitWidth:43;implicitHeight:43
        hoverEnabled:true; focusPolicy:Qt.StrongFocus
        Keys.onReturnPressed:click()
        Keys.onEnterPressed:click()
        Accessible.name:title
        opacity:enabled?1:.56
        HoverHandler { id:btnPointer }
        onPressed:{
            const p=btnPointer.point.position
            ripple.press(btnPointer.hovered?p.x:b.width/2,btnPointer.hovered?p.y:b.height/2)
        }
        onReleased:ripple.release()
        onCanceled:ripple.release()
        background:Rectangle {
            radius:height/2;color:b.selected?quick.accentFill:b.hovered?quick.chipBg:quick.inactive
            border.width:b.visualFocus?2:0;border.color:b.selected?quick.accentInk:quick.focusRing
            Behavior on color { MotionColor { prefs:quick.prefs; token:"elementMove"; base:150; curveName:"expressiveFastEffects" } }
            Ripple {
                id:ripple
                anchors.fill:parent
                prefs:quick.prefs
                color:b.selected?Qt.alpha(quick.accentInk,.30):Qt.alpha(quick.ink,.16)
            }
        }
        contentItem:Icon { text:b.symbol;color:b.selected?quick.accentInk:b.hovered?quick.chipFg:quick.inactiveFg }
        Controls.ToolTip.visible:(hovered || visualFocus) && !pressed;Controls.ToolTip.text:title;Controls.ToolTip.delay:540
    }
    component Tile:Controls.AbstractButton {
        id:tile
        required property string symbol
        required property string note
        required property bool active
        implicitWidth:191;implicitHeight:84
        hoverEnabled:true; focusPolicy:Qt.StrongFocus
        Keys.onReturnPressed:click()
        Keys.onEnterPressed:click()
        Accessible.name:text; Accessible.description:note
        Accessible.checkable:true;Accessible.checked:active
        readonly property color baseFill:active?quick.accentFill:quick.inactiveBg
        readonly property color hoverTint:Qt.alpha(Looks.luminance(baseFill)<.5?"#ffffff":"#000000",.075)
        readonly property color bgColor:hovered?Qt.tint(baseFill,hoverTint):baseFill
        readonly property color fg:active?Looks.fitAccent(quick.accentInk,bgColor,4.5):Looks.fitAccent(quick.theme.ink,bgColor,7)
        readonly property color noteFg:Looks.fitAccent(Qt.tint(bgColor,Qt.alpha(fg,.82)),bgColor,4.5)
        HoverHandler { id:tilePointer }
        onPressed:{
            const p=tilePointer.point.position
            ripple.press(tilePointer.hovered?p.x:tile.width/2,tilePointer.hovered?p.y:tile.height/2)
        }
        onReleased:ripple.release()
        onCanceled:ripple.release()
        background:Rectangle {
            radius:Math.min(23,quick.theme.curve)
            border.width:tile.visualFocus?2:0;border.color:tile.active?tile.fg:quick.focusRing
            color:tile.bgColor
            Behavior on color { MotionColor { prefs:quick.prefs; token:"elementMove"; base:150; curveName:"expressiveFastEffects" } }
            Ripple {
                id:ripple
                anchors.fill:parent
                prefs:quick.prefs
                color:tile.active?Qt.alpha(quick.accentInk,.28):Qt.alpha(quick.ink,.15)
            }
        }
        contentItem:Item {
            Icon {x:16;anchors.verticalCenter:parent.verticalCenter;font.pixelSize:26;color:tile.fg;text:tile.symbol}
            Column {
                x:49;anchors.verticalCenter:parent.verticalCenter;spacing:3
                Label {id:tileTitle;text:tile.text;width:Math.max(0,tile.width-60);color:tile.fg;font.pixelSize:15;font.variableAxes:({"wght":650})}
                Label {id:tileNote;text:tile.note;width:Math.max(0,tile.width-60);color:tile.noteFg;font.pixelSize:13}
            }
        }
        Controls.ToolTip.visible:(hovered || visualFocus) && (tileTitle.truncated || tileNote.truncated)
        Controls.ToolTip.delay:500
        Controls.ToolTip.text:tile.text + " · " + tile.note
    }
    component Level: Item {
        id:level
        required property var node
        required property string symbol
        required property string label
        readonly property var audio:node?.audio
        width:390;height:58
        Btn {
            title:level.label
            symbol:level.audio?.muted?"volume_off":level.symbol
            anchors.verticalCenter:parent.verticalCenter
            enabled:!!level.audio
            selected:enabled && !level.audio.muted
            onClicked:quick.tools.services.toggleMute(level.symbol!=="volume_up")
        }
        Controls.Slider {
            id:drag
            objectName:level.symbol==="volume_up"?"quick-output":"quick-mic"
            x:52; width:enabled?275:226; height:parent.height
            enabled:!!level.audio
            from:0;to:level.symbol==="volume_up"?(quick.tools.services.maxVolume || 1):1;stepSize:.01;value:Math.min(to,level.audio?.volume || 0)
            Accessible.name:level.label
            Accessible.description:enabled?"":I18n.t("Indisponível")
            onMoved:quick.tools.services.setVolume(level.symbol!=="volume_up",value)
            background:Rectangle {
                x:drag.leftPadding;anchors.verticalCenter:parent.verticalCenter;width:drag.availableWidth
                height:18;radius:9;color:quick.darkSurface?quick.theme.chip:Qt.alpha(quick.ink,.14)
                Rectangle {height:parent.height;width:drag.visualPosition*parent.width;radius:9;color:quick.accentFill}
            }
            handle:Rectangle {
                visible:drag.enabled
                x:drag.leftPadding+drag.visualPosition*(drag.availableWidth-width);anchors.verticalCenter:parent.verticalCenter
                height:35;width:10;radius:5;color:quick.accentFill;border.width:drag.visualFocus?3:2;border.color:drag.visualFocus?quick.accentInk:quick.panelBg
            }
        }
        Label {
            anchors.right:parent.right;anchors.verticalCenter:parent.verticalCenter
            text:level.audio?Math.round(100*level.audio.volume)+"%":I18n.t("Indisponível")
            font.pixelSize:level.audio?15:13
            color:level.audio?quick.ink:quick.faint
        }
    }
    MouseArea { anchors.fill:parent;onClicked:quick.tools.dismiss() }
    Loader {
        id:systemLoader
        anchors.fill:parent;active:!quick.material;visible:!quick.detail
        sourceComponent:Component { SystemControls { controls:quick } }
    }
    Rectangle {
        id:card
        visible:quick.material && !quick.detail
        width:431;height:548+quick.extraHeight;radius:Math.min(31,quick.theme.curve);color:quick.panelBg
        objectName:"quick-card"
        scale:quick.openingScale * Math.min(1,quick.availableWidth/width,quick.availableHeight/height)
        transformOrigin:quick.tools.originFor(x, y, width * scale, height * scale, Item.TopLeft)
        x:quick.panelX(width*scale)
        y:quick.panelY(height*scale)
        transform: Translate {
            x: quick.tools.triggerOffsetFor(card.x, card.y, card.width * card.scale, card.height * card.scale, 14).x * quick.tools.retreat
            y: quick.tools.triggerOffsetFor(card.x, card.y, card.width * card.scale, card.height * card.scale, 14).y * quick.tools.retreat
        }
        border.width:1;border.color:Qt.alpha(quick.accent,.32)
        MouseArea { anchors.fill:parent }
        Label {x:23;y:23;width:quick.sessionMenu || quick.tools.canLogout?175:232;text:I18n.t("Controles rápidos");font.pixelSize:quick.sessionMenu || quick.tools.canLogout?19:22;minimumPixelSize:15;fontSizeMode:Text.HorizontalFit;font.variableAxes:({"wght":650})}
        Btn {
            objectName:"quick-power"
            x:211;y:15;visible:quick.sessionMenu
            symbol:"power_settings_new";title:I18n.t("Menu de energia")
            onClicked:quick.tools.action("power-menu",true)
        }
        Btn {
            objectName:"quick-logout"
            x:211;y:15;visible:quick.tools.canLogout && !quick.sessionMenu;symbol:""
            title:I18n.t("Sair da sessão")
            contentItem:ExitIcon {ink:quick.ink}
            onClicked:quick.tools.action("logout",true)
        }
        Btn {
            objectName:"quick-lock"
            x:262; y:15
            symbol:quick.tools.services.lockGlyph
            title:quick.tools.services.lockLabel
            onClicked:quick.tools.action(quick.tools.services.lockAction,true)
        }
        Btn { objectName:"quick-settings";x:315;y:15;symbol:"settings";title:I18n.t("Ajustes");onClicked:quick.tools.action("settings",true) }
        Btn { objectName:"quick-close";x:367;y:15;symbol:"close";title:I18n.t("Fechar");onClicked:quick.tools.dismiss() }
        Grid {
            x:20;y:74;spacing:8;columns:2
            Repeater {
                model:4
                Tile {
                    required property int index
                    readonly property var entry:quick.toggles[index]
                    readonly property string key:quick.order[index]
                    objectName:"quick-"+key+(["volume","mic"].includes(key)?"-tile":"")
                    symbol:entry.glyph;text:entry.title;active:entry.on;enabled:entry.ok
                    note:!enabled?I18n.t("Indisponível"):key==="widgets"?(active?I18n.t("Visíveis"):I18n.t("Ocultos")):
                        key==="palette"?(active?I18n.t("Em toda a interface"):quick.tools.host.follow?I18n.t("Pelo fundo"):I18n.t("Cores fixas")):
                        active?I18n.t("Ligado"):I18n.t("Desligado")
                    onClicked:quick.toggle(index)
                }
            }
        }
        Level {x:20;y:258;node:quick.sink;symbol:"volume_up";label:I18n.t("Áudio")}
        Level {visible:quick.showInput;x:20;y:317;node:quick.mic;symbol:"graphic_eq";label:I18n.t("Microfone")}
        Label {
            x:22;y:quick.showInput?383:324;width:383;color:quick.faint;font.pixelSize:13
            text:quick.sink?.description || I18n.t("Nenhuma saída de áudio conectada")
        }
        DeviceLinks { x:20;y:quick.showInput?410:351;width:390;controls:quick;visible:quick.showLinks }
        UtilityStrip { controls:quick; x:20; y:412+quick.extraHeight; width:390; tools:quick.tools }
        Row {
            x:20;y:485+quick.extraHeight;spacing:14
            Repeater {
                model:["dashboard","wallpaper","menu","notices","keys","system","bar-editor"]
                Btn {
                    required property string modelData
                    readonly property var info:quick.tools.host.info(modelData)
                    symbol:info?.symbol || "edit"
                    title:info?.name || I18n.t("Editar barra")
                    onClicked:quick.tools.action(modelData,true)
                }
            }
        }
    }
    DesktopSurface {id:surface;theme:quick.theme;name:quick.prefs.controlsTheme}
    Rectangle {
        id:detailCard
        objectName:"quick-detail"
        // Keep the outgoing pane alive for the fade, without keeping keyboard focus.
        property string displayedDetail: ""
        Binding on displayedDetail {
            when: !!quick.detail
            value: quick.detail
            restoreMode: Binding.RestoreNone
        }
        enabled: !!quick.detail
        visible: enabled || opacity > 0
        opacity: quick.detail ? 1 : 0
        property real shift: quick.detail || !quick.prefs.motion ? 0 : -10
        Behavior on opacity {
            enabled: quick.prefs.motion
            MotionNumber { prefs: quick.prefs; token:"elementMove"; base:160; curveName:"expressiveFastEffects" }
        }
        Behavior on shift {
            enabled: quick.prefs.motion
            MotionNumber { prefs: quick.prefs; token:"elementMove"; base:160; curveName:"expressiveFastEffects" }
        }
        width:448;height:582
        scale:quick.openingScale * Math.min(1,quick.availableWidth/width,quick.availableHeight/height)
        transformOrigin:quick.tools.originFor(x, y, width * scale, height * scale, Item.TopLeft)
        x:quick.panelX(width*scale)
        y:quick.panelY(height*scale)
        transform: Translate {
            x: detailCard.shift + quick.tools.triggerOffsetFor(detailCard.x, detailCard.y, detailCard.width * detailCard.scale, detailCard.height * detailCard.scale, 14).x * quick.tools.retreat
            y: quick.tools.triggerOffsetFor(detailCard.x, detailCard.y, detailCard.width * detailCard.scale, detailCard.height * detailCard.scale, 14).y * quick.tools.retreat
        }
        color:surface.material?quick.panelBg:surface.panelColor;radius:surface.material?Math.min(31,quick.theme.curve):surface.curve
        border.width:1;border.color:surface.metro?Qt.alpha(surface.link,.38):Qt.alpha(surface.material?quick.ink:surface.ui.ink,.17)
        MouseArea {anchors.fill:parent}
        Loader {
            id:detailLoader
            anchors.fill:parent
            active:detailCard.visible && !!kind
            readonly property string kind: detailCard.displayedDetail
            sourceComponent:kind==="audio"?audio:kind==="privacy"?privacyPane:kind==="timer"?timerPane:kind==="wellbeing"?wellbeingPane:kind==="energy"?energy:kind==="updates"?updatesPane:connections
            onLoaded: if (quick.detail) item.enter()
            Component { id:updatesPane; UpdatesPanel {tools:quick.tools;onBack:quick.home()} }
            Component { id:privacyPane; PrivacyPanel {tools:quick.tools;onBack:quick.home()} }
            Component { id:timerPane; TimePanel {tools:quick.tools;tab:quick.tools.clockTab;onBack:quick.home()} }
            Component { id:wellbeingPane; WellbeingPanel {tools:quick.tools;onBack:quick.home()} }
            Component { id:energy; EnergyPanel {tools:quick.tools;onBack:quick.home()} }
            Component { id:audio; AudioMixer {tools:quick.tools;onBack:quick.home()} }
            Component { id:connections;ConnectionPicker {tools:quick.tools;kind:detailLoader.kind;onBack:quick.home()} }
        }
    }
}
