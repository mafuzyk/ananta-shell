function stamp(date) {
    return String(date.getFullYear()).padStart(4,"0")+"-"+("0"+(date.getMonth()+1)).slice(-2)+"-"+("0"+date.getDate()).slice(-2)
}
function range(month) {
    if (!/^[1-9]\d{3}-(0[1-9]|1[0-2])$/.test(month)) return []
    const year=Number(month.slice(0,4)),n=Number(month.slice(5))
    return [stamp(new Date(year,n-1,-6,12)),stamp(new Date(year,n,7,12))]
}
function forDate(events,day) {
    return events.filter(e=>e.date<=day && (e.lastDate || e.date)>=day)
}
function mark(events,tasks,month) {
    const days={}
    for (const t of tasks) if (!t.done) days[t.date]=true
    const window=range(month)
    if (!window.length || !events.length) return days
    const first=new Date(Number(month.slice(0,4)),Number(month.slice(5))-1,-6,12)
    const spans=[]
    for (const e of events) {
        if (!e.lastDate || e.lastDate===e.date) days[e.date]=true
        else spans.push(e)
    }
    if (spans.length) {
        for (let i=0;i<45;i++) {
            const date=stamp(first)
            if (date>window[1]) break
            if (spans.some(e=>e.date<=date && date<=e.lastDate)) days[date]=true
            first.setDate(first.getDate()+1)
        }
    }
    return days
}
function due(events,minute,shown) {
    const seen=new Set(shown)
    return events.filter(e=>{
        if (!minute || e.alarm!==minute || seen.has(e.id)) return false
        seen.add(e.id)
        return true
    })
}
