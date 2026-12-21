pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Controls as Controls
import Quickshell
import Quickshell.Io

// Shared field editor. Jay keeps its original instance for mixed profiles.
// The Hyprland instance exists only on a verified desktop and owns its draft.
Item {
    id: panel
    required property var theme
    property bool hyprland: false
    // A temporary shell swap observes the current compositor. Reserving the
    // right to edit settings must not replay a previous launch's overrides.
    readonly property string entryOperation: hyprland && (!theme.model.dailyRequested ||
        Quickshell.env("ANANTA_DAILY_PERSISTENT")==="1") ? "restore" : "read"
    property var catalog: []
    property var availableIds: null
    readonly property var groups: !hyprland || !availableIds ? catalog :
        catalog.map(g=>Object.assign({}, g, {
            fields:g.fields.filter(f=>availableIds.includes(f.id)).map(f=>{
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
    readonly property var group: groups[groupIndex] || ({id:"",title:compositorName,icon:"tune",help:"",fields:[]})
    readonly property var fields: groups.reduce((acc, g) => acc.concat(g.fields), [])
    readonly property bool live: hyprland || theme.model.session
    readonly property bool backendAvailable: hyprland ?
        !!theme.model.compositor?.canEditHyprlandSettings : !!theme.model.compositor?.canUseJay
    readonly property string unavailable: backendAvailable ? "" : hyprland ?
        (theme.model.compositor?.hyprlandDesktop ?
            I18n.t("Os ajustes do Hyprland exigem o provedor de configuração Lua.") :
            I18n.t("Os ajustes exigem uma sessão Hyprland verificada.")) :
        I18n.t("Ajustes do Jay indisponíveis nesta sessão.")
    onBackendAvailableChanged: {
        if (backendAvailable) Qt.callLater(panel.readAvailableOutput)
        else stopRecording()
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
    property string pendingMeta: ""
    property var heldKeys: []
    // Preserve every supported value (including hidden blur variants) in the
    // draft. Only the visible form and search depend on the selected variant.
    readonly property string selectedBlur: hyprland ? values.decoration_blur_variant || "" : ""
    readonly property var visibleGroups: !hyprland ? groups : groups.map(g=>{
        if (g.id!=="effects") return g
        const variant=selectedBlur
        return Object.assign({}, g, {fields:g.fields.filter(f=>{
            const path=f.path || ""
            return !path.startsWith("decoration:blur:") || path.split(":").length<4 ||
                   path.startsWith("decoration:blur:"+variant+":")
        })})
    })
    readonly property var filtered: group.id === "shortcuts" ?
        group.fields.filter(f => keyGroup === "Todos" || categoryOf(f) === keyGroup) :
        visibleGroups[groupIndex]?.fields || []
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
    function pickColor(f:var):void {
        if (!ready || !f || !picker.parent) return
        colorField=f
        picker.selectedColor=values[f.id] ?? f.default
        picker.open()
    }
    function recordFor(f: var): void {
        if (!ready || !f || !record.parent) return
        heldKeys = []
        pendingMeta = ""
        shortcutError = ""
        shortcut = f
        record.open()
    }
    function release(e: var): void {
        if (shortcut?.id === "shell_launcher" && pendingMeta && [Qt.Key_Meta,Qt.Key_Super_L,Qt.Key_Super_R].includes(e.key)) {
            applyKey(pendingMeta)
            pendingMeta = ""
            e.accepted = true
        }
    }
    readonly property int modified: fields.filter(f => values[f.id] !== original[f.id]).length
    readonly property bool ready: backendAvailable && !loading && !!revision && groups.length > 0
    readonly property color accent: theme.accent
    readonly property color accentText: theme.accentText
    readonly property color ink: theme.ink
    readonly property color faint: theme.faint
    readonly property color chip: theme.chip
    readonly property color base: theme.base

    FileView {
        path: Quickshell.shellPath(panel.hyprland ? "adapters/hyprland/settings.json" : "jay.json")
        onLoaded: {
            panel.catalog = JSON.parse(text()).groups
            const initial = {}
            for (const f of panel.fields) initial[f.id] = f.default
            panel.original = initial
            panel.values = Object.assign({}, panel.original)
            panel.request(panel.entryOperation)
        }
        onLoadFailed: {
            panel.status = panel.hyprland ? "Não consegui ler as opções do Hyprland." : "Não consegui ler as opções do Jay."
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
            }
            panel.original = Object.assign({}, result.values)
            panel.values = Object.assign({}, result.values)
            panel.history = []
            panel.status = panel.lastOp === "save" ? (panel.hyprland?"Ajustes aplicados no Hyprland.":panel.live?"Perfil do Jay salvo.":"Perfil de teste salvo.") :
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
        if (!backendAvailable || loading || !fields.length) return
        if (op === "read" || op === "restore") {
            if (!connector) return
            usedConnector = connector
        }
        const payload = { op, connector: usedConnector, revision }
        if (op === "save") payload.values = values
        loading = true
        lastOp = op
        status = ""
        helper.command = hyprland ?
            [(Quickshell.env("ANANTA_PYTHON") || "python3"),"-ISB",Quickshell.shellPath("adapters/hyprland/settings.py"),JSON.stringify(payload)] :
            [(Quickshell.env("ANANTA_PYTHON") || "python3"), Quickshell.shellPath("jay_config.py"), JSON.stringify(payload)]
        helper.running = true
        watchdog.restart()
    }
    function selectGroup(id: string): void {
        const i = groups.findIndex(g => g.id === id)
        if (i < 0) return
        groupIndex = i
        list.contentY = 0
    }
    function snapshot(): void { history = history.slice(-49).concat([values]) }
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
            values = history[history.length - 1]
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
        const clash = fields.find(f => f.kind === "key" && f.id !== shortcut.id
                                 && values[f.id] && canonical(values[f.id]) === canonical(next))
        if (clash) {
            shortcutError = "Combinação em uso por “" + clash.label + "”."
            return
        }
        change(shortcut.id, next, true)
        record.close()
    }
    function takePalette(): void {
        const next = Object.assign({}, values)
        for (const field of fields) if (field.kind === "color") next[field.id] = theme.colors[field.role]
        snapshot()
        values = next
        status = hyprland ? "Paleta copiada. Salve para aplicar." : "Cores da shell copiadas para o Jay."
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
        property int textSize: 14
        property string caption: text
        implicitWidth: Math.max(36, contents.implicitWidth + 26)
        implicitHeight: 38
        hoverEnabled: true
        opacity: enabled ? 1 : .46
        Accessible.name: caption
        background: Rectangle {
            color: action.selected ? panel.accent : action.flat ? "#1b1b22" : panel.chip
            radius: height / 2
            border.color: "#fff"
            border.width: action.visualFocus ? 2 : 0
            Rectangle {
                anchors.fill: parent
                radius: parent.radius
                color: "#ffffff"
                opacity: action.down ? .18 : action.hovered ? .08 : 0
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
    readonly property bool pickingColor:picker.visible
    readonly property bool recordingKey:record.visible || confirmDisplay.visible
    function stopRecording():void {
        if (confirmDisplay.visible) confirmDisplay.close()
        if (record.visible) record.close()
        shortcut=null
        pendingMeta=""
        heldKeys=[]
        if (picker.visible) picker.close()
        colorField=null
    }
    Controls.Popup {
        id:confirmDisplay
        parent:panel.Controls.Overlay.overlay
        anchors.centerIn:parent
        width:Math.min(432,(parent?.width || 448)-16)
        height:172
        padding:20;modal:true;focus:true
        property int seconds: 15
        property bool decided:true
        function respond(keep:bool):void {
            if (decided) return
            decided=true
            if (helper.running) helper.write(keep?"keep\n":"cancel\n")
            close()
        }
        onClosed: if (!decided) respond(false)
        Timer {
            interval:1000;running:confirmDisplay.visible;repeat:true
            onTriggered:if (--confirmDisplay.seconds<=0) confirmDisplay.respond(false)
        }
        background: Rectangle { color:panel.base;radius:22;border.width:1;border.color:panel.chip }
        contentItem:Column {
            spacing:12
            Label {text:I18n.t("Manter a nova imagem?");size:21;weight:650}
            Label {
                width:parent.width;wrapMode:Text.Wrap;maximumLineCount:2;height:42
                text:I18n.t("A imagem anterior volta em %1 s.",[confirmDisplay.seconds])
                size:14;color:panel.faint
            }
            Row {
                anchors.right:parent.right;spacing:8
                Button {objectName:"display-revert";text:I18n.t("Reverter");onClicked:confirmDisplay.respond(false)}
                Button {objectName:"display-keep";text:I18n.t("Manter");selected:true;onClicked:confirmDisplay.respond(true)}
            }
        }
    }
    ColorPicker {
        id:picker; theme:panel.theme
        // A layer-shell window is recreated when the editor opens. Anchor
        // to the live panel, not to an overlay on the unparented popup.
        parent: panel.Controls.Overlay.overlay
        onClosed: panel.colorField=null
        title: I18n.t(panel.colorField?.label) || I18n.t("Escolher cor")
        onAccepted:result=>{if(panel.colorField) panel.change(panel.colorField.id,String(result).slice(-7).toLowerCase(),true)}
    }
    Controls.Popup {
        id: record
        parent: panel.Controls.Overlay.overlay
        anchors.centerIn: parent
        width: 588
        height: 455
        focus: true
        modal: true
        padding: 20
        closePolicy: Controls.Popup.CloseOnEscape | Controls.Popup.CloseOnPressOutside
        onOpened: grab.forceActiveFocus()
        onClosed: { panel.shortcut = null; panel.pendingMeta = ""; panel.heldKeys = [] }
        background: Rectangle {
            color: "#15151d"; radius: 24; border.width: 1; border.color: "#36ffffff"
        }
        contentItem: Item {
            id: grab
            focus: true
            Keys.onPressed: event => panel.capture(event)
            Keys.onReleased: event => panel.release(event)
            Column {
                anchors.fill: parent
                spacing: 11
                Symbol { text: "keyboard"; size: 39; anchors.horizontalCenter: parent.horizontalCenter }
                Label { size: 21; weight: 630; text: I18n.t(panel.shortcut?.label); anchors.horizontalCenter: parent.horizontalCenter }
                Label {
                    text: I18n.message(panel.shortcutError) || I18n.t("Pressione as teclas ou monte o atalho abaixo. Esc cancela.")
                    color: panel.shortcutError ? "#ffbeb3" : panel.faint
                    width: parent.width
                    horizontalAlignment: Text.AlignHCenter
                    maximumLineCount: 2; wrapMode: Text.Wrap
                }
            }
            Column {
                y: 132; width: parent.width; spacing:10
                Row {
                    anchors.horizontalCenter:parent.horizontalCenter
                    spacing:7
                    Repeater {
                        model:["ctrl","alt","logo","shift"]
                        Button {
                            required property string modelData
                            width:113; height:36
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
                            width:45; height:30; textSize:13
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
                            width:76; height:32; textSize:13
                            onClicked:{
                                if(panel.heldKeys.length) panel.applyKey(panel.heldKeys.concat(modelData).join("-"))
                                else panel.shortcutError = "Escolha um modificador acima."
                                grab.forceActiveFocus()
                            }
                        }
                    }
                }
            }
            Row {
                anchors.bottom: parent.bottom
                anchors.horizontalCenter: parent.horizontalCenter
                spacing: 12
                Button {
                    visible: panel.shortcut?.id==="shell_launcher"
                    text:I18n.t("Soltar Super esquerdo")
                    onClicked:panel.applyKey("Super_L")
                }
                Button {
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
        color: "#101013"
        radius: 10
        topLeftRadius: index === 0 ? 21 : 10
        topRightRadius: topLeftRadius
        bottomLeftRadius: index === panel.filtered.length-1 ? 21 : 10
        bottomRightRadius: bottomLeftRadius
        width: list.width - 10
        height: stacked ? 91 : field.help ? 78 : 65
        Rectangle {
            x: 8
            width: 5; height: 5; radius: 3
            color: panel.accent
            visible: row.dirty
            anchors.verticalCenter: parent.verticalCenter
        }
        Column {
            x: 20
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
            anchors.right: parent.right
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
        }
        Component {
            id: toggle
            Controls.AbstractButton {
                id: switchButton
                objectName:"toggle-"+row.field.id
                width: 52; height: 40
                Accessible.role: Accessible.CheckBox
                Accessible.name: I18n.t(row.field.label)
                Accessible.checked: !!row.current
                onClicked: panel.change(row.field.id, !row.current, true)
                background: Item {
                    Rectangle {
                        anchors.centerIn: parent
                        width: 49; height: 29; radius: 16
                        color: row.current ? panel.accent : "#3b3a40"
                        border.width: switchButton.visualFocus ? 2 : row.current ? 0 : 1
                        border.color: switchButton.visualFocus ? "white" : panel.faint
                        Rectangle {
                            width: 21; height: 21; radius: 12
                            x: row.current ? 24 : 4; y: 4
                            color: row.current ? panel.accentText : panel.accent
                            Behavior on x { NumberAnimation { duration: panel.theme.animate ? 160 : 0; easing.type: Easing.OutCubic } }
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
                width: row.width - 38; height: 39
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
                    height: 10
                    anchors.verticalCenter: parent.verticalCenter
                    width: drag.availableWidth
                    color: panel.chip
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
                    width: 9; height: 28; radius: 5
                    color: panel.accent
                    border.width: drag.visualFocus ? 2 : 0
                    border.color: "white"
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
                palette.window:panel.base
                palette.windowText:panel.ink
                palette.text:panel.ink
                palette.highlight:panel.accent
                palette.highlightedText:panel.accentText
                onActivated:i=>panel.change(row.field.id,row.field.choices[i].value,true)
                background:Rectangle {
                    radius:10
                    color:expandedChoice.hovered ? Qt.alpha(panel.accent,.25) : panel.chip
                    border.color:expandedChoice.visualFocus ? panel.accent : Qt.alpha(panel.ink,.15)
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
                    background:Rectangle {color:variant.highlighted?panel.accent:panel.base;radius:6}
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
                onClicked: {
                    panel.recordFor(row.field)
                }
            }
        }
        Component {
            id: colorButton
            Controls.AbstractButton {
                id: choose
                width: 135; height: 39
                Accessible.name: I18n.t(row.field.label) + " " + String(row.current)
                background: Rectangle {
                    radius: 12; color: "#202026"; border.width: choose.visualFocus ? 2 : 0; border.color: "white"
                    Label { x: 12; anchors.verticalCenter: parent.verticalCenter; text: String(row.current).toUpperCase(); size: 14 }
                    Rectangle { width: 38; height: 29; x: 91; y: 5; radius: 9; color: row.current }
                }
                onClicked: panel.pickColor(row.field)
            }
        }
    }

    Row {
        id: tabs
        height: 43
        spacing: 6
        enabled: panel.backendAvailable && !panel.loading
        Repeater {
            model: panel.groups
            Button {
                required property var modelData
                required property int index
                width: (panel.width - 6 * (panel.groups.length - 1)) / panel.groups.length
                height: 41
                flat: true
                objectName:"native-group-"+modelData.id
                glyph: modelData.icon
                text: I18n.t(modelData.title)
                selected: panel.groupIndex === index
                onClicked: panel.selectGroup(modelData.id)
            }
        }
    }

    Column {
        y: 56; spacing: 11
        width: 317
        Rectangle {
            width: parent.width; height: 251; radius: 21
            color: Qt.darker(panel.base, 1.43)
            Row {
                x: 15; y: 14
                spacing: 12
                Rectangle {
                    width: 45; height: 45; radius: 17
                    color: panel.accent
                    rotation: -8
                    Symbol { anchors.centerIn: parent; text: panel.group.icon; size: 23; color: panel.accentText; rotation: 8 }
                }
                Column {
                    anchors.verticalCenter: parent.verticalCenter
                    spacing: 2
                    Label { text: I18n.t(panel.group.title); size: 20; weight: 625 }
                    Label { text: I18n.t(panel.group.help); size: 13; color: panel.faint }
                }
            }
            Item {
                id: sample
                x: 15; y: 72; width: 287; height: 163
                readonly property var v: panel.values
                Rectangle {
                    id: monitor
                    visible: panel.group.id === "monitors"
                    anchors.horizontalCenter: parent.horizontalCenter
                    anchors.top: parent.top; anchors.topMargin: 11
                    width: 135; height: 76
                    rotation: panel.hyprland ? -90*(sample.v.monitor_transform || 0) : -Number(String(sample.v.monitor_transform ?? "").split("-")[1] || 0)
                    scale: Math.abs(rotation % 180) === 90 ? .68 : 1
                    color: panel.base; border.width: 3; border.color: panel.accent; radius: 8
                    Image {
                        anchors.fill: parent
                        anchors.margins: 5
                        source: panel.theme.model.fileUrl(panel.theme.model.activePath)
                        sourceSize.width: 320
                        fillMode: Image.PreserveAspectCrop
                    }
                    Rectangle {
                        width: 24 * (sample.v.monitor_scale || 1); height: width; radius: width / 2
                        anchors.centerIn: parent
                        color: panel.accent
                        Label { text:String(Math.max(1,panel.monitors.indexOf(panel.usedConnector)+1)); size: 16; color: panel.accentText; weight: 680; anchors.centerIn: parent }
                    }
                }
                Repeater {
                    model:monitor.visible && panel.monitors.length>1 ? [-1,1]:[]
                    Button {
                        required property int modelData
                        width:40;height:40;y:28;x:modelData<0?3:244
                        enabled:panel.ready && !panel.modified
                        caption:modelData<0?I18n.t("Monitor anterior"):I18n.t("Próximo monitor")
                        glyph:modelData<0?"chevron_left":"chevron_right"
                        onClicked:panel.cycleOutput(modelData)
                    }
                }
                Column {
                    anchors.horizontalCenter: parent.horizontalCenter
                    y: 103
                    visible: monitor.visible
                    spacing: 5
                    Label { anchors.horizontalCenter: parent.horizontalCenter; text: panel.usedConnector; size: 17; weight: 610 }
                    Label { anchors.horizontalCenter: parent.horizontalCenter; text: I18n.t("Escala de ") + Math.round((sample.v.monitor_scale || 1) * 100) + "%"; size: 14 }
                }
                Grid {
                    id: shortcuts
                    visible: panel.group.id === "shortcuts"
                    anchors.centerIn: parent
                    columns:2; spacing:6
                    Repeater {
                        model:["Shell","Janelas","Espaços","Apps e som","Favoritos","Todos"]
                        Button {
                            required property string modelData
                            text:I18n.t(modelData); width:139; height:43; textSize:14
                            selected:panel.keyGroup===modelData
                            onClicked:{ panel.keyGroup=modelData;list.contentY=0 }
                        }
                    }
                }
                Column {
                    id: mouse
                    visible: panel.group.id === "input"
                    anchors.centerIn: parent
                    spacing: 13
                    Rectangle {
                        width: 61; height: 90; radius: 31
                        anchors.horizontalCenter: parent.horizontalCenter
                        color: panel.chip
                        border.color: panel.accent; border.width: 2
                        Rectangle {
                            width: 24; height: 33; radius: 12
                            x: sample.v.pointer_left_handed ? 32 : 5; y: 9; color: panel.theme.tertiary
                        }
                        Rectangle { width: 12; height: 22; radius: 8; y: 16; x: 25; color: panel.ink }
                    }
                    Label { text: panel.hyprland ? I18n.t("Sensibilidade")+"   "+I18n.number(sample.v.input_sensitivity || 0) : I18n.t("Cursor de ") + (sample.v.cursor_size || 24) + " px"; anchors.horizontalCenter: parent.horizontalCenter; size: 17 }
                }
                Column {
                    id:keyboard
                    visible:panel.hyprland && panel.group.id==="keyboard"
                    anchors.centerIn:parent
                    spacing:14
                    Row {
                        spacing:5
                        Repeater {
                            model:sample.v.keyboard_layout==="br" || sample.v.keyboard_layout==="pt" ? ["J","K","L","Ç"] : ["J","K","L",";"]
                            Rectangle {
                                required property string modelData
                                width:48;height:49;radius:12
                                color:modelData==="Ç" ? panel.accent : panel.chip
                                Label {
                                    anchors.centerIn:parent;text:parent.modelData;size:19;weight:650
                                    color:parent.modelData==="Ç" ? panel.accentText : panel.ink
                                }
                            }
                        }
                    }
                    Label {
                        anchors.horizontalCenter:parent.horizontalCenter
                        text:I18n.t(panel.fields.find(f=>f.id==="keyboard_layout")?.choices.find(c=>c.value===sample.v.keyboard_layout)?.label || "")
                        size:16
                    }
                }
                Rectangle {
                    visible: !monitor.visible && !shortcuts.visible && !mouse.visible && !keyboard.visible
                    anchors.fill: parent
                    radius: 13
                    color: sample.v.theme_bg_color || "#101016"
                    readonly property real barSize: sample.v.show_bar ? Math.max(11, (sample.v.theme_bar_height || 28) * .52) : 0
                    Rectangle {
                        visible: !!sample.v.show_bar
                        x: 8; width: parent.width - 16; height: parent.barSize
                        y: sample.v.theme_bar_position === "top" ? 6 : parent.height - height - 6
                        color: sample.v.theme_bar_bg_color || "#141418"; radius: 3
                        Label {
                            x: 6; y: 0; height: parent.height
                            text: "1     2     3                                                          23:18"; size: 10
                            color: sample.v.theme_bar_status_text_color || panel.accent
                        }
                    }
                    Row {
                        readonly property real gap:panel.hyprland?Math.min(28,2+(sample.v.general_gaps_out || 0)*.43):8
                        x:gap;spacing:panel.hyprland?Math.min(42,2+(sample.v.general_gaps_in || 0)*.8):4
                        width:parent.width-2*x
                        y: gap + (sample.v.theme_bar_position === "top" ? parent.barSize : 0)
                        height: parent.height - 2*gap - parent.barSize
                        Repeater {
                            model: [I18n.t("Arquivos"), "Terminal"]
                            Rectangle {
                                required property int index
                                required property string modelData
                                readonly property real ratio:sample.v.general_layout==="master" ? (sample.v.master_mfact || .55) : sample.v.general_layout==="monocle" ? 1 : .56
                                width: (parent.width-parent.spacing)*(index===0 ? ratio : 1-ratio)
                                visible:width>1
                                height: parent.height
                                radius:Math.min(36,(sample.v.decoration_rounding || 0)*.72)
                                opacity:(index?sample.v.decoration_inactive_opacity:sample.v.decoration_active_opacity) ?? 1
                                color: "#22222b"
                                Behavior on width { NumberAnimation { duration:panel.theme.animate?140:0;easing.type:Easing.OutCubic } }
                                border.width: sample.v.theme_border_width ?? 2
                                border.color: (index === 0 ? sample.v.theme_focused_border_color : sample.v.theme_border_color) || panel.accent
                                Rectangle {
                                    visible: !!sample.v.show_titles
                                    anchors.top: parent.top
                                    anchors.left: parent.left
                                    anchors.right: parent.right
                                    anchors.margins: parent.border.width
                                    height: Math.max(14, (sample.v.theme_title_height || 26) * .55)
                                    color: (parent.index ? sample.v.theme_unfocused_title_bg_color : sample.v.theme_focused_title_bg_color) || panel.base
                                    Label {
                                        anchors.centerIn: parent
                                        text: parent.parent.modelData
                                        color: (parent.parent.index ? sample.v.theme_unfocused_title_text_color : sample.v.theme_focused_title_text_color) || panel.ink
                                        size: 11
                                    }
                                }
                                Symbol { anchors.centerIn: parent; text: parent.index ? "terminal" : "folder"; size: 25 }
                            }
                        }
                    }
                }
            }
        }
        Rectangle {
            width: parent.width
            height: 158
            radius: 21
            color: "#101013"
            Label {
                x: 15; y: 16
                size: 17; weight: 615
                text: panel.modified ? I18n.n(panel.modified, "%1 alteração", "%1 alterações") : panel.hyprland ? panel.compositorName : panel.live ? I18n.t("Sessão Jay") : panel.exists ? I18n.t("Perfil salvo") : I18n.t("Perfil de teste")
            }
            Button {
                x: 260; y: 9; width: 40; height: 37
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
                color: panel.failure ? "#ffb4af" : panel.faint
                text: panel.unavailable || I18n.message(panel.status) || (panel.modified && panel.group.id==="monitors" && panel.monitors.length>1 ?
                    I18n.t("Salve ou desfaça para trocar de monitor.") : panel.hyprland ? panel.resting : !panel.live ? I18n.t("O perfil separado vale para a próxima sessão Jay.") :
                    panel.original.auto_reload ? I18n.t("O Jay recarrega o perfil ao salvar.") : I18n.t("Recarregue o Jay após salvar as mudanças."))
            }
            Row {
                x: 14; y: 104
                spacing: 8
                Button {
                    width: 142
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
                    width: 138; selected: true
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
    Flickable {
        id: list
        anchors.top: parent.top; anchors.topMargin: 56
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
            Repeater {
                model: panel.filtered
                Field { required property var modelData; field: modelData }
            }
        }
    }
}
