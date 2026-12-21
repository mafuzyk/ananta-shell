pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Controls as Controls
import "Looks.js" as Looks

// Agenda and calendar share the date, time format and tasks of the Dashboard.
// Only the arrangement, material and anchor belong to the selected style.
Item {
    id: pop
    required property var tools
    readonly property var prefs: tools.prefs
    readonly property var host: tools.host
    readonly property var locale: host.locale
    readonly property date now: host.now
    readonly property string skin: prefs.calendarSkin
    readonly property bool kde: skin === "breeze"
    readonly property bool ubuntu: skin === "yaru"
    readonly property bool win: skin === "fluent"
    readonly property bool mac: skin === "apple"
    readonly property bool split: kde || ubuntu
    readonly property bool atBottom: prefs.barEdge === "bottom"
    readonly property string keyDate: Qt.formatDate(month.selected,"yyyy-MM-dd")
    readonly property bool today: keyDate === Qt.formatDate(now,"yyyy-MM-dd")
    readonly property var tasks: prefs.todos.filter(t=>t.date === keyDate)
    readonly property var schedule: host.agenda
    readonly property var events: schedule ? schedule.forDay(keyDate).map(e=>({
        calendar:true,name:schedule.timeOf(e,keyDate)+"  ·  "+e.title
    })):[]
    onKeyDateChanged:{if (list) list.contentY=0;if (visible && schedule) schedule.show(month.selected)}
    onVisibleChanged:if (visible && schedule) schedule.show(month.selected)
    readonly property string dateTitle: pretty(locale.toString(month.selected,I18n.t("dddd, d 'de' MMMM")))
    DesktopSurface {id:style;theme:pop.tools.theme;name:pop.skin}
    readonly property color surface: Qt.alpha(style.bg,mac?.94:.99)
    readonly property color stroke: style.border
    readonly property int curve: style.metro ? 4 : ubuntu ? 19 : kde ? 7 : mac ? 22 : 9
    readonly property int gap: split ? 0 : 10
    readonly property int monthWidth: ubuntu?348:kde?334:win?362:350
    readonly property int monthHeight: ubuntu?367:kde?338:win?374:334
    readonly property int tasksWidth: split ? (ubuntu?328:250) : monthWidth
    readonly property int tasksHeight: split ? monthHeight : win?191:169
    readonly property int panelW: monthWidth+(split ? tasksWidth : 0)
    readonly property int panelH: monthHeight+(split ? 0 : tasksHeight+gap)
    readonly property real leftInset: inset("left")
    readonly property real topInset: inset("top")
    readonly property real freeW: Math.max(1,width-leftInset-inset("right"))
    readonly property real freeH: Math.max(1,height-topInset-inset("bottom"))
    readonly property real ratio: Math.min(1,freeW/panelW,freeH/panelH)

    function inset(side:string):real {
        return prefs.panelInset(side) + (ubuntu?6:10)
    }
    function pretty(value:string):string {
        return value.charAt(0).toUpperCase()+value.slice(1)
    }
    function move(n:int):void {
        const d=month.selected
        month.selected=new Date(d.getFullYear(),d.getMonth(),d.getDate()+n,12)
    }
    function openDay():void { tools.day(month.selected,tools.output) }
    function key(e:var):void {
        if (e.key===Qt.Key_Escape) tools.dismiss()
        else if (e.key===Qt.Key_Left) move(-1)
        else if (e.key===Qt.Key_Right) move(1)
        else if (e.key===Qt.Key_Up) move(-7)
        else if (e.key===Qt.Key_Down) move(7)
        else if (e.key===Qt.Key_PageUp) month.adjust(-1)
        else if (e.key===Qt.Key_PageDown) month.adjust(1)
        else if (e.key===Qt.Key_Home) month.selected=now
        else if (e.key===Qt.Key_Return || e.key===Qt.Key_Enter) {
            const focused=pop.Window.activeFocusItem
            if (focused?.visualFocus && typeof focused.click === "function") focused.click()
            else openDay()
        } else e.accepted=false
    }


    QtObject {
        id: colorsForDate
        readonly property string family: style.family
        readonly property string symbolFamily: pop.tools.theme.symbolFamily
        readonly property color ink: style.ink
        readonly property color faint: Qt.alpha(ink,.7)
        readonly property color tertiary: pop.mac?(style.dark?"#ff8f98":"#bd3243"):ink
        readonly property color chip: Qt.alpha(ink,.09)
        readonly property color accent: pop.mac && !pop.prefs.dynamicColors ? tertiary : style.link
        readonly property color accentText: Looks.foregroundFor(accent)
    }
    component Label: DeskLabel { theme:colorsForDate; size:14; weight:540 }
    component LinkButton: Controls.AbstractButton {
        id: link
        property string symbol: ""
        property bool flat: false
        padding:0;height:32
        hoverEnabled:true
        focusPolicy:Qt.TabFocus
        background:Rectangle {
            radius:style.metro?2:pop.kde?4:pop.win?6:16
            color:link.hovered?Qt.alpha(colorsForDate.ink,.13):link.flat?"transparent":
                pop.win?style.button:colorsForDate.chip
            border.width:link.visualFocus?2:pop.kde || pop.win?1:0
            border.color:link.visualFocus?colorsForDate.accent:pop.stroke
        }
        contentItem: Row {
            spacing:6
            leftPadding: (link.width-textLabel.implicitWidth-(link.symbol?24:0))/2
            Label { visible:!!link.symbol;glyph:link.symbol;size:18;color:colorsForDate.ink;height:link.height }
            Label { id:textLabel;text:link.text;size:13;weight:605;height:link.height }
        }
    }

    MouseArea { anchors.fill:parent;onClicked:pop.tools.dismiss() }
    Item {
        id: anchor
        readonly property bool anchored: pop.tools.pointerOpen && pop.tools.triggerAnchor.valid
        readonly property var triggerShift: pop.tools.triggerOffsetFor(x, y, width, height, 14)
        transformOrigin: pop.tools.originFor(x, y, width, height,
            pop.prefs.barEdge === "left" ? Item.TopLeft :
            pop.ubuntu ? (pop.atBottom ? Item.Bottom : Item.Top) :
                         (pop.atBottom ? Item.BottomRight : Item.TopRight))
        scale: 1 - .042 * pop.tools.retreat
        transform: Translate {
            x: anchor.anchored ? anchor.triggerShift.x * pop.tools.retreat :
                (pop.prefs.vertical ? (pop.prefs.barEdge === "left" ? -8 : 8) * pop.tools.retreat : 0)
            y: anchor.anchored ? anchor.triggerShift.y * pop.tools.retreat :
                (pop.prefs.vertical ? 0 : (pop.atBottom ? 8 : -8) * pop.tools.retreat)
        }
        width:pop.panelW*pop.ratio;height:pop.panelH*pop.ratio
        x:pop.leftInset+(pop.prefs.barEdge==="left"?0:pop.ubuntu?
            Math.max(0,Math.min(pop.freeW-width,(pop.width-width)/2-pop.leftInset)):pop.freeW-width)
        y:pop.topInset+(pop.atBottom?pop.freeH-height:0)
        Item {
            id: panel
            transformOrigin:Item.TopLeft
            scale:pop.ratio
            width:pop.panelW;height:pop.panelH
            MouseArea {anchors.fill:parent}
            Rectangle {
                visible:pop.split
                anchors.fill:parent;radius:pop.curve;color:pop.surface
                border.width:1;border.color:pop.stroke
                Rectangle {
                    x:pop.tasksWidth;y:13;width:1;height:parent.height-26
                    color:Qt.alpha(colorsForDate.ink,.15)
                }
            }
            Rectangle {
                id: dates
                x:pop.split?pop.tasksWidth:0
                y:pop.win?pop.tasksHeight+pop.gap:0
                width:pop.monthWidth;height:pop.monthHeight
                radius:pop.curve;color:pop.split?"transparent":pop.surface
                border.width:pop.split?0:1;border.color:pop.stroke
                Label {
                    x:20;y:12;height:34;width:parent.width-114
                    text:pop.mac ? pop.pretty(pop.locale.toString(month.selected,I18n.t("ddd, d 'de' MMMM"))).replace(".","") : pop.win ? pop.pretty(pop.locale.toString(pop.now,I18n.t("dddd, d 'de' MMMM"))) :
                          pop.ubuntu ? pop.pretty(pop.locale.toString(pop.now,I18n.t("d 'de' MMMM 'de' yyyy"))) : pop.prefs.minutes(pop.now)
                    size:pop.kde?24:pop.win?14:16;weight:pop.kde?430:610
                    fontSizeMode:Text.HorizontalFit;minimumPixelSize:12
                }
                LinkButton {
                    x:parent.width-81;y:14;width:62
                    text:I18n.t("Hoje");flat:pop.mac
                    onClicked:month.selected=pop.now
                }
                Rectangle {visible:pop.win;y:59;width:parent.width;height:1;color:pop.stroke}
                MonthView {
                    id: month
                    x:18;y:pop.win?71:54;width:parent.width-36;height:parent.height-y-14
                    theme:colorsForDate;today:pop.now
                    dayRadius:pop.kde?4:-1;tabThroughDays:false
                    weekStarts:pop.prefs.setup.weekStarts
                    marked:{
                        if (pop.schedule) return pop.schedule.marks(month.selected)
                        const days={}
                        for (const task of pop.prefs.todos) if (!task.done) days[task.date]=true
                        return days
                    }
                }
            }
            Rectangle {
                id: agenda
                y:pop.mac?pop.monthHeight+pop.gap:0
                width:pop.tasksWidth;height:pop.tasksHeight
                radius:pop.curve;color:pop.split?"transparent":pop.surface
                border.width:pop.split?0:1;border.color:pop.stroke
                Label {
                    x:18;y:14;width:parent.width-36;height:26
                    text:pop.today?I18n.t("Hoje"):pop.dateTitle
                    size:pop.ubuntu?19:16;weight:675
                }
                Label {
                    x:18;y:40;width:parent.width-36;height:20
                    visible:pop.split;color:colorsForDate.faint;size:13
                    text:pop.today?pop.dateTitle:pop.events.length?I18n.n(pop.events.length,"%1 compromisso","%1 compromissos"):I18n.n(pop.tasks.length, "%1 tarefa", "%1 tarefas")
                }
                ListView {
                    id:list
                    x:10;y:pop.split?75:45;width:parent.width-20;height:parent.height-y-56
                    model:pop.events.concat(pop.tasks);spacing:2;clip:true
                    boundsBehavior:Flickable.StopAtBounds
                    Controls.ScrollBar.vertical:Controls.ScrollBar {}
                    delegate:Controls.AbstractButton {
                        id: task
                        required property var modelData
                        width:list.width-5;height:pop.split?42:31
                        hoverEnabled:true
                        focusPolicy:Qt.TabFocus
                        Accessible.name:modelData.name
                        Accessible.checkable:!modelData.calendar;Accessible.checked:!!modelData.done
                        background:Rectangle {
                            radius:pop.kde?4:10
                            color:task.hovered?colorsForDate.chip:"transparent"
                            border.color:colorsForDate.accent;border.width:task.visualFocus?2:0
                        }
                        contentItem:Item {
                            Label {
                                x:5;height:parent.height;size:20
                                glyph:task.modelData.calendar?"schedule":task.modelData.done?"check_circle":"radio_button_unchecked"
                                color:task.modelData.done?colorsForDate.accent:colorsForDate.faint
                            }
                            Label {
                                x:34;width:parent.width-x-5;height:parent.height
                                textFormat:Text.PlainText;text:task.modelData.name;font.strikeout:!!task.modelData.done
                                color:task.modelData.done?colorsForDate.faint:colorsForDate.ink
                            }
                        }
                        onClicked:modelData.calendar?pop.openDay():pop.prefs.toggleTask(modelData.uid)
                    }
                }
                Column {
                    visible:!list.count
                    anchors.centerIn:list;spacing:12
                    Label {visible:pop.split;glyph:"task_alt";size:36;color:colorsForDate.faint;anchors.horizontalCenter:parent.horizontalCenter}
                    Label {text:I18n.t("Nenhuma tarefa para este dia");size:13;color:colorsForDate.faint}
                }
                LinkButton {
                    x:pop.split?18:parent.width-width-15;y:parent.height-47
                    width:pop.split?parent.width-36:145;height:33
                    text:I18n.t("Abrir agenda");symbol:"calendar_month"
                    onClicked:pop.openDay()
                }
            }
        }
    }
}
