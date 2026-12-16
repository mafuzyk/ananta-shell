// Pure policy, shared by new messages, live replacements and rehydration.
// Per-sender matches are exact app names or desktop identifiers. Never compile
// patterns supplied by a profile or use them as commands.
function normalized(value) {
    return String(value || "").trim().normalize("NFC").toLowerCase()
}
function sender(value) {
    return normalized(value).replace(/\.desktop$/, "")
}
function includesSender(csv, item) {
    if (!csv) return false
    const key=sender(item.desktop), name=sender(item.app)
    return String(csv).split(",").some(raw => {
        const next=sender(raw)
        return next!=="" && (next===key || next===name)
    })
}
function includesPhrase(csv, item) {
    if (!csv) return false
    const content=normalized(item.summary)+"\n"+normalized(item.body)
    return String(csv).split(",").map(normalized).some(part=>part && content.includes(part))
}
function timeoutFor(item, setup, raw) {
    const ms=item.level==="low"?(setup.noticeLowMs??3500):
        item.level==="critical"?(setup.noticeCriticalMs??0):(setup.noticeNormalMs??5500)
    const value=Number(raw)
    const result=!setup.noticeIgnoreTimeout && isFinite(value) && value>=0 ?
        Math.min(2147483647, Math.round(value)) : ms
    return result===0 && setup.limitPersistent ? (ms || setup.noticeNormalMs || 5500) : result
}
function evaluate(item, setup, raw, quiet) {
    const blocked=includesSender(setup.blockSenders,item) || includesPhrase(setup.blockPhrases,item)
    const priority=(item.level==="critical" && !!setup.noticeAllowCritical) ||
        includesSender(setup.prioritySenders,item)
    const toast=!blocked && !includesSender(setup.muteSenders,item) && (!quiet || priority)
    const preserve=item.level==="low" ? setup.noticeSaveLow :
        item.level==="critical" ? setup.noticeSaveCritical : setup.noticeSaveNormal
    const history=!blocked && setup.noticeHistory!==false && preserve!==false &&
        !item.transient && !includesSender(setup.privateSenders,item)
    return {toast, history, priority, timeout:timeoutFor(item,setup,raw)}
}

function prepend(item, items, limit, dedupe) {
    const remaining=[],removed=[]
    let repeats=1
    for (const old of items) {
        if (!old) continue
        if (old.id===item.id) {
            repeats=Math.max(repeats,old.repeats || 1)
            continue
        }
        if (dedupe && old.app===item.app && old.desktop===item.desktop &&
                old.summary===item.summary && old.body===item.body && old.level===item.level) {
            repeats+=old.repeats || 1
            removed.push(old)
        } else if (remaining.length>=limit-1) removed.push(old)
        else remaining.push(old)
    }
    return {items:[Object.assign({},item,{repeats})].concat(remaining),removed}
}
