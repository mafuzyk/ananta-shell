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
        (context.backend==="hyprland" && context.role==="attached" && context.hyprlandDesktop===true && attached===true) ||
        (["niri","mangowc","labwc"].includes(context.backend) && context.portableDesktop===true &&
         context.role==="attached" && attached===true)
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
    if (!Array.isArray(keys) || !keys.length || !Number.isInteger(step) || !step) return from
    const status=states || {}
    const n=keys.length
    let pos=Number.isInteger(from) && from>=0 && from<n ? from : (step>0?-1:n)
    for (let i=0;i<n;i++) {
        pos=((pos+step)%n+n)%n
        if (enabled(status[keys[pos]])) return pos
    }
    return -1
}
function columnCount(columns) {
    return Number.isInteger(columns) && columns>1 ? columns : 1
}
// Closest enabled slot in one row to the original column; ties prefer the left.
function closest(keys,states,row,columns,column) {
    const start=row*columns
    const end=Math.min(start+columns,keys.length)
    let best=-1
    let distance=Infinity
    for (let i=start;i<end;i++) {
        if (!enabled(states[keys[i]])) continue
        const d=Math.abs(i-start-column)
        if (d<distance) {distance=d;best=i}
    }
    return best
}
// Vertical grid step: next/previous row, preferring the original column,
// then the closest enabled option in that row. Rows wrap around.
function moveVertical(keys,states,from,direction,columns) {
    if (!Array.isArray(keys) || !keys.length || !Number.isInteger(direction) || !direction) return from
    const status=states || {}
    const n=keys.length
    const cols=columnCount(columns)
    const dir=direction>0?1:-1
    if (cols===1) return move(keys,status,from,dir)
    const valid=Number.isInteger(from) && from>=0 && from<n
    const rows=Math.ceil(n/cols)
    const row=valid?Math.floor(from/cols):(dir>0?-1:rows)
    const column=valid?from%cols:0
    for (let step=1;step<=rows;step++) {
        const found=closest(keys,status,((row+dir*step)%rows+rows)%rows,cols,column)
        if (found>=0) return found
    }
    return -1
}
// Keep a valid enabled selection; otherwise pick the nearest enabled option
// without activating anything, or -1 when no action is available.
function reconcile(keys,states,index,columns) {
    if (!Array.isArray(keys) || !keys.length) return -1
    const status=states || {}
    const n=keys.length
    if (Number.isInteger(index) && index>=0 && index<n && enabled(status[keys[index]])) return index
    if (!Number.isInteger(index) || index<0) return keys.findIndex(k=>enabled(status[k]))
    const cols=columnCount(columns)
    const anchor=Math.min(index,n-1)
    const rows=Math.ceil(n/cols)
    const row=Math.floor(anchor/cols)
    const column=anchor%cols
    const own=closest(keys,status,row,cols,column)
    if (own>=0) return own
    for (let step=1;step<rows;step++) {
        const found=closest(keys,status,(row+step)%rows,cols,column)
        if (found>=0) return found
    }
    return -1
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

