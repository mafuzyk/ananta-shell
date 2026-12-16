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
const jay=load("adapters/jay/ReadModel.js")
const left={name:"left",x:-1920,y:0,width:1920,height:1080,devicePixelRatio:1}
const right={name:"right",x:0,y:0,width:1280,height:720,devicePixelRatio:1.5}
const outputs=obs.normalizeOutputs([left,right])
const ctx={backend:"jay",role:"lab",generation:1,identityValid:true,outputs}
const win=()=>({title:"<tag> & $literal",appId:"fixture",screens:[left],handle:"internal",activate(){throw Error("unexpected action")}})
const desk=(name,screen)=>({name,active:true,shouldDisplay:true,projection:{screens:[screen]}})
const accept=(reader,c)=>reader.accepts(obs.eligible(c,"jay"),c.generation)
const fresh=(context=ctx)=>{
    const reader=jay.createReader()
    assert.ok(accept(reader,context))
    return reader
}
const make=()=>fresh().read(ctx,[desk("1",left)],[win()],null)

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
    const windows=[win(),win()]
    const reader=fresh()
    const a=reader.read(ctx,[desk("1",left),desk("Named",right)],windows,null)
    const s=obs.checked(ctx,a)
    assert.equal(s.phase,"ready")
    assert.ok(s.spaces.every(x=>x.active && !x.focused))
    assert.notEqual(s.spaces[0].id,s.spaces[1].id)
    assert.deepEqual(Array.from(s.spaces,x=>x.outputIds[0]),["left","right"])
    assert.ok(s.windows.every(x=>!x.active && x.spaceId===null && !x.handle))
    assert.notEqual(s.windows[0].id,s.windows[1].id)
    assert.equal(s.windows[0].title,"<tag> & $literal")
    windows[0].title="Updated"
    windows[0].screens=[{name:"unverified"}]
    const next=obs.checked(ctx,reader.read(ctx,[],[windows[1],windows[0]],windows[0]))
    assert.equal(next.windows[1].id,s.windows[0].id)
    assert.equal(next.windows[1].outputIds.length,0)
    assert.ok(next.windows[1].active)
    assert.equal(next.windows[0].id,s.windows[1].id)
})

test("empty initial model is pending, closed last window is known-empty",()=>{
    const r=fresh()
    const state=w=>obs.checked(ctx,r.read(ctx,[],w,null)).capabilities.observeWindows.state
    assert.equal(state([]),"pending")
    assert.equal(state([win()]),"available")
    assert.equal(state([]),"available")
})

test("context loss retires a generation; replacement reader hydrates from a full snapshot",()=>{
    const first=fresh(), w=win()
    const before=first.read(ctx,[],[w],w)
    const missing={...ctx,identityValid:false}
    assert.ok(!accept(first,missing))
    assert.ok(!accept(first,ctx))
    assert.ok(!obs.checked(missing,before).windows.length)
    const next={...ctx,generation:2}
    assert.ok(!accept(first,next))
    assert.ok(!obs.checked(next,before).windows.length)
    const after=obs.checked(next,fresh(next).read(next,[desk("Home",left)],[w],null))
    assert.equal(after.spaces.length,1)
    assert.equal(after.windows.length,1)
    assert.notEqual(before.windows[0].id,after.windows[0].id)
    const direct=fresh()
    assert.ok(!accept(direct,next))
    assert.ok(!accept(direct,ctx))
})

test("reject unknown backend, editor, stale generations, duplicate rows and malformed associations",()=>{
    for (const changes of [{generation:0},{role:"editor"},{backend:"none"},{backend:"hyprland"},{identityValid:false}])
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
test("Jay drops removed handles and keeps IDs of other live items",()=>{
    const reader=fresh(), a=win(), b=win(), one=desk("1",left), two=desk("2",left)
    const before=reader.read(ctx,[one,two],[a,b],a)
    reader.read(ctx,[two],[b],b)
    const after=reader.read(ctx,[two,one],[a,b],a)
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
