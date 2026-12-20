pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Controls as Controls
import Quickshell
import Quickshell.Networking
import Quickshell.Bluetooth
import "ConnectionRows.js" as Rows

// Wi-Fi and Bluetooth detail for the control center. Opening the panel only
// reads state. Radio changes, scans, connections and pairing start from a
// pointer or keyboard gesture; discovery is cancelled only when this panel
// started it. Passwords are never requested, stored or displayed.
Item {
    id: picker
    objectName: "connection-picker"
    required property var tools
    property string kind: "wifi"
    // The control center already supplies the panel surface. Set this to false
    // to render a self-contained card with its own backdrop instead.
    property bool frameless: true
    signal back()
    implicitWidth: 436
    implicitHeight: 540

    readonly property var prefs: tools.prefs
    readonly property var theme: tools.theme
    readonly property var host: tools.host
    DesktopSurface { id: skin; theme: picker.theme; name: picker.prefs.controlsTheme }
    readonly property var style: skin.ui
    readonly property bool material: skin.material
    readonly property color ink: style.ink
    readonly property color soft: material ? theme.faint : style.faint
    readonly property color accent: style.accent
    readonly property color accentForeground: style.accentText
    readonly property color plate: style.panelColor
    readonly property color focusColor: material ? accent : style.link
    readonly property color danger: skin.error
    readonly property color line: Qt.alpha(ink, material ? .13 : skin.kde ? .22 : skin.mac ? .11 : .15)
    readonly property int titleSize: material ? 22 : skin.titleSize
    readonly property int bodySize: material ? 15 : skin.textSize
    readonly property int smallSize: material ? 13 : Math.max(11, skin.textSize - 2)
    readonly property int rowHeight: material ? 58 : skin.mac ? 52 : skin.kde ? 52 : skin.win ? 56 : 54
    readonly property int cardRadius: material ? Math.min(31, theme.curve) : skin.curve
    readonly property int rowRadius: material ? 18 : skin.buttonRadius
    readonly property int cardPad: material ? 18 : 16

    property var selectedWifi: null
    property var selectedBt: null
    property var failures: []
    property string message: ""
    property bool messageUrgent: false
    property var pending: null
    property var discoveryAdapter: null

    readonly property bool wifiMode: kind === "wifi"
    readonly property bool btMode: kind === "bluetooth"
    readonly property bool validKind: wifiMode || btMode
    readonly property bool networkService: !actionsBlocked && wifiMode && Networking.backend === NetworkBackendType.NetworkManager
    readonly property var wifiDevices: networkService && Networking.devices && Networking.devices.values ? Networking.devices.values.filter(device => device.type === DeviceType.Wifi) : []
    readonly property var wifiDevice: {
        if (!wifiMode || !wifiDevices.length) return null
        return selectedWifi && wifiDevices.indexOf(selectedWifi) >= 0 ? selectedWifi : wifiDevices[0]
    }
    readonly property var btAdapters: !actionsBlocked && btMode && Bluetooth.adapters && Bluetooth.adapters.values ? Bluetooth.adapters.values : []
    readonly property var btAdapter: {
        if (actionsBlocked || !btMode) return null
        if (selectedBt && btAdapters.indexOf(selectedBt) >= 0) return selectedBt
        if (Bluetooth.defaultAdapter && btAdapters.indexOf(Bluetooth.defaultAdapter) >= 0) return Bluetooth.defaultAdapter
        return btAdapters[0] || Bluetooth.defaultAdapter || null
    }

    readonly property bool actionsBlocked: blockReason !== ""
    readonly property string blockReason: {
        if (!tools.host) return I18n.t("A sessão não foi confirmada. As ações de rede estão desativadas.")
        const guard = tools.host.guard
        if (guard && (guard.locked || guard.secure))
            return I18n.t("A tela está bloqueada. As ações voltam após o desbloqueio.")
        if (tools.recording)
            return I18n.t("Feche o editor de atalhos ou de cores para usar a rede.")
        const compositor = tools.host.compositor
        if (!compositor || !compositor.identityValid)
            return I18n.t("A sessão não foi confirmada. As ações de rede estão desativadas.")
        if (Quickshell.env("MAFU_NESTED"))
            return I18n.t("Prévia isolada: as ações de rede estão desativadas.")
        if (compositor.role === "lab")
            return I18n.t("Prévia isolada: as ações de rede estão desativadas.")
        if (compositor.role !== "managed" && compositor.role !== "attached")
            return I18n.t("Disponível apenas na sessão do desktop.")
        if (!tools.host.desktopMode)
            return I18n.t("Disponível apenas na sessão do desktop.")
        return ""
    }

    readonly property string radioTitle: wifiMode ? "Wi-Fi" : btMode ? "Bluetooth" : I18n.t("Conexões")
    readonly property bool radioOn: wifiMode ? networkService && Networking.wifiEnabled : !!btAdapter && btAdapter.enabled
    readonly property string powerText: {
        if (!validKind) return I18n.t("Indisponível")
        if (wifiMode) {
            if (!networkService || !wifiDevices.length) return I18n.t("Indisponível")
            if (!Networking.wifiHardwareEnabled) return I18n.t("Desativado no hardware")
            return Networking.wifiEnabled ? I18n.t("Ligado") : I18n.t("Desligado")
        }
        if (!btAdapter) return I18n.t("Indisponível")
        switch (btAdapter.state) {
        case BluetoothAdapterState.Disabled: return I18n.t("Desligado")
        case BluetoothAdapterState.Enabled: return I18n.t("Ligado")
        case BluetoothAdapterState.Enabling: return I18n.t("Ligando…")
        case BluetoothAdapterState.Disabling: return I18n.t("Desligando…")
        case BluetoothAdapterState.Blocked: return I18n.t("Bloqueado")
        default: return I18n.t("Indisponível")
        }
    }

    readonly property bool canTogglePower: {
        if (actionsBlocked || !validKind) return false
        if (wifiMode) return networkService && wifiDevices.length > 0 && Networking.wifiHardwareEnabled
        const adapter = btAdapter
        return !!adapter && adapter.state !== BluetoothAdapterState.Blocked &&
            adapter.state !== BluetoothAdapterState.Enabling && adapter.state !== BluetoothAdapterState.Disabling
    }

    readonly property var wifiRows: {
        if (!wifiMode || !validKind || !wifiDevice) return []
        const networks = wifiDevice.networks && wifiDevice.networks.values ? wifiDevice.networks.values : []
        const items = []
        for (let index = 0; index < networks.length; index++) {
            const net = networks[index]
            if (!net) continue
            const hidden = I18n.t("Rede oculta")
            const name = Rows.firstText(net.name) || (net.known || net.connected ? hidden : "")
            if (!name) continue
            items.push({net: net, name: name, known: !!net.known, connected: !!net.connected})
        }
        return Rows.sortWifi(items)
    }
    readonly property var btRows: {
        if (!btMode || !validKind || !btAdapter) return []
        const devices = btAdapter.devices && btAdapter.devices.values ? btAdapter.devices.values : []
        const items = []
        const unnamed = I18n.t("Dispositivo sem nome")
        for (let index = 0; index < devices.length; index++) {
            const device = devices[index]
            if (!device) continue
            const name = Rows.firstText(device.name, device.deviceName, device.address) || unnamed
            items.push({
                device: device,
                name: name,
                connected: !!device.connected,
                paired: !!device.paired || !!device.bonded
            })
        }
        return Rows.sortBluetooth(items)
    }
    readonly property var rows: validKind ? (wifiMode ? wifiRows : btRows) : []
    readonly property bool listExpected: wifiMode ? networkService && !!wifiDevice && Networking.wifiEnabled :
        !!btAdapter && btAdapter.enabled
    readonly property string countText: wifiMode ? I18n.n(rows.length, "%1 rede", "%1 redes") :
        I18n.n(rows.length, "%1 dispositivo", "%1 dispositivos")
    readonly property string summaryText: validKind ? powerText + (listExpected ? " · " + countText : "") :
        I18n.t("Tipo de conexão desconhecido.")

    readonly property bool scanning: wifiMode ? scanTimer.running : !!btAdapter && btAdapter.discovering
    readonly property string scanText: wifiMode ? I18n.t("Procurando redes…") : I18n.t("Procurando dispositivos…")
    readonly property string adapterName: {
        if (wifiMode && wifiDevice)
            return Rows.firstText(wifiDevice.name) || I18n.t("Adaptador %1", [Math.max(0, wifiDevices.indexOf(wifiDevice)) + 1])
        if (btMode && btAdapter)
            return Rows.firstText(btAdapter.name) || I18n.t("Adaptador %1", [Math.max(0, btAdapters.indexOf(btAdapter)) + 1])
        return ""
    }
    readonly property string adapterLine: {
        const base = adapterName ? I18n.t("Adaptador: %1", [adapterName]) : ""
        if (!scanning) return base
        return base ? base + " · " + scanText : scanText
    }

    readonly property var adapterChoices: {
        if (!validKind) return []
        const source = wifiMode ? wifiDevices : btAdapters
        const active = wifiMode ? wifiDevice : btAdapter
        const items = []
        for (let index = 0; index < source.length; index++) {
            const value = source[index]
            if (!value) continue
            items.push({
                value: value,
                label: Rows.firstText(value.name) || I18n.t("Adaptador %1", [index + 1]),
                active: value === active,
                description: wifiMode ? I18n.t("Adaptador Wi-Fi") :
                    value === Bluetooth.defaultAdapter ? I18n.t("Adaptador padrão") : I18n.t("Adaptador Bluetooth")
            })
        }
        return items
    }
    readonly property bool multipleAdapters: adapterChoices.length > 1

    readonly property bool canRefresh: {
        if (actionsBlocked || !validKind) return false
        if (wifiMode)
            return networkService && !!wifiDevice && Networking.wifiEnabled && Networking.wifiHardwareEnabled
        const adapter = btAdapter
        return !!adapter && adapter.enabled && adapter.state === BluetoothAdapterState.Enabled
    }
    readonly property bool refreshEnabled: canRefresh && !scanning
    readonly property string refreshLabel: wifiMode ? I18n.t("Procurar redes") : I18n.t("Procurar dispositivos")
    readonly property string notice: !validKind ? I18n.t("Tipo de conexão desconhecido.") :
        actionsBlocked ? blockReason : message
    readonly property bool noticeError: !validKind || (messageUrgent && message !== "")

    readonly property string emptyTitle: {
        if (!validKind) return I18n.t("Conexões")
        if (wifiMode) {
            if (!networkService) return I18n.t("Serviço de rede indisponível")
            if (!wifiDevices.length) return I18n.t("Nenhum adaptador Wi-Fi encontrado")
            if (!Networking.wifiHardwareEnabled) return I18n.t("Wi-Fi desativado no hardware")
            if (!Networking.wifiEnabled) return I18n.t("Wi-Fi desligado")
            return I18n.t("Nenhuma rede encontrada")
        }
        if (!btAdapter) return I18n.t("Nenhum adaptador Bluetooth encontrado")
        if (btAdapter.state === BluetoothAdapterState.Blocked) return I18n.t("Bluetooth bloqueado")
        if (!btAdapter.enabled) return I18n.t("Bluetooth desligado")
        return I18n.t("Nenhum dispositivo encontrado")
    }
    readonly property string emptyDetail: {
        if (!validKind) return I18n.t("Este painel aceita Wi-Fi ou Bluetooth.")
        if (wifiMode) {
            if (!networkService) return I18n.t("O serviço de rede do sistema não está disponível.")
            if (!wifiDevices.length) return I18n.t("Verifique o hardware ou o serviço de rede.")
            if (!Networking.wifiHardwareEnabled) return I18n.t("O Wi-Fi está desativado no hardware ou por uma chave física.")
            if (!Networking.wifiEnabled) return I18n.t("Ligue o Wi-Fi para ver as redes.")
            return scanning ? I18n.t("A lista aparece quando o sistema encontrar redes.") :
                I18n.t("Use %1 para procurar de novo.", [refreshLabel])
        }
        if (!btAdapter) return I18n.t("Verifique o adaptador e o serviço do sistema.")
        if (btAdapter.state === BluetoothAdapterState.Blocked) return I18n.t("O sistema bloqueou o adaptador Bluetooth.")
        if (!btAdapter.enabled) return I18n.t("Ligue o Bluetooth para ver os dispositivos.")
        if (scanning) return I18n.t("A descoberta para sozinha após alguns segundos.")
        return I18n.t("Use %1 para começar.", [refreshLabel])
    }

    readonly property real fit: {
        if (frameless) return 1
        const w = width > 16 ? (width - 16) / 380 : 1
        const h = height > 16 ? (height - 16) / 440 : 1
        return Math.min(1, w, h)
    }
    readonly property real targetWidth: Math.min(464, Math.max(380, width - 24))
    readonly property real targetHeight: Math.min(590, Math.max(440, height - 24))

    function goBack(): void {
        releaseOwned()
        picker.back()
    }
    function enter(): void {
        if (picker.visible) backButton.forceActiveFocus(Qt.TabFocusReason)
    }
    function scrollBy(direction: int): void {
        if (!list.visible) return
        const limit = Math.max(0, list.contentHeight - list.height)
        list.contentY = Math.max(0, Math.min(limit, list.contentY + direction * picker.rowHeight * 2))
    }
    function clearMessage(): void {
        messageTimer.stop()
        picker.message = ""
        picker.messageUrgent = false
    }
    function showMessage(text: string, urgent: bool): void {
        picker.message = text
        picker.messageUrgent = !!urgent
        messageTimer.restart()
    }
    function togglePower(): void {
        if (!canTogglePower) return
        clearMessage()
        try {
            if (wifiMode) {
                if (Networking.wifiEnabled) scanTimer.stop()
                Networking.wifiEnabled = !Networking.wifiEnabled
            } else if (btAdapter) {
                if (btAdapter.enabled) releaseOwned()
                btAdapter.enabled = !btAdapter.enabled
            }
        } catch (error) {
            showMessage(I18n.t("O sistema não aceitou a alteração."), true)
        }
    }
    function refresh(): void {
        if (!refreshEnabled) return
        clearMessage()
        if (wifiMode) {
            scanTimer.restart()
            try {
                if (wifiDevice && !wifiDevice.scannerEnabled) wifiDevice.scannerEnabled = true
            } catch (error) {
                scanTimer.stop()
                showMessage(I18n.t("Não foi possível iniciar a busca por redes."), true)
            }
            return
        }
        const adapter = btAdapter
        if (!adapter || adapter.discovering) return
        try {
            adapter.discovering = true
            discoveryAdapter = adapter
            discoveryTimer.restart()
        } catch (error) {
            showMessage(I18n.t("O sistema não aceitou iniciar a descoberta."), true)
        }
    }
    function stopOwnedDiscovery(): void {
        discoveryTimer.stop()
        const adapter = discoveryAdapter
        discoveryAdapter = null
        if (!adapter || !adapter.discovering) return
        try { adapter.discovering = false } catch (error) {}
    }
    function clearPending(): void {
        pendingTimer.stop()
        picker.pending = null
    }
    function ownsPair(device: var): bool {
        return !!pending && pending.kind === "bt-pair" && pending.device === device
    }
    function finishPending(text: string): void {
        clearPending()
        if (text) showMessage(text, true)
    }
    function checkPending(): void {
        if (!pending) return
        const device = pending.device
        if (!device) {
            clearPending()
            return
        }
        if (pending.kind === "bt-pair") {
            if (device.paired || device.bonded) {
                clearPending()
                return
            }
            if (device.pairing) {
                pending.sawPairing = true
                return
            }
            if (pending.sawPairing)
                finishPending(I18n.t("O sistema não confirmou o pareamento."))
            return
        }
        if (device.connected || device.state === BluetoothDeviceState.Connected) {
            clearPending()
            return
        }
        if (device.state === BluetoothDeviceState.Connecting) {
            pending.sawConnecting = true
            return
        }
        if (pending.sawConnecting && device.state === BluetoothDeviceState.Disconnected)
            finishPending(I18n.t("O sistema não confirmou a conexão."))
    }
    function releaseOwned(): void {
        const ownedPair = pending && pending.kind === "bt-pair" ? pending.device : null
        clearPending()
        stopOwnedDiscovery()
        scanTimer.stop()
        if (ownedPair && ownedPair.pairing) {
            try { ownedPair.cancelPair() } catch (error) {}
        }
        clearMessage()
    }
    function releaseHardware(): void {
        const ownedPair = pending && pending.kind === "bt-pair" ? pending.device : null
        const adapter = discoveryAdapter
        discoveryAdapter = null
        if (ownedPair && ownedPair.pairing) {
            try { ownedPair.cancelPair() } catch (error) {}
        }
        if (adapter && adapter.discovering) {
            try { adapter.discovering = false } catch (error) {}
        }
    }
    function chooseAdapter(value: var): void {
        if (value === (wifiMode ? wifiDevice : btAdapter)) return
        releaseOwned()
        clearMessage()
        if (wifiMode) selectedWifi = value
        else selectedBt = value
    }
    function registerFailure(net: var, reason: int): void {
        if (!net) return
        failures = failures.filter(item => item.net !== net).concat([{net: net, reason: reason}])
    }
    function failureFor(net: var): string {
        if (!net || net.connected) return ""
        const found = failures.find(item => item.net === net)
        return found ? I18n.t(Rows.wifiFailure(found.reason)) : ""
    }
    function activateWifi(net: var, action: string): void {
        if (!net || actionsBlocked) return
        clearMessage()
        if (action === "secrets") {
            showMessage(I18n.t("Esta rede pede uma senha. A Ananta não coleta senhas; use o aplicativo de rede do sistema."))
            return
        }
        failures = failures.filter(item => item.net !== net)
        try {
            if (action === "connect") net.connect()
            else if (action === "disconnect") net.disconnect()
        } catch (error) {
            showMessage(action === "connect" ? I18n.t("Não foi possível enviar o pedido de conexão.") :
                I18n.t("Não foi possível enviar o pedido de desconexão."), true)
        }
    }
    function pairDevice(device: var): void {
        if (!device || actionsBlocked) return
        clearMessage()
        if (device.pairing) {
            if (ownsPair(device)) cancelOwnPair(device)
            else showMessage(I18n.t("O sistema já está pareando. Confirme no dispositivo ou no sistema."))
            return
        }
        try {
            device.pair()
            pending = {kind: "bt-pair", device: device, sawPairing: false}
            pendingTimer.restart()
            showMessage(I18n.t("Confirme no dispositivo ou no sistema."))
        } catch (error) {
            showMessage(I18n.t("Não foi possível enviar o pedido de pareamento."), true)
        }
    }
    function cancelOwnPair(device: var): void {
        if (!device || !ownsPair(device)) return
        clearPending()
        if (device.pairing) {
            try { device.cancelPair() } catch (error) {}
        }
        showMessage(I18n.t("Pareamento cancelado."))
    }
    function activateBluetooth(device: var, action: string): void {
        if (!device || actionsBlocked) return
        clearMessage()
        if (action === "pair") {
            pairDevice(device)
            return
        }
        if (action === "cancel") {
            cancelOwnPair(device)
            return
        }
        if (action === "connect") {
            try {
                device.connect()
                pending = {kind: "bt-connect", device: device, sawConnecting: false}
                pendingTimer.restart()
            } catch (error) {
                showMessage(I18n.t("Não foi possível enviar o pedido de conexão."), true)
            }
            return
        }
        if (action === "disconnect") {
            clearPending()
            try { device.disconnect() } catch (error) {
                showMessage(I18n.t("Não foi possível enviar o pedido de desconexão."), true)
            }
        }
    }

    onKindChanged: {
        releaseOwned()
        clearMessage()
        selectedWifi = null
        selectedBt = null
        scanTimer.stop()
    }
    onActionsBlockedChanged: {
        if (actionsBlocked) releaseOwned()
    }
    onVisibleChanged: if (!visible) releaseOwned()
    Component.onCompleted: Qt.callLater(picker.enter)
    Component.onDestruction: picker.releaseHardware()

    Connections {
        target: picker.discoveryAdapter
        function onDiscoveringChanged() {
            const adapter = picker.discoveryAdapter
            if (adapter && !adapter.discovering) {
                picker.discoveryAdapter = null
                discoveryTimer.stop()
            }
        }
    }
    Timer {
        id: messageTimer
        interval: 8000
        onTriggered: picker.clearMessage()
    }
    Timer {
        id: scanTimer
        interval: 6000
    }
    Timer {
        id: discoveryTimer
        interval: 15000
        onTriggered: picker.stopOwnedDiscovery()
    }
    Timer {
        id: pendingTimer
        interval: 30000
        onTriggered: {
            if (!picker.pending) return
            const device = picker.pending.device
            if (!device) {
                picker.clearPending()
                return
            }
            if (picker.pending.kind === "bt-pair") {
                if (device.paired || device.bonded) {
                    picker.clearPending()
                    return
                }
                if (device.pairing) {
                    picker.showMessage(I18n.t("Ainda aguardando confirmação do sistema."), true)
                    return
                }
                picker.finishPending(I18n.t("O sistema não confirmou o pareamento."))
                return
            }
            if (device.connected) {
                picker.clearPending()
                return
            }
            picker.finishPending(I18n.t("O sistema não confirmou a conexão."))
        }
    }

    component HeaderCopy: Text {
        font.family: picker.style.family
        font.pixelSize: picker.titleSize
        font.weight: 650
        font.variableAxes: ({"wght": 650})
        color: picker.ink
        renderType: Text.QtRendering
        textFormat: Text.PlainText
        elide: Text.ElideRight
        maximumLineCount: 1
        verticalAlignment: Text.AlignVCenter
    }
    component Glyph: Text {
        font.family: picker.theme.symbolFamily
        font.pixelSize: 22
        font.features: ({"liga": 1})
        color: picker.accent
        horizontalAlignment: Text.AlignHCenter
        verticalAlignment: Text.AlignVCenter
        textFormat: Text.PlainText
        Accessible.ignored: true
    }
    component IconButton: Controls.AbstractButton {
        id: button
        property string glyph: ""
        property string label: ""
        implicitWidth: 34
        implicitHeight: 34
        padding: 0
        hoverEnabled: true
        focusPolicy: Qt.TabFocus
        opacity: enabled ? 1 : .46
        Accessible.name: label
        Keys.onReturnPressed: click()
        Keys.onEnterPressed: click()
        background: Rectangle {
            radius: picker.material ? height / 2 : skin.mac ? 7 : skin.win ? 5 : skin.ubuntu ? 10 : 4
            color: button.hovered && button.enabled ? Qt.alpha(picker.ink, .10) : "transparent"
            border.width: button.visualFocus ? 2 : 0
            border.color: picker.focusColor
        }
        contentItem: Text {
            text: button.glyph
            font.family: picker.theme.symbolFamily
            font.pixelSize: 20
            font.features: ({"liga": 1})
            color: button.enabled ? picker.ink : Qt.alpha(picker.ink, .5)
            horizontalAlignment: Text.AlignHCenter
            verticalAlignment: Text.AlignVCenter
            textFormat: Text.PlainText
            Accessible.ignored: true
        }
        Controls.ToolTip.visible: button.hovered && button.label !== ""
        Controls.ToolTip.text: I18n.tooltip(button.label)
        Controls.ToolTip.delay: 520
    }
    component PowerSwitch: Controls.AbstractButton {
        id: power
        implicitWidth: 46
        implicitHeight: 28
        padding: 0
        hoverEnabled: true
        focusPolicy: Qt.TabFocus
        enabled: picker.canTogglePower
        opacity: enabled ? 1 : .46
        Accessible.role: Accessible.CheckBox
        Accessible.name: picker.radioTitle
        Accessible.description: picker.powerText
        Accessible.checkable: true
        Accessible.checked: picker.radioOn
        Keys.onReturnPressed: click()
        Keys.onEnterPressed: click()
        onClicked: picker.togglePower()
        background: Rectangle {
            width: 46
            height: 28
            radius: 14
            color: picker.radioOn ? picker.accent : Qt.alpha(picker.ink, .18)
            border.width: power.visualFocus ? 2 : 0
            border.color: picker.material ? "#ffffffff" : picker.focusColor
            Behavior on color {
                MotionColor { prefs: picker.prefs; base: 120; curveName: "standardDecel" }
            }
        }
        contentItem: Item {
            Rectangle {
                width: 22
                height: 22
                radius: 11
                x: picker.radioOn ? 21 : 3
                y: 3
                color: picker.radioOn ? picker.accentForeground : picker.ink
                Behavior on x {
                    MotionNumber { prefs: picker.prefs; base: 140; curveName: "expressiveDefaultSpatial" }
                }
            }
        }
        Controls.ToolTip.visible: power.hovered
        Controls.ToolTip.text: picker.radioTitle + " · " + picker.powerText
        Controls.ToolTip.delay: 420
    }
    component PillButton: Controls.AbstractButton {
        id: pill
        implicitWidth: pillText.implicitWidth + 30
        implicitHeight: 34
        padding: 0
        hoverEnabled: true
        focusPolicy: Qt.TabFocus
        Accessible.name: pill.text
        Keys.onReturnPressed: click()
        Keys.onEnterPressed: click()
        background: Rectangle {
            radius: height / 2
            color: pill.hovered ? Qt.alpha(picker.accent, .22) : Qt.alpha(picker.accent, .12)
            border.width: pill.visualFocus ? 2 : 1
            border.color: picker.accent
        }
        contentItem: Text {
            id: pillText
            text: pill.text
            font.family: picker.style.family
            font.pixelSize: picker.smallSize
            font.weight: 610
            font.variableAxes: ({"wght": 610})
            color: picker.accent
            horizontalAlignment: Text.AlignHCenter
            verticalAlignment: Text.AlignVCenter
            textFormat: Text.PlainText
            elide: Text.ElideRight
            maximumLineCount: 1
        }
    }
    component SignalBars: Item {
        id: bars
        required property var strength
        property color tint: picker.ink
        width: 25
        height: 24
        readonly property int level: Rows.bars(strength)
        Repeater {
            model: 4
            Rectangle {
                required property int index
                width: 3
                height: 5 + index * 4
                radius: 1.5
                x: (bars.width - 18) / 2 + index * 5
                y: bars.height - height
                color: index < bars.level ? bars.tint : Qt.alpha(bars.tint, .20)
            }
        }
        Accessible.ignored: true
    }
    component WifiRow: Controls.AbstractButton {
        id: wifiRow
        objectName: "connection-row"
        required property var modelData
        required property int index
        readonly property var net: modelData.net
        readonly property bool connecting: net.state === ConnectionState.Connecting
        readonly property bool disconnecting: net.state === ConnectionState.Disconnecting
        readonly property bool changing: !!net.stateChanging || connecting || disconnecting
        readonly property string rowAction: Rows.wifiAction({
            known: !!net.known,
            security: net.security,
            connected: !!net.connected,
            state: net.state,
            stateChanging: !!net.stateChanging
        })
        readonly property string failure: picker.failureFor(net)
        readonly property string activity: {
            if (connecting) return I18n.t("Conectando…")
            if (disconnecting) return I18n.t("Desconectando…")
            if (net.connected) return I18n.t("Conectado")
            if (net.stateChanging) return I18n.t("Aguarde…")
            if (net.known) return I18n.t("Rede salva")
            return ""
        }
        readonly property string securityText: I18n.t(Rows.securityLabel(net.security))
        readonly property string percentText: Rows.percentText(net.signalStrength)
        readonly property string detail: {
            if (failure) return failure
            const parts = []
            if (activity) parts.push(activity)
            if (securityText) parts.push(securityText)
            if (percentText) parts.push(percentText)
            return parts.join(" · ")
        }
        readonly property string actionLabel: picker.wifiActionText(rowAction)
        readonly property bool actionVisible: !changing && (rowAction === "connect" || rowAction === "disconnect" || rowAction === "secrets")
        width: list.width - 10
        height: picker.rowHeight
        hoverEnabled: true
        focusPolicy: Qt.TabFocus
        enabled: !picker.actionsBlocked && !changing && rowAction !== "blocked"
        opacity: enabled ? 1 : .56
        Accessible.role: Accessible.Button
        Accessible.name: modelData.name
        Accessible.description: detail + (actionLabel ? " · " + actionLabel : "") +
            (picker.actionsBlocked ? " · " + picker.blockReason : "")
        Keys.onReturnPressed: click()
        Keys.onEnterPressed: click()
        onClicked: picker.activateWifi(net, rowAction)
        onActiveFocusChanged: if (activeFocus) list.positionViewAtIndex(index, ListView.Contain)
        Connections {
            target: wifiRow.net
            function onConnectionFailed(reason) { picker.registerFailure(wifiRow.net, reason) }
        }
        background: Rectangle {
            radius: picker.rowRadius
            color: picker.material || skin.mac ? Qt.alpha(picker.ink, wifiRow.hovered && wifiRow.enabled ? .075 : .035) :
                wifiRow.hovered && wifiRow.enabled ? Qt.alpha(picker.ink, .07) : "transparent"
            border.width: wifiRow.visualFocus ? 2 : 0
            border.color: picker.focusColor
        }
        contentItem: Item {
            Item {
                id: lead
                x: 9
                width: 27
                height: parent.height
                anchors.verticalCenter: parent.verticalCenter
                SignalBars {
                    anchors.centerIn: parent
                    strength: wifiRow.net.signalStrength
                    tint: wifiRow.net.connected ? picker.accent : picker.ink
                }
            }
            Item {
                id: trail
                width: wifiRow.actionVisible ? Math.min(98, actionText.implicitWidth + 20) : 0
                height: parent.height
                anchors.right: parent.right
                anchors.rightMargin: 9
                Rectangle {
                    anchors.centerIn: parent
                    width: parent.width
                    height: 26
                    radius: 13
                    color: Qt.alpha(picker.accent, wifiRow.rowAction === "secrets" ? .10 : .16)
                    border.width: 1
                    border.color: Qt.alpha(picker.accent, .40)
                    Text {
                        id: actionText
                        anchors.centerIn: parent
                        width: parent.width - 12
                        text: wifiRow.actionLabel
                        font.family: picker.style.family
                        font.pixelSize: picker.smallSize
                        font.weight: 610
                        font.variableAxes: ({"wght": 610})
                        color: picker.accent
                        horizontalAlignment: Text.AlignHCenter
                        verticalAlignment: Text.AlignVCenter
                        textFormat: Text.PlainText
                        elide: Text.ElideRight
                        maximumLineCount: 1
                    }
                }
            }
            Column {
                x: 44
                width: parent.width - 44 - trail.width - 12
                anchors.verticalCenter: parent.verticalCenter
                spacing: 2
                Text {
                    id: nameText
                    width: parent.width
                    text: wifiRow.modelData.name
                    font.family: picker.style.family
                    font.pixelSize: picker.bodySize
                    font.weight: 600
                    font.variableAxes: ({"wght": 600})
                    color: picker.ink
                    textFormat: Text.PlainText
                    elide: Text.ElideRight
                    maximumLineCount: 1
                }
                Text {
                    width: parent.width
                    text: wifiRow.detail
                    font.family: picker.style.family
                    font.pixelSize: picker.smallSize
                    font.weight: 470
                    font.variableAxes: ({"wght": 470})
                    color: wifiRow.failure ? picker.danger : picker.soft
                    textFormat: Text.PlainText
                    elide: Text.ElideRight
                    maximumLineCount: 1
                }
            }
        }
        Controls.ToolTip.visible: wifiRow.hovered
        Controls.ToolTip.text: I18n.tooltip(wifiRow.modelData.name + (wifiRow.detail ? "\n" + wifiRow.detail : ""))
        Controls.ToolTip.delay: 800
    }
    component BluetoothRow: Controls.AbstractButton {
        id: btRow
        objectName: "connection-row"
        required property var modelData
        required property int index
        readonly property var device: modelData.device
        readonly property string baseAction: Rows.bluetoothAction({
            connected: !!device.connected,
            state: device.state,
            paired: !!device.paired,
            bonded: !!device.bonded,
            pairing: !!device.pairing,
            blocked: !!device.blocked
        })
        readonly property bool ours: picker.ownsPair(device)
        readonly property string rowAction: baseAction === "pairing" ? (ours ? "cancel" : "pending") : baseAction
        readonly property bool changing: rowAction === "pending"
        readonly property string batteryText: {
            if (!device.batteryAvailable) return ""
            const level = Rows.percent(device.battery)
            return level < 0 ? "" : I18n.t("Bateria %1%", [level])
        }
        readonly property string activity: {
            if (device.pairing) return ours ? I18n.t("Pareando…") : I18n.t("Aguardando o sistema…")
            if (device.state === BluetoothDeviceState.Connecting) return I18n.t("Conectando…")
            if (device.state === BluetoothDeviceState.Disconnecting) return I18n.t("Desconectando…")
            if (device.connected) return I18n.t("Conectado")
            if (device.blocked) return I18n.t("Bloqueado")
            if (device.paired || device.bonded) return I18n.t("Pareado")
            return I18n.t("Disponível")
        }
        readonly property string detail: activity + (batteryText ? " · " + batteryText : "")
        readonly property string actionLabel: picker.bluetoothActionText(rowAction)
        readonly property bool actionVisible: !changing && (rowAction === "connect" || rowAction === "disconnect" || rowAction === "pair" || rowAction === "cancel")
        width: list.width - 10
        height: picker.rowHeight
        hoverEnabled: true
        focusPolicy: Qt.TabFocus
        enabled: !picker.actionsBlocked && !changing && rowAction !== "blocked"
        opacity: enabled ? 1 : .56
        Accessible.role: Accessible.Button
        Accessible.name: modelData.name
        Accessible.description: detail + (actionLabel ? " · " + actionLabel : "") +
            (picker.actionsBlocked ? " · " + picker.blockReason : "")
        Keys.onReturnPressed: click()
        Keys.onEnterPressed: click()
        onClicked: picker.activateBluetooth(device, rowAction)
        onActiveFocusChanged: if (activeFocus) list.positionViewAtIndex(index, ListView.Contain)
        Connections {
            target: btRow.device
            function onPairingChanged() { picker.checkPending() }
            function onPairedChanged() { picker.checkPending() }
            function onBondedChanged() { picker.checkPending() }
            function onConnectedChanged() { picker.checkPending() }
            function onStateChanged() { picker.checkPending() }
        }
        background: Rectangle {
            radius: picker.rowRadius
            color: picker.material || skin.mac ? Qt.alpha(picker.ink, btRow.hovered && btRow.enabled ? .075 : .035) :
                btRow.hovered && btRow.enabled ? Qt.alpha(picker.ink, .07) : "transparent"
            border.width: btRow.visualFocus ? 2 : 0
            border.color: picker.focusColor
        }
        contentItem: Item {
            Item {
                id: btLead
                x: 9
                width: 27
                height: parent.height
                anchors.verticalCenter: parent.verticalCenter
                Glyph {
                    anchors.centerIn: parent
                    text: Rows.deviceGlyph(btRow.device.icon)
                    font.pixelSize: 22
                    color: btRow.device.connected ? picker.accent : picker.ink
                }
            }
            Item {
                id: btTrail
                width: btRow.actionVisible ? Math.min(98, btActionText.implicitWidth + 20) : 0
                height: parent.height
                anchors.right: parent.right
                anchors.rightMargin: 9
                Rectangle {
                    anchors.centerIn: parent
                    width: parent.width
                    height: 26
                    radius: 13
                    color: Qt.alpha(picker.accent, btRow.rowAction === "cancel" ? .10 : .16)
                    border.width: 1
                    border.color: Qt.alpha(picker.accent, .40)
                    Text {
                        id: btActionText
                        anchors.centerIn: parent
                        width: parent.width - 12
                        text: btRow.actionLabel
                        font.family: picker.style.family
                        font.pixelSize: picker.smallSize
                        font.weight: 610
                        font.variableAxes: ({"wght": 610})
                        color: picker.accent
                        horizontalAlignment: Text.AlignHCenter
                        verticalAlignment: Text.AlignVCenter
                        textFormat: Text.PlainText
                        elide: Text.ElideRight
                        maximumLineCount: 1
                    }
                }
            }
            Column {
                x: 44
                width: parent.width - 44 - btTrail.width - 12
                anchors.verticalCenter: parent.verticalCenter
                spacing: 2
                Text {
                    width: parent.width
                    text: btRow.modelData.name
                    font.family: picker.style.family
                    font.pixelSize: picker.bodySize
                    font.weight: 600
                    font.variableAxes: ({"wght": 600})
                    color: picker.ink
                    textFormat: Text.PlainText
                    elide: Text.ElideRight
                    maximumLineCount: 1
                }
                Text {
                    width: parent.width
                    text: btRow.detail
                    font.family: picker.style.family
                    font.pixelSize: picker.smallSize
                    font.weight: 470
                    font.variableAxes: ({"wght": 470})
                    color: picker.soft
                    textFormat: Text.PlainText
                    elide: Text.ElideRight
                    maximumLineCount: 1
                }
            }
        }
        Controls.ToolTip.visible: btRow.hovered
        Controls.ToolTip.text: I18n.tooltip(btRow.modelData.name + (btRow.detail ? "\n" + btRow.detail : ""))
        Controls.ToolTip.delay: 800
    }

    function wifiActionText(rowAction: string): string {
        switch (rowAction) {
        case "connect": return I18n.t("Conectar")
        case "disconnect": return I18n.t("Desconectar")
        case "secrets": return I18n.t("Pede senha")
        default: return ""
        }
    }
    function bluetoothActionText(rowAction: string): string {
        switch (rowAction) {
        case "connect": return I18n.t("Conectar")
        case "disconnect": return I18n.t("Desconectar")
        case "pair": return I18n.t("Parear")
        case "cancel": return I18n.t("Cancelar")
        default: return ""
        }
    }

    MouseArea {
        anchors.fill: parent
        enabled: !picker.frameless
        onClicked: picker.goBack()
    }
    Rectangle {
        id: card
        anchors.centerIn: parent
        width: picker.frameless ? picker.width : picker.targetWidth
        height: picker.frameless ? picker.height : picker.targetHeight
        scale: picker.frameless ? 1 : picker.fit
        transformOrigin: Item.Center
        radius: picker.frameless ? 0 : picker.cardRadius
        color: picker.frameless ? "transparent" : (picker.material ? Qt.alpha(picker.plate, .985) : picker.plate)
        border.width: picker.frameless ? 0 : 1
        border.color: picker.material ? Qt.alpha(picker.accent, .30) : picker.line
        MouseArea {
            anchors.fill: parent
            acceptedButtons: Qt.AllButtons
            onWheel: wheel => {
                if (!list.visible) return
                const delta = wheel.angleDelta.y || wheel.pixelDelta.y
                if (!delta) return
                const limit = Math.max(0, list.contentHeight - list.height)
                const step = wheel.angleDelta.y ? -delta / 120 * picker.rowHeight * 1.5 : -delta
                list.contentY = Math.max(0, Math.min(limit, list.contentY + step))
                wheel.accepted = true
            }
        }

        Item {
            id: body
            anchors.fill: parent
            anchors.leftMargin: picker.cardPad
            anchors.rightMargin: picker.cardPad
            anchors.topMargin: picker.cardPad
            anchors.bottomMargin: picker.cardPad - 4
            clip: true

            Column {
                id: stack
                width: parent.width
                spacing: 6

                Item {
                    id: header
                    width: stack.width
                    height: 50

                    IconButton {
                        id: backButton
                        objectName: "connection-back"
                        glyph: "arrow_back"
                        label: I18n.t("Voltar")
                        x: 0
                        y: 8
                        onClicked: picker.goBack()
                    }
                    HeaderCopy {
                        id: titleText
                        x: 42
                        y: 0
                        width: header.width - 42 - (power.visible ? 56 : 8)
                        height: 26
                        text: picker.radioTitle
                        verticalAlignment: Text.AlignBottom
                    }
                    Text {
                        x: 42
                        y: 27
                        objectName: "connection-status"
                        width: header.width - 42 - (power.visible ? 56 : 8)
                        height: 20
                        text: picker.summaryText
                        font.family: picker.style.family
                        font.pixelSize: picker.smallSize
                        font.weight: 470
                        font.variableAxes: ({"wght": 470})
                        color: picker.soft
                        textFormat: Text.PlainText
                        elide: Text.ElideRight
                        maximumLineCount: 1
                        verticalAlignment: Text.AlignVCenter
                    }
                    PowerSwitch {
                        id: power
                        objectName: "connection-power"
                        anchors.right: parent.right
                        anchors.top: parent.top
                        anchors.topMargin: 10
                        visible: picker.validKind
                    }
                }

                Item {
                    id: toolRow
                    width: stack.width
                    height: 32

                    Text {
                        id: adapterText
                        x: 0
                        anchors.verticalCenter: parent.verticalCenter
                        width: parent.width - (refreshButton.visible ? refreshButton.width + 10 : 0)
                        text: picker.adapterLine
                        font.family: picker.style.family
                        font.pixelSize: picker.smallSize
                        font.weight: 500
                        font.variableAxes: ({"wght": 500})
                        color: picker.scanning ? picker.accent : picker.soft
                        textFormat: Text.PlainText
                        elide: Text.ElideRight
                        maximumLineCount: 1
                    }
                    IconButton {
                        id: refreshButton
                        objectName: "connection-refresh"
                        glyph: "refresh"
                        label: picker.refreshLabel
                        anchors.right: parent.right
                        anchors.verticalCenter: parent.verticalCenter
                        visible: picker.validKind
                        enabled: picker.refreshEnabled
                        onClicked: picker.refresh()
                    }
                }

                Flow {
                    id: adapterFlow
                    width: stack.width
                    spacing: 6
                    visible: picker.multipleAdapters
                    height: visible ? implicitHeight : 0
                    Repeater {
                        model: picker.adapterChoices
                        delegate: Controls.AbstractButton {
                            id: adapterChip
                            objectName: "connection-adapter"
                            required property var modelData
                            required property int index
                            readonly property bool chosen: modelData.active
                            implicitWidth: Math.min(160, chipLabel.implicitWidth + 24)
                            implicitHeight: 28
                            padding: 0
                            hoverEnabled: true
                            focusPolicy: Qt.TabFocus
                            Accessible.role: Accessible.RadioButton
                            Accessible.name: modelData.label
                            Accessible.description: modelData.description
                            Accessible.checkable: true
                            Accessible.checked: chosen
                            Keys.onReturnPressed: click()
                            Keys.onEnterPressed: click()
                            onClicked: picker.chooseAdapter(modelData.value)
                            background: Rectangle {
                                radius: picker.material ? 14 : skin.mac ? 8 : skin.win ? 4 : skin.ubuntu ? 12 : 3
                                color: adapterChip.chosen ? Qt.alpha(picker.accent, .16) :
                                    adapterChip.hovered ? Qt.alpha(picker.ink, .09) : Qt.alpha(picker.ink, .05)
                                border.width: adapterChip.visualFocus ? 2 : 1
                                border.color: adapterChip.chosen ? picker.accent : picker.line
                            }
                            contentItem: Text {
                                id: chipLabel
                                text: adapterChip.modelData.label
                                font.family: picker.style.family
                                font.pixelSize: picker.smallSize
                                font.weight: adapterChip.chosen ? 610 : 500
                                font.variableAxes: ({"wght": adapterChip.chosen ? 610 : 500})
                                color: adapterChip.chosen ? picker.accent : picker.ink
                                horizontalAlignment: Text.AlignHCenter
                                verticalAlignment: Text.AlignVCenter
                                textFormat: Text.PlainText
                                elide: Text.ElideRight
                                maximumLineCount: 1
                            }
                        }
                    }
                }

                Rectangle {
                    id: notice
                    objectName: "connection-notice"
                    width: stack.width
                    visible: picker.notice !== ""
                    height: visible ? noticeText.implicitHeight + 16 : 0
                    radius: picker.material ? 12 : Math.min(8, picker.rowRadius)
                    color: picker.noticeError ? Qt.alpha(picker.danger, .12) : Qt.alpha(picker.ink, .055)
                    Text {
                        id: noticeText
                        anchors.fill: parent
                        anchors.margins: 8
                        text: picker.notice
                        font.family: picker.style.family
                        font.pixelSize: picker.smallSize
                        font.weight: 500
                        font.variableAxes: ({"wght": 500})
                        color: picker.noticeError ? picker.danger : picker.soft
                        textFormat: Text.PlainText
                        wrapMode: Text.Wrap
                        maximumLineCount: 3
                        elide: Text.ElideRight
                    }
                }
            }

            ListView {
                id: list
                objectName: "connection-list"
                anchors.left: parent.left
                anchors.right: parent.right
                anchors.top: stack.bottom
                anchors.topMargin: 5
                anchors.bottom: footer.top
                visible: picker.rows.length > 0
                clip: true
                model: picker.rows
                spacing: 2
                boundsBehavior: Flickable.StopAtBounds
                focus: false
                Controls.ScrollBar.vertical: Controls.ScrollBar {
                    id: scrollBar
                    width: 9
                    padding: 2
                    policy: list.contentHeight > list.height ? Controls.ScrollBar.AsNeeded : Controls.ScrollBar.AlwaysOff
                    contentItem: Rectangle {
                        implicitWidth: 4
                        implicitHeight: 32
                        radius: 2
                        color: scrollBar.pressed || scrollBar.hovered ? picker.accent : Qt.alpha(picker.ink, .28)
                    }
                    background: Item {}
                }
                delegate: picker.wifiMode ? wifiDelegate : btDelegate
            }
            Column {
                id: emptyState
                objectName: "connection-empty"
                visible: picker.rows.length === 0
                width: Math.min(body.width - 20, 330)
                anchors.top: stack.bottom
                anchors.topMargin: Math.max(16, (list.height - implicitHeight) / 2)
                anchors.horizontalCenter: parent.horizontalCenter
                spacing: 7
                Glyph {
                    anchors.horizontalCenter: parent.horizontalCenter
                    text: picker.kind === "bluetooth" ? "bluetooth" : "wifi"
                    font.pixelSize: 36
                    opacity: .45
                    visible: list.height > 210
                }
                Text {
                    width: parent.width
                    text: picker.emptyTitle
                    font.family: picker.style.family
                    font.pixelSize: picker.bodySize + 1
                    font.weight: 610
                    font.variableAxes: ({"wght": 610})
                    color: picker.ink
                    horizontalAlignment: Text.AlignHCenter
                    textFormat: Text.PlainText
                    wrapMode: Text.Wrap
                    maximumLineCount: 2
                }
                Text {
                    width: parent.width
                    text: picker.emptyDetail
                    font.family: picker.style.family
                    font.pixelSize: picker.smallSize
                    font.weight: 470
                    font.variableAxes: ({"wght": 470})
                    color: picker.soft
                    horizontalAlignment: Text.AlignHCenter
                    textFormat: Text.PlainText
                    wrapMode: Text.Wrap
                    maximumLineCount: 2
                }
                PillButton {
                    objectName: "connection-empty-refresh"
                    anchors.horizontalCenter: parent.horizontalCenter
                    visible: picker.refreshEnabled && list.height > 220
                    text: picker.refreshLabel
                    onClicked: picker.refresh()
                }
            }
            Item {
                id: footer
                anchors.left: parent.left
                anchors.right: parent.right
                anchors.bottom: parent.bottom
                height: 20
                Text {
                    anchors.right: parent.right
                    anchors.verticalCenter: parent.verticalCenter
                    text: I18n.t("Esc volta")
                    font.family: picker.style.family
                    font.pixelSize: Math.max(10, picker.smallSize - 2)
                    font.weight: 450
                    font.variableAxes: ({"wght": 450})
                    color: picker.soft
                    textFormat: Text.PlainText
                }
            }
        }
    }

    Component {
        id: wifiDelegate
        WifiRow { }
    }
    Component {
        id: btDelegate
        BluetoothRow { }
    }

    Keys.onEscapePressed: picker.goBack()
    Keys.onUpPressed: picker.scrollBy(-1)
    Keys.onDownPressed: picker.scrollBy(1)
    Keys.onPressed: event => {
        if (!list.visible) return
        if (event.key===Qt.Key_Home) list.positionViewAtBeginning()
        else if (event.key===Qt.Key_End) list.positionViewAtEnd()
        else if (event.key===Qt.Key_PageUp) picker.scrollBy(-4)
        else if (event.key===Qt.Key_PageDown) picker.scrollBy(4)
        else return
        event.accepted=true
    }
}
