// Synthetic compositor data only. No selected display, IPC or native actions.
import test from "node:test"
import assert from "node:assert/strict"
import {readFileSync} from "node:fs"
import {runInNewContext} from "node:vm"
function load(file) {
    const scope={}
    runInNewContext(readFileSync(new URL("../"+file,import.meta.url),"utf8"),scope,{filename:file})
    return scope
}
const obs=load("Observation.js")
const snapshot=load("adapters/hyprland/Snapshot.js")
const left={name:"left",x:-1920,y:0,width:1920,height:1080,devicePixelRatio:1}
const right={name:"right",x:0,y:0,width:1280,height:720,devicePixelRatio:1.5}
const outputs=obs.normalizeOutputs([left,right])
const ctx={backend:"hyprland",role:"lab",generation:1,identityValid:true,outputs}
const plain=value=>JSON.parse(JSON.stringify(value))
const monitors=()=>[{name:"left"},{name:"right"}]
const space=(name,monitor,extra={})=>({name,monitor,active:true,...extra})
function win(title,appId,workspace,monitor,extra={}) {
    return {title,workspace,monitor,wayland:{appId},...extra}
}
function native() {
    const [leftMonitor,rightMonitor]=monitors()
    const one=space("1",leftMonitor)
    const two=space("Named",rightMonitor)
    const a=win("<tag> & $literal","fixture",one,leftMonitor)
    const b=win("second","other",two,rightMonitor)
    return {monitors:[leftMonitor,rightMonitor],workspaces:[one,two],toplevels:[a,b],
        activeToplevel:null,focusedWorkspace:null,one,two,a,b,
        leftMonitor,rightMonitor}
}
const accept=(reader,c)=>reader.accepts(c)
const fresh=(context=ctx)=>{
    const reader=snapshot.createSession()
    assert.ok(accept(reader,context))
    return reader
}
const make=()=>plain(fresh().project(ctx,native()))

test("outputs normalize placeholders, scale, duplicate names and unknown geometry",()=>{
    assert.equal(outputs.length,2)
    for (const invalid of [{...left,x:NaN},{...left,isPlaceholder:true},{...left,width:0}]) {
        assert.equal(obs.normalizeOutputs([invalid,left]).length,0)
        assert.equal(obs.normalizeOutputs([left,invalid]).length,0)
    }
    assert.equal(outputs[0].x,-1920)
    assert.equal(outputs[1].scale,1.5)
    assert.equal(obs.normalizeOutputs([null,left,left,{...left,name:" "},{...right,height:0}]).length,0)
    assert.equal(obs.normalizeOutputs([{...left,x:undefined}]).length,0)
})

test("two active displays do not imply focus or window membership",()=>{
    const reader=fresh(), source=native()
    const a=reader.project(ctx,source)
    const s=obs.checked(ctx,a)
    assert.equal(s.phase,"ready")
    assert.ok(s.spaces.every(x=>x.active && !x.focused))
    assert.notEqual(s.spaces[0].id,s.spaces[1].id)
    assert.deepEqual(Array.from(s.spaces,x=>x.outputIds[0]),["left","right"])
    assert.ok(s.windows.every(x=>!x.active && x.spaceId!==null && !x.handle))
    assert.notEqual(s.windows[0].id,s.windows[1].id)
    assert.equal(s.windows[0].title,"<tag> & $literal")
    source.a.title="Updated"
    source.a.monitor={name:"unverified"}
    source.a.workspace=source.two
    source.toplevels=[source.b,source.a]
    source.activeToplevel=source.b
    source.focusedWorkspace=source.two
    const next=obs.checked(ctx,reader.project(ctx,source))
    assert.equal(next.windows[1].id,s.windows[0].id)
    assert.equal(next.windows[1].outputIds.length,0)
    assert.ok(next.windows[0].active)
    assert.equal(next.windows[1].active,false)
    assert.equal(next.windows[0].id,s.windows[1].id)
    assert.equal(next.spaces.filter(x=>x.focused).length,1)
    assert.ok(next.spaces[1].focused)
})

test("empty initial model is pending, closed last window is known-empty",()=>{
    const r=fresh()
    const state=source=>obs.checked(ctx,r.project(ctx,source)).capabilities.observeWindows.state
    const empty={monitors:monitors(),workspaces:[],toplevels:[],activeToplevel:null,focusedWorkspace:null}
    assert.equal(state(empty),"pending")
    const source=native()
    assert.equal(state(source),"available")
    source.toplevels=[]
    assert.equal(state(source),"available")
})

test("context loss retires a generation; replacement reader hydrates from a full snapshot",()=>{
    const first=fresh(), source=native(), w=source.a
    const before=obs.checked(ctx,first.project(ctx,source))
    const missing={...ctx,identityValid:false}
    assert.ok(!accept(first,missing))
    assert.ok(!accept(first,ctx))
    assert.ok(!obs.checked(missing,before).windows.length)
    const next={...ctx,generation:2}
    assert.ok(!accept(first,next))
    assert.ok(!obs.checked(next,before).windows.length)
    const nextSource=native()
    nextSource.toplevels=[nextSource.a]
    nextSource.workspaces=[nextSource.one]
    const after=obs.checked(next,fresh(next).project(next,nextSource))
    assert.equal(after.spaces.length,1)
    assert.equal(after.windows.length,1)
    assert.notEqual(before.windows[0].id,after.windows[0].id)
    const direct=fresh()
    assert.ok(!accept(direct,next))
    assert.ok(!accept(direct,ctx))
})

test("reject unknown backend, editor, stale generations, duplicate rows and malformed associations",()=>{
    for (const changes of [{generation:0},{role:"editor"},{backend:"none"},{backend:"jay"},{identityValid:false}])
        assert.equal(obs.checked({...ctx,...changes},make()).phase,"detached")
    for (const bad of [
        s=>s.windows.push(s.windows[0]),s=>s.windows[0].spaceId="missing",
        s=>s.spaces[0].outputIds=["bad"],s=>s.spaces[0].outputIds=["left","left"],
        s=>s.capabilities.observeWindows.state="denied",s=>s.capabilities.observeWindows.reason="raw /path",
        s=>s.windows[0].active="true",s=>s.version=2,s=>s.outputs=[],
        s=>s.generation=-1,s=>s.backend="other",s=>delete s.capabilities.observeSpaces]){
        const s=make();bad(s)
        const result=obs.checked(ctx,s)
        assert.equal(result.phase,"detached")
        assert.equal(result.windows.length+result.spaces.length+result.outputs.length,0)
    }
})
test("never leak handles, commands, links or unready windows",()=>{
    const source=make()
    source.nativePointer=99
    source.windows[0].activate="do not expose"
    source.spaces[0].systemCommand="not an action"
    source.capabilities.observeSpaces.privileged=true
    const result=obs.checked(ctx,source)
    assert.equal(result.nativePointer,undefined)
    assert.equal(result.windows[0].activate,undefined)
    assert.equal(result.spaces[0].systemCommand,undefined)
    assert.equal(result.capabilities.observeSpaces.privileged,undefined)
    const starting=obs.checked(ctx,{...source,phase:"starting"})
    assert.equal(starting.outputs.length,2)
    assert.equal(starting.spaces.length+starting.windows.length,0)
    assert.equal(starting.capabilities.observeWindows.state,"pending")
})
test("Snapshot drops removed handles and keeps IDs of other live items",()=>{
    const reader=fresh(), source=native()
    const before=reader.project(ctx,source)
    source.workspaces=[source.two]
    source.toplevels=[source.b]
    source.activeToplevel=source.b
    source.focusedWorkspace=source.two
    reader.project(ctx,source)
    source.workspaces=[source.two,source.one]
    source.toplevels=[source.a,source.b]
    source.activeToplevel=source.a
    source.focusedWorkspace=source.one
    const after=reader.project(ctx,source)
    assert.notEqual(before.windows[0].id,after.windows[0].id)
    assert.equal(before.windows[1].id,after.windows[1].id)
    assert.notEqual(before.spaces[0].id,after.spaces[1].id)
    assert.equal(before.spaces[1].id,after.spaces[0].id)
})

test("fractional scale is connected to one verified logical output, never just a name",()=>{
    const a = {id:"WL-2", name:"WL-2", x:1920, y:0, width:1536, height:864, scale:2}
    const b = {name:"WL-2",x:1920,y:0,width:1920,height:1080,scale:1.25}
    const projected = obs.scaledOutputs([a],[b])
    assert.equal(projected[0].scale,1.25)
    assert.equal(a.scale,2)
    assert.equal(projected[0].width,1536)
    for (const hints of [[],[b,b],[{...b,name:"WL-1"}],[{...b,width:1918}],[{...b,x:0}],
                         [{...b,scale:Infinity}],[{...b,scale:-1}],[{...b,height:NaN}]]) {
        assert.equal(obs.scaledOutputs([a],hints)[0],a)
    }
})

test("fractional scales accept genuine non-divisible monitor geometries",()=>{
    const geometries=[[1366,768],[1920,1080],[2560,1440],[3000,2000]]
    const scales=[1.25,1.5,1.75,2.25,2.5,3.0]
    for (const [width,height] of geometries) for (const scale of scales) {
        const output={id:"out",name:"monitor",x:0,y:0,
            width:Math.round(width/scale),height:Math.round(height/scale),scale:1}
        const hint={name:"monitor",x:0,y:0,width,height,scale}
        const [projected]=obs.scaledOutputs([output],[hint])
        assert.equal(projected.scale,scale,`${width}x${height} @ ${scale}`)
        assert.equal(projected.width,output.width)
    }
    const output={id:"out",name:"monitor",x:0,y:0,width:1536,height:864,scale:1}
    const bad={name:"monitor",x:0,y:0,width:1918,height:1080,scale:1.25}
    assert.equal(obs.scaledOutputs([output],[bad])[0],output)
})

test("focusedOutputId reads the focused secondary workspace and falls back to the active window",()=>{
    const reader=fresh(), source=native()
    source.focusedWorkspace=source.two
    const snap=obs.checked(ctx,reader.project(ctx,source))
    assert.equal(obs.focusedOutputId(snap),"right")

    const ready={phase:"ready",outputs:[{id:"left"},{id:"right"}],
        spaces:[{id:"s1",focused:true,outputIds:["right"]}],windows:[]}
    assert.equal(obs.focusedOutputId(ready),"right")
    // Focused workspace on the secondary monitor with no windows mapped.
    assert.equal(obs.focusedOutputId({...ready,spaces:[{id:"s2",focused:true,outputIds:["right"]}],windows:[]}),"right")
    // A special workspace without an output falls back to the active window's output.
    assert.equal(obs.focusedOutputId({...ready,
        spaces:[{id:"special:1",focused:true,outputIds:[]}],
        windows:[{id:"w1",active:true,outputIds:["left"]}]}),"left")
    // Unknown outputs are ignored in both spaces and windows.
    assert.equal(obs.focusedOutputId({...ready,
        spaces:[{id:"s3",focused:true,outputIds:["ghost"]}],
        windows:[{id:"w2",active:true,outputIds:["ghost"]}]}),"")
    assert.equal(obs.focusedOutputId({...ready,
        spaces:[{id:"s4",focused:true,outputIds:["ghost"]}],
        windows:[{id:"w3",active:true,outputIds:["right"]}]}),"right")
    // Multiple outputs or an inactive window do not identify one screen.
    assert.equal(obs.focusedOutputId({...ready,
        spaces:[{id:"s5",focused:true,outputIds:["left","right"]}],
        windows:[{id:"w4",active:false,outputIds:["right"]}]}),"")
    for (const snapshot of [null,undefined,{...ready,phase:"starting"},{...ready,phase:"detached"},
        {...ready,outputs:[]},{...ready,spaces:null,windows:null}])
        assert.equal(obs.focusedOutputId(snapshot),"")
})

test("selectScreen prefers live preferred, focused, fallback and then the first display",()=>{
    const left={name:"left"}, right={name:"right"}, displays=[left,right]
    assert.equal(obs.selectScreen(null,left,"left",left),null)
    assert.equal(obs.selectScreen([],left,"left",left),null)
    assert.equal(obs.selectScreen(displays,right,"left",left),right)
    assert.equal(obs.selectScreen(displays,{name:"right"},"left",left),right)
    // A disconnected preferred screen yields to the focused live output.
    assert.equal(obs.selectScreen(displays,{name:"gone"},"right",left),right)
    // A disconnected focused id yields to a live fallback, then the first display.
    assert.equal(obs.selectScreen(displays,{name:"gone"},"ghost",{name:"left"}),left)
    assert.equal(obs.selectScreen(displays,{name:"gone"},"ghost",{name:"gone"}),left)
    assert.equal(obs.selectScreen(displays,{name:""},"",{name:""}),left)
    assert.equal(obs.selectScreen(displays,null,"",null),left)
})

test("session, shell and desktop tools propagate focused outputs and prune unplugged screens",()=>{
    const read = file => readFileSync(new URL("../"+file,import.meta.url),"utf8")
    const session=read("SessionContext.qml")
    assert.match(session,/readonly property string focusedOutputId:[\s\S]*?Observation\.focusedOutputId\(snapshot\)/)
    const shell=read("shell.qml")
    assert.match(shell,/readonly property var focusedOutput:[\s\S]*?observation\.focusedOutputId[\s\S]*?displays\.find\(/)
    assert.match(shell,/screen:\s*desktop\.active\?\.screens\[0\]\s*\|\|\s*root\.focusedOutput\s*\|\|\s*desktop\.output\s*\|\|\s*root\.output\s*\|\|\s*Quickshell\.screens\[0\]/)
    assert.match(shell,/screen:\s*\(desktop\.output && root\.displays\.includes\(desktop\.output\) \? desktop\.output : null\)\s*\|\|\s*root\.focusedOutput\s*\|\|\s*root\.output\s*\|\|\s*Quickshell\.screens\[0\]/)
    const tools=read("DesktopTools.qml")
    assert.match(tools,/readonly property var liveOutput:[\s\S]*?host\.displays\.includes\(output\)[\s\S]*?host\.focusedOutput/)
    assert.match(tools,/target: controller\.host\s*\n\s*function onDisplaysChanged\(\): void \{[\s\S]*?controller\.output && !controller\.host\.displays\.includes\(controller\.output\)[\s\S]*?controller\.output = controller\.host\.focusedOutput \|\| controller\.host\.displays\[0\] \|\| null/)
    assert.match(tools,/output = \(pointer\?preferredOutput:null\) \|\| active\?\.screens\[0\] \|\| host\.focusedOutput \|\| host\.output \|\| Quickshell\.screens\[0\]/)
    assert.match(tools,/if \(!pointer && !page && !host\.expanded\) output = active\?\.screens\[0\] \|\| host\.focusedOutput \|\| host\.output \|\| Quickshell\.screens\[0\]/)
    assert.match(tools,/function painel\(\): void \{[\s\S]*?controller\.active\?\.screens\[0\] \|\| controller\.host\.focusedOutput \|\| controller\.host\.output \|\| Quickshell\.screens\[0\]/)
    assert.equal((tools.match(/screen:\s*controller\.liveOutput/g)||[]).length,2)
})
