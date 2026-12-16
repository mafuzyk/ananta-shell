pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Controls as Controls

Item {
    id: month
    required property var theme
    required property date today
    property date selected: new Date(today.getTime())
    property bool compact: false
    property string weekStarts:"mon"
    readonly property int firstWeekday:weekStarts==="sun"?0:weekStarts==="sat"?6:1
    property var marked: ({})
    property real dayRadius: -1
    property bool tabThroughDays: true
    property date first: new Date(selected.getFullYear(), selected.getMonth(), 1,12)
    readonly property date gridStart: new Date(first.getFullYear(),first.getMonth(),1 - (first.getDay()+7-firstWeekday)%7,12)
    readonly property var locale: I18n.locale
    readonly property int header: compact ? 0 : 43
    readonly property real line: (height - header) / 7
    readonly property real cell: width/7
    signal chosen(date day)
    function name(s: string): string { return s.charAt(0).toUpperCase()+s.slice(1) }
    function stamp(d: date): string { return Qt.formatDate(d,"yyyy-MM-dd") }
    function adjust(n: int): void {
        const max = new Date(first.getFullYear(),first.getMonth()+n+1,0).getDate()
        selected = new Date(first.getFullYear(),first.getMonth()+n,Math.min(max,selected.getDate()),12)
        chosen(selected)
    }
    component Copy: Text {
        font.family:month.theme.family; font.variableAxes:({"wght":530})
        color:month.theme.ink; font.pixelSize:15
        verticalAlignment:Text.AlignVCenter
        textFormat: Text.PlainText
    }
    Copy {
        height:month.header; visible:!month.compact
        font.pixelSize:18;font.variableAxes:({"wght":610})
        text:month.name(month.locale.toString(month.first,"MMMM yyyy"))
    }
    Row {
        anchors.right:parent.right; spacing: 4
        visible:!month.compact
        Repeater {
            model:[-1,1]
            Controls.AbstractButton {
                id: arrow
                required property int modelData
                width:35;height:35
                hoverEnabled:true
                Accessible.name:modelData<0?I18n.t("Mês anterior"):I18n.t("Próximo mês")
                background:Rectangle { radius:20; color:arrow.hovered?month.theme.chip:"transparent";border.width:arrow.visualFocus?1:0;border.color:month.theme.accent }
                contentItem:Copy {
                    font.family:month.theme.symbolFamily; font.features:({"liga":1}); font.pixelSize:22
                    text:arrow.modelData<0?"chevron_left":"chevron_right"
                    horizontalAlignment:Text.AlignHCenter
                }
                onClicked:month.adjust(modelData)
            }
        }
    }
    Grid {
        y:month.header; columns:7
        Repeater {
            model:I18n.weekdays.slice((month.firstWeekday+6)%7).concat(I18n.weekdays.slice(0,(month.firstWeekday+6)%7))
            Copy {
                required property string modelData
                required property int index
                width:month.cell; height:month.line
                horizontalAlignment:Text.AlignHCenter
                font.pixelSize:month.compact ? 12:14; color:(index+month.firstWeekday)%7===0?month.theme.tertiary:month.theme.faint
                text:modelData
            }
        }
        Repeater {
            model:42
            Controls.AbstractButton {
                id: day
                required property int index
                readonly property date d: new Date(month.gridStart.getFullYear(),month.gridStart.getMonth(),month.gridStart.getDate()+index,12)
                readonly property bool selected: month.stamp(d)===month.stamp(month.selected)
                readonly property bool today:month.stamp(d)===month.stamp(month.today)
                width:month.cell; height:month.line
                hoverEnabled:true
                focusPolicy:month.tabThroughDays ? Qt.StrongFocus : Qt.NoFocus
                readonly property bool hasTask:!!month.marked[month.stamp(d)]
                Accessible.name:month.locale.toString(d,I18n.t("dddd, d 'de' MMMM"))+(hasTask?I18n.t(", com compromissos ou tarefas"):"")
                Accessible.selected:selected
                background:Item {
                    Rectangle {
                        anchors.centerIn:parent
                        width:Math.min(day.width,day.height)-1;height:width;radius:month.dayRadius<0?width/2:month.dayRadius
                        color:day.selected?month.theme.accent:day.hovered?Qt.alpha(month.theme.ink,.13):"transparent"
                        border.width:day.visualFocus || day.today&&!day.selected ? 1:0
                        border.color:day.visualFocus && day.selected?month.theme.accentText:month.theme.accent
                    }
                }
                contentItem: Copy {
                    Rectangle {
                        visible:day.hasTask
                        width:4;height:4;radius:2
                        anchors.bottom:parent.bottom;anchors.bottomMargin:2
                        anchors.horizontalCenter:parent.horizontalCenter
                        color:day.selected?month.theme.accentText:month.theme.accent
                    }
                    text:day.d.getDate()
                    horizontalAlignment:Text.AlignHCenter
                    color:day.selected?month.theme.accentText:day.d.getDay()===0?month.theme.tertiary:month.theme.ink
                    opacity:day.d.getMonth()===month.first.getMonth()?1:.38
                    font.pixelSize:month.compact?12:15
                    font.variableAxes:({"wght":day.selected?720:510})
                }
                onClicked:{
                    // The compact widget opens the agenda without unbinding today.
                    if (!month.compact) month.selected=d
                    month.chosen(d)
                }
            }
        }
    }
}
