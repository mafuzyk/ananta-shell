import test from "node:test"
import assert from "node:assert/strict"
import vm from "node:vm"
import {readFileSync} from "node:fs"
const rulesSource=readFileSync(new URL("../PowerRules.js",import.meta.url),"utf8")
const menuSource=readFileSync(new URL("../PowerMenu.qml",import.meta.url),"utf8")
const R=vm.createContext({})
vm.runInContext(rulesSource,R)
const all=R.order()
const initial={locked:false,secure:false}
const confirmed={locked:true,secure:true}
const states={lock:"yes",logout:"na",suspend:"challenge",hibernate:"no",reboot:"yes",poweroff:"challenge"}
const allow=keys=>Object.fromEntries(keys.map(key=>[key,"yes"]))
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
test("grade 3x2 com 6 ações preserva coluna e circula nas duas direções",()=>{
    const six=R.order(["lock","suspend","logout","hibernate","reboot","poweroff"])
    const ready=allow(six)
    for (const [from,direction,target] of [
        [0,1,3],[1,1,4],[2,1,5],[3,1,0],[4,1,1],[5,1,2],
        [0,-1,3],[1,-1,4],[2,-1,5],[3,-1,0],[4,-1,1],[5,-1,2]
    ]) assert.equal(R.moveVertical(six,ready,from,direction,3),target,`${from} ${direction}`)
})
test("linha incompleta com 4 ações prefere a coluna mais próxima e circula",()=>{
    const four=R.order(["lock","suspend","logout","reboot"])
    assert.deepEqual([...four],["lock","suspend","logout","reboot"])
    const ready=allow(four)
    for (const [from,direction,target] of [
        [0,1,3],[1,1,3],[2,1,3],[3,1,0],
        [0,-1,3],[1,-1,3],[2,-1,3],[3,-1,0]
    ]) assert.equal(R.moveVertical(four,ready,from,direction,3),target,`${from} ${direction}`)
    const noLock=allow(four)
    noLock.lock="no"
    assert.equal(R.moveVertical(four,noLock,3,1,3),1)
    assert.equal(R.moveVertical(four,noLock,3,-1,3),1)
    assert.equal(R.moveVertical(four,noLock,0,1,3),3)
    const three=R.order(["lock","suspend","logout"])
    const ready3=allow(three)
    for (const from of [0,1,2]) {
        assert.equal(R.moveVertical(three,ready3,from,1,3),from)
        assert.equal(R.moveVertical(three,ready3,from,-1,3),from)
    }
    assert.equal(R.moveVertical(three,{...ready3,suspend:"no"},1,1,3),0)
})
test("linha incompleta com 5 ações prefere a coluna mais próxima e circula",()=>{
    const five=R.order(["lock","suspend","logout","reboot","poweroff"])
    assert.deepEqual([...five],["lock","suspend","logout","reboot","poweroff"])
    const ready=allow(five)
    for (const [from,direction,target] of [
        [0,1,3],[1,1,4],[2,1,4],[3,1,0],[4,1,1],
        [0,-1,3],[1,-1,4],[2,-1,4],[3,-1,0],[4,-1,1]
    ]) assert.equal(R.moveVertical(five,ready,from,direction,3),target,`${from} ${direction}`)
    const noLast={...ready,poweroff:"no"}
    assert.equal(R.moveVertical(five,noLast,1,1,3),3)
    assert.equal(R.moveVertical(five,noLast,2,1,3),3)
    assert.equal(R.moveVertical(five,noLast,1,-1,3),3)
    assert.equal(R.moveVertical(five,noLast,4,1,3),1)
    const noFirst={...ready,reboot:"no"}
    assert.equal(R.moveVertical(five,noFirst,1,1,3),4)
    assert.equal(R.moveVertical(five,noFirst,2,1,3),4)
    assert.equal(R.moveVertical(five,noFirst,1,-1,3),4)
})
test("colunas desabilitadas na grade 3x2 preferem a original e depois a mais próxima",()=>{
    const six=R.order(["lock","suspend","logout","hibernate","reboot","poweroff"])
    const ready=allow(six)
    const tie={...ready,reboot:"no"}
    assert.equal(R.moveVertical(six,tie,1,1,3),3)
    assert.equal(R.moveVertical(six,tie,1,-1,3),3)
    assert.equal(R.moveVertical(six,tie,0,1,3),3)
    assert.equal(R.moveVertical(six,tie,2,1,3),5)
    assert.equal(R.moveVertical(six,tie,2,-1,3),5)
    const rightOnly={...ready,hibernate:"no",reboot:"no"}
    assert.equal(R.moveVertical(six,rightOnly,1,1,3),5)
    assert.equal(R.moveVertical(six,rightOnly,1,-1,3),5)
    assert.equal(R.moveVertical(six,rightOnly,0,1,3),5)
    const leftOnly={...ready,reboot:"no",poweroff:"no"}
    assert.equal(R.moveVertical(six,leftOnly,1,1,3),3)
    assert.equal(R.moveVertical(six,leftOnly,2,1,3),3)
    assert.equal(R.moveVertical(six,leftOnly,1,-1,3),3)
    const middleOnly={...ready,hibernate:"no",poweroff:"no"}
    assert.equal(R.moveVertical(six,middleOnly,0,1,3),4)
    assert.equal(R.moveVertical(six,middleOnly,1,1,3),4)
    assert.equal(R.moveVertical(six,middleOnly,2,1,3),4)
    assert.equal(R.moveVertical(six,middleOnly,0,-1,3),4)
    assert.equal(R.moveVertical(six,{...ready,hibernate:"no"},0,1,3),4)
    assert.equal(R.moveVertical(six,{...ready,hibernate:"no"},0,-1,3),4)
    const holes={lock:"no",suspend:"yes",logout:"yes",hibernate:"no",reboot:"yes",poweroff:"yes"}
    assert.equal(R.moveVertical(six,holes,0,1,3),4)
    assert.equal(R.moveVertical(six,holes,0,-1,3),4)
    assert.equal(R.moveVertical(six,holes,3,1,3),1)
    assert.equal(R.moveVertical(six,holes,3,-1,3),1)
    assert.equal(R.moveVertical(six,holes,0,3,3),4)
    const emptyLast={...ready,hibernate:"no",reboot:"no",poweroff:"no"}
    for (const from of [0,1,2]) {
        assert.equal(R.moveVertical(six,emptyLast,from,1,3),from)
        assert.equal(R.moveVertical(six,emptyLast,from,-1,3),from)
    }
})
test("nenhuma ação disponível zera a seleção e não prende a navegação",()=>{
    const six=R.order(["lock","suspend","logout","hibernate","reboot","poweroff"])
    const none={lock:"no-lock",suspend:"na",logout:"no",hibernate:"no",reboot:"na",poweroff:undefined}
    assert.equal(R.initial(six,"lock",none),-1)
    assert.equal(R.initial(six,"suspend",{}),-1)
    for (const columns of [1,3]) {
        for (const direction of [1,-1]) {
            assert.equal(R.moveVertical(six,none,2,direction,columns),-1)
            assert.equal(R.moveVertical(six,none,-1,direction,columns),-1)
            assert.equal(R.move(six,none,2,direction),-1)
        }
    }
    assert.equal(R.reconcile(six,none,2,3),-1)
    assert.equal(R.reconcile(six,none,-1,3),-1)
    assert.equal(R.reconcile(six,{},0,3),-1)
    assert.equal(R.reconcile([],allow(six),0,3),-1)
    assert.equal(R.reconcile(null,allow(six),0,3),-1)
})
test("modo lista preserva o passo linear em cima/baixo, esquerda/direita e Tab",()=>{
    const five=R.order(["lock","suspend","logout","reboot","poweroff"])
    const ready=allow(five)
    const partial={lock:"yes",suspend:"no",logout:"yes",reboot:"na",poweroff:"challenge"}
    assert.equal(R.moveVertical(five,ready,0,1,1),1)
    assert.equal(R.moveVertical(five,ready,4,1,1),0)
    assert.equal(R.moveVertical(five,ready,0,-1,1),4)
    assert.equal(R.moveVertical(five,ready,2,-1,1),1)
    for (const from of [0,2,4]) {
        assert.equal(R.moveVertical(five,partial,from,1,1),R.move(five,partial,from,1))
        assert.equal(R.moveVertical(five,partial,from,-1,1),R.move(five,partial,from,-1))
    }
    assert.equal(R.moveVertical(five,partial,0,1),2)
    assert.equal(R.moveVertical(five,partial,0,-1),4)
    assert.equal(R.moveVertical(five,partial,0,1,0),2)
    assert.equal(R.move(five,partial,-1,1),0)
    assert.equal(R.move(five,partial,-1,-1),4)
    assert.equal(R.move(five,ready,1,1),2)
    assert.equal(R.move(five,ready,2,1),3)
    assert.equal(R.move(five,ready,3,-1),2)
    assert.equal(R.move(five,ready,0,-1),4)
    assert.equal(R.moveVertical(all,states,4,-1,1),1)
    assert.equal(R.moveVertical(five,partial,4,1.5,3),4)
    assert.equal(R.moveVertical(five,partial,4,0,3),4)
    assert.equal(R.moveVertical(null,partial,4,1,3),4)
    assert.equal(R.moveVertical([],partial,4,1,3),4)
})
test("reconciliação mantém seleção válida quando estados ou índice mudam",()=>{
    const six=R.order(["lock","suspend","logout","hibernate","reboot","poweroff"])
    const five=R.order(["lock","suspend","logout","reboot","poweroff"])
    const four=R.order(["lock","suspend","logout","reboot"])
    const readySix=allow(six)
    assert.equal(R.reconcile(six,readySix,4,3),4)
    assert.equal(R.reconcile(six,readySix,0,3),0)
    assert.equal(R.reconcile(six,readySix,-1,3),0)
    assert.equal(R.reconcile(six,readySix,99,3),5)
    assert.equal(R.reconcile(four,allow(four),9,3),3)
    assert.equal(R.reconcile(four,allow(four),1.5,3),0)
    assert.equal(R.reconcile(four,allow(four),"1",3),0)
    assert.equal(R.reconcile(six,{...readySix,reboot:"no"},4,3),3)
    assert.equal(R.reconcile(five,{...allow(five),poweroff:"no"},4,3),3)
    assert.equal(R.reconcile(five,{...allow(five),reboot:"no"},3,3),4)
    assert.equal(R.reconcile(six,{...readySix,hibernate:"no",reboot:"no"},4,3),5)
    assert.equal(R.reconcile(six,{...readySix,hibernate:"no",reboot:"no",poweroff:"no"},4,3),1)
    assert.equal(R.reconcile(six,{...readySix,hibernate:"no",reboot:"no",poweroff:"no"},3,3),0)
    assert.equal(R.reconcile(four,{...allow(four),reboot:"no"},3,3),0)
    const onlyLogout={lock:"no",suspend:"na",logout:"challenge",hibernate:"no",reboot:"no",poweroff:"no"}
    for (const index of [-7,-1,1.5,"1",NaN,undefined]) assert.equal(R.reconcile(six,onlyLogout,index,3),2)
    const listStates={...readySix,logout:"no"}
    assert.equal(R.reconcile(six,listStates,2,1),3)
    assert.equal(R.reconcile(four,{...allow(four),reboot:"no"},3,1),0)
    assert.equal(R.reconcile(four,{...allow(four),reboot:"no"},3),0)
    const snapshot=JSON.stringify(listStates)
    R.reconcile(six,listStates,2,1)
    R.moveVertical(six,listStates,2,1,3)
    assert.equal(JSON.stringify(listStates),snapshot)
})
test("PowerRules.js mantém JS puro compatível com Qt 6",()=>{
    for (const name of ["order","systemAction","sleeping","readCapabilities","validSession","availability",
        "enabled","initial","move","moveVertical","reconcile","hold","authorised"])
        assert.equal(typeof R[name],"function",name)
    assert.equal(/^\s*\.pragma\b/m.test(rulesSource),false)
    assert.equal(/^\s*(?:export|import)\b/m.test(rulesSource),false)
    assert.equal(/\beval\s*\(/.test(rulesSource),false)
    assert.equal(/\bFunction\b/.test(rulesSource),false)
    assert.equal(/XMLHttpRequest|WebSocket|require\s*\(/.test(rulesSource),false)
})
// Run the QML handlers in isolation. Stop at the next function declaration
// so a nested block cannot hide the rest of the handler.
function menuHarness() {
    const Qt={ShiftModifier:1}
    for (const key of menuSource.matchAll(/Qt\.(Key_\w+)/g)) Qt[key[1]]=key[1]
    const menu=vm.createContext({Qt,Rules:R,tools:{page:"power-menu"},entries:all,columns:3,
        index:2,confirming:false,holding:false,accepting:false,backed:false,
        power:{states:allow(all),request(){assert.fail("ação inesperada")}},
        back(){menu.backed=true},enter(){menu.confirming=false}})
    for (const name of ["press","reconcileSelection"]) {
        const pattern=new RegExp(String.raw`function\s+${name}\s*\(([^)]*)\)\s*:\s*void\s*(\{[\s\S]*?\})\s*(?=function\b)`)
        const match=menuSource.match(pattern)
        assert.ok(match,name)
        vm.runInContext("function "+name+"("+match[1].replace(/:\s*var/,"")+")"+match[2],menu)
    }
    return menu
}
test("PowerMenu encaminha as setas, Tab e Shift+Tab e mantém Cancelar como padrão",()=>{
    const m=menuHarness()
    for (const [key,modifiers,index] of [["Down",0,5],["Up",0,2],["Right",0,3],["Left",0,2],
            ["Tab",0,3],["Tab",m.Qt.ShiftModifier,2],["Backtab",0,1]]) {
        m.press({key:m.Qt["Key_"+key],modifiers})
        assert.equal(m.index,index,key)
    }
    m.confirming=true
    m.press({key:m.Qt.Key_Return})
    assert.ok(m.backed)
})
test("PowerMenu reconcilia a seleção sem disparar ações, inclusive após o bloco de confirmação",()=>{
    const m=menuHarness()
    m.power.states.logout="no"
    m.reconcileSelection()
    assert.equal(m.index,1)
    m.confirming=true
    m.chosen="reboot"
    m.entries=all.filter(k=>k!==m.chosen)
    m.reconcileSelection()
    assert.equal(m.confirming,false)
    const qml=menuSource.replace(/\s+/g,"")
    for (const binding of ["propertyboolaccepting:false","onPressed:menu.begin(0)",
             "onClicked:if(menu.heldKey===0)menu.finish()","onCanceled:menu.cancelHold()",
             "if(!e.isAutoRepeat&&heldKey&&heldKey===e.key)finish()",
             "functiononEntriesChanged():void{menu.reconcileSelection()}",
             "elsemenu.reconcileSelection()"]) assert.ok(qml.includes(binding),binding)
})
