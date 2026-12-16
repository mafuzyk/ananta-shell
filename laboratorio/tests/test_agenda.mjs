import test from "node:test"
import assert from "node:assert/strict"
import vm from "node:vm"
import {readFileSync} from "node:fs"
const f={}
vm.runInNewContext(readFileSync(new URL("../Agenda.js",import.meta.url),"utf8"),f)
const data=[{id:"a",date:"2026-12-14",lastDate:"2026-12-17",alarm:"",allDay:true},
    {id:"b",date:"2026-12-15",lastDate:"2026-12-15",start:"10:00",end:"11:00",alarm:"2026-12-15T09:45"}]
test("month can cross the new year or leap day",()=>{
  assert.deepEqual(Array.from(f.range("2026-12")),["2026-11-24","2027-01-07"])
  assert.deepEqual(Array.from(f.range("2024-02")),["2024-01-25","2024-03-07"])
  assert.deepEqual(Array.from(f.range("2024-13")),[])
})
test("titles not exposed in marker map, overlaps included once",()=>{
  const days=f.mark(data,[{date:"2026-12-12",done:false},{date:"2026-12-13",done:true}],"2026-12")
  assert.deepEqual(Object.keys(days).sort(),["2026-12-12","2026-12-14","2026-12-15","2026-12-16","2026-12-17"])
  assert.equal(days["2026-12-15"],true)
  assert.equal(f.forDate(data,"2026-12-16").length,1)
  assert.equal(f.forDate(data,"2026-12-15").length,2)
  assert.equal(f.forDate(data,"2026-12-18").length,0)
  assert.equal(Object.keys(f.mark([{date:"2020-01-01",lastDate:"2090-12-31"}],[],"2026-12")).length,45)
})
test("reminders are minute-exact and deduplicated even after a refresh",()=>{
  const now="2026-12-15T09:45"
  const hits=f.due(data.concat(data),now,[])
  assert.equal(hits.length,1)
  assert.equal(hits[0].id,"b")
  assert.equal(f.due(data,now,["b"]).length,0)
  assert.equal(f.due(data,"2026-12-15T09:46",[]).length,0)
})
