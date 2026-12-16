pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls.impl as Impl

// Give the mark some space and preserve the original aspect ratio. A local
// avatar always takes precedence, including after a live profile switch.
Item {
    id: portrait
    required property var host
    required property int radius
    Rectangle {
        anchors.fill: parent
        visible: !picture.ready
        radius: portrait.radius
        color: "#cc13131b"
        Impl.IconImage {
            color: portrait.host.palette.primary
            anchors.centerIn: parent
            width: .73 * Math.min(parent.width, parent.height)
            height: width
            source: visible ? "icons/ananta-symbolic.svg" : ""
            sourceSize.width: Math.ceil(width * 2)
            fillMode: Image.PreserveAspectFit
            mipmap: true
            Accessible.ignored: true
        }
    }
    RoundedArt {
        id: picture
        anchors.fill: parent
        radius: portrait.radius
        source: portrait.visible ? portrait.host.avatar : ""
        sampleWidth: Math.ceil(width * 2)
    }
}
