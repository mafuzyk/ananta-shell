// Data shared by the four native-looking settings windows. Each destination is
// either a shell page, an action, or a group from the active compositor.
const entries = {
    session: ["Sessão","desktop_windows","#317ddd","display"],
    shellUpdates: ["Atualizações","sync","#298369","software-update"],
    colors: ["Aparência","palette","#317ddd","theme-global"],
    looks: ["Temas","style","#6f52cf","theme"],
    wallpaper: ["Papel de parede","wallpaper","#248ab4","wallpaper"],
    panels: ["Interface","tune","#5e626e","theme-applications"],
    bar: ["Barra e dock","dock_to_bottom","#5a6f86","plasma"],
    menu: ["Lançador","apps","#2094d1","menu-edit"],
    alerts: ["Notificações","notifications","#e94350","notification"],
    modules: ["Organizar módulos","drag_indicator","#5364c5","plasma"],
    favorites: ["Organizar favoritos","favorite","#c4548c","menu-edit"],
    launcherIcon: ["Ícone do lançador","apps","#2094d1","menu-edit"],
    tuning: ["Ajustes finos","dashboard_customize","#7851bf","tweaks"],
    profiles: ["Perfis da shell","import_export","#4359c8","theme-global"],
    lock: ["Tela de bloqueio","lock","#656876","screensaver"],
    widgets: ["Widgets","widgets","#be4cc7","plasma-theme"],
    clock: ["Data e hora","schedule","#e14346","clock"],
    languages: ["Idiomas","language","#2374cc","locale"],
    access: ["Acessibilidade","accessibility_new","#197be0","accessibility"],
    account: ["Perfil","person","#808895","user"],
    devices: ["Som e conexões","volume_up","#ea4052","sound"],
    windows: ["Janelas","web_asset","#416acf","theme-windowdecorations"],
    monitors: ["Monitores","desktop_windows","#197fe6","display"],
    input: ["Mouse e touchpad","mouse","#818793","mouse"],
    shortcuts: ["Atalhos de teclado","keyboard","#777985","keyboard-shortcut"],
    spaces: ["Espaços de trabalho","filter_none","#217aba","virtual"],
    theme: ["Cores do Jay","format_paint","#ba6276","color"],
    system: ["Sistema","settings","#787d82","-system"],
    overview: ["Início","home","#1e90ee","-system"],
    workbench: ["Editor Material","dashboard_customize","#8056c7","plasma-theme"]
}
const labels = {
    breeze: {colors:"Configurações rápidas",monitors:"Tela e monitor",input:"Mouse",shortcuts:"Teclado e atalhos",looks:"Tema global",bar:"Painéis e dock",widgets:"Área de trabalho",windows:"Comportamento de janelas",spaces:"Áreas de trabalho virtuais",panels:"Estilo dos aplicativos",lock:"Bloqueio de tela"},
    fluent: {colors:"Personalização",devices:"Dispositivos e conexões",account:"Contas",menu:"Iniciar",wallpaper:"Tela de fundo",bar:"Barra de tarefas",monitors:"Tela",input:"Mouse",shortcuts:"Teclado",panels:"Cores e interface",spaces:"Áreas de trabalho"},
    apple: {colors:"Aparência",devices:"Som e Rede",wallpaper:"Imagem de Fundo",monitors:"Telas",input:"Mouse",shortcuts:"Teclado",spaces:"Mission Control",lock:"Tela Bloqueada",menu:"Launchpad",system:"Geral",bar:"Mesa e Dock",clock:"Data e Hora",looks:"Temas da Mesa",account:"Meu Perfil",panels:"Central de Controle"},
    yaru: {bar:"Ubuntu Desktop",monitors:"Monitores",clock:"Data e hora",input:"Mouse e touchpad",shortcuts:"Teclado",spaces:"Multitarefas",wallpaper:"Plano de fundo",devices:"Rede e som",account:"Usuários",lock:"Bloqueio de tela"}
}
const sidebar = {
    breeze: ["colors","#Entrada e saída","input","shortcuts","monitors","devices","#Aparência e estilo","looks","panels","wallpaper","theme","#Espaço de trabalho","windows","spaces","bar","menu","widgets","lock","alerts","#Sistema","system","clock","languages","account","access","workbench"],
    fluent: ["overview","system","devices","monitors","colors","looks","wallpaper","bar","panels","lock","widgets","alerts","menu","account","clock","languages","access","shortcuts","windows","input","spaces","workbench"],
    apple: ["devices","alerts","system","#","colors","access","panels","bar","monitors","wallpaper","widgets","menu","looks","#","lock","shortcuts","input","spaces","windows","clock","languages","theme","workbench"],
    yaru: ["devices","monitors","input","shortcuts","#","colors","bar","spaces","menu","widgets","looks","#","access","alerts","lock","account","clock","languages","system","windows","panels","theme","workbench"]
}
function editorLabel(skin) {
    return ({breeze:"Editor KDE",fluent:"Editor do Windows",apple:"Editor do macOS",yaru:"Editor do Ubuntu"})[skin] || "Editor Material"
}
function entry(id,skin) {
    if (["niri","mangowc","labwc"].includes(id)) return {id,label:({niri:"Niri",mangowc:"MangoWC",labwc:"labwc"})[id],glyph:"tune",tint:"#1683a6",icon:"preferences-system-windows"}
    if (id==="hyprland") return {id,label:"Hyprland",glyph:"tune",tint:"#1683a6",icon:"preferences-system-windows"}
    if (id.startsWith("hypr/")) {
        const group=id.slice(5)
        const extra={shortcuts:["Atalhos","bolt"],theme:["Cores","palette"],keyboard:["Teclado","keyboard"],effects:["Efeitos","blur_on"],apps:["Apps padrões","apps"]}
        const [label,glyph]=extra[group] || entries[group] || entries.windows
        return {id,label,glyph,child:true,tint:"#1683a6",icon:"preferences-system-windows"}
    }
    const data=entries[id] || entries.colors
    return {id:id,label:id==="workbench" ? editorLabel(skin) : labels[skin]?.[id] || data[0],glyph:data[1],tint:data[2],
            icon:data[3][0]==="-"?"preferences"+data[3]:"preferences-desktop-"+data[3]}
}
// Clock formatting belongs to the shell even without the native compositor clock editor.
function compositorOnly(id) {
    return ["input","shortcuts","monitors","windows","spaces","theme","system","keyboard"].includes(id)
}
function jayOnly(id) {
    return compositorOnly(id)
}
function nav(skin, t = s => s, hasJay = true, hyprGroups = null, portable = "") {
    const ids = (sidebar[skin] || sidebar.fluent).slice()
    ids.splice(skin==="breeze" ? ids.indexOf("input") : 1, 0, "session", "shellUpdates")
    ids.splice(ids.indexOf("colors")+1,0,"tuning")
    ids.splice(ids.indexOf("bar")+1,0,"modules")
    ids.splice(ids.indexOf("menu")+1,0,"launcherIcon")
    if (hyprGroups) ids.splice(ids.indexOf("session")+1,0,"hyprland",...hyprGroups.map(g=>"hypr/"+g.id))
    else if (["niri","mangowc","labwc"].includes(portable)) ids.splice(ids.indexOf("session")+1,0,portable)
    return ids.filter(id => hasJay || !compositorOnly(id)).map(id => {
        const item = id[0] === "#" ? {id:"",label:id.slice(1),header:true} : entry(id,skin)
        item.label = t(item.label)
        return item
    })
}
function normalized(text) {
    return String(text || "").normalize("NFD").replace(/[\u0300-\u036f]/g,"").trim().toLowerCase()
}
const families = [["material","Material"],["breeze","Plasma"],["fluent","Windows 11"],["apple","macOS"],["yaru","Ubuntu"]]
const linked = [["auto","Automático"]].concat(families)
const faces = [["radial","Radial"],["list","Lista"],["grid","Grade"],["kickoff","Kickoff"],["start","Iniciar"],["launchpad","Launchpad"],["overview","GNOME"],["spaces","Visão geral"]]
const edges = [["top","Topo"],["bottom","Base"],["left","Esquerda"],["right","Direita"]]
const modes = [["light","Claro"],["dark","Escuro"],["auto","Automático"]]
const density = [["compact","Pequeno"],["normal","Médio"],["large","Grande"]]
function pick(id,label,values,glyph,hint) {
    return {id,label,kind:"choice",choices:values.map(pair=>({value:pair[0],label:pair[1]})),glyph,hint}
}
function toggle(id,label,glyph,hint) { return {id,label,kind:"bool",glyph,hint} }
function scale(id,label,min,max,unit,glyph,step) { return {id,label,kind:"range",min,max,unit:unit||" px",step:step||1,glyph} }
function jump(id,label,hint,glyph) { return {id,label,kind:"link",glyph,hint} }
function group(label,items) { return {label,items} }
function pages(skin,hasJay = true) {
    const mac=skin==="apple", win=skin==="fluent", gnome=skin==="yaru"
    const style=pick("settingsTheme","Estilo dos ajustes",linked,"settings","Automático acompanha o estilo da barra")
    const dynamic=toggle("dynamicColors","Cores dinâmicas do papel de parede","palette","Puxa a paleta do wallpaper mesmo em presets de sistema ou end4")
    const size=pick("settingsDensity","Tamanho da barra lateral",density,"view_sidebar")
    const motion=toggle("reduceMotion","Reduzir movimento","speed")
    const format=toggle("use24Hour","Relógio de 24 horas","schedule")
    const date=toggle("showDay","Mostrar data na barra","calendar_month")
    const cal=pick("calendarTheme","Calendário da barra",linked,"calendar_month")
    const dock=[
        pick("dockMode","Visibilidade do dock",[["off","Oculto"],["hover","Ocultar automaticamente"],["fixed","Sempre visível"]],"visibility"),
        pick("dockEdge","Posição na tela",[["auto","Automática"]].concat(edges),"open_with"),
        pick("dockStyle","Formato do dock",[["cards","Material"],["rail","Trilho"],["glass","Vidro"]],"view_compact"),
        pick("dockLayout","Comprimento do dock",[["compact","Compacto"],["bar","Barra inteira"]],"open_in_full"),
        scale("dockSize","Tamanho dos ícones",34,68," px","grid_view"),
        toggle("dockRunning","Mostrar aplicativos abertos","web_asset"),
        toggle("useFavorites","Usar os favoritos do lançador","favorite"),
        toggle("decorateIcons","Adaptar ícones ao estilo","palette")]
    const bar=[
        pick("barEdge","Posição da barra",edges,"open_with"),
        toggle("barVisible","Mostrar barra","visibility"),
        pick("barTheme","Estilo da barra",families,"format_paint"),
        pick("barStyle","Formato da barra",[["flush","Inteira"],["floating","Flutuante"],["islands","Grupos"],["clear","Livre"],["inset","Recorte"],["concave","Côncavas"]],"view_compact"),
        scale("barHeight","Altura",26,60," px","height"),scale("barRadius","Cantos",0,28," px","rounded_corner"),
        scale("barScreenGap","Distância da tela",0,64," px","fit_screen"),
        scale("barWindowGap","Distância das janelas",0,64," px","fit_screen"),
        scale("barMargin","Margem nas pontas",0,28," px","fit_screen"),scale("barAlpha","Opacidade",0,100,"%","opacity"),
        toggle("barBorder","Contorno","square"),toggle("reserveSpace","Reservar espaço nas bordas","fit_screen"),
        pick("spaceStyle","Indicador de espaços",[["dots","Pontos"],["icons","Ícones"],["names","Nomes"]],"workspaces"),
        jump("launcherIcon","Ícone do lançador","Escolha um símbolo ou use um arquivo","apps"),
        jump("modules","Organizar módulos","Arraste entre os três grupos","drag_indicator")]
    const desktop=[pick("desktopIcon","Ícone na área de trabalho",[["off","Nenhum"],["home","Pasta pessoal"],["trash","Lixeira"]],"folder"),
        jump("widgets","Widgets","Relógio, clima e ferramentas","widgets")]
    const panelStyle=[
        pick("controlsTheme","Controles rápidos",families,"tune"),cal,
        pick("controlPlace","Posição dos controles",[["auto","Automática"],["left","Esquerda"],["center","Centro"],["right","Direita"]],"open_with"),
        pick("switcherTheme","Alt+Tab",linked,"filter_none"),
        pick("wallpaperTheme","Seletor de fundos",linked,"wallpaper","Super+C"),
        jump("alerts","Notificações","Central e avisos na tela","notifications"),
        jump("action:controls","Abrir controles rápidos","","tune")]
    const dashboard=[
        pick("dashboardTheme","Estilo do Dashboard",linked,"space_dashboard"),
        pick("panelPlace","Posição do Dashboard",[["edge","Junto à barra"],["center","Centro"],["top","Topo"],["bottom","Base"]],"space_dashboard"),
        pick("panelTone","Superfície",[["dark","Escura"],["tinted","Tonal"],["glass","Vidro"]],"blur_on"),
        pick("panelCurve","Cantos",[["square","Retos"],["soft","Suaves"],["round","Redondos"]],"rounded_corner"),
        scale("panelAlpha","Opacidade",65,100,"%","opacity"),jump("action:dashboard","Abrir Dashboard","","space_dashboard")]
    const winPersonal=[
        jump("wallpaper","Tela de fundo","Imagem da área de trabalho e pastas de imagens","wallpaper"),
        jump("panels","Cores","Modo de exibição, cor de destaque e estilo dos ajustes","palette"),
        jump("looks","Temas","Instalar, criar e gerenciar temas","format_paint"),
        jump("lock","Tela de bloqueio","Personalize o relógio e os cartões de bloqueio","lock"),
        jump("menu","Iniciar","Aplicativos fixados e estilo do menu","apps"),
        jump("bar","Barra de tarefas","Comportamento da barra, posição e ícones","dock_to_bottom"),
        jump("widgets","Widgets","Layout, escala e ferramentas da área de trabalho","widgets"),
        jump("theme","Cores das janelas","Bordas e títulos do Jay","web_asset")]
    const sections = {
        colors:win ? [group("",[dynamic].concat(winPersonal))] : mac ? [
            group("",[dynamic,size,style,pick("controlsTheme","Central de Controle",families,"tune")]),
            group("",[motion,toggle("barBorder","Mostrar contorno da barra","square"),date]),
            group("",[jump("looks","Temas da Mesa","","style"),jump("wallpaper","Imagem de Fundo","","wallpaper"),jump("panels","Mais opções de aparência","","tune")])]
            :gnome ? [group("Interface",[dynamic,style,jump("looks","Temas da área de trabalho","","style")])] : [],
        panels:[group("Ajustes",[dynamic,style,pick("settingsTone","Modo",modes,"dark_mode"),size,motion,scale("animationSpeed","Velocidade das animações",50,200,"%","speed",10)]),
            group("Painéis",panelStyle),group("Dashboard",dashboard)],
        bar:gnome||mac?[group("Barra",bar),group(mac?"Mesa":"Área de trabalho",desktop),group("Dock",dock)] :
            [group("",bar),group("Dock",dock),group("Área de trabalho",desktop)],
        menu:[group("Aplicativos",[
            pick("launcherMode","Estilo do lançador",faces,"apps"),
            pick("overviewGrid","Grade de espaços",[["10x1","10 × 1"],["5x2","5 × 2"],["2x5","2 × 5"]],"grid_view","Distribuição na Visão geral"),
            pick("count","Número de favoritos",[[4,"Quatro"],[6,"Seis"],[8,"Oito"]],"favorite"),
            jump("launcherIcon","Ícone do lançador","Escolha um símbolo ou use um arquivo","apps"),
            jump("action:menu","Testar lançador","","apps")]),
            group("Aparência",[scale("size","Tamanho",72,135,"%","fit_screen"),scale("angle","Rotação do menu radial",-180,180,"°","rotate_right"),
            toggle("labels","Mostrar nomes","text_fields"),toggle("colorful","Ícones dos aplicativos","palette"),toggle("showHints","Dicas de teclado","keyboard")])],
        alerts:[group("Notificações",[
            pick("notificationsTheme","Aparência dos avisos",linked,"notifications"),
            toggle("doNotDisturb","Não perturbe","notifications_off","Guarda as notificações na central sem avisar na tela"),
            toggle("showBanners","Exibir banners","notifications"),
            pick("notificationPlace","Posição dos avisos e da central",[["auto","Automática"],["topRight","Topo à direita"],["topCenter","Topo no centro"],["topLeft","Topo à esquerda"],["bottomRight","Base à direita"],["bottomCenter","Base no centro"],["bottomLeft","Base à esquerda"]],"open_with"),
            jump("example","Enviar notificação de teste","Usa a aparência escolhida","notifications"),
            jump("action:notices","Abrir central de notificações","","notifications")])],
        lock:[group("",[pick("lockTheme","Estilo do bloqueio",linked,"lock"),jump("action:lock-preview","Ver prévia","Nenhuma senha é solicitada","visibility"),
            pick("lockClock","Relógio",[["wide","Digital"],["stack","Empilhado"],["slim","Fino"]],"schedule"),
            scale("lockShade","Escurecimento",20,85,"%","dark_mode"),scale("lockBlur","Desfoque",0,100,"%","blur_on")]),
            group("Conteúdo",[toggle("lockAvatar","Foto do perfil","person"),toggle("lockPanels","Cartões laterais","view_sidebar"),
                toggle("lockWeather","Cidade e clima","partly_cloudy_day"),toggle("lockMedia","Capa e nome da música","music_note")])],
        clock:[group("Relógio",[format,date,cal,pick("clockFace","Relógio da área de trabalho",[
            ["stack","Duplo"],["wide","Digital"],["analog","Disco"],["flower","Flor"],["slim","Fino"],["daily","Dia"]],"schedule"),
            jump("action:zones","Relógios mundiais","Cidades e fusos horários","public"),jump("action:agenda","Agenda e tarefas","","calendar_month")])],
        widgets:[group("Área de trabalho",[toggle("widgetsVisible","Mostrar widgets","widgets"),
            jump("action:layout","Organizar na tela","Posição e escala de cada widget","open_with"),scale("widgetScale","Escala geral",65,135,"%","fit_screen"),
            scale("widgetAlpha","Opacidade",35,100,"%","opacity")]),
            group("Widgets",[["widgetClock","Relógio","schedule"],["widgetCalendar","Calendário","calendar_month"],
                ["widgetIdentity","Perfil","person"],["widgetPlayer","Música","music_note"],["widgetWeather","Clima","partly_cloudy_day"],
                ["widgetNotes","Notas","notes"],["widgetTasks","Tarefas","task_alt"],["widgetWorld","Fusos","public"],
                ["widgetTimers","Temporizadores","timer"],["widgetStats","Sistema","query_stats"],["widgetImage","Imagem","image"],
                ["widgetConvert","Conversor de imagens","photo_library"],["visualizer","Visualizador de áudio","graphic_eq"]].map(v=>toggle(...v))),
            group("",[jump("editor:looks","Detalhes dos widgets","Molduras, formatos e tamanhos","tune")])],
        wallpaper:[group("Papel de parede",[jump("choose","Abrir imagem…","Escolher um arquivo local","folder_open"),
            jump("action:wallpaper","Explorar coleção","Papéis de parede e pastas","wallpaper"),
            jump("editor:colors","Paleta do Matugen","Extrair, fixar e exportar cores","palette")])],
        access:[group("Visão e movimento",[motion,size,toggle("showHints","Dicas de teclado","keyboard"),toggle("labels","Mostrar nomes no lançador","apps"),format,date]),
            group("Tamanho",[scale("dockSize","Ícones do dock",34,68," px","view_compact"),scale("widgetScale","Escala dos widgets",65,135,"%","widgets")])],
        account:[group("Perfil",[jump("avatar","Escolher foto do perfil","Imagem local para a shell","person"),toggle("lockAvatar","Mostrar na tela de bloqueio","lock"),jump("action:dashboard","Abrir Dashboard","","space_dashboard")])],
        devices:[group("Som e conexões",panelStyle)],
        overview:[group("Recomendações",[jump("colors","Personalização","Temas, cores e tela de fundo","palette"),jump("monitors","Tela","Escala, rotação e taxa de atualização","desktop_windows"),
            jump("shortcuts","Teclado e atalhos","Personalize as combinações de teclas","keyboard"),
            jump("devices","Som e conexões","Controles rápidos de áudio e dispositivos","volume_up"),jump("action:system","Desempenho","CPU, memória, disco e rede","query_stats")])]
    }
    if (!hasJay) {
        for (const blocks of Object.values(sections))
            for (const block of blocks)
                block.items=block.items.filter(item=>item.kind!=="link" || !compositorOnly(item.id))
    }
    return sections
}

function indexOfSettings(skin,sections,groups,t = s => s,hasJay = true,hyprGroups = null) {
    const result=[]
    const seen=new Set()
    function add(page,label,hint,field) {
        if(!label || seen.has(field || page)) return
        seen.add(field || page)
        const info=entry(page,skin)
        const terms = [label,hint,info.label,entries[page]?.[0]].filter(Boolean)
        result.push({page,field:field||"",label:t(label),subtitle:field ? t(info.label) : "",glyph:info.glyph,
            terms:normalized(terms.concat(terms.map(word=>t(word)),field).join(" "))})
    }
    for(const id of Object.keys(entries)) {
        if (!hasJay && compositorOnly(id)) continue
        if (id==="session") add(id,entry(id,skin).label,["Monitores","Janelas","Espaços"].map(t).join(" "))
        else if (id==="shellUpdates") add(id,entry(id,skin).label,"ananta shell update upgrade version rollback github atualizar versão reverter")
        else if (id==="menu") add(id,entry(id,skin).label,"personalizar personalização customização lançador menu radial customize customization personalization launcher")
        else if(id!=="overview" || skin==="fluent") add(id,entry(id,skin).label,id==="looks"?"sistemas temas end4 presets":"")
    }
    for (const [id,blocks] of Object.entries(sections))
        for (const section of blocks)
            for(const field of section.items)
                if (field.kind!=="link") add(id,field.label,field.hint || "",field.id)
    if (hyprGroups) {
        add("hyprland","Hyprland","")
        for (const group of hyprGroups) {
            const page="hypr/"+group.id
            const extraTerms=group.id==="apps"?"apps padrões default apps terminal navegador arquivos editor codigo":
                group.id==="shortcuts"?"novo atalho custom shortcut":""
            add(page,group.title,"Hyprland "+t(group.help)+" "+extraTerms)
            for (const field of group.fields) add(page,field.label,"Hyprland "+t(group.title)+" "+(field.path || ""),field.id)
        }
    }
    for (const group of hasJay ? groups : [])
        for (const field of group.fields) add(group.id,field.label,"Jay "+t(group.title),field.id)
    return result
}
function filter(index,input) {
    const search=normalized(input)
    if(!search) return []
    const tokens=search.split(/\s+/)
    return index.filter(it=>tokens.every(text=>it.terms.includes(text))).sort((a,b)=>
        Number(normalized(b.label).startsWith(search))-Number(normalized(a.label).startsWith(search)))
}
