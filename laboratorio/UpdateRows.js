// Pure, read-only helpers for the JSON emitted by updates.py and exposed by
// tools.updates. Imported with `import "UpdateRows.js" as Rows` and exercised
// by tests/test_update_rows.mjs. Nothing here reads files, runs processes,
// touches the network or changes the system: names and versions are data only.
//
// The helper only accepts the documented response shape:
//   {ok, reason, partial, sources:[{id,strategy,ok,reason,count}],
//    items:[{name,version,next,source}], total}
// Everything else is ignored, bounded and treated as plain text. Callers show
// the returned strings; they never form a command or an update action.

const MAX_ITEMS = 500
const MAX_SOURCES = 16
const MAX_FIELD = 128
const MAX_QUERY = 80
const MAX_ERROR = 400
const MAX_TOKENS = 8

const LOCAL_IDS = [
    "pacman", "apt", "dnf", "moss", "zypper", "dnf5", "apk", "xbps"
]
const SOURCE_ORDER = [
    "pacman", "apt", "dnf", "moss", "zypper", "dnf5", "apk", "xbps",
    "flatpak", "brew", "aur"
]
const SOURCE_LABELS = {
    pacman: "pacman",
    apt: "apt",
    dnf: "dnf",
    moss: "Moss",
    zypper: "Zypper",
    dnf5: "DNF5",
    apk: "APK",
    xbps: "XBPS",
    flatpak: "Flatpak",
    brew: "Homebrew",
    aur: "AUR"
}
// Portuguese source strings; I18n.t() translates them in the panel.
const TOP_KEYS = {
    usage: "Pedido inválido",
    blocked: "Consulta bloqueada",
    unverified: "Sessão não verificada",
    error: "Não foi possível consultar"
}
const SOURCE_KEYS = {
    offline: "Sem conexão",
    missing: "Não encontrado",
    timeout: "Tempo esgotado",
    unavailable: "Indisponível",
    protocol: "Resposta inválida",
    error: "Falha na consulta"
}

function own(map, key) {
    return !!map && Object.prototype.hasOwnProperty.call(map, key)
}

function clean(value, max) {
    if (typeof value !== "string") return ""
    const text = value
        .replace(/[\u0000-\u001f\u007f-\u009f]/g, " ")
        .replace(/\s+/g, " ")
        .trim()
    const limit = typeof max === "number" && max > 0 ? max : MAX_FIELD
    return text.length > limit ? text.slice(0, limit) : text
}

function sourceLabel(id) {
    return own(SOURCE_LABELS, id) ? SOURCE_LABELS[id] : id
}

function isLocalSource(id) {
    return LOCAL_IDS.indexOf(id) >= 0
}

function sourceRank(id) {
    const index = SOURCE_ORDER.indexOf(id)
    return index < 0 ? SOURCE_ORDER.length : index
}

function topReason(reason) {
    return reason === "usage" || reason === "blocked" ||
        reason === "unverified" ? reason : "error"
}

function sourceReason(reason) {
    return reason === "offline" || reason === "missing" ||
        reason === "timeout" || reason === "unavailable" ||
        reason === "protocol" ? reason : "error"
}

// scope is "top" for result.reason and "source" for a source reason.
function reasonKey(reason, scope) {
    if (scope === "top") {
        const code = topReason(reason)
        return own(TOP_KEYS, code) ? TOP_KEYS[code] : TOP_KEYS.error
    }
    const code = sourceReason(reason)
    return own(SOURCE_KEYS, code) ? SOURCE_KEYS[code] : SOURCE_KEYS.error
}

// Strict outer boundary for the cache-only service. A broken helper, a
// truncated result or a different strategy must never become an all-clear.
function localReply(data, code) {
    if (!data || typeof data !== "object" || !Array.isArray(data.items) ||
        !Array.isArray(data.sources) || data.total !== data.items.length ||
        data.total > MAX_ITEMS || data.sources.length > LOCAL_IDS.length) return false
    if (data.ok === false) return code === 1 && data.sources.length === 0 &&
        data.total === 0 && own(TOP_KEYS, data.reason)
    if (code !== 0 || data.ok !== true) return false
    const counts = {}
    for (const row of data.sources) {
        if (!row || !LOCAL_IDS.includes(row.id) || own(counts, row.id) ||
            row.strategy !== "local" || typeof row.ok !== "boolean" ||
            !Number.isInteger(row.count) || row.count < 0 || (!row.ok && row.count)) return false
        counts[row.id] = row.count
    }
    for (const row of data.items) {
        if (!row || !own(counts, row.source) || counts[row.source]-- < 1 ||
            typeof row.name !== "string" || !row.name.trim() ||
            typeof row.version !== "string" || typeof row.next !== "string") return false
    }
    return Object.keys(counts).every(id => counts[id] === 0)
}

function safeStamp(value) {
    let stamp = NaN
    if (typeof value === "number") stamp = value
    else if (value && typeof value.getTime === "function") stamp = value.getTime()
    else if (typeof value === "string") stamp = Date.parse(value)
    if (!isFinite(stamp) || stamp <= 0) return 0
    return Math.floor(stamp)
}

function normalizeSource(raw) {
    if (!raw || typeof raw !== "object") return null
    const id = clean(raw.id, 64)
    if (!id) return null
    const strategy = raw.strategy === "local" ? "local"
        : raw.strategy === "network" ? "network"
            : isLocalSource(id) ? "local" : "network"
    const ok = raw.ok === true
    const count = ok && typeof raw.count === "number" &&
        isFinite(raw.count) && raw.count > 0 ? Math.floor(raw.count) : 0
    const reason = ok ? "" : sourceReason(raw.reason)
    return {
        id: id,
        label: sourceLabel(id),
        strategy: strategy,
        local: strategy === "local",
        ok: ok,
        reason: reason,
        reasonKey: ok ? "" : reasonKey(reason, "source"),
        count: count
    }
}

function normalizeItem(raw) {
    if (!raw || typeof raw !== "object") return null
    const name = clean(raw.name, MAX_FIELD)
    const source = clean(raw.source, 64)
    if (!name || !source) return null
    return {
        name: name,
        version: clean(raw.version, MAX_FIELD),
        next: clean(raw.next, MAX_FIELD),
        source: source,
        sourceLabel: sourceLabel(source),
        local: isLocalSource(source)
    }
}

function findSource(sources, id) {
    for (let i = 0; i < sources.length; ++i) {
        if (sources[i].id === id) return sources[i]
    }
    return null
}

function normalize(result) {
    if (!result || typeof result !== "object" || Array.isArray(result)) return null
    if (result.ok !== true) {
        const reason = topReason(result.reason)
        return {
            ok: false,
            reason: reason,
            reasonKey: reasonKey(reason, "top"),
            partial: false,
            sources: [],
            items: [],
            total: 0
        }
    }

    const sources = []
    const rawSources = Array.isArray(result.sources) ? result.sources : []
    for (let i = 0; i < rawSources.length && sources.length < MAX_SOURCES; ++i) {
        const source = normalizeSource(rawSources[i])
        if (!source || findSource(sources, source.id)) continue
        sources.push(source)
    }

    const items = []
    const rawItems = Array.isArray(result.items) ? result.items : []
    for (let i = 0; i < rawItems.length && items.length < MAX_ITEMS; ++i) {
        const item = normalizeItem(rawItems[i])
        if (!item) continue
        const source = findSource(sources, item.source)
        if (source && !source.ok) continue
        if (source) item.local = source.local
        items.push(item)
    }

    let partial = result.partial === true
    for (let i = 0; i < sources.length; ++i) {
        if (!sources[i].ok) partial = true
    }

    return {
        ok: true,
        reason: "",
        reasonKey: "",
        partial: partial,
        sources: sources,
        items: items,
        total: items.length
    }
}

function fold(value) {
    let text = clean(value, 256).toLowerCase()
    if (typeof text.normalize === "function") {
        try {
            text = text.normalize("NFD").replace(/[\u0300-\u036f]/g, "")
        } catch (error) {
            // Keep the unaccented fallback on engines without NFC tables.
        }
    }
    return text
}

function tokens(query) {
    const text = typeof query === "string" ? query.slice(0, MAX_QUERY) : ""
    if (!text.trim()) return []
    const parts = fold(text).split(/\s+/)
    const out = []
    for (let i = 0; i < parts.length && out.length < MAX_TOKENS; ++i) {
        const part = parts[i]
        if (!part) continue
        let duplicate = false
        for (let j = 0; j < out.length; ++j) {
            if (out[j] === part) {
                duplicate = true
                break
            }
        }
        if (!duplicate) out.push(part)
    }
    return out
}

function matches(item, parts) {
    if (!parts.length) return true
    const haystack = fold([
        item.name, item.version, item.next, item.source, item.sourceLabel
    ].join(" "))
    for (let i = 0; i < parts.length; ++i) {
        if (haystack.indexOf(parts[i]) < 0) return false
    }
    return true
}

function filterItems(items, query, source) {
    const list = Array.isArray(items) ? items : []
    const parts = tokens(query)
    const wanted = typeof source === "string" ? source : ""
    const out = []
    for (let i = 0; i < list.length; ++i) {
        const item = list[i]
        if (!item) continue
        if (wanted && item.source !== wanted) continue
        if (matches(item, parts)) out.push(item)
    }
    return out
}

// "all" is represented by an empty id so the panel can translate its label.
function chips(normalized) {
    const out = []
    if (!normalized || !normalized.ok) return out
    const items = normalized.items || []
    const counts = Object.create(null)
    for (let i = 0; i < items.length; ++i) {
        const id = items[i].source
        counts[id] = (counts[id] || 0) + 1
    }
    out.push({ id: "", label: "", count: items.length })

    const ids = []
    const sources = normalized.sources || []
    for (let i = 0; i < sources.length; ++i) {
        const id = sources[i].id
        if ((counts[id] || 0) > 0 && ids.indexOf(id) < 0) ids.push(id)
    }
    for (let i = 0; i < items.length; ++i) {
        const id = items[i].source
        if ((counts[id] || 0) > 0 && ids.indexOf(id) < 0) ids.push(id)
    }
    ids.sort(function (a, b) {
        const rank = sourceRank(a) - sourceRank(b)
        if (rank) return rank
        const left = sourceLabel(a).toLowerCase()
        const right = sourceLabel(b).toLowerCase()
        return left < right ? -1 : left > right ? 1 : 0
    })
    for (let i = 0; i < ids.length; ++i) {
        const id = ids[i]
        out.push({
            id: id,
            label: sourceLabel(id),
            count: counts[id] || 0,
            ok: true,
            local: isLocalSource(id)
        })
    }
    return out
}

// Groups only the rows that survived search/source filtering. Order follows the
// response sources first, then unknown item sources alphabetically.
function groups(normalized, visible) {
    const out = []
    const list = Array.isArray(visible) ? visible : []
    const order = []
    if (normalized && normalized.ok) {
        const sources = normalized.sources || []
        for (let i = 0; i < sources.length; ++i) {
            const id = sources[i].id
            let known = false
            for (let j = 0; j < order.length; ++j) {
                if (order[j].id === id) {
                    known = true
                    break
                }
            }
            if (!known) order.push({
                id: id,
                label: sources[i].label,
                local: sources[i].local
            })
        }
    }
    const extras = []
    for (let i = 0; i < list.length; ++i) {
        const item = list[i]
        if (!item) continue
        let known = false
        for (let j = 0; j < order.length; ++j) {
            if (order[j].id === item.source) {
                known = true
                break
            }
        }
        if (!known) {
            let seen = false
            for (let j = 0; j < extras.length; ++j) {
                if (extras[j].id === item.source) {
                    seen = true
                    break
                }
            }
            if (!seen) extras.push({
                id: item.source,
                label: item.sourceLabel,
                local: item.local
            })
        }
    }
    extras.sort(function (a, b) {
        const left = a.label.toLowerCase()
        const right = b.label.toLowerCase()
        return left < right ? -1 : left > right ? 1 : 0
    })
    const all = order.concat(extras)
    for (let i = 0; i < all.length; ++i) {
        const rows = []
        for (let j = 0; j < list.length; ++j) {
            if (list[j] && list[j].source === all[i].id) rows.push(list[j])
        }
        if (!rows.length) continue
        out.push({
            id: all[i].id,
            label: all[i].label,
            local: all[i].local,
            count: rows.length,
            items: rows
        })
    }
    return out
}

// Paginate the already filtered groups, preserving the source order and counts.
function pageGroups(groups, start, limit) {
    const result = []
    for (const group of groups) {
        const count = group.items.length
        if (start >= count) { start -= count; continue }
        const items = group.items.slice(start, start + limit)
        result.push({id: group.id, label: group.label, local: group.local, count: group.count, items: items})
        limit -= items.length
        if (limit <= 0) break
        start = 0
    }
    return result
}

function versionText(item) {
    if (!item || typeof item !== "object") return ""
    const current = clean(item.version, MAX_FIELD) || "—"
    const next = clean(item.next, MAX_FIELD) || "—"
    return current + " → " + next
}

// Single view model for the panel. state is one of:
// unavailable, loading, never, error, failed, empty, clear, filtered, ready.
function present(service, filter) {
    const source = service && typeof service === "object" ? service : {}
    const options = filter && typeof filter === "object" ? filter : {}
    const available = source.available === true
    const busy = source.busy === true
    const online = source.online === true
    const error = available ? clean(source.error, MAX_ERROR) : ""
    const checkedAt = safeStamp(source.checkedAt)
    const result = available ? normalize(source.result) : null
    const query = typeof options.query === "string"
        ? options.query.slice(0, MAX_QUERY) : ""
    const ok = !!(result && result.ok)
    const items = result ? result.items : []
    const sources = result ? result.sources : []
    const failed = []
    for (let i = 0; i < sources.length; ++i) {
        if (!sources[i].ok) failed.push(sources[i])
    }
    const chipList = chips(result)
    const requested = typeof options.source === "string" ? options.source : ""
    let sourceFilter = ""
    for (let i = 0; i < chipList.length; ++i) {
        if (chipList[i].id === requested) {
            sourceFilter = requested
            break
        }
    }
    const visible = ok ? filterItems(items, query, sourceFilter) : []
    let hasLocal = false
    let hasNetwork = false
    for (let i = 0; i < sources.length; ++i) {
        if (sources[i].local) hasLocal = true
        else hasNetwork = true
    }
    const filtering = tokens(query).length > 0 || sourceFilter !== ""

    let state = "ready"
    if (!available) state = "unavailable"
    else if (busy && !result) state = "loading"
    else if (!result) state = error ? "error" : "never"
    else if (!result.ok || (sources.length > 0 && failed.length === sources.length)) state = "failed"
    else if (visible.length > 0) state = "ready"
    else if (items.length === 0) state = sources.length === 0 ? "empty" : "clear"
    else state = "filtered"

    return {
        available: available,
        busy: busy,
        online: online,
        error: error,
        checkedAt: checkedAt,
        result: result,
        ok: ok,
        partial: ok && result.partial === true,
        sources: sources,
        failed: failed,
        items: items,
        visible: visible,
        chips: chipList,
        groups: groups(result, visible),
        sourceFilter: sourceFilter,
        query: query,
        filtering: filtering,
        total: items.length,
        shown: visible.length,
        hasLocal: hasLocal,
        hasNetwork: hasNetwork,
        state: state
    }
}
