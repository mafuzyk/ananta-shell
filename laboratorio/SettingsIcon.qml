pragma ComponentBehavior: Bound
import QtQuick

Item {
    id: box
    required property var skin
    required property var entry
    property bool colored: true
    property bool selected: false
    readonly property bool tile: colored && skin.mac
    readonly property bool nativeIcon: colored && skin.kde && !!entry.icon
    readonly property color tone: entry.tint || skin.accent
    implicitWidth: (skin.mac?18:skin.ubuntu?20:skin.kde?23:21)+skin.zoom*2
    implicitHeight:implicitWidth
    Image {
        id:breeze
        source:box.nativeIcon?box.skin.host.iconUrl(box.entry.icon):""
        visible:status===Image.Ready
        anchors.fill:parent
        sourceSize.width:Math.ceil(box.width*2)
        fillMode:Image.PreserveAspectFit
        asynchronous:true
    }
    Rectangle {
        anchors.fill:parent
        visible:box.tile
        radius:width*.23
        gradient:Gradient {
            GradientStop {position:0;color:Qt.lighter(box.tone,1.22)}
            GradientStop {position:1;color:Qt.darker(box.tone,1.04)}
        }
        border.width:1;border.color:"#15000000"
    }
    DeskLabel {
        anchors.centerIn:parent
        visible:!breeze.visible
        theme:box.skin
        size:Math.round(box.width*(box.tile?.79:1))
        glyph:box.entry.glyph||"settings"
        color:box.tile?"#ffffff":box.colored && !box.skin.ubuntu ?
            (box.skin.dark?Qt.lighter(box.tone,1.38):box.tone):box.skin.ink
    }
}
