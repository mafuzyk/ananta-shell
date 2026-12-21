pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Controls as Controls
import QtQuick.Layouts
import "UpdateRows.js" as Rows

// Painel de consulta somente leitura de atualizações (448 x 582), no mesmo
// cartão do PrivacyPanel e do EnergyPanel. Ele apenas apresenta o resultado de
// tools.updates: nunca executa o helper, nunca instala ou atualiza nada e a
// única consulta lê o cache local ao acionar o botão Verificar.
Item {
    id: panel
    objectName: "updates-panel"
    required property var tools
    signal back()
    implicitWidth: 448
    implicitHeight: 582

    readonly property var host: tools ? tools.host : null
    readonly property var prefs: tools ? tools.prefs : null
    readonly property var theme: tools ? tools.theme : null
    readonly property var updates: tools ? tools.updates : null
    readonly property bool available: !!updates && updates.available === true
    readonly property bool busy: !!updates && updates.busy === true
    readonly property bool online: !!updates && updates.online === true
    readonly property string serviceError: available && updates && updates.error
        ? String(updates.error) : ""
    property string query: ""
    property string sourceFilter: ""

    // Every displayed field comes from this bounded, read-only view model.
    readonly property var response: updates ? updates.result : null
    readonly property var view: Rows.present({
        available: available,
        busy: busy,
        online: online,
        result: response,
        checkedAt: updates ? updates.checkedAt : 0,
        error: serviceError
    }, {
        query: panel.query,
        source: panel.sourceFilter
    })

    readonly property bool showList: available && view.ok && view.items.length > 0
    readonly property bool showChecked: available && view.checkedAt > 0
    readonly property bool summaryAlert: view.state === "failed" || view.state === "error"
    readonly property bool summaryGood: view.state === "clear" && !view.partial
    readonly property string stateHeadline: {
        if (view.state === "never") return I18n.t("Nenhuma consulta ainda")
        if (view.state === "loading") return I18n.t("Verificando…")
        if (view.state === "error") return I18n.t("Não foi possível consultar")
        if (view.state === "failed")
            return view.result && view.result.reasonKey
                ? I18n.t(view.result.reasonKey) : I18n.t("Não foi possível consultar")
        if (view.state === "empty") return I18n.t("Nenhuma fonte disponível")
        if (view.state === "clear")
            return view.failed.length ? I18n.t("Consulta parcial") : I18n.t("Nenhuma atualização no cache")
        if (view.state === "filtered" || (view.state === "ready" && view.filtering))
            return I18n.t("%1 de %2 atualizações", [view.shown, view.total])
        if (view.state === "ready" && view.total >= Rows.MAX_ITEMS)
            return I18n.t("Primeiras %1 atualizações", [view.total])
        if (view.state === "ready")
            return I18n.n(view.total, "%1 atualização encontrada", "%1 atualizações encontradas")
        return I18n.t("Atualizações")
    }
    readonly property string stateDetail: {
        if (view.state === "never")
            return I18n.t("Use o botão Verificar para consultar as fontes. Nada é instalado ou atualizado.")
        if (view.state === "loading")
            return I18n.t("Aguarde a resposta das fontes de atualização.")
        if (view.state === "error")
            return view.error || I18n.t("Tente verificar novamente.")
        if (view.state === "failed")
            return view.error || I18n.t("A consulta não foi concluída. Nada foi alterado no sistema.")
        if (view.state === "empty")
            return I18n.t("Nenhum gerenciador de pacotes compatível foi encontrado nesta sessão.")
        if (view.state === "clear") {
            return view.failed.length
                ? I18n.t("Nenhuma atualização nas fontes consultadas; algumas fontes falharam.")
                : I18n.t("Nenhuma atualização encontrada nas fontes consultadas.")
        }
        return ""
    }
    readonly property string stateGlyph: {
        if (view.state === "never") return "sync"
        if (view.state === "loading") return "hourglass_top"
        if (view.state === "failed") {
            if (view.result && (view.result.reason === "blocked" ||
                    view.result.reason === "unverified")) return "lock"
            return "error_outline"
        }
        if (view.state === "error") return "error_outline"
        if (view.state === "empty") return "deployed_code"
        if (view.state === "clear") return view.partial ? "info" : "task_alt"
        if (view.state === "filtered") return "search_off"
        return "list_alt"
    }
    // Keep all matching names searchable, but never instantiate 500 delegates.
    readonly property int pageSize: 20
    property int pageIndex: 0
    readonly property int pageCount: Math.ceil(view.shown / pageSize)
    readonly property var pageGroups: Rows.pageGroups(view.groups, pageIndex * pageSize, pageSize)
    onQueryChanged: pageIndex = 0
    onSourceFilterChanged: pageIndex = 0
    // Reset from the source, not the filtered view: a query change reevaluates view.
    onResponseChanged: if (!response) {
        pageIndex = 0
        query = ""
        sourceFilter = ""
        if (searchField) searchField.text = ""
        if (scrollArea) scrollArea.contentY = 0
    }
    function changePage(index: int): void {
        if (index < 0 || index >= pageCount || index === pageIndex) return
        pageIndex = index
        scrollArea.contentY = Math.min(pager.y, Math.max(0, scrollArea.contentHeight - scrollArea.height))
        if (!nextPage.enabled && nextPage.activeFocus) previousPage.forceActiveFocus()
        if (!previousPage.enabled && previousPage.activeFocus) nextPage.forceActiveFocus()
    }

    DesktopSurface {
        id: skin
        theme: panel.theme
        name: panel.prefs ? panel.prefs.controlsTheme : "material"
    }
    readonly property var style: skin.ui
    readonly property bool material: skin.material
    readonly property color ink: style.ink
    readonly property color soft: material && theme ? theme.faint : skin.muted
    readonly property color accent: style.accent
    readonly property color accentForeground: style.accentText
    readonly property color danger: skin.error
    readonly property color focusColor: material ? accent : style.link
    readonly property color cardBg: material ? Qt.alpha(ink, .085) : skin.cardColor
    readonly property color activeCardBg: Qt.alpha(accent, material ? .15 : .14)
    readonly property color controlBg: material ? Qt.alpha(ink, .11) : skin.button
    readonly property color borderLine: material ? Qt.alpha(ink, .14) : skin.border
    readonly property color summaryColor: summaryAlert ? Qt.alpha(danger, .10)
        : summaryGood ? activeCardBg : cardBg
    readonly property color summaryBorder: summaryAlert ? Qt.alpha(danger, .42)
        : summaryGood ? Qt.alpha(accent, .42) : borderLine
    readonly property int corner: material ? Math.min(20, theme.curve) : skin.curve
    readonly property int btnRadius: material ? 18 : skin.buttonRadius
    readonly property int pad: skin.mac ? 12 : skin.win ? 18 : skin.ubuntu ? 16 : 16
    readonly property bool compact: width > 0 && width < 380
    readonly property int bodySize: material ? 15 : skin.textSize
    readonly property int smallSize: material ? 13 : Math.max(11, skin.textSize - 2)
    readonly property int animMs: prefs && typeof prefs.millis === "function" ? prefs.millis(120) : 0

    focus: true
    Keys.onPressed: event => key(event)

    function enter(): void {
        backButton.forceActiveFocus(Qt.TabFocusReason)
    }

    function closePanel(): void {
        if (panel.tools && typeof panel.tools.dismiss === "function") panel.tools.dismiss()
    }

    // The only way this panel ever asks for a new check. Explicit click/key only.
    function refresh(): void {
        if (!panel.available || panel.busy) return
        if (panel.updates && typeof panel.updates.refresh === "function") panel.updates.refresh()
    }

    function clearSearch(): void {
        panel.query = ""
        searchField.text = ""
        searchField.forceActiveFocus(Qt.TabFocusReason)
    }

    function formatChecked(stamp: var): string {
        const ms = Number(stamp)
        if (!isFinite(ms) || ms <= 0) return ""
        const date = new Date(ms)
        if (isNaN(date.getTime())) return ""
        return I18n.locale.toString(date, I18n.t("dd/MM") +
            (panel.prefs && panel.prefs.use24Hour === false ? " h:mm AP" : " HH:mm"))
    }

    function key(event: var): void {
        if (!event) return
        const pressed = event.key
        if (pressed === Qt.Key_Escape || pressed === Qt.Key_Back || pressed === Qt.Key_Backspace) {
            event.accepted = true
            back()
            return
        }
        if (pressed === Qt.Key_Down || pressed === Qt.Key_Up) {
            if (cycleFocus(pressed === Qt.Key_Down ? 1 : -1)) event.accepted = true
            return
        }
        if (pressed === Qt.Key_Tab || pressed === Qt.Key_Backtab) {
            const backwards = pressed === Qt.Key_Backtab || (event.modifiers & Qt.ShiftModifier) !== 0
            if (cycleFocus(backwards ? -1 : 1)) event.accepted = true
            return
        }
        if (pressed === Qt.Key_PageUp || pressed === Qt.Key_PageDown) {
            const limit = Math.max(0, scrollArea.contentHeight - scrollArea.height)
            if (limit <= 0) {
                event.accepted = false
                return
            }
            const step = Math.max(80, scrollArea.height - 64)
            const next = Math.max(0, Math.min(limit,
                scrollArea.contentY + (pressed === Qt.Key_PageDown ? step : -step)))
            if (next !== scrollArea.contentY) {
                scrollArea.contentY = next
                event.accepted = true
            } else {
                event.accepted = false
            }
            return
        }
        event.accepted = false
    }

    // Keyboard order follows the visual order.
    function focusRing(): var {
        const ring = []
        if (backButton && backButton.visible && backButton.enabled) ring.push(backButton)
        if (shellButton.visible && shellButton.enabled) ring.push(shellButton)
        if (refreshButton && refreshButton.visible && refreshButton.enabled) ring.push(refreshButton)
        if (panel.showList) {
            if (searchField && searchField.visible && searchField.enabled) ring.push(searchField)
            if (clearSearchButton && clearSearchButton.visible && clearSearchButton.enabled) ring.push(clearSearchButton)
            for (let i = 0; i < chipRepeater.count; ++i) {
                const chip = chipRepeater.itemAt(i)
                if (chip && chip.visible && chip.enabled) ring.push(chip)
            }
        }
        for (const btn of [previousPage, nextPage, closeButton])
            if (btn && btn.visible && btn.enabled) ring.push(btn)
        return ring
    }

    function cycleFocus(delta: int): bool {
        const ring = focusRing()
        if (!ring.length) return false
        let index = ring.findIndex(entry => entry.activeFocus)
        if (index < 0) index = delta > 0 ? -1 : 0
        const next = ring[(index + delta + ring.length) % ring.length]
        if (!next) return false
        next.forceActiveFocus(Qt.TabFocusReason)
        reveal(next)
        return true
    }

    function shiftChip(index: int, delta: int): bool {
        const count = chipRepeater.count
        if (!count) return false
        const next = (index + delta + count) % count
        const chip = chipRepeater.itemAt(next)
        if (!chip) return false
        panel.sourceFilter = chip.chipId
        chip.forceActiveFocus(Qt.TabFocusReason)
        reveal(chip)
        return true
    }

    // Keeps a focused control inside the scroll viewport.
    function reveal(item: var): void {
        if (!item) return
        const top = item.mapToItem(body, 0, 0).y
        if (top < 0) return
        const bottom = top + item.height
        const visibleTop = scrollArea.contentY
        const visibleBottom = visibleTop + scrollArea.height
        if (top < visibleTop) {
            scrollArea.contentY = Math.max(0, top - 8)
        } else if (bottom > visibleBottom) {
            const limit = Math.max(0, scrollArea.contentHeight - scrollArea.height)
            scrollArea.contentY = Math.min(limit, bottom - scrollArea.height + 8)
        }
    }

    component Label: Text {
        font.family: panel.style.family
        font.pixelSize: panel.smallSize
        font.weight: 520
        color: panel.ink
        textFormat: Text.PlainText
        elide: Text.ElideRight
        maximumLineCount: 1
        verticalAlignment: Text.AlignVCenter
    }

    component Glyph: Text {
        font.family: panel.theme ? panel.theme.symbolFamily : ""
        font.features: ({"liga": 1})
        font.pixelSize: 19
        color: panel.ink
        horizontalAlignment: Text.AlignHCenter
        verticalAlignment: Text.AlignVCenter
        Accessible.ignored: true
    }

    component IconBtn: Controls.AbstractButton {
        id: btn
        required property string symbol
        required property string title
        property bool flat: false
        property int glyphSize: 19
        implicitWidth: 34
        implicitHeight: 34
        hoverEnabled: true
        focusPolicy: Qt.StrongFocus
        opacity: enabled ? 1 : .48
        Accessible.name: title
        Controls.ToolTip.visible: hovered && !!title
        Controls.ToolTip.text: title
        Controls.ToolTip.delay: 420
        Keys.onReturnPressed: click()
        Keys.onEnterPressed: click()
        background: Rectangle {
            radius: skin.material || skin.ubuntu ? height / 2 : Math.min(8, panel.btnRadius)
            color: btn.hovered ? Qt.alpha(panel.ink, .16)
                : btn.flat ? "transparent" : panel.controlBg
            border.width: btn.visualFocus ? 2 : 0
            border.color: panel.focusColor
            Behavior on color { ColorAnimation { duration: panel.animMs } }
        }
        contentItem: Glyph {
            text: btn.symbol
            font.pixelSize: btn.glyphSize
            color: panel.ink
        }
    }

    component TextBtn: Controls.AbstractButton {
        id: actionBtn
        required property string symbol
        required property string title
        property string caption: ""
        property bool filled: false
        implicitHeight: 34
        implicitWidth: Math.max(84, actionRow.implicitWidth + 22)
        hoverEnabled: true
        focusPolicy: Qt.StrongFocus
        opacity: enabled ? 1 : .5
        Accessible.name: title
        Controls.ToolTip.visible: hovered && !!title
        Controls.ToolTip.text: title
        Controls.ToolTip.delay: 460
        Keys.onReturnPressed: click()
        Keys.onEnterPressed: click()
        background: Rectangle {
            radius: skin.material || skin.ubuntu ? height / 2 : Math.min(8, panel.btnRadius)
            color: actionBtn.filled ? panel.accent
                : actionBtn.hovered ? Qt.alpha(panel.ink, .15) : panel.controlBg
            border.width: actionBtn.visualFocus ? 2 : 0
            border.color: actionBtn.filled ? panel.accentForeground : panel.focusColor
            Behavior on color { ColorAnimation { duration: panel.animMs } }
        }
        contentItem: Item {
            RowLayout {
                id: actionRow
                anchors.centerIn: parent
                spacing: 6
                Glyph {
                    text: actionBtn.symbol
                    font.pixelSize: 17
                    color: actionBtn.filled ? panel.accentForeground : panel.ink
                }
                Label {
                    text: actionBtn.caption || actionBtn.title
                    font.pixelSize: panel.smallSize
                    font.weight: 600
                    color: actionBtn.filled ? panel.accentForeground : panel.ink
                    elide: Text.ElideNone
                }
            }
        }
    }

    component Chip: Controls.AbstractButton {
        id: chip
        required property string chipId
        required property string caption
        required property int amount
        property bool selected: false
        readonly property string description: caption + ", " +
            I18n.n(amount, "%1 atualização", "%1 atualizações")
        implicitHeight: 28
        implicitWidth: chipRow.implicitWidth + 22
        hoverEnabled: true
        focusPolicy: Qt.StrongFocus
        Accessible.name: description
        Accessible.checkable: true
        Accessible.checked: selected
        Controls.ToolTip.visible: hovered
        Controls.ToolTip.text: description
        Controls.ToolTip.delay: 560
        Keys.onReturnPressed: click()
        Keys.onEnterPressed: click()
        background: Rectangle {
            radius: skin.material || skin.ubuntu ? height / 2 : Math.min(9, panel.btnRadius)
            color: chip.selected ? panel.accent
                : chip.hovered ? Qt.alpha(panel.ink, .13) : panel.cardBg
            border.width: chip.visualFocus ? 2 : 1
            border.color: chip.visualFocus ? panel.focusColor
                : chip.selected ? "transparent" : panel.borderLine
            Behavior on color { ColorAnimation { duration: panel.animMs } }
        }
        contentItem: Item {
            RowLayout {
                id: chipRow
                anchors.centerIn: parent
                spacing: 5
                Label {
                    text: chip.caption
                    font.pixelSize: panel.smallSize - 1
                    font.weight: chip.selected ? 640 : 540
                    color: chip.selected ? panel.accentForeground : panel.ink
                    elide: Text.ElideNone
                }
                Label {
                    text: String(chip.amount)
                    font.pixelSize: panel.smallSize - 2
                    font.weight: 560
                    color: chip.selected ? Qt.alpha(panel.accentForeground, .78) : panel.soft
                    elide: Text.ElideNone
                }
            }
        }
    }

    component EmptyNote: Rectangle {
        id: emptyCard
        required property string symbol
        required property string headline
        property string detail: ""
        width: parent ? parent.width : 0
        implicitHeight: noteCol.implicitHeight + 24
        radius: Math.min(16, panel.corner)
        color: panel.cardBg
        border.width: skin.material ? 0 : 1
        border.color: panel.borderLine
        Accessible.role: Accessible.Grouping
        Accessible.name: emptyCard.headline +
            (emptyCard.detail ? ". " + emptyCard.detail : "")
        Column {
            id: noteCol
            x: 14
            y: 12
            width: Math.max(0, parent.width - 28)
            spacing: 5
            Glyph {
                anchors.horizontalCenter: parent.horizontalCenter
                text: emptyCard.symbol
                font.pixelSize: 24
                color: panel.soft
            }
            Label {
                width: parent.width
                horizontalAlignment: Text.AlignHCenter
                text: emptyCard.headline
                font.weight: 600
                wrapMode: Text.WordWrap
                maximumLineCount: 2
                elide: Text.ElideRight
            }
            Label {
                visible: !!emptyCard.detail
                width: parent.width
                horizontalAlignment: Text.AlignHCenter
                text: emptyCard.detail
                font.pixelSize: panel.smallSize
                font.weight: 440
                color: panel.soft
                wrapMode: Text.WordWrap
                maximumLineCount: 4
                elide: Text.ElideNone
            }
        }
    }

    component UpdateRow: Rectangle {
        id: rowCard
        required property var item
        readonly property string versions: Rows.versionText(rowCard.item)
        width: parent ? parent.width : 0
        implicitHeight: rowCol.implicitHeight + 14
        radius: Math.min(14, panel.corner)
        color: panel.cardBg
        border.width: skin.material ? 0 : 1
        border.color: panel.borderLine
        Accessible.role: Accessible.ListItem
        Accessible.name: rowCard.item
            ? rowCard.item.name + ", " + rowCard.versions + ", " + rowCard.item.sourceLabel
            : ""
        Column {
            id: rowCol
            x: 12
            y: 7
            width: Math.max(0, parent.width - 24)
            spacing: 1
            Label {
                width: parent.width
                text: rowCard.item ? rowCard.item.name : ""
                font.pixelSize: panel.bodySize
                font.weight: 580
                color: panel.ink
            }
            Label {
                width: parent.width
                text: rowCard.versions
                font.pixelSize: panel.smallSize - 1
                font.weight: 460
                color: panel.soft
            }
        }
        HoverHandler {
            id: rowHover
        }
        Controls.ToolTip.visible: rowHover.hovered && !!rowCard.item
        Controls.ToolTip.delay: 500
        Controls.ToolTip.text: rowCard.item
            ? I18n.tooltip(rowCard.item.name + "  ·  " + rowCard.versions +
                "  ·  " + rowCard.item.sourceLabel)
            : ""
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: panel.pad
        spacing: 10

        RowLayout {
            Layout.fillWidth: true
            spacing: 8

            IconBtn {
                id: backButton
                objectName: "updates-back"
                symbol: "arrow_back"
                title: I18n.t("Voltar")
                onClicked: panel.back()
            }

            Label {
                Layout.fillWidth: true
                text: I18n.t("Atualizações")
                font.pixelSize: skin.material ? 18 : 16
                font.weight: 660
            }

            IconBtn {
                id: shellButton
                objectName: "updates-shell"
                visible: panel.available && !!panel.host?.shellUpdates && !!panel.theme?.showSettings
                symbol: "sync"
                title: I18n.t("Atualizar a Ananta")
                contentItem: AnantaMark { theme: panel.theme; edge: 21; tint: panel.ink; ink: panel.ink }
                onClicked: {
                    const settings = panel.theme
                    panel.tools.dismiss()
                    settings.showSettings("shellUpdates")
                }
            }
            TextBtn {
                id: refreshButton
                objectName: "updates-refresh"
                visible: panel.available
                enabled: panel.available && !panel.busy
                symbol: "refresh"
                caption: panel.busy ? I18n.t("Verificando…") : I18n.t("Verificar")
                title: panel.busy ? I18n.t("Verificando…") : I18n.t("Verificar atualizações")
                filled: true
                onClicked: panel.refresh()
            }

            IconBtn {
                id: closeButton
                objectName: "updates-close"
                symbol: "close"
                title: I18n.t("Fechar")
                visible: !!panel.tools && typeof panel.tools.dismiss === "function"
                flat: !skin.material && !skin.ubuntu
                onClicked: panel.closePanel()
            }
        }

        Flickable {
            id: scrollArea
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
            contentWidth: width
            contentHeight: body.implicitHeight + 4
            boundsBehavior: Flickable.StopAtBounds
            flickableDirection: Flickable.VerticalFlick
            Controls.ScrollBar.vertical: Controls.ScrollBar { policy: Controls.ScrollBar.AsNeeded }

            Column {
                id: body
                width: Math.max(0, scrollArea.width -
                    (scrollArea.contentHeight > scrollArea.height ? 8 : 0))
                spacing: 10

                EmptyNote {
                    visible: !panel.available
                    symbol: "lock"
                    headline: I18n.t("Atualizações indisponíveis")
                    detail: I18n.t("A consulta de atualizações só fica disponível em uma sessão verificada e desbloqueada do desktop.")
                }

                Rectangle {
                    id: summaryCard
                    visible: panel.available
                    width: parent ? parent.width : 0
                    implicitHeight: summaryRow.implicitHeight + 24
                    radius: Math.min(20, panel.corner)
                    color: panel.summaryColor
                    border.width: panel.summaryAlert || panel.summaryGood ? 1
                        : (skin.material ? 0 : 1)
                    border.color: panel.summaryBorder
                    Behavior on color { ColorAnimation { duration: panel.animMs } }
                    Accessible.role: Accessible.Grouping
                    Accessible.name: panel.stateHeadline +
                        (panel.stateDetail ? ". " + panel.stateDetail : "")

                    RowLayout {
                        id: summaryRow
                        x: 12
                        y: 12
                        width: Math.max(0, parent.width - 24)
                        spacing: 10

                        Rectangle {
                            Layout.preferredWidth: 42
                            Layout.preferredHeight: 42
                            radius: 21
                            color: panel.summaryAlert ? Qt.alpha(panel.danger, .16)
                                : panel.summaryGood ? Qt.alpha(panel.accent, .20)
                                : Qt.alpha(panel.accent, .14)
                            Glyph {
                                anchors.centerIn: parent
                                text: panel.stateGlyph
                                font.pixelSize: 22
                                color: panel.summaryAlert ? panel.danger : panel.accent
                            }
                        }

                        Column {
                            Layout.fillWidth: true
                            spacing: 2
                            Label {
                                width: parent.width
                                text: panel.stateHeadline
                                font.pixelSize: panel.compact ? 15 : 16
                                font.weight: 660
                                wrapMode: Text.WordWrap
                                maximumLineCount: 2
                                elide: Text.ElideRight
                                color: panel.ink
                            }
                            Label {
                                visible: !!panel.stateDetail
                                width: parent.width
                                text: panel.stateDetail
                                font.pixelSize: panel.smallSize
                                font.weight: 440
                                color: panel.soft
                                wrapMode: Text.WordWrap
                                maximumLineCount: 4
                                elide: Text.ElideNone
                            }
                            Label {
                                visible: panel.showChecked
                                width: parent.width
                                text: panel.showChecked
                                    ? I18n.t("Última consulta: %1", [panel.formatChecked(panel.view.checkedAt)])
                                    : ""
                                font.pixelSize: Math.max(10, panel.smallSize - 2)
                                font.weight: 440
                                color: panel.soft
                            }
                        }
                    }
                }

                Column {
                    id: filterBlock
                    visible: panel.showList
                    width: parent ? parent.width : 0
                    spacing: 8

                    Item {
                        width: parent.width
                        height: 38

                        Controls.TextField {
                            id: searchField
                            objectName: "updates-search"
                            anchors.fill: parent
                            focusPolicy: Qt.StrongFocus
                            selectByMouse: true
                            leftPadding: 34
                            rightPadding: searchField.text.length ? 36 : 12
                            topPadding: 0
                            bottomPadding: 0
                            verticalAlignment: TextInput.AlignVCenter
                            font.family: panel.style.family
                            font.pixelSize: panel.bodySize - 1
                            color: panel.ink
                            placeholderText: I18n.t("Buscar por nome, versão ou fonte")
                            placeholderTextColor: panel.soft
                            selectionColor: panel.accent
                            selectedTextColor: panel.accentForeground
                            inputMethodHints: Qt.ImhNoPredictiveText | Qt.ImhNoAutoUppercase
                            Accessible.name: I18n.t("Buscar")
                            Accessible.description: I18n.t("Buscar por nome, versão ou fonte")
                            onTextEdited: panel.query = text
                            Keys.priority: Keys.BeforeItem
                            Keys.onEscapePressed: event => {
                                event.accepted = true
                                panel.back()
                            }
                            Keys.onPressed: event => {
                                const k = event.key
                                if (k === Qt.Key_Tab || k === Qt.Key_Backtab || k === Qt.Key_Up ||
                                        k === Qt.Key_Down || k === Qt.Key_PageUp ||
                                        k === Qt.Key_PageDown)
                                    panel.key(event)
                            }
                            background: Rectangle {
                                radius: skin.material || skin.ubuntu ? height / 2
                                    : Math.min(10, panel.btnRadius)
                                color: panel.cardBg
                                border.width: searchField.activeFocus ? 2 : 1
                                border.color: searchField.activeFocus
                                    ? panel.focusColor : panel.borderLine
                                Behavior on border.color { ColorAnimation { duration: panel.animMs } }
                            }
                        }

                        Glyph {
                            anchors.left: parent.left
                            anchors.leftMargin: 11
                            anchors.verticalCenter: parent.verticalCenter
                            text: "search"
                            font.pixelSize: 17
                            color: panel.soft
                            z: 1
                        }

                        IconBtn {
                            id: clearSearchButton
                            anchors.right: parent.right
                            anchors.rightMargin: 5
                            anchors.verticalCenter: parent.verticalCenter
                            width: 26
                            height: 26
                            glyphSize: 15
                            symbol: "clear"
                            title: I18n.t("Limpar busca")
                            visible: searchField.text.length > 0
                            flat: true
                            z: 2
                            onClicked: panel.clearSearch()
                        }
                    }

                    Flow {
                        id: chipFlow
                        width: parent ? parent.width : 0
                        height: implicitHeight
                        spacing: 6
                        Repeater {
                            id: chipRepeater
                            model: panel.view.chips
                            delegate: Chip {
                                required property var modelData
                                required property int index
                                chipId: modelData.id
                                caption: modelData.id === "" ? I18n.t("Todas") : modelData.label
                                amount: modelData.count
                                selected: panel.view.sourceFilter === modelData.id
                                onClicked: panel.sourceFilter = modelData.id
                                Keys.onLeftPressed: panel.shiftChip(index, -1)
                                Keys.onRightPressed: panel.shiftChip(index, 1)
                            }
                        }
                    }
                }

                Rectangle {
                    id: errorCard
                    visible: panel.available && !!panel.view.error && panel.view.ok
                    width: parent ? parent.width : 0
                    implicitHeight: errorRow.implicitHeight + 20
                    radius: Math.min(16, panel.corner)
                    color: Qt.alpha(panel.danger, .10)
                    border.width: 1
                    border.color: Qt.alpha(panel.danger, .38)
                    Accessible.role: Accessible.AlertMessage
                    Accessible.name: panel.view.error
                    RowLayout {
                        id: errorRow
                        x: 12
                        y: 10
                        width: Math.max(0, parent.width - 24)
                        spacing: 8
                        Glyph {
                            Layout.alignment: Qt.AlignTop
                            text: "error_outline"
                            font.pixelSize: 17
                            color: panel.danger
                        }
                        Label {
                            Layout.fillWidth: true
                            text: panel.view.error
                            font.pixelSize: panel.smallSize
                            font.weight: 460
                            color: panel.ink
                            wrapMode: Text.WordWrap
                            maximumLineCount: 4
                            elide: Text.ElideNone
                        }
                    }
                }

                Rectangle {
                    id: partialCard
                    visible: panel.available && panel.view.ok && panel.view.failed.length > 0
                    width: parent ? parent.width : 0
                    implicitHeight: partialCol.implicitHeight + 20
                    radius: Math.min(16, panel.corner)
                    color: Qt.alpha(panel.accent, .10)
                    border.width: 1
                    border.color: Qt.alpha(panel.accent, .36)
                    Column {
                        id: partialCol
                        x: 12
                        y: 10
                        width: Math.max(0, parent.width - 24)
                        spacing: 4
                        RowLayout {
                            width: parent.width
                            spacing: 6
                            Glyph {
                                text: "info"
                                font.pixelSize: 16
                                color: panel.accent
                            }
                            Label {
                                Layout.fillWidth: true
                                text: panel.view.state === "failed" ? I18n.t("Falha na consulta") : I18n.t("Consulta parcial")
                                font.weight: 640
                                color: panel.ink
                                elide: Text.ElideNone
                            }
                            Label {
                                text: String(panel.view.failed.length)
                                font.pixelSize: 11
                                color: panel.soft
                            }
                        }
                        Label {
                            width: parent.width
                            visible: panel.view.state !== "failed"
                            text: I18n.t("Resultados incompletos. Confira as fontes abaixo.")
                            font.pixelSize: panel.smallSize - 1
                            font.weight: 440
                            color: panel.soft
                            wrapMode: Text.WordWrap
                            maximumLineCount: 3
                            elide: Text.ElideNone
                        }
                        Repeater {
                            model: panel.view.failed
                            delegate: RowLayout {
                                required property var modelData
                                width: parent ? parent.width : 0
                                spacing: 6
                                Glyph {
                                    text: "error_outline"
                                    font.pixelSize: 14
                                    color: panel.danger
                                }
                                Label {
                                    Layout.fillWidth: true
                                    text: modelData.label
                                    font.pixelSize: panel.smallSize - 1
                                    font.weight: 560
                                    color: panel.ink
                                }
                                Label {
                                    text: I18n.t(modelData.reasonKey)
                                    font.pixelSize: panel.smallSize - 1
                                    font.weight: 440
                                    color: panel.soft
                                    elide: Text.ElideNone
                                }
                            }
                        }
                    }
                }

                EmptyNote {
                    visible: panel.available && panel.view.state === "filtered"
                    symbol: "search_off"
                    headline: I18n.t("Nenhum resultado")
                    detail: I18n.t("Nenhuma atualização corresponde à busca ou à fonte escolhida.")
                }

                RowLayout {
                    id: pager
                    width: parent.width
                    visible: panel.pageCount > 1
                    IconBtn {
                        id: previousPage
                        objectName: "updates-previous"
                        title: I18n.t("Anterior")
                        symbol: "chevron_left"
                        enabled: panel.pageIndex > 0
                        onClicked: panel.changePage(panel.pageIndex - 1)
                    }
                    Label {
                        Layout.fillWidth: true
                        horizontalAlignment: Text.AlignHCenter
                        text: I18n.t("Página %1 de %2", [panel.pageIndex + 1, panel.pageCount])
                    }
                    IconBtn {
                        id: nextPage
                        objectName: "updates-next"
                        title: I18n.t("Próxima")
                        symbol: "chevron_right"
                        enabled: panel.pageIndex + 1 < panel.pageCount
                        onClicked: panel.changePage(panel.pageIndex + 1)
                    }
                }

                Column {
                    id: listColumn
                    visible: panel.showList && panel.view.groups.length > 0
                    width: parent ? parent.width : 0
                    spacing: 10
                    Accessible.role: Accessible.List
                    Accessible.name: I18n.t("Atualizações")
                    Repeater {
                        model: panel.pageGroups
                        delegate: Column {
                            id: groupCol
                            required property var modelData
                            width: parent ? parent.width : 0
                            spacing: 6
                            RowLayout {
                                width: parent.width
                                height: 24
                                spacing: 6
                                Glyph {
                                    text: groupCol.modelData.local ? "storage" : "cloud"
                                    font.pixelSize: 16
                                    color: panel.accent
                                }
                                Label {
                                    Layout.fillWidth: true
                                    text: groupCol.modelData.label
                                    font.pixelSize: 12
                                    font.weight: 660
                                    color: panel.soft
                                }
                                Rectangle {
                                    implicitWidth: originLabel.implicitWidth + 12
                                    implicitHeight: 18
                                    radius: 9
                                    color: Qt.alpha(panel.ink, .07)
                                    Label {
                                        id: originLabel
                                        anchors.centerIn: parent
                                        text: groupCol.modelData.local
                                            ? I18n.t("Cache local") : I18n.t("Rede")
                                        font.pixelSize: 10
                                        font.weight: 520
                                        color: panel.soft
                                        elide: Text.ElideNone
                                    }
                                }
                                Label {
                                    text: String(groupCol.modelData.count)
                                    font.pixelSize: 11
                                    color: panel.soft
                                }
                            }
                            Repeater {
                                model: groupCol.modelData.items
                                delegate: UpdateRow {
                                    required property var modelData
                                    item: modelData
                                }
                            }
                        }
                    }
                }

                Rectangle {
                    id: footerCard
                    visible: panel.available
                    width: parent ? parent.width : 0
                    implicitHeight: footerRow.implicitHeight + 20
                    radius: Math.min(16, panel.corner)
                    color: panel.cardBg
                    border.width: skin.material ? 0 : 1
                    border.color: panel.borderLine
                    RowLayout {
                        id: footerRow
                        x: 12
                        y: 10
                        width: Math.max(0, parent.width - 24)
                        spacing: 8
                        Glyph {
                            Layout.alignment: Qt.AlignTop
                            text: "info"
                            font.pixelSize: 16
                            color: panel.soft
                        }
                        Label {
                            Layout.fillWidth: true
                            text: I18n.t("Apenas cache local. Nada será instalado.")
                            font.pixelSize: panel.smallSize - 1
                            font.weight: 440
                            color: panel.soft
                            wrapMode: Text.WordWrap
                            maximumLineCount: 6
                            elide: Text.ElideNone
                        }
                    }
                }
            }
        }
    }
}
