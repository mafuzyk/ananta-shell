pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls.Basic as Controls

Item {
    id: page
    required property var view
    readonly property var editor: view.nativeEditor
    readonly property var skin: view.skin
    readonly property bool keys: editor.group.id === "shortcuts"
    readonly property bool appsPage: editor.hyprland && editor.group.id === "apps"
    readonly property bool monitors: editor.group.id === "monitors"
    readonly property bool themeColors: editor.group.id === "theme"
    readonly property var categories: editor.hyprland
        ? ["Todos", "Personalizados", "Shell", "Apps e som", "Janelas", "Espaços", "Favoritos"]
        : ["Shell", "Janelas", "Espaços", "Apps e som", "Favoritos", "Todos"]
    readonly property var subCategories: editor.hyprland ? editor.subCategoriesFor(editor.group.id) : []
    readonly property var customRows: page.keys && editor.hyprland ? (editor.filteredCustomShortcuts || []) : []
    readonly property bool showCustom: page.keys && editor.hyprland &&
        (editor.keyGroup === "Personalizados" || editor.keyGroup === "Todos")
    readonly property real margin: skin.pad
    readonly property bool interacting: appsPage ? defaultAppsView.searchInteracting : (searchInput.activeFocus || !!searchInput.text)

    function cancelInput(): void {
        if (appsPage) defaultAppsView.clearSearch()
        else { searchInput.text = ""; page.editor.query = ""; page.forceActiveFocus() }
    }
    function revealField(): void {
        const i = editor.filtered.findIndex(f => f.id === view.highlight)
        if (i >= 0) list.positionViewAtIndex(i, ListView.Center)
    }
    function resetScroll(): void {
        if (list) list.positionViewAtBeginning()
    }
    component Label: DeskLabel { theme: page.skin; size: page.skin.body }
    component Button: SettingsButton { skin: page.skin }

    // Interactive preview banner for Hyprland groups
    HyprPreviewCard {
        id: previewCard
        visible: page.editor.hyprland && !page.appsPage && page.height >= 470
        x: page.margin
        y: page.skin.mac ? 4 : 10
        width: page.width - 2 * x
        height: visible ? 104 : 0
        editor: page.editor
        skin: page.skin
        compact: true
    }

    // Search + modified filter + action bar
    Item {
        id: toolBar
        visible: !page.appsPage
        x: page.margin
        y: previewCard.visible ? previewCard.y + previewCard.height + 8 : (page.skin.mac ? 3 : 12)
        width: page.width - 2 * x
        height: page.editor.hyprland || page.monitors || page.themeColors ? 34 : 0

        Rectangle {
            id: searchBox
            visible: page.editor.hyprland
            width: Math.max(120, parent.width - rightActions.width - (rightActions.width ? 8 : 0))
            height: 34
            radius: Math.min(8, page.skin.corner + 2)
            color: page.skin.button
            border.width: searchInput.activeFocus ? 2 : 1
            border.color: searchInput.activeFocus ? page.skin.accent : page.skin.border
            Label {
                x: 9
                height: parent.height
                glyph: "search"
                size: 17
                color: page.skin.muted
            }
            Controls.TextField {
                id: searchInput
                x: 31
                width: parent.width - (clearBtn.visible ? 58 : 38)
                height: parent.height
                background: null
                padding: 0
                color: page.skin.ink
                placeholderTextColor: page.skin.muted
                font.family: page.skin.family
                font.pixelSize: 13
                placeholderText: I18n.t("Pesquisar nesta seção…")
                Accessible.name: I18n.t("Pesquisar nesta seção")
                text: page.editor.query
                onTextChanged: if (page.editor.query !== text) { page.editor.query = text; page.resetScroll() }
                Keys.onEscapePressed: page.cancelInput()
            }
            Button {
                id: clearBtn
                visible: !!searchInput.text
                anchors.right: parent.right
                anchors.rightMargin: 3
                anchors.verticalCenter: parent.verticalCenter
                width: 24
                height: 24
                plain: true
                glyph: "close"
                iconSize: 15
                hint: I18n.t("Limpar busca")
                onClicked: { searchInput.text = ""; page.editor.query = "" }
            }
        }

        Label {
            visible: !page.editor.hyprland && (page.monitors || page.themeColors)
            width: parent.width - rightActions.width - 8
            height: 34
            text: page.monitors ? I18n.t("Tela atual  ·  ") + page.editor.usedConnector : I18n.t(page.editor.group.help)
            size: page.skin.body
            weight: 610
        }

        Row {
            id: rightActions
            anchors.right: parent.right
            spacing: 6
            Button {
                visible: page.themeColors && page.editor.hyprland
                height: 34
                text: I18n.t("Bordas pelo Matugen")
                primary: !!page.view.prefs?.setup?.hyprMatugenBorders
                onClicked: page.view.prefs.setTune("hyprMatugenBorders", !page.view.prefs.setup.hyprMatugenBorders)
            }
            Button {
                visible: page.editor.hyprland && page.editor.modified > 0
                height: 34
                text: I18n.t("Só alterados")
                primary: page.editor.onlyModified
                textSize: 12
                onClicked: { page.editor.onlyModified = !page.editor.onlyModified; page.resetScroll() }
            }
            Button {
                visible: page.monitors || page.themeColors
                height: 34
                text: page.monitors ? I18n.t("Próxima tela") : I18n.t("Usar cores da shell")
                enabled: page.editor.ready && (!page.monitors || (!page.editor.modified && page.editor.monitors.length > 1))
                onClicked: page.monitors ? page.editor.cycleOutput(1) : page.editor.takePalette()
            }
            Button {
                visible: page.keys && page.editor.hyprland
                height: 34
                glyph: "add"
                text: I18n.t("Novo atalho")
                primary: true
                enabled: page.editor.ready
                onClicked: page.editor.openCustomShortcutDialog(null)
            }
        }
    }

    // Responsive category/sub-category filter chips (no brittle width math)
    Flow {
        id: chips
        visible: !page.appsPage && (page.keys || page.subCategories.length > 0)
        x: page.margin
        y: toolBar.y + toolBar.height + (toolBar.height ? 8 : 0)
        width: page.width - 2 * x
        spacing: 5

        Repeater {
            model: page.keys ? page.categories : page.subCategories
            Button {
                required property string modelData
                height: 30
                text: I18n.t(modelData)
                textSize: page.skin.mac ? 12 : 13
                primary: page.keys ? page.editor.keyGroup === modelData : page.editor.subGroup === modelData
                onClicked: {
                    if (page.keys) page.editor.keyGroup = modelData
                    else page.editor.subGroup = modelData
                    page.resetScroll()
                }
            }
        }
    }

    // Default Apps view
    HyprDefaultApps {
        id: defaultAppsView
        visible: page.appsPage
        x: page.margin
        y: page.skin.mac ? 8 : 14
        width: page.width - 2 * x
        height: Math.max(1, appsFoot.y - y - 10)
        editor: page.editor
        skin: page.skin
    }

    // Main settings & shortcuts list
    ListView {
        id: list
        visible: !page.appsPage
        x: page.margin
        y: (chips.visible ? chips.y + chips.height + 8 : toolBar.y + toolBar.height + 8)
        width: parent.width - 2 * x
        height: Math.max(1, footer.y - y - 8)
        model: page.editor.keyGroup === "Personalizados" && page.keys && page.editor.hyprland ? [] : page.editor.filtered
        boundsBehavior: Flickable.StopAtBounds
        clip: true
        reuseItems: true
        spacing: page.skin.line

        header: Column {
            visible: page.showCustom && (page.customRows.length > 0 || page.editor.keyGroup === "Personalizados")
            width: list.width - 6
            spacing: 6
            bottomPadding: 8

            Label {
                visible: page.customRows.length > 0
                text: I18n.t("Atalhos personalizados") + " (" + page.customRows.length + ")"
                size: 13
                weight: 630
                color: page.skin.muted
            }

            Repeater {
                model: page.showCustom ? page.customRows : []
                Rectangle {
                    id: cRow
                    required property var modelData
                    readonly property string kindLabel: modelData.kind === "app" ? I18n.t("Aplicativo")
                        : modelData.kind === "hypr" ? "Hyprland" : I18n.t("Ação da shell")
                    width: list.width - 6
                    height: 56
                    radius: page.skin.corner
                    color: page.skin.surface
                    border.width: 1
                    border.color: page.skin.border

                    Label {
                        x: 14
                        anchors.verticalCenter: parent.verticalCenter
                        glyph: cRow.modelData.kind === "app" ? "apps" : cRow.modelData.kind === "hypr" ? "web_asset" : "bolt"
                        size: 19
                        color: page.skin.accent
                    }
                    Column {
                        x: 42
                        anchors.verticalCenter: parent.verticalCenter
                        width: Math.max(60, cActions.x - x - 10)
                        spacing: 1
                        Label { width: parent.width; text: cRow.modelData.label; weight: 600; size: page.skin.body }
                        Label {
                            width: parent.width
                            text: cRow.kindLabel + "  ·  " + cRow.modelData.target
                            size: 12
                            color: page.skin.muted
                        }
                    }
                    Row {
                        id: cActions
                        anchors.right: parent.right
                        anchors.rightMargin: 10
                        anchors.verticalCenter: parent.verticalCenter
                        spacing: 5
                        Button {
                            height: 30
                            text: page.editor.keyLabel(cRow.modelData.key)
                            hint: cRow.modelData.label + " · " + text
                            enabled: page.editor.ready
                            onClicked: page.editor.recordFor({
                                id: cRow.modelData.id,
                                label: cRow.modelData.label,
                                kind: "key",
                                custom: true
                            })
                        }
                        Button {
                            width: 30
                            height: 30
                            plain: true
                            glyph: "edit"
                            hint: I18n.t("Editar atalho")
                            enabled: page.editor.ready
                            onClicked: page.editor.openCustomShortcutDialog(cRow.modelData)
                        }
                        Button {
                            width: 30
                            height: 30
                            plain: true
                            glyph: "delete"
                            hint: I18n.t("Remover atalho")
                            enabled: page.editor.ready
                            onClicked: page.editor.removeCustomShortcut(cRow.modelData.id)
                        }
                    }
                }
            }

            Rectangle {
                visible: page.editor.keyGroup === "Personalizados" && page.customRows.length === 0
                width: list.width - 6
                height: 112
                radius: page.skin.corner + 4
                color: page.skin.surface
                border.width: 1
                border.color: page.skin.border
                Column {
                    anchors.centerIn: parent
                    spacing: 8
                    Label {
                        anchors.horizontalCenter: parent.horizontalCenter
                        text: I18n.t("Nenhum atalho personalizado ainda.")
                        weight: 600
                        color: page.skin.ink
                    }
                    Button {
                        anchors.horizontalCenter: parent.horizontalCenter
                        glyph: "add"
                        text: I18n.t("Novo atalho")
                        primary: true
                        enabled: page.editor.ready
                        onClicked: page.editor.openCustomShortcutDialog(null)
                    }
                }
            }
        }

        Controls.ScrollBar.vertical: Controls.ScrollBar { width: 6 }
        delegate: SettingsField {
            required property var modelData
            required property int index
            field: modelData
            isJay: true
            view: page.view
            width: list.width - 6
            first: index === 0
            last: index === list.count - 1
        }
    }

    // Subtle footer for Default Apps (auto-saved)
    Rectangle {
        id: appsFoot
        visible: page.appsPage
        y: parent.height - height
        width: parent.width
        height: 44
        color: "transparent"
        Rectangle { width: parent.width; height: 1; color: page.skin.border }
        Label {
            x: page.margin
            anchors.verticalCenter: parent.verticalCenter
            width: parent.width - 2 * x
            size: 12
            color: page.skin.muted
            text: I18n.t("Os apps padrões da shell são salvos automaticamente neste computador.")
        }
    }

    // Apply / Undo / Restore footer for compositor settings
    Rectangle {
        id: footer
        visible: !page.appsPage
        y: parent.height - height
        width: parent.width
        height: footerFlow.y + footerFlow.implicitHeight + 12
        color: "transparent"
        Rectangle { width: parent.width; height: 1; color: page.skin.border }
        Label {
            id: note
            x: page.margin
            y: 6
            height: 24
            width: parent.width - 2 * x
            text: page.editor.loading ? I18n.t("Aguarde…") : page.editor.unavailable || I18n.message(page.editor.status) ||
                (page.editor.modified === 0 ? page.editor.resting : I18n.n(page.editor.modified, "Uma alteração pendente", "%1 alterações pendentes"))
            color: page.editor.failure ? page.skin.error : page.skin.muted
            size: page.skin.mac ? 12 : 13
            Controls.ToolTip.text: text
            Controls.ToolTip.visible: over.hovered && truncated
            HoverHandler { id: over }
        }
        Flow {
            id: footerFlow
            x: page.margin
            y: 34
            width: parent.width - 2 * x
            spacing: 7
            Button {
                text: I18n.t("Restaurar padrões")
                hint: I18n.t("Restaurar padrões desta seção")
                glyph: "restart_alt"
                enabled: page.editor.ready
                onClicked: page.editor.defaults()
            }
            Button {
                objectName: "native-undo"
                text: page.editor.history.length ? I18n.t("Desfazer") : I18n.t("Restaurar")
                hint: page.editor.history.length ? I18n.t("Desfazer alteração") : I18n.t("Recuperar o último perfil salvo")
                enabled: page.editor.ready && (!!page.editor.history.length || (!page.editor.modified && page.editor.hasBackup))
                onClicked: page.editor.undoDraft()
            }
            Button {
                objectName: "native-reset"
                text: page.editor.failure ? I18n.t("Recarregar") : I18n.t("Redefinir")
                enabled: page.editor.backendAvailable && !page.editor.loading && (page.editor.modified > 0 || page.editor.failure)
                onClicked: page.editor.request("read")
            }
            Button {
                objectName: "native-save"
                text: page.editor.hyprland || page.skin.kde ? I18n.t("Aplicar") : I18n.t("Salvar")
                hint: page.editor.hint
                primary: true
                enabled: page.editor.ready && (page.editor.modified > 0 || !page.editor.exists)
                onClicked: page.view.applyCompositor()
            }
        }
    }
}
