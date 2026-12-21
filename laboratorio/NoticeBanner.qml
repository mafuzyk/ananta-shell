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
    property var displayedMessage: null
    readonly property var shownMessage: message || displayedMessage
    property bool showing: false
    property real reveal: showing ? 1 : 0
    readonly property bool activeOverlay: !!message || (!!displayedMessage && reveal > 0.001)
    readonly property Item target: message ? cardBox : emptyMask
    Behavior on reveal {
        MotionNumber {
            prefs: toast.host.profile
            token: "elementMove"
            base: toast.showing ? 230 : 150
            curveName: toast.showing ? "emphasizedDecel" : "emphasizedAccel"
        }
    }
    onRevealChanged: {
        if (!message && reveal <= 0.001) displayedMessage = null
    }
    onMessageChanged: {
        if (message) {
            displayedMessage = message
            // Do not replay the slide for progress updates from one app.
            if (!showing) Qt.callLater(() => { if (toast.message) toast.showing = true })
        } else {
            showing = false
            feed.hold(false)
            if (!toast.host.profile.motion) displayedMessage = null
            else if (reveal <= 0.001) displayedMessage = null
        }
    }
    Component.onCompleted: {
        if (message) {
            displayedMessage = message
            if (!showing) Qt.callLater(() => { if (toast.message) toast.showing = true })
        }
    }

    implicitWidth: cardWidth + shadowPad * 2 + Math.abs(centerShift)
    implicitHeight: (card.implicitHeight > 0 ? card.implicitHeight : 96) + shadowPad * 2
    visible: activeOverlay
    Item { id: emptyMask; width: 0; height: 0; visible: false }
    Component.onDestruction: feed.hold(false)

    NoticeStyle { id: visual; theme: toast.theme }

    Item {
        id: cardBox
        x: toast.shadowPad + Math.max(0, toast.centerShift)
        y: toast.shadowPad
        width: toast.cardWidth
        height: card.implicitHeight
        opacity: toast.reveal
        scale: 0.97 + 0.03 * toast.reveal
        transform: Translate {
            x: !toast.host.profile.motion || toast.centered ? 0 : (toast.atLeft ? -18 : 18) * (1 - toast.reveal)
            y: !toast.host.profile.motion || !toast.centered ? 0 : (toast.atBottom ? 18 : -18) * (1 - toast.reveal)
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
            message: toast.shownMessage
            banner: true
        }
        Rectangle {
            id:track
            visible:toast.setup.noticeProgress!==false && !!toast.shownMessage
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
