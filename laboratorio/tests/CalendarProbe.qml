pragma ComponentBehavior: Bound
import QtQuick
import Quickshell
import "Agenda.js" as Agenda

Item {
    id:probe
    required property var tools
    required property bool saving
    signal fail(string reason)
    signal passed()
    signal snapshot(string name)
    property int step:0
    property int tries:0
    property int index:0
    readonly property var styles:["breeze","fluent","apple","yaru"]
    readonly property var prefs:tools.prefs
    AgendaService { id:policy;host:probe.tools.host }
    AgendaReader { id:reader;period:"2026-12";path:Quickshell.shellPath("events.ics") }
    QtObject {
        id:fakeHost
        readonly property var locale:I18n.locale
        readonly property date now:probe.tools.host.now
        readonly property var agenda:source
    }
    QtObject {
        id:source
        readonly property string status:""
        function marks(d:date):var {return Agenda.mark(reader.rows,probe.prefs.todos,Qt.formatDate(d,"yyyy-MM"))}
        function show(d:date):void {reader.period=Qt.formatDate(d,"yyyy-MM")}
        function forDay(d:string):var {return Agenda.forDate(reader.rows,d)}
        function timeOf(e:var,d:string):string {return policy.timeOf(e,d)}
    }
    QtObject {
        id:control
        readonly property var host:fakeHost
        readonly property var theme:probe.tools.theme
        readonly property real retreat:0
        readonly property bool pointerOpen:false
        function triggerOffsetFor() { return {x:0,y:0} }
        function originFor(x,y,w,h,fallback) { return fallback }
        readonly property var prefs:probe.prefs
        readonly property var output:probe.tools.output
        property string last:""
        function day(d:date,screen:var):void {last=Agenda.stamp(d)}
        function dismiss():void {last="dismiss"}
    }
    CalendarFlyout { id:panel;tools:control;anchors.fill:parent }
    Timer {
        interval:123;repeat:true;running:true
        onTriggered: {
            if (probe.saving) return
            if (reader.error || policy.permitted || ++probe.tries>64) return probe.fail("calendar "+reader.error)
            switch(probe.step) {
            case 0:
                if (!reader.rows.length) return
                if (reader.rows.length!==4 || !source.marks(fakeHost.now)["2026-12-27"]) return probe.fail("recurrence")
                probe.prefs.calendarTheme=probe.styles[probe.index]
                probe.prefs.barEdge="top"
                break
            case 1:
                if (panel.events.length!==2 || !panel.events.some(e=>e.name.includes("João Pessoa")) ||
                    !panel.events.some(e=>e.name.includes("piano"))) return probe.fail("calendar rows "+panel.keyDate)
                probe.snapshot("agenda-"+panel.skin)
                break
            case 2:
                panel.key({key:Qt.Key_Right})
                if (panel.events.length || panel.keyDate!=="2026-12-14") return probe.fail("exclusive end")
                panel.key({key:Qt.Key_Left})
                panel.key({key:Qt.Key_Down})
                if (panel.events.length!==1 || panel.keyDate!=="2026-12-20") return probe.fail("weekly event")
                panel.key({key:Qt.Key_Home})
                if (++probe.index<probe.styles.length) {
                    probe.prefs.calendarTheme=probe.styles[probe.index]
                    probe.step=1
                    return
                }
                panel.openDay()
                if (control.last!=="2026-12-13") return probe.fail("dashboard route")
                panel.key({key:Qt.Key_PageUp})
                break
            case 3:
                if (reader.period!=="2026-11" || panel.events.length) return probe.fail("calendar month")
                panel.key({key:Qt.Key_Home})
                break
            case 4:
                if (!reader.rows.length) return
                if (reader.period!=="2026-12" || panel.events.length!==2) return probe.fail("month reload")
                reader.path=""
                if (reader.rows.length || panel.events.length) return probe.fail("calendar clear")
                stop()
                probe.passed()
                return
            }
            ++probe.step
        }
    }
}

