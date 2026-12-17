pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Controls as Controls
import Quickshell

Item {
    id: editor
    required property var theme
    required property var prefs
    readonly property bool radial:prefs.launcherMode==="radial"
    readonly property bool spaces:prefs.launcherMode==="spaces"
    readonly property bool gridMode:!radial && prefs.launcherMode!=="list"
    readonly property string familyName:({kickoff:"Kickoff",start:I18n.t("Iniciar"),launchpad:"Launchpad",overview:"GNOME"})[prefs.launcherMode] || ""
    property int selected: 0
    onVisibleChanged:if(visible)selected=Math.min(selected,prefs.count-1)
    property bool choosing: false
    onChoosingChanged: if (!choosing) search.clear()
    property bool programs: false
    readonly property var choice: prefs.menu[selected] || ({name:"",symbol:"apps",id:""})
    readonly property var candidates: {
        const items = programs ? prefs.apps : prefs.builtin
        return items.filter(i => i.name.toLowerCase().includes(search.text.toLowerCase()))
    }
    function set(id: string, value: var): void {
        prefs[id] = value
        prefs.save()
    }
    component Label: Text {
        property int weight: 530
        font.family: editor.theme.family
        font.pixelSize: 15
        font.weight: weight
        font.variableAxes: ({"wght":weight})
        color: editor.theme.ink
        verticalAlignment: Text.AlignVCenter
        maximumLineCount: 1
        textFormat: Text.PlainText
        elide: Text.ElideRight
    }
    component Symbol: Text {
        font.family: editor.theme.symbolFamily
        font.pixelSize: 21
        font.features: ({"liga":1})
        color: editor.theme.accent
        Accessible.ignored: true
        verticalAlignment: Text.AlignVCenter
    }
    component Button: Controls.AbstractButton {
        id: control
        property string glyph: ""
        property bool selected: false
        property string title: text
        property bool tiled: false
        implicitHeight: 39
        implicitWidth: Math.max(40,contents.implicitWidth+26)
        Accessible.name: title
        hoverEnabled: true
        background: Rectangle {
            radius: control.tiled ? 13:22
            border.width: control.visualFocus ? 2:0
            border.color: "white"
            color: control.selected ? editor.theme.accent :
                control.hovered ? Qt.lighter(editor.theme.chip,1.24) : editor.theme.chip
        }
        contentItem: Item {
            Row {
                anchors.centerIn: parent
                id: contents
                spacing: 6
                Symbol {
                    visible: !!text; text:control.glyph
                    anchors.verticalCenter:parent.verticalCenter
                    color: control.selected ? editor.theme.accentText : editor.theme.ink
                }
                Label {
                    visible: !!text; text:control.text
                    font.pixelSize:14
                    anchors.verticalCenter:parent.verticalCenter
                    color: control.selected ? editor.theme.accentText : editor.theme.ink
                }
            }
        }
    }
    component Range: Item {
        id: range
        required property string field
        required property string label
        required property string unit
        required property int from
        required property int to
        required property int step
        width: 463; height:36
        Label { text:range.label; width:105; anchors.verticalCenter:parent.verticalCenter }
        Controls.Slider {
            id: slider
            x: 111; width: parent.width - 185; height: parent.height
            from: range.from; to:range.to; stepSize:range.step
            value: editor.prefs[range.field]
            snapMode: Controls.Slider.SnapAlways
            Accessible.name:range.label
            onMoved: editor.set(range.field,value)
            background: Rectangle {
                x:slider.leftPadding; anchors.verticalCenter: parent.verticalCenter
                height:12; radius:6; width:slider.availableWidth; color:editor.theme.chip
                Rectangle { height: parent.height; width: slider.visualPosition*parent.width; radius:6; color:editor.theme.accent }
            }
            handle: Rectangle {
                x: slider.leftPadding+slider.visualPosition*(slider.availableWidth-width)
                anchors.verticalCenter: parent.verticalCenter
                width: 10; height: 31; radius: 5
                color: editor.theme.accent; border.width: 2; border.color: slider.visualFocus ? "white" : "#121217"
            }
        }
        Label { text: editor.prefs[range.field]+range.unit; color: editor.theme.accent; anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter }
    }
    Rectangle {
        width: 426; height: parent.height
        radius:editor.theme.radius ?? 24; color:editor.theme.sidebarColor || Qt.darker(editor.theme.base,3)
        Button {
            objectName:"menu-icon"
            x:12;y:10;width:39;height:39;title:I18n.t("Ícone do lançador")
            onClicked:editor.theme.editLauncherIcon()
            contentItem:Item {
                LauncherIcon {anchors.centerIn:parent;width:24;height:24;host:editor.theme.model;theme:editor.theme}
            }
            Controls.ToolTip.visible:hovered;Controls.ToolTip.text:title
        }
        Label { x:61; y:17;width:236; text:editor.radial?I18n.t("Escolha uma pétala"):editor.spaces?I18n.t("Visão geral"):editor.familyName ? I18n.t("Favoritos · ")+editor.familyName : editor.gridMode?I18n.t("Grade de favoritos"):I18n.t("Lista de favoritos"); font.pixelSize:20; weight:630 }
        Button {
            objectName:"menu-test"
            x: 307; y: 11; width: 105; height:37; glyph:"play_arrow"; text:I18n.t("Testar"); selected:true
            onClicked: editor.theme.model.tools.action("menu",true)
        }
        RadialMenu {
            id: thumb; visible:editor.radial
            y:52; anchors.horizontalCenter:parent.horizontalCenter
            width:345; height:width; editing:true
            prefs: editor.prefs; theme: editor.theme; choices:editor.prefs.menu
            selected:editor.selected; pointerMotion:true
            centerNote:I18n.t("Trocar ação")
            MouseArea {
                anchors.fill:parent
                hoverEnabled:true
                cursorShape: Qt.PointingHandCursor
                onClicked:e => {
                    const n=thumb.hit(e.x-width/2,e.y-height/2)
                    if (n<0) { editor.choosing = true; return }
                    editor.selected=n
                }
            }
            Keys.onPressed:e=>{
                if([Qt.Key_Left,Qt.Key_Up,Qt.Key_Right,Qt.Key_Down].includes(e.key)){
                    const d=e.key===Qt.Key_Left||e.key===Qt.Key_Up?-1:1
                    editor.selected=(editor.selected+editor.prefs.count+d)%editor.prefs.count
                    e.accepted=true
                }else if([Qt.Key_Return,Qt.Key_Enter,Qt.Key_Space].includes(e.key)){
                    editor.choosing=true;e.accepted=true
                }
            }
            activeFocusOnTab:true
            Accessible.role:Accessible.List
            Accessible.name:I18n.t("Menu radial. Use as setas e Enter para editar.")
            Rectangle { visible:thumb.activeFocus; anchors.fill:parent; radius:width/2; color:"transparent"; border.width:2; border.color:"white" }
        }
        Loader {
            x:13;y:62;width:400;height:184
            active:editor.visible && editor.spaces
            sourceComponent:Item {
                RoundedArt {
                    anchors.fill:parent;radius:17;sampleWidth:800
                    source:editor.theme.model.fileUrl(editor.theme.model.activePath)
                }
                SpaceLauncher {
                    tools:editor.theme.model.tools
                    sample:true
                    width:1920; height:Math.round(parent.height/scale)
                    transformOrigin:Item.TopLeft
                    scale:parent.width/width
                    Accessible.ignored:true
                }
            }
        }
        Row {
            visible:editor.spaces
            x:13;y:255;spacing:6
            Label {
                width:139;height:39
                text:I18n.t("Grade de espaços");weight:590
            }
            Repeater {
                model:[["10x1","10 × 1"],["5x2","5 × 2"],["2x5","2 × 5"]]
                Button {
                    required property var modelData
                    width:81;height:39
                    objectName:"menu-layout-"+modelData[0]
                    text:modelData[1]
                    title:I18n.t("Grade de espaços")+" · "+text
                    selected:editor.prefs.overviewGrid===modelData[0]
                    Accessible.checkable:true;Accessible.checked:selected
                    onClicked:editor.set("overviewGrid",modelData[0])
                }
            }
        }
        Label {
            x:13;y:308;width:400;height:23;visible:editor.spaces
            text:I18n.t("Favoritos da busca");color:editor.theme.secondary
            font.pixelSize:14;weight:580
        }
        Grid {
            visible:!editor.radial
            columns:editor.spaces?8:editor.gridMode?4:2;spacing:editor.spaces?6:8;x:13
            y:editor.spaces?340:226-height/2
            Repeater {
                model:editor.prefs.menu
                Controls.AbstractButton {
                    id:favorite
                    required property int index
                    required property var modelData
                    readonly property bool active:index===editor.selected
                    width:editor.spaces?(406/editor.prefs.count)-6:editor.gridMode?94:196
                    height:editor.spaces?46:editor.gridMode?118:66
                    padding:0;hoverEnabled:true
                    Controls.ToolTip.text:modelData.name
                    Controls.ToolTip.visible:editor.spaces && hovered
                    Controls.ToolTip.delay:500
                    Accessible.name:modelData.name
                    onClicked:editor.selected=index
                    onDoubleClicked:{editor.selected=index;editor.choosing=true}
                    background:Rectangle {
                        radius:editor.spaces?14:editor.gridMode?20:16
                        border.width:favorite.visualFocus?2:0;border.color:"white"
                        color:favorite.active?editor.theme.accent:favorite.hovered?Qt.lighter(editor.theme.chip,1.18):editor.theme.chip
                    }
                    contentItem:Item {
                        Item {
                            x:editor.gridMode||!editor.prefs.labels?(parent.width-width)/2:14
                            y:editor.spaces?(parent.height-height)/2:editor.gridMode?(editor.prefs.labels?25:39):14
                            width:editor.spaces?26:38;height:width
                            Image {
                                id:symbolImage;anchors.fill:parent;asynchronous:true
                                source:editor.prefs.colorful?editor.theme.model.iconUrl(favorite.modelData.entry?.icon||""):""
                                sourceSize.width:74;fillMode:Image.PreserveAspectFit
                            }
                            Symbol {
                                anchors.centerIn:parent;visible:symbolImage.status!==Image.Ready
                                text:favorite.modelData.symbol;font.pixelSize:editor.spaces?22:31
                                color:favorite.active?editor.theme.accentText:editor.theme.accent
                            }
                        }
                        Label {
                            visible:!editor.spaces && editor.prefs.labels
                            x:editor.gridMode?6:62;y:editor.gridMode?72:0
                            width:parent.width-x-7;height:editor.gridMode?28:parent.height
                            font.pixelSize:editor.gridMode?13:15;weight:600
                            color:favorite.active?editor.theme.accentText:editor.theme.ink
                            horizontalAlignment:editor.gridMode?Text.AlignHCenter:Text.AlignLeft
                            text:favorite.modelData.name
                        }
                    }
                }
            }
        }
        Rectangle {
            x:13; y:401; width:400; height:62; radius:19; color:editor.theme.chip
            Symbol { x:16; text:editor.choice.symbol || "apps"; anchors.verticalCenter: parent.verticalCenter; font.pixelSize:25 }
            Label { x:53; text:editor.choice.name; width:192; anchors.verticalCenter:parent.verticalCenter; font.pixelSize:16 }
            Button { width:125; x:264; text:I18n.t("Trocar"); glyph:"edit"; selected:true; anchors.verticalCenter: parent.verticalCenter; onClicked:editor.choosing=true }
        }
    }
    Rectangle {
        x:437; width:509; height:parent.height; radius:24
        color:editor.theme.sidebarColor ? (editor.theme.editorCard || editor.theme.cardColor) : editor.theme.colors?.surface || "#101014"
        LauncherTabs {
            x:23; y:12; width:463
            theme:editor.theme
            prefs:editor.prefs
            label:I18n.t("Lançador")
            favorites:editor.choosing
            onRequested: editFavorites => editor.choosing = editFavorites
        }
    }
    Item {
        x:437; width:509; height:parent.height
        visible: !editor.choosing
        Column {
            x:23; y:62; spacing:5
            Row {
                spacing:5
                Repeater {
                    model:[["radial","Radial",77],["list",I18n.t("Lista"),68],["grid",I18n.t("Grade"),69],
                           ["spaces",I18n.t("Visão geral"),110]]
                    Button {
                        required property var modelData
                        objectName:"menu-mode-"+modelData[0]
                        selected:editor.prefs.launcherMode===modelData[0]
                        width:modelData[2];height:40;text:modelData[1]
                        onClicked:editor.set("launcherMode",modelData[0])
                    }
                }
                Button {width:119;height:40;text:editor.familyName || I18n.t("Sistemas");selected:!!editor.familyName;onClicked:editor.theme.chooseSystemParts()}
            }
            Row {
                spacing: 8
                Label { text:editor.radial?I18n.t("Direções"):I18n.t("Favoritos"); width:163; anchors.verticalCenter:parent.verticalCenter; font.pixelSize:18; weight:600 }
                Repeater {
                    model: [4,6,8]
                    Button {
                        required property int modelData
                        width:92; selected:editor.prefs.count===modelData; text:String(modelData)
                        title:text+(editor.radial?I18n.t(" direções"):I18n.t(" favoritos"))
                        onClicked: {
                            editor.selected=Math.min(editor.selected,modelData-1)
                            editor.set("count",modelData)
                        }
                    }
                }
            }
            Range { field:"size"; label:I18n.t("Tamanho"); unit:"%"; from:75; to:130; step:5 }
            Range { visible:editor.radial;field:"angle"; label:I18n.t("Rotação"); unit:"°"; from:-180; to:180; step:15 }
            Label {
                visible:editor.prefs.launcherMode==="spaces" && !editor.theme.model.tools.previewMode
                width:463;height:38;color:editor.theme.secondary;font.pixelSize:14
                text:I18n.t("Use as setas e Enter ou clique num espaço para abri-lo.")
            }
            Button {
                objectName:"menu-remember"
                visible:editor.prefs.launcherMode==="spaces" && editor.theme.model.tools.previewMode
                width:463;height:38;selected:editor.prefs.rememberPreviews
                text:I18n.t("Manter miniaturas por 30 s ao trocar de espaço")
                glyph:selected?"check":"history"
                Accessible.checkable:true;Accessible.checked:selected
                onClicked:editor.set("rememberPreviews",!selected)
            }
            Grid {
                columns:2; spacing:7
                Repeater {
                    model:[["labels",I18n.t("Nomes"),"text_fields"],["colorful",I18n.t("Ícones dos apps"),"apps"],
                        ["showHints",I18n.t("Dicas de uso"),"lightbulb"],["reduceMotion",I18n.t("Reduzir movimento"),"speed"]]
                    Button {
                        required property var modelData
                        selected:!!editor.prefs[modelData[0]]
                        glyph:selected ? "check" : modelData[2]
                        text:modelData[1]
                        tiled:true; width:228; height:38
                        Accessible.checkable:true; Accessible.checked:selected
                        onClicked:editor.set(modelData[0],!selected)
                    }
                }
            }
            Rectangle { width:463; height:1; color:Qt.alpha(editor.theme.ink,.14) }
            Label { text:editor.prefs.launcherMode==="spaces"?I18n.t("Visão geral e Alt+Tab"):I18n.t("Alternador de janelas"); font.pixelSize:17; weight:600 }
            Row {
                spacing:7
                readonly property bool canPreview: editor.theme.model.tools.previewCapable
                readonly property int optionWidth: canPreview ? 149 : 228
                Button {
                    visible:parent.canPreview; width:parent.optionWidth; text:I18n.t("Miniaturas"); glyph:"photo"
                    selected:editor.theme.model.tools.previewMode
                    onClicked:{ editor.prefs.showThumbnails=true; editor.set("titleOnly",false) }
                }
                Button {
                    width:parent.optionWidth; text:parent.canPreview ? I18n.t("Ícones") : I18n.t("Ícones e nomes"); glyph:"view_carousel"
                    selected: !editor.prefs.titleOnly && !editor.theme.model.tools.previewMode
                    onClicked:{ if(parent.canPreview)editor.prefs.showThumbnails=false; editor.set("titleOnly",false) }
                }
                Button { width:parent.optionWidth; text:I18n.t("Só nomes"); glyph:"text_fields"; selected: editor.prefs.titleOnly; onClicked:editor.set("titleOnly",true) }
            }
            Row {
                spacing:7
                Button { width:228; glyph:"keyboard"; text:I18n.t("Configurar atalhos"); onClicked:editor.theme.model.tools.action("keys",true) }
                Button {
                    width:228; glyph:"restore"; text:I18n.t("Restaurar menu")
                    onClicked:{
                        editor.prefs.slots=editor.prefs.initial.slice()
                        editor.prefs.count=8;editor.prefs.size=100;editor.prefs.angle=0
                        if (editor.spaces) editor.prefs.overviewGrid="5x2"
                        editor.prefs.labels=true;editor.prefs.showHints=true;editor.prefs.colorful=false
                        editor.prefs.save()
                    }
                }
            }
        }
        Label { x:23; width:463; y:445; text:I18n.message(editor.prefs.error) || I18n.t("O menu é salvo automaticamente."); color:editor.theme.faint; font.pixelSize:13 }
    }
    Item {
        x:437; width:509; height:parent.height
        visible: editor.choosing
        Row {
            x:23; y:62; spacing:7
            Button { width:228; text:I18n.t("Ações da shell"); selected:!editor.programs; onClicked:{ editor.programs=false; search.clear() } }
            Button { width:228; text:I18n.t("Aplicativos"); selected:editor.programs; onClicked:{ editor.programs=true; search.clear() } }
        }
        Rectangle {
            x:23; y:111; width:463; height:44; radius:22; color:editor.theme.chip
            Symbol { x:13; anchors.verticalCenter:parent.verticalCenter; text:"search" }
            Controls.TextField {
                id:search; x:37; width:parent.width-52; height:parent.height
                background:Item {}
                color:editor.theme.ink; placeholderText:I18n.t("Filtrar opções"); placeholderTextColor:editor.theme.faint
                font.family:editor.theme.family; font.pixelSize:15
                onAccepted: if(editor.candidates.length) {
                    editor.prefs.setSlot(editor.selected,editor.candidates[0].id)
                    clear();editor.choosing=false
                }
            }
        }
        ListView {
            x:23; y:165; width:463; height:parent.height-y-14
            clip:true; spacing:4; model:editor.candidates
            boundsBehavior:Flickable.StopAtBounds
            Controls.ScrollBar.vertical: Controls.ScrollBar { width:5 }
            delegate: Controls.AbstractButton {
                id: option
                required property var modelData
                readonly property bool chosen: editor.choice.id===modelData.id
                width:455; height:51
                Accessible.name:modelData.name
                hoverEnabled:true
                background:Rectangle {
                    radius:14
                    color:option.chosen ? editor.theme.base : (option.hovered || option.visualFocus ? editor.theme.chip : Qt.alpha(editor.theme.ink,.05))
                }
                contentItem:Item {
                    Symbol { x:14; text:option.modelData.symbol; visible:app.status!==Image.Ready; anchors.verticalCenter:parent.verticalCenter }
                    Image {
                        id:app;x:11; width:29; height:29; sourceSize: Qt.size(46,46)
                        anchors.verticalCenter:parent.verticalCenter
                        source: option.modelData.entry?.icon ? editor.theme.model.iconUrl(option.modelData.entry.icon):""
                        asynchronous:true
                    }
                    Label { x:53; width:355; anchors.verticalCenter:parent.verticalCenter; text:option.modelData.name }
                    Symbol { x:420; anchors.verticalCenter:parent.verticalCenter; text:option.chosen?"check":"add" }
                }
                onClicked:{
                    editor.prefs.setSlot(editor.selected,modelData.id)
                    search.clear()
                    editor.choosing=false
                }
            }
            Label { anchors.centerIn:parent; text:I18n.t("Nenhuma opção encontrada."); visible:!editor.candidates.length; color:editor.theme.faint }
        }
    }
}
