pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Effects

Item {
    id: toast
    required property var host
    required property var theme
    readonly property var feed: host.notices
    readonly property var message: feed.banner
    readonly property var style: visual
    readonly property bool atLeft: visual.left
    readonly property bool atBottom: visual.bottom
    readonly property bool centered: visual.centered
    readonly property int xPad: visual.xPad
    readonly property int yPad: visual.yPad
    readonly property var setup:host.profile.setup || ({})
    readonly property int shadowPad: 18
    property real availableWidth: 1920
    readonly property real centerShift: centered ? visual.leftPad-visual.rightPad : 0
    readonly property int cardWidth: Math.max(120, Math.min(setup.noticeWidth?Math.max(280,setup.noticeWidth):Math.min(visual.panelWidth,408),
        availableWidth - visual.leftPad - visual.rightPad - shadowPad * 2))
    readonly property Item target: cardBox

    implicitWidth: cardWidth + shadowPad * 2 + Math.abs(centerShift)
    implicitHeight: (card.implicitHeight > 0 ? card.implicitHeight : 96) + shadowPad * 2
    visible: !!message

    property bool entered: false
    readonly property string identity: message?.id || ""
    onIdentityChanged: {
        if (identity) {
            // Do not replay the slide for progress updates from one app.
            if (!entered) Qt.callLater(() => { if (toast.message) toast.entered = true })
        } else {
            entered = false
            feed.hold(false)
        }
    }
    Component.onDestruction: feed.hold(false)

    NoticeStyle { id: visual; theme: toast.theme }

    Item {
        id: cardBox
        x: toast.shadowPad + Math.max(0, toast.centerShift)
        y: toast.shadowPad
        width: toast.cardWidth
        height: card.implicitHeight
        opacity: toast.entered || !toast.host.profile.motion ? 1 : 0
        Behavior on opacity { MotionNumber { prefs: toast.host.profile; token: "elementMoveFast" } }
        transform: Translate {
            x: toast.entered || !toast.host.profile.motion || toast.centered ? 0 : (toast.atLeft ? -16 : 16)
            y: toast.entered || !toast.host.profile.motion || !toast.centered ? 0 : (toast.atBottom ? 14 : -14)
            Behavior on x { MotionNumber { prefs: toast.host.profile; token: "elementMoveEnter" } }
            Behavior on y { MotionNumber { prefs: toast.host.profile; token: "elementMoveEnter" } }
        }
        RectangularShadow {
            visible:toast.setup.noticeShadow!==false
            anchors.fill: card
            radius: visual.cardRadius
            blur: visual.mac ? 34 : visual.metro ? 14 : 24
            offset: Qt.vector2d(0, 8)
            color: visual.material ? (visual.materialDark ? "#4a060812" : "#22060812") :
                visual.mac ? (visual.dark ? "#4a080814" : "#28080814") :
                (visual.dark ? "#3a060812" : "#22060812")
        }
        NoticeCard {
            id: card
            width: parent.width
            paletteStyle: visual
            message: toast.message
            banner: true
        }
        Rectangle {
            id:track
            visible:toast.setup.noticeProgress!==false && !!toast.message
            anchors.horizontalCenter:parent.horizontalCenter
            y:card.height-6
            width:Math.max(0,card.width-2*visual.cardRadius)
            height:3;radius:visual.metro ? 0 : 2;color:Qt.alpha(card.mark,.15)
            Rectangle {
                color:card.mark
                height:parent.height;radius:parent.radius
                width:track.width*(toast.feed.progress??1)
            }
        }
        HoverHandler {
            onHoveredChanged: toast.feed.hold(hovered)
        }
    }
}
