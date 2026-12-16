pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Controls.Basic as Controls

// Native editor for the launcher's favorite slots. It changes the same
// DesktopProfile values as MenuSettings (slots and count) and leaves the
// theme, appearance and the material workbench untouched.
Item {
    id: page
    objectName: "settings-favorites"
    required property var view
    readonly property var skin: view.skin
    readonly property var host: view.host
    readonly property var prefs: view.prefs
    readonly property bool split: width >= 720
    readonly property bool editing: search.activeFocus
    readonly property real margin: skin.mac ? 12 : skin.win ? 16 : 14
    readonly property real topMargin: skin.mac ? 4 : 8
    readonly property real bottomMargin: skin.mac ? 10 : 12
    readonly property real gap: height < 470 ? 7 : 10
    readonly property real panelPad: skin.mac ? 12 : 14
    readonly property real splitLeft: Math.max(292, Math.min(334, Math.round((width - 2 * margin - gap) * .42)))
    property int selected: 0
    property bool programs: false
    property bool choosing: false
    readonly property var target: {
        const list = prefs.menu
        return list[Math.max(0, Math.min(selected, list.length - 1))] || ({ name: "", symbol: "apps", id: "" })
    }
    readonly property var actions: prefs.builtin.map(item => prefs.resolve ? prefs.resolve(item.id) : item)
    readonly property var candidates: {
        const source = programs ? prefs.apps : actions
        const terms = page.words(search.text)
        if (!terms.length) return source
        return source.filter(item => {
            const text = page.fold(item.name)
            return terms.every(term => text.includes(term))
        })
    }

    function fold(value: var): string {
        return String(value || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().trim()
    }
    function words(value: var): var {
        const text = page.fold(value)
        return text ? text.split(/\s+/) : []
    }
    function favoriteName(index: int): string {
        const names = ["Favorito 1","Favorito 2","Favorito 3","Favorito 4","Favorito 5","Favorito 6","Favorito 7","Favorito 8"]
        return I18n.t(names[Math.max(0, Math.min(names.length - 1, index))])
    }
    function set(key: string, value: var): void {
        page.prefs[key] = value
        page.prefs.save()
    }
    function slotOf(id: string): int {
        return page.prefs.slots.indexOf(id)
    }
    function clampSelection(): void {
        const limit = Math.max(0, Math.min(page.prefs.count, page.prefs.slots.length) - 1)
        if (page.selected > limit) page.selected = limit
        if (page.selected < 0) page.selected = 0
    }
    function slotCount(): int {
        return Math.min(page.prefs.count, page.prefs.slots.length)
    }
    function setCount(value: int): void {
        if (page.prefs.count === value) return
        page.selected = Math.min(page.selected, value - 1)
        page.set("count", value)
    }
    function moveFavorite(index: int, delta: int): void {
        const count = page.slotCount()
        const to = index + delta
        if (index < 0 || index >= count || to < 0 || to >= count || to === index) return
        const fromId = page.prefs.slots[index]
        const toId = page.prefs.slots[to]
        if (fromId === toId) return
        // setSlot swaps two existing ids and replaces an empty slot ("blank").
        page.prefs.setSlot(to, fromId)
        if (page.prefs.slots[index] === fromId) page.prefs.setSlot(index, toId)
        page.selected = to
        focusLater(delta>0?"prev":"next")
    }
    function openPicker(index: int): void {
        const count = page.slotCount()
        if (count < 1) return
        page.selected = Math.max(0, Math.min(index, count - 1))
        page.choosing = true
        search.text = ""
        focusLater("query")
    }
    function focusSelected(): void { focusLater("change") }
    function focusLater(which:string):void {
        deferFocus.action=which
        deferFocus.restart()
    }
    // Tie the request to this page's lifetime. Switching settings pages
    // immediately after an assignment must not steal focus from the new one.
    Timer {
        id:deferFocus
        property string action
        interval:1
        onTriggered:{
            if (!page.visible) return
            if (action==="query") {
                if (page.split || page.choosing) { search.forceActiveFocus(); search.selectAll() }
                return
            }
            favoriteList.positionViewAtIndex(page.selected,ListView.Contain)
            const row=favoriteList.itemAtIndex(page.selected)
            if (row) row.focusAction(action)
            else page.forceActiveFocus()
        }
    }
    function back(): void {
        page.choosing = false
        search.text = ""
        page.forceActiveFocus()
        page.focusSelected()
    }
    function find(): void {
        if (!split && !choosing) openPicker(selected)
        search.forceActiveFocus()
        search.selectAll()
    }
    function cancelInput(): void {
        search.text = ""
        if (!page.split) page.choosing = false
        page.forceActiveFocus()
        page.focusSelected()
    }
    function setPrograms(value: bool): void {
        if (page.programs === value) return
        page.programs = value
        search.text = ""
        pickerList.positionViewAtBeginning()
    }
    function assign(id: string): void {
        const index = page.selected
        const count = page.slotCount()
        if (index < 0 || index >= count) return
        page.prefs.setSlot(index, id)
        search.text = ""
        if (!page.split) {
            page.choosing = false
            page.forceActiveFocus()
            page.focusSelected()
        } else if (search.activeFocus) {
            search.selectAll()
        }
    }
    function resetScroll(): void {
        if (favoriteList) favoriteList.positionViewAtBeginning()
        if (pickerList) pickerList.positionViewAtBeginning()
    }

    Component.onCompleted: clampSelection()
    onVisibleChanged: if (!visible) search.text = ""
    Connections {
        target: page.prefs
        function onCountChanged(): void { page.clampSelection() }
    }

    component Word: DeskLabel { theme: page.skin }
    component Hint: Word {
        size: Math.max(11, page.skin.body - 2)
        color: page.skin.muted
        wrapMode: Text.Wrap
        maximumLineCount: 3
    }
    // Real application artwork when the host resolves it, symbolic fallback otherwise.
    component Icon: Item {
        id: badge
        property var skin: null
        property string iconName: ""
        property string glyph: "apps"
        property color tint: "#86888c"
        property int size: 26
        readonly property bool ready: artwork.status === Image.Ready
        readonly property bool tile: !!skin && skin.mac && !ready
        implicitWidth: size
        implicitHeight: size
        Rectangle {
            anchors.fill: parent
            visible: badge.tile
            radius: width * .23
            gradient: Gradient {
                GradientStop { position: 0; color: Qt.lighter(badge.tint, 1.22) }
                GradientStop { position: 1; color: Qt.darker(badge.tint, 1.04) }
            }
            border.width: 1
            border.color: "#15000000"
        }
        Image {
            id: artwork
            anchors.fill: parent
            visible: badge.ready
            source: badge.iconName && badge.skin && badge.skin.host && badge.skin.host.iconUrl
                ? (badge.skin.host.iconUrl(badge.iconName) || "") : ""
            sourceSize.width: Math.ceil(badge.size * 2)
            sourceSize.height: Math.ceil(badge.size * 2)
            fillMode: Image.PreserveAspectFit
            asynchronous: true
        }
        DeskLabel {
            anchors.centerIn: parent
            visible: !badge.ready
            theme: badge.skin
            glyph: badge.glyph || "settings"
            size: Math.round(badge.size * (badge.tile ? .62 : .84))
            color: badge.tile ? "#ffffff" : (badge.skin && badge.skin.dark ? Qt.lighter(badge.tint, 1.38) : badge.tint)
        }
    }
    // Header: page title plus the favorite being changed when picking on a narrow page.
    Item {
        id: header
        x: page.margin
        y: page.topMargin
        width: page.width - 2 * page.margin
        height: page.skin.mac ? 26 : 30
        SettingsButton {
            id: backButton
            objectName: "favorites-back"
            visible: !page.split && page.choosing
            anchors.left: parent.left
            anchors.verticalCenter: parent.verticalCenter
            skin: page.skin
            glyph: "arrow_back"
            hint: I18n.t("Voltar")
            plain: true
            width: 30
            height: parent.height
            iconSize: 19
            onClicked: page.back()
        }
        DeskLabel {
            id: heading
            anchors.left: backButton.visible ? backButton.right : parent.left
            anchors.leftMargin: backButton.visible ? 6 : 0
            anchors.right: trailing.left
            anchors.rightMargin: 10
            anchors.verticalCenter: parent.verticalCenter
            theme: page.skin
            text: !page.split && page.choosing ? I18n.t("Trocar ação") : I18n.t("Favoritos do lançador")
            size: page.skin.body + 2
            weight: 660
            color: page.skin.ink
        }
        DeskLabel {
            id: trailing
            anchors.right: parent.right
            anchors.verticalCenter: parent.verticalCenter
            width: visible ? parent.width * .45 : 0
            visible: page.split || page.choosing
            theme: page.skin
            text: page.split ? I18n.t("Escolha os aplicativos e as ações") : page.target.name
            color: page.skin.muted
            size: page.skin.body - 1
            weight: page.split ? 500 : 600
            horizontalAlignment: Text.AlignRight
        }
    }

    // Library: the current favorites in menu order.
    Rectangle {
        id: libraryPanel
        objectName: "favorites-library"
        visible: page.split || !page.choosing
        x: page.margin
        y: header.y + header.height + page.gap
        width: page.split ? page.splitLeft : page.width - 2 * page.margin
        height: page.height - y - page.bottomMargin
        radius: page.skin.corner
        color: page.skin.surface
        border.width: 1
        border.color: page.skin.border

        Item {
            id: libraryHead
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.top: parent.top
            anchors.leftMargin: page.panelPad
            anchors.rightMargin: page.panelPad
            anchors.topMargin: page.panelPad - 2
            height: 28
            DeskLabel {
                id: libraryTitle
                anchors.left: parent.left
                anchors.right: countRow.left
                anchors.rightMargin: 8
                anchors.verticalCenter: parent.verticalCenter
                theme: page.skin
                text: I18n.t("Favoritos")
                size: page.skin.body + 1
                weight: 630
                color: page.skin.ink
            }
            Row {
                id: countRow
                anchors.right: parent.right
                anchors.verticalCenter: parent.verticalCenter
                spacing: 4
                Repeater {
                    model: [4, 6, 8]
                    SettingsButton {
                        id: countButton
                        required property int index
                        required property int modelData
                        objectName: "favorite-count-" + modelData
                        skin: page.skin
                        width: 36
                        height: page.skin.mac ? 26 : 28
                        text: String(modelData)
                        textSize: page.skin.mac ? 12 : 13
                        primary: page.prefs.count === modelData
                        hint: modelData + I18n.t(" favoritos")
                        Accessible.checkable: true
                        Accessible.checked: primary
                        onClicked: page.setCount(modelData)
                    }
                }
            }
        }

        Item {
            id: favoriteArea
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.top: libraryHead.bottom
            anchors.bottom: libraryFoot.top
            anchors.leftMargin: page.panelPad - 4
            anchors.rightMargin: page.panelPad - 6
            anchors.topMargin: 8
            anchors.bottomMargin: 4
            ListView {
                id: favoriteList
                objectName: "favorites-list"
                anchors.fill: parent
                clip: true
                spacing: 4
                model: page.prefs.menu
                boundsBehavior: Flickable.StopAtBounds
                Controls.ScrollBar.vertical: Controls.ScrollBar { width: 6 }
                delegate: Item {
                    id: favoriteRow
                    required property int index
                    required property var modelData
                    readonly property bool active: page.selected === index
                    width: favoriteList.width - 8
                    height: page.skin.mac ? 48 : 52
                    function focusAction(which: string): void {
                        if (which === "prev" && prevButton.enabled) prevButton.forceActiveFocus(Qt.TabFocusReason)
                        else if (which === "next" && nextButton.enabled) nextButton.forceActiveFocus(Qt.TabFocusReason)
                        else changeButton.forceActiveFocus(Qt.TabFocusReason)
                    }
                    Controls.AbstractButton {
                        id: favoriteSelect
                        objectName: "favorite-select-" + favoriteRow.index
                        anchors.fill: parent
                        anchors.rightMargin: favoriteActions.width + 2
                        padding: 0
                        hoverEnabled: true
                        focusPolicy: Qt.StrongFocus
                        Accessible.name: page.favoriteName(favoriteRow.index) + ": " + favoriteRow.modelData.name
                        Accessible.selected: favoriteRow.active
                        Controls.ToolTip.text: favoriteRow.modelData.name
                        Controls.ToolTip.visible: (favoriteSelect.visualFocus || favoriteSelect.hovered) && favoriteTitle.truncated
                        Controls.ToolTip.delay: 450
                        onClicked: {
                            if (page.split) page.selected = favoriteRow.index
                            else page.openPicker(favoriteRow.index)
                        }
                        onDoubleClicked: page.openPicker(favoriteRow.index)
                        background: Rectangle {
                            radius: Math.min(12, Math.max(5, page.skin.corner))
                            color: favoriteRow.active ? Qt.alpha(page.skin.accent, .13)
                                : favoriteSelect.hovered ? page.skin.hovered : Qt.alpha(page.skin.ink, .035)
                            border.width: favoriteSelect.visualFocus ? 2 : favoriteRow.active ? 1 : 0
                            border.color: favoriteSelect.visualFocus ? page.skin.link : Qt.alpha(page.skin.accent, .55)
                            Behavior on color { ColorAnimation { duration: page.prefs.millis(105) } }
                        }
                        contentItem: Item {
                            Icon {
                                id: favoriteIcon
                                x: 8
                                anchors.verticalCenter: parent.verticalCenter
                                size: 26
                                skin: page.skin
                                iconName: favoriteRow.modelData.entry?.icon || ""
                                glyph: favoriteRow.modelData.symbol || "apps"
                                tint: page.skin.accent
                            }
                            Column {
                                x: favoriteIcon.x + favoriteIcon.width + 9
                                width: Math.max(10, parent.width - x - 6)
                                anchors.verticalCenter: parent.verticalCenter
                                spacing: 1
                                DeskLabel {
                                    id: favoriteTitle
                                    width: parent.width
                                    theme: page.skin
                                    text: favoriteRow.modelData.name
                                    size: page.skin.body
                                    weight: 600
                                    color: favoriteRow.modelData.missing ? page.skin.muted : page.skin.ink
                                }
                                DeskLabel {
                                    width: parent.width
                                    theme: page.skin
                                    text: page.favoriteName(favoriteRow.index)
                                    size: Math.max(11, page.skin.body - 3)
                                    weight: 520
                                    color: page.skin.muted
                                }
                            }
                        }
                    }
                    Row {
                        id: favoriteActions
                        anchors.right: parent.right
                        anchors.verticalCenter: parent.verticalCenter
                        spacing: 1
                        SettingsButton {
                            id: prevButton
                            objectName: "favorite-prev-" + favoriteRow.index
                            skin: page.skin
                            glyph: "arrow_back"
                            hint: I18n.t("Mover para a esquerda")
                            plain: true
                            iconSize: 17
                            width: 28
                            height: 28
                            enabled: favoriteRow.index > 0
                            onClicked: page.moveFavorite(favoriteRow.index, -1)
                        }
                        SettingsButton {
                            id: nextButton
                            objectName: "favorite-next-" + favoriteRow.index
                            skin: page.skin
                            glyph: "arrow_forward"
                            hint: I18n.t("Mover para a direita")
                            plain: true
                            iconSize: 17
                            width: 28
                            height: 28
                            enabled: favoriteRow.index < page.prefs.count - 1
                            onClicked: page.moveFavorite(favoriteRow.index, 1)
                        }
                        SettingsButton {
                            id: changeButton
                            objectName: "favorite-change-" + favoriteRow.index
                            skin: page.skin
                            glyph: "edit"
                            hint: I18n.t("Trocar ação")
                            plain: true
                            iconSize: 17
                            width: 28
                            height: 28
                            onClicked: page.openPicker(favoriteRow.index)
                        }
                    }
                }
            }
            Hint {
                visible: favoriteList.count === 0
                anchors.centerIn: parent
                width: parent.width - 24
                horizontalAlignment: Text.AlignHCenter
                text: I18n.t("Nenhum favorito ainda.")
                color: page.skin.muted
            }
        }

        DeskLabel {
            id: libraryFoot
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.bottom: parent.bottom
            anchors.leftMargin: page.panelPad
            anchors.rightMargin: page.panelPad
            anchors.bottomMargin: page.panelPad - 4
            height: 18
            theme: page.skin
            text: I18n.message(page.prefs.error) || I18n.t("O menu é salvo automaticamente.")
            color: page.prefs.error ? page.skin.error : page.skin.muted
            size: Math.max(11, page.skin.body - 3)
        }
    }

    // Picker: shell actions and installed applications, with real names and icons.
    Rectangle {
        id: pickerPanel
        objectName: "favorites-picker"
        visible: page.split || page.choosing
        x: page.split ? page.margin + page.splitLeft + page.gap : page.margin
        y: header.y + header.height + page.gap
        width: page.split ? page.width - page.margin - x : page.width - 2 * page.margin
        height: libraryPanel.height
        radius: page.skin.corner
        color: page.skin.surface
        border.width: 1
        border.color: page.skin.border

        Row {
            id: tabsRow
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.top: parent.top
            anchors.leftMargin: page.panelPad
            anchors.rightMargin: page.panelPad
            anchors.topMargin: page.panelPad - 2
            height: page.skin.mac ? 28 : 32
            spacing: 5
            SettingsButton {
                objectName: "favorites-tab-actions"
                skin: page.skin
                width: Math.floor((tabsRow.width - tabsRow.spacing) / 2)
                height: tabsRow.height
                text: I18n.t("Ações da shell")
                primary: !page.programs
                textSize: page.skin.mac ? 12 : 13
                hint: I18n.t("Ações da shell")
                Accessible.checkable: true
                Accessible.checked: !page.programs
                onClicked: page.setPrograms(false)
            }
            SettingsButton {
                objectName: "favorites-tab-apps"
                skin: page.skin
                width: Math.floor((tabsRow.width - tabsRow.spacing) / 2)
                height: tabsRow.height
                glyph: "apps"
                text: I18n.t("Aplicativos")
                primary: page.programs
                textSize: page.skin.mac ? 12 : 13
                iconSize: 16
                hint: I18n.t("Aplicativos")
                Accessible.checkable: true
                Accessible.checked: page.programs
                onClicked: page.setPrograms(true)
            }
        }

        Rectangle {
            id: searchBox
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.top: tabsRow.bottom
            anchors.leftMargin: page.panelPad
            anchors.rightMargin: page.panelPad
            anchors.topMargin: 8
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
                objectName: "favorites-search"
                x: 36
                width: parent.width - x - (clearButton.visible ? 34 : 10)
                height: parent.height
                background: null
                padding: 0
                placeholderText: I18n.t("Pesquisar aplicativos e ações…")
                placeholderTextColor: page.skin.muted
                color: page.skin.ink
                selectionColor: page.skin.accent
                selectedTextColor: page.skin.accentText
                font.family: page.skin.family
                font.pixelSize: page.skin.mac ? 13 : 14
                selectByMouse: true
                maximumLength: 80
                Accessible.name: I18n.t("Pesquisar aplicativos e ações")
                onTextChanged: if (pickerList) pickerList.positionViewAtBeginning()
                onAccepted: if (page.candidates.length) page.assign(page.candidates[0].id)
                Keys.onEscapePressed: page.cancelInput()
            }
            SettingsButton {
                id: clearButton
                objectName: "favorites-search-clear"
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

        Item {
            id: pickerArea
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.top: searchBox.bottom
            anchors.bottom: parent.bottom
            anchors.leftMargin: page.panelPad - 4
            anchors.rightMargin: page.panelPad - 6
            anchors.topMargin: 8
            anchors.bottomMargin: page.panelPad - 4
            ListView {
                id: pickerList
                objectName: "favorites-candidates"
                anchors.fill: parent
                clip: true
                spacing: 4
                model: page.candidates
                boundsBehavior: Flickable.StopAtBounds
                Controls.ScrollBar.vertical: Controls.ScrollBar { width: 6 }
                delegate: Controls.AbstractButton {
                    id: option
                    required property int index
                    required property var modelData
                    readonly property int slot: page.slotOf(modelData.id)
                    readonly property bool current: option.slot === page.selected
                    readonly property bool placed: option.slot >= 0 && option.slot < page.prefs.count
                    objectName: "favorite-candidate-" + modelData.id
                    width: pickerList.width - 8
                    height: page.skin.mac ? 44 : 48
                    padding: 0
                    hoverEnabled: true
                    focusPolicy: Qt.StrongFocus
                    Accessible.name: modelData.name + (option.placed ? ", " + page.favoriteName(option.slot) : "")
                    Accessible.selected: option.current
                    Controls.ToolTip.text: modelData.name
                    Controls.ToolTip.visible: (option.visualFocus || option.hovered) && optionName.truncated
                    Controls.ToolTip.delay: 450
                    onVisualFocusChanged: if (visualFocus) pickerList.positionViewAtIndex(option.index, ListView.Contain)
                    onClicked: page.assign(option.modelData.id)
                    Keys.onReturnPressed: event => { if (!event.isAutoRepeat) click() }
                    Keys.onEnterPressed: event => { if (!event.isAutoRepeat) click() }
                    background: Rectangle {
                        radius: Math.min(12, Math.max(5, page.skin.corner))
                        color: option.current ? Qt.alpha(page.skin.accent, .13)
                            : option.hovered ? page.skin.hovered : Qt.alpha(page.skin.ink, .035)
                        border.width: option.visualFocus ? 2 : option.current ? 1 : 0
                        border.color: option.visualFocus ? page.skin.link : Qt.alpha(page.skin.accent, .55)
                        Behavior on color { ColorAnimation { duration: page.prefs.millis(105) } }
                    }
                    contentItem: Item {
                        Icon {
                            id: optionIcon
                            x: 8
                            anchors.verticalCenter: parent.verticalCenter
                            size: 26
                            skin: page.skin
                            iconName: option.modelData.entry?.icon || ""
                            glyph: option.modelData.symbol || "apps"
                            tint: page.skin.accent
                        }
                        DeskLabel {
                            id: optionName
                            x: optionIcon.x + optionIcon.width + 9
                            width: Math.max(10, parent.width - x - optionState.width - 8)
                            height: parent.height
                            theme: page.skin
                            text: option.modelData.name
                            size: page.skin.body
                            weight: 590
                            color: option.modelData.missing ? page.skin.muted : page.skin.ink
                        }
                        Row {
                            id: optionState
                            anchors.right: parent.right
                            anchors.rightMargin: 10
                            anchors.verticalCenter: parent.verticalCenter
                            spacing: 6
                            DeskLabel {
                                visible: option.placed && !option.current
                                height: 20
                                theme: page.skin
                                text: page.favoriteName(option.slot)
                                size: Math.max(11, page.skin.body - 3)
                                weight: 550
                                color: page.skin.muted
                            }
                            DeskLabel {
                                height: 20
                                theme: page.skin
                                glyph: option.current ? "check_circle" : option.placed ? "check" : "add"
                                size: 18
                                color: option.current ? page.skin.link : page.skin.muted
                            }
                        }
                    }
                }
            }
            Hint {
                visible: pickerList.count === 0
                anchors.centerIn: parent
                width: parent.width - 24
                horizontalAlignment: Text.AlignHCenter
                text: page.programs && !page.prefs.apps.length
                    ? I18n.t("Nenhum aplicativo disponível.") : I18n.t("Nenhuma opção encontrada.")
                color: page.skin.muted
            }
        }
    }
}
