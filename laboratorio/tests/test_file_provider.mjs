import test from "node:test"
import assert from "node:assert/strict"
import {readFileSync} from "node:fs"
import {runInNewContext} from "node:vm"

const provider = {}
runInNewContext(readFileSync(new URL("../FileProvider.js", import.meta.url), "utf8"),provider)
const options = {searchFolder1:"/home/fixture/Imagens",searchFolder4:"/home/fixture/Imagens",
                 searchFolder6:"/home/fixture/Docs",searchFileLimit:8,searchDepth:0}
const json = value => JSON.parse(JSON.stringify(value))

test("local search only activates for an explicit folder and at least two characters", () => {
    for (const q of ["","/","   ","/a","/ -f",">teste",":ola","=calc","comum","#ffaa33"])
        assert.equal(provider.request(q,options),null,q)
    assert.equal(provider.request("/foto",{}),null)
    assert.deepEqual(json(provider.request("/  ação  ",options)),{
        query:"ação",folders:[options.searchFolder1,options.searchFolder6],files:true,dirs:true,hidden:false,depth:0,limit:8})
    assert.equal(provider.request("/案例",options).query,"案例")
    assert.equal(provider.request("a".repeat(129),{...options,searchFiles:true}),null)
})
test("the general search honors file and folder inclusion independently", () => {
    for(const [files,dirs] of [[true,true],[false,true],[true,false]]){
        const opts={...options,searchFiles:files,searchDirectories:dirs,searchHidden:true}
        const query=provider.request(" café ",opts)
        assert.equal(query.files,files)
        assert.equal(query.dirs,dirs)
        assert.equal(query.hidden,true)
        const one=provider.request("/café",opts)
        assert.ok(one.files && one.dirs)
        for(const key of [">café",":café","=café","#café"])
            assert.equal(provider.request(key,opts),null)
    }
})
test("a changed target, generation, epoch or stale request cannot authorize activation", () => {
    const req=provider.request("/café",options)
    const path=options.searchFolder6+"/café #1"
    const items=[{path,name:"café #1",dir:true,subtitle:"~/Docs"},
                 {path:"/tmp/café",name:"café",dir:false},{path,name:"dup",dir:false},
                 {path:options.searchFolder6+"/../outside",name:"escape",dir:true}]
    const results=provider.rows(items,req,13)
    assert.equal(results.length,1)
    const entry=results[0]
    assert.equal(entry.kind,"file")
    assert.equal(entry.name,"café #1")
    assert.equal(entry.symbol,"folder")
    assert.equal(provider.selected(entry,results,13),path)
    for(const candidate of [{...entry,filePath:"/tmp/café"},{...entry,id:"b"},null,{}])
        assert.equal(provider.selected(candidate,results,13),"")
    assert.equal(provider.selected(entry,results,14),"")
    assert.equal(provider.selected(entry,[],13),"")
    assert.equal(provider.selected(entry,provider.rows(items,req,14),13),"")
})
test("files stay below direct matches, before web and within the total budget",()=>{
    const app={id:"app",kind:"app"},web={id:"web",kind:"web"},file={id:"file",kind:"file"}
    const search=[app,web]
    assert.deepEqual(json(provider.combine(search,[file],3)),[app,file,web])
    assert.deepEqual(json(provider.combine(search,[file],2)),[app,file])
    assert.deepEqual(search,[app,web])
    assert.deepEqual(json(provider.combine([app,app],[file],2)),[app,app])
})
