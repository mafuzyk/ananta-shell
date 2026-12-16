pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Controls as Controls
import QtQuick.Effects
import Quickshell
import Quickshell.Services.SystemTray
import "TrayOrder.js" as TrayOrder

// Bandeja de aplicativos no estilo Noctalia/Dux, sem depender de widgets Qt.
//
// Contrato com o chamador:
// - host.compositor: SessionContext (identityValid, role, backend,
//   hyprlandDesktop, canUseJay). host.guard: SessionGuard (locked, secure).
// - host.profile.motion: false desliga as transições curtas.
// - theme.family e theme.symbolFamily são usados apenas para texto e glifos.
// - Os ids de pinned/hidden são os ids do StatusNotifierItem. Arrays novos
//   disparam a reordenação; não mutar a mesma referência no lugar.
// - edge: "top", "bottom", "left" ou "right". Sem ele, a borda é deduzida de
//   vertical (esquerda no vertical, topo no horizontal).
// - limit: ícones mostrados antes do controle de overflow (1..12).
// - expanded: estado transitório do overflow. O controle mostra todos os
//   itens e depois recolhe, sem descartar nenhum.
// - enableHyprland: opt-in explícito do modo "managed" (Jay/Hyprland). O
//   serviço só é criado em desktop verificado e com papel "managed"; nunca no
//   editor, laboratório, anexado comum ou bloqueado. O modo diário opt-in usa
//   host.hyprlandDaily + host.dailyTray e é decidido por TrayOrder.serviceAllowed().
//   O Loader interno inicia com o módulo visível mesmo sem itens.
// - O menu temático compartilha a mesma lista entre o popup no Hyprland
//   e a camada temporária de entrada no Jay.
//
// O Loader interno é a única referência a SystemTray. Se o módulo não estiver
// disponível, o item fica vazio e não ocupa espaço. O singleton do Quickshell
// não é destruído depois da primeira leitura; a guarda acima impede que ele
// seja criado fora da sessão permitida e as ações são recusadas ao bloquear.
Item {
    id: strip
    objectName: "tray-strip"
    required property var host
    required property var theme
    property var bar: null
    property bool vertical: false
    property string edge: ""
    property int extent: 42
    property color ink: "#f2f2f4"
    property color accent: "#7aa2f7"
    property int limit: 6
    property int iconSize: 18
    property var pinned: []
    property var hidden: []
    property bool monochrome: false
    property real density: 1
    property bool enableHyprland: false
    property bool expanded: false
    property bool menuOpen: false
    property var menuHandle: null
    property Item menuAnchor: null
    property string menuTitle: ""
    property string menuAppIcon: ""
    property bool menuKeyboard: false
    property bool closingMenu: false

    readonly property var compositor: host ? host.compositor : null
    readonly property var guard: host ? host.guard : null
    readonly property bool desktopVerified: !!(compositor && compositor.identityValid === true)
    readonly property bool sessionLocked: !!(guard && (guard.locked === true || guard.secure === true))
    readonly property bool canUse: desktopVerified && !sessionLocked &&
        TrayOrder.serviceAllowed(host, enableHyprland)
    readonly property bool menuBlocked: !canUse || sessionLocked ||
        !!(host && host.expanded) || !!(host && host.tools && host.tools.page)
    readonly property bool serviceReady: service.status === Loader.Ready
    readonly property bool serviceError: service.status === Loader.Error

    readonly property int cap: TrayOrder.clampLimit(limit)
    readonly property var arranged: TrayOrder.arrange(serviceValues, pinned, hidden)
    readonly property var presentation: TrayOrder.layout(arranged, cap, expanded)
    readonly property var slots: TrayOrder.slots(arranged, cap, expanded)
    readonly property int count: slots.length
    readonly property int overflowCount: presentation.overflow
    readonly property bool hasOverflow: presentation.hasOverflow

    readonly property string resolvedEdge: {
        const value = String(edge || "").toLowerCase()
        if (value === "top" || value === "bottom" || value === "left" || value === "right") return value
        return vertical ? "left" : "top"
    }
    readonly property real densityFactor: {
        const value = Number(density)
        return isFinite(value) && value > 0 ? Math.max(.75, Math.min(1.35, value)) : 1
    }
    readonly property real itemSize: {
        const thickness = Math.max(0, Number(extent) || 0)
        if (!thickness) return 0
        const wanted = Math.round((Math.max(8, Number(iconSize) || 18) + 10) * densityFactor)
        return Math.max(0, Math.min(thickness - 2, wanted))
    }
    readonly property real iconExtent: itemSize > 0 ?
        Math.max(1, Math.min(itemSize, Math.max(8, Number(iconSize) || 18),
            Math.round(itemSize * .68))) : 0
    readonly property real gap: itemSize > 0 ? Math.max(1, Math.round(2.5 * densityFactor)) : 0
    readonly property real length: count ? count * itemSize + Math.max(0, count - 1) * gap : 0
    readonly property string family: theme && theme.family ? String(theme.family) : ""
    readonly property string symbolFamily: theme && theme.symbolFamily ? String(theme.symbolFamily) : ""
    readonly property bool hasSymbols: symbolFamily.length > 0
    readonly property string collapseGlyph: vertical ? "expand_less" : "chevron_left"
    readonly property int settle: host && host.profile && host.profile.motion === false ? 0 : 110

    implicitWidth: visible ? (vertical ? Math.max(0, extent) : length) : 0
    implicitHeight: visible ? (vertical ? length : Math.max(0, extent)) : 0
    visible: count > 0 && itemSize > 0
    Accessible.role: Accessible.List
    Accessible.name: I18n.t("Bandeja do sistema")

    onCanUseChanged: if (!canUse) {
        expanded = false
        closeMenu(false)
        trayTip.clear()
    }
    onMenuBlockedChanged: if (menuBlocked) closeMenu(false)
    onVisibleChanged: if (!visible) closeMenu(false)
    onMenuAnchorChanged: if (menuOpen && !menuAnchor) closeMenu(false)
    onMenuHandleChanged: if (menuOpen && !menuHandle) closeMenu(false)
    onResolvedEdgeChanged: if (menuOpen) closeMenu(false)
    ShellTip {
        id: trayTip
        edge: strip.resolvedEdge
        theme: strip.theme
        host: strip.host
    }
    Loader {
        id: trayMenuLoader
        active: strip.menuOpen && !strip.menuBlocked
        sourceComponent: Component {
            TrayMenu {
                host: strip.host
                theme: strip.theme
                barWindow: strip.QsWindow.window
                anchorItem: strip.menuAnchor
                menuHandle: strip.menuHandle
                fromKeyboard: strip.menuKeyboard
                title: strip.menuTitle
                iconSource: strip.menuAppIcon
                edge: strip.resolvedEdge
                monochrome: strip.monochrome
                onDismissed: restoreFocus => strip.closeMenu(restoreFocus)
            }
        }
    }
    onHasOverflowChanged: if (!hasOverflow) expanded = false
    function openMenuFor(button, fromKey): void {
        if (!canUse || sessionLocked || menuBlocked || !button || !button.entry ||
                !button.entry.hasMenu || !button.entry.menu) return
        if (menuOpen) {
            const same = menuAnchor === button
            closeMenu(false)
            if (same) return
        }
        trayTip.clear()
        menuKeyboard = fromKey === true
        menuAnchor = button
        menuHandle = button.entry.menu
        menuTitle = button.title
        menuAppIcon = iconSource(button.entry)
        menuOpen = true
    }
    function closeMenu(restoreFocus: bool): void {
        if (closingMenu || (!menuOpen && !menuHandle)) return
        const anchor = menuAnchor
        const restore = restoreFocus && menuOpen && menuKeyboard && !menuBlocked
        closingMenu = true
        menuOpen = false
        menuHandle = null
        menuAnchor = null
        menuTitle = ""
        menuAppIcon = ""
        menuKeyboard = false
        closingMenu = false
        if (restore && anchor && anchor.visible)
            Qt.callLater(function() { if (anchor?.visible && !menuOpen && !menuBlocked) anchor.forceActiveFocus(Qt.TabFocusReason) })
    }

    function overflowLabel(): string {
        if (expanded) return I18n.t("Recolher bandeja")
        return I18n.n(overflowCount, "Mostrar mais %1 item da bandeja",
            "Mostrar mais %1 itens da bandeja")
    }
    function toggleExpanded(): void {
        if (!hasOverflow) return
        closeMenu(false)
        expanded = !expanded
    }
    function iconSource(entry: var): string {
        if (!entry) return ""
        const icon = String(entry.icon || "").trim()
        if (!icon) return ""
        // QS also provides SNI pixmaps via its in-process image provider.
        if (icon.startsWith("image://")) return icon
        if (icon.startsWith("/")) {
            if (host && host.fileUrl) return String(host.fileUrl(icon) || "")
            return "file://" + icon
        }
        if (host && host.iconUrl) {
            const direct = String(host.iconUrl(icon) || "")
            if (direct) return direct
        }
        if (host && host.appIconUrl) {
            const app = String(host.appIconUrl(icon) || "")
            if (app) return app
        }
        return String(Quickshell.iconPath(icon, true) || "")
    }

    readonly property var serviceValues: service.item ? service.item.values : []

    Component {
        id: serviceComponent
        QtObject {
            readonly property var values: SystemTray.items ? SystemTray.items.values : []
        }
    }
    Loader {
        id: service
        active: strip.canUse
        sourceComponent: serviceComponent
    }

    Grid {
        anchors.centerIn: parent
        columns: strip.vertical ? 1 : Math.max(1, strip.count)
        spacing: strip.gap
        Repeater {
            model: strip.slots
            delegate: Controls.AbstractButton {
                id: button
                required property var modelData
                required property int index
                objectName: overflow ? "tray-overflow" : "tray-item-" + index
                readonly property bool overflow: !!(modelData && modelData.trayOverflow === true)
                readonly property var entry: overflow ? null : modelData
                readonly property bool bindsWheel: !!entry
                readonly property string title: overflow ? strip.overflowLabel() :
                    TrayOrder.nameOf(entry, I18n.t("Aplicativo"))
                readonly property string hint: {
                    if (overflow) return ""
                    const parts = []
                    const detail = TrayOrder.descriptionOf(entry)
                    if (detail) parts.push(detail)
                    if (entry && entry.hasMenu) parts.push(I18n.t("Menu disponível"))
                    return parts.join(". ")
                }
                readonly property string tip: overflow ? title :
                    TrayOrder.tooltipOf(entry, I18n.t("Aplicativo"))

                width: strip.itemSize
                height: strip.itemSize
                hoverEnabled: true
                focusPolicy: Qt.StrongFocus
                Accessible.role: Accessible.Button
                Accessible.name: title
                Accessible.description: hint

                function openMenu(fromKey): void {
                    if (!strip.canUse || !button.entry || !button.entry.hasMenu || !button.entry.menu) return
                    strip.openMenuFor(button, fromKey === true)
                }
                function primary(fromKey: bool): void {
                    if (!strip.canUse) return
                    if (button.overflow) { strip.toggleExpanded(); return }
                    if (!button.entry) return
                    if (button.entry.onlyMenu === true) {
                        button.openMenu(fromKey)
                        return
                    }
                    button.entry.activate()
                }
                function secondary(): void {
                    if (!strip.canUse || !button.entry) return
                    button.entry.secondaryActivate()
                }

                onClicked: button.primary(false)
                Keys.onPressed: (event) => {
                    if ([Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space].includes(event.key)) {
                        if (!event.isAutoRepeat) button.primary(true)
                        event.accepted = true
                    } else if ((event.key === Qt.Key_Menu || (event.key === Qt.Key_F10 && (event.modifiers & Qt.ShiftModifier))) &&
                            button.entry && button.entry.hasMenu) {
                        if (!event.isAutoRepeat) button.openMenu(true)
                        event.accepted = true
                    }
                }

                background: Rectangle {
                    radius: Math.max(3, Math.round(button.width * .22))
                    color: button.down ? Qt.alpha(strip.accent, .42) :
                        button.hovered || button.visualFocus ? Qt.alpha(strip.accent, .20) : "transparent"
                    border.width: button.visualFocus ? 2 : 0
                    border.color: strip.accent
                    Behavior on color { ColorAnimation { duration: strip.settle } }
                }
                contentItem: Item {
                    Image {
                        id: logo
                        anchors.centerIn: parent
                        width: strip.iconExtent
                        height: width
                        source: button.entry ? strip.iconSource(button.entry) : ""
                        sourceSize: Qt.size(Math.max(1, Math.round(width * 2)),
                            Math.max(1, Math.round(height * 2)))
                        fillMode: Image.PreserveAspectFit
                        asynchronous: true
                        smooth: true
                        visible: status === Image.Ready
                    }
                    MultiEffect {
                        anchors.fill: logo
                        source: logo
                        visible: strip.monochrome && logo.status === Image.Ready
                        colorization: 1.0
                        colorizationColor: strip.ink
                        autoPaddingEnabled: false
                    }
                    Text {
                        anchors.centerIn: parent
                        visible: !button.overflow && logo.status !== Image.Ready
                        text: TrayOrder.initial(button.title)
                        color: strip.ink
                        font.family: strip.family
                        font.pixelSize: Math.max(8, Math.round(strip.itemSize * .48))
                        font.weight: 650
                        Accessible.ignored: true
                    }
                    Item {
                        anchors.fill: parent
                        visible: button.overflow
                        Text {
                            anchors.centerIn: parent
                            visible: !strip.expanded
                            text: "+" + strip.overflowCount
                            color: strip.ink
                            font.family: strip.family
                            font.pixelSize: Math.max(8, Math.round(strip.itemSize *
                                (strip.overflowCount > 9 ? .32 : .40)))
                            font.weight: 650
                            Accessible.ignored: true
                        }
                        Text {
                            anchors.centerIn: parent
                            visible: strip.expanded && strip.hasSymbols
                            text: strip.collapseGlyph
                            color: strip.ink
                            font.family: strip.symbolFamily
                            font.pixelSize: Math.max(8, Math.round(strip.itemSize * .58))
                            font.features: ({"liga": 1})
                            Accessible.ignored: true
                        }
                        Text {
                            anchors.centerIn: parent
                            visible: strip.expanded && !strip.hasSymbols
                            text: "−"
                            color: strip.ink
                            font.family: strip.family
                            font.pixelSize: Math.max(8, Math.round(strip.itemSize * .58))
                            font.weight: 650
                            Accessible.ignored: true
                        }
                    }
                }

                onPressed: trayTip.hide(button)
                onHoveredChanged: {
                    if (button.hovered && button.tip.length > 0 && !strip.menuOpen)
                        trayTip.show(button, button.tip, 440)
                    else if (!button.visualFocus) trayTip.hide(button)
                }
                // Returning from a menu also restores mouse focus.
                // Only keyboard navigation should arm a hint without a hover.
                onVisualFocusChanged: {
                    if (button.visualFocus && button.tip.length > 0 && !strip.menuOpen)
                        trayTip.show(button, button.tip, 0)
                    else if (!button.hovered) trayTip.hide(button)
                }

                // Use the actual mouse button from the release. A TapHandler
                // inside an AbstractButton can lose non-primary grabs to the
                // containing bar. Leave the primary click to the button.
                MouseArea {
                    anchors.fill: parent
                    enabled: strip.canUse && !!button.entry
                    acceptedButtons: Qt.RightButton | Qt.MiddleButton
                    hoverEnabled: true
                    cursorShape: Qt.PointingHandCursor
                    onEntered: if (strip.bar) strip.bar.hoveringAction = button
                    onExited: if (strip.bar?.hoveringAction === button) strip.bar.hoveringAction = null
                    onPressed: trayTip.clear()
                    onClicked: mouse => {
                        if (mouse.button === Qt.RightButton && button.entry?.hasMenu) button.openMenu(false)
                        else button.secondary()
                    }
                    onWheel: (event) => {
                        if (!strip.canUse || !button.entry) return
                        const command = TrayOrder.scrollCommand(event.angleDelta.x, event.angleDelta.y,
                            event.pixelDelta.x, event.pixelDelta.y)
                        if (!command) return
                        event.accepted = true
                        button.entry.scroll(command.delta, command.horizontal)
                    }
                }
            }
        }
    }
}
