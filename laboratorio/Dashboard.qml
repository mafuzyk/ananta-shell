pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Controls as Controls
import Quickshell
import "Looks.js" as Looks
import "Motion.js" as Motion

// A visão do dia abre em uma camada independente, sem passar pelos ajustes.
Item {
    id: dash
    property bool embedded:false
    signal backRequested()
    function leave():void { if (embedded) backRequested(); else tools.dismiss() }
    required property var tools
    readonly property var theme: tools.theme
    readonly property var host: tools.host
    readonly property var prefs: tools.prefs
    readonly property var weather: host.weather
    readonly property var player: tools.player
    readonly property date now: host.now
    readonly property var locale: host.locale
    readonly property bool motion: prefs.motion
    readonly property string skin: prefs.dashboardSkin || "material"
    readonly property bool material: skin==="material"
    readonly property bool kde: skin==="breeze"
    readonly property bool win: skin==="fluent"
    readonly property bool mac: skin==="apple"
    readonly property bool ubuntu: skin==="yaru"
    readonly property bool dark: prefs.darkFor(skin)
    readonly property string family: material ? theme.family : mac ? "Adwaita Sans" : ubuntu ? "Cantarell" : "Noto Sans"
    readonly property string symbolFamily: theme.symbolFamily
    readonly property color ink: material ? theme.ink : dark ? (kde ? "#eff0f1" : "#f5f5f8") :
        (kde ? "#232629" : mac ? "#202024" : ubuntu ? "#242124" : "#191a22")
    readonly property color nativeAccent: kde ? (dark ? "#6ac6ff" : "#006991") :
        win ? (dark ? "#60cdff" : "#0067c0") :
        mac ? (dark ? "#72b5ff" : "#006bdf") :
        ubuntu ? (dark ? "#ff9c70" : "#ad3b13") : theme.dynamicAccent(!dark)
    readonly property color accent: material ? theme.accent : prefs.dynamicColors ? theme.dynamicAccent(!dark) : nativeAccent
    readonly property color accentText: Looks.foregroundFor(accent)
    readonly property color faint: Qt.alpha(ink,dark?.76:.72)
    readonly property color pink: Looks.fitAccent(theme.tertiary,surface)
    readonly property color tertiary: pink
    readonly property color secondary: Looks.fitAccent(theme.secondary,surface)
    readonly property color chip: Qt.tint(surface,Qt.alpha(ink,dark?.12:.085))
    readonly property color rawBoard: kde ? (dark?"#272b2e":"#eff0f1") :
        win ? (dark?"#202329":"#eef3fa") : mac ? (dark?"#202024":"#eaeaf1") :
        ubuntu ? (dark?"#222222":"#f6f5f4") : (dark?"#14141d":"#eeeaf8")
    readonly property color rawCard: kde ? (dark?"#1d2022":"#fcfcfc") :
        win ? (dark?"#292d35":"#ffffff") : mac ? (dark?"#2a292e":"#f8f8fb") :
        ubuntu ? (dark?"#303030":"#ffffff") : (dark?"#20202d":"#fdfbff")
    readonly property color boardFill: material ? theme.panelColor : Qt.alpha(
        prefs.dynamicColors ? Qt.tint(rawBoard,Qt.alpha(theme.base,dark?.17:.07)) : rawBoard,
        Math.max(.65,(prefs.panelAlpha || 99)/100))
    readonly property color surface: material ? theme.cardColor : prefs.dynamicColors ?
        Qt.tint(rawCard,Qt.alpha(theme.base,dark?.16:.055)) : rawCard
    readonly property color deep: Qt.tint(surface,Qt.alpha(ink,dark?.042:.032))
    readonly property color border: Qt.alpha(ink,kde?.22:mac?.14:win?.11:ubuntu?.17:.095)
    readonly property int cardRadius: embedded?0:kde?5:win?9:mac?13:ubuntu?14:Math.min(27,theme.curve)
    readonly property int boardRadius: embedded?0:kde?7:win?13:mac?17:ubuntu?18:theme.curve
    readonly property int buttonRadius: embedded?0:kde?4:win?6:mac?7:ubuntu?9:22
    readonly property bool attached: !embedded && prefs.panelPlace==="edge"
    readonly property bool side: attached && prefs.vertical
    readonly property bool columnMode: side && tab==="home"
    readonly property bool bottomEdge: prefs.panelPlace==="bottom" || (attached && prefs.barEdge==="bottom")
    // Metro already reserves its own header and margins.
    readonly property real leftPad: embedded ? 0 : prefs.panelInset("left")+10
    readonly property real topPad: embedded ? 0 : prefs.panelInset("top")+10
    readonly property real availableWidth: Math.max(1,embedded ? width : width-leftPad-prefs.panelInset("right")-10)
    readonly property real availableHeight: Math.max(1,embedded ? height : height-topPad-prefs.panelInset("bottom")-10)
    readonly property bool compact: !columnMode && (availableWidth<1030 || availableHeight<normalHeight*.78)
    readonly property bool rail: win && availableWidth>=1170 && !columnMode
    readonly property bool bottomNav: ubuntu && !columnMode
    readonly property int boardWidth: columnMode?390:compact?752:rail?1275:1116
    readonly property int normalHeight: bottomNav?551:(kde || mac || (win && !rail))?537:496
    readonly property var tabs: [
        ["home","space_dashboard",I18n.t("Hoje")],["agenda","calendar_month",I18n.t("Agenda")],
        ["music","music_note",I18n.t("Música")],["system","query_stats",I18n.t("Sistema")],
        ["weather","partly_cloudy_day",I18n.t("Tempo")]
    ]
    property var currentDay: new Date()
    property string tab: "home"
    property bool editing: false
    property int direction: 1
    property bool changingCity: false
    property real progress: 0
    readonly property bool hasFocus: taskInput.activeFocus || locationInput.activeFocus
    readonly property real factor: embedded ? Math.min(availableWidth/boardWidth,availableHeight/normalHeight) :
        compact || columnMode ? Math.min(1,availableWidth/boardWidth) :
        Math.min(1,availableWidth/boardWidth,availableHeight/normalHeight)
    readonly property var currentScroll: tab==="home"?homeFlick:tab==="agenda"?agendaPage:
        tab==="music"?musicPage:tab==="system"?systemPage:weatherPage
    readonly property string pageTitle: tabs.find(entry=>entry[0]===tab)?.[2] || I18n.t("Hoje")
    readonly property string dayKey: stamp(currentDay)
    readonly property var tasks: prefs.todos.filter(t => t.date === dayKey)
    readonly property var planner:host.agenda
    readonly property var events:planner?.forDay(dayKey) || []
    onDayKeyChanged:if (visible && tab==="agenda") planner?.show(currentDay)
    readonly property var todayTasks: prefs.todos.filter(t => t.date === stamp(now))
    readonly property int done: todayTasks.filter(t=>t.done).length
    readonly property string greeting: now.getHours()<5?I18n.t("Boa madrugada"):now.getHours()<12?I18n.t("Bom dia"):now.getHours()<18?I18n.t("Boa tarde"):I18n.t("Boa noite")
    readonly property string elapsed: stats.uptime < 0 ? I18n.t("Sessão em andamento") :
        (stats.uptime>=3600 ? Math.floor(stats.uptime/3600)+" h " : "") + Math.floor(stats.uptime%3600/60)+I18n.t(" min de sessão")
    readonly property string song: player?.trackTitle || player?.identity || I18n.t("Sua música")
    readonly property string artist: player?.trackArtist || (player ? player.identity : I18n.t("Abrir um player"))
    readonly property string art: player?.trackArtUrl?.startsWith("file:") ? player.trackArtUrl : host.fileUrl(host.activePath)

    readonly property var stats:host.stats
    Timer {
        running:dash.visible && !!dash.player && ["home","music"].includes(dash.tab); interval:750
        repeat:true; triggeredOnStart:true
        onTriggered:dash.progress = dash.player?.position || 0
    }
    function pretty(s: string): string { return s.charAt(0).toUpperCase()+s.slice(1) }
    function stamp(d: date): string { return Qt.formatDate(d,"yyyy-MM-dd") }
    function percent(n: real): string { return n >= 0 ? (Math.round(n)+"%"):"—" }
    function gb(n: real): string { return n>=0?I18n.number(n,1)+" GiB":"—" }
    function rate(n: real): string {
        if (n<0) return "—"
        return n>1048576?I18n.number(n/1048576,1)+" MiB/s":Math.round(n/1024)+" KiB/s"
    }
    function time(t: real): string { return !Number.isFinite(t) || t<0 ? "–:––": Math.floor(t/60)+":"+String(Math.floor(t%60)).padStart(2,"0") }
    // Carry the actual record between its two seats. A stacked or reordered
    // view falls back to the normal crossfade rather than flying across text.
    property real recordPhase: 0
    property real recordAngle: 0
    readonly property bool canCarry: visible && motion && !compact && !side &&
        !homeFlick.interactive && !musicPage.interactive && musicColumn.order===0
    onCanCarryChanged: if (!canCarry && transfer) transfer.stop()
    NumberAnimation {
        id:transfer
        target:dash; property:"recordPhase"
        // A less front-loaded curve leaves a visible arc at slower frame rates.
        duration:dash.prefs.millis(265)
        easing.type:Easing.BezierSpline
        easing.bezierCurve:Motion.curve("expressiveEffects")
    }
    NumberAnimation on recordAngle {
        from:0; to:360; duration:17000; loops:Animation.Infinite
        running:dash.motion && dash.visible && (homeFlick.visible || musicPage.visible) && !!dash.player?.isPlaying
    }
    function carryRecord(name:string):void {
        const reversing=transfer.running
        transfer.stop()
        if (!canCarry || tools.page!=="dashboard" ||
            !((tab==="home" && name==="music") || (tab==="music" && name==="home"))) return
        if (!reversing) recordPhase=tab==="music"?1:0
        transfer.to=name==="music"?1:0
        transfer.start()
    }
    function select(name: string, pointer: bool): void {
        editing = false
        changingCity = false
        if (tab !== name) {
            carryRecord(name)
            const delta = tabs.findIndex(t=>t[0]===name) - tabs.findIndex(t=>t[0]===tab)
            direction = Math.abs(delta)>tabs.length/2 ? -Math.sign(delta) : Math.sign(delta)
            tab = name
        }
        if (name === "agenda") {calendar.selected = currentDay;planner?.show(currentDay)}
    }
    function jump(n: int): void {
        const pos = tabs.findIndex(o => o[0]===tab)
        select(tabs[(pos+tabs.length+n)%tabs.length][0],false)
    }
    function key(e: var): void {
        if (e.key === Qt.Key_Escape) {
            if (changingCity) { changingCity=false; tools.focusOverlay() }
            else if (editing) editing=false
            else if (hasFocus) tools.focusOverlay()
            else leave()
        } else if ([Qt.Key_Tab,Qt.Key_Backtab].includes(e.key)) {
            if (e.modifiers & Qt.ControlModifier) jump(e.key === Qt.Key_Backtab || (e.modifiers & Qt.ShiftModifier) ? -1 : 1)
            else e.accepted = false
        }
        else if (currentScroll?.interactive && [Qt.Key_Down,Qt.Key_Up,Qt.Key_PageUp,Qt.Key_PageDown].includes(e.key)) {
            const delta=([Qt.Key_Down,Qt.Key_PageDown].includes(e.key)?1:-1)*([Qt.Key_Up,Qt.Key_Down].includes(e.key)?80:401)
            currentScroll.contentY=Math.min(Math.max(0,currentScroll.contentHeight-currentScroll.height),Math.max(0,currentScroll.contentY+delta))
        }
        else if (e.key === Qt.Key_Right) jump(1)
        else if (e.key === Qt.Key_Left) jump(-1)
        else if (e.key === Qt.Key_Space && tab==="music") tools.action("toggle",false)
        else if (e.key >= Qt.Key_1 && e.key < Qt.Key_1+tabs.length) select(tabs[e.key-Qt.Key_1][0],false)
        else if (e.key === Qt.Key_E && tab==="home") editing = !editing
    }
    function addTask(): void {
        const text = taskInput.text.trim()
        if (!text || prefs.todos.length >= 300) return
        prefs.todos = prefs.todos.concat({ date:dayKey,name:text,done:false,uid:Date.now() })
        prefs.save()
        taskInput.clear()
        taskList.positionViewAtEnd()
    }
    function complete(task: var): void {
        prefs.toggleTask(task.uid)
    }
    function swap(first: int, second: int): void {
        const order = prefs.dashOrder.slice()
        const n=(second+3)%3
        const tmp=order[n];order[n]=order[first];order[first]=tmp
        prefs.dashOrder=order
        prefs.save()
    }
    function openDay(day: date): void { currentDay = day; select("agenda",true) }
    function moduleX(order: int): real { return columnMode?0:(compact?order%2:order)*364 }
    function moduleY(order: int): real { return columnMode?order*411:compact?Math.floor(order/2)*411:0 }
    function showFocused(item: Item): void {
        const scroll = currentScroll
        if (!scroll || !scroll.interactive) return
        let ancestor = item.parent
        while (ancestor && ancestor!==scroll.contentItem) ancestor=ancestor.parent
        if (!ancestor) return
        const top = item.mapToItem(ancestor,0,0).y
        const end = top+item.height
        if (top<scroll.contentY) scroll.contentY=Math.max(0,top-6)
        else if (end>scroll.contentY+scroll.height)
            scroll.contentY=Math.min(scroll.contentHeight-scroll.height,end-scroll.height+6)
    }
    function resetView(name: string): void {
        currentDay = new Date(now.getTime())
        taskInput.clear()
        for (const scroller of [homeFlick,agendaPage,musicPage,systemPage,weatherPage]) scroller.contentY=0
        calendar.selected=currentDay
        if (tab==="agenda") planner?.show(currentDay)
        select(name,false)
    }
    onVisibleChanged: if (!visible) {
        editing=false
        changingCity=false
    }

    component Copy: Text {
        property int size: 15
        property int weight: 530
        readonly property int resolvedWeight:dash.mac?Math.max(400,weight-25):weight
        font.family:dash.family; font.pixelSize:size; font.weight:resolvedWeight
        font.variableAxes:({"wght":resolvedWeight})
        textFormat: Text.PlainText
        color:dash.ink; verticalAlignment:Text.AlignVCenter
        maximumLineCount:1; elide:Text.ElideRight
    }
    component Glyph: Text {
        property int size: 22
        font.family:dash.symbolFamily; font.pixelSize:size; font.features:({"liga":1})
        textFormat:Text.PlainText; color:dash.accent
        verticalAlignment:Text.AlignVCenter; horizontalAlignment:Text.AlignHCenter
        Accessible.ignored:true
    }
    component Btn: Controls.AbstractButton {
        id: b
        property string symbol: ""
        property string title:text
        property bool active:false
        property bool plain:false
        property bool navigation:false
        property bool stacked:false
        property bool leading:false
        property bool accentMark:false
        property color tile:dash.chip
        property bool filled: active && (!navigation || dash.material || dash.ubuntu)
        property color foreground:filled ? dash.accentText : dash.ink
        property real labelWidth: stacked ? width-8 : 0
        property bool boxed: !plain && (dash.kde || dash.mac)
        property int iconSize:22
        implicitHeight: dash.kde?36:40
        implicitWidth: Math.max(implicitHeight,horizontal.implicitWidth+(text?27:10))
        padding:0
        hoverEnabled:true
        focusPolicy:Qt.StrongFocus
        Keys.onReturnPressed: click()
        Keys.onEnterPressed: click()
        Accessible.name:title
        onActiveFocusChanged:if(activeFocus)dash.showFocused(b)
        opacity:enabled?1:.43
        scale:enabled && down ? 0.97 : 1
        Behavior on scale { MotionNumber { prefs:dash.prefs; token:"elementMove"; base:115; curveName:"expressiveFastEffects" } }
        background:Rectangle {
            radius:Math.min(height/2,dash.buttonRadius)
            color:b.filled?dash.accent:b.active?(dash.mac && b.navigation ? (dash.dark ? "#55555d" : "#ffffff") : dash.chip):(b.plain?"transparent":b.tile)
            border.width:b.visualFocus?2:b.boxed || (dash.mac && b.active && b.navigation)?1:0
            border.color:b.visualFocus?(b.filled?dash.accentText:dash.accent):dash.border
            Rectangle { anchors.fill:parent;radius:parent.radius;color:b.filled?dash.accentText:dash.ink;opacity:b.down?.15:b.hovered?.08:0 }
        }
        contentItem:Item {
            Row {
                id:horizontal; visible:!b.stacked; spacing:6
                x: b.leading?12:(parent.width-width)/2
                anchors.verticalCenter:parent.verticalCenter
                Glyph { text:b.symbol; size:b.iconSize; color:b.foreground; visible:!!text; anchors.verticalCenter:parent.verticalCenter }
                Copy { text:b.text; color:b.foreground; size:14; weight:610; visible:!!text; anchors.verticalCenter:parent.verticalCenter }
            }
            Column {
                visible:b.stacked; spacing:0; anchors.centerIn:parent
                Glyph { anchors.horizontalCenter:parent.horizontalCenter;text:b.symbol;size:b.iconSize;color:b.active&&!b.filled?dash.accent:b.foreground }
                Copy { width:b.labelWidth;text:b.text;color:b.foreground;size:11;weight:600;horizontalAlignment:Text.AlignHCenter }
            }
            Rectangle {
                visible:b.active && b.accentMark
                x:b.leading?1:5
                y:b.leading?(parent.height-height)/2:parent.height-height-1
                width:b.leading?3:parent.width-10
                height:b.leading?17:2
                color:dash.accent;radius:1
            }
        }
        Controls.ToolTip.visible:hovered && !text && title.length>0
        Controls.ToolTip.text:title; Controls.ToolTip.delay:640
    }
    // The panel leads and its columns follow the saved reading order. This
    // uses the existing enter/exit clock; there are no delayed input timers.
    component HomeColumn: Item {
        id:column
        required property int order
        readonly property real delay:.09+.19*order
        readonly property real readiness:dash.motion ?
            Math.max(0,Math.min(1,(dash.tools.presence-delay)/(1-delay))) : 1
        x:dash.moduleX(order); y:dash.moduleY(order)
        width:354; height:401
        opacity:.12+.88*readiness
        transform:Translate {
            x: dash.side ? (dash.prefs.barEdge==="left"?-11:11)*(1-column.readiness) : 0
            y: dash.side ? 0 : (dash.bottomEdge || dash.prefs.panelPlace==="center"?14:-14)*(1-column.readiness)
        }
        Behavior on x {
            enabled:dash.editing && dash.motion
            MotionNumber { prefs:dash.prefs; token:"elementMove"; base:210; curveName:"standardDecel" }
        }
        Behavior on y {
            enabled:dash.editing && dash.motion
            MotionNumber { prefs:dash.prefs; token:"elementMove"; base:210; curveName:"standardDecel" }
        }
    }
    component Panel: Rectangle {
        radius:dash.cardRadius
        color:dash.surface
        border.width:dash.material?0:1
        border.color:dash.border
    }
    component Sheet: Flickable {
        id: pane
        required property string section
        readonly property bool activePage: dash.tab===section
        visible: opacity>0
        enabled: activePage
        opacity: activePage ? 1 : 0
        transform: Translate {
            x: dash.motion ? dash.direction*(pane.activePage?1:-1)*12*(1-pane.opacity) : 0
        }
        Behavior on opacity {
            enabled:dash.motion && dash.visible && dash.tools.page==="dashboard"
            MotionNumber { prefs:dash.prefs; token:"elementMove"; base: pane.activePage?160:115; curveName:"expressiveFastEffects" }
        }
    }
    component Detail: Sheet {
        id: detail
        default property alias cards: flow.data
        anchors.fill:parent;clip:true
        contentWidth:width;contentHeight:flow.implicitHeight
        boundsBehavior:Flickable.StopAtBounds
        interactive:contentHeight>height
        Controls.ScrollBar.vertical:Controls.ScrollBar { width:5;policy:detail.interactive?Controls.ScrollBar.AsNeeded:Controls.ScrollBar.AlwaysOff }
        Flow { id:flow;width:detail.width;spacing:10 }
    }
    component Meter: Item {
        id: meter
        required property real value
        required property string name
        required property string symbol
        required property color tone
        property bool big:false
        width:big?104:92; height:big?140:86
        Canvas {
            id: arc
            width:meter.big?96:53; height:width
            antialiasing:true
            anchors.horizontalCenter:parent.horizontalCenter
            property color tint:meter.tone
            property real progress:meter.value
            onProgressChanged:requestPaint()
            onTintChanged:requestPaint()
            onVisibleChanged:if(visible) requestPaint()
            onPaint:{
                const ctx=getContext("2d"), mid=width/2, r=mid-4
                ctx.reset()
                ctx.lineWidth=meter.big?8:6
                ctx.lineCap="round"
                ctx.beginPath();ctx.arc(mid,mid,r,0,2*Math.PI);ctx.strokeStyle=Qt.alpha(tint,.17);ctx.stroke()
                if(progress>0){
                    ctx.beginPath();ctx.arc(mid,mid,r,-Math.PI/2,(-.5+2*Math.min(progress,100)/100)*Math.PI)
                    ctx.strokeStyle=tint;ctx.stroke()
                }
            }
            Glyph { visible:!meter.big; anchors.centerIn:parent; text:meter.symbol; size:23; color:meter.tone }
            Copy { visible:meter.big; anchors.centerIn:parent;text:dash.percent(meter.value);size:24;weight:670 }
        }
        Copy {
            anchors.horizontalCenter:parent.horizontalCenter
            y:arc.height+(meter.big?13:8)
            text:meter.name+(meter.big?"":"  "+dash.percent(meter.value)); size:meter.big?18:14;weight:585
        }
    }
    component Tag: Item {
        id: tag
        property color tone:dash.accent
        property color foreground:dash.accentText
        required property string symbol
        implicitWidth:46; implicitHeight:46
        Repeater {
            model:dash.material?3:1
            Rectangle {
                required property int index
                color:dash.material?tag.tone:Qt.alpha(tag.tone,dash.dark?.23:.14)
                anchors.centerIn:parent; width:parent.width*.84; height:width
                rotation:dash.material?index*30+10:0
                radius:dash.material?width*.32:Math.min(width/2,dash.cardRadius)
            }
        }
        Glyph { anchors.centerIn:parent;text:tag.symbol;color:dash.material?tag.foreground:tag.tone;size:tag.width*.51 }
    }
    component Flip: Btn {
        required property int column
        required property int step
        symbol: dash.columnMode?(step<0?"arrow_upward":"arrow_downward"):(step<0?"arrow_back":"arrow_forward"); title:I18n.t("Mover coluna")
        onClicked:dash.swap(column,column+step)
    }
    component MediaControls: Row {
        id: controls
        property bool large:false
        spacing:large ? 20:12
        Btn { symbol:"skip_previous";enabled:!!dash.player && dash.player.canGoPrevious;title:I18n.t("Faixa anterior");plain:true;iconSize:controls.large?31:24;anchors.verticalCenter:parent.verticalCenter; onClicked:dash.tools.action("prev",true) }
        Btn {
            title:!dash.player?I18n.t("Abrir player"): dash.player.isPlaying?I18n.t("Pausar"):I18n.t("Reproduzir")
            symbol:dash.player?.isPlaying?"pause":"play_arrow"; active:true
            iconSize:controls.large?35:29
            width:controls.large?91:68; height:controls.large?65:48
            onClicked:dash.tools.action(dash.player?"toggle":"media",true)
        }
        Btn { symbol:"skip_next";enabled:!!dash.player && dash.player.canGoNext;title:I18n.t("Próxima faixa");plain:true;iconSize:controls.large?31:24;anchors.verticalCenter:parent.verticalCenter; onClicked:dash.tools.action("next",true) }
    }
    component Vinyl: Item {
        id: record
        property bool large: false
        Rectangle {
            anchors.fill:parent;radius:width/2;color:"#17151e"
            border.width:1;border.color:Qt.alpha(dash.accent,.4)
            Repeater {
                model:7
                Rectangle {
                    required property int index
                    anchors.centerIn:parent
                    width:parent.width*(.95-index*.052);height:width; radius:width/2;color:"transparent"
                    border.color:Qt.alpha(dash.theme.secondary,index%2 ? .14:.08)
                }
            }
            RoundedArt {
                anchors.centerIn:parent
                width:parent.width*.59;height:width;radius:width/2
                source:dash.art;sampleWidth:record.large?442:212
            }
            Rectangle { anchors.centerIn:parent;width:parent.width*.08;height:width;radius:width/2;color:"#161522";border.width:2;border.color:dash.accent }
            rotation:dash.recordAngle
        }
    }


    Rectangle {
        anchors.fill:parent
        color:dash.embedded?"transparent":"#2b070713"
        MouseArea { anchors.fill:parent; onClicked:dash.leave() }
    }
    Rectangle {
        id: board
        width:dash.boardWidth
        height:dash.columnMode?Math.max(284,dash.availableHeight/dash.factor):
            dash.compact?Math.max(275,Math.min(550,dash.availableHeight/dash.factor)):dash.normalHeight
        x:dash.leftPad + Math.max(0,dash.availableWidth-width*scale) *
            (dash.side ? (dash.prefs.barEdge==="left" ? 0 : 1) : .5)
        y:dash.topPad + Math.max(0,dash.availableHeight-height*scale) *
            (dash.embedded ? .5 : dash.columnMode ? 0 : dash.side || dash.prefs.panelPlace==="center" ? .5 : dash.bottomEdge ? 1 : 0)
        readonly property bool anchored: !dash.embedded && dash.tools.pointerOpen && dash.tools.triggerAnchor.valid
        readonly property var triggerShift: anchored ? dash.tools.triggerOffsetFor(x, y, width * scale, height * scale, 14) : null
        transformOrigin: board.anchored ? dash.tools.originFor(x, y, width * scale, height * scale, Item.TopLeft) : Item.TopLeft
        scale:dash.factor
        color:dash.embedded?"transparent":dash.boardFill
        border.width:dash.embedded?0:1; border.color:dash.border
        radius:dash.boardRadius
        topLeftRadius:dash.attached && dash.prefs.barEdge==="left"?5:radius
        bottomLeftRadius:topLeftRadius
        topRightRadius:dash.attached && dash.prefs.barEdge==="right"?5:radius
        bottomRightRadius:topRightRadius
        transform: Translate {
            x: board.anchored ? board.triggerShift.x * dash.tools.retreat :
                dash.side ? (dash.prefs.barEdge==="left"?-28:28)*dash.tools.retreat : 0
            y: dash.embedded ? 0 : board.anchored ? board.triggerShift.y * dash.tools.retreat :
                dash.side ? 0 : (dash.bottomEdge || dash.prefs.panelPlace==="center"?26:-26)*dash.tools.retreat
        }
        MouseArea { anchors.fill:parent; onClicked:dash.tools.focusOverlay() }
        Rectangle {
            visible: dash.kde || dash.mac || dash.ubuntu
            x:1; y:1; width:parent.width-2; height:dash.ubuntu?66:dash.kde?58:62
            topLeftRadius:board.topLeftRadius;topRightRadius:board.topRightRadius
            color:dash.kde?dash.surface:dash.ubuntu?Qt.tint(dash.rawBoard,Qt.alpha(dash.accent,dash.dark?.052:.035)):dash.chip
        }
        Row {
            x:22;y:dash.kde?12:17;spacing:dash.kde?10:13
            Rectangle {
                width:dash.kde?37:45;height:width;radius:dash.kde?5:dash.win?12:width/2;color:dash.chip
                RoundedArt { id:ava; anchors.fill:parent;radius:parent.radius;source:dash.host.avatar;sampleWidth:100 }
                Glyph { visible:!ava.ready; anchors.centerIn:parent;text:"person" }
            }
            Column {
                anchors.verticalCenter:parent.verticalCenter; spacing:2
                Copy {
                    width:dash.columnMode?145:dash.rail?440:245
                    text:dash.material?(dash.columnMode?I18n.t("Oi, ")+dash.host.user+"!":dash.greeting+", "+dash.host.user):
                        dash.mac?dash.host.user:dash.kde?I18n.t("Painel do dia"):dash.win?dash.pageTitle:I18n.t("Visão geral")
                    size:dash.rail?24:dash.mac?16:dash.ubuntu?20:17
                    weight:dash.mac?650:dash.win?680:620
                }
                Copy {
                    width:dash.columnMode?145:dash.rail?440:245
                    text:dash.mac?dash.pretty(dash.locale.toString(dash.now,I18n.t("dddd, d MMMM"))):
                        dash.material?dash.elapsed:dash.greeting+", "+dash.host.user
                    size:13;color:dash.faint
                }
            }
        }
        Rectangle {
            id:navSurface
            x:dash.rail || dash.kde || (dash.win && !dash.columnMode)?17:(parent.width-width)/2
            readonly property int railTop: 78
            y:dash.bottomNav?board.height-height-10:dash.rail?railTop:
                dash.material && !dash.compact && !dash.columnMode?12:dash.kde?61:70
            width:dash.rail?142:dash.kde && !dash.columnMode?parent.width-34:nav.width+(dash.ubuntu?18:14)
            height:dash.rail?Math.max(1,board.height-railTop-17):(dash.material || dash.bottomNav)?54:43
            radius:dash.embedded?0:dash.material?27:dash.kde?4:dash.mac?10:dash.ubuntu?19:9
            color:dash.kde || (dash.win && !dash.rail)?"transparent":dash.mac?dash.chip:
                dash.bottomNav?dash.deep:dash.surface
            border.width:dash.mac || dash.rail || dash.bottomNav?1:0
            border.color:dash.border
            Rectangle {
                visible:dash.kde
                x:0;y:parent.height-1;width:parent.width;height:1;color:dash.border
            }
            Grid {
                id:nav
                columns:dash.rail?1:5
                rowSpacing:dash.rail?5:0
                columnSpacing:dash.kde?2:dash.ubuntu?5:3
                x:dash.kde && !dash.columnMode ? 0 : (parent.width-width)/2
                y:dash.rail?9:(parent.height-height)/2
                Repeater {
                    model:dash.tabs
                    Btn {
                        required property var modelData
                        title:modelData[2]
                        active:dash.tab===modelData[0]
                        symbol:modelData[1]
                        text:dash.material?(active?title:""):(dash.columnMode && !dash.mac && !dash.ubuntu?"":title)
                        stacked:dash.mac || dash.bottomNav
                        leading:dash.rail
                        navigation:true
                        objectName: "dashboard-nav-" + modelData[0]
                        accentMark:dash.kde || dash.win
                        iconSize:dash.mac?18:dash.kde?17:20
                        width:dash.rail?130:dash.material?(active?Math.max(101,implicitWidth):49):
                            dash.columnMode?64:dash.bottomNav?83:dash.mac?83:dash.kde?108:108
                        height:dash.rail?43:dash.mac?37:dash.bottomNav?43:dash.kde?39:40
                        plain:true
                        onClicked:dash.select(modelData[0],true)
                    }
                }
            }
        }
        Row {
            spacing:7
            anchors.right:parent.right;anchors.rightMargin:19; y:dash.kde?13:19
            Btn {
                visible:dash.tab==="home"
                symbol:dash.editing?"check":"dashboard_customize";title:dash.editing?I18n.t("Concluir"):I18n.t("Organizar módulos")
                active:dash.editing
                onClicked:dash.editing=!dash.editing
            }
            Btn { symbol:"settings";title:I18n.t("Abrir configurações");onClicked:dash.tools.action("settings",true) }
            Btn { symbol:dash.embedded?"arrow_back":"close";title:dash.embedded?I18n.t("Voltar"):I18n.t("Fechar");onClicked:dash.leave() }
        }

        Item {
            id: sheets
            x:dash.rail?176:17
            y:dash.columnMode || (dash.material && dash.compact)?132:
                dash.rail || dash.bottomNav || dash.material?78:119
            width:board.width-x-17
            height:Math.max(1,board.height-y-(dash.bottomNav?72:17))
            Sheet {
                id:homeFlick
                anchors.fill:parent; section:"home"
                contentWidth:width;contentHeight:dash.columnMode?1223:dash.compact?812:401
                clip:true;interactive:contentHeight>height
                boundsBehavior:Flickable.StopAtBounds
                onInteractiveChanged:contentY=0
                Controls.ScrollBar.vertical:Controls.ScrollBar { width:5;policy:homeFlick.interactive?Controls.ScrollBar.AlwaysOn:Controls.ScrollBar.AlwaysOff }
                // Cada coluna permanece viva durante a troca, inclusive o calendário e a música.
                HomeColumn {
                    id: resources
                    order:dash.prefs.dashOrder.indexOf("resources")
                    Panel {
                        width:354;height:272
                        color:dash.deep
                        RoundedArt { anchors.fill:parent;source:dash.host.fileUrl(dash.host.activePath);radius:dash.cardRadius;sampleWidth:830;shade:.06 }
                        Rectangle {
                            anchors.fill:parent;radius:dash.cardRadius
                            gradient:Gradient {
                                GradientStop{position:0;color:"#02050510"}
                                GradientStop{position:.40;color:"#2506050e"}
                                GradientStop{position:1;color:"#ef090916"}
                            }
                        }
                        Rectangle {
                            x:14;y:14;height:34;width:os.implicitWidth+23;radius:18
                            color:"#db14131e"
                            Row {
                                id:os;spacing:7;anchors.centerIn:parent
                                Image { source:dash.host.fileUrl(dash.host.distro.logo);visible:status===Image.Ready;width:19;height:19;sourceSize.width:36;fillMode:Image.PreserveAspectFit }
                                Copy { text:dash.host.distro.name;width:Math.min(implicitWidth,230);size:14;color:"#f5f4ff";anchors.verticalCenter:parent.verticalCenter }
                            }
                        }
                        Btn { x:296;y:13;title:I18n.t("Trocar fundo");symbol:"wallpaper";tile:"#db14131e";foreground:"#f5f4ff";onClicked:dash.tools.action("wallpaper",true) }
                        Copy {
                            x:18;y:135; height:95; width:319
                            text:dash.prefs.minutes(dash.now)
                            fontSizeMode:Text.HorizontalFit;minimumPixelSize:42
                            size:81; weight:695;font.letterSpacing:-3.4
                            color:"#fff"
                        }
                        Copy {
                            x:24;y:226; width:313
                            text:dash.pretty(dash.locale.toString(dash.now,I18n.t("dddd, d 'de' MMMM")))
                            color:"#f2efff";size:18;weight:540
                        }
                    }
                    Panel {
                        width:354; height:119;y:282
                        color:dash.deep
                        Row {
                            x:21;spacing:14; anchors.verticalCenter:parent.verticalCenter
                            Tag { width:60;height:60;symbol:dash.weather.glyph;anchors.verticalCenter:parent.verticalCenter }
                            Column {
                                spacing:4; anchors.verticalCenter:parent.verticalCenter
                                Copy { width:191;text:dash.weather.place;weight:650;size:18 }
                                Copy { width:191;text:(dash.weather.available ? dash.weather.temperature+" · " : "")+dash.weather.description;size:15;color:dash.faint }
                            }
                        }
                        Btn { anchors.right:parent.right;anchors.rightMargin:15;anchors.verticalCenter:parent.verticalCenter; title:I18n.t("Tempo");symbol:"chevron_right";active:true;onClicked:dash.select("weather",true) }
                    }
                }

                HomeColumn {
                    id: calendarColumn
                    order:dash.prefs.dashOrder.indexOf("calendar")
                    Panel {
                        width:354;height:272
                        MonthView {
                            id: miniMonth
                            weekStarts:dash.prefs.setup.weekStarts
                            marked:dash.planner?.marks(selected) || ({})
                            anchors.fill:parent;anchors.margins:14
                            theme:dash;today:dash.now
                            dayRadius:dash.material?-1:dash.buttonRadius
                            onChosen:day=>dash.openDay(day)
                        }
                    }
                    Panel {
                        width:354;height:119;y:282
                        Row {
                            anchors.centerIn:parent;spacing:16
                            Meter { name:"CPU";value:stats.cpu;symbol:"memory";tone:dash.accent }
                            Meter { name:"RAM";value:stats.memory;symbol:"view_module";tone:dash.pink }
                            Meter { name:I18n.t("Disco");value:stats.disk;symbol:"deployed_code";tone:dash.secondary }
                        }
                        Controls.AbstractButton {
                            id:showSystem
                            anchors.fill:parent;hoverEnabled:true;focusPolicy:Qt.StrongFocus
                            Accessible.name:I18n.t("Abrir visão do sistema")
                            HoverHandler { cursorShape:Qt.PointingHandCursor }
                            onActiveFocusChanged:if(activeFocus)dash.showFocused(showSystem)
                            background:Rectangle {
                                radius:dash.cardRadius
                                color:showSystem.hovered?Qt.alpha(dash.ink,.04):"transparent"
                                border.width:showSystem.visualFocus?2:0;border.color:dash.accent
                            }
                            contentItem:Item {
                                Glyph { anchors.top:parent.top;anchors.right:parent.right;anchors.margins:9;text:"open_in_full";size:15 }
                            }
                            onClicked:dash.select("system",true)
                        }
                    }
                }
                HomeColumn {
                    id: musicColumn
                    order:dash.prefs.dashOrder.indexOf("music")
                    Panel {
                        width:354;height:204
                        color:Qt.tint(dash.surface,Qt.alpha(dash.pink,.14))
                        Vinyl { id:smallDisc; visible:!transfer.running; x:213;y:12;width:130;height:130 }
                        Tag { x:18;y:17;symbol:"graphic_eq";tone:dash.pink;width:40;height:40 }
                        Copy { x:20;y:73;width:190;size:23;weight:660;text:dash.song }
                        Copy { x:20;y:107;width:190;size:15;color:dash.faint;text:dash.artist }
                        MediaControls { x:14; y:140 }
                        Btn { x:292; y:146;symbol:"open_in_full";title:I18n.t("Expandir música");plain:true;onClicked:dash.select("music",true) }
                    }
                    Panel {
                        width:354; height:187;y:214
                        Tag { x:17;y:16;width:40;height:40;symbol:"list_alt";tone:dash.secondary }
                        Copy { x:70;y:25;text:I18n.t("Tarefas");size:19;weight:630 }
                        Copy { x:230;y:28; width:54;horizontalAlignment:Text.AlignRight;text:dash.done+" / "+dash.todayTasks.length; color:dash.faint }
                        Btn { x:296;y:17;symbol:"add";title:I18n.t("Nova tarefa"); active:true;onClicked:{ dash.openDay(dash.now); taskInput.forceActiveFocus() } }
                        Rectangle {
                            x:20;y:70;width:314;height:6;radius:4
                            color:dash.chip
                            Rectangle {
                                height:parent.height;radius:4;color:dash.accent
                                width:dash.todayTasks.length?parent.width*dash.done/dash.todayTasks.length:0
                            }
                        }
                        Column {
                            visible:!dash.todayTasks.length
                            anchors.horizontalCenter:parent.horizontalCenter
                            y:90
                            spacing:10
                            Copy { anchors.horizontalCenter:parent.horizontalCenter; text:I18n.t("Sem tarefas para hoje"); color:dash.faint;size:14 }
                            Btn { anchors.horizontalCenter:parent.horizontalCenter; text:I18n.t("Ver agenda");symbol:"calendar_month";onClicked:dash.openDay(dash.now) }
                        }
                        Column {
                            x:15;y:86;spacing:4
                            Repeater {
                                model:dash.todayTasks.slice(0,2)
                                TaskRow { required property var modelData; task:modelData; width:324;height:40 }
                            }
                        }
                    }
                }
                Repeater {
                    model:dash.editing?3:0
                    Rectangle {
                        required property int index
                        width:354; height:401;x:dash.moduleX(index);y:dash.moduleY(index)
                        radius:dash.cardRadius;color:"#8c080913"
                        border.width:2;border.color:dash.accent
                        MouseArea { anchors.fill:parent }
                        Row {
                            anchors.centerIn:parent;spacing:8
                            Flip { column:index;step:-1; active:true }
                            Btn { title:I18n.t("Concluir");text:I18n.t("Pronto");onClicked:dash.editing=false }
                            Flip { column:index;step:1;active:true }
                        }
                    }
                }
            }


            Detail {
                id:agendaPage
                section:"agenda"
                Panel {
                    width:449;height:401
                    MonthView {
                        id:calendar
                        weekStarts:dash.prefs.setup.weekStarts
                        marked:dash.planner?.marks(selected) || ({})
                        anchors.fill:parent;anchors.margins:24
                        theme:dash;today:dash.now
                        dayRadius:dash.material?-1:dash.buttonRadius
                        onChosen:d=>dash.currentDay=d
                    }
                }
                Panel {
                    width:623;height:401
                    color:dash.deep
                    Copy { x:24;y:22;size:25;weight:650;width:445;text:dash.pretty(dash.locale.toString(dash.currentDay,I18n.t("dddd, d 'de' MMMM"))) }
                    Btn { x:504;y:17;width:98; text:I18n.t("Hoje");onClicked:dash.openDay(dash.now) }
                    Rectangle {
                        x:18;y:75;width:587;height:57;radius:dash.material?28:dash.buttonRadius;color:dash.surface
                        border.width:taskInput.activeFocus?2:dash.kde || dash.mac?1:0
                        border.color:taskInput.activeFocus?dash.accent:dash.border
                        Controls.TextField {
                            id:taskInput;x:14;y:1;width:507;height:55
                            font.family:dash.family; font.pixelSize:17
                            background:Item {}
                            Accessible.name:I18n.t("Adicionar uma tarefa")
                            placeholderText:dash.prefs.todos.length>=300?I18n.t("Limite de tarefas atingido"):I18n.t("Adicionar uma tarefa")
                            placeholderTextColor:dash.faint
                            color:dash.ink; selectionColor: dash.accent; selectedTextColor: dash.accentText
                            maximumLength:180
                            onActiveFocusChanged:if(activeFocus)dash.showFocused(taskInput)
                            onAccepted:dash.addTask()
                            Keys.onEscapePressed:dash.tools.focusOverlay()
                        }
                        Btn { x:537;y:8;title:I18n.t("Adicionar");symbol:"add";active:true;enabled:!!taskInput.text.trim() && dash.prefs.todos.length<300;onClicked:dash.addTask() }
                    }
                    ListView {
                        id:taskList
                        x:18;y:149;width:587;height:232;spacing:5;clip:true
                        model:dash.events.concat(dash.tasks)
                        Controls.ScrollBar.vertical:Controls.ScrollBar { width:5 }
                        header:Copy {
                            visible:!!text;width:580;height:visible?32:0;color:dash.faint
                            text:dash.planner?.status || "";size:14
                        }
                        delegate:Loader {
                            id:appointment
                            required property var modelData
                            readonly property bool meeting:modelData.allDay!==undefined
                            width:582;height:meeting?58:49
                            sourceComponent:meeting?showEvent:showTask
                            Component {id:showTask;TaskRow {task:appointment.modelData;removable:true}}
                            Component {
                                id:showEvent
                                Rectangle {
                                    radius:dash.buttonRadius;color:dash.surface
                                    readonly property var entry:appointment.modelData
                                    readonly property string where:dash.prefs.setup.calendarLocation?entry.location:""
                                    readonly property string startTime:dash.planner.timeOf(entry,dash.dayKey)
                                    Accessible.role:Accessible.StaticText
                                    Accessible.name:[startTime,entry.title,where].filter(Boolean).join(" · ")
                                    Copy {
                                        x:12;width:98;height:parent.height
                                        text:parent.startTime;color:dash.accent;size:14;weight:665
                                    }
                                    Rectangle {x:108;y:11;width:3;height:36;color:dash.accent;radius:2}
                                    Copy {
                                        x:124;y:parent.where?7:0;width:439;height:parent.where?23:58
                                        text:parent.entry.title;size:16;weight:605
                                    }
                                    Copy {x:124;y:31;width:439;height:18;color:dash.faint;size:13;text:parent.where}
                                    HoverHandler {id:inspect}
                                    Controls.ToolTip.visible:inspect.hovered
                                    Controls.ToolTip.delay:530
                                    Controls.ToolTip.text:[entry.date,entry.start,entry.end,entry.title,where].filter(Boolean)
                                        .join("  ·  ").replace(/&/g,"&amp;").replace(/</g,"&lt;")
                                }
                            }
                        }
                        Column {
                            visible:!dash.tasks.length && !dash.events.length
                            anchors.centerIn:parent;spacing:13
                            Tag { anchors.horizontalCenter:parent.horizontalCenter;symbol:"done_all";width:60;height:60 }
                            Copy { text:I18n.t("Seu dia está livre");size:19;weight:620 }
                        }
                    }
                }
            }
            Detail {
                id:musicPage
                section:"music"
                Panel {
                    id:album
                    width:405;height:401;color:dash.deep
                    RoundedArt { anchors.fill:parent;source:dash.art;radius:dash.cardRadius;shade:.30 }
                    Vinyl {
                        // Only this small visual crosses the sheets. No screenshot,
                        // frozen input surface or duplicate running spindle.
                        // Keep the same scene parent during a carry. On a normal
                        // tab switch the record still follows the music sheet.
                        parent:dash.canCarry?sheets:album
                        visible:!dash.canCarry || transfer.running || musicPage.visible
                        opacity:dash.canCarry && !transfer.running ? musicPage.opacity : 1
                        width:333;height:width;large:true
                        readonly property real shrink:transfer.running?1-dash.recordPhase:0
                        scale:1-(1-smallDisc.width/width)*shrink
                        x:(album.width-width)/2 + (smallDisc.x+smallDisc.width/2-album.width/2)*shrink +
                            (dash.canCarry && !transfer.running ? dash.direction*(musicPage.activePage?1:-1)*12*(1-opacity) : 0)
                        y:(album.height-height)/2 + (smallDisc.y+smallDisc.height/2-album.height/2)*shrink
                        z:transfer.running?2:0
                    }
                }
                Panel {
                    width:667;height:401
                    Row {
                        x:24;y:22;spacing:13
                        Tag {symbol:"music_note";tone:dash.pink}
                        Copy { width:527; text:dash.player?.identity || I18n.t("Música e vídeo"); size:18;weight:620;anchors.verticalCenter:parent.verticalCenter }
                    }
                    Copy { x:32;y:104;width:602;text:dash.song;size:36;weight:670 }
                    Copy { x:32;y:156;width:602;text:dash.player?dash.artist:I18n.t("Abra um player para controlar a reprodução aqui.");size:18;color:dash.faint }
                    Controls.Slider {
                        id:seek
                        x:23;y:206;width:621;height:46
                        Accessible.name:I18n.t("Posição da música")
                        enabled:!!dash.player?.canSeek && to>0
                        from:0;to:Math.max(1,dash.player?.length ?? 1); value:dash.progress
                        onMoved:if (dash.player) dash.player.position=value
                        background:Rectangle {
                            x:seek.leftPadding;width:seek.availableWidth
                            height:dash.win || dash.kde ? 5 : dash.material?12:7
                            radius:height/2;anchors.verticalCenter:parent.verticalCenter;color:dash.chip
                            Rectangle { width:parent.width*seek.visualPosition;height:parent.height;radius:parent.radius;color:dash.accent }
                        }
                        handle:Rectangle {
                            x:seek.leftPadding+seek.visualPosition*(seek.availableWidth-width)
                            anchors.verticalCenter:parent.verticalCenter
                            width:dash.material?8:dash.win?19:15;height:dash.material?29:width
                            radius:height/2;color:dash.accent
                            border.width:seek.visualFocus?2:dash.win?1:0
                            border.color:dash.accentText
                        }
                        onActiveFocusChanged:if(activeFocus)dash.showFocused(seek)
                    }
                    Copy { x:31;y:254;color:dash.faint; text:dash.time(dash.progress) }
                    Copy { anchors.right:parent.right;anchors.rightMargin:31;y:254;color:dash.faint; text:dash.time(dash.player?.length ?? -1) }
                    MediaControls { anchors.horizontalCenter:parent.horizontalCenter;y:294;large:true }
                }
            }
            Detail {
                id:systemPage
                section:"system"
                Panel {
                    width:646;height:401
                    color:dash.deep
                    Row {
                        x:23;y:22;spacing:14
                        Tag {symbol:"memory"}
                        Column {
                            anchors.verticalCenter:parent.verticalCenter
                            Copy { text:stats.cpuName || I18n.t("Processador");size:18;weight:600;width:518 }
                            Copy { text:dash.elapsed;size:14;color:dash.faint }
                        }
                    }
                    Copy { x:26;y:93;text:dash.percent(stats.cpu);size:61;weight:680;color:dash.accent }
                    Copy { anchors.right:parent.right;anchors.rightMargin:26;y:129; text:stats.temperature>0?Math.round(stats.temperature)+"°C":"CPU";size:22;weight:610 }
                    Canvas {
                        id:lineChart
                        x:26;y:177;width:594;height:156
                        property var points:stats.history
                        property color main:dash.accent
                        onPointsChanged:if(visible)requestPaint()
                        onMainChanged:if(visible)requestPaint()
                        onVisibleChanged:if(visible)requestPaint()
                        onPaint:{
                            const ctx=getContext("2d")
                            ctx.reset()
                            ctx.lineWidth=1;ctx.strokeStyle=Qt.alpha(dash.ink,.14)
                            for(let row=0;row<=4;row++){
                                const y=(height-2)*row/4+1
                                ctx.beginPath();ctx.moveTo(0,y);ctx.lineTo(width,y);ctx.stroke()
                            }
                            const points=stats.history
                            const n=points.length
                            if(!n)return
                            for(const field of ["memory","cpu"]){
                                const color=field==="cpu"?dash.accent:dash.pink
                                ctx.strokeStyle=color;ctx.fillStyle=color;ctx.lineWidth=3;ctx.lineCap="round"
                                ctx.beginPath()
                                let x=0,y=0
                                for(let i=0;i<n;++i){
                                    x=5+(width-10)*i/Math.max(10,n-1)
                                    y=height-6-(height-12)*Math.max(0,points[i][field])/100
                                    if(i===0)ctx.moveTo(x,y)
                                    else ctx.lineTo(x,y)
                                }
                                ctx.stroke()
                                ctx.beginPath();ctx.arc(x,y,4,0,2*Math.PI);ctx.fill()
                            }
                        }
                    }
                    Row {
                        x:26;y:353;spacing:21
                        Copy { text:"●  CPU";color:dash.accent }
                        Copy { text:I18n.t("●  Memória");color:dash.pink }
                        Copy { text:stats.history.length>1?I18n.t("Amostras recentes"):I18n.t("Coletando amostras");color:dash.faint }
                    }
                }
                Column {
                    spacing:10
                    Panel {
                        width:426;height:248
                        Row {
                            anchors.centerIn:parent; spacing:23
                            Repeater {
                                model:[{name:I18n.t("Memória"),value:stats.memory,used:stats.memoryUsed,total:stats.memoryTotal,tone:dash.pink},
                                       {name:I18n.t("Disco"),value:stats.disk,used:stats.diskUsed,total:stats.diskTotal,tone:dash.accent}]
                                Column {
                                    required property var modelData
                                    width:170;spacing:5
                                    Meter { big:true;value:parent.modelData.value;name:parent.modelData.name;tone:parent.modelData.tone;symbol:"memory";anchors.horizontalCenter:parent.horizontalCenter }
                                    Copy { text:dash.gb(parent.modelData.used);size:19;weight:655;anchors.horizontalCenter:parent.horizontalCenter }
                                    Copy { text:I18n.t("de ")+dash.gb(parent.modelData.total);size:14;color:dash.faint;anchors.horizontalCenter:parent.horizontalCenter }
                                }
                            }
                        }
                    }
                    Panel {
                        width:426;height:143
                        Row {
                            anchors.centerIn:parent; spacing:8
                            Repeater {
                                model:[["download",I18n.t("Recebendo"),stats.down],["upload",I18n.t("Enviando"),stats.up]]
                                Column {
                                    required property var modelData
                                    width:192;spacing:9
                                    Glyph { text:parent.modelData[0];size:26;anchors.horizontalCenter:parent.horizontalCenter }
                                    Copy { text:dash.rate(parent.modelData[2]);size:20;weight:620;anchors.horizontalCenter:parent.horizontalCenter }
                                    Copy { text:parent.modelData[1];color:dash.faint;anchors.horizontalCenter:parent.horizontalCenter }
                                }
                            }
                        }
                    }
                }
            }


            Detail {
                id:weatherPage
                section:"weather"
                Panel {
                    width:400;height:401;color:dash.deep
                    Copy { x:24;y:23;width:305;text:dash.weather.place;size:25;weight:635 }
                    Btn { x:340;y:17;symbol:"edit";title:I18n.t("Trocar cidade");onClicked:{ dash.changingCity=!dash.changingCity;if(dash.changingCity){ dash.weather.error=""; locationInput.forceActiveFocus() } } }
                    Column {
                        visible:!dash.changingCity;anchors.horizontalCenter:parent.horizontalCenter;y:86;spacing:10
                        Tag { symbol:dash.weather.glyph;width:106;height:106;anchors.horizontalCenter:parent.horizontalCenter }
                        Copy { text:dash.weather.temperature;size:56;weight:715;anchors.horizontalCenter:parent.horizontalCenter }
                        Copy { text:dash.weather.description;size:18;anchors.horizontalCenter:parent.horizontalCenter }
                        Btn {
                            anchors.horizontalCenter:parent.horizontalCenter
                            text:dash.weather.busy?I18n.t("Buscando…"):dash.weather.available?I18n.t("Atualizar"):I18n.t("Buscar previsão");symbol:"refresh"
                            active:true;enabled:!dash.weather.busy;onClicked:dash.weather.refresh()
                        }
                    }
                    Column {
                        x:18;y:77;spacing:8;visible:dash.changingCity
                        Rectangle {
                            color:dash.surface;width:364;height:50;radius:dash.material?25:dash.buttonRadius
                            border.width:locationInput.activeFocus?2:dash.kde || dash.mac?1:0
                            border.color:locationInput.activeFocus?dash.accent:dash.border
                            Controls.TextField {
                                id: locationInput;x:11;y:1;width:295;height:47;background:Item {}
                                font.family:dash.family;font.pixelSize:17
                                Accessible.name:I18n.t("Buscar cidade")
                                color:dash.ink;placeholderText:I18n.t("Buscar cidade");placeholderTextColor:dash.faint
                                onActiveFocusChanged:if(activeFocus)dash.showFocused(locationInput)
                                onAccepted:if(!(dash.weather.busy && dash.weather.finding))dash.weather.search(text)
                                Keys.onEscapePressed:{ dash.changingCity=false;dash.tools.focusOverlay() }
                            }
                            Btn { x:309;y:5;symbol:"search";title:I18n.t("Buscar");active:true;enabled:!(dash.weather.busy && dash.weather.finding);onClicked:dash.weather.search(locationInput.text) }
                        }
                        Repeater {
                            model:dash.weather.result
                            Controls.AbstractButton {
                                id:city
                                required property var modelData
                                width:364;height:48;hoverEnabled:true
                                focusPolicy:Qt.StrongFocus
                                text:[modelData.name,modelData.admin1,modelData.country].filter(x=>x).join(", ")
                                Accessible.name:text
                                onActiveFocusChanged:if(activeFocus)dash.showFocused(city)
                                background:Rectangle {
                                    color:city.hovered?dash.chip:dash.surface;radius:dash.buttonRadius
                                    border.width:city.visualFocus?2:1;border.color:city.visualFocus?dash.accent:dash.border
                                }
                                contentItem:Copy { text:city.text; leftPadding:13;rightPadding:10 }
                                onClicked:{ if(dash.weather.pick(modelData)){ dash.changingCity=false; dash.tools.focusOverlay() } }
                            }
                        }
                        Copy { width:340; text:I18n.t(dash.weather.error);color:dash.pink }
                    }
                }
                Panel {
                    width:672;height:401
                    Copy { x:24;y:22;text:I18n.t("Previsão de 5 dias");weight:650;size:22 }
                    Column {
                        visible:!dash.weather.available;anchors.centerIn:parent;spacing:15
                        Glyph { text:"partly_cloudy_day";size:55;anchors.horizontalCenter:parent.horizontalCenter }
                        Copy { text:I18n.t("Tempo em ")+dash.weather.place; size:23;weight:655;anchors.horizontalCenter:parent.horizontalCenter }
                        Copy { text:I18n.t("Busca manual por cidade, sem usar o GPS.");color:dash.faint;anchors.horizontalCenter:parent.horizontalCenter }
                    }
                    Row {
                        visible:dash.weather.available;spacing:7;y:80;x:20
                        Repeater {
                            model:dash.weather.available?dash.weather.data.daily.time:[]
                            Rectangle {
                                id: forecast
                                required property int index
                                required property string modelData
                                readonly property var day:dash.weather.data.daily
                                readonly property bool today:modelData===dash.stamp(dash.now)
                                width:121;height:228;radius:dash.cardRadius;color:today?dash.deep:dash.chip
                                Column {
                                    anchors.centerIn:parent;spacing:13
                                    Copy {
                                        anchors.horizontalCenter:parent.horizontalCenter
                                        text:forecast.today ? I18n.t("Hoje") :
                                            dash.pretty(dash.locale.toString(new Date(forecast.modelData+"T12:00:00"),"ddd d"))
                                        size:17;weight:610
                                    }
                                    Glyph { anchors.horizontalCenter:parent.horizontalCenter;text:dash.weather.symbol(forecast.day.weather_code[forecast.index],true);size:39 }
                                    Copy { anchors.horizontalCenter:parent.horizontalCenter;text:dash.weather.degrees(forecast.day.temperature_2m_max[forecast.index],true);size:24;weight:655 }
                                    Copy { anchors.horizontalCenter:parent.horizontalCenter;text:dash.weather.degrees(forecast.day.temperature_2m_min[forecast.index],true);color:dash.faint }
                                    Copy { anchors.horizontalCenter:parent.horizontalCenter;text:(forecast.day.precipitation_probability_max[forecast.index]??0)+"%";color:dash.accent }
                                }
                            }
                        }
                    }
                    Copy {
                        x:25;y:332;size:15;color:dash.pink;width:620
                        text:I18n.t(dash.weather.error) || (!dash.weather.available?"": I18n.t("Umidade  ")+dash.weather.data.current.relative_humidity_2m+I18n.t("%   ·   Vento  ")+dash.weather.wind)
                    }
                    Copy { x:25;y:362;color:dash.faint;size:13;text:"Open-Meteo"+(dash.weather.available?"   ·   "+I18n.t("Atualizado em %1 às %2", [dash.locale.toString(new Date(dash.weather.data.received),I18n.t("dd/MM")), dash.prefs.minutes(new Date(dash.weather.data.received))]):"") }
                    Btn { x:604;y:341;symbol:"open_in_new";title:"Open-Meteo";plain:true;onClicked:Qt.openUrlExternally("https://open-meteo.com/") }
                }
            }
        }
    }
    component TaskRow: Rectangle {
        id: line
        required property var task
        property bool removable:false
        radius:dash.material?16:dash.buttonRadius;color:line.removable?dash.surface:"transparent"
        Btn {
            x:3;anchors.verticalCenter:parent.verticalCenter;symbol:line.task.done?"check_circle":"radio_button_unchecked"
            foreground:line.task.done?dash.accent:dash.ink;plain:true
            title:line.task.done?I18n.t("Marcar como pendente"):I18n.t("Concluir")
            onClicked:dash.complete(line.task)
        }
        Copy {
            x:49;anchors.verticalCenter:parent.verticalCenter
            width:line.width-(line.removable?105:62);text:line.task.name
            font.strikeout:line.task.done;color:line.task.done?dash.faint:dash.ink
        }
        Btn {
            anchors.right:parent.right;anchors.rightMargin:6;anchors.verticalCenter:parent.verticalCenter
            symbol:"delete";title:I18n.t("Excluir tarefa");plain:true;visible:line.removable
            onClicked:{ dash.prefs.todos=dash.prefs.todos.filter(t=>t.uid!==line.task.uid); dash.prefs.save() }
        }
    }
}
