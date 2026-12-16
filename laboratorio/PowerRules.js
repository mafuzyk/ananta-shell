// Fixed event IDs. Neither a look nor an IPC message can supply an executable.
const actions=["lock","logout","suspend","hibernate","reboot","poweroff"]
const defaults=["lock","suspend","logout","hibernate","reboot","poweroff"]
const symbols={lock:"lock",logout:"logout",suspend:"nightlight",hibernate:"storage",
               reboot:"restart_alt",poweroff:"power_settings_new"}

function order(input) {
    const out=[]
    if (Array.isArray(input)) for (const k of input) {
        if (actions.includes(k) && !out.includes(k)) out.push(k)
    }
    return out.length?out:defaults.slice()
}
function systemAction(key) {return actions.indexOf(key)>=2}
function sleeping(key) {return key==="suspend" || key==="hibernate"}
// Each Can* call is independent. A missing hibernation method must not
// disable a confirmed reboot. The helper checks again before dispatch.
function readCapabilities(reply,code,signal) {
    if (signal || !reply || !reply.available || typeof reply.available!=="object") return null
    const complete=code===0 && reply.ok===true && !reply.reason
    const partial=code===1 && reply.ok===false &&
        ["unavailable","timeout","protocol","error"].includes(reply.reason)
    if (!complete && !partial) return null
    const result={}
    for (const key of actions.filter(systemAction)) {
        const value=reply.available[key]
        if (!["yes","challenge","no","na"].includes(value)) return null
        result[key]=value
    }
    return result
}
function validSession(context,nested,waylandSocket,attached) {
    if (!context || !context.identityValid || nested || waylandSocket) return false
    return (context.backend==="jay" && context.role==="managed" && context.canUseJay===true) ||
        (context.backend==="hyprland" && context.role==="attached" && context.hyprlandDesktop===true && attached===true)
}
function availability(id,session,capabilities,hasLock,canLogout,lockFirst) {
    if (!session || !actions.includes(id)) return "blocked"
    if (id==="lock") return hasLock?"yes":"no-lock"
    if (id==="logout") return canLogout?"yes":"na"
    const status=capabilities?.[id]
    if (status==="no") return "no"
    if (status!=="yes" && status!=="challenge") return "na"
    if (sleeping(id) && lockFirst && !hasLock) return "no-lock"
    return status
}
function enabled(value) {return value==="yes" || value==="challenge"}
function initial(keys,preferred,states) {
    const selected=keys.indexOf(preferred)
    if (selected>=0 && enabled(states[preferred])) return selected
    return keys.findIndex(k=>enabled(states[k]))
}
function move(keys,states,from,step) {
    if (!keys.length || !Number.isInteger(step) || !step) return from
    const n=keys.length
    let pos=from
    for (let i=0;i<n;i++) {
        pos=((pos+step)%n+n)%n
        if (enabled(states[keys[pos]])) return pos
    }
    return from
}
function hold(value) {
    return Number.isInteger(value) && value>=0 && value<=3000 ? value : 500
}
function authorised(key,menu,states,pressed,epoch,current,lockFirst,guard) {
    if (!systemAction(key) || !menu.includes(key) || !enabled(states[key]) ||
        pressed!==true || !Number.isInteger(epoch) || epoch<=0 || epoch!==current || !guard) return false
    if (sleeping(key) && lockFirst) return guard.locked===true && guard.secure===true
    return !guard.locked && !guard.secure
}

