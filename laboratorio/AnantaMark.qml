pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls.impl as Impl

Item {
    id: mark
    required property var theme
    property int edge: 24
    property string label: ""
    property int textSize: 15
    property int weight: 570
    property color ink: theme.ink
    property color tint: theme.accent
    implicitWidth: line.implicitWidth
    implicitHeight: line.implicitHeight

    Row {
        id: line
        spacing: 8
        anchors.centerIn: parent
        Impl.IconImage {
            color: mark.tint
            objectName: "ananta-mark"
            anchors.verticalCenter: parent.verticalCenter
            width: mark.edge
            height: width
            source: visible ? "icons/ananta-symbolic.svg" : ""
            sourceSize: Qt.size(mark.edge*2, mark.edge*2)
            fillMode: Image.PreserveAspectFit
            mipmap: true
            Accessible.ignored: true
        }
        DeskLabel {
            anchors.verticalCenter: parent.verticalCenter
            visible: !!mark.label
            theme: mark.theme
            text: mark.label
            color: mark.ink
            size: mark.textSize
            weight: mark.weight
            Accessible.ignored: true
        }
    }
}
