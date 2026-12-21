pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Controls as Controls
import "Looks.js" as Looks

Item {
    id: search
    required property var tools
    readonly property var prefs:tools.prefs
    DesktopSurface {id: skin;theme:search.tools.theme}
    readonly property var theme:skin.ui
    readonly property color surface: Qt.alpha(search.theme.panelColor, 1)
    readonly property color boxSurface: skin.kde || skin.ubuntu ? Qt.alpha(search.theme.cardColor, 1) : search.surface
    readonly property color textColor: Looks.fitAccent(skin.ink, search.boxSurface, 7)
    readonly property color placeholderColor: Looks.fitAccent(skin.muted, search.boxSurface, 5.5)
    readonly property color headingColor: Looks.fitAccent(skin.muted, search.surface, 5.5)
    readonly property bool mac:skin.mac
    readonly property bool compact:skin.kde || mac
    readonly property int barHeight:skin.kde?52:skin.ubuntu?54:72
    readonly property int rowHeight:skin.kde?44:skin.mac?48:56
    readonly property int topPad:prefs.panelInset("top")+12
    readonly property int bottomPad:prefs.panelInset("bottom")+12
    readonly property int leftPad:prefs.panelInset("left")+12
    readonly property int rightPad:prefs.panelInset("right")+12
    readonly property real roomWidth:Math.max(1,width-leftPad-rightPad)
    readonly property real roomHeight:Math.max(1,height-topPad-bottomPad)
    property string query:""
    property int selected:0
    property bool ready:false
    function folded(value:string):string {return value.normalize("NFD").replace(/[\u0300-\u036f]/g,"").toLowerCase()}
    readonly property var results:{
        if(!visible) return []
        const key=folded(query).trim()
        if(!key) return mac ? [] : prefs.menu.filter(p=>p.id!=="blank" && !p.missing)
        return tools.finder.search(query)
    }
    function openApps():void {query="";selected=0}
    onResultsChanged:if (query && (selected<0 || selected>=results.length)) selected=results.length?0:-1
    onQueryChanged:selected=results.length?0:-1
    Component.onCompleted: if (visible) Qt.callLater(function(){search.ready=search.visible})
    onVisibleChanged:{
        if (visible) {
            openApps()
            Qt.callLater(function(){search.ready=search.visible})
        } else ready=false
    }
    function launch(index:int):void {if(results[index]) tools.finder.activate(results[index],true)}
    function press(event:var):void {
        const k=event.key
        if(k===Qt.Key_Escape) {if(query) query="";else tools.dismiss();return}
        if(k===Qt.Key_Backspace) {if(query) query=query.slice(0,-1);else tools.dismiss();return}
        if(k===Qt.Key_Enter || k===Qt.Key_Return) {if(!event.isAutoRepeat) launch(selected);return}
        if ([Qt.Key_Up,Qt.Key_Down,Qt.Key_Tab,Qt.Key_Backtab,Qt.Key_Home,Qt.Key_End].includes(k)) {
            if(!results.length)return
            const dir=k===Qt.Key_Up || k===Qt.Key_Backtab || event.modifiers&Qt.ShiftModifier ? -1:1
            selected=k===Qt.Key_Home ? 0 : k===Qt.Key_End ? results.length-1 : (selected+dir+results.length)%results.length
            return
        }
        if (event.text && query.length<65 && !(event.modifiers & (Qt.AltModifier|Qt.MetaModifier|Qt.ControlModifier)) &&
            !/[\x00-\x1f\x7f]/.test(event.text)) query+=event.text
    }
    Rectangle {
        anchors.fill:parent;visible:skin.ubuntu;color:"#7b131018"
    }
    MouseArea {anchors.fill:parent;onClicked:search.tools.dismiss()}
    Rectangle {
        id:card
        readonly property bool separate: skin.ubuntu
        readonly property real extra: search.barHeight + (separate?22:0)
        width:Math.min(search.roomWidth,search.mac?665:skin.kde?578:skin.ubuntu?620:625)
        height:extra+(list.visible?list.height+43:0)
        x:search.leftPad + (search.roomWidth-width)/2
        y:search.topPad + (search.mac ? Math.min(search.roomHeight*.22,Math.max(0,search.roomHeight-height)):
            fromBottom ? Math.max(0,search.roomHeight-height):
            skin.ubuntu ? Math.min(35,Math.max(0,search.roomHeight-height)) : 0)
        radius:skin.curve
        color:separate?"transparent":search.surface
        border.width:separate?0:1;border.color:skin.border
        readonly property bool fromBottom: skin.win && search.prefs.barEdge==="bottom"
        readonly property bool anchored: search.tools.pointerOpen && search.tools.triggerAnchor.valid
        readonly property var triggerShift: search.tools.triggerOffsetFor(x, y, width, height, 14)
        transformOrigin: card.anchored ? search.tools.originFor(x, y, width, height, card.fromBottom ? Item.Bottom : Item.Top)
            : (card.fromBottom ? Item.Bottom : Item.Top)
        scale: 1 - .022 * search.tools.retreat
        transform: Translate {
            x: card.anchored ? card.triggerShift.x * search.tools.retreat : 0
            y: card.anchored ? card.triggerShift.y * search.tools.retreat
                : (card.fromBottom ? 12 : -12) * search.tools.retreat
        }
        Behavior on height {
            enabled:search.ready && search.prefs.motion
            MotionNumber { prefs:search.prefs; token:"elementMove"; base:140; curveName:"standardDecel" }
        }
        clip:true
        MouseArea {anchors.fill:parent}
        Rectangle {
            id:box
            x:(parent.width-width)/2;y:skin.kde?7:0
            width:card.separate?Math.min(465,parent.width):skin.kde?parent.width-14:parent.width
            height:search.barHeight-y*2
            radius:card.separate?height/2:skin.buttonRadius
            color:card.separate || skin.kde?search.boxSurface:"transparent"
            border.width:card.separate || skin.kde?2:0;border.color:skin.link
            DeskLabel {
                x:skin.kde?9:18;width:31;anchors.verticalCenter:parent.verticalCenter
                glyph:"search";color:search.placeholderColor;theme:search.theme;size:search.mac?30:skin.kde?20:23
            }
            Text {
                x:skin.kde?42:57;height:parent.height;width:Math.max(0,parent.width-x-19)
                font.family:search.theme.family;font.pixelSize:search.mac?25:skin.kde?15:skin.ubuntu?17:20
                color:search.query?search.textColor:search.placeholderColor
                text:search.query || (search.mac?I18n.t("Busca do Spotlight"):skin.kde?I18n.t("Pesquisar aplicativos e ações…"):
                    skin.ubuntu?I18n.t("Digite para pesquisar"):I18n.t("Pesquisar aplicativos e ações"))
                textFormat:Text.PlainText;elide:Text.ElideLeft;verticalAlignment:Text.AlignVCenter
            }
        }
        Rectangle {
            visible:card.separate && list.visible
            width:parent.width;height:parent.height-y;y:card.extra;radius:skin.curve
            color:search.surface;border.width:1;border.color:skin.border
        }
        Rectangle {visible:list.visible && !card.separate;width:parent.width-34;x:17
            y:card.extra-1;height:skin.win?2:1;color:skin.win?skin.link:skin.border}
        Text {
            visible:list.visible;x:skin.kde?15:22;y:card.extra+8
            text:!search.results.length?I18n.t("Nada encontrado"):search.query?I18n.t("Resultados"):I18n.t("Fixados")
            font.family:search.theme.family;font.pixelSize:13;font.weight:620;color:search.headingColor
        }
        ListView {
            id:list;visible:!!search.query || !search.mac
            x:skin.kde?7:10;y:card.extra+32;width:parent.width-2*x
            height:Math.max(1,Math.min(394,search.roomHeight-card.extra-43,search.rowHeight*count))
            clip:true;model:search.results
            currentIndex:search.selected
            highlightMoveDuration:search.prefs.millis(95)
            boundsBehavior:Flickable.StopAtBounds
            Controls.ScrollBar.vertical:Controls.ScrollBar {}
            delegate:Controls.AbstractButton {
                id:row
                required property int index
                required property var modelData
                readonly property bool selected: index===search.selected
                readonly property color selectedFill: search.mac ? Qt.alpha(skin.accent,1)
                    : Qt.tint(search.surface, Qt.alpha(skin.accent, skin.kde?.23:.13))
                readonly property color rowBg: selected ? selectedFill
                    : row.hovered ? Qt.tint(search.surface, Qt.alpha(skin.ink, skin.dark?.12:.063)) : search.surface
                readonly property color accentInk: Looks.fitAccent(selected && search.mac ? skin.accentText : skin.accent, rowBg, 4.5)
                readonly property color labelInk: Looks.fitAccent(selected && search.mac ? skin.accentText : skin.ink, rowBg, 5.0)
                readonly property color hintInk: Looks.fitAccent(selected && search.mac ? skin.accentText : Qt.tint(rowBg, skin.muted), rowBg, 5.0)
                width:list.width;height:search.rowHeight;hoverEnabled:true;padding:0
                activeFocusOnTab:false
                Accessible.name:modelData.name
                Accessible.selected:selected
                onClicked:search.launch(index)
                Controls.ToolTip.visible:(row.hovered || row.activeFocus) && (rowName.truncated || rowHint.truncated)
                Controls.ToolTip.delay:500
                Controls.ToolTip.text:modelData.name + (modelData.hint ? "\n" + modelData.hint : "")
                background:Rectangle {
                    radius:skin.buttonRadius
                    color:row.rowBg
                    border.width:row.activeFocus || row.visualFocus ? 2 : skin.kde && row.selected ? 1 : 0
                    border.color:row.accentInk
                    Rectangle {visible:skin.win && row.selected;x:0;width:3;height:24;radius:2;
                        color:row.accentInk;anchors.verticalCenter:parent.verticalCenter}
                }
                contentItem:Item {
                    SystemIcon {
                        x:12;anchors.verticalCenter:parent.verticalCenter;width:search.compact?29:36;height:width
                        host:search.tools.host;theme:search.tools.theme;name:row.modelData.id
                        skin:search.prefs.barTheme
                        entry:row.modelData.entry||null
                        fallback:row.modelData.symbol
                    }
                    Text {
                        id:rowName
                        x:search.compact?52:61;height:row.modelData.hint?parent.height*.6:parent.height;width:Math.max(0,parent.width-x-14)
                        text:row.modelData.name;font.family:search.theme.family;font.pixelSize:search.compact?14:16
                        color:row.labelInk
                        textFormat:Text.PlainText;verticalAlignment:Text.AlignVCenter;elide:Text.ElideRight
                    }
                    Text {
                        id:rowHint
                        x:search.compact?52:61;y:parent.height*.50;height:parent.height*.43;width:Math.max(0,parent.width-x-14)
                        text:row.modelData.hint || "";font.family:search.theme.family;font.pixelSize:search.compact?11:12
                        color:row.hintInk
                        textFormat:Text.PlainText;verticalAlignment:Text.AlignVCenter;elide:Text.ElideRight
                    }
                }
            }
        }
    }
}
