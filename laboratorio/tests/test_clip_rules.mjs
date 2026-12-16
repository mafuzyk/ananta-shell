import test from "node:test"
import assert from "node:assert/strict"
import vm from "node:vm"
import {readFileSync} from "node:fs"
const api={}
vm.runInNewContext(readFileSync(new URL("../ClipRules.js",import.meta.url),"utf8"),api)
const demo=Object.freeze([Object.freeze({id:1,text:"Café 📎",time:900}),Object.freeze({id:2,key:"new",time:100,pinned:true}),Object.freeze({id:3,text:"mate",time:700})])
const ids=x=>Array.from(x,row=>row.id)
test("pin order remains stable when the same text or image reappears",()=>{
    const cfg={clipLimit:3,clipAge:0}
    assert.deepEqual(ids(api.collect(demo,{id:4,text:"mate",time:1010},[],cfg,1010)),[2,4,1])
    const pinned=api.collect(demo,{id:4,key:"new",time:1010},[],cfg,1010)
    assert.deepEqual(ids(pinned),[4,1,3])
    assert.equal(pinned[0].pinned,true)
    assert.deepEqual(ids(api.collect(demo,null,["new"],cfg,1100)),[1,3])
    assert.deepEqual(ids(api.collect(demo,null,["old"],{clipLimit:1},1100)),[2])
})
test("age trimming releases expired items, including pins by default",()=>{
    assert.deepEqual(ids(api.collect(demo,null,[],{clipLimit:8,clipAge:1},60600)),[1,3])
    assert.deepEqual(ids(api.collect(demo,null,[],{clipLimit:8,clipAge:1,clipKeepPins:true},60700)),[2,1])
    assert.deepEqual(ids(api.collect(demo,null,[],{clipLimit:8,clipAge:0},1e8)),[2,1,3])
    assert.deepEqual(ids(api.collect(demo,null,[],{clipLimit:8,clipAge:1},10)),[])
})
test("search handles accents, multiple words, image shape, pin filter and duplicates",()=>{
    assert.deepEqual(ids(api.filter(demo,"cafe","all","imagem")),[1])
    assert.deepEqual(ids(api.filter(demo,"IMAGEM","pins","imagem")),[2])
    assert.deepEqual(ids(api.filter(demo,"","text","imagem")),[1,3])
    assert.deepEqual(ids(api.filter(demo,"","pictures","imagem")),[2])
    assert.deepEqual(ids(api.filter([{id:5,text:"João fez chá"}],"cha joao","all","image")),[5])
})
test("ignored apps stop monitoring when identity is unavailable, empty tokens do not",()=>{
    assert.equal(api.ignore("org.demo.Lock",["org.demo.lock"]),true)
    assert.equal(api.ignore("org.demo.Lock",["org.demo"]),false)
    assert.equal(api.ignore("",["org.demo.Lock"]),true)
    assert.equal(api.ignore("",[]),false)
    assert.equal(api.ignore("",[" "]),false)
})

test("clear keeps pins unless asked and protects new rows and changed pins",()=>{
    const choice=api.removal(demo,null)
    assert.equal(choice.pins,1)
    assert.equal(choice.ids.length,3)
    assert.deepEqual(Array.from(api.removalIds(choice,demo,false)),[1,3])
    assert.deepEqual(Array.from(api.removalIds(choice,demo,true)),[1,2,3])
    const changed=[{id:1,pinned:true},demo[1],{id:4}]
    assert.deepEqual(Array.from(api.removalIds(choice,changed,true)),[2])
    assert.deepEqual(Array.from(api.removalIds(choice,changed,false)),[])
    assert.equal(api.removal(demo,999),null)
    assert.equal(api.removal([],null),null)
    const pin=api.removal(demo,2)
    assert.equal(pin.pins,1)
    assert.equal(pin.all,false)
    assert.deepEqual(Array.from(api.removalIds(pin,demo,true)),[2])
    assert.ok(!JSON.stringify(choice).includes("Café"))
})

