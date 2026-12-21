pragma ComponentBehavior: Bound
import QtQuick
import "Looks.js" as Looks
import QtQuick.Controls as Controls

Item {
    id:sheet
    required property var theme
    required property var prefs
    readonly property var host:theme.model
    property int section:0
    readonly property var dimensions:[["tile","1×1"],["compact","2×1"],["wide","3×1"],["large","2×2"],["banner","3×2"]]
    property string operation:""
    function sectionOf(id: string): int {
        return id.startsWith("system:") ? 3 : id.startsWith("web:") ? 2 : id.startsWith("end4:") ? 1 : 0
    }
    property int category: sectionOf(prefs.lookId)
    property string query:""
    property string origin:"all"
    readonly property int pageSize:18
    property int limit:pageSize
    readonly property var origins:[["all",I18n.t("Todos")],["pctrade","pctrade"],["blapples","Blapples"],["downloaded",I18n.t("Baixados")]]
    function normalize(value:string):string {
        return String(value||"").normalize("NFD").replace(/[\u0300-\u036f]/g,"").toLowerCase().trim()
    }
    function matchesOrigin(item:var):bool {
        const source=item&&item.source||({})
        if(origin==="pctrade") return source.repo==="pctrade/end4-pCpresets"
        if(origin==="blapples") return source.repo==="Blapples/wallpapers"
        if(origin==="downloaded") return source.downloaded===true||!!item.data
        return true
    }
    readonly property var webFiltered:{
        const terms=normalize(query).split(/\s+/).filter(Boolean)
        return (prefs.webLooks||[]).filter(item=>{
            if(!matchesOrigin(item)) return false
            if(!terms.length) return true
            const source=item.source||({})
            const haystack=normalize([item.name,source.name,source.author,source.id,source.repo,source.scheme,source.namedScheme].filter(Boolean).join(" "))
            return terms.every(term=>haystack.includes(term))
        })
    }
    readonly property var listing: category===2 ? webFiltered.slice(0,limit) :
        [prefs.ownLooks,prefs.localLooks,prefs.webLooks,prefs.systemLooks][category]
    readonly property int remaining: category===2 ? Math.max(0,webFiltered.length-listing.length) : 0
    onCategoryChanged: limit=pageSize
    readonly property var families: [["material","Material"],["breeze","KDE"],["fluent","Win 11"],["apple","Mac"],["yaru","Ubuntu"]]
    readonly property bool custom:prefs.customLooks.some(k=>k.id===prefs.lookId)
    readonly property bool anyWidget:prefs.anyWidget
    function set(k:string,v:var):void { prefs.setOption(k,v) }
    function begin(action:string):void {
        prefs.styleNotice=""
        operation=action
        if(action==="new" || action==="edit") {
            nameField.text=action==="new"?"":prefs.currentLook.name
            nameField.forceActiveFocus()
            nameField.selectAll()
        } else library.forceActiveFocus()
    }
    function commit():void {
        if (operation==="remove") prefs.removeLook()
        else if (!prefs.storeLook(nameField.text,operation==="edit")) return
        operation=""
        category=0
        library.forceActiveFocus()
        Qt.callLater(function(){ library.positionViewAtIndex(Math.max(0,library.currentIndex),ListView.Contain) })
    }
    component Label:Text {
        property int weight:530
        font.family:sheet.theme.family;font.pixelSize:15;font.weight:weight
        font.variableAxes:({"wght":weight})
        textFormat:Text.PlainText
        color:sheet.theme.ink;elide:Text.ElideRight;verticalAlignment:Text.AlignVCenter
        maximumLineCount:1
    }
    component Icon:Text {
        font.family:sheet.theme.symbolFamily;font.features:({"liga":1});font.pixelSize:22
        textFormat:Text.PlainText; color:sheet.theme.accent
        horizontalAlignment:Text.AlignHCenter;verticalAlignment:Text.AlignVCenter
        Accessible.ignored:true
    }
    component Pill:Controls.AbstractButton {
        id:b
        property string glyph:""
        property string hint:text
        property bool active:false
        property bool quiet:false
        property int rounding:sheet.theme.corner ?? height/2
        property color fill:sheet.theme.accent
        readonly property color fg:active?sheet.theme.accentText:sheet.theme.ink
        implicitWidth:Math.max(40,content.implicitWidth+25);implicitHeight:40
        hoverEnabled:true; Accessible.name:hint
        opacity:enabled?1:.46
        scale:down && sheet.prefs.motion ? .965:1
        Behavior on scale { NumberAnimation{duration:sheet.prefs.motion?105:0;easing.type:Easing.OutCubic} }
        background:Rectangle {
            color:b.active?b.fill:b.hovered?Qt.lighter(sheet.theme.chip,1.24):b.quiet?"transparent":sheet.theme.chip
            radius:b.rounding
            border.color:"white";border.width:b.visualFocus?2:0
            Behavior on color { ColorAnimation{duration:sheet.prefs.motion?128:0} }
        }
        contentItem:Item {
            Row {
                id:content;spacing:6;anchors.centerIn:parent
                Icon {visible:!!text;text:b.glyph;color:b.fg;font.pixelSize:20;anchors.verticalCenter:parent.verticalCenter}
                Label {visible:!!text;text:b.text;color:b.fg;font.pixelSize:14;weight:590;anchors.verticalCenter:parent.verticalCenter}
            }
        }
        Controls.ToolTip.visible:hovered && !text;Controls.ToolTip.text:hint;Controls.ToolTip.delay:550
    }
    component Chip:Controls.AbstractButton {
        id:chip
        property bool active:false
        implicitHeight:28
        hoverEnabled:true
        background:Rectangle {color:chip.active?sheet.theme.accent:chip.hovered?Qt.lighter(sheet.theme.chip,1.22):sheet.theme.chip;radius:14}
        contentItem:Label {
            text:chip.text;width:chip.width
            color:chip.active?sheet.theme.accentText:sheet.theme.ink
            font.pixelSize:12;weight:620;horizontalAlignment:Text.AlignHCenter;verticalAlignment:Text.AlignVCenter
        }
        Accessible.name:chip.text;Accessible.checkable:true;Accessible.checked:chip.active
    }
    Component {
        id:moreResults
        Item {
            width:library.width-4;height:44
            Pill {
                anchors.fill:parent;rounding:15
                text:I18n.t("Mostrar mais")+" ("+sheet.remaining+")"
                onClicked:sheet.limit=Math.min(sheet.webFiltered.length,sheet.limit+sheet.pageSize)
            }
        }
    }
    component Segment:Item {
        id:line
        required property string label
        required property string field
        required property var options
        width:560;height:52
        Label {text:line.label;width:144;height:parent.height;font.pixelSize:16;weight:580}
        Rectangle {
            anchors.right:parent.right;anchors.verticalCenter:parent.verticalCenter
            height:48;width:line.options.length>=6?468:414;radius:sheet.theme.radius ?? 24;color:Qt.alpha(sheet.theme.ink,.07)
            Row {
                anchors.centerIn:parent;spacing:2
                Repeater {
                    model:line.visible ? line.options : []
                    Pill {
                        required property var modelData
                        width:((line.options.length>=6?460:406)-2*(line.options.length-1))/line.options.length
                        objectName:"look-"+line.field+"-"+modelData[0]
                        text:modelData[1]
                        hint:line.label+", "+text
                        quiet:true
                        active:sheet.prefs[line.field]===modelData[0]
                        Accessible.checked:active;Accessible.checkable:true
                        onClicked:sheet.set(line.field,modelData[0])
                    }
                }
            }
        }
    }
    component Pair:Row {
        id:pair
        required property var entries
        spacing:8
        Repeater {
            model:pair.visible ? pair.entries : []
            Pill {
                required property var modelData
                text:modelData[1]
                width:(560-(pair.entries.length-1)*8)/pair.entries.length;height:46;rounding:15
                active:!!sheet.prefs[modelData[0]]
                glyph:active?"check":modelData[2]
                Accessible.checked:active;Accessible.checkable:true
                onClicked:sheet.set(modelData[0],!active)
            }
        }
    }
    component Range: Item {
        id:line
        required property string field
        required property string label
        required property int low
        required property int high
        property string unit:"%"
        width:560;height:51
        Label {width:142;height:parent.height;text:line.label;font.pixelSize:16;weight:580}
        Controls.Slider {
            id:slider
            x:143;width:345;height:parent.height;from:line.low;to:line.high;value:sheet.prefs[line.field]
            snapMode:Controls.Slider.SnapAlways;stepSize:1
            Accessible.name:line.label
            onMoved:{sheet.prefs[line.field]=Math.round(value);sheet.host.saveSoon()}
            onPressedChanged:if(!pressed)sheet.prefs.save()
            background:Rectangle {
                x:slider.leftPadding;anchors.verticalCenter:parent.verticalCenter
                width:slider.availableWidth;height:14;radius:7;color:sheet.theme.chip
                Rectangle {width:parent.width*slider.visualPosition;height:parent.height;radius:7;color:sheet.theme.accent}
            }
            handle:Rectangle {
                x:slider.leftPadding+(slider.availableWidth-width)*slider.visualPosition
                anchors.verticalCenter:parent.verticalCenter
                width:11;height:32;radius:6;color:sheet.theme.accent
                border.color:slider.visualFocus?"white":"#12121a";border.width:2
            }
        }
        Label {text:sheet.prefs[line.field]+line.unit;anchors.right:parent.right;height:parent.height;color:sheet.theme.accent}
    }

    Rectangle {
        width:333;height:parent.height;radius:sheet.theme.radius ?? 24;color:sheet.theme.sidebarColor || Qt.darker(sheet.theme.base,2.65)
        Label {x:18;y:14;text:I18n.t("Estilos");weight:670;font.pixelSize:23}
        Pill {
            x:135;y:11;width:38;height:39;glyph:"refresh";hint:I18n.t("Atualizar catálogo local");quiet:true
            onClicked:sheet.prefs.refreshLooks()
        }
        Pill {
            x:181;y:11;width:137;height:39;text:I18n.t("Desfazer");glyph:"undo"
            enabled:!!sheet.prefs.previousLook || sheet.prefs.preparing
            onClicked:{ sheet.operation="";const prev=sheet.prefs.previousLook; if (sheet.prefs.preparing) sheet.prefs.cancelLook(); else if (prev) {sheet.prefs.undoLook();sheet.category=sheet.sectionOf(prev.id)} }
        }
        Row {
            x:12;y:59;spacing:4
            Repeater {
                model:[I18n.t("Meus"),"end4-pC","Web",I18n.t("Sistemas")]
                Pill {
                    required property int index
                    required property string modelData
                    text:modelData
                    width:[64,82,55,94][index];height:36;active:sheet.category===index
                    onClicked:{ sheet.category=index;sheet.limit=sheet.pageSize;if(index===3) sheet.section=5;sheet.operation="";sheet.prefs.styleNotice=""; library.positionViewAtBeginning() }
                }
            }
        }
        Rectangle {
            id:webSearchBox
            visible:sheet.category===2
            x:12;y:100;width:309;height:32;radius:12;color:sheet.theme.chip
            border.width:webSearch.activeFocus?2:0;border.color:sheet.theme.accent
            TextInput {
                id:webSearch
                x:12;anchors.verticalCenter:parent.verticalCenter;width:parent.width-24
                color:sheet.theme.ink;selectionColor:sheet.theme.accent;selectedTextColor:sheet.theme.accentText
                font.family:sheet.theme.family;font.pixelSize:14;clip:true;maximumLength:64
                text:sheet.query
                onTextChanged:{ if(sheet.query!==text){sheet.query=text;sheet.limit=sheet.pageSize} }
                Keys.onEscapePressed:e=>{ text=""; e.accepted=true }
            }
            Label {
                x:13;width:parent.width-24;height:parent.height;visible:!webSearch.text&&!webSearch.activeFocus
                text:I18n.t("Buscar");color:sheet.theme.faint;font.pixelSize:14
            }
        }
        Row {
            visible:sheet.category===2
            x:12;y:136;spacing:4
            Repeater {
                model:sheet.category===2?sheet.origins:[]
                Chip {
                    required property var modelData
                    text:modelData[1]
                    width:(309-3*4)/4
                    active:sheet.origin===modelData[0]
                    onClicked:{sheet.origin=modelData[0];sheet.limit=sheet.pageSize}
                }
            }
        }
        Label {
            x:27;y:sheet.category===2?195:131;width:277;maximumLineCount:4;wrapMode:Text.WordWrap
            visible:!sheet.listing.length
            text:sheet.category===1?I18n.t("Nenhum preset no cache do end4-pC. Confira os temas da aba Web."):
                sheet.category===2 && sheet.webFiltered.length===0 && (sheet.prefs.webLooks||[]).length ? I18n.t("Nenhum resultado"):
                I18n.t("Lendo os estilos…")
        }
        ListView {
            id:library
            x:12;y:sheet.category===2?168:104;width:309
            height:(sheet.operation ? 334 : modeRow.y-8) - y
            spacing:6;clip:true;boundsBehavior:Flickable.StopAtBounds
            model:sheet.listing
            currentIndex:sheet.listing.findIndex(p=>p.id===sheet.prefs.lookId)
            highlightMoveDuration:0
            footer:sheet.category===2 && sheet.remaining>0 ? moreResults : null
            Controls.ScrollBar.vertical:Controls.ScrollBar{policy:library.contentHeight>library.height?Controls.ScrollBar.AsNeeded:Controls.ScrollBar.AlwaysOff}
            delegate:Controls.AbstractButton {
                id:item
                required property var modelData
                required property int index
                readonly property bool active:sheet.prefs.lookId===modelData.id
                readonly property color fg:active?sheet.theme.accentText:sheet.theme.ink
                readonly property bool hasPreview:!!modelData.source?.preview
                readonly property bool needsData:!!modelData.source && (!modelData.data || (!!modelData.system && !modelData.backdrop.wallpaper && sheet.prefs.includeBackdrop))
                readonly property int indent:hasPreview?110:64
                width:library.width-4;height:sheet.category===3?55:75;hoverEnabled:true
                enabled:sheet.prefs.downloading!==modelData.id
                readonly property string displayName:Looks.lookName(modelData,I18n)
                readonly property string description:Looks.lookNote(modelData,I18n)
                Accessible.name:displayName+", "+description;Accessible.selected:active
                background:Rectangle {
                    color:item.active?sheet.theme.accent:Qt.alpha(sheet.theme.ink,item.hovered ? .15 : .069)
                    radius:sheet.theme.corner ?? 19;border.color:sheet.theme.ink;border.width:item.visualFocus?2:0
                }
                contentItem:Item {
                    Rectangle {
                        visible:!item.hasPreview; width:43;height:43;radius:item.index===0?21:13
                        x:10;anchors.verticalCenter:parent.verticalCenter
                        color:Qt.alpha(item.fg,.14)
                        Icon{anchors.fill:parent;text:item.modelData.icon;color:item.fg}
                    }
                    RoundedArt {
                        x:8;y:sheet.category===3?5:9;width:93;height:sheet.category===3?45:57;radius:12;sampleWidth:250
                        visible:item.hasPreview;source:item.hasPreview?sheet.host.fileUrl(item.modelData.source.preview):""
                    }
                    Icon {x:271;y:13;visible:item.needsData;text:sheet.prefs.downloading===item.modelData.id?"schedule":"download";color:item.fg}
                    Label {x:item.indent;y:sheet.category===3?6:15;width:270-item.indent;text:item.displayName;color:item.fg;font.pixelSize:17;weight:650}
                    Label {x:item.indent;y:sheet.category===3?29:40;width:294-item.indent;text:item.description;color:Qt.alpha(item.fg,.85);font.pixelSize:13}
                    Icon {x:274;y:10;visible:item.active;text:"check";color:item.fg;font.pixelSize:19}
                }
                onClicked:{sheet.operation="";sheet.prefs.useLook(modelData.id)}
            }
        }
        Column {
            id: modeRow
            visible:!sheet.operation
            x:15;y:450-height;spacing:7
            Row {
                spacing:5
                Repeater {
                    model:[I18n.t("Completo"),I18n.t("Só layout")]
                    Chip {
                        required property int index
                        required property string modelData
                        objectName:index===0?"look-full":"look-layout"
                        width:149;height:32
                        text:modelData
                        active:sheet.prefs.includeBackdrop===(index===0)
                        Accessible.role:Accessible.RadioButton
                        onClicked:sheet.set("includeBackdrop",index===0)
                    }
                }
            }
            Label {
                width:303;height:Math.max(18,implicitHeight)
                wrapMode:Text.Wrap;maximumLineCount:2;font.pixelSize:13
                color:sheet.theme.faint;horizontalAlignment:Text.AlignHCenter
                text:I18n.message(sheet.prefs.error || sheet.prefs.styleNotice) ||
                     (sheet.prefs.includeBackdrop?I18n.t("Inclui fundo, paleta, avatar e retrato."):
                        I18n.t("Mantém seu fundo, sua paleta e suas fotos."))
            }
            Row {
                spacing:6
                Pill {enabled:!sheet.prefs.preparing;width:sheet.custom?201:303;height:47;glyph:"add";text:I18n.t("Salvar como novo");active:true;onClicked:sheet.begin("new")}
                Pill {visible:sheet.custom;width:45;height:47;glyph:"save";hint:I18n.t("Atualizar este estilo");onClicked:sheet.begin("edit")}
                Pill {visible:sheet.custom;width:45;height:47;glyph:"delete";hint:I18n.t("Excluir este estilo");onClicked:sheet.begin("remove")}
            }
        }
        Column {
            visible:!!sheet.operation
            x:16;y:341;spacing:6
            Label {
                text:I18n.message(sheet.prefs.styleNotice) || (sheet.operation==="remove"?I18n.t("Excluir estilo salvo?"):I18n.t("Nome do estilo"))
                color:sheet.prefs.styleNotice?sheet.theme.tertiary:sheet.theme.ink;font.pixelSize:14;width:300
            }
            Rectangle {
                width:300;height:42;radius:14;color:sheet.theme.chip
                border.width:nameField.activeFocus?2:0;border.color:sheet.theme.accent
                TextInput {
                    id:nameField
                    visible:sheet.operation!=="remove"
                    x:12;anchors.verticalCenter:parent.verticalCenter;width:parent.width-24
                    color:sheet.theme.ink;selectionColor:sheet.theme.accent;selectedTextColor:sheet.theme.accentText
                    font.family:sheet.theme.family;font.pixelSize:16;clip:true;maximumLength:32
                    onAccepted:sheet.commit()
                    Keys.onEscapePressed:e=>{ sheet.operation="";library.forceActiveFocus(); e.accepted=true }
                }
                Label {x:13;width:274;height:parent.height;visible:sheet.operation==="remove";text:sheet.prefs.currentLook?.name||""}
            }
            Row {
                spacing:6
                Pill {width:145;text:I18n.t("Cancelar");onClicked:{sheet.operation="";sheet.prefs.styleNotice=""}}
                Pill {width:149;text:sheet.operation==="remove"?I18n.t("Excluir"):I18n.t("Salvar");active:true;onClicked:sheet.commit()}
            }
        }
    }

    Rectangle {
        x:345;width:601;height:parent.height;radius:sheet.theme.radius ?? 24;color:sheet.theme.sidebarColor ? (sheet.theme.editorCard || sheet.theme.cardColor) : "#101014"
        Row {
            x:15;y:14;spacing:6
            Repeater {
                model:[[I18n.t("Estrutura"),"view_compact"],[I18n.t("Painéis"),"space_dashboard"],["Desktop","desktop_windows"],[I18n.t("Detalhes"),"tune"],["Widgets","widgets"],[I18n.t("Sistemas"),"desktop_windows"]]
                Pill {
                    required property var modelData
                    required property int index
                    text:modelData[0];width:90;height:43;active:sheet.section===index
                    onClicked:sheet.section=index
                }
            }
        }
        Column {
            visible:sheet.section===0;x:20;y:78;spacing:11
            Segment {label:I18n.t("Barra");field:"barEdge";options:[["top",I18n.t("Topo")],["left",I18n.t("Esquerda")],["bottom",I18n.t("Base")],["right",I18n.t("Direita")]]}
            Segment {label:I18n.t("Formato");field:"barStyle";options:[["islands",I18n.t("Grupos")],["floating",I18n.t("Solta")],["flush",I18n.t("Inteira")],["clear",I18n.t("Livre")],["inset",I18n.t("Recorte")],["concave",I18n.t("Côncavas")]]}
            Segment {label:I18n.t("Lançador");field:"launcherMode";options:[["radial","Radial"],["list",I18n.t("Lista")],["grid",I18n.t("Grade")],["spaces",I18n.t("Visão geral")]]}
            Segment {label:"Dock";field:"dockMode";options:[["off",I18n.t("Oculto")],["hover",I18n.t("Automático")],["fixed",I18n.t("Fixo")]]}
            Segment {label:I18n.t("Espaços");field:"spaceStyle";options:[["dots",I18n.t("Pontos")],["icons",I18n.t("Ícones")],["names",I18n.t("Nomes")]]}
        }
        Column {
            visible:sheet.section===1;x:20;y:78;spacing:11
            Segment {label:"Dashboard";field:"panelPlace";options:[["edge",I18n.t("Na borda")],["top",I18n.t("Topo")],["center",I18n.t("Centro")],["bottom",I18n.t("Base")]]}
            Segment {label:I18n.t("Controles");field:"controlPlace";options:[["auto","Auto"],["left",I18n.t("Esquerda")],["center",I18n.t("Centro")],["right",I18n.t("Direita")]]}
            Segment {label:I18n.t("Superfícies");field:"panelTone";options:[["dark",I18n.t("Escuras")],["tinted",I18n.t("Tonais")],["glass",I18n.t("Vidro")]]}
            Segment {label:I18n.t("Cantos");field:"panelCurve";options:[["square",I18n.t("Retos")],["soft",I18n.t("Suaves")],["round",I18n.t("Redondos")]]}
            Range {label:I18n.t("Opacidade");field:"panelAlpha";low:65;high:100}
        }
        Column {
            visible:sheet.section===2;x:20;y:78;spacing:11
            Segment {label:I18n.t("Relógio");field:"clockFace";options:[["stack",I18n.t("Duplo")],["wide","Digital"],["analog",I18n.option("clockFace","Disco")],["flower",I18n.t("Flor")],["slim",I18n.t("Fino")],["daily",I18n.t("Dia")]]}
            Segment {label:I18n.t("Posição inicial");field:"widgetLayout";options:[["sides",I18n.t("Laterais")],["column",I18n.t("Canto")],["center",I18n.t("Centro")],["canvas",I18n.t("Livre")]]}
            Pair {entries:[["widgetClock",I18n.t("Relógio"),"schedule"],["widgetCalendar",I18n.t("Calendário"),"calendar_month"],["widgetIdentity",I18n.t("Perfil"),"person"]]}
            Pair {entries:[["widgetPlayer",I18n.t("Música"),"music_note"],["widgetWeather",I18n.t("Clima"),"partly_cloudy_day"],["widgetsVisible","Widgets","widgets"]]}
            Range {label:I18n.t("Escala geral");field:"widgetScale";low:65;high:135}
        }
        Column {
            visible:sheet.section===3;x:20;y:78;spacing:12
            Segment {label:I18n.t("Fonte");field:"fontMode";options:[["flex","Google Sans"],["system",I18n.t("Sistema")],["mono","Mono"]]}
            Pair {entries:[["barBorder",I18n.t("Contorno da barra"),"square"],["reserveSpace",I18n.t("Reservar espaço"),"fit_screen"]]}
            Pair {entries:[["showDay",I18n.t("Data na barra"),"calendar_month"],["use24Hour",I18n.t("24 horas"),"schedule"],["colorful",I18n.t("Ícones de apps"),"palette"]]}
            Pair {entries:[["dockRunning",I18n.t("Janelas no dock"),"filter_none"],["reduceMotion",I18n.t("Menos movimento"),"speed"]]}
            Range {label:I18n.t("Ícones do dock");field:"dockSize";low:34;high:68;unit:" px"}
        }
        Flickable {
            visible:sheet.section===4;x:20;y:68;width:573;height:319
            contentHeight:choices.height+6;clip:true;boundsBehavior:Flickable.StopAtBounds
            Controls.ScrollBar.vertical:Controls.ScrollBar{policy:Controls.ScrollBar.AsNeeded}
            Column {
                id:choices;spacing:8
                Pair {entries:[["widgetNotes",I18n.t("Notas"),"notes"],["widgetTasks",I18n.t("Tarefas"),"task_alt"],["widgetWorld",I18n.t("Fusos"),"public"]]}
                Pair {entries:[["includeZones",I18n.t("Usar fusos do preset end4"),"public"],["widgetGlass",I18n.t("Vidro nos widgets"),"blur_on"]]}
                Pair {entries:[["widgetConvert",I18n.t("Conversor"),"image"],["widgetImage",I18n.t("Foto"),"photo_camera"],["widgetStats",I18n.t("Sistema"),"query_stats"]]}
                Pair {entries:[["widgetTimers","Timers","timer"],["visualizer",I18n.t("Áudio"),"graphic_eq"],["showFrame",I18n.t("Moldura"),"border_outer"]]}
                Segment {label:I18n.t("Calendário");field:"calendarBox";options:[["tile",I18n.t("Dia")],["week",I18n.t("Semana")],["month",I18n.t("Mês")],["large",I18n.t("Completo")]]}
                Segment {label:I18n.t("Música");field:"playerBox";options:sheet.dimensions}
                Segment {label:I18n.t("Clima");field:"weatherBox";options:sheet.dimensions}
                Segment {label:I18n.t("Perfil");field:"identityBox";options:[["compact",I18n.t("Compacto")],["large",I18n.t("Retrato")],["banner",I18n.t("Amplo")]]}
                Segment {label:I18n.t("Capa do perfil");field:"bannerArt";options:[["avatar","Avatar"],["wallpaper",I18n.t("Papel de parede")]]}
                Segment {label:I18n.t("Formato da foto");field:"artShape";options:[["arch",I18n.t("Arco")],["clover",I18n.t("Trevo")],["bun",I18n.t("Duplo")],["round",I18n.option("artShape","Disco")],["square",I18n.t("Reto")]]}
                Segment {label:I18n.t("Cores");field:"widgetTone";options:[["tonal",I18n.t("Tonais")],["varied",I18n.t("Variadas")],["subtle",I18n.t("Suaves")]]}
                Pair {entries:[["statsVertical",I18n.t("Sistema vertical"),"query_stats"],["timersVertical",I18n.t("Timers verticais"),"timer"]]}
                Segment {label:I18n.t("Moldura");field:"frameTone";options:[["surface",I18n.t("Fundo")],["black",I18n.t("Preto")],["accent",I18n.t("Destaque")],["paper",I18n.t("Papel")]]}
                Range {label:I18n.t("Espessura");field:"frameSize";low:1;high:24;unit:" px"}
                Range {label:I18n.t("Pétalas da flor");field:"clockSides";low:5;high:18;unit:""}
                Range {label:I18n.t("Opacidade");field:"widgetAlpha";low:35;high:100}
            }
        }
        Flickable {
            x:20; y:68; width:575; height:321
            visible:sheet.section===5
            clip:true;contentWidth:width;contentHeight:systemRows.height
            boundsBehavior:Flickable.StopAtBounds
            Controls.ScrollBar.vertical: Controls.ScrollBar {}
            Column {
                id:systemRows
                spacing:4
                Segment {label:I18n.t("Modo");field:"settingsTone";options:[["auto",I18n.t("Automático")],["light",I18n.t("Claro")],["dark",I18n.t("Escuro")]]}
                DesktopAppPicker {
                    width:550; prefs:sheet.prefs; ink:sheet.theme.ink; surface:sheet.theme.chip
                    accent:sheet.theme.accent; accentText:sheet.theme.accentText
                }
                Segment {label:I18n.t("Barra");field:"barTheme";options:sheet.families}
                Segment {label:I18n.t("Controles");field:"controlsTheme";options:sheet.families}
                Segment {label:I18n.t("Lançador");field:"launcherMode";options:[["kickoff","KDE"],["start",I18n.t("Iniciar")],["launchpad","Launchpad"],["overview","GNOME"]]}
                Segment {label:"Dock";field:"dockStyle";options:[["cards","Material"],["glass",I18n.t("Vidro")],["rail",I18n.t("Trilho")]]}
                Segment {label:I18n.t("Comprimento");field:"dockLayout";options:[["compact",I18n.t("Compacto")],["bar",I18n.t("Barra inteira")]]}
                Segment {label:I18n.t("Posição");field:"dockEdge";options:[["auto","Auto"],["left",I18n.t("Esq.")],["right",I18n.t("Dir.")],["top",I18n.t("Topo")],["bottom",I18n.t("Base")]]}
                Segment {label:I18n.t("No desktop");field:"desktopIcon";options:[["off",I18n.t("Limpo")],["home",I18n.t("Início")],["trash",I18n.t("Lixeira")]]}
                Segment {label:I18n.t("Exibir dock");field:"dockMode";options:[["off",I18n.t("Oculto")],["hover",I18n.t("Automático")],["fixed",I18n.t("Fixo")]]}
                Pair {entries:[["dynamicColors",I18n.t("Cores dinâmicas do wallpaper"),"palette"],["useFavorites",I18n.t("Usar meus favoritos nas barras"),"favorite"]]}
                Segment {label:I18n.t("Ajustes");field:"settingsTheme";options:[["auto","Auto"],["material","Material"],["breeze","KDE"],["fluent","Win"],["apple","Mac"],["yaru","GNOME"]]}
                Segment {label:I18n.t("Calendário");field:"calendarTheme";options:[["auto","Auto"],["material",I18n.t("Painel")],["breeze","KDE"],["fluent","Win"],["apple","Mac"],["yaru","GNOME"]]}
                Repeater {
                    model:[["dashboardTheme","Dashboard"],["wallpaperTheme",I18n.t("Fundos")],["lockTheme",I18n.t("Bloqueio")],
                           ["notificationsTheme",I18n.t("Notificações")],["switcherTheme","Alt+Tab"]]
                    Segment {
                        required property var modelData
                        label:modelData[1];field:modelData[0]
                        options:[["auto","Auto"],["material","Material"],["breeze","KDE"],["fluent","Win"],["apple","Mac"],["yaru","GNOME"]]
                    }
                }
                Segment {label:I18n.t("Outros menus");field:"launcherMode";options:[["radial","Radial"],["list",I18n.t("Lista")],["grid",I18n.t("Grade")],["spaces",I18n.t("Visão geral")]]}
            }
        }
        Rectangle {x:21;y:397;width:559;height:1;color:Qt.alpha(sheet.theme.ink,.13)}
        Row {
            x:20;y:413;spacing:9
            Pill {
                width:273;height:46
                text:[I18n.t("Organizar módulos"),I18n.t("Testar Dashboard"),I18n.t("Mover widgets"),I18n.t("Personalizar o menu"),I18n.t("Mover widgets"),I18n.t("Testar lançador")][sheet.section]
                glyph:["drag_indicator","space_dashboard","open_with","edit","open_with","apps"][sheet.section]
                enabled:![2,4].includes(sheet.section) || sheet.anyWidget
                onClicked:{
                    if (sheet.section===5) {sheet.host.tools.action("menu",true); return}
                    if (sheet.section===0 || sheet.section===3) sheet.theme.selectPage(sheet.section===0?"bar":"menu")
                    else {
                        if (sheet.section===1) sheet.host.expanded=false
                        sheet.host.tools.action(sheet.section===1?"dashboard":"layout",true)
                    }
                }
            }
            Pill {
                width:278;height:46;active:true
                glyph:sheet.section===0?"play_arrow":"visibility"
                text:sheet.section===0?I18n.t("Testar lançador"):I18n.t("Ver desktop")
                onClicked:{
                    if (sheet.section===0) sheet.host.tools.action("menu",true)
                    else sheet.host.expanded=false
                }
            }
        }
    }
}
