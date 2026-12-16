import test from "node:test"
import assert from "node:assert/strict"
import {readFileSync} from "node:fs"
import {runInNewContext} from "node:vm"

const rules={}
runInNewContext(readFileSync(new URL("../NoticeRules.js", import.meta.url),"utf8"),rules)
const sample={id:"10",app:"Caixa de entrada",desktop:"org.example.mail",summary:"Almoço",body:"Hoje",time:2000,level:"normal"}
const decide=(settings={},changes={},raw=-1,quiet=false)=>rules.evaluate({...sample,...changes},settings,raw,quiet)

test("Ocultar banner, ignorar histórico e silenciar remetente são escolhas independentes",()=>{
    const banner=decide({muteSenders:"Signal, ORG.EXAMPLE.MAIL.desktop"})
    assert.equal(banner.toast,false)
    assert.equal(banner.history,true)
    const history=decide({privateSenders:"  caixa de ENTRADA "})
    assert.equal(history.toast,true)
    assert.equal(history.history,false)
    const hidden=decide({blockSenders:"Caixa de entrada"})
    assert.equal(hidden.toast,false)
    assert.equal(hidden.history,false)
    assert.equal(decide({blockSenders:"mail"}).toast,true)
    assert.equal(decide({blockSenders:".*"}).toast,true)
    assert.equal(decide({blockPhrases:"outra,ALMOÇO"}).toast,false)
    assert.equal(decide({blockPhrases:"hoje"}).history,false)
    assert.equal(decide({blockPhrases:"  ,  "}).history,true)
})

test("Duração em milissegundos respeita o app salvo política local em contrário",()=>{
    assert.equal(decide().timeout,5500)
    assert.equal(decide({},{level:"low"}).timeout,3500)
    assert.equal(decide({},{level:"critical"}).timeout,0)
    assert.equal(decide({},{},1301).timeout,1301)
    assert.equal(decide({},{},0).timeout,0)
    assert.equal(decide({},{},NaN).timeout,5500)
    assert.equal(decide({noticeIgnoreTimeout:true,noticeNormalMs:6000},{},100).timeout,6000)
    assert.equal(decide({limitPersistent:true,noticeNormalMs:4000},{},0).timeout,4000)
    assert.equal(decide({limitPersistent:true,noticeCriticalMs:0},{level:"critical"},0).timeout,5500)
    assert.equal(decide({},{},1e15).timeout,2147483647)
})

test("Exceções ao Não Perturbe não permitem exibir uma notificação filtrada",()=>{
    assert.equal(decide({}, {},-1,true).toast,false)
    assert.equal(decide({noticeAllowCritical:true},{level:"critical"},-1,true).toast,true)
    assert.equal(decide({prioritySenders:"org.example.mail"}, {},-1,true).toast,true)
    assert.equal(decide({prioritySenders:"org.example.mail",muteSenders:"org.example.mail"},{},-1,true).toast,false)
    // A legacy noticeBanners flag is ignored; blocked senders are still filtered.
    assert.equal(decide({prioritySenders:"org.example.mail",noticeBanners:false},{},-1,true).toast,true)
    assert.equal(decide({prioritySenders:"org.example.mail",blockSenders:"org.example.mail"},{},-1,true).toast,false)
    assert.equal(decide({noticeSaveLow:false},{level:"low"}).history,false)
    assert.equal(decide({noticeSaveNormal:false},{level:"normal"}).history,false)
    assert.equal(decide({noticeSaveCritical:false},{level:"critical"}).history,false)
    assert.equal(decide({noticeHistory:false}).history,false)
    assert.equal(decide({},{transient:true}).history,false)
})

test("Limites e duplicatas só afetam entradas repetidas do mesmo remetente",()=>{
    const items=[sample,{...sample,id:"11",desktop:"x"},{...sample,id:"12",body:"Outro"}]
    const next=rules.prepend({...sample,id:"13"}, items, 2,true)
    assert.deepEqual(Array.from(next.items,x=>x.id),["13","11"])
    assert.deepEqual(Array.from(next.removed,x=>x.id),["10","12"])
    assert.equal(next.items[0].repeats,2)
    const replace=rules.prepend({...sample,id:"10"},items,3,true)
    assert.equal(replace.items[0].repeats,1)
    assert.equal(replace.removed.length,0)
    const plain=rules.prepend({...sample,id:"13"},items,4,false)
    assert.equal(plain.items.length,4)
    assert.equal(items.length,3)
    assert.equal(sample.repeats,undefined)
})

