import test from "node:test"
import assert from "node:assert/strict"
import vm from "node:vm"
import {readFileSync} from "node:fs"
const R=vm.createContext({})
vm.runInContext(readFileSync(new URL("../SoundRules.js",import.meta.url),"utf8"),R)
const setup={soundEnabled:true,soundPower:true,soundNotification:true,soundBreak:true,soundClock:true,
             soundLogin:true,soundVolume:true,notificationSoundFile:"/tmp/Um som.wav"}
const ctx={live:true}
test("eventos só quando habilitados e sem som ao bloquear",()=>{
    for(const e of ["plug","unplug","timer","volume","break","notification","login"]) {
        assert.equal(R.plan(e,setup,ctx)[0],e)
        assert.equal(R.plan(e,{},ctx),null)
        for(const k of ["locked","busy","preview","quiet","playing"])
            assert.equal(R.plan(e,setup,{...ctx,[k]:true}),null)
        assert.equal(R.plan(e,setup,{}),null)
        assert.equal(R.plan(e,{...setup,soundEnabled:false},ctx),null)
    }
    assert.equal(R.plan("constructor",setup,ctx),null)
    assert.equal(R.plan("exec",setup,ctx),null)
    assert.ok(R.plan("timer",{...setup,soundMuteMedia:false},{...ctx,playing:true}))
})
test("teste manual e notificação são os únicos com arquivo local",()=>{
    for(const event of ["notification","test"])
        assert.deepEqual([...R.plan(event,setup,ctx)],[event,"--theme","ananta","--volume","42","--file","/tmp/Um som.wav"])
    assert.equal(R.plan("timer",setup,ctx).length,5)
    assert.equal(R.plan("test",{},ctx).length,5)
    assert.equal(R.plan("test",setup,{...ctx,locked:true}),null)
    const tampered={...setup,notificationSoundFile:"https://invalid",soundTheme:"--evil",soundLevel:500}
    assert.deepEqual([...R.plan("test",tampered,ctx)],["test","--theme","ananta","--volume","100"])
})
test("mudanças de alimentação sem alerta na descoberta e após a perda do serviço",()=>{
    assert.equal(R.plug(null,true),"")
    assert.equal(R.plug(false,null),"")
    assert.equal(R.plug(false,false),"")
    assert.equal(R.plug(true,false),"plug")
    assert.equal(R.plug(false,true),"unplug")
})

