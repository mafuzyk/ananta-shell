// Regras puras de tempo para o Timekeeper: cronômetro com voltas, contagem
// regressiva, Pomodoro e alarmes semanais locais. Nenhuma função lê o relógio
// sozinha: quem chama informa o instante em milissegundos (Date.now()).

var MINUTE_MS = 60000;
var MAX_LAPS = 50;
var MAX_ALARMS = 32;
var MAX_SEEN = 512;
var ALARM_MAX_LENGTH = 16;
var CATCHUP_MS = 2 * 60000;
var COUNTDOWN_MIN_MS = 1000;
var COUNTDOWN_MAX_MS = 24 * 60 * 60 * 1000;
var POMODORO_LONG_EVERY = 4;
var ALARM_RE = /^([01]\d|2[0-3]):([0-5]\d):([01]):([01]{7})$/;

function integer(value, fallback) {
    const n = Number(value);
    return Number.isFinite(n) ? Math.round(n) : fallback;
}

function boundedMinutes(value, fallback, min, max) {
    const lo = integer(min, 0);
    const hi = Math.max(lo, integer(max, lo));
    const base = Math.max(lo, Math.min(hi, integer(fallback, lo)));
    const n = integer(value, base);
    return Math.max(lo, Math.min(hi, n));
}

function pad2(value) {
    return value < 10 ? "0" + value : String(value);
}

// ---------------------------------------------------------------------------
// Formatação e relógio local

function formatSeconds(seconds) {
    let total = Number(seconds);
    if (!Number.isFinite(total) || total < 0) total = 0;
    total = Math.floor(total);
    const h = Math.floor(total / 3600);
    const m = Math.floor(total / 60) % 60;
    const s = total % 60;
    return h > 0 ? h + ":" + pad2(m) + ":" + pad2(s) : pad2(m) + ":" + pad2(s);
}

// Cronômetro: arredonda para baixo (só mostra o segundo completo).
function formatElapsed(ms) {
    const value = Number(ms);
    return formatSeconds(Number.isFinite(value) && value > 0 ? Math.floor(value / 1000) : 0);
}

// Contagem/Pomodoro: arredonda para cima (00:01 até o instante final).
function formatRemaining(ms) {
    const value = Number(ms);
    return formatSeconds(Number.isFinite(value) && value > 0 ? Math.ceil(value / 1000) : 0);
}

function formatTimeOfDay(minutes) {
    const m = integer(minutes, -1);
    if (m < 0 || m >= 1440) return "--:--";
    return pad2(Math.floor(m / 60)) + ":" + pad2(m % 60);
}

function parseTimeOfDay(text) {
    if (typeof text !== "string") return -1;
    const match = /^([01]?\d|2[0-3]):([0-5]\d)$/.exec(text.trim());
    if (!match) return -1;
    return Number(match[1]) * 60 + Number(match[2]);
}

// ---------------------------------------------------------------------------
// Cronômetro

function stopwatchCreate() {
    return {running: false, startedAt: 0, elapsed: 0, laps: []};
}

function normalizeStopwatch(state) {
    if (!state || typeof state !== "object") return stopwatchCreate();
    const laps = [];
    if (Array.isArray(state.laps)) {
        for (const lap of state.laps) {
            if (!lap || typeof lap !== "object") continue;
            const total = Number(lap.total);
            const split = Number(lap.split);
            if (Number.isFinite(total) && total >= 0 && Number.isFinite(split) && split > 0)
                laps.push({total: total, split: split});
        }
    }
    const elapsed = Number(state.elapsed);
    const started = Number(state.startedAt);
    return {
        running: state.running === true,
        startedAt: state.running === true && Number.isFinite(started) ? started : 0,
        elapsed: Number.isFinite(elapsed) && elapsed > 0 ? elapsed : 0,
        laps: laps.slice(-MAX_LAPS)
    };
}

function stopwatchElapsed(state, now) {
    if (!state || typeof state !== "object") return 0;
    const base = Number.isFinite(state.elapsed) && state.elapsed > 0 ? state.elapsed : 0;
    if (state.running !== true) return base;
    const start = Number.isFinite(state.startedAt) ? state.startedAt : 0;
    const t = Number.isFinite(now) ? now : start;
    // Um salto para trás no relógio nunca diminui o tempo já contado.
    return base + Math.max(0, t - start);
}

function stopwatchStart(state, now) {
    const s = normalizeStopwatch(state);
    if (s.running) return s;
    return {
        running: true,
        startedAt: Number.isFinite(now) ? now : 0,
        elapsed: s.elapsed,
        laps: s.laps
    };
}

function stopwatchPause(state, now) {
    const s = normalizeStopwatch(state);
    if (!s.running) return s;
    return {
        running: false,
        startedAt: 0,
        elapsed: stopwatchElapsed(s, now),
        laps: s.laps
    };
}

function stopwatchToggle(state, now) {
    return state && state.running === true ? stopwatchPause(state, now) : stopwatchStart(state, now);
}

function stopwatchLap(state, now) {
    const s = normalizeStopwatch(state);
    if (!s.running) return s;
    const total = stopwatchElapsed(s, now);
    const last = s.laps.length ? s.laps[s.laps.length - 1].total : 0;
    if (total <= last) return s;
    const laps = s.laps.concat([{total: total, split: total - last}]).slice(-MAX_LAPS);
    return {running: true, startedAt: s.startedAt, elapsed: s.elapsed, laps: laps};
}

function stopwatchReset() {
    return stopwatchCreate();
}

// ---------------------------------------------------------------------------
// Contagem regressiva

function positiveDuration(value, fallback) {
    const f = Number(fallback);
    const base = Number.isFinite(f) && f > 0 ? f : 5 * MINUTE_MS;
    const n = Number(value);
    const chosen = Number.isFinite(n) && n > 0 ? n : base;
    return Math.max(COUNTDOWN_MIN_MS, Math.min(COUNTDOWN_MAX_MS, Math.round(chosen)));
}

function countdownCreate(durationMs) {
    const duration = positiveDuration(durationMs, 5 * MINUTE_MS);
    return {duration: duration, remaining: duration, endsAt: 0, running: false, done: false};
}

function countdownSetDuration(state, durationMs) {
    const fallback = state && Number.isFinite(state.duration) && state.duration > 0
        ? state.duration : 5 * MINUTE_MS;
    const duration = positiveDuration(durationMs, fallback);
    return {duration: duration, remaining: duration, endsAt: 0, running: false, done: false};
}

function countdownRemaining(state, now) {
    if (!state || typeof state !== "object") return 0;
    if (state.running === true) {
        const end = Number.isFinite(state.endsAt) ? state.endsAt : 0;
        const t = Number.isFinite(now) ? now : end;
        return Math.max(0, end - t);
    }
    return Number.isFinite(state.remaining) && state.remaining > 0 ? state.remaining : 0;
}

function countdownStart(state, now) {
    const s = state && typeof state === "object" ? state : countdownCreate();
    if (s.running === true) return s;
    const duration = positiveDuration(s.duration, 5 * MINUTE_MS);
    const rem = Number.isFinite(s.remaining) ? Math.max(0, Math.min(duration, s.remaining)) : duration;
    const fresh = s.done === true || rem <= 0;
    const remaining = fresh ? duration : rem;
    const t = Number.isFinite(now) ? now : 0;
    return {
        duration: duration,
        remaining: remaining,
        endsAt: t + remaining,
        running: true,
        done: false
    };
}

function countdownPause(state, now) {
    if (!state || state.running !== true) return state;
    const duration = positiveDuration(state.duration, 5 * MINUTE_MS);
    return {
        duration: duration,
        remaining: countdownRemaining(state, now),
        endsAt: 0,
        running: false,
        done: false
    };
}

function countdownToggle(state, now) {
    return state && state.running === true ? countdownPause(state, now) : countdownStart(state, now);
}

function countdownReset(state) {
    return countdownSetDuration(state, state && state.duration);
}

// Ao vencer, o estado muda uma única vez para done=true e running=false.
// Chamadas seguintes devolvem o mesmo objeto, então não há alarme duplicado.
function countdownAdvance(state, now) {
    if (!state || state.running !== true || state.done === true) return state;
    const end = Number.isFinite(state.endsAt) ? state.endsAt : 0;
    if (!Number.isFinite(now) || now < end) return state;
    const duration = positiveDuration(state.duration, 5 * MINUTE_MS);
    return {duration: duration, remaining: 0, endsAt: 0, running: false, done: true};
}

// ---------------------------------------------------------------------------
// Pomodoro

function pomodoroDuration(config, phase) {
    const c = config && typeof config === "object" ? config : {};
    if (phase === "long") return boundedMinutes(c.longBreakMinutes, 15, 1, 120) * MINUTE_MS;
    if (phase === "short") return boundedMinutes(c.breakMinutes, 5, 1, 60) * MINUTE_MS;
    return boundedMinutes(c.focusMinutes, 25, 1, 180) * MINUTE_MS;
}

function normalizePhase(phase) {
    return phase === "short" || phase === "long" ? phase : "focus";
}

function normalizeCycle(cycle) {
    return Math.max(0, Math.min(POMODORO_LONG_EVERY - 1, integer(cycle, 0)));
}

function pomodoroReset(config, phase, cycle) {
    const p = normalizePhase(phase);
    const c = normalizeCycle(cycle);
    const duration = pomodoroDuration(config, p);
    return {phase: p, duration: duration, remaining: duration, endsAt: 0, running: false, done: false, cycle: c};
}

function pomodoroCreate(config) {
    return pomodoroReset(config, "focus", 0);
}

function pomodoroRemaining(state, now) {
    if (!state || typeof state !== "object") return 0;
    if (state.running === true) {
        const end = Number.isFinite(state.endsAt) ? state.endsAt : 0;
        const t = Number.isFinite(now) ? now : end;
        return Math.max(0, end - t);
    }
    return Number.isFinite(state.remaining) && state.remaining > 0 ? state.remaining : 0;
}

function pomodoroStart(state, config, now) {
    const s = state && typeof state === "object" ? state : pomodoroCreate(config);
    if (s.running === true) return s;
    const phase = normalizePhase(s.phase);
    const cycle = normalizeCycle(s.cycle);
    const duration = pomodoroDuration(config, phase);
    const rem = Number.isFinite(s.remaining) ? Math.max(0, Math.min(duration, s.remaining)) : duration;
    const fresh = s.done === true || rem <= 0 || s.duration !== duration;
    const remaining = fresh ? duration : rem;
    const t = Number.isFinite(now) ? now : 0;
    return {
        phase: phase,
        duration: duration,
        remaining: remaining,
        endsAt: t + remaining,
        running: true,
        done: false,
        cycle: cycle
    };
}

function pomodoroPause(state, now) {
    if (!state || state.running !== true) return state;
    return {
        phase: normalizePhase(state.phase),
        duration: positiveDuration(state.duration, 5 * MINUTE_MS),
        remaining: pomodoroRemaining(state, now),
        endsAt: 0,
        running: false,
        done: false,
        cycle: normalizeCycle(state.cycle)
    };
}

function pomodoroToggle(state, config, now) {
    return state && state.running === true ? pomodoroPause(state, now) : pomodoroStart(state, config, now);
}

// Foco 1..3 -> pausa curta; foco 4 -> pausa longa; pausa -> foco.
function pomodoroNextPhase(phase, cycle) {
    const p = normalizePhase(phase);
    const c = normalizeCycle(cycle);
    if (p === "focus") {
        const next = (c + 1) % POMODORO_LONG_EVERY;
        return {phase: next === 0 ? "long" : "short", cycle: next};
    }
    return {phase: "focus", cycle: c};
}

function pomodoroAdvance(state, config, now) {
    if (!state || state.running !== true || state.done === true) return state;
    const end = Number.isFinite(state.endsAt) ? state.endsAt : 0;
    if (!Number.isFinite(now) || now < end) return state;
    const next = pomodoroNextPhase(state.phase, state.cycle);
    const reset = pomodoroReset(config, next.phase, next.cycle);
    return {
        phase: reset.phase,
        duration: reset.duration,
        remaining: reset.remaining,
        endsAt: 0,
        running: false,
        done: true,
        cycle: reset.cycle
    };
}

function pomodoroSkip(state, config) {
    const s = state && typeof state === "object" ? state : pomodoroCreate(config);
    const next = pomodoroNextPhase(s.phase, s.cycle);
    return pomodoroReset(config, next.phase, next.cycle);
}

// ---------------------------------------------------------------------------
// Alarmes semanais locais
// Formato persistido: "HH:MM:E:DDDDDDD"
//   E = 1 ativo / 0 desativado
//   D = segunda, terça, quarta, quinta, sexta, sábado, domingo (1/0)
// Exemplo: "07:30:1:1111100" = seg–sex às 07:30. 15 caracteres, sem vírgulas.

function alarmString(minutes, enabled, days) {
    const value = Number(minutes);
    if (!Number.isFinite(value)) return "";
    const total = ((Math.round(value) % 1440) + 1440) % 1440;
    let mask = "";
    if (typeof days === "string") {
        mask = days;
    } else if (Array.isArray(days)) {
        for (let i = 0; i < 7; ++i) mask += days[i] ? "1" : "0";
    } else {
        mask = "0000000";
    }
    if (!/^[01]{7}$/.test(mask)) return "";
    return pad2(Math.floor(total / 60)) + ":" + pad2(total % 60) + ":" +
        (enabled ? "1" : "0") + ":" + mask;
}

function parseAlarm(text) {
    if (typeof text !== "string" || text.length > ALARM_MAX_LENGTH) return null;
    const match = ALARM_RE.exec(text);
    if (!match) return null;
    const days = [];
    for (let i = 0; i < 7; ++i) days.push(match[4].charAt(i) === "1");
    return {
        time: match[1] + ":" + match[2],
        minutes: Number(match[1]) * 60 + Number(match[2]),
        enabled: match[3] === "1",
        days: days,
        mask: match[4],
        text: match[1] + ":" + match[2] + ":" + match[3] + ":" + match[4]
    };
}

function normalizeAlarms(list) {
    if (!Array.isArray(list)) return [];
    const out = [];
    const seen = {};
    for (let i = 0; i < list.length && out.length < MAX_ALARMS; ++i) {
        const parsed = parseAlarm(list[i]);
        if (!parsed || seen[parsed.text]) continue;
        seen[parsed.text] = true;
        out.push(parsed.text);
    }
    return out;
}

function enabledAlarmObjects(alarms) {
    const out = [];
    if (!Array.isArray(alarms)) return out;
    for (let i = 0; i < alarms.length; ++i) {
        const parsed = parseAlarm(alarms[i]);
        if (!parsed || !parsed.enabled) continue;
        if (!parsed.days.some(day => day)) continue;
        out.push(parsed);
    }
    return out;
}

function weekdayIndex(date) {
    return (date.getDay() + 6) % 7; // segunda = 0 ... domingo = 6
}

function localDayKey(date) {
    return String(date.getFullYear()).padStart(4, "0") + "-" +
        pad2(date.getMonth() + 1) + "-" + pad2(date.getDate());
}

function localTimeKey(date) {
    return pad2(date.getHours()) + ":" + pad2(date.getMinutes());
}

function localMinuteStart(now) {
    const date = new Date(now);
    date.setSeconds(0, 0);
    return date.getTime();
}

function nextMinuteStart(ms) {
    const date = new Date(ms);
    date.setMinutes(date.getMinutes() + 1);
    return date.getTime();
}

function alarmsDue(alarms, now) {
    const t = Number(now);
    if (!Number.isFinite(t)) return [];
    const list = enabledAlarmObjects(alarms);
    if (!list.length) return [];
    const date = new Date(t);
    const weekday = weekdayIndex(date);
    const minutes = date.getHours() * 60 + date.getMinutes();
    const due = [];
    for (const alarm of list) {
        if (alarm.days[weekday] && alarm.minutes === minutes) due.push(alarm);
    }
    return due;
}

// Próxima ocorrência estritamente depois de "now", ou null.
function nextAlarm(alarms, now) {
    const t = Number(now);
    if (!Number.isFinite(t)) return null;
    const list = enabledAlarmObjects(alarms);
    if (!list.length) return null;
    const base = new Date(t);
    const year = base.getFullYear();
    const month = base.getMonth();
    const day = base.getDate();
    let best = null;
    for (const alarm of list) {
        const hour = Math.floor(alarm.minutes / 60);
        const minute = alarm.minutes % 60;
        for (let offset = 0; offset <= 7; ++offset) {
            const candidate = new Date(year, month, day + offset, hour, minute, 0, 0);
            if (candidate.getTime() <= t) continue;
            // Um horário inexistente (mudança de horário) é pulado nesse dia.
            if (candidate.getHours() !== hour || candidate.getMinutes() !== minute) continue;
            const weekday = weekdayIndex(candidate);
            if (!alarm.days[weekday]) continue;
            if (best === null || candidate.getTime() < best) best = candidate.getTime();
            break;
        }
    }
    return best;
}

function alarmsCreate() {
    return {last: 0, seq: 1, seen: {}};
}

// Verifica o minuto local atual; se o tick anterior foi há no máximo 2 min,
// cobre também os minutos atravessados. Cada ocorrência (data local + HH:MM)
// é registrada em "seen", então ticks repetidos ou um salto para trás no
// relógio não repetem o mesmo alarme.
function alarmsTick(state, alarms, now) {
    const previous = state && typeof state === "object" ? state : alarmsCreate();
    const t = Number(now);
    if (!Number.isFinite(t)) return {state: previous, hits: []};
    const list = enabledAlarmObjects(alarms);
    const seenIn = previous.seen && typeof previous.seen === "object" && !Array.isArray(previous.seen)
        ? previous.seen : {};
    let seen = seenIn;
    let copied = false;
    let seq = Number.isFinite(previous.seq) && previous.seq > 0 ? previous.seq : 1;
    const hits = [];
    if (list.length) {
        const last = Number.isFinite(previous.last) ? previous.last : 0;
        const currentStart = localMinuteStart(t);
        const targets = [];
        if (last > 0 && t > last && t - last <= CATCHUP_MS) {
            let cursor = nextMinuteStart(localMinuteStart(last));
            let guard = 0;
            while (cursor < currentStart && guard < 8) {
                targets.push(cursor);
                cursor = nextMinuteStart(cursor);
                guard += 1;
            }
        }
        targets.push(currentStart);
        for (const target of targets) {
            const date = new Date(target);
            const weekday = weekdayIndex(date);
            const minutes = date.getHours() * 60 + date.getMinutes();
            const key = localDayKey(date) + "T" + localTimeKey(date);
            if (Object.prototype.hasOwnProperty.call(seen, key)) continue;
            let hit = null;
            for (const alarm of list) {
                if (alarm.days[weekday] && alarm.minutes === minutes) {
                    hit = alarm;
                    break;
                }
            }
            if (!hit) continue;
            if (!copied) {
                seen = Object.assign({}, seenIn);
                copied = true;
            }
            seen[key] = seq++;
            hits.push(hit);
        }
    }
    if (copied) {
        const keys = Object.keys(seen);
        if (keys.length > MAX_SEEN) {
            keys.sort((a, b) => seen[a] - seen[b]);
            const remove = keys.length - MAX_SEEN;
            for (let i = 0; i < remove; ++i) delete seen[keys[i]];
        }
    }
    return {state: {last: t, seq: seq, seen: seen}, hits: hits};
}
