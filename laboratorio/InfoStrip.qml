pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Controls as Controls

Grid {
    id:strip
    required property var wall
    required property bool timers
    readonly property var theme:wall.theme
    readonly property var desk:wall.desk
    readonly property var stats:wall.stats
    readonly property bool vertical:timers?wall.prefs.timersVertical:wall.prefs.statsVertical
    columns:vertical?1:3;spacing:12
    Repeater {
        model:3
        Rectangle {
            id:metric
            required property int index
            readonly property var timer:strip.desk.timers[index]
            readonly property bool running:!!timer.start
            readonly property bool countdown:strip.timers && index===2
            readonly property string title:(strip.timers?[strip.desk.clock?.pomodoroPhase==="focus"?I18n.t("Foco"):I18n.t("Pausa"),I18n.t("Cronômetro"),I18n.t("Contagem")]:["CPU","RAM",I18n.t("Disco")])[index]
            readonly property real value:index===0?strip.stats.cpu:index===1?strip.stats.memory:strip.stats.disk
            readonly property color tint:strip.wall.varied?[strip.theme.accent,strip.theme.secondary,strip.theme.tertiary][index]:strip.theme.accent
            width:132;height:120;radius:Math.min(30,strip.theme.curve)
            color:index===0?strip.wall.surface:index===1?strip.wall.alternate:strip.wall.warm
            Rectangle {
                x:94;y:12;width:27;height:27;radius:9;rotation:36;color:metric.tint
                Rectangle {anchors.fill:parent;rotation:45;radius:9;color:parent.color}
                DeskLabel {
                    anchors.centerIn:parent;rotation:-36;size:17;theme:strip.theme;color:strip.theme.accentText
                    glyph:strip.timers?metric.running?"pause":metric.timer.finished?"check":"play_arrow":["speed","memory","deployed_code"][metric.index]
                }
            }
            Column {
                x:14;anchors.bottom:parent.bottom;anchors.bottomMargin:metric.countdown?42:15;spacing:1
                DeskLabel {
                    text:strip.timers?metric.timer.finished && metric.index===2?I18n.t("Fim"):strip.desk.time(metric.index):metric.value<0?"–":Math.round(metric.value)+"%"
                    theme:strip.theme;size:strip.timers?21:24;weight:695;color:metric.tint
                    width:103;fontSizeMode:Text.Fit;minimumPixelSize:15
                }
                DeskLabel {theme:strip.theme;text:metric.title;size:14;weight:525}
            }
            MouseArea {
                anchors.fill:parent;cursorShape:Qt.PointingHandCursor
                acceptedButtons:Qt.LeftButton|Qt.RightButton
                Accessible.name:metric.title
                onClicked:e=>{
                    if(strip.timers) strip.desk.modify(metric.index,e.button===Qt.RightButton?"reset":"switch")
                    else strip.wall.show("system")
                }
                onWheel:e=>{
                    if(strip.timers && metric.index!==1) strip.desk.modify(metric.index,e.angleDelta.y>0?"add":"less")
                    else e.accepted=false
                }
                hoverEnabled:true
                Controls.ToolTip.visible:containsMouse && strip.timers
                Controls.ToolTip.delay:640
                Controls.ToolTip.text:I18n.t("Clique para iniciar ou pausar. Clique direito para zerar.")+(metric.index===1?"":I18n.t(" Role para ajustar."))
            }
            Row {
                visible:metric.countdown;x:11;y:82;spacing:4
                Repeater {
                    model:["−1 min","+1 min"]
                    DeskButton {
                        required property int index
                        required property string modelData
                        width:53;height:28;title:modelData;theme:strip.theme
                        onClicked:strip.desk.modify(2,index===0?"less":"add")
                        contentItem:DeskLabel {theme:strip.theme;size:12;text:parent.modelData;horizontalAlignment:Text.AlignHCenter}
                    }
                }
            }
        }
    }
}
