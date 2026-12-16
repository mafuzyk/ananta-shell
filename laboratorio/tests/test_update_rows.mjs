// node tests/test_update_rows.mjs — pure rules, no compositor, helper, network,
// files or personal data. Mirrors the synthetic shapes documented by updates.py.
import test from "node:test"
import assert from "node:assert/strict"
import vm from "node:vm"
import {readFileSync} from "node:fs"

const rules = {}
vm.runInNewContext(readFileSync(new URL("../UpdateRows.js", import.meta.url), "utf8"), rules)

test("A failed-only check is not a clean result or an unsupported package manager", () => {
    for (const sources of [
        [source("apt", "local", false, "timeout")],
        [source("pacman", "local", false, "unavailable"), source("dnf", "local", false, "protocol")]
    ]) {
        const view = rules.present(service({
            online: false, result: {ok:true, partial:true, sources, items:[], total:0}
        }), {})
        assert.equal(view.state, "failed")
        assert.equal(view.failed.length, sources.length)
        assert.equal(view.partial, true)
    }
})

test("All visible update strings and source reasons have an English route", () => {
    const catalog = vm.runInNewContext(readFileSync(new URL("../Translations.js", import.meta.url), "utf8") + "\nen")
    const qml = readFileSync(new URL("../UpdatesPanel.qml", import.meta.url), "utf8")
    const keys = new Set(Array.from(qml.matchAll(/I18n\.t\("([^"]+)"/g), match => match[1]))
    for (const match of qml.matchAll(/I18n\.n\([^,]+,\s*"([^"]+)",\s*"([^"]+)"/g)) {
        keys.add(match[1]); keys.add(match[2])
    }
    for (const scope of ["source", "top"]) {
        for (const reason of ["missing", "unavailable", "offline", "protocol", "timeout", "error", "unverified", "usage", "blocked"]) {
            keys.add(rules.reasonKey(reason, scope))
        }
    }
    assert.ok(keys.size >= 30)
    for (const key of keys) {
        assert.ok(Object.hasOwn(catalog, key), key)
        assert.notEqual(catalog[key], key)
        assert.deepEqual(catalog[key].match(/%[0-9]+/g)?.sort(), key.match(/%[0-9]+/g)?.sort())
    }
})

test("Local checks only accept a complete, consistent response from the cache readers", () => {
    const result = { ok:true, sources:[source("apt","local",true,"",1)],
                    items:[item("lumen","3","4","apt")], total:1 }
    assert.equal(rules.localReply(result,0),true)
    assert.equal(rules.localReply({...result,items:[],sources:[],total:0},0),true)
    assert.equal(rules.localReply(result,1),false)
    for (const diff of [{total:0}, {items:[]}, {sources:[...result.sources,...result.sources]},
        {items:[item("x","1","2","dnf")]}, {sources:[source("apt","network",true,"",1)]},
        {sources:[source("flatpak","local",true,"",1)]}, {sources:[source("apt","local",false,"offline",1)]},
        {items:[item("  ","","","apt")]}]) {
        assert.equal(rules.localReply({...result,...diff},0),false)
    }
    for (const id of ["pacman","apt","dnf","moss","zypper","dnf5","apk","xbps"]) {
        const one = {ok:true, sources:[source(id,"local",true,"",1)],
                     items:[item("pkg","1","2",id)], total:1}
        assert.equal(rules.localReply(one,0),true,id)
        assert.equal(rules.localReply({...one,items:[item("pkg","1","2","unknown")]},0),false,id)
    }
    assert.equal(rules.localReply({ok:false,reason:"blocked",sources:[],items:[],total:0},1),true)
})

test("A bounded page keeps every matching package and preserves group order", () => {
    const rows = Array.from({length:500}, (_,i) => item("pkg"+i,"1","2",i<119?"apt":"dnf"))
    const view = rules.present(service({result:{ok:true, total:500, items:rows,
        sources:[source("apt","local",true,"",119), source("dnf","local",true,"",381)]}}),{})
    const names = []
    for (let offset=0; offset<500; offset+=20) {
        const page=rules.pageGroups(view.groups,offset,20)
        assert.ok(page.length===1 || (page.length===2 && offset===100))
        const found=page.flatMap(group => group.items.map(row => row.name))
        assert.equal(found.length,20)
        names.push(...found)
    }
    assert.deepEqual(names,rows.map(row => row.name))
    assert.deepEqual(plain(rules.pageGroups(view.groups,500,20)),[])
})

function plain(value) {
    return JSON.parse(JSON.stringify(value))
}
function source(id, strategy, ok, reason = "", count = 0) {
    return {id, strategy, ok, reason, count}
}
function item(name, version, next, sourceId) {
    return {name, version, next, source: sourceId}
}
function service(overrides = {}) {
    return {
        available: true,
        busy: false,
        online: true,
        checkedAt: 0,
        error: "",
        result: {
            ok: true,
            reason: "",
            partial: false,
            sources: [source("pacman", "local", true, "", 2), source("flatpak", "network", true, "", 1)],
            items: [
                item("firefox", "120.0", "121.0", "pacman"),
                item("kitty", "", "0.32.0", "pacman"),
                item("org.example.App", "", "1.2.3", "flatpak")
            ],
            total: 3
        },
        ...overrides
    }
}

test("normaliza a resposta do helper e expõe apenas os campos de exibição", () => {
    const raw = {
        ok: true,
        reason: "",
        partial: false,
        sources: [
            source("pacman", "local", true, "", 2),
            source("flatpak", "network", true, "", 1),
            source("aur", "network", false, "offline", 0)
        ],
        items: [
            {...item("firefox", "120.0", "121.0", "pacman"), evil: true, command: "pacman -Syu"},
            item("kitty", "", "0.32.0", "pacman"),
            item("org.example.App", "", "1.2.3", "flatpak")
        ],
        total: 99
    }
    const view = rules.normalize(raw)
    assert.equal(view.ok, true)
    assert.equal(view.reason, "")
    assert.equal(view.reasonKey, "")
    assert.equal(view.partial, true)
    assert.equal(view.total, 3)
    assert.deepEqual(plain(view.sources.map(s => [s.id, s.label, s.strategy, s.local, s.ok, s.reason, s.reasonKey, s.count])), [
        ["pacman", "pacman", "local", true, true, "", "", 2],
        ["flatpak", "Flatpak", "network", false, true, "", "", 1],
        ["aur", "AUR", "network", false, false, "offline", "Sem conexão", 0]
    ])
    assert.deepEqual(Array.from(Object.keys(view.items[0])).sort(),
        ["local", "name", "next", "source", "sourceLabel", "version"])
    assert.equal(view.items[0].local, true)
    assert.equal(view.items[2].local, false)
    assert.equal(view.items[2].sourceLabel, "Flatpak")
    assert.equal(view.items[1].version, "")
    // A source that failed cannot keep rows from a malformed payload.
    const strays = rules.normalize({
        ok: true,
        sources: [source("pacman", "local", true), source("brew", "network", false, "timeout")],
        items: [item("pkg", "1", "2", "brew"), item("other", "1", "2", "pacman")]
    })
    assert.deepEqual(Array.from(strays.items, row => row.name), ["other"])
})

test("resultado nulo ou inválido vira falha limitada e motivos são fechados", () => {
    assert.equal(rules.normalize(null), null)
    assert.equal(rules.normalize(undefined), null)
    assert.equal(rules.normalize("x"), null)
    assert.equal(rules.normalize([]), null)
    assert.deepEqual(plain(rules.normalize({ok: false, reason: "blocked", items: [item("x", "1", "2", "pacman")]})), {
        ok: false, reason: "blocked", reasonKey: "Consulta bloqueada",
        partial: false, sources: [], items: [], total: 0
    })
    assert.equal(rules.normalize({ok: false, reason: "offline"}).reason, "error")
    assert.equal(rules.normalize({ok: "true"}).reason, "error")
    assert.equal(rules.reasonKey("usage", "top"), "Pedido inválido")
    assert.equal(rules.reasonKey("blocked", "top"), "Consulta bloqueada")
    assert.equal(rules.reasonKey("unverified", "top"), "Sessão não verificada")
    assert.equal(rules.reasonKey("error", "top"), "Não foi possível consultar")
    assert.equal(rules.reasonKey("offline", "top"), "Não foi possível consultar")
    assert.equal(rules.reasonKey("offline"), "Sem conexão")
    assert.equal(rules.reasonKey("missing", "source"), "Não encontrado")
    assert.equal(rules.reasonKey("timeout", "source"), "Tempo esgotado")
    assert.equal(rules.reasonKey("unavailable", "source"), "Indisponível")
    assert.equal(rules.reasonKey("protocol", "source"), "Resposta inválida")
    assert.equal(rules.reasonKey("error", "source"), "Falha na consulta")
    assert.equal(rules.reasonKey("", "source"), "Falha na consulta")
    assert.equal(rules.sourceLabel("__proto__"), "__proto__")
    assert.equal(rules.sourceLabel("constructor"), "constructor")
    assert.equal(rules.sourceLabel("pacman"), "pacman")
    assert.equal(rules.sourceLabel("brew"), "Homebrew")
    assert.deepEqual(
        ["moss", "zypper", "dnf5", "apk", "xbps"].map(id => [id, rules.isLocalSource(id), rules.sourceLabel(id)]),
        [["moss", true, "Moss"], ["zypper", true, "Zypper"], ["dnf5", true, "DNF5"],
         ["apk", true, "APK"], ["xbps", true, "XBPS"]])
    assert.equal(rules.isLocalSource("pacman"), true)
    assert.equal(rules.isLocalSource("apt"), true)
    assert.equal(rules.isLocalSource("dnf"), true)
    assert.equal(rules.isLocalSource("flatpak"), false)
    assert.equal(rules.isLocalSource("AUR"), false)
    assert.equal(rules.sourceRank("pacman"), 0)
    assert.equal(rules.sourceRank("xbps"), 7)
    assert.equal(rules.sourceRank("flatpak"), 8)
    assert.equal(rules.sourceRank("aur"), 10)
    assert.equal(rules.sourceRank("snap"), 11)
})

test("novas fontes locais são ordenadas entre dnf e as fontes de rede", () => {
    const ids = ["xbps", "apk", "dnf5", "zypper", "moss", "pacman", "apt", "dnf"]
    const sources = ids.map((id, i) => source(id, "local", true, "", 1))
    const items = ids.map((id, i) => item("pkg-"+id, "1", "2", id))
    const view = rules.present(service({result: {ok:true, partial:false, sources, items, total:items.length}}), {})
    assert.equal(view.state, "ready")
    assert.deepEqual(Array.from(view.chips.map(chip => chip.id)),
        ["", "pacman", "apt", "dnf", "moss", "zypper", "dnf5", "apk", "xbps"])
    assert.deepEqual(Array.from(view.groups.map(group => group.id)),
        ["xbps", "apk", "dnf5", "zypper", "moss", "pacman", "apt", "dnf"])
    assert.ok(view.groups.every(group => group.local === true))
})

test("carimbo de consulta aceita epoch, Date e ISO, e ignora o resto", () => {
    assert.equal(rules.safeStamp(0), 0)
    assert.equal(rules.safeStamp(-1), 0)
    assert.equal(rules.safeStamp(NaN), 0)
    assert.equal(rules.safeStamp(Infinity), 0)
    assert.equal(rules.safeStamp("não é data"), 0)
    assert.equal(rules.safeStamp(12345), 12345)
    assert.equal(rules.safeStamp(12345.9), 12345)
    const stamp = Date.UTC(2026, 11, 15, 12, 0, 0)
    assert.equal(rules.safeStamp(new Date(stamp)), stamp)
    assert.equal(rules.safeStamp("2026-12-15T12:00:00Z"), stamp)
})

test("presenteia todos os estados sem executar nenhuma ação", () => {
    assert.equal(rules.present({available: false, result: service().result}, {}).state, "unavailable")
    assert.equal(rules.present({available: false, result: service().result}, {}).result, null)
    assert.equal(rules.present(service({busy: true, result: null, error: "x"}), {}).state, "loading")
    assert.equal(rules.present(service({result: null}), {}).state, "never")
    assert.equal(rules.present(service({result: null, error: "  Falhou\nno helper  "}), {}).state, "error")
    assert.equal(rules.present(service({result: null, error: "  Falhou\nno helper  "}), {}).error, "Falhou no helper")
    assert.equal(rules.present(service({result: {ok: false, reason: "unverified"}}), {}).state, "failed")
    assert.equal(rules.present(service({result: {ok: false, reason: "unverified"}}), {}).result.reasonKey, "Sessão não verificada")
    assert.equal(rules.present(service({result: {ok: true, sources: [], items: [], total: 0}}), {}).state, "empty")
    assert.equal(rules.present(service({
        result: {ok: true, sources: [source("pacman", "local", true)], items: [], total: 0}
    }), {}).state, "clear")
    const partialClear = rules.present(service({
        result: {
            ok: true, partial: false,
            sources: [source("pacman", "local", true), source("flatpak", "network", false, "offline")],
            items: [], total: 0
        }
    }), {})
    assert.equal(partialClear.state, "clear")
    assert.equal(partialClear.partial, true)
    assert.equal(partialClear.failed.length, 1)
    assert.equal(partialClear.failed[0].reasonKey, "Sem conexão")
    const busy = rules.present(service({busy: true}), {})
    assert.equal(busy.state, "ready")
    assert.equal(busy.busy, true)
    assert.equal(busy.total, 3)
    const never = rules.present(service({result: null}), {})
    assert.equal(never.checkedAt, 0)
    assert.equal(never.items.length, 0)
})

test("busca combina nome, versão, fonte e ignora caixa e acentos", () => {
    const view = rules.present(service(), {})
    assert.equal(view.state, "ready")
    assert.equal(rules.present(service(), {query: "FIRE"}).shown, 1)
    assert.equal(rules.present(service(), {query: "121"}).shown, 1)
    assert.equal(rules.present(service(), {query: "flat"}).shown, 1)
    assert.equal(rules.present(service(), {query: "Flatpak"}).shown, 1)
    assert.equal(rules.present(service(), {query: "fire 121"}).shown, 1)
    assert.equal(rules.present(service(), {query: "fire kitty"}).shown, 0)
    assert.equal(rules.present(service(), {query: "   "}).shown, 3)
    assert.equal(rules.present(service(), {query: "ß"}).shown, 0)
    const filtered = rules.present(service(), {query: "zzz"})
    assert.equal(filtered.state, "filtered")
    assert.equal(filtered.shown, 0)
    assert.equal(filtered.total, 3)
    const bySource = rules.present(service(), {source: "flatpak"})
    assert.equal(bySource.state, "ready")
    assert.equal(bySource.sourceFilter, "flatpak")
    assert.equal(bySource.shown, 1)
    assert.equal(bySource.groups.length, 1)
    assert.equal(bySource.groups[0].local, false)
    const invalid = rules.present(service(), {source: "windows"})
    assert.equal(invalid.sourceFilter, "")
    assert.equal(invalid.shown, 3)
    const both = rules.present(service(), {source: "pacman", query: "kitty"})
    assert.equal(both.shown, 1)
    assert.equal(both.state, "ready")
    assert.equal(both.filtering, true)
})

test("chips e grupos marcam cache local, contam linhas e mantêm ordem", () => {
    const view = rules.present(service(), {})
    assert.deepEqual(plain(view.chips.map(chip => [chip.id, chip.label, chip.count])), [
        ["", "", 3],
        ["pacman", "pacman", 2],
        ["flatpak", "Flatpak", 1]
    ])
    assert.deepEqual(plain(view.groups.map(group => [group.id, group.label, group.local, group.count])), [
        ["pacman", "pacman", true, 2],
        ["flatpak", "Flatpak", false, 1]
    ])
    assert.equal(view.groups[0].items[0].name, "firefox")
    const narrowed = rules.present(service(), {query: "kitty"})
    assert.deepEqual(plain(narrowed.groups.map(group => [group.id, group.count])), [["pacman", 1]])
    assert.equal(narrowed.chips.length, 3)

    const extras = rules.normalize({
        ok: true,
        sources: [source("flatpak", "network", true)],
        items: [
            item("z", "1", "2", "snap"),
            item("a", "1", "2", "snap"),
            item("f", "1", "2", "flatpak"),
            item("x", "1", "2", "pacman")
        ]
    })
    assert.deepEqual(Array.from(rules.chips(extras).map(chip => chip.id)), ["", "pacman", "flatpak", "snap"])
    assert.deepEqual(Array.from(rules.groups(extras, extras.items).map(group => group.id)),
        ["flatpak", "pacman", "snap"])
    assert.equal(rules.chips(rules.normalize({ok: false})).length, 0)

    const counted = rules.normalize({
        ok: true,
        sources: [source("pacman", "local", true, "", 99)],
        items: [item("only", "1", "2", "pacman")]
    })
    assert.equal(rules.chips(counted)[1].count, 1)
    assert.equal(rules.groups(counted, counted.items)[0].count, 1)

    const prototype = rules.normalize({
        ok: true,
        sources: [source("__proto__", "network", true)],
        items: [item("odd", "1", "2", "__proto__")]
    })
    assert.deepEqual(plain(rules.chips(prototype).map(chip => [chip.id, chip.count])), [
        ["", 1],
        ["__proto__", 1]
    ])
})

test("versões atuais e próximas ficam em texto simples e legível", () => {
    assert.equal(rules.versionText(item("x", "1.0", "2.0", "pacman")), "1.0 → 2.0")
    assert.equal(rules.versionText(item("x", "", "2.0", "pacman")), "— → 2.0")
    assert.equal(rules.versionText(item("x", "1.0", "", "pacman")), "1.0 → —")
    assert.equal(rules.versionText(item("x", "", "", "pacman")), "— → —")
    assert.equal(rules.versionText(null), "")
    assert.equal(rules.versionText({version: 120, next: null}), "— → —")
    assert.equal(rules.versionText({version: "1.0", next: "2.0"}), "1.0 → 2.0")
})

test("limites defensivos: 500 itens, 16 fontes e texto saneado", () => {
    const many = []
    for (let i = 0; i < 600; ++i) many.push(item("pkg" + i, "1", "2", "pacman"))
    const capped = rules.normalize({
        ok: true,
        sources: [source("pacman", "local", true)],
        items: many
    })
    assert.equal(capped.items.length, 500)
    assert.equal(capped.total, 500)

    const manySources = []
    for (let i = 0; i < 20; ++i) manySources.push(source("src" + i, "network", true))
    const limited = rules.normalize({ok: true, sources: manySources, items: []})
    assert.equal(limited.sources.length, 16)

    const text = rules.normalize({
        ok: true,
        sources: [source("pacman", "local", true), source("pacman", "local", true)],
        items: [
            item("  fire\nfox  ", 12, null, "pacman"),
            item("a".repeat(200), "1", "2", "pacman"),
            item("", "1", "2", "pacman"),
            {name: "bad", version: "1", next: "2"},
            item(42, "1", "2", "pacman")
        ]
    })
    assert.equal(text.sources.length, 1)
    assert.deepEqual(Array.from(text.items, row => row.name), ["fire fox", "a".repeat(128)])
    assert.equal(text.items[0].version, "")
    assert.equal(text.items[0].next, "")
})

test("presente agrega carimbo, rede, cache e erro traduzido", () => {
    const stamp = Date.UTC(2026, 11, 15, 12, 0, 0)
    const view = rules.present(service({
        checkedAt: new Date(stamp),
        online: false,
        error: "Falha ao consultar agora"
    }), {query: ""})
    assert.equal(view.checkedAt, stamp)
    assert.equal(view.online, false)
    assert.equal(view.hasLocal, true)
    assert.equal(view.hasNetwork, true)
    assert.equal(view.error, "Falha ao consultar agora")
    assert.equal(view.state, "ready")
    assert.equal(view.total, 3)
    assert.equal(view.result.total, 3)
    assert.equal(view.filtering, false)

    const offline = rules.present(service({
        result: {
            ok: true,
            partial: true,
            sources: [
                source("pacman", "local", true, "", 1),
                source("flatpak", "network", false, "offline"),
                source("brew", "network", false, "missing")
            ],
            items: [item("linux", "6.12", "6.13", "pacman")],
            total: 1
        }
    }), {})
    assert.equal(offline.hasLocal, true)
    assert.equal(offline.hasNetwork, true)
    assert.equal(offline.failed.length, 2)
    assert.deepEqual(Array.from(offline.failed, row => row.reasonKey), ["Sem conexão", "Não encontrado"])
    assert.equal(offline.groups.length, 1)
    assert.equal(offline.groups[0].local, true)

    const longError = rules.present(service({result: null, error: "x".repeat(500)}), {})
    assert.equal(longError.error.length, 400)
    assert.equal(rules.present(service({available: false, error: "ignorado"}), {}).error, "")
})
