pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Controls.Basic as Controls

// Native editor for the active bar layout. It changes the same DesktopProfile
// values as BarSettings (bars and deckStyle through assignBar/save) and never
// touches the theme, the dock, the widgets or the material workbench.
Item {
    id: page
    objectName: "settings-modules"
    required property var view
    readonly property var skin: view.skin
    readonly property var host: view.host
    readonly property var prefs: view.prefs
    readonly property var zones: prefs.bars[prefs.deckStyle]
    readonly property bool verticalBar: prefs.vertical
    readonly property var zoneNames: verticalBar
        ? [I18n.t("Topo"), I18n.t("Centro"), I18n.t("Base")]
        : [I18n.t("Esquerda"), I18n.t("Centro"), I18n.t("Direita")]
    readonly property var presets: [I18n.t("Clássica"), I18n.t("Pulso"), I18n.t("Foco")]
    readonly property int total: zones.reduce((count, zone) => count + zone.length, 0)
    readonly property bool split: width >= 720
    readonly property bool editing: search.activeFocus
    readonly property real margin: skin.mac ? 12 : skin.win ? 16 : 14
    readonly property real topMargin: skin.mac ? 4 : 8
    readonly property real bottomMargin: skin.mac ? 10 : 12
    readonly property real gap: height < 470 ? 7 : 10
    readonly property real panelPad: skin.mac ? 12 : 14
    readonly property real leftWidth: split
        ? Math.max(316, Math.min(430, Math.round((width - 2 * margin - gap) * .46)))
        : width - 2 * margin

    property string chosen: "menu"
    readonly property var choice: host.info(chosen) || ({ id: chosen, name: chosen, symbol: "apps" })
    readonly property int which: zones.findIndex(zone => zone.includes(chosen))
    readonly property int position: which < 0 ? -1 : zones[which].indexOf(chosen)
    readonly property bool canRemove: which >= 0 && total > 1
    readonly property var hiddenModules: host.modules.filter(item => !zones.some(zone => zone.includes(item.id)))
    readonly property var catalogItems: {
        const terms = page.words(search.text)
        const all = page.host.modules
        if (!terms.length) return all
        return all.filter(item => {
            const text = page.fold(page.catalogLabel(item.id) + " " + page.moduleName(item.id))
            return terms.every(term => text.includes(term))
        })
    }
    property string dragging: ""
    property point at
    property int targetZone: -1
    property int insertAt: -1

    function fold(value: var): string {
        return String(value || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().trim()
    }
    function words(value: var): var {
        const text = page.fold(value)
        return text ? text.split(/\s+/) : []
    }
    function moduleName(key: string): string {
        const info = page.host.info(key)
        return info?.name || key
    }
    function catalogLabel(key: string): string {
        return key === "clipboard" ? I18n.t("Histórico") : page.moduleName(key)
    }
    function set(key: string, value: var): void {
        page.prefs[key] = value
        page.prefs.save()
    }
    function restore(): void {
        const next = page.prefs.bars.slice()
        next[page.prefs.deckStyle] = page.prefs.initialBars[page.prefs.deckStyle].map(zone => zone.slice())
        page.set("bars", next)
        page.cancelDrop()
    }
    function moveTo(zone: int): void {
        if (page.which === zone) return
        page.prefs.assignBar(page.chosen, zone, -1)
        page.cancelDrop()
    }
    function shift(delta: int): void {
        if (page.which < 0) return
        const next = page.position + delta
        if (next < 0 || next >= page.zones[page.which].length) return
        page.prefs.assignBar(page.chosen, page.which, next)
    }
    function remove(): void {
        if (!page.canRemove) return
        page.prefs.assignBar(page.chosen, -1, -1)
    }
    function addCenter(): void {
        if (page.which >= 0) return
        page.prefs.assignBar(page.chosen, 1, -1)
    }
    function pointAt(p: point): void {
        at = page.mapFromItem(null, p.x, p.y)
        targetZone = -1
        insertAt = -1
        for (let n = 0; n < 3; ++n) {
            const strip = strips.itemAt(n)
            if (!strip) continue
            const local = strip.mapFromItem(page, at.x, at.y)
            if (!strip.contains(local)) continue
            targetZone = n
            insertAt = strip.findPosition(local.x, local.y)
            break
        }
    }
    function completeDrop(): void {
        if (!page.dragging) return
        const item = page.dragging
        const zone = page.targetZone
        const source = page.which
        const before = page.position
        let pos = page.insertAt
        if (zone === source && before >= 0 && before < pos) pos--
        page.cancelDrop()
        if (zone >= 0) page.prefs.assignBar(item, zone, pos)
    }
    function cancelDrop(): void {
        page.dragging = ""
        page.targetZone = -1
        page.insertAt = -1
    }
    function find(): void {
        if (!split) revealItem(search)
        search.forceActiveFocus()
        search.selectAll()
    }
    function cancelInput(): void {
        search.text = ""
        page.forceActiveFocus()
    }
    function resetScroll(): void {
        if (scroll) scroll.contentY = 0
    }
    function revealItem(item: var): void {
        if (!item || !scroll) return
        const spot = item.mapToItem(scroll.contentItem, 0, 0)
        const top = spot.y
        const bottom = spot.y + item.height
        if (top < scroll.contentY + 6) scroll.contentY = Math.max(0, top - 8)
        else if (bottom > scroll.contentY + scroll.height - 6)
            scroll.contentY = Math.min(Math.max(0, scroll.contentHeight - scroll.height), bottom - scroll.height + 8)
    }
    onVisibleChanged: if (!visible) page.cancelDrop()

    component Word: DeskLabel { theme: page.skin }
    component Hint: Word {
        size: Math.max(11, page.skin.body - 2)
        color: page.skin.muted
        wrapMode: Text.Wrap
        maximumLineCount: 3
    }
    component Handle: DragHandler {
        id: handle
        required property string key
        target: null
        dragThreshold: 6
        onActiveChanged: {
            if (active) {
                page.chosen = key
                page.dragging = key
                page.pointAt(centroid.scenePosition)
            } else if (page.dragging === key) page.completeDrop()
        }
        onActiveTranslationChanged: if (active) page.pointAt(centroid.scenePosition)
        onCanceled: page.cancelDrop()
    }

    Flickable {
        id: scroll
        objectName: "modules-scroll"
        anchors.fill: parent
        clip: true
        boundsBehavior: Flickable.StopAtBounds
        contentWidth: width
        contentHeight: content.y + content.height + page.bottomMargin
        // Mouse drags belong to the module tiles; wheel, touch and the
        // scrollbar remain available for browsing the page.
        acceptedButtons: Qt.NoButton
        Controls.ScrollBar.vertical: Controls.ScrollBar { width: 6 }

        Column {
            id: content
            x: page.margin
            y: page.topMargin
            width: scroll.width - 2 * page.margin
            spacing: page.gap

            Item {
                id: header
                width: parent.width
                height: page.skin.mac ? 26 : 30
                DeskLabel {
                    anchors.left: parent.left
                    anchors.right: statusLabel.left
                    anchors.rightMargin: 10
                    anchors.verticalCenter: parent.verticalCenter
                    theme: page.skin
                    text: I18n.t("Módulos da barra ativa")
                    size: page.skin.body + 2
                    weight: 660
                    color: page.skin.ink
                }
                DeskLabel {
                    id: statusLabel
                    visible: !!page.prefs.error
                    anchors.right: parent.right
                    anchors.verticalCenter: parent.verticalCenter
                    width: visible ? Math.min(implicitWidth, parent.width * .45) : 0
                    theme: page.skin
                    text: I18n.message(page.prefs.error)
                    color: page.skin.error
                    size: page.skin.body - 2
                    horizontalAlignment: Text.AlignRight
                }
            }

            Grid {
                id: layout
                width: parent.width
                columns: page.split ? 2 : 1
                columnSpacing: page.gap
                rowSpacing: page.gap

                Column {
                    id: leftCol
                    width: page.split ? page.leftWidth : layout.width
                    spacing: page.gap

                    Hint {
                        width: parent.width
                        text: I18n.t("Arraste ou clique no módulo e depois no grupo.")
                        maximumLineCount: 2
                    }

                    Item {
                        id: deckHead
                        width: parent.width
                        height: page.skin.mac ? 28 : 32
                        Word {
                            anchors.left: parent.left
                            anchors.verticalCenter: parent.verticalCenter
                            text: I18n.t("Barra")
                            weight: 630
                            size: page.skin.body
                        }
                        SettingsButton {
                            objectName: "module-restore"
                            anchors.right: parent.right
                            anchors.verticalCenter: parent.verticalCenter
                            skin: page.skin
                            glyph: "restore"
                            text: I18n.t("Restaurar este perfil")
                            hint: I18n.t("Restaurar este perfil")
                            textSize: page.skin.mac ? 12 : 13
                            iconSize: 16
                            height: parent.height
                            onClicked: page.restore()
                        }
                    }

                    Row {
                        id: deckRow
                        width: parent.width
                        height: page.skin.mac ? 28 : 32
                        spacing: 5
                        Repeater {
                            model: [0, 1, 2]
                            SettingsButton {
                                required property int index
                                objectName: "module-deck-" + index
                                skin: page.skin
                                width: Math.floor((deckRow.width - 2 * deckRow.spacing) / 3)
                                height: deckRow.height
                                text: page.presets[index]
                                glyph: ["view_compact", "graphic_eq", "lens"][index]
                                primary: page.prefs.deckStyle === index
                                textSize: page.skin.mac ? 12 : 13
                                hint: I18n.t("Barra ") + (index + 1)
                                Accessible.checkable: true
                                Accessible.checked: primary
                                onClicked: if (page.prefs.deckStyle !== index) page.set("deckStyle", index)
                            }
                        }
                    }

                    Rectangle {
                        id: zonesPanel
                        width: parent.width
                        height: zonesCol.height + 2 * page.panelPad
                        radius: page.skin.corner
                        color: page.skin.surface
                        border.width: 1
                        border.color: page.skin.border

                        Column {
                            id: zonesCol
                            x: page.panelPad
                            y: page.panelPad
                            width: parent.width - 2 * page.panelPad
                            spacing: 6
                            Repeater {
                                id: strips
                                model: 3
                                Rectangle {
                                    id: strip
                                    objectName: "module-strip-" + index
                                    required property int index
                                    readonly property var items: page.zones[index]
                                    readonly property bool highlight: page.dragging !== ""
                                        ? page.targetZone === index : page.which === index
                                    width: zonesCol.width
                                    height: Math.max(54, tokenFlow.y + tokenFlow.height + 8)
                                    radius: Math.min(13, Math.max(5, page.skin.corner + 2))
                                    color: highlight ? Qt.alpha(page.skin.accent, .15) : Qt.alpha(page.skin.ink, .055)
                                    border.width: highlight ? 1 : 0
                                    border.color: page.skin.accent
                                    function findPosition(px: real, py: real): int {
                                        let result = 0
                                        for (let i = 0; i < tokenRepeater.count; ++i) {
                                            const token = tokenRepeater.itemAt(i)
                                            if (!token) continue
                                            const cx = tokenFlow.x + token.x + token.width / 2
                                            const cy = tokenFlow.y + token.y + token.height / 2
                                            if (cy < py - token.height * .45 ||
                                                    (Math.abs(cy - py) <= token.height * .6 && cx < px)) result = i + 1
                                        }
                                        return result
                                    }
                                    function marker(pos: int): var {
                                        const count = tokenRepeater.count
                                        const fallback = ({ x: tokenFlow.x + 2, y: tokenFlow.y + 5 })
                                        if (!count) return fallback
                                        if (pos >= count) {
                                            const last = tokenRepeater.itemAt(count - 1)
                                            if (!last) return fallback
                                            return ({ x: tokenFlow.x + last.x + last.width + 2, y: tokenFlow.y + last.y + 4 })
                                        }
                                        const item = tokenRepeater.itemAt(Math.max(0, pos))
                                        if (!item) return fallback
                                        return ({ x: tokenFlow.x + item.x - 3, y: tokenFlow.y + item.y + 4 })
                                    }
                                    SettingsButton {
                                        id: zoneButton
                                        objectName: "module-zone-" + strip.index
                                        x: 4
                                        width: 102
                                        height: 36
                                        anchors.verticalCenter: parent.verticalCenter
                                        skin: page.skin
                                        plain: true
                                        text: page.zoneNames[strip.index]
                                        glyph: page.which === strip.index ? "check" : "add"
                                        iconSize: 16
                                        textSize: page.skin.mac ? 12 : 13
                                        hint: page.which === strip.index
                                            ? I18n.t("Grupo · ") + page.zoneNames[strip.index]
                                            : I18n.t("Mover ") + (page.choice.name || page.chosen) +
                                                I18n.t(" para ") + page.zoneNames[strip.index]
                                        Accessible.selected: page.which === strip.index
                                        onClicked: page.moveTo(strip.index)
                                    }
                                    Rectangle {
                                        x: 110
                                        width: 1
                                        height: Math.max(18, strip.height - 20)
                                        anchors.verticalCenter: parent.verticalCenter
                                        color: Qt.alpha(page.skin.ink, .14)
                                    }
                                    Hint {
                                        x: 120
                                        anchors.verticalCenter: parent.verticalCenter
                                        visible: strip.items.length === 0
                                        text: I18n.t("Solte um módulo aqui")
                                        size: page.skin.body - 1
                                        maximumLineCount: 1
                                    }
                                    Flow {
                                        id: tokenFlow
                                        x: 118
                                        y: 8
                                        width: parent.width - x - 8
                                        spacing: 4
                                        Repeater {
                                            id: tokenRepeater
                                            model: strip.items
                                            Controls.AbstractButton {
                                                id: token
                                                required property string modelData
                                                readonly property var info: page.host.info(modelData) ||
                                                    ({ id: modelData, name: modelData, symbol: "apps" })
                                                readonly property bool active: page.chosen === modelData
                                                readonly property color fg: active ? page.skin.accentText : page.skin.ink
                                                objectName: "module-token-" + modelData
                                                width: 38
                                                height: 38
                                                padding: 0
                                                hoverEnabled: true
                                                focusPolicy: Qt.StrongFocus
                                                opacity: page.dragging === modelData ? .35 : 1
                                                Accessible.name: info.name || modelData
                                                Accessible.selected: active
                                                Controls.ToolTip.text: info.name || modelData
                                                Controls.ToolTip.visible: hovered && page.dragging === ""
                                                Controls.ToolTip.delay: 450
                                                onClicked: page.chosen = modelData
                                                onVisualFocusChanged: if (visualFocus) page.chosen = modelData
                                                Keys.onReturnPressed: event => { if (!event.isAutoRepeat) click() }
                                                Keys.onEnterPressed: event => { if (!event.isAutoRepeat) click() }
                                                background: Rectangle {
                                                    radius: Math.min(12, Math.max(4, page.skin.corner + 2))
                                                    color: token.active ? page.skin.accent
                                                        : token.hovered ? page.skin.hovered : Qt.alpha(page.skin.ink, .07)
                                                    border.width: token.visualFocus ? 2 : token.active ? 1 : 0
                                                    border.color: token.visualFocus ? page.skin.link : Qt.alpha(page.skin.accent, .5)
                                                    Behavior on color { ColorAnimation { duration: page.prefs.millis(105) } }
                                                }
                                                contentItem: Item {
                                                    Loader {
                                                        active: token.modelData === "menu"
                                                        anchors.centerIn: parent
                                                        width: 24
                                                        height: 24
                                                        sourceComponent: LauncherIcon {
                                                            host: page.host
                                                            theme: page.skin
                                                            ink: token.fg
                                                            neutral: token.fg
                                                        }
                                                    }
                                                    DeskLabel {
                                                        visible: token.modelData !== "menu"
                                                        anchors.centerIn: parent
                                                        theme: page.skin
                                                        glyph: token.info.symbol || "apps"
                                                        size: 21
                                                        color: token.active ? page.skin.accentText
                                                            : page.skin.dark ? Qt.lighter(page.skin.accent, 1.25) : page.skin.accent
                                                    }
                                                }
                                                Handle { key: token.modelData }
                                            }
                                        }
                                    }
                                    Rectangle {
                                        visible: page.dragging !== "" && page.targetZone === strip.index
                                        readonly property var spot: strip.marker(page.insertAt)
                                        x: spot.x
                                        y: spot.y
                                        width: 3
                                        height: 30
                                        radius: 1.5
                                        color: page.skin.accent
                                    }
                                }
                            }
                        }
                    }

                    Rectangle {
                        id: selectedPanel
                        width: parent.width
                        height: 58
                        radius: page.skin.corner
                        color: page.skin.surface
                        border.width: 1
                        border.color: page.skin.border

                        Item {
                            anchors.fill: parent
                            anchors.leftMargin: page.panelPad
                            anchors.rightMargin: 8
                            Loader {
                                active: page.chosen === "menu"
                                x: 0
                                anchors.verticalCenter: parent.verticalCenter
                                width: 26
                                height: 26
                                sourceComponent: LauncherIcon {
                                    host: page.host
                                    theme: page.skin
                                    ink: page.skin.accent
                                    neutral: page.skin.ink
                                }
                            }
                            DeskLabel {
                                visible: page.chosen !== "menu"
                                x: 0
                                width: 28
                                height: parent.height
                                horizontalAlignment: Text.AlignHCenter
                                theme: page.skin
                                glyph: page.choice.symbol || "apps"
                                size: 24
                                color: page.skin.dark ? Qt.lighter(page.skin.accent, 1.25) : page.skin.accent
                            }
                            Column {
                                x: 36
                                width: Math.max(20, selectedActions.x - x - 8)
                                anchors.verticalCenter: parent.verticalCenter
                                spacing: 1
                                DeskLabel {
                                    id: selectedName
                                    width: parent.width
                                    theme: page.skin
                                    text: page.choice.name || page.chosen
                                    size: page.skin.body
                                    weight: 630
                                    Controls.ToolTip.text: text
                                    Controls.ToolTip.visible: selectedHover.hovered && truncated
                                    Controls.ToolTip.delay: 450
                                    HoverHandler { id: selectedHover }
                                }
                                DeskLabel {
                                    width: parent.width
                                    theme: page.skin
                                    text: page.which < 0
                                        ? I18n.t("Escolha um grupo acima")
                                        : I18n.t("Grupo · ") + page.zoneNames[page.which]
                                    size: Math.max(11, page.skin.body - 2)
                                    color: page.skin.muted
                                }
                            }
                            Row {
                                id: selectedActions
                                anchors.right: parent.right
                                anchors.verticalCenter: parent.verticalCenter
                                spacing: 3
                                SettingsButton {
                                    objectName: "module-prev"
                                    visible: page.which >= 0
                                    skin: page.skin
                                    glyph: "arrow_back"
                                    hint: I18n.t("Mover para a esquerda")
                                    plain: true
                                    iconSize: 18
                                    width: 30
                                    height: 30
                                    enabled: page.which >= 0 && page.position > 0
                                    onClicked: page.shift(-1)
                                }
                                SettingsButton {
                                    objectName: "module-next"
                                    visible: page.which >= 0
                                    skin: page.skin
                                    glyph: "arrow_forward"
                                    hint: I18n.t("Mover para a direita")
                                    plain: true
                                    iconSize: 18
                                    width: 30
                                    height: 30
                                    enabled: page.which >= 0 && page.position < page.zones[page.which].length - 1
                                    onClicked: page.shift(1)
                                }
                                SettingsButton {
                                    objectName: "module-remove"
                                    visible: page.which >= 0
                                    skin: page.skin
                                    glyph: "visibility_off"
                                    hint: I18n.t("Retirar da barra")
                                    primary: true
                                    iconSize: 17
                                    width: 34
                                    height: 30
                                    enabled: page.canRemove
                                    onClicked: page.remove()
                                }
                                SettingsButton {
                                    objectName: "module-add"
                                    visible: page.which < 0
                                    skin: page.skin
                                    glyph: "add"
                                    hint: I18n.t("Adicionar ao centro")
                                    primary: true
                                    iconSize: 19
                                    width: 34
                                    height: 30
                                    onClicked: page.addCenter()
                                }
                            }
                        }
                    }
                }

                Column {
                    id: rightCol
                    width: page.split ? layout.width - page.leftWidth - layout.columnSpacing : layout.width
                    spacing: page.gap

                    Rectangle {
                        id: hiddenPanel
                        width: parent.width
                        height: hiddenCol.height + 2 * page.panelPad
                        radius: page.skin.corner
                        color: page.skin.surface
                        border.width: 1
                        border.color: page.skin.border

                        Column {
                            id: hiddenCol
                            x: page.panelPad
                            y: page.panelPad
                            width: parent.width - 2 * page.panelPad
                            spacing: 7
                            Word {
                                text: I18n.t("Ocultos")
                                weight: 630
                                size: page.skin.body + 1
                            }
                            Grid {
                                id: hiddenGrid
                                visible: page.hiddenModules.length > 0
                                width: parent.width
                                columns: 2
                                columnSpacing: 4
                                rowSpacing: 4
                                Repeater {
                                    model: page.hiddenModules
                                    Controls.AbstractButton {
                                        id: hiddenChip
                                        required property var modelData
                                        readonly property bool active: page.chosen === modelData.id
                                        readonly property var info: page.host.info(modelData.id) || modelData
                                        objectName: "module-hidden-" + modelData.id
                                        width: Math.floor((hiddenGrid.width - hiddenGrid.columnSpacing) / 2)
                                        height: 32
                                        padding: 0
                                        hoverEnabled: true
                                        focusPolicy: Qt.StrongFocus
                                        opacity: page.dragging === modelData.id ? .35 : 1
                                        Accessible.name: info.name || modelData.id
                                        Accessible.selected: active
                                        Controls.ToolTip.text: page.moduleName(modelData.id)
                                        Controls.ToolTip.visible: (hovered || visualFocus) && hiddenLabel.truncated
                                        Controls.ToolTip.delay: 450
                                        onVisualFocusChanged: if (visualFocus) page.revealItem(hiddenChip)
                                        onClicked: page.chosen = modelData.id
                                        onDoubleClicked: {
                                            page.chosen = modelData.id
                                            page.addCenter()
                                        }
                                        Keys.onReturnPressed: event => { if (!event.isAutoRepeat) click() }
                                        Keys.onEnterPressed: event => { if (!event.isAutoRepeat) click() }
                                        background: Rectangle {
                                            radius: Math.min(11, Math.max(4, page.skin.corner + 1))
                                            color: hiddenChip.active ? Qt.alpha(page.skin.accent, .14)
                                                : hiddenChip.hovered ? page.skin.hovered : Qt.alpha(page.skin.ink, .045)
                                            border.width: hiddenChip.visualFocus ? 2 : hiddenChip.active ? 1 : 0
                                            border.color: hiddenChip.visualFocus ? page.skin.link : Qt.alpha(page.skin.accent, .5)
                                            Behavior on color { ColorAnimation { duration: page.prefs.millis(105) } }
                                        }
                                        contentItem: Item {
                                            Loader {
                                                active: hiddenChip.modelData.id === "menu"
                                                x: 7
                                                anchors.verticalCenter: parent.verticalCenter
                                                width: 19
                                                height: 19
                                                sourceComponent: LauncherIcon {
                                                    host: page.host
                                                    theme: page.skin
                                                    ink: page.skin.accent
                                                    neutral: page.skin.ink
                                                }
                                            }
                                            DeskLabel {
                                                visible: hiddenChip.modelData.id !== "menu"
                                                x: 7
                                                width: 20
                                                height: parent.height
                                                horizontalAlignment: Text.AlignHCenter
                                                theme: page.skin
                                                glyph: hiddenChip.info.symbol || "apps"
                                                size: 18
                                                color: hiddenChip.active ? page.skin.link
                                                    : page.skin.dark ? Qt.lighter(page.skin.accent, 1.25) : page.skin.accent
                                            }
                                            DeskLabel {
                                                id: hiddenLabel
                                                x: 32
                                                width: Math.max(10, parent.width - x - 8)
                                                height: parent.height
                                                theme: page.skin
                                                text: page.catalogLabel(hiddenChip.modelData.id)
                                                size: page.skin.mac ? 12 : 13
                                                weight: 580
                                                color: hiddenChip.active ? page.skin.link : page.skin.ink
                                            }
                                        }
                                        Handle { key: hiddenChip.modelData.id }
                                    }
                                }
                            }
                            Hint {
                                visible: page.hiddenModules.length === 0
                                width: parent.width
                                text: I18n.t("Nenhum módulo oculto.")
                                maximumLineCount: 2
                            }
                        }
                    }

                    Rectangle {
                        id: catalogPanel
                        width: parent.width
                        height: catalogCol.height + 2 * page.panelPad
                        radius: page.skin.corner
                        color: page.skin.surface
                        border.width: 1
                        border.color: page.skin.border

                        Column {
                            id: catalogCol
                            x: page.panelPad
                            y: page.panelPad
                            width: parent.width - 2 * page.panelPad
                            spacing: 8
                            Word {
                                text: I18n.t("Módulos")
                                weight: 630
                                size: page.skin.body + 1
                            }
                            Rectangle {
                                id: moduleSearchBox
                                width: parent.width
                                height: page.skin.mac ? 28 : 34
                                radius: page.skin.win ? 5 : page.skin.mac ? 7 : 8
                                color: page.skin.win ? page.skin.button
                                    : page.skin.mac ? Qt.alpha(page.skin.ink, page.skin.dark ? .15 : .07) : page.skin.button
                                border.width: search.activeFocus && !page.skin.win ? 2 : page.skin.win ? 0 : 1
                                border.color: search.activeFocus ? page.skin.link : page.skin.border
                                Rectangle {
                                    visible: page.skin.win
                                    x: 2
                                    y: parent.height - height
                                    width: parent.width - 4
                                    height: search.activeFocus ? 2 : 1
                                    radius: 1
                                    color: search.activeFocus ? page.skin.accent : page.skin.muted
                                }
                                DeskLabel {
                                    x: 10
                                    height: parent.height
                                    theme: page.skin
                                    glyph: "search"
                                    size: 18
                                    color: search.activeFocus ? page.skin.link : page.skin.muted
                                }
                                Controls.TextField {
                                    id: search
                                    objectName: "modules-search"
                                    x: 36
                                    width: parent.width - x - (clearSearch.visible ? 34 : 10)
                                    height: parent.height
                                    background: null
                                    padding: 0
                                    placeholderText: I18n.t("Pesquisar…")
                                    placeholderTextColor: page.skin.muted
                                    color: page.skin.ink
                                    selectionColor: page.skin.accent
                                    selectedTextColor: page.skin.accentText
                                    font.family: page.skin.family
                                    font.pixelSize: page.skin.mac ? 13 : 14
                                    selectByMouse: true
                                    maximumLength: 60
                                    Accessible.name: I18n.t("Pesquisar")
                                    onTextChanged: if (scroll) scroll.contentY = Math.min(scroll.contentY, Math.max(0, scroll.contentHeight - scroll.height))
                                    Keys.onEscapePressed: page.cancelInput()
                                }
                                SettingsButton {
                                    id: clearSearch
                                    objectName: "modules-search-clear"
                                    visible: search.text.length > 0
                                    anchors.right: parent.right
                                    anchors.rightMargin: 4
                                    anchors.verticalCenter: parent.verticalCenter
                                    skin: page.skin
                                    glyph: "close"
                                    hint: I18n.t("Limpar busca")
                                    plain: true
                                    iconSize: 15
                                    width: 24
                                    height: 24
                                    onClicked: {
                                        search.text = ""
                                        search.forceActiveFocus()
                                    }
                                }
                            }
                            Grid {
                                id: catalogGrid
                                width: parent.width
                                columns: 2
                                columnSpacing: 4
                                rowSpacing: 4
                                Repeater {
                                    id: catalogOptions
                                    model: page.catalogItems
                                    Controls.AbstractButton {
                                        id: option
                                        required property var modelData
                                        required property int index
                                        readonly property bool placed: page.zones.some(zone => zone.includes(option.modelData.id))
                                        readonly property bool active: page.chosen === option.modelData.id
                                        readonly property color fg: active ? page.skin.accentText : page.skin.ink
                                        objectName: "module-option-" + option.modelData.id
                                        width: Math.floor((catalogGrid.width - catalogGrid.columnSpacing) / 2)
                                        height: 34
                                        padding: 0
                                        hoverEnabled: true
                                        focusPolicy: Qt.StrongFocus
                                        Accessible.name: page.moduleName(option.modelData.id) +
                                            (option.placed ? I18n.t(", na barra") : I18n.t(", oculto"))
                                        Accessible.selected: active
                                        Controls.ToolTip.text: page.moduleName(option.modelData.id) +
                                            (option.placed ? I18n.t(", na barra") : I18n.t(", oculto"))
                                        Controls.ToolTip.visible: hovered && optionLabel.truncated && page.dragging === ""
                                        Controls.ToolTip.delay: 450
                                        onVisualFocusChanged: if (visualFocus) page.revealItem(option)
                                        onClicked: page.chosen = option.modelData.id
                                        Keys.onPressed: event => {
                                            let next = index
                                            const rows = Math.max(1, Math.floor(scroll.height / (height + catalogGrid.rowSpacing)))
                                            switch (event.key) {
                                            case Qt.Key_Up: next -= 2; break
                                            case Qt.Key_Down: next += 2; break
                                            case Qt.Key_Left: next--; break
                                            case Qt.Key_Right: next++; break
                                            case Qt.Key_PageUp: next -= 2 * rows; break
                                            case Qt.Key_PageDown: next += 2 * rows; break
                                            case Qt.Key_Home: next = 0; break
                                            case Qt.Key_End: next = catalogOptions.count - 1; break
                                            case Qt.Key_Return:
                                            case Qt.Key_Enter: click(); event.accepted = true; return
                                            default: event.accepted = false; return
                                            }
                                            event.accepted = true
                                            const target = catalogOptions.itemAt(
                                                Math.min(catalogOptions.count - 1, Math.max(0, next)))
                                            if (target) target.forceActiveFocus(Qt.TabFocusReason)
                                        }
                                        background: Rectangle {
                                            radius: Math.min(11, Math.max(4, page.skin.corner + 1))
                                            color: option.active ? page.skin.accent
                                                : option.hovered ? page.skin.hovered : Qt.alpha(page.skin.ink, option.placed ? .08 : .045)
                                            border.width: option.visualFocus ? 2 : 0
                                            border.color: page.skin.link
                                            Behavior on color { ColorAnimation { duration: page.prefs.millis(105) } }
                                        }
                                        contentItem: Item {
                                            Loader {
                                                active: option.modelData.id === "menu"
                                                x: 8
                                                anchors.verticalCenter: parent.verticalCenter
                                                width: 21
                                                height: 21
                                                sourceComponent: LauncherIcon {
                                                    host: page.host
                                                    theme: page.skin
                                                    ink: option.fg
                                                    neutral: option.fg
                                                }
                                            }
                                            DeskLabel {
                                                visible: option.modelData.id !== "menu"
                                                x: 8
                                                width: 22
                                                height: parent.height
                                                horizontalAlignment: Text.AlignHCenter
                                                theme: page.skin
                                                glyph: option.modelData.symbol || "apps"
                                                size: 19
                                                color: option.active ? page.skin.accentText
                                                    : page.skin.dark ? Qt.lighter(page.skin.accent, 1.25) : page.skin.accent
                                            }
                                            DeskLabel {
                                                id: optionLabel
                                                x: 36
                                                width: Math.max(10, parent.width - x - 28)
                                                height: parent.height
                                                theme: page.skin
                                                text: page.catalogLabel(option.modelData.id)
                                                size: page.skin.mac ? 12 : 13
                                                weight: 580
                                                color: option.fg
                                            }
                                            DeskLabel {
                                                anchors.right: parent.right
                                                anchors.rightMargin: 8
                                                anchors.verticalCenter: parent.verticalCenter
                                                theme: page.skin
                                                glyph: option.placed ? "check" : "add"
                                                size: 16
                                                color: Qt.alpha(option.fg, .74)
                                            }
                                        }
                                        Handle { key: option.modelData.id }
                                    }
                                }
                            }
                            Hint {
                                visible: page.catalogItems.length === 0
                                width: parent.width
                                horizontalAlignment: Text.AlignHCenter
                                text: I18n.t("Nenhum resultado")
                                maximumLineCount: 2
                            }
                        }
                    }
                }
            }
        }
    }

    // Floating tile that follows the pointer while a module is dragged.
    Rectangle {
        visible: page.dragging !== ""
        z: 20
        width: 46
        height: 46
        x: page.at.x - width / 2
        y: page.at.y - height / 2
        radius: Math.min(14, Math.max(5, page.skin.corner + 4))
        color: page.skin.accent
        border.width: 2
        border.color: page.skin.ink
        rotation: -5
        Loader {
            active: page.chosen === "menu"
            anchors.centerIn: parent
            width: 26
            height: 26
            sourceComponent: LauncherIcon {
                host: page.host
                theme: page.skin
                ink: page.skin.accentText
                neutral: page.skin.accentText
            }
        }
        DeskLabel {
            visible: page.chosen !== "menu"
            anchors.centerIn: parent
            theme: page.skin
            glyph: page.choice.symbol || "apps"
            size: 24
            color: page.skin.accentText
        }
    }
}
