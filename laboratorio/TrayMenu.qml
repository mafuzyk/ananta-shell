pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Controls as Controls
import QtQuick.Effects
import Quickshell
import Quickshell.Hyprland
import "Looks.js" as Looks
import "Motion.js" as Motion
import "TrayOrder.js" as TrayOrder

// The same menu content and navigation stack work on both compositors.
Item {
    id: root

    required property var host
    required property var theme
    property var barWindow: null
    property Item anchorItem: null
    property var menuHandle: null
    property string title: ""
    property string iconSource: ""
    property string edge: "top"
    property bool monochrome: false

    signal dismissed(bool restoreFocus)

    readonly property string family: theme && theme.family ? String(theme.family) : ""
    readonly property string symbolFamily: theme && theme.symbolFamily ? String(theme.symbolFamily) : ""
    readonly property color panel: Qt.alpha(Looks.popupSurface(theme), 0.985)
    readonly property color ink: Looks.fitAccent(theme?.ink || "#f4f6fb", root.panel, 7)
    readonly property color accent: Looks.fitAccent(theme?.accent || "#8ab4f8", root.panel)
    readonly property color accentText: Looks.fitAccent(theme?.accentText || "#0d1b2a", accent)
    readonly property color stroke: Qt.alpha(ink, 0.16)
    readonly property color divider: Qt.alpha(ink, 0.11)
    readonly property color glyph: Qt.alpha(ink, 0.82)
    readonly property real outerRadius: Math.min(22, Math.max(12, Math.round((theme?.curve || 24) * 0.65)))
    readonly property real innerRadius: Math.max(8, outerRadius - 6)
    readonly property bool animated: host?.profile?.motion !== false && theme?.animate !== false
    readonly property bool hyprlandGrab: host?.compositor?.backend === "hyprland" || host?.hyprlandDaily === true
    property bool fromKeyboard: false
    property bool keyboardMode: fromKeyboard
    property real reveal: 1
    onAnimatedChanged: if (!animated && enterMenu.running) enterMenu.complete()
    MotionNumber {
        id: enterMenu
        target: root
        property: "reveal"
        prefs: root.host?.profile
        token: "elementMove"
        base: 135
        curveName: "expressiveFastEffects"
        from: 0
        to: 1
    }

    // DBusMenu children only live while their parent opener is referenced.
    QsMenuOpener { id: baseMenu; menu: root.menuHandle }
    Component { id: childMenu; QsMenuOpener {} }
    property var history: []
    readonly property var opener: history.length ? history[history.length - 1].opener : baseMenu
    readonly property string submenuTitle: history.length ? String(opener?.menu?.text || "") : ""
    property var selection: null
    readonly property int selected: selection ? entries.indexOf(selection) : -1
    readonly property int headerHeight: 40
    readonly property int rowHeight: 36
    readonly property int separatorHeight: 9
    readonly property var entries: {
        const out = []
        for (const item of opener?.children?.values || []) {
            if (!item || (item.isSeparator && (!out.length || out[out.length - 1].isSeparator))) continue
            out.push(item)
        }
        if (out.length && out[out.length - 1].isSeparator) out.pop()
        return out
    }
    readonly property bool hasCheckable: entries.some(item => !item.isSeparator &&
        item.buttonType !== QsMenuButtonType.None)
    readonly property bool hasIcons: entries.some(item => !item.isSeparator &&
        String(item.icon || "").length > 0)
    readonly property bool hasSubmenu: entries.some(item => !item.isSeparator && item.hasChildren === true)
    readonly property string emptyText: I18n.t("Nenhuma ação disponível.")
    readonly property string headerText: history.length ? I18n.t("Voltar") : (title || I18n.t("Aplicativo"))
    readonly property bool hasHeaderIcon: !history.length && !!root.iconSource
    readonly property bool twoColumns: hasCheckable && hasIcons && entries.some(item =>
        !item.isSeparator && item.buttonType !== QsMenuButtonType.None && !!item.icon)
    readonly property int leadingWidth: twoColumns ? 56 : hasCheckable || hasIcons ? 28 : 0
    readonly property int rowPadding: 20 + leadingWidth + (hasSubmenu ? 24 : 0)
    readonly property int labelWidth: {
        let width = 0
        for (const item of entries)
            if (!item.isSeparator) width = Math.max(width, labelMeasure.advanceWidth(item.text))
        return Math.ceil(width)
    }
    readonly property int headerWidth: 20 + (hasHeaderIcon || history.length ? 28 : 0)
        + Math.ceil(titleMeasure.advanceWidth(headerText))
        + (history.length ? 12 + Math.ceil(labelMeasure.advanceWidth(submenuTitle)) : 0)
    readonly property bool vertical: edge === "left" || edge === "right"
    readonly property int gap: 6
    // Use the tray's output even when a panel last opened on another monitor.
    function inset(side: string): int {
        const reserved = host?.profile?.spaceAt?.(side, barWindow?.screen) || 0
        const depth = side === edge ? (vertical ? barWindow?.width : barWindow?.height) : 0
        return Math.max(reserved, depth || 0) + gap
    }
    readonly property int leftInset: inset("left")
    readonly property int topInset: inset("top")
    readonly property int rightInset: inset("right")
    readonly property int bottomInset: inset("bottom")
    readonly property int freeWidth: (barWindow?.screen?.width || 1920) - leftInset - rightInset
    readonly property int freeHeight: (barWindow?.screen?.height || 1080) - topInset - bottomInset
    readonly property int innerWidth: Math.min(340, Math.max(120, freeWidth - 12),
        Math.max(196, rowPadding + labelWidth, headerWidth, entries.length ? 0 : Math.ceil(labelMeasure.advanceWidth(emptyText)) + 20))
    readonly property int rowTextWidth: Math.max(1, innerWidth - rowPadding)
    readonly property int rowsHeight: entries.reduce((sum, item) => sum + (item.isSeparator ? separatorHeight : rowHeight), 0)
    readonly property int maxRows: Math.max(1, Math.min(14, Math.floor((freeHeight - headerHeight - separatorHeight - 12) / rowHeight)))
    readonly property point center: anchorItem ? anchorItem.mapToItem(null, anchorItem.width / 2, anchorItem.height / 2) : Qt.point(0, 0)
    readonly property int awayEdge: edge === "bottom" ? Edges.Top :
        edge === "left" ? Edges.Right :
        edge === "right" ? Edges.Left : Edges.Bottom

    function tooltip(value: string): string {
        return Controls.ToolTip.toolTip.contentItem?.textFormat === Text.PlainText ? value : TrayOrder.escapeTooltip(value)
    }
    function syncSelection(): void {
        if (!root.menuHandle || !root.visible) return
        if (root.history.length && !root.opener?.menu) {
            root.back()
            return
        }
        if (root.selected >= 0 && root.isSelectable(root.selection)) return
        if (root.keyboardMode) root.selectEdge(false)
        else root.selection = null
    }
    function isSelectable(item): bool {
        return !!item && !item.isSeparator && item.enabled !== false
    }
    function selectEdge(fromEnd): void {
        const list = root.entries
        for (let step = 0; step < list.length; ++step) {
            const index = fromEnd ? list.length - 1 - step : step
            if (root.isSelectable(list[index])) {
                root.selection = list[index]
                return
            }
        }
        root.selection = null
    }
    function move(delta): void {
        const list = root.entries
        if (!list.length) return
        root.keyboardMode = true
        if (root.selected < 0 || root.selected >= list.length) {
            root.selectEdge(delta < 0)
            return
        }
        for (let step = 1; step <= list.length; ++step) {
            const index = (root.selected + delta * step % list.length + list.length) % list.length
            if (root.isSelectable(list[index])) {
                root.selection = list[index]
                return
            }
        }
    }
    function push(entry): void {
        if (!root.isSelectable(entry) || !entry.hasChildren) return
        const child = childMenu.createObject(root, {menu: entry})
        if (!child) return
        root.selection = null
        root.history = root.history.concat([{opener: child, parent: entry}])
        actions.positionViewAtBeginning()
        Qt.callLater(root.syncSelection)
    }
    function back(): void {
        if (!root.history.length) {
            root.dismissed(true)
            return
        }
        const last = root.history[root.history.length - 1]
        root.history = root.history.slice(0, -1)
        root.selection = last.parent
        last.opener.destroy()
        Qt.callLater(root.syncSelection)
    }
    function activate(entry, viaKey): void {
        if (!root.isSelectable(entry)) return
        if (entry.hasChildren) {
            root.push(entry)
            return
        }
        entry.triggered()
        root.dismissed(viaKey === true)
    }
    function handleKey(event): bool {
        switch (event.key) {
        case Qt.Key_Up:
            root.move(-1); return true
        case Qt.Key_Down:
        case Qt.Key_Tab:
            root.move(event.modifiers & Qt.ShiftModifier ? -1 : 1); return true
        case Qt.Key_Backtab:
            root.move(-1); return true
        case Qt.Key_Home:
            root.keyboardMode = true; root.selectEdge(false); return true
        case Qt.Key_End:
            root.keyboardMode = true; root.selectEdge(true); return true
        case Qt.Key_Return:
        case Qt.Key_Enter:
        case Qt.Key_Space:
            root.keyboardMode = true
            if (root.selected >= 0) root.activate(root.selection, true)
            else root.selectEdge(false)
            return true
        case Qt.Key_Right:
            if (root.selected >= 0 && root.entries[root.selected]?.hasChildren) {
                root.keyboardMode = true
                root.push(root.selection)
            }
            return true
        case Qt.Key_Left:
        case Qt.Key_Backspace:
            root.keyboardMode = true; root.back()
            return true
        case Qt.Key_Escape:
            root.dismissed(true); return true
        default:
            return false
        }
    }
    function resolveIcon(icon): string {
        const value = String(icon || "").trim()
        if (!value) return ""
        if (value.startsWith("image://")) return value
        if (value.startsWith("/")) {
            return root.host && root.host.fileUrl ? String(root.host.fileUrl(value) || "") : "file://" + value
        }
        if (value.startsWith("file://") || value.startsWith("data:")) return value
        if (root.host && root.host.iconUrl) {
            const direct = String(root.host.iconUrl(value) || "")
            if (direct) return direct
        }
        if (root.host && root.host.appIconUrl) {
            const app = String(root.host.appIconUrl(value) || "")
            if (app) return app
        }
        return String(Quickshell.iconPath(value, true) || "")
    }

    function focusMenu(): void {
        if (!visible || !menuHandle || !input.parent) return
        input.forceActiveFocus()
        syncSelection()
    }
    onEntriesChanged: Qt.callLater(root.syncSelection)
    implicitWidth: plate.implicitWidth
    implicitHeight: plate.implicitHeight
    readonly property int menuX: edge === "left" ? leftInset : edge === "right" ? leftInset + freeWidth - width :
        Math.round(Math.max(leftInset, Math.min(center.x - width / 2, leftInset + freeWidth - width)))
    readonly property int menuY: edge === "top" ? topInset : edge === "bottom" ? topInset + freeHeight - height :
        Math.round(Math.max(topInset, Math.min(center.y - height / 2, topInset + freeHeight - height)))

    Loader {
        id: surface
        active: !!root.menuHandle && !!root.barWindow
        // Defer the Wayland-only type. Editors and offscreen previews can
        // instantiate the bar even when no layer-shell backend is loaded.
        Component.onCompleted: {
            if (root.hyprlandGrab) sourceComponent = popup
            else setSource("TrayMenuLayer.qml", {menu: root})
        }
        onLoaded: {
            if (root.animated) enterMenu.start()
            Qt.callLater(root.focusMenu)
        }
    }
    Component {
        id: popup
        PopupWindow {
            id: window
            visible: true
            color: "transparent"
            implicitWidth: root.width
            implicitHeight: root.height
            onClosed: root.dismissed(false)
            anchor {
                window: root.barWindow
                rect.x: root.vertical ? (root.edge === "right" ? root.barWindow.width - root.rightInset : root.menuX)
                                      : root.menuX + Math.floor(root.width / 2)
                rect.y: root.vertical ? root.menuY + Math.floor(root.height / 2)
                                      : (root.edge === "bottom" ? root.barWindow.height - root.bottomInset : root.menuY)
                rect.width: 1
                rect.height: 1
                edges: root.awayEdge
                gravity: root.awayEdge
                adjustment: PopupAdjustment.Slide
            }
            HyprlandFocusGrab {
                active: window.visible
                windows: [window]
                onCleared: if (window.visible) root.dismissed(false)
            }
        }
    }
    FontMetrics {
        id: labelMeasure
        font.family: root.family
        font.pixelSize: 14
        font.weight: 500
        font.variableAxes: ({"wght": 500})
    }
    FontMetrics {
        id: titleMeasure
        font.family: root.family
        font.pixelSize: 14
        font.weight: 650
        font.variableAxes: ({"wght": 650})
    }

    FocusScope {
        id: input
        parent: surface.item?.contentItem ?? null
        x: root.hyprlandGrab ? 0 : root.menuX
        y: root.hyprlandGrab ? 0 : root.menuY
        width: root.width
        height: root.height
        focus: true
        Keys.onPressed: event => {
            if (root.handleKey(event)) event.accepted = true
        }

        MouseArea {
            anchors.fill: parent
            acceptedButtons: Qt.AllButtons
        }
        Rectangle {
            id: plate
            anchors.centerIn: parent
            implicitWidth: root.innerWidth + 12
            implicitHeight: content.implicitHeight + 12
            transformOrigin: root.edge === "top" ? Item.Top : root.edge === "bottom" ? Item.Bottom :
                             root.edge === "left" ? Item.Left : Item.Right
            scale: 0.98 + 0.02 * root.reveal
            opacity: root.reveal
            transform: Translate {
                x: root.edge === "left" ? -6 * (1 - root.reveal) : root.edge === "right" ? 6 * (1 - root.reveal) : 0
                y: root.edge === "top" ? -6 * (1 - root.reveal) : root.edge === "bottom" ? 6 * (1 - root.reveal) : 0
            }
            radius: root.outerRadius
            color: root.panel
            border.width: 1
            border.color: root.stroke
            Accessible.role: Accessible.PopupMenu
            Accessible.name: root.title || I18n.t("Menu")

            Column {
                id: content
                x: 6
                y: 6
                width: root.innerWidth
                spacing: 0

                // App header (top level) or back row (inside a submenu).
                Item {
                    width: content.width
                    height: root.headerHeight
                    Accessible.role: root.history.length ? Accessible.MenuItem : Accessible.StaticText
                    Accessible.name: root.headerText
                    Accessible.onPressAction: if (root.history.length) root.back()
                    Controls.ToolTip.visible: headerHover.hovered && (headLabel.truncated || subLabel.truncated)
                    Controls.ToolTip.text: root.tooltip(root.submenuTitle || root.headerText)
                    Controls.ToolTip.delay: 550
                    HoverHandler { id: headerHover }

                    Rectangle {
                        visible: root.history.length > 0
                        anchors.fill: parent
                        anchors.margins: 0
                        radius: root.innerRadius
                        color: backArea.pressed ? Qt.alpha(root.accent, 0.26) :
                            backArea.containsMouse ? Qt.alpha(root.ink, 0.075) : "transparent"
                        Behavior on color {
                            enabled: root.animated
                            MotionColor { prefs: root.host?.profile; token: "elementMove"; base: 90; curveName: "expressiveFastEffects" }
                        }
                    }
                    Row {
                        anchors.left: parent.left
                        anchors.leftMargin: 10
                        anchors.right: parent.right
                        anchors.rightMargin: 10
                        anchors.verticalCenter: parent.verticalCenter
                        spacing: 0

                        Item {
                            visible: root.hasHeaderIcon
                            width: root.hasHeaderIcon ? 28 : 0
                            height: 20

                            Image {
                                id: headerIcon
                                anchors.left: parent.left
                                anchors.verticalCenter: parent.verticalCenter
                                width: 18
                                height: 18
                                source: root.hasHeaderIcon ? root.iconSource : ""
                                sourceSize: Qt.size(36, 36)
                                fillMode: Image.PreserveAspectFit
                                asynchronous: true
                                smooth: true
                                visible: status === Image.Ready && !root.monochrome
                            }
                            MultiEffect {
                                anchors.fill: headerIcon
                                source: headerIcon
                                visible: root.monochrome && headerIcon.status === Image.Ready
                                colorization: 1.0
                                colorizationColor: root.ink
                                autoPaddingEnabled: false
                            }
                        }
                        Item {
                            visible: root.history.length > 0
                            width: root.history.length > 0 ? 28 : 0
                            height: 20
                            Text {
                                anchors.centerIn: parent
                                text: root.symbolFamily ? "chevron_left" : "‹"
                                color: root.glyph
                                font.family: root.symbolFamily
                                font.pixelSize: 18
                                font.features: ({"liga": 1})
                                textFormat: Text.PlainText
                                Accessible.ignored: true
                            }
                        }
                        Text {
                            id: headLabel
                            width: root.history.length ? Math.ceil(titleMeasure.advanceWidth(text)) :
                                content.width - 20 - (root.hasHeaderIcon ? 28 : 0)
                            text: root.headerText
                            color: root.ink
                            textFormat: Text.PlainText
                            elide: Text.ElideRight
                            maximumLineCount: 1
                            verticalAlignment: Text.AlignVCenter
                            font.family: root.family
                            font.pixelSize: 14
                            font.weight: root.history.length > 0 ? 550 : 650
                            font.variableAxes: ({"wght": root.history.length > 0 ? 550 : 650})
                            font.preferShaping: true
                        }
                        Text {
                            id: subLabel
                            visible: root.history.length > 0 && root.submenuTitle.length > 0
                            width: visible ? Math.max(1, content.width - 48 - headLabel.width) : 0
                            leftPadding: 12
                            text: root.submenuTitle
                            color: Qt.alpha(root.ink, 0.78)
                            textFormat: Text.PlainText
                            elide: Text.ElideRight
                            maximumLineCount: 1
                            horizontalAlignment: Text.AlignRight
                            verticalAlignment: Text.AlignVCenter
                            font.family: root.family
                            font.pixelSize: 13
                            font.weight: 500
                            font.variableAxes: ({"wght": 500})
                            font.preferShaping: true
                        }
                    }

                    MouseArea {
                        id: backArea
                        visible: root.history.length > 0
                        anchors.fill: parent
                        hoverEnabled: true
                        acceptedButtons: Qt.LeftButton
                        onClicked: root.back()
                    }
                }

                Item {
                    width: content.width
                    visible: root.entries.length > 0
                    height: visible ? root.separatorHeight : 0
                    Rectangle {
                        anchors.centerIn: parent
                        width: Math.max(0, parent.width - 16)
                        height: 1
                        color: root.divider
                    }
                }

                ListView {
                    id: actions
                    objectName: "tray-actions"
                    width: content.width
                    height: Math.min(root.rowsHeight, root.maxRows * root.rowHeight)
                    // Disabled buttons don't receive hover. Track the list instead
                    // so their elided labels remain readable with the pointer.
                    HoverHandler {
                        id: pointer
                        parent: actions
                        property point last: Qt.point(-1, -1)
                        onPointChanged: {
                            // Relayout (a submenu or End) can put a different
                            // row under a stationary cursor. Keep the key target.
                            const p = point.scenePosition
                            if (last.x >= 0 && (p.x !== last.x || p.y !== last.y)) {
                                root.keyboardMode = false
                                actions.selectHovered()
                            }
                            last = p
                        }
                    }
                    readonly property int hoverIndex: pointer.hovered
                        ? indexAt(pointer.point.position.x + contentX, pointer.point.position.y + contentY) : -1
                    function selectHovered(): void {
                        const item = root.entries[hoverIndex]
                        root.selection = root.isSelectable(item) ? item : null
                    }
                    onHoverIndexChanged: if (!root.keyboardMode) selectHovered()
                    clip: true
                    boundsBehavior: Flickable.StopAtBounds
                    keyNavigationEnabled: false
                    currentIndex: root.keyboardMode ? root.selected : -1
                    highlightMoveDuration: 0
                    highlightResizeDuration: 0
                    Controls.ScrollBar.vertical: Controls.ScrollBar {
                        width: 5
                        policy: root.rowsHeight > actions.height ? Controls.ScrollBar.AlwaysOn : Controls.ScrollBar.AlwaysOff
                    }
                    model: root.entries
                    delegate: Controls.AbstractButton {
                        id: row
                        required property var modelData
                        required property int index
                        readonly property bool sep: !!modelData.isSeparator
                        readonly property bool enabledItem: !sep && modelData.enabled !== false
                        readonly property bool submenu: !sep && modelData.hasChildren === true
                        readonly property int buttonKind: sep ? QsMenuButtonType.None : modelData.buttonType
                        readonly property bool isChecked: !sep && modelData.checkState === Qt.Checked
                        readonly property bool isPartial: !sep && modelData.checkState === Qt.PartiallyChecked
                        readonly property bool activeRow: root.selected === index && enabledItem
                        readonly property string labelText: sep ? "" : String(modelData.text || "")
                        readonly property string iconUrl: sep ? "" : root.resolveIcon(modelData.icon)
                        readonly property bool showIcon: !sep && iconUrl.length > 0

                        width: content.width
                        height: sep ? root.separatorHeight : root.rowHeight
                        enabled: enabledItem
                        Accessible.ignored: sep
                        Accessible.focused: root.keyboardMode && activeRow
                        hoverEnabled: false
                        focusPolicy: Qt.NoFocus
                        Accessible.role: Accessible.MenuItem
                        Accessible.name: labelText
                        Accessible.checkable: !sep && buttonKind !== QsMenuButtonType.None
                        Accessible.checked: isChecked

                        onClicked: root.activate(row.modelData, false)

                        background: Rectangle {
                            anchors.fill: parent
                            radius: root.innerRadius
                            color: row.sep || !row.enabledItem ? "transparent" :
                                row.down ? Qt.alpha(root.accent, 0.20) :
                                row.activeRow ? (root.keyboardMode ? Qt.alpha(root.accent, 0.14) : Qt.alpha(root.ink, 0.075)) :
                                "transparent"
                            border.width: row.activeRow && root.keyboardMode ? 2 : 0
                            border.color: root.accent
                            Behavior on color {
                                enabled: root.animated
                                MotionColor { prefs: root.host?.profile; token: "elementMove"; base: 90; curveName: "expressiveFastEffects" }
                            }
                        }
                        contentItem: Item {
                            Rectangle {
                                visible: row.sep
                                anchors.centerIn: parent
                                width: Math.max(0, parent.width - 16)
                                height: 1
                                color: root.divider
                            }
                            Row {
                                visible: !row.sep
                                anchors.left: parent.left
                                anchors.right: parent.right
                                anchors.leftMargin: 10
                                anchors.rightMargin: 10
                                anchors.verticalCenter: parent.verticalCenter
                                spacing: 0
                                opacity: row.enabledItem ? 1 : 0.60

                                Item {
                                    width: root.leadingWidth
                                    height: 20
                                    visible: width > 0
                                    Rectangle {
                                        visible: row.buttonKind === QsMenuButtonType.RadioButton ||
                                            row.buttonKind === QsMenuButtonType.CheckBox
                                        anchors.verticalCenter: parent.verticalCenter
                                        x: 1
                                        width: 16
                                        height: 16
                                        radius: row.buttonKind === QsMenuButtonType.RadioButton ? 8 : 4
                                        border.width: 1
                                        border.color: row.isChecked || row.isPartial ? root.accent : Qt.alpha(root.ink, 0.68)
                                        color: row.buttonKind === QsMenuButtonType.CheckBox && (row.isChecked || row.isPartial)
                                            ? root.accent : "transparent"
                                        Text {
                                            anchors.centerIn: parent
                                            visible: row.buttonKind === QsMenuButtonType.CheckBox && (row.isChecked || row.isPartial)
                                            text: row.isPartial ? "−" : "✓"
                                            color: root.accentText
                                            font.pixelSize: 13
                                            font.weight: 700
                                            Accessible.ignored: true
                                        }
                                        Rectangle {
                                            visible: row.buttonKind === QsMenuButtonType.RadioButton && row.isChecked
                                            anchors.centerIn: parent
                                            width: 8; height: 8; radius: 4
                                            color: root.accent
                                        }
                                    }
                                    Image {
                                        id: itemIcon
                                        x: root.twoColumns ? 28 : 0
                                        anchors.verticalCenter: parent.verticalCenter
                                        width: 18
                                        height: 18
                                        source: row.showIcon ? row.iconUrl : ""
                                        sourceSize: Qt.size(36, 36)
                                        fillMode: Image.PreserveAspectFit
                                        asynchronous: true
                                        smooth: true
                                        visible: row.showIcon && status === Image.Ready && !root.monochrome
                                    }
                                    MultiEffect {
                                        anchors.fill: itemIcon
                                        source: itemIcon
                                        visible: row.showIcon && root.monochrome && itemIcon.status === Image.Ready
                                        colorization: 1.0
                                        colorizationColor: root.ink
                                        autoPaddingEnabled: false
                                    }
                                }
                                Text {
                                    id: label
                                    width: root.rowTextWidth
                                    height: 20
                                    text: row.labelText
                                    color: root.ink
                                    textFormat: Text.PlainText
                                    elide: Text.ElideRight
                                    maximumLineCount: 1
                                    verticalAlignment: Text.AlignVCenter
                                    font.family: root.family
                                    font.pixelSize: 14
                                    font.weight: 500
                                    font.variableAxes: ({"wght": 500})
                                    font.preferShaping: true
                                    Controls.ToolTip.visible: label.truncated && (root.keyboardMode ? row.activeRow : actions.hoverIndex === row.index)
                                    Controls.ToolTip.delay: 550
                                    Controls.ToolTip.text: root.tooltip(row.labelText)
                                }
                                Item {
                                    visible: root.hasSubmenu
                                    width: root.hasSubmenu ? 24 : 0
                                    height: 20
                                    Text {
                                        anchors.right: parent.right
                                        anchors.verticalCenter: parent.verticalCenter
                                        visible: row.submenu
                                        text: root.symbolFamily ? "chevron_right" : "›"
                                        color: root.glyph
                                        font.family: root.symbolFamily
                                        font.pixelSize: 18
                                        font.features: ({"liga": 1})
                                        textFormat: Text.PlainText
                                        Accessible.ignored: true
                                    }
                                }
                            }
                        }
                    }
                }

                Item {
                    visible: root.entries.length === 0
                    width: content.width
                    height: visible ? 40 : 0
                    Text {
                        anchors.left: parent.left
                        anchors.leftMargin: 10
                        anchors.verticalCenter: parent.verticalCenter
                        text: root.emptyText
                        color: Qt.alpha(root.ink, 0.62)
                        textFormat: Text.PlainText
                        elide: Text.ElideRight
                        font.family: root.family
                        font.pixelSize: 14
                        font.weight: 500
                        font.variableAxes: ({"wght": 500})
                        font.preferShaping: true
                    }
                }
            }
        }
    }
}
