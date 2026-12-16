import test from "node:test"
import assert from "node:assert/strict"
import {readFileSync} from "node:fs"
import {runInNewContext} from "node:vm"

const file = name=>readFileSync(new URL("../"+name,import.meta.url),"utf8")
const schema=JSON.parse(file("tuning.json")), api={}
runInNewContext(file("Looks.js"),api)
const groups=api.preferenceGroups(schema), fields=groups.flatMap(g=>g.fields)
const local=x=>JSON.parse(JSON.stringify(x))

test("Catálogo bilíngue, valores padrão válidos e nomes exclusivos",()=>{
    const ids=new Set()
    for(const group of groups){
        assert.ok(group.id && group.title && group.en && group.icon && group.fields.length)
        for(const f of group.fields) {
            assert.ok(f.title && f.en && /^[a-z][A-Za-z0-9]+$/.test(f.id) && !ids.has(f.id), f.id)
            ids.add(f.id)
            if(f.choices) {
                const keys=f.choices.map(o=>o[0])
                assert.equal(keys.length,new Set(keys).size,f.id)
                assert.ok(f.choices.every(o=>o[1] && o[2]))
            }
            assert.equal(api.validPreference(f,f.value),true,f.id)
            for (const bad of [null,{},["oops"],Number.NaN]) assert.equal(api.validPreference(f,bad),false,f.id)
        }
    }
    const map=api.preferenceIndex(groups)
    const values=api.preferenceValues(map,{}, {})
    assert.deepEqual(local(values),Object.fromEntries(fields.map(f=>[f.id,f.value])))
})

test("wallpaper audio is opt-in, local and preserves zero volume independently of mute",()=>{
    const map=api.preferenceIndex(groups)
    const values=api.preferenceValues(map,{}, {})
    assert.equal(values.videoWallpaperSound,false)
    assert.equal(values.videoWallpaperVolume,25)
    const sound={videoWallpaperSound:true,videoWallpaperVolume:0}
    assert.deepEqual(local(api.cleanPreferences(map,sound,true)),sound)
    assert.deepEqual(local(api.cleanPreferences(map,sound,false)),{})
    for (const volume of [0,1,37,100]) assert.equal(api.validPreference(map.videoWallpaperVolume,volume),true)
    for (const bad of [-1,101,"20",true,0.5]) assert.equal(api.validPreference(map.videoWallpaperVolume,bad),false)
    assert.equal(api.preferenceValues(map,{videoWallpaperSound:true},{}).videoWallpaperSound,false)
})

test("App icon theme is a local identifier, not a path or shareable preference",()=>{
    const map=api.preferenceIndex(groups),field=map.appIconTheme
    assert.equal(field?.local,true)
    assert.equal(field.value,"")
    for (const bad of ["file:///x","X/Y","A\\B","..","Ab..c","-dash","$HOME","Hi there","A".repeat(129),"b\n","<b>"])
        assert.equal(api.validPreference(field,bad),false,bad)
    for (const good of ["","Breeze","Dawn.2+1","_night","A".repeat(128)])
        assert.equal(api.validPreference(field,good),true,good)
    const value={appIconTheme:"Breeze"}
    assert.deepEqual(local(api.cleanPreferences(map,value,false)),{})
    assert.deepEqual(local(api.cleanPreferences(map,value,true)),value)
})

test("Icon batches are bounded, unique and only based on icon names",()=>{
    const rows=[{icon:"code"},{icon:"code"},{icon:"/home/some/file.svg"},{icon:"../x"},
                {icon:"__proto__"},{icon:123},{icon:"org.sky.Folder"},{icon:"abc..abc"},{title:"client-id"},null]
    assert.deepEqual(local(api.themeIconNames(rows)),["code","org.sky.Folder"])
    const names=api.themeIconNames(Array.from({length:700},(_,i)=>({icon:"app-"+i})))
    assert.equal(names.length,512)
    assert.equal(names[511],"app-511")
    const map=api.iconBatch({code:"/icons/Tema dos ícones/apps/code.svg"},["code","empty"])
    assert.deepEqual(local(map),{code:"/icons/Tema dos ícones/apps/code.svg"})
    for(const invalid of [null,[],{wrong:"/icons/unknown.png"},{code:"javascript:bad"},
       {code:"../bad.png"},{code:"/icons/../bad.png"},{code:"/icons/demo.png\n"},
       {code:"/icons/bad.desktop"},{code:"//host/demo.svg"}])
        assert.equal(api.iconBatch(invalid,["code"]),null)
})

test("Somente alterações válidas viajam com o estilo",()=>{
    const map=api.preferenceIndex(groups)
    const broken=JSON.parse('{"__proto__":{"custom":true},"trayEnabled":true,"volumeLimit":145,"barOutline":99,"clockSeconds":true,"clockTime":"A\\u0000B","barHide":"true","controlTiles":["wifi","wifi","mic","volume","clock","dnd"],"trayLimit":2}')
    const visual=local(api.cleanPreferences(map,broken,false))
    assert.deepEqual(visual,{clockSeconds:true,trayLimit:2})
    assert.deepEqual(local(api.cleanPreferences(map,broken,true)),{trayEnabled:true,volumeLimit:145})
    const prefs=api.preferenceValues(map,broken,{})
    assert.equal(prefs.volumeLimit,100)
    assert.equal(prefs.trayEnabled,false)
    assert.deepEqual(local(api.clean({tuning:broken,deviceOptions:broken},[],map)),{tuning:visual})
    assert.deepEqual(local(api.clean({tuning:[]},[],map)),{})
    const style=api.factory(1,[[["menu"],[],[]],[["menu"],[],[]],[["menu"],[],[]]])
    const saved=api.snapshot({...style,bars:[style.groups,style.groups,style.groups],tuning:visual,deviceOptions:broken})
    assert.deepEqual(local(saved.tuning),visual)
    assert.ok(!("deviceOptions" in saved))
    const looks=api.customData([{id:"look-1234567890123",name:"Meu tema",data:saved}],["menu"],map)
    assert.deepEqual(local(looks[0].data.tuning),visual)
})

test("Ordem sem duplicação e coluna opcional no rodapé",()=>{
    const map=api.preferenceIndex(groups)
    const actions=["display","wallpaper","notices","clipboard"]
    assert.deepEqual(local(api.cleanPreferences(map,{controlActions:actions},false)),{controlActions:actions})
    assert.equal(api.validPreference(map.controlActions,["display","wallpaper"]),false)
    assert.equal(api.validPreference(map.controlActions,["display","display","menu"]),false)
    assert.equal(api.validPreference(map.controlActions,["unavailable","display","menu"]),false)
    assert.equal(api.validPreference(map.trayHidden,"a,b,/tmp/file"),false)
    assert.equal(api.validPreference(map.trayHidden,"Steam, Zoom, org.kde.StatusNotifier"),true)
    assert.equal(api.validPreference(map.clockTime,"HH:mm AP"),true)
    assert.equal(api.validPreference(map.clockTime,"a\nbc"),false)
})

test("weekly alarms stay on the device and reject duplicates or ambiguous dates",()=>{
    const map=api.preferenceIndex(groups),field=map.clockAlarms
    const clockAlarms=["00:00:1:1111100","20:30:0:0010011","23:59:0:0000000"]
    assert.equal(field.local,true)
    assert.deepEqual(local(api.cleanPreferences(map,{clockAlarms},true)),{clockAlarms})
    assert.deepEqual(local(api.cleanPreferences(map,{clockAlarms},false)),{})
    for(const v of [clockAlarms.concat(clockAlarms),["24:00:1:1111100"],["02:60:0:1111100"],
        ["12:35:2:1111111"],["12:34:1:000000"],["12:34:1:000000x"],[1],[[clockAlarms[0]]],true])
        assert.equal(api.validPreference(field,v),false)
})

test("Night light copy covers Hyprland and Jay sessions",()=>{
    const field=api.preferenceIndex(groups).nightMode
    assert.match(field.tip,/Hyprland/)
    assert.match(field.tip,/Jay/)
    assert.match(field.hint,/Hyprland/)
    assert.match(field.hint,/Jay/)
})

test("Six independently configurable buttons, shared choices, no device paths in a look",()=>{
    const groups=api.preferenceGroups(schema)
    const buttons=groups.find(g=>g.id==="buttons")
    const index=api.preferenceIndex(groups)
    assert.equal(buttons.repeat,6)
    assert.equal(buttons.fields.length,schema.find(g=>g.id==="buttons").fields.length*6)
    assert.deepEqual(schema,JSON.parse(file("tuning.json")))
    for(let i=1;i<=6;i++) {
        const id="button"+i
        for(const gesture of ["Left","Middle","Right","Up","Down"]){
            const f=index[id+gesture]
            assert.equal(f.slot,i)
            assert.ok(api.validPreference(f,"dashboard"))
            assert.ok(!api.validPreference(f,"exec /bin/true"))
            assert.equal(f.choices,index.button1Left.choices)
        }
        assert.equal(index[id+"File"].local,true)
        assert.equal(index[id+"File"].browse,id+"File")
    }
    const raw={button1Left:"notepad",button4File:"/tmp/a",button2Glyph:"not_an_icon",
        button5Text:"🎵 Rádio",button6Hover:true,button2Left:"exec",button7Left:"timer"}
    assert.deepEqual(local(api.cleanPreferences(index,raw,false)),{button1Left:"notepad",button5Text:"🎵 Rádio",button6Hover:true})
    assert.deepEqual(local(api.cleanPreferences(index,raw,true)),{button4File:"/tmp/a"})
})

