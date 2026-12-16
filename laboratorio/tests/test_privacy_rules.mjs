import test from "node:test"
import assert from "node:assert/strict"
import vm from "node:vm"
import {readFileSync} from "node:fs"

const rules={}
vm.runInNewContext(readFileSync(new URL("../PrivacyRules.js",import.meta.url),"utf8"),rules)

// Same shape/numbers as Quickshell.Services.Pipewire 0.3.2 qmltypes.
const LINK_STATE={Error:0,Unlinked:1,Init:2,Negotiating:3,Allocating:4,Paused:5,Active:6}
const NODE_TYPE={Untracked:0,Audio:1,Video:2,Stream:4,Source:8,Sink:16,AudioSink:32,AudioSource:64,AudioDuplex:128,AudioOutStream:256,AudioInStream:512,VideoSource:1024,VideoSink:2048}

function node(id,properties={},extra={}) {
    return Object.assign({id,ready:true,properties,name:"",description:"",nickname:"",isStream:false,isSink:false},extra)
}
function link(id,source,target,state=LINK_STATE.Active) {
    return {id,source,target,state}
}
function snap(input={}) {
    return rules.snapshot({ready:true,linkState:LINK_STATE,nodeType:NODE_TYPE,nodes:[],links:[],...input})
}
function plain(value) {
    return JSON.parse(JSON.stringify(value))
}
function micSource(extra={}) {
    return node(10,{"media.class":"Audio/Source","device.description":"Microfone interno","node.name":"alsa_input.pci-0000_00_1f.3.analog-stereo"},extra)
}
function audioApp(extra={}) {
    return node(20,{"media.class":"Stream/Input/Audio","application.name":"Firefox","media.name":"Documento confidencial","window.title":"Segredo"},Object.assign({isStream:true,isSink:false},extra))
}

test("preferência usa prefs.option quando existe e cai para prefs.setup no DesktopProfile real",()=>{
    const calls=[]
    const withOption={option:(key,fallback)=>{calls.push([key,fallback]);return false}}
    assert.equal(rules.prefEnabled(withOption,"privacyIndicators",true),false)
    assert.deepEqual(calls,[["privacyIndicators",true]])
    assert.equal(rules.prefEnabled({option:()=>true},"privacyIndicators",true),true)
    assert.equal(rules.prefEnabled({option:()=>undefined},"privacyIndicators",true),true)
    assert.equal(rules.prefEnabled({option:()=>undefined},"privacyIndicators",false),false)
    // DesktopProfile.qml shape: no option(), values live in prefs.setup
    assert.equal(rules.prefEnabled({setup:{privacyIndicators:false},setTune(){}},"privacyIndicators",true),false)
    assert.equal(rules.prefEnabled({setup:{privacyIndicators:true}},"privacyIndicators",true),true)
    assert.equal(rules.prefEnabled({setup:{}},"privacyIndicators",true),true)
    assert.equal(rules.prefEnabled({privacyIndicators:false,setup:{}},"privacyIndicators",true),false)
    assert.equal(rules.prefEnabled(null,"privacyIndicators",true),true)
    assert.equal(rules.prefEnabled(null,"privacyIndicators",false),false)
})

test("sem vínculos ativos não há indicador",()=>{
    const s=snap({})
    assert.deepEqual(plain(s),{active:false,microphone:false,camera:false,sharing:false,symbol:"",labels:[],items:[]})
    assert.deepEqual(plain(rules.emptySnapshot()),plain(s))
})

test("microfone exige vínculo ativo de stream de captura com fonte de microfone",()=>{
    const mic=micSource(),app=audioApp()
    const s=snap({nodes:[mic,app],links:[link(1,mic,app)]})
    assert.equal(s.active,true)
    assert.equal(s.microphone,true)
    assert.equal(s.camera,false)
    assert.equal(s.sharing,false)
    assert.equal(s.symbol,"mic")
    assert.deepEqual(Array.from(s.labels),["Microfone"])
    assert.equal(s.items.length,1)
    const item=s.items[0]
    assert.equal(item.id,"mic:20")
    assert.equal(item.kind,"microphone")
    assert.equal(item.symbol,"mic")
    assert.equal(item.subject,"Firefox")
    assert.equal(item.subjectKey,"Aplicativo desconhecido")
    assert.equal(item.detailKey,"Microfone")
    assert.equal(item.device,"Microfone interno")
    assert.equal(item.origin,"app")
    assert.equal(item.confidence,"certain")
})

test("estado do vínculo, prontidão dos nós e referências vivas são respeitados",()=>{
    const mic=micSource(),app=audioApp()
    for(const state of [0,1,2,3,4,5]){
        assert.equal(snap({nodes:[mic,app],links:[link(1,mic,app,state)]}).active,false,`state ${state}`)
    }
    assert.equal(snap({nodes:[mic,app],links:[{id:1,source:mic,target:app}]}).active,false)
    assert.equal(snap({nodes:[mic,app],links:[link(1,mic,app,"6")]}).active,false)
    assert.equal(snap({nodes:[{...mic,ready:false},app],links:[link(1,mic,app)]}).active,false)
    assert.equal(snap({nodes:[mic,{...app,ready:false}],links:[link(1,mic,app)]}).active,false)
    assert.equal(snap({nodes:[mic],links:[link(1,mic,app)]}).active,false)
    assert.equal(snap({nodes:[app],links:[link(1,mic,app)]}).active,false)
    assert.equal(snap({nodes:[mic,app],links:[link(1,mic,mic)]}).active,false)
    assert.equal(snap({ready:false,nodes:[mic,app],links:[link(1,mic,app)]}).active,false)
    // numeric fallback for PwLinkState.Active when the enum is not supplied
    assert.equal(rules.snapshot({ready:true,nodes:[mic,app],links:[link(1,mic,app,6)]}).active,true)
    // stale duplicate node entries are ignored by id
    const stale={...mic,ready:false}
    assert.equal(snap({nodes:[stale,mic,app],links:[link(1,mic,app)]}).active,true)
})

test("monitor, reprodução de áudio/vídeo e dispositivos ociosos não contam",()=>{
    const appApp=node(21,{"media.class":"Stream/Input/Audio","application.name":"Gravador","media.role":"Capture"},{isStream:true})
    const monitors=[
        node(11,{"media.class":"Audio/Source/Monitor","device.description":"Saída"},{name:"alsa_output.pci.analog-stereo.monitor"}),
        node(12,{"media.class":"Audio/Source","device.description":"Monitor of Built-in Audio"},{description:"Monitor of Built-in Audio"}),
        node(13,{"media.class":"Audio/Source","node.monitor":"true","device.description":"Loopback"}),
        node(14,{"media.class":"Audio/Source","stream.monitor":true,"device.description":"Loopback"}),
        node(15,{"media.class":"Audio/Source","device.class":"monitor","device.description":"Loopback"}),
        node(16,{"media.class":"Audio/Source","media.role":"monitor","device.description":"Loopback"}),
        node(17,{"device.description":"Monitor of Speakers"},{description:"Monitor of Speakers"})
    ]
    monitors.forEach((monitor,i)=>{
        assert.equal(rules.classifyNode(monitor,NODE_TYPE),"monitor",`monitor ${i}`)
        const s=snap({nodes:[monitor,appApp],links:[link(i+1,monitor,appApp)]})
        assert.equal(s.active,false,`monitor ${i}`)
    })

    const sink=node(30,{"media.class":"Audio/Sink","node.name":"alsa_output.speakers","device.description":"Alto-falantes"})
    const playback=node(31,{"media.class":"Stream/Output/Audio","application.name":"Player","media.name":"Música"},{isStream:true})
    assert.equal(snap({nodes:[playback,sink],links:[link(1,playback,sink)]}).active,false)
    // app playback feeding a capture stream is not microphone use
    assert.equal(snap({nodes:[playback,appApp],links:[link(2,playback,appApp)]}).active,false)
    // idle microphone device with no active link
    assert.equal(snap({nodes:[micSource(),appApp],links:[]}).active,false)
    // video playback is ignored even when fed by a camera source
    const cam=node(40,{"media.class":"Video/Source","device.api":"v4l2","node.description":"Integrated Webcam"})
    const videoPlayback=node(41,{"media.class":"Stream/Output/Video","application.name":"Player"},{isStream:true})
    const videoSink=node(42,{"media.class":"Video/Sink","node.description":"Video sink"})
    assert.equal(snap({nodes:[cam,videoPlayback],links:[link(3,cam,videoPlayback)]}).active,false)
    assert.equal(snap({nodes:[videoPlayback,videoSink],links:[link(4,videoPlayback,videoSink)]}).active,false)
    assert.equal(snap({nodes:[cam,videoSink],links:[link(5,cam,videoSink)]}).active,false)
})

test("vários vínculos do mesmo stream contam uma vez e apps distintos geram itens distintos",()=>{
    const mic=micSource()
    const appA=node(20,{"media.class":"Stream/Input/Audio","application.name":"Firefox"})
    const appB=node(21,{"media.class":"Stream/Input/Audio","application.name":"Chromium"})
    const s=snap({nodes:[mic,appA,appB],links:[link(1,mic,appA),link(2,mic,appA),link(3,mic,appB)]})
    assert.equal(s.items.length,2)
    assert.deepEqual(Array.from(s.items,item=>item.subject),["Chromium","Firefox"])
    assert.deepEqual(Array.from(s.items,item=>item.id),["mic:21","mic:20"])
    // stereo/duplicate links on a single stream still yield one item
    const one=snap({nodes:[mic,appA],links:[link(1,mic,appA),link(2,mic,appA)]})
    assert.equal(one.items.length,1)
})

test("câmera é reconhecida por fonte v4l2 ou papel Camera e não vira compartilhamento de tela",()=>{
    const cam=node(40,{"media.class":"Video/Source","device.api":"v4l2","device.description":"Integrated Webcam","node.description":"Integrated Webcam","node.name":"v4l2_input_0"})
    const app=node(50,{"media.class":"Stream/Input/Video","application.name":"Chromium","media.role":"Camera","media.name":"Segredo da câmera"},{isStream:true})
    let s=snap({nodes:[cam,app],links:[link(1,cam,app)]})
    assert.equal(s.camera,true)
    assert.equal(s.sharing,false)
    assert.equal(s.microphone,false)
    assert.equal(s.symbol,"photo_camera")
    assert.deepEqual(Array.from(s.labels),["Câmera"])
    assert.equal(s.items.length,1)
    const item=s.items[0]
    assert.equal(item.id,"camera:50")
    assert.equal(item.kind,"camera")
    assert.equal(item.symbol,"photo_camera")
    assert.equal(item.subject,"Chromium")
    assert.equal(item.detailKey,"Câmera")
    assert.equal(item.device,"Integrated Webcam")
    assert.equal(item.origin,"app")
    assert.equal(item.confidence,"certain")
    assert.equal(JSON.stringify(s).includes("Segredo da câmera"),false)

    // role Camera alone (unknown source) is still a camera
    const unknown=node(42,{"media.class":"Video/Source","node.name":"pipewire-source-7","node.description":"Video source"})
    s=snap({nodes:[unknown,app],links:[link(2,unknown,app)]})
    assert.equal(s.camera,true)
    assert.equal(s.sharing,false)

    // no role on the stream, v4l2 source decides
    const plainApp=node(51,{"media.class":"Stream/Input/Video","application.name":"Firefox"},{isStream:true})
    s=snap({nodes:[cam,plainApp],links:[link(3,cam,plainApp)]})
    assert.equal(s.camera,true)
    assert.equal(s.sharing,false)
    assert.equal(s.items[0].id,"camera:51")

    // camera device alone, without an active link, is not in use
    assert.equal(snap({nodes:[cam],links:[]}).active,false)
    assert.equal(snap({nodes:[cam,app],links:[link(4,cam,app,LINK_STATE.Paused)]}).active,false)
})

test("captura de tela distingue fonte de monitor/portal e papel Screen/Window",()=>{
    const portal=node(60,{"media.class":"Video/Source","media.role":"Screen","node.name":"xdg-desktop-portal-hyprland","node.description":"Monitor eDP-1"})
    const app=node(70,{"media.class":"Stream/Input/Video","media.role":"Screen","application.name":"Firefox"},{isStream:true})
    let s=snap({nodes:[portal,app],links:[link(1,portal,app)]})
    assert.equal(s.sharing,true)
    assert.equal(s.camera,false)
    assert.equal(s.microphone,false)
    assert.equal(s.symbol,"screenshot_monitor")
    assert.deepEqual(Array.from(s.labels),["Tela compartilhada"])
    assert.equal(s.items.length,1)
    const item=s.items[0]
    assert.equal(item.id,"screen:70")
    assert.equal(item.kind,"screen")
    assert.equal(item.symbol,"screenshot_monitor")
    assert.equal(item.subject,"Firefox")
    assert.equal(item.detailKey,"Captura de tela")
    assert.equal(item.device,"Monitor eDP-1")
    assert.equal(item.origin,"monitor")
    assert.equal(item.confidence,"certain")

    // portal/monitor source without role, consumer without role: source hint decides
    const portal2=node(61,{"media.class":"Video/Source","node.name":"xdg-desktop-portal-wlr","node.description":"wayland monitor capture"})
    const obs=node(71,{"media.class":"Stream/Input/Video","application.name":"obs"},{isStream:true})
    s=snap({nodes:[portal2,obs],links:[link(2,portal2,obs)]})
    assert.equal(s.sharing,true)
    assert.equal(s.items[0].kind,"screen")
    assert.equal(s.symbol,"screenshot_monitor")

    // Window role alone means screen capture, not camera
    const source3=node(62,{"media.class":"Video/Source","node.name":"capture-node-3"})
    const zoom=node(72,{"media.class":"Stream/Input/Video","application.name":"Zoom","media.role":"Window"},{isStream:true})
    s=snap({nodes:[source3,zoom],links:[link(3,source3,zoom)]})
    assert.equal(s.sharing,true)
    assert.equal(s.camera,false)
    assert.equal(s.items[0].kind,"screen")
})

test("evidência ausente ou contraditória vira captura de vídeo genérica",()=>{
    const unknown=node(80,{"media.class":"Video/Source","node.name":"pipewire-source-3","node.description":"Generic video source"})
    const app=node(90,{"media.class":"Stream/Input/Video","application.name":"SomeApp"},{isStream:true})
    let s=snap({nodes:[unknown,app],links:[link(1,unknown,app)]})
    assert.equal(s.sharing,true)
    assert.equal(s.camera,false)
    assert.equal(s.microphone,false)
    assert.equal(s.symbol,"screenshot_region")
    assert.deepEqual(Array.from(s.labels),["Captura de vídeo"])
    assert.equal(s.items.length,1)
    assert.equal(s.items[0].id,"video:90")
    assert.equal(s.items[0].kind,"video")
    assert.equal(s.items[0].symbol,"screenshot_region")
    assert.equal(s.items[0].detailKey,"Captura de vídeo")
    assert.equal(s.items[0].origin,"unknown")
    assert.equal(s.items[0].confidence,"generic")

    // conflicting evidence: role Camera fed by a screen source -> generic
    const screenSource=node(81,{"media.class":"Video/Source","node.name":"xdg-desktop-portal-hyprland","media.role":"Screen"})
    const cameraRole=node(91,{"media.class":"Stream/Input/Video","media.role":"Camera","application.name":"App"},{isStream:true})
    s=snap({nodes:[screenSource,cameraRole],links:[link(2,screenSource,cameraRole)]})
    assert.equal(s.camera,false)
    assert.equal(s.sharing,true)
    assert.equal(s.items[0].kind,"video")
    assert.equal(s.items[0].confidence,"generic")
    assert.equal(s.symbol,"screenshot_region")

    // conflicting evidence: role Screen fed by a v4l2 camera -> generic
    const camera=node(82,{"media.class":"Video/Source","device.api":"v4l2","node.description":"USB Camera"})
    const screenRole=node(92,{"media.class":"Stream/Input/Video","media.role":"Screen","application.name":"App"},{isStream:true})
    s=snap({nodes:[camera,screenRole],links:[link(3,camera,screenRole)]})
    assert.equal(s.items[0].kind,"video")
    assert.equal(s.items[0].confidence,"generic")
    assert.equal(s.camera,false)
    assert.equal(s.sharing,true)

    // camera plus an unknown source on the same stream -> generic
    const cam2=node(84,{"media.class":"Video/Source","device.api":"libcamera","node.description":"IR Camera"})
    const multi=node(93,{"media.class":"Stream/Input/Video","application.name":"App"},{isStream:true})
    s=snap({nodes:[cam2,unknown,multi],links:[link(4,cam2,multi),link(5,unknown,multi)]})
    assert.equal(s.items.length,1)
    assert.equal(s.items[0].kind,"video")
    assert.equal(s.items[0].confidence,"generic")

    // role-less consumer fed by a video playback stream -> generic video
    const playback=node(83,{"media.class":"Stream/Output/Video","application.name":"mpv"},{isStream:true})
    s=snap({nodes:[playback,app],links:[link(6,playback,app)]})
    assert.equal(s.items[0].kind,"video")
    assert.equal(s.items[0].confidence,"generic")

    // capture stream with no active link is idle
    assert.equal(snap({nodes:[unknown,app],links:[]}).active,false)
})

test("gravação local entra pelo screencast e combina com indicadores do PipeWire",()=>{
    let s=snap({screencastActive:true})
    assert.equal(s.active,true)
    assert.equal(s.sharing,true)
    assert.equal(s.microphone,false)
    assert.equal(s.camera,false)
    assert.equal(s.symbol,"capture")
    assert.deepEqual(Array.from(s.labels),["Gravação da tela"])
    assert.equal(s.items.length,1)
    const rec=s.items[0]
    assert.equal(rec.id,"local:screencast")
    assert.equal(rec.kind,"recording")
    assert.equal(rec.symbol,"capture")
    assert.equal(rec.subject,"")
    assert.equal(rec.subjectKey,"Gravação local da tela")
    assert.equal(rec.detailKey,"Gravação da tela")
    assert.equal(rec.device,"")
    assert.equal(rec.origin,"local")
    assert.equal(rec.confidence,"certain")

    // recording still shows when PipeWire is not ready; stale nodes are ignored
    const mic=micSource(),app=audioApp()
    s=snap({ready:false,nodes:[mic,app],links:[link(1,mic,app)],screencastActive:true})
    assert.equal(s.microphone,false)
    assert.equal(s.sharing,true)
    assert.equal(s.items.length,1)
    assert.equal(s.items[0].kind,"recording")

    // microphone + local recording
    s=snap({nodes:[mic,app],links:[link(1,mic,app)],screencastActive:true})
    assert.equal(s.microphone,true)
    assert.equal(s.sharing,true)
    assert.equal(s.camera,false)
    assert.deepEqual(Array.from(s.labels),["Microfone","Gravação da tela"])
    assert.equal(s.symbol,"capture")
    assert.deepEqual(Array.from(s.items,item=>item.kind),["microphone","recording"])

    // explicit false adds nothing
    assert.equal(snap({screencastActive:false}).active,false)
})

test("combinações mantêm ordem estável de itens, rótulos e símbolo",()=>{
    const mic=micSource()
    const micApp=audioApp()
    const cam=node(40,{"media.class":"Video/Source","device.api":"v4l2","device.description":"Integrated Webcam"})
    const camApp=node(50,{"media.class":"Stream/Input/Video","application.name":"Chromium","media.role":"Camera"},{isStream:true})
    const portal=node(60,{"media.class":"Video/Source","node.name":"xdg-desktop-portal-hyprland","node.description":"Monitor eDP-1"})
    const shareApp=node(70,{"media.class":"Stream/Input/Video","application.name":"Firefox","media.role":"Screen"},{isStream:true})
    const unknown=node(80,{"media.class":"Video/Source","node.name":"pipewire-source-3","node.description":"Generic video source"})
    const genericApp=node(90,{"media.class":"Stream/Input/Video","application.name":"SomeApp"},{isStream:true})
    const nodes=[mic,micApp,cam,camApp,portal,shareApp,unknown,genericApp]
    const links=[link(5,portal,shareApp),link(1,mic,micApp),link(3,cam,camApp),link(7,unknown,genericApp)]
    const s=snap({nodes,links,screencastActive:true})
    assert.deepEqual(Array.from(s.items,item=>item.kind),["microphone","camera","screen","video","recording"])
    assert.deepEqual(Array.from(s.labels),["Microfone","Câmera","Tela compartilhada","Captura de vídeo","Gravação da tela"])
    assert.equal(s.microphone,true)
    assert.equal(s.camera,true)
    assert.equal(s.sharing,true)
    assert.equal(s.symbol,"screenshot_monitor")
    assert.deepEqual(Array.from(s.items,item=>item.id),["mic:20","camera:50","screen:70","video:90","local:screencast"])

    // link arrival order must not change the snapshot
    const reversed=snap({nodes,links:links.slice().reverse(),screencastActive:true})
    assert.deepEqual(plain(reversed),plain(s))

    // microphone + camera only
    const cm=snap({nodes,links:[link(1,mic,micApp),link(3,cam,camApp)]})
    assert.deepEqual(Array.from(cm.labels),["Microfone","Câmera"])
    assert.equal(cm.symbol,"photo_camera")
    assert.equal(cm.sharing,false)

    // microphone + camera + generic video: photo camera is replaced by generic capture
    const cmg=snap({nodes,links:[link(1,mic,micApp),link(3,cam,camApp),link(7,unknown,genericApp)]})
    assert.deepEqual(Array.from(cmg.labels),["Microfone","Câmera","Captura de vídeo"])
    assert.equal(cmg.symbol,"screenshot_region")

    // generic video only
    const gv=snap({nodes,links:[link(7,unknown,genericApp)]})
    assert.deepEqual(Array.from(gv.labels),["Captura de vídeo"])
    assert.equal(gv.symbol,"screenshot_region")
    assert.equal(gv.sharing,true)
    assert.equal(gv.camera,false)

    // screen + generic video share the sharing flag without collapsing into camera
    const sv=snap({nodes,links:[link(5,portal,shareApp),link(7,unknown,genericApp)]})
    assert.deepEqual(Array.from(sv.labels),["Tela compartilhada","Captura de vídeo"])
    assert.equal(sv.symbol,"screenshot_monitor")
    assert.equal(sv.camera,false)
})

test("nomes são saneados e nenhum conteúdo de mídia é exposto",()=>{
    const mic=micSource()
    const app=node(20,{"media.class":"Stream/Input/Audio","application.name":"  Player\n\tMalicioso  ","media.name":"Faixa secreta","window.title":"Título confidencial","application.process.binary":"player-bin"})
    let s=snap({nodes:[mic,app],links:[link(1,mic,app)]})
    assert.equal(s.items[0].subject,"Player Malicioso")
    const text=JSON.stringify(s)
    assert.equal(text.includes("Faixa secreta"),false)
    assert.equal(text.includes("Título confidencial"),false)
    assert.equal(text.includes("Documento confidencial"),false)
    assert.equal(text.includes("Segredo"),false)

    // identity fallbacks: process binary, then node.name, then empty + key
    const bin=node(21,{"media.class":"Stream/Input/Audio","application.process.binary":"bin-app","client.name":"client-app"})
    assert.equal(snap({nodes:[mic,bin],links:[link(2,mic,bin)]}).items[0].subject,"bin-app")
    const unnamed=node(22,{"media.class":"Stream/Input/Audio"},{name:"unnamed-app"})
    assert.equal(snap({nodes:[mic,unnamed],links:[link(3,mic,unnamed)]}).items[0].subject,"unnamed-app")
    const anon=node(23,{"media.class":"Stream/Input/Audio"})
    s=snap({nodes:[mic,anon],links:[link(4,mic,anon)]})
    assert.equal(s.items[0].subject,"")
    assert.equal(s.items[0].subjectKey,"Aplicativo desconhecido")

    // long names are truncated, including device names
    const long=node(24,{"media.class":"Stream/Input/Audio","application.name":"A".repeat(200)})
    s=snap({nodes:[mic,long],links:[link(5,mic,long)]})
    assert.equal(s.items[0].subject.length,72)
    assert.equal(s.items[0].subject.endsWith("…"),true)
    const longDev=node(25,{"media.class":"Audio/Source","device.description":"B".repeat(300)})
    const app2=node(26,{"media.class":"Stream/Input/Audio","application.name":"App"})
    s=snap({nodes:[longDev,app2],links:[link(6,longDev,app2)]})
    assert.equal(s.items[0].device.length,72)
    assert.equal(s.items[0].device.endsWith("…"),true)

    // exposed items carry only display fields, never node/property/link references
    s=snap({nodes:[mic,app],links:[link(1,mic,app)]})
    assert.deepEqual(Object.keys(s.items[0]).sort(),["confidence","detailKey","device","id","kind","origin","subject","subjectKey","symbol"])
})

test("classificação distingue monitor, apps, câmera, captura de tela e reprodução, inclusive por flags",()=>{
    assert.equal(rules.classifyNode(node(1,{"media.class":"Audio/Source"}),NODE_TYPE),"mic-source")
    assert.equal(rules.classifyNode(node(1,{"media.class":"Audio/Source","node.name":"alsa_output.x.monitor"}),NODE_TYPE),"monitor")
    assert.equal(rules.classifyNode(node(1,{"media.class":"Audio/Duplex"}),NODE_TYPE),"mic-source")
    assert.equal(rules.classifyNode(node(1,{"media.class":"Stream/Input/Audio"}),NODE_TYPE),"audio-capture")
    assert.equal(rules.classifyNode(node(1,{"media.class":"Stream/Output/Audio"}),NODE_TYPE),"audio-playback")
    assert.equal(rules.classifyNode(node(1,{"media.class":"Video/Source","device.api":"v4l2"}),NODE_TYPE),"camera-source")
    assert.equal(rules.classifyNode(node(1,{"media.class":"Video/Source","node.name":"xdg-desktop-portal-hyprland"}),NODE_TYPE),"screen-source")
    assert.equal(rules.classifyNode(node(1,{"media.class":"Video/Source","node.name":"pipewire-source-3"}),NODE_TYPE),"video-source-unknown")
    assert.equal(rules.classifyNode(node(1,{"media.class":"Stream/Input/Video"}),NODE_TYPE),"video-capture")
    assert.equal(rules.classifyNode(node(1,{"media.class":"Stream/Output/Video"}),NODE_TYPE),"video-playback")
    assert.equal(rules.classifyNode(node(1,{"media.class":"Video/Sink"}),NODE_TYPE),"video-sink")

    // flags-only fallback before media.class is published
    const mic=micSource()
    const flagCapture=node(25,{}, {isStream:true,isSink:false,type:NODE_TYPE.Audio|NODE_TYPE.Stream|NODE_TYPE.AudioInStream})
    let s=snap({nodes:[mic,flagCapture],links:[link(1,mic,flagCapture)]})
    assert.equal(s.microphone,true)
    assert.equal(s.items[0].id,"mic:25")
    assert.equal(s.items[0].subject,"")
    const flagPlayback=node(26,{}, {isStream:true,isSink:true,type:NODE_TYPE.Audio|NODE_TYPE.Stream|NODE_TYPE.AudioOutStream})
    const sink=node(30,{"media.class":"Audio/Sink"})
    assert.equal(snap({nodes:[flagPlayback,sink],links:[link(2,flagPlayback,sink)]}).active,false)
    const flagSource=node(27,{}, {isSink:false,type:NODE_TYPE.Audio|NODE_TYPE.Source|NODE_TYPE.AudioSource})
    const app=node(28,{"media.class":"Stream/Input/Audio","application.name":"App"})
    s=snap({nodes:[flagSource,app],links:[link(3,flagSource,app)]})
    assert.equal(s.microphone,true)
    assert.equal(s.items[0].id,"mic:28")
})
