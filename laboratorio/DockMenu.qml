pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls as Controls
import Quickshell
import Quickshell.Wayland
import "DockRules.js" as DockRules
import "Looks.js" as Looks

PanelWindow {
    id: popup
    required property var actions
    screen: actions.output
    anchors { top:true; bottom:true; left:true; right:true }
    exclusionMode:ExclusionMode.Ignore
    WlrLayershell.layer:WlrLayer.Overlay
    WlrLayershell.namespace:"ananta-dock-menu"
    WlrLayershell.keyboardFocus:WlrKeyboardFocus.Exclusive
    color:"transparent"
    readonly property bool nativeBar: actions.prefs.barTheme!=="material"
    readonly property color bg: nativeBar ? Qt.alpha(Looks.barSurface(actions.prefs,actions.theme),1)
                                          : Qt.alpha(Looks.popupSurface(actions.theme),.99)
    readonly property color ink: Looks.foregroundFor(bg)
    readonly property color highlight: Looks.fitAccent(nativeBar ? actions.prefs.barColors.accent : actions.theme.accent,bg)
    readonly property bool vertical: DockRules.vertical(actions.edge)
    readonly property real originX: Number(actions.screenOrigin?.x) || 0
    readonly property real originY: Number(actions.screenOrigin?.y) || 0
    readonly property point center: {
        const point = actions.origin ? actions.origin.mapToItem(null,actions.origin.width/2,actions.origin.height/2) : Qt.point(0,0)
        return Qt.point(point.x + originX, point.y + originY)
    }
    readonly property int inset: Math.max(actions.prefs.spaceAt(actions.edge,actions.output),
        (vertical ? actions.origin?.Window.window?.width : actions.origin?.Window.window?.height) || 0) + 7
    property bool picking:false
    function handleEscape(): void {
        if (popup.picking) {
            if (search.text) search.clear()
            else { popup.picking = false; card.forceActiveFocus() }
        } else actions.close()
    }
    MouseArea {
        anchors.fill:parent
        acceptedButtons:Qt.AllButtons
        onPressed:actions.close()
    }
    component Choice: Controls.AbstractButton {
        id: choice
        required property string glyph
        property bool highlighted:false
        property string iconName:""
        width:card.width-12
        height:39
        hoverEnabled:true
        Accessible.name:text
        background:Rectangle {
            radius:9
            color:choice.down ? Qt.alpha(popup.highlight,.26) :
                choice.hovered || choice.visualFocus || choice.highlighted ? Qt.alpha(popup.highlight,.15) : "transparent"
        }
        contentItem:Item {
            Image {
                id:appIcon
                x:10;anchors.verticalCenter:parent.verticalCenter
                width:20;height:20;sourceSize.width:32;sourceSize.height:32
                fillMode:Image.PreserveAspectFit;asynchronous:true
                source:choice.iconName ? actions.host.iconUrl(choice.iconName) : ""
            }
            Text {
                visible:appIcon.status!==Image.Ready
                x:10;anchors.verticalCenter:parent.verticalCenter
                text:choice.glyph;font.family:actions.theme.symbolFamily;font.pixelSize:19
                font.features:({"liga":1});color:popup.highlight
            }
            Text {
                x:40;width:parent.width-48;anchors.verticalCenter:parent.verticalCenter
                text:choice.text;textFormat:Text.PlainText;elide:Text.ElideRight
                font.family:actions.theme.family;font.pixelSize:14;color:popup.ink
            }
        }
    }
    Rectangle {
        id:card
        property real reveal: actions.prefs.motion ? 0 : 1
        Behavior on reveal {
            MotionNumber {
                prefs: actions.prefs
                token: "elementMove"
                base: 145
                curveName: "emphasizedDecel"
            }
        }
        Component.onCompleted: reveal = 1
        width:Math.min(popup.width-16,popup.picking ? 302 : 244)
        height:content.height+12
        x:Math.round(Math.max(8,Math.min(popup.width-width-8,
            popup.vertical ? (actions.edge==="left" ? popup.inset : popup.width-popup.inset-width) : popup.center.x-width/2)))
        y:Math.round(Math.max(8,Math.min(popup.height-height-8,
            popup.vertical ? popup.center.y-height/2 : (actions.edge==="top" ? popup.inset : popup.height-popup.inset-height))))
        opacity: reveal
        scale: 0.96 + 0.04 * reveal
        transformOrigin: actions.edge === "top" ? Item.Top : actions.edge === "bottom" ? Item.Bottom :
                         actions.edge === "left" ? Item.Left : Item.Right
        transform: Translate {
            x: actions.edge === "left" ? -6 * (1 - card.reveal) : actions.edge === "right" ? 6 * (1 - card.reveal) : 0
            y: actions.edge === "top" ? -6 * (1 - card.reveal) : actions.edge === "bottom" ? 6 * (1 - card.reveal) : 0
        }
        radius:14;color:popup.bg;border.color:Qt.alpha(popup.ink,.17)
        focus:true
        Keys.onEscapePressed:popup.handleEscape()
        MouseArea { anchors.fill:parent;acceptedButtons:Qt.AllButtons }
        Column {
            id:content
            x:6;y:6;spacing:2
            Text {
                visible:!!actions.pin && !popup.picking
                width:card.width-12;height:31;leftPadding:10;rightPadding:10
                text:actions.pin?.name || "";textFormat:Text.PlainText;elide:Text.ElideRight
                font.family:actions.theme.family;font.pixelSize:13;font.weight:600
                color:popup.ink;verticalAlignment:Text.AlignVCenter
            }
            Choice {
                objectName:"dock-toggle-pin"
                visible:!!actions.pin && !popup.picking
                glyph:actions.pinned ? "keep_off" : "keep"
                text:actions.pinned ? I18n.t("Desafixar do dock") : I18n.t("Fixar no dock")
                onClicked:actions.change(actions.pin,!actions.pinned)
            }
            Choice {
                objectName:"dock-add-pin"
                visible:!popup.picking
                glyph:"add";text:I18n.t("Fixar outro aplicativo…")
                onClicked:{popup.picking=true;search.forceActiveFocus()}
            }
            Choice {
                visible:!popup.picking
                glyph:"tune";text:I18n.t("Personalizar")
                onClicked:{actions.close();actions.host.tools.fromScreen("customize",actions.output)}
            }
            Text {
                text:actions.error;visible:text.length>0
                width:card.width-12;wrapMode:Text.Wrap
                color:popup.ink;font.family:actions.theme.family;font.pixelSize:13
            }
            Controls.TextField {
                id:search
                objectName:"dock-pin-search"
                visible:popup.picking
                width:card.width-12;height:40
                placeholderText:I18n.t("Buscar aplicativos")
                color:popup.ink;placeholderTextColor:Qt.alpha(popup.ink,.7)
                font.family:actions.theme.family;font.pixelSize:14;leftPadding:12
                background:Rectangle {radius:9;color:Qt.alpha(popup.ink,.07);border.color:popup.highlight}
                Keys.onDownPressed:apps.incrementCurrentIndex()
                Keys.onUpPressed:apps.decrementCurrentIndex()
                onTextChanged:apps.currentIndex=0
                onAccepted:if (apps.currentItem) actions.change(apps.currentItem.modelData,true)
                Keys.onEscapePressed:popup.handleEscape()
            }
            ListView {
                id:apps
                HoverHandler { id:appHover }
                visible:popup.picking
                width:card.width-12;height:Math.max(39,Math.min(273,Math.max(39,popup.height-116),Math.max(1,count)*39))
                clip:true
                model:{
                    if (!popup.picking) return []
                    const current=new Set(actions.pins.map(p=>DockRules.pinKey(p)))
                    const query=search.text.toLowerCase().trim()
                    const shortcuts=actions.prefs.builtin.filter(p=>!p.match && !["blank","trash"].includes(p.id))
                    return actions.prefs.apps.concat(shortcuts).filter(p=>!current.has(p.id) && p.name.toLowerCase().includes(query))
                }
                delegate:Choice {
                    required property var modelData
                    objectName:"dock-pick-"+modelData.id
                    text:modelData.name;glyph:modelData.symbol || "add"
                    iconName:modelData.entry?.icon || ""
                    highlighted:ListView.isCurrentItem && !appHover.hovered
                    onClicked:actions.change(modelData,true)
                }
                Text {
                    anchors.centerIn:parent;visible:!apps.count
                    text:I18n.t("Nenhum aplicativo encontrado")
                    color:popup.ink;font.family:actions.theme.family;font.pixelSize:14
                }
            }
        }
    }
}
