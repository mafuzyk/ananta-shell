// Observation v1. No native objects or action commands cross this boundary.
function capability(state, reason) {
    return {state:state, reason:reason || ""}
}
function blank(backend,generation,phase,reason) {
    const missing=capability(phase==="starting"?"pending":"unavailable",reason)
    return {version:1,backend:backend,generation:generation,phase:phase,
        outputs:[],spaces:[],windows:[],
        capabilities:{observeOutputs:missing,observeSpaces:missing,observeWindows:missing}}
}
function normalizeOutputs(screens) {
    const items=Array.from(screens || []).filter(s=>s && typeof s.name==="string" && s.name.trim())
    const valid=items.filter(s=>!s.isPlaceholder && !s.placeholder &&
        [s.x,s.y,s.width,s.height].every(Number.isInteger) && s.width>0 && s.height>0 &&
        items.filter(other=>s.name===other.name).length===1)
    return valid.map(s=>({id:s.name,name:s.name,x:s.x,y:s.y,width:s.width,height:s.height,
        scale:Number.isFinite(s.devicePixelRatio) && s.devicePixelRatio>0?s.devicePixelRatio:1}))
}
function scaledOutputs(outputs,hints) {
    return outputs.map(o=>{
        const matches=hints.filter(h=>h?.name===o.name)
        if (matches.length!==1) return o
        const h=matches[0], scale=h.scale, tol=Math.max(1,scale*0.55)
        if (!Number.isFinite(scale) || scale<=0 || h.x!==o.x || h.y!==o.y ||
            !Number.isInteger(h.width) || !Number.isInteger(h.height) ||
            Math.abs(o.width*scale-h.width)>tol || Math.abs(o.height*scale-h.height)>tol) return o
        return Object.assign({},o,{scale})
    })
}
function focusedOutputId(snapshot) {
    if (!snapshot || snapshot.phase!=="ready" || !Array.isArray(snapshot.outputs) || !snapshot.outputs.length)
        return ""
    const validIds=new Set(snapshot.outputs.map(o=>o && o.id).filter(Boolean))
    if (Array.isArray(snapshot.spaces)) {
        const space=snapshot.spaces.find(s=>s && s.focused===true && Array.isArray(s.outputIds) &&
            s.outputIds.length===1 && validIds.has(s.outputIds[0]))
        if (space) return space.outputIds[0]
    }
    if (Array.isArray(snapshot.windows)) {
        const win=snapshot.windows.find(w=>w && w.active===true && Array.isArray(w.outputIds) &&
            w.outputIds.length===1 && validIds.has(w.outputIds[0]))
        if (win) return win.outputIds[0]
    }
    return ""
}
function selectScreen(displays,preferred,focusedId,fallback) {
    const list=Array.from(displays || []).filter(Boolean)
    if (!list.length) return null
    const live=candidate=>{
        if (!candidate) return null
        if (list.includes(candidate)) return candidate
        if (typeof candidate.name==="string" && candidate.name)
            return list.find(s=>s.name===candidate.name) || null
        return null
    }
    return live(preferred) ||
        (focusedId ? list.find(s=>s.name===focusedId) || null : null) ||
        live(fallback) || list[0]
}
function eligible(context,name) {
    return context?.identityValid===true && context.backend===name &&
        ["lab","attached","managed"].includes(context.role) && Number.isInteger(context.generation) &&
        context.generation>0 && context.generation<=2147483647
}
function checked(context,s) {
    const backend=context.backend,generation=context.generation
    const invalid=()=>blank(backend,generation,"detached","invalid-snapshot")
    if (!["hyprland","niri","mangowc","labwc"].includes(backend) || !eligible(context,backend) || !s || s.version!==1 ||
        s.backend!==backend || s.generation!==generation || !["starting","ready","detached"].includes(s.phase))
        return invalid()
    if (s.phase==="detached") return blank(backend,generation,s.phase,"detached")
    const keys=["observeOutputs","observeSpaces","observeWindows"]
    if (!keys.every(k=>["available","unavailable","denied","pending"].includes(s.capabilities?.[k]?.state) &&
        typeof s.capabilities[k].reason==="string" && /^[a-zA-Z0-9_-]{0,96}$/.test(s.capabilities[k].reason)))
        return invalid()
    const id=x=>typeof x==="string" && !!x
    const validList=(items,cap)=>Array.isArray(items) && (!items.length || s.capabilities[cap].state==="available") &&
        items.every(item=>id(item?.id)) && new Set(items.map(item=>item.id)).size===items.length
    const booleans=(x,fields)=>fields.every(k=>typeof x[k]==="boolean")
    if (!validList(s.outputs,keys[0]) || !validList(s.spaces,keys[1]) || !validList(s.windows,keys[2])) return invalid()
    if (!s.outputs.every(o=>context.outputs.some(c=>["id","name","x","y","width","height","scale"].every(k=>c[k]===o[k]))))
        return invalid()
    const known=x=>Array.isArray(x.outputIds) && new Set(x.outputIds).size===x.outputIds.length &&
        x.outputIds.every(k=>s.outputs.some(o=>o.id===k))
    if (!s.spaces.every(w=>known(w) && typeof w.name==="string" && booleans(w,["active","focused","urgent"]) &&
            ["normal","special"].includes(w.kind)) ||
        !s.windows.every(w=>known(w) && typeof w.appId==="string" && typeof w.title==="string" &&
            typeof w.active==="boolean" && (w.spaceId===null || s.spaces.some(p=>p.id===w.spaceId)))) return invalid()
    // Return only fields in the contract, never a native handle or a path
    // accidentally attached by an adapter. Until ready only displays are public.
    const clean=blank(backend,generation,s.phase,"starting")
    clean.outputs=s.outputs.map(o=>({id:o.id,name:o.name,x:o.x,y:o.y,width:o.width,height:o.height,scale:o.scale}))
    for (const key of keys) {
        if (s.phase!=="ready" && key!=="observeOutputs") continue
        const c=s.capabilities[key]
        clean.capabilities[key]=capability(c.state,c.reason)
    }
    if (s.phase==="ready") {
        clean.spaces=s.spaces.map(w=>({id:w.id,name:w.name,outputIds:w.outputIds.slice(),
            active:w.active,focused:w.focused,urgent:w.urgent,kind:w.kind}))
        clean.windows=s.windows.map(w=>{
            const item={id:w.id,appId:w.appId,title:w.title,active:w.active,
                spaceId:w.spaceId,outputIds:w.outputIds.slice()}
            if (w.fullscreen === true) item.fullscreen=true
            return item
        })
    }
    return clean
}
