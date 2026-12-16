pragma ComponentBehavior: Bound
import QtQuick
import Quickshell
import "Agenda.js" as Agenda

Scope {
    id:calendar
    required property var host
    readonly property var prefs:host.profile
    readonly property var cfg:prefs.setup
    readonly property string source:cfg.calendarPath || ""
    readonly property bool permitted:prefs.ready && !!cfg.calendarEvents && source.startsWith("/") &&
        !!host.tools?.services?.desktop && !host.guard.locked && !host.guard.secure &&
        !Quickshell.env("MAFU_NESTED") && host.tools.page!=="lock-preview"
    readonly property string month:Qt.formatDate(host.now,"yyyy-MM")
    readonly property string minute:Qt.formatDateTime(host.now,"yyyy-MM-ddTHH:mm")
    property string lookingAt:""
    readonly property bool browsing:["dashboard","calendar"].includes(host.tools?.page || "")
    readonly property string selected:browsing && lookingAt ? lookingAt:month
    readonly property bool otherMonth:selected!==month
    readonly property string status: {
        if (!cfg.calendarEvents) return ""
        if (!source.startsWith("/")) return I18n.t("Escolha o calendário nos ajustes da agenda.")
        if (!permitted) return I18n.t("Compromissos disponíveis ao entrar na sessão.")
        const view=otherMonth?browsed:today
        if (view.error==="permission") return I18n.t("Sem permissão para ler o calendário.")
        if (view.error==="missing") return I18n.t("Calendário não encontrado.")
        if (view.error) return I18n.t("Não foi possível ler o calendário.")
        return view.partial ? I18n.t("Alguns compromissos não puderam ser lidos.") : ""
    }
    onBrowsingChanged:if (!browsing) lookingAt=""
    function show(date:date):void {
        lookingAt=Qt.formatDate(date,"yyyy-MM")
    }
    function forDay(key:string):var {
        return Agenda.forDate(key.slice(0,7)===month ? today.rows:browsed.rows,key)
    }
    function marks(d:date):var {
        const m=Qt.formatDate(d,"yyyy-MM")
        return Agenda.mark(m===month?today.rows:browsed.rows,prefs.todos,m)
    }
    function timeOf(item:var,key:string):string {
        if (item.allDay || key>item.date) return I18n.t("Dia inteiro")
        if (prefs.use24Hour) return item.start
        return prefs.minutes(new Date(2000,0,1,Number(item.start.slice(0,2)),Number(item.start.slice(3))))
    }
    function refresh():void {today.queue(true);browsed.queue(true)}
    property string lastMinute:""
    property var shown:[]
    function remind():void {
        if (!permitted || !cfg.agendaReminders || !minute || prefs.doNotDisturb) return
        if (lastMinute!==minute) {shown=[];lastMinute=minute}
        const hits=Agenda.due(today.rows,minute,shown)
        if (!hits.length) return
        shown=shown.concat(hits.map(e=>e.id))
        const label=hits.length===1 && cfg.calendarTitles && !cfg.noticePrivate
            ? hits[0].title:I18n.n(hits.length,"%1 compromisso","%1 compromissos")
        host.notices.feedback(I18n.t("Lembrete da agenda"),label)
    }
    onMinuteChanged:Qt.callLater(remind)
    onPermittedChanged:if (!permitted) shown=[]
    Timer {
        interval:(calendar.cfg.calendarRefresh || 15)*60000;repeat:true
        running:calendar.permitted
        onTriggered:calendar.refresh()
    }
    AgendaReader {path:calendar.permitted?calendar.source:"";id:today;period:calendar.month;onRowsChanged:Qt.callLater(calendar.remind)}
    AgendaReader {path:calendar.permitted?calendar.source:"";id:browsed;period:calendar.otherMonth ? calendar.selected:""}
}

