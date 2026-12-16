// Strict authorization and all filesystem access stay in launcher_files.py.
function folders(setup) {
    const roots=[]
    for (let i=1;i<=6;i++) {
        const path=setup["searchFolder"+i]
        if (typeof path==="string" && path.length && !roots.includes(path)) roots.push(path)
    }
    return roots
}

function request(text, setup) {
    const raw=String(text || "").trim()
    const direct=raw.startsWith("/")
    const files=direct || setup.searchFiles===true
    const dirs=direct || setup.searchDirectories===true
    if (!(files || dirs) || /^[>:=#]/.test(raw)) return null
    const query=direct ? raw.slice(1).trim() : raw
    // Qt versions differ in Unicode property escapes. Python enforces the
    // exact number of alphanumerics after normalization for all scripts.
    if (query.length>128 || query.replace(/[^A-Za-z0-9\u00c0-\ud7ff\uf900-\uffef]/g,"").length<2) return null
    const roots=folders(setup)
    if (!roots.length) return null
    return {query,folders:roots,files,dirs,hidden:setup.searchHidden===true,
            limit:setup.searchFileLimit ?? 12,depth:setup.searchDepth ?? 5}
}

function rows(items, req, epoch) {
    if (!Array.isArray(items) || !req) return []
    const output=[]
    const seen=new Set()
    for (const item of items) {
        if (output.length>=req.limit) break
        if (!item || !item.name || typeof item.path!=="string" || typeof item.dir!=="boolean" ||
                (item.dir?!req.dirs:!req.files) || seen.has(item.path) ||
                !req.folders.some(root=>item.path.startsWith(root+"/")) ||
                item.path.split("/").some(p=>p===".." || p===".") ||
                item.path.slice(item.path.lastIndexOf("/")+1)!==item.name) continue
        seen.add(item.path)
        output.push({id:"local:"+epoch+":"+output.length,kind:"file",name:item.name,
                     symbol:item.dir?"folder":"description",subtitle:item.subtitle || "",
                     epoch,filePath:item.path})
    }
    return output
}

function selected(item, results, epoch) {
    if (item?.kind!=="file" || item.epoch!==epoch || !item.filePath) return ""
    return results.some(row=>row.epoch===epoch && row.id===item.id && row.filePath===item.filePath)
        ? item.filePath : ""
}

function combine(main, local, limit) {
    if (!local.length) return main
    const last=main.length-1
    const rows=last>=0 && main[last].kind==="web"
        ? main.slice(0,last).concat(local,main[last]) : main.concat(local)
    return rows.slice(0,limit ?? 80)
}
