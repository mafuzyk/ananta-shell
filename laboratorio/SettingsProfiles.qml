pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts
import "SettingsCatalog.js" as Catalog
import QtQuick.Controls.Basic as Controls

Item {
    id: page
    objectName: "profile-page"
    required property var view
    property bool material: false
    readonly property var skin: view.skin
    readonly property var host: view.host
    readonly property var prefs: view.prefs
    readonly property var manager: host.profiles
    readonly property var profile: manager.selected
    readonly property bool split: width >= 760
    readonly property bool detail: manager.reviewing && !!profile
    readonly property bool compact: height < 430
    readonly property int gap: compact ? 7 : 10
    readonly property int pad: material ? 16 : skin.mac ? 12 : 14
    readonly property bool busy: manager.busy
    readonly property bool draft: manager.jayDraft
    property bool raw: false
    readonly property var changes: profile?.diff || []
    readonly property var spec: {
        if (!profile) return prefs
        const s = profile.effectiveShell || {}
        const edge = s.dockEdge === "auto" ? (s.barEdge === "bottom" ? "top" : "bottom") : s.dockEdge
        const layout = s.dockLayout === "bar" ? "bar" : "compact"
        return Object.assign({}, s, {dockLayout:layout, dockSide:edge, dockVertical:["left","right"].includes(edge)})
    }
    readonly property string wallpaper: profile?.effectiveBackdrop?.wallpaper || host.activePath
    readonly property color tint: profile?.effectiveBackdrop?.colors?.primary || skin.accent
    readonly property string warning: (profile?.warnings || []).map(w=>I18n.message(w)).join(" ")
    readonly property string notice: manager.status || (draft ? I18n.t("Salve ou desfaça o rascunho do Jay antes de incluir seus ajustes.") : "")
    // ToolTip uses automatic text detection; imported names never provide markup.
    function hintText(value:string):string {
        if (!value.includes("<")) return value
        return "<span>" + value.replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;") + "</span>"
    }
    function compare(path:string):void {
        manager.input = path
        manager.inspect(path, false)
    }
    // Reuse the same words, choices and units the user edits in Ajustes.
    readonly property var catalog: {
        const fields = {}
        for (const sections of Object.values(Catalog.pages("breeze")))
            for (const section of sections)
                for (const field of section.items)
                    if (field.kind !== "link") fields[field.id] = field
        return fields
    }
    function changeLabel(item:var):string {
        if (item.section === "jay") return "Jay · " + I18n.t(item.label)
        return I18n.t(item.label !== item.key ? item.label : catalog[item.key]?.label || item.label)
    }
    function showValue(key:string, value:var):string {
        if (value == null || value === "") return I18n.t("Padrão")
        if (typeof value === "boolean") return value ? I18n.t("Ativado") : I18n.t("Desativado")
        if (key === "lookId") {
            const names = {lilas:"Lilás", orbita:"Órbita", bruma:"Bruma", profile:"Personalizado",
                "system:plasma":"KDE Plasma", "system:windows":"Windows 11", "system:windows81":"Windows 8.1 Revamped",
                "system:macos":"macOS", "system:ubuntu":"Ubuntu"}
            return I18n.t(names[value] || value)
        }
        if (["wallpaper","avatarPath","portraitPath","launcherIconPath"].includes(key)) return I18n.t(value)
        if (key === "scheme") return host.schemes.find(option=>option.value===value)?.label || value
        const field = catalog[key] || view.jay?.fields?.find(item=>item.id===key)
        if (field?.kind === "choice") {
            const match = field.choices.find(item => item.value === value)
            if (match) return I18n.option(key,match.label)
        }
        if (field?.kind === "range") return I18n.number(value) + field.unit
        if (key === "launcherIcon") {
            const icons={auto:I18n.t("Automático"),ananta:"Ananta",plasma:"KDE",windows:"Windows",macos:"macOS",
                ubuntu:"Ubuntu",distro:host.distro.name,grid:I18n.t("Grade"),custom:I18n.t("Meu ícone")}
            return icons[value] || value
        }
        if (key === "deckStyle") return I18n.t("Barra ") + (Number(value) + 1)
        if (["canvasWidth","canvasHeight","frameSize"].includes(key)) return value + " px"
        const names = {auto:I18n.t("Automático"), wallpaper:I18n.t("Papel de parede"), avatar:"Avatar", flex:"Google Sans", system:I18n.t("Sistema"),
            mono:I18n.t("Monoespaçada"), sides:I18n.t("Laterais"), column:I18n.t("Canto"), center:I18n.t("Centro"), canvas:I18n.t("Livre"), tile:I18n.t("Bloco"),
            week:I18n.t("Semana"), month:I18n.t("Mês"), large:I18n.t("Grande"), compact:I18n.t("Compacto"), banner:I18n.t("Amplo"), wide:I18n.t("Largo"), arch:I18n.t("Arco"),
            clover:I18n.t("Trevo"), bun:I18n.t("Duplo"), round:I18n.option("artShape","Disco"), square:I18n.t("Reto"), surface:I18n.t("Superfície"), black:I18n.t("Preto"),
            accent:I18n.t("Destaque"), paper:I18n.t("Papel"), tonal:I18n.t("Tonais"), varied:I18n.t("Variadas"), subtle:I18n.t("Suaves"), normal:"Normal",
            reverse:I18n.t("Inversa"), calendar:I18n.t("Calendário"), music:I18n.t("Música"), resources:I18n.t("Sistema"), blue:I18n.t("Azul"), purple:I18n.t("Roxo"),
            pink:I18n.t("Rosa"), red:I18n.t("Vermelho"), orange:I18n.t("Laranja"), yellow:I18n.t("Amarelo"), green:I18n.t("Verde"), graphite:I18n.t("Grafite"),
            bark:I18n.t("Casca"), sage:I18n.t("Sálvia"), olive:I18n.t("Oliva"), viridian:I18n.t("Viridiano"), prussian:I18n.t("Azul da Prússia"), magenta:"Magenta"}
        const label = text => Object.prototype.hasOwnProperty.call(names,text) ? names[text] : String(text)
        if (key === "dashOrder" && Array.isArray(value)) return value.map(label).join(" · ")
        const modules = zone => zone.map(id => host.info(id)?.name || id).join(", ") || I18n.t("Vazio")
        if (key === "groups" && Array.isArray(value)) return value.map(modules).join(" / ")
        if (key === "bars" && Array.isArray(value))
            return value.map((groups,i) => (i+1)+": "+groups.map(modules).join(" / ")).join("\n")
        if (typeof value === "object") return JSON.stringify(value)
        return label(value)
    }
    onProfileChanged: {
        raw = false
        if (changesList) changesList.positionViewAtBeginning()
    }
    component Word: DeskLabel {
        theme: page.skin
        size: page.skin.body
    }
    component Hint: Word {
        size: Math.max(12, page.skin.body - 1)
        color: page.skin.muted
        wrapMode: Text.Wrap
        maximumLineCount: 3
    }
    component Btn: SettingsButton {
        skin: page.skin
        textSize: page.material || page.skin.mac ? 13 : 14
        controlRadius: page.material ? height / 2 : defaultRadius
        implicitHeight: page.skin.mac ? 29 : 33
    }
    component Panel: Rectangle {
        color: page.skin.surface
        border.color: page.skin.border
        border.width: page.material ? 0 : 1
        radius: page.skin.corner
    }
    component Field: Controls.TextField {
        id: field
        Layout.fillWidth: true
        Layout.minimumWidth: 45
        Layout.preferredWidth: 100
        implicitHeight: 34
        color: page.skin.ink
        placeholderTextColor: page.skin.muted
        font.family: page.skin.family
        font.pixelSize: page.skin.body
        selectionColor: page.skin.accent
        selectedTextColor: page.skin.accentText
        leftPadding: 11; rightPadding: 11
        enabled: !page.busy
        background: Rectangle {
            radius: page.material ? 11 : page.skin.corner - 1
            color: page.skin.button
            border.width: field.activeFocus ? 2 : 1
            border.color: field.activeFocus ? page.skin.link : page.skin.border
        }
    }
    component Option: Controls.AbstractButton {
        id: option
        required property bool on
        property string hint: text
        implicitWidth: label.implicitWidth + 20
        implicitHeight: 30
        padding: 0
        hoverEnabled: true
        focusPolicy: Qt.StrongFocus
        opacity: enabled ? 1 : .5
        Accessible.name: hint
        Accessible.checkable: true
        Accessible.checked: on
        Controls.ToolTip.text: hint
        Controls.ToolTip.visible: (hovered || visualFocus) && hint !== text
        Controls.ToolTip.delay: 500
        background: Rectangle {
            radius: page.material || page.skin.ubuntu ? height / 2 : 6
            color: option.on ? Qt.alpha(page.skin.accent,option.hovered ? .22 : .13) :
                option.hovered ? page.skin.hovered : "transparent"
            border.width: option.visualFocus ? 2 : 1
            border.color: option.visualFocus ? page.skin.ink : option.on ? page.skin.link : page.skin.border
            Behavior on color { ColorAnimation { duration: page.prefs.millis(105) } }
        }
        contentItem: Item {
            Row {
                id: label
                anchors.centerIn: parent
                spacing: 5
                Word {
                    glyph: option.on ? "check" : "add"; size: 15
                    color: option.on ? page.skin.link : page.skin.muted
                    anchors.verticalCenter: parent.verticalCenter
                }
                Word { text: option.text; size: 13; weight: 590; anchors.verticalCenter: parent.verticalCenter }
            }
        }
    }
    component Status: RowLayout {
        id: status
        required property string message
        property bool error: false
        visible: !!message
        spacing: 7
        Word {
            glyph: status.error ? "error_outline" : "info"
            color: status.error ? page.skin.error : page.skin.link; size: 17
        }
        Hint {
            Layout.fillWidth: true
            text: status.message
            color: status.error ? page.skin.error : page.skin.ink
            maximumLineCount: 2
            activeFocusOnTab: truncated
            Accessible.name: text
            Controls.ToolTip.text: page.hintText(text)
            Controls.ToolTip.visible: truncated && (over.hovered || activeFocus)
            HoverHandler { id: over }
        }
    }

    ColumnLayout {
        anchors.fill: parent
        spacing: page.gap
        RowLayout {
            Layout.fillWidth: true
            spacing: 6
            Btn {
                visible: !page.split && page.detail
                glyph: "arrow_back"
                hint: I18n.t("Voltar aos perfis salvos")
                plain: true
                onClicked: page.manager.reviewing = false
            }
            Word {
                Layout.fillWidth: true
                text: page.material ? I18n.t("Perfis da shell") : page.detail && !page.split ? I18n.t("Comparar perfil") : I18n.t("Meu desktop")
                size: page.material ? 19 : page.skin.body + 2
                weight: 660
            }
            Btn {
                objectName: "profile-undo"
                glyph: "undo"
                text: I18n.t("Desfazer")
                hint: page.manager.undoName ? I18n.t("Restaurar o visual anterior a ") + page.manager.undoName : I18n.t("Desfazer a última aplicação")
                enabled: page.manager.canUndo && !page.busy && !page.manager.undoBlocked && !page.prefs.conflicted && page.prefs.ready && !page.prefs.preparing
                onClicked: page.manager.undo()
            }
            Btn {
                glyph: "refresh"; hint: I18n.t("Atualizar perfis")
                plain: true; enabled: !page.busy
                onClicked: page.manager.refresh()
            }
        }
        Status {
            Layout.fillWidth: true
            message: page.notice
            error: page.manager.failed
        }
        RowLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: 12
            Panel {
                id: library
                visible: page.split || !page.detail
                Layout.fillHeight: true
                Layout.fillWidth: !page.split
                Layout.preferredWidth: page.split ? Math.min(382,Math.round(page.width*.42)) : page.width
                ColumnLayout {
                    anchors.fill: parent
                    anchors.margins: page.pad
                    spacing: page.gap
                    Word { text: I18n.t("Salvar aparência atual"); weight: 630 }
                    RowLayout {
                        spacing: 7
                        Field {
                            id: nameField
                            objectName: "profile-name"
                            Accessible.name: I18n.t("Nome do perfil")
                            placeholderText: I18n.t("Ex.: Aurora")
                            maximumLength: 48
                            text: page.manager.name
                            onTextEdited: page.manager.name = text
                            onAccepted: page.manager.exportNow()
                        }
                        Btn {
                            objectName: "profile-save"
                            text: I18n.t("Salvar"); glyph: "save"
                            primary: !page.detail
                            enabled: !page.busy && page.prefs.ready && !!page.manager.name.trim() &&
                                !(page.manager.includeJayExport && page.manager.jayBlocked)
                            onClicked: page.manager.exportNow()
                        }
                    }
                    Flow {
                        Layout.fillWidth: true
                        Layout.preferredHeight: implicitHeight
                        spacing: 6
                        Option {
                            text: I18n.t("Fundo e ícone"); hint: I18n.t("Copiar o papel de parede e o ícone escolhido para o lançador")
                            on: page.manager.includeAssets; enabled: !page.busy
                            onClicked: page.manager.includeAssets = !on
                        }
                        Option {
                            objectName: "profile-personal"
                            text: I18n.t("Avatar e arte"); hint: I18n.t("Incluir sua foto e a ilustração do widget")
                            on: page.manager.includePersonalAssets; enabled: !page.busy
                            onClicked: page.manager.includePersonalAssets = !on
                        }
                        Option {
                            objectName: "profile-include-jay"
                            text: "Jay"; hint: I18n.t("Incluir preferências salvas do Jay, sem atalhos")
                            on: page.manager.includeJayExport; enabled: !page.busy && (on || !page.manager.jayBlocked)
                            onClicked: page.manager.includeJayExport = !on
                        }
                    }
                    Hint {
                        Layout.fillWidth: true
                        text: page.manager.includePersonalAssets ? I18n.t("Sua foto e a arte poderão ser vistas por quem receber a pasta.") :
                            I18n.t("Notas, tarefas e favoritos ficam fora do perfil.")
                    }
                    Word {
                        Layout.topMargin: 5
                        text: I18n.t("Abrir outro perfil"); weight: 630
                    }
                    RowLayout {
                        spacing: 6
                        Field {
                            id: pathField
                            Accessible.name: I18n.t("Caminho do arquivo TOML ou JSON")
                            placeholderText: I18n.t("Arquivo .toml ou .json")
                            text: page.manager.input
                            onTextEdited: page.manager.input = text
                            onAccepted: page.compare(text)
                        }
                        Btn {
                            objectName: "profile-browse"
                            glyph: "folder_open"; hint: I18n.t("Escolher arquivo (Ctrl+O)")
                            enabled: !page.busy
                            onClicked: page.host.chooseLocal("profile")
                        }
                        Btn {
                            text: I18n.t("Comparar")
                            enabled: !page.busy && !!page.manager.input.trim()
                            onClicked: page.compare(page.manager.input)
                        }
                    }
                    Word {
                        Layout.topMargin: 5
                        text: I18n.t("Perfis salvos · ") + page.manager.items.length; weight: 630
                    }
                    ListView {
                        id: saved
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        Layout.minimumHeight: 48
                        clip: true
                        spacing: 5
                        model: page.manager.items
                        boundsBehavior: Flickable.StopAtBounds
                        Controls.ScrollBar.vertical: Controls.ScrollBar { width: 6 }
                        Hint {
                            visible: !saved.count
                            anchors.verticalCenter: parent.verticalCenter
                            width: parent.width
                            text: page.manager.pending === "list" ? I18n.t("Buscando perfis…") : I18n.t("Os perfis que você salvar vão aparecer aqui.")
                        }
                        delegate: Item {
                            id: row
                            required property var modelData
                            required property int index
                            readonly property bool confirm: page.manager.confirmDelete === modelData.path
                            readonly property bool chosen: page.profile?.path === modelData.path
                            width: saved.width - 8
                            height: 51
                            Controls.AbstractButton {
                                id: select
                                objectName: "profile-select-" + row.index
                                anchors.fill: parent
                                anchors.rightMargin: row.confirm ? 117 : 40
                                padding: 0; hoverEnabled: true
                                enabled: !page.busy && !row.confirm
                                focusPolicy: Qt.StrongFocus
                                Accessible.name: I18n.t("Comparar ") + row.modelData.name
                                Accessible.selected: row.chosen
                                Controls.ToolTip.text: page.hintText(row.modelData.name)
                                Controls.ToolTip.visible: (visualFocus || hovered) && itemName.truncated
                                onVisualFocusChanged: if (visualFocus) saved.positionViewAtIndex(row.index, ListView.Contain)
                                onClicked: page.manager.inspect(row.modelData.path, false)
                                background: Rectangle {
                                    radius: Math.min(12,page.skin.corner)
                                    color: row.confirm ? Qt.alpha(page.skin.error,.09) : row.chosen ?
                                        Qt.alpha(page.skin.accent,.13) : select.hovered ? page.skin.hovered : Qt.alpha(page.skin.ink,.035)
                                    border.width: select.visualFocus ? 2 : row.chosen ? 1 : 0
                                    border.color: page.skin.link
                                }
                                contentItem: Item {
                                    Column {
                                        anchors.verticalCenter: parent.verticalCenter
                                        x: 10; width: parent.width - 18
                                        Word { id: itemName; text: row.modelData.name; weight: 620; width: parent.width }
                                        Hint {
                                            width: parent.width
                                            maximumLineCount: 1
                                            text: row.confirm ? I18n.t("Excluir este perfil?") :
                                                [I18n.message(row.modelData.summary?.bar), I18n.t(row.modelData.summary?.launcher)].filter(Boolean).join(" · ")
                                            color: row.confirm ? page.skin.error : page.skin.muted
                                        }
                                    }
                                }
                            }
                            Row {
                                anchors.right: parent.right
                                anchors.verticalCenter: parent.verticalCenter
                                spacing: 3
                                Btn {
                                    visible: row.confirm
                                    glyph: "close"; hint: I18n.t("Cancelar exclusão"); plain: true
                                    onClicked: page.manager.confirmDelete = ""
                                }
                                Btn {
                                    objectName: "profile-delete-" + row.index
                                    text: row.confirm ? I18n.t("Excluir") : ""
                                    glyph: row.confirm ? "" : "delete"
                                    hint: row.confirm ? I18n.t("Confirmar exclusão de ") + row.modelData.name : I18n.t("Excluir ") + row.modelData.name
                                    fg: row.confirm ? page.skin.error : page.skin.muted
                                    plain: !row.confirm
                                    enabled: !page.busy && !!row.modelData.managed
                                    onVisualFocusChanged: if (visualFocus) saved.positionViewAtIndex(row.index, ListView.Contain)
                                    onClicked: page.manager.remove(row.modelData.path)
                                }
                            }
                        }
                    }
                }
            }
            Panel {
                id: review
                visible: page.split || page.detail
                Layout.fillWidth: true
                Layout.fillHeight: true
                Layout.preferredWidth: 410
                ColumnLayout {
                    visible: !page.profile
                    anchors.fill: parent
                    anchors.margins: page.pad
                    spacing: 8
                    Item { Layout.fillHeight: true }
                    DesktopSample {
                        mode: "desktop"; profiling: true; view: page.view
                        path: page.host.activePath
                        rounding: Math.min(14, page.skin.corner)
                        tone: page.skin.dark ? "dark" : "light"
                        Layout.preferredWidth: Math.min(review.width - 70,review.height * .95,330)
                        Layout.preferredHeight: width * .5625
                        Layout.alignment: Qt.AlignHCenter
                    }
                    Word {
                        text: I18n.t("Seu desktop agora"); weight: 650; size: page.skin.body + 3
                        Layout.topMargin: 8; Layout.alignment: Qt.AlignHCenter
                    }
                    Hint {
                        Layout.fillWidth: true
                        horizontalAlignment: Text.AlignHCenter
                        text: I18n.t("Abra um perfil para comparar as mudanças\nantes de aplicar.")
                    }
                    Item { Layout.fillHeight: true }
                }
                ColumnLayout {
                    visible: !!page.profile
                    anchors.fill: parent
                    anchors.margins: page.pad
                    spacing: page.gap
                    RowLayout {
                        spacing: 13
                        DesktopSample {
                            mode: "desktop"; profiling: true; view: page.view; spec: page.spec
                            path: page.wallpaper; fill: page.tint
                            tone: page.spec?.settingsTone || "light"
                            rounding: Math.min(10,page.skin.corner)
                            Layout.preferredWidth: page.compact ? 117 : 141
                            Layout.preferredHeight: width*.5625
                        }
                        ColumnLayout {
                            spacing: 3
                            Layout.fillWidth: true
                            Word {
                                id: title
                                Layout.fillWidth: true
                                text: page.profile?.name || ""
                                size: page.skin.body + 3; weight: 660
                                activeFocusOnTab: truncated
                                Controls.ToolTip.text: page.hintText(text)
                                Controls.ToolTip.visible: truncated && (activeFocus || overTitle.hovered)
                                HoverHandler { id: overTitle }
                            }
                            Hint {
                                Layout.fillWidth: true
                                text: [I18n.message(page.profile?.summary?.bar), I18n.t(page.profile?.summary?.launcher),
                                    page.spec?.dynamicColors ? I18n.t("Cores dinâmicas") : ""].filter(Boolean).join(" · ")
                                maximumLineCount: 2
                            }
                            TextInput {
                                Layout.fillWidth: true
                                Layout.preferredWidth: 110
                                readonly property string fullPath: page.profile?.path || ""
                                text: activeFocus ? fullPath : fullPath.split("/").pop()
                                Controls.ToolTip.text: I18n.t("Clique para selecionar o caminho completo")
                                Controls.ToolTip.visible: overPath.hovered && !activeFocus
                                Controls.ToolTip.delay: 620
                                HoverHandler { id: overPath }
                                readOnly: true; selectByMouse: true
                                font.family: page.skin.family; font.pixelSize: 12
                                color: activeFocus ? page.skin.link : page.skin.muted
                                selectionColor: page.skin.accent; selectedTextColor: page.skin.accentText
                                Accessible.name: I18n.t("Local do arquivo. Clique para selecionar o caminho completo")
                                onActiveFocusChanged: if (activeFocus) selectAll()
                                clip: true
                            }
                        }
                    }
                    Flow {
                        visible: !!page.profile?.hasBackdrop || !!page.profile?.hasJay
                        Layout.fillWidth: true
                        Layout.preferredHeight: implicitHeight
                        spacing: 6
                        Option {
                            visible: !!page.profile?.hasBackdrop
                            objectName: "profile-backdrop"
                            text: I18n.t("Fundo e paleta"); hint: I18n.t("Aplicar imagens e cores do perfil")
                            on: page.manager.applyBackdrop
                            enabled: !page.busy
                            onClicked: page.manager.updatePlan(!on, page.manager.applyJay)
                        }
                        Option {
                            visible: !!page.profile?.hasJay
                            objectName: "profile-jay"
                            text: I18n.t("Ajustes do Jay")
                            on: page.manager.applyJay
                            enabled: !page.busy && (!page.manager.jayBlocked || on)
                            onClicked: page.manager.updatePlan(page.manager.applyBackdrop,!on)
                        }
                    }
                    Status {
                        Layout.fillWidth: true
                        message: page.warning
                        error: true
                    }
                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 5
                        Btn {
                            objectName: "profile-diff"
                            text: I18n.t("Mudanças (") + page.changes.length + ")"
                            plain: page.raw
                            fg: page.raw ? page.skin.muted : page.skin.link
                            Accessible.selected: !page.raw
                            onClicked: page.raw = false
                        }
                        Btn {
                            objectName: "profile-code"
                            text: page.profile?.path?.toLowerCase().endsWith(".json") ? "JSON" : "TOML"
                            plain: !page.raw
                            fg: page.raw ? page.skin.link : page.skin.muted
                            Accessible.selected: page.raw
                            onClicked: page.raw = true
                        }
                        Item { Layout.fillWidth: true }
                        Hint { visible: page.raw && !!page.profile?.previewTruncated; text: I18n.t("Prévia parcial") }
                    }
                    Rectangle {
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        Layout.minimumHeight: 44
                        radius: Math.min(12, page.skin.corner)
                        color: page.raw ? "#15171f" : Qt.alpha(page.skin.ink, .045)
                        ListView {
                            id: changesList
                            anchors.fill: parent
                            anchors.margins: 7
                            visible: !page.raw
                            model: page.changes
                            clip: true
                            boundsBehavior: Flickable.StopAtBounds
                            focus: visible && count > 0
                            activeFocusOnTab: count > 0 || activeFocus
                            keyNavigationEnabled: true
                            Controls.ScrollBar.vertical: Controls.ScrollBar {
                                width: 6
                                active: changesList.contentHeight > changesList.height
                                contentItem: Rectangle {
                                    implicitWidth: 4; radius: 2
                                    color: Qt.alpha(page.skin.ink, .42)
                                }
                            }
                            Hint {
                                visible: !changesList.count && !page.busy
                                width: parent.width
                                anchors.centerIn: parent
                                horizontalAlignment: Text.AlignHCenter
                                text: I18n.t("Nenhuma mudança com estas opções.")
                            }
                            delegate: Rectangle {
                                id: diffRow
                                required property var modelData
                                required property int index
                                readonly property string before: page.showValue(modelData.key,modelData.before)
                                readonly property string after: page.showValue(modelData.key,modelData.after)
                                readonly property string label: page.changeLabel(modelData)
                                width: changesList.width - 8
                                height: line.implicitHeight + 13
                                // A thin, cropped sliver is not a legible scroll hint.
                                readonly property real shown: Math.min(y+height-changesList.contentY,
                                    changesList.contentY+changesList.height-y)
                                opacity: changesList.height < 46 ? 1 : Math.min(1, Math.max(0, (shown-7)/18))
                                color: changesList.activeFocus && ListView.isCurrentItem ? Qt.alpha(page.skin.accent,.13) : "transparent"
                                radius: 5
                                Accessible.name: label + I18n.t(": de ") + before + I18n.t(" para ") + after
                                Column {
                                    id: line
                                    width: parent.width - 16
                                    x: 8; y: 6
                                    spacing: 3
                                    Word { width: parent.width; text: diffRow.label; weight: 630; size: 13 }
                                    RowLayout {
                                        width: parent.width
                                        spacing: 8
                                        Hint {
                                            Layout.fillWidth: true; Layout.preferredWidth: 100
                                            text: diffRow.before; wrapMode: Text.WrapAnywhere; maximumLineCount: 4
                                        }
                                        Word { glyph: "arrow_forward"; size: 16; color: page.skin.muted }
                                        Hint {
                                            Layout.fillWidth: true; Layout.preferredWidth: 100
                                            text: diffRow.after; weight: 620; color: page.skin.ink
                                            wrapMode: Text.WrapAnywhere; maximumLineCount: 4
                                        }
                                    }
                                }
                                Controls.ToolTip.delay: 500
                                Controls.ToolTip.text: page.hintText(Accessible.name)
                                Controls.ToolTip.visible: (hover.hovered || (changesList.activeFocus && ListView.isCurrentItem)) &&
                                    (before.length + after.length > 85)
                                HoverHandler { id: hover }
                            }
                        }
                        Flickable {
                            id: codeView
                            anchors.fill: parent; anchors.margins: 10
                            visible: page.raw
                            clip: true
                            boundsBehavior: Flickable.StopAtBounds
                            Controls.ScrollBar.vertical: Controls.ScrollBar { width: 6 }
                            Controls.TextArea.flickable: Controls.TextArea {
                                text: page.profile?.preview || ""
                                readOnly: true; selectByMouse: true
                                textFormat: TextEdit.PlainText
                                wrapMode: TextEdit.WrapAnywhere
                                font.family: "monospace"; font.pixelSize: 13
                                color: "#e2e6f0"; selectionColor: page.skin.accent
                                selectedTextColor: page.skin.accentText
                                background: Item {}
                                rightPadding: 10
                                Accessible.name: I18n.t("Prévia do arquivo")
                            }
                        }
                    }
                    RowLayout {
                        Layout.fillWidth: true
                        Hint {
                            Layout.fillWidth: true
                            text: page.manager.applyJay && page.profile?.hasJay ? I18n.t("Inclui os ajustes do Jay selecionados.") : I18n.t("Os atalhos e dados pessoais não mudam.")
                            maximumLineCount: 2
                        }
                        Btn {
                            objectName: "profile-apply"
                            text: I18n.t("Aplicar perfil"); glyph: "check"
                            primary: true
                            enabled: page.manager.canApply
                            onClicked: page.manager.apply()
                        }
                    }
                }
            }
        }
    }
}
