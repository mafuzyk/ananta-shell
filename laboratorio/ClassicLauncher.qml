pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Controls as Controls
import QtQuick.Effects
import Quickshell
import "Looks.js" as Looks

// Menus clássicos de aplicativos em duas variantes:
// "kickoff" imita o Kickoff do Plasma 6 (inferior esquerdo) e
// "start" imita o menu Iniciar do Windows 11 (centralizado embaixo).
// O teclado chega pelo press() do pai, como no AppBrowser.
Item {
    id: launcher
    required property var tools
    readonly property var prefs: tools.prefs
    readonly property var theme: tools.theme
    readonly property var host: tools.host

    readonly property bool kickoff: prefs.launcherMode !== "start"
    readonly property bool start: !kickoff
    readonly property bool motion: prefs.motion !== false
    Accessible.role: Accessible.Dialog
    Accessible.name: kickoff ? I18n.t("Menu de aplicativos") : I18n.t("Menu Iniciar")

    // Contrato público compartilhado com o AppBrowser.
    property string query: ""
    property int selected: -1
    property int category: 0            // 0 = favoritos, 1 = aplicativos
    property bool showAll: false        // variante Windows: todos os aplicativos
    property real wheelAccum: 0

    readonly property var favorites: (prefs.menu || []).filter(item => item && item.id !== "blank")
    readonly property var apps: prefs.apps || []
    readonly property bool searching: folded(query).trim().length > 0

    readonly property var matches:!visible?[]:searching?tools.finder.search(query):apps
    // Freedesktop desktop entries supply these groups on any compositor.
    readonly property var categories: {
        const top=[{label:I18n.t("Favoritos"),symbol:"star",list:favorites},
                   {label:I18n.t("Todos os apps"),symbol:"apps",list:apps}]
        if (!visible || !kickoff) return top
        for (const [name,icon,section] of [
            [I18n.t("Desenvolvimento"),"code","Development"], [I18n.t("Escritório"),"description","Office"],
            [I18n.t("Gráficos"),"photo_library","Graphics"], ["Internet","public","Network"],
            [I18n.t("Jogos"),"sports_esports","Game"], [I18n.t("Multimídia"),"music_note","AudioVideo"],
            [I18n.t("Sistema"),"desktop_windows","System"],[I18n.t("Utilitários"),"build","Utility"],
            [I18n.t("Configurações"),"settings","Settings"]]) {
            const list=apps.filter(a=>a.entry?.categories?.includes(section))
            if (list.length) top.push({label:name,symbol:icon,list})
        }
        return top
    }
    readonly property var items: kickoff
        ? (searching ? matches : (categories[category]?.list || apps))
        : (searching || showAll ? matches : favorites)

    readonly property var openWindows: {
        const list = tools.recent || []
        return list.filter(w => w && w.title).slice(0, 4)
    }
    readonly property var usefulActions: [
        { id: "dashboard", name: "Dashboard", detail: I18n.t("Visão geral da shell"), symbol: "space_dashboard" },
        { id: "customize", name: I18n.t("Personalizar"), detail: I18n.t("Aparência do menu"), symbol: "palette" },
        { id: "settings", name: I18n.t("Ajustes"), detail: I18n.t("Preferências do sistema"), symbol: "settings" }
    ]
    readonly property var suggestions: {
        if (openWindows.length) {
            return openWindows.map(w => {
                const entry = windowEntry(w)
                return {
                    kind: "window", window: w, name: w.title || I18n.t("Janela"),
                    detail: entry?.name || w.appId || I18n.t("Janela aberta"),
                    symbol: "web_asset", entry: entry
                }
            })
        }
        return usefulActions.map(a => ({
            kind: "action", id: a.id, name: a.name, detail: a.detail, symbol: a.symbol
        }))
    }
    readonly property string suggestionTitle: openWindows.length ? I18n.t("Abertos agora") : I18n.t("Recomendações")

    // Escala e área segura, considerando barras em qualquer borda.
    readonly property real k: Math.max(.78, Math.min(1.6,
        Math.min(width / 1700, height / 1080) * (Number(prefs.size) || 100) / 100))
    readonly property real margin: Math.max(8, Math.round(8 * k))
    readonly property bool barLeft: prefs.barEdge === "left"
    readonly property bool barRight: prefs.barEdge === "right"
    readonly property bool barTop: prefs.barEdge === "top"
    readonly property bool barBottom: prefs.barEdge === "bottom"
    function spaceAt(edge:string):real {
        return prefs.spaceAt(edge,tools.output)
    }
    readonly property real safeLeft: spaceAt("left")
    readonly property real safeRight: spaceAt("right")
    readonly property real safeTop: spaceAt("top")
    readonly property real safeBottom: spaceAt("bottom")
    readonly property real freeW: Math.max(1, width - safeLeft - safeRight)
    readonly property real freeH: Math.max(1, height - safeTop - safeBottom)
    readonly property real maxPanelH: Math.max(180, freeH - margin * 2)

    readonly property real body: Math.max(12, Math.round(12 + 3 * k))
    readonly property real small: Math.max(10, body - 2)
    readonly property real titleSize: Math.max(15, body + 4)
    readonly property real glyphSize: Math.max(16, Math.round(18 * k))
    readonly property string uiFamily: kickoff ? theme.family : "Noto Sans"

    readonly property bool dark: prefs.darkFor(kickoff ? "breeze" : "fluent")
    readonly property color accentHi: prefs.dynamicColors ? theme.dynamicAccent(!dark)
        : dark ? (kickoff?"#74ccfa":"#60cdff") : (kickoff?"#166da6":"#0969c0")
    readonly property color iceTop: Qt.tint(dark ? (kickoff?"#2b3034":"#25272b") : (kickoff?"#f2f3f5":"#f3f8ff"),
        Qt.alpha(theme.accent,prefs.dynamicColors?.08:0))
    readonly property color iceBottom: Qt.tint(dark ? (kickoff?"#222629":"#1d2025") : (kickoff?"#e8eaed":"#e2edfa"),
        Qt.alpha(theme.accent,prefs.dynamicColors?.12:0))
    // The lock/preview pill tints the panel with the accent; that composite is
    // the real background its label and glyph sit on.
    readonly property color pillBg: Qt.tint(iceBottom, Qt.alpha(accentHi, .13))
    readonly property color accentInk: Looks.fitAccent(accentHi, pillBg, 5.0)
    readonly property color accentForeground: Looks.fitAccent(Looks.foregroundFor(accentHi), accentHi, 5.0)
    readonly property color ink: dark ? "#f4f5f7" : kickoff?"#26292d":"#151920"
    readonly property color subInk: dark ? "#cdd3da" : kickoff?"#4d575e":"#525a61"
    readonly property color faintInk: dark ? "#bdc6cf" : "#576577"
    readonly property color fieldColor: dark ? "#32363b" : "#fdfeff"
    readonly property color tileHover: Qt.alpha(ink,dark?.12:.07)
    readonly property color hairline: Qt.alpha(ink,dark?.19:.12)

    readonly property real panelW: Math.max(260, Math.min(
        kickoff ? 594 * k : 680 * k, freeW - margin * 2))
    readonly property real panelRadius: kickoff
        ? Math.max(10, Math.round(8 * k)) : Math.max(7, Math.round(8 * k))

    // Medidas do Kickoff.
    readonly property real pad: Math.max(14, Math.round(13 * k))
    readonly property real gap: Math.max(6, Math.round(9 * k))
    readonly property real headAvatar: Math.max(32, Math.round(36 * k))
    readonly property real fieldH: Math.max(32, Math.round(34 * k))
    readonly property real headH: Math.max(headAvatar,fieldH)+4
    readonly property real footH: Math.max(32, Math.round(38 * k))
    readonly property real innerW: panelW - pad * 2
    readonly property real railW: Math.max(92, Math.min(Math.round(176 * k),
        Math.round(panelW * .29)))
    readonly property real contentTop: pad + headH + gap
    readonly property real footerY: panelH - pad - footH
    readonly property real contentH: Math.max(80, footerY - gap - contentTop)
    readonly property real kickoffGridX: searching ? pad : pad + railW + gap
    readonly property real kickoffGridW: searching ? innerW : Math.max(80, innerW - railW - gap)
    readonly property int kickoffCols: Math.max(3, Math.min(6,
        Math.floor((kickoffGridW + gridGap) / (72 + gridGap))))
    readonly property real gridGap: Math.max(4, Math.round(7 * k))
    readonly property real kickoffCellW: (kickoffGridW - gridGap * (kickoffCols - 1)) / kickoffCols
    readonly property real kickoffCellH: Math.max(52, Math.min(
        Math.round(kickoffCellW + 22 * k), Math.round(112 * k)))
    readonly property real kickoffIcon: Math.max(22, Math.min(Math.round(54 * k),
        Math.round(kickoffCellW * .48)))
    readonly property real gridTitleH: Math.max(16, Math.round(20 * k))
    readonly property real kickoffGridY: contentTop + gridTitleH + Math.round(4 * k)
    readonly property real kickoffGridH: Math.max(40, contentH - gridTitleH - Math.round(4 * k))

    // Medidas do menu Iniciar.
    readonly property real startPad: Math.max(14, Math.round(30 * k))
    readonly property real startFieldH: Math.max(31, Math.round(34 * k))
    readonly property real startSectionH: Math.max(20, Math.round(26 * k))
    readonly property real startFootH: Math.max(34, Math.round(42 * k))
    readonly property real startGap: Math.max(6, Math.round(9 * k))
    readonly property real startCellGap: Math.max(4, Math.round(6 * k))
    readonly property real startInnerW: panelW - startPad * 2
    readonly property real startCellW: (startInnerW - startCellGap * 5) / 6
    readonly property real startCellH: Math.max(72, Math.round(91 * k))
    readonly property real startIcon: Math.max(22, Math.min(Math.round(36 * k),
        Math.round(startCellW * .52)))
    readonly property int startCols: 6
    readonly property int pinRows: Math.ceil(favorites.length / startCols)
    readonly property int sugCount: Math.min(4, suggestions.length)
    readonly property int sugRows: Math.ceil(sugCount / 2)
    readonly property real sugRowH: Math.max(34, Math.round(51 * k))
    readonly property real sugH: sugRows > 0 ? sugRows * sugRowH + (sugRows - 1) * startCellGap : 0
    readonly property bool showSuggestions: !searching && !showAll && sugCount > 0

    readonly property real startSearchY: startPad
    readonly property real startHeaderY: startPad + startFieldH + startGap * 2
    readonly property real startGridY: startHeaderY + startSectionH + startGap
    readonly property real startFooterY: panelH - startPad - startFootH
    readonly property real startRecBottom: startFooterY - startGap
    readonly property real startRecHeaderY: startRecBottom - sugH - startSectionH - startGap
    readonly property real startGridH: showSuggestions
        ? Math.max(40, startRecHeaderY - startGap - startGridY)
        : Math.max(40, startFooterY - startGap - startGridY)
    readonly property real startTargetH: startPad * 2 + startFieldH + startSectionH
        + startSectionH + startFootH + startGap * 5
        + Math.max(1, pinRows) * startCellH + Math.max(0, pinRows - 1) * startCellGap
        + (sugH > 0 ? sugH + startGap : 0)

    readonly property real panelH: kickoff
        ? Math.min(maxPanelH, Math.max(420, Math.round(518 * k)))
        : Math.min(maxPanelH, Math.max(Math.min(550*k, maxPanelH), startTargetH))

    function mixColor(a: color, b: color, t: real): color {
        const u = Math.max(0, Math.min(1, t))
        return Qt.rgba(a.r + (b.r - a.r) * u, a.g + (b.g - a.g) * u,
            a.b + (b.b - a.b) * u, a.a + (b.a - a.a) * u)
    }
    function folded(value: string): string {
        const text = value === null || value === undefined ? "" : String(value)
        return text.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase()
    }
    function windowEntry(win: var): var {
        if (!win?.appId) return null
        const match = apps.find(a => a?.entry
            && (a.entry.id === win.appId || a.id === "app:" + win.appId))
        return match?.entry || null
    }

    function reset(): void {
        query = ""
        category = favorites.length ? 0 : 1
        showAll = favorites.length === 0
        selected = items.length ? 0 : -1
        wheelAccum = 0
        if (resultsGrid) resultsGrid.resetScroll()
    }
    function openApps(): void {
        query = ""
        wheelAccum = 0
        if (kickoff) category = 1
        else showAll = true
        selected = items.length ? 0 : -1
        if (resultsGrid) resultsGrid.resetScroll()
    }
    function clearQuery(): void {
        query = ""
        if (kickoff) category = favorites.length ? 0 : 1
        else showAll = favorites.length === 0
        selected = items.length ? 0 : -1
        wheelAccum = 0
        if (resultsGrid) resultsGrid.resetScroll()
    }
    function selectCategory(index: int): void {
        query = ""
        category = Math.max(0, Math.min(categories.length-1, index))
        showAll = false
        selected = items.length ? 0 : -1
        wheelAccum = 0
        if (resultsGrid) resultsGrid.resetScroll()
    }
    function toggleView(): void {
        if (searching) { clearQuery(); return }
        if (kickoff) { selectCategory((category+1)%categories.length); return }
        showAll = !showAll
        selected = items.length ? 0 : -1
        wheelAccum = 0
        if (resultsGrid) resultsGrid.resetScroll()
    }
    function choose(index: int): void {
        const item = items[index]
        if (!item) return
        selected = index
        if (item.id === "apps") { openApps(); return }
        tools.finder.activate(item, true)
    }
    function chooseSelected(): void {
        if (!items.length) return
        choose(selected >= 0 ? selected : 0)
    }
    function runSuggestion(item: var): void {
        if (!item) return
        if (item.kind === "window" && item.window) {
            if (typeof item.window.activate === "function") item.window.activate()
            tools.dismiss()
            return
        }
        if (item.id) tools.action(item.id, true)
    }
    function step(delta: int): void {
        const count = items.length
        if (!count) return
        if (selected < 0) { selected = delta < 0 ? count - 1 : 0; return }
        selected = Math.max(0, Math.min(count - 1, selected + delta))
    }
    function moveGrid(dx: int, dy: int): void {
        const count = items.length
        if (!count) return
        if (selected < 0) { selected = 0; return }
        const cols = kickoff ? kickoffCols : startCols
        if (dx < 0) {
            if (selected % cols > 0) selected -= 1
        } else if (dx > 0) {
            if (selected % cols < cols - 1 && selected + 1 < count) selected += 1
        } else if (dy < 0) {
            if (selected >= cols) selected -= cols
        } else if (dy > 0) {
            if (selected + cols < count) selected += cols
        }
    }
    function page(delta: int): void {
        if (!items.length) return
        const cols = kickoff ? kickoffCols : startCols
        const cell = kickoff ? kickoffCellH : startCellH
        const view = kickoff ? kickoffGridH : startGridH
        const size = Math.max(1, cols * Math.max(1, Math.floor(view / cell)))
        if (selected < 0) {
            selected = delta < 0 ? items.length - 1 : 0
            return
        }
        selected = Math.max(0, Math.min(items.length - 1, selected + delta * size))
    }
    function dismissOrReset(): void {
        if (query) { clearQuery(); return }
        tools.dismiss()
    }
    function backspace(): void {
        if (query.length > 1) {
            query = query.slice(0, -1)
            selected = items.length ? 0 : -1
            return
        }
        if (query.length === 1) { clearQuery(); return }
        tools.dismiss()
    }
    function press(e: var): void {
        if (e.modifiers & (Qt.ControlModifier | Qt.MetaModifier)) {
            if (e.key === Qt.Key_Comma && !e.isAutoRepeat) tools.action("customize", true)
            return
        }
        if (e.key === Qt.Key_Escape) { dismissOrReset(); return }
        if (e.key === Qt.Key_Backspace) { backspace(); return }
        if (e.key === Qt.Key_Tab || e.key === Qt.Key_Backtab) {
            if (kickoff && !searching && (e.key === Qt.Key_Backtab || e.modifiers & Qt.ShiftModifier))
                selectCategory((category+categories.length-1)%categories.length)
            else toggleView()
            return
        }
        if (e.key === Qt.Key_PageUp || e.key === Qt.Key_PageDown) {
            page(e.key === Qt.Key_PageDown ? 1 : -1)
            return
        }
        if (e.key === Qt.Key_Home || e.key === Qt.Key_End) {
            if (!items.length) return
            selected = e.key === Qt.Key_Home ? 0 : items.length - 1
            return
        }
        if ([Qt.Key_Up, Qt.Key_Down, Qt.Key_Left, Qt.Key_Right].includes(e.key)) {
            moveGrid(e.key === Qt.Key_Left ? -1 : e.key === Qt.Key_Right ? 1 : 0,
                e.key === Qt.Key_Up ? -1 : e.key === Qt.Key_Down ? 1 : 0)
            return
        }
        if ([Qt.Key_Return, Qt.Key_Enter].includes(e.key)) {
            if (!e.isAutoRepeat) chooseSelected()
            return
        }
        if (e.key === Qt.Key_Space && !query) {
            if (!e.isAutoRepeat) chooseSelected()
            return
        }
        if (e.text && !/[\x00-\x1f\x7f]/.test(e.text)
                && !(e.modifiers & (Qt.ControlModifier | Qt.AltModifier | Qt.MetaModifier))) {
            if (query.length >= 64) return
            query += e.text
            if (kickoff) category = 1
            else showAll = true
            selected = items.length ? 0 : -1
        }
    }
    function wheelStep(direction: int): void {
        moveGrid(0, direction)
    }

    onVisibleChanged: {
        if (visible) reset()
        else wheelAccum = 0
    }
    onItemsChanged: {
        if (selected >= items.length) selected = items.length ? items.length - 1 : -1
        else if (selected < 0 && items.length && visible) selected = 0
    }

    component Copy: Text {
        property int size: launcher.body
        property int weight: 500
        font.family: launcher.uiFamily
        font.pixelSize: size
        font.weight: weight
        font.variableAxes: ({ "wght": weight })
        color: launcher.ink
        verticalAlignment: Text.AlignVCenter
        textFormat: Text.PlainText
        elide: Text.ElideRight
        maximumLineCount: 1
        Accessible.ignored: true
    }
    component Glyph: Text {
        property int size: launcher.glyphSize
        font.family: launcher.theme.symbolFamily
        font.features: ({ "liga": 1 })
        font.pixelSize: size
        color: launcher.accentInk
        verticalAlignment: Text.AlignVCenter
        horizontalAlignment: Text.AlignHCenter
        textFormat: Text.PlainText
        Accessible.ignored: true
    }
    component AppFace: Item {
        id: face
        required property var item
        readonly property var entry: item?.entry || null
        Accessible.ignored: true
        SystemIcon {
            anchors.fill: parent
            host:launcher.host;theme:launcher.theme
            name:face.item?.id||"";entry:face.entry
            fallback:face.item?.symbol||"apps"
            skin:launcher.kickoff?"breeze":"fluent"
        }
    }
    component Avatar: Item {
        id: avatar
        property real side: 30
        implicitWidth: side
        implicitHeight: side
        Image {
            id: photo
            anchors.fill: parent
            source: launcher.host?.avatar || ""
            sourceSize: Qt.size(Math.round(avatar.side * 2), Math.round(avatar.side * 2))
            fillMode: Image.PreserveAspectCrop
            asynchronous: true
            visible: false
        }
        Rectangle {
            id: avatarMask
            anchors.fill: parent
            radius: width / 2
            layer.enabled: true
            visible: false
        }
        MultiEffect {
            anchors.fill: parent
            source: photo
            maskEnabled: true
            maskSource: avatarMask
            visible: photo.status === Image.Ready
        }
        Rectangle {
            anchors.fill: parent
            radius: width / 2
            color: Qt.alpha(launcher.accentHi, .16)
            visible: photo.status !== Image.Ready
            Glyph {
                anchors.centerIn: parent
                text: "person"
                size: Math.round(avatar.side * .58)
            }
        }
    }
    component SearchBar: Rectangle {
        id: field
        property bool startStyle: false
        height: startStyle ? launcher.startFieldH : launcher.fieldH
        radius: startStyle ? Math.max(5, Math.round(7 * launcher.k))
                           : Math.max(8, Math.round(11 * launcher.k))
        color: launcher.fieldColor
        border.width: 1
        border.color: launcher.query.length ? launcher.accentHi : launcher.hairline
        Behavior on border.color { MotionColor { prefs:launcher.prefs; token:"elementMove"; base:120; curveName:"expressiveFastEffects" } }
        Accessible.role: Accessible.EditableText
        Accessible.name: startStyle ? I18n.t("Pesquisar aplicativos") : I18n.t("Pesquisar no menu")

        Glyph {
            id: searchGlyph
            x: Math.round((field.startStyle ? 13 : 15) * launcher.k)
            anchors.verticalCenter: parent.verticalCenter
            text: "search"
            size: Math.round(20 * launcher.k)
            color: launcher.query.length ? launcher.accentInk : launcher.faintInk
        }
        Text {
            id: prompt
            x: searchGlyph.x + searchGlyph.width + Math.round(9 * launcher.k)
            width: Math.max(20, parent.width - x - (launcher.query.length
                ? Math.round(48 * launcher.k) : Math.round(12 * launcher.k)))
            height: parent.height
            text: launcher.query.length ? launcher.query
                : field.startStyle ? I18n.t("Pesquisar aplicativos")
                : I18n.t("Pesquisar aplicativos…")
            color: launcher.query.length ? launcher.ink : launcher.faintInk
            font.family: launcher.uiFamily
            font.pixelSize: launcher.body + (field.startStyle ? 1 : 0)
            font.weight: 480
            font.variableAxes: ({ "wght": 480 })
            verticalAlignment: Text.AlignVCenter
            elide: Text.ElideRight
            textFormat: Text.PlainText
            maximumLineCount: 1
            Accessible.ignored: true
        }
        TextMetrics {
            id: metric
            font: prompt.font
            text: launcher.query
        }
        Rectangle {
            id: caret
            property bool lit: true
            x: prompt.x + Math.max(0, Math.min(metric.advanceWidth + 1,
                prompt.width - width))
            anchors.verticalCenter: parent.verticalCenter
            width: Math.max(2, Math.round(2 * launcher.k))
            height: Math.round(prompt.font.pixelSize * 1.15)
            radius: width / 2
            color: launcher.accentHi
            visible: launcher.query.length > 0 && launcher.visible
            opacity: launcher.motion ? (lit ? 1 : 0) : 1
            Timer {
                interval: 560
                repeat: true
                running: launcher.motion && launcher.visible && launcher.query.length > 0
                onTriggered: caret.lit = !caret.lit
            }
        }
        Controls.AbstractButton {
            id: clear
            visible: launcher.query.length > 0
            width: Math.round(27 * launcher.k)
            height: width
            x: parent.width - width - Math.round(8 * launcher.k)
            anchors.verticalCenter: parent.verticalCenter
            padding: 0
            hoverEnabled: true
            Accessible.name: I18n.t("Limpar busca")
            onClicked: launcher.clearQuery()
            HoverHandler { cursorShape: Qt.PointingHandCursor }
            background: Rectangle {
                radius: width / 2
                color: clear.hovered ? Qt.alpha(launcher.ink, .10) : "transparent"
                border.width: clear.activeFocus || clear.visualFocus ? 1 : 0
                border.color: launcher.accentInk
            }
            contentItem: Item {
                Glyph {
                    anchors.centerIn: parent
                    text: "close"
                    size: Math.round(16 * launcher.k)
                    color: launcher.subInk
                }
            }
        }
        Rectangle {
            visible: field.startStyle
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.bottom: parent.bottom
            anchors.leftMargin: Math.round(10 * launcher.k)
            anchors.rightMargin: Math.round(10 * launcher.k)
            height: Math.max(1, Math.round(2 * launcher.k))
            radius: height / 2
            color: Qt.alpha(launcher.accentHi, .9)
        }
    }
    component AppTile: Controls.AbstractButton {
        id: tile
        required property var modelData
        required property int index
        property real tileW: 72
        property real tileH: 84
        property real iconSide: 30
        property bool startStyle: false
        readonly property bool active: launcher.selected === index
        width: tileW
        height: tileH
        padding: 0
        hoverEnabled: true
        activeFocusOnTab: false
        Accessible.name: modelData?.name || ""
        onClicked: launcher.choose(index)
        HoverHandler { cursorShape: Qt.PointingHandCursor }
        Controls.ToolTip.visible: (hovered || activeFocus) && tileCopy.truncated
        Controls.ToolTip.delay: 500
        Controls.ToolTip.text: modelData?.name || ""
        background: Rectangle {
            anchors.fill: parent
            anchors.margins: Math.round(1 * launcher.k)
            radius: tile.startStyle ? Math.max(4, Math.round(7 * launcher.k))
                                    : Math.max(7, Math.round(11 * launcher.k))
            color: tile.active ? Qt.alpha(launcher.accentHi, .18)
                : tile.hovered ? launcher.tileHover : "transparent"
            border.width: tile.active ? 1 : (tile.activeFocus || tile.visualFocus) ? 2 : 0
            border.color: tile.active ? Qt.alpha(launcher.accentHi, .72)
                : (tile.activeFocus || tile.visualFocus) ? launcher.accentInk : "transparent"
            Behavior on color { MotionColor { prefs:launcher.prefs; token:"elementMove"; base:100; curveName:"expressiveFastEffects" } }
        }
        contentItem: Item {
            readonly property real labelH: Math.max(15, Math.round(18 * launcher.k))
            AppFace {
                anchors.horizontalCenter: parent.horizontalCenter
                width: tile.iconSide
                height: tile.iconSide
                y: Math.max(Math.round(4 * launcher.k),
                    (parent.height - parent.labelH - tile.iconSide) / 2)
                item: tile.modelData
            }
            Copy {
                id: tileCopy
                x: Math.round(2 * launcher.k)
                width: parent.width - Math.round(4 * launcher.k)
                height: parent.labelH
                y: parent.height - height - Math.round(4 * launcher.k)
                text: tile.modelData?.name || ""
                size: launcher.small
                weight: tile.active ? 620 : 520
                color: launcher.ink
                horizontalAlignment: Text.AlignHCenter
                fontSizeMode: Text.HorizontalFit
                minimumPixelSize: Math.max(7, Math.round(launcher.small * .8))
            }
        }
    }
    component CategoryButton: Controls.AbstractButton {
        id: categoryButton
        focusPolicy: Qt.NoFocus
        required property var modelData
        required property int index
        readonly property bool active: launcher.category === index && !launcher.searching
        width: launcher.railW
        height: Math.max(28, Math.min(Math.round(36 * launcher.k), Math.max(28, Math.floor(launcher.contentH / Math.max(1, launcher.categories.length)) - 2)))
        padding: 0
        hoverEnabled: true
        Accessible.name: modelData?.label || ""
        onClicked: launcher.selectCategory(index)
        HoverHandler { cursorShape: Qt.PointingHandCursor }
        Controls.ToolTip.visible: (hovered || activeFocus) && categoryCopy.truncated
        Controls.ToolTip.delay: 500
        Controls.ToolTip.text: modelData?.label || ""
        background: Rectangle {
            radius: Math.max(7, Math.round(10 * launcher.k))
            color: categoryButton.active ? launcher.accentHi
                : categoryButton.hovered ? Qt.alpha(launcher.accentHi, .12) : "transparent"
            border.width: categoryButton.activeFocus || categoryButton.visualFocus ? 2 : 0
            border.color: categoryButton.active ? launcher.accentForeground : launcher.accentInk
            Behavior on color { MotionColor { prefs:launcher.prefs; token:"elementMove"; base:110; curveName:"expressiveFastEffects" } }
        }
        contentItem: Item {
            Row {
                anchors.left: parent.left
                anchors.leftMargin: Math.round(11 * launcher.k)
                anchors.verticalCenter: parent.verticalCenter
                spacing: Math.round(8 * launcher.k)
                Glyph {
                    text: categoryButton.modelData?.symbol || "apps"
                    size: Math.round(17 * launcher.k)
                    color: categoryButton.active ? launcher.accentForeground : launcher.accentInk
                }
                Copy {
                    id: categoryCopy
                    width: Math.max(0, categoryButton.width - Math.round(46 * launcher.k))
                    text: categoryButton.modelData?.label || ""
                    size: launcher.small + 1
                    weight: categoryButton.active ? 620 : 540
                    color: categoryButton.active ? launcher.accentForeground : launcher.ink
                }
            }
        }
    }
    component FooterIcon: Controls.AbstractButton {
        id: footerIcon
        property string symbol: "settings"
        property string actionId: "settings"
        property string title: ""
        property bool strong: false
        width: Math.max(27, Math.round(31 * launcher.k))
        height: width
        padding: 0
        hoverEnabled: true
        Accessible.name: title
        onClicked: launcher.tools.action(actionId, true)
        HoverHandler { cursorShape: Qt.PointingHandCursor }
        Controls.ToolTip.visible: (hovered || activeFocus || visualFocus) && !pressed
        Controls.ToolTip.delay: 500
        Controls.ToolTip.text: title
        background: Rectangle {
            radius: Math.max(6, Math.round(9 * launcher.k))
            color: footerIcon.strong ? launcher.accentHi
                : footerIcon.hovered ? Qt.alpha(launcher.ink, .09) : "transparent"
            border.width: footerIcon.activeFocus || footerIcon.visualFocus ? 2 : 0
            border.color: footerIcon.strong ? launcher.accentForeground : launcher.accentInk
        }
        contentItem: Item {
            Glyph {
                anchors.centerIn: parent
                text: footerIcon.symbol
                size: Math.round(17 * launcher.k)
                color: footerIcon.strong ? launcher.accentForeground : launcher.accentInk
            }
        }
    }
    component LockPill: Controls.AbstractButton {
        id: lockPill
        readonly property real maxWidth: Math.max(60, launcher.innerW - Math.round(112 * launcher.k))
        readonly property real horizontalPad: Math.round(22 * launcher.k)
        readonly property real rowGap: Math.round(6 * launcher.k)
        width: Math.min(lockGlyph.implicitWidth + rowGap + lockCopy.width + horizontalPad, maxWidth)
        height: Math.max(28, Math.round(32 * launcher.k))
        padding: 0
        hoverEnabled: true
        Accessible.name: launcher.tools.services.lockLabel
        onClicked: launcher.tools.action(launcher.tools.services.lockAction, true)
        HoverHandler { cursorShape: Qt.PointingHandCursor }
        background: Rectangle {
            radius: height / 2
            color: lockPill.hovered ? launcher.accentHi : Qt.alpha(launcher.accentHi, .13)
            border.width: lockPill.hovered ? 0 : lockPill.activeFocus || lockPill.visualFocus ? 2 : 1
            border.color: lockPill.activeFocus || lockPill.visualFocus ? launcher.accentInk : Qt.alpha(launcher.accentHi, .24)
            Behavior on color { MotionColor { prefs:launcher.prefs; token:"elementMove"; base:110; curveName:"expressiveFastEffects" } }
        }
        contentItem: Item {
            clip: true
            Row {
                id: pillRow
                anchors.centerIn: parent
                spacing: lockPill.rowGap
                Glyph {
                    id: lockGlyph
                    text: launcher.tools.services.lockGlyph
                    size: Math.round(15 * launcher.k)
                    color: lockPill.hovered ? launcher.accentForeground : launcher.accentInk
                }
                Copy {
                    id: lockCopy
                    width: Math.min(implicitWidth, Math.max(0, lockPill.maxWidth - lockPill.horizontalPad - lockGlyph.implicitWidth - lockPill.rowGap))
                    text: launcher.tools.services.hasLock ? I18n.t("Bloquear") : I18n.t("Prévia")
                    size: launcher.small
                    weight: 600
                    color: lockPill.hovered ? launcher.accentForeground : launcher.accentInk
                }
            }
        }
    }
    component ProfileButton: Controls.AbstractButton {
        id: profile
        readonly property real maxWidth: Math.max(60, launcher.startInnerW - Math.round(48 * launcher.k))
        readonly property real horizontalPad: Math.round(12 * launcher.k)
        readonly property real rowGap: Math.round(8 * launcher.k)
        width: Math.min(profileAvatar.side + rowGap + profileName.width + horizontalPad, maxWidth)
        height: Math.max(30, Math.round(34 * launcher.k))
        padding: 0
        hoverEnabled: true
        Accessible.name: I18n.t("Abrir ajustes da conta")
        onClicked: launcher.tools.action("settings", true)
        HoverHandler { cursorShape: Qt.PointingHandCursor }
        Controls.ToolTip.visible: (hovered || activeFocus || visualFocus) && !pressed
        Controls.ToolTip.delay: 500
        Controls.ToolTip.text: profileName.truncated ? profileName.text : I18n.t("Ajustes")
        background: Rectangle {
            radius: Math.max(6, Math.round(8 * launcher.k))
            color: profile.hovered ? Qt.alpha(launcher.ink, .07) : "transparent"
            border.width: profile.activeFocus || profile.visualFocus ? 2 : 0
            border.color: launcher.accentInk
        }
        contentItem: Item {
            clip: true
            Row {
                id: profileRow
                anchors.centerIn: parent
                spacing: profile.rowGap
                Avatar {
                    id: profileAvatar
                    side: Math.round(24 * launcher.k)
                }
                Copy {
                    id: profileName
                    height: profileAvatar.height
                    width: Math.min(implicitWidth, Math.max(0, profile.maxWidth - profile.horizontalPad - profileAvatar.side - profile.rowGap))
                    text: launcher.host?.user || ""
                    size: launcher.small + 1
                    weight: 560
                }
            }
        }
    }
    component ViewPill: Controls.AbstractButton {
        id: viewPill
        property string label: ""
        property real limit: Infinity
        width: Math.min(viewPillLabel.implicitWidth + Math.round(20 * launcher.k), viewPill.limit)
        height: Math.max(22, Math.round(26 * launcher.k))
        padding: 0
        hoverEnabled: true
        activeFocusOnTab: false
        Accessible.name: label
        onClicked: launcher.toggleView()
        HoverHandler { cursorShape: Qt.PointingHandCursor }
        Controls.ToolTip.visible: (hovered || activeFocus) && viewPillLabel.truncated
        Controls.ToolTip.delay: 500
        Controls.ToolTip.text: label
        background: Rectangle {
            radius: height / 2
            color: viewPill.hovered ? Qt.alpha(launcher.accentHi, .14) : "transparent"
            border.width: viewPill.activeFocus || viewPill.visualFocus ? 2 : 1
            border.color: viewPill.activeFocus || viewPill.visualFocus ? launcher.accentHi
                : viewPill.hovered ? Qt.alpha(launcher.accentHi, .4) : launcher.hairline
        }
        contentItem: Item {
           Copy {
            id: viewPillLabel
            anchors.centerIn: parent
            width: Math.min(implicitWidth, Math.max(0, viewPill.width - Math.round(10 * launcher.k)))
            text: viewPill.label
            size: launcher.small
            weight: 560
            color: launcher.accentInk
           }
        }
    }
    component SuggestedRow: Controls.AbstractButton {
        id: suggestion
        required property var modelData
        required property int index
        width: (launcher.startInnerW - launcher.startCellGap) / 2
        height: launcher.sugRowH
        padding: 0
        hoverEnabled: true
        Accessible.name: modelData?.name || ""
        onClicked: launcher.runSuggestion(modelData)
        HoverHandler { cursorShape: Qt.PointingHandCursor }
        Controls.ToolTip.visible: (hovered || activeFocus) && (suggestionName.truncated || suggestionDetail.truncated)
        Controls.ToolTip.delay: 500
        Controls.ToolTip.text: suggestionDetail.text ? suggestionName.text + " · " + suggestionDetail.text : suggestionName.text
        background: Rectangle {
            radius: Math.max(5, Math.round(7 * launcher.k))
            color: suggestion.hovered ? Qt.alpha(launcher.ink, .055) : "transparent"
            border.width: suggestion.activeFocus || suggestion.visualFocus ? 2 : 0
            border.color: launcher.accentInk
            Behavior on color { MotionColor { prefs:launcher.prefs; token:"elementMove"; base:100; curveName:"expressiveFastEffects" } }
        }
        contentItem: Item {
            Rectangle {
                id: suggestionPlate
                x: Math.round(7 * launcher.k)
                width: Math.round(28 * launcher.k)
                height: width
                anchors.verticalCenter: parent.verticalCenter
                radius: Math.max(5, Math.round(7 * launcher.k))
                color: Qt.alpha(launcher.accentHi, .13)
            }
            AppFace {
                anchors.centerIn: suggestionPlate
                width: Math.round(suggestionPlate.width * .58)
                height: width
                item: suggestion.modelData
            }
            Copy {
                id: suggestionName
                x: suggestionPlate.x + suggestionPlate.width + Math.round(8 * launcher.k)
                width: Math.max(0, parent.width - x - Math.round(8 * launcher.k))
                y: Math.max(Math.round(5 * launcher.k),
                    parent.height / 2 - height + Math.round(1 * launcher.k))
                height: Math.round(15 * launcher.k)
                text: suggestion.modelData?.name || ""
                size: launcher.small
                weight: 560
            }
            Copy {
                id: suggestionDetail
                x: suggestionPlate.x + suggestionPlate.width + Math.round(8 * launcher.k)
                width: Math.max(0, parent.width - x - Math.round(8 * launcher.k))
                y: parent.height / 2 + Math.round(3 * launcher.k)
                height: Math.round(13 * launcher.k)
                text: suggestion.modelData?.detail || ""
                size: Math.max(9, launcher.small - 1)
                weight: 450
                color: launcher.subInk
            }
        }
    }
    component EmptyState: Item {
        id: empty
        property string title: ""
        property string detail: ""
        Column {
            anchors.centerIn: parent
            width: Math.min(parent.width - 24, 360 * launcher.k)
            spacing: Math.round(6 * launcher.k)
            Glyph {
                anchors.horizontalCenter: parent.horizontalCenter
                text: "search"
                size: Math.round(28 * launcher.k)
                color: launcher.faintInk
            }
            Copy {
                width: parent.width
                text: empty.title
                size: launcher.body
                weight: 580
                horizontalAlignment: Text.AlignHCenter
            }
            Copy {
                width: parent.width
                text: empty.detail
                size: launcher.small
                weight: 480
                color: launcher.subInk
                horizontalAlignment: Text.AlignHCenter
            }
        }
    }

    MouseArea {
        anchors.fill: parent
        acceptedButtons: Qt.LeftButton | Qt.RightButton
        onClicked: launcher.tools.dismiss()
    }

    Item {
        id: holder
        x: launcher.kickoff
            ? launcher.safeLeft + launcher.margin
            : launcher.safeLeft + Math.max(0, (launcher.freeW - launcher.panelW) / 2)
        y: launcher.safeTop + launcher.margin + (launcher.barTop ? 0 : launcher.freeH-launcher.panelH-2*launcher.margin)
        width: launcher.panelW
        height: launcher.panelH
        readonly property bool anchored: launcher.tools.pointerOpen && launcher.tools.triggerAnchor.valid
        readonly property var triggerShift: launcher.tools.triggerOffsetFor(x, y, width, height, 14)
        scale: 1 - .022 * launcher.tools.retreat
        transformOrigin: holder.anchored
            ? launcher.tools.originFor(x, y, width, height, launcher.kickoff ? Item.BottomLeft : Item.Bottom)
            : (launcher.barTop ? Item.Top : launcher.kickoff ? Item.BottomLeft : Item.Bottom)
        transform: Translate {
            x: holder.anchored ? holder.triggerShift.x * launcher.tools.retreat
                : (launcher.barLeft ? -12 : launcher.barRight ? 12 : 0) * launcher.tools.retreat
            y: holder.anchored ? holder.triggerShift.y * launcher.tools.retreat
                : (launcher.barTop ? -12 : launcher.barBottom ? 12 : 0) * launcher.tools.retreat
        }

        Rectangle {
            x: 0
            y: Math.round(6 * launcher.k)
            width: parent.width
            height: parent.height
            radius: launcher.panelRadius
            color: Qt.rgba(.03, .10, .22, .18)
        }
        Rectangle {
            id: panel
            anchors.fill: parent
            radius: launcher.panelRadius
            gradient: Gradient {
                GradientStop { position: 0; color: launcher.iceTop }
                GradientStop { position: 1; color: launcher.iceBottom }
            }
            border.width: 1
            border.color: Qt.alpha("#ffffff", launcher.dark?.16:.72)
        }
        Rectangle {
            anchors.fill: panel
            anchors.margins: -1
            radius: launcher.panelRadius + 1
            color: "transparent"
            border.width: 1
            border.color: Qt.alpha(launcher.accentHi, .28)
        }
        Rectangle {
            visible: launcher.kickoff
            anchors.top: panel.top
            anchors.topMargin: 1
            anchors.horizontalCenter: panel.horizontalCenter
            width: Math.min(panel.width * .54, panel.height * .35)
            height: Math.max(1, Math.round(2 * launcher.k))
            radius: height / 2
            gradient: Gradient {
                orientation: Gradient.Horizontal
                GradientStop { position: 0; color: "transparent" }
                GradientStop { position: .5; color: Qt.alpha(launcher.accentHi, .8) }
                GradientStop { position: 1; color: "transparent" }
            }
        }
        MouseArea {
            anchors.fill: panel
            acceptedButtons: Qt.LeftButton | Qt.RightButton
            onClicked: event => {
                if (event.button === Qt.RightButton) launcher.tools.dismiss()
            }
        }

        // Cabeçalho do Kickoff: avatar, nome e busca.
        Item {
            id: kickHeader
            visible: launcher.kickoff
            x: launcher.pad
            y: launcher.pad
            width: launcher.innerW
            height: launcher.headH

            Avatar {
                id: headPhoto
                x: 0
                y: 0
                side: launcher.headAvatar
                width: launcher.headAvatar
                height: launcher.headAvatar
            }
            Copy {
                x: headPhoto.width+12
                width: Math.max(0, launcher.railW - x)
                text: launcher.host.user
                size: launcher.body
                weight: 630
                anchors.verticalCenter:headPhoto.verticalCenter
            }
            SearchBar {
                x: launcher.railW+launcher.gap
                y: (launcher.headAvatar-height)/2
                width: parent.width-x
                startStyle: false
            }
        }

        // Categorias do Kickoff, à esquerda.
        Flickable {
            id: kickRail
            visible: launcher.kickoff && !launcher.searching
            x: launcher.pad
            y: launcher.contentTop
            width: launcher.railW
            height: launcher.contentH
            clip: true
            interactive: true
            boundsBehavior: Flickable.StopAtBounds
            flickableDirection: Flickable.VerticalFlick
            contentWidth: width
            contentHeight: kickCategories.implicitHeight
            Controls.ScrollBar.vertical: Controls.ScrollBar {
                policy: Controls.ScrollBar.AsNeeded
            }
            Column {
                id: kickCategories
                width: parent.width
                spacing: 2
                Repeater {
                    model: launcher.kickoff && !launcher.searching ? launcher.categories : []
                    delegate: CategoryButton {}
                }
            }
        }

        Copy {
            id: kickTitle
            visible: launcher.kickoff
            x: launcher.kickoffGridX
            y: launcher.contentTop
            width: launcher.kickoffGridW
            height: launcher.gridTitleH
            text: launcher.searching ? I18n.t("Resultados")
                : launcher.categories[launcher.category]?.label || I18n.t("Aplicativos")
            size: launcher.small
            weight: 650
            color: launcher.subInk
        }

        LauncherGrid {
            id: resultsGrid
            x: launcher.kickoff ? launcher.kickoffGridX : launcher.startPad
            y: launcher.kickoff ? launcher.kickoffGridY : launcher.startGridY
            width: (launcher.kickoff ? launcher.kickoffGridW : launcher.startInnerW) + gap
            height: launcher.kickoff ? launcher.kickoffGridH : launcher.startGridH
            prefs: launcher.prefs
            columns: launcher.kickoff ? launcher.kickoffCols : launcher.startCols
            gap: launcher.kickoff ? launcher.gridGap : launcher.startCellGap
            rowHeight: launcher.kickoff ? launcher.kickoffCellH : launcher.startCellH
            model: launcher.visible ? launcher.items : []
            currentIndex: launcher.selected
            delegate: AppTile {
                tileW: launcher.kickoff ? launcher.kickoffCellW : launcher.startCellW
                tileH: launcher.kickoff ? launcher.kickoffCellH : launcher.startCellH
                iconSide: launcher.kickoff ? launcher.kickoffIcon : launcher.startIcon
                startStyle: launcher.start
            }
        }

        EmptyState {
            visible: launcher.kickoff && launcher.items.length === 0
            x: launcher.kickoffGridX
            y: launcher.kickoffGridY
            width: launcher.kickoffGridW
            height: launcher.kickoffGridH
            title: launcher.searching ? I18n.t("Nenhum aplicativo encontrado.")
                : launcher.category === 0 ? I18n.t("Nenhum favorito ainda.")
                : I18n.t("Nenhum aplicativo disponível.")
            detail: launcher.searching ? I18n.t("Apague a busca ou tente outra palavra.")
                : launcher.category === 0 ? I18n.t("Use Aplicativos para abrir algo.")
                : I18n.t("O sistema não informou aplicativos.")
        }

        // Rodapé do Kickoff: bloquear e ajustes.
        Rectangle {
            visible: launcher.kickoff
            x: launcher.pad
            y: launcher.footerY - Math.round(launcher.gap / 2)
            width: launcher.innerW
            height: 1
            color: launcher.hairline
        }
        Row {
            visible: launcher.kickoff
            x: launcher.pad
            y: launcher.footerY + Math.round((launcher.footH - height) / 2)
            height: Math.max(28, Math.round(32 * launcher.k))
            spacing: launcher.gap
            LockPill { height: parent.height }
        }
        Row {
            visible: launcher.kickoff
            anchors.right: panel.right
            anchors.rightMargin: launcher.pad
            y: launcher.footerY + Math.round((launcher.footH - height) / 2)
            height: Math.max(27, Math.round(31 * launcher.k))
            spacing: Math.round(3 * launcher.k)
            Repeater {
                model: launcher.kickoff ? launcher.usefulActions : []
                delegate: FooterIcon {
                    required property var modelData
                    symbol: modelData.symbol
                    actionId: modelData.id
                    title: modelData.name
                    height: parent.height
                }
            }
        }

        // Variante Windows 11: busca no topo.
        SearchBar {
            visible: launcher.start
            x: launcher.startPad
            y: launcher.startSearchY
            width: launcher.startInnerW
            startStyle: true
        }

        // Cabeçalho Fixado / Aplicativos / Resultados.
        Item {
            id: startHeader
            visible: launcher.start
            x: launcher.startPad
            y: launcher.startHeaderY
            width: launcher.startInnerW
            height: launcher.startSectionH
            Copy {
                width: Math.max(0, parent.width - viewToggle.width - launcher.gap)
                height: parent.height
                text: launcher.searching ? I18n.t("Resultados")
                    : launcher.showAll ? I18n.t("Aplicativos") : I18n.t("Fixados")
                size: launcher.titleSize - 1
                weight: 650
            }
            ViewPill {
                id: viewToggle
                limit: Math.max(Math.round(84 * launcher.k), parent.width * .52)
                anchors.right: parent.right
                anchors.verticalCenter: parent.verticalCenter
                label: launcher.searching ? I18n.t("Limpar")
                    : launcher.showAll ? I18n.t("Voltar") : I18n.t("Todos os aplicativos")
            }
        }

        EmptyState {
            visible: launcher.start && launcher.items.length === 0
            x: launcher.startPad
            y: launcher.startGridY
            width: launcher.startInnerW
            height: launcher.startGridH
            title: launcher.searching ? I18n.t("Nenhum aplicativo encontrado.")
                : launcher.showAll ? I18n.t("Nenhum aplicativo disponível.")
                : I18n.t("Nenhum aplicativo fixado.")
            detail: launcher.searching ? I18n.t("Apague a busca ou tente outra palavra.")
                : launcher.showAll ? I18n.t("O sistema não informou aplicativos.")
                : I18n.t("Use Aplicativos para abrir algo.")
        }

        // Recomendados / abertos reais do Windows 11.
        Copy {
            id: suggestionHeading
            visible: launcher.start && launcher.showSuggestions
            x: launcher.startPad
            y: launcher.startRecHeaderY
            width: launcher.startInnerW
            height: launcher.startSectionH
            text: launcher.suggestionTitle
            size: launcher.body + 1
            weight: 650
        }
        Grid {
            visible: launcher.start && launcher.showSuggestions
            x: launcher.startPad
            y: launcher.startRecHeaderY + launcher.startSectionH + launcher.startGap
            width: launcher.startInnerW
            columns: 2
            spacing: launcher.startCellGap
            Repeater {
                model: launcher.start && launcher.showSuggestions ? launcher.suggestions : []
                delegate: SuggestedRow {}
            }
        }

        // Rodapé do Windows 11: perfil e bloqueio.
        Rectangle {
            visible: launcher.start
            x: launcher.startPad
            y: launcher.startFooterY - Math.round(launcher.startGap / 2)
            width: launcher.startInnerW
            height: 1
            color: launcher.hairline
        }
        ProfileButton {
            visible: launcher.start
            x: launcher.startPad
            y: launcher.startFooterY + Math.round((launcher.startFootH - height) / 2)
        }
        Row {
            visible: launcher.start
            anchors.right: panel.right
            anchors.rightMargin: launcher.startPad
            y: launcher.startFooterY + Math.round((launcher.startFootH - height) / 2)
            height: Math.max(28, Math.round(32 * launcher.k))
            spacing: Math.round(5 * launcher.k)
            FooterIcon {
                height: parent.height
                width: parent.height
                symbol: launcher.tools.services.lockGlyph
                actionId: launcher.tools.services.lockAction
                title: launcher.tools.services.lockLabel
                strong: true
            }
        }
    }

    // A roda do mouse ou touchpad rola a grade e as categorias; fora delas, rola a grade.
    WheelHandler {
        acceptedDevices: PointerDevice.Mouse | PointerDevice.TouchPad
        onWheel: event => {
            if ((resultsGrid && resultsGrid.contains(resultsGrid.mapFromItem(launcher, event.x, event.y)))
                    || (kickRail.visible && kickRail.contains(kickRail.mapFromItem(launcher, event.x, event.y)))) {
                event.accepted = true
                return
            }
            const px = event.pixelDelta.y !== 0 ? -event.pixelDelta.y
                : (-event.angleDelta.y / 120) * Math.max(48, (launcher.kickoff ? launcher.kickoffCellH : launcher.startCellH) * 0.75)
            if (px && resultsGrid) resultsGrid.scrollBy(px, !!event.pixelDelta.y)
            event.accepted = true
        }
    }
}
