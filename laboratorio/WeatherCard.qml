pragma ComponentBehavior: Bound
import QtQuick

Rectangle {
    id:sky
    required property var wall
    readonly property var climate:wall.weather
    readonly property var theme:wall.theme
    readonly property bool tile:wall.prefs.weatherBox==="tile"
    readonly property bool big:height>180
    readonly property bool ready:climate.available
    readonly property var now:climate.data?.current
    radius:Math.min(30,theme.curve);color:wall.surface
    DeskLabel {
        id:degree;theme:sky.theme
        x:sky.tile?0:16;y:sky.tile?67:sky.big?29:11
        width:sky.tile?sky.width:Math.min(implicitWidth,146)
        horizontalAlignment:sky.tile?Text.AlignHCenter:Text.AlignLeft
        text:sky.ready?sky.climate.temperature:I18n.t("Clima");size:sky.tile?23:sky.big?49:42;weight:710;color:sky.theme.accent
    }
    Column {
        visible:!sky.tile;x:sky.big?18:degree.width+28;y:sky.big?96:19;spacing:2
        DeskLabel {theme:sky.theme;text:sky.climate.description;size:sky.big?18:16;width:sky.big?sky.width-33:156;weight:610}
        DeskLabel {theme:sky.theme;text:sky.climate.place;size:14;width:161;color:sky.theme.secondary}
    }
    Item {
        anchors.right:parent.right;anchors.rightMargin:sky.tile?(sky.width-width)/2:16
        y:sky.tile?14:sky.big?35:13;width:sky.big?86:54;height:width
        Repeater {
            model:3
            Rectangle {required property int index;anchors.centerIn:parent;width:parent.width*.84;height:width;radius:width*.35
                rotation:index*30+15;color:sky.theme.accent}
        }
        DeskLabel {theme:sky.theme;anchors.centerIn:parent;glyph:sky.climate.glyph;size:parent.width*.52;color:sky.theme.accentText}
    }
    Rectangle {
        visible:!sky.tile;x:14;width:parent.width-28;height:sky.big?68:35
        anchors.bottom:parent.bottom;anchors.bottomMargin:sky.big?17:10;radius:21;color:sky.wall.inset
        Row {
            anchors.centerIn:parent;spacing:sky.big?17:21
            Repeater {
                model:sky.ready?[["water_drop",sky.now?.relative_humidity_2m+"%"],["air",sky.climate.wind],
                                ["rainy",(sky.climate.data.daily?.precipitation_probability_max?.[0]??0)+"%"]]:[["my_location",I18n.t("Consultar ")+sky.climate.place]]
                Row {
                    required property var modelData
                    spacing:4
                    DeskLabel {theme:sky.theme;glyph:parent.modelData[0];size:sky.big?17:15;anchors.verticalCenter:parent.verticalCenter}
                    DeskLabel {theme:sky.theme;text:parent.modelData[1];size:sky.big||!sky.ready?14:13;weight:570
                        width:Math.min(implicitWidth,sky.width-79);anchors.verticalCenter:parent.verticalCenter}
                }
            }
        }
    }
    MouseArea {anchors.fill:parent;cursorShape:Qt.PointingHandCursor;onClicked:sky.wall.show("weather")}
}
