import test from "node:test"
import assert from "node:assert/strict"
import {runInNewContext} from "node:vm"
import {readFileSync} from "node:fs"

const load=(name)=>readFileSync(new URL("../"+name,import.meta.url),"utf8")
const api={}
runInNewContext(load("Looks.js"),api)
const fields=api.preferenceIndex(api.preferenceGroups(JSON.parse(load("tuning.json"))))
const plain=v=>JSON.parse(JSON.stringify(v))
const tuning={metricCpu:"ring",metricNetwork:"graph",metricTemp:"minimal",metricBattery:"off",metricRam:"invalid"}
const slots={metricCpu:{x:2,y:-3,zoom:.15},metricNetwork:{x:.4,y:.5,zoom:.8},unknown:{x:1,y:2}}

test("enabled cards, visual overrides and normalized positions round-trip independently",()=>{
    const clean=api.clean({positions:slots,tuning},[],fields)
    assert.deepEqual(plain(clean.positions),{metricCpu:{x:1,y:0,zoom:.5},metricNetwork:slots.metricNetwork})
    assert.deepEqual(plain(clean.tuning),{metricCpu:"ring",metricNetwork:"graph",metricTemp:"minimal"})
    const list=api.extraWidgets(clean.tuning)
    assert.deepEqual(plain(list.map(item=>item.metric)),["cpu","temp","network"])
    assert.equal(api.extraWidgets({}).length,0)
    assert.equal(api.extraWidgets({metricTemp:"off"}).length,0)
    assert.equal(api.extraWidgets({metricBattery:"graph"})[0].action,"energy")
    assert.equal(api.extraWidgets({metricWellbeing:"ring"})[0].action,"wellbeing")
    assert.deepEqual(plain(api.tileSize("metricTemp",clean)),[230,98])
    assert.deepEqual(plain(api.tileSize("metricNetwork",clean)),[230,145])
})

test("automatic layout leaves existing widgets and manually pinned positions free",()=>{
    const items=api.extraWidgets(Object.fromEntries(["Cpu","Ram","Temp","Disk","Uptime","Battery","Network","Wellbeing"].map(k=>["metric"+k,"graph"])))
    const fixed=[{x:0,y:235,w:520,h:270},{x:1320,y:310,w:600,h:300}]
    const place=api.placeWidgets(items,{metricUptime:{x:.5,y:0,zoom:1}},fixed,1920,1040,1)
    const occupied=fixed.slice()
    assert.equal(place.metricUptime.x,845)
    assert.equal(place.metricUptime.y,0)
    for (const item of items) {
        const box=place[item.id]
        assert.ok(box.x>=0 && box.x+box.w<=1920 && box.y>=0 && box.y+box.h<=1040)
        for(const p of occupied)
            assert.ok(box.x>=p.x+p.w || box.y>=p.y+p.h || p.x>=box.x+box.w || p.y>=box.y+box.h)
        occupied.push(box)
    }
    assert.equal(fixed.length,2)
    assert.deepEqual(plain(place),plain(api.placeWidgets(items,{metricUptime:{x:.5,y:0,zoom:1}},fixed,1920,1040,1)))
})

test("normalized anchors survive narrow, portrait and scaled displays",()=>{
    const items=api.extraWidgets(tuning)
    for(const [w,h,k] of [[600,800,.44],[320,140,1.75],[1120,570,.65],[3840,2160,2],[85,75,1]]) {
        const positions=api.placeWidgets(items,{metricCpu:{x:1,y:1,zoom:1.6}},[],w,h,k)
        for(const box of Object.values(positions)){
            assert.ok(box.x>=0 && box.y>=0 && box.w>0 && box.h>0)
            assert.ok(box.x+box.w<=w+.001 && box.y+box.h<=h+.001)
        }
    }
})

test("game miniature keeps an independent placement and never imports a score",()=>{
    const p=api.clean({tuning:{trailWidget:true,trailBest:99},positions:{trail:{x:.45,y:.8,zoom:1.1}}},[],fields)
    assert.deepEqual(plain(p.tuning),{trailWidget:true})
    assert.equal(p.positions.trail.zoom,1.1)
    assert.deepEqual(plain(api.tileSize("trail",p)),[240,200])
    assert.equal(api.extraWidgets(p.tuning)[0].action,"trail")
    assert.equal(api.extraWidgets({trailWidget:1}).length,0)
})

