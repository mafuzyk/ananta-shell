import test from "node:test"
import assert from "node:assert/strict"
import {readFileSync} from "node:fs"
import {runInNewContext} from "node:vm"
const model={}
runInNewContext(readFileSync(new URL("../IndicatorEvents.js",import.meta.url),"utf8"),model)
const transitions=(before,after,prefs)=>JSON.parse(JSON.stringify(model.transition(before,after,prefs)))
test("silence when booting, disconnecting, entering a sensitive surface or turning on a channel",()=>{
    for (const [key,channel] of Object.entries(model.channels)) {
        const cfg={[channel]:true}
        assert.equal(transitions({}, {[key]:true},cfg),null)
        assert.equal(transitions({[key]:false}, {[key]:true},{}),null)
        assert.equal(transitions({[key]:false}, {},cfg),null)
        assert.equal(transitions(null, {[key]:false},cfg),null)
        assert.equal(transitions({[key]:false}, {[key]:true},cfg).id,key)
    }
})
test("booleans keep false, one meaningful event per presentation",()=>{
    assert.deepEqual(transitions({caps:true,layout:"us"},{caps:false,layout:"br"},{osdLayout:true,osdCaps:true}),
        {id:"layout",value:"br"})
    assert.deepEqual(transitions({dnd:true},{dnd:false},{osdQuiet:true}),{id:"dnd",value:false})
    assert.equal(transitions({music:""},{music:"New"},{osdMedia:true}),null)
    assert.equal(transitions({device:"A"},{device:"A"},{osdDevice:true}),null)
})
test("output-specific workspace selection, ambiguous rows suppressed, no titles",()=>{
    const list=[{name:"2",outputIds:["DP-1"],active:true},{name:"3",outputIds:["HDMI-A-1"],active:true}]
    const snap={outputs:[{id:"DP-1",name:"Left"},{id:"HDMI-A-1",name:"Right"}],spaces:list}
    assert.equal(model.space(snap,"Left"),"2")
    assert.equal(model.space(snap,"Right"),"3")
    assert.equal(model.space(snap,"disconnected"),null)
    assert.equal(model.space({...snap,spaces:list.concat(list)},"Right"),null)
    assert.equal(model.space(null,"Left"),null)
    list[0].kind="special"
    assert.equal(model.space(snap,"Left"),null)
})
test("layout labels, fallback, and tri-state lock indicators",()=>{
    assert.equal(model.layoutLabel("br","us"),"BR")
    assert.equal(model.layoutLabel("br\nxx","us-intl"),"US")
    assert.equal(model.layoutLabel("","abnt2"),"BR")
    assert.equal(model.layoutLabel(null,"pt"),"PT")
    assert.equal(model.layoutLabel("","system"),"")
    assert.equal(model.locks({caps:true,num:false,scroll:null}),"A")
    assert.equal(model.locks({caps:null,num:null,scroll:null}),"")
    assert.equal(model.locks({caps:true,num:true,scroll:true}),"A 1 S")
    assert.equal(model.locks({caps:"yes",num:1,scroll:true}),"S")
})
test("high-priority state normalization strips controls and bidi overrides",()=>{
    assert.equal(model.label("  Café\u202e\u0000  da   manhã\n "),"Café da manhã")
    assert.equal(model.label("x".repeat(200)).length,80)
    assert.equal(model.label(null),"")
    assert.equal(model.label(9),"")
})
