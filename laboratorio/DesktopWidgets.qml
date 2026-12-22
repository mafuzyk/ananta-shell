pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Controls as Controls
import Quickshell
import "Looks.js" as Looks
import "EditorHistory.js" as History

Item {
    id: wall
    required property var host
    property var output: host.output
    required property var theme
    readonly property var prefs: host.profile
    readonly property var weather: host.weather
    readonly property var player: host.tools.player
    readonly property date now: host.now
    readonly property var desk:host.desk
    readonly property var stats:host.stats
    readonly property bool free:prefs.widgetLayout==="canvas"
    readonly property bool varied:prefs.widgetTone==="varied"
    readonly property bool glass:prefs.widgetGlass===true
    readonly property color glassTint: Qt.tint(Qt.tint(theme.base,Qt.alpha(theme.colors.surface_container_highest,.34)),Qt.alpha("#ffffff",.06))
    readonly property color surface: glass ?
        Qt.alpha(glassTint,Math.max(.34,Math.min(.78,prefs.widgetAlpha/100*.82))) :
        Qt.alpha(prefs.widgetTone==="subtle"?Qt.darker(theme.base,1.8):
        varied?Qt.darker(theme.base,1.36):free?Qt.tint(theme.base,Qt.alpha(theme.colors.surface,.1)):theme.base,prefs.widgetAlpha/100)
    readonly property color alternate: varied?Qt.alpha(Qt.tint(theme.colors.surface,Qt.alpha(theme.secondary,.25)),prefs.widgetAlpha/100):surface
    readonly property color warm: varied?Qt.alpha(Qt.tint(theme.colors.surface,Qt.alpha(theme.tertiary,.34)),prefs.widgetAlpha/100):surface
    readonly property color figure:varied?theme.accent:theme.ink
    readonly property color inset: Qt.alpha(Qt.darker(theme.base,1.75),.50)
    property bool editing:false
    signal placementFinished()
    property var draft: ({})
    property var history: History.create({})
    property var picked:null
    readonly property var placements:editing?draft:prefs.positions
    readonly property var fixedTiles:[calendarTile,timeTile,identityTile,weatherTile,playerTile,statTile,timerTile,cityTile,portraitTile,fileTile,noteTile,taskTile]
    property var addedTiles:[]
    readonly property var tiles:fixedTiles.concat(addedTiles)
    readonly property var extras: (editing || prefs.widgetsVisible) ? prefs.extraWidgets || [] : []
    readonly property var slots: {
        if (!extras.length) return ({})
        const fixed=fixedTiles.filter(t=>t.visible).map(t=>({
            x:t.x-leftEdge,y:t.y-topEdge,w:t.width*t.scale,h:t.height*t.scale
        }))
        return Looks.placeWidgets(extras,placements,fixed,areaWidth,areaHeight,ratio)
    }
    readonly property real leftEdge: prefs.reservedAt("left",output)
    readonly property real topEdge: prefs.reservedAt("top",output)
    readonly property real areaWidth: Math.max(1, width - leftEdge - prefs.reservedAt("right",output))
    readonly property real areaHeight: Math.max(1, height - topEdge - prefs.reservedAt("bottom",output))
    readonly property real ratio:Math.max(.16,free?Math.min(areaWidth/prefs.canvasWidth,areaHeight/prefs.canvasHeight)*prefs.widgetScale/100:Math.min(areaWidth/1920,areaHeight/693)*prefs.widgetScale/100)
    readonly property real nearX:leftEdge+24*ratio
    readonly property real farX:leftEdge+areaWidth-24*ratio
    readonly property bool column:prefs.widgetLayout==="column"
    readonly property bool centered:prefs.widgetLayout==="center"
    readonly property real half:height/2
    function dimensions(key:string):var {return Looks.tileSize(key,prefs)}
    function editPosition(id:string,px:real,py:real,zoom:real):void {
        if (!id || !Number.isFinite(px) || !Number.isFinite(py) || !Number.isFinite(zoom)) return
        const next=Object.assign({},draft)
        next[id]={x:Math.max(0,Math.min(1,px)),y:Math.max(0,Math.min(1,py)),zoom:Math.max(.5,Math.min(1.6,zoom))}
        if (!prefs.visualBase) history=History.record(history,next)
        draft=next
    }
    function selectNext(delta:int):void {
        const items=tiles.filter(t=>t.visible)
        if (!items.length) return
        picked=items[(items.indexOf(picked)+delta+items.length)%items.length]
    }
    function reset():void {draft=Object.assign({},prefs.positions);history=History.create(draft);picked=null}
    function clearDraft():void {draft={};history=History.create(draft);picked=null}
    function undo():void {const next=History.undo(history);history=next;draft=next.current}
    function redo():void {const next=History.redo(history);history=next;draft=next.current}
    function publish():void {prefs.positions=draft;prefs.widgetsVisible=true;prefs.save();history=History.create(draft)}
    readonly property color textColor: Qt.lighter(theme.ink,1.06)
    readonly property bool covered: !editing && (!host.desktopMode || host.tools.output === output) && ["dashboard","layout"].includes(host.tools.page)
    property real wallpaperProgress:1
    readonly property bool hidden: !editing && (!prefs.widgetsVisible || prefs.swapping || wallpaperProgress<.36)
    enabled: !covered && !hidden
    opacity: enabled?1:0
    Behavior on opacity {
        enabled:wall.prefs.motion && !wall.editing
        NumberAnimation {
            duration:wall.enabled?220:105
            easing.type:wall.enabled?Easing.OutCubic:Easing.InCubic
        }
    }
    function title(value: string): string { return value.charAt(0).toUpperCase()+value.slice(1) }
    function show(key: string): void { host.tools.fromScreen(key,output) }
    component Label: Text {
        property int size:16
        property int weight:555
        font.family:wall.theme.family; font.pixelSize:size; font.weight:weight
        font.variableAxes:({"wght":weight})
        verticalAlignment:Text.AlignVCenter; elide:Text.ElideRight; maximumLineCount:1
        textFormat:Text.PlainText;color:wall.textColor
    }
    component Icon: Text {
        property int size:25
        font.family:wall.theme.symbolFamily;font.features:({"liga":1});font.pixelSize:size
        color:wall.theme.accent
        verticalAlignment:Text.AlignVCenter; horizontalAlignment:Text.AlignHCenter
        Accessible.ignored:true
    }
    component Badge: Item {
        id: stamp
        property string icon
        implicitWidth:49;implicitHeight:49
        Repeater {
            model:3
            Rectangle {
                required property int index
                width:parent.width*.84;height:width;radius:width*.33
                color:wall.theme.accent;rotation:index*30+14
                anchors.centerIn:parent
            }
        }
        Icon { text:stamp.icon;size:stamp.width*.51;color:wall.theme.accentText;anchors.centerIn:parent }
    }
    component Cover: Rectangle {
        id:cover
        radius:Math.min(30,wall.theme.curve);color:wall.surface
        border.width:wall.glass ? 1 : 0
        border.color:wall.glass ? Qt.alpha("#ffffff",wall.varied ? .30 : .22) : "transparent"
        Rectangle {
            anchors.fill:parent;radius:cover.radius;visible:wall.glass
            color:"transparent"
            gradient:Gradient {
                GradientStop {position:0;color:Qt.alpha("#ffffff",.16)}
                GradientStop {position:.42;color:Qt.alpha("#ffffff",.035)}
                GradientStop {position:1;color:Qt.alpha("#000000",.14)}
            }
            Rectangle {
                anchors.left:parent.left;anchors.right:parent.right;anchors.top:parent.top
                anchors.leftMargin:cover.radius;anchors.rightMargin:cover.radius
                y:1;height:1;color:Qt.alpha("#ffffff",.34)
            }
        }
    }
    component Trigger: MouseArea {
        property string action
        cursorShape:Qt.PointingHandCursor
        onClicked:wall.show(action)
    }
    Rectangle {
        anchors.fill:parent;visible:wall.prefs.frameDepth(wall.output)>0 && !wall.host.desktopMode
        color:"transparent";border.width:wall.prefs.frameSize;border.color:wall.theme.frameColor
        z:10
    }
    Row {
        id: equalizer
        objectName: "desktop-visualizer"
        readonly property var input: wall.prefs.visualizer && wall.player?.isPlaying !== false
            ? wall.host.audioTrail : []
        property var levels: []
        property bool sounding: false
        readonly property bool present: sounding || opacity > 0
        visible: present
        opacity: sounding ? .76 : 0
        Accessible.ignored: true
        anchors.horizontalCenter:parent.horizontalCenter
        anchors.bottom:parent.bottom;anchors.bottomMargin:wall.prefs.showFrame?wall.prefs.frameSize:0
        height:110*wall.ratio;spacing:Math.max(1,4*wall.ratio)

        // PipeWire prepends a peak every 55 ms. Pause unloads the monitor,
        // whereas a silent stream keeps sending zeros with old peaks behind.
        function updateLevels(): void {
            if (!input.length) {
                silence.stop()
                sounding = false
            } else if (input[0] > .01) {
                silence.stop()
                let n = input.length
                while (n > 1 && input[n-1] <= .01) --n
                levels = n === input.length ? input : input.slice(0,n)
                sounding = true
            } else if (sounding && !silence.running) silence.start()
        }
        Component.onCompleted: updateLevels()
        onInputChanged: updateLevels()
        onPresentChanged: if (!present) levels = []
        Timer {
            id: silence
            interval: 180
            onTriggered: equalizer.sounding = false
        }
        // Keep the last audible shape until the actual end of the fade.
        // A quick resume reverses it from the current opacity.
        Behavior on opacity {
            enabled: wall.prefs.motion
            NumberAnimation {
                duration: wall.prefs.millis(equalizer.sounding ? 300 : 280)
                easing.type: Easing.InOutSine
            }
        }
        Repeater {
            model: equalizer.present ? 120 : 0
            Rectangle {
                required property int index
                // Spread the short startup history over the whole width,
                // instead of revealing one new bar per audio sample.
                readonly property real level: {
                    const samples = equalizer.levels
                    if (!samples.length) return 0
                    const position = index * (samples.length-1) / 119
                    const a = Math.floor(position), b = Math.ceil(position)
                    return samples[a] + (samples[b]-samples[a]) * (position-a)
                }
                width:Math.max(2,(wall.width-120*equalizer.spacing)/120);radius:width/2
                bottomLeftRadius:0;bottomRightRadius:0
                color:index%3===0?wall.theme.tertiary:wall.theme.accent
                height:level * equalizer.height
                y:equalizer.height-height
                Behavior on height {
                    enabled: wall.prefs.motion && equalizer.sounding
                    NumberAnimation {duration:wall.prefs.millis(75); easing.type:Easing.OutCubic}
                }
            }
        }
    }
    component Tile:WidgetFrame {
        canvas:wall
        readonly property var bounds:wall.dimensions(widgetId)
        property Component body
        Loader { anchors.fill:parent; active:parent.visible && !!parent.body; sourceComponent:parent.body }
        width:bounds[0];height:bounds[1]
    }
    Repeater {
        model:wall.extras
        onItemAdded:(n,tile)=>wall.addedTiles=wall.addedTiles.concat(tile)
        onItemRemoved:(n,tile)=>{
            wall.addedTiles=wall.addedTiles.filter(other=>other && other!==tile)
            if (wall.picked===tile) wall.picked=null
        }
        delegate:Tile {
            id:extra
            required property var modelData
            objectName:"desktop-"+widgetId
            widgetId:modelData.id
            originX:wall.leftEdge+(wall.slots[widgetId]?.x || 0)
            originY:wall.topEdge+(wall.slots[widgetId]?.y || 0)
            Loader {
                anchors.fill:parent
                enabled:!wall.editing
                Component.onCompleted:{
                    if (extra.widgetId==="trail")
                        setSource("TrailGame.qml",{tools:wall.host.tools,miniature:true,best:Qt.binding(()=>wall.prefs.trailBest)})
                    else if (extra.widgetId==="forge") setSource("ForgeTile.qml",{wall:wall})
                    else if (extra.widgetId==="video") setSource("VideoTile.qml",{wall:wall})
                    else setSource("MetricTile.qml",{wall:wall,metric:extra.modelData.metric,style:extra.modelData.style})
                }
                onLoaded:{
                    function openTile() { if (!wall.editing) wall.show(extra.modelData.action) }
                    if (extra.widgetId==="trail") item.launchRequested.connect(openTile)
                    else if (extra.modelData.metric) item.activated.connect(openTile)
                }
            }
        }
    }
    Tile {
        id:calendarTile
        widgetId:"calendar"
        visible:wall.prefs.widgetCalendar
        originX:wall.nearX
        originY:wall.column?wall.topEdge+22*wall.ratio:wall.half-126*wall.ratio
        body: Cover {
            anchors.fill:parent
            readonly property bool extended:wall.prefs.calendarBox==="large"
            readonly property bool weekly:wall.prefs.calendarBox==="week"
            readonly property bool monthOnly:wall.prefs.calendarBox==="month"
            Item {
                visible:parent.extended
                Badge { x:17;y:15;width:45;height:45;icon:"calendar_month" }
            Label { x:18;y:94;width:119;text:wall.host.locale.toString(wall.now,"MMMM").toUpperCase();size:15;weight:680;color:wall.theme.secondary }
            Label { x:18;y:117;width:120;text:wall.title(wall.host.locale.toString(wall.now,"dddd")); size:18;weight:520 }
            Label { x:16;y:147;width:122; text:wall.now.getDate();size:68;weight:710;color:wall.theme.accent }
            Trigger { x:0;width:142;height:parent.height;action:"agenda" }
            }
            Item {
                visible:parent.weekly || parent.monthOnly
                x:16;y:14
                Rectangle {
                    radius:16;height:29;width:monthLabel.implicitWidth+22;color:wall.theme.accent
                    Label {id:monthLabel;anchors.centerIn:parent;text:wall.title(wall.host.locale.toString(wall.now,"MMMM yyyy"))
                        size:15;weight:620;color:wall.theme.accentText}
                    Trigger {anchors.fill:parent;action:"agenda"}
                }
                Row {
                    visible:wall.prefs.calendarBox==="week"
                    y:41;spacing:1
                    Repeater {
                        model:7
                        Controls.AbstractButton {
                            id:cell
                            required property int index
                            readonly property bool today:wall.now.getDay()===(index+1)%7
                            width:34;height:56;padding:0
                            readonly property date day:new Date(wall.now.getFullYear(),wall.now.getMonth(),wall.now.getDate()-(wall.now.getDay()+6)%7+index,12)
                            background:Item{}
                            Accessible.name:wall.host.locale.toString(day,"dddd, d")
                            contentItem: Item {
                                Label {text:I18n.weekdays[cell.index];size:11;weight:600
                                    color:wall.theme.secondary;anchors.horizontalCenter:parent.horizontalCenter}
                                Rectangle {y:21;width:30;height:30;radius:15;anchors.horizontalCenter:parent.horizontalCenter
                                    color:cell.today?wall.theme.accent:cell.hovered?wall.inset:"transparent"
                                    Label {text:cell.day.getDate();size:13;anchors.centerIn:parent
                                        color:cell.today?wall.theme.accentText:wall.textColor}}
                            }
                            onClicked:wall.host.tools.day(day,wall.output)
                        }
                    }
                }
            }
            Column {
                visible:wall.prefs.calendarBox==="tile";anchors.centerIn:parent
                Label {anchors.horizontalCenter:parent.horizontalCenter;text:wall.host.locale.toString(wall.now,"MMM").toUpperCase();size:17}
                Label {anchors.horizontalCenter:parent.horizontalCenter;text:wall.now.getDate();size:48;weight:690;color:wall.theme.accent}
            }
            Trigger {anchors.fill:parent;visible:wall.prefs.calendarBox==="tile";action:"agenda"}
            Rectangle {
                visible:parent.extended||parent.monthOnly
                radius:22;x:parent.extended?141:6;y:parent.extended?16:48;width:263;height:parent.extended?220:199;color:parent.extended?wall.inset:"transparent"
                MonthView {
                    id: mini
                    weekStarts:wall.prefs.setup.weekStarts
                    marked:wall.host.agenda?.marks(wall.now) || ({})
                    anchors.fill:parent;anchors.margins:15;theme:wall.theme;today:wall.now;compact:true
                    onChosen:d=>wall.host.tools.day(d,wall.output)
                }
            }
        }
    }
    Tile {
        id:timeTile
        widgetId:"clock"
        visible:wall.prefs.widgetClock && wall.host.showTime
        originX:wall.centered?(wall.width-width*wall.ratio)/2:
            wall.column?wall.nearX+22*wall.ratio:wall.nearX+(calendarTile.visible?(calendarTile.width+9)*wall.ratio:0)
        originY:wall.centered?wall.topEdge+30*wall.ratio:wall.column?
            wall.topEdge+wall.areaHeight-(height+43)*wall.ratio:wall.half-height*wall.ratio/2
        body: ClockFace { id:face;anchors.fill:parent;wall:wall }
    }
    Tile {
        id:identityTile
        widgetId:"identity"
        visible:wall.prefs.widgetIdentity
        originX:wall.farX-(playerTile.visible?564:276)*wall.ratio
        originY:wall.half-(weatherTile.visible?126:60)*wall.ratio
        body: Item {
            Cover {
                visible:wall.prefs.identityBox==="compact"
                width:276;height:120
                ProfilePicture { x:10;y:10;width:100;height:100;radius:23;host:wall.host }
                Column {
                    x:122;anchors.verticalCenter:parent.verticalCenter;spacing:4
                    Label { text:I18n.t("Oi, ")+wall.host.user+"!";width:137;size:18;weight:670 }
                    Label { text:wall.now.getHours()<5?I18n.t("Boa madrugada"):wall.now.getHours()<12?I18n.t("Bom dia"):wall.now.getHours()<18?I18n.t("Boa tarde"):I18n.t("Boa noite");size:15;weight:480 }
                    Label { text:wall.title(wall.host.locale.toString(wall.now,I18n.t("ddd, d 'de' MMM")));size:13;weight:475;color:wall.theme.secondary }
                }
                Trigger { anchors.fill:parent;action:"dashboard" }
            }
            ProfileCard {anchors.fill:parent; visible:wall.prefs.identityBox!=="compact";wall:wall}
        }
    }
    Tile {
        id:weatherTile
        widgetId:"weather"
        visible:wall.prefs.widgetWeather && wall.host.showWeather
        originX:wall.farX-(playerTile.visible?564:276)*wall.ratio
        originY:wall.half+(identityTile.visible?6:-60)*wall.ratio
        body: Item {
            Cover {
                visible:wall.prefs.weatherBox==="compact"
                width:276;height:120
                Rectangle {
                    x:10;y:10;width:100;height:100;radius:23;color:wall.inset
                    Badge { y:10;anchors.horizontalCenter:parent.horizontalCenter;icon:wall.weather.glyph }
                    Label { y:62;anchors.horizontalCenter:parent.horizontalCenter;text:wall.weather.temperature;size:23;weight:670 }
                }
                Column {
                    x:122;y:16;spacing:4
                    Label { width:140;text:wall.weather.place;size:18;weight:670 }
                    Label { width:140;text:wall.weather.description;size:14;color:wall.theme.secondary }
                }
                Rectangle {
                    x:121;y:70; width:137;height:34;radius:18;color:wall.inset
                    Row {
                        anchors.centerIn:parent;spacing:6
                        Icon { text:wall.weather.available?"water_drop":"my_location";size:17;anchors.verticalCenter:parent.verticalCenter }
                        Label {
                            text:wall.weather.available?wall.weather.data.current.relative_humidity_2m+"%   ·   "+wall.weather.wind:I18n.t("Escolher cidade")
                            size:13;weight:550
                        }
                    }
                }
                Trigger { anchors.fill:parent;action:"weather" }
            }
            WeatherCard {anchors.fill:parent;wall:wall;visible:wall.prefs.weatherBox!=="compact"}
        }
    }
    Tile {
        id:playerTile
        widgetId:"player"
        visible:wall.prefs.widgetPlayer
        originX:wall.farX-width*wall.ratio
        originY:wall.half-126*wall.ratio
        body: Item {
            Cover {
                visible:wall.prefs.playerBox==="large";width:276;height:252
                Rectangle {
                    width:parent.width;height:132;radius:Math.min(30,wall.theme.curve);bottomLeftRadius:0;bottomRightRadius:0
                    color:Qt.alpha(wall.theme.ink,.045)
                    RoundedArt {
                        id: album
                        anchors.fill:parent;anchors.margins:7;sampleWidth:530;radius:23
                        source:wall.player?.trackArtUrl?.startsWith("file:")?wall.player.trackArtUrl:""
                    }
                    Icon { visible:!album.ready;anchors.centerIn:parent;text:"music_note";size:53 }
                }
                Label { x:16;y:143;width:244;text:wall.player?.trackTitle||I18n.t("Sua música");size:17;weight:625 }
                Label { x:16;y:167;width:244;text:wall.player?.trackArtist||wall.player?.identity||I18n.t("Abrir um player");size:14;color:wall.theme.secondary }
                Trigger { width:parent.width;height:191;action:"now" }
                Row {
                    y:193;anchors.horizontalCenter:parent.horizontalCenter;spacing:1
                    Repeater {
                        model:["prev","toggle","next"]
                        Controls.AbstractButton {
                            id:key
                            required property string modelData
                            width:47;height:47
                            readonly property bool middle:modelData==="toggle"
                            enabled:middle || !!wall.player
                            opacity: enabled?1:.58
                            Accessible.name:middle?I18n.t("Reproduzir ou pausar"):modelData==="prev"?I18n.t("Anterior"):I18n.t("Próxima")
                            background:Item {}
                            contentItem: Item {
                                Badge { visible:key.middle;anchors.fill:parent;icon:wall.player?.isPlaying?"pause":"play_arrow" }
                                Icon { visible:!key.middle;anchors.centerIn:parent;text:key.modelData==="prev"?"skip_previous":"skip_next";size:20 }
                            }
                            onClicked:wall.show(middle && !wall.player?"media":modelData)
                        }
                    }
                }
            }
            MediaCard {anchors.fill:parent;wall:wall;visible:wall.prefs.playerBox!=="large"}
        }
    }
    Tile {
        id:statTile;widgetId:"stats";visible:wall.prefs.widgetStats
        originX:wall.nearX;originY:wall.half+143*wall.ratio
        body: InfoStrip {anchors.fill:parent;wall:wall;timers:false}
    }
    Tile {
        id:timerTile;widgetId:"timers";visible:wall.prefs.widgetTimers
        originX:wall.farX-width*wall.ratio;originY:wall.half+143*wall.ratio
        body: InfoStrip {anchors.fill:parent;wall:wall;timers:true}
    }
    Tile {
        id:cityTile;widgetId:"world";visible:wall.prefs.widgetWorld
        originX:wall.nearX;originY:wall.topEdge+14*wall.ratio
        body: WorldCard {anchors.fill:parent;wall:wall}
    }
    Tile {
        id:portraitTile;widgetId:"portrait";visible:wall.prefs.widgetImage
        originX:wall.farX-width*wall.ratio;originY:wall.topEdge+14*wall.ratio
        z:focusTile?3:-1
        body: PortraitArt {anchors.fill:parent;wall:wall}
    }
    Tile {
        id:fileTile;widgetId:"convert";visible:wall.prefs.widgetConvert
        originX:wall.nearX+290*wall.ratio;originY:wall.topEdge+14*wall.ratio
        body: ConversionCard {anchors.fill:parent;wall:wall}
    }
    Tile {
        id:noteTile;widgetId:"notes";visible:wall.prefs.widgetNotes
        originX:wall.farX-564*wall.ratio;originY:wall.topEdge+14*wall.ratio
        body: DeskNotes {anchors.fill:parent;wall:wall;tasks:false}
    }
    Tile {
        id:taskTile;widgetId:"tasks";visible:wall.prefs.widgetTasks
        originX:wall.nearX+437*wall.ratio;originY:wall.half+143*wall.ratio
        body: DeskNotes {anchors.fill:parent;wall:wall;tasks:true}
    }
}
