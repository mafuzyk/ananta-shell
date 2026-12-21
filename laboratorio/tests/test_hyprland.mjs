// node --test laboratorio/tests/test_hyprland.mjs — no Qt or desktop required.
import test from "node:test"
import assert from "node:assert/strict"
import {existsSync, readFileSync} from "node:fs"
import {runInNewContext} from "node:vm"

const lib = {}
const src = new URL("../adapters/hyprland/", import.meta.url)
runInNewContext(readFileSync(new URL("Snapshot.js", src), "utf8"), lib, {filename:"Snapshot.js"})
const plain = value => JSON.parse(JSON.stringify(value))
const output = name => ({id:name, name, x:0, y:0, width:1920, height:1080, scale:1})
const context = (fields={}) => ({
    backend:"hyprland", role:"lab", identityValid:true, generation:7,
    outputs:[output("DP-1"), {...output("HDMI-A-1"), x:-1536, width:1536, height:864, scale:1.25}],
    ...fields
})
function models() {
    const left = {name:"DP-1", width:3840}
    const right = {name:"HDMI-A-1"}
    const work = {name:"escrita", id:-1302, monitor:left, active:true}
    const other = {name:"2", id:2, monitor:right, active:true, urgent:true}
    const extra = {name:"special:teste", id:-99, monitor:null}
    const title = "<b>Olá</b> & $(not-a-command)\n🙂"
    const a = {title, address:"0xf00", workspace:work, monitor:left, wayland:{appId:"org.Contas"}}
    const b = {title, address:"0xabc", workspace:other, monitor:right,
        lastIpcObject:{"class":"Calculadora", pid:321, address:"0xabc"}}
    return {monitors:[left, right], workspaces:[work, other, extra], toplevels:[a, b],
        activeToplevel:b, focusedWorkspace:other}
}
const shouldNotRead = new Proxy({}, {get(){ throw Error("native access") }})
function detached(value) {
    assert.equal(value.phase,"detached")
    assert.equal(value.backend,"hyprland")
    assert.deepEqual(plain([value.spaces,value.outputs,value.windows]), [[],[],[]])
    for (const cap of Object.values(value.capabilities)) assert.equal(cap.state,"unavailable")
}

test("editor, wrong backend, bad role, identity or generation never inspect the native models",()=>{
    for (const bad of [null, undefined, {}, context({backend:"jay"}), context({backend:"none"}),
        context({role:"editor"}), context({role:"other"}), context({identityValid:1}),
        ...[0,-1,NaN,Infinity,"7",1.2,2147483648].map(generation=>context({generation}))]) {
        const session = lib.createSession()
        assert.equal(session.accepts(bad),false)
        detached(session.project(bad,shouldNotRead))
        assert.equal(session.perform(bad,7),"stale")
    }
})

test("the approved session never dispatches and never reattaches to a stale peer",()=>{
    for (const role of ["managed","attached","lab"]) {
        for (const change of [{generation:8},{identityValid:false},{backend:"jay"},{role:"editor"}]) {
            const session = lib.createSession()
            const ctx = context({role})
            assert.equal(session.project(ctx,models()).phase,"ready")
            assert.equal(session.perform(ctx,7),"unsupported")
            assert.equal(session.perform(ctx,6),"stale")
            detached(session.project({...ctx,...change},shouldNotRead))
            detached(session.project(ctx,shouldNotRead))
            assert.equal(session.perform(ctx,7),"stale")
        }
    }
})

test("only unambiguous logical outputs survive; malformed and placeholder records are ignored",()=>{
    const session = lib.createSession()
    const ctx = context()
    const [first,second] = ctx.outputs
    ctx.outputs.push({...first},null,output("  "),{...output("TEMP"),isPlaceholder:true},
        {...output("unknown"),id:"elsewhere"},{...output("1"),x:1.1},{...output("2"),y:NaN},
        {...output("3"),scale:Infinity},{...output("4"),width:0},{...output("5"),height:-1})
    const snap = plain(session.project(ctx,models()))
    assert.deepEqual(snap.outputs,[second])
    assert.deepEqual(snap.spaces.map(s=>s.outputIds),[[],["HDMI-A-1"],[]])
    assert.deepEqual(snap.windows.map(w=>w.outputIds),[[],["HDMI-A-1"]])
    assert.equal(snap.capabilities.observeOutputs.state,"available")
})

test("missing optional module, loading and monitor changes have explicit fallback, no leaked client",()=>{
    const session = lib.createSession()
    const ctx = context()
    const native = models()
    for (const value of [session.project(ctx,null,false),
        session.project(context({outputs:[]}),native),
        session.project(ctx,{...native,monitors:[]}),
        session.project(ctx,{...native,monitors:[{name:"OTHER"}]})]) {
        assert.equal(value.phase,"starting")
        assert.equal(value.capabilities.observeWindows.state,"pending")
        assert.equal(value.capabilities.observeSpaces.state,"pending")
        assert.equal(value.windows.length+value.spaces.length,0)
    }
    const absent = session.project(ctx,null,true)
    assert.equal(absent.phase,"ready")
    assert.deepEqual(plain(absent.outputs),ctx.outputs)
    assert.equal(absent.capabilities.observeWindows.state,"unavailable")
    assert.equal(absent.capabilities.observeSpaces.state,"unavailable")
    const empty = {...native,workspaces:[],toplevels:[],activeToplevel:null,focusedWorkspace:null}
    const unconfirmed = session.project(ctx,empty)
    assert.equal(unconfirmed.capabilities.observeSpaces.state,"pending")
    assert.equal(unconfirmed.capabilities.observeWindows.state,"pending")
    assert.equal(unconfirmed.capabilities.observeOutputs.state,"available")
    session.project(ctx,native)
    const ready = session.project(ctx,empty)
    assert.equal(ready.phase,"ready")
    assert.equal(ready.capabilities.observeWindows.state,"available")
    assert.equal(ready.capabilities.observeSpaces.state,"available")
    assert.equal(ready.windows.length,0)
})

test("projection preserves literals and focus, not native IDs, addresses, geometry or references",()=>{
    const ctx = context(), native = models()
    const value = plain(lib.createSession().project(ctx,native))
    assert.equal(value.version,1)
    assert.equal(value.generation,7)
    assert.equal(value.backend,"hyprland")
    assert.equal(value.phase,"ready")
    assert.deepEqual(value.outputs,ctx.outputs)
    assert.deepEqual(Object.keys(value.capabilities).sort(),["observeOutputs","observeSpaces","observeWindows"])
    for (const cap of Object.values(value.capabilities)) assert.deepEqual(cap,{state:"available",reason:""})
    const [work,other,extra] = value.spaces
    const [a,b] = value.windows
    assert.notEqual(a.id,b.id)
    assert.notEqual(work.id,other.id)
    assert.notEqual(work.id,a.id)
    assert.deepEqual(work,{id:work.id,name:"escrita",kind:"normal",outputIds:["DP-1"],
        focused:false,active:true,urgent:false})
    assert.deepEqual(other,{id:other.id,name:"2",kind:"normal",outputIds:["HDMI-A-1"],
        focused:true,active:true,urgent:true})
    assert.equal(extra.kind,"special")
    assert.deepEqual(a,{id:a.id,appId:"org.Contas",title:native.toplevels[0].title,
        spaceId:work.id,outputIds:["DP-1"],active:false})
    assert.deepEqual(b,{id:b.id,appId:"Calculadora",title:a.title,spaceId:other.id,
        outputIds:["HDMI-A-1"],active:true})
    assert.doesNotMatch(JSON.stringify(value),/0xf00|0xabc|321|-1302/)
})

test("identity follows the native object, not order, text, workspace or recycled address",()=>{
    const session = lib.createSession(), ctx = context(), native = models()
    const [left,right] = native.monitors
    const [a,b] = native.toplevels
    const work = native.workspaces[0]
    const first = session.project(ctx,native)
    work.name = "special"
    a.title = "𐐀"
    a.workspace = null
    a.monitor = right
    b.monitor = {...left} // same name, not the live monitor
    b.workspace = {...work}
    native.toplevels.reverse()
    native.workspaces.reverse()
    native.focusedWorkspace = null
    native.activeToplevel = null
    const second = session.project(ctx,native)
    assert.deepEqual(plain(second.windows.map(w=>w.id)),plain(first.windows.map(w=>w.id).reverse()))
    assert.equal(second.spaces.at(-1).id,first.spaces[0].id)
    assert.equal(second.spaces.at(-1).kind,"special")
    assert.equal(second.windows[1].title,"𐐀")
    assert.notEqual(first.windows[0].title,"𐐀")
    assert.deepEqual(plain(second.windows.map(w=>w.outputIds)),[[],["HDMI-A-1"]])
    assert.ok(second.windows.every(w=>w.spaceId===null && !w.active))
    assert.ok(second.spaces.every(s=>!s.focused))
    native.toplevels = [{...a},null,b,b]
    const replaced = session.project(ctx,native)
    assert.equal(replaced.windows.length,2)
    assert.notEqual(replaced.windows[0].id,first.windows[0].id)
    assert.equal(replaced.windows[1].id,first.windows[1].id)
    assert.notEqual(lib.createSession().project(context({generation:8}),native).windows[0].id,
        replaced.windows[0].id)
})

test("an event ahead of openwindow never fabricates a focused ghost or implies IPC readiness",()=>{
    const session = lib.createSession(), ctx = context(), native = models()
    const placeholder = {address:"0xbeef",title:"early",lastIpcObject:{}}
    const hidden = {title:"unmapped",monitor:native.monitors[0],lastIpcObject:{mapped:false}}
    native.activeToplevel = placeholder
    native.focusedWorkspace = null
    native.toplevels.push(placeholder,hidden)
    Object.defineProperty(native,"usingLua",{get(){ throw Error("not a readiness signal") }})
    const pending = session.project(ctx,native)
    assert.equal(pending.windows.length,2)
    assert.ok(pending.windows.every(w=>!w.active))
    assert.ok(pending.spaces.every(s=>!s.focused))
    placeholder.workspace = native.workspaces[0]
    const current = session.project(ctx,native)
    assert.equal(current.windows.length,3)
    assert.equal(current.windows.at(-1).active,true)
    assert.equal(current.windows.at(-1).appId,"")
    assert.deepEqual(plain(current.windows.at(-1).outputIds),[])
})

test("reconnection rehydrates a fresh snapshot, with no old IDs or previous focus",()=>{
    const old = lib.createSession(), ctx = context(), native = models()
    const before = old.project(ctx,native)
    ctx.identityValid = false
    detached(old.project(ctx,shouldNotRead))
    ctx.identityValid = true
    ++ctx.generation
    detached(old.project(ctx,shouldNotRead))
    const next = lib.createSession()
    native.toplevels = [{...native.toplevels[0],title:"fresh"}]
    native.activeToplevel = null
    native.focusedWorkspace = null
    const fresh = next.project(ctx,native)
    assert.equal(fresh.phase,"ready")
    assert.equal(fresh.windows.length,1)
    assert.equal(fresh.windows[0].title,"fresh")
    assert.equal(fresh.windows[0].active,false)
    assert.ok(fresh.spaces.every(s=>!s.focused))
    assert.deepEqual(plain(fresh.spaces.map(s=>s.name)),["escrita","2","special:teste"])
    const previous = [...before.windows,...before.spaces].map(item=>item.id)
    assert.ok([...fresh.windows,...fresh.spaces].every(item=>!previous.includes(item.id)))
    assert.equal(next.perform(ctx,7),"stale")
    assert.equal(next.perform(ctx,8),"unsupported")
})

test("a malformed duplicate cannot make output selection depend on hotplug ordering",()=>{
    const native = models()
    for (const field of ["width","height","x","y","scale"]) {
        const [out,other] = context().outputs
        const bad = {...out,[field]:NaN}
        for (const outputs of [[out,bad,other],[bad,out,other]]) {
            const snap = lib.createSession().project(context({outputs}),native)
            assert.deepEqual(plain(snap.outputs),[other])
            assert.deepEqual(plain(snap.windows[0].outputIds),[])
        }
    }
})

const shared = new URL("../Observation.js",import.meta.url)
const assembled = existsSync(shared)
test("session churn and hotplug" + (assembled ? " through Observation.checked" : " standalone"),()=>{
    // Runs on the isolated branch too. Only an assembled tree contains the shared contract.
    const core = {}
    if (assembled) runInNewContext(readFileSync(shared,"utf8"),core,{filename:"Observation.js"})
    const native = models(), monitors = native.monitors
    const spaces = native.workspaces = Array.from({length:12},(_,i)=>({
        name:["work "+i,"special:"+i,String(i)][i%3],monitor:monitors[i%2],active:i<2,urgent:i===4
    }))
    function client(i) {
        const workspace = spaces[i%spaces.length]
        return {wayland:{appId:"test"},title:"duplicate",monitor:workspace.monitor,workspace}
    }
    const clients = native.toplevels = Array.from({length:24},(_,i)=>client(i))
    const ids = new Set(), seen = new WeakMap()
    for (let generation=1;generation<=8;++generation) {
        const session = lib.createSession(), ctx = context({generation}), screens = ctx.outputs
        function check(s,phase) {
            assert.equal(s.phase,phase)
            if (!assembled) return
            const clean = plain(core.checked(ctx,s))
            assert.equal(clean.phase,phase)
            if (phase==="ready") assert.deepEqual(clean,plain(s))
            else assert.deepEqual([clean.outputs,clean.spaces,clean.windows],[plain(s.outputs),[],[]])
        }
        check(session.project(ctx,null),"starting")
        check(session.project(ctx,null,true),"ready")
        for (let i=0;i<192;++i) {
            ctx.outputs = i%31===0 ? [] : i%13===0 ? [screens[0]] : screens
            if (i%3===0) clients.unshift(clients.pop())
            if (i%7===0) clients[i%clients.length] = client(i)
            if (i%11===0) clients.reverse()
            if (i%5===0) spaces.reverse()
            native.activeToplevel = i%4===0 ? null : clients[5]
            native.focusedWorkspace = i%4===0 ? null : spaces[2]
            clients[4].workspace = spaces[7]
            clients[4].monitor = spaces[7].monitor
            clients[7].title = "changed "+i
            const snap = session.project(ctx,native)
            check(snap,ctx.outputs.length ? "ready" : "starting")
            if (!ctx.outputs.length) continue
            assert.equal(snap.windows.length,clients.length)
            assert.equal(snap.spaces.filter(s=>s.focused).length,native.focusedWorkspace ? 1 : 0)
            snap.windows.forEach((w,j)=>{
                const obj = clients[j], old = seen.get(obj)
                if (old?.generation===generation) assert.equal(w.id,old.id)
                else {
                    assert.ok(!ids.has(w.id))
                    ids.add(w.id)
                    seen.set(obj,{generation,id:w.id})
                }
                assert.equal(w.title,obj.title)
                assert.equal(w.active,obj===native.activeToplevel)
                assert.equal(w.spaceId,snap.spaces[spaces.indexOf(obj.workspace)].id)
                assert.equal(w.outputIds.length,ctx.outputs.some(o=>o.name===obj.monitor.name)?1:0)
            })
        }
        ctx.identityValid = false
        check(session.project(ctx,shouldNotRead),"detached")
        ctx.identityValid = true
        check(session.project(ctx,shouldNotRead),"detached")
    }
    assert.equal(ids.size,408)
})

test("a complete removal releases native identities, pending monitor samples do not",()=>{
    const session = lib.createSession(), ctx = context(), src = models()
    const a = session.project(ctx,src)
    session.project({...ctx,outputs:[]},src)
    const b = session.project(ctx,src)
    assert.equal(a.windows[0].id,b.windows[0].id)
    assert.equal(a.spaces[0].id,b.spaces[0].id)
    const removed = session.project(ctx,{...src,toplevels:[],workspaces:[]})
    assert.equal(removed.windows.length+removed.spaces.length,0)
    const c = session.project(ctx,src)
    assert.notEqual(a.windows[0].id,c.windows[0].id)
    assert.notEqual(a.spaces[0].id,c.spaces[0].id)
    assert.equal(c.windows[0].spaceId,c.spaces[0].id)
})

test("workspace selectors stay behind verified opaque IDs and expire with their object",()=>{
    const model=lib.createSession(), ctx=context({hyprlandDesktop:true}), source=models()
    source.monitors.forEach((m,i)=>m.id=i)
    const s=model.project(ctx,source), key=s.spaces[0].id
    const choose=(id=key,c=ctx,g=7)=>plain(model.target(c,source,id,g))
    assert.deepEqual(choose(),{id:-1302,name:"escrita",monitor:"DP-1",monitorID:0,address:""})
    source.workspaces[0].id=-1
    source.workspaces[0].lastIpcObject={id:-1302,name:"escrita",address:"0x1102",monitorID:0}
    assert.equal(choose().id,-1302)
    assert.equal(choose().address,"0x1102")
    source.workspaces[0].lastIpcObject.id=null
    assert.equal(choose().id,null)
    source.workspaces[0].lastIpcObject.address=""
    assert.equal(choose(),null)
    source.workspaces[0].lastIpcObject.id=-1302
    source.workspaces[0].lastIpcObject.monitorID=1
    assert.equal(choose(),null)
    source.workspaces[0].lastIpcObject.monitorID=0
    assert.equal(choose(s.spaces[1].id).id,2)
    assert.equal(choose(s.spaces[2].id),null)
    for (const selector of ["escrita","1","-1302","",s.windows[0].id]) assert.equal(choose(selector),null)
    for (const state of [{role:"editor"},{role:"managed"},{identityValid:false},{hyprlandDesktop:false}])
        assert.equal(choose(key,{...ctx,...state}),null)
    assert.equal(choose(key,ctx,8),null)
    source.workspaces[0]={...source.workspaces[0]}
    assert.equal(choose(),null)
    const next=model.project(ctx,source)
    assert.notEqual(key,next.spaces[0].id)
    assert.equal(choose(),null)
    source.workspaces[0].monitor=null
    assert.equal(choose(next.spaces[0].id),null)
    model.project({...ctx,identityValid:false},null)
    assert.equal(choose(next.spaces[1].id),null)
})

test("focus targets stay private, disambiguate same-name windows and retire on owner reuse",()=>{
    const m=lib.createSession(), ctx=context({hyprlandDesktop:true}), source=models()
    const [a,b]=source.toplevels
    for (const [i,w] of [a,b].entries()) {
        w.title="Equal"; w.wayland={appId:"org.Generic"}
        w.lastIpcObject={address:w.address,pid:400,stableId:"slot"+i,mapped:true,hidden:false,focusHistoryID:1-i}
    }
    const snap=m.project(ctx,source), [x,y]=snap.windows
    const fields=(c=ctx,e=7)=>m.windowTargets(c,source,e)
    assert.deepEqual([...fields().keys()],[y.id,x.id])
    assert.deepEqual(plain(fields().get(x.id)),{address:"0xf00",pid:400,stable:"slot0"})
    assert.ok(!JSON.stringify(snap).includes("0xf00"))
    for (const off of [{identityValid:false},{hyprlandDesktop:false},{role:"editor"},{role:"managed"}])
        assert.equal(fields({...ctx,...off}).size,0)
    assert.equal(fields(ctx,6).size,0)
    b.lastIpcObject.hidden=true
    assert.deepEqual([...fields().keys()],[x.id])
    b.lastIpcObject.hidden=false
    b.title="Another"
    assert.equal(m.project(ctx,source).windows[1].id,y.id)
    b.lastIpcObject.stableId="different"
    assert.notEqual(m.project(ctx,source).windows[1].id,y.id)
    assert.ok(!fields().has(y.id))
    b.lastIpcObject.address=a.lastIpcObject.address
    assert.equal(fields().size,0)
    m.project({...ctx,identityValid:false},null)
    assert.equal(fields().size,0)
})

test("openwindow stays inert until j/clients fills the same native object",()=>{
    const m=lib.createSession(), ctx=context({hyprlandDesktop:true}), source=models()
    const [win]=source.toplevels
    win.address="f00" // HyprlandToplevel.address is bare hex; j/clients uses 0x.
    win.lastIpcObject={}
    source.toplevels=[win]
    const [before]=m.project(ctx,source).windows
    const drops={}
    assert.equal(m.windowTargets(ctx,source,7,drops).size,0)
    assert.deepEqual(drops,{"missing-address":1})
    win.lastIpcObject={address:"0xf00",pid:100,mapped:true,hidden:false,stableId:"b"}
    const [after]=m.project(ctx,source).windows
    assert.equal(after.id,before.id)
    assert.deepEqual([...m.windowTargets(ctx,source,7).keys()],[after.id])
    win.lastIpcObject.pid=201
    assert.notEqual(m.project(ctx,source).windows[0].id,after.id)
    assert.equal(m.windowTargets(ctx,source,7).has(after.id),false)
})

test("diagnostics report one categorical rejection per dropped client without client data",()=>{
    const m=lib.createSession(), ctx=context({hyprlandDesktop:true}), source=models()
    const row={address:"0xaaa",pid:400,mapped:true,hidden:false,stableId:"private"}
    const win=source.toplevels[0]
    const variants=[{}, {}, {address:""}, {address:"0x1",pid:0}, {address:"0x2",hidden:true},
        {address:"0x3",stableId:123}, {address:"0x4",mapped:false}, {address:"0x5"}]
    source.toplevels=variants.map(changes=>({...win,lastIpcObject:{...row,...changes}}))
    m.project(ctx,source)
    const counts={}
    assert.equal(m.windowTargets(ctx,source,7,counts).size,1)
    assert.deepEqual(counts,{"duplicate-address":2,"missing-address":1,pid:1,hidden:1,"stable-id":1,unobserved:1})
})

test("0.57 workspace addresses follow their typed target, including a renamed workspace",()=>{
    const m=lib.createSession(),ctx=context({hyprlandDesktop:true}),source=models()
    const work=source.workspaces[0]
    work.id=-1
    source.monitors[0].id=0
    const row=work.lastIpcObject={name:"escrita",address:"meus textos",type:"normal",monitor:"DP-1",monitorID:0}
    const choose=()=>m.target(ctx,source,m.project(ctx,source).spaces[0].id,7)
    assert.deepEqual(plain(choose()),{id:null,name:"escrita",address:"meus textos",monitor:"DP-1",monitorID:0})
    row.type="special"
    assert.equal(choose(),null)
    row.type="normal"
    for (const addr of ["special:chat","", "0x0", "1","-1","escrita\n"]) {
        row.address=addr
        assert.equal(choose(),null)
    }
    row.id=2
    row.address="2"
    assert.equal(choose().id,2)
    row.address="3"
    assert.equal(choose(),null)
})

test("special workspaces with ordinary display names are never window or area targets",()=>{
    const m=lib.createSession(), ctx=context({hyprlandDesktop:true}), source=models()
    const [a,b]=source.toplevels
    for (const w of [a,b]) {
        w.lastIpcObject={address:w.address,pid:321,mapped:true,hidden:false}
    }
    a.workspace.lastIpcObject={type:"special",address:"special:notes"}
    b.lastIpcObject.workspace={type:"special",name:"2"}
    const snapshot=m.project(ctx,source), drops={}
    assert.equal(snapshot.spaces[0].kind,"special")
    assert.equal(m.windowTargets(ctx,source,7,drops).size,0)
    assert.deepEqual(drops,{special:2})
    assert.equal(m.target(ctx,source,snapshot.spaces[0].id,7),null)
})

test("desktop break reminders distinguish fullscreen from maximized",()=>{
    const ctx=context(), native=models(), state=lib.createSession()
    for (const [mode,full] of [[1,false],[2,true],[3,true],[0,false],["2",false]]) {
        native.activeToplevel.lastIpcObject.fullscreen=mode
        const row=state.project(ctx,native).windows.find(w=>w.active)
        assert.equal(row.fullscreen===true,full)
    }
    native.toplevels[0].wayland.fullscreen=true
    assert.equal(state.project(ctx,native).windows[0].fullscreen,true)
})

test("fullscreen belongs to the visible workspace on each output, independent of focus and wallpaper",()=>{
    const shell=readFileSync(new URL("../shell.qml",import.meta.url),"utf8")
    const binding=shell.match(/readonly property bool fullscreen:\s*([\s\S]*?)\n\s*PanelWindow\s*\{/)
    assert.ok(binding,"monitor fullscreen binding missing")
    const ctx=context(), native=models(), state=lib.createSession()
    const observation={canUseJay:false}
    const desktop={windows:[]}
    const flags=()=>ctx.outputs.map(modelData=>runInNewContext(binding[1],{
        observation, desktop, monitor:{modelData}
    }))
    function project() {
        observation.snapshot=state.project(ctx,native)
        return flags()
    }
    // The right output has focus; the fullscreen client is on the left.
    native.toplevels[0].wayland.fullscreen=true
    native.activeToplevel.lastIpcObject.fullscreen=1
    assert.deepEqual(project(),[true,false])
    native.activeToplevel.lastIpcObject.fullscreen=2
    assert.deepEqual(project(),[true,true])
    native.workspaces[0].active=false
    assert.deepEqual(project(),[false,true])
    native.activeToplevel.lastIpcObject.mapped=false
    assert.deepEqual(project(),[false,false])
    observation.canUseJay=true
    desktop.windows=[{fullscreen:true,screens:[ctx.outputs[1]]}]
    assert.deepEqual(flags(),[false,true])
    desktop.windows[0].fullscreen=false
    assert.deepEqual(flags(),[false,false])
})

test("compositor editor and session adapter registry are decoupled from Jay naming",()=>{
    const root=new URL("../",import.meta.url)
    const session=readFileSync(new URL("SessionContext.qml",root),"utf8")
    const registry=session.match(/readonly property var adapterRegistry:\s*\(\{([\s\S]*?)\}\)/)
    assert.ok(registry,"adapterRegistry missing")
    assert.match(registry[1],/\bhyprland\s*:\s*"adapters\/hyprland\/Adapter\.qml"/)
    assert.doesNotMatch(registry[1],/\bjay\s*:/i)
    assert.match(session,/adapterRegistry\[data\.backend\]/)
    assert.equal(existsSync(new URL("adapters/jay/Adapter.qml",root)),false)
    assert.equal(existsSync(new URL("CompositorSettings.qml",root)),true)
    assert.equal(existsSync(new URL("SettingsCompositor.qml",root)),true)
    assert.equal(existsSync(new URL("JaySettings.qml",root)),false)
    assert.equal(existsSync(new URL("SettingsJay.qml",root)),false)
})
