pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Controls as Controls
import Quickshell
import "Looks.js" as Looks

// Alternativa ao menu radial: uma paleta de aplicativos em dois modos.
// "list" é uma paleta vertical com favoritos em linha e lista de apps;
// "grid" é um painel largo com favoritos e apps em grade de ícones.
// Toda a navegação por teclado chega pelo press() do Keys externo.
Item {
    id: browser
    required property var tools
    readonly property var prefs: tools.prefs
    readonly property var theme: tools.theme

    property string query: ""
    property int selected: -1
    property int favorite: -1
    property int zone: 1            // 0 = favoritos, 1 = aplicativos
    property int hoveredFavorite: -1
    property real wheelAccum: 0

    property bool searchRequested: false
    readonly property bool metroSearch: startScreen && (searchRequested || !!query)
    readonly property bool gridMode: prefs.launcherMode === "grid" && !query && !metroSearch
    readonly property bool motion: prefs.motion !== false
    readonly property bool hints: prefs.showHints !== false
    readonly property string errorText: I18n.t(tools.error)
    readonly property var apps: prefs.apps || []
    readonly property var favorites: query || metroSearch ? [] : (prefs.menu || [])

    readonly property var matches:!visible?[]:query.trim()?tools.finder.search(query):apps
    readonly property int columns: Math.max(3, Math.min(12,
        Math.floor((innerW + gridGap) / (cellIdeal + gridGap))))
    readonly property int rows: Math.ceil(matches.length / columns)

    // Medidas acompanham a tela de 800x600 até 4K.
    readonly property real edge: Math.max(14, Math.min(width, height) * .045)
    readonly property real k: Math.max(.8, Math.min(1.4, Math.min(width / 1570, height / 1000)*prefs.size/100))
    readonly property real panelW: metroSearch ? Math.min(width,Math.max(400,540*k)) : Math.max(320, Math.min(width - edge * 2, (query ? 630 : gridMode ? 1160 : 690) * k))
    readonly property real pad: Math.max(18, Math.round(27 * k))
    readonly property real innerW: panelW - pad * 2
    readonly property real headH: Math.max(52, Math.round(66 * k))
    readonly property real gap: Math.max(6, Math.round(9 * k))
    readonly property real rowH: Math.max(43, Math.round(57 * k))
    readonly property real chipH: Math.max(38, Math.round(46 * k))
    readonly property real gridGap: metro ? Math.max(5, Math.round(7 * k)) : Math.max(6, Math.round(10 * k))
    readonly property real gridFavH: Math.max(60, Math.round(84 * k))
    readonly property real favLabelH: Math.max(18, Math.round(22 * k))
    readonly property real appHeadH: Math.max(22, Math.round(28 * k))
    readonly property real footH: Math.max(26, Math.round(34 * k))
    readonly property real body: Math.max(13, Math.round(15 * k))
    readonly property real small: Math.max(12, Math.round(12 * k))
    readonly property real querySize: Math.max(16, Math.round(21 * k))
    readonly property real cellIdeal: Math.max(96, Math.round(104 * Math.min(k, 1.45)))
    readonly property real cellW: (innerW - gridGap * (columns - 1)) / columns
    readonly property bool gridLabels: prefs.labels !== false
    readonly property real labelH: gridLabels ? Math.max(16, Math.round(22 * k)) : 0
    readonly property real cellH: cellW + labelH + (gridLabels ? Math.round(8 * k) : 0)
    readonly property real favGap: Math.max(6, Math.round(9 * k))
    readonly property real favTileW: {
        const n = Math.max(1, favorites.length)
        return Math.max(54, Math.min(150 * Math.max(1, k), (innerW - favGap * (n - 1)) / n))
    }
    readonly property bool squareCurve: prefs.panelCurve === "square"
    readonly property bool metro: prefs.lookId === "system:windows81"
    readonly property bool startScreen: metro && prefs.launcherMode === "grid"
    function showDashboard(name:string):void {
        searchRequested=false
        query=""
        if (metroPane.item) metroPane.item.tab=name
    }
    readonly property real curve: squareCurve
        ? Math.max(4, Math.round(6 * Math.max(.85, Math.min(k, 1.6))))
        : Math.max(10, Math.round((prefs.panelCurve === "soft" ? 22 : 30)
            * Math.max(.85, Math.min(k, 1.6))))
    readonly property real tileRadius: metro ? 2 : squareCurve ? Math.max(3, Math.round(4 * Math.max(.9, k))) : Math.round(20 * Math.max(.9, k))
    readonly property real subRadius: squareCurve ? Math.max(3, Math.round(4 * Math.max(.9, k))) : Math.round(16 * Math.max(.9, k))
    // Material surfaces follow the resolved palette surface when the custom
    // panel would hide the ink. Text is then fitted against the real paper.
    readonly property color surface: Qt.alpha(Looks.popupSurface(theme), 1)
    readonly property bool materialLight: Looks.luminance(surface) >= .5
    readonly property color paper: Qt.tint(surface, Qt.alpha(materialLight ? theme.ink : theme.accent, materialLight ? .045 : .066))
    readonly property color panelColor: paper
    readonly property color textColor: Looks.fitAccent(theme.ink, paper, 7)
    readonly property color mutedColor: Looks.fitAccent(Qt.tint(paper, theme.faint), paper, 5.5)
    readonly property color accentOnPaper: Looks.fitAccent(theme.accent, paper, 5)
    readonly property color accentFill: theme.accent
    readonly property color accentTextOnFill: Looks.fitAccent(theme.accentText, accentFill, 5.5)
    readonly property color fieldColor: Qt.tint(paper, Qt.alpha(materialLight ? theme.ink : theme.accent, materialLight ? .07 : .13))
    readonly property color fieldInk: Looks.fitAccent(theme.ink, fieldColor, 7)
    readonly property color fieldHint: Looks.fitAccent(Qt.tint(fieldColor, theme.faint), fieldColor, 5.5)
    readonly property color hoverColor: Qt.tint(paper, Qt.alpha(textColor, materialLight ? .07 : .11))
    readonly property color chipColor: Qt.tint(paper, Qt.alpha(textColor, materialLight ? .055 : .09))
    readonly property color keycapColor: Qt.tint(paper, Qt.alpha(textColor, materialLight ? .07 : .10))
    readonly property color keycapInk: Looks.fitAccent(Qt.tint(keycapColor, theme.faint), keycapColor, 5.5)
    readonly property color hairline: Qt.alpha(textColor, materialLight ? .14 : .12)
    readonly property color dangerColor: Looks.fitAccent(materialLight ? "#ba1a1a" : (theme.error || "#ffa2a4"), paper, 5)
    readonly property color errorBg: Qt.tint(paper, Qt.alpha(dangerColor, .12))
    readonly property color errorInk: Looks.fitAccent(dangerColor, errorBg, 5.5)
    readonly property var metroPalette: materialLight ? ["#00539c", "#006158", "#7c2aa3", "#9c2f47", "#235391", "#1a5c38", "#8c3b00", "#4b3869"] : ["#00539c", "#006158", "#6f3596", "#9c2840", "#235391", "#1a5e38", "#8c3f0c", "#4e4484"]

    // Altura reservada por cada bloco, usada também pela navegação.
    readonly property real headY: pad
    readonly property real favY: headY + headH + gap
    readonly property real favoriteBlock: (favorites.length
        ? favLabelH + Math.round(6 * k) + (gridMode ? gridFavH : chipH) + Math.round(6 * k) : 0)
    readonly property real sectionY: favY + favoriteBlock + gap
    readonly property real bannerRowH: Math.max(30, Math.round(36 * k))
    readonly property real bannerH: errorText ? bannerRowH + gap : 0
    readonly property real listY: sectionY + appHeadH + Math.round(4 * k) + bannerH
    readonly property real emptyH: Math.max(84, Math.round(92 * k))
    readonly property real blockH: !matches.length ? emptyH
        : gridMode ? Math.max(1, rows) * (cellH + gridGap) - gridGap
        : matches.length * rowH
    readonly property real panelH: metroSearch ? height : Math.max(240, Math.min(height - edge * 2,
        (gridMode ? 795 : 670) * Math.max(1, k),
        listY + blockH + gap + (hints ? footH : 0) + pad * .75))
    readonly property real footY: panelH - pad * .75 - (hints ? footH : 0)
    readonly property real listH: Math.max(1, footY - listY - gap)

    function folded(value: string): string {
        const text = value === null || value === undefined ? "" : String(value)
        return text.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase()
    }
    function iconFor(item: var): string {
        const icon = item?.entry?.icon
        if (!icon || (item?.match && !prefs.colorful)) return ""
        return icon.startsWith("/") ? theme.model.fileUrl(icon) : theme.model.iconUrl(icon)
    }
    function metroTileColor(index: int, key: string): color {
        const palette = metroPalette
        const text = key ? String(key) : ""
        if (!text.length) return palette[Math.abs(index) % palette.length]
        let hash = 0
        for (let i = 0; i < text.length; ++i)
            hash = ((hash * 31) + text.charCodeAt(i)) >>> 0
        return palette[hash % palette.length]
    }
    function liveTileValue(item: var): string {
        const id = item?.id || ""
        if (id === "agenda" || id === "dashboard")
            return prefs.minutes && theme.model?.now ? prefs.minutes(theme.model.now) : ""
        if (id === "weather")
            return String(theme.model?.weather?.temperature || "")
        if (id === "media" || id === "now")
            return String(tools.player?.trackTitle || "")
        if (id === "apps")
            return apps.length > 0 ? String(apps.length) : ""
        return ""
    }
    function reset(): void {
        searchRequested = startScreen && tools.page === "search"
        query = ""
        selected = apps.length ? 0 : -1
        favorite = favorites.length ? 0 : -1
        hoveredFavorite = -1
        zone = 1
        wheelAccum = 0
        if (resultsGrid) resultsGrid.resetScroll()
        if (metroPane.item) metroPane.item.resetScroll()
    }
    function openApps(): void {
        reset()
        if (metroPane.item) { metroPane.item.tab=""; metroPane.item.apps() }
    }
    function openApp(index: int, pointer: bool): void {
        const item = matches[index]
        if (!item?.id) return
        if (item.id === "apps") { openApps(); return }
        tools.finder.activate(item, pointer)
    }
    function openFavorite(index: int, pointer: bool): void {
        const item = favorites[index]
        if (!item?.id) return
        if (item.id === "apps") { openApps(); return }
        tools.action(item.id, pointer)
    }
    function confirm(pointer: bool): void {
        if (zone === 0) {
            if (favorite >= 0) openFavorite(favorite, pointer)
            else if (favorites.length) openFavorite(0, pointer)
            return
        }
        if (selected >= 0) openApp(selected, pointer)
        else if (matches.length) openApp(0, pointer)
    }
    function step(delta: int): void {
        if (!matches.length) return
        const base = selected < 0 ? (delta < 0 ? 0 : -1) : selected
        selected = (base + delta + matches.length) % matches.length
    }
    function stepFavorite(delta: int): void {
        if (!favorites.length) return
        const base = favorite < 0 ? (delta < 0 ? 0 : -1) : favorite
        favorite = (base + delta + favorites.length) % favorites.length
    }
    function moveGrid(dx: int, dy: int): void {
        const n = matches.length
        if (!n) return
        if (selected < 0) { selected = 0; return }
        if (dx < 0) {
            if (selected % columns > 0) selected -= 1
        } else if (dx > 0) {
            if (selected % columns < columns - 1 && selected + 1 < n) selected += 1
        } else if (dy < 0) {
            if (selected >= columns) selected -= columns
        } else if (dy > 0) {
            if (selected + columns < n) selected += columns
        }
    }
    function move(horizontal: bool, delta: int): void {
        if (zone === 0) {
            if (horizontal) { stepFavorite(delta); return }
            if (delta > 0) {
                zone = 1
                if (selected < 0 && matches.length) selected = 0
            }
            return
        }
        if (gridMode) {
            if (horizontal) { moveGrid(delta, 0); return }
            if (delta < 0 && !query && favorites.length && selected >= 0 && selected < columns) {
                zone = 0
                if (favorite < 0) favorite = 0
                return
            }
            moveGrid(0, delta)
            return
        }
        if (!horizontal && delta < 0 && !query && favorites.length && selected <= 0) {
            zone = 0
            if (favorite < 0) favorite = 0
            return
        }
        step(delta)
    }
    function turn(direction: int): void {
        if (zone === 0) stepFavorite(direction)
        else if (gridMode) moveGrid(0, direction)
        else step(direction)
    }
    function page(delta: int): void {
        if (zone === 0) { stepFavorite(delta); return }
        if (!matches.length) return
        const size = gridMode
            ? Math.max(1, columns * Math.max(1, Math.floor(listH / cellH)))
            : Math.max(1, Math.floor(listH / rowH))
        if (selected < 0) {
            selected = delta < 0 ? matches.length - 1 : 0
            return
        }
        selected = Math.max(0, Math.min(matches.length - 1, selected + delta * size))
    }
    function tab(e: var): void {
        const backwards = e.key === Qt.Key_Backtab || (e.modifiers & Qt.ShiftModifier)
        if (favorites.length && !query) {
            if (zone === 1) {
                zone = 0
                if (favorite < 0) favorite = 0
            } else {
                zone = 1
                if (selected < 0 && matches.length) selected = 0
            }
            return
        }
        step(backwards ? -1 : 1)
    }
    function dismissOrReset(): void {
        if (query || metroSearch) {
            searchRequested = false
            query = ""
            selected = matches.length ? 0 : -1
            zone = 1
            tools.error = ""
            return
        }
        tools.dismiss()
    }
    function backspace(): void {
        if (query) {
            query = query.slice(0, -1)
            selected = matches.length ? 0 : -1
            zone = 1
            tools.error = ""
            return
        }
        tools.dismiss()
    }
    function press(e: var): void {
        if (!metroSearch && metroPane.item?.press(e)) return
        if (e.modifiers & (Qt.ControlModifier | Qt.MetaModifier)) {
            if (e.key === Qt.Key_Comma && !e.isAutoRepeat) tools.action("customize", true)
            return
        }
        if (e.key === Qt.Key_Escape) { dismissOrReset(); return }
        if (e.key === Qt.Key_Backspace) { backspace(); return }
        if (e.key === Qt.Key_Tab || e.key === Qt.Key_Backtab) { tab(e); return }
        if (e.key === Qt.Key_PageUp || e.key === Qt.Key_PageDown) {
            page(e.key === Qt.Key_PageDown ? 1 : -1)
            return
        }
        if (e.key === Qt.Key_Home || e.key === Qt.Key_End) {
            if (!matches.length) return
            zone = 1
            selected = e.key === Qt.Key_Home ? 0 : matches.length - 1
            return
        }
        if ([Qt.Key_Up, Qt.Key_Down, Qt.Key_Left, Qt.Key_Right].includes(e.key)) {
            move(e.key === Qt.Key_Left || e.key === Qt.Key_Right,
                e.key === Qt.Key_Left || e.key === Qt.Key_Up ? -1 : 1)
            return
        }
        if ([Qt.Key_Return, Qt.Key_Enter].includes(e.key)) {
            if (!e.isAutoRepeat) confirm(false)
            return
        }
        if (e.key === Qt.Key_Space && !query) {
            if (!e.isAutoRepeat) confirm(false)
            return
        }
        if (e.text && !/[\x00-\x1f\x7f]/.test(e.text)
                && !(e.modifiers & (Qt.ControlModifier | Qt.AltModifier | Qt.MetaModifier))) {
            if (query.length >= 48) return
            query += e.text
            zone = 1
            hoveredFavorite = -1
            selected = matches.length ? 0 : -1
            tools.error = ""
        }
    }

    onVisibleChanged: {
        if (visible) reset()
        else wheelAccum = 0
    }
    onQueryChanged: if (resultsGrid) resultsGrid.resetScroll()
    onMatchesChanged: {
        if (selected >= matches.length) selected = matches.length ? matches.length - 1 : -1
        else if (selected < 0 && matches.length && zone === 1) selected = 0
    }
    onFavoritesChanged: {
        if (favorite >= favorites.length) favorite = favorites.length ? favorites.length - 1 : -1
        if (!favorites.length && zone === 0) zone = 1
        if (hoveredFavorite >= favorites.length) hoveredFavorite = -1
    }

    component Label: Text {
        property int weight: 550
        font.family: browser.theme.family
        font.pixelSize: browser.body
        font.weight: weight
        font.variableAxes: ({"wght": weight})
        color: browser.textColor
        verticalAlignment: Text.AlignVCenter
        textFormat: Text.PlainText
        elide: Text.ElideRight
        maximumLineCount: 1
        Accessible.ignored: true
    }
    component Symbol: Text {
        font.family: browser.theme.symbolFamily
        font.features: ({"liga": 1})
        font.pixelSize: Math.round(20 * browser.k)
        color: browser.accentOnPaper
        verticalAlignment: Text.AlignVCenter
        horizontalAlignment: Text.AlignHCenter
        textFormat: Text.PlainText
        Accessible.ignored: true
    }
    // Ícone real do aplicativo; cai no símbolo Material quando não existe.
    component Face: Item {
        id: face
        required property var item
        property real iconSize: Math.round(24 * browser.k)
        property color tone: browser.accentOnPaper
        implicitWidth: iconSize
        implicitHeight: iconSize
        width: iconSize
        height: iconSize
        Accessible.ignored: true
        Image {
            id: art
            anchors.centerIn: parent
            width: face.iconSize
            height: face.iconSize
            sourceSize: Qt.size(Math.round(face.iconSize * 1.9), Math.round(face.iconSize * 1.9))
            source: browser.iconFor(face.item)
            fillMode: Image.PreserveAspectFit
            asynchronous: true
            visible: status === Image.Ready
        }
        Text {
            anchors.centerIn: parent
            visible: art.status !== Image.Ready
            text: face.item?.symbol || "apps"
            font.family: browser.theme.symbolFamily
            font.features: ({"liga": 1})
            font.pixelSize: Math.round(face.iconSize)
            color: face.tone
            Accessible.ignored: true
        }
    }
    component AppRow: Controls.AbstractButton {
        id: row
        required property var modelData
        required property int index
        readonly property bool active: browser.zone === 1 && browser.selected === index
        width: browser.innerW
        height: browser.rowH
        padding: 0
        hoverEnabled: true
        activeFocusOnTab: false
        Accessible.name: modelData.name
        onClicked: browser.openApp(index, true)
        HoverHandler { cursorShape: Qt.PointingHandCursor }
        Controls.ToolTip.visible: (hovered || activeFocus) && (rowName.truncated || (rowHint.visible && rowHint.truncated))
        Controls.ToolTip.delay: 500
        Controls.ToolTip.text: rowHint.visible ? rowName.text + " · " + rowHint.text : rowName.text
        background: Rectangle {
            anchors.fill: parent
            anchors.topMargin: Math.round(2 * browser.k)
            anchors.bottomMargin: Math.round(2 * browser.k)
            radius: browser.subRadius
            color: (row.active ? browser.accentFill
                : row.hovered ? browser.hoverColor : "transparent")
            border.width: (row.activeFocus || row.visualFocus) && !row.active ? 2 : 0
            border.color: browser.accentOnPaper
            Behavior on color { MotionColor { prefs:browser.prefs; token:"elementMove"; base:110; curveName:"expressiveFastEffects" } }
        }
        contentItem: Item {
            readonly property real iconSide: Math.max(28, Math.round(38 * browser.k))
            Rectangle {
                id: plate
                x: Math.round(10 * browser.k)
                anchors.verticalCenter: parent.verticalCenter
                width: parent.iconSide
                height: width
                radius: browser.squareCurve ? browser.subRadius : Math.round(13 * browser.k)
                color: row.active ? Qt.tint(browser.accentFill, Qt.alpha(browser.accentTextOnFill, .17))
                    : browser.chipColor
            }
            Face {
                anchors.centerIn: plate
                iconSize: Math.round(plate.width * .54)
                tone: row.active ? browser.accentTextOnFill : browser.accentOnPaper
                item: row.modelData
            }
            Label {
                id: rowName
                x: plate.x + plate.width + Math.round(14 * browser.k)
                width: Math.max(20, parent.width - x - Math.round(58 * browser.k))
                anchors.verticalCenter: parent.verticalCenter
                anchors.verticalCenterOffset:row.modelData.hint?-browser.rowH*.153:0
                text: row.modelData.name
                color: row.active ? browser.accentTextOnFill : browser.textColor
                font.pixelSize: browser.body
                font.weight: row.active ? 620 : 520
                font.variableAxes: ({"wght": row.active ? 620 : 520})
            }
            Label {
                id: rowHint
                x:plate.x+plate.width+Math.round(14*browser.k)
                width:Math.max(20,parent.width-x-Math.round(58*browser.k))
                anchors.verticalCenter:parent.verticalCenter
                anchors.verticalCenterOffset:browser.rowH*.19
                visible:!!text
                text:row.modelData.hint || ""
                font.pixelSize:Math.max(11,Math.round(browser.body*.77))
                color:row.active?browser.accentTextOnFill:browser.mutedColor
            }
            Symbol {
                anchors.right: parent.right
                anchors.rightMargin: Math.round(20 * browser.k)
                anchors.verticalCenter: parent.verticalCenter
                visible: row.active
                text: "keyboard_return"
                color: browser.accentTextOnFill
                font.pixelSize: Math.round(22 * browser.k)
            }
        }
    }
    component FavoriteKey: Controls.AbstractButton {
        id: key
        required property var modelData
        required property int index
        readonly property bool active: browser.zone === 0 && browser.favorite === index
        width: browser.chipH
        height: browser.chipH
        padding: 0
        hoverEnabled: true
        Accessible.name: modelData.name
        onClicked: browser.openFavorite(index, true)
        onHoveredChanged: {
            if (hovered) browser.hoveredFavorite = index
            else if (browser.hoveredFavorite === index) browser.hoveredFavorite = -1
        }
        HoverHandler { cursorShape: Qt.PointingHandCursor }
        activeFocusOnTab: false
        Controls.ToolTip.visible: hovered || activeFocus
        Controls.ToolTip.delay: 500
        Controls.ToolTip.text: modelData.name
        background: Rectangle {
            radius: browser.subRadius
            color: (key.active ? browser.accentFill
                : key.hovered ? browser.hoverColor : browser.chipColor)
            border.width: key.active ? 0 : key.activeFocus || key.visualFocus ? 2 : 1
            border.color: key.activeFocus || key.visualFocus ? browser.accentOnPaper : browser.hairline
            Behavior on color { MotionColor { prefs:browser.prefs; token:"elementMove"; base:110; curveName:"expressiveFastEffects" } }
        }
        contentItem: Item {
            Face {
                anchors.centerIn: parent
                iconSize: Math.round(parent.height * .48)
                tone: key.active ? browser.accentTextOnFill : browser.accentOnPaper
                item: key.modelData
            }
        }
    }
    component FavoriteTile: Controls.AbstractButton {
        id: tile
        required property var modelData
        required property int index
        readonly property bool active: browser.zone === 0 && browser.favorite === index
        readonly property color tileBg: browser.metro ? browser.metroTileColor(index, modelData.id || modelData.name)
            : (tile.active ? browser.accentFill : tile.hovered ? browser.hoverColor : browser.chipColor)
        readonly property color tileHoverBg: browser.metro
            ? (tile.active ? Qt.lighter(tileBg, 1.12) : tile.hovered ? Qt.lighter(tileBg, 1.08) : tileBg)
            : tileBg
        readonly property color tileInk: browser.metro
            ? Looks.fitAccent("#ffffff", tileHoverBg, 5)
            : (tile.active ? browser.accentTextOnFill : browser.textColor)
        readonly property string liveValue: browser.metro ? browser.liveTileValue(modelData) : ""
        width: browser.favTileW
        height: browser.gridFavH
        padding: 0
        hoverEnabled: true
        scale: tile.down && browser.motion ? 0.97 : 1
        Behavior on scale { MotionNumber { prefs: browser.prefs; token: "elementMove"; base: 105; curveName: "expressiveFastEffects" } }
        Accessible.name: modelData.name
        onClicked: browser.openFavorite(index, true)
        onHoveredChanged: {
            if (hovered) browser.hoveredFavorite = index
            else if (browser.hoveredFavorite === index) browser.hoveredFavorite = -1
        }
        HoverHandler { cursorShape: Qt.PointingHandCursor }
        activeFocusOnTab: false
        Controls.ToolTip.visible: (hovered || activeFocus) && (tileLabel.truncated || (tileLive.visible && tileLive.truncated))
        Controls.ToolTip.delay: 500
        Controls.ToolTip.text: tileLive.visible && tileLive.truncated ? modelData.name + " · " + tileLive.text : modelData.name
        background: Rectangle {
            anchors.fill: parent
            radius: browser.tileRadius
            color: tile.tileHoverBg
            border.width: browser.metro ? (tile.active || tile.activeFocus || tile.visualFocus ? 2 : 1)
                : (tile.active ? 0 : tile.activeFocus || tile.visualFocus ? 2 : 1)
            border.color: browser.metro ? (tile.active || tile.activeFocus || tile.visualFocus ? browser.textColor : Qt.alpha("#ffffff", .18))
                : (tile.activeFocus || tile.visualFocus ? browser.accentOnPaper : browser.hairline)
            Behavior on color { MotionColor { prefs: browser.prefs; token: "elementMove"; base: 110; curveName: "expressiveFastEffects" } }
            Rectangle {
                visible: browser.metro
                anchors.top: parent.top
                anchors.left: parent.left
                anchors.right: parent.right
                anchors.topMargin: parent.border.width
                anchors.leftMargin: parent.border.width
                anchors.rightMargin: parent.border.width
                height: Math.round(parent.height * .42)
                radius: Math.max(0, parent.radius - 1)
                gradient: Gradient {
                    GradientStop { position: 0; color: Qt.alpha("#ffffff", .10) }
                    GradientStop { position: 1; color: Qt.alpha("#ffffff", 0) }
                }
            }
        }
        contentItem: Item {
            Face {
                x: browser.metro ? Math.round(10 * browser.k) : (parent.width - width) / 2
                y: browser.metro ? Math.round(8 * browser.k) : Math.max(Math.round(6 * browser.k),
                    (parent.height - browser.labelH) / 2 - height / 2)
                iconSize: Math.round(Math.min(parent.width, parent.height) * (browser.metro ? .32 : .34))
                tone: tile.tileInk
                item: tile.modelData
            }
            Label {
                id: tileLive
                visible: browser.metro && tile.liveValue.length > 0
                anchors.right: parent.right
                anchors.rightMargin: Math.round(9 * browser.k)
                y: Math.round(8 * browser.k)
                width: Math.max(0, parent.width - Math.round(52 * browser.k))
                text: tile.liveValue
                color: tile.tileInk
                font.pixelSize: Math.max(12, Math.round(13 * browser.k))
                font.weight: 640
                font.variableAxes: ({"wght": 640})
                font.features: ({"tnum": 1})
                horizontalAlignment: Text.AlignRight
            }
            Label {
                id: tileLabel
                visible: browser.gridLabels
                x: Math.round((browser.metro ? 9 : 5) * browser.k)
                y: parent.height - height - Math.round(6 * browser.k)
                width: parent.width - Math.round((browser.metro ? 18 : 10) * browser.k)
                height: browser.labelH
                text: tile.modelData.name
                color: tile.tileInk
                font.pixelSize: browser.small
                font.weight: browser.metro ? 590 : 550
                font.variableAxes: ({"wght": browser.metro ? 590 : 550})
                horizontalAlignment: browser.metro ? Text.AlignLeft : Text.AlignHCenter
            }
        }
    }
    component AppTile: Controls.AbstractButton {
        id: tile
        required property var modelData
        required property int index
        readonly property bool active: browser.zone === 1 && browser.selected === index
        readonly property color tileBg: browser.metro ? browser.metroTileColor(index, modelData.id || modelData.name)
            : (tile.active ? browser.accentFill : tile.hovered ? browser.hoverColor : browser.chipColor)
        readonly property color tileHoverBg: browser.metro
            ? (tile.active ? Qt.lighter(tileBg, 1.12) : tile.hovered ? Qt.lighter(tileBg, 1.08) : tileBg)
            : tileBg
        readonly property color tileInk: browser.metro
            ? Looks.fitAccent("#ffffff", tileHoverBg, 5)
            : (tile.active ? browser.accentTextOnFill : browser.textColor)
        width: browser.cellW
        height: browser.cellH
        padding: 0
        hoverEnabled: true
        scale: tile.down && browser.motion ? 0.97 : 1
        Behavior on scale { MotionNumber { prefs: browser.prefs; token: "elementMove"; base: 105; curveName: "expressiveFastEffects" } }
        Accessible.name: modelData.name
        onClicked: browser.openApp(index, true)
        HoverHandler { cursorShape: Qt.PointingHandCursor }
        activeFocusOnTab: false
        Controls.ToolTip.visible: (hovered || activeFocus) && tileCopy.truncated
        Controls.ToolTip.delay: 500
        Controls.ToolTip.text: modelData.name
        background: Rectangle {
            anchors.fill: parent
            radius: browser.tileRadius
            color: tile.tileHoverBg
            border.width: browser.metro ? (tile.active || tile.activeFocus || tile.visualFocus ? 2 : 1)
                : (tile.active ? 0 : tile.activeFocus || tile.visualFocus ? 2 : 1)
            border.color: browser.metro ? (tile.active || tile.activeFocus || tile.visualFocus ? browser.textColor : Qt.alpha("#ffffff", .18))
                : (tile.activeFocus || tile.visualFocus ? browser.accentOnPaper : browser.hairline)
            Behavior on color { MotionColor { prefs: browser.prefs; token: "elementMove"; base: 100; curveName: "expressiveFastEffects" } }
            Rectangle {
                visible: browser.metro
                anchors.top: parent.top
                anchors.left: parent.left
                anchors.right: parent.right
                anchors.topMargin: parent.border.width
                anchors.leftMargin: parent.border.width
                anchors.rightMargin: parent.border.width
                height: Math.round(parent.height * .42)
                radius: Math.max(0, parent.radius - 1)
                gradient: Gradient {
                    GradientStop { position: 0; color: Qt.alpha("#ffffff", .10) }
                    GradientStop { position: 1; color: Qt.alpha("#ffffff", 0) }
                }
            }
            Rectangle {
                visible: browser.metro && tile.active
                anchors.top: parent.top
                anchors.right: parent.right
                anchors.topMargin: Math.round(6 * browser.k)
                anchors.rightMargin: Math.round(6 * browser.k)
                width: Math.max(5, Math.round(6 * browser.k))
                height: width
                radius: 0
                color: tile.tileInk
            }
        }
        contentItem: Item {
            Face {
                anchors.horizontalCenter: parent.horizontalCenter
                y: Math.max(Math.round(4 * browser.k),
                    (parent.height - browser.labelH) / 2 - height / 2)
                iconSize: Math.round(Math.min(parent.width, parent.height) * .40)
                tone: tile.tileInk
                item: tile.modelData
            }
            Label {
                id: tileCopy
                visible: browser.gridLabels
                x: Math.round((browser.metro ? 8 : 6) * browser.k)
                y: parent.height - height - Math.round(5 * browser.k)
                width: parent.width - Math.round((browser.metro ? 16 : 12) * browser.k)
                height: browser.labelH
                text: tile.modelData.name
                color: tile.tileInk
                font.pixelSize: browser.small
                font.weight: browser.metro ? 590 : 550
                font.variableAxes: ({"wght": browser.metro ? 590 : 550})
                horizontalAlignment: browser.metro ? Text.AlignLeft : Text.AlignHCenter
            }
        }
    }
    component Keycap: Rectangle {
        id: cap
        property string label: ""
        implicitWidth: Math.round(capText.implicitWidth + 15 * browser.k)
        implicitHeight: Math.max(21, Math.round(25 * browser.k))
        width: implicitWidth
        height: implicitHeight
        radius: browser.squareCurve ? 3 : Math.round(7 * browser.k)
        color: browser.keycapColor
        border.width: 1
        border.color: browser.hairline
        Accessible.ignored: true
        Text {
            id: capText
            anchors.centerIn: parent
            text: cap.label
            font.family: browser.theme.family
            font.pixelSize: browser.small
            font.weight: 560
            color: browser.keycapInk
            Accessible.ignored: true
        }
    }
    component Hint: Row {
        id: hint
        property string keys: ""
        property string action: ""
        spacing: Math.round(6 * browser.k)
        Keycap { label: hint.keys }
        Label {
            text: hint.action
            font.pixelSize: browser.small
            color: browser.mutedColor
            anchors.verticalCenter: parent.verticalCenter
        }
    }

    // Fundo escurecido; clique fora fecha.
    Rectangle {
        id: scrim
        anchors.fill: parent
        gradient: Gradient {
            GradientStop { position: 0; color: Qt.alpha("#0b1020", .46) }
            GradientStop { position: 1; color: Qt.alpha("#0b1020", .72) }
        }
    }
    MouseArea {
        anchors.fill: parent
        acceptedButtons: Qt.LeftButton | Qt.RightButton
        onClicked: browser.tools.dismiss()
    }

    Item {
        id: holder
        visible: !browser.startScreen || browser.metroSearch
        z: 2
        x: browser.metroSearch ? parent.width-width : (parent.width-width)/2
        y: (parent.height-height)/2
        width: browser.panelW
        height: browser.panelH
        readonly property bool anchored: !browser.metroSearch && browser.tools.pointerOpen && browser.tools.triggerAnchor.valid
        readonly property var triggerShift: browser.tools.triggerOffsetFor(x, y, width, height, 14)
        transformOrigin: anchored ? browser.tools.originFor(x, y, width, height, Item.Center) : Item.Center
        scale: 1 - (browser.tools.pointerOpen ? 0.032 : 0.022) * browser.tools.retreat
        transform: Translate {
            x: holder.anchored ? holder.triggerShift.x * browser.tools.retreat : 0
            y: holder.anchored ? holder.triggerShift.y * browser.tools.retreat
                : (browser.tools.pointerOpen ? 16 : 10) * browser.tools.retreat
        }

        Rectangle {
            id: panel
            anchors.fill: parent
            radius: browser.metroSearch ? 0 : browser.curve
            color: browser.panelColor
            border.width: 1
            border.color: Qt.alpha(browser.accentOnPaper, browser.metro ? .46 : browser.prefs.panelTone === "glass" ? .42 : .30)

            // Absorve cliques na área vazia do painel; o direito também fecha.
            MouseArea {
                anchors.fill: parent
                acceptedButtons: Qt.LeftButton | Qt.RightButton
                onClicked: e => { if (e.button === Qt.RightButton) browser.tools.dismiss() }
            }
            Rectangle {
                anchors.top: parent.top
                anchors.horizontalCenter: parent.horizontalCenter
                width: browser.metro ? parent.width : Math.min(parent.width * .58, 560 * browser.k)
                height: Math.max(1, Math.round(2 * browser.k))
                radius: browser.metro ? 0 : height / 2
                color: browser.metro ? browser.accentOnPaper : "transparent"
                gradient: Gradient {
                    orientation: Gradient.Horizontal
                    GradientStop { position: 0; color: browser.metro ? browser.accentOnPaper : "transparent" }
                    GradientStop { position: .5; color: browser.metro ? browser.accentOnPaper : Qt.alpha(browser.accentOnPaper, .75) }
                    GradientStop { position: 1; color: browser.metro ? browser.accentOnPaper : "transparent" }
                }
            }

            Item {
                id: header
                x: browser.pad
                y: browser.headY
                width: browser.innerW
                height: browser.headH

                Rectangle {
                    id: field
                    width: Math.max(120, parent.width - toolsRow.width - browser.gap)
                    height: parent.height
                    radius: browser.subRadius
                    color: browser.fieldColor
                    border.width: 1
                    border.color: (browser.query.length
                        ? browser.accentOnPaper : browser.hairline)
                    Behavior on border.color { MotionColor { prefs:browser.prefs; token:"elementMove"; base:130; curveName:"expressiveFastEffects" } }

                    Symbol {
                        x: Math.round(17 * browser.k)
                        anchors.verticalCenter: parent.verticalCenter
                        text: "search"
                        font.pixelSize: Math.round(23 * browser.k)
                        color: browser.query.length ? browser.accentOnPaper : browser.fieldHint
                    }
                    Text {
                        id: prompt
                        x: Math.round(50 * browser.k)
                        width: Math.max(20, parent.width - x - (browser.query.length
                            ? Math.round(58 * browser.k) : Math.round(16 * browser.k)))
                        height: parent.height
                        text: browser.query.length ? browser.query : I18n.t("Buscar aplicativos")
                        color: browser.query.length ? browser.fieldInk : browser.fieldHint
                        font.family: browser.theme.family
                        font.pixelSize: browser.querySize
                        font.weight: 480
                        font.variableAxes: ({"wght": 480})
                        verticalAlignment: Text.AlignVCenter
                        elide: Text.ElideRight
                        textFormat: Text.PlainText
                        maximumLineCount: 1
                    }
                    TextMetrics {
                        id: metric
                        font: prompt.font
                        text: browser.query
                    }
                    Rectangle {
                        id: caret
                        property bool lit: true
                        x: prompt.x + Math.max(0, Math.min(metric.advanceWidth + 1, prompt.width - width))
                        anchors.verticalCenter: parent.verticalCenter
                        width: Math.max(2, Math.round(2 * browser.k))
                        height: Math.round(prompt.font.pixelSize * 1.15)
                        radius: width / 2
                        color: browser.accentOnPaper
                        visible: browser.query.length > 0 && browser.visible
                        opacity: browser.motion ? (lit ? 1 : 0) : 1
                        Timer {
                            interval: 560
                            repeat: true
                            running: browser.motion && browser.visible && browser.query.length > 0
                            onTriggered: caret.lit = !caret.lit
                        }
                    }
                    Controls.AbstractButton {
                        id: clear
                        visible: browser.query.length > 0
                        width: Math.round(30 * browser.k)
                        height: width
                        x: parent.width - width - Math.round(12 * browser.k)
                        anchors.verticalCenter: parent.verticalCenter
                        padding: 0
                        hoverEnabled: true
                        Accessible.name: I18n.t("Limpar busca")
                        onClicked: {
                            browser.query = ""
                            browser.selected = browser.matches.length ? 0 : -1
                            browser.zone = 1
                        }
                        HoverHandler { cursorShape: Qt.PointingHandCursor }
                        background: Rectangle {
                            radius: browser.squareCurve ? browser.subRadius : width / 2
                            color: clear.hovered ? browser.hoverColor : "transparent"
                            border.width: clear.activeFocus || clear.visualFocus ? 2 : 0
                            border.color: browser.accentOnPaper
                        }
                        contentItem: Item {
                            Symbol {
                                anchors.centerIn: parent
                                text: "close"
                                font.pixelSize: Math.round(17 * browser.k)
                                color: browser.fieldHint
                            }
                        }
                    }
                }

                Row {
                    id: toolsRow
                    anchors.right: parent.right
                    anchors.verticalCenter: parent.verticalCenter
                    height: personalize.height
                    spacing: browser.gap

                    Controls.AbstractButton {
                        id: personalize
                        width: personalizeLabel.visible ? personalizeRow.implicitWidth + Math.round(30 * browser.k) : personalize.height
                        height: Math.min(browser.headH, Math.max(36, Math.round(46 * browser.k)))
                        padding: 0
                        hoverEnabled: true
                        focusPolicy: Qt.StrongFocus
                        activeFocusOnTab: true
                        readonly property color fill: personalize.down
                            ? Qt.tint(browser.accentFill, Qt.alpha(browser.accentTextOnFill, .18))
                            : personalize.hovered ? Qt.tint(browser.accentFill, Qt.alpha(browser.accentTextOnFill, .10))
                            : browser.accentFill
                        readonly property color fore: Looks.fitAccent(browser.theme.accentText, fill, 5)
                        Accessible.name: I18n.t("Personalizar o menu")
                        onClicked: browser.tools.action("customize", true)
                        Keys.onReturnPressed: click()
                        Keys.onEnterPressed: click()
                        HoverHandler { cursorShape: Qt.PointingHandCursor }
                        Controls.ToolTip.visible: (hovered || activeFocus) && !personalizeLabel.visible
                        Controls.ToolTip.delay: 500
                        Controls.ToolTip.text: I18n.t("Personalizar o menu")
                        background: Rectangle {
                            radius: browser.squareCurve ? browser.subRadius : height / 2
                            color: personalize.fill
                            border.width: personalize.activeFocus || personalize.visualFocus ? 2 : 0
                            border.color: personalize.fore
                            Behavior on color { MotionColor { prefs:browser.prefs; token:"elementMove"; base:120; curveName:"expressiveFastEffects" } }
                        }
                        contentItem: Item {
                            Row {
                                id: personalizeRow
                                anchors.centerIn: parent
                                spacing: Math.round(8 * browser.k)
                                Symbol {
                                    text: "palette"
                                    color: personalize.fore
                                    font.pixelSize: Math.round(19 * browser.k)
                                }
                                Label {
                                    id: personalizeLabel
                                    text: I18n.t("Personalizar")
                                    color: personalize.fore
                                    font.pixelSize: browser.body
                                    font.weight: 570
                                    font.variableAxes: ({"wght": 570})
                                    visible: browser.panelW > 574
                                }
                            }
                        }
                    }
                    Controls.AbstractButton {
                        id: close
                        width: personalize.height
                        height: personalize.height
                        padding: 0
                        hoverEnabled: true
                        focusPolicy: Qt.StrongFocus
                        activeFocusOnTab: true
                        readonly property color fill: close.down ? Qt.tint(browser.chipColor, Qt.alpha(browser.textColor, .12))
                            : close.hovered ? browser.hoverColor : browser.chipColor
                        readonly property color fore: Looks.fitAccent(browser.textColor, fill, 5.5)
                        Accessible.name: I18n.t("Fechar o seletor de aplicativos")
                        onClicked: browser.metroSearch ? browser.dismissOrReset() : browser.tools.dismiss()
                        Keys.onReturnPressed: click()
                        Keys.onEnterPressed: click()
                        HoverHandler { cursorShape: Qt.PointingHandCursor }
                        background: Rectangle {
                            radius: browser.squareCurve ? browser.subRadius : height / 2
                            color: close.fill
                            border.width: close.activeFocus || close.visualFocus ? 2 : 0
                            border.color: browser.accentOnPaper
                            Behavior on color { MotionColor { prefs:browser.prefs; token:"elementMove"; base:120; curveName:"expressiveFastEffects" } }
                        }
                        contentItem: Item {
                            Symbol {
                                anchors.centerIn: parent
                                text: "close"
                                font.pixelSize: Math.round(21 * browser.k)
                                color: close.fore
                            }
                        }
                    }
                }
            }

            Item {
                id: favoritesBlock
                x: browser.pad
                y: browser.favY
                width: browser.innerW
                height: browser.favoriteBlock
                visible: browser.favorites.length > 0

                Label {
                    id: favTitle
                    height: browser.favLabelH
                    text: I18n.t("Favoritos")
                    color: browser.zone === 0 ? browser.accentOnPaper : browser.mutedColor
                    font.pixelSize: browser.small
                    font.weight: 620
                    font.variableAxes: ({"wght": 620})
                    font.letterSpacing: .6
                }
                Label {
                    x: favTitle.implicitWidth + browser.gap
                    height: browser.favLabelH
                    width: Math.max(0, parent.width - x)
                    text: {
                        const index = browser.hoveredFavorite >= 0 ? browser.hoveredFavorite
                            : browser.zone === 0 ? browser.favorite : -1
                        return browser.gridLabels && index >= 0 && browser.favorites[index] ? browser.favorites[index].name : ""
                    }
                    color: browser.textColor
                    font.pixelSize: browser.small
                }

                Row {
                    visible: !browser.gridMode
                    y: browser.favLabelH + Math.round(6 * browser.k)
                    width: browser.innerW
                    clip: true
                    spacing: browser.gap
                    Repeater {
                        model: browser.visible && !browser.gridMode ? browser.favorites : []
                        delegate: FavoriteKey {}
                    }
                }
                Row {
                    visible: browser.gridMode
                    y: browser.favLabelH + Math.round(6 * browser.k)
                    width: browser.innerW
                    clip: true
                    spacing: browser.favGap
                    Repeater {
                        model: browser.visible && browser.gridMode && !browser.startScreen ? browser.favorites : []
                        delegate: FavoriteTile {}
                    }
                }
            }

            Rectangle {
                x: browser.pad
                y: browser.sectionY - Math.round(browser.gap / 2)
                width: browser.innerW
                height: 1
                color: browser.hairline
                visible: browser.favorites.length > 0
            }

            Item {
                id: appsHeader
                x: browser.pad
                y: browser.sectionY
                width: browser.innerW
                height: browser.appHeadH

                Label {
                    height: parent.height
                    text: browser.query.length ? I18n.t("Resultados") : I18n.t("Aplicativos")
                    color: browser.mutedColor
                    font.pixelSize: browser.small
                    font.weight: 620
                    font.variableAxes: ({"wght": 620})
                    font.letterSpacing: .6
                }
            }

            Rectangle {
                id: errorBanner
                visible: browser.errorText.length > 0
                x: browser.pad
                y: browser.sectionY + browser.appHeadH + Math.round(4 * browser.k)
                width: browser.innerW
                height: browser.bannerRowH
                radius: browser.squareCurve ? browser.subRadius : Math.round(13 * Math.max(.9, browser.k))
                color: browser.errorBg
                border.width: 1
                border.color: Qt.alpha(browser.dangerColor, .28)
                Symbol {
                    id: errorGlyph
                    x: Math.round(13 * browser.k)
                    anchors.verticalCenter: parent.verticalCenter
                    text: "info"
                    color: browser.errorInk
                    font.pixelSize: Math.round(18 * browser.k)
                }
                Label {
                    x: errorGlyph.x + errorGlyph.width + Math.round(10 * browser.k)
                    width: Math.max(0, parent.width - x - Math.round(14 * browser.k))
                    anchors.verticalCenter: parent.verticalCenter
                    text: browser.errorText
                    color: browser.errorInk
                    font.pixelSize: browser.small
                }
            }

            LauncherGrid {
                id: resultsGrid
                x: browser.pad
                y: browser.listY
                width: browser.innerW + gap
                height: browser.listH
                prefs: browser.prefs
                columns: browser.gridMode ? browser.columns : 1
                gap: browser.gridMode ? browser.gridGap : 0
                rowHeight: browser.gridMode ? browser.cellH : browser.rowH
                model: holder.visible ? browser.matches : []
                currentIndex: browser.selected
                delegate: browser.gridMode ? gridTile : listRow
                Component { id: gridTile; AppTile {} }
                Component { id: listRow; AppRow {} }
            }

            Item {
                id: emptyState
                x: browser.pad
                y: browser.listY
                width: browser.innerW
                height: browser.listH
                visible: browser.matches.length === 0
                Column {
                    anchors.centerIn: parent
                    width: Math.min(parent.width - 40, 420 * browser.k)
                    spacing: Math.round(8 * browser.k)
                    Symbol {
                        anchors.horizontalCenter: parent.horizontalCenter
                        text: "search"
                        color: browser.accentOnPaper
                        font.pixelSize: Math.round(30 * browser.k)
                    }
                    Label {
                        width: parent.width
                        text: I18n.t("Nenhum aplicativo com esse nome.")
                        color: browser.textColor
                        font.pixelSize: browser.body
                        horizontalAlignment: Text.AlignHCenter
                    }
                    Label {
                        width: parent.width
                        text: I18n.t("Apague a busca ou tente outra palavra.")
                        color: browser.mutedColor
                        font.pixelSize: browser.small
                        horizontalAlignment: Text.AlignHCenter
                    }
                }
            }

            Item {
                id: footer
                x: browser.pad
                y: browser.footY
                width: browser.innerW
                height: browser.footH
                visible: browser.hints

                Row {
                    anchors.left: parent.left
                    anchors.verticalCenter: parent.verticalCenter
                    spacing: Math.round(13 * browser.k)
                    Hint { keys: "Enter"; action: browser.matches[browser.selected]?.kind==="copy"?I18n.t("copiar"):I18n.t("abrir") }
                    Hint {
                        keys: "Tab"; action: I18n.t("favoritos")
                        visible: browser.innerW > 560 && browser.favorites.length > 0
                    }
                    Hint {
                        keys: "↑↓"; action: I18n.t("navegar")
                        visible: browser.innerW > 470
                    }
                    Hint {
                        keys: "Ctrl+,"; action: I18n.t("personalizar")
                        visible: browser.innerW > 700
                    }
                    Hint { keys: "Esc"; action: I18n.t("fechar") }
                }
                Symbol {
                    anchors.right: parent.right
                    anchors.verticalCenter: parent.verticalCenter
                    text: browser.gridMode ? "grid_view" : "view_agenda"
                    color: browser.mutedColor
                    font.pixelSize: Math.round(18 * browser.k)
                }
            }
        }
    }

    Loader {
        id: metroPane
        anchors.fill:parent
        active:browser.startScreen
        enabled:!browser.metroSearch
        sourceComponent:MetroStart { browser:metroPane.browserRoot }
        readonly property var browserRoot: browser
    }
    MouseArea {
        visible:browser.metroSearch; anchors.fill:parent
        acceptedButtons:Qt.LeftButton | Qt.RightButton
        onClicked:browser.dismissOrReset()
        Rectangle { anchors.fill:parent; color:"#55000000" }
    }
    // A roda rola a grade/lista; nos favoritos gira a faixa sem perder o foco.
    WheelHandler {
        enabled: holder.visible
        acceptedDevices: PointerDevice.Mouse | PointerDevice.TouchPad
        onWheel: event => {
            if (resultsGrid && resultsGrid.contains(resultsGrid.mapFromItem(browser, event.x, event.y))) {
                event.accepted = true
                return
            }
            if (favoritesBlock.visible && browser.favorites.length > 1
                    && favoritesBlock.contains(favoritesBlock.mapFromItem(browser, event.x, event.y))) {
                const dy = event.angleDelta.y || event.pixelDelta.y || event.angleDelta.x || event.pixelDelta.x
                if (!dy) { event.accepted = true; return }
                if ((dy > 0 && browser.wheelAccum < 0) || (dy < 0 && browser.wheelAccum > 0))
                    browser.wheelAccum = 0
                browser.wheelAccum += dy
                if (Math.abs(browser.wheelAccum) >= 60) {
                    const direction = browser.wheelAccum < 0 ? 1 : -1
                    browser.wheelAccum = 0
                    browser.stepFavorite(direction)
                }
                event.accepted = true
                return
            }
            const px = event.pixelDelta.y !== 0 ? -event.pixelDelta.y
                : (-event.angleDelta.y / 120) * Math.max(48, browser.gridMode ? browser.cellH * 0.75 : browser.rowH * 2)
            if (px && resultsGrid) resultsGrid.scrollBy(px, !!event.pixelDelta.y)
            event.accepted = true
        }
    }
}
