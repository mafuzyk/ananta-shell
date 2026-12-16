pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls as Controls

Rectangle {
    id:world
    required property var wall
    readonly property var theme:wall.theme
    readonly property var desk:wall.desk
    readonly property bool twelve:!wall.prefs.use24Hour
    radius:Math.min(30,theme.curve)
    color:wall.surface
    DeskButton {
        x:8;y:8;height:37;width:160;bare:true;theme:world.theme
        text:world.wall.weather.place.slice(0,16);title:I18n.t("Mudar cidade");glyph:"my_location";glyphSize:19
        onClicked:world.wall.show("weather")
    }
    DeskButton {anchors.right:parent.right;anchors.rightMargin:13;y:11;width:32;height:32;theme:world.theme;glyph:"settings";glyphSize:17;title:I18n.t("Escolher fusos");onClicked:world.wall.host.tools.zones(0,world.wall.output)}
    DeskLabel {
        theme:world.theme;text:world.wall.prefs.minutes(world.wall.now)
        width:244;height:55;y:47;anchors.horizontalCenter:parent.horizontalCenter
        weight:700;size:world.twelve?42:48;color:world.theme.accent
        horizontalAlignment:Text.AlignHCenter
    }
    DeskLabel {
        theme:world.theme;anchors.horizontalCenter:parent.horizontalCenter;y:101;size:13
        text:world.wall.title(world.wall.host.locale.toString(world.wall.now,I18n.t("dddd, d 'de' MMMM")))
        color:world.theme.faint
    }
    Grid {
        columns:2;x:13;y:128;spacing:5
        Repeater {
            model:world.desk.cities
            Controls.AbstractButton {
                id:zone
                required property var modelData
                required property int index
                width:122;height:53;padding:0;hoverEnabled:true
                readonly property color fg:index===0?world.theme.accentText:world.theme.ink
                background:Rectangle {radius:16;color:zone.index===0?world.theme.accent:zone.hovered?world.wall.inset:Qt.alpha(world.theme.accent,.12)}
                Accessible.name:modelData.city+" "+(world.twelve?modelData.short:modelData.hour)
                contentItem:Item {
                    DeskLabel {x:9;y:7;width:59;size:11;weight:620;text:zone.modelData.city;theme:world.theme;color:zone.fg}
                    DeskLabel {anchors.right:parent.right;anchors.rightMargin:8;y:8;size:9;text:zone.modelData.offset;theme:world.theme;color:Qt.alpha(zone.fg,.75)}
                    DeskLabel {x:9;y:20;size:world.twelve?15:18;weight:690;text:world.twelve?zone.modelData.short:zone.modelData.hour;theme:world.theme;color:zone.fg}
                    DeskLabel {x:95;y:24;glyph:zone.modelData.day?"sunny":"nightlight";size:14;theme:world.theme;color:zone.fg}
                }
                onClicked:world.wall.host.tools.zones(index,world.wall.output)
                HoverHandler {cursorShape:Qt.PointingHandCursor}
            }
        }
    }
}
