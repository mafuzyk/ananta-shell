pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Controls as Controls
import "SettingsCatalog.js" as Catalog
import "Looks.js" as Looks

Item {
    id: editor
    required property var theme
    required property var prefs
    readonly property var host: theme.model
    readonly property var zones: prefs.barGroups
    readonly property var names: prefs.vertical ? [I18n.t("Topo"),I18n.t("Centro"),I18n.t("Base")] : [I18n.t("Esquerda"),I18n.t("Centro"),I18n.t("Direita")]
    readonly property var presets: [I18n.t("Clássica"),I18n.t("Pulso"),I18n.t("Foco")]
    readonly property var ink: theme.ink
    property int page: 0
    property string chosen: "menu"
    readonly property var choice: host.info(chosen)
    readonly property int which: zones.findIndex(z=>z.includes(chosen))
    readonly property int position: which < 0 ? -1 : zones[which].indexOf(chosen)
    readonly property bool canRemove: which >= 0 && zones.reduce((count,z)=>count+z.length,0) > 1
    property string dragging: ""
    property point at
    property int targetZone: -1
    property int insertAt: -1

    function editIcon():void { page=3;chosen="menu" }
    component Preview:Loader {
        id:badge
        property color ink:editor.theme.accent
        active:visible
        width:22;height:width;anchors.verticalCenter:parent.verticalCenter
        sourceComponent: LauncherIcon {
            host:editor.host;theme:editor.theme
            ink:badge.ink;neutral:badge.ink
        }
    }
    function set(key: string, value: var): void {
        prefs[key] = value
        prefs.save()
    }
    function move(to: int): void {
        if (which === to) return
        prefs.assignBar(chosen,to,-1)
    }
    function restore(): void {
        const next = prefs.bars.slice()
        next[prefs.deckStyle] = prefs.initialBars[prefs.deckStyle].map(g=>g.slice())
        set("bars",next)
    }
    function pointAt(p: point): void {
        at = mapFromItem(null,p.x,p.y)
        targetZone = -1
        for (let n=0;n<3;n++) {
            const strip = strips.itemAt(n)
            if (!strip) continue
            const local = strip.mapFromItem(editor,at.x,at.y)
            if (!strip.contains(local)) continue
            targetZone = n
            insertAt = strip.findPosition(local.x)
            break
        }
    }
    function completeDrop(): void {
        if (!dragging) return
        const item = dragging
        const zone = targetZone
        const before = position
        let pos = insertAt
        if (zone === which && before < pos) pos--
        cancelDrop()
        if (zone >= 0) prefs.assignBar(item,zone,pos)
    }
    function cancelDrop(): void { dragging=""; targetZone=-1; insertAt=-1 }
    onVisibleChanged: if (!visible) cancelDrop()
    component Title: Text {
        property int weight: 525
        font.family: editor.theme.family
        font.pixelSize: 15
        font.weight: weight
        font.variableAxes: ({"wght":weight})
        color:editor.ink
        textFormat:Text.PlainText
        maximumLineCount:1; elide:Text.ElideRight
        verticalAlignment:Text.AlignVCenter
    }
    component Symbol: Text {
        font.family:editor.theme.symbolFamily
        font.pixelSize:21
        font.features:({"liga":1}); color:editor.theme.accent
        horizontalAlignment: Text.AlignHCenter
        verticalAlignment: Text.AlignVCenter
        Accessible.ignored:true
    }
    component Pill:Controls.AbstractButton {
        id:button
        property bool chosen:false
        property bool quiet:false
        property bool launcher:false
        property bool curvedIcon:false
        property int curve:height/2
        property string glyph:""
        property string hint:text
        readonly property color foreground:chosen?editor.theme.accentText:editor.ink
        implicitWidth:Math.max(40,label.implicitWidth+24);implicitHeight:40
        hoverEnabled:true
        opacity:enabled?1:.4
        Accessible.name:hint
        background:Rectangle {
            radius:button.curve
            color:button.chosen?editor.theme.accent:button.hovered?Qt.lighter(editor.theme.chip,1.38):
                   button.quiet?"transparent":editor.theme.chip
            border.width:button.visualFocus?2:0; border.color:"white"
            Behavior on color { ColorAnimation { duration:editor.theme.animate?110:0 } }
        }
        contentItem:Item {
            Row {
                id:label; anchors.centerIn:parent; spacing:7
                Loader {
                    active:button.curvedIcon;visible:active;width:32;height:16;anchors.verticalCenter:parent.verticalCenter
                    sourceComponent:Item {
                        Rectangle { width:32;height:2;radius:1;color:button.foreground }
                        ConcavePlate {
                            width:20;height:13;x:6;y:1
                            edge:"top";radius:6;fill:button.foreground
                        }
                    }
                }
                Preview {visible:button.launcher;ink:button.foreground;width:Math.min(24,button.width-4)}
                Symbol { visible:!!text && !button.launcher; text:button.glyph; color:button.foreground; anchors.verticalCenter:parent.verticalCenter }
                Title { visible:!!text; text:button.text; font.pixelSize:14; weight:615; color:button.foreground; anchors.verticalCenter:parent.verticalCenter }
            }
        }
        Controls.ToolTip.visible:hovered && !text.length && !editor.dragging
        Controls.ToolTip.delay:550; Controls.ToolTip.text:hint
    }
    component Handle: DragHandler {
        id: handle
        required property string key
        target:null
        dragThreshold:6
        onActiveChanged: {
            if (active) {
                editor.chosen=key
                editor.dragging=key
                editor.pointAt(centroid.scenePosition)
            } else if (editor.dragging===key) editor.completeDrop()
        }
        onActiveTranslationChanged: if (active) editor.pointAt(centroid.scenePosition)
        onCanceled: editor.cancelDrop()
    }
    component Adjust:Item {
        id:adjustment
        required property string field
        required property string title
        required property int low
        required property int high
        property string unit:" px"
        width:356;height:editor.page===1?53:70
        opacity:enabled?1:.5
        Title { text:adjustment.title; weight:580; anchors.left:parent.left }
        Title { text:editor.prefs[adjustment.field]+adjustment.unit; color:editor.theme.accent; anchors.right:parent.right }
        Controls.Slider {
            id:slide
            objectName:"bar-slider-"+adjustment.field
            x:-4; y:editor.page===1?20:24; width:parent.width+8; height:editor.page===1?32:42
            from:adjustment.low; to:adjustment.high; stepSize:1
            value:editor.prefs[adjustment.field]
            snapMode: Controls.Slider.SnapAlways
            Accessible.name:adjustment.title
            onMoved: {
                editor.prefs[adjustment.field]=Math.round(value)
                editor.host.saveSoon()
            }
            onPressedChanged: if (!pressed) editor.prefs.save()
            background:Rectangle {
                x:slide.leftPadding; width:slide.availableWidth; height:13; radius:7; color:editor.theme.chip
                anchors.verticalCenter:parent.verticalCenter
                Rectangle { width:parent.width*slide.visualPosition; height:parent.height;radius:7;color:editor.theme.accent }
            }
            handle:Rectangle {
                width:11;height:editor.page===1?25:31;radius:6;color:editor.theme.accent
                x:slide.leftPadding+slide.visualPosition*(slide.availableWidth-width)
                anchors.verticalCenter:parent.verticalCenter
                border.width:2;border.color:slide.visualFocus?"white":"#101013"
            }
        }
    }
    Rectangle {
        width:534;height:parent.height;radius:editor.theme.radius ?? 24
        color:editor.theme.sidebarColor || Qt.darker(editor.theme.base,3.05)
        Title { x:20;y:17; text:I18n.t("Barra"); font.pixelSize:22;weight:640 }
        Pill {
            id: curved
            objectName:"bar-concave"
            x:166;y:11;width:174
            curvedIcon:true
            text:I18n.t("Côncavas")
            hint:I18n.t("Cantos côncavos")
            chosen:editor.prefs.barStyle==="concave"
            Accessible.checkable:true; Accessible.checked:chosen
            property string priorStyle:"islands"
            onClicked:{
                if (chosen) {
                    editor.prefs.setOption("barStyle",priorStyle)
                } else {
                    priorStyle=editor.prefs.barStyle
                    editor.prefs.setOption("barStyle","concave")
                }
            }
        }
        Pill {
            x:352;y:11;width:110
            text:editor.prefs.barVisible?I18n.t("Visível"):I18n.t("Oculta");chosen:editor.prefs.barVisible
            glyph:chosen?"visibility":"visibility_off"
            Accessible.checkable:true;Accessible.checked:chosen
            onClicked:editor.set("barVisible",!chosen)
        }
        Pill { x:474;y:11;glyph:"restore"; hint:I18n.t("Restaurar este perfil");onClicked:editor.restore() }
        Row {
            id: edges
            x:18;y:59;spacing:4
            Title {
                width:90;height:40
                text:I18n.t("Posição")
                font.pixelSize:15;weight:585
            }
            Repeater {
                id:sides
                model:Catalog.edges
                Controls.AbstractButton {
                    id:edge
                    required property int index
                    required property var modelData
                    readonly property string side:modelData[0]
                    readonly property bool selected:editor.prefs.barEdge===side
                    readonly property color ink:selected?editor.theme.accentText:editor.ink
                    objectName:"bar-edge-"+side
                    width:98;height:40
                    text:I18n.t(modelData[1])
                    hoverEnabled:true
                    focusPolicy:Qt.StrongFocus
                    activeFocusOnTab:selected || activeFocus
                    Accessible.name:I18n.t("Posição da barra")+": "+text
                    Accessible.role:Accessible.RadioButton
                    Accessible.checkable:true
                    Accessible.checked:selected
                    onClicked:editor.prefs.setOption("barEdge",side)
                    function move(to:int):void {
                        const next=sides.itemAt((to+sides.count)%sides.count)
                        next.forceActiveFocus(Qt.TabFocusReason)
                        next.click()
                    }
                    Keys.onLeftPressed:move(index-1)
                    Keys.onRightPressed:move(index+1)
                    Keys.onUpPressed:move(index-1)
                    Keys.onDownPressed:move(index+1)
                    Keys.onPressed:event=>{
                        if (event.key===Qt.Key_Home || event.key===Qt.Key_End) {
                            move(event.key===Qt.Key_Home?0:sides.count-1)
                            event.accepted=true
                        }
                    }
                    Keys.onReturnPressed:click()
                    Keys.onEnterPressed:click()
                    background:Rectangle {
                        radius:13
                        color:edge.selected?editor.theme.accent:edge.hovered?Qt.lighter(editor.theme.chip,1.32):editor.theme.chip
                        border.width:edge.visualFocus?2:0
                        border.color:edge.ink
                        Behavior on color { ColorAnimation {duration:editor.theme.animate?100:0} }
                    }
                    contentItem:Item {
                        Row {
                            anchors.centerIn:parent;spacing:6
                            Rectangle {
                                width:17;height:14;radius:3;anchors.verticalCenter:parent.verticalCenter
                                color:"transparent";border.width:1;border.color:Qt.alpha(edge.ink,.6)
                                Rectangle {
                                    readonly property bool vertical:edge.side==="left"||edge.side==="right"
                                    width:vertical?3:13;height:vertical?10:3
                                    x:edge.side==="right"?12:2;y:edge.side==="bottom"?9:2
                                    radius:1;color:edge.ink
                                }
                            }
                            Title {
                                text:edge.text;color:edge.ink;weight:edge.selected?655:535
                                font.pixelSize:13;minimumPixelSize:11;fontSizeMode:Text.HorizontalFit
                                width:Math.min(65,implicitWidth);anchors.verticalCenter:parent.verticalCenter
                            }
                        }
                    }
                }
            }
        }
        Row {
            x:18;y:107;spacing:6
            Repeater {
                model:editor.presets
                Pill {
                    required property int index
                    required property string modelData
                    width:162;height:39
                    text:modelData; glyph:["view_compact","graphic_eq","lens"][index]
                    chosen:editor.prefs.deckStyle===index
                    onClicked:editor.set("deckStyle",index)
                }
            }
        }
        Column {
            x:18;y:155;spacing:7
            Repeater {
                id:strips
                model:3
                Rectangle {
                    id:strip
                    objectName:"bar-strip-"+index
                    required property int index
                    readonly property var items:editor.zones[index]
                    readonly property bool highlight:editor.dragging?editor.targetZone===index:editor.which===index
                    readonly property int stride: Math.min(47,Math.floor(367/Math.max(1,items.length)))
                    width:498;height:65;radius:17
                    color:highlight?Qt.alpha(editor.theme.accent,.16):Qt.alpha(editor.ink,.065)
                    border.width:highlight?1:0;border.color:editor.theme.accent
                    function findPosition(px:real):int {
                        return Math.max(0,Math.min(items.length,Math.round((px-line.x)/stride)))
                    }
                    Pill {
                        x:7;width:112;height:50;curve:14;quiet:true
                        anchors.verticalCenter:parent.verticalCenter
                        text:editor.names[strip.index];hint:I18n.t("Mover ")+editor.choice.name+I18n.t(" para ")+text
                        glyph:editor.which===strip.index?"check":"add"
                        onClicked:editor.move(strip.index)
                    }
                    Rectangle {x:120;anchors.verticalCenter:parent.verticalCenter;width:1;height:40;color:Qt.alpha(editor.ink,.14)}
                    Title {
                        x:142;anchors.verticalCenter:parent.verticalCenter
                        visible:strip.items.length===0
                        text:I18n.t("Solte um módulo aqui");font.pixelSize:14;color:editor.theme.faint
                    }
                    Row {
                        id:line;x:128;anchors.verticalCenter:parent.verticalCenter;spacing:3
                        Repeater {
                            model:strip.items
                            Pill {
                                id:token
                                required property string modelData
                                readonly property var info:editor.host.info(modelData)
                                width:strip.stride-3;height:44;curve:Math.min(15,width/2)
                                launcher:modelData==="menu"
                                hint:info?.name || modelData;glyph:info?.symbol || "apps"
                                chosen:editor.chosen===modelData
                                opacity:editor.dragging===modelData ? .35 : 1
                                onClicked:editor.chosen=modelData
                                Handle { key:token.modelData }
                            }
                        }
                    }
                    Rectangle {
                        visible:editor.dragging!=="" && editor.targetZone===strip.index
                        x:line.x+strip.stride*editor.insertAt-4
                        width:4;radius:2;height:42;y:16;color:editor.theme.accent
                    }
                }
            }
        }
        Rectangle {
            x:18;y:380;width:498;height:78;radius:20;color:editor.theme.chip
            Symbol {visible: editor.chosen!=="menu";x:14;width:40;height:parent.height;text:editor.choice?.symbol||"apps";font.pixelSize:26}
            Pill {
                objectName:"bar-icon-open"
                x:11;width:46;height:46;anchors.verticalCenter:parent.verticalCenter
                visible:editor.chosen==="menu";launcher:true;chosen:true;hint:I18n.t("Ícone do lançador")
                onClicked:editor.editIcon()
            }
            Column {
                x:62;anchors.verticalCenter:parent.verticalCenter;spacing:3
                Title {width:236;text:editor.choice?.name||"";weight:630;font.pixelSize:17}
                Title {text:editor.which<0?I18n.t("Escolha um grupo acima"):I18n.t("Grupo · ")+editor.names[editor.which];font.pixelSize:13;color:editor.theme.faint}
            }
            Row {
                anchors.right:parent.right;anchors.rightMargin:12;anchors.verticalCenter:parent.verticalCenter;spacing:6
                Pill {
                    glyph:"arrow_back";hint:I18n.t("Mover para a esquerda");enabled:editor.position>0
                    onClicked:editor.prefs.assignBar(editor.chosen,editor.which,editor.position-1)
                }
                Pill {
                    glyph:"arrow_forward";hint:I18n.t("Mover para a direita")
                    enabled:editor.which>=0 && editor.position<editor.zones[editor.which].length-1
                    onClicked:editor.prefs.assignBar(editor.chosen,editor.which,editor.position+1)
                }
                Pill {
                    width:55;glyph:editor.which>=0?"visibility_off":"add"
                    hint:editor.which>=0?I18n.t("Retirar da barra"):I18n.t("Adicionar ao centro")
                    enabled:editor.which<0 || editor.canRemove
                    chosen:true
                    onClicked:editor.move(editor.which>=0?-1:1)
                }
            }
        }
    }
    Rectangle {
        x:546;width:400;height:parent.height;radius:editor.theme.radius ?? 24;color:editor.theme.sidebarColor ? (editor.theme.editorCard || editor.theme.cardColor) : "#101014"
        Row {
            x:14;y:14;spacing:5
            Repeater {
                model:[I18n.t("Módulos"),I18n.t("Forma"),"Desktop",I18n.t("Ícone")]
                Pill {
                    required property int index
                    required property string modelData
                    objectName:"bar-tab-"+index
                    width:89;height:42;text:modelData
                    chosen:editor.page===index
                    onClicked:if (index===3) editor.editIcon(); else editor.page=index
                }
            }
        }
        Loader {
            x:16;y:74;width:parent.width-32;height:parent.height-y-14
            active:editor.page===3 && editor.visible
            sourceComponent:LauncherIconSettings {theme:editor.theme}
        }
        Title {
            visible:editor.page===0; x:18; y:67
            text:I18n.t("Arraste ou clique no módulo e depois no grupo.")
            font.pixelSize:14; color:editor.theme.faint
        }
        Flickable {
            id:catalog
            objectName:"bar-catalog"
            visible:editor.page===0
            x:14; y:94; width:parent.width-x-8; height:parent.height-y-15
            contentHeight:grid.implicitHeight
            contentWidth:width
            boundsBehavior:Flickable.StopAtBounds
            flickableDirection:Flickable.VerticalFlick
            // Mouse drags belong to the module. Keep the wheel, touch and
            // the visible scrollbar available for browsing the catalog.
            acceptedButtons:Qt.NoButton
            clip:true
            function reveal(option:var):void {
                if (!option || editor.dragging) return
                cancelFlick()
                if (option.y < contentY) contentY=option.y
                else if (option.y+option.height>contentY+height)
                    contentY=option.y+option.height-height
            }
            Controls.ScrollBar.vertical: Controls.ScrollBar {
                id:scroll
                width:10; padding:2
                policy:catalog.contentHeight>catalog.height?Controls.ScrollBar.AlwaysOn:Controls.ScrollBar.AlwaysOff
                contentItem:Rectangle {
                    implicitWidth:6; implicitHeight:36; radius:width/2
                    color:scroll.pressed||scroll.hovered?editor.theme.accent:Qt.alpha(editor.ink,.34)
                }
            }
            Grid {
                id:grid
                columns:2; spacing:3
                Repeater {
                    id:options
                    model:editor.host.modules
                    Controls.AbstractButton {
                        id:option
                        required property int index
                        required property var modelData
                        objectName:"bar-option-"+modelData.id
                        readonly property bool selected:editor.chosen===modelData.id
                        readonly property bool placed:editor.zones.some(z=>z.includes(modelData.id))
                        readonly property color fg:selected?editor.theme.accentText:editor.ink
                        width:Math.floor((catalog.width-14-grid.spacing)/2); height:34
                        hoverEnabled:true
                        focusPolicy:Qt.StrongFocus
                        Controls.ToolTip.visible:(option.hovered || option.visualFocus) && modTitle.truncated
                        Controls.ToolTip.delay:450
                        Controls.ToolTip.text:modTitle.text
                        Accessible.name:modelData.name+(placed?I18n.t(", na barra"):I18n.t(", oculto"))
                        Accessible.selected:selected
                        onVisualFocusChanged:if (visualFocus) catalog.reveal(option)
                        Keys.onPressed:event=>{
                            let next=index
                            const stride=2*Math.max(1,Math.floor(catalog.height/(height+grid.spacing)))
                            switch (event.key) {
                            case Qt.Key_Up:next-=2;break
                            case Qt.Key_Down:next+=2;break
                            case Qt.Key_Left:next--;break
                            case Qt.Key_Right:next++;break
                            case Qt.Key_PageUp:next-=stride;break
                            case Qt.Key_PageDown:next+=stride;break
                            case Qt.Key_Home:next=0;break
                            case Qt.Key_End:next=options.count-1;break
                            case Qt.Key_Return:
                            case Qt.Key_Enter:click();event.accepted=true;return
                            default:event.accepted=false;return
                            }
                            event.accepted=true
                            const target=options.itemAt(Math.min(options.count-1,Math.max(0,next)))
                            if (target) target.forceActiveFocus(Qt.TabFocusReason)
                        }
                        background:Rectangle {
                            radius:14
                            color:option.selected?editor.theme.accent:option.hovered?editor.theme.chip:Qt.alpha(editor.ink,option.placed ? .095 : .05)
                            border.width:option.visualFocus?2:0
                            border.color:option.selected?editor.ink:editor.theme.accent
                        }
                        contentItem:Item {
                            Preview { x:10;visible:option.modelData.id==="menu";ink:option.fg }
                            Symbol { visible:option.modelData.id!=="menu";x:10;width:22;height:parent.height;color:option.fg;text:option.modelData.symbol }
                            Title {
                                id:modTitle
                                x:38;width:parent.width-66;height:parent.height;color:option.fg;font.pixelSize:14
                                text:option.modelData.id==="clipboard"?I18n.t("Histórico"):option.modelData.name
                            }
                            Symbol {
                                anchors.right:parent.right; anchors.rightMargin:7
                                width:19;height:parent.height;font.pixelSize:16
                                text:option.placed?"check":"add";color:Qt.alpha(option.fg,.74)
                            }
                        }
                        onClicked:editor.chosen=modelData.id
                        Handle { key:option.modelData.id }
                    }
                }
            }
        }
        Column {
            x:22;y:67;spacing:3;visible:editor.page===1
            Adjust {field:"barHeight";title:I18n.t("Altura dos grupos");low:26;high:60}
            Adjust {field:"barScreenGap";title:I18n.t("Distância da tela");low:0;high:64}
            Adjust {
                id:windowGap
                field:"barWindowGap";title:I18n.t("Distância das janelas");low:0;high:64
                enabled:editor.prefs.reserveSpace && !editor.prefs.setup.barHide
            }
            Adjust {field:"barMargin";title:I18n.t("Margem nas pontas");low:0;high:28;enabled:editor.prefs.barStyle!=="flush"}
            Adjust {field:"barRadius";title:I18n.t("Cantos");low:0;high:28}
            Adjust {field:"barAlpha";title:I18n.t("Opacidade");low:0;high:100;unit:"%"}
            Title {
                visible:!windowGap.enabled && editor.page===1
                width:356;height:18;font.pixelSize:13;color:Qt.alpha(editor.ink,.82)
                text:I18n.t("Requer espaço reservado e barra sempre visível.")
            }
            Pill {
                text:I18n.t("Restaurar aparência");glyph:"restore";width:356;height:38
                onClicked:{
                    editor.prefs.barHeight=42;editor.prefs.barMargin=11;editor.prefs.barRadius=25
                    const gaps=Looks.barGaps({barMargin:11,barStyle:editor.prefs.barStyle,
                                             barTheme:editor.prefs.barTheme,barEdge:editor.prefs.barEdge})
                    editor.prefs.barScreenGap=gaps.barScreenGap
                    editor.prefs.barWindowGap=gaps.barWindowGap
                    editor.set("barAlpha",93)
                }
            }
        }
        Column {
            visible:editor.page===2;x:22;y:74;spacing:5
            Repeater {
                model:[["widgetsVisible",I18n.t("Widgets no desktop"),"widgets"],["widgetClock",I18n.t("Relógio"),"schedule"],["widgetCalendar",I18n.t("Calendário"),"calendar_month"],
                    ["widgetIdentity",I18n.t("Perfil e saudação"),"person"],["widgetWeather",I18n.t("Clima"),"partly_cloudy_day"],["widgetPlayer","Player","music_note"]]
                Pill {
                    required property var modelData
                    width:356;height:39;curve:14;chosen:editor.prefs[modelData[0]]
                    text:modelData[1];glyph:chosen?"check":modelData[2]
                    Accessible.checkable:true;Accessible.checked:chosen
                    onClicked:editor.set(modelData[0],!chosen)
                }
            }
            Adjust {field:"widgetAlpha";title:I18n.t("Opacidade dos cartões");low:35;high:100;unit:"%"}
            Pill {
                text:I18n.t("Mover e redimensionar");glyph:"open_with";width:356
                enabled:["widgetClock","widgetCalendar","widgetPlayer","widgetWeather","widgetIdentity"].some(k=>editor.prefs[k])
                onClicked:editor.host.tools.action("layout",true)
            }
        }
    }
    Rectangle {
        visible:!!editor.dragging;z:10
        width:52;height:52;radius:19
        color:editor.theme.accent;border.width:2;border.color:editor.ink
        x:editor.at.x-width/2;y:editor.at.y-height/2;rotation:-6
        Preview {visible:editor.chosen==="menu";anchors.horizontalCenter:parent.horizontalCenter;ink:editor.theme.accentText;width:26}
        Symbol {visible:editor.chosen!=="menu";anchors.centerIn:parent;text:editor.choice?.symbol||"";color:editor.theme.accentText;font.pixelSize:26}
    }
}
