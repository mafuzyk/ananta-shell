pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls as Controls
import QtQuick.Effects
import Quickshell
import Quickshell.WindowManager
import "WorkspaceView.js" as WorkspaceView
import "Looks.js" as Looks

// Launchpad and the app grid share keyboard navigation, filtering and the
// user's favorites. Workspace previews show only the configured wallpaper.
Item {
    id: view
    required property var tools
    readonly property var host:tools.host
    readonly property var prefs:tools.prefs
    readonly property var theme:tools.theme
    readonly property bool mac:prefs.launcherMode==="launchpad"
    readonly property bool darkTone:mac || prefs.darkFor("yaru")
    readonly property var palette:makePalette(mac,darkTone,prefs.dynamicColors ? theme.dynamicAccent(!darkTone) : "")
    // Launchpad keeps white labels over a darkened blurred wallpaper in both
    // tones (as macOS does); Ubuntu Overview follows the light/dark shell tone.
    // The selection border follows the wallpaper accent when dynamic colors
    // are on, then is fitted against the real backdrop for contrast.
    function makePalette(macMode:bool,darkMode:bool,dynamicAccent:var):var {
        var p
        if (macMode) p={
            mac:true,backdrop:"#101420",scrim:"#b3101420",ink:"#ffffff",muted:"#eef0f8",
            field:"#252a3d",fieldBorder:"#8f97b3",fieldActive:"#8ecbff",fieldInk:"#ffffff",
            placeholder:"#eef0f8",accent:"#8ecbff",accentText:"#11151c",
            space:"#202536",spaceBorder:"#4b5370",hover:"#2effffff",chosen:"#40ffffff",down:"#59ffffff",
            dot:"#ffffff",dotIdle:"#8cffffff",shadow:"#aa000000",snapshot:"#ae121018"
        }
        else if (darkMode) p={
            mac:false,backdrop:"#242424",scrim:"#00000000",ink:"#ffffff",muted:"#d6d3d3",
            field:"#404043",fieldBorder:"#85858c",fieldActive:"#ff8a5c",fieldInk:"#ffffff",
            placeholder:"#dfdfe7",accent:"#ff8a5c",accentText:"#11151c",
            space:"#38383d",spaceBorder:"#7b7b82",hover:"#33ffffff",chosen:"#4dffffff",down:"#66ffffff",
            dot:"#ffffff",dotIdle:"#65ffffff",shadow:"#aa000000",snapshot:"#ae121018"
        }
        else p={
            mac:false,backdrop:"#f2f1ee",scrim:"#00000000",ink:"#1f1f1f",muted:"#55524f",
            field:"#ffffff",fieldBorder:"#8a8781",fieldActive:"#b83c0e",fieldInk:"#1f1f1f",
            placeholder:"#5c5956",accent:"#b83c0e",accentText:"#ffffff",
            space:"#e2e0dc",spaceBorder:"#8e8b85",hover:"#17000000",chosen:"#24000000",down:"#33000000",
            dot:"#1f1f1f",dotIdle:"#661f1f1f",shadow:"#33000000",snapshot:"#ae121018"
        }
        const requestedAccent=dynamicAccent ? dynamicAccent : p.accent
        p.fieldInk=Looks.fitAccent(p.fieldInk,p.field,7)
        p.placeholder=Looks.fitAccent(p.placeholder,p.field,5.5)
        p.fieldBorder=Looks.fitAccent(p.fieldBorder,p.field,3)
        p.accent=Looks.fitAccent(requestedAccent,p.backdrop,4.5)
        if (!macMode) {
            p.ink=Looks.fitAccent(p.ink,p.backdrop,7)
            p.muted=Looks.fitAccent(p.muted,p.backdrop,5.5)
            p.fieldActive=Looks.fitAccent(p.fieldActive,p.field,4.5)
            p.spaceBorder=Looks.fitAccent(p.spaceBorder,p.space,3)
        }
        return p
    }
    property int selected:-1
    property string query:""
    property bool keyboard:false
    property int turn:0
    property real wheel:0
    readonly property int topGap:prefs.spaceAt("top",tools.output)
    readonly property int leftGap:prefs.spaceAt("left",tools.output)
    readonly property int rightGap:prefs.spaceAt("right",tools.output)
    readonly property int bottomGap:prefs.spaceAt("bottom",tools.output)
    readonly property real size:Math.min(width/1300,height/850,1.65)
    readonly property real unit:Math.max(.65,size)*prefs.size/100
    readonly property int pageSize:columns*rows
    readonly property int columns:Math.max(3,Math.min(mac?7:6,Math.floor(canvas.width/(127*unit))))
    readonly property int rows:Math.max(2,Math.min(mac?5:4,Math.floor(area.height/(130*unit))))
    readonly property real cellW:area.width/columns
    readonly property real cellH:area.height/rows
    readonly property real side:Math.max(28,Math.min((mac?93:82)*unit,cellW*.64,cellH-(prefs.labels?39:16)))
    readonly property var desktops:!visible || mac || !host.compositor?.canUseJay ? [] : WindowManager.windowsets.filter(w=>w && w.shouldDisplay && w.projection &&
        (!w.projection.screens?.length || w.projection.screens.some(s=>s.name===tools.output?.name)))
    readonly property var context:host?.compositor || null
    readonly property bool hyprland:WorkspaceView.isHyprland(context)
    readonly property var hyprlandSpaces:!visible || mac || !hyprland ? [] : WorkspaceView.spaces(context,tools.output?.name || "")
    readonly property var hyprlandWindows:!visible || mac || !hyprland ? [] : WorkspaceView.windows(context)
    function spaceTarget(row:var):var {
        if (!hyprland || !row) return null
        return WorkspaceView.spaceTarget(context,row.id,context?.generation,tools,host?.guard)
    }
    function windowTarget(row:var):var {
        if (!hyprland || !row) return null
        return WorkspaceView.windowTarget(context,row.id,context?.generation,tools,host?.guard)
    }
    function spaceActionable(row:var):bool { return !!spaceTarget(row)?.ok }
    function windowActionable(row:var):bool { return !!windowTarget(row)?.ok }
    function openSpace(row:var):void {
        const target=spaceTarget(row)
        if (!target?.ok) return
        context.switchWorkspace(target.key,target.generation)
        tools.dismiss()
    }
    function focusWindow(row:var):void {
        const target=windowTarget(row)
        if (!target?.ok) return
        context.focusWindow(target.key,target.generation)
        tools.dismiss()
    }
    readonly property var all:{
        if(!visible) return []
        const result=[]
        const seen={}
        for (const p of prefs.menu.concat(prefs.apps)) {
            if (["blank","apps"].includes(p.id) || p.missing) continue
            const id=p.entry?.id || p.id
            if (seen[id]) continue
            seen[id]=true
            result.push(p)
        }
        return result
    }
    readonly property var matches:!visible?[]:query.trim()?tools.finder.search(query):all
    readonly property int count:Math.max(1,Math.ceil(matches.length/pageSize))
    readonly property int page:Math.max(0,Math.min(count-1,turn))
    function openApps():void {
        query=""
        selected=0
        turn=0
        keyboard=false
    }
    onVisibleChanged:{
        if(visible) openApps()
        else {
            wheel=0
            query=""
        }
    }
    onQueryChanged:{
        selected=0
        turn=0
        keyboard=!!query
    }
    function choose(index:int):void {
        const target=matches[index]
        if (target) tools.finder.activate(target,true)
    }
    function jump(next:int):void {
        if (!matches.length) return
        selected=Math.max(0,Math.min(matches.length-1,next))
        turn=Math.floor(selected/pageSize)
        keyboard=true
    }
    function flip(delta:int):void {
        const newPage=page+delta
        if (newPage>=0 && newPage<count) jump(newPage*pageSize)
    }
    function handleWheel(delta:real):void {
        if (!delta) return
        if ((delta > 0 && wheel < 0) || (delta < 0 && wheel > 0)) wheel = 0
        wheel += delta
        if (Math.abs(wheel) >= 70) {
            flip(wheel < 0 ? 1 : -1)
            wheel = 0
        }
    }
    function press(e:var):void {
        const k=e.key
        if (k===Qt.Key_Escape) {if(query) query=""; else tools.dismiss();return}
        if (k===Qt.Key_Backspace) {if(query) query=query.slice(0,-1);else tools.dismiss();return}
        if (k===Qt.Key_PageDown || k===Qt.Key_PageUp) {flip(k===Qt.Key_PageUp?-1:1);return}
        if (k===Qt.Key_Home || k===Qt.Key_End) {jump(k===Qt.Key_Home?0:matches.length-1);return}
        if (k===Qt.Key_Up || k===Qt.Key_Down) {jump(selected+(k===Qt.Key_Up?-columns:columns));return}
        if ([Qt.Key_Right,Qt.Key_Left,Qt.Key_Tab,Qt.Key_Backtab].includes(k)) {
            jump(selected+((k===Qt.Key_Left || k===Qt.Key_Backtab || e.modifiers&Qt.ShiftModifier)?-1:1))
            return
        }
        if (k===Qt.Key_Return || k===Qt.Key_Enter || (k===Qt.Key_Space && !query)) {
            if(!e.isAutoRepeat)choose(selected)
            return
        }
        if (k===Qt.Key_Comma && e.modifiers&Qt.ControlModifier) {tools.action("customize",true);return}
        if (!(e.modifiers & (Qt.ControlModifier|Qt.MetaModifier|Qt.AltModifier)) && e.text && query.length<60 && !/[\x00-\x1f\x7f]/.test(e.text)) query+=e.text
    }
    Rectangle {
        id:backdrop
        anchors.fill:parent
        anchors.topMargin:view.prefs.dockOffset("top",view.tools.output)
        anchors.bottomMargin:view.prefs.dockOffset("bottom",view.tools.output)
        anchors.leftMargin:view.prefs.dockOffset("left",view.tools.output)
        anchors.rightMargin:view.prefs.dockOffset("right",view.tools.output)
        clip:true
        color:view.palette.backdrop
        Image {
            id:wall
            visible:false
            source:view.mac && view.visible ? view.host.fileUrl(view.host.activePath):""
            sourceSize.width:720
            anchors.fill:parent
            fillMode:Image.PreserveAspectCrop
            asynchronous:true
            autoTransform:true
        }
        MultiEffect {
            visible:view.mac && wall.status===Image.Ready
            source:wall
            anchors.fill:parent
            autoPaddingEnabled:false
            blurEnabled:visible;blur:1;blurMax:64;blurMultiplier:1.35
            scale:1.095
            brightness:-.14
            saturation:.11
        }
        Rectangle {visible:view.mac;anchors.fill:parent;color:view.palette.scrim}
    }
    MouseArea {
        anchors.fill:parent
        acceptedButtons:Qt.LeftButton|Qt.RightButton
        onClicked:event=>event.button===Qt.RightButton ? view.tools.action("customize",true) : view.tools.dismiss()
    }
    WheelHandler {
        orientation: Qt.Vertical
        acceptedDevices: PointerDevice.Mouse | PointerDevice.TouchPad
        onWheel: e => {
            view.handleWheel(e.angleDelta.y || e.pixelDelta.y)
            e.accepted = true
        }
    }
    WheelHandler {
        orientation: Qt.Horizontal
        acceptedDevices: PointerDevice.Mouse | PointerDevice.TouchPad
        onWheel: e => {
            view.handleWheel(e.angleDelta.x || e.pixelDelta.x)
            e.accepted = true
        }
    }
    Item {
        id:canvas
        x:view.leftGap;y:view.topGap
        width:parent.width-view.leftGap-view.rightGap
        height:parent.height-y-view.bottomGap
        readonly property bool anchored: view.tools.pointerOpen && view.tools.triggerAnchor.valid
        readonly property var triggerShift: view.tools.triggerOffsetFor(x, y, width, height, 14)
        scale: 1 - .022 * view.tools.retreat
        transformOrigin: canvas.anchored ? view.tools.originFor(x, y, width, height, Item.Center) : Item.Center
        transform: Translate {
            x: canvas.anchored ? canvas.triggerShift.x * view.tools.retreat
                : (view.prefs.vertical ? (view.prefs.barEdge === "left" ? -12 : 12) * view.tools.retreat : 0)
            y: canvas.anchored ? canvas.triggerShift.y * view.tools.retreat
                : (view.prefs.vertical ? 0 : (view.prefs.barEdge === "bottom" ? 12 : -12) * view.tools.retreat)
        }
        Rectangle {
            id:search
            anchors.horizontalCenter:parent.horizontalCenter
            y:Math.max(14,(view.mac?.054:.035)*parent.height)
            width:Math.min(parent.width*.87,(view.mac?246:390)*Math.max(.84,view.size))
            height:Math.max(32,(view.mac?32:44)*view.size)
            radius:view.mac?7:height/2
            color:view.palette.field
            border.width:1
            border.color:view.query||search.activeFocus?view.palette.fieldActive:view.palette.fieldBorder
            Accessible.role:Accessible.EditableText
            Accessible.name:I18n.t("Pesquisar aplicativos")
            Accessible.description:view.query
            Row {
                anchors.centerIn:parent;spacing:8
                DeskLabel {theme:view.theme;glyph:"search";color:view.palette.placeholder;size:20;anchors.verticalCenter:parent.verticalCenter}
                Text {
                    anchors.verticalCenter:parent.verticalCenter
                    width:Math.min(implicitWidth,Math.max(20,search.width-90))
                    text:view.query || (view.mac?I18n.t("Buscar"):I18n.t("Digite para pesquisar"))
                    textFormat:Text.PlainText;elide:Text.ElideLeft
                    color:view.query?view.palette.fieldInk:view.palette.placeholder;font.family:view.theme.family;font.pixelSize:15
                }
            }
            MouseArea {anchors.fill:parent;cursorShape:Qt.IBeamCursor}
            Controls.AbstractButton {
                id:clearSearch
                visible:!!view.query
                width:34;height:parent.height;anchors.right:parent.right
                padding:0;hoverEnabled:true;focusPolicy:Qt.StrongFocus
                Accessible.name:I18n.t("Limpar busca")
                background:Rectangle {
                    radius:height/2
                    color:clearSearch.hovered?view.palette.hover:"transparent"
                    border.width:clearSearch.activeFocus||clearSearch.visualFocus?2:0
                    border.color:view.palette.fieldActive
                }
                contentItem:DeskLabel {theme:view.theme;glyph:"close";size:17;color:view.palette.fieldInk}
                onClicked:view.query=""
            }
        }
        Row {
            id:spaces
            visible:!view.mac && !view.query
            anchors.horizontalCenter:parent.horizontalCenter
            y:search.y+search.height+Math.round(24*view.size)
            spacing:12
            Repeater {
                model:!spaces.visible?[]:view.hyprland?view.hyprlandSpaces.slice(0,7):view.desktops.length?view.desktops.slice(0,7):[null]
                Controls.AbstractButton {
                    id:space
                    required property var modelData
                    readonly property bool fromSnapshot:view.hyprland && !!modelData
                    readonly property var spaceWindows:fromSnapshot ? view.hyprlandWindows.filter(w=>w.spaceId===modelData.id) : []
                    readonly property bool canOpen:fromSnapshot && view.spaceActionable(modelData)
                    objectName:modelData ? (view.hyprland ? "overview-space-"+modelData.id : "overview-space-"+modelData.name) : "overview-desktop"
                    focusPolicy:Qt.NoFocus;hoverEnabled:true
                    height:Math.min(canvas.height*.105,95)
                    width:Math.min(height*1.72,canvas.width/Math.min((view.hyprland ? view.hyprlandSpaces.length : view.desktops.length)+1,9)-15)
                    Accessible.name:modelData?I18n.t("Espaço ")+modelData.name:I18n.t("Voltar à área de trabalho")
                    Accessible.selected:!modelData || modelData.active
                    Accessible.description:fromSnapshot ? (modelData.active ? I18n.t("Espaço atual") : canOpen ? I18n.t("Ativar") : I18n.t("Indisponível")) : ""
                    background:Rectangle {
                        radius:11
                        color:space.hovered?Qt.tint(view.palette.space,view.palette.hover):view.palette.space
                        border.width:space.Accessible.selected?3:space.activeFocus||space.visualFocus?2:1
                        border.color:space.Accessible.selected||space.activeFocus||space.visualFocus?view.palette.accent:view.palette.spaceBorder
                    }
                    contentItem:Item {
                        RoundedArt {
                            anchors.fill:parent;anchors.margins:4;radius:8;sampleWidth:320
                            source:view.host.fileUrl(view.host.activePath)
                        }
                        Rectangle {
                            visible:space.fromSnapshot
                            anchors.fill:parent;anchors.margins:4;radius:8
                            color:view.palette.snapshot
                        }
                        Column {
                            id:snapshotRows
                            visible:space.fromSnapshot
                            anchors.fill:parent;anchors.margins:8
                            spacing:2
                            clip:true
                            Text {
                                width:parent.width
                                text:space.modelData?.name || "—"
                                color:"#ffffff"
                                font.family:view.theme.family
                                font.pixelSize:Math.max(10,Math.min(13,Math.round(space.height*.14)))
                                font.weight:600
                                textFormat:Text.PlainText
                                elide:Text.ElideRight
                                horizontalAlignment:Text.AlignLeft
                            }
                            Repeater {
                                model:space.fromSnapshot ? space.spaceWindows : []
                                Controls.AbstractButton {
                                    id:overviewWindow
                                    required property var modelData
                                    readonly property var entry:modelData.appId ? DesktopEntries.heuristicLookup(modelData.appId) : null
                                    readonly property string iconSource:entry?.icon ? view.host.iconUrl(entry.icon) : view.host.appIconUrl(modelData.appId)
                                    readonly property bool allowed:view.windowActionable(modelData)
                                    objectName:"overview-window-"+modelData.id
                                    width:snapshotRows.width
                                    height:Math.max(14,Math.min(22,Math.round(space.height*.19)))
                                    padding:0;hoverEnabled:true;focusPolicy:Qt.NoFocus
                                    Accessible.name:modelData.title || modelData.appId || I18n.t("Janela")
                                    Accessible.description:modelData.active ? I18n.t("Em foco") : allowed ? I18n.t("Ativar janela") : I18n.t("Indisponível")
                                    onClicked:view.focusWindow(modelData)
                                    background:Rectangle {
                                        radius:4
                                        color:overviewWindow.hovered||overviewWindow.activeFocus||overviewWindow.visualFocus?"#4d000000":modelData.active?"#33000000":"transparent"
                                        border.width:overviewWindow.activeFocus||overviewWindow.visualFocus?1:0
                                        border.color:"#ffffffff"
                                    }
                                    contentItem:Item {
                                        Row {
                                            anchors.fill:parent
                                            spacing:4
                                            Item {
                                                width:height;height:Math.min(parent.height,14);anchors.verticalCenter:parent.verticalCenter
                                                Image {
                                                    id:overviewIcon
                                                    anchors.fill:parent
                                                    source:overviewWindow.iconSource
                                                    sourceSize:Qt.size(32,32);fillMode:Image.PreserveAspectFit;asynchronous:true
                                                }
                                                DeskLabel {
                                                    theme:view.theme;glyph:"web_asset"
                                                    size:Math.max(9,parent.height);anchors.centerIn:parent
                                                    visible:overviewIcon.status!==Image.Ready;color:"#ffffff"
                                                }
                                            }
                                            Text {
                                                width:Math.max(0,parent.width-x-2)
                                                anchors.verticalCenter:parent.verticalCenter
                                                text:overviewWindow.Accessible.name
                                                color:"#ffffff";font.family:view.theme.family
                                                font.pixelSize:Math.max(9,Math.min(11,Math.round(space.height*.12)))
                                                textFormat:Text.PlainText;elide:Text.ElideRight;maximumLineCount:1
                                            }
                                        }
                                    }
                                }
                            }
                        }
                    }
                    onClicked:{
                        if (view.hyprland) {
                            if (modelData) view.openSpace(modelData)
                            else view.tools.dismiss()
                        } else {
                            modelData?.activate()
                            view.tools.dismiss()
                        }
                    }
                }
            }
        }
        Item {
            id:area
            anchors.horizontalCenter:parent.horizontalCenter
            width:Math.min(parent.width*(view.mac?.89:.82),(view.mac?1290:1100)*view.unit)
            y:(spaces.visible ? spaces.y+spaces.height : search.y+search.height)+Math.max(19,view.size*(view.mac?38:24))
            height:Math.max(1,dots.y-y-16)
            clip:true
            // Keep both pages alive during the slide, including in the middle of a long list.
            ListView {
                anchors.fill:parent
                orientation:ListView.Horizontal
                interactive:false
                // A delegate is an entire grid. Keep just the pages in view.
                cacheBuffer:0
                currentIndex:view.page
                highlightRangeMode:ListView.StrictlyEnforceRange
                preferredHighlightBegin:0
                preferredHighlightEnd:width
                highlightMoveVelocity:-1
                highlightMoveDuration:view.prefs.millis(210)
                onCurrentIndexChanged: if (!view.prefs.motion) positionViewAtIndex(currentIndex,ListView.Beginning)
                onHighlightMoveDurationChanged: if (!highlightMoveDuration) positionViewAtIndex(currentIndex,ListView.Beginning)
                model:view.count
                delegate:Item {
                    id:pane
                    required property int index
                    objectName:"app-page-"+index
                    width:area.width;height:area.height
                    Grid {
                        columns:view.columns
                        Repeater {
                            model:view.matches.slice(pane.index*view.pageSize,(pane.index+1)*view.pageSize)
                            Controls.AbstractButton {
                                id:app
                                required property int index
                                required property var modelData
                                readonly property int globalIndex:(pane ? pane.index : 0)*view.pageSize+index
                                readonly property bool chosen:view.keyboard && view.selected===globalIndex
                                width:view.cellW;height:view.cellH
                                hoverEnabled:true;padding:0;activeFocusOnTab:false
                                Accessible.name:modelData.entry?.name||modelData.name
                                Accessible.selected:chosen
                                onClicked:view.choose(globalIndex)
                                background:Rectangle {
                                    anchors.centerIn:parent
                                    width:Math.min(parent.width-8,view.side+58)
                                    height:Math.min(parent.height-4,view.side+48)
                                    radius:view.mac?18:16
                                    color:app.down?view.palette.down:app.chosen?view.palette.chosen:app.hovered?view.palette.hover:"transparent"
                                    border.width:app.chosen||app.activeFocus||app.visualFocus?2:0
                                    border.color:view.palette.accent
                                    Behavior on color { MotionColor { prefs:view.prefs; token:"elementMove"; base:100; curveName:"expressiveFastEffects" } }
                                }
                                contentItem: Item {
                                    SystemIcon {
                                        id:art
                                        x:(parent.width-width)/2;y:(parent.height-height-(view.prefs.labels?23:0))/2
                                        width:view.side;height:width
                                        host:view.host;theme:view.theme
                                        name:app.modelData.id;entry:app.modelData.entry||null
                                        fallback:app.modelData.symbol||"apps"
                                        skin:view.mac?"apple":"yaru"
                                        scale:app.down?.89:app.hovered && view.mac?1.05:1
                                        Behavior on scale {MotionNumber {prefs:view.prefs;token:"elementMove";base:140;curveName:"expressiveFastSpatial"}}
                                    }
                                    Text {
                                        id:appLabel
                                        visible:view.prefs.labels
                                        width:parent.width-10;x:5
                                        y:art.y+art.height+8
                                        font.family:view.theme.family
                                        font.pixelSize:Math.max(12,Math.min(19,14*view.unit))
                                        font.weight:view.mac?550:460
                                        text:app.Accessible.name
                                        color:view.palette.ink;style:view.mac?Text.Raised:Text.Normal;styleColor:view.palette.shadow
                                        horizontalAlignment:Text.AlignHCenter;textFormat:Text.PlainText;elide:Text.ElideRight
                                    }
                                }
                                Controls.ToolTip.text:Accessible.name
                                Controls.ToolTip.delay:680
                                Controls.ToolTip.visible:hovered && (!view.prefs.labels || appLabel.truncated)
                            }
                        }
                    }
                }
            }
            DeskLabel {
                anchors.centerIn:parent;theme:view.theme
                color:view.palette.ink;size:20
                text:I18n.t("Nenhum aplicativo encontrado");visible:!view.matches.length
            }
        }
        Row {
            id:dots;anchors.horizontalCenter:parent.horizontalCenter
            y:parent.height-Math.max(40,55*view.size)
            Repeater {
                model:view.count>1?view.count:0
                Controls.AbstractButton {
                    id:pageDot
                    required property int index
                    focusPolicy:Qt.NoFocus;hoverEnabled:true
                    width:24;height:26
                    Accessible.name:I18n.t("Página ")+(index+1);Accessible.selected:view.page===index
                    background:Rectangle {radius:12;color:pageDot.down?view.palette.down:pageDot.hovered?view.palette.hover:"transparent"}
                    contentItem:Item {
                        Rectangle { width:8;height:8;radius:5;anchors.centerIn:parent;color:parent.parent.index===view.page?view.palette.dot:view.palette.dotIdle }
                    }
                    onClicked:view.jump(index*view.pageSize)
                }
            }
        }
        DeskLabel {
            visible:!!view.tools.error
            text:I18n.t(view.tools.error);theme:view.theme;color:view.palette.ink
            anchors.horizontalCenter:parent.horizontalCenter;y:dots.y-20
        }
    }
    DockHost {
        host:view.host;theme:view.theme;output:view.tools.output
        visible:view.prefs.dockMode==="fixed" && allowed
        limit:vertical ? backdrop.height : backdrop.width
        x:backdrop.x + (vertical ? (edge==="left" ? 0 : backdrop.width-width) : (backdrop.width-width)/2)
        y:backdrop.y + (vertical ? (backdrop.height-height)/2 : (edge==="top" ? 0 : backdrop.height-height))
    }
}
