pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Effects
import Quickshell

Rectangle {
    id: card
    required property var paletteStyle
    required property var message
    readonly property var s:paletteStyle
    property bool banner:false
    property bool selected:false
    property bool grouped:false
    readonly property var setup:s.prefs.setup || ({})
    readonly property bool privacy:banner && !!setup.noticePrivate
    readonly property bool compact:(grouped || setup.noticeCompact || (banner && setup.noticeApp===false)) && !topIcon && !message?.urgent && !expanded
    property int currentAction:-1
    property bool expanded:false
    readonly property bool canExpand: !banner && (detail.truncated || title.truncated || expanded)
    readonly property var choices: privacy || (banner && setup.noticeActions===false) ? [] : (message?.actions || []).filter(a=>a.id!=="default")
    readonly property int pad:s.padX
    readonly property int side: s.mac?38:s.material?40:s.ubuntu?32:s.win?27:26
    readonly property bool topIcon: s.kde || s.win
    readonly property color mark: message?.urgent ? s.danger : s.tint
    readonly property string time:message ? s.prefs.minutes(new Date(message.time)) : ""
    // Only the built-in example belongs to Ananta, never translate app content.
    readonly property bool demo: message?.id === "demo-notice"
    readonly property string sender: banner && setup.noticeApp===false ? "" : message?.app || I18n.t("Sistema")
    readonly property string repeatCount: !privacy && message?.repeats>1 ? "  ×"+message.repeats : ""
    readonly property string headline: privacy ? I18n.t("Nova notificação") : demo ? I18n.t(message.summary) : message?.summary || sender
    readonly property string description: privacy ? "" : demo ? I18n.t(message.body) : message?.body || ""
    readonly property bool openable:banner || (message?.actions || []).some(a=>a.id==="default")
    readonly property string sourceIcon: {
        const name = message?.icon || ""
        if (!name) return ""
        return s.host.iconUrl(name) || Quickshell.iconPath(name,true)
    }

    readonly property int actionColumns: {
        const count = choices.length
        if (count <= 1) return 1
        if (width < 290) return 1
        if (width < 390 && count >= 3) return 2
        return Math.min(3, count)
    }
    readonly property real rightEdgeGap: Math.max(0, lines.x + lines.width - when.x + 8)

    implicitHeight: Math.max((topIcon?9:pad)+side, lines.y+lines.implicitHeight)+(choices.length?buttons.implicitHeight+10:0)+(s.mac?11:pad)
    Behavior on implicitHeight {
        MotionNumber { prefs: card.s.prefs; token: "elementMove"; base: 190; curveName: "standardDecel" }
    }
    radius:s.cardRadius
    color:Qt.tint(s.paper, selected ? Qt.alpha(s.highlight,.095) : hover.containsMouse && (openable || canExpand) ? Qt.alpha(s.text,.038) : "transparent")
    Behavior on color {
        MotionColor { prefs: card.s.prefs; token: "elementMove"; base: 100; curveName: "expressiveFastEffects" }
    }
    border.width:selected?2:banner || s.win || s.mac || s.kde ? 1 : 0
    border.color:selected?s.tint:card.s.metro?Qt.alpha(card.s.tint,.28):s.lineColor
    Accessible.role:Accessible.ListItem
    Accessible.name: [sender, headline, description].filter(Boolean).join(". ")
    signal interact()

    MouseArea {
        id:hover
        anchors.fill:parent
        hoverEnabled:true
        cursorShape:card.openable || card.canExpand ? Qt.PointingHandCursor:Qt.ArrowCursor
        onClicked: {
            card.interact()
            if (card.banner && card.setup.noticeBodyClick==="hide") card.s.center.hideBanner()
            else if (card.banner && (card.privacy || card.setup.noticeBodyClick==="history")) {
                card.s.center.hideBanner()
                card.s.host.tools.action("notices",true)
            } else if (card.openable) card.s.activate(card.message,"default")
            else if(card.canExpand) card.expanded=!card.expanded
        }
    }
    Rectangle {
        visible:!!card.message?.urgent && !card.s.mac
        anchors.left:parent.left;anchors.leftMargin:2
        anchors.verticalCenter:parent.verticalCenter
        width:3;height:parent.height-2*card.pad;radius:card.s.metro?0:2;color:card.mark
    }
    Rectangle {
        id:icon
        x:card.pad
        y:card.s.mac && !card.choices.length?Math.round((parent.height-height)/2):card.topIcon?9:card.pad
        width:card.side;height:width
        radius:card.s.material?height/2:card.s.metro?2:width*.24
        color:iconFile.status===Image.Ready?"transparent":Qt.alpha(card.mark,.13)
        Image {
            id:iconFile
            layer.enabled:!!card.setup.noticeTint && status===Image.Ready
            layer.effect:MultiEffect {colorization:1;colorizationColor:card.mark}
            anchors.fill:parent
            fillMode:Image.PreserveAspectFit
            source:card.sourceIcon
            sourceSize:Qt.size(96,96)
            asynchronous:true
        }
        DeskLabel {
            anchors.centerIn:parent
            theme:card.s.theme; size:Math.round(card.side*.66)
            visible:iconFile.status!==Image.Ready
            glyph:card.message?.urgent?"error":"notifications"
            color:card.s.glyphOn(card.mark, icon.color, card.color)
        }
    }
    component Copy: DeskLabel {
        theme:card.s.theme
        font.family:card.s.uiFont
        color:card.s.text
        size:card.s.labelSize
    }
    Column {
        id:lines
        x:card.topIcon ? card.pad : card.pad+card.side+11
        y:card.s.mac?10:card.topIcon?8:card.pad-1
        width:Math.max(1,card.width-x-card.pad)
        spacing:card.s.mac?1:card.s.kde?4:3
        Item {
            width:parent.width
            height:card.compact?0:card.topIcon?card.side+1:18
            Copy {
                visible:!card.compact
                x:card.topIcon?card.side+8:0
                height:parent.height
                width:Math.max(0,when.x-lines.x-x-6)
                text:(card.message?.urgent ? I18n.t("Urgente  ·  "):"")+card.sender
                color:card.s.material || card.message?.urgent ? card.mark:card.s.hint
                weight:card.s.material?660:535
                size:card.s.mac?11:12
            }
        }
        Copy {
            id:title
            width:Math.max(1,parent.width-(card.compact ? card.rightEdgeGap : 0))
            text:card.headline+card.repeatCount
            maximumLineCount:card.expanded?12:2
            wrapMode:Text.Wrap
            weight:card.s.mac?705:665
            size:card.setup.noticeTitleSize ? Math.max(11,card.setup.noticeTitleSize) : card.s.material?16:card.s.labelSize
        }
        Copy {
            id:detail
            width:parent.width
            visible:!!text
            text:card.description
            maximumLineCount:card.expanded?100:card.setup.noticeCompact?1:card.banner?2:3
            wrapMode:Text.Wrap
            size:card.setup.noticeBodySize ? Math.max(11,card.setup.noticeBodySize) : card.s.material || card.s.ubuntu?14:13
            color:card.s.kde || card.s.ubuntu?card.s.text:card.s.hint
            weight:430
        }
    }
    Copy {
        id:when
        x:cardControls.x-width-6
        y:lines.y
        height:card.topIcon?card.side+1:18
        text:card.time;color:card.s.hint;size:card.s.mac?11:12
    }
    Row {
        id:cardControls
        x:card.width-width-6
        y:Math.round(lines.y+((card.topIcon ? card.side+1 : 18)-26)/2)
        NoticeButton {
            paletteStyle:card.s; underlay:card.color
            visible:card.canExpand
            hint:card.expanded?I18n.t("Recolher"):I18n.t("Expandir")
            glyph:card.expanded?"expand_less":"expand_more"
            width:26;height:26
            onClicked:card.expanded=!card.expanded
        }
        NoticeButton {
            paletteStyle:card.s; underlay:card.color
            width:26;height:26
            glyph:"close"
            iconSize:card.s.mac?15:17
            hint:card.banner?I18n.t("Ocultar aviso"):I18n.t("Dispensar")
            onClicked:card.banner?card.s.center.hideBanner():card.s.center.dismiss(card.message.id)
        }
    }
    Grid {
        id:buttons
        x:card.pad
        y:card.height-height-(card.s.mac?11:card.pad)
        width:card.width-2*card.pad
        columns:card.actionColumns
        spacing:6
        Repeater {
            model:card.banner?card.choices.slice(0,3):card.choices
            NoticeButton {
                required property var modelData
                required property int index
                paletteStyle:card.s; underlay:card.color
                width:Math.floor((buttons.width-(buttons.columns-1)*buttons.spacing)/buttons.columns)
                caption:card.demo?I18n.t(modelData.label):modelData.label
                filled:card.currentAction===index || (card.currentAction<0 && index===0 &&
                    (card.s.material || card.demo))
                onClicked:card.s.activate(card.message,modelData.id)
            }
        }
    }
}
