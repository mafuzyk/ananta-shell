import {readFileSync} from 'node:fs'
import {test} from 'node:test'
import assert from 'node:assert/strict'
import vm from 'node:vm'
const R = vm.createContext({})
vm.runInContext(readFileSync(new URL('../RecordRules.js', import.meta.url),'utf8'),R)
const output = {name:'DP-1',x:-1920,y:0,width:1920,height:1080}
const mk = (box=null,prefs={},screen=output)=>R.plan(screen,box,prefs,'Ananta-20261215-073915-445')
test('Never infer a different output, optional sound stays off',()=>{
    const job=mk()
    assert.deepEqual([...job.args], ['Ananta-20261215-073915-445','--monitor','DP-1','--fps','30','--format','mkv'])
    assert.ok(R.matches(job,output))
    assert.equal(R.matches(job,{...output,x:0}),false)
    assert.equal(R.matches(job,{...output,name:'DP-2'}),false)
    assert.equal(mk(null,{},null),null)
    assert.equal(mk(null,{},{...output,name:'-unknown'}),null)
})
test('Recording uses global logical geometry, even crop inside selection and a deliberate audio flag',()=>{
    const job=mk({x:81,y:1,width:801,height:601},{recordAudio:true,recordRate:'60',recordFormat:'mp4'})
    assert.deepEqual([...job.args].slice(3), ['--fps','60','--format','mp4','--audio','--region','-1839','1','800','600'])
    assert.ok(!mk(null,{recordAudio:'true'}).args.includes('--audio'))
    for (const change of [{x:-1},{y:1080},{x:1900},{height:1},{width:1.5},{y:NaN},{height:Infinity}])
        assert.equal(mk({...{x:81,y:1,width:800,height:600},...change}),null)
})
test('Recording timer never wraps across an hour or reports a negative time',()=>{
    assert.equal(R.duration(-30),'00:00')
    assert.equal(R.duration(65),'01:05')
    assert.equal(R.duration(7200),'2:00:00')
})
test('Explicit session and compositor role, no recording in editor, nested or locked',()=>{
    const sample={desktop:true,valid:true,role:'managed',backend:'jay',helper:'/usr/bin/wf-recorder'}
    assert.equal(R.allowed(sample),true)
    for(const change of [{valid:false},{desktop:false},{role:'attached'},{helper:''},{helper:'/tmp/wf-recorder'},{nested:true},{locked:true},{backend:'hyprland'},{role:'lab'}])
        assert.equal(R.allowed({...sample,...change}),false)
    const attached={...sample,role:'attached',backend:'hyprland',attached:true}
    assert.equal(R.allowed(attached),true)
    assert.equal(R.allowed({...attached,attached:false}),false)
})
test('Trusted immutable system bin paths pass and untrusted helper paths are rejected',()=>{
    const base={desktop:true,valid:true,role:'managed',backend:'jay'}
    for(const helper of [
        '/usr/bin/wf-recorder',
        '/bin/wf-recorder',
        '/usr/local/bin/wf-recorder',
        '/run/current-system/sw/bin/wf-recorder',
        '/run/wrappers/bin/wf-recorder',
        '/run/current-system/profile/bin/wf-recorder',
        '/nix/store/0123456789abcdef0123456789abcdef-wf-recorder-0.4.0/bin/wf-recorder'
    ]) assert.equal(R.allowed({...base,helper}),true,helper)
    for(const helper of [
        '',
        'wf-recorder',
        '/tmp/wf-recorder',
        '/home/u/wf-recorder',
        '/usr/bin/../tmp/wf-recorder',
        '/nix/store/../tmp/bin/wf-recorder',
        '/usr/bin/other',
        '/usr/bin/wf-recorder2'
    ]) assert.equal(R.allowed({...base,helper}),false,helper)
})

