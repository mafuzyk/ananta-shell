pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Controls as Controls
import Quickshell
import Quickshell.Io
import "Looks.js" as Looks

// Shared field editor. Jay keeps its original instance for mixed profiles.
// The Hyprland instance exists only on a verified desktop and owns its draft.
Item {
    id: panel
    required property var theme
    property bool hyprland: false
    property string compositor: hyprland ? "hyprland" : "jay"
    // A temporary shell swap observes the current compositor. Reserving the
    // right to edit settings must not replay a previous launch's overrides.
    readonly property string entryOperation: hyprland && (!theme.model.dailyRequested ||
        Quickshell.env("ANANTA_DAILY_PERSISTENT")==="1") ? "restore" : "read"
    property var catalog: []
    property var availableIds: null
    readonly property var groups: !hyprland || !availableIds ? catalog :
        catalog.map(g=>Object.assign({}, g, {
            fields:g.fields.filter(f=>availableIds.includes(f.id)).map(f=>{
                // Custom describes the captured state. Only Undo can restore it after a save.
                if (f.id === "ananta_motion_preset" && original[f.id] !== "custom")
                    return Object.assign({}, f, {choices: f.choices.filter(c => c.value !== "custom")})
                if (!f.deviceDefault) return f
                const locked=original[f.id]==="default"
                return Object.assign({}, f, {
                    lockedDefault:locked,
                    choices:f.choices.filter(c=>(c.value==="default")===locked),
                    help:locked?"Defina um valor no Hyprland para editar aqui.":f.help
                })
            })
        }))
    readonly property string compositorName: hyprland ? "Hyprland" : "Jay"
    readonly property string resting: hyprland ?
        I18n.t("Salve para aplicar agora. A Ananta guarda só suas mudanças.") :
        I18n.t("Perfil do Jay")
    readonly property string hint: hyprland ? I18n.t("Aplicar no Hyprland  ·  Ctrl+S") : I18n.t("Salvar perfil do Jay  ·  Ctrl+S")
    property int groupIndex: 0
    readonly property var group: visibleGroups[groupIndex] || ({id:"",title:compositorName,icon:"tune",help:"",fields:[]})
    readonly property var fields: groups.reduce((acc, g) => acc.concat(g.fields), [])
    readonly property bool live: hyprland || theme.model.session
    readonly property bool backendAvailable: hyprland && !!theme.model.compositor?.canEditHyprlandSettings
    readonly property string unavailable: backendAvailable ? "" : hyprland ?
        (theme.model.compositor?.hyprlandDesktop ?
            I18n.t("Os ajustes do Hyprland exigem o provedor de configuração Lua.") :
            I18n.t("Os ajustes exigem uma sessão Hyprland verificada.")) :
        I18n.t("Ajustes do Jay indisponíveis nesta sessão.")
    onBackendAvailableChanged: {
        if (backendAvailable) Qt.callLater(panel.readAvailableOutput)
        else { borderSyncTimer.stop(); stopRecording() }
    }
    // A Wayland placeholder is not an output. Wait for the same named,
    // nonzero screens used for layer-shell before reading a live Jay profile.
    readonly property var monitors: hyprland ? theme.model.compositor.outputs.map(o=>o.name) : Quickshell.screens.filter(s=>s && s.width>0 && s.height>0 && !!s.name).map(s=>s.name)
    property string selectedDisplay:""
    readonly property string connector: {
        const current=panel.Window.window?.screen?.name
        if (selectedDisplay && monitors.includes(selectedDisplay)) return selectedDisplay
        return monitors.includes(current)?current:(monitors[0] || (live?"":"VO-Lab"))
    }
    function cycleOutput(delta:int):void {
        if (!ready || modified || monitors.length<2) return
        const index=Math.max(0,monitors.indexOf(usedConnector))
        selectedDisplay=monitors[(index+delta+monitors.length)%monitors.length]
        request("read")
    }
    onMonitorsChanged: {
        if (monitors.length && !loading && !modified && !monitors.includes(usedConnector))
            Qt.callLater(panel.readAvailableOutput)
    }
    function readAvailableOutput():void {
        if (!loading && !modified && fields.length && connector && !monitors.includes(usedConnector))
            request(hyprland && !usedConnector ? entryOperation : "read")
    }
    property bool reloadPending: false
    function configurationReloaded():void {
        if (!hyprland || !backendAvailable) return
        if (loading) {reloadPending=true;return}
        if (modified || recordingKey || pickingColor) {
            failure=true
            status="Os ajustes mudaram fora da Ananta. Recarregue antes de salvar."
        } else request(entryOperation)
    }
    property var serviceKeys: ({})
    property var original: ({})
    property var values: ({})
    property var originalCustomShortcuts: []
    property var customShortcuts: []
    property var history: []
    property string revision: ""
    property bool hasBackup: false
    property bool exists: false
    property string status: ""
    property bool failure: false
    property bool loading: false
    property string lastOp: ""
    property string usedConnector: ""
    property var shortcut: null
    property var colorField: null
    property string shortcutError: ""
    property string keyGroup: "Shell"
    property string subGroup: "Todos"
    property string query: ""
    property bool onlyModified: false
    property string pendingMeta: ""
    property var heldKeys: []
    property bool pickingApp: false
    property Item returnFocus: null
    // Preserve every supported value (including hidden blur variants) in the
    // draft. Only the visible form and search depend on the selected variant.
    readonly property string selectedBlur: hyprland ? values.decoration_blur_variant || "" : ""
    readonly property var appsVirtualGroup: makeAppsGroup()
    function makeAppsGroup(): var {
        const g = { id: "apps", icon: "apps", fields: [] }
        g.title = "Apps padrões"
        g.help = "Terminal, navegador e arquivos"
        return g
    }
    readonly property var visibleGroups: !hyprland ? groups : groups.map(g=>{
        if (g.id!=="effects") return g
        const variant=selectedBlur
        return Object.assign({}, g, {fields:g.fields.filter(f=>{
            const path=f.path || ""
            return !path.startsWith("decoration:blur:") || path.split(":").length<4 ||
                   path.startsWith("decoration:blur:"+variant+":")
        })})
    }).concat([appsVirtualGroup])
    readonly property bool isAppsGroup: hyprland && group.id === "apps"
    readonly property bool searchInteracting: isAppsGroup ? studioDefaultApps.searchInteracting : (studioSearch.activeFocus || !!studioSearch.text)

    function fold(text: var): string {
        return String(text || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().trim()
    }
    function subCategoriesFor(groupId: string): var {
        if (!hyprland) return []
        if (groupId === "windows") return ["Todos", "Geral", "Dwindle", "Master", "Rolagem", "Grupos"]
        if (groupId === "input") return ["Todos", "Mouse", "Touchpad", "Cursor"]
        if (groupId === "theme") return ["Todos", "Bordas", "Sombras", "Brilho", "Opacidade"]
        if (groupId === "effects") return ["Todos", "Geral", "Desfoque", "Janelas elásticas"]
        return []
    }
    function subCategoryOf(f: var): string {
        const id = f.id || ""
        const path = f.path || ""
        if (group.id === "windows") {
            if (id.startsWith("dwindle_")) return "Dwindle"
            if (id.startsWith("master_")) return "Master"
            if (id.startsWith("scrolling_")) return "Rolagem"
            if (id.startsWith("group_") || id.startsWith("groupbar_")) return "Grupos"
            return "Geral"
        }
        if (group.id === "input") {
            if (id.startsWith("touchpad_") || id.startsWith("input_touchpad_")) return "Touchpad"
            if (id.startsWith("cursor_")) return "Cursor"
            return "Mouse"
        }
        if (group.id === "theme") {
            if (id.startsWith("shadow_")) return "Sombras"
            if (id.startsWith("glow_")) return "Brilho"
            if (path.includes("opacity") || path.includes("dim_")) return "Opacidade"
            return "Bordas"
        }
        if (group.id === "effects") {
            if (id.startsWith("decoration_wobble_")) return "Janelas elásticas"
            if (id.startsWith("decoration_blur_") || id === "groupbar_blur" || id === "decoration_motion_blur_enabled" || id === "decoration_motion_blur_samples") return "Desfoque"
            return "Geral"
        }
        return "Todos"
    }
    readonly property var filtered: {
        let base = group.id === "shortcuts"
            ? (hyprland && keyGroup === "Personalizados" ? [] : group.fields.filter(f => keyGroup === "Todos" || categoryOf(f) === keyGroup))
            : (visibleGroups[groupIndex]?.fields || [])
        if (hyprland && group.id !== "shortcuts" && group.id !== "apps" && subGroup !== "Todos")
            base = base.filter(f => subCategoryOf(f) === subGroup)
        if (hyprland && onlyModified)
            base = base.filter(f => values[f.id] !== original[f.id])
        const q = fold(query)
        if (hyprland && q)
            base = base.filter(f => fold(labelFor(f)).includes(q) || fold(f.help || "").includes(q) || fold(f.path || "").includes(q))
        return base
    }
    readonly property var filteredCustomShortcuts: {
        if (!hyprland) return []
        let rows = customShortcuts || []
        if (onlyModified) {
            rows = rows.filter(c => {
                const prev = originalCustomShortcuts.find(p => p.id === c.id)
                return !sameCustom(c, prev)
            })
        }
        const q = fold(query)
        if (q) rows = rows.filter(c => fold(c.label).includes(q) || fold(c.target).includes(q) || fold(keyLabel(c.key)).includes(q))
        return rows
    }
    function categoryOf(f: var): string {
        const id = f.id
        if (id.startsWith("slot_")) return "Favoritos"
        if (/^shell_(space|send|follow)_/.test(id)) return "Espaços"
        if (/^shell_(terminal|term_alt|files|browser|editor|code|music_|mute|mic)/.test(id)) return "Apps e som"
        if (id === "shell_close_alt" || !id.startsWith("shell_")) return "Janelas"
        return "Shell"
    }
    function labelFor(f: var): string {
        if (!f.id.startsWith("slot_")) return I18n.t(f.label)
        const i = Number(f.id.slice(5))-1
        const entry = theme.model.profile.menu[i]
        return I18n.t(f.label) + (entry ? " · " + entry.name : I18n.t(" · fora do menu"))
    }
    function sameCustom(a: var, b: var): bool {
        return !!a && !!b && a.id === b.id && a.label === b.label && a.key === b.key &&
               a.kind === b.kind && a.target === b.target
    }
    function captureReturnFocus(): void { returnFocus = panel.Window.window?.activeFocusItem ?? null }
    function restoreReturnFocus(): void {
        const target = returnFocus
        returnFocus = null
        if (panel.visible && panel.theme.model.expanded && target?.visible && target.enabled)
            Qt.callLater(() => target.forceActiveFocus(Qt.TabFocusReason))
    }
    function pickColor(f:var):void {
        if (!ready || !f || !picker.parent) return
        captureReturnFocus()
        colorField=f
        picker.selectedColor=values[f.id] ?? f.default
        picker.open()
    }
    function recordFor(f: var): void {
        if (!ready || !f || !record.parent) return
        captureReturnFocus()
        heldKeys = []
        pendingMeta = ""
        shortcutError = ""
        shortcut = f
        record.open()
    }
    function openCustomShortcutDialog(existingItem: var): void {
        if (!ready || !hyprland || !customDialog.parent) return
        captureReturnFocus()
        customDialog.editingItem = existingItem || null
        customDialog.open()
    }
    function saveCustomShortcut(item: var): void {
        if (!ready || !hyprland || !item?.id) return
        snapshot()
        const idx = customShortcuts.findIndex(c => c.id === item.id)
        if (idx >= 0) {
            const next = customShortcuts.slice()
            next[idx] = item
            customShortcuts = next
        } else {
            customShortcuts = customShortcuts.concat([item])
        }
        failure = false
        status = ""
    }
    function removeCustomShortcut(id: string): void {
        if (!ready || !hyprland) return
        if (!customShortcuts.some(c => c.id === id)) return
        snapshot()
        customShortcuts = customShortcuts.filter(c => c.id !== id)
        failure = false
        status = ""
    }
    function rebindCustomShortcut(id: string, key: string): void {
        const item = customShortcuts.find(c => c.id === id)
        if (!item) return
        saveCustomShortcut(Object.assign({}, item, { key: key }))
    }
    function shortcutConflict(key: string, ignoreId: string): string {
        if (!key) return ""
        const target = canonical(key)
        const fieldClash = fields.find(f => f.kind === "key" && f.id !== ignoreId &&
            values[f.id] && canonical(values[f.id]) === target)
        if (fieldClash) return I18n.t(fieldClash.label)
        const customClash = customShortcuts.find(c => c.id !== ignoreId &&
            c.key && canonical(c.key) === target)
        if (customClash) return customClash.label
        return ""
    }
    function release(e: var): void {
        if (shortcut?.id === "shell_launcher" && pendingMeta && [Qt.Key_Meta,Qt.Key_Super_L,Qt.Key_Super_R].includes(e.key)) {
            applyKey(pendingMeta)
            pendingMeta = ""
            e.accepted = true
        }
    }
    readonly property int customModifiedCount: {
        if (!hyprland) return 0
        let count = 0
        for (const cur of customShortcuts) {
            const prev = originalCustomShortcuts.find(p => p.id === cur.id)
            if (!sameCustom(cur, prev)) count++
        }
        for (const prev of originalCustomShortcuts) {
            if (!customShortcuts.some(c => c.id === prev.id)) count++
        }
        return count
    }
    readonly property int modified: fields.filter(f => values[f.id] !== original[f.id]).length + customModifiedCount
    readonly property bool ready: backendAvailable && !loading && !!revision && groups.length > 0
    readonly property color accent: theme.accent
    readonly property color accentText: theme.accentText
    readonly property color ink: theme.ink
    readonly property color faint: theme.faint
    readonly property color chip: theme.chip
    readonly property color base: theme.base
    readonly property color surfaceBg: Looks.popupSurface(theme)
    readonly property bool isLight: Looks.luminance(surfaceBg) >= 0.5
    readonly property color cardBg: theme.sidebarColor || theme.surface || theme.editorCard || (isLight ? Qt.tint(surfaceBg, Qt.alpha(accent, 0.08)) : Qt.darker(surfaceBg, 1.24))
    readonly property color flatBg: isLight ? Qt.darker(cardBg, 1.05) : Qt.lighter(surfaceBg, 1.18)
    readonly property color borderColor: theme.border || Qt.alpha(ink, isLight ? 0.16 : 0.22)
    readonly property color focusRing: Looks.fitAccent(accent, cardBg, 3.0)
    readonly property color errorColor: Looks.fitAccent(isLight ? "#b11d32" : "#f28b82", cardBg, 4.5)
    readonly property bool matugenBorders: hyprland && !!theme.model.profile?.setup?.hyprMatugenBorders
    readonly property bool matugenFullGradient: theme.model.profile?.setup?.hyprMatugenGradient !== false
    property bool borderSyncPaused: false
    readonly property string borderSyncNote: borderSyncPaused ? I18n.t("Sincronização pausada após edição manual das bordas.") : ""
    property string lastBorderKey: ""
    property string pendingBorderKey: ""
    property bool prevMatugenBorders: false
    property bool lastBorderDisabling: false
    property bool borderSyncPending: false
    readonly property bool borderSyncEligible: canSyncBorders() && !borderSync.running
    onBorderSyncEligibleChanged: if (borderSyncEligible && borderSyncPending) borderSyncTimer.restart()
    onMatugenBordersChanged: scheduleBorderSync()
    onMatugenFullGradientChanged: scheduleBorderSync()
    onReadyChanged: if (ready) scheduleBorderSync()
    Connections {
        target: panel.theme
        function onColorsChanged(): void { panel.scheduleBorderSync() }
    }
    function canSyncBorders(): bool {
        return hyprland && backendAvailable && ready && !loading && !helper.running &&
            !modified && !theme.loading && !theme.model.profile?.preparing && !!usedConnector
    }
    function scheduleBorderSync(): void {
        borderSyncPending = matugenBorders || prevMatugenBorders || borderSync.running
        if (borderSyncEligible && borderSyncPending) borderSyncTimer.restart()
    }
    Timer {
        id: borderSyncTimer
        interval: 350
        onTriggered: {
            if (!panel.borderSyncEligible) return
            panel.borderSyncPending = false
            if (!panel.matugenBorders) {
                if (!panel.prevMatugenBorders) return
                panel.lastBorderDisabling = true
                panel.pendingBorderKey = ""
                const payload = { op: "sync_borders", connector: panel.usedConnector, disable: true }
                borderSync.command = [(Quickshell.env("ANANTA_PYTHON") || "python3"), "-ISB", Quickshell.shellPath("adapters/hyprland/settings.py"), JSON.stringify(payload)]
                borderSync.running = true
                return
            }
            const c = panel.theme.colors || ({})
            const active = String(c.primary || "").toLowerCase()
            const secondary = String(c.tertiary || c.secondary || c.primary || "").toLowerCase()
            const inactive = String(c.surface_container_highest || c.primary_container || c.surface || "").toLowerCase()
            const hex = /^#[0-9a-f]{6}$/
            if (!hex.test(active) || !hex.test(secondary) || !hex.test(inactive)) return
            const key = panel.usedConnector + "|" + active + "|" + secondary + "|" + inactive + "|" + (panel.matugenFullGradient ? "1" : "0")
            if (key === panel.lastBorderKey) return
            panel.lastBorderDisabling = false
            panel.pendingBorderKey = key
            const payload = {
                op: "sync_borders",
                connector: panel.usedConnector,
                active: active,
                secondary: secondary,
                inactive: inactive,
                fullGradient: panel.matugenFullGradient
            }
            borderSync.command = [(Quickshell.env("ANANTA_PYTHON") || "python3"), "-ISB", Quickshell.shellPath("adapters/hyprland/settings.py"), JSON.stringify(payload)]
            borderSync.running = true
        }
    }
    Process {
        id: borderSync
        environment: ({ "PYTHONDONTWRITEBYTECODE": "1" })
        stdout: StdioCollector { id: borderOut; waitForEnd: true }
        onExited: (code, signal) => {
            let result
            try { result = JSON.parse(borderOut.text.trim().split("\n").pop()) } catch (err) {}
            if (code !== 0 || signal || !result?.ok) {
                if (result?.error) console.warn("sync_borders:", result.error)
                return
            }
            panel.borderSyncPaused = result.skipped === "external"
            if (panel.lastBorderDisabling) {
                panel.lastBorderKey = ""
                panel.prevMatugenBorders = false
            } else {
                panel.lastBorderKey = panel.pendingBorderKey
                panel.prevMatugenBorders = true
            }
            if (!panel.modified && !panel.loading) {
                panel.revision = result.revision
                panel.hasBackup = !!result.backup
                panel.exists = !!result.exists
                panel.original = Object.assign({}, result.values)
                panel.values = Object.assign({}, result.values)
                if (Array.isArray(result.customShortcuts)) {
                    panel.originalCustomShortcuts = result.customShortcuts.slice()
                    panel.customShortcuts = panel.originalCustomShortcuts.slice()
                }
                if (result.serviceKeys) panel.serviceKeys = result.serviceKeys
            }
        }
    }

    FileView {
        path: panel.hyprland ? Quickshell.shellPath("adapters/hyprland/settings.json") : ""
        onLoaded: {
            if (!panel.hyprland) return
            panel.catalog = JSON.parse(text()).groups
            const initial = {}
            for (const f of panel.fields) initial[f.id] = f.default
            panel.original = initial
            panel.values = Object.assign({}, panel.original)
            panel.request(panel.entryOperation)
        }
        onLoadFailed: {
            if (!panel.hyprland) return
            panel.status = "Não consegui ler as opções do Hyprland."
            panel.failure = true
        }
    }
    Process {
        id: helper
        environment: ({ "PYTHONDONTWRITEBYTECODE":"1" })
        stdinEnabled: panel.hyprland
        stdout: StdioCollector {
            id: response
            waitForEnd: !panel.hyprland
            onTextChanged: {
                if (!panel.hyprland || text.trim()!=='{"confirm":true}') return
                if (!panel.theme.model.expanded || !panel.backendAvailable || !confirmDisplay.parent) {
                    helper.write("cancel\n")
                    return
                }
                confirmDisplay.decided = false
                confirmDisplay.seconds = 15
                confirmDisplay.open()
            }
        }
        stderr: StdioCollector { id: debugLog }
        onExited: (code, signal) => {
            watchdog.stop()
            confirmDisplay.decided=true
            confirmDisplay.close()
            panel.loading = false
            if (panel.reloadPending) {
                panel.reloadPending=false
                Qt.callLater(panel.configurationReloaded)
            }
            if (["read","restore"].includes(panel.lastOp) && panel.live && !panel.monitors.includes(panel.usedConnector)) {
                Qt.callLater(panel.readAvailableOutput)
                return
            }
            let result
            try { result = JSON.parse(response.text.trim().split("\n").pop()) } catch (err) {}
            if (!result?.ok || code !== 0 || signal) {
                panel.failure = result?.error!=="Imagem anterior restaurada."
                panel.status = result?.error || "Falha ao ler as preferências. Verifique o Python."
                if (!result) console.warn(debugLog.text.slice(0, 320))
                return
            }
            panel.failure = false
            panel.revision = result.revision
            panel.hasBackup = !!result.backup
            panel.exists = !!result.exists
            if (panel.hyprland) {
                panel.availableIds=Object.keys(result.values)
                panel.serviceKeys=result.serviceKeys || ({})
                panel.originalCustomShortcuts=Array.isArray(result.customShortcuts) ? result.customShortcuts.slice() : []
                panel.customShortcuts=panel.originalCustomShortcuts.slice()
            }
            panel.original = Object.assign({}, result.values)
            panel.values = Object.assign({}, result.values)
            panel.history = []
            if (panel.lastOp === "save") {
                panel.borderSyncPaused = false
                panel.lastBorderKey = ""
            }
            panel.status = panel.lastOp === "save" ? "Ajustes aplicados no Hyprland." :
                panel.lastOp === "undo" ? "Cópia anterior recuperada." : ""
        }
    }
    Timer {
        id: watchdog
        interval: panel.hyprland ? 26000 : 6000
        onTriggered: {
            helper.running = false
            panel.loading = false
            panel.failure = true
            panel.status = "O gravador não respondeu. Tente recarregar."
        }
    }
    function request(op: string): void {
        if (!hyprland || !backendAvailable || loading || !fields.length) return
        if (op === "read" || op === "restore") {
            if (!connector) return
            usedConnector = connector
        }
        const payload = { op, connector: usedConnector, revision }
        if (op === "save") {
            payload.values = values
            if (hyprland) payload.customShortcuts = customShortcuts
        }
        loading = true
        lastOp = op
        status = ""
        helper.command = [(Quickshell.env("ANANTA_PYTHON") || "python3"),"-ISB",Quickshell.shellPath("adapters/hyprland/settings.py"),JSON.stringify(payload)]
        helper.running = true
        watchdog.restart()
    }
    function selectGroup(id: string): void {
        const i = visibleGroups.findIndex(g => g.id === id)
        if (i < 0) return
        groupIndex = i
        subGroup = "Todos"
        query = ""
        list.contentY = 0
    }
    function snapshot(): void {
        history = history.slice(-49).concat([{ values: values, customShortcuts: customShortcuts.slice() }])
    }
    function change(id: string, value: var, recordChange: bool): void {
        if (!ready || values[id] === value) return
        if (hyprland && fields.some(f=>f.id===id && f.deviceDefault && (f.lockedDefault || value==="default"))) return
        if (recordChange) snapshot()
        values = Object.assign({}, values, { [id]: value })
        failure = false
        status = ""
    }
    function undoDraft(): void {
        if (history.length) {
            const prev = history[history.length - 1]
            if (prev && typeof prev === "object" && "values" in prev && "customShortcuts" in prev) {
                values = prev.values
                customShortcuts = prev.customShortcuts
            } else {
                values = prev
            }
            history = history.slice(0, -1)
            status = "Alteração desfeita."
            failure = false
        } else if (hasBackup && !modified) request("undo")
    }
    function defaults(): void {
        const next = Object.assign({}, values)
        for (const f of group.fields) if (!f.lockedDefault) next[f.id] = f.default
        if (!validKeys(next)) return
        snapshot()
        values = next
        status = "Grupo restaurado."
        failure = false
    }
    function validKeys(data: var): bool {
        const keys = new Map()
        for (const f of fields) {
            if (f.kind !== "key" || !data[f.id]) continue
            const k = canonical(data[f.id])
            if (keys.has(k)) {
                failure = true
                status = "Atalho em uso por " + keys.get(k) + "."
                return false
            }
            keys.set(k, f.label)
        }
        for (const c of customShortcuts) {
            if (!c.key) continue
            const k = canonical(c.key)
            if (keys.has(k)) {
                failure = true
                status = "Atalho em uso por " + keys.get(k) + "."
                return false
            }
            keys.set(k, c.label)
        }
        return true
    }
    function canonical(key: string): string {
        const parts = key.toLowerCase().replace(/mod4/g, "logo").replace(/mod1/g, "alt").split("-")
        const last = parts.pop()
        return parts.sort().concat(last).join("-")
    }
    function keyLabel(key: string): string {
        if (key === "Super_L") return I18n.t("Super esquerdo · soltar")
        if (key === "Super_R") return I18n.t("Super direito · soltar")
        const names = {Tab:"Tab", slash:"/", comma:",", period:".", Escape:"Esc",ctrl:"Ctrl",logo:"Super",alt:"Alt",shift:"Shift",space:I18n.t("Espaço"),
                       Return:"Enter",Left:"←",Right:"→",Up:"↑",Down:"↓"}
        return key ? key.split("-").map(t => names[t] || (t.length === 1 ? t.toUpperCase() : t)).join(" + ") : I18n.t("Definir")
    }
    function capture(event: var): void {
        event.accepted = true
        if (event.key === Qt.Key_Escape && !event.modifiers) { record.close(); return }
        if ([Qt.Key_Super_L,Qt.Key_Super_R,Qt.Key_Meta].includes(event.key) && shortcut?.id === "shell_launcher") {
            pendingMeta = event.key === Qt.Key_Super_R || [126,134].includes(event.nativeScanCode) ? "Super_R":"Super_L"
            return
        }
        pendingMeta = ""
        if (event.isAutoRepeat || [Qt.Key_Shift,Qt.Key_Alt,Qt.Key_Control,Qt.Key_Meta,Qt.Key_Super_L,Qt.Key_Super_R].includes(event.key)) return
        const mods = []
        if (event.modifiers & Qt.ControlModifier) mods.push("ctrl")
        if (event.modifiers & Qt.AltModifier) mods.push("alt")
        if (event.modifiers & Qt.MetaModifier) mods.push("logo")
        if (event.modifiers & Qt.ShiftModifier) mods.push("shift")
        const names = { [Qt.Key_Left]:"Left", [Qt.Key_Right]:"Right", [Qt.Key_Up]:"Up",
                        [Qt.Key_Down]:"Down", [Qt.Key_Space]:"space", [Qt.Key_Return]:"Return", [Qt.Key_Enter]:"Return",
                        [Qt.Key_Backspace]:"BackSpace", [Qt.Key_Delete]:"Delete", [Qt.Key_Tab]:"Tab", [Qt.Key_Backtab]:"Tab",
                        [Qt.Key_Escape]:"Escape", [Qt.Key_Slash]:"slash", [Qt.Key_Comma]:"comma", [Qt.Key_Period]:"period",
                        [Qt.Key_Minus]:"minus", [Qt.Key_Equal]:"equal", [Qt.Key_PageUp]:"Page_Up", [Qt.Key_PageDown]:"Page_Down",
                        [Qt.Key_Home]:"Home", [Qt.Key_End]:"End", [Qt.Key_Insert]:"Insert", [Qt.Key_Print]:"Print",
                        [Qt.Key_MonBrightnessUp]:"XF86MonBrightnessUp", [Qt.Key_MonBrightnessDown]:"XF86MonBrightnessDown",
                        [Qt.Key_VolumeUp]:"XF86AudioRaiseVolume", [Qt.Key_VolumeDown]:"XF86AudioLowerVolume",
                        [Qt.Key_VolumeMute]:"XF86AudioMute", [Qt.Key_MediaNext]:"XF86AudioNext", [Qt.Key_MediaPrevious]:"XF86AudioPrev" }
        const fkey = event.key >= Qt.Key_F1 && event.key <= Qt.Key_F12
        let code = names[event.key]
        if ((event.key >= Qt.Key_A && event.key <= Qt.Key_Z) || (event.key >= Qt.Key_0 && event.key <= Qt.Key_9))
            code = String.fromCharCode(event.key).toLowerCase()
        if (fkey) code = "F" + (1 + event.key - Qt.Key_F1)
        if (!code || (!mods.length && !fkey && !code.startsWith("XF86") && code !== "Print")) {
            shortcutError = "Use uma tecla com Ctrl, Alt, Super ou Shift."
            return
        }
        applyKey(mods.concat(code).join("-"))
    }
    function applyKey(next: string): void {
        if (!shortcut) return
        if (next === "Super_L" || next === "Super_R") {
            if (shortcut.id !== "shell_launcher") return
        }
        const clash = shortcutConflict(next, shortcut.id)
        if (clash) {
            shortcutError = I18n.t("Combinação em uso por %1.", [clash])
            return
        }
        if (shortcut.custom) rebindCustomShortcut(shortcut.id, next)
        else change(shortcut.id, next, true)
        record.close()
    }
    function takePalette(): void {
        const next = Object.assign({}, values)
        for (const field of fields) if (field.kind === "color") next[field.id] = theme.colors[field.role]
        snapshot()
        values = next
        status = "Paleta copiada. Salve para aplicar."
        failure = false
    }
    function display(field: var, value: var): string {
        if (field.id === "idle_minutes" && value === 0) return I18n.t("Nunca")
        if (field.kind === "range") return I18n.number(value) + field.unit
        if (field.kind === "key") return keyLabel(value || "")
        if (field.kind === "bool") return value ? I18n.t("Sim") : I18n.t("Não")
        return String(value ?? "")
    }

    component Label: Text {
        property int size: 15
        property int weight: 520
        font.family: panel.theme.family
        font.pixelSize: size
        font.weight: weight
        font.variableAxes: ({ "wght": weight })
        textFormat: Text.PlainText
        color: panel.ink
        renderType: Text.QtRendering
        elide: Text.ElideRight
        maximumLineCount: 1
        verticalAlignment: Text.AlignVCenter
    }
    component Symbol: Text {
        property int size: 19
        font.family: panel.theme.symbolFamily
        font.pixelSize: size
        font.features: ({ "liga": 1 })
        color: panel.accent
        verticalAlignment: Text.AlignVCenter
        horizontalAlignment: Text.AlignHCenter
        Accessible.ignored: true
    }
    component Button: Controls.AbstractButton {
        id: action
        property string glyph: ""
        property bool selected: false
        property bool flat: false
        property bool quiet: false
        property int minWidth: 36
        property int horizontalPad: 24
        property int textSize: 14
        property string caption: text
        padding: 0
        implicitWidth: Math.max(minWidth, contents.implicitWidth + horizontalPad)
        implicitHeight: 38
        hoverEnabled: true
        focusPolicy: Qt.StrongFocus
        Keys.onReturnPressed: click()
        Keys.onEnterPressed: click()
        opacity: enabled ? 1 : .46
        scale: down && enabled && panel.theme.animate ? 0.97 : 1
        Behavior on scale { MotionNumber { prefs: panel.theme.preferences; base: 120; curveName: "expressiveFastEffects" } }
        Accessible.name: caption
        background: Rectangle {
            color: action.selected ? panel.accent
                : action.quiet ? (action.enabled && action.hovered ? Qt.alpha(panel.ink, panel.isLight ? 0.07 : 0.09) : "transparent")
                : action.flat ? panel.flatBg : panel.chip
            radius: Math.min(height / 2, (panel.theme.corner ?? 12) + 6)
            border.color: action.selected ? panel.ink : panel.focusRing
            border.width: action.visualFocus ? 2 : 0
            Rectangle {
                anchors.fill: parent
                radius: parent.radius
                color: panel.ink
                opacity: action.enabled ? (action.down ? .14 : action.hovered && (!action.quiet || action.selected) ? .07 : 0) : 0
            }
        }
        contentItem: Item {
            Row {
                id: contents
                anchors.centerIn: parent
                spacing: 6
                Symbol {
                    text: action.glyph
                    visible: !!text
                    anchors.verticalCenter: parent.verticalCenter
                    color: action.selected ? panel.accentText : panel.ink
                }
                Label {
                    text: action.text
                    visible: !!text
                    anchors.verticalCenter: parent.verticalCenter
                    color: action.selected ? panel.accentText : panel.ink
                    size: action.textSize
                    weight: 555
                }
            }
        }
    }

    readonly property bool transactionBusy: loading || helper.running || reloadPending ||
        !confirmDisplay.decided || recordingKey || pickingColor || !!shortcut || !!colorField
    readonly property bool pickingColor: picker.visible
    readonly property bool recordingKey: record.visible || confirmDisplay.visible || customDialog.visible || pickingApp
    function stopRecording():void {
        if (confirmDisplay.visible) confirmDisplay.close()
        if (record.visible) record.close()
        if (customDialog.visible) customDialog.close()
        studioDefaultApps.closePicker()
        pickingApp = false
        shortcut=null
        pendingMeta=""
        heldKeys=[]
        if (picker.visible) picker.close()
        colorField=null
    }
    function clearSearch(): void {
        if (isAppsGroup) studioDefaultApps.clearSearch()
        else { studioSearch.text = ""; query = ""; panel.forceActiveFocus() }
    }
    Controls.Popup {
        id:confirmDisplay
        parent:panel.Controls.Overlay.overlay
        anchors.centerIn:parent
        width:Math.min(432,(parent?.width || 456)-24)
        height:Math.min(Math.max(172,confirmBody.implicitHeight+40),(parent?.height || 220)-24)
        padding:20;modal:true;focus:true
        Controls.Overlay.modal: Rectangle { color: Qt.alpha(panel.isLight ? "#101218" : "#050609", panel.isLight ? 0.30 : 0.58) }
        property bool freshOpen: true
        onAboutToShow: {
            if (freshOpen) { opacity = 0; scale = 0.98 }
            freshOpen = false
        }
        enter: Transition {
            MotionNumber {
                property: "opacity"; to: 1
                prefs: panel.theme.preferences || panel.theme.model?.profile || null
                token: "elementMove"; base: 165; curveName: "emphasizedDecel"
            }
            MotionNumber {
                property: "scale"; to: 1
                prefs: panel.theme.preferences || panel.theme.model?.profile || null
                token: "elementMove"; base: 165; curveName: "emphasizedDecel"
            }
        }
        exit: Transition {
            MotionNumber {
                property: "opacity"; to: 0
                prefs: panel.theme.preferences || panel.theme.model?.profile || null
                token: "elementMove"; base: 110; curveName: "emphasizedAccel"
            }
            MotionNumber {
                property: "scale"; to: 0.99
                prefs: panel.theme.preferences || panel.theme.model?.profile || null
                token: "elementMove"; base: 110; curveName: "emphasizedAccel"
            }
        }
        property int seconds: 15
        property bool decided:true
        function respond(keep:bool):void {
            if (decided) return
            decided=true
            if (helper.running) helper.write(keep?"keep\n":"cancel\n")
            close()
        }
        onOpened: keepBtn.forceActiveFocus(Qt.TabFocusReason)
        onClosed: { freshOpen = true; if (!decided) respond(false) }
        Timer {
            interval:1000;running:confirmDisplay.visible;repeat:true
            onTriggered:if (--confirmDisplay.seconds<=0) confirmDisplay.respond(false)
        }
        background: Rectangle { color:panel.surfaceBg;radius:22;border.width:1;border.color:panel.borderColor }
        contentItem:Column {
            id: confirmBody
            spacing:12
            Label {text:I18n.t("Manter a nova imagem?");size:21;weight:650}
            Label {
                width:parent.width;wrapMode:Text.Wrap;maximumLineCount:2;height:42
                text:I18n.t("A imagem anterior volta em %1 s.",[confirmDisplay.seconds])
                size:14;color:panel.faint;font.features:({"tnum":1})
            }
            Row {
                anchors.right:parent.right;spacing:8
                Button {objectName:"display-revert";text:I18n.t("Reverter");onClicked:confirmDisplay.respond(false)}
                Button {id:keepBtn;objectName:"display-keep";text:I18n.t("Manter");selected:true;onClicked:confirmDisplay.respond(true)}
            }
        }
    }
    ColorPicker {
        id:picker; theme:panel.theme
        // A layer-shell window is recreated when the editor opens. Anchor
        // to the live panel, not to an overlay on the unparented popup.
        parent: panel.Controls.Overlay.overlay
        onClosed: { panel.colorField=null; panel.restoreReturnFocus() }
        title: I18n.t(panel.colorField?.label) || I18n.t("Escolher cor")
        onAccepted:result=>{if(panel.colorField) panel.change(panel.colorField.id,String(result).slice(-7).toLowerCase(),true)}
    }
    HyprCustomShortcutDialog {
        id: customDialog
        parent: panel.Controls.Overlay.overlay
        editor: panel
        theme: panel.theme
        onSaved: item => panel.saveCustomShortcut(item)
        onClosed: panel.restoreReturnFocus()
    }
    Controls.Popup {
        id: record
        parent: panel.Controls.Overlay.overlay
        anchors.centerIn: parent
        width: Math.max(300, Math.min(588, (parent?.width || 612) - 24))
        height: Math.max(280, Math.min(455, (parent?.height || 479) - 24))
        focus: true
        modal: true
        padding: 20
        Controls.Overlay.modal: Rectangle { color: Qt.alpha(panel.isLight ? "#101218" : "#050609", panel.isLight ? 0.30 : 0.58) }
        closePolicy: Controls.Popup.CloseOnPressOutside
        onOpened: grab.forceActiveFocus()
        onClosed: { freshOpen = true; panel.shortcut = null; panel.pendingMeta = ""; panel.heldKeys = []; panel.restoreReturnFocus() }
        property bool freshOpen: true
        onAboutToShow: {
            if (freshOpen) { opacity = 0; scale = 0.98 }
            freshOpen = false
        }
        enter: Transition {
            MotionNumber {
                property: "opacity"; to: 1
                prefs: panel.theme.preferences || panel.theme.model?.profile || null
                token: "elementMove"; base: 165; curveName: "emphasizedDecel"
            }
            MotionNumber {
                property: "scale"; to: 1
                prefs: panel.theme.preferences || panel.theme.model?.profile || null
                token: "elementMove"; base: 165; curveName: "emphasizedDecel"
            }
        }
        exit: Transition {
            MotionNumber {
                property: "opacity"; to: 0
                prefs: panel.theme.preferences || panel.theme.model?.profile || null
                token: "elementMove"; base: 110; curveName: "emphasizedAccel"
            }
            MotionNumber {
                property: "scale"; to: 0.99
                prefs: panel.theme.preferences || panel.theme.model?.profile || null
                token: "elementMove"; base: 110; curveName: "emphasizedAccel"
            }
        }
        background: Rectangle {
            color: panel.surfaceBg; radius: 24; border.width: 1; border.color: panel.borderColor
        }
        contentItem: Item {
            id: grab
            focus: true
            Keys.onPressed: event => panel.capture(event)
            Keys.onReleased: event => panel.release(event)
            Column {
                id: recordHeader
                anchors.top: parent.top
                anchors.left: parent.left
                anchors.right: parent.right
                height: implicitHeight
                spacing: 9
                Symbol { text: "keyboard"; size: 34; anchors.horizontalCenter: parent.horizontalCenter }
                Label { size: 20; weight: 630; text: I18n.t(panel.shortcut?.label); anchors.horizontalCenter: parent.horizontalCenter }
                Label {
                    text: I18n.message(panel.shortcutError) || (panel.heldKeys.length
                        ? panel.heldKeys.map(k => panel.keyLabel(k)).join(" + ") + " + …"
                        : I18n.t("Pressione as teclas ou monte o atalho abaixo. Esc cancela."))
                    color: panel.shortcutError ? panel.errorColor : panel.heldKeys.length ? panel.accent : panel.faint
                    width: parent.width
                    horizontalAlignment: Text.AlignHCenter
                    maximumLineCount: 2; wrapMode: Text.Wrap
                    weight: panel.heldKeys.length ? 620 : 480
                }
            }
            Flickable {
                anchors.top: recordHeader.bottom
                anchors.topMargin: 8
                anchors.bottom: recordFooter.top
                anchors.bottomMargin: 10
                anchors.left: parent.left
                anchors.right: parent.right
                clip: true
                boundsBehavior: Flickable.StopAtBounds
                contentWidth: width
                contentHeight: keyPad.implicitHeight
                Column {
                    id: keyPad
                    y: 0; width: parent.width; spacing: 10
                    Row {
                    anchors.horizontalCenter:parent.horizontalCenter
                    spacing:7
                    Repeater {
                        model:["ctrl","alt","logo","shift"]
                        Button {
                            required property string modelData
                            width:Math.min(113, (grab.width - 30) / 4); height:36
                            text:panel.keyLabel(modelData)
                            selected:panel.heldKeys.includes(modelData)
                            onClicked:{
                                const m=modelData
                                panel.heldKeys = selected ? panel.heldKeys.filter(k=>k!==m) : panel.heldKeys.concat(m)
                                panel.shortcutError=""
                                grab.forceActiveFocus()
                            }
                        }
                    }
                }
                Grid {
                    anchors.horizontalCenter:parent.horizontalCenter
                    columns:10; spacing:4
                    Repeater {
                        model:"1234567890qwertyuiopasdfghjklzxcvbnm".split("").concat(["Left","Up","Down","Right"])
                        Button {
                            required property string modelData
                            width:Math.min(45, (grab.width - 44) / 10); height:30; textSize:13
                            text:panel.keyLabel(modelData)
                            onClicked: {
                                if(panel.heldKeys.length) panel.applyKey(panel.heldKeys.concat(modelData).join("-"))
                                else panel.shortcutError = "Escolha Ctrl, Alt, Super ou Shift acima."
                                grab.forceActiveFocus()
                            }
                        }
                    }
                }
                Row {
                    anchors.horizontalCenter:parent.horizontalCenter; spacing:4
                    Repeater {
                        model:["Tab","space","Return","Escape","slash","BackSpace"]
                        Button {
                            required property string modelData
                            text: modelData==="BackSpace"?"⌫":panel.keyLabel(modelData)
                            width:Math.min(76, (grab.width - 28) / 6); height:32; textSize:13
                            onClicked:{
                                if(panel.heldKeys.length) panel.applyKey(panel.heldKeys.concat(modelData).join("-"))
                                else panel.shortcutError = "Escolha um modificador acima."
                                grab.forceActiveFocus()
                            }
                        }
                    }
                }
            }
            }
            Row {
                id: recordFooter
                anchors.bottom: parent.bottom
                anchors.horizontalCenter: parent.horizontalCenter
                spacing: 12
                Button {
                    visible: panel.shortcut?.id==="shell_launcher"
                    text:I18n.t("Soltar Super esquerdo")
                    onClicked:panel.applyKey("Super_L")
                }
                Button {
                    visible: !panel.shortcut?.custom
                    text: I18n.t("Remover")
                    onClicked: { panel.change(panel.shortcut.id, "", true); record.close() }
                }
                Button { text: I18n.t("Cancelar"); selected: true; onClicked: record.close() }
            }
        }
    }


    component Field: Rectangle {
        id: row
        required property var field
        required property int index
        readonly property var current: panel.values[field.id] ?? field.default
        readonly property bool dirty: current !== panel.original[field.id]
        readonly property string kind: field.kind
        readonly property bool dropdown: kind==="choice" && panel.hyprland &&
            (field.choices.length>4 || field.choices.reduce((n,c)=>n+I18n.t(c.label).length,0)>40)
        readonly property bool stacked: kind === "range" || (kind === "choice" && !dropdown && field.choices.length > 3)
        color: panel.cardBg
        border.width: row.dirty ? 1.5 : 1
        border.color: row.dirty ? panel.accent : Qt.alpha(panel.ink, panel.isLight ? 0.09 : 0.07)
        radius: 6
        topLeftRadius: index === 0 ? 18 : radius
        topRightRadius: topLeftRadius
        bottomLeftRadius: index === panel.filtered.length - 1 ? 18 : radius
        bottomRightRadius: bottomLeftRadius
        width: list.width - 10
        height: stacked ? 91 : field.help ? 78 : 65
        Accessible.description: row.dirty ? I18n.t("Alteração pendente") : ""
        Rectangle {
            x: 6
            width: 3; height: 22; radius: 2
            color: panel.accent
            visible: row.dirty
            anchors.verticalCenter: parent.verticalCenter
            Accessible.ignored: true
        }
        Column {
            x: 18
            y: row.stacked ? 13 : (parent.height - height) / 2
            width: row.stacked ? row.width - 133 : row.width - valueControl.width - 54
            spacing: 3
            Label {
                width: parent.width
                text: panel.labelFor(row.field)
                weight: 565; size: 16
            }
            Label {
                width: parent.width
                visible: !!text
                text: I18n.t(row.field.help)
                maximumLineCount: 2; wrapMode: Text.Wrap
                size: 13; color: panel.faint; weight: 440
            }
        }
        Loader {
            id: valueControl
            enabled: !row.field.lockedDefault
            opacity: enabled ? 1 : 0.64
            property var owner: row
            anchors.left: row.stacked && (row.kind === "choice" || row.kind === "range") ? parent.left : undefined
            anchors.leftMargin: 18
            anchors.right: row.stacked && (row.kind === "choice" || row.kind === "range") ? undefined : parent.right
            anchors.rightMargin: 17
            y: row.stacked ? 41 : (parent.height - height) / 2
            sourceComponent: ({ bool: toggle, range: slider, choice: row.dropdown ? longMenu : options, color: colorButton, key: keyButton })[row.kind]
        }
        Label {
            anchors.right: parent.right
            anchors.rightMargin: 19
            visible: row.kind === "range"
            color: panel.accent
            y: 14
            text: panel.display(row.field, row.current)
            weight: 600
            font.features: ({ "tnum": 1 })
        }
        Component {
            id: toggle
            Controls.AbstractButton {
                id: switchButton
                objectName:"toggle-"+row.field.id
                width: 52; height: 40
                focusPolicy: Qt.StrongFocus
                Keys.onReturnPressed: click()
                Keys.onEnterPressed: click()
                Accessible.role: Accessible.CheckBox
                Accessible.name: I18n.t(row.field.label)
                Accessible.checked: !!row.current
                onClicked: panel.change(row.field.id, !row.current, true)
                background: Item {
                    Rectangle {
                        anchors.centerIn: parent
                        width: 49; height: 29; radius: 16
                        color: row.current ? panel.accent : Qt.alpha(panel.ink, panel.isLight ? 0.2 : 0.24)
                        border.width: switchButton.visualFocus ? 2 : row.current ? 0 : 1
                        border.color: switchButton.visualFocus ? panel.focusRing : panel.borderColor
                        Rectangle {
                            width: 21; height: 21; radius: 12
                            x: row.current ? 24 : 4; y: 4
                            color: row.current ? panel.accentText : panel.accent
                            Behavior on x { MotionNumber { prefs: panel.theme.preferences; base: 160; curveName: "expressiveFastEffects" } }
                        }
                    }
                }
            }
        }
        Component {
            id: slider
            Controls.Slider {
                id: drag
                objectName:"range-"+row.field.id
                width: row.width - 36; height: 39
                from: row.field.min
                to: row.field.max
                stepSize: row.field.step
                value: Number(row.current)
                snapMode: Controls.Slider.SnapAlways
                Accessible.name: I18n.t(row.field.label)
                padding: 0
                property bool recorded: false
                onPressedChanged: if (!pressed) recorded = false
                onMoved: {
                    const next = Math.round(value * 1000) / 1000
                    if (next === row.current) return
                    panel.change(row.field.id, next, !recorded)
                    recorded = pressed
                }
                background: Rectangle {
                    height: 6
                    anchors.verticalCenter: parent.verticalCenter
                    width: drag.availableWidth
                    color: Qt.alpha(panel.ink, panel.isLight ? 0.14 : 0.16)
                    radius: height / 2
                    Rectangle {
                        height: parent.height
                        width: drag.visualPosition * parent.width
                        color: panel.accent
                        radius: height / 2
                    }
                }
                handle: Rectangle {
                    x: drag.visualPosition * (drag.availableWidth - width)
                    y: (drag.height - height) / 2
                    width: 14; height: 22; radius: 7
                    color: panel.accent
                    border.width: drag.visualFocus ? 2 : 0
                    border.color: panel.focusRing
                }
            }
        }
        Component {
            id:longMenu
            Controls.ComboBox {
                id:expandedChoice
                objectName:"option-menu-"+row.field.id
                implicitWidth:Math.min(260,row.width*.45)
                implicitHeight:38
                model:row.field.choices.map(c=>I18n.t(c.label))
                currentIndex:row.field.choices.findIndex(c=>c.value===row.current)
                Accessible.name:panel.labelFor(row.field)
                font.family:panel.theme.family
                font.pixelSize:14
                palette.button:panel.chip
                palette.buttonText:panel.ink
                palette.window:panel.surfaceBg
                palette.windowText:panel.ink
                palette.text:panel.ink
                palette.highlight:panel.accent
                palette.highlightedText:panel.accentText
                onActivated:i=>panel.change(row.field.id,row.field.choices[i].value,true)
                background:Rectangle {
                    radius:10
                    color:expandedChoice.hovered ? Qt.alpha(panel.accent,.22) : panel.chip
                    border.width:expandedChoice.visualFocus ? 2 : 1
                    border.color:expandedChoice.visualFocus ? panel.focusRing : panel.borderColor
                }
                contentItem:Label {
                    leftPadding:9;rightPadding:5
                    size:14; text:expandedChoice.displayText
                }
                delegate:Controls.ItemDelegate {
                    id:variant
                    required property string modelData
                    required property int index
                    objectName:"option-"+row.field.id+"-"+row.field.choices[index]?.value
                    width:ListView.view?.width || expandedChoice.width
                    height:36
                    highlighted:index===expandedChoice.highlightedIndex
                    contentItem:Label {text:variant.modelData;size:14;color:variant.highlighted?panel.accentText:panel.ink}
                    background:Rectangle {color:variant.highlighted?panel.accent:panel.surfaceBg;radius:6}
                }
            }
        }
        Component {
            id: options
            Row {
                spacing: 5
                Repeater {
                    model: row.field.choices || []
                    Button {
                        required property var modelData
                        height: 34
                        objectName:"option-"+row.field.id+"-"+modelData.value
                        text: I18n.t(modelData.label)
                        selected: row.current === modelData.value
                        caption: I18n.t(row.field.label) + " · " + text
                        onClicked: panel.change(row.field.id, modelData.value, true)
                    }
                }
            }
        }
        Component {
            id: keyButton
            Button {
                objectName:"bind-"+row.field.id
                text: panel.keyLabel(row.current)
                caption: I18n.t(row.field.label) + " · " + text
                onClicked: panel.recordFor(row.field)
            }
        }
        Component {
            id: colorButton
            Controls.AbstractButton {
                id: choose
                width: 135; height: 39
                focusPolicy: Qt.StrongFocus
                Keys.onReturnPressed: click()
                Keys.onEnterPressed: click()
                Accessible.name: I18n.t(row.field.label) + " " + String(row.current)
                background: Rectangle {
                    radius: 12; color: panel.chip
                    border.width: choose.visualFocus ? 2 : 1
                    border.color: choose.visualFocus ? panel.focusRing : panel.borderColor
                    Label { x: 12; anchors.verticalCenter: parent.verticalCenter; text: String(row.current).toUpperCase(); size: 14; font.features: ({"tnum": 1}) }
                    Rectangle { width: 38; height: 29; x: 91; y: 5; radius: 9; color: row.current; border.width: 1; border.color: panel.borderColor }
                }
                onClicked: panel.pickColor(row.field)
            }
        }
    }

    function ensureActiveTabVisible(): void {
        if (tabStrip.contentWidth <= tabStrip.width) {
            tabStrip.contentX = 0
            return
        }
        const item = tabRepeater.itemAt(groupIndex)
        if (!item) return
        const left = item.x - 8
        const right = item.x + item.width + 8
        const maxX = Math.max(0, tabStrip.contentWidth - tabStrip.width)
        if (left < tabStrip.contentX) tabStrip.contentX = Math.max(0, left)
        else if (right > tabStrip.contentX + tabStrip.width) tabStrip.contentX = Math.min(maxX, right - tabStrip.width)
    }
    onGroupIndexChanged: Qt.callLater(panel.ensureActiveTabVisible)

    Rectangle {
        id: tabBar
        width: panel.width
        height: 46
        radius: Math.min(23, (panel.theme.curve ?? 21))
        color: Qt.tint(panel.cardBg, Qt.alpha(panel.ink, panel.isLight ? 0.03 : 0.04))
        enabled: panel.backendAvailable && !panel.loading
        Flickable {
            id: tabStrip
            anchors.fill: parent
            anchors.margins: 4
            clip: true
            contentWidth: tabs.implicitWidth
            contentHeight: height
            boundsBehavior: Flickable.StopAtBounds
            flickableDirection: Flickable.HorizontalFlick
            onWidthChanged: Qt.callLater(panel.ensureActiveTabVisible)
            onContentWidthChanged: Qt.callLater(panel.ensureActiveTabVisible)
            Row {
                id: tabs
                spacing: 4
                height: tabStrip.height
                Repeater {
                    id: tabRepeater
                    model: panel.visibleGroups
                    Button {
                        required property var modelData
                        required property int index
                        minWidth: 72
                        horizontalPad: 22
                        height: 38
                        flat: false
                        quiet: true
                        textSize: 13
                        objectName: "native-group-" + modelData.id
                        glyph: modelData.icon
                        text: modelData.id === "apps" ? I18n.t("Aplicativos") : I18n.t(modelData.title)
                        caption: I18n.t(modelData.title)
                        selected: panel.groupIndex === index
                        onSelectedChanged: if (selected) Qt.callLater(panel.ensureActiveTabVisible)
                        onClicked: panel.selectGroup(modelData.id)
                    }
                }
            }
        }
    }

    Column {
        anchors.top: parent.top
        anchors.topMargin: 56
        anchors.bottom: parent.bottom
        spacing: 12
        width: 317
        HyprPreviewCard {
            width: parent.width
            height: panel.isAppsGroup ? parent.height : 262
            editor: panel
            skin: panel.theme
            compact: false
        }
        Rectangle {
            visible: !panel.isAppsGroup
            width: parent.width
            height: Math.max(150, parent.height - 274)
            radius: 21
            color: panel.cardBg
            border.width: 0
            Label {
                x: 15; y: 16
                width: parent.width - 70
                size: 17; weight: 615
                text: panel.modified ? I18n.n(panel.modified, "%1 alteração", "%1 alterações") : panel.hyprland ? panel.compositorName : panel.live ? I18n.t("Sessão Jay") : panel.exists ? I18n.t("Perfil salvo") : I18n.t("Perfil de teste")
            }
            Button {
                x: parent.width - width - 15; y: 9; width: 40; height: 37
                objectName:"native-undo"
                glyph: "undo"
                caption: panel.history.length ? I18n.t("Desfazer mudança") : I18n.t("Restaurar cópia anterior")
                enabled: panel.ready && (panel.history.length || (panel.hasBackup && !panel.modified))
                onClicked: panel.undoDraft()
            }
            Label {
                x: 15; y: 49; width: parent.width - 30
                size: 13; weight: 435
                maximumLineCount: 3
                wrapMode: Text.Wrap
                color: panel.failure ? panel.errorColor : panel.faint
                text: panel.unavailable || I18n.message(panel.status) || (panel.modified && panel.group.id==="monitors" && panel.monitors.length>1 ?
                    I18n.t("Salve ou desfaça para trocar de monitor.") : panel.hyprland ? panel.resting : !panel.live ? I18n.t("O perfil separado vale para a próxima sessão Jay.") :
                    panel.original.auto_reload ? I18n.t("O Jay recarrega o perfil ao salvar.") : I18n.t("Recarregue o Jay após salvar as mudanças."))
            }
            Row {
                anchors.left: parent.left
                anchors.right: parent.right
                anchors.bottom: parent.bottom
                anchors.leftMargin: 14
                anchors.rightMargin: 14
                anchors.bottomMargin: 14
                spacing: 8
                Button {
                    width: (parent.width - 8) / 2
                    objectName:"native-reset"
                    enabled: panel.backendAvailable && !panel.loading
                    text: panel.failure ? I18n.t("Recarregar") : panel.group.id === "theme" ? I18n.t("Usar paleta") : I18n.t("Restaurar")
                    glyph: panel.group.id === "theme" ? "palette" : "restore"
                    onClicked: {
                        if (panel.failure) panel.request("read")
                        else if (panel.group.id === "theme") panel.takePalette()
                        else panel.defaults()
                    }
                }
                Button {
                    width: (parent.width - 8) / 2; selected: true
                    objectName:"native-save"
                    text: panel.loading ? I18n.t("Aguarde…") : panel.hyprland ? I18n.t("Aplicar") : I18n.t("Salvar")
                    glyph: "save"
                    enabled: panel.ready && (!panel.hyprland || panel.modified>0)
                    onClicked: if (panel.validKeys(panel.values)) panel.request("save")
                }
            }
        }
    }
    Shortcut {
        sequence:"Ctrl+S"
        enabled:panel.visible && panel.ready && panel.modified>0 && !panel.recordingKey && !panel.pickingColor && !panel.theme.model.folderDialog
        onActivated: if (panel.validKeys(panel.values)) panel.request("save")
    }

    // Default Apps view (Hyprland virtual tab)
    HyprDefaultApps {
        id: studioDefaultApps
        visible: panel.isAppsGroup
        anchors.top: parent.top; anchors.topMargin: 56
        anchors.left: parent.left; anchors.leftMargin: 329
        anchors.right: parent.right
        anchors.bottom: parent.bottom
        editor: panel
        skin: panel.theme
    }

    // Studio search + shortcut category bar for Hyprland
    Item {
        id: studioBar
        visible: !panel.isAppsGroup && panel.hyprland
        anchors.top: parent.top; anchors.topMargin: 56
        anchors.left: parent.left; anchors.leftMargin: 329
        anchors.right: parent.right
        height: 36
        Rectangle {
            width: Math.max(120, parent.width - studioRight.width - (studioRight.width ? 8 : 0))
            height: 36
            radius: 10
            color: panel.chip
            border.width: studioSearch.activeFocus ? 2 : 1
            border.color: studioSearch.activeFocus ? panel.focusRing : panel.borderColor
            Symbol { x: 10; anchors.verticalCenter: parent.verticalCenter; text: "search"; size: 17; color: panel.faint }
            Controls.TextField {
                id: studioSearch
                x: 34
                width: parent.width - (studioClear.visible ? 62 : 42)
                height: parent.height
                background: null
                padding: 0
                font.family: panel.theme.family
                font.pixelSize: 13
                color: panel.ink
                placeholderTextColor: panel.faint
                placeholderText: I18n.t("Pesquisar nesta seção…")
                Accessible.name: I18n.t("Pesquisar nesta seção")
                text: panel.query
                onTextChanged: if (panel.query !== text) { panel.query = text; list.contentY = 0 }
                Keys.onEscapePressed: panel.clearSearch()
            }
            Button {
                id: studioClear
                visible: !!studioSearch.text
                anchors.right: parent.right
                anchors.rightMargin: 4
                anchors.verticalCenter: parent.verticalCenter
                width: 26; height: 26; flat: true; glyph: "close"
                caption: I18n.t("Limpar busca")
                onClicked: { studioSearch.text = ""; panel.query = "" }
            }
        }
        Row {
            id: studioRight
            anchors.right: parent.right
            spacing: 6
            Button {
                visible: panel.modified > 0
                height: 36
                textSize: 12
                text: I18n.t("Só alterados")
                selected: panel.onlyModified
                onClicked: { panel.onlyModified = !panel.onlyModified; list.contentY = 0 }
            }
            Button {
                visible: panel.group.id === "shortcuts"
                height: 36
                textSize: 12
                glyph: "add"
                text: I18n.t("Novo atalho")
                selected: true
                enabled: panel.ready
                onClicked: panel.openCustomShortcutDialog(null)
            }
        }
    }

    Flow {
        id: studioChips
        visible: !panel.isAppsGroup && (panel.group.id === "shortcuts" || (panel.hyprland && panel.subCategoriesFor(panel.group.id).length > 0))
        anchors.top: studioBar.visible ? studioBar.bottom : parent.top
        anchors.topMargin: studioBar.visible ? 8 : 56
        anchors.left: parent.left; anchors.leftMargin: 329
        anchors.right: parent.right
        spacing: 5
        Repeater {
            model: panel.group.id === "shortcuts"
                ? (panel.hyprland ? ["Todos","Personalizados","Shell","Apps e som","Janelas","Espaços","Favoritos"] : ["Shell","Janelas","Espaços","Apps e som","Favoritos","Todos"])
                : panel.subCategoriesFor(panel.group.id)
            Button {
                required property string modelData
                height: 30
                textSize: 12
                text: I18n.t(modelData)
                selected: panel.group.id === "shortcuts" ? panel.keyGroup === modelData : panel.subGroup === modelData
                onClicked: {
                    if (panel.group.id === "shortcuts") panel.keyGroup = modelData
                    else panel.subGroup = modelData
                    list.contentY = 0
                }
            }
        }
    }

    Flickable {
        id: list
        visible: !panel.isAppsGroup
        anchors.top: studioChips.visible ? studioChips.bottom : (studioBar.visible ? studioBar.bottom : parent.top)
        anchors.topMargin: (studioChips.visible || studioBar.visible) ? 8 : 56
        anchors.left: parent.left; anchors.leftMargin: 329
        anchors.right: parent.right
        anchors.bottom: parent.bottom
        clip: true
        boundsBehavior: Flickable.StopAtBounds
        contentHeight: controls.height
        contentWidth: width
        enabled: panel.ready
        Controls.ScrollBar.vertical: Controls.ScrollBar { policy: Controls.ScrollBar.AsNeeded; width: 6 }
        Column {
            id: controls
            width: parent.width
            spacing: 4

            // Custom shortcuts header rows (Hyprland Studio)
            Column {
                visible: panel.hyprland && panel.group.id === "shortcuts" &&
                    (panel.keyGroup === "Personalizados" || panel.keyGroup === "Todos") &&
                    (panel.filteredCustomShortcuts.length > 0 || panel.keyGroup === "Personalizados")
                width: list.width - 10
                spacing: 6
                bottomPadding: 6

                Label {
                    visible: panel.filteredCustomShortcuts.length > 0
                    text: I18n.t("Atalhos personalizados") + " (" + panel.filteredCustomShortcuts.length + ")"
                    size: 13; weight: 620; color: panel.faint
                }
                Repeater {
                    model: panel.hyprland && panel.group.id === "shortcuts" &&
                        (panel.keyGroup === "Personalizados" || panel.keyGroup === "Todos")
                        ? panel.filteredCustomShortcuts : []
                    Rectangle {
                        id: sRow
                        required property var modelData
                        readonly property string kindLabel: modelData.kind === "app" ? I18n.t("Aplicativo")
                            : modelData.kind === "hypr" ? "Hyprland" : I18n.t("Ação da shell")
                        width: list.width - 10
                        height: 60
                        radius: Math.min(12, (panel.theme.corner ?? 10) + 2)
                        color: panel.cardBg
                        border.width: 1
                        border.color: panel.borderColor
                        Symbol {
                            x: 14
                            anchors.verticalCenter: parent.verticalCenter
                            text: sRow.modelData.kind === "app" ? "apps" : sRow.modelData.kind === "hypr" ? "web_asset" : "bolt"
                        }
                        Column {
                            x: 42
                            anchors.verticalCenter: parent.verticalCenter
                            width: Math.max(60, sBtns.x - x - 10)
                            Label { width: parent.width; text: sRow.modelData.label; size: 15; weight: 590 }
                            Label { width: parent.width; text: sRow.kindLabel + "  ·  " + sRow.modelData.target; size: 12; color: panel.faint }
                        }
                        Row {
                            id: sBtns
                            anchors.right: parent.right
                            anchors.rightMargin: 10
                            anchors.verticalCenter: parent.verticalCenter
                            spacing: 6
                            Button {
                                height: 32; textSize: 13
                                text: panel.keyLabel(sRow.modelData.key)
                                caption: sRow.modelData.label + " · " + text
                                onClicked: panel.recordFor({
                                    id: sRow.modelData.id,
                                    label: sRow.modelData.label,
                                    kind: "key",
                                    custom: true
                                })
                            }
                            Button {
                                width: 32; height: 32; flat: true; glyph: "edit"
                                caption: I18n.t("Editar atalho")
                                onClicked: panel.openCustomShortcutDialog(sRow.modelData)
                            }
                            Button {
                                width: 32; height: 32; flat: true; glyph: "delete"
                                caption: I18n.t("Remover atalho")
                                onClicked: panel.removeCustomShortcut(sRow.modelData.id)
                            }
                        }
                    }
                }
                Rectangle {
                    visible: panel.keyGroup === "Personalizados" && panel.filteredCustomShortcuts.length === 0
                    width: list.width - 10
                    height: 112
                    radius: 14
                    color: panel.cardBg
                    border.width: 1
                    border.color: panel.borderColor
                    Column {
                        anchors.centerIn: parent
                        spacing: 8
                        Label {
                            anchors.horizontalCenter: parent.horizontalCenter
                            text: I18n.t("Nenhum atalho personalizado ainda.")
                            weight: 600
                        }
                        Button {
                            anchors.horizontalCenter: parent.horizontalCenter
                            glyph: "add"
                            text: I18n.t("Novo atalho")
                            selected: true
                            enabled: panel.ready
                            onClicked: panel.openCustomShortcutDialog(null)
                        }
                    }
                }
            }

            Rectangle {
                id: matugenBorderCard
                visible: panel.hyprland && panel.group.id === "theme" && !panel.query.trim().length &&
                    (panel.subGroup === "Todos" || panel.subGroup === "Bordas")
                width: list.width - 10
                height: matugenCardCol.implicitHeight + 24
                radius: 18
                color: panel.cardBg
                border.width: panel.matugenBorders ? 1.5 : 1
                border.color: panel.matugenBorders ? Qt.alpha(panel.accent, 0.55) : Qt.alpha(panel.ink, panel.isLight ? 0.12 : 0.14)
                Column {
                    id: matugenCardCol
                    x: 18
                    y: 12
                    width: parent.width - 36
                    spacing: 10
                    Item {
                        width: parent.width
                        height: Math.max(40, matugenTextCol.implicitHeight)
                        Column {
                            id: matugenTextCol
                            anchors.left: parent.left
                            anchors.right: matugenSwitch.left
                            anchors.rightMargin: 12
                            anchors.verticalCenter: parent.verticalCenter
                            spacing: 2
                            Label {
                                width: parent.width
                                text: I18n.t("Bordas das janelas com o Matugen")
                                size: 15
                                weight: 590
                            }
                            Label {
                                width: parent.width
                                text: panel.borderSyncNote || I18n.t("Atualiza as bordas ativa e inativa do Hyprland quando a paleta muda.")
                                size: 12
                                color: panel.borderSyncPaused ? panel.errorColor : panel.faint
                                wrapMode: Text.WordWrap
                                elide: Text.ElideNone
                                maximumLineCount: 2
                            }
                        }
                        Controls.AbstractButton {
                            id: matugenSwitch
                            objectName: "toggle-matugen-borders"
                            anchors.right: parent.right
                            anchors.verticalCenter: parent.verticalCenter
                            width: 52
                            height: 40
                            enabled: panel.ready
                            hoverEnabled: true
                            focusPolicy: Qt.StrongFocus
                            Keys.onReturnPressed: click()
                            Keys.onEnterPressed: click()
                            Accessible.role: Accessible.CheckBox
                            Accessible.name: I18n.t("Bordas das janelas com o Matugen")
                            Accessible.checked: panel.matugenBorders
                            onClicked: panel.theme.model.profile.setTune("hyprMatugenBorders", !panel.matugenBorders)
                            background: Item {
                                Rectangle {
                                    anchors.centerIn: parent
                                    width: 49; height: 29; radius: 16
                                    color: panel.matugenBorders ? panel.accent : Qt.alpha(panel.ink, panel.isLight ? 0.2 : 0.24)
                                    border.width: matugenSwitch.visualFocus ? 2 : panel.matugenBorders ? 0 : 1
                                    border.color: matugenSwitch.visualFocus ? panel.focusRing : panel.borderColor
                                    Rectangle {
                                        width: 21; height: 21; radius: 12
                                        x: panel.matugenBorders ? 24 : 4; y: 4
                                        color: panel.matugenBorders ? panel.accentText : panel.accent
                                        Behavior on x { MotionNumber { prefs: panel.theme.preferences; base: 160; curveName: "expressiveFastEffects" } }
                                    }
                                }
                            }
                        }
                    }
                    Row {
                        visible: panel.matugenBorders
                        spacing: 8
                        Button {
                            height: 30
                            textSize: 12
                            horizontalPad: 16
                            selected: panel.matugenFullGradient
                            quiet: !selected
                            enabled: panel.ready
                            text: I18n.t("Gradiente completo")
                            onClicked: panel.theme.model.profile.setTune("hyprMatugenGradient", !panel.matugenFullGradient)
                        }
                    }
                }
            }

            Repeater {
                model: panel.filtered
                Field { required property var modelData; field: modelData }
            }
        }
    }
}
