// Só opções de aparência. Perfis nunca contêm comandos, clima, tarefas ou atalhos globais.
const choices = {
    lockTheme:["auto","material","breeze","fluent","apple","yaru"],
    notificationsTheme:["auto","material","breeze","fluent","apple","yaru"],
    switcherTheme:["auto","material","breeze","fluent","apple","yaru"],
    wallpaperTheme:["auto","material","breeze","fluent","apple","yaru"],
    dashboardTheme:["auto","material","breeze","fluent","apple","yaru"],
    notificationPlace:["auto","topRight","topCenter","bottomCenter","bottomRight","topLeft","bottomLeft"],
    lockClock: ["wide","stack","slim"],
    barEdge: ["top","left","right","bottom"],
    barStyle: ["islands","floating","flush","clear","inset","concave"],
    spaceStyle: ["dots","icons","names"],
    launcherMode: ["radial","list","grid","kickoff","start","launchpad","overview","spaces"],
    overviewGrid: ["5x2","10x1","2x5"],
    launcherIcon: ["auto","ananta","plasma","windows","macos","ubuntu","grid","distro","custom"],
    barTheme: ["material","breeze","fluent","apple","yaru"],
    settingsTheme:["auto","material","breeze","fluent","apple","yaru"],
    settingsTone:["light","dark","auto"],
    settingsAccent:["auto","wallpaper","blue","purple","pink","red","orange","yellow","green","graphite","bark","sage","olive","viridian","prussian","magenta"],
    settingsDensity:["compact","normal","large"],
    calendarTheme: ["auto","material","breeze","fluent","apple","yaru"],
    controlsTheme: ["material","breeze","fluent","apple","yaru"],
    dockStyle: ["cards","glass","rail"],
    dockLayout: ["compact","bar"],
    dockEdge: ["auto","top","bottom","left","right"],
    desktopIcon: ["off","home","trash"],
    dockMode: ["off","hover","fixed"],
    panelPlace: ["top","center","bottom","edge"],
    panelTone: ["dark","tinted","glass"],
    panelCurve: ["soft","round","square"],
    controlPlace: ["auto","left","center","right"],
    fontMode: ["flex","system","mono"],
    clockFace: ["stack","wide","analog","flower","slim","daily"],
    widgetLayout: ["sides","column","center","canvas"],
    calendarBox:["week","month","large","tile"], playerBox:["wide","compact","large","tile","banner"],
    weatherBox:["wide","compact","large","tile","banner"], identityBox:["compact","large","banner"],
    frameTone:["surface","black","accent","paper"], bannerArt:["avatar","wallpaper"], artShape:["arch","clover","round","square","bun"],
    widgetTone:["tonal","varied","subtle"],
    workspaceOrder: ["normal","reverse"]
}
const ranges = {
    animationSpeed:[50,200],lockShade:[20,85], lockBlur:[0,100],
    canvasWidth:[320,16384], canvasHeight:[240,16384], frameSize:[1,24], clockSides:[5,18],
    deckStyle:[0,2], barHeight:[26,60], barAlpha:[0,100], barRadius:[0,28],
    barMargin:[0,28], barScreenGap:[0,64], barWindowGap:[0,64],
    widgetAlpha:[35,100], widgetScale:[65,135],
    panelAlpha:[65,100], dockSize:[34,68], size:[72,135], angle:[-180,180]
}
const flags = ["launcherIconTint","showBanners","useFavorites","lockPanels","lockAvatar","widgetStats","widgetTimers","widgetWorld","widgetImage","widgetConvert","widgetNotes",
    "widgetTasks","statsVertical","timersVertical","showFrame","visualizer","barVisible","barBorder","reserveSpace","widgetsVisible","widgetClock",
    "widgetCalendar","widgetWeather","widgetIdentity","widgetPlayer","labels","showHints",
    "colorful","titleOnly","use24Hour","showDay","dockRunning","decorateIcons"]
// Extra shell-local option kept out of the shared profile export allowlist.
const glassFlags = ["widgetGlass"]
var builtin = [
    {id:"lilas",name:"Lilás",icon:"auto_awesome",note:"Ilhas, cartões e menu radial"},
    {id:"orbita",name:"Órbita",icon:"left_panel_close",note:"Barra lateral e busca em lista"},
    {id:"bruma",name:"Bruma",icon:"nightlight",note:"Barra inteira, grade e dock"},
    {id:"ananta",name:"Ananta",icon:"auto_awesome",note:"Ilhas côncavas, dock em vidro e ritmo Ananta"}
]
// One size table drives placement and the actual Quick items. Values are in
// logical pixels on the source canvas. Gaps between modules are independent.
const boxes = {tile:[132,120],compact:[276,120],wide:[420,120],large:[276,252],
    banner:[420,252],week:[276,120],month:[276,252]}
var widgetInfo = {
    clock:["clock","widgetClock"],calendar:["calendar","widgetCalendar"],identity:["userCard","widgetIdentity"],
    weather:["weather","widgetWeather"],player:["media","widgetPlayer"],stats:["resources","widgetStats"],
    timers:["timers","widgetTimers"],world:["worldClock","widgetWorld"],portrait:["customImage","widgetImage"],
    convert:["images","widgetConvert"],notes:["notes","widgetNotes"],tasks:["todo","widgetTasks"]
}
var metricIcons={
    metricCpu:"speed",
    metricRam:"memory",
    metricTemp:"thermostat",
    metricDisk:"storage",
    metricBattery:"battery_full",
    metricUptime:"schedule",
    metricWellbeing:"hourglass_top",
    metricNetwork:"swap_vert"
}
const widgetSizes = {trail:[240,200],video:[380,245],forge:[540,180]}
function widgetKeys() { return Object.keys(widgetInfo).concat(Object.keys(metricIcons),Object.keys(widgetSizes)) }
function extraWidgets(setup) {
    const items=[]
    if (!setup) return items
    for (const id of Object.keys(metricIcons)) {
        const style=setup[id]
        if (!["ring","graph","minimal"].includes(style)) continue
        const metric=id.slice(6).toLowerCase()
        items.push({id,metric,style,size:[230,style==="minimal"?98:145],
                    icon:metricIcons[id],action:metric==="battery"?"energy":metric==="wellbeing"?"wellbeing":"system"})
    }
    if (setup.widgetVideoEnabled===true)
        items.push({id:"video",size:widgetSizes.video,icon:"play_arrow"})
    if (["compact","wide"].includes(setup.forgeTile))
        items.push({id:"forge",size:tileSize("forge",{setup}),icon:"code"})
    if (setup.trailWidget===true)
        items.push({id:"trail",size:widgetSizes.trail,icon:"games",action:"trail"})
    return items
}

// Reserve user placements before placing new cards. Try complete rows from
// the top edge, scoring total overlap on displays where no free slot remains.
// Coordinates here are relative to the usable area, including fractional scale.
function placeWidgets(items,positions,fixed,width,height,ratio) {
    const result={}, taken=fixed.slice(), auto=[]
    const gap=Math.max(1,Math.round(12*ratio))
    for (const item of items) {
        const pose=positions?.[item.id], size=item.size
        const scale=Math.min(width/size[0],height/size[1],ratio*(pose?.zoom || 1))
        const w=Math.min(width,size[0]*scale), h=Math.min(height,size[1]*scale)
        const entry={w,h,x:0,y:0}
        if (pose) {
            entry.x=(width-w)*pose.x
            entry.y=(height-h)*pose.y
            taken.push(entry)
        } else auto.push(entry)
        result[item.id]=entry
    }
    for (const box of auto) {
        const endX=width-box.w, endY=height-box.h
        const candidates=(end,side,length,mid)=>{
            const near=Math.min(gap,end/2), far=end-near
            const coords=new Set(mid?[end/2,near,far]:[near,far])
            for (const other of taken) {
                coords.add(other[side]+other[length]+gap)
                coords.add(other[side]-box[length]-gap)
            }
            return [...coords].filter(p=>p>=near && p<=far)
                .sort((a,b)=>mid?Math.abs(a-end/2)-Math.abs(b-end/2):a-b)
        }
        const columns=candidates(endX,"x","w",true)
        const rows=candidates(endY,"y","h",false)
        let best=Infinity
        for (const y of rows) {
            for (const x of columns) {
                let cost=0
                for (const q of taken) {
                    const dx=Math.min(x+box.w+gap,q.x+q.w+gap)-Math.max(x,q.x)
                    const dy=Math.min(y+box.h+gap,q.y+q.h+gap)-Math.max(y,q.y)
                    if (dx>0 && dy>0) cost+=dx*dy
                }
                if (cost<best) {box.x=x;box.y=y;best=cost}
                if (!best) break
            }
            if (!best) break
        }
        taken.push(box)
    }
    return result
}
function copy(o) { return JSON.parse(JSON.stringify(o)) }
function factory(n, initialBars) {
    const base = {
        lockClock:"wide",lockPanels:true,lockAvatar:true,lockShade:44,lockBlur:32,
        canvasWidth:1920,canvasHeight:1080,widgetStats:false,widgetTimers:false,widgetNotes:false,widgetImage:false,
        widgetTasks:false,widgetConvert:false,widgetWorld:false,visualizer:false,frameSize:5,showFrame:false,
        clockSides:9,frameTone:"surface",bannerArt:"avatar",statsVertical:false,timersVertical:false,widgetTone:"tonal",artShape:"arch",
        identityBox:"compact",calendarBox:"large",playerBox:"large",weatherBox:"compact",
        wallpaperTheme:"auto",dashboardTheme:"auto",
        lockTheme:"auto",notificationsTheme:"auto",switcherTheme:"auto",notificationPlace:"auto",showBanners:true,
        animationSpeed:100,settingsTheme:"auto",settingsTone:"auto",settingsAccent:"auto",settingsDensity:"normal",
        useFavorites:false,barTheme:"material",calendarTheme:"auto",controlsTheme:"material",dockStyle:"cards",dockLayout:"compact",dockEdge:"auto",desktopIcon:"off",
        barEdge:"top", barStyle:"islands", spaceStyle:"dots", launcherMode:"radial", overviewGrid:"5x2", launcherIcon:"auto", launcherIconTint:true,
        dockMode:"off", panelPlace:"top", panelTone:"dark", panelCurve:"round",
        controlPlace:"auto", fontMode:"flex", clockFace:"stack", widgetLayout:"sides",
        workspaceOrder:"normal", deckStyle:0, barHeight:42, barAlpha:93, barRadius:25,
        barMargin:11, widgetAlpha:87, widgetScale:100, panelAlpha:99, dockSize:48, size:100, angle:0,
        barVisible:true, barBorder:true, reserveSpace:true, widgetsVisible:true,
        widgetClock:true, widgetCalendar:true, widgetWeather:true, widgetIdentity:true,
        widgetPlayer:true, labels:true, showHints:true, colorful:false, titleOnly:false,
        use24Hour:true, showDay:true, dockRunning:true, decorateIcons:true, widgetGlass:false, count:8,
        positions:{}, dashOrder:["music","calendar","resources"], groups:copy(initialBars[0])
    }
    if (n===1) Object.assign(base,{
        lockClock:"slim",lockPanels:false,lockBlur:12,lockShade:52,
        barEdge:"left",barStyle:"flush",barMargin:0,barHeight:48,barRadius:0,barBorder:false,
        barAlpha:100,spaceStyle:"icons",deckStyle:1,panelPlace:"edge",panelTone:"tinted",
        panelAlpha:100,panelCurve:"soft",launcherMode:"list",dockMode:"hover",dockSize:45,
        widgetLayout:"column",widgetCalendar:false,widgetClock:true,clockFace:"wide",widgetIdentity:false,
        widgetWeather:false,widgetPlayer:false,widgetAlpha:72,colorful:true,showDay:false,
        groups:copy(initialBars[1]),dashOrder:["resources","music","calendar"]
    })
    if (n===2) Object.assign(base,{
        lockClock:"stack",lockBlur:55,
        barEdge:"top",barStyle:"floating",barMargin:10,barHeight:38,barRadius:17,barAlpha:96,
        deckStyle:2,panelPlace:"center",panelTone:"glass",panelCurve:"soft",panelAlpha:95,
        launcherMode:"grid",dockMode:"fixed",dockSize:51,clockFace:"analog",widgetLayout:"center",
        widgetCalendar:false, widgetIdentity:false, widgetWeather:false, widgetPlayer:false,
        widgetAlpha:82,widgetScale:91,colorful:true,showDay:true,fontMode:"system",
        groups:copy(initialBars[2]),dashOrder:["calendar","resources","music"]
    })
    if (n===3) Object.assign(base,{
        barTheme:"material",controlsTheme:"material",settingsTheme:"material",
        calendarTheme:"material",notificationsTheme:"material",wallpaperTheme:"material",
        dashboardTheme:"material",lockTheme:"material",switcherTheme:"material",
        barEdge:"top",barStyle:"concave",barHeight:40,barRadius:24,barMargin:0,
        barScreenGap:0,barWindowGap:10,barAlpha:94,barBorder:true,
        spaceStyle:"dots",launcherMode:"radial",launcherIcon:"ananta",launcherIconTint:true,
        dockMode:"hover",dockStyle:"glass",dockLayout:"compact",dockEdge:"bottom",dockSize:48,
        panelPlace:"top",panelTone:"glass",panelCurve:"round",panelAlpha:96,
        fontMode:"flex",clockFace:"daily",widgetLayout:"sides",
        widgetGlass:true,widgetTone:"tonal",widgetAlpha:84,widgetScale:96,
        widgetClock:true,widgetCalendar:true,widgetWeather:true,widgetIdentity:false,widgetPlayer:true,
        artShape:"arch",lockClock:"wide",lockBlur:44,lockShade:38,
        animationSpeed:100,colorful:true,showHints:true,use24Hour:true,showDay:true,
        deckStyle:0,groups:copy(initialBars[0]),dashOrder:["calendar","music","resources"]
    })
    return base
}
function validGroups(groups, ids) {
    const seen = []
    if (!Array.isArray(groups) || groups.length!==3) return false
    for (const group of groups) {
        if (!Array.isArray(group)) return false
        for (const k of group) {
            if (!ids.includes(k) || seen.includes(k)) return false
            seen.push(k)
        }
    }
    return seen.length>0
}
// A profile is data. Local grants, device names and limits are read from the
// machine's own section only. Both sections store sparse deviations.
// The trusted catalog can repeat a form without copying menus into each
// field. Only the resulting, individually validated values go into a profile.
function preferenceGroups(groups) {
    return groups.map(group=>{
        if (!group.repeat) return group
        const fields=[]
        const prefix=group.prefix+"1"
        for (let slot=1; slot<=group.repeat; ++slot) {
            for (const base of group.fields) {
                const id=group.prefix+slot+base.id.slice(prefix.length)
                const field=Object.assign({},base,{id:id,slot:slot})
                if (base.browse===base.id) field.browse=id
                if (base.optionsFrom)
                    field.choices=group.fields.find(f=>f.id===base.optionsFrom).choices
                fields.push(field)
            }
        }
        return Object.assign({},group,{fields:fields})
    })
}
function preferenceIndex(groups) {
    const result={}
    for (const group of groups)
        for (const field of group.fields) result[field.id]=field
    return result
}
function validPreference(field, value) {
    if (!field) return false
    if (field.type==="alarms")
        return Array.isArray(value) && value.length<=field.max && value.every((v,i)=>
            typeof v==="string" && value.indexOf(v)===i && /^([01]\d|2[0-3]):[0-5]\d:[01]:[01]{7}$/.test(v))
    if (field.type==="order")
        return Array.isArray(value) && value.length>=field.min && value.length<=field.max &&
            value.every((id,i)=>value.indexOf(id)===i && field.choices.some(o=>o[0]===id))
    if (field.choices) return field.choices.some(o=>o[0]===value)
    if (typeof field.value==="boolean") return typeof value==="boolean"
    if (typeof field.value==="number")
        return Number.isInteger(value) && value>=field.min && value<=field.max &&
            (value-field.min)%(field.step||1)===0
    if (typeof value!=="string" || /[\x00-\x1F\x7F]/.test(value)) return false
    if (field.type==="list") {
        const tokens=value.split(",")
        return tokens.length<=field.max && tokens.every(s=>s.length<=96 && !/[\\/]/.test(s))
    }
    if (field.type==="iconTheme") return value==="" || themeId(value)
    if (field.type==="color") return value==="" || /^#[0-9a-fA-F]{6}$/.test(value)
    return field.type==="text" && value.length<=field.max
}
function cleanPreferences(index, source, local) {
    const out={}
    if (!source || typeof source!=="object" || Array.isArray(source)) return out
    for (const key of Object.keys(index)) {
        if (!Object.prototype.hasOwnProperty.call(source,key)) continue
        const f=index[key], v=source[key]
        if (!!f.local===local && validPreference(f,v) && JSON.stringify(v)!==JSON.stringify(f.value))
            out[key]=Array.isArray(v)?v.slice():v
    }
    return out
}
function preferenceValues(index, visual, local) {
    const defaults={}
    for (const key of Object.keys(index)) defaults[key]=index[key].value
    return Object.assign(defaults,cleanPreferences(index,visual,false),cleanPreferences(index,local,true))
}
function clean(s, ids, index) {
    const next = {}
    if (!s || typeof s!=="object") return next
    for (const key of Object.keys(choices))
        if (choices[key].includes(s[key])) next[key]=s[key]
    for (const key of Object.keys(ranges)) {
        const value=s[key], range=ranges[key]
        if (Number.isFinite(value) && value>=range[0] && value<=range[1]) next[key]=Math.round(value)
    }
    for (const key of flags) if (typeof s[key]==="boolean") next[key]=s[key]
    for (const key of glassFlags) if (typeof s[key]==="boolean") next[key]=s[key]
    if ([4,6,8].includes(s.count)) next.count=s.count
    if (Array.isArray(s.dashOrder) && s.dashOrder.length===3 &&
        ["calendar","resources","music"].every(id=>s.dashOrder.includes(id))) next.dashOrder=s.dashOrder.slice()
    if (s.positions && typeof s.positions==="object") {
        next.positions={}
        for(const key of widgetKeys()) {
            const p = s.positions[key]
            if(!p || !Number.isFinite(p.x) || !Number.isFinite(p.y)) continue
            next.positions[key] = {x:Math.max(0,Math.min(1,p.x)),y:Math.max(0,Math.min(1,p.y)),
                                   zoom:Number.isFinite(p.zoom)?Math.max(.5,Math.min(1.6,p.zoom)):1}
        }
    }
    if (index && s.tuning && typeof s.tuning==="object" && !Array.isArray(s.tuning))
        next.tuning=cleanPreferences(index,s.tuning,false)
    if (validGroups(s.groups,ids)) next.groups=copy(s.groups)
    return next
}
// Profiles made before independent edge spacing used two copies of barMargin.
// Material's horizontal cutout was anchored directly against the screen.
function barGaps(p) {
    const margin = p.barStyle === "flush" ? 0 : (p.barMargin ?? 11)
    const attached = p.barStyle === "concave" || (p.barStyle === "inset" &&
        (p.barTheme ?? "material") === "material" && !["left","right"].includes(p.barEdge))
    const gap = (value, fallback) => Number.isInteger(value) && value >= 0 && value <= 64 ? value : fallback
    return {
        barScreenGap: gap(p.barScreenGap, attached ? 0 : margin),
        barWindowGap: gap(p.barWindowGap, attached ? 2*margin : margin)
    }
}
// Older profiles never recorded a dock length. Only the Ubuntu preset
// with its original rail opts in. An explicit choice always wins.
function dockLayout(p) {
    if (choices.dockLayout.includes(p.dockLayout)) return p.dockLayout
    return p.lookId==="system:ubuntu" && p.barTheme==="yaru" && p.dockStyle==="rail" ? "bar" : "compact"
}
function snapshot(prefs) {
    const o = {}
    for (const k of Object.keys(choices).concat(Object.keys(ranges),flags,glassFlags,["count","positions","dashOrder"])) o[k]=prefs[k]
    if (prefs.tuning) o.tuning=prefs.tuning
    o.groups=prefs.bars[prefs.deckStyle]
    return copy(o)
}
function customData(list, ids, index) {
    if (!Array.isArray(list)) return []
    const out=[]
    for (const item of list.slice(0,60)) {
        if (!item || typeof item.name!=="string" || !item.name.trim() ||
            typeof item.id!=="string" || !/^look-[0-9]{10,16}$/.test(item.id) ||
            !item.data || out.some(saved=>saved.id===item.id)) continue
        const data=clean(item.data,ids,index)
        if (!data.groups || !data.launcherMode) continue
        out.push({id:item.id,name:item.name.trim().slice(0,32),icon:"favorite",note:"Meu estilo",data,backdrop:safeBackdrop(item.backdrop),
            launcherIconPath:data.launcherIcon==="custom" && typeof item.launcherIconPath==="string" &&
                item.launcherIconPath.startsWith("/") && !item.launcherIconPath.includes("\0") ? item.launcherIconPath : ""})
    }
    return out
}

function tileSize(k,p) {
    if (k==="forge" && (p.setup || p.tuning)?.forgeTile==="compact") return [300,210]
    if (Object.prototype.hasOwnProperty.call(widgetSizes,k)) return widgetSizes[k]
    if (Object.prototype.hasOwnProperty.call(metricIcons,k))
        return [230,(p.setup || p.tuning)?.[k]==="minimal"?98:145]
    switch(k) {
    case "clock": return ({stack:[185,252],wide:[415,169],analog:[278,278],
        slim:[142,222],flower:[230,230],daily:[282,242]})[p.clockFace]
    case "stats": return p.statsVertical ? [132,384] : [420,120]
    case "timers": return p.timersVertical ? [132,384] : [420,120]
    case "calendar":return p.calendarBox==="large"?boxes.banner:boxes[p.calendarBox]
    case "identity":case "player":case "weather": return boxes[p[k+"Box"]]
    case "portrait":return [276,276]
    default:return [276,252]
    }
}
const namedPalettes = {
    breeze:["#76c5ff","#c2d8e7","#72e1b6","#274863","#072f4a","#18232d","#eaf0f6","#354552","#3daee9"],
    fluent:["#94cbff","#c2d9ee","#d6c0ff","#234772","#072750","#111827","#ecf1fa","#35405a","#0067c0"],
    apple:["#b4c8ff","#cbc8de","#efbdd7","#39466f","#132449","#151728","#f2f1fc","#38394c","#0a84ff"],
    yaru:["#ffb79f","#e2c0be","#ecb2d5","#5a3231","#512408","#1c191c","#f4eff3","#41393f","#e95420"]
}
const metroTokens = {
    light:{surface:"#eef2f6",surfaceContainer:"#f3f5f8",ink:"#14181f",accent:"#0067c0",corner:2,containerCorner:6},
    dark:{surface:"#14181f",surfaceContainer:"#1d222b",ink:"#f3f5f8",accent:"#4cc2ff",corner:2,containerCorner:6}
}
const skinCorners = {material:20,breeze:6,fluent:8,apple:11,yaru:12}
// Named schemes copied from end4-pC's scripts/colors/schemes/*.json.
// Each scheme has faithful dark and light roles plus selectable accents.
const namedSchemes = {
    nord: {"defaults":{"primary":"cyan","secondary":"blue","tertiary":"purple"},"dark":{"surface":"#2e3440","surface_container_highest":"#4c566a","on_surface":"#eceff4","on_accent":"#2e3440","accents":{"red":"#bf616a","orange":"#d08770","yellow":"#ebcb8b","green":"#a3be8c","teal":"#8fbcbb","cyan":"#88c0d0","blue":"#81a1c1","purple":"#b48ead"}},"light":{"surface":"#eceff4","surface_container_highest":"#c1c8d6","on_surface":"#2e3440","on_accent":"#eceff4","accents":{"red":"#a8434f","orange":"#b8603f","yellow":"#a98021","green":"#6a8a52","teal":"#4f8a89","cyan":"#3f8aa0","blue":"#5e81ac","purple":"#8a6784"}}},
    gruvbox: {"defaults":{"primary":"yellow","secondary":"aqua","tertiary":"blue"},"dark":{"surface":"#282828","surface_container_highest":"#665c54","on_surface":"#ebdbb2","on_accent":"#1d2021","accents":{"red":"#fb4934","orange":"#fe8019","yellow":"#fabd2f","green":"#b8bb26","aqua":"#8ec07c","blue":"#83a598","purple":"#d3869b"}},"light":{"surface":"#fbf1c7","surface_container_highest":"#bdae93","on_surface":"#3c3836","on_accent":"#fbf1c7","accents":{"red":"#9d0006","orange":"#af3a03","yellow":"#b57614","green":"#79740e","aqua":"#427b58","blue":"#076678","purple":"#8f3f71"}}},
    catppuccin: {"defaults":{"primary":"mauve","secondary":"blue","tertiary":"pink"},"dark":{"surface":"#1e1e2e","surface_container_highest":"#585b70","on_surface":"#cdd6f4","on_accent":"#11111b","accents":{"red":"#f38ba8","peach":"#fab387","yellow":"#f9e2af","green":"#a6e3a1","teal":"#94e2d5","blue":"#89b4fa","mauve":"#cba6f7","pink":"#f5c2e7","lavender":"#b4befe"}},"light":{"surface":"#eff1f5","surface_container_highest":"#acb0be","on_surface":"#4c4f69","on_accent":"#eff1f5","accents":{"red":"#d20f39","peach":"#fe640b","yellow":"#df8e1d","green":"#40a02b","teal":"#179299","blue":"#1e66f5","mauve":"#8839ef","pink":"#ea76cb","lavender":"#7287fd"}}},
    dracula: {"defaults":{"primary":"purple","secondary":"pink","tertiary":"cyan"},"dark":{"surface":"#282a36","surface_container_highest":"#4d5066","on_surface":"#f8f8f2","on_accent":"#282a36","accents":{"red":"#ff5555","orange":"#ffb86c","yellow":"#f1fa8c","green":"#50fa7b","cyan":"#8be9fd","purple":"#bd93f9","pink":"#ff79c6"}},"light":{"surface":"#fffbeb","surface_container_highest":"#cfcdbd","on_surface":"#1f1f1f","on_accent":"#fffbeb","accents":{"red":"#cb3a2a","orange":"#a34d14","yellow":"#846e15","green":"#14710a","cyan":"#036a96","purple":"#644ac9","pink":"#a3144d"}}},
    everforest: {"defaults":{"primary":"green","secondary":"aqua","tertiary":"yellow"},"dark":{"surface":"#2d353b","surface_container_highest":"#475258","on_surface":"#d3c6aa","on_accent":"#2d353b","accents":{"red":"#e67e80","orange":"#e69875","yellow":"#dbbc7f","green":"#a7c080","aqua":"#83c092","blue":"#7fbbb3","purple":"#d699b6"}},"light":{"surface":"#fdf6e3","surface_container_highest":"#e0dcc7","on_surface":"#5c6a72","on_accent":"#fdf6e3","accents":{"red":"#f85552","orange":"#f57d26","yellow":"#dfa000","green":"#8da101","aqua":"#35a77c","blue":"#3a94c5","purple":"#df69ba"}}},
    onedark: {"defaults":{"primary":"blue","secondary":"purple","tertiary":"cyan"},"dark":{"surface":"#282c34","surface_container_highest":"#3e4451","on_surface":"#abb2bf","on_accent":"#21252b","accents":{"red":"#e06c75","orange":"#d19a66","yellow":"#e5c07b","green":"#98c379","cyan":"#56b6c2","blue":"#61afef","purple":"#c678dd"}},"light":{"surface":"#fafafa","surface_container_highest":"#dbdbdc","on_surface":"#383a42","on_accent":"#fafafa","accents":{"red":"#e45649","orange":"#986801","yellow":"#c18401","green":"#50a14f","cyan":"#0184bc","blue":"#4078f2","purple":"#a626a4"}}},
    rosepine: {"defaults":{"primary":"iris","secondary":"rose","tertiary":"foam"},"dark":{"surface":"#191724","surface_container_highest":"#524f67","on_surface":"#e0def4","on_accent":"#191724","accents":{"love":"#eb6f92","gold":"#f6c177","rose":"#ebbcba","pine":"#31748f","foam":"#9ccfd8","iris":"#c4a7e7"}},"light":{"surface":"#faf4ed","surface_container_highest":"#cecacd","on_surface":"#575279","on_accent":"#faf4ed","accents":{"love":"#b4637a","gold":"#ea9d34","rose":"#d7827e","pine":"#286983","foam":"#56949f","iris":"#907aa9"}}},
    tokyonight: {"defaults":{"primary":"blue","secondary":"cyan","tertiary":"purple"},"dark":{"surface":"#1a1b26","surface_container_highest":"#343a55","on_surface":"#c0caf5","on_accent":"#16161e","accents":{"red":"#f7768e","orange":"#ff9e64","yellow":"#e0af68","green":"#9ece6a","teal":"#1abc9c","cyan":"#7dcfff","blue":"#7aa2f7","purple":"#bb9af7"}},"light":{"surface":"#e1e2e7","surface_container_highest":"#b4b5b9","on_surface":"#343b58","on_accent":"#e1e2e7","accents":{"red":"#f52a65","orange":"#b15c00","yellow":"#8c6c3e","green":"#587539","teal":"#118c74","cyan":"#007197","blue":"#2e7de9","purple":"#9854f1"}}}
}
const colorNames = ["primary","secondary","tertiary","primary_container","on_primary","surface",
    "on_surface","surface_container_highest","source_color"]
const namedAliases = {nord:"nord",gruvbox:"gruvbox",catppuccin:"catppuccin",dracula:"dracula",
    everforest:"everforest",onedark:"onedark",rosepine:"rosepine",tokyonight:"tokyonight"}
function hexValid(value) { return typeof value === "string" && /^#[0-9a-fA-F]{6}$/.test(value) }
function halfEven(value) {
    const floor = Math.floor(value), rest = value - floor
    if (rest > .5) return floor + 1
    if (rest < .5) return floor
    return floor % 2 === 0 ? floor : floor + 1
}
function hexMix(a, b, amount) {
    const first = channels(a), second = channels(b)
    const mix = i => Math.max(0, Math.min(255, halfEven(first[i] + (second[i] - first[i]) * amount)))
    return "#" + [0, 1, 2].map(i => mix(i).toString(16).padStart(2, "0")).join("")
}
function schemeSpec(name) {
    if (typeof name !== "string") return null
    const key = namedAliases[name.trim().toLowerCase().replace(/[\s_-]+/g, "")]
    return key ? namedSchemes[key] : null
}
function basePalette(mode) {
    if (mode === "light") return {
        primary:"#4f5b92", secondary:"#5b5d72", tertiary:"#775266",
        primary_container:hexMix("#f8f7fb","#4f5b92",.22), on_primary:"#ffffff",
        surface:"#f8f7fb", on_surface:"#1b1b1f", surface_container_highest:"#e3e1e8",
        source_color:"#4f5b92"
    }
    return {
        primary:"#c1c1ff", secondary:"#c6c4dd", tertiary:"#e9b9d3",
        primary_container:"#404178", on_primary:"#292a60", surface:"#131318",
        on_surface:"#e5e1e9", surface_container_highest:"#35343a", source_color:"#25265c"
    }
}
function palette(name, mode, primaryName, secondaryName) {
    const spec = schemeSpec(name)
    if (spec) {
        const tone = mode === "light" ? "light" : "dark"
        const block = spec[tone], accents = block.accents
        const pName = typeof primaryName === "string" && accents[primaryName] ? primaryName : spec.defaults.primary
        const sName = typeof secondaryName === "string" && accents[secondaryName] ? secondaryName : spec.defaults.secondary
        const primary = accents[pName], secondary = accents[sName], tertiary = accents[spec.defaults.tertiary]
        return {
            primary:primary, secondary:secondary, tertiary:tertiary,
            primary_container:hexMix(block.surface, primary, tone === "dark" ? .30 : .22),
            on_primary:block.on_accent, surface:block.surface, on_surface:block.on_surface,
            surface_container_highest:block.surface_container_highest, source_color:primary
        }
    }
    if (name === "metro") {
        const tone = mode === "light" ? "light" : "dark"
        const t = themeTokens("metro", tone === "dark")
        return {
            primary:t.accent, secondary:tone === "dark" ? "#c2d9ee" : "#4a6a8a",
            tertiary:tone === "dark" ? "#d6c0ff" : "#6b4ea8",
            primary_container:hexMix(t.surface, t.accent, tone === "dark" ? .30 : .22),
            on_primary:t.accentText, surface:t.surface, on_surface:t.ink,
            surface_container_highest:hexMix(t.surface, t.ink, tone === "dark" ? .16 : .12),
            source_color:t.accent
        }
    }
    if (name === "ananta") {
        const dark = mode !== "light"
        return dark ? {
            surface:"#12131e", on_surface:"#efeaf8",
            primary:"#b8a8ff", secondary:"#f0b4cb", tertiary:"#8ad7e6",
            primary_container:hexMix("#12131e", "#b8a8ff", .30),
            on_primary:foregroundFor("#b8a8ff"),
            surface_container_highest:"#28293d", source_color:"#b8a8ff"
        } : {
            surface:"#f5f3fc", on_surface:"#1b1829",
            primary:"#5b4bc4", secondary:"#a44a75", tertiary:"#246f84",
            primary_container:hexMix("#f5f3fc", "#5b4bc4", .22),
            on_primary:foregroundFor("#5b4bc4"),
            surface_container_highest:"#e2ddf2", source_color:"#5b4bc4"
        }
    }
    const values = namedPalettes[name]
    if (!Array.isArray(values)) return null
    if (mode === 'light') {
        const t=themeTokens(name,false)
        return Object.assign(basePalette(mode), {
            surface:t.surface,on_surface:t.ink,primary:t.accent,on_primary:t.accentText,
            primary_container:hexMix(t.surface,t.accent,.2),source_color:values[8],
            surface_container_highest:hexMix(t.surface,t.ink,.1)
        })
    }
    const output={}
    colorNames.forEach((k,i)=>output[k]=values[i])
    return output
}
function withAccent(base, accent, mode) {
    if (!hexValid(accent)) return base
    const tone = mode === "light" ? "light" : "dark"
    const primary = accent.toLowerCase()
    const output = copy(base)
    output.primary = primary
    output.source_color = primary
    output.on_primary = foregroundFor(primary)
    output.primary_container = hexMix(output.surface, primary, tone === "dark" ? .30 : .22)
    output.secondary = hexMix(primary, base.secondary, .35)
    output.tertiary = hexMix(primary, base.tertiary, .35)
    return output
}
function withOled(base, mode) {
    const tone = mode === "light" ? "light" : "dark"
    const output = copy(base)
    output.surface = "#000000"
    output.primary_container = hexMix("#000000", output.primary, tone === "dark" ? .30 : .22)
    output.surface_container_highest = hexMix("#000000", output.primary, .16)
    if (luminance(output.on_surface) < .45) output.on_surface = "#e5e1e9"
    return output
}
function safeBackdrop(o) {
    if (!o || typeof o!=="object") return null
    const path = v => typeof v==="string" && v.startsWith("/") && !v.includes("\0") ? v : ""
    const fixed = !!o.colors && colorNames.every(k=>/^#[a-fA-F0-9]{6}$/.test(o.colors[k]))
    const out = {wallpaper:path(o.wallpaper), avatar:path(o.avatar), portrait:path(o.portrait),
        follow:!fixed || o.follow!==false, colors:fixed?o.colors:null,
        scheme:typeof o.scheme==="string"?o.scheme:"tonal-spot"}
    if (o.oled === true) out.oled = true
    return out
}
function selectBackdrop(o, include, schemes) {
    const result = include ? safeBackdrop(o) : null
    // fruit-salad and monochrome are supported by Matugen even when an older
    // caller's selector list only knows the seven original schemes.
    const matugen = ["fruit-salad","monochrome"]
    if (result && !schemes.includes(result.scheme) && !matugen.includes(result.scheme))
        result.scheme = "tonal-spot"
    return result
}
// A gallery image belongs to the old look. A user's own photo survives
// switching to a style that supplies no replacement for that field.
function presetPhoto(field, current, replacement, looks, owners = {}, roots = []) {
    if (replacement || !current) return replacement || ""
    // Match the exact file. A manual pick (including the same file) clears
    // ownership. Older profiles predate this field and can load before the
    // gallery, so also recognise the shell's two managed asset directories.
    if (typeof owners[field] === "string") return owners[field] === current ? "" : current
    const managed = roots.some(root => root && current.startsWith(root + "/"))
        || looks.some(item => item.source && item.backdrop?.[field] === current)
    return managed ? "" : current
}
// The dynamicColors toggle wins over any fixed preset palette: the wallpaper
// palette is extracted through the selected Matugen scheme instead.
function followsWallpaper(backdrop, dynamicColors) {
    return !!(backdrop && (backdrop.follow || dynamicColors))
}
function channels(value) {
    const hex = String(value).match(/^#(?:[0-9a-f]{2})?([0-9a-f]{6})$/i)?.[1]
    return hex ? [0, 2, 4].map(i => parseInt(hex.slice(i, i + 2), 16)) : [0, 0, 0]
}
function luminance(value) {
    const [r, g, b] = channels(value).map(v => {
        const n = v / 255
        return n <= .04045 ? n / 12.92 : Math.pow((n + .055) / 1.055, 2.4)
    })
    return .2126 * r + .7152 * g + .0722 * b
}
function contrastRatio(a, b) {
    const l = luminance(a), r = luminance(b)
    return (Math.max(l, r) + .05) / (Math.min(l, r) + .05)
}
function foregroundFor(background) {
    const white = contrastRatio("#ffffff", background)
    const dark = contrastRatio("#11151c", background)
    return dark >= 4.5 && dark > white ? "#11151c" : white >= 4.5 ? "#ffffff" : "#000000"
}
// Material light can supply dark ink while a custom panel still has a dark tint.
// Keep the requested tint when it's legible, otherwise use the palette surface.
function popupSurface(theme) {
    const panel = theme?.panelColor || "#181a21"
    const surface = theme?.colors?.surface
    return surface && contrastRatio(theme?.ink || "#f4f6fb", panel) < 4.5 ? surface : panel
}
function presetTone(tone, stock, hostTone) {
    if (stock || !["auto", "dark", "light"].includes(tone)) return hostTone
    return darkScheme("material", tone) ? "dark" : "light"
}
function fitAccent(value, background, minimum = 4.5) {
    if (contrastRatio(value, background) >= minimum) return value
    const toward = contrastRatio("#000000", background) > contrastRatio("#ffffff", background) ? 0 : 255
    const rgb = channels(value)
    const blend = amount => "#" + rgb.map(c => Math.round(c + (toward - c) * amount).toString(16).padStart(2, "0")).join("")
    // Find the smallest blend that meets the threshold without dropping the source hue.
    let lo = 0, hi = 1
    for (let i = 0; i < 10; ++i) {
        const mid = (lo + hi) / 2
        if (contrastRatio(blend(mid), background) >= minimum) hi = mid
        else lo = mid
    }
    return blend(hi)
}
// With no explicit tone use the native defaults for the automatic schedule.
function darkScheme(skin, tone, hour, clear) {
    if (tone === "light" || tone === "dark") return tone === "dark"
    if (skin === "material") return true
    return barSkinColors(skin, clear).dark || hour >= 18 || hour < 6
}
function resolveTileContrast(background, foreground, minimum) {
    if (!hexValid(background)) return hexValid(foreground) ? foreground : "#ffffff"
    if (!hexValid(foreground)) return foregroundFor(background)
    const floor = typeof minimum === "number" && Number.isFinite(minimum) && minimum > 1 ? minimum : 4.5
    return fitAccent(foreground, background, floor)
}
function themeTokens(skin, dark) {
    const key = ["material","breeze","fluent","apple","yaru","metro"].includes(skin) ? skin : "material"
    let base
    if (key === "metro") {
        base = metroTokens[dark ? "dark" : "light"]
    } else if (key === "material") {
        const p = basePalette(dark ? "dark" : "light")
        base = {
            surface:p.surface, surfaceContainer:p.surface_container_highest,
            ink:p.on_surface, accent:p.primary,
            corner:skinCorners.material, containerCorner:skinCorners.material
        }
    } else {
        const colors = barSkinColors(key, false, !!dark)
        base = {
            surface:colors.surface, surfaceContainer:colors.surface,
            ink:colors.ink, accent:colors.accent,
            corner:skinCorners[key], containerCorner:skinCorners[key]
        }
    }
    return Object.assign({}, base, {accentText:foregroundFor(base.accent), contrastMin:4.5})
}
function barSkinColors(skin, clear, dim, metro) {
    if (metro && skin === "fluent") {
        const dark = !!dim || !!clear
        const surface = dark ? "#14181f" : "#eef2f6"
        const accent = dark ? "#4cc2ff" : "#0067c0"
        const ink = resolveTileContrast(surface, dark ? "#f3f5f8" : "#14181f")
        return {dark, surface, accent, ink}
    }
    const dark = !!clear || (dim === undefined ? skin === "apple" || skin === "yaru" : !!dim)
    const surface = ({apple:dark?"#141417":"#f5f5f7",yaru:dark?"#131313":"#f6f5f4",fluent:dark?"#202329":"#deebfa",breeze:dark?"#24282b":"#f0f2f5"})[skin] || "#191922"
    const accent = ({apple:dark?"#a9c8ff":"#0064ce",yaru:dark?"#ffab82":"#a73508",fluent:dark?"#60cdff":"#0067c0",breeze:dark?"#6ac6ff":"#116ea9"})[skin] || "#c5baff"
    const ink = dark?"#ffffff":skin==="fluent"?"#141923":"#202429"
    return {dark, surface, accent, ink:resolveTileContrast(surface, ink)}
}
// The native bar and the Ubuntu rail share the same effective QML color.
function barSurface(prefs, theme) {
    const skin = prefs.barColors
    const base = prefs.setup?.bgColor || skin.surface
    const color = prefs.dynamicColors ? Qt.tint(base, Qt.alpha(theme.base, skin.dark ? .28 : .13)) : base
    const alpha = prefs.barTheme === 'apple' && !skin.dark ? Math.max(.82,prefs.barAlpha/100) : prefs.barAlpha/100
    return Qt.alpha(color, alpha)
}
// Client-provided app IDs are icon *names*, never image paths.
function iconKey(value) {
    if (typeof value!=="string" || !/^[A-Za-z0-9][A-Za-z0-9._+-]{0,228}$/.test(value)) return ""
    return value
}
// Optional icon overrides accept only desktop entry names. Unknown and
// absolute paths keep the existing system route; no toplevel data enters IPC.
function themeId(value) {
    return typeof value === "string" && /^[A-Za-z0-9_][A-Za-z0-9._+-]{0,127}$/.test(value) &&
        !value.includes("..") && !/[\r\n]/.test(value)
}
function themeIconNames(entries) {
    const seen = new Set()
    for (const entry of entries) {
        const name = iconKey(entry?.icon)
        if (name && themeId(name)) seen.add(name)
        if (seen.size === 512) break
    }
    return Array.from(seen)
}
function iconBatch(paths, requested) {
    if (!paths || typeof paths !== "object" || Array.isArray(paths)) return null
    const safe = {}
    for (const key of Object.keys(paths)) {
        const path = paths[key]
        if (!requested.includes(key) || !iconKey(key) || typeof path !== "string" ||
            path.length > 4096 || !path.startsWith("/") || path.startsWith("//") ||
            /[\x00-\x1f\x7f]/.test(path) || /\/\.{1,2}\//.test(path) || !/\.(png|svg)$/.test(path))
            return null
        safe[key] = path
    }
    return safe
}
function barGroups(groups, defaults) {
    const names = {
        leftSidebarButton:"dashboard",launcherButton:"menu",systemIcons:"controls",workspaces:"spaces",
        weatherBar:"weather",media:"now",clockWidget:"agenda",utilButtons:"settings",networkSpeed:"traffic",
        activeWindow:"active",docktoPanel:"dock",resources:"system",sysTray:"tray",systemTray:"tray",
        powerButton:"controls",hyprlandXkbIndicator:"keys",avatar:"avatar",bluetooth:"controls",
        rightSidebarButton:"controls",batteryIndicator:"battery",visualizer:"wave"
    }
    const seen=[]
    const result=groups.map(group=>{
        const zone=[]
        for(const k of group) {
            const keys = k==="dynamicIsland" ? ["weather","avatar","controls","agenda"] : [names[k]]
            for (const key of keys) {
                if (!key || seen.includes(key)) continue
                seen.push(key)
                zone.push(key)
            }
        }
        return zone
    })
    return seen.length ? result : copy(defaults)
}
// Only bundled styles have translatable names. Imported names and authors are data.
function lookName(item, i18n) {
    return builtin.some(b=>b.id===item.id) ? i18n.t(item.name) : item.name
}
function lookNote(item, i18n) {
    const src = item.source
    if (!src || item.system) return i18n.t(item.note)
    if (src.wallpaper && Array.isArray(src.adjustments?.enabled))
        return src.author + i18n.t("  ·  Ajustado à prévia")
    return src.remote ? src.author+"  ·  "+i18n.number(src.bytes/1048576,1)+" MB" : i18n.t("end4-pC local")
}
function end4BarOptions(bar) {
    const b = bar || {}
    const corner = Number.isInteger(b.cornerStyle) && b.cornerStyle >= 0 && b.cornerStyle <= 6 ? b.cornerStyle : 0
    const show = b.showBackground !== false
    // The two tab styles wrap the groups even when the strip between them
    // is transparent. Keep that distinction on side edges as well.
    if (show && (corner === 4 || corner === 6))
        return {barStyle:"concave", barMargin:0, barRadius:corner===4?24:23, barHeight:b.vertical?40:38}
    let style = show ? "islands" : "clear", margin = 6, radius = 23, height = 38
    switch (corner) {
    case 1: style = show ? "floating" : "clear"; margin = 8; radius = show ? 20 : 23; height = show ? 40 : 34; break
    case 2: style = show ? "islands" : "clear"; margin = 4; radius = 12; height = 36; break
    case 3: style = show ? "inset" : "clear"; margin = 4; radius = 24; height = 38; break
    case 5: style = show ? "flush" : "clear"; margin = 0; radius = 0; height = 38; break
    }
    const override = next => {
        if (style === next) return
        style = next
        if (next === "islands") { margin = 6; radius = 23; height = 38 }
        else if (next === "inset") { margin = 4; radius = 24; height = 38 }
        else if (next === "clear") { margin = b.showFrame ? 8 : 2; radius = 23; height = 34 }
        else if (next === "flush") { margin = 0; radius = 0; height = 38 }
    }
    if (b.borderless === "transparent")
        override(show && b.frameColor === "black" ? "inset" : "clear")
    else if (b.borderless === "segmented" || b.borderless === "separated")
        override(show ? "islands" : "clear")
    if (style === "flush") margin = 0
    else if (style === "clear") margin = b.showFrame ? 8 : 2
    if (b.vertical) {
        radius = 8
        height = 40
        if (show) { style = "flush"; margin = 0 }
        else { margin = b.showFrame ? 8 : 2 }
    }
    return {barStyle:style, barMargin:margin, barRadius:radius, barHeight:height}
}
function end4Transparency(src) {
    const app = src.appearance || {}, t = app.transparency || {}, glass = src.glass || {}
    const clamp = (v, low, high) => Math.max(low, Math.min(high, v))
    const number = (v, fallback) => typeof v === "number" && isFinite(v) ? v : fallback
    const enabled = !!t.enable
    const bg = clamp(number(t.backgroundTransparency, 0), 0, 1)
    const content = clamp(number(t.contentTransparency, 0), 0, 1)
    const barAlpha = enabled ? clamp(Math.round((1 - bg) * 100), 0, 100) : 100
    let widgetAlpha = enabled ? clamp(Math.round((1 - content) * 100), 35, 100) : 100
    if (glass.enable) widgetAlpha = Math.min(widgetAlpha, clamp(Math.round((1 - .6) * 100), 35, 100))
    const panelTone = glass.enable ? "glass" : enabled ? "tinted" : "dark"
    return {barAlpha, widgetAlpha, panelTone}
}
function end4Palette(src) {
    const app = src.appearance || {}, info = app.palette || {}
    const rawMode = info.polarity || info.mode || app.mode || app.tone || src.polarity || src.mode || ""
    const mode = String(rawMode).toLowerCase() === "light" ? "light" : "dark"
    const oled = app.uiBackground === "oled"
    const named = info.namedScheme || src.namedScheme || ""
    const accentRaw = info.accentColor || src.accentColor || ""
    const accent = hexValid(accentRaw) ? accentRaw.toLowerCase() : ""
    const spec = schemeSpec(named)
    if (!spec && !accent) return {colors:null, mode, oled}
    let colors = spec ? palette(named, mode, info.namedSchemePrimary || "", info.namedSchemeSecondary || "") : basePalette(mode)
    if (accent) colors = withAccent(colors, accent, mode)
    if (oled) colors = withOled(colors, mode)
    return {colors, mode, oled}
}
function end4SpaceStyle(bar) {
    const b = bar || {}, ws = b.workspaces || {}
    const style = ws.style || "", indicator = ws.indicatorStyle || ""
    if (indicator === "icon" || style === "gnome" || style === "icon") return "icons"
    if (style === "names") return "names"
    return b.workspaceStyle === "icon" || b.workspaceStyle === "gnome" ? "icons" : "dots"
}
function end4Look(src,initialBars) {
    const record={id:(src.remote?"web:":"end4:")+src.id,name:src.name,icon:"wallpaper",source:src}
    if (!src.wallpaper) return record
    const p=factory(0,initialBars), b=src.bar||{}, w=copy(src.widgets||{}), d=src.dock||{}
    const clockInfo=src.clock||{}, glass=src.glass||{}, appearance=src.appearance||{}
    const patch=src.adjustments||{}
    if (Array.isArray(patch.enabled)) {
        // Some gallery authors hid cards before exporting but left all the
        // geometry. Use the reviewed visibility hints only for pinned editions.
        for(const k of patch.enabled) if(w[k]) w[k].enable=true
    }
    p.barEdge=b.vertical?(b.bottom?"right":"left"):b.bottom?"bottom":"top"
    const barOptions=end4BarOptions(b)
    p.barStyle=barOptions.barStyle
    p.barMargin=barOptions.barMargin
    p.barHeight=barOptions.barHeight
    p.barRadius=barOptions.barRadius
    p.barBorder=false
    p.showFrame=!!b.showFrame
    p.frameTone=b.frameColor==="black"?"black":"surface"
    p.frameSize=Math.min(24,Math.max(1,b.frameThickness||4))
    p.spaceStyle=end4SpaceStyle(b)
    p.groups=barGroups(b.groups||[],initialBars&&initialBars[0]?initialBars[0]:[])
    const transparency=end4Transparency(src)
    p.barAlpha=transparency.barAlpha
    p.widgetAlpha=transparency.widgetAlpha
    p.panelTone=transparency.panelTone
    p.widgetGlass=!!glass.enable
    p.colorful=true
    const position=["bottom","left","right"].includes(d.position)?d.position:"auto"
    const verticalDock=position==="left"||position==="right"
    p.dockEdge=position
    p.dockMode=d.enable ? (d.hoverToReveal?"hover":"fixed") : "off"
    p.dockStyle=verticalDock||d.style==="rail"?"rail":d.style==="float"?"glass":"cards"
    const dockIcon=typeof d.iconSize==="number"&&isFinite(d.iconSize)&&d.iconSize>0?d.iconSize:43
    p.dockSize=Math.max(34,Math.min(68,Math.round(dockIcon+(d.magnify?4:0))))
    p.widgetLayout="canvas"
    const srcWidth=Number.isFinite(src.width)&&src.width>0?src.width:1920
    const srcHeight=Number.isFinite(src.height)&&src.height>0?src.height:1080
    p.canvasWidth=srcWidth
    p.canvasHeight=srcHeight
    const clockStyle=clockInfo.style||(w.clock&&w.clock.style)||""
    const clockVertical=clockInfo.digital?!!clockInfo.digital.vertical:!!(w.clock&&w.clock.vertical)
    p.clockFace=({pixel:"stack",digital:clockVertical?"slim":"wide",cookie:"flower",daily:"daily"})[clockStyle]||"stack"
    const cookieSides=clockInfo.cookie&&clockInfo.cookie.sides?clockInfo.cookie.sides:src.clockSides||9
    p.clockSides=Math.max(5,Math.min(18,Math.round(cookieSides)))
    p.artShape=({Arch:"arch",Clover8Leaf:"clover",Bun:"bun",Square:"square"})[src.portraitShape]||"round"
    p.statsVertical=!!(w.resources&&w.resources.vertical)
    p.timersVertical=!!(w.timers&&w.timers.vertical)
    p.visualizer=!!(w.visualizer&&w.visualizer.enable)
    p.widgetTone=["content","rainbow"].includes(src.scheme) && (w.timers?.enable || w.todo?.enable) ? "varied":"tonal"
    p.calendarBox=({"1x1":"tile","1x2":"week","2x2":"month"})[w.calendar?.sizeMode]||"large"
    p.identityBox=({"2x2":"large","2x3":"banner"})[w.userCard?.sizeMode]||"compact"
    const sizes={"1x1":"tile","1x2":"compact","1x3":"wide","2x2":"large","2x3":"banner"}
    p.weatherBox=sizes[w.weather?.sizeMode]||"compact"
    p.playerBox=sizes[w.media?.sizeMode]||"large"
    // Several gallery previews were recorded at a smaller resolution than
    // the editor canvas. Infer its extent from the outermost enabled tiles.
    const sizesById={}
    let right=srcWidth, bottom=srcHeight
    for(const id of Object.keys(widgetInfo)) {
        const [key,flag]=widgetInfo[id], item=w[key]
        if (!item?.enable) continue
        const [tw,th]=tileSize(id,p)
        const ratio=id==="portrait"?Math.max(.5,Math.min(1.6,(src.portraitSize||276)/276)):1
        sizesById[id]=[tw*ratio,th*ratio,ratio]
        if(item.x<srcWidth*1.55 && item.y<srcHeight*1.55) {
            right=Math.max(right,item.x+tw*ratio+18)
            bottom=Math.max(bottom,item.y+th*ratio+18)
        }
    }
    if(right>srcWidth*1.02 || bottom>srcHeight*1.02) {
        const factor=Math.max(right/srcWidth,bottom/srcHeight)
        p.canvasWidth=Math.round(srcWidth*factor/40)*40
        p.canvasHeight=Math.round(srcHeight*factor/40)*40
    }
    // Remove only margins already present in the original. The desktop then
    // reserves the live bar and dock at their current logical sizes.
    const edge = p.barHeight + (p.barStyle === "flush" ? 0 : 2*p.barMargin)
    const dock = p.dockMode === "fixed" ? p.dockSize + 42 : 0
    let left = p.barEdge === "left" ? edge : 0
    let rightInset = p.barEdge === "right" ? edge : 0
    let top = p.barEdge === "top" ? edge : p.barEdge === "bottom" ? dock : 0
    let base = p.barEdge === "bottom" ? edge : dock
    for (const id of Object.keys(sizesById)) {
        const item = w[widgetInfo[id][0]], [tw,th] = sizesById[id]
        const x = item.x + (id === "clock" && p.clockFace === "stack" ? 45 : 0)
        left = Math.max(0, Math.min(left, x))
        rightInset = Math.max(0, Math.min(rightInset, p.canvasWidth-x-tw))
        top = Math.max(0, Math.min(top, item.y))
        base = Math.max(0, Math.min(base, p.canvasHeight-item.y-th))
    }
    p.canvasWidth = Math.max(320, Math.round(p.canvasWidth-left-rightInset))
    p.canvasHeight = Math.max(240, Math.round(p.canvasHeight-top-base))
    for (const id of Object.keys(widgetInfo)) {
        const [key,flag]=widgetInfo[id], item=w[key]
        p[flag]=!!item?.enable
        if (!p[flag]) continue
        const [tw,th,zoom]=sizesById[id]
        const px=item.x+(id==="clock"&&p.clockFace==="stack"?45:0)
        const py=item.y
        // A preset may have been made for a different aspect ratio. Keep all
        // control surfaces reachable even for legacy coordinates outside it.
        const limit = v => Math.max(0,Math.min(1,v))
        p.positions[id]={x:limit((px-left)/Math.max(1,p.canvasWidth-tw)),y:limit((py-top)/Math.max(1,p.canvasHeight-th)),zoom}
    }
    const paletteInfo=end4Palette(src)
    p.settingsTone=paletteInfo.mode==="light"?"light":"dark"
    Object.assign(p,clean(patch,[]))
    const fixed=paletteInfo.colors
    record.backdrop={avatar:src.avatar||"",portrait:src.portrait||"",wallpaper:src.wallpaper,
        scheme:!src.scheme||src.scheme==="auto"?"neutral":src.scheme,follow:!fixed,colors:fixed}
    if (paletteInfo.oled) record.backdrop.oled = true
    record.data=p
    return record
}

// Independent style axes. The same bar slots, favorites, actions and popup
// controller stay live when a user combines pieces from different desktops.
var systems = [
    {key:"plasma", name:"KDE Plasma 6", note:"Breeze  ·  Painel flutuante",icon:"desktop_windows",theme:"breeze",
        options:{barStyle:"floating",barEdge:"bottom",barHeight:44,barMargin:6,barAlpha:94,barRadius:9,barBorder:true,
            launcherMode:"kickoff",groups:[["menu","dock"],[],["windows","controls","agenda","dashboard"]]}},
    {key:"windows",name:"Windows 11",note:"Barra central e menu Iniciar",icon:"grid_view",theme:"fluent",
        options:{barEdge:"bottom",barHeight:48,barAlpha:96,desktopIcon:"trash",launcherMode:"start",
            groups:[["weather"],["menu","search","windows","dock"],["controls","agenda","dashboard"]]}},
    {key:"windows81",name:"Windows 8.1 Revamped",note:"Metro + Fluent  ·  blocos e acrílico",icon:"grid_view",
        theme:"fluent",palette:"metro",asset:"windows81",
        options:{barEdge:"bottom",barStyle:"flush",barHeight:44,barMargin:0,barAlpha:94,barRadius:0,barBorder:true,
            panelCurve:"square",panelTone:"glass",panelAlpha:95,dockMode:"off",desktopIcon:"trash",
            launcherMode:"grid",lockClock:"wide",widgetLayout:"canvas",artShape:"square",widgetScale:95,
            groups:[["menu","dock"],[],["controls","agenda"]]}},
    {key:"macos",name:"macOS Sonoma",note:"Menu no topo e dock de vidro",icon:"laptop_mac",theme:"apple",
        options:{barHeight:29,barAlpha:20,dockMode:"fixed",dockStyle:"glass",dockSize:53,dockEdge:"bottom",
            panelPlace:"center",launcherMode:"launchpad",groups:[["menu","active","menubar"],[],["search","controls","agenda"]]}},
    {key:"ubuntu",name:"Ubuntu 24.04",note:"Painel GNOME e dock lateral",icon:"view_sidebar",theme:"yaru",
        options:{barHeight:32,barAlpha:100,dockMode:"fixed",dockStyle:"rail",dockLayout:"bar",dockSize:48,dockEdge:"left",
            launcherMode:"overview",desktopIcon:"home",groups:[["spaces"],["agenda"],["controls"]]}}
]
function systemLook(item, files, initialBars) {
    const p = Object.assign(factory(0,initialBars), {
        barTheme:item.theme, controlsTheme:item.theme, barStyle:"flush", barRadius:0,barBorder:false,
        barMargin:0,barEdge:"top",fontMode:"system",panelTone:"tinted",panelCurve:"soft",
        widgetsVisible:false, launcherIconTint:false, colorful:true, showHints:false, lockPanels:false,lockClock:"slim",
        lockBlur:item.theme==="yaru"?62:item.theme==="breeze"?12:0,lockShade:item.theme==="apple"?20:26,
        use24Hour:true, deckStyle:2
    }, copy(item.options))
    const wallpaper = files[item.key] || files[item.asset] || ""
    return {id:"system:"+item.key,name:item.name,note:item.note,icon:item.icon,system:item.key,asset:item.asset || item.key,data:p,
        source:{name:item.name,wallpaper,preview:wallpaper,id:item.key},
        backdrop:{wallpaper,scheme:"tonal-spot",colors:palette(item.palette || item.theme),follow:false}}
}

// Keep the familiar app name until two documents would look identical.
function switchCaption(win, windows, app, titleOnly) {
    if (!win) return app
    const peers = windows.filter(w => w && w.appId === win.appId)
    if (peers.length < 2 && !titleOnly) return app
    const title = w => (w.title || "").trim() || app
    const label = title(win)
    const same = peers.filter(w => title(w) === label)
    if (same.length < 2) return label
    // Native handles retain identity; projected rows may be copied by Qt.
    const index = same.findIndex(w => w === win || (typeof win.id === "string" && win.id && win.id === w.id))
    return index < 0 ? label : label + " · " + (index + 1)
}

// Device preferences take precedence over presets that omit a tray slot.
// Keep the original groups intact for export and undo.
function barWithTray(groups, enabled) {
    if (!enabled || groups.some(zone=>zone.includes("tray"))) return groups
    const end = groups[2].slice()
    const controls = end.indexOf("controls")
    end.splice(controls < 0 ? end.length : controls, 0, "tray")
    return [groups[0], groups[1], end]
}
