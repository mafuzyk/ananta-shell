import test from "node:test"
import assert from "node:assert/strict"
import vm from "node:vm"
import {readFileSync} from "node:fs"
const R=vm.createContext({})
vm.runInContext(readFileSync(new URL("../PowerRules.js",import.meta.url),"utf8"),R)
const all=R.order()
const initial={locked:false,secure:false}
const confirmed={locked:true,secure:true}
const states={lock:"yes",logout:"na",suspend:"challenge",hibernate:"no",reboot:"yes",poweroff:"challenge"}
test("menu só ordena ações reais e remove duplicatas",()=>{
    assert.deepEqual([...R.order(["suspend","reboot","suspend","x","__proto__"])],["suspend","reboot"])
    assert.equal(R.order(null).length,6)
    assert.deepEqual([-1,0,500,3000,3001,"0"].map(R.hold),[500,0,500,3000,500,500])
})
test("mantém capacidades confirmadas se apenas uma consulta falhar",()=>{
    const data={ok:false, reason:"timeout",available:{reboot:"challenge",poweroff:"yes",hibernate:"na",suspend:"no"}}
    assert.deepEqual({...R.readCapabilities(data,1,0)},data.available)
    assert.deepEqual({...R.readCapabilities({...data,ok:true,reason:""},0,0)},data.available)
    for (const reason of ["blocked","unverified","usage","confirmation-required","invalid"])
        assert.equal(R.readCapabilities({...data,reason},1,0),null)
    assert.equal(R.readCapabilities(data,0,0),null)
    assert.equal(R.readCapabilities(data,1,9),null)
    assert.equal(R.readCapabilities({...data,available:{poweroff:true}},1,0),null)
    assert.equal(R.readCapabilities(null,1,0),null)
})
test("somente desktops verificados e nunca o laboratório",()=>{
    const jay={backend:"jay",role:"managed",canUseJay:true,identityValid:true}
    const hypr={backend:"hyprland",role:"attached",hyprlandDesktop:true,identityValid:true}
    assert.ok(R.validSession(jay,false,false,false))
    assert.ok(R.validSession(hypr,false,false,true))
    assert.ok(!R.validSession(hypr,false,false,false))
    for (const c of [jay,hypr]) {
        assert.ok(!R.validSession(c,true,false,true))
        assert.ok(!R.validSession(c,false,true,true))
        assert.ok(!R.validSession({...c,identityValid:false},false,false,true))
        assert.ok(!R.validSession({...c,role:"lab"},false,false,true))
    }
})
test("indisponíveis sem lock, sem suporte ou sem confirmação",()=>{
    for(const k of all)assert.ok(!R.enabled(R.availability(k,false,states,true,true,false)))
    for(const k of ["suspend","hibernate"]){
        assert.equal(R.availability(k,true,{[k]:"yes"},false,false,true),"no-lock")
        assert.equal(R.availability(k,true,{[k]:"yes"},false,false,false),"yes")
    }
    assert.ok(!R.enabled(R.availability("logout",true,states,false,false,false)))
    for(const value of [undefined,"na","no","inhibited","challenge-inhibitor-blocked",true])
        assert.ok(!R.enabled(R.availability("poweroff",true,{poweroff:value},true,true,true)))
})
test("navegação pula opções indisponíveis e respeita preferência",()=>{
    assert.equal(R.initial(all,"suspend",states),1)
    assert.equal(R.initial(all,"logout",states),0)
    assert.equal(R.initial(all,"lock",{}),-1)
    assert.equal(R.move(all,states,1,1),4)
    assert.equal(R.move(all,states,0,-1),5)
    assert.equal(R.move(all,states,1,3),4)
})
test("após confirmar suspensão aguarda lock seguro da mesma sessão",()=>{
    const allowed=(s,g=3,e=true)=>R.authorised("suspend",all,states,e,3,g,true,s)
    assert.ok(!allowed(initial))
    assert.ok(!allowed({locked:true,secure:false}))
    assert.ok(!allowed(confirmed,4))
    assert.ok(!allowed(confirmed,3,1))
    assert.ok(allowed(confirmed))
    assert.ok(R.authorised("suspend",all,states,true,3,3,false,initial))
})
test("confirmação local não autoriza outras ações e tela bloqueada recusa desligar",()=>{
    for(const key of ["poweroff","reboot"]) {
        assert.ok(R.authorised(key,all,states,true,7,7,true,initial))
        assert.ok(!R.authorised(key,["lock"],states,true,7,7,true,initial))
        assert.ok(!R.authorised(key,all,states,true,7,7,true,confirmed))
        assert.ok(!R.authorised(key,all,states,false,7,7,true,initial))
    }
    for (const k of ["lock","logout","run","unknown"])assert.ok(!R.authorised(k,all,states,true,7,7,false,initial))
})

