import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import vm from 'node:vm'
const source=name=>readFileSync(new URL('../'+name,import.meta.url),'utf8')
const layout=vm.createContext({})
vm.runInContext(source('MetroLayout.js').replace('.pragma library',''),layout)

test('Metro groups pack variable spans without overlapping or dropping entries',()=>{
    for(const rows of [3,4,5,6]) for(const count of [0,1,8,12,24]) {
        const items=Array.from({length:count},(_,i)=>({id:String(i)}))
        const tiles=layout.pack(items,rows)
        const used=new Set()
        assert.equal(tiles.length,count)
        for(const [i,t] of tiles.entries()) {
            assert.equal(t.item,items[i]); assert.ok(t.y>=0 && t.y+t.h<=rows)
            for(let x=t.x;x<t.x+t.w;x++) for(let y=t.y;y<t.y+t.h;y++) {
                assert.ok(!used.has(`${x},${y}`)); used.add(`${x},${y}`)
            }
        }
        if(count>=8) assert.ok(tiles.some(t=>t.w===2 && t.h===2) && tiles.some(t=>t.w===2 && t.h===1))
    }
})
test('Metro cursor crosses group gaps and follows the adjacent row',()=>{
    const a=[{x:0,y:0,w:2,h:2},{x:3,y:0,w:1,h:1},{x:3,y:1,w:1,h:1}]
    assert.equal(layout.neighbor(a,0,1,0),1)
    assert.equal(layout.neighbor(a,1,0,1),2)
    assert.equal(layout.neighbor(a,2,-1,0),0)
    assert.equal(layout.neighbor(a,0,0,-1),0)
})
