pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Controls as Controls
import Quickshell
import Quickshell.Networking
import "Looks.js" as Looks
import "TrayOrder.js" as TrayOrder

// Composes the same editable zones as the Material bar. Avoid duplicating
// app state, per-output workspace filtering and wheel navigation here.
Item {
    id: strip
    required property var sourceBar
    readonly property var host:sourceBar.host
    readonly property var setup:sourceBar.setup
    readonly property var prefs:sourceBar.prefs
    readonly property var tools:sourceBar.tools
    readonly property var theme:sourceBar.theme
    readonly property var weather:host.weather
    readonly property string skin:prefs.barTheme
    readonly property bool mac:skin==="apple"
    readonly property bool ubuntu:skin==="yaru"
    readonly property bool kde:skin==="breeze"
    readonly property bool win:skin==="fluent"
    readonly property bool metro:win && prefs.lookId==="system:windows81"
    readonly property bool clear:prefs.barStyle==="clear"
    readonly property var skinColors:prefs.barColors
    readonly property bool dark:skinColors.dark
    readonly property bool grouped:sourceBar.concave || ["islands","inset"].includes(prefs.barStyle)
    readonly property int h:sourceBar.h
    readonly property int gap:prefs.barStyle==="flush" ? 0 : prefs.barMargin
    readonly property int pad:sourceBar.concave?0:setup.barPadding>=0?setup.barPadding:mac ? 12 : ubuntu ? 8 : win ? 7 : 4
    readonly property color groupFill:sourceBar.concave && sourceBar.frame ? sourceBar.plate : surface
    readonly property color ink:setup.fgColor || (sourceBar.concave ? Looks.fitAccent(skinColors.ink,groupFill,7) : skinColors.ink)
    readonly property color nativeAccent:prefs.dynamicColors ? theme.dynamicAccent(!dark) : clear?"#ffffff":skinColors.accent
    readonly property color accent:setup.activeColor || (sourceBar.concave ? Looks.fitAccent(nativeAccent,groupFill) : nativeAccent)
    readonly property color surface: Looks.barSurface(prefs,theme)
    readonly property var sink: tools.services?.sink || null
    readonly property string sound: !sink?.audio || sink.audio.muted ? "volume_off" : sink.audio.volume < .46 ? "volume_down" : "volume_up"
    readonly property string network: {
        if (!tools.services?.desktop) return "public_off"
        const connected = Networking.devices.values.find(d=>d.connected)
        if (connected) return connected.type===DeviceType.Wifi ? "wifi" : "settings_ethernet"
        return Networking.connectivity===NetworkConnectivity.Full ? "language" : "public_off"
    }

    readonly property string appId:sourceBar.currentWindow?.appId || tools.active?.appId || ""
    readonly property string appName:appId ? DesktopEntries.heuristicLookup(appId)?.name ||
        appId.split(".").pop() : (mac?"Finder":I18n.t("Área de trabalho"))
    readonly property string time:prefs.clockBar ? prefs.clockBar(host.now) : prefs.minutes(host.now)
    readonly property string day:host.locale.toString(host.now,setup.clockDate || I18n.t("dd/MM/yyyy"))
    readonly property string shortDay:setup.clockDate?host.locale.toString(host.now,setup.clockDate):host.locale.toString(host.now,mac?I18n.t("ddd d 'de' MMM"):I18n.t("d 'de' MMM")).replace(/\./g,"")
    readonly property real area:Math.max(1,width-gap*2)
    readonly property real inner:Math.max(1,area-pad*2)
    readonly property real design:Math.max(1,leftZone.implicitWidth+middleZone.implicitWidth+rightZone.implicitWidth+12)
    readonly property real ratio:Math.min(1,inner/design)
    function openMenu(what:string, button:var):void {
        const point=button.mapToItem(strip,0,0)
        tools.openDesktop(what,point.x,sourceBar.output)
    }
    Rectangle {
        anchors.centerIn:parent
        width:strip.area;height:strip.h
        visible:!strip.clear && !strip.grouped
        radius:Math.min(strip.prefs.barRadius,height/2)
        color:strip.surface
        border.width:strip.sourceBar.outline
        border.color:strip.setup.lineColor || (strip.kde && !strip.dark?"#d6ffffff":Qt.alpha(strip.ink,.17))
        Rectangle {
            visible:strip.win
            anchors { top:parent.top; left:parent.left;right:parent.right }
            height:strip.metro?2:1
            color:strip.metro?Qt.alpha(strip.accent,strip.dark?.76:.68):(strip.dark?"#32ffffff":"#94ffffff")
        }
    }
    component Glyph: DeskLabel {
        theme:strip.theme
        size:strip.kde ? 21:strip.win?18:17
        color:strip.ink
        anchors.verticalCenter:parent.verticalCenter
    }
    component Label: Text {
        font.family:strip.theme.family
        font.pixelSize:strip.ubuntu?14:13
        font.weight:strip.ubuntu?630:strip.mac?520:430
        textFormat:Text.PlainText
        elide:Text.ElideRight
        color:strip.ink
        style:strip.mac?Text.Raised:Text.Normal
        styleColor:"#50242637"
        anchors.verticalCenter:parent.verticalCenter
    }
    component Tool: Controls.AbstractButton {
        id:button
        hoverEnabled:true
        implicitHeight:strip.h
        padding:0
        background:Rectangle {
            x:1;y:strip.mac?0:strip.metro?2:3
            width:parent.width-2;height:parent.height-2*y
            radius:strip.ubuntu?height/2:strip.metro?2:5
            color:button.down ? Qt.alpha(strip.ink,.24) : button.hovered || button.visualFocus ?
                    (strip.dark?"#30ffffff":"#9effffff"):"transparent"
            Behavior on color { MotionColor { prefs:strip.prefs; token:"elementMove"; base:100; curveName:"expressiveFastEffects" } }
        }
    }
    component MenuWords: Row {
        Repeater {
            model:strip.width<590?["Arquivo","Ir"]:strip.width<830?["Arquivo","Editar","Ir","Janela"]:
                ["Arquivo","Editar","Visualizar","Ir","Janela","Ajuda"]
            Tool {
                id:word
                required property string modelData
                implicitWidth:title.implicitWidth+20
                Accessible.name:I18n.t(modelData)
                contentItem: Item {
                    Label { id:title; anchors.horizontalCenter:parent.horizontalCenter;text:I18n.t(word.modelData) }
                }
                onClicked:strip.openMenu(modelData,word)
            }
        }
    }
    component Activities: Item {
        id:activity
        implicitWidth:Math.max(54,spaces.implicitWidth+24)
        implicitHeight:strip.h
        Tool {
            id:activitiesButton
            anchors.fill:parent
            visible:!strip.sourceBar.workspaces.length
            Accessible.name:I18n.t("Atividades")
            onClicked:strip.sourceBar.openFrom("menu",activitiesButton)
            contentItem:Item {
                Rectangle {anchors.centerIn:parent;width:26;height:8;radius:4;color:strip.ink}
            }
        }
        WorkspaceStrip {
            id:spaces;anchors.centerIn:parent;spacing:6
            sourceBar:strip.sourceBar
            themed:true
            highlight:spaces.current?.space?.urgent ? "#fc9054" : strip.prefs.dynamicColors ? strip.accent : strip.ink
            marker: Tool {
                id:mark
                enabled:strip.sourceBar.canSelect(spaceKey)
                required property string spaceKey
                readonly property var space:strip.sourceBar.workspace(spaceKey)
                property real reveal:1
                opacity:reveal
                readonly property bool dots:strip.prefs.spaceStyle==="dots"
                readonly property bool names:strip.prefs.spaceStyle==="names"
                width:dots?21:names?Math.min(120,Math.max(24,title.implicitWidth+12)):24
                height:strip.h
                Accessible.name:I18n.t("Espaço ")+space.name
                Accessible.selected:!!space.active
                onClicked:{
                    if (!strip.sourceBar.canSelect(spaceKey)) return
                    if (strip.ubuntu && mark.space.active) strip.sourceBar.openFrom("menu",mark)
                    else strip.sourceBar.activateSpace(spaceKey)
                }
                contentItem:Item {
                    Rectangle {
                        visible:mark.dots && !mark.space.active && (mark.space.urgent || !spaces.covered(mark))
                        anchors.centerIn:parent
                        width:mark.hovered?11:9;height:width;radius:width/2
                        scale:.8+.2*mark.reveal
                        color:mark.space.urgent?"#fc9054":Qt.alpha(strip.ink,.42)
                        Behavior on width { MotionNumber { prefs:strip.prefs; base:160; token:"elementMove"; curveName:"standardDecel" } }
                        Behavior on color { MotionColor { prefs:strip.prefs; token:"elementMove"; base:150; curveName:"expressiveFastEffects" } }
                    }
                    Glyph {
                        anchors.horizontalCenter:parent.horizontalCenter
                        visible:!mark.dots && !mark.names
                        glyph:mark.space.active?"star":"radio_button_unchecked"
                        color:mark.space.active?strip.accent:strip.ink
                    }
                    Label {
                        id:title
                        anchors.horizontalCenter:parent.horizontalCenter
                        visible:mark.names;text:mark.space.name
                        width:Math.min(implicitWidth,Math.max(0,mark.width-6))
                        color:mark.space.active?strip.accent:strip.ink
                    }
                }
            }
        }
        WheelHandler {
            enabled:strip.sourceBar.canStep
            acceptedDevices: PointerDevice.Mouse | PointerDevice.TouchPad
            onWheel:e=>{
                const dy = e.angleDelta.y || e.pixelDelta.y
                if (!dy) return
                strip.sourceBar.step(dy > 0 ? -1 : 1)
                e.accepted=true
            }
        }
    }
    component Status: Tool {
        id:statusButton
        implicitWidth:icons.implicitWidth+(strip.ubuntu?22:strip.kde?12:15)
        Accessible.name:I18n.t("Controles rápidos")
        contentItem: Item {
            Row {
                id:icons
                anchors.centerIn:parent;spacing:strip.mac?13:strip.kde?9:strip.ubuntu?8:5
                Glyph {visible:strip.win;glyph:"expand_less";size:19}
                Glyph {visible:strip.kde;glyph:"content_paste";size:19}
                Glyph {visible:strip.kde;glyph:strip.prefs.doNotDisturb?"notifications_off":strip.host.notices.unread>0?"notifications":"notifications_none"}
                Glyph {glyph:strip.network}
                Glyph {glyph:strip.sound}
                Glyph {visible:strip.ubuntu;glyph:"power_settings_new";size:15}
                Glyph {visible:strip.kde;glyph:"keyboard_arrow_up";size:19}
                Column {
                    visible:strip.mac
                    anchors.verticalCenter:parent.verticalCenter
                    spacing:2
                    Repeater {
                        model:2
                        Rectangle {
                            required property int index
                            width:16;height:6;radius:4;color:strip.ink
                            Rectangle {
                                width:4;height:4;radius:3;x:parent.index?11:1;y:1
                                color:strip.dark?"#3a424e":Qt.alpha(strip.surface,1)
                            }
                        }
                    }
                }
            }
        }
        onClicked:strip.sourceBar.openFrom("controls",statusButton)
        WheelHandler {
            acceptedDevices: PointerDevice.Mouse | PointerDevice.TouchPad
            onWheel:e=>{
                const dy = e.angleDelta.y || e.pixelDelta.y
                if (!dy) return
                strip.tools.services?.stepVolume(false, dy)
                e.accepted=true
            }
        }
    }
    component Generic: Tool {
        id:cell
        required property string key
        readonly property var info:strip.host.info(key)
        readonly property bool menu:key==="menu"
        readonly property bool systemMenu:menu && strip.mac && strip.prefs.launcherIcon==="auto"
        objectName: menu ? "bar-launcher" : "bar-button-"+key
        readonly property bool clock:key==="agenda"
        enabled:key!=="active" || strip.sourceBar.canSwitchWindow
        readonly property bool query:key==="search" && strip.win && strip.width>=965
        readonly property bool slim:key==="dashboard" && (strip.win || strip.kde)
        readonly property bool forecast:key==="weather"
        readonly property bool twoLines:strip.h>35 && (clock || forecast || key==="traffic")
        readonly property string label:{
            if (key==="active") return strip.appName
            if (key==="weather") return strip.weather.temperature+(twoLines?"\n"+strip.weather.description:"")
            if (key==="traffic") return strip.sourceBar.rate(strip.sourceBar.stats.down)
            if (key==="battery") return strip.sourceBar.percent((strip.sourceBar.battery?.percentage||0)*100)
            if (key==="now") return strip.tools.player?.trackTitle || I18n.t("Música")
            if (query) return I18n.t("Pesquisar")
            if (!clock) return ""
            if (!strip.prefs.showDay) return strip.time
            const sameLine=strip.mac || strip.ubuntu
            const day=sameLine?strip.shortDay:strip.day
            if (!sameLine && !twoLines) return strip.time
            const separator=sameLine?(strip.setup.clockSeparator==="  ·  "?"   ":strip.setup.clockSeparator):"\n"
            return (strip.setup.clockBefore || !sameLine?[strip.time,day]:[day,strip.time]).join(separator)
        }
        readonly property int side:Math.min(strip.h-6,strip.mac?16:strip.kde?32:strip.win?24:20)
        implicitWidth:slim?(strip.win?10:25):query?Math.min(214,strip.width*.132):
            menu?(strip.mac?36:strip.h):Math.max(strip.mac?32:strip.h-2,row.implicitWidth+(clock||key==="active"?17:13))
        Accessible.name:systemMenu?I18n.t("Menu do sistema"):(info?.name||key)+(label?" "+label:"")
        onClicked:{
            if(systemMenu) strip.openMenu("Sistema",cell)
            else if(key==="active" && strip.sourceBar.nativeActions && !strip.tools.active) strip.tools.fromTrigger("files",strip.sourceBar.output,cell)
            else strip.sourceBar.openFrom(key,cell)
        }
        contentItem:Item {
            Rectangle {
                anchors.centerIn:parent
                visible:cell.query
                width:parent.width-6;height:Math.min(33,strip.h-6);radius:strip.metro?2:height/2
                color:strip.dark?"#28ffffff":"#caffffff"
                border.color:strip.metro?Qt.alpha(strip.accent,strip.dark?.52:.44):Qt.alpha(strip.ink,.17)
                border.width:1
            }
            Rectangle {
                visible:cell.slim
                width:strip.win?1:16;height:strip.win?22:14;radius:strip.win?0:2
                anchors.centerIn:parent
                color:strip.win?Qt.alpha(strip.ink,.34):Qt.alpha(strip.ink,.22)
                border.width:strip.win?0:1;border.color:Qt.alpha(strip.ink,.44)
                Rectangle {
                    visible:strip.kde
                    width:parent.width;height:4;radius:1;color:Qt.alpha(strip.ink,.55)
                }
            }
            Row {
                id:row
                spacing:7
                x:cell.query?15:(parent.width-width)/2
                anchors.verticalCenter:parent.verticalCenter
                Loader {
                    active:cell.menu;visible:active
                    width:cell.side;height:width
                    anchors.verticalCenter:parent.verticalCenter
                    sourceComponent: LauncherIcon {
                        host:strip.host;theme:strip.theme
                        ink:strip.accent;neutral:strip.ink
                    }
                    scale:cell.down ? 0.94 : 1
                    Behavior on scale { MotionNumber { prefs:strip.prefs; token:"elementMove"; base:105; curveName:"expressiveFastEffects" } }
                }
                Glyph {
                    visible:!cell.menu && !cell.slim && !cell.clock && cell.key!=="active" && cell.key!=="avatar"
                    glyph:cell.forecast?strip.weather.glyph:
                        cell.key==="notices"?(strip.prefs.doNotDisturb?"notifications_off":"notifications"):
                        cell.info?.symbol || "apps"
                    size:Math.min(strip.h-8,strip.setup.barIconSize || (cell.forecast?25:strip.mac?18:cell.key==="windows"?22:19))
                    color:cell.forecast && strip.win ? strip.accent : strip.ink
                }
                RoundedArt {
                    width:strip.h-9;height:width;radius:width/2;sampleWidth:96
                    visible:cell.key==="avatar";source:visible?strip.host.avatar:""
                }
                Label {
                    visible:!!cell.label
                    text:cell.label
                    width:Math.min(implicitWidth,cell.forecast?115:185)
                    maximumLineCount:cell.twoLines?2:1
                    font.pixelSize:Math.min(cell.twoLines?Math.floor((strip.h-2)/2.5):strip.h-8,strip.setup.barTextSize || (cell.twoLines?(strip.kde?13:12):strip.ubuntu?14:13))
                    font.weight:cell.key==="active" ? 690 : strip.ubuntu?625:strip.mac?530:440
                    horizontalAlignment:cell.clock ? strip.win?Text.AlignRight:Text.AlignHCenter:Text.AlignLeft
                }
            }
            Rectangle {
                visible:cell.key==="notices" && strip.host.notices.unread>0
                width:6;height:6;radius:strip.metro?0:3
                anchors.right:parent.right;anchors.top:parent.top
                anchors.rightMargin:6;anchors.topMargin:6
                color:strip.prefs.dynamicColors?strip.theme.dynamicAccent(!strip.dark):(strip.ubuntu?"#e95420":strip.metro?strip.accent:strip.win?"#0078d4":strip.kde?"#3daee9":"#ff453a")
            }
        }
        onHoveredChanged: cell.hovered && !cell.label && !strip.mac ? strip.sourceBar.showTip(cell, cell.Accessible.name, 460) : strip.sourceBar.hideTip(cell)
    }
    component Zone: Item {
        id:zone
        required property int number
        implicitWidth:line.implicitWidth+(strip.grouped && line.implicitWidth>0?strip.sourceBar.padding*2:0)
        height:strip.h
        Rectangle {
            visible:strip.grouped && !strip.sourceBar.concave && parent.width>0;anchors.fill:parent
            color:strip.surface;radius:strip.prefs.barRadius
            border.width:strip.sourceBar.outline;border.color:strip.setup.lineColor || Qt.alpha(strip.ink,.2)
        }
        Loader {
            active:strip.sourceBar.concave && zone.width>0
            anchors.fill:parent
            sourceComponent:ConcavePlate {
                objectName:"bar-curve-"+zone.number
                edge:strip.prefs.barEdge;radius:strip.prefs.barRadius
                fill:strip.groupFill
                leading:zone.number===0?strip.gap:zone.number===1?zones.leftSpace:zones.rightSpace
                trailing:zone.number===2?strip.gap:zone.number===1?zones.rightSpace:zones.leftSpace
                outline:strip.sourceBar.outline;line:strip.setup.lineColor || Qt.alpha(strip.ink,.2)
            }
        }
        Row {
            id:line;anchors.centerIn:parent;spacing:strip.setup.barSpacing>=0?strip.setup.barSpacing:0
            Repeater {
                model:strip.sourceBar.modules[zone.number].filter(k=>k==="tray"?TrayOrder.trayVisible(strip.host,strip.setup.trayEnabled):k!=="battery" || strip.sourceBar.battery?.isPresent)
                Loader {
                    id:slot
                    required property string modelData
                    anchors.verticalCenter:parent.verticalCenter
                    sourceComponent:strip.sourceBar.custom(modelData)?extra:modelData==="dock"?dock:modelData==="spaces"?space:
                        modelData==="menubar"?menus:modelData==="controls"?status:other
                    Component {id:extra;BarAccessory {bar:strip.sourceBar;key:slot.modelData;ink:strip.ink;accent:strip.accent}}
                    Component {id:space; Activities {}}
                    Component {id:menus; MenuWords {}}
                    Component {id:status; Status {}}
                    Component {id:other; Generic { key:slot.modelData }}
                    Component {
                        id:dock
                        AppStrip {
                            host:strip.host;theme:strip.theme;output:strip.sourceBar.output
                            skin:strip.skin
                            side:Math.max(14,Math.min(strip.kde?30:24,strip.h-(strip.kde?12:strip.win?20:10)))
                        }
                    }
                }
            }
        }
    }
    Item {
        id:zones
        anchors.centerIn:parent
        width:strip.inner/strip.ratio;height:strip.h
        scale:strip.ratio
        transformOrigin:!strip.sourceBar.concave?Item.Center:strip.prefs.barEdge==="bottom"?Item.Bottom:Item.Top
        readonly property real leftSpace:Math.max(0,(middleZone.x-leftZone.width)/2)
        readonly property real rightSpace:Math.max(0,(rightZone.x-middleZone.x-middleZone.width)/2)
        readonly property real spacing:strip.sourceBar.concave?6:0
        Zone {id:leftZone;number:0}
        Zone {
            id:middleZone;number:1
            x:Math.max(leftZone.width+zones.spacing,Math.min((parent.width-width)/2,parent.width-rightZone.width-width-zones.spacing))
        }
        Zone {id:rightZone;number:2;x:parent.width-width}
    }
}
