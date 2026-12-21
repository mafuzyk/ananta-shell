// Pure routing and safety decisions for the opt-in daily Hyprland session.
// Imported by DailyShortcuts.qml as `Routes`. No Qt, DOM, network, filesystem,
// process or timer access lives here; tests pass a plain fake tools object.

var APPID = "quickshell"

// Legacy end4 global-shortcut names. Only names with a real Ananta action
// are registered; the compositor still owns every user key binding.
var SHORTCUTS = [
    { name: "overviewClipboardToggle", label: "Histórico da área de transferência" },
    { name: "overviewWorkspacesToggle", label: "Visão geral das janelas" },
    { name: "overviewEmojiToggle", label: "Buscar emojis" },
    { name: "settingsToggle", label: "Ajustes" },
    { name: "sidebarLeftToggle", label: "Controles rápidos" },
    { name: "sidebarRightToggle", label: "Notificações" },
    { name: "sessionToggle", label: "Menu de energia" },
    { name: "mediaControlsToggle", label: "Controles de mídia" },
    { name: "regionScreenshot", label: "Capturar região da tela" },
    { name: "regionRecord", label: "Gravar a tela" },
    { name: "wallpaperSelectorToggle", label: "Escolher papel de parede" },
    { name: "wallpaperSelectorRandom", label: "Papel de parede aleatório" },
    { name: "toggleLightDark", label: "Alternar tema claro e escuro" },
    { name: "panelFamilyCycle", label: "Alternar formato da barra" },
    { name: "lock", label: "Bloquear a tela" },
    { name: "barToggle", label: "Mostrar ou ocultar a barra" },
    { name: "overlayToggle", label: "Visão geral da shell" },
    { name: "cheatsheetToggle", label: "Atalhos do Hyprland" },
    { name: "launcherToggle", label: "Abrir lançador" }
]

// Public model for the Instantiator (lowercase alias kept as the QML contract).
var shortcuts = SHORTCUTS

function specFor(name) {
    for (var i = 0; i < SHORTCUTS.length; ++i)
        if (SHORTCUTS[i].name === name) return SHORTCUTS[i]
    return null
}

// Registration gate: strictly the explicit daily flag from the host. It is
// deliberately independent from the trigger gate below, which is rechecked
// on every activation and before deferred work.
function registered(tools) {
    if (!tools || typeof tools !== "object") return false
    var host = tools.host
    return !!host && typeof host === "object" && host.hyprlandDaily === true
}

function blockedReason(tools) {
    if (!tools || typeof tools !== "object") return "tools"
    var host = tools.host
    if (!host || typeof host !== "object") return "host"
    if (host.hyprlandDaily !== true) return "daily"
    var context = host.compositor
    if (!context || typeof context !== "object" || context.identityValid !== true) return "identity"
    var guard = host.guard
    if (!guard || typeof guard !== "object") return "guard"
    if (guard.locked) return "locked"
    if (guard.secure) return "secure"
    if (tools.recording) return "recording"
    if (tools.page === "lock-preview" || tools.presented === "lock-preview") return "lock-preview"
    return ""
}

function allowed(tools) {
    return blockedReason(tools) === ""
}

function actionEffect(key) {
    return { kind: "action", key: key, pointer: false }
}

function done(name, effects) {
    return { ok: true, name: name, effects: effects, applied: false }
}

function toggle(tools, name, page, actionKey) {
    return done(name, [tools.page === page ? { kind: "dismiss" } : actionEffect(actionKey)])
}

// Settings and the shortcut editor share the expanded shell window. Closing
// only clears expanded: pages, the Hyprland draft and an unsaved note survive.
function toggleSettings(tools, name, actionKey) {
    if (tools.host.folderDialog === true) return { ok: false, reason: "dialog", name: name }
    if (tools.host.expanded === true) return done(name, [{ kind: "expanded", value: false }])
    return done(name, [actionEffect(actionKey)])
}

function planTheme(tools, name) {
    var prefs = tools.prefs
    if (!prefs || typeof prefs !== "object" ||
            typeof prefs.darkFor !== "function" || typeof prefs.setOption !== "function")
        return { ok: false, reason: "unavailable", name: name }
    var dark
    try { dark = prefs.darkFor(prefs.barTheme) === true } catch (e) {
        return { ok: false, reason: "unavailable", name: name }
    }
    return done(name, [{ kind: "theme", key: "settingsTone", value: dark ? "light" : "dark" }])
}

// Pure decision for one activation. Returns the effect list without mutating
// the tools object; trigger() applies exactly those effects.
function plan(tools, name) {
    var id = typeof name === "string" ? name : String(name === undefined || name === null ? "" : name)
    var reason = blockedReason(tools)
    if (reason) return { ok: false, reason: reason, name: id }
    if (!specFor(id)) return { ok: false, reason: "unknown", name: id }
    var host = tools.host
    switch (id) {
    case "overviewClipboardToggle":
        return toggle(tools, id, "clipboard", "clipboard")
    case "overviewWorkspacesToggle":
        return done(id, [tools.page === "menu" && tools.menuView === "SpaceLauncher" ?
            { kind: "dismiss" } : actionEffect("workspace-overview")])
    case "overviewEmojiToggle":
        if (tools.page === "search") return done(id, [{ kind: "dismiss" }])
        var emoji = done(id, [actionEffect("search")])
        emoji.defer = "emoji"
        return emoji
    case "settingsToggle":
        return toggleSettings(tools, id, "settings")
    case "sidebarLeftToggle":
        return toggle(tools, id, "controls", "controls")
    case "sidebarRightToggle":
        return toggle(tools, id, "notices", "notices")
    case "sessionToggle":
        return toggle(tools, id, "power-menu", "power-menu")
    case "mediaControlsToggle":
        if (tools.page === "dashboard" && tools.dashboard && tools.dashboard.tab === "music")
            return done(id, [{ kind: "dismiss" }])
        return done(id, [actionEffect("now")])
    case "regionScreenshot":
        return done(id, [actionEffect("region")])
    case "regionRecord":
        return done(id, [actionEffect("record-screen")])
    case "wallpaperSelectorToggle":
        return toggle(tools, id, "wallpaper", "wallpaper")
    case "wallpaperSelectorRandom":
        return done(id, [actionEffect("wallpaper-random")])
    case "toggleLightDark":
        return planTheme(tools, id)
    case "panelFamilyCycle":
        return done(id, [actionEffect("bar-style-cycle")])
    case "lock":
        if (!tools.services || typeof tools.services.requestLock !== "function")
            return { ok: false, reason: "unavailable", name: id }
        return done(id, [{ kind: "lock" }])
    case "barToggle":
        return done(id, [actionEffect("bar")])
    case "overlayToggle":
        return toggle(tools, id, "dashboard", "dashboard")
    case "cheatsheetToggle":
        return toggleSettings(tools, id, "keys")
    case "launcherToggle":
        if (tools.page === "menu" || tools.page === "search")
            return done(id, [{ kind: "dismiss" }])
        return done(id, [actionEffect("menu")])
    default:
        return { ok: false, reason: "unknown", name: id }
    }
}

function executeEffect(tools, effect) {
    if (!allowed(tools)) return false
    try {
        switch (effect.kind) {
        case "action":
            if (typeof tools.action !== "function") return false
            tools.action(effect.key, false)
            return true
        case "dismiss":
            if (typeof tools.dismiss !== "function") return false
            tools.dismiss()
            return true
        case "expanded":
            if (!tools.host || typeof tools.host !== "object") return false
            tools.host.expanded = effect.value === true
            return true
        case "theme":
            if (!tools.prefs || typeof tools.prefs.setOption !== "function") return false
            tools.prefs.setOption(effect.key, effect.value)
            return true
        case "lock":
            if (!tools.services || typeof tools.services.requestLock !== "function") return false
            tools.services.requestLock()
            return true
        default:
            return false
        }
    } catch (e) {
        return false
    }
}

// Validate, apply and return the plan. Deferred work (emoji query) is only a
// marker; the QML owner calls armEmoji() after the launcher is presented.
function trigger(tools, name) {
    var result = plan(tools, name)
    if (!result.ok) return result
    var effects = result.effects || []
    var applied = 0
    for (var i = 0; i < effects.length; ++i) {
        if (!executeEffect(tools, effects[i])) {
            return { ok: false, reason: "unavailable", name: result.name, effects: effects, applied: applied }
        }
        ++applied
    }
    result.applied = applied
    return result
}

// Set the launcher query prefix after presentation. The caller may retry a
// few event-loop turns; the gate is checked again on every attempt.
function armEmoji(tools) {
    if (!allowed(tools)) return false
    if (tools.page !== "search") return false
    var menu = tools.currentMenu
    if (!menu || typeof menu !== "object" || typeof menu.query !== "string") return false
    try { menu.query = ":" } catch (e) { return false }
    return menu.query === ":"
}

// IPC target "search": Super-style launcher toggle.
function toggleSearch(tools) {
    var reason = blockedReason(tools)
    if (reason) return { ok: false, reason: reason, name: "search.toggle" }
    if (tools.page === "menu" || tools.page === "search") {
        var closed = executeEffect(tools, { kind: "dismiss" })
        return closed ? { ok: true, name: "search.toggle", effects: [{ kind: "dismiss" }] }
            : { ok: false, reason: "unavailable", name: "search.toggle" }
    }
    var opened = executeEffect(tools, actionEffect("menu"))
    return opened ? { ok: true, name: "search.toggle", effects: [actionEffect("menu")] }
        : { ok: false, reason: "unavailable", name: "search.toggle" }
}

// IPC target "brightness": reuse the existing Ananta brightness actions.
function brightness(tools, direction) {
    var reason = blockedReason(tools)
    if (reason) return { ok: false, reason: reason, name: "brightness" }
    if (direction !== "increment" && direction !== "decrement")
        return { ok: false, reason: "unknown", name: "brightness" }
    var key = direction === "increment" ? "brightness-up" : "brightness-down"
    var applied = executeEffect(tools, actionEffect(key))
    return applied ? { ok: true, name: "brightness." + direction, effects: [actionEffect(key)] }
        : { ok: false, reason: "unavailable", name: "brightness." + direction }
}
