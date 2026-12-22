// node tests/test_i18n.mjs — no compositor, application data or dependencies.
import test from "node:test"
import assert from "node:assert/strict"
import {readFileSync, readdirSync} from "node:fs"
import {runInNewContext} from "node:vm"

const root = new URL("../",import.meta.url)
const read = path => readFileSync(new URL(path,root),"utf8")
function load(path) {
    const module = {}
    runInNewContext(read(path),module,{filename:path})
    return module
}
const lang = load("Translations.js")
const catalog = runInNewContext("en",lang)
const settings = load("SettingsCatalog.js")
const looks = load("Looks.js")
const tuning = JSON.parse(read("tuning.json"))
const providers = load("SearchProviders.js")
const t = source => lang.translate("en",source)
const diacritics = /[áàâãéêíóôõúçÁÀÂÃÉÊÍÓÔÕÚÇ]/
const skins = ["breeze","fluent","apple","yaru"]
const invariant = new Set(["","Interface","Widgets","Mouse","Mission Control","Launchpad","Ubuntu Desktop",
    "Material","Plasma","Windows 11","Ubuntu","Radial","Kickoff","GNOME","Alt+Tab","Super+C","Tonal",
    "Dashboard","Dock","Digital","Super","Alt","Ctrl","Manual","macOS","English","Português (Brasil)"])
function covered(value,where) {
    if (!value || invariant.has(value) || /^\d+(?:%|°)$/.test(value)) return
    assert.ok(Object.hasOwn(catalog,value), where+": missing "+JSON.stringify(value))
}

test("Portuguese fallback, live language round trip and literal user values",()=>{
    const render = code => lang.translate(lang.normalize(code),"Ajustes")
    assert.deepEqual(["pt-BR","en","pt-BR","xx",undefined].map(render),
        ["Ajustes","Settings","Ajustes","Ajustes","Ajustes"])
    for (const raw of ["__proto__","constructor","toString","Unknown","/home/test/Área de trabalho.png"])
        assert.equal(t(raw),raw)
    assert.equal(lang.translate("en","Atualizado em %1 às %2",["%2 $&","09:12"]),"Updated %2 $& at 09:12")
    assert.equal(lang.translate("pt-BR","%1/%2",["one"]),"one/%2")
    for (const code of ["pt-BR","en"]) {
        const tasks = n=>lang.plural(code,n,"%1 tarefa","%1 tarefas")
        assert.deepEqual([0,1,2].map(tasks),code==="en"?["0 tasks","1 task","2 tasks"]:["0 tarefas","1 tarefa","2 tarefas"])
    }
    assert.equal(lang.option("en","clockFace","Disco"),"Dial")
    assert.equal(lang.option("en","artShape","Disco"),"Circle")
    assert.equal(lang.option("pt-BR","artShape","Disco"),"Disco")
    assert.equal(t("Disco"),"Disk")
    // The two small dates on the flower clock share the short-date order.
    assert.deepEqual(t("dd/MM").split("/"),["MM","dd"])
    assert.deepEqual(lang.translate("pt-BR","dd/MM").split("/"),["dd","MM"])
    for (const [source,target] of Object.entries(catalog)) {
        const slots = s => (s.match(/%[1-9]\d*/g)||[]).sort()
        assert.ok(target.trim(),source)
        assert.deepEqual(slots(source),slots(target),source)
        assert.equal(lang.translate("pt-BR",source),source)
    }
})

test("Skin menus, fields, choices, help and search results retain their IDs",()=>{
    function field(f) {
        for(const s of [f.label,f.help,f.hint]) covered(s,f.id)
        for (const opt of f.choices||[]) covered(opt.label,f.id)
    }
    for(const skin of skins) {
        const nav = settings.nav(skin), translated = settings.nav(skin,t)
        nav.forEach((entry,index)=>{
            covered(entry.label,skin)
            assert.equal(entry.id,translated[index].id)
            assert.equal(t(entry.label),translated[index].label)
        })
        const sections = settings.pages(skin)
        for (const groups of Object.values(sections)) for(const group of groups) {
            covered(group.label,skin)
            group.items.forEach(field)
        }
        const pt = settings.indexOfSettings(skin,sections,[],)
        const en = settings.indexOfSettings(skin,sections,[],t)
        assert.deepEqual(pt.map(x=>[x.page,x.field]),en.map(x=>[x.page,x.field]))
        for(const item of pt) covered(item.label,skin)
        assert.ok(settings.filter(en,"wallpaper").some(x=>x.page==="wallpaper"))
        assert.ok(settings.filter(en,"bar position").some(x=>x.field==="barEdge"))
        assert.ok(settings.filter(pt,"posição da barra").some(x=>x.field==="barEdge"))
    }
})

test("Launcher customization and favorites share a destination and remain searchable",()=>{
    for (const skin of skins) for (const translate of [s=>s,t]) {
        const nav=settings.nav(skin,translate,false)
        assert.equal(nav.filter(item=>item.id==="menu").length,1)
        assert.ok(!nav.some(item=>item.id==="favorites"))
        const pages=settings.pages(skin,false)
        const index=settings.indexOfSettings(skin,pages,[],translate,false)
        for (const query of ["personalizar menu","customização","personalização lançador",
                             "launcher customization","customize menu","radial"]) {
            assert.ok(settings.filter(index,query).some(item=>item.page==="menu" && !item.field),
                      skin+" "+query)
        }
        assert.ok(settings.filter(index,translate("Organizar favoritos")).some(item=>item.page==="favorites"))
        assert.ok(pages.menu.flatMap(group=>group.items).some(item=>item.id==="angle"))
    }
})

test("Bar position is the first setting in all native skins and searchable in both languages",()=>{
    for(const skin of skins) {
        const pages=settings.pages(skin)
        const first=pages.bar[0].items[0]
        assert.equal(first.id,"barEdge")
        assert.deepEqual(Array.from(first.choices,v=>v.value),["top","bottom","left","right"])
        for (const [query,translate] of [["posição da barra",s=>s],["bar position",t]]) {
            const results=settings.filter(settings.indexOfSettings(skin,pages,[],translate),query)
            assert.ok(results.some(v=>v.page==="bar" && v.field==="barEdge"),skin+": "+query)
        }
    }
})

test("Translate bundled presets, never a user title or gallery author",()=>{
    const api = {t, number:(n,p)=>n.toFixed(p)}
    const copy = JSON.stringify(looks.builtin)
    assert.equal(looks.lookName(looks.builtin[0],api),"Lilac")
    for (const look of looks.builtin) {
        assert.equal(lang.isAlias(look.name,t(look.name).toUpperCase()),true)
        assert.equal(lang.isAlias(look.name,look.name.normalize("NFD")),true)
        assert.equal(lang.isAlias(look.name,"My "+t(look.name)),false)
    }
    assert.equal(looks.lookName({id:"look-1234567890",name:"Lilás"},api),"Lilás")
    assert.equal(looks.lookNote({source:{remote:true,author:"Música",bytes:1572864}},api),"Música  ·  1.5 MB")
    for (const item of looks.builtin.concat(looks.systems)) covered(item.note,item.name)
    assert.equal(JSON.stringify(looks.builtin),copy)
})

test("Diagnostics translate only shell copy, including compound backend errors",()=>{
    for (const [source,target] of [
        ["Atalho em uso por Abrir arquivos.","Shortcut in use by Open files."],
        ["Baixando o fundo de Janelas…","Downloading wallpaper for Janelas…"],
        ["Prévia salva em /tmp/Notas","Preview saved to /tmp/Notas"],
        ["Ajustes do Jay não aplicados: valor inválido para 'Altura': o mínimo é 1",
            "Jay settings not applied: Invalid value for “Height”: minimum 1"],
        ["KDE Plasma · barra em grupos no topo","KDE Plasma · grouped bar at the top"],
        ["nenhuma imagem foi convertida. Notas.png: o arquivo está vazio","No images converted. Notas.png: File is empty"],
        ["1 de 2 imagens convertidas. Falhas: Perfil.jpg: formato de imagem não suportado",
         "Converted 1 of 2 images. Errors: Perfil.jpg: Unsupported image format"],
        ["unrecognized diagnostic","unrecognized diagnostic"]
    ]) {
        assert.equal(lang.message("pt-BR",source),source)
        assert.equal(lang.message("en",source),target)
    }
})

test("QML literal coverage and no raw Portuguese captions",()=>{
    for(const file of readdirSync(root).filter(f=>f.endsWith(".qml"))) {
        const src = read(file)
        // Avoid leaking the OS locale into the shell (for example AM/PM).
        assert.doesNotMatch(src,/\bQt\.formatTime\(/,file)
        for(const m of src.matchAll(/\bI18n\.t\(\s*("(?:[^"\\]|\\.)*")/g)) covered(JSON.parse(m[1]),file)
        for(const m of src.matchAll(/\bI18n\.n\([^,]+,\s*("[^"]+"),\s*("[^"]+")/g)) {
            covered(JSON.parse(m[1]),file)
            covered(JSON.parse(m[2]),file)
        }
        for(const m of src.matchAll(/\b(?:text|title|label|caption|hint|placeholderText|Accessible\.(?:name|description)|Controls\.ToolTip\.text)\s*:\s*("(?:[^"\\]|\\.)*")/g)) {
            const value = JSON.parse(m[1])
            // Notification demo data is deliberately localized at display time.
            if(file==="NoticeCenter.qml" && ["Ajustar avisos","Dispensar"].includes(value)) continue
            if(invariant.has(value)) continue
            assert.ok(!Object.hasOwn(catalog,value) && !/[À-ÿ]/.test(value),file+": raw "+value)
        }
    }
})

test("Appearance editor dynamic labels have English translations",()=>{
    const source=read("AppearanceEditor.qml")
    const method=source.match(/function label\(value:var\):string \{[\s\S]*?\n    \}/)?.[0]
    assert.ok(method,"missing AppearanceEditor.label")
    const labelSource=method.replace(/^function label\(value:var\):string/,"function label(value)")
    const catalog=runInNewContext("({linked,faces,edges})",settings)
    const label=runInNewContext("("+labelSource+")",{
        Catalog:catalog,
        I18n:{t:value=>lang.translate("en",value)}
    })
    const expected=[
        ["ananta","Ananta"],["windows81","Windows 8.1"],["islands","Islands"],
        ["floating","Floating"],["flush","Full width"],["clear","Transparent"],
        ["inset","Inset"],["concave","Concave"],["soft","Soft"],["round","Round"],
        ["square","Square"],["dark","Dark"],["tinted","Tonal"],["glass","Glass"],
        ["tonal","Tonal"],["subtle","Subtle"],["varied","Varied"],["sides","Sides"],
        ["center","Center"],["column","Column"],["canvas","Free"],["cards","Cards"],
        ["rail","Rail"],["off","Disabled"],["fixed","Fixed"],["hover","On hover"]
    ]
    assert.deepEqual(expected.map(([value])=>[value,label(value)]),expected)
})

test("only the attached Wayland compositor appears in all themed sidebars", () => {
    const names = {niri:"Niri", mangowc:"MangoWC", labwc:"labwc"}
    for (const skin of ["apple","breeze","fluent","yaru"]) {
        for (const [id, title] of Object.entries(names)) {
            const rows = settings.nav(skin, x=>x, false, null, id)
            const tabs = rows.filter(r=>r.id in names || r.id === "hyprland")
            assert.equal(tabs.length,1)
            assert.equal(tabs[0].label,title)
            assert.equal(rows[rows.findIndex(r=>r.id === "session")+1].id,id)
        }
    }
})

test("shell updates are searchable in both languages and use a bundled symbol",()=>{
    for (const skin of skins) for (const tr of [s=>s,t]) {
        const updates = settings.nav(skin,tr,false).find(row=>row.id==="shellUpdates")
        assert.equal(updates.label,tr("Atualizações"))
        assert.equal(updates.glyph,"sync")
        const entries=settings.indexOfSettings(skin,settings.pages(skin,false),[],tr,false)
        for (const query of ["update","atualizar","rollback","github"])
            assert.ok(settings.filter(entries,query).some(item=>item.page==="shellUpdates"))
    }
})

test("all four sidebars and search expose the read-only session, hiding Jay-only destinations",()=>{
    for(const skin of skins) for (const tr of [s=>s,t]) {
        const nav = settings.nav(skin,tr,false)
        const sections = settings.pages(skin,false)
        const index = settings.indexOfSettings(skin,sections,[],tr,false)
        assert.equal(nav.filter(x=>x.id==="session").length,1)
        assert.ok(nav.some(x=>x.id==="clock"))
        assert.ok(!nav.some(x=>settings.jayOnly(x.id)))
        assert.ok(!index.some(x=>settings.jayOnly(x.page)))
        assert.ok(settings.filter(index,tr("Janelas")).some(x=>x.page==="session"))
        for (const blocks of Object.values(sections)) for (const section of blocks)
            assert.ok(!section.items.some(x=>x.kind==="link" && settings.jayOnly(x.id)))
        assert.ok(settings.nav(skin,tr,true).some(x=>x.id==="shortcuts"))
    }
})

test("Hyprland uses the live schema in the four sidebars and bilingual search, with no Jay destinations",()=>{
    const groups=JSON.parse(read("adapters/hyprland/settings.json")).groups
    const seen=new Set()
    for (const group of groups) {
        covered(group.title, group.id)
        covered(group.help, group.id)
        for (const f of group.fields) {
            assert.ok(!seen.has(f.id),f.id)
            seen.add(f.id)
            covered(f.label,f.id)
            covered(f.help,f.id)
            for (const c of f.choices||[]) covered(c.label,f.id)
        }
    }
    for (const skin of skins) {
        for (const tr of [s=>s,t]) {
            const nav=settings.nav(skin,tr,false,groups)
            const result=settings.indexOfSettings(skin,settings.pages(skin,false),[],tr,false,groups)
            assert.equal(nav.filter(i=>i.id==="hyprland").length,1)
            assert.deepEqual(Array.from(nav.filter(i=>i.child),v=>v.id),groups.map(g=>"hypr/"+g.id))
            assert.ok(!nav.some(i=>settings.jayOnly(i.id)))
            assert.ok(!result.some(i=>settings.jayOnly(i.page)||i.terms.includes("jay")))
            for (const [term,name] of [[tr("Layout do teclado"),"keyboard_layout"],
                ["hyprland general:gaps_in","general_gaps_in"],["hyprland "+tr("Efeitos"),"animations_enabled"]]) {
                assert.ok(settings.filter(result,term).some(i=>i.page.startsWith("hypr/") && i.field===name),term)
            }
            assert.ok(!settings.nav(skin,tr,false).some(i=>i.id==="hyprland"))
            assert.ok(!settings.nav(skin,tr,true).some(i=>i.id==="hyprland"))
        }
    }
})

test("Fine-tuning catalog has complete English copy",()=>{
    assert.ok(Array.isArray(tuning) && tuning.length > 0)
    for (const group of tuning) {
        assert.equal(typeof group.en,"string",String(group.id))
        assert.ok(group.en.trim(),"group en: "+group.id)
        assert.equal(diacritics.test(group.en),false,"group en diacritics: "+group.id)
        assert.ok(Array.isArray(group.fields),"group fields: "+group.id)
        for (const field of group.fields) {
            const where = group.id+"/"+field.id
            assert.equal(typeof field.en,"string",where)
            assert.ok(field.en.trim(),"field en: "+where)
            assert.equal(diacritics.test(field.en),false,"field en diacritics: "+where)
            if (Object.hasOwn(field,"tip")) {
                assert.equal(typeof field.hint,"string","tip needs hint: "+where)
                assert.ok(field.hint.trim(),"empty hint: "+where)
            }
            if (Object.hasOwn(field,"hint")) {
                assert.ok(field.hint.trim(),"empty hint: "+where)
                assert.equal(diacritics.test(field.hint),false,"hint diacritics: "+where)
            }
            for (const choice of field.choices||[]) {
                assert.ok(Array.isArray(choice) && choice.length===3,"choice shape: "+where)
                assert.ok(typeof choice[0]==="string" && choice[0].length>0,"choice key: "+where)
                assert.ok(typeof choice[1]==="string" && choice[1].trim(),"choice pt: "+where)
                assert.ok(typeof choice[2]==="string" && choice[2].trim(),"choice en: "+where)
                assert.equal(diacritics.test(choice[2]),false,"choice en diacritics: "+where)
            }
        }
    }
})

test("New Jay, shell profile and weather messages translate to English",()=>{
    const direct = [
        ["O formato das regras de janelas não é compatível.","The window rules format isn’t compatible."],
        ["Uma regra de janela personalizada já usa esse nome.","A custom window rule already uses that name."],
        ["Este teclado usa um mapa personalizado do Jay. Ele foi preservado.","This keyboard uses a custom Jay keymap. It was preserved."],
        ["Não foi possível ler o layout atual.","Couldn’t read the current layout."],
        ["Preferência desconhecida.","Unknown preference."],
        ["Modo OLED inválido: mantive o atual.","Invalid OLED mode. Kept the current one."],
        ["não consegui converter o ícone SVG para PNG","Couldn’t convert the SVG icon to PNG"],
        ["Preto OLED","OLED black"],
        ["Shell","Shell"],
        ["Não foi possível executar o curl. Instale-o ou defina ANANTA_CURL.","Couldn’t run curl. Install it or set ANANTA_CURL."]
    ]
    for (const [source,target] of direct) {
        assert.equal(lang.translate("en",source),target)
        assert.equal(lang.translate("pt-BR",source),source)
    }
    for (const source of [
        "Ícone do lançador não incluído: não consegui converter o ícone SVG para PNG",
        "Ícone do lançador não incluído: não consegui converter o ícone SVG para PNG."
    ]) {
        assert.equal(lang.message("en",source),
            "Launcher icon not included: Couldn’t convert the SVG icon to PNG.")
        assert.equal(lang.message("pt-BR",source),source)
    }
    assert.equal(lang.message("en","Modo OLED inválido: mantive o atual."),
        "Invalid OLED mode. Kept the current one.")
    assert.equal(lang.message("en","Não foi possível executar o curl. Instale-o ou defina ANANTA_CURL."),
        "Couldn’t run curl. Install it or set ANANTA_CURL.")
})

test("Corrected and new interface labels have English copy",()=>{
    for (const [source,target] of [
        ["Imagens / Capturas de tela","Pictures / Screenshots"],
        ["Frutas","Fruit salad"],
        ["Tempo esgotado","Timed out"],
        ["Escolher imagem do botão","Choose button image"],
        ["Adicionar ação","Add action"],
        ["Só no Hyprland","Hyprland only"],
        ["Ativo na sessão da área de trabalho","Active in the desktop session"]
    ]) {
        assert.equal(lang.translate("en",source),target)
        assert.equal(lang.translate("pt-BR",source),source)
    }
})

test("Translation catalog has unique keys and clean English copy",()=>{
    const sources = Array.from(read("Translations.js").matchAll(/^\s{4}"((?:[^"\\]|\\.)*)"\s*:/gm),
        match => JSON.parse('"'+match[1]+'"'))
    assert.equal(sources.length,Object.keys(catalog).length)
    assert.equal(new Set(sources).size,sources.length)
    for (const [source,target] of Object.entries(catalog)) {
        assert.ok(target.trim(),source)
        assert.equal(diacritics.test(target),false,source+": "+target)
        assert.equal(target.includes("Capturas de tela"),false,source)
    }
})

test("Search provider time conversions use English symbols only in English",()=>{
    const converted = (query,english) => {
        const rows = Array.from(providers.search(query,{english}))
            .filter(item => item.id.startsWith("conv:"))
        assert.equal(rows.length,1,query)
        return rows[0].text
    }
    for (const [query,pt,en] of [
        ["7 days to wk","1 sem","1 wk"],
        ["30 days to mo","1 mês","1 mo"],
        ["365 days to yr","1 ano","1 yr"],
        ["7 dias para sem","1 sem","1 wk"],
        ["30 dias em mês","1 mês","1 mo"],
        ["365 dias em ano","1 ano","1 yr"]
    ]) {
        assert.equal(converted(query,false),pt,"pt: "+query)
        assert.equal(converted(query,true),en,"en: "+query)
    }
})

test("Editor name follows the settings theme in both languages", () => {
    for (const [skin, name] of Object.entries({material:"Material", breeze:"KDE", fluent:"Windows", apple:"macOS", yaru:"Ubuntu"})) {
        const label = settings.entry("workbench",skin).label
        assert.equal(label, (["material","breeze"].includes(skin) ? "Editor " : "Editor do ") + name)
        assert.equal(t(label), name+" editor")
    }
})

function skipQuoted(text, start) {
    const quote = text[start]
    for (let i = start + 1; i < text.length; i++) {
        if (text[i] === "\\") { i++; continue }
        if (text[i] === quote) return i
    }
    throw new Error("unterminated string")
}
function matchingBrace(text, open) {
    let depth = 0
    for (let i = open; i < text.length; i++) {
        const c = text[i]
        if (c === '"' || c === "'" || c === "`") { i = skipQuoted(text, i); continue }
        if (c === "/" && text[i + 1] === "/") {
            const end = text.indexOf("\n", i)
            if (end < 0) throw new Error("unterminated line comment")
            i = end
            continue
        }
        if (c === "/" && text[i + 1] === "*") {
            const end = text.indexOf("*/", i + 2)
            if (end < 0) throw new Error("unterminated block comment")
            i = end + 1
            continue
        }
        if (c === "{") depth++
        else if (c === "}") {
            depth--
            if (depth === 0) return i
        }
    }
    throw new Error("unbalanced braces")
}
function qmlFunction(source, name) {
    const start = source.search(new RegExp(`function\\s+${name}\\s*\\(`))
    assert.notEqual(start, -1, `missing function ${name}`)
    const open = source.indexOf("{", start)
    const text = source.slice(start, matchingBrace(source, open) + 1)
    return text.replace(new RegExp(`^function\\s+${name}\\s*\\(([^)]*)\\)\\s*(?::\\s*[\\w$]+)?\\s*\\{`),
        (_, params) => {
            const args = params.split(",").map(part => part.trim().split(":")[0].trim())
                .filter(Boolean).join(", ")
            return `function ${name}(${args}) {`
        })
}

test("Guided recovery protocol validates strict responses and keeps read-only commands separate", () => {
    const source = read("RecoveryService.qml")
    assert.doesNotMatch(qmlFunction(source, "read"), /--aplicar/)
    assert.match(qmlFunction(source, "apply"), /--aplicar/)
    assert.match(qmlFunction(source, "read"), /"recuperar"/)
    assert.match(qmlFunction(source, "read"), /"--json"/)
    const ctx = {}
    for (const name of ["parseBounded", "validReport", "validApplyResult", "validApplyForStep", "effectiveError"]) {
        runInNewContext(qmlFunction(source, name), ctx)
    }
    const state = {
        pending: false, journalValid: true, installed: true, previous: "",
        currentVersionOk: true, pin: "", pinMatch: true, compositorMode: "systemd",
        configRepairable: false, hyprlandRepairable: false, profileUndoAvailable: false,
        profileUndoReason: "", compositors: [], portableRepairable: []
    }
    const steps = {
        finish: {available: false, reason: "Sem atualização interrompida."},
        rollback: {available: false, reason: "A versão atual está íntegra."},
        repair: {available: false, reason: "Nada para reparar."},
        profile: {available: false, reason: "Sem backup de perfil."}
    }
    const report = {ok: true, state, steps, safeMode: "healthy", summary: "Tudo certo.", error: ""}
    assert.equal(ctx.validReport(report), true)
    const broken = mutate => {
        const copy = JSON.parse(JSON.stringify(report))
        mutate(copy)
        return ctx.validReport(copy)
    }
    assert.equal(broken(r => { delete r.ok }), false)
    assert.equal(broken(r => { r.ok = "true" }), false)
    assert.equal(broken(r => { r.state.pending = 1 }), false)
    assert.equal(broken(r => { r.state.compositors = "niri" }), false)
    assert.equal(broken(r => { r.state.previous = "a".repeat(4096) }), false)
    assert.equal(broken(r => { r.steps.finish.available = "yes" }), false)
    assert.equal(broken(r => { r.steps.finish.reason = "x".repeat(4096) }), false)
    assert.equal(broken(r => { delete r.steps.finish }), false)
    assert.equal(broken(r => { r.steps.unknown = {available: true, reason: "x"} }), false)
    assert.equal(broken(r => { r.safeMode = "unknown" }), false)
    assert.equal(broken(r => { r.summary = "x".repeat(4096) }), false)
    assert.equal(broken(r => { r.error = 42 }), false)
    assert.equal(ctx.parseBounded("", 65536), null)
    assert.equal(ctx.parseBounded('{"ok":true}', 8), null)
    assert.equal(ctx.parseBounded("{broken", 65536), null)
    assert.equal(ctx.parseBounded('{"ok":true}', 64).ok, true)
    const applied = {
        ok: true, report, after: report,
        applied: [{action: "rollback", result: "rolled back"}],
        skipped: [], errors: []
    }
    assert.equal(ctx.validApplyResult(applied), true)
    assert.equal(ctx.validApplyForStep(applied, "rollback"), true)
    assert.equal(ctx.validApplyForStep(applied, "repair"), false)
    assert.equal(ctx.validApplyResult({...applied, applied: [{action: "bogus", result: 1}]}), false)
    assert.equal(ctx.validApplyResult({...applied, applied: [{action: "rollback", result: "x".repeat(20000)}]}), false)
    assert.equal(ctx.validApplyResult({...applied, applied: [{action: "rollback", result: null}]}), false)
    assert.equal(ctx.validApplyResult({...applied, applied: [{action: "rollback", result: true}]}), false)
    assert.equal(ctx.validApplyResult({...applied, applied: [{action: "rollback", result: 42}]}), false)
    assert.equal(ctx.validApplyResult({...applied, applied: [{action: "rollback", result: {value: 1}}]}), true)
    assert.equal(ctx.validApplyResult({...applied, applied: [{action: "rollback", result: ["x"]}]}), true)
    const warnings = Array.from({length: 48}, (_, index) =>
        `${index}: aviso de restauração do perfil — ${"detalhe ".repeat(20)}`)
    assert.ok(JSON.stringify(warnings).length > 8192)
    assert.ok(JSON.stringify(warnings).length < 16384)
    const profileApplied = {...applied,
        applied: [{action: "profile", result: {ok: true, warnings}}]}
    assert.equal(ctx.validApplyResult(profileApplied), true)
    assert.equal(ctx.validApplyForStep(profileApplied, "profile"), true)
    assert.equal(ctx.validApplyResult({...profileApplied,
        applied: [{action: "profile", result: {ok: true, warnings: ["x".repeat(17000)]}}]}), false)
    assert.equal(ctx.validApplyResult({...applied,
        applied: [{action: "rollback", result: "a"}, {action: "repair", result: "b"}]}), false)
    assert.equal(ctx.validApplyResult({...applied, skipped: [{action: "profile", reason: "x".repeat(4096)}]}), false)
    assert.equal(ctx.validApplyResult({...applied, skipped: [{action: "profile", reason: ""}]}), false)
    assert.equal(ctx.validApplyResult({...applied, errors: ["x".repeat(4096)]}), false)
    assert.equal(ctx.validApplyResult({...applied, errors: [{action: "bogus", error: "x"}]}), false)
    assert.equal(ctx.validApplyResult({...applied, errors: [{action: "rollback", error: ""}]}), false)
    assert.equal(ctx.validApplyResult({...applied, errors: [null]}), false)
    assert.equal(ctx.validApplyResult({...applied, report: null}), false)
    assert.equal(ctx.validApplyResult({...applied, after: {}}), false)
    const withoutAfter = {...applied}
    delete withoutAfter.after
    assert.equal(ctx.validApplyResult(withoutAfter), false)
    assert.equal(ctx.validApplyForStep({...withoutAfter}, "rollback"), false)
    // Failure replies carry no after/applied; the minimal error envelope is
    // not a complete apply report and must be rejected by the strict validator.
    const failed = {ok: false, report, applied: [], skipped: [], errors: ["unavailable"]}
    assert.equal(ctx.validApplyResult(failed), true)
    assert.equal(ctx.validApplyForStep(failed, "rollback"), true)
    assert.equal(ctx.validApplyResult({ok: false, reason: "managed"}), false)
    assert.equal(ctx.validApplyResult({...applied, warnings: []}), true)
    for (const reason of ["python", "unavailable", "managed", "nested", "invalid", "failed"])
        assert.equal(ctx.effectiveError({ok: false, reason}), reason)
    assert.equal(ctx.effectiveError({ok: false, reason: "unknown"}), "failed")
    assert.equal(ctx.effectiveError({ok: false,
        summary: "Bloco gerenciado aninhado ou incompleto.",
        errors: ["Bloco gerenciado sem marcador final."]}), "failed")
    assert.equal(ctx.effectiveError({ok: false,
        error: "A cópia informada não é gerenciada pela Ananta."}), "failed")
    assert.equal(ctx.effectiveError({ok: false, reason: "managed",
        summary: "Bloco gerenciado aninhado ou incompleto."}), "managed")
    assert.equal(ctx.effectiveError({ok: false, reason: "nested",
        summary: "Bloco gerenciado aninhado ou incompleto."}), "nested")
    const diagnostic = JSON.parse(JSON.stringify(report))
    diagnostic.ok = false
    diagnostic.safeMode = "diagnostic"
    diagnostic.summary = "O diagnóstico da instalação está incompleto."
    diagnostic.error = "Bloco gerenciado aninhado ou incompleto."
    for (const key of Object.keys(diagnostic.steps))
        diagnostic.steps[key] = {available: false, reason: "Diagnóstico incompleto."}
    assert.equal(ctx.validReport(diagnostic), true)
    assert.equal(ctx.effectiveError(diagnostic), "failed")
    assert.equal(ctx.validReport({...diagnostic, safeMode: "unknown"}), false)
})

test("Guided recovery only blocks environment state from explicit reasons and lets reads clear stale errors", () => {
    const source = read("RecoveryService.qml")
    const launches = []
    const ctx = {available: true, error: "", busy: false,
        launch(action, args) { launches.push([action, args]) }}
    runInNewContext(qmlFunction(source, "blocked") + "\n" + qmlFunction(source, "read"), ctx)
    ctx.error = "nested"
    assert.equal(ctx.blocked(), false)
    assert.equal(ctx.read(), true)
    ctx.error = "unavailable"
    assert.equal(ctx.blocked(), false)
    assert.equal(ctx.read(), true)
    ctx.error = "managed"
    assert.equal(ctx.blocked(), true)
    assert.equal(ctx.read(), false)
    ctx.available = false
    ctx.error = "unavailable"
    assert.equal(ctx.blocked(), true)
    assert.equal(ctx.read(), false)
    assert.equal(launches.length, 2)
    assert.match(qmlFunction(source, "launch"), /error = ""[\s\S]*failed = ""[\s\S]*completed = ""/)
})

test("Guided recovery apply sends one explicit step and uses the returned after report", () => {
    const source = read("RecoveryService.qml")
    const steps = {
        finish: {available: false, reason: "sem atualização"},
        rollback: {available: true, reason: "versão anterior"},
        repair: {available: true, reason: "reparo"},
        profile: {available: true, reason: "perfil"}
    }
    const report = {ok: true, steps, safeMode: "rollback", summary: "resumo", error: ""}
    const launches = []
    const ctx = {
        busy: false,
        report,
        blocked: () => false,
        launch(action, args) { launches.push([action, args]) }
    }
    runInNewContext(qmlFunction(source, "apply"), ctx)
    assert.equal(ctx.apply("rollback"), true)
    assert.equal(ctx.apply("profile"), true)
    assert.equal(ctx.apply("repair"), true)
    assert.deepEqual(JSON.parse(JSON.stringify(launches)), [
        ["rollback", ["recuperar", "--json", "--aplicar", "rollback"]],
        ["profile", ["recuperar", "--json", "--aplicar", "profile"]],
        ["repair", ["recuperar", "--json", "--aplicar", "repair"]]
    ])
    assert.equal(ctx.apply("finish"), false)
    assert.equal(ctx.apply("bogus"), false)
    ctx.busy = true
    assert.equal(ctx.apply("repair"), false)
    assert.equal(launches.length, 3)
    assert.match(source, /validApplyForStep\(/)
    assert.match(source, /service\.report = data\.after/)
    assert.doesNotMatch(source, /data\.after !== undefined \? data\.after : data\.report/)
    assert.doesNotMatch(source, /error = "explicit"/)
})

test("Recovery UI blocks update actions during recovery and makes profile actionable", () => {
    const page = read("ShellUpdatePage.qml")
    const actionBlock = page.slice(page.indexOf("component Action:"), page.indexOf("component ChannelOption:"))
    const channelBlock = page.slice(page.indexOf("component ChannelOption:"), page.indexOf("Column {"))
    assert.match(actionBlock, /enabled:[\s\S]*?!page\.recoveryBusy/)
    assert.match(actionBlock, /enabled:[\s\S]*?!page\.recoveryConfirming/)
    assert.match(channelBlock, /enabled:[\s\S]*?!page\.recoveryBusy/)
    assert.match(channelBlock, /enabled:[\s\S]*?!page\.recoveryConfirming/)
    assert.doesNotMatch(page, /key !== "profile"/)
    assert.doesNotMatch(page, /objectName:\s*"recovery-step-profile"/)
    const ctx = {
        available: true, busy: false, confirming: false, recoveryConfirming: false, recoveryBusy: true,
        pending: "", pendingChannel: "", contentY: 0, channel: "stable", info: {key: "a".repeat(64)},
        service: {channels: ["stable", "beta", "nightly"], started: [], start(action) { this.started.push(action) }},
        cancel: {focused: 0, forceActiveFocus() { this.focused++ }}
    }
    runInNewContext(qmlFunction(page, "ask") + "\n" + qmlFunction(page, "askChannel") +
        "\n" + qmlFunction(page, "readLocal"), ctx)
    ctx.ask("apply")
    ctx.askChannel("beta")
    ctx.readLocal()
    assert.equal(ctx.pending, "")
    assert.equal(ctx.pendingChannel, "")
    assert.deepEqual(ctx.service.started, [])
    ctx.recoveryBusy = false
    ctx.ask("apply")
    assert.equal(ctx.pending, "apply")
    ctx.pending = ""
    ctx.askChannel("beta")
    assert.equal(ctx.pendingChannel, "beta")
    ctx.pending = ""
    ctx.pendingChannel = ""
    ctx.readLocal()
    assert.deepEqual(ctx.service.started, ["info"])
    const ready = {
        recoveryAvailable: true, recoveryBusy: false, recoveryBlocked: false, busy: false,
        confirming: false, recoveryError: "",
        recoveryReport: {ok: true, steps: {
            finish: {available: true}, rollback: {available: true},
            repair: {available: true}, profile: {available: true}
        }}
    }
    runInNewContext(qmlFunction(page, "recoveryStepReady"), ready)
    for (const key of ["finish", "rollback", "repair", "profile"])
        assert.equal(ready.recoveryStepReady(key), true, key)
    assert.equal(ready.recoveryStepReady("unknown"), false)
    ready.recoveryBusy = true
    assert.equal(ready.recoveryStepReady("profile"), false)
    ready.recoveryBusy = false
    ready.busy = true
    assert.equal(ready.recoveryStepReady("profile"), false)
})

test("Recovery UI guards automatic reads, restores focus, and hides diagnostic steps", () => {
    const page = read("ShellUpdatePage.qml")
    const readCtx = {
        recoveryAvailable: true, recoveryBusy: false, busy: true,
        confirming: false, recoveryConfirming: false,
        recoveryService: {calls: 0, read() { this.calls++ }}
    }
    runInNewContext(qmlFunction(page, "readRecovery"), readCtx)
    readCtx.readRecovery()
    assert.equal(readCtx.recoveryService.calls, 0)
    readCtx.busy = false
    readCtx.recoveryBusy = true
    readCtx.readRecovery()
    assert.equal(readCtx.recoveryService.calls, 0)
    readCtx.recoveryBusy = false
    readCtx.confirming = true
    readCtx.readRecovery()
    assert.equal(readCtx.recoveryService.calls, 0)
    readCtx.confirming = false
    readCtx.readRecovery()
    assert.equal(readCtx.recoveryService.calls, 1)
    assert.match(page, /Connections \{[\s\S]*?target:\s*page\.service[\s\S]*?onBusyChanged[\s\S]*?page\.readRecovery/)
    assert.match(page, /function confirmRecovery\(\): void \{[\s\S]*?recoveryCard\.forceActiveFocus/)
    assert.match(page, /onRecoveryBusyChanged:[\s\S]*?recoveryCheck\.forceActiveFocus/)
    assert.match(page, /activeFocusOnTab:\s*true/)
    assert.match(page, /recoveryBlocked:\s*!recoveryAvailable \|\| recoveryError === "managed"/)
    const stepsCtx = {}
    runInNewContext(qmlFunction(page, "availableRecoverySteps"), stepsCtx)
    const steps = {
        finish: {available: true, reason: "fim"},
        rollback: {available: true, reason: "volta"},
        repair: {available: false, reason: "sem reparo"},
        profile: {available: true, reason: "perfil"}
    }
    assert.deepEqual(Array.from(stepsCtx.availableRecoverySteps({ok: true, steps}), item => item.key),
        ["finish", "rollback", "profile"])
    assert.deepEqual(Array.from(stepsCtx.availableRecoverySteps({ok: false, steps})), [])
})

test("Recovery UI resolves the step list property instead of shadowing it with a Repeater id", () => {
    const page = read("ShellUpdatePage.qml")
    const properties = new Set(Array.from(
        page.matchAll(/\bproperty\s+(?:[\w.]+(?:\s*<[^>]*>)?\s+)?(\w+)\s*:/g), match => match[1]))
    const ids = new Set(Array.from(page.matchAll(/\bid:\s*(\w+)/g), match => match[1]))
    assert.deepEqual(Array.from(properties).filter(name => ids.has(name)), [])
    const ctx = {
        recoveryAvailable: true, recoveryBusy: false, recoveryConfirming: false,
        recoveryError: "", recoverySuccess: false, recoveryEmpty: false,
        I18n: {t: source => source},
        recoveryReport: {ok: true, safeMode: "rollback", steps: {
            rollback: {available: true, reason: "versão anterior"}
        }}
    }
    ctx.page = ctx
    runInNewContext(qmlFunction(page, "availableRecoverySteps") +
        "\n" + qmlFunction(page, "recoveryStatus") +
        "\n" + qmlFunction(page, "recoveryDetailText"), ctx)
    ctx.recoverySteps = ctx.availableRecoverySteps(ctx.recoveryReport)
    assert.equal(ctx.recoverySteps.length, 1)
    assert.equal(ctx.recoveryStatus(), "Recuperação disponível")
    assert.match(ctx.recoveryDetailText(), /Escolha um passo disponível/)
})

test("Recovery UI reads after startup info and does not duplicate automatic recovery reads", () => {
    const page = read("ShellUpdatePage.qml")
    const handlers = ["readLocal", "readRecovery", "onBusyChanged"]
        .map(name => qmlFunction(page, name)).join("\n")
    const queue = []
    function setup() {
        const state = {
            available: true, recoveryAvailable: true, confirming: false, recoveryConfirming: false,
            recoveryRead: false, busy: false, recoveryBusy: false,
            service: {
                available: true, busy: false, completed: "", failed: "", started: [],
                start(action) {
                    if (!this.available || this.busy) return
                    this.started.push(action)
                    this.busy = true
                    this.completed = ""
                    this.failed = ""
                    state.busy = true
                }
            },
            recoveryService: {
                busy: false, calls: 0,
                read() { this.calls++; return true }
            }
        }
        state.page = state
        state.Qt = {callLater(fn) { queue.push(fn) }}
        runInNewContext(handlers, state)
        state.flush = () => { while (queue.length) queue.shift()() }
        return state
    }
    // Startup: Component.onCompleted queues readLocal then readRecovery. info sets
    // busy synchronously, so recovery waits for info to complete.
    let state = setup()
    state.Qt.callLater(state.readLocal)
    state.Qt.callLater(state.readRecovery)
    state.flush()
    assert.deepEqual(state.service.started, ["info"])
    assert.equal(state.service.busy, true)
    assert.equal(state.recoveryService.calls, 0)
    state.service.busy = false
    state.busy = false
    state.service.completed = "info"
    state.onBusyChanged()
    state.flush()
    assert.equal(state.recoveryService.calls, 1)
    // Failed info also triggers the automatic recovery read.
    state = setup()
    state.readLocal()
    state.service.busy = false
    state.busy = false
    state.service.failed = "info"
    state.onBusyChanged()
    state.flush()
    assert.equal(state.recoveryService.calls, 1)
    // If a recovery read already ran while idle, later info completion does not repeat it.
    state = setup()
    state.readRecovery()
    assert.equal(state.recoveryRead, true)
    assert.equal(state.recoveryService.calls, 1)
    state.readLocal()
    state.service.busy = false
    state.busy = false
    state.service.completed = "info"
    state.onBusyChanged()
    state.flush()
    assert.equal(state.recoveryService.calls, 1)
    // Unavailable recovery never schedules or calls a read.
    state = setup()
    state.recoveryAvailable = false
    state.readLocal()
    state.service.busy = false
    state.busy = false
    state.service.completed = "info"
    state.onBusyChanged()
    state.flush()
    state.readRecovery()
    assert.equal(state.recoveryService.calls, 0)
    // State-changing update actions still refresh recovery after the first read.
    state = setup()
    state.readRecovery()
    for (const action of ["check", "apply", "rollback", "pin", "channel"]) {
        state.service.completed = action
        state.service.failed = ""
        state.service.busy = false
        state.busy = false
        state.onBusyChanged()
        state.flush()
    }
    assert.equal(state.recoveryService.calls, 6)
})

test("Recovery UI reports incomplete diagnostics without misleading summaries", () => {
    const page = read("ShellUpdatePage.qml")
    const service = read("RecoveryService.qml")
    assert.match(service, /"diagnostic"/)
    const ctx = {
        recoveryAvailable: true, recoveryBusy: false, recoveryConfirming: false,
        recoveryError: "failed", I18n: {t: source => source},
        recoveryReport: {
            ok: false, safeMode: "diagnostic", summary: "A instalação está íntegra.",
            error: "Bloco gerenciado aninhado ou incompleto.\n<script>x</script>"
        }
    }
    for (const name of ["safeModeText", "recoveryStatus", "recoveryErrorText",
        "recoverySummary", "recoveryDiagnosticText"])
        runInNewContext(qmlFunction(page, name), ctx)
    assert.equal(ctx.safeModeText(), "Modo seguro: diagnóstico incompleto")
    assert.equal(ctx.recoveryStatus(), "Diagnóstico incompleto")
    assert.match(ctx.recoveryErrorText(), /diagnóstico da instalação está incompleto/)
    assert.equal(ctx.recoverySummary(), "")
    assert.equal(ctx.recoveryDiagnosticText(),
        "Bloco gerenciado aninhado ou incompleto. <script>x</script>")
    assert.match(page, /objectName:\s*"recovery-diagnostic"/)
    ctx.recoveryError = "managed"
    assert.equal(ctx.recoveryStatus(), "Recuperação gerenciada pelo sistema")
    ctx.recoveryError = "unavailable"
    assert.equal(ctx.recoveryStatus(), "Recuperação indisponível")
    ctx.recoveryError = "failed"
    ctx.recoveryReport = {ok: true, safeMode: "healthy", summary: "Tudo certo.", error: ""}
    assert.equal(ctx.recoveryDiagnosticText(), "")
})

test("Update service uses notesTruncated flag and validates optional boolean", () => {
    const source = read("ShellUpdateService.qml")
    assert.match(source, /readonly property bool notesLimited:\s*info\?\.notesTruncated === true/)
    assert.doesNotMatch(source, /notesLimited:[^\n]*utf8Length/)
    assert.match(source, /\{revision:"", notes:"", notesTruncated:false\}/)
    const ctx = {channels: ["stable", "beta", "nightly"], operation: "check"}
    for (const name of ["channelValid", "utf8Length", "notesValid", "valid"]) {
        runInNewContext(qmlFunction(source, name), ctx)
    }
    const digest = "a".repeat(64)
    const offer = {
        ok: true, key: digest, running: digest, installed: digest, previous: "",
        pin: digest, version: "0.1.0", runningVersion: "0.1.0", channel: "beta",
        revision: "c".repeat(40), remoteVersion: "0.2.0", different: true,
        notes: "notas", notesTruncated: false
    }
    assert.equal(ctx.valid(offer), true)
    assert.equal(ctx.valid({...offer, notesTruncated: true}), true)
    const noFlag = {...offer}
    delete noFlag.notesTruncated
    assert.equal(ctx.valid(noFlag), true)
    assert.equal(ctx.valid({...offer, notesTruncated: "true"}), false)
    assert.equal(ctx.valid({...offer, notesTruncated: 1}), false)
    assert.equal(ctx.valid({...offer, notes: "é".repeat(4096)}), true)
    assert.equal(ctx.valid({...offer, notes: "a".repeat(8193)}), false)
    const applied = {...offer}
    delete applied.revision
    delete applied.remoteVersion
    delete applied.different
    ctx.operation = "apply"
    assert.equal(ctx.valid(applied), true)
    assert.equal(ctx.valid({...applied, notesTruncated: true}), true)
    assert.equal(ctx.valid({...applied, notesTruncated: "yes"}), false)
    const info = {...applied}
    delete info.notes
    delete info.notesTruncated
    ctx.operation = "info"
    assert.equal(ctx.valid(info), true)
    assert.equal(ctx.valid({...info, notesTruncated: "no"}), false)
})

test("Guided recovery copy and backend reasons translate to English", () => {
    const direct = [
        ["Recuperação guiada", "Guided recovery"],
        ["Modo seguro", "Safe mode"],
        ["Finalizar atualização interrompida", "Finish interrupted update"],
        ["Voltar à versão anterior", "Restore previous version"],
        ["Reparar configuração da sessão", "Repair session configuration"],
        ["Restaurar último perfil", "Restore last profile"],
        ["Nada para recuperar", "Nothing to recover"],
        ["O modo seguro só usa reparos reversíveis e nunca apaga notas, tarefas, cidade, fusos, histórico ou pastas locais.",
            "Safe mode only uses reversible repairs and never deletes notes, tasks, city, time zones, history or local folders."],
        ["Há uma restauração de perfil disponível; ela exige uma chamada explícita.",
            "A profile restore is available; it requires an explicit call."],
        ["A instalação está íntegra e não precisa de recuperação.",
            "The installation is intact and doesn’t need recovery."],
        ["O registro de atualização está inválido; nenhuma ação automática está disponível.",
            "The update record is invalid; no automatic action is available."],
        ["Modo seguro: diagnóstico incompleto", "Safe mode: incomplete diagnosis"],
        ["Diagnóstico incompleto", "Incomplete diagnosis"],
        ["O diagnóstico da instalação está incompleto. Nada foi alterado; confira os detalhes e tente verificar novamente.",
            "The installation diagnosis is incomplete. Nothing was changed; review the details and check again."]
    ]
    for (const [source, target] of direct) {
        assert.equal(lang.translate("en", source), target)
        assert.equal(lang.translate("pt-BR", source), source)
    }
})
