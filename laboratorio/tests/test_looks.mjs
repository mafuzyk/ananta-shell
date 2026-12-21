// Run with node --test laboratorio/tests/test_looks.mjs. No display or dbus.
import test from "node:test"
import assert from "node:assert/strict"
import {readFileSync} from "node:fs"
import {runInNewContext} from "node:vm"

const looks = {}
runInNewContext(readFileSync(new URL("../Looks.js",import.meta.url),"utf8"), looks)
const bars = [
    [["spaces","active"],["agenda"],["controls"]],
    [["menu"],["dock"],["dashboard"]],
    [["weather"],["dock","spaces"],["agenda","controls"]]
]
const ids = ["dashboard","menu","weather","now","wallpaper","agenda","dock","spaces","windows",
    "notices","controls","system","settings","keys","active","avatar","traffic","search","menubar","lock","battery","wave"]
const local = value => JSON.parse(JSON.stringify(value))
const paths = Object.fromEntries(looks.systems.map(s=>[s.key,"/desktops/"+s.key+".png"]))

test("Menu e dicas mantêm a tonalidade da paleta quando o painel escuro perde contraste",()=>{
    for (const [surface,ink,accent,check] of [
        ["#fcf8ff","#1b1b1f","#4f5b92","#ffffff"],
        ["#1b1b1f","#e4e1e6","#b9c4ff","#1c285d"],
        ["#000000","#ffffff","#383953","#17122b"],
    ]) {
        const panelColor = "#191729"
        const panel = looks.popupSurface({colors:{surface}, ink, panelColor})
        assert.equal(panel, surface === "#fcf8ff" ? surface : panelColor)
        const fill = looks.fitAccent(accent,panel)
        assert.ok(looks.contrastRatio(looks.fitAccent(ink,panel,7),panel) >= 7)
        assert.ok(looks.contrastRatio(fill,panel) >= 4.5)
        assert.ok(looks.contrastRatio(looks.fitAccent(check,fill),fill) >= 4.5)
    }
})

test("Presets seguem o tom aplicado, incluindo automático, sistema e dados inválidos",()=>{
    for (const host of ["light","dark"]) {
        for (const tone of ["auto","dark","light","",null,undefined,"invalido"]) {
            assert.equal(looks.presetTone(tone,true,host),host)
            const expected = tone === "auto" ? "dark" : ["light","dark"].includes(tone) ? tone : host
            assert.equal(looks.presetTone(tone,false,host),expected)
        }
    }
})

test("Prévia de outro tom reagenda a extração cancelada, mesmo com a mesma chave",()=>{
    const matugen=readFileSync(new URL("../Matugen.qml",import.meta.url),"utf8")
    for (const mode of ["dark","light"]) for (const oled of [true,false]) {
        const deferred=[]
        let scheduled=0
        const env={mode,oled,wallpaper:"/cena.jpg",scheme:"tonal-spot",follow:true,Looks:looks,
            _cancel(){}, _queue(){scheduled++}, Qt:{callLater:fn=>deferred.push(fn)}}
        env.root=env
        for (const name of ["_effectiveMode","_automaticKey","_scheduleAutomatic","acceptPreview"]) {
            const start=matugen.indexOf("    function "+name+"(")
            assert.ok(start >= 0)
            runInNewContext(matugen.slice(start,matugen.indexOf("\n    }",start)+6),env)
        }
        env._lastAutomaticKey=env._automaticKey()
        env.acceptPreview({surface:"#121212"},mode==="dark"?"light":"dark")
        deferred.splice(0).forEach(fn=>fn())
        assert.equal(scheduled,1)
        env.acceptPreview({surface:"#121212"},mode)
        env._scheduleAutomatic()
        assert.equal(scheduled,1)
        assert.equal(env.appliedMode,mode)
        assert.equal(env.appliedOled,oled)
    }
})

test("Os três estilos da shell têm todos os controles e aceitam salvar e restaurar",()=>{
    for(let i=0;i<3;i++){
        const preset=looks.factory(i,bars)
        const saved=looks.snapshot({...preset,bars})
        assert.deepEqual(local(preset),local(saved))
        assert.deepEqual(local(looks.clean(saved,ids)),local(saved))
        assert.ok(looks.validGroups(preset.groups,ids))
    }
})
test("O estilo Ananta tem preset próprio, paleta com contraste e geometria côncava",()=>{
    assert.equal(looks.builtin.length,4)
    assert.equal(looks.builtin[3].id,"ananta")
    const preset=looks.factory(3,bars)
    assert.equal(preset.barStyle,"concave")
    assert.equal(preset.barHeight,40)
    assert.equal(preset.barRadius,24)
    assert.equal(preset.barMargin,0)
    assert.equal(preset.dockStyle,"glass")
    assert.equal(preset.dockMode,"hover")
    assert.equal(preset.panelCurve,"round")
    assert.equal(preset.widgetLayout,"sides")
    assert.equal(preset.widgetGlass,true)
    const saved=looks.snapshot({...preset,bars})
    assert.deepEqual(local(preset),local(saved))
    assert.deepEqual(local(looks.clean(saved,ids)),local(saved))
    assert.ok(looks.validGroups(preset.groups,ids))
    for(const mode of ["dark","light"]) {
        const p=looks.palette("ananta",mode)
        for(const [fg,bg] of [["on_surface","surface"],["primary","surface"],["secondary","surface"],
            ["tertiary","surface"],["on_primary","primary"],["on_surface","surface_container_highest"]])
            assert.ok(looks.contrastRatio(p[fg],p[bg])>=4.5,mode+" "+fg+" "+bg)
    }
    assert.equal(looks.palette("ananta","dark").surface,"#12131e")
    assert.equal(looks.palette("ananta","light").surface,"#f5f3fc")
})
test("A barra do Windows 8.1 usa os tokens Metro sem alterar as chamadas de três argumentos",()=>{
    for(const dark of [false,true]) {
        const colors=looks.barSkinColors("fluent",false,dark,true)
        assert.equal(colors.dark,dark)
        assert.equal(colors.surface,dark?"#14181f":"#eef2f6")
        assert.equal(colors.accent,dark?"#4cc2ff":"#0067c0")
        assert.ok(looks.contrastRatio(colors.ink,colors.surface)>=4.5)
    }
    assert.deepEqual(local(looks.barSkinColors("fluent",false,true,false)),
        local(looks.barSkinColors("fluent",false,true)))
    assert.equal(looks.barSkinColors("fluent",false,true,true).surface,"#14181f")
})
test("Cinco estilos de sistema com grupos, fundos, controles e lançadores próprios",()=>{
    const expected = {
        plasma:["breeze","bottom","kickoff","off","off"],
        windows:["fluent","bottom","start","off","trash"],
        windows81:["fluent","bottom","grid","off","trash"],
        macos:["apple","top","launchpad","fixed","off"],
        ubuntu:["yaru","top","overview","fixed","home"]
    }
    assert.equal(looks.systems.length,5)
    for(const item of looks.systems) {
        const profile = looks.systemLook(item,paths,bars)
        const p = profile.data
        assert.equal(profile.id,"system:"+item.key)
        assert.equal(p.dockLayout,item.key==="ubuntu"?"bar":"compact")
        assert.deepEqual([p.barTheme,p.barEdge,p.launcherMode,p.dockMode,p.desktopIcon],expected[item.key])
        assert.equal(p.barTheme,p.controlsTheme)
        for(const field of ["wallpaperTheme","dashboardTheme","settingsTheme","switcherTheme","notificationsTheme","calendarTheme","lockTheme"])
            assert.equal(p[field],"auto",field)
        assert.equal(profile.backdrop.wallpaper,paths[item.key])
        assert.equal(looks.safeBackdrop(profile.backdrop).follow,false)
        assert.equal(Object.keys(profile.backdrop.colors).length,9)
        assert.deepEqual(local(looks.clean(p,ids)),local(p))
        assert.equal(p.widgetsVisible,false)
        assert.equal(looks.systemLook(item,{},bars).backdrop.wallpaper,"")
    }
    const win81 = looks.systems.find(item=>item.key==="windows81")
    const profile = looks.systemLook(win81,paths,bars)
    assert.equal(profile.name,"Windows 8.1 Revamped")
    assert.equal(profile.data.panelCurve,"square")
    assert.equal(profile.data.barRadius,0)
    assert.deepEqual(local(profile.data.groups[0]),['menu','dock'])
    for(const skin of ['apple','yaru','fluent','breeze']) {
        for(const dark of [false,true]) assert.equal(looks.barSkinColors(skin,false,dark).dark,dark)
        const light=looks.palette(skin,'light'), dark=looks.palette(skin,'dark')
        assert.ok(looks.luminance(light.surface)>.6 && looks.luminance(dark.surface)<.2)
        assert.ok(looks.contrastRatio(light.surface,light.on_surface)>=7)
    }
    assert.equal(profile.backdrop.wallpaper,paths.windows81)
    assert.equal(profile.asset,"windows81")
    assert.equal(profile.backdrop.colors.primary,looks.themeTokens("metro",true).accent)
    assert.equal(profile.backdrop.colors.surface,"#14181f")
    assert.equal(looks.systemLook(win81,{windows:"/only-windows.png"},bars).backdrop.wallpaper,"")
    assert.equal(looks.systemLook(win81,{windows:"/only-windows.png",windows81:"/metro-revamped.webp"},bars).backdrop.wallpaper,"/metro-revamped.webp")
    assert.equal(looks.systemLook(win81,{windows81:"/metro-revamped.webp"},bars).backdrop.wallpaper,"/metro-revamped.webp")
})
test("Comprimento da dock sobrevive a perfis e só migra o Ubuntu original",()=>{
    const old={lookId:"system:ubuntu",dockStyle:"rail",barTheme:"yaru",dockSize:39}
    assert.equal(looks.dockLayout(old),"bar")
    for (const override of [{lookId:"profile"},{barTheme:"apple"},{dockStyle:"cards"},{dockLayout:"compact"}])
        assert.equal(looks.dockLayout({...old,...override}),"compact")
    assert.equal(looks.dockLayout({dockLayout:"bar",dockStyle:"glass"}),"bar")
    for (const dockLayout of ["compact","bar"]) {
        const saved=looks.snapshot({...old,dockLayout,bars,deckStyle:0})
        assert.equal(looks.clean(saved,ids).dockLayout,dockLayout)
        assert.equal(saved.dockSize,39)
    }
    assert.equal(looks.clean({dockLayout:"unknown"},ids).dockLayout,undefined)
})
test("Modo automático segue a barra do estilo, sem anular um modo explícito",()=>{
    for(const s of looks.systems) {
        const style=looks.systemLook(s,paths,bars).data
        assert.equal(style.settingsTone,"auto")
        const skin=style.barTheme
        assert.equal(looks.darkScheme(skin,"auto",10,false),["yaru","apple"].includes(skin))
        assert.equal(looks.darkScheme(skin,"auto",22,false),true)
        assert.equal(looks.darkScheme(skin,"auto",10,true),true)
        assert.equal(looks.darkScheme(skin,"light",22,false),false)
        assert.equal(looks.darkScheme(skin,"dark",10,false),true)
        for(const hour of [2,5,6,12,17,18,23]) {
            const dim=looks.darkScheme(skin,"auto",hour,false)
            assert.equal(looks.barSkinColors(skin,false,dim).dark,dim)
        }
    }
})
test("Combinação salva sobrevive à serialização sem editar o perfil de origem",()=>{
    const original = looks.systemLook(looks.systems.find(s=>s.key==="macos"),paths,bars)
    const windows = looks.systemLook(looks.systems.find(s=>s.key==="windows"),paths,bars)
    const data = {...original.data,dockEdge:"left",dockStyle:"rail",launcherMode:"kickoff",
        controlsTheme:"yaru",wallpaperTheme:"breeze",dashboardTheme:"fluent"}
    const record={id:"look-1797243744217",name:"  Mistura  ",data,backdrop:windows.backdrop}
    const [copy] = looks.customData(local([record,record]),ids)
    assert.equal(copy.name,"Mistura")
    assert.equal(copy.backdrop.wallpaper,paths.windows)
    assert.equal(copy.data.controlsTheme,"yaru")
    assert.equal(copy.data.wallpaperTheme,"breeze")
    assert.equal(copy.data.dashboardTheme,"fluent")
    assert.equal(copy.data.barTheme,"apple")
    assert.equal(copy.data.dockEdge,"left")
    assert.equal(copy.data.launcherMode,"kickoff")
    assert.equal(copy.data.barAlpha,20)
    assert.equal(original.data.launcherMode,"launchpad")
    assert.equal(looks.customData([record,record],ids).length,1)
    assert.deepEqual(local(copy.data),local(data))
})
test("Não aceita grupos inválidos nem incorpora dados de tarefas e atalhos",()=>{
    for(const broken of [[[],[],[]],[["unknown"],[],[]],[["menu"],["menu"],[]],[["agenda"]],null]) {
        assert.equal(looks.validGroups(broken,ids),false)
        assert.equal(looks.clean({groups:broken},ids).groups,undefined)
    }
    const input={slots:["files"],todos:[{done:false}],keys:"logo-k",barTheme:"extra",notes:["nota"],
        barHeight:Infinity,launcherMode:"grid",useFavorites:true,barAlpha:-1,controlPlace:"left",
        positions:{weather:{x:2,y:-1,zoom:5},clock:{x:NaN,y:5},bad:{x:.5,y:.5}}}
    assert.deepEqual(local(looks.clean(input,ids)),{launcherMode:"grid",useFavorites:true,controlPlace:"left",
        positions:{weather:{x:1,y:0,zoom:1.6}}})
    assert.equal(looks.customData([{id:"system:windows",name:"X",data:looks.factory(0,bars)}],ids).length,0)
})
test("Apenas caminhos locais e paletas hexadecimais completas voltam do disco",()=>{
    const invalid=looks.safeBackdrop({wallpaper:"https://example.com",avatar:"a",portrait:"/img\0.jpg",colors:{},follow:false})
    assert.equal(invalid.wallpaper+invalid.portrait+invalid.avatar,"")
    assert.equal(invalid.follow,true)
    assert.equal(invalid.colors,null)
    assert.equal(looks.safeBackdrop(null),null)
})
test("A conversão end4-pC elimina duplicatas sem perder o lado dos módulos",()=>{
    const groups=looks.barGroups([["launcherButton","workspaces"],["dynamicIsland"],["systemIcons","media","fake"]],bars[0])
    assert.deepEqual(local(groups),[["menu","spaces"],["weather","avatar","controls","agenda"],["now"]])
    assert.deepEqual(local(looks.barGroups([[],[],["unknown"]],bars[0])),bars[0])
    assert.equal(looks.end4Look({remote:true,id:"maomao",name:"Maomao",author:"Blapples",bytes:1024},bars).data,undefined)
})
test("Um appId sem DesktopEntry nunca vira caminho, URL ou nome inválido de imagem",()=>{
    for(const id of ["","..","../icone","/tmp/icone.png","file:///imagem","url:abc","\\teste","x\ny","x".repeat(230)])
        assert.equal(looks.iconKey(id),"")
    for(const id of ["org.quickshell","firefox","org.gnome.Calculator","K+_test-9"])
        assert.equal(looks.iconKey(id),id)
})
test("Todo widget visível tem dimensões finitas para cálculo de posição",()=>{
    const preset=looks.factory(0,bars)
    for(const key of Object.keys(looks.widgetInfo)){
        const pair=looks.tileSize(key,preset)
        assert.equal(pair.length,2)
        assert.ok(pair.every(v=>Number.isFinite(v) && v>0))
    }
})

test("Trocar só a interface não altera fundo, retrato nem paleta; esquema inválido cai no único fallback",()=>{
    const preset={wallpaper:"/wall.png",portrait:"/portrait.png",avatar:"/user.png",scheme:"desconhecido",
        colors:looks.palette("breeze"),follow:false}
    assert.equal(looks.selectBackdrop(preset,false,["tonal-spot"]),null)
    const next=looks.selectBackdrop(preset,true,["tonal-spot"])
    assert.equal(next.wallpaper,"/wall.png")
    assert.equal(next.portrait,"/portrait.png")
    assert.equal(next.avatar,"/user.png")
    assert.equal(next.follow,false)
    assert.equal(next.scheme,"tonal-spot")
    assert.equal(preset.scheme,"desconhecido")
})

test("Acentos de wallpaper mantêm contraste em superfícies claras e escuras",()=>{
    for(const [tint,bg] of [["#f3e600","#e8e8e9"],["#211420","#242427"],["#3daee9","#eff0f1"]]) {
        const adjusted=looks.fitAccent(tint,bg)
        assert.notEqual(adjusted,tint)
        assert.ok(looks.contrastRatio(adjusted,bg)>=4.5)
        assert.ok(looks.contrastRatio(adjusted,looks.foregroundFor(adjusted))>=4.5)
    }
    assert.equal(looks.fitAccent("#293a77","#f6f6f7"),"#293a77")
})
test("Alt+Tab distingue janelas do mesmo aplicativo e conserva o modo só título",()=>{
    const one={appId:"app",title:"Aurora"}, two={appId:"app",title:"Íris"}, three={appId:"outro",title:"Notas"}
    assert.equal(looks.switchCaption(one,[one,three],"Editor",false),"Editor")
    assert.equal(looks.switchCaption(one,[one,three],"Editor",true),"Aurora")
    assert.equal(looks.switchCaption(two,[one,two,three],"Editor",false),"Íris")
    two.title="Aurora"
    assert.equal(looks.switchCaption(two,[one,null,two],"Editor",false),"Aurora · 2")
    // A QML delegate can receive a copied JS map, not the original object.
    const clones=[{...one,id:"h:7:w:1"},{...two,id:"h:7:w:2"}]
    assert.equal(looks.switchCaption({...clones[1]},clones,"Editor",false),"Aurora · 2")
    assert.equal(looks.switchCaption({...one},clones,"Editor",false),"Aurora")
    assert.equal(looks.switchCaption(null,[],"Janela",false),"Janela")
})

test("Visão geral e ícone continuam independentes da aparência do sistema", () => {
    for (const item of looks.systems) {
        const base = looks.systemLook(item, paths, bars).data
        assert.equal(base.launcherIcon, "auto")
        assert.equal(base.launcherIconTint, false)
        const p = {...base, launcherMode:"spaces", launcherIcon:"custom", launcherIconTint:true,
            rememberPreviews:true, showThumbnails:true, launcherIconPath:"/privado/arte.svg"}
        const expected = local({...base, launcherMode:"spaces", launcherIcon:"custom", launcherIconTint:true})
        assert.deepEqual(local(looks.clean(p,ids)),expected)
        const groups = bars.slice()
        groups[p.deckStyle] = p.groups
        assert.deepEqual(local(looks.snapshot({...p,bars:groups})), expected)
    }
    assert.equal(looks.factory(0,bars).launcherIconTint,true)
})
test("Arquivo de ícone local só acompanha o estilo que o escolheu",()=>{
    const file = "/Imagens/Ícone #1.svg"
    const p = {...looks.factory(0,bars), launcherMode:"spaces", launcherIcon:"custom"}
    function load(launcherIconPath, data=p) {
        const record = {id:"look-1797243744217",name:"Meu ícone",data,launcherIconPath}
        return looks.customData(local([record]),ids)[0].launcherIconPath
    }
    assert.equal(load(file),file)
    for (const path of ["relative.svg","https://example.com/logo.svg","file:///tmp/x",null,{},12,"/img\0.png"])
        assert.equal(load(path),"")
    for (const icon of ["auto","distro","windows","ubuntu","ananta","macos","grid","plasma","unrecognized"])
        assert.equal(load(file,{...p,launcherIcon:icon}),"")
})

test("Distâncias antigas preservam a posição e a reserva dos estilos e das quatro bordas",()=>{
    for (const barEdge of ["top","bottom","left","right"]) {
        for (const barTheme of ["material","fluent","breeze","apple","yaru"]) {
            for (const barStyle of ["flush","floating","clear","islands","inset"]) {
                const p={barTheme,barEdge,barStyle,barMargin:9}
                const gaps=looks.barGaps(p)
                assert.equal(gaps.barScreenGap+gaps.barWindowGap,barStyle==="flush"?0:18)
                const inset=barStyle==="inset" && barTheme==="material" && ["top","bottom"].includes(barEdge)
                assert.equal(gaps.barScreenGap,inset || barStyle==="flush"?0:9)
                assert.equal(p.barScreenGap,undefined)
                assert.deepEqual(local(looks.barGaps({...p,barScreenGap:0,barWindowGap:31})),
                    {barScreenGap:0,barWindowGap:31})
                assert.equal(looks.barGaps({...p,barScreenGap:64}).barWindowGap,gaps.barWindowGap)
            }
        }
    }
})
test("O perfil salva e valida margens independentes, incluindo zero",()=>{
    const p={...looks.factory(0,bars),barScreenGap:0,barWindowGap:64,barMargin:18}
    const saved=looks.snapshot({...p,bars})
    assert.deepEqual(local(looks.clean(saved,ids)),local(p))
    assert.deepEqual(local(looks.clean({barScreenGap:65,barWindowGap:-1},ids)),{})
    for (const item of looks.systems) {
        const gaps=looks.barGaps(looks.systemLook(item,paths,bars).data)
        assert.equal(gaps.barScreenGap,item.key==="plasma"?6:0)
        assert.equal(gaps.barWindowGap,gaps.barScreenGap)
    }
})

function end4Source(overrides = {}) {
    const widgets = {}
    for (const key of Object.keys(looks.widgetInfo))
        widgets[key] = {enable:false,x:100,y:100,style:"",sizeMode:"",vertical:false}
    widgets.clock = {enable:true,x:100,y:100,style:"digital",sizeMode:"",vertical:false}
    const base = {
        id:"demo",name:"Demo",author:"Test",remote:true,wallpaper:"/wall.png",
        avatar:"",portrait:"",portraitShape:"",portraitSize:276,width:1920,height:1080,
        scheme:"content",namedScheme:"",clockSides:0,zones:[],
        bar:{bottom:false,vertical:false,showBackground:true,showFrame:false,frameThickness:4,
            frameColor:"black",borderless:"pills",cornerStyle:3,
            groups:[["launcherButton"],["clockWidget"],["systemIcons"]],workspaceStyle:"dot",
            autoHide:{enable:false},groupColor:"layer1",
            workspaces:{style:"default",indicatorStyle:"dot",numberMap:["1","2"]}},
        dock:{enable:true,hoverToReveal:false,iconSize:40,style:"hug",position:"bottom",
            magnify:false,showBackground:true,radius:23},
        widgets,
        appearance:{uiBackground:"themed",
            transparency:{enable:false,backgroundTransparency:0.11,contentTransparency:0.57},
            palette:{type:"scheme-content",namedScheme:"",namedSchemePrimary:"",
                namedSchemeSecondary:"",accentColor:"",polarity:"dark"},
            fakeScreenRounding:2},
        clock:{style:"digital",digital:{vertical:false},
            cookie:{sides:7,dialNumberStyle:"numbers",hourHandStyle:"fill",minuteHandStyle:"bold",
                secondHandStyle:"dot",dateStyle:"bubble",constantlyRotate:false,useSineCookie:true,
                timeIndicators:true,hourMarks:false,dateInClock:true,aiStyling:false},
            daily:{variant:"badge"},quote:{enable:false,text:"",followClock:false}},
        glass:{enable:false,haze:3,tint:"transparent",tintStrength:0.3,rimWidth:16},
        lockWall:""
    }
    const next = Object.assign({}, base, overrides)
    for (const key of ["bar", "dock", "widgets", "appearance", "clock", "glass"])
        if (overrides[key]) next[key] = Object.assign({}, base[key], overrides[key])
    if (overrides.appearance) {
        next.appearance.transparency = Object.assign({}, base.appearance.transparency, overrides.appearance.transparency || {})
        next.appearance.palette = Object.assign({}, base.appearance.palette, overrides.appearance.palette || {})
    }
    if (overrides.clock) {
        next.clock.digital = Object.assign({}, base.clock.digital, overrides.clock.digital || {})
        next.clock.cookie = Object.assign({}, base.clock.cookie, overrides.clock.cookie || {})
        next.clock.daily = Object.assign({}, base.clock.daily, overrides.clock.daily || {})
        next.clock.quote = Object.assign({}, base.clock.quote, overrides.clock.quote || {})
    }
    return next
}

test("As oito paletas nominais têm variantes escura e clara fiéis ao end4-pC",()=>{
    const expected = {
        nord:["#88c0d0","#3f8aa0"], gruvbox:["#fabd2f","#b57614"],
        catppuccin:["#cba6f7","#8839ef"], dracula:["#bd93f9","#644ac9"],
        everforest:["#a7c080","#8da101"], onedark:["#61afef","#4078f2"],
        rosepine:["#c4a7e7","#907aa9"], tokyonight:["#7aa2f7","#2e7de9"]
    }
    const keys = ["primary","secondary","tertiary","primary_container","on_primary",
        "surface","on_surface","surface_container_highest","source_color"]
    for (const [name, colors] of Object.entries(expected)) {
        const dark = looks.palette(name, "dark"), light = looks.palette(name, "light")
        assert.notEqual(dark, null, name)
        assert.notEqual(light, null, name)
        for (const palette of [dark, light]) {
            assert.deepEqual(Object.keys(palette).sort(), keys.slice().sort(), name)
            for (const value of Object.values(palette)) assert.match(value, /^#[0-9a-f]{6}$/i, name)
        }
        assert.equal(dark.primary, colors[0], name)
        assert.equal(light.primary, colors[1], name)
        assert.equal(dark.surface !== light.surface, true, name)
        assert.ok(looks.luminance(light.surface) > looks.luminance(dark.surface), name)
        assert.notEqual(dark.primary_container, light.primary_container, name)
    }
    assert.equal(looks.palette("nord").primary, "#88c0d0")
    assert.equal(looks.palette("breeze").primary, "#76c5ff")
    assert.equal(looks.palette("catppuccin", "dark", "red", "green").primary, "#f38ba8")
    assert.equal(looks.palette("catppuccin", "dark", "red", "green").secondary, "#a6e3a1")
    assert.equal(looks.palette("rosepine", "light", "pine", "gold").primary, "#286983")
    assert.equal(looks.palette("rosepine", "light", "pine", "gold").secondary, "#ea9d34")
    assert.equal(looks.palette("dracula", "dark", "missing", "missing").primary, "#bd93f9")
    assert.equal(looks.palette("unknown"), null)
    assert.equal(looks.selectBackdrop({scheme:"fruit-salad",follow:true},true,["tonal-spot"]).scheme, "fruit-salad")
    assert.equal(looks.selectBackdrop({scheme:"monochrome",follow:true},true,["tonal-spot"]).scheme, "monochrome")
})

test("Paletas fixas: OLED preto, acento próprio, esquema nomeado e modo claro",()=>{
    const oled = looks.end4Look(end4Source({
        appearance:{uiBackground:"oled", palette:{type:"auto", namedScheme:"dracula",
            namedSchemePrimary:"pink", namedSchemeSecondary:"cyan", namedSchemeOther:"", polarity:"dark"}}
    }), bars)
    assert.equal(oled.backdrop.colors.surface, "#000000")
    assert.equal(oled.backdrop.colors.primary, "#ff79c6")
    assert.equal(oled.backdrop.colors.secondary, "#8be9fd")
    assert.equal(oled.backdrop.follow, false)
    assert.equal(oled.data.settingsTone, "dark")
    assert.deepEqual(local(looks.safeBackdrop(oled.backdrop)), local(oled.backdrop))

    const light = looks.end4Look(end4Source({
        appearance:{palette:{namedScheme:"dracula", polarity:"light"}}
    }), bars)
    assert.equal(light.data.settingsTone, "light")
    assert.equal(light.backdrop.follow, false)
    assert.equal(light.backdrop.colors.surface, "#fffbeb")
    assert.equal(light.backdrop.colors.primary, "#644ac9")

    const accent = looks.end4Look(end4Source({
        appearance:{palette:{type:"auto", namedScheme:"", accentColor:"#F2758E"}}
    }), bars)
    assert.equal(accent.backdrop.follow, false)
    assert.equal(accent.backdrop.colors.primary, "#f2758e")
    assert.equal(accent.backdrop.colors.source_color, "#f2758e")
    assert.ok(looks.contrastRatio(accent.backdrop.colors.primary, accent.backdrop.colors.on_primary) >= 4.5)
    assert.notEqual(accent.backdrop.colors.primary_container, accent.backdrop.colors.surface)

    const oledLight = looks.end4Look(end4Source({
        appearance:{uiBackground:"oled", palette:{namedScheme:"nord", polarity:"light"}}
    }), bars)
    assert.equal(oledLight.backdrop.colors.surface, "#000000")
    assert.ok(looks.luminance(oledLight.backdrop.colors.on_surface) > 0.5)

    const dynamicOled = looks.end4Look(end4Source({
        scheme:"rainbow",
        appearance:{uiBackground:"oled", palette:{type:"scheme-rainbow", namedScheme:"", accentColor:"", polarity:"dark"}}
    }), bars)
    assert.equal(dynamicOled.backdrop.follow, true)
    assert.equal(dynamicOled.backdrop.colors, null)
    assert.equal(dynamicOled.backdrop.oled, true)
    assert.deepEqual(local(looks.safeBackdrop(dynamicOled.backdrop)), local(dynamicOled.backdrop))
    assert.equal(looks.safeBackdrop({wallpaper:"/wall.png", follow:true}).oled, undefined)
})

test("Modo claro respeita tom explícito também no material",()=>{
    assert.equal(looks.darkScheme("material", "light", 22, false), false)
    assert.equal(looks.darkScheme("material", "light", 2, false), false)
    assert.equal(looks.darkScheme("material", "dark", 10, false), true)
    assert.equal(looks.darkScheme("material", "auto", 10, false), true)
    assert.equal(looks.darkScheme("breeze", "auto", 10, false), false)
})

test("cornerStyle 0..6, borderless e barra vertical mapeiam para opções da barra",()=>{
    const expected = [
        [0,"islands",6,23,38], [1,"floating",8,20,40], [2,"islands",4,12,36],
        [3,"inset",4,24,38], [4,"concave",0,24,38], [5,"flush",0,0,38], [6,"concave",0,23,38]
    ]
    for (const [cornerStyle, style, margin, radius, height] of expected) {
        const record = looks.end4Look(end4Source({bar:{cornerStyle}}), bars)
        assert.equal(record.data.barStyle, style, "cornerStyle "+cornerStyle)
        assert.equal(record.data.barMargin, margin, "cornerStyle "+cornerStyle)
        assert.equal(record.data.barRadius, radius, "cornerStyle "+cornerStyle)
        assert.equal(record.data.barHeight, height, "cornerStyle "+cornerStyle)
        assert.deepEqual(local(looks.clean(record.data, ids)), local(record.data))
    }
    const transparent = looks.end4Look(end4Source({bar:{borderless:"transparent", showBackground:true, frameColor:"black"}}), bars)
    assert.equal(transparent.data.barStyle, "inset")
    const clear = looks.end4Look(end4Source({bar:{borderless:"transparent", showBackground:true, frameColor:"layer0"}}), bars)
    assert.equal(clear.data.barStyle, "clear")
    assert.equal(clear.data.barMargin, 2)
    const segmented = looks.end4Look(end4Source({bar:{borderless:"segmented", cornerStyle:5}}), bars)
    assert.equal(segmented.data.barStyle, "islands")
    const vertical = looks.end4Look(end4Source({bar:{vertical:true, bottom:false, cornerStyle:0}}), bars)
    assert.equal(vertical.data.barEdge, "left")
    assert.equal(vertical.data.barStyle, "flush")
    assert.equal(vertical.data.barMargin, 0)
    assert.equal(vertical.data.barRadius, 8)
})

test("a foto de outro preset some sem apagar o avatar pessoal",()=>{
    const gallery=[{source:{},backdrop:{avatar:"/old/avatar.jpg",portrait:"/old/portrait.png"}},
        {backdrop:{avatar:"/my/photo.jpg"}}]
    assert.equal(looks.presetPhoto("avatar", "/old/avatar.jpg", "/new/a.jpg",gallery),"/new/a.jpg")
    assert.equal(looks.presetPhoto("avatar", "/old/avatar.jpg", "",gallery),"")
    assert.equal(looks.presetPhoto("portrait", "/old/portrait.png", "",gallery),"")
    assert.equal(looks.presetPhoto("avatar", "/my/photo.jpg", "",gallery),"/my/photo.jpg")
    assert.equal(looks.presetPhoto("avatar", "/old/portrait.png", "",gallery),"/old/portrait.png")
    const path="/cache/assets/one/avatar.png"
    assert.equal(looks.presetPhoto("avatar",path,"",[],{avatar:path}),"")
    assert.equal(looks.presetPhoto("avatar",path,"",[],{},["/cache/assets"]),"")
    assert.equal(looks.presetPhoto("avatar",path,"",[],{avatar:""},["/cache/assets"]),path)
    assert.equal(looks.presetPhoto("avatar","/cache/assets-copy/photo.png","",[],{},["/cache/assets"]),"/cache/assets-copy/photo.png")
    assert.equal(looks.presetPhoto("avatar","/my/photo.jpg","",[],{avatar:path}),"/my/photo.jpg")
    assert.equal(looks.presetPhoto("avatar","/old/avatar.jpg","",gallery,{avatar:""}),"/old/avatar.jpg")
})

test("Ryuko e grupos com abas se unem pela curva nas quatro bordas",()=>{
    const bar = {cornerStyle:4, borderless:"transparent", showBackground:true, showFrame:true,
        frameColor:"black", frameThickness:4}
    for (const vertical of [false,true]) for (const bottom of [false,true]) {
        const {data} = looks.end4Look(end4Source({bar:{...bar,vertical,bottom}}), bars)
        assert.equal(data.barStyle,"concave")
        assert.equal(data.frameSize,4)
        assert.equal(data.barEdge,vertical ? (bottom?"right":"left") : (bottom?"bottom":"top"))
        assert.equal(looks.barGaps(data).barScreenGap,0)
        assert.equal(looks.clean(data,ids).barStyle,"concave")
    }
    assert.equal(looks.end4BarOptions({...bar,showBackground:false}).barStyle,"clear")
    assert.equal(looks.end4BarOptions({...bar,cornerStyle:6,borderless:"segmented"}).barStyle,"concave")
    assert.equal(looks.barGaps({barStyle:"concave",barEdge:"left",barTheme:"apple",barMargin:10}).barScreenGap,0)
    assert.equal(looks.barGaps({barStyle:"concave",barScreenGap:7,barMargin:10}).barScreenGap,7)
})

test("Transparência, dock, relógio digital e vidro dos widgets são mapeados",()=>{
    const translucent = looks.end4Look(end4Source({
        appearance:{transparency:{enable:true,backgroundTransparency:0.11,contentTransparency:0.57}}
    }), bars)
    assert.equal(translucent.data.barAlpha, 89)
    assert.equal(translucent.data.widgetAlpha, 43)
    assert.equal(translucent.data.panelTone, "tinted")
    assert.equal(translucent.data.widgetGlass, false)

    const opaque = looks.end4Look(end4Source({
        appearance:{transparency:{enable:false,backgroundTransparency:0.5,contentTransparency:0.5}}
    }), bars)
    assert.equal(opaque.data.barAlpha, 100)
    assert.equal(opaque.data.widgetAlpha, 100)
    assert.equal(opaque.data.panelTone, "dark")

    const glass = looks.end4Look(end4Source({glass:{enable:true}}), bars)
    assert.equal(glass.data.widgetGlass, true)
    assert.equal(glass.data.panelTone, "glass")
    assert.equal(glass.data.widgetAlpha, 40)
    assert.equal(looks.clean(glass.data, ids).widgetGlass, true)
    const savedGlass = looks.snapshot({...glass.data, bars})
    assert.equal(looks.clean(savedGlass, ids).widgetGlass, true)

    const dock = looks.end4Look(end4Source({
        dock:{enable:true,hoverToReveal:false,iconSize:40,magnify:true,style:"float",position:"left"}
    }), bars)
    assert.equal(dock.data.dockMode, "fixed")
    assert.equal(dock.data.dockEdge, "left")
    assert.equal(dock.data.dockStyle, "rail")
    assert.equal(dock.data.dockSize, 44)
    const floating = looks.end4Look(end4Source({
        dock:{enable:true,hoverToReveal:true,iconSize:40,magnify:false,style:"float",position:"bottom"}
    }), bars)
    assert.equal(floating.data.dockMode, "hover")
    assert.equal(floating.data.dockEdge, "bottom")
    assert.equal(floating.data.dockStyle, "glass")
    assert.equal(floating.data.dockSize, 40)
    const hugging = looks.end4Look(end4Source({dock:{position:"right",style:"hug"}}), bars)
    assert.equal(hugging.data.dockEdge, "right")
    assert.equal(hugging.data.dockStyle, "rail")

    const horizontal = looks.end4Look(end4Source({
        clock:{style:"digital", digital:{vertical:false}}
    }), bars)
    assert.equal(horizontal.data.clockFace, "wide")
    assert.equal(horizontal.data.clockSides, 7)
    const verticalClock = looks.end4Look(end4Source({clock:{style:"digital", digital:{vertical:true}}}), bars)
    assert.equal(verticalClock.data.clockFace, "slim")
    const cookie = looks.end4Look(end4Source({clock:{style:"cookie", cookie:{sides:14}}}), bars)
    assert.equal(cookie.data.clockFace, "flower")
    assert.equal(cookie.data.clockSides, 14)
    assert.equal(looks.end4Look(end4Source({clock:{style:"daily"}}), bars).data.clockFace, "daily")
    assert.equal(looks.end4Look(end4Source({clock:{style:"pixel"}}), bars).data.clockFace, "stack")
})

test("dynamicColors vence qualquer preset fixo e segue o papel de parede",()=>{
    const fixed = looks.end4Look(end4Source({
        appearance:{palette:{namedScheme:"nord"}}
    }), bars)
    const wallpaperDriven = looks.end4Look(end4Source({
        scheme:"rainbow", appearance:{palette:{type:"scheme-rainbow", namedScheme:""}}
    }), bars)
    assert.equal(fixed.backdrop.follow, false)
    assert.ok(fixed.backdrop.colors)
    assert.equal(wallpaperDriven.backdrop.follow, true)
    assert.equal(wallpaperDriven.backdrop.colors, null)
    const records = looks.systems.map(item => looks.systemLook(item, paths, bars)).concat([fixed, wallpaperDriven])
    for (const record of records) {
        assert.equal(looks.followsWallpaper(record.backdrop, true), true)
        assert.equal(looks.followsWallpaper(record.backdrop, false), record.backdrop.follow)
    }
    assert.equal(looks.followsWallpaper(fixed.backdrop, true), true)
    assert.equal(looks.followsWallpaper(null, true), false)
    for (const record of [fixed, wallpaperDriven]) {
        assert.deepEqual(local(looks.clean(record.data, ids)), local(record.data))
    }
})

test("A local tray survives every system layout without changing the preset", () => {
    for (const groups of [...bars,...looks.systems.map(s=>looks.systemLook(s,paths,bars).data.groups)]) {
        const before=local(groups)
        const shown=looks.barWithTray(groups,true)
        assert.equal(shown.flat().filter(x=>x==="tray").length,1)
        if (shown[2].includes("controls")) assert.equal(shown[2].indexOf("tray")+1,shown[2].indexOf("controls"))
        assert.deepEqual(local(looks.barWithTray(shown,true)),local(shown))
        assert.deepEqual(local(looks.barWithTray(groups,false)),before)
        assert.deepEqual(local(groups),before)
    }
    const moved=[["tray"],[],["controls"]]
    assert.equal(looks.barWithTray(moved,true),moved)
    assert.deepEqual(local(looks.barWithTray([[],[],["agenda"]],true)),[[],[],["agenda","tray"]])
})

test("Tokens oficiais cobrem os skins, mantêm contraste e fixam a geometria Metro", ()=>{
    const skins = ["material","breeze","fluent","apple","yaru","metro"]
    for (const skin of skins) for (const dark of [false,true]) {
        const t = looks.themeTokens(skin,dark)
        for (const key of ["surface","surfaceContainer","ink","accent","accentText","corner","containerCorner","contrastMin"]) {
            assert.ok(Object.hasOwn(t,key), skin+" "+key)
        }
        for (const key of ["surface","surfaceContainer","ink","accent","accentText"])
            assert.match(t[key],/^#[0-9a-f]{6}$/i,skin+" "+key)
        assert.equal(t.contrastMin,4.5,skin)
        assert.ok(looks.contrastRatio(t.ink,t.surface) >= 4.5,skin+" ink")
        assert.ok(looks.contrastRatio(t.accentText,t.accent) >= 4.5,skin+" accentText")
        assert.ok(Number.isInteger(t.corner) && t.corner >= 0 && t.corner <= 28,skin+" corner")
        assert.ok(Number.isInteger(t.containerCorner) && t.containerCorner >= 0 && t.containerCorner <= 28,skin+" containerCorner")
    }
    const light = looks.themeTokens("metro",false)
    const dark = looks.themeTokens("metro",true)
    assert.equal(light.surface,"#eef2f6")
    assert.equal(light.ink,"#14181f")
    assert.equal(dark.surface,"#14181f")
    assert.equal(dark.ink,"#f3f5f8")
    assert.equal(light.corner,2)
    assert.equal(light.containerCorner,6)
    assert.equal(looks.themeTokens("fluent",false).surface,"#deebfa")
    assert.equal(looks.themeTokens("fluent",true).surface,"#202329")
    assert.equal(looks.themeTokens("desconhecido",false).surface,looks.themeTokens("material",false).surface)
    const metroDark = looks.palette("metro")
    assert.equal(metroDark.surface,"#14181f")
    assert.equal(metroDark.on_surface,"#f3f5f8")
    assert.equal(metroDark.primary,dark.accent)
    assert.equal(metroDark.on_primary,dark.accentText)
    assert.equal(looks.palette("metro","light").surface,"#eef2f6")
})

test("resolveTileContrast corrige acentos colidentes e aceita entradas inválidas", ()=>{
    for (const [bg,fg] of [["#f3f5f8","#f9fbd8"],["#14181f","#0b1424"],["#0067c0","#2d7fd3"]]) {
        const out = looks.resolveTileContrast(bg,fg)
        assert.ok(looks.contrastRatio(out,bg) >= 4.5,bg+" "+fg)
        assert.ok(looks.contrastRatio(looks.foregroundFor(out),out) >= 4.5)
    }
    assert.equal(looks.resolveTileContrast("#14181f","#f3f5f8"),"#f3f5f8")
    assert.equal(looks.resolveTileContrast("bad","#f3f5f8"),"#f3f5f8")
    assert.equal(looks.resolveTileContrast("bad","bad"),"#ffffff")
    assert.equal(looks.resolveTileContrast("#14181f","not-a-color"),looks.foregroundFor("#14181f"))
    for (const skin of ["material","breeze","fluent","apple","yaru"]) for (const dark of [false,true]) {
        const colors = looks.barSkinColors(skin,false,dark)
        assert.ok(looks.contrastRatio(colors.ink,colors.surface) >= 4.5,skin+" bar ink")
    }
})
