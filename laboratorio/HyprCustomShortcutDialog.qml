pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls.Basic as Controls
import "Looks.js" as Looks

// Modal dialog for creating or editing a custom Hyprland shortcut.
// Never accepts raw shell strings; targets are picked from installed apps,
// allowlisted Ananta actions, or curated Hyprland Lua dispatchers.
Controls.Popup {
    id: dlg
    required property var editor
    required property var theme
    property var editingItem: null

    signal saved(var item)

    readonly property var host: theme.model
    readonly property var prefs: theme.preferences || host.profile
    readonly property color surface: Looks.popupSurface(theme)
    readonly property bool isLight: Looks.luminance(surface) >= 0.5
    readonly property color inkColor: Looks.fitAccent(theme.ink || "#f4f6fb", surface, 4.5)
    readonly property color mutedColor: Looks.fitAccent(theme.faint || theme.muted || Qt.alpha(inkColor, 0.72), surface, 4.5)
    readonly property color accentColor: theme.link || theme.accent || "#60cdff"
    readonly property color accentInk: Looks.foregroundFor(accentColor)
    readonly property color chipColor: theme.chip || theme.button || Qt.alpha(inkColor, isLight ? 0.08 : 0.14)
    readonly property color rimColor: Qt.alpha(inkColor, isLight ? 0.18 : 0.24)
    readonly property color errorColor: Looks.fitAccent(isLight ? "#b11d32" : "#f28b82", surface, 4.5)
    readonly property string uiFamily: theme.family || "Noto Sans"
    readonly property string symFamily: theme.symbolFamily || "Material Symbols Rounded"

    property string kind: "app"
    property string targetId: ""
    property string combo: ""
    property var heldMods: []
    property bool recording: false
    property string errorText: ""
    property string searchQuery: ""

    readonly property var shellActions: [
        { target: "terminal", label: I18n.t("Terminal padrão"), glyph: "terminal" },
        { target: "files", label: I18n.t("Arquivos padrão"), glyph: "folder" },
        { target: "browser", label: I18n.t("Navegador padrão"), glyph: "web_asset" },
        { target: "editor", label: I18n.t("Editor padrão"), glyph: "edit_note" },
        { target: "code", label: I18n.t("Editor de código"), glyph: "code" },
        { target: "media", label: I18n.t("Música e mídia"), glyph: "music_note" },
        { target: "chat", label: I18n.t("Conversas"), glyph: "notifications" },
        { target: "calc", label: I18n.t("Calculadora"), glyph: "grid_on" },
        { target: "images", label: I18n.t("Fotos e imagens"), glyph: "photo_library" },
        { target: "games", label: I18n.t("Jogos"), glyph: "games" },
        { target: "menu", label: I18n.t("Abrir lançador"), glyph: "apps" },
        { target: "search", label: I18n.t("Buscar"), glyph: "search" },
        { target: "dashboard", label: "Dashboard", glyph: "space_dashboard" },
        { target: "controls", label: I18n.t("Controles rápidos"), glyph: "tune" },
        { target: "notices", label: I18n.t("Notificações"), glyph: "notifications" },
        { target: "clipboard", label: I18n.t("Área de transferência"), glyph: "content_paste" },
        { target: "region", label: I18n.t("Capturar região"), glyph: "screenshot_region" },
        { target: "capture", label: I18n.t("Capturar tela"), glyph: "screenshot_monitor" },
        { target: "record-screen", label: I18n.t("Gravar tela"), glyph: "lens" },
        { target: "wallpaper", label: I18n.t("Escolher papel de parede"), glyph: "wallpaper" },
        { target: "wallpaper-random", label: I18n.t("Papel de parede aleatório"), glyph: "shuffle" },
        { target: "toggle-theme", label: I18n.t("Alternar tema claro e escuro"), glyph: "dark_mode" },
        { target: "lock", label: I18n.t("Bloquear"), glyph: "lock" },
        { target: "power-menu", label: I18n.t("Menu de energia"), glyph: "power_settings_new" },
        { target: "timer", label: I18n.t("Temporizadores"), glyph: "timer" },
        { target: "eyedropper", label: I18n.t("Conta-gotas"), glyph: "colors" },
        { target: "notepad", label: I18n.t("Bloco de notas"), glyph: "notes" },
        { target: "wellbeing", label: I18n.t("Bem-estar digital"), glyph: "favorite" },
        { target: "settings", label: I18n.t("Ajustes"), glyph: "settings" },
        { target: "bar", label: I18n.t("Mostrar a barra"), glyph: "view_compact" },
        { target: "widgets", label: I18n.t("Mostrar widgets"), glyph: "widgets" },
        { target: "mute", label: I18n.t("Silenciar som"), glyph: "volume_off" },
        { target: "mic", label: I18n.t("Silenciar microfone"), glyph: "mic_off" },
        { target: "volume-up", label: I18n.t("Aumentar volume"), glyph: "volume_up" },
        { target: "volume-down", label: I18n.t("Diminuir volume"), glyph: "volume_down" },
        { target: "brightness-up", label: I18n.t("Aumentar brilho"), glyph: "brightness_6" },
        { target: "brightness-down", label: I18n.t("Diminuir brilho"), glyph: "brightness_6" },
        { target: "next", label: I18n.t("Próxima faixa"), glyph: "skip_next" },
        { target: "prev", label: I18n.t("Faixa anterior"), glyph: "skip_previous" },
        { target: "toggle", label: I18n.t("Reproduzir ou pausar"), glyph: "play_arrow" }
    ]

    readonly property var hyprActions: [
        { target: "center_window", label: I18n.t("Centralizar janela"), glyph: "fit_screen" },
        { target: "pin_window", label: I18n.t("Fixar janela"), glyph: "lock" },
        { target: "toggle_split", label: I18n.t("Alternar divisão"), glyph: "swap_vert" },
        { target: "pseudo_tile", label: I18n.t("Pseudo-mosaico"), glyph: "grid_view" },
        { target: "close_window", label: I18n.t("Fechar janela"), glyph: "close" },
        { target: "toggle_fullscreen", label: I18n.t("Tela cheia"), glyph: "fullscreen" },
        { target: "toggle_floating", label: I18n.t("Flutuante ou em mosaico"), glyph: "open_in_full" },
        { target: "special_toggle", label: I18n.t("Alternar espaço especial"), glyph: "filter_none" },
        { target: "special_move", label: I18n.t("Enviar ao espaço especial"), glyph: "filter_none" },
        { target: "workspace_next", label: I18n.t("Próximo espaço"), glyph: "chevron_right" },
        { target: "workspace_prev", label: I18n.t("Espaço anterior"), glyph: "chevron_left" },
        { target: "move_left", label: I18n.t("Mover janela à esquerda"), glyph: "arrow_back" },
        { target: "move_right", label: I18n.t("Mover janela à direita"), glyph: "arrow_forward" },
        { target: "move_up", label: I18n.t("Mover janela acima"), glyph: "arrow_upward" },
        { target: "move_down", label: I18n.t("Mover janela abaixo"), glyph: "arrow_downward" },
        { target: "swap_left", label: I18n.t("Trocar janela à esquerda"), glyph: "arrow_back" },
        { target: "swap_right", label: I18n.t("Trocar janela à direita"), glyph: "arrow_forward" },
        { target: "swap_up", label: I18n.t("Trocar janela acima"), glyph: "arrow_upward" },
        { target: "swap_down", label: I18n.t("Trocar janela abaixo"), glyph: "arrow_downward" },
        { target: "group_toggle", label: I18n.t("Agrupar janela"), glyph: "groups" },
        { target: "group_next", label: I18n.t("Próxima no grupo"), glyph: "chevron_right" },
        { target: "group_prev", label: I18n.t("Anterior no grupo"), glyph: "chevron_left" }
    ]

    function fold(text: var): string {
        return String(text || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().trim()
    }

    readonly property var candidates: {
        const q = fold(searchQuery)
        let source = []
        if (kind === "app") {
            source = (prefs?.apps || []).map(a => ({
                target: String(a.id || "").replace(/^app:/, ""),
                label: a.name || "",
                glyph: "apps",
                iconName: a.entry?.icon || ""
            })).filter(a => /^[A-Za-z0-9._:@-]{1,160}$/.test(a.target) && !a.target.includes(".."))
        } else if (kind === "action") {
            source = shellActions
        } else {
            source = hyprActions
        }
        if (!q) return source
        return source.filter(item => fold(item.label).includes(q) || fold(item.target).includes(q))
    }

    anchors.centerIn: parent
    width: Math.max(300, Math.min(620, (parent?.width || 644) - 24))
    height: Math.max(320, Math.min(556, (parent?.height || 580) - 24))
    padding: 20
    modal: true
    focus: true
    Controls.Overlay.modal: Rectangle {
        color: Qt.alpha(dlg.isLight ? "#101218" : "#050609", dlg.isLight ? 0.30 : 0.58)
    }
    closePolicy: recording ? Controls.Popup.CloseOnPressOutside : (Controls.Popup.CloseOnEscape | Controls.Popup.CloseOnPressOutside)
    property bool freshOpen: true
    onAboutToShow: {
        if (freshOpen) { opacity = 0; scale = 0.98 }
        freshOpen = false
    }
    enter: Transition {
        MotionNumber {
            property: "opacity"; to: 1
            prefs: dlg.prefs
            token: "elementMove"; base: 165; curveName: "emphasizedDecel"
        }
        MotionNumber {
            property: "scale"; to: 1
            prefs: dlg.prefs
            token: "elementMove"; base: 165; curveName: "emphasizedDecel"
        }
    }
    exit: Transition {
        MotionNumber {
            property: "opacity"; to: 0
            prefs: dlg.prefs
            token: "elementMove"; base: 110; curveName: "emphasizedAccel"
        }
        MotionNumber {
            property: "scale"; to: 0.99
            prefs: dlg.prefs
            token: "elementMove"; base: 110; curveName: "emphasizedAccel"
        }
    }

    onOpened: {
        errorText = ""
        searchQuery = ""
        heldMods = []
        recording = false
        if (editingItem) {
            kind = editingItem.kind || "app"
            targetId = editingItem.target || ""
            combo = editingItem.key || ""
            nameField.text = editingItem.label || ""
        } else {
            kind = "app"
            targetId = ""
            combo = ""
            nameField.text = ""
        }
        searchField.text = ""
        Qt.callLater(() => (editingItem ? nameField : searchField).forceActiveFocus(Qt.TabFocusReason))
    }
    onClosed: {
        freshOpen = true
        recording = false
        editingItem = null
        errorText = ""
    }

    function captureKey(event: var): void {
        if (!recording) return
        event.accepted = true
        if (event.key === Qt.Key_Escape && !event.modifiers) {
            recording = false
            captureBtn.forceActiveFocus(Qt.TabFocusReason)
            return
        }
        if (event.isAutoRepeat || [Qt.Key_Shift, Qt.Key_Alt, Qt.Key_Control, Qt.Key_Meta, Qt.Key_Super_L, Qt.Key_Super_R].includes(event.key))
            return
        const mods = []
        if (event.modifiers & Qt.ControlModifier) mods.push("ctrl")
        if (event.modifiers & Qt.AltModifier) mods.push("alt")
        if (event.modifiers & Qt.MetaModifier) mods.push("logo")
        if (event.modifiers & Qt.ShiftModifier) mods.push("shift")
        const names = {
            [Qt.Key_Left]: "Left", [Qt.Key_Right]: "Right", [Qt.Key_Up]: "Up", [Qt.Key_Down]: "Down",
            [Qt.Key_Space]: "space", [Qt.Key_Return]: "Return", [Qt.Key_Enter]: "Return",
            [Qt.Key_Backspace]: "BackSpace", [Qt.Key_Delete]: "Delete", [Qt.Key_Tab]: "Tab", [Qt.Key_Backtab]: "Tab",
            [Qt.Key_Escape]: "Escape", [Qt.Key_Slash]: "slash", [Qt.Key_Comma]: "comma", [Qt.Key_Period]: "period",
            [Qt.Key_Minus]: "minus", [Qt.Key_Equal]: "equal", [Qt.Key_PageUp]: "Page_Up", [Qt.Key_PageDown]: "Page_Down",
            [Qt.Key_Home]: "Home", [Qt.Key_End]: "End", [Qt.Key_Insert]: "Insert", [Qt.Key_Print]: "Print",
            [Qt.Key_MonBrightnessUp]: "XF86MonBrightnessUp", [Qt.Key_MonBrightnessDown]: "XF86MonBrightnessDown",
            [Qt.Key_VolumeUp]: "XF86AudioRaiseVolume", [Qt.Key_VolumeDown]: "XF86AudioLowerVolume",
            [Qt.Key_VolumeMute]: "XF86AudioMute", [Qt.Key_MediaNext]: "XF86AudioNext", [Qt.Key_MediaPrevious]: "XF86AudioPrev"
        }
        const fkey = event.key >= Qt.Key_F1 && event.key <= Qt.Key_F12
        let code = names[event.key]
        if ((event.key >= Qt.Key_A && event.key <= Qt.Key_Z) || (event.key >= Qt.Key_0 && event.key <= Qt.Key_9))
            code = String.fromCharCode(event.key).toLowerCase()
        if (fkey) code = "F" + (1 + event.key - Qt.Key_F1)
        if (!code || (!mods.length && !fkey && !code.startsWith("XF86") && code !== "Print")) {
            errorText = I18n.t("Use uma tecla com Ctrl, Alt, Super ou Shift.")
            return
        }
        const next = mods.concat(code).join("-")
        applyCombo(next)
    }

    function applyCombo(next: string): void {
        const clash = editor.shortcutConflict ? editor.shortcutConflict(next, editingItem?.id || "") : ""
        if (clash) {
            errorText = I18n.t("Combinação em uso por %1.", [clash])
            return
        }
        combo = next
        recording = false
        errorText = ""
    }

    function makeId(): string {
        if (editingItem?.id) return editingItem.id
        const existing = new Set((editor.customShortcuts || []).map(c => c.id))
        const base = "custom_" + Date.now().toString(36).slice(-8)
        let candidate = base
        let seq = 1
        while (existing.has(candidate)) {
            candidate = base + "_" + seq
            seq++
        }
        return candidate
    }

    function submit(): void {
        const cleanLabel = nameField.text.trim()
        if (!targetId) {
            errorText = I18n.t("Escolha um aplicativo ou ação na lista acima.")
            return
        }
        if (!cleanLabel) {
            errorText = I18n.t("Informe um nome para o atalho.")
            nameField.forceActiveFocus()
            return
        }
        if (!combo) {
            errorText = I18n.t("Defina uma combinação de teclas.")
            return
        }
        const clash = editor.shortcutConflict ? editor.shortcutConflict(combo, editingItem?.id || "") : ""
        if (clash) {
            errorText = I18n.t("Combinação em uso por %1.", [clash])
            return
        }
        saved({
            id: makeId(),
            label: cleanLabel.slice(0, 60),
            key: combo,
            kind: kind,
            target: targetId
        })
        close()
    }

    component Txt: Text {
        property int size: 13
        property int weight: 520
        font.family: dlg.uiFamily
        font.pixelSize: size
        font.weight: weight
        font.variableAxes: ({ "wght": weight })
        textFormat: Text.PlainText
        color: dlg.inkColor
        elide: Text.ElideRight
        maximumLineCount: 1
        verticalAlignment: Text.AlignVCenter
    }
    component Sym: Text {
        property int size: 18
        font.family: dlg.symFamily
        font.pixelSize: size
        font.features: ({ "liga": 1 })
        color: dlg.accentColor
        verticalAlignment: Text.AlignVCenter
        horizontalAlignment: Text.AlignHCenter
        Accessible.ignored: true
    }
    component ActionBtn: Controls.AbstractButton {
        id: ab
        property string glyph: ""
        property bool primary: false
        property bool active: false
        property string hint: text
        implicitHeight: 36
        implicitWidth: Math.max(36, abRow.implicitWidth + 22)
        padding: 0
        opacity: enabled ? 1 : 0.42
        hoverEnabled: true
        focusPolicy: Qt.StrongFocus
        Accessible.name: hint
        Keys.onReturnPressed: click()
        Keys.onEnterPressed: click()
        scale: down && dlg.prefs?.motion !== false ? 0.97 : 1
        Behavior on scale { MotionNumber { prefs: dlg.prefs; base: 120; curveName: "expressiveFastEffects" } }
        background: Rectangle {
            radius: Math.min(height / 2, (dlg.theme.corner ?? 8) + 2)
            color: (ab.primary || ab.active) ? dlg.accentColor : dlg.chipColor
            border.width: ab.visualFocus ? 2 : 0
            border.color: dlg.inkColor
            Rectangle {
                anchors.fill: parent
                radius: parent.radius
                color: dlg.inkColor
                opacity: ab.enabled && ab.hovered ? 0.08 : 0
            }
        }
        contentItem: Item {
            Row {
                id: abRow
                anchors.centerIn: parent
                spacing: 6
                Sym {
                    visible: !!ab.glyph
                    text: ab.glyph
                    size: 17
                    color: (ab.primary || ab.active) ? dlg.accentInk : dlg.inkColor
                    anchors.verticalCenter: parent.verticalCenter
                }
                Txt {
                    visible: !!ab.text
                    text: ab.text
                    size: 13
                    weight: 575
                    color: (ab.primary || ab.active) ? dlg.accentInk : dlg.inkColor
                    anchors.verticalCenter: parent.verticalCenter
                }
            }
        }
    }

    background: Rectangle {
        radius: 22
        color: dlg.surface
        border.width: 1
        border.color: dlg.rimColor
    }

    contentItem: Item {
        id: body
        focus: true
        Keys.onPressed: event => dlg.captureKey(event)

        // Header
        Row {
            id: header
            width: parent.width
            height: 36
            spacing: 10
            Sym { text: "keyboard"; size: 24; anchors.verticalCenter: parent.verticalCenter }
            Txt {
                text: dlg.editingItem ? I18n.t("Editar atalho") : I18n.t("Novo atalho")
                size: 19
                weight: 650
                width: parent.width - 80
                anchors.verticalCenter: parent.verticalCenter
            }
            ActionBtn {
                width: 34
                height: 34
                glyph: "close"
                hint: I18n.t("Fechar")
                onClicked: dlg.close()
            }
        }

        Flickable {
            id: middleFlick
            anchors.top: header.bottom
            anchors.topMargin: 10
            anchors.bottom: footerRow.top
            anchors.bottomMargin: 8
            anchors.left: parent.left
            anchors.right: parent.right
            clip: true
            boundsBehavior: Flickable.StopAtBounds
            contentWidth: width
            contentHeight: form.y + form.implicitHeight
            Controls.ScrollBar.vertical: Controls.ScrollBar { policy: Controls.ScrollBar.AsNeeded; width: 6 }

        // Kind selector
        Row {
            id: kindRow
            y: 0
            width: parent.width
            spacing: 6
            Repeater {
                model: [
                    { id: "app", label: I18n.t("Aplicativo"), glyph: "apps" },
                    { id: "action", label: I18n.t("Ação da shell"), glyph: "bolt" },
                    { id: "hypr", label: I18n.t("Hyprland"), glyph: "web_asset" }
                ]
                ActionBtn {
                    required property var modelData
                    width: (kindRow.width - 12) / 3
                    text: modelData.label
                    glyph: modelData.glyph
                    active: dlg.kind === modelData.id
                    onClicked: {
                        if (dlg.kind !== modelData.id) {
                            dlg.kind = modelData.id
                            dlg.targetId = ""
                            dlg.searchQuery = ""
                            searchField.text = ""
                            dlg.errorText = ""
                        }
                    }
                }
            }
        }

        // Search input
        Rectangle {
            id: searchWrap
            y: kindRow.y + kindRow.height + 10
            width: parent.width
            height: 36
            radius: 10
            color: dlg.chipColor
            border.width: searchField.activeFocus ? 2 : 1
            border.color: searchField.activeFocus ? dlg.accentColor : dlg.rimColor
            Sym { x: 10; anchors.verticalCenter: parent.verticalCenter; text: "search"; size: 18; color: dlg.mutedColor }
            Controls.TextField {
                id: searchField
                x: 34
                width: parent.width - 42
                height: parent.height
                background: null
                padding: 0
                font.family: dlg.uiFamily
                font.pixelSize: 13
                color: dlg.inkColor
                placeholderTextColor: dlg.mutedColor
                placeholderText: I18n.t("Filtrar aplicativos e ações…")
                Accessible.name: I18n.t("Filtrar aplicativos e ações")
                onTextChanged: dlg.searchQuery = text
            }
        }

        // Picker list
        Rectangle {
            id: listBox
            y: searchWrap.y + searchWrap.height + 8
            width: parent.width
            height: Math.max(84, middleFlick.height - listBox.y - form.implicitHeight - 10)
            radius: 12
            color: Qt.alpha(dlg.inkColor, dlg.isLight ? 0.04 : 0.05)
            border.width: 1
            border.color: dlg.rimColor

            ListView {
                anchors.fill: parent
                anchors.margins: 4
                clip: true
                spacing: 3
                model: dlg.candidates
                boundsBehavior: Flickable.StopAtBounds
                Controls.ScrollBar.vertical: Controls.ScrollBar { width: 6 }
                delegate: Controls.AbstractButton {
                    id: opt
                    required property var modelData
                    readonly property bool selected: dlg.targetId === modelData.target
                    width: ListView.view.width - 6
                    height: 38
                    padding: 0
                    hoverEnabled: true
                    focusPolicy: Qt.StrongFocus
                    Accessible.name: modelData.label
                    Accessible.selected: selected
                    Keys.onReturnPressed: click()
                    Keys.onEnterPressed: click()
                    onClicked: {
                        dlg.targetId = modelData.target
                        if (!nameField.text.trim() || !dlg.editingItem) nameField.text = modelData.label
                        dlg.errorText = ""
                    }
                    background: Rectangle {
                        radius: 8
                        color: opt.selected ? Qt.alpha(dlg.accentColor, 0.2)
                            : opt.hovered ? Qt.alpha(dlg.inkColor, 0.08) : "transparent"
                        border.width: opt.visualFocus ? 2 : opt.selected ? 1 : 0
                        border.color: opt.visualFocus ? dlg.accentColor : Qt.alpha(dlg.accentColor, 0.65)
                    }
                    contentItem: Row {
                        leftPadding: 10
                        rightPadding: 10
                        spacing: 9
                        Item {
                            width: 20
                            height: 20
                            anchors.verticalCenter: parent.verticalCenter
                            Image {
                                id: optImg
                                anchors.fill: parent
                                visible: !!opt.modelData.iconName && status === Image.Ready
                                source: opt.modelData.iconName && dlg.host?.iconUrl ? (dlg.host.iconUrl(opt.modelData.iconName) || "") : ""
                                sourceSize: Qt.size(40, 40)
                                fillMode: Image.PreserveAspectFit
                                asynchronous: true
                            }
                            Sym {
                                anchors.centerIn: parent
                                visible: !optImg.visible
                                text: opt.modelData.glyph || "apps"
                                size: 17
                                color: opt.selected ? dlg.accentColor : dlg.mutedColor
                            }
                        }
                        Txt {
                            width: Math.max(80, opt.width - 78)
                            text: opt.modelData.label
                            weight: opt.selected ? 630 : 500
                            anchors.verticalCenter: parent.verticalCenter
                        }
                        Item {
                            width: 20
                            height: 20
                            anchors.verticalCenter: parent.verticalCenter
                            Sym {
                                anchors.centerIn: parent
                                visible: opt.selected
                                text: "check_circle"
                                size: 18
                            }
                        }
                    }
                }
            }
            Txt {
                visible: dlg.candidates.length === 0
                anchors.centerIn: parent
                text: I18n.t("Nenhum resultado")
                color: dlg.mutedColor
            }
        }

        // Name + Key combo
        Column {
            id: form
            y: listBox.y + listBox.height + 10
            width: parent.width
            spacing: 8

            Row {
                width: parent.width
                spacing: 8
                Txt {
                    text: I18n.t("Nome")
                    width: 68
                    weight: 600
                    anchors.verticalCenter: parent.verticalCenter
                }
                Rectangle {
                    width: parent.width - 76
                    height: 36
                    radius: 9
                    color: dlg.chipColor
                    border.width: nameField.activeFocus ? 2 : 1
                    border.color: nameField.activeFocus ? dlg.accentColor : dlg.rimColor
                    Controls.TextField {
                        id: nameField
                        anchors.fill: parent
                        leftPadding: 10
                        rightPadding: 10
                        background: null
                        font.family: dlg.uiFamily
                        font.pixelSize: 13
                        color: dlg.inkColor
                        maximumLength: 60
                        placeholderTextColor: dlg.mutedColor
                        placeholderText: I18n.t("Ex.: Abrir navegador")
                        Accessible.name: I18n.t("Nome do atalho")
                    }
                }
            }

            Row {
                width: parent.width
                spacing: 8
                Txt {
                    text: I18n.t("Teclas")
                    width: 68
                    weight: 600
                    anchors.verticalCenter: parent.verticalCenter
                }
                Rectangle {
                    width: parent.width - 76 - captureBtn.width - 8
                    height: 36
                    radius: 9
                    color: dlg.recording ? Qt.alpha(dlg.accentColor, 0.16) : dlg.chipColor
                    border.width: dlg.recording ? 2 : 1
                    border.color: dlg.recording ? dlg.accentColor : dlg.rimColor
                    Txt {
                        anchors.fill: parent
                        anchors.leftMargin: 12
                        anchors.rightMargin: 12
                        font.weight: 620
                        color: dlg.recording ? dlg.accentColor : dlg.combo ? dlg.inkColor : dlg.mutedColor
                        text: dlg.recording
                            ? I18n.t("Pressione a combinação…")
                            : dlg.combo ? dlg.editor.keyLabel(dlg.combo) : I18n.t("Nenhum atalho definido")
                    }
                }
                ActionBtn {
                    id: captureBtn
                    glyph: "keyboard"
                    text: dlg.recording ? I18n.t("Parar") : I18n.t("Capturar")
                    active: dlg.recording
                    onClicked: {
                        dlg.recording = !dlg.recording
                        dlg.errorText = ""
                        if (dlg.recording) body.forceActiveFocus()
                    }
                }
            }

            // Quick pointer composer for modifiers + common keys
            Flow {
                id: composerFlow
                width: parent.width
                spacing: 5
                Repeater {
                    model: ["ctrl", "alt", "logo", "shift"]
                    ActionBtn {
                        required property string modelData
                        height: 30
                        implicitWidth: Math.min(64, Math.max(48, Math.floor((composerFlow.width - 20) / 4)))
                        text: dlg.editor.keyLabel(modelData)
                        active: dlg.heldMods.includes(modelData)
                        onClicked: {
                            const m = modelData
                            dlg.heldMods = active ? dlg.heldMods.filter(x => x !== m) : dlg.heldMods.concat(m)
                            dlg.errorText = ""
                        }
                    }
                }
                Repeater {
                    model: ["Return", "space", "Tab", "Print"]
                    ActionBtn {
                        required property string modelData
                        height: 30
                        implicitWidth: Math.min(64, Math.max(48, Math.floor((composerFlow.width - 20) / 4)))
                        text: dlg.editor.keyLabel(modelData)
                        onClicked: {
                            if (modelData === "Print" || dlg.heldMods.length)
                                dlg.applyCombo(dlg.heldMods.concat(modelData).join("-"))
                            else
                                dlg.errorText = I18n.t("Escolha Ctrl, Alt, Super ou Shift primeiro.")
                        }
                    }
                }
            }

            // Inline error message
            Txt {
                width: parent.width
                height: 18
                color: dlg.errorColor
                size: 12
                weight: 560
                text: dlg.errorText
                Accessible.role: Accessible.AlertMessage
            }
        }
        }

        // Footer
        Row {
            id: footerRow
            anchors.bottom: parent.bottom
            anchors.right: parent.right
            spacing: 8
            ActionBtn {
                text: I18n.t("Cancelar")
                onClicked: dlg.close()
            }
            ActionBtn {
                primary: true
                glyph: "save"
                text: dlg.editingItem ? I18n.t("Salvar atalho") : I18n.t("Adicionar atalho")
                onClicked: dlg.submit()
            }
        }
    }
}
