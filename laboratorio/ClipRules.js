// Only session-local data. No clipboard contents are written by these helpers.
function collect(entries,next,dropped,cfg,now) {
    const limit=Math.min(100,Math.max(1,cfg.clipLimit||30))
    const age=60000*(cfg.clipAge||0)
    const pins=[],rest=[]
    let pinned=false
    for (const row of entries) {
        if (row.key && dropped.includes(row.key)) continue
        if (age && !(row.pinned && cfg.clipKeepPins) && (row.time>now || now-row.time>=age)) continue
        if (next && (next.key?row.key===next.key:row.text===next.text)) {pinned=!!row.pinned;continue}
        ;(row.pinned?pins:rest).push(row)
    }
    if (next && !(next.key && dropped.includes(next.key)))
        (pinned?pins:rest).unshift(Object.assign({},next,{pinned:pinned}))
    return pins.concat(rest).slice(0,limit)
}
function plain(s) {
    return String(s||"").normalize("NFD").replace(/[\u0300-\u036f]/g,"").toLowerCase()
}
function filter(entries,query,kind,imageName) {
    const terms=plain(query).trim().split(/\s+/).filter(Boolean)
    if (!terms.length && kind==="all") return entries
    return entries.filter(row=>{
        if (kind==="pins" && !row.pinned || kind==="text" && row.key || kind==="pictures" && !row.key) return false
        if (!terms.length) return true
        const text=plain(row.key ? [imageName,row.format,row.width+"x"+row.height].join(" "):row.text)
        return terms.every(term=>text.includes(term))
    })
}
function ignore(app,excluded) {
    const names=excluded.map(name=>name.trim().toLowerCase()).filter(Boolean)
    return names.length>0 && (!app || names.includes(app.toLowerCase()))
}

// Confirm a frozen set of opaque ids. A new copy or a pin made while the
// confirmation was visible must survive it. Never duplicate the payload here.
function removal(entries,id) {
    const all=id===null
    const ids=entries.filter(r=>all || r.id===id).map(r=>({id:r.id,pinned:!!r.pinned}))
    return ids.length?{ids:ids,all:all,pins:ids.filter(r=>r.pinned).length}:null
}
function removalIds(request,entries,includePins) {
    if (!request) return []
    const live=new Map(entries.map(row=>[row.id,!!row.pinned]))
    return request.ids.filter(row=>(includePins || !row.pinned) && live.get(row.id)===row.pinned).map(row=>row.id)
}

