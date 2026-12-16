pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Shapes

// An outlined door and arrow, independent of the installed icon font/subset.
Item {
    id:icon
    required property color ink
    property int size:23
    implicitWidth:size
    implicitHeight:size
    Accessible.ignored:true
    Shape {
        anchors.centerIn:parent
        antialiasing:true
        width:24;height:24
        scale:Math.min(icon.width,icon.height,icon.size)/24
        ShapePath {
            fillColor:"transparent"
            strokeColor:icon.ink
            strokeWidth:2
            capStyle:ShapePath.RoundCap
            joinStyle:ShapePath.RoundJoin
            PathSvg {path:"M13 4 H5 Q3 4 3 6 V18 Q3 20 5 20 H13 M10 12 H21 M16.5 7.5 L21 12 L16.5 16.5"}
        }
    }
}
