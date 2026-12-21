pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Controls as Controls
import Quickshell
import Quickshell.WindowManager
import "Looks.js" as Looks
import "TrayOrder.js" as TrayOrder

// As mesmas zonas fluem no eixo da borda. Só muda a geometria dos itens.
Item {
    id: bar
    required property var theme
    required property var host
    property var output: host.output
    property bool trayMenuOpen: false
    readonly property var prefs: host.profile
    readonly property var setup:prefs.setup || ({})
    readonly property var extraKeys:["updates","trail","power-menu","custom-1","custom-2","custom-3","custom-4","custom-5","custom-6","key-layout","key-locks","notepad","wellbeing","eyedropper","timer","record-screen","privacy","night","energy","tray","separator","text","ram","cpu","temperature","storage","audio","microphone","wifi","bluetooth","caffeine","dnd","themeMode","tuning"]
    readonly property int outline:prefs.barBorder?(setup.barOutline??1):0
    readonly property int padding:setup.barPadding>=0?setup.barPadding:7
    function custom(key:string):bool { return extraKeys.includes(key) }
    // The workspace launcher's input replaces the entire top strip.
    opacity:prefs.launcherMode==="spaces" && tools.presented==="menu" &&
        output?.name===tools.output?.name ? 0 : prefs.edgeOpacity
    readonly property var tools: host.tools
    readonly property bool vertical: prefs.vertical
    readonly property bool islands: prefs.barStyle==="islands"
    readonly property bool free:prefs.barStyle==="clear"
    readonly property bool nativeVertical:vertical && prefs.barTheme!=="material"
    readonly property var skinColors:prefs.barColors
    readonly property bool light:!nativeVertical && prefs.frameTone==="paper" && !free
    // A light wallpaper palette can still be paired with a dark bar.
    // A concave group can take its color from the frame, even in a native skin.
    function onPlate(value:color, minimum:real):color {
        return (nativeVertical && !concave) || free ? value : Looks.fitAccent(value, plate, minimum)
    }
    readonly property color accent:setup.activeColor || onPlate(nativeVertical ? (prefs.dynamicColors?theme.dynamicAccent(!skinColors.dark):
        free?"#ffffff":skinColors.accent) : light?theme.colors.surface:theme.accent,4.5)
    readonly property color accentText:setup.activeColor || nativeVertical?Looks.foregroundFor(accent):Looks.fitAccent(theme.accentText,accent)
    readonly property color ink:setup.fgColor || onPlate(nativeVertical?skinColors.ink:light?theme.colors.surface:theme.ink,7)
    readonly property color secondary:nativeVertical?Qt.alpha(ink,.67):onPlate(light?theme.accentText:theme.secondary,4.5)
    readonly property color tertiary:onPlate(theme.tertiary,4.5)
    readonly property bool joined:prefs.barStyle==="inset"
    readonly property bool concave:prefs.barStyle==="concave"
    readonly property bool flush: prefs.barStyle==="flush"
    readonly property int frame: prefs.frameDepth?.(output) || 0
    readonly property real length: Math.max(1, (vertical ? height : width) - 2 * frame)
    readonly property bool nativeActions: !!host.compositor?.canUseJay
    readonly property bool canSwitchWindow: nativeActions || (!!host.compositor?.canFocusWindow &&
        host.compositor.windowIds.length>0 && !host.compositor.windowPending && !host.compositor.workspacePending &&
        !host.guard.locked && !host.guard.secure && !tools.recording && tools.page!=="lock-preview")
    readonly property var currentWindow: host.compositor?.snapshot.windows.find(w=>w.active) || null
    function showTip(item: Item, label: string, ms: int): void { barTip.show(item, label, ms) }
    function hideTip(item: Item): void { barTip.hide(item) }
    ShellTip {
        id: barTip
        edge: bar.prefs.barEdge
        theme: bar.theme
        host: bar.host
    }
    readonly property var workspaces: {
        // Activation still uses the existing Jay handles. An offline preview
        // must not read windows or offer targets from its parent desktop.
        const list=nativeActions ? WindowManager.windowsets.filter(w => {
            if (!w || !w.shouldDisplay || !w.projection) return false
            const screens = w.projection.screens
            return !screens?.length || screens.some(s=>s.name===output?.name)
        }) : (host.compositor?.snapshot.spaces || []).filter(w=>w.kind!=="special" && w.outputIds.includes(output?.name))
        list.sort((a,b)=>a.name.localeCompare(b.name,undefined,{numeric:true}))
        return prefs.workspaceOrder==="reverse" ? list.reverse() : list
    }
    readonly property bool hasSpaces: workspaces.length > 0
    function workspace(key:string):var {
        return workspaces.find(w => w.id === key) || {name:"",active:false,urgent:false}
    }
    readonly property bool workspaceControl: !nativeActions && !!host.compositor?.canSwitchWorkspace &&
        !host.guard.locked && !host.guard.secure && !tools.recording && tools.page!=="lock-preview"
    readonly property var selectableSpaces: workspaceControl ?
        workspaces.filter(w=>host.compositor.workspaceIds.includes(w.id)) : []
    readonly property bool canStep: nativeActions || selectableSpaces.length>1
    function canSelect(key:string):bool {
        return nativeActions || (workspaceControl && selectableSpaces.some(s=>s.id===key))
    }
    function activateSpace(key:string):void {
        if (workspaceControl && !host.compositor.workspacePending && canSelect(key)) {
            host.compositor.switchWorkspace(key,host.compositor.generation)
            return
        }
        if (nativeActions) workspaces.find(w => w.id === key)?.activate()
    }
    readonly property bool compact: vertical || length<1010
    readonly property bool tiny: length<694
    readonly property int h: prefs.barHeight
    readonly property int pad: concave?prefs.barMargin:setup.barPadding>=0?setup.barPadding:flush ? 5 : Math.max(6,Math.min(18,prefs.barMargin+3))
    readonly property color plate: nativeVertical && !(concave && frame) ? Looks.barSurface(prefs,theme) :
        Qt.alpha(setup.bgColor || (concave && frame?theme.frameColor:light?theme.accent:joined?"#080509":
        prefs.widgetLayout==="canvas" && prefs.showFrame?(prefs.frameTone==="black"?"#050407":theme.colors.surface):
        prefs.panelTone==="dark"?Qt.darker(theme.base,2.33):theme.panelColor),prefs.barAlpha/100)
    readonly property var battery:tools.energy?.battery || null
    readonly property var stats:host.stats
    function rate(speed:real):string {
        const n=Math.max(0,speed)
        return n>1048576?I18n.number(n/1048576,1)+" MB/s":Math.round(n/1024)+" KB/s"
    }
    function percent(v:real):string {return v<0?"–":Math.round(v)+"%"}
    readonly property var modules: prefs.barGroups ?? prefs.bars[prefs.deckStyle]
    readonly property int screenGap: Math.max(frame, prefs.barScreenGap ?? Looks.barGaps(prefs).barScreenGap)
    implicitHeight: vertical ? 0 : h + screenGap
    implicitWidth: vertical ? h + screenGap : 0
    function open(key: string):void { openFrom(key, null) }
    function openFrom(key: string, item: var):void {
        if (key==="agenda") key=setup.clockClick || key
        if (key==="agenda" && prefs.calendarSkin!=="material") key="calendar"
        const map = {dock:"menu",traffic:"system",active:"windows",avatar:"dashboard",wave:"now",battery:"energy"}
        const mapped = map[key]||key
        if (item) tools.fromTrigger(mapped, output, item)
        else tools.fromScreen(mapped, output)
    }
    function openNativeMenu(key: string):void {
        const start = prefs.barEdge==="right" ? (output?.width || host.wallpaperWidth)-prefs.inset-268 : prefs.inset
        tools.openDesktop(key,start,output)
    }
    function step(delta: int):void {
        if (!nativeActions) {
            if (!workspaceControl || host.compositor.workspacePending || selectableSpaces.length<2) return
            const at=selectableSpaces.findIndex(w=>w.active)
            if (at>=0) activateSpace(selectableSpaces[(at+delta+selectableSpaces.length)%selectableSpaces.length].id)
            return
        }
        const n=workspaces.length
        const index=workspaces.findIndex(w=>w.active)
        if (n) workspaces[(index+delta+n)%n]?.activate()
    }

    Component {
        id:spaces
        Item {
            id:spacesRoot
            implicitHeight:bar.vertical?row.implicitHeight+8:bar.h-8
            implicitWidth:bar.vertical?bar.h-8:row.implicitWidth+8
            WorkspaceStrip {
                id:row;anchors.centerIn:parent;spacing:1;z:1
                sourceBar:bar
                highlight:row.current?.space?.urgent ? bar.tertiary : bar.accent
                marker: Controls.AbstractButton {
                    id:spot
                    enabled:bar.canSelect(spaceKey)
                    required property string spaceKey
                    readonly property var space:bar.workspace(spaceKey)
                    property real reveal:1
                    opacity:reveal
                    readonly property bool detailed:bar.prefs.spaceStyle!=="dots"
                    readonly property int extent:detailed?bar.h-9:(bar.compact?19:24)
                    width:bar.vertical?bar.h-8:extent
                    height:bar.vertical?extent:bar.h-8
                    hoverEnabled:true
                    Accessible.name:I18n.t("Espaço ")+space.name
                    Accessible.selected:space.active
                    background:Item {
                        Rectangle {
                            visible:!spot.space.active && (spot.space.urgent || spot.hovered || !row.covered(spot))
                            property real diameter:spot.hovered?11:7
                            anchors.centerIn:parent
                            width:spot.detailed?parent.width:diameter
                            height:spot.detailed?parent.height:diameter
                            scale:.8+.2*spot.reveal
                            radius:spot.detailed?Math.min(15,width*.38):9
                            color:spot.space.urgent?bar.tertiary:
                                  spot.detailed?Qt.alpha(bar.ink,spot.hovered ? .17 : .07):bar.secondary
                            Behavior on color { MotionColor { prefs:bar.prefs; token:"elementMove"; base:150; curveName:"expressiveFastEffects" } }
                            Behavior on diameter { MotionNumber { prefs:bar.prefs; base:160; token:"elementMove"; curveName:"standardDecel" } }
                        }
                    }
                    contentItem:Text {
                        visible:spot.detailed
                        readonly property bool icon:bar.prefs.spaceStyle==="icons"
                        horizontalAlignment:Text.AlignHCenter;verticalAlignment:Text.AlignVCenter
                        font.family:icon?bar.theme.symbolFamily:bar.theme.family
                        font.features:({"liga":1});font.pixelSize:icon?18:14
                        text:icon?(spot.space.active?"star":"radio_button_unchecked"):spot.space.name
                        textFormat:Text.PlainText;maximumLineCount:1;elide:Text.ElideRight
                        color:spot.space.urgent?Looks.foregroundFor(bar.tertiary):
                            spot.space.active?bar.accentText:bar.ink
                    }
                    onPressed: bar.hideTip(spot)
                    onClicked:bar.activateSpace(spaceKey)
                    onHoveredChanged: spot.hovered ? bar.showTip(spot, spot.Accessible.name, 420) : bar.hideTip(spot)
                }
            }
            WheelHandler {
                enabled:bar.canStep
                acceptedDevices: PointerDevice.Mouse | PointerDevice.TouchPad
                onWheel:e=>{
                    const dy = e.angleDelta.y || e.pixelDelta.y
                    if (!dy) return
                    bar.step(dy < 0 ? 1 : -1)
                    e.accepted=true
                }
            }
        }
    }
    Component {
        id:wave
        Item {
            id:waveRoot
            readonly property bool live: bar.host.audioTrail.length > 0
            readonly property int count: bar.tiny ? 7 : 20
            property real reveal: 0
            implicitWidth:bar.vertical?24:bar.tiny?36:102
            implicitHeight:bar.vertical?66:bar.h-8
            Component.onCompleted: if (live) reveal = 1
            onLiveChanged: reveal = live ? 1 : 0
            Behavior on reveal {
                enabled: bar.prefs.motion
                MotionNumber {
                    prefs: bar.prefs
                    token: "elementMove"
                    base: waveRoot.live ? 320 : 180
                    curveName: waveRoot.live ? "emphasizedDecel" : "emphasizedAccel"
                }
            }
            Row {
                anchors.centerIn:parent;spacing:3
                visible:!bar.vertical
                Accessible.ignored: true
                Repeater {
                    model:waveRoot.count
                    Rectangle {
                        required property int index
                        readonly property real order: waveRoot.count > 1 ? index / (waveRoot.count - 1) : 0
                        readonly property real local: Math.max(0, Math.min(1,
                            (waveRoot.reveal - order * .18) / .82))
                        width:2
                        height:Math.max(2, Math.min(bar.h-9,
                            2 + (bar.host.audioTrail[index] || 0) * 22 * local))
                        anchors.verticalCenter:parent.verticalCenter
                        radius:1
                        color:bar.accent
                        opacity:.55 + .45 * local
                        Behavior on height { MotionNumber { prefs:bar.prefs; token:"elementMove"; base:65; curveName:"standardDecel" } }
                    }
                }
            }
            Text {
                anchors.centerIn:parent;visible:bar.vertical
                font.family:bar.theme.symbolFamily;font.pixelSize:19;text:"graphic_eq";color:bar.accent
            }
            MouseArea {anchors.fill:parent;onClicked:bar.openFrom("now", waveRoot);cursorShape:Qt.PointingHandCursor}
        }
    }
    Component {
        id:dock
        Grid {
            columns:bar.vertical?1:3
            Repeater {
                model:bar.compact?["terminal","files"]:["terminal","files","media"]
                Click {required property string modelData;itemId:modelData}
            }
        }
    }
    Component {
        id:nativeDock
        AppStrip {
            vertical:true;host:bar.host;theme:bar.theme;output:bar.output;skin:bar.prefs.barTheme
            side:Math.max(7,Math.min(29,bar.h-21))
        }
    }
    component Click: Controls.AbstractButton {
        id: press
        required property string itemId
        readonly property var info:bar.host.info(itemId)
        readonly property bool clock:itemId==="agenda"
        readonly property string verticalClockFormat:{
            const custom=String(bar.setup.clockTime||"").trim()
            if (custom) return custom.replace(/:/g,"\n")
            return (bar.prefs.use24Hour?"HH\nmm":"h\nmm") +
                (bar.setup.clockSeconds?"\nss":"") + (bar.prefs.use24Hour?"":"\nAP")
        }
        readonly property int clockLines:bar.vertical && clock ? Math.max(2,verticalClockFormat.split("\n").length) : 0
        readonly property string caption:{
            if (itemId==="active") return bar.currentWindow?.title ||
                bar.tools.active?.title || I18n.t("Área de trabalho")
            if (itemId==="traffic") return bar.rate(bar.stats.up)+"\n"+bar.rate(bar.stats.down)
            if (itemId==="system" && bar.prefs.widgetLayout==="canvas")
                return bar.percent(bar.stats.cpu)+"   "+bar.percent(bar.stats.memory)
            if (itemId==="battery") return bar.percent((bar.battery?.percentage||0)*100)
            if (itemId==="weather") return bar.host.weather.available?bar.host.weather.temperature:""
            if (itemId==="now") return bar.tools.player?.trackTitle || (bar.prefs.deckStyle===1?I18n.t("Música"):I18n.t("Sem mídia"))
            if (clock) {
                if (bar.vertical) return I18n.locale.toString(bar.host.now,verticalClockFormat)
                const time=bar.prefs.clockBar(bar.host.now)
                if (bar.compact || !bar.prefs.showDay) return time
                const date=bar.prefs.barDate(bar.host.now,I18n.t("ddd, dd/MM"))
                return (bar.setup.clockBefore?[time,date]:[date,time]).join(bar.setup.clockSeparator)
            }
            return ""
        }
        readonly property string displayed:caption && (!bar.compact || clock)?caption:""
        enabled:itemId!=="active" || bar.canSwitchWindow
        objectName:itemId==="menu" ? "bar-launcher" : "bar-button-"+itemId
        readonly property bool launcher:itemId==="menu"
        readonly property bool emblem:launcher && !bar.nativeVertical && !bar.free && !bar.joined
        readonly property bool smallText:itemId==="traffic"
        readonly property bool portrait:itemId==="avatar"
        readonly property bool systemMenu:launcher && bar.nativeVertical && bar.prefs.barTheme==="apple" && bar.prefs.launcherIcon==="auto"
        readonly property bool glyphOn:!portrait && (!clock || (!bar.vertical && bar.prefs.deckStyle===1))
        implicitHeight:bar.vertical && clock?Math.max(bar.h+7,clockLines>3?95:clockLines>2?73:52):bar.h-8
        implicitWidth:bar.vertical?bar.h-8:Math.max(implicitHeight,contents.implicitWidth+(displayed?19:5))
        hoverEnabled:true
        Accessible.name:systemMenu?I18n.t("Menu do sistema"):(info?.name || itemId)+(caption?" · "+caption:"")
        background:Rectangle {
            radius:bar.prefs.panelCurve==="square"?5:height/2
            color:press.emblem?bar.accent:press.hovered || press.visualFocus ? Qt.alpha(bar.ink,.13):"transparent"
            border.width:press.visualFocus?2:0; border.color:"white"
            Behavior on color { MotionColor { prefs:bar.prefs; token:"elementMove"; base:100; curveName:"expressiveFastEffects" } }
        }
        contentItem:Item {
            Row {
                id:contents; spacing:7; anchors.centerIn:parent
                RoundedArt {
                    visible:press.portrait; width:bar.h-10;height:width;radius:width/2;sampleWidth:84
                    source:visible?bar.host.avatar:""
                    anchors.verticalCenter:parent.verticalCenter
                }
                Loader {
                    active:press.launcher
                    visible:active
                    width:Math.min(24,bar.h-14);height:width
                    anchors.verticalCenter:parent.verticalCenter
                    sourceComponent:LauncherIcon {
                        host:bar.host; theme:bar.theme
                        ink:press.emblem?(bar.light?bar.theme.accent:bar.accentText):bar.accent
                        neutral:press.emblem?ink:bar.ink
                        scale:press.down ? 0.94 : 1
                        Behavior on scale { MotionNumber { prefs:bar.prefs; token:"elementMove"; base:105; curveName:"expressiveFastEffects" } }
                    }
                }
                Text {
                    visible:press.glyphOn && !press.launcher
                    text:press.itemId==="weather"?bar.host.weather.glyph:
                        press.itemId==="notices"?(bar.prefs.doNotDisturb?"notifications_off":"notifications"):
                        press.itemId==="now"&&bar.tools.player?.isPlaying?"graphic_eq":press.info?.symbol || "apps"
                    font.family:bar.theme.symbolFamily;font.pixelSize:Math.min(bar.h-8,bar.setup.barIconSize || (bar.h>39?21:18));font.features:({"liga":1})
                    color:press.itemId==="now"&&!bar.nativeVertical?bar.tertiary:bar.accent
                    anchors.verticalCenter:parent.verticalCenter
                }
                Text {
                    visible:!!text
                    text:press.displayed; font.family:bar.theme.family; font.pixelSize:bar.setup.barTextSize || (press.smallText?10:bar.vertical && bar.h>42?18:14)
                    font.variableAxes:({"wght":press.clock?670:515})
                    color:bar.ink
                    textFormat:Text.PlainText;elide:Text.ElideRight;maximumLineCount:bar.vertical && press.clock ? press.clockLines : press.smallText?2:1
                    horizontalAlignment:Text.AlignHCenter
                    width:Math.min(implicitWidth,press.itemId==="now"?153:bar.vertical?bar.h-8:202)
                    style:bar.free?Text.Raised:Text.Normal;styleColor:"#9d050509"
                    anchors.verticalCenter:parent.verticalCenter
                }
            }
            Rectangle {
                visible:press.itemId==="notices" && bar.host.notices.unread>0
                width:7;height:7;radius:4
                anchors.right:parent.right;anchors.top:parent.top
                anchors.rightMargin:5;anchors.topMargin:5
                color:bar.tertiary
            }
        }
        onPressed: bar.hideTip(press)
        onClicked:{
            if (systemMenu) bar.openNativeMenu("Sistema")
            else if (itemId==="menubar") bar.openNativeMenu("Arquivo")
            else bar.openFrom(itemId, press)
        }
        onPressAndHold:bar.open("bar-editor")
        onHoveredChanged: press.hovered && !press.displayed ? bar.showTip(press, press.Accessible.name, 460) : bar.hideTip(press)
    }
    component Island: Rectangle {
        id:block
        required property int zone
        required property real clearance
        readonly property var keys:bar.modules[zone].filter(k=> {
            if(k==="tray")return TrayOrder.trayVisible(bar.host,bar.setup.trayEnabled)
            if(k==="battery")return !!bar.battery?.isPresent
            if(k==="spaces")return bar.hasSpaces
            return true
        })
        readonly property real span:keys.length?(bar.vertical?line.implicitHeight:line.implicitWidth)+bar.padding*2:0
        width:bar.vertical?bar.h:span; height:bar.vertical?span:bar.h
        x:bar.vertical?(parent.width-width)/2:pos
        y:bar.vertical?pos:bar.joined?(bar.prefs.barEdge==="bottom"?parent.height-height:0):(parent.height-height)/2
        readonly property real pos:zone===0?bar.pad:zone===1?(layout.span-span)/2:layout.span-bar.pad-span
        radius:Math.min(bar.h/2,bar.prefs.barRadius)
        topLeftRadius:bar.joined && bar.prefs.barEdge==="top"?0:radius
        topRightRadius:topLeftRadius
        bottomLeftRadius:bar.joined && bar.prefs.barEdge==="bottom"?0:radius
        bottomRightRadius:bottomLeftRadius
        color:bar.islands || bar.joined ? bar.plate:"transparent"
        border.color:bar.setup.lineColor || Qt.alpha(bar.ink,.15);border.width:(bar.islands || bar.joined)?bar.outline:0
        visible:keys.length>0
        Loader {
            active:bar.concave && block.keys.length>0
            anchors.fill:parent
            sourceComponent:ConcavePlate {
                objectName:"bar-curve-"+block.zone
                edge:bar.prefs.barEdge;radius:block.radius;fill:bar.plate
                leading:block.zone===0 ? bar.pad : block.clearance
                trailing:block.zone===2 ? bar.pad : block.clearance
                outline:bar.outline;line:block.border.color
            }
        }
        Grid {
            id:line;anchors.centerIn:parent;spacing:bar.setup.barSpacing>=0?bar.setup.barSpacing:2
            columns:bar.vertical?1:Math.max(1,block.keys.length)
            verticalItemAlignment:Grid.AlignVCenter
            horizontalItemAlignment:Grid.AlignHCenter
            Repeater {
                model:block.keys
                Loader {
                    id:part
                    required property string modelData
                    readonly property var owner:bar
                    sourceComponent:bar.custom(modelData)?extra:modelData==="spaces"?spaces:modelData==="dock" && !bar.tiny?(bar.nativeVertical?nativeDock:dock):
                        modelData==="wave"?wave:standard
                    Component {id:extra;BarAccessory {bar:part.owner;key:part.modelData}}
                    Component { id:standard;Click {itemId:part.modelData} }
                }
            }
        }
    }
    Loader {
        objectName:"bar-content"
        width:bar.vertical ? bar.h : bar.length
        height:bar.vertical ? bar.length : bar.h
        x:!bar.vertical ? bar.frame : bar.prefs.barEdge==="right" ? parent.width-width-bar.screenGap : bar.screenGap
        y:bar.vertical ? bar.frame : bar.prefs.barEdge==="bottom" ? parent.height-height-bar.screenGap : bar.screenGap
        sourceComponent:bar.prefs.barTheme==="material" || bar.vertical ? original : desktop
    }
    Component { id:desktop; SystemBar { sourceBar:bar } }
    Component {
        id:original
        Item {
            Rectangle {
                width:bar.vertical?bar.h:parent.width-2*inset
                height:bar.vertical?parent.height-2*inset:bar.h
                readonly property int inset:bar.flush?0:Math.max(bar.prefs.barMargin,6)
                anchors.centerIn:parent;visible:!bar.islands && !bar.free && !bar.joined && !bar.concave
                radius:bar.flush?0:Math.min(bar.prefs.barRadius,bar.h/2)
                color:bar.plate;border.color:bar.setup.lineColor || Qt.alpha(bar.ink,.17)
                border.width:bar.outline
            }
            Item {
                id:layout;anchors.centerIn:parent
                readonly property real span:Math.max(1,bar.length,Math.max(start.span,end.span)*2+center.span+2*bar.pad+17)
                readonly property real clearance:Math.max(0,((span-center.span)/2-Math.max(start.span,end.span)-bar.pad)/2)
                width:bar.vertical?parent.width:span
                height:bar.vertical?span:parent.height
                scale:Math.min(1,Math.max(1,bar.length)/span)
                transformOrigin:!bar.concave ? Item.Center : bar.prefs.barEdge==="top" ? Item.Top :
                    bar.prefs.barEdge==="bottom" ? Item.Bottom : bar.prefs.barEdge==="left" ? Item.Left : Item.Right
                Island { id:start;zone:0;clearance:layout.clearance }
                Island { id:center;zone:1;clearance:layout.clearance }
                Island { id:end;zone:2;clearance:layout.clearance }
            }
        }
    }
    property var hoveringAction: null
    TapHandler {
        acceptedButtons:Qt.RightButton
        enabled:!bar.hoveringAction && bar.setup.barRight!=="off"
        onTapped:bar.open(bar.setup.barRight || "bar-editor")
    }
    WheelHandler {
        orientation: Qt.Vertical
        acceptedDevices: PointerDevice.Mouse | PointerDevice.TouchPad
        enabled:!bar.hoveringAction?.bindsWheel && !!bar.setup.barWheel && bar.setup.barWheel!=="off"
        onWheel:e=>{
            const dy = e.angleDelta.y || e.pixelDelta.y
            if (!dy) return
            const delta = dy > 0 ? -1 : 1
            if (bar.setup.barWheel==="spaces" && bar.canStep) bar.step(delta)
            else if (bar.setup.barWheel==="volume") bar.tools.services.stepVolume(false,-delta)
            else if (bar.setup.barWheel==="wallpaper") bar.prefs.cycleWallpaper(delta,false)
            e.accepted=true
        }
    }
}
