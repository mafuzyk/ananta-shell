pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls as Controls
import QtQuick.Effects
import Quickshell
import "WorkspaceView.js" as WorkspaceView
import "Looks.js" as Looks

// The same input remains focused as the grid yields to apps and calculations.
Item {
    id: view
    required property var tools
    readonly property var theme: tools.theme
    readonly property var prefs: tools.prefs
    readonly property var host: tools.host
    // The settings illustration reuses the layout, with no keyboard, workspace
    // events, tree queries or image requests from the preview.
    property bool sample: false
    enabled: !sample
    readonly property bool opened: !sample && visible && tools.contentPage==="menu" && !tools.recording
    readonly property real retreat: sample ? 0 : tools.retreat
    readonly property bool pointerAnchored: tools.pointerOpen && tools.triggerAnchor.valid
    readonly property real edgeX: prefs.vertical ? (prefs.barEdge === "left" ? -12 : 12) : 0
    readonly property real edgeY: prefs.vertical ? 0 : (prefs.barEdge === "bottom" ? 12 : -12)
    readonly property int columns: prefs.overviewGrid==="2x5" ? 2 : prefs.overviewGrid==="10x1" ? 10 : 5
    // Hyprland only lists existing workspaces. Size the board to those rows.
    readonly property int shown: layout.fromSnapshot ? Math.max(1,Math.min(10,names.length-offset)) : 10
    readonly property int columnCount: Math.min(columns,shown)
    readonly property int rowCount: Math.ceil(shown/columnCount)
    readonly property real k: Math.max(.82,Math.min(1.65,Math.min(width/1920,height/1080)*prefs.size/100))
    readonly property var tones: makePalette(Looks.popupSurface(theme),theme.ink,theme.faint,theme.accent,theme.accentText)
    // Resolve opaque paper/tile surfaces from the selected palette and fit
    // every label against the surface it really sits on (light or dark).
    function makePalette(surface:color,preferredInk:color,preferredFaint:color,accentChoice:color,accentTextChoice:color):var {
        const opaque=Qt.alpha(surface,1)
        const isDark=Looks.luminance(opaque)<.5
        const paper=Qt.tint(opaque,Qt.alpha(accentChoice,isDark?.08:.05))
        const tileColor=isDark?Qt.tint("#0b0b0b",Qt.alpha(accentChoice,.06)):Qt.tint(paper,Qt.alpha(preferredInk,.04))
        const inkColor=Looks.fitAccent(preferredInk,tileColor,7)
        const mutedColor=Looks.fitAccent(Qt.tint(tileColor,preferredFaint),tileColor,5.5)
        const accentFill=accentChoice
        const accentInk=Looks.fitAccent(accentTextChoice,accentFill,5.5)
        const tileHover=Qt.tint(tileColor,Qt.alpha(accentChoice,.10))
        const accentOnTile=Looks.fitAccent(accentChoice,tileHover,5)
        const chip=Qt.tint(tileColor,Qt.alpha(inkColor,isDark?.11:.07))
        const hoverInk=Looks.fitAccent(inkColor,chip,7)
        const accentOnChip=Looks.fitAccent(accentChoice,chip,5)
        const mini=isDark?Qt.tint("#141319",Qt.alpha(accentChoice,.10)):Qt.tint(paper,Qt.alpha(preferredInk,.12))
        const miniInk=Looks.fitAccent(preferredInk,mini,7)
        const accentOnMini=Looks.fitAccent(accentChoice,mini,5)
        // Active miniatures tint the fill with 18% accent; fit their labels
        // against that composite instead of the idle fill.
        const miniActive=Qt.tint(mini,Qt.alpha(accentChoice,.18))
        const miniActiveInk=Looks.fitAccent(preferredInk,miniActive,7)
        const accentOnMiniActive=Looks.fitAccent(accentChoice,miniActive,5)
        const shellInk=Looks.fitAccent(preferredInk,paper,7)
        const shellMuted=Looks.fitAccent(Qt.tint(paper,preferredFaint),paper,5.5)
        const shellAccent=Looks.fitAccent(accentChoice,paper,5)
        const searchBg=Qt.tint(paper,Qt.alpha(accentChoice,isDark?.17:.12))
        const searchInk=Looks.fitAccent(accentChoice,searchBg,5)
        return {paper:paper,shellInk:shellInk,shellMuted:shellMuted,shellAccent:shellAccent,
            tile:tileColor,ink:inkColor,muted:mutedColor,accentFill:accentFill,accentInk:accentInk,
            accentOnTile:accentOnTile,chip:chip,hoverInk:hoverInk,accentOnChip:accentOnChip,
            mini:mini,miniInk:miniInk,accentOnMini:accentOnMini,
            miniActiveInk:miniActiveInk,accentOnMiniActive:accentOnMiniActive,
            searchBg:searchBg,searchInk:searchInk}
    }
    readonly property color shell: tones.paper
    readonly property color tile: tones.tile
    readonly property color accent: tones.accentFill
    readonly property color ink: tones.ink
    readonly property color muted: tones.muted
    readonly property color accentInk: tones.accentInk
    readonly property color accentOnTile: tones.accentOnTile
    readonly property color chip: tones.chip
    readonly property color hoverInk: tones.hoverInk
    readonly property color accentOnChip: tones.accentOnChip
    readonly property color miniFill: tones.mini
    readonly property color miniInk: tones.miniInk
    readonly property color accentOnMini: tones.accentOnMini
    readonly property color miniActiveInk: tones.miniActiveInk
    readonly property color accentOnMiniActive: tones.accentOnMiniActive
    readonly property color shellInk: tones.shellInk
    readonly property color shellMuted: tones.shellMuted
    readonly property color shellAccent: tones.shellAccent
    readonly property color searchBg: tones.searchBg
    readonly property color searchInk: tones.searchInk
    readonly property color urgentInk: Looks.fitAccent(theme.tertiary || theme.accent, tile, 3)
    readonly property real roundness: prefs.panelCurve==="square"?5:prefs.panelCurve==="soft"?17:32
    readonly property int pad: Math.round(10*k)
    readonly property int gap: Math.round(5*k)
    readonly property int posY: cap.y+cap.height+Math.round(20*k)
    readonly property int cellW: {
        const usableWidth=Math.min(width-2*pad,width*.922*prefs.size/100)
        const usableHeight=height-posY-4*pad-42
        const horizontal=(usableWidth-2*pad-(columnCount-1)*gap)/columnCount
        const vertical=(usableHeight-(rowCount-1)*gap)/rowCount/.541
        return Math.max(16,Math.floor(Math.min(horizontal,vertical,layout.fromSnapshot ? 390*k : horizontal)))
    }
    readonly property var metrics: WorkspaceView.boardMetrics(
        layout.hyprlandSpaces.slice(offset,offset+shown),layout.hyprlandWindows,k,cellW,
        (height-posY-4*pad-42-(rowCount-1)*gap)/rowCount)
    readonly property int cellH: layout.fromSnapshot ? metrics.height : Math.round(cellW*.541)
    readonly property int corner: Math.max(0,Math.min(board.radius-pad,cellH*.23))
    readonly property bool listing: showApps || !!query.trim()
    readonly property string query: edit.text
    readonly property int selected: listing ? cursorIndex : slot
    readonly property int offset: Math.floor(slot/10)*10
    readonly property var names: layout.names
    readonly property string workspace: layout.current
    readonly property int tileCount: layout.tileCount
    readonly property int frameCount: layout.frameCount
    readonly property int kept: layout.retained
    readonly property string issue: tools.error ? I18n.message(tools.error) : (layout.issue || layout.statusText)
    property int slot: 0
    property int cursorIndex: 0
    property bool showApps: false
    property bool moved: false
    property real wheelAccum: 0
    readonly property var matches: {
        if (!opened || !listing) return []
        // Preserve the original workspace launcher's > application prefix.
        const key=query.trim()
        if (key.startsWith(">")) return tools.finder.applications(key.slice(1).trim())
        if (key) return tools.finder.search(query)
        const pins=prefs.menu.filter(p=>!p.missing && !["blank","apps"].includes(p.id))
        return pins.concat(prefs.apps.filter(a=>!pins.some(p=>p.entry?.id===a.entry?.id)))
    }
    function enter():void { if (opened) edit.forceActiveFocus() }
    function handleBoardWheel(delta:real):void {
        if (!delta) return
        if ((delta > 0 && wheelAccum < 0) || (delta < 0 && wheelAccum > 0)) wheelAccum = 0
        wheelAccum += delta
        if (Math.abs(wheelAccum) >= 60) {
            const direction = wheelAccum < 0 ? 1 : -1
            wheelAccum = 0
            go(slot + direction)
        }
    }
    function reset():void {
        moved=false
        slot=Math.max(0,layout.currentIndex)
        cursorIndex=0
        wheelAccum=0
        edit.clear()
        showApps=false
        if (opened) Qt.callLater(view.enter)
    }
    function openApps():void {
        edit.clear()
        showApps=true
        cursorIndex=0
        Qt.callLater(view.enter)
    }
    function choose(index:int):void {
        if (!opened) return
        if (!listing) {
            if (layout.hyprland) layout.selectSpace(index)
            else layout.activate(names[index] || "")
            return
        }
        const choice=matches[index]
        if (!choice) return
        tools.finder.activate(choice,true)
    }
    function go(index:int):void {
        const size=listing?matches.length:names.length
        if (!size) return
        index=(index%size+size)%size
        if (listing) {
            cursorIndex=index
            results.positionViewAtIndex(index,ListView.Contain)
        } else {
            moved=true
            layout.issue=""
            slot=index
        }
    }
    function back():void {
        if (listing) {edit.clear(); showApps=false; tools.error=""; enter()}
        else tools.dismiss()
    }
    function handle(e:var):bool {
        const key=e.key, ctrl=e.modifiers&Qt.ControlModifier
        if (key===Qt.Key_Escape) back()
        else if (key===Qt.Key_Comma && ctrl) tools.action("customize",true)
        else if (key===Qt.Key_Return || key===Qt.Key_Enter || (!listing && key===Qt.Key_Space)) choose(selected)
        else if (key===Qt.Key_Tab || key===Qt.Key_Backtab)
            go(selected+(key===Qt.Key_Backtab || e.modifiers&Qt.ShiftModifier?-1:1))
        else if (key===Qt.Key_Up || key===Qt.Key_Down) go(selected+(key===Qt.Key_Up?-1:1)*(listing || rowCount===1 ? 1 : columnCount))
        else if (key===Qt.Key_PageDown || key===Qt.Key_PageUp)
            go(selected+(key===Qt.Key_PageDown?1:-1)*(listing?Math.max(1,Math.floor(results.height/rows.rowH)):10))
        else if (!listing && key===Qt.Key_Right) go(slot+1)
        else if (!listing && key===Qt.Key_Left) go(slot-1)
        else if (!listing && key===Qt.Key_Home) go(0)
        else if (!listing && key===Qt.Key_End) go(names.length-1)
        else if (ctrl && key>=Qt.Key_0 && key<=Qt.Key_9 && !listing) choose(key===Qt.Key_0?9:key-Qt.Key_1)
        else return false
        return true
    }
    function press(e:var):void {
        if (handle(e)) return
        if (!edit.activeFocus) {
            enter()
            if (e.text && !(e.modifiers&(Qt.ControlModifier|Qt.MetaModifier|Qt.AltModifier))) edit.insert(edit.cursorPosition,e.text)
        }
    }
    // Loaders may set visible before the input and workspace list exist.
    property bool initialized:false
    Component.onCompleted:{ initialized=true; reset() }
    onOpenedChanged:if (initialized) reset()
    onVisibleChanged: if (!visible) wheelAccum = 0
    onWorkspaceChanged: if (initialized && opened && !moved && names) slot=Math.max(0,layout.currentIndex)
    onNamesChanged: if (initialized && slot>=names.length) slot=0
    onQueryChanged:{
        cursorIndex=0
        results.positionViewAtBeginning()
        if (query) tools.error=""
    }
    onMatchesChanged: if (cursorIndex>=matches.length) cursorIndex=0
    WorkspaceMap {
        id:layout
        tools:view.tools
        viewing:view.opened && !view.listing
        offset:view.offset
        sample:view.sample
    }
    Connections {
        target:layout
        function onCurrentIndexChanged():void {
            if (view.initialized && view.opened && !view.moved) view.slot=Math.max(0,layout.currentIndex)
        }
    }
    component Label: DeskLabel {theme:view.theme;color:view.ink}
    // Keyboard input is handled centrally by edit/handle; pointer buttons
    // must not steal focus or join the Tab chain.
    component Button: Controls.AbstractButton {
        padding:0;focusPolicy:Qt.NoFocus;hoverEnabled:true
        Accessible.name:text
        background:null
        property bool showHint:true
        Controls.ToolTip.visible:showHint && view.prefs.showHints && (hovered || activeFocus) && !!text
        Controls.ToolTip.text:text
        Controls.ToolTip.delay:675
    }
    component Action:Button {
        id:act
        required property string symbol
        width:Math.round(42*view.k);height:width
        anchors.verticalCenter:parent.verticalCenter
        background: Rectangle {
            radius:width/2;color:act.hovered||act.activeFocus?view.chip:"transparent"
            border.width:act.activeFocus||act.visualFocus?1:0;border.color:view.shellAccent
        }
        contentItem:Label {glyph:act.symbol;size:Math.round(21*view.k);color:act.hovered?view.accentOnChip:view.shellInk;scale:act.down?.86:1}
    }
    MouseArea {
        anchors.fill:parent
        acceptedButtons:Qt.LeftButton|Qt.RightButton
        onClicked:view.tools.dismiss()
    }
    Rectangle {
        id:cap
        anchors.horizontalCenter:parent.horizontalCenter
        y:Math.round(9*view.k)
        width:Math.min(view.width-2*view.pad,Math.round((view.listing?508:365)*view.k))
        height:Math.round(56*view.k)
        color:view.shell; radius:Math.min(height/2,view.roundness*view.k)
        readonly property var triggerShift: view.tools.triggerOffsetFor(x, y, width, height, 14)
        transformOrigin: view.pointerAnchored ? view.tools.originFor(x, y, width, height, Item.Top) : Item.Top
        scale: 1 - .022 * view.retreat
        transform: Translate {
            x: view.pointerAnchored ? cap.triggerShift.x * view.retreat : view.edgeX * view.retreat
            y: view.pointerAnchored ? cap.triggerShift.y * view.retreat : view.edgeY * view.retreat
        }
        Behavior on width {
            enabled: view.prefs.motion
            MotionNumber { prefs:view.prefs; token:"elementMove"; base:175; curveName:"standardDecel" }
        }
        MouseArea {anchors.fill:parent;onClicked:view.enter()}
        Button {
            id:search
            objectName:"space-apps"
            x:view.pad;anchors.verticalCenter:parent.verticalCenter
            height:Math.round(39*view.k);width:height
            text:view.listing ? I18n.t("Voltar aos espaços") : I18n.t("Mostrar aplicativos")
            onClicked:if (view.listing) view.back();else view.openApps()
            background:Petal {
                lobes:8;depth:.044
                tone:search.hovered||search.activeFocus?view.accent:view.searchBg
            }
            contentItem:Label {
                glyph:view.listing?"arrow_back":"search";size:Math.round(21*view.k)
                color:search.hovered||search.activeFocus?view.accentInk:view.searchInk
            }
        }
        Rectangle {
            anchors.left:search.right;anchors.leftMargin:view.gap
            anchors.right:actions.left;anchors.rightMargin:view.gap
            anchors.verticalCenter:parent.verticalCenter
            height:Math.round(40*view.k);radius:Math.min(height/2,cap.radius);color:view.tile
            border.width:edit.activeFocus?1:0;border.color:view.accentOnTile
            TextInput {
                id:edit
                objectName:"space-input"
                anchors.fill:parent;anchors.leftMargin:Math.round(14*view.k);anchors.rightMargin:anchors.leftMargin
                clip:true;selectByMouse:true;maximumLength:512
                verticalAlignment:TextInput.AlignVCenter
                selectionColor:view.accent;selectedTextColor:view.accentInk
                color:view.ink;font.family:view.theme.family;font.pixelSize:Math.max(13,Math.round(15*view.k))
                Accessible.name:I18n.t("Buscar, calcular ou abrir")
                Keys.onPressed:e=>e.accepted=view.handle(e)
                Label {
                    visible:!edit.text && !edit.preeditText;anchors.fill:parent
                    text:edit.Accessible.name;size:edit.font.pixelSize;weight:440;color:view.muted
                }
            }
        }
        Row {
            id:actions
            height:parent.height;anchors.right:parent.right;anchors.rightMargin:view.gap
            Action {objectName:"space-wallpaper";symbol:"wallpaper";text:I18n.t("Papéis de parede");onClicked:view.tools.action("wallpaper",true)}
            Action {objectName:"space-music";symbol:"music_note";text:I18n.t("Música");onClicked:view.tools.action("now",true)}
        }
    }
    Rectangle {
        id:board
        objectName:"space-board"
        visible:!view.listing && view.names.length>0
        anchors.horizontalCenter:parent.horizontalCenter
        y:view.posY
        width:view.cellW*view.columnCount+(view.columnCount-1)*view.gap+2*view.pad
        height:view.cellH*view.rowCount+(view.rowCount-1)*view.gap+2*view.pad
        readonly property var triggerShift: view.tools.triggerOffsetFor(x, y, width, height, 14)
        scale:1-.022*view.retreat
        transformOrigin: view.pointerAnchored ? view.tools.originFor(x, y, width, height, Item.Top) : Item.Top
        transform: Translate {
            x: view.pointerAnchored ? board.triggerShift.x * view.retreat : view.edgeX * view.retreat
            y: view.pointerAnchored ? board.triggerShift.y * view.retreat : view.edgeY * view.retreat
        }
        color:view.shell;radius:Math.min(view.roundness*view.k,view.cellH*.25+view.pad)
        MouseArea {anchors.fill:parent;onClicked:view.enter()}
        WheelHandler {
            orientation: Qt.Vertical
            acceptedDevices: PointerDevice.Mouse | PointerDevice.TouchPad
            enabled: !layout.fromSnapshot || view.names.length > 1
            onWheel: e => {
                view.handleBoardWheel(e.angleDelta.y || e.pixelDelta.y)
                e.accepted = true
            }
        }
        WheelHandler {
            orientation: Qt.Horizontal
            acceptedDevices: PointerDevice.Mouse | PointerDevice.TouchPad
            enabled: !layout.fromSnapshot || view.names.length > 1
            onWheel: e => {
                view.handleBoardWheel(e.angleDelta.x || e.pixelDelta.x)
                e.accepted = true
            }
        }
        Grid {
            x:view.pad;y:view.pad;columns:view.columnCount;spacing:view.gap
            Repeater {
                model:board.visible ? view.names.slice(view.offset,view.offset+10) : []
                Button {
                    id:space
                    required property int index
                    required property string modelData
                    readonly property int position:view.offset+index
                    readonly property var row:layout.rowAt(position)
                    readonly property string spaceKey:layout.keyAt(position)
                    readonly property bool active:layout.hyprland ? !!row?.active : view.workspace===modelData
                    readonly property bool picked: view.slot===position
                    readonly property bool fromSnapshot: layout.fromSnapshot && !!row
                    readonly property var boxes:fromSnapshot ? [] : layout.tiles.filter(t=>t.space===modelData)
                    readonly property var nativeWindows:fromSnapshot && row ? layout.hyprlandWindows.filter(w=>w.spaceId===row.id) : []
                    readonly property bool hasWindows:fromSnapshot ? nativeWindows.length>0 : boxes.length>0
                    readonly property bool actionable:fromSnapshot ? layout.spaceActionable(position) : true
                    readonly property var ws:fromSnapshot ? row : (layout.spaces.find(w=>w.name===modelData) || null)
                    readonly property int r:Math.min(7*view.k,view.roundness)
                    readonly property int edge:Math.max(r,view.corner)
                    objectName:fromSnapshot ? "workspace-"+spaceKey : "workspace-"+modelData
                    width:view.cellW;height:view.cellH
                    Accessible.name:I18n.t("Espaço %1",[modelData])
                    text:Accessible.name + " · " + Accessible.description + (view.offset===0 ? "  Ctrl+"+((index+1)%10) : "")
                    Accessible.selected:picked
                    Accessible.description: active ? I18n.t("Espaço atual") :
                        fromSnapshot ? (actionable ? I18n.t("Ativar") : I18n.t("Indisponível")) :
                        ws ? I18n.t("Ativar") : I18n.t("Criar e abrir")
                    onClicked:view.choose(position)
                    enabled:!layout.busy
                    scale:down?.978:1
                    Behavior on scale { MotionNumber { prefs:view.prefs; token:"elementMove"; base:90; curveName:"expressiveFastEffects" } }
                    background:Rectangle {
                        topLeftRadius:space.index===0?space.edge:space.r
                        topRightRadius:space.index===view.columnCount-1?space.edge:space.r
                        bottomLeftRadius:space.index===(view.rowCount-1)*view.columnCount?space.edge:space.r
                        bottomRightRadius:space.index===view.shown-1?space.edge:space.r
                        color:space.hovered?Qt.tint(view.tile,Qt.alpha(view.accent,.10)):view.tile
                        Behavior on color { MotionColor { prefs:view.prefs; token:"elementMove"; base:110; curveName:"expressiveFastEffects" } }
                    }
                    contentItem:Item {
                        Label {
                            visible:!space.hasWindows
                            anchors.centerIn:parent
                            width:parent.width-view.pad*2
                            size:Math.round(Math.max(19,Math.min(46*view.k,view.cellH*.34)))
                            color:space.hovered || space.activeFocus || space.visualFocus || (space.picked && view.moved) ? view.accentOnTile : view.muted
                            horizontalAlignment:Text.AlignHCenter;weight:490
                            text:space.modelData
                        }
                        Label {
                            visible:space.fromSnapshot && space.hasWindows
                            anchors.left:parent.left;anchors.top:parent.top
                            anchors.leftMargin:Math.round(view.metrics.pad*1.6)
                            width:Math.max(0,parent.width-2*anchors.leftMargin)
                            height:view.metrics.header
                            size:Math.max(11,Math.round(13*view.k));weight:600
                            color:space.active ? view.accentOnTile : view.ink
                            horizontalAlignment:Text.AlignLeft
                            text:view.metrics.dense ? space.modelData : I18n.t("Espaço %1",[space.modelData])
                        }
                        Item {
                            id:windows
                            visible:!space.fromSnapshot
                            anchors.fill:parent
                            anchors.margins:Math.round(3*view.k)
                            Repeater {
                                model:space.boxes.slice(-32)
                                Rectangle {
                                    id:mini
                                    required property var modelData
                                    readonly property var win:modelData.win
                                    readonly property string previous:layout.lastImage(modelData)
                                    readonly property var entry: modelData.app ? DesktopEntries.heuristicLookup(modelData.app) : null
                                    readonly property string icon:entry?.icon ? view.host.iconUrl(entry.icon) : view.host.appIconUrl(modelData.app)
                                    x:Math.round(modelData.x*windows.width);y:Math.round(modelData.y*windows.height)
                                    width:Math.max(1,Math.round((modelData.x+modelData.w)*windows.width)-x-1)
                                    height:Math.max(1,Math.round((modelData.y+modelData.h)*windows.height)-y-1)
                                    radius:Math.min(11*view.k,width*.12,height*.12)
                                    clip:true
                                    color:Qt.tint(view.miniFill,Qt.alpha(view.accent,win?.activated?.18:.07))
                                    Rectangle {
                                        id:matte
                                        visible:false;anchors.fill:parent
                                        radius:mini.radius
                                        layer.enabled:frame.visible
                                        layer.smooth:true
                                    }
                                    Image {
                                        id:frame
                                        objectName:"workspace-frame"
                                        anchors.fill:parent
                                        source:mini.previous || layout.imageFor(mini.win)
                                        layer.enabled:visible
                                        layer.effect:MultiEffect {autoPaddingEnabled:false;maskEnabled:true;maskSource:matte}
                                        cache:false;asynchronous:false;retainWhileLoading:false
                                        fillMode:Image.PreserveAspectCrop
                                        visible:status===Image.Ready
                                        Accessible.ignored:true
                                    }
                                    Column {
                                        width:parent.width;anchors.centerIn:parent;spacing:view.gap
                                        visible:!frame.visible
                                        Item {
                                            visible:!view.prefs.titleOnly && width>=10
                                            width:Math.min(40*view.k,mini.width*.53,mini.height*.5);height:width
                                            anchors.horizontalCenter:parent.horizontalCenter
                                            Image {
                                                id:small
                                                anchors.fill:parent;source:mini.icon
                                                sourceSize:Qt.size(80,80);fillMode:Image.PreserveAspectFit
                                            }
                                            Label {
                                                anchors.centerIn:parent;visible:small.status!==Image.Ready
                                                glyph:"web_asset";size:Math.max(1,parent.width*.8);color:win?.activated ? view.accentOnMiniActive : view.accentOnMini
                                            }
                                        }
                                        Label {
                                            anchors.horizontalCenter:parent.horizontalCenter
                                            width:Math.max(0,parent.width-10)
                                            visible:width>=23 && mini.height>=38 && (view.prefs.labels || view.prefs.titleOnly)
                                            text:mini.modelData.title || mini.modelData.app || I18n.t("Janela")
                                            size:Math.max(11,Math.round(13*view.k));weight:550
                                            color:win?.activated ? view.miniActiveInk : view.miniInk
                                            horizontalAlignment:Text.AlignHCenter
                                        }
                                    }
                                }
                            }
                        }
                        Flickable {
                            id:nativeWindowsBox
                            contentHeight:nativeList.implicitHeight
                            contentWidth:width
                            boundsBehavior:Flickable.StopAtBounds
                            interactive:contentHeight>height
                            Controls.ScrollBar.vertical: Controls.ScrollBar {}
                            visible:space.fromSnapshot
                            anchors.fill:parent
                            anchors.leftMargin:view.metrics.pad;anchors.rightMargin:view.metrics.pad
                            anchors.topMargin:view.metrics.header
                            anchors.bottomMargin:view.metrics.pad
                            clip:true
                            Column {
                                id:nativeList
                                width:parent.width
                                spacing:view.metrics.gap
                                Repeater {
                                    model:space.nativeWindows
                                    Controls.AbstractButton {
                                        id:winRow
                                        required property var modelData
                                        readonly property var entry:modelData.appId ? DesktopEntries.heuristicLookup(modelData.appId) : null
                                        readonly property string iconSource:entry?.icon ? view.host.iconUrl(entry.icon) : view.host.appIconUrl(modelData.appId)
                                        readonly property bool allowed:layout.windowActionable(modelData)
                                        objectName:"workspace-window-"+modelData.id
                                        width:nativeList.width
                                        height:view.metrics.row
                                        padding:0;focusPolicy:Qt.NoFocus;hoverEnabled:true
                                        Accessible.name:modelData.title || modelData.appId || I18n.t("Janela")
                                        Accessible.description:modelData.active ? I18n.t("Em foco") :
                                            allowed ? I18n.t("Ativar janela") : I18n.t("Indisponível")
                                        Accessible.selected:modelData.active
                                        onClicked:layout.focusWindow(modelData)
                                        background:Rectangle {
                                            radius:Math.min(11*view.k,height/2)
                                            color:winRow.hovered?Qt.alpha(view.accent,.18):winRow.activeFocus||winRow.visualFocus?Qt.alpha(view.accent,.16):modelData.active?Qt.alpha(view.accent,.11):"transparent"
                                            border.width:winRow.activeFocus||winRow.visualFocus?2:modelData.active?1:0
                                            border.color:winRow.activeFocus||winRow.visualFocus?view.accentOnTile:view.accent
                                        }
                                        contentItem:Item {
                                            Image {
                                                id:winIcon
                                                anchors.left:parent.left;anchors.leftMargin:Math.round(4*view.k)
                                                anchors.verticalCenter:parent.verticalCenter
                                                width:Math.min(Math.round(19*view.k),parent.height-2);height:width
                                                source:winRow.iconSource
                                                sourceSize:Qt.size(32,32);fillMode:Image.PreserveAspectFit
                                                asynchronous:true
                                            }
                                            Label {
                                                visible:winIcon.status!==Image.Ready
                                                anchors.verticalCenter:parent.verticalCenter
                                                anchors.horizontalCenter:winIcon.horizontalCenter
                                                glyph:"web_asset";size:winIcon.width;color:view.accentOnTile
                                            }
                                            Label {
                                                anchors.left:winIcon.right;anchors.leftMargin:Math.round(4*view.k)
                                                anchors.right:parent.right;anchors.rightMargin:Math.round(5*view.k)
                                                anchors.verticalCenter:parent.verticalCenter
                                                text:winRow.Accessible.name
                                                size:Math.max(11,Math.round(14*view.k));weight:520
                                                color:modelData.active?view.ink:view.muted
                                                horizontalAlignment:Text.AlignLeft
                                            }
                                        }
                                    }
                                }
                            }
                        }
                        Rectangle {
                            visible:!space.fromSnapshot && space.boxes.some(t=>!!layout.lastImage(t))
                            width:Math.round(22*view.k);height:width;radius:width/2
                            anchors {bottom:parent.bottom;right:parent.right;margins:view.gap}
                            color:"#e6101018"
                            Label {anchors.centerIn:parent;glyph:"history";size:Math.round(15*view.k);color:"#ffffff"}
                            Accessible.name:I18n.t("Última prévia deste espaço")
                            Accessible.role:Accessible.Graphic
                        }
                        Rectangle {
                            anchors.fill:parent
                            topLeftRadius:space.index===0?space.edge:space.r
                            topRightRadius:space.index===view.columnCount-1?space.edge:space.r
                            bottomLeftRadius:space.index===(view.rowCount-1)*view.columnCount?space.edge:space.r
                            bottomRightRadius:space.index===view.shown-1?space.edge:space.r
                            color:"transparent"
                            border.width:space.picked || space.hovered || space.activeFocus || space.visualFocus ? Math.max(2,Math.round(2*view.k)):space.active || space.ws?.urgent?1:0
                            border.color:space.ws?.urgent ? view.urgentInk : Qt.alpha(view.accentOnTile,space.picked || space.activeFocus || space.visualFocus ? 1:space.hovered?.82:.56)
                        }
                    }
                }
            }
        }
    }
    Rectangle {
        id:rows
        readonly property int rowH:Math.round(62*view.k)
        objectName:"space-results"
        visible:view.listing
        x:Math.round((parent.width-width)/2);y:view.posY
        width:Math.min(parent.width-2*view.pad,Math.round(573*view.k))
        height:view.pad*2+Math.min(Math.max(1,view.matches.length)*rowH,rowH*8,view.height-y-2*view.pad)
        color:view.shell;radius:Math.min(view.roundness*view.k,27*view.k)
        MouseArea { anchors.fill:parent;onClicked:view.enter() }
        Label {
            anchors.centerIn:parent
            visible:!view.matches.length;size:Math.round(15*view.k);color:view.shellMuted
            text:I18n.t("Nenhum resultado")
        }
        ListView {
            id:results
            anchors.fill:parent;anchors.margins:view.pad;clip:true
            boundsBehavior:Flickable.StopAtBounds
            model:view.matches
            currentIndex:view.cursorIndex
            onCurrentIndexChanged: if (currentIndex >= 0) positionViewAtIndex(currentIndex, ListView.Contain)
            Controls.ScrollBar.vertical:Controls.ScrollBar {}
            delegate:Button {
                id:result
                required property int index
                required property var modelData
                readonly property bool chosen:index===view.cursorIndex
                readonly property color ink:chosen?view.accentInk:result.hovered||result.activeFocus?view.hoverInk:view.shellInk
                readonly property color subInk:chosen?view.accentInk:result.hovered||result.activeFocus?view.hoverInk:view.shellMuted
                readonly property string label:modelData.name
                objectName:"space-result-"+index
                showHint:resultTitle.truncated || note.truncated
                width:results.width; height:rows.rowH
                text:modelData.hint ? label+" · "+modelData.hint : label
                Accessible.name:label;Accessible.selected:chosen
                onClicked:view.choose(index)
                background:Rectangle {
                    radius:Math.min(rows.radius,16*view.k)
                    color:result.chosen?view.accent:result.hovered||result.activeFocus?view.chip:"transparent"
                    border.width:result.activeFocus||result.visualFocus?2:0
                    border.color:view.shellAccent
                }
                contentItem:Item {
                    Item {
                        x:Math.round(13*view.k);width:Math.round(32*view.k);height:width;anchors.verticalCenter:parent.verticalCenter
                        Image {
                            id:art
                            source: {
                                const icon=result.modelData.entry?.icon
                                if (!icon || (result.modelData.match && !view.prefs.colorful)) return ""
                                return view.host.iconUrl(icon)
                            }
                            anchors.fill:parent;sourceSize:Qt.size(88,88);fillMode:Image.PreserveAspectFit
                        }
                        Label {
                            anchors.centerIn:parent;visible:art.status!==Image.Ready
                            color:result.ink;size:Math.round(25*view.k);glyph:result.modelData.symbol || "apps"
                        }
                    }
                    Label {
                        id:resultTitle
                        x:Math.round(60*view.k);height:parent.height;width:Math.max(0,note.x-x-view.pad)
                        text:result.label;color:result.ink;size:Math.round((result.modelData.kind==="copy"?20:16)*view.k)
                        weight:result.chosen?650:500
                    }
                    Label {
                        id:note
                        anchors.right:parent.right;anchors.rightMargin:2*view.pad
                        width:Math.min(implicitWidth,parent.width*.42)
                        horizontalAlignment:Text.AlignRight
                        height:parent.height;text:result.modelData.hint || ""
                        color:result.subInk;size:Math.round(14*view.k)
                    }
                }
            }
        }
    }
    Rectangle {
        anchors.horizontalCenter:parent.horizontalCenter
        y:(view.listing?rows.y+rows.height:board.y+board.height)+view.pad
        width:Math.min(parent.width-24,info.implicitWidth+32);height:40;radius:20
        color:view.shell
        visible:!view.sample && (!!view.issue || (!view.listing && view.names.length>10))
        Label {
            id:info;anchors.centerIn:parent;size:14
            width:parent.width-24
            color:view.shellInk
            horizontalAlignment:Text.AlignHCenter
            text:view.issue || I18n.t("Página %1 de %2 · PgUp / PgDown",[1+view.offset/10,Math.ceil(view.names.length/10)])
        }
    }
}
