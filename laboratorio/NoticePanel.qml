pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Controls as Controls

Item {
    id: panel
    required property var tools
    readonly property var feed: tools.host.notices
    readonly property var prefs: tools.prefs
    readonly property bool quiet: prefs.doNotDisturb
    readonly property bool atBottom: s.bottom
    readonly property bool atLeft: s.left
    readonly property int room: Math.max(1,width-s.leftPad-s.rightPad)
    readonly property bool asking: !!pendingClear
    property string pendingClear: ""
    readonly property var navButtons: [quietButton,cancelButton,clearButton,settings].filter(b=>b.visible && b.enabled)
    readonly property bool buttonFocus: navButtons.some(b=>b.activeFocus)
    readonly property bool narrow: board.width<342
    readonly property bool empty:!feed.items.length
    readonly property int headerHeight:s.material?68:s.mac?52:s.kde?45:56
    readonly property int footerHeight:s.material?61:s.ubuntu?58:0
    readonly property int footerRoom:Math.max(0,board.width-2*s.gutter-8)
    readonly property int footerZoneMax:Math.floor(footerRoom/2)
    readonly property var stream: {
        const groups=new Map()
        for(const item of feed.items) {
            if(!groups.has(item.app)) groups.set(item.app,[])
            groups.get(item.app).push(item)
        }
        let result=[]
        groups.forEach(group=>group.forEach((item,index)=>result.push({item, grouped:group.length>1, count:index===0?group.length:0})))
        return result
    }
    property bool keyboard:false
    property int selected:0
    property int activeAction:-1
    readonly property var current:stream[selected]?.item || null
    readonly property var actions:current?.actions.filter(a=>a.id!=="default") || []
    onStreamChanged: {
        selected=Math.max(0,Math.min(selected,stream.length-1))
        activeAction=-1
        if (asking) cancelClear()
    }
    function cancelClear():void {
        pendingClear=""
        tools.focusOverlay()
    }
    function confirmClear():void {
        // A new arrival must not be caught by an earlier confirmation.
        const identity=JSON.stringify(feed.items.map(item=>item.id))
        if (pendingClear!==identity) {
            pendingClear=identity
            if (keyboard) cancelButton.forceActiveFocus(Qt.TabFocusReason)
            return
        }
        pendingClear=""
        feed.clear()
        tools.focusOverlay()
    }
    NoticeStyle {id:s;theme:panel.tools.theme}
    function toggleQuiet():void {
        prefs.setOption("doNotDisturb",!quiet)
    }
    function key(e:var):void {
        const k=e.key
        keyboard=true
        if (k===Qt.Key_Escape) {if (asking) cancelClear(); else tools.dismiss();return}
        if (k===Qt.Key_N) {toggleQuiet();return}
        if (k===Qt.Key_Tab || k===Qt.Key_Backtab) {
            const back=k===Qt.Key_Backtab || (e.modifiers&Qt.ShiftModifier)
            const buttons=navButtons
            const i=buttons.findIndex(b=>b.visualFocus || b.activeFocus)
            if (i<0) buttons[back?buttons.length-1:0]?.forceActiveFocus(Qt.TabFocusReason)
            else if ((back && !i) || (!back && i===buttons.length-1)) panel.tools.focusOverlay()
            else buttons[i+(back?-1:1)].forceActiveFocus(Qt.TabFocusReason)
            return
        }
        if ([Qt.Key_Return,Qt.Key_Enter,Qt.Key_Space].includes(k)) {
            const button=navButtons.find(b=>b.activeFocus)
            if (button) {button.clicked();return}
        }
        if (asking || !current) return
        if (k===Qt.Key_Delete) {feed.dismiss(current.id);return}
        if (k===Qt.Key_Return || k===Qt.Key_Enter) {
            const id=actions[activeAction]?.id
            if (!id && !current.actions.some(a=>a.id==="default")) {
                const card=list.itemAtIndex(selected)?.notice
                if (card?.canExpand) card.expanded=!card.expanded
            } else s.activate(current,id || "default")
            return
        }
        if (k===Qt.Key_Space) {
            const card=list.itemAtIndex(selected)?.notice
            if (card?.canExpand) card.expanded=!card.expanded
            return
        }
        if (k===Qt.Key_Right || k===Qt.Key_Left) {
            tools.focusOverlay()
            activeAction=((activeAction+1+(k===Qt.Key_Right?1:actions.length))%(actions.length+1))-1
            return
        }
        if (k===Qt.Key_Down || k===Qt.Key_Up || k===Qt.Key_Home || k===Qt.Key_End || k===Qt.Key_PageDown || k===Qt.Key_PageUp) {
            const next=k===Qt.Key_Home ? 0 : k===Qt.Key_End ? stream.length-1 :
                selected+(k===Qt.Key_Down?1:k===Qt.Key_Up?-1:k===Qt.Key_PageUp?-4:4)
            selected=Math.max(0,Math.min(next,stream.length-1))
            activeAction=-1
            panel.tools.focusOverlay()
            list.positionViewAtIndex(selected,ListView.Contain)
        }
    }
    MouseArea {anchors.fill:parent;onClicked:panel.tools.dismiss()}
    Rectangle {
        id:board
        objectName:"notice-board"
        width:Math.min(s.panelWidth,panel.room)
        height:Math.min(Math.max(1,panel.height-s.topPad-s.bottomPad),panel.headerHeight+panel.footerHeight+
            (panel.empty?196:Math.max(94,list.contentHeight))+(panel.footerHeight?0:s.gutter),
            s.win || s.mac ? 808 : 680)
        x:s.centered ? s.leftPad+Math.max(0,(panel.room-width)/2) : panel.atLeft ? s.leftPad : panel.width-width-s.rightPad
        y:panel.atBottom ? panel.height-height-s.bottomPad : s.topPad
        radius:s.panelRadius;color:s.backing
        border.width:1;border.color:s.metro ? Qt.alpha(s.tint, .38) : Qt.alpha(s.text, s.kde ? .29 : .16)
        clip:true
        transformOrigin: s.centered ? (panel.atBottom ? Item.Bottom : Item.Top) :
            panel.atLeft ? (panel.atBottom ? Item.BottomLeft : Item.TopLeft) :
                           (panel.atBottom ? Item.BottomRight : Item.TopRight)
        scale: 1 - .04 * panel.tools.retreat
        transform: Translate {
            y: (panel.atBottom ? 8 : -8) * panel.tools.retreat
        }
        MouseArea {anchors.fill:parent}
        Item {
            id:heading
            width:parent.width;height:panel.headerHeight
            DeskLabel {
                theme:s.theme
                anchors.verticalCenter:parent.verticalCenter;x:s.kde?12:18
                width:Math.max(0,buttons.x-x-5)
                color:s.text;size:panel.asking ? 15 : s.titleSize;weight:s.material?590:670
                font.family:s.uiFont
                text:panel.asking ? (panel.narrow ? I18n.t("Limpar tudo?") : panel.stream.length===1 ?
                    I18n.t("Limpar este aviso?") : I18n.t("Limpar %1 avisos?", [panel.stream.length])) :
                    panel.tools.limitedServices ? I18n.t("Avisos da Ananta") :
                    panel.empty ? I18n.t("Notificações") : I18n.t("Notificações  ·  ")+panel.stream.length
            }
            Row {
                id:buttons
                anchors.right:parent.right;anchors.rightMargin:s.kde?6:12
                anchors.verticalCenter:parent.verticalCenter
                spacing:6
                NoticeButton {
                    id:quietButton; paletteStyle:s
                    objectName:"notice-quiet"
                    visible:!panel.asking
                    Accessible.checkable:true;Accessible.checked:panel.quiet
                    parent:panel.footerHeight?quietZone:buttons
                    width:panel.footerHeight?parent.width:implicitWidth
                    anchors.verticalCenter:parent.verticalCenter
                    glyph:panel.quiet?"notifications_off":"notifications"
                    hint:panel.quiet?I18n.t("Desligar Não perturbe"):I18n.t("Ativar Não perturbe")
                    caption:panel.footerHeight?I18n.t("Não perturbe"):""
                    filled:panel.quiet
                    onClicked:panel.toggleQuiet()
                }
                NoticeButton {
                    id:cancelButton; paletteStyle:s
                    objectName:"notice-cancel"
                    parent:panel.footerHeight?quietZone:buttons
                    width:panel.footerHeight?parent.width:implicitWidth
                    anchors.verticalCenter:parent.verticalCenter
                    visible:panel.asking
                    caption:I18n.t("Cancelar")
                    onClicked:panel.cancelClear()
                }
                NoticeButton {
                    id:clearButton;paletteStyle:s
                    objectName:"notice-clear"
                    parent:panel.footerHeight?clearZone:buttons
                    width:panel.footerHeight?parent.width:implicitWidth
                    anchors.verticalCenter:parent.verticalCenter
                    visible:!panel.empty
                    glyph:!panel.asking && (s.kde || s.mac || panel.narrow) ? "delete_outline" : ""
                    caption:panel.asking ? I18n.t("Limpar") : glyph ? "" : I18n.t("Limpar tudo")
                    hint:panel.asking ? I18n.t("Confirmar limpeza") : I18n.t("Limpar tudo")
                    destructive:panel.asking
                    onClicked:panel.confirmClear()
                }
                NoticeButton {
                    id:settings;paletteStyle:s
                    objectName:"notice-settings"
                    visible:!panel.asking
                    glyph:"settings";hint:I18n.t("Configurar notificações");iconSize:21
                    onClicked:panel.tools.action("notification-settings",true)
                }
            }
            Rectangle {visible:s.kde;width:parent.width;height:1;anchors.bottom:parent.bottom;color:s.lineColor}
        }
        ListView {
            id:list
            x:s.gutter;y:panel.headerHeight;width:parent.width-2*x
            height:Math.max(0,parent.height-y-(panel.footerHeight || s.gutter))
            model:panel.stream
            clip:true;spacing:s.material?8:s.kde?3:6
            boundsBehavior:Flickable.StopAtBounds
            Controls.ScrollBar.vertical:Controls.ScrollBar {policy:Controls.ScrollBar.AsNeeded;width:6}
            delegate:Column {
                id:entry
                required property int index
                required property var modelData
                readonly property var notice:message
                width:list.width
                DeskLabel {
                    theme:s.theme
                    visible:entry.modelData.count>1
                    leftPadding:6;width:parent.width
                    height:31;size:13;weight:630;color:s.hint;font.family:s.uiFont
                    text:(entry.modelData.item.app||I18n.t("Sistema"))+"  ·  "+entry.modelData.count
                }
                NoticeCard {
                    id:message
                    width:parent.width
                    paletteStyle:s;message:entry.modelData.item
                    grouped:entry.modelData.grouped
                    selected:panel.keyboard && !panel.asking && panel.selected===entry.index && !panel.buttonFocus
                    currentAction:selected?panel.activeAction:-1
                    onInteract:{panel.selected=entry.index;panel.keyboard=false;panel.activeAction=-1}
                }
            }
        }
        Column {
            visible:panel.empty
            width:Math.max(0,parent.width-2*s.gutter)
            y:panel.headerHeight+Math.max(0,(list.height-height)/2)
            anchors.horizontalCenter:parent.horizontalCenter
            spacing:11
            Rectangle {
                anchors.horizontalCenter:parent.horizontalCenter
                width:64;height:width;radius:s.material?24:s.metro?4:s.kde?8:s.win?10:32;color:Qt.alpha(s.highlight,.125)
                DeskLabel {
                    theme:s.theme;anchors.centerIn:parent;size:33;color:s.glyphOn(s.tint, parent.color, board.color)
                    glyph:panel.quiet?"notifications_off":"notifications"
                }
            }
            DeskLabel {
                theme:s.theme
                width:parent.width
                horizontalAlignment:Text.AlignHCenter
                wrapMode:Text.Wrap;maximumLineCount:2
                text:panel.quiet?I18n.t("Não perturbe ativado"):I18n.t("Nenhuma notificação")
                font.family:s.uiFont;size:16;weight:620;color:s.text
            }
            DeskLabel {
                theme:s.theme;visible:panel.quiet
                width:parent.width
                horizontalAlignment:Text.AlignHCenter
                wrapMode:Text.Wrap;maximumLineCount:2
                text:I18n.t("Os novos avisos ficam aqui.")
                font.family:s.uiFont;size:13;color:s.hint
            }
        }
        Item {
            id:foot
            anchors.bottom:parent.bottom;width:parent.width
            height:panel.footerHeight
            Rectangle {visible:panel.footerHeight>0 && !panel.empty;width:parent.width;height:1;anchors.top:parent.top;color:s.lineColor}
            Item {id:quietZone;x:s.gutter;y:0;height:parent.height;width:Math.min(panel.footerRoom-clearZone.width,panel.asking?cancelButton.implicitWidth:quietButton.implicitWidth)}
            Item {id:clearZone;anchors.right:parent.right;anchors.rightMargin:s.gutter;height:parent.height;width:clearButton.visible?Math.min(panel.footerZoneMax,clearButton.implicitWidth):0}
        }
    }
}
