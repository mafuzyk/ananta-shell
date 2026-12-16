// Regras puras de bem-estar digital para o WellbeingService.
// Importado via `import "WellbeingRules.js" as Rules`.
// Sem relógio global, I/O ou globais de QML: quem chama informa o instante em
// milissegundos. O único dado guardado é o id do aplicativo (nunca títulos) e
// os segundos por aplicativo/dia local. O texto visível nasce em português e
// passa por I18n.t(...) no QML; TRANSLATIONS traz o inglês das frases novas.

var MAX_DAYS = 7;
var MAX_APPS = 80;
var MAX_ID = 100;
var MAX_DAY_SECONDS = 86400;
var MINUTE_MS = 60000;
// Saltos maiores que isto (suspensão, bloqueio, relógio parado) não são creditados.
var MAX_GAP_MS = 2 * MINUTE_MS;
// Persistência: no máximo uma emissão por minuto, salvo ação explícita.
var PERSIST_MS = MINUTE_MS;
var SNOOZE_MS = 5 * MINUTE_MS;

var DEFAULTS = {
    hideNames: false,
    dailyMinutes: 0,
    breaks: false,
    breakInterval: 50,
    breakDuration: 5,
    breakLong: 15,
    breakEvery: 4,
    breakWarning: 20,
    breakFullscreen: false,
    breakMeetings: true,
    breakSnooze: true,
    breakSkip: true
};

var RANGES = {
    dailyMinutes: [0, 1440],
    breakInterval: [5, 180],
    breakDuration: [1, 30],
    breakLong: [1, 60],
    breakEvery: [2, 12],
    breakWarning: [0, 90]
};

// Frases novas em PT-BR -> EN (sem editar Translations.js).
var TRANSLATIONS = {
    "Configurar bem-estar": "Wellbeing settings",
    "Bem-estar digital": "Digital wellbeing",
    "Bem-estar indisponível": "Digital wellbeing unavailable",
    "O acompanhamento de bem-estar só fica disponível quando o serviço está ativo.": "Wellbeing tracking is only available while the service is active.",
    "Bem-estar desativado": "Digital wellbeing is off",
    "Ative o bem-estar digital nos ajustes para acompanhar o tempo de uso e receber lembretes de pausa.": "Turn on digital wellbeing in settings to track usage time and get break reminders.",
    "Bem-estar pausado": "Digital wellbeing is paused",
    "O acompanhamento fica congelado durante o bloqueio da tela, o editor e a gravação.": "Tracking is frozen while the screen is locked, in the editor and during recording.",
    "Pausas": "Breaks",
    "Lembretes de pausa desativados nos ajustes.": "Break reminders are off in settings.",
    "Hora de pausar": "Time to take a break",
    "Tempo restante: %1": "Time left: %1",
    "Pausa adiada": "Break postponed",
    "A pausa recomeça em %1.": "The break restarts in %1.",
    "Lembretes pausados": "Reminders paused",
    "As pausas ficam suspensas até você retomar.": "Breaks stay suspended until you resume them.",
    "Retomar lembretes": "Resume reminders",
    "Próxima pausa": "Next break",
    "Faltam %1.": "%1 left.",
    "Ciclo %1 de %2": "Cycle %1 of %2",
    "Pausar lembretes": "Pause reminders",
    "Adiar 5 min": "Postpone 5 min",
    "Pular pausa": "Skip break",
    "Limite diário: %1": "Daily limit: %1",
    "Limite diário atingido": "Daily limit reached",
    "Nomes de aplicativos ocultos nos ajustes.": "App names are hidden in settings.",
    "Nenhum uso registrado hoje.": "No usage recorded today.",
    "Limite: %1": "Limit: %1",
    "Últimos sete dias": "Last seven days",
    "Total: %1": "Total: %1",
    "%1: %2": "%1: %2",
    "Apagar histórico": "Clear history",
    "Apagar histórico?": "Clear history?",
    "Todo o histórico de uso e os contadores de pausa serão apagados. Esta ação não pode ser desfeita.": "All usage history and break counters will be erased. This cannot be undone.",
    "Apagar": "Erase",
    "Aplicativo %1": "App %1",
    "Pausa em breve": "Break coming up",
    "A pausa começa em %1 s.": "The break starts in %1 s.",
    "Pausa curta": "Short break",
    "Pausa longa": "Long break",
    "Faça uma pausa de %1 min.": "Take a %1 min break.",
    "Você atingiu o limite diário de %1.": "You reached the daily limit of %1.",
    "Limite do aplicativo atingido": "App limit reached",
    "Um aplicativo atingiu o limite de %1.": "An app reached the limit of %1.",
    "%1 atingiu o limite de %2.": "%1 reached the limit of %2.",
    "Pausa em andamento": "Break in progress",
    "Hoje: %1": "Today: %1",
    "%1 s": "%1 s",
    "%1 min": "%1 min",
    "%1 h": "%1 h",
    "%1 h %2 min": "%1 h %2 min"
};

function isFiniteNumber(value) {
    return typeof value === "number" && isFinite(value);
}

function intIn(value, fallback, min, max) {
    if (value === undefined || value === null || value === "" || typeof value === "boolean") return fallback;
    const n = Number(value);
    if (!isFinite(n)) return fallback;
    return Math.max(min, Math.min(max, Math.round(n)));
}

function pad2(value) {
    return value < 10 ? "0" + value : String(value);
}

function pad4(value) {
    const text = String(value);
    return text.length >= 4 ? text : ("0000" + text).slice(-4);
}

function cleanId(value) {
    if (typeof value !== "string") return "";
    let text = value.replace(/[\u0000-\u001f\u007f-\u009f]/g, " ").replace(/\s+/g, " ").trim();
    if (text.length > MAX_ID) {
        text = text.slice(0, MAX_ID);
        if (/[\ud800-\udbff]$/.test(text)) text = text.slice(0, -1);
        text = text.trim();
    }
    return text;
}

function listOf(value) {
    if (!value) return [];
    if (Array.isArray(value)) return value;
    if (typeof value === "string") return value.split(",");
    if (typeof value !== "object" && typeof value.length === "number") {
        const out = [];
        for (let i = 0; i < value.length; ++i) out.push(value[i]);
        return out;
    }
    return [];
}

// ---------------------------------------------------------------------------
// Datas locais

function dayKey(ms) {
    if (!isFiniteNumber(ms)) return "";
    const d = new Date(ms);
    return pad4(d.getFullYear()) + "-" + pad2(d.getMonth() + 1) + "-" + pad2(d.getDate());
}

function isValidDay(value) {
    if (typeof value !== "string" || !/^\d{4}-\d{2}-\d{2}$/.test(value)) return false;
    const year = Number(value.slice(0, 4));
    const month = Number(value.slice(5, 7));
    const day = Number(value.slice(8, 10));
    if (month < 1 || month > 12 || day < 1 || day > 31) return false;
    const d = new Date(year, month - 1, day, 12, 0, 0, 0);
    return d.getFullYear() === year && d.getMonth() === month - 1 && d.getDate() === day;
}

// Chaves dos últimos `count` dias locais, do mais antigo para hoje.
function dayKeys(nowMs, count) {
    if (!isFiniteNumber(nowMs)) return [];
    const total = count === undefined ? MAX_DAYS : Math.max(1, Math.min(31, Math.round(count)));
    const base = new Date(nowMs);
    const out = [];
    for (let i = total - 1; i >= 0; --i) {
        const d = new Date(base.getFullYear(), base.getMonth(), base.getDate() - i, 12, 0, 0, 0);
        out.push(dayKey(d.getTime()));
    }
    return out;
}

// ---------------------------------------------------------------------------
// Opções (prefs.setup + prefs.listOption)

function optionList(prefs, setup, key) {
    if (prefs && typeof prefs.listOption === "function") {
        try {
            const value = prefs.listOption(key);
            if (value !== undefined && value !== null) return value;
        } catch (error) {
            // Configuração ausente ou temporária: cai para a lista vazia.
        }
    }
    return setup && setup[key] !== undefined ? setup[key] : [];
}

function parseIgnore(input) {
    const list = listOf(input);
    const seen = {};
    const out = [];
    for (let i = 0; i < list.length && out.length < 200; ++i) {
        const id = cleanId(list[i]);
        if (!id) continue;
        const key = "$" + id.toLowerCase();
        if (seen[key]) continue;
        seen[key] = true;
        out.push(id);
    }
    return out;
}

// Cada item é "appId=minutos"; entradas inválidas são descartadas e o último
// valor válido para o mesmo app prevalece.
function parseLimits(input) {
    const list = listOf(input);
    const map = {};
    for (let i = 0; i < list.length; ++i) {
        const text = typeof list[i] === "string" ? list[i].trim() : "";
        const match = /^(.+?)\s*=\s*(\d+)\s*$/.exec(text);
        if (!match) continue;
        const id = cleanId(match[1]);
        const raw = Number(match[2]);
        if (!id || !isFiniteNumber(raw) || raw <= 0) continue;
        const minutes = Math.max(1, Math.min(1440, Math.round(raw)));
        map["$" + id.toLowerCase()] = {id: id, minutes: minutes};
    }
    const keys = Object.keys(map).sort();
    const out = [];
    for (let i = 0; i < keys.length; ++i) out.push(map[keys[i]]);
    return out;
}

function limitFor(limits, id) {
    const target = cleanId(id).toLowerCase();
    if (!target || !Array.isArray(limits)) return 0;
    for (let i = 0; i < limits.length; ++i) {
        if (limits[i] && String(limits[i].id).toLowerCase() === target) return limits[i].minutes;
    }
    return 0;
}

function isIgnored(patterns, id) {
    const target = cleanId(id);
    if (!target || !Array.isArray(patterns)) return false;
    for (let i = 0; i < patterns.length; ++i) {
        const pattern = cleanId(patterns[i]);
        if (!pattern) continue;
        if (pattern.indexOf("*") < 0 && pattern.indexOf("?") < 0) {
            if (pattern.toLowerCase() === target.toLowerCase()) return true;
            continue;
        }
        const escaped = pattern.replace(/[.+^${}()|[\]\\]/g, "\\$&")
            .replace(/\*/g, ".*").replace(/\?/g, ".");
        try {
            if (new RegExp("^" + escaped + "$", "i").test(target)) return true;
        } catch (error) {
            // Padrão inválido é ignorado.
        }
    }
    return false;
}

function readConfig(prefs) {
    let setup = null;
    try {
        setup = prefs && prefs.setup ? prefs.setup : null;
    } catch (error) {
        setup = null;
    }
    const s = setup && typeof setup === "object" ? setup : {};
    const bool = (value, fallback) => typeof value === "boolean" ? value : fallback;
    const range = (value, key) => intIn(value, DEFAULTS[key], RANGES[key][0], RANGES[key][1]);
    return {
        enabled: s.wellbeingEnabled === true,
        hideNames: s.wellbeingHideNames === true,
        dailyMinutes: range(s.dailyMinutes, "dailyMinutes"),
        breaks: s.wellbeingBreaks === true,
        breakInterval: range(s.breakInterval, "breakInterval"),
        breakDuration: range(s.breakDuration, "breakDuration"),
        breakLong: range(s.breakLong, "breakLong"),
        breakEvery: range(s.breakEvery, "breakEvery"),
        breakWarning: range(s.breakWarning, "breakWarning"),
        breakFullscreen: s.breakFullscreen === true,
        breakMeetings: bool(s.breakMeetings, DEFAULTS.breakMeetings),
        breakSnooze: bool(s.breakSnooze, DEFAULTS.breakSnooze),
        breakSkip: bool(s.breakSkip, DEFAULTS.breakSkip),
        ignore: parseIgnore(optionList(prefs, s, "wellbeingIgnore")),
        limits: parseLimits(optionList(prefs, s, "wellbeingLimits"))
    };
}

// ---------------------------------------------------------------------------
// Dados persistidos: [{day, apps:[{id, seconds}]}]

function normalizeData(input, nowMs) {
    if (!Array.isArray(input)) return [];
    const byDay = {};
    for (let i = 0; i < input.length; ++i) {
        const item = input[i];
        if (!item || typeof item !== "object") continue;
        const day = typeof item.day === "string" ? item.day.trim() : "";
        if (!isValidDay(day)) continue;
        const apps = Array.isArray(item.apps) ? item.apps : [];
        const bucket = byDay["$" + day] || (byDay["$" + day] = {});
        for (let j = 0; j < apps.length; ++j) {
            const app = apps[j];
            if (!app || typeof app !== "object") continue;
            const id = cleanId(app.id);
            if (!id) continue;
            const raw = Number(app.seconds);
            if (!isFiniteNumber(raw)) continue;
            const seconds = Math.floor(raw);
            if (seconds <= 0) continue;
            const key = "$" + id;
            bucket[key] = (bucket[key] || 0) + seconds;
        }
    }
    let days = Object.keys(byDay).sort().map(function (prefixed) {
        const day = prefixed.slice(1);
        const bucket = byDay[prefixed];
        let apps = Object.keys(bucket).map(function (key) {
            return {id: key.slice(1), seconds: Math.min(MAX_DAY_SECONDS, Math.floor(bucket[key]))};
        }).filter(function (app) {
            return app.seconds > 0;
        }).sort(function (a, b) {
            return b.seconds - a.seconds || (a.id < b.id ? -1 : a.id > b.id ? 1 : 0);
        });
        if (apps.length > MAX_APPS) apps = apps.slice(0, MAX_APPS);
        const capped = [];
        let total = 0;
        for (let i = 0; i < apps.length && total < MAX_DAY_SECONDS; ++i) {
            const seconds = Math.min(apps[i].seconds, MAX_DAY_SECONDS - total);
            if (seconds > 0) {
                capped.push({id: apps[i].id, seconds: seconds});
                total += seconds;
            }
        }
        return {day: day, apps: capped};
    }).filter(function (entry) {
        return entry.apps.length > 0;
    });
    if (isFiniteNumber(nowMs)) {
        const windowKeys = dayKeys(nowMs, MAX_DAYS);
        const allowed = {};
        for (let i = 0; i < windowKeys.length; ++i) allowed["$" + windowKeys[i]] = true;
        days = days.filter(function (entry) {
            return allowed["$" + entry.day] === true;
        });
    } else if (days.length > MAX_DAYS) {
        days = days.slice(days.length - MAX_DAYS);
    }
    return days.map(function (entry) {
        return {
            day: entry.day,
            apps: entry.apps.map(function (app) {
                return {id: app.id, seconds: app.seconds};
            })
        };
    });
}

function toInternal(clean) {
    return clean.map(function (entry) {
        return {
            day: entry.day,
            apps: entry.apps.map(function (app) {
                return {id: app.id, ms: app.seconds * 1000};
            })
        };
    });
}

function cloneDays(days) {
    return (days || []).map(function (entry) {
        return {
            day: entry.day,
            apps: entry.apps.map(function (app) {
                return {id: app.id, ms: app.ms};
            })
        };
    });
}

function exportData(state, nowMs) {
    if (!state || !Array.isArray(state.days)) return [];
    const raw = state.days.map(function (entry) {
        return {
            day: entry.day,
            apps: entry.apps.map(function (app) {
                return {id: app.id, seconds: Math.floor(app.ms / 1000)};
            })
        };
    });
    return normalizeData(raw, nowMs);
}

function weekTotals(data, nowMs) {
    const totals = {};
    const list = Array.isArray(data) ? data : [];
    for (let i = 0; i < list.length; ++i) {
        const day = list[i] && list[i].day;
        if (!isValidDay(day)) continue;
        let sum = 0;
        const apps = Array.isArray(list[i].apps) ? list[i].apps : [];
        for (let j = 0; j < apps.length; ++j) sum += Math.max(0, Math.floor(Number(apps[j].seconds) || 0));
        totals["$" + day] = sum;
    }
    return dayKeys(nowMs, MAX_DAYS).map(function (day) {
        return {day: day, seconds: totals["$" + day] || 0};
    });
}

function todaySummary(state, nowMs, cfg) {
    const data = exportData(state, nowMs);
    const today = dayKey(nowMs);
    let entry = null;
    for (let i = 0; i < data.length; ++i) if (data[i].day === today) entry = data[i];
    const apps = [];
    let total = 0;
    if (entry) {
        for (let i = 0; i < entry.apps.length; ++i) {
            const app = entry.apps[i];
            total += app.seconds;
            apps.push({
                id: app.id,
                seconds: app.seconds,
                limitMinutes: cfg && cfg.limits ? limitFor(cfg.limits, app.id) : 0
            });
        }
    }
    return {day: today, totalSeconds: total, apps: apps, week: weekTotals(data, nowMs)};
}

// ---------------------------------------------------------------------------
// Estado em memória

function breakCreate() {
    return {phase: "work", workMs: 0, leftMs: 0, cycle: 0, isLong: false, warned: false};
}

function createState(input, nowMs) {
    const clean = normalizeData(input, nowMs);
    return {
        days: toInternal(clean),
        lastMs: null,
        break: breakCreate(),
        alerts: {day: isFiniteNumber(nowMs) ? dayKey(nowMs) : "", daily: 0, apps: {}},
        lastPersistMs: null,
        savedJson: JSON.stringify(clean),
        dirty: false
    };
}

function cloneState(state) {
    const base = state && typeof state === "object" ? state : createState([], undefined);
    const alerts = base.alerts && typeof base.alerts === "object" ? base.alerts : {day: "", daily: 0, apps: {}};
    return {
        days: cloneDays(base.days),
        lastMs: base.lastMs === undefined ? null : base.lastMs,
        break: Object.assign(breakCreate(), base.break || {}),
        alerts: {day: alerts.day || "", daily: alerts.daily || 0, apps: Object.assign({}, alerts.apps || {})},
        lastPersistMs: base.lastPersistMs === undefined ? null : base.lastPersistMs,
        savedJson: typeof base.savedJson === "string" ? base.savedJson : "[]",
        dirty: base.dirty === true
    };
}

// Descarta dias fora da janela local de sete dias.
function pruneInternal(days, nowMs) {
    const windowKeys = dayKeys(nowMs, MAX_DAYS);
    const allowed = {};
    for (let i = 0; i < windowKeys.length; ++i) allowed["$" + windowKeys[i]] = true;
    let removed = false;
    for (let i = days.length - 1; i >= 0; --i) {
        if (allowed["$" + days[i].day] !== true) {
            days.splice(i, 1);
            removed = true;
        }
    }
    return removed;
}

function addUsage(days, day, id, deltaMs) {
    if (!isFiniteNumber(deltaMs) || deltaMs <= 0) return false;
    let entry = null;
    for (let i = 0; i < days.length; ++i) if (days[i].day === day) entry = days[i];
    if (!entry) {
        entry = {day: day, apps: []};
        days.push(entry);
        days.sort(function (a, b) { return a.day < b.day ? -1 : a.day > b.day ? 1 : 0; });
    }
    let app = null;
    for (let i = 0; i < entry.apps.length; ++i) if (entry.apps[i].id === id) app = entry.apps[i];
    if (!app) {
        if (entry.apps.length >= MAX_APPS) {
            let smallest = 0;
            for (let i = 1; i < entry.apps.length; ++i) {
                if (entry.apps[i].ms < entry.apps[smallest].ms) smallest = i;
            }
            if (entry.apps[smallest].ms >= deltaMs) return false;
            entry.apps.splice(smallest, 1);
        }
        app = {id: id, ms: 0};
        entry.apps.push(app);
    }
    let total = 0;
    for (let i = 0; i < entry.apps.length; ++i) total += entry.apps[i].ms;
    const room = MAX_DAY_SECONDS * 1000 - total;
    if (room <= 0) return false;
    const add = Math.min(deltaMs, room, MAX_DAY_SECONDS * 1000 - app.ms);
    if (add <= 0) return false;
    app.ms += add;
    return true;
}

function loadData(state, input, nowMs) {
    const clean = normalizeData(input, nowMs);
    const next = cloneState(state || createState([], nowMs));
    next.days = toInternal(clean);
    next.lastMs = null;
    next.alerts = {day: isFiniteNumber(nowMs) ? dayKey(nowMs) : "", daily: 0, apps: {}};
    next.lastPersistMs = null;
    next.savedJson = JSON.stringify(clean);
    next.dirty = false;
    return next;
}

function rebase(state) {
    const next = cloneState(state);
    next.lastMs = null;
    return next;
}

function resetTransient(state) {
    const next = cloneState(state);
    next.lastMs = null;
    next.break = breakCreate();
    next.alerts = {day: "", daily: 0, apps: {}};
    return next;
}

// ---------------------------------------------------------------------------
// Pausas

function advanceBreak(current, deltaMs, cfg, events) {
    const next = Object.assign(breakCreate(), current || {});
    let remaining = deltaMs;
    let guard = 0;
    while (remaining > 0 && guard < 32) {
        guard += 1;
        if (next.phase === "work") {
            const total = cfg.breakInterval * MINUTE_MS;
            const warnMs = cfg.breakWarning * 1000;
            const leftBefore = Math.max(0, total - next.workMs);
            if (remaining < leftBefore) {
                next.workMs += remaining;
                remaining = 0;
                const left = total - next.workMs;
                if (warnMs > 0 && !next.warned && left <= warnMs) {
                    next.warned = true;
                    events.push({kind: "break-warning", seconds: Math.max(1, Math.ceil(left / 1000))});
                }
            } else {
                remaining -= leftBefore;
                next.workMs = 0;
                next.warned = false;
                next.cycle += 1;
                next.isLong = (next.cycle % cfg.breakEvery) === 0;
                const minutes = next.isLong ? cfg.breakLong : cfg.breakDuration;
                next.phase = "break";
                next.leftMs = minutes * MINUTE_MS;
                events.push({kind: "break-start", long: next.isLong, minutes: minutes});
            }
        } else if (next.phase === "break") {
            if (remaining < next.leftMs) {
                next.leftMs -= remaining;
                remaining = 0;
            } else {
                remaining -= next.leftMs;
                next.leftMs = 0;
                next.phase = "work";
                next.workMs = 0;
                next.isLong = false;
                next.warned = false;
            }
        } else {
            // "snooze": ao terminar, a pausa pendente recomeça inteira.
            if (remaining < next.leftMs) {
                next.leftMs -= remaining;
                remaining = 0;
            } else {
                remaining -= next.leftMs;
                next.leftMs = 0;
                const minutes = next.isLong ? cfg.breakLong : cfg.breakDuration;
                next.phase = "break";
                next.leftMs = minutes * MINUTE_MS;
                next.workMs = 0;
                next.warned = false;
                events.push({kind: "break-start", long: next.isLong, minutes: minutes});
            }
        }
    }
    return next;
}

function snoozeBreak(state, cfg) {
    if (!state || !cfg || cfg.breakSnooze !== true) return {state: state, changed: false};
    if (!state.break || state.break.phase !== "break") return {state: state, changed: false};
    const next = cloneState(state);
    next.break.phase = "snooze";
    next.break.leftMs = SNOOZE_MS;
    next.break.warned = true;
    return {state: next, changed: true};
}

function skipBreak(state, cfg) {
    if (!state || !cfg || cfg.breakSkip !== true) return {state: state, changed: false};
    if (!state.break || state.break.phase !== "break") return {state: state, changed: false};
    const next = cloneState(state);
    next.break.phase = "work";
    next.break.workMs = 0;
    next.break.leftMs = 0;
    next.break.isLong = false;
    next.break.warned = false;
    return {state: next, changed: true};
}

function breakStatus(state, cfg) {
    const active = !!(cfg && cfg.breaks);
    const b = state && state.break ? state.break : breakCreate();
    if (!active) {
        return {
            enabled: false, phase: "off", active: false, snoozed: false, long: false,
            remainingSeconds: 0, remainingMs: 0, warning: false,
            cycle: 0, cycleNumber: 1,
            every: cfg ? cfg.breakEvery : DEFAULTS.breakEvery,
            intervalMinutes: cfg ? cfg.breakInterval : DEFAULTS.breakInterval,
            durationMinutes: cfg ? cfg.breakDuration : DEFAULTS.breakDuration,
            longMinutes: cfg ? cfg.breakLong : DEFAULTS.breakLong,
            canSnooze: false, canSkip: false
        };
    }
    const remainingMs = b.phase === "work"
        ? Math.max(0, cfg.breakInterval * MINUTE_MS - b.workMs)
        : Math.max(0, b.leftMs);
    return {
        enabled: true,
        phase: b.phase,
        active: b.phase === "break",
        snoozed: b.phase === "snooze",
        long: b.isLong === true,
        remainingSeconds: Math.ceil(remainingMs / 1000),
        remainingMs: remainingMs,
        warning: b.phase === "work" && cfg.breakWarning > 0 && remainingMs <= cfg.breakWarning * 1000,
        cycle: b.cycle,
        cycleNumber: (b.cycle % cfg.breakEvery) + 1,
        every: cfg.breakEvery,
        intervalMinutes: cfg.breakInterval,
        durationMinutes: cfg.breakDuration,
        longMinutes: cfg.breakLong,
        canSnooze: b.phase === "break" && cfg.breakSnooze === true,
        canSkip: b.phase === "break" && cfg.breakSkip === true
    };
}

// ---------------------------------------------------------------------------
// Limites e alertas

function checkLimits(next, nowMs, cfg, events) {
    const today = dayKey(nowMs);
    if (!next.alerts || next.alerts.day !== today) {
        next.alerts = {day: today, daily: 0, apps: {}};
    }
    const alerts = next.alerts;
    let dayTotal = 0;
    let byApp = {};
    for (let i = 0; i < next.days.length; ++i) {
        const entry = next.days[i];
        if (entry.day !== today) continue;
        for (let j = 0; j < entry.apps.length; ++j) {
            const app = entry.apps[j];
            const seconds = Math.floor(app.ms / 1000);
            dayTotal += seconds;
            const key = "$" + app.id.toLowerCase();
            const row = byApp[key] || (byApp[key] = {id: app.id, seconds: 0});
            row.seconds += seconds;
        }
    }
    if (cfg.dailyMinutes > 0) {
        if (alerts.daily !== cfg.dailyMinutes && dayTotal >= cfg.dailyMinutes * 60) {
            alerts.daily = cfg.dailyMinutes;
            events.push({kind: "limit-daily", minutes: cfg.dailyMinutes, seconds: dayTotal});
        } else if (alerts.daily !== 0 && alerts.daily !== cfg.dailyMinutes) {
            alerts.daily = 0;
        }
    } else {
        alerts.daily = 0;
    }
    const limits = Array.isArray(cfg.limits) ? cfg.limits : [];
    for (let i = 0; i < limits.length; ++i) {
        const limit = limits[i];
        const key = "$" + String(limit.id).toLowerCase();
        const row = byApp[key];
        const seconds = row ? row.seconds : 0;
        const latched = alerts.apps[key];
        if (seconds >= limit.minutes * 60) {
            if (latched !== limit.minutes) {
                alerts.apps[key] = limit.minutes;
                events.push({kind: "limit-app", id: limit.id, minutes: limit.minutes, seconds: seconds});
            }
        } else if (latched !== undefined) {
            delete alerts.apps[key];
        }
    }
}

// ---------------------------------------------------------------------------
// Amostra de um segundo (ou intervalo curto) e persistência limitada

function tick(state, sample, cfg) {
    const empty = {state: state, events: [], persist: null};
    if (!state || !cfg || !sample) return empty;
    const now = Number(sample.now);
    if (!isFiniteNumber(now)) return empty;
    const next = cloneState(state);
    const events = [];
    pruneInternal(next.days, now);
    if (!cfg.breaks) next.break = breakCreate();
    const id = cleanId(sample.appId);
    const tracked = !!id && !isIgnored(cfg.ignore, id);
    if (tracked) {
        if (next.lastMs === null || !isFiniteNumber(next.lastMs) || now < next.lastMs) {
            next.lastMs = now;
        } else {
            const delta = now - next.lastMs;
            next.lastMs = now;
            if (delta > 0 && delta <= MAX_GAP_MS) {
                addUsage(next.days, dayKey(now), id, delta);
                if (cfg.breaks) {
                    const meeting = cfg.breakMeetings && (sample.mic === true || sample.sharing === true);
                    const fullscreen = sample.fullscreen === true && cfg.breakFullscreen;
                    if (sample.paused !== true && !meeting && !fullscreen) {
                        next.break = advanceBreak(next.break, delta, cfg, events);
                    }
                }
            }
        }
        checkLimits(next, now, cfg, events);
    } else {
        next.lastMs = null;
    }
    const data = exportData(next, now);
    const json = JSON.stringify(data);
    next.dirty = json !== next.savedJson;
    let persist = null;
    if (next.dirty && (next.lastPersistMs === null || !isFiniteNumber(next.lastPersistMs) ||
            now < next.lastPersistMs || now - next.lastPersistMs >= PERSIST_MS)) {
        next.lastPersistMs = now;
        next.savedJson = json;
        next.dirty = false;
        persist = data;
    }
    return {state: next, events: events, persist: persist};
}

function flush(state, nowMs) {
    if (!state) return {state: state, data: null};
    const data = exportData(state, nowMs);
    const json = JSON.stringify(data);
    const next = cloneState(state);
    next.lastPersistMs = isFiniteNumber(nowMs) ? nowMs : next.lastPersistMs;
    next.savedJson = json;
    next.dirty = false;
    return {state: next, data: data};
}

// Ação explícita: zera histórico, contadores de pausa e travas de alerta.
function resetData(state, nowMs) {
    const clean = [];
    const next = createState(clean, nowMs);
    next.lastPersistMs = isFiniteNumber(nowMs) ? nowMs : null;
    next.savedJson = "[]";
    next.dirty = false;
    return {state: next, data: clean};
}

function clockText(totalSeconds) {
    let total = Number(totalSeconds);
    if (!isFiniteNumber(total) || total < 0) total = 0;
    total = Math.floor(total);
    const h = Math.floor(total / 3600);
    const m = Math.floor(total / 60) % 60;
    const s = total % 60;
    return h > 0 ? h + ":" + pad2(m) + ":" + pad2(s) : pad2(m) + ":" + pad2(s);
}

function durationParts(seconds) {
    let total = Number(seconds);
    if (!isFiniteNumber(total) || total < 0) total = 0;
    total = Math.floor(total);
    return {hours: Math.floor(total / 3600), minutes: Math.floor(total / 60) % 60, seconds: total % 60};
}
