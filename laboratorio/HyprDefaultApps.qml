pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls.Basic as Controls
import Quickshell
import Quickshell.Io
import "Looks.js" as Looks

// Interactive default-applications manager for Ananta (shell.json defaultApps)
// with optional per-user XDG MIME synchronization via default_apps.py.
Item {
    id: root
    required property var editor
    required property var skin

    readonly property var host: editor.theme?.model || skin.host || null
    readonly property var prefs: editor.theme?.preferences || skin.prefs || null
    readonly property var tools: host?.tools || null
    readonly property color surfaceBase: skin.sidebarColor || skin.surface || skin.editorCard || Looks.popupSurface(skin)
    readonly property bool isLight: Looks.luminance(surfaceBase) >= 0.5
    readonly property color inkColor: Looks.fitAccent(skin.ink || "#f4f6fb", surfaceBase, 4.5)
    readonly property color mutedColor: Looks.fitAccent(skin.muted || skin.faint || Qt.alpha(inkColor, 0.72), surfaceBase, 4.5)
    readonly property color accentColor: skin.link || skin.accent || "#60cdff"
    readonly property color accentInk: Looks.foregroundFor(accentColor)
    readonly property color chipColor: skin.button || skin.chip || Qt.alpha(inkColor, isLight ? 0.08 : 0.14)
    readonly property color borderLine: skin.border || Qt.alpha(inkColor, isLight ? 0.16 : 0.2)
    readonly property color errorColor: Looks.fitAccent(isLight ? "#b11d32" : "#f28b82", surfaceBase, 4.5)
    readonly property string uiFamily: skin.family || "Noto Sans"
    readonly property string symFamily: skin.symbolFamily || "Material Symbols Rounded"
    readonly property string pythonBin: Quickshell.env("ANANTA_PYTHON") || "python3"

    property string query: ""
    property bool syncXdg: true
    property bool xdgAvailable: false
    property var xdgMap: ({})
    property string xdgStatus: ""
    property bool xdgFailed: false
    property string pickingCategory: ""
    property string pickerQuery: ""
    property var pendingWrite: null
    property Item returnFocus: null
    readonly property bool pickerOpen: picker.visible
    readonly property bool searchInteracting: searchInput.activeFocus || !!searchInput.text
    function closePicker(): void { if (picker.visible) picker.close() }
    function clearSearch(): void { searchInput.text = ""; root.query = ""; root.forceActiveFocus() }

    readonly property var categories: [
        { id: "terminal", label: "Terminal", glyph: "terminal", xdg: false, hint: "TerminalEmulator" },
        { id: "files", label: I18n.t("Arquivos"), glyph: "folder", xdg: true, hint: "FileManager" },
        { id: "browser", label: I18n.t("Navegador"), glyph: "web_asset", xdg: true, hint: "WebBrowser" },
        { id: "editor", label: I18n.t("Editor de texto"), glyph: "edit_note", xdg: true, hint: "TextEditor" },
        { id: "code", label: I18n.t("Editor de código"), glyph: "code", xdg: false, hint: "Development" },
        { id: "media", label: I18n.t("Música e mídia"), glyph: "music_note", xdg: true, hint: "AudioVideo" },
        { id: "images", label: I18n.t("Fotos e imagens"), glyph: "photo_library", xdg: true, hint: "Graphics" },
        { id: "chat", label: I18n.t("Conversas"), glyph: "notifications", xdg: false, hint: "InstantMessaging" },
        { id: "calc", label: I18n.t("Calculadora"), glyph: "grid_on", xdg: false, hint: "Calculator" },
        { id: "games", label: I18n.t("Jogos"), glyph: "games", xdg: false, hint: "Game" }
    ]

    function fold(text: var): string {
        return String(text || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().trim()
    }

    readonly property var filteredCategories: {
        const q = fold(query)
        if (!q) return categories
        return categories.filter(c => {
            const resolved = root.prefs?.resolve ? root.prefs.resolve(c.id) : null
            return fold(c.label).includes(q) || fold(c.id).includes(q) || fold(resolved?.entry?.name || "").includes(q)
        })
    }

    readonly property var activeCategoryObj: categories.find(c => c.id === pickingCategory) || null

    readonly property var pickerApps: {
        const all = (prefs?.apps || []).slice()
        const hint = activeCategoryObj?.hint || ""
        const q = fold(pickerQuery)
        const matching = q ? all.filter(a => fold(a.name).includes(q) || fold(a.id).includes(q)) : all
        return matching.sort((a, b) => {
            const aFit = hint && a.entry?.categories?.includes(hint) ? 0 : 1
            const bFit = hint && b.entry?.categories?.includes(hint) ? 0 : 1
            if (aFit !== bFit) return aFit - bFit
            return String(a.name || "").localeCompare(String(b.name || ""))
        })
    }

    function readXdg(): void {
        if (xdgProc.running) return
        xdgProc.command = [pythonBin, "-ISB", Quickshell.shellPath("default_apps.py"), JSON.stringify({ op: "read" })]
        xdgProc.running = true
    }

    function applyXdg(category: string, appId: string): void {
        if (!syncXdg || !xdgAvailable) return
        const cat = categories.find(c => c.id === category)
        if (!cat?.xdg) return
        const clean = String(appId || "").replace(/^app:/, "")
        if (!clean) return
        const desktop = clean.endsWith(".desktop") ? clean : clean + ".desktop"
        if (!/^[A-Za-z0-9._:@-]{1,160}\.desktop$/.test(desktop) || desktop.includes("..")) return
        if (xdgProc.running) {
            pendingWrite = { category, desktop }
            return
        }
        xdgStatus = ""
        xdgFailed = false
        xdgProc.command = [pythonBin, "-ISB", Quickshell.shellPath("default_apps.py"),
            JSON.stringify({ op: "set", category, desktop })]
        xdgProc.running = true
    }

    function chooseApp(category: string, appId: string): void {
        const raw = String(appId || "").replace(/^app:/, "")
        prefs?.setDefaultApp(category, raw)
        if (raw) applyXdg(category, raw)
        picker.close()
    }

    Component.onCompleted: readXdg()
    Component.onDestruction: if (editor && "pickingApp" in editor && picker.visible)
        editor.pickingApp = false

    Process {
        id: xdgProc
        stdout: StdioCollector { id: xdgOut; waitForEnd: true }
        stderr: StdioCollector {}
        onExited: code => {
            let parsed = null
            try { parsed = JSON.parse(xdgOut.text.trim().split("\n").pop()) } catch (_) {}
            if (parsed?.ok) {
                root.xdgAvailable = parsed.available !== false
                if (parsed.xdg) root.xdgMap = parsed.xdg
                root.xdgFailed = false
                root.xdgStatus = parsed.available === false ? I18n.t("xdg-mime indisponível nesta sessão.") : ""
            } else {
                root.xdgFailed = true
                root.xdgStatus = parsed?.error || I18n.t("Não foi possível consultar o XDG.")
            }
            if (root.pendingWrite) {
                const next = root.pendingWrite
                root.pendingWrite = null
                root.applyXdg(next.category, next.desktop.replace(/\.desktop$/, ""))
            }
        }
    }

    component Txt: Text {
        property int size: 13
        property int weight: 520
        font.family: root.uiFamily
        font.pixelSize: size
        font.weight: weight
        font.variableAxes: ({ "wght": weight })
        textFormat: Text.PlainText
        color: root.inkColor
        elide: Text.ElideRight
        maximumLineCount: 1
        verticalAlignment: Text.AlignVCenter
    }
    component Sym: Text {
        property int size: 18
        font.family: root.symFamily
        font.pixelSize: size
        font.features: ({ "liga": 1 })
        color: root.accentColor
        verticalAlignment: Text.AlignVCenter
        horizontalAlignment: Text.AlignHCenter
        Accessible.ignored: true
    }
    component Btn: Controls.AbstractButton {
        id: btn
        property string glyph: ""
        property bool active: false
        property string hint: text
        implicitHeight: 34
        implicitWidth: Math.max(34, btnRow.implicitWidth + (text ? 22 : 10))
        padding: 0
        opacity: enabled ? 1 : 0.42
        hoverEnabled: true
        focusPolicy: Qt.StrongFocus
        Accessible.name: hint
        Keys.onReturnPressed: click()
        Keys.onEnterPressed: click()
        scale: down && root.prefs?.motion !== false ? 0.97 : 1
        Behavior on scale { MotionNumber { prefs: root.prefs; base: 120; curveName: "expressiveFastEffects" } }
        background: Rectangle {
            radius: Math.min(height / 2, (root.skin.corner ?? 10) + 6)
            color: btn.active ? root.accentColor : root.chipColor
            border.width: btn.visualFocus ? 2 : 0
            border.color: root.inkColor
            Rectangle {
                anchors.fill: parent
                radius: parent.radius
                color: root.inkColor
                opacity: btn.enabled && btn.hovered ? 0.08 : 0
            }
        }
        contentItem: Item {
            Row {
                id: btnRow
                anchors.centerIn: parent
                spacing: 5
                Sym {
                    visible: !!btn.glyph
                    text: btn.glyph
                    size: 16
                    color: btn.active ? root.accentInk : root.inkColor
                    anchors.verticalCenter: parent.verticalCenter
                }
                Txt {
                    visible: !!btn.text
                    text: btn.text
                    size: 12
                    weight: 590
                    color: btn.active ? root.accentInk : root.inkColor
                    anchors.verticalCenter: parent.verticalCenter
                }
            }
        }
    }

    // Header controls: search + XDG sync toggle
    Item {
        id: toolbar
        width: parent.width
        height: 36

        Rectangle {
            width: Math.max(60, parent.width - xdgBtn.width - 8)
            height: 36
            radius: 10
            color: root.chipColor
            border.width: searchInput.activeFocus ? 2 : 1
            border.color: searchInput.activeFocus ? root.accentColor : root.borderLine
            Sym { x: 10; anchors.verticalCenter: parent.verticalCenter; text: "search"; size: 17; color: root.mutedColor }
            Controls.TextField {
                id: searchInput
                x: 34
                width: parent.width - 42
                height: parent.height
                background: null
                padding: 0
                font.family: root.uiFamily
                font.pixelSize: 13
                color: root.inkColor
                placeholderTextColor: root.mutedColor
                placeholderText: I18n.t("Filtrar categorias…")
                Accessible.name: I18n.t("Filtrar categorias")
                onTextChanged: root.query = text
                Keys.onEscapePressed: root.clearSearch()
            }
        }

        Btn {
            id: xdgBtn
            anchors.right: parent.right
            height: 36
            glyph: root.syncXdg ? "check" : "sync"
            text: I18n.t("Sincronizar XDG")
            active: root.syncXdg && root.xdgAvailable
            enabled: root.xdgAvailable
            hint: I18n.t("Aplicar também nos padrões XDG do sistema")
            onClicked: root.syncXdg = !root.syncXdg
        }
    }

    Txt {
        id: statusLine
        y: toolbar.height + 4
        width: parent.width
        height: visible ? 18 : 0
        visible: !!root.xdgStatus
        size: 12
        color: root.xdgFailed ? root.errorColor : root.mutedColor
        text: I18n.message(root.xdgStatus)
    }

    ListView {
        id: list
        y: toolbar.height + (statusLine.visible ? 26 : 10)
        width: parent.width
        height: Math.max(80, root.height - y)
        clip: true
        spacing: 6
        boundsBehavior: Flickable.StopAtBounds
        model: root.filteredCategories
        Controls.ScrollBar.vertical: Controls.ScrollBar { width: 6 }
        delegate: Rectangle {
            id: row
            required property var modelData
            readonly property var resolved: root.prefs?.resolve ? root.prefs.resolve(modelData.id) : null
            readonly property bool custom: !!row.resolved?.customDefault
            readonly property string currentName: row.resolved?.entry?.name || I18n.t("Nenhum app encontrado")
            readonly property string xdgValue: modelData.xdg ? String(root.xdgMap[modelData.id] || "") : ""
            width: list.width - 8
            height: 64
            radius: Math.min(16, (root.skin.corner ?? 10) + 6)
            color: root.surfaceBase
            border.width: 1
            border.color: Qt.alpha(root.inkColor, root.isLight ? 0.10 : 0.08)

            Image {
                id: appIcon
                x: 14
                anchors.verticalCenter: parent.verticalCenter
                width: 30
                height: 30
                visible: !!row.resolved?.entry?.icon && status === Image.Ready
                source: row.resolved?.entry?.icon && root.host?.iconUrl ? (root.host.iconUrl(row.resolved.entry.icon) || "") : ""
                sourceSize: Qt.size(60, 60)
                fillMode: Image.PreserveAspectFit
                asynchronous: true
            }
            Rectangle {
                visible: !appIcon.visible
                x: 14
                anchors.verticalCenter: parent.verticalCenter
                width: 32
                height: 32
                radius: 9
                color: Qt.alpha(root.accentColor, 0.16)
                Sym { anchors.centerIn: parent; text: row.modelData.glyph; size: 19 }
            }

            Column {
                x: 56
                anchors.verticalCenter: parent.verticalCenter
                width: Math.max(80, actionRow.x - x - 12)
                spacing: 2
                Row {
                    spacing: 6
                    width: parent.width
                    Txt {
                        width: Math.min(implicitWidth, Math.max(40, parent.width - (customBadge.visible ? customBadge.width + 6 : 0) - (xdgBadge.visible ? xdgBadge.width + 6 : 0)))
                        text: row.modelData.label; size: 14; weight: 620
                    }
                    Rectangle {
                        id: customBadge
                        visible: row.custom
                        height: 17
                        width: customBadgeTxt.implicitWidth + 10
                        radius: 8
                        color: Qt.alpha(root.accentColor, 0.18)
                        anchors.verticalCenter: parent.verticalCenter
                        Txt {
                            id: customBadgeTxt
                            anchors.centerIn: parent
                            text: I18n.t("Personalizado")
                            size: 10
                            weight: 620
                            color: root.accentColor
                        }
                    }
                    Rectangle {
                        id: xdgBadge
                        visible: row.modelData.xdg && !!row.xdgValue
                        height: 17
                        width: xdgBadgeTxt.implicitWidth + 10
                        radius: 8
                        color: root.chipColor
                        anchors.verticalCenter: parent.verticalCenter
                        Txt {
                            id: xdgBadgeTxt
                            anchors.centerIn: parent
                            text: "XDG"
                            size: 10
                            weight: 600
                            color: root.mutedColor
                        }
                    }
                }
                Txt {
                    width: parent.width
                    text: row.currentName + (row.xdgValue ? "  ·  " + row.xdgValue : "")
                    size: 12
                    color: root.mutedColor
                }
            }

            Row {
                id: actionRow
                anchors.right: parent.right
                anchors.rightMargin: 12
                anchors.verticalCenter: parent.verticalCenter
                spacing: 6
                Btn {
                    visible: row.custom
                    glyph: "restart_alt"
                    hint: I18n.t("Voltar ao automático")
                    onClicked: root.chooseApp(row.modelData.id, "")
                }
                Item {
                    width: openAppBtn.width; height: openAppBtn.height
                    HoverHandler { id: openAppHover }
                    Btn {
                        id: openAppBtn
                        glyph: "open_in_new"
                        hint: row.resolved?.entry ? I18n.t("Abrir aplicativo") : I18n.t("Aplicativo configurado ausente")
                        enabled: !!row.resolved?.entry
                        onClicked: if (root.tools) root.tools.action(row.modelData.id, true)
                    }
                    Controls.ToolTip.visible: !openAppBtn.enabled && openAppHover.hovered
                    Controls.ToolTip.delay: 400
                    Controls.ToolTip.text: I18n.t("Aplicativo configurado ausente")
                }
                Btn {
                    text: I18n.t("Alterar")
                    active: true
                    hint: row.modelData.label + " · " + I18n.t("Alterar")
                    onClicked: {
                        root.returnFocus = root.Window.window?.activeFocusItem ?? null
                        root.pickingCategory = row.modelData.id
                        root.pickerQuery = ""
                        pickerSearch.text = ""
                        picker.open()
                    }
                }
            }
        }
        Column {
            anchors.centerIn: parent
            spacing: 10
            width: Math.min(list.width - 32, 260)
            visible: root.filteredCategories.length === 0
            Txt {
                width: parent.width
                horizontalAlignment: Text.AlignHCenter
                text: I18n.t("Nenhuma categoria encontrada")
                size: 13
                color: root.mutedColor
            }
            Btn {
                visible: !!root.query
                x: (parent.width - width) / 2
                text: I18n.t("Limpar busca")
                onClicked: root.clearSearch()
            }
        }
    }

    Controls.Popup {
        id: picker
        parent: root.Controls.Overlay.overlay
        anchors.centerIn: parent
        width: Math.max(280, Math.min(480, (parent?.width || 504) - 24))
        height: Math.max(260, Math.min(470, (parent?.height || 494) - 24))
        padding: 18
        modal: true
        focus: true
        Controls.Overlay.modal: Rectangle {
            color: Qt.alpha(root.isLight ? "#101218" : "#050609", root.isLight ? 0.30 : 0.58)
        }
        closePolicy: pickerSearch.text ? Controls.Popup.CloseOnPressOutside : (Controls.Popup.CloseOnEscape | Controls.Popup.CloseOnPressOutside)
        onOpened: pickerSearch.forceActiveFocus()
        onVisibleChanged: if (root.editor && "pickingApp" in root.editor) root.editor.pickingApp = visible
        onClosed: {
            const target = root.returnFocus
            root.returnFocus = null
            if (target?.visible && target.enabled)
                Qt.callLater(() => target.forceActiveFocus(Qt.TabFocusReason))
        }
        background: Rectangle {
            radius: 20
            color: Looks.popupSurface(root.skin)
            border.width: 1
            border.color: root.borderLine
        }
        contentItem: Item {
            Row {
                id: pHead
                width: parent.width
                height: 34
                Txt {
                    width: parent.width - 38
                    anchors.verticalCenter: parent.verticalCenter
                    size: 17
                    weight: 640
                    text: (root.activeCategoryObj?.label || "") + " · " + I18n.t("Escolher app")
                }
                Btn {
                    width: 32
                    height: 32
                    glyph: "close"
                    hint: I18n.t("Fechar")
                    onClicked: picker.close()
                }
            }
            Rectangle {
                id: pSearchWrap
                y: pHead.height + 8
                width: parent.width
                height: 36
                radius: 10
                color: root.chipColor
                border.width: pickerSearch.activeFocus ? 2 : 1
                border.color: pickerSearch.activeFocus ? root.accentColor : root.borderLine
                Sym { x: 10; anchors.verticalCenter: parent.verticalCenter; text: "search"; size: 17; color: root.mutedColor }
                Controls.TextField {
                    id: pickerSearch
                    x: 34
                    width: parent.width - 42
                    height: parent.height
                    background: null
                    padding: 0
                    font.family: root.uiFamily
                    font.pixelSize: 13
                    color: root.inkColor
                    placeholderTextColor: root.mutedColor
                    placeholderText: I18n.t("Pesquisar aplicativos…")
                    Accessible.name: I18n.t("Pesquisar aplicativos")
                    onTextChanged: root.pickerQuery = text
                    Keys.onEscapePressed: event => {
                        if (text) { text = ""; event.accepted = true }
                        else { picker.close(); event.accepted = true }
                    }
                }
            }
            ListView {
                anchors.top: pSearchWrap.bottom
                anchors.topMargin: 8
                anchors.bottom: pFooter.top
                anchors.bottomMargin: 8
                id: pickerList
                width: parent.width
                clip: true
                spacing: 4
                model: root.pickerApps
                boundsBehavior: Flickable.StopAtBounds
                Controls.ScrollBar.vertical: Controls.ScrollBar { width: 6 }
                delegate: Controls.AbstractButton {
                    id: appRow
                    required property var modelData
                    readonly property string rawId: String(modelData.id || "").replace(/^app:/, "")
                    readonly property bool active: root.prefs?.defaultApps?.[root.pickingCategory] === rawId
                    width: ListView.view.width - 6
                    height: 44
                    padding: 0
                    hoverEnabled: true
                    focusPolicy: Qt.StrongFocus
                    Accessible.name: modelData.name
                    Accessible.selected: active
                    Keys.onReturnPressed: click()
                    Keys.onEnterPressed: click()
                    onClicked: root.chooseApp(root.pickingCategory, appRow.rawId)
                    background: Rectangle {
                        radius: 10
                        color: appRow.active ? Qt.alpha(root.accentColor, 0.2)
                            : appRow.hovered ? Qt.alpha(root.inkColor, 0.08) : "transparent"
                        border.width: appRow.visualFocus ? 2 : appRow.active ? 1 : 0
                        border.color: root.accentColor
                    }
                    contentItem: Row {
                        leftPadding: 10
                        rightPadding: 10
                        spacing: 10
                        Item {
                            width: 24
                            height: 24
                            anchors.verticalCenter: parent.verticalCenter
                            Image {
                                id: appRowIcon
                                anchors.fill: parent
                                visible: !!appRow.modelData.entry?.icon && status === Image.Ready
                                source: appRow.modelData.entry?.icon && root.host?.iconUrl ? (root.host.iconUrl(appRow.modelData.entry.icon) || "") : ""
                                sourceSize: Qt.size(48, 48)
                                fillMode: Image.PreserveAspectFit
                                asynchronous: true
                            }
                            Sym {
                                anchors.centerIn: parent
                                visible: !appRowIcon.visible
                                text: root.activeCategoryObj?.glyph || "apps"
                                size: 18
                                color: root.mutedColor
                            }
                        }
                        Column {
                            width: Math.max(80, appRow.width - 84)
                            anchors.verticalCenter: parent.verticalCenter
                            Txt { width: parent.width; text: appRow.modelData.name; weight: appRow.active ? 630 : 520 }
                            Txt { width: parent.width; text: appRow.rawId; size: 11; color: root.mutedColor }
                        }
                        Item {
                            width: 20
                            height: 20
                            anchors.verticalCenter: parent.verticalCenter
                            Sym {
                                anchors.centerIn: parent
                                visible: appRow.active
                                text: "check_circle"
                                size: 18
                            }
                        }
                    }
                }
                Column {
                    anchors.centerIn: parent
                    spacing: 10
                    width: Math.min(pickerList.width - 32, 260)
                    visible: root.pickerApps.length === 0
                    Txt {
                        width: parent.width
                        horizontalAlignment: Text.AlignHCenter
                        text: I18n.t("Nenhum aplicativo encontrado")
                        size: 13
                        color: root.mutedColor
                    }
                    Btn {
                        visible: !!root.pickerQuery
                        x: (parent.width - width) / 2
                        text: I18n.t("Limpar busca")
                        onClicked: pickerSearch.text = ""
                    }
                }
            }
            Row {
                id: pFooter
                anchors.bottom: parent.bottom
                anchors.right: parent.right
                spacing: 8
                Btn {
                    text: I18n.t("Automático")
                    onClicked: root.chooseApp(root.pickingCategory, "")
                }
                Btn {
                    text: I18n.t("Fechar")
                    onClicked: picker.close()
                }
            }
        }
    }
}
