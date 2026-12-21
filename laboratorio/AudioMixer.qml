pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Controls as Controls
import QtQuick.Layouts
import Quickshell
import Quickshell.Services.Pipewire
import "AudioRoutes.js" as AudioRoutes

// PipeWire audio mixer for outputs, inputs and per-app streams.
// Never alters audio outside a verified, unlocked desktop session or on startup.
Item {
    id: mixer
    required property var tools
    signal back()

    readonly property var host: tools ? tools.host : null
    readonly property var prefs: tools ? tools.prefs : null
    readonly property var theme: tools ? tools.theme : null
    readonly property bool sessionActive: !!tools.services?.desktop
    readonly property bool locked: !!(host && host.guard && (host.guard.locked || host.guard.secure))
    readonly property bool canControl: sessionActive && !locked && !(tools && tools.recording)
    readonly property bool pipewireReady: canControl && Pipewire.ready

    property string activeTab: "all"
    property int revision: 0
    property bool refreshQueued: false

    function scheduleRefresh(): void {
        if (refreshQueued) return
        refreshQueued = true
        Qt.callLater(function() {
            mixer.refreshQueued = false
            mixer.revision += 1
        })
    }

    DesktopSurface {
        id: skin
        theme: mixer.theme
        name: mixer.prefs ? mixer.prefs.controlsTheme : "material"
    }
    readonly property var style: skin.ui
    readonly property color ink: style.ink
    readonly property color soft: skin.material ? theme.faint : skin.muted
    readonly property color accent: style.accent
    readonly property color accentForeground: style.accentText
    readonly property color cardBg: skin.material ? Qt.alpha(ink, .085) : skin.cardColor
    readonly property color activeCardBg: Qt.alpha(accent, skin.material ? .15 : .14)
    readonly property color controlBg: skin.material ? Qt.alpha(ink, .11) : skin.button
    readonly property color borderLine: skin.material ? Qt.alpha(ink, .14) : skin.border
    readonly property color sliderTrack: skin.material ? theme.chip : Qt.alpha(ink, .20)
    readonly property int corner: skin.material ? Math.min(20, theme.curve) : skin.curve
    readonly property int btnRadius: skin.material ? 18 : skin.buttonRadius
    readonly property int pad: skin.mac ? 12 : skin.win ? 18 : skin.ubuntu ? 16 : 16
    readonly property bool compact: width < 380
    readonly property int animMs: prefs ? prefs.millis(120) : 0

    readonly property var liveNodes: canControl && Pipewire.nodes ? Pipewire.nodes.values : []
    readonly property var defaultSink: canControl ? Pipewire.defaultAudioSink : null
    readonly property var defaultSource: canControl ? Pipewire.defaultAudioSource : null
    readonly property var routes: {
        const _rev = revision
        if (!canControl) return { outputs: [], inputs: [], apps: [], tracked: [] }
        return AudioRoutes.collectRoutes(
            liveNodes,
            defaultSink,
            defaultSource,
            PwNodeType,
            {
                output: I18n.t("Saída de áudio"),
                input: I18n.t("Microfone"),
                app: I18n.t("Aplicativo")
            }
        )
    }

    readonly property var outputs: routes.outputs
    readonly property var inputs: routes.inputs
    readonly property var apps: routes.apps
    readonly property bool hasAnyRoutes: outputs.length > 0 || inputs.length > 0 || apps.length > 0

    PwObjectTracker {
        objects: mixer.canControl ? mixer.routes.tracked : []
    }

    function nodeAvailable(node: var): bool {
        if (!canControl || !Pipewire.ready || !node || !node.audio) return false
        if (node.ready === false) return false
        return AudioRoutes.isNodeAlive(node, liveNodes)
    }

    function ceiling(kind:string):real {
        return kind==="input" || kind==="recording" ? 1 : (tools.services?.maxVolume || 1)
    }
    function setNodeVolume(node: var, kind: string, value: real): void {
        if (!nodeAvailable(node)) return
        const clamped = AudioRoutes.clampVolume(value, ceiling(kind))
        try {
            node.audio.volume = clamped
            if ((prefs.setup?.volumeUnmute ?? true) && kind !== "input" && kind !== "recording" && clamped > 0 && node.audio.muted) {
                node.audio.muted = false
            }
        } catch (_err) {}
    }

    function toggleNodeMute(node: var): void {
        if (!nodeAvailable(node)) return
        if (typeof node.audio.muted !== "boolean") return
        try {
            node.audio.muted = !node.audio.muted
        } catch (_err) {}
    }

    function setDefaultNode(node: var, kind: string): void {
        if (!nodeAvailable(node)) return
        if (AudioRoutes.isMonitorNode(node)) return
        const detected = AudioRoutes.classifyNode(node, PwNodeType)
        if (kind === "output" && detected === "output") {
            try { Pipewire.preferredDefaultAudioSink = node } catch (_err) {}
        } else if (kind === "input" && detected === "input") {
            try { Pipewire.preferredDefaultAudioSource = node } catch (_err) {}
        }
    }

    function enter(): void {
        backButton.forceActiveFocus(Qt.TabFocusReason)
    }

    function key(event: var): void {
        if (!event) return
        const k = event.key
        if (k === Qt.Key_Escape || k === Qt.Key_Back) {
            event.accepted = true
            back()
            return
        }
        if (k === Qt.Key_Backspace) {
            event.accepted = true
            back()
            return
        }
        if (k === Qt.Key_1) { activeTab = "all"; event.accepted = true; return }
        if (k === Qt.Key_2) { activeTab = "outputs"; event.accepted = true; return }
        if (k === Qt.Key_3) { activeTab = "inputs"; event.accepted = true; return }
        if (k === Qt.Key_4) { activeTab = "apps"; event.accepted = true; return }
        event.accepted = false
    }

    focus: true
    Keys.onPressed: event => key(event)

    component Label: Text {
        font.family: mixer.style.family
        font.pixelSize: mixer.compact ? 12 : 13
        font.weight: 520
        color: mixer.ink
        textFormat: Text.PlainText
        elide: Text.ElideRight
        maximumLineCount: 1
        verticalAlignment: Text.AlignVCenter
    }

    component Glyph: Text {
        font.family: mixer.theme ? mixer.theme.symbolFamily : ""
        font.features: ({"liga": 1})
        font.pixelSize: 19
        color: mixer.ink
        horizontalAlignment: Text.AlignHCenter
        verticalAlignment: Text.AlignVCenter
        Accessible.ignored: true
    }

    component IconBtn: Controls.AbstractButton {
        id: btn
        required property string symbol
        required property string title
        property bool active: false
        property bool flat: false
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
            radius: skin.material || skin.ubuntu ? height / 2 : Math.min(8, mixer.btnRadius)
            color: btn.active ? mixer.accent
                : btn.hovered ? Qt.alpha(mixer.ink, .16)
                : btn.flat ? "transparent" : mixer.controlBg
            border.width: btn.visualFocus ? 2 : 0
            border.color: btn.active ? mixer.ink : mixer.accent
            Behavior on color { ColorAnimation { duration: mixer.animMs } }
        }
        contentItem: Glyph {
            text: btn.symbol
            font.pixelSize: 19
            color: btn.active ? mixer.accentForeground : mixer.ink
        }
    }

    component TabPill: Controls.AbstractButton {
        id: tab
        required property string tabId
        required property string label
        property int count: 0
        readonly property bool selected: mixer.activeTab === tabId
        Layout.fillWidth: true
        implicitHeight: 30
        hoverEnabled: true
        focusPolicy: Qt.StrongFocus
        Accessible.name: label
        Accessible.checkable: true
        Accessible.checked: selected
        Keys.onReturnPressed: click()
        Keys.onEnterPressed: click()
        onClicked: mixer.activeTab = tabId
        background: Rectangle {
            radius: skin.material || skin.ubuntu ? height / 2 : Math.min(8, mixer.btnRadius)
            color: tab.selected ? mixer.accent : tab.hovered ? Qt.alpha(mixer.ink, .14) : mixer.cardBg
            border.width: tab.visualFocus ? 2 : (skin.material ? 0 : 1)
            border.color: tab.visualFocus ? (tab.selected ? mixer.ink : mixer.accent) : mixer.borderLine
            Behavior on color { ColorAnimation { duration: mixer.animMs } }
        }
        contentItem: Label {
            text: tab.count > 0 ? tab.label + " (" + tab.count + ")" : tab.label
            horizontalAlignment: Text.AlignHCenter
            font.pixelSize: mixer.compact ? 11 : 12
            font.weight: tab.selected ? 640 : 520
            color: tab.selected ? mixer.accentForeground : mixer.ink
        }
    }

    component SectionTitle: RowLayout {
        id: sec
        required property string symbol
        required property string title
        property int count: 0
        width: parent ? parent.width : 0
        height: 24
        spacing: 6
        Glyph {
            text: sec.symbol
            font.pixelSize: 16
            color: mixer.accent
        }
        Label {
            Layout.fillWidth: true
            text: sec.title
            font.pixelSize: 12
            font.weight: 660
            color: mixer.soft
        }
        Label {
            visible: sec.count > 0
            text: String(sec.count)
            font.pixelSize: 11
            color: mixer.soft
        }
    }

    component EmptyNote: Rectangle {
        id: emptyCard
        required property string symbol
        required property string headline
        property string detail: ""
        width: parent ? parent.width : 0
        implicitHeight: noteCol.implicitHeight + 24
        radius: Math.min(16, mixer.corner)
        color: mixer.cardBg
        border.width: 1
        border.color: mixer.borderLine
        Column {
            id: noteCol
            x: 14
            y: 12
            width: parent.width - 28
            spacing: 5
            Glyph {
                anchors.horizontalCenter: parent.horizontalCenter
                text: emptyCard.symbol
                font.pixelSize: 24
                color: mixer.soft
            }
            Label {
                width: parent.width
                horizontalAlignment: Text.AlignHCenter
                text: emptyCard.headline
                font.weight: 600
                wrapMode: Text.WordWrap
                maximumLineCount: 2
            }
            Label {
                visible: !!emptyCard.detail
                width: parent.width
                horizontalAlignment: Text.AlignHCenter
                text: emptyCard.detail
                font.pixelSize: 12
                font.weight: 440
                color: mixer.soft
                wrapMode: Text.WordWrap
                maximumLineCount: 3
            }
        }
    }

    component RouteRow: Rectangle {
        id: row
        required property var entry
        readonly property var node: entry ? entry.node : null
        readonly property var audio: node ? node.audio : null
        readonly property bool live: mixer.canControl && !!audio && (!node || node.ready !== false)
        readonly property bool muted: !!(audio ? audio.muted : (entry && entry.muted))
        readonly property real currentVolume: AudioRoutes.clampVolume(
            audio && typeof audio.volume === "number" ? audio.volume : (entry ? entry.volume : 0),
            Math.max(1.5,mixer.ceiling(kind))
        )
        readonly property int percent: AudioRoutes.volumePercent(currentVolume)
        readonly property bool isDevice: entry && (entry.kind === "output" || entry.kind === "input")
        readonly property bool isDefault: !!(entry && entry.isDefault)
        readonly property string kind: entry ? entry.kind : "output"

        width: parent ? parent.width : 0
        implicitHeight: rowCol.implicitHeight + 18
        radius: Math.min(16, mixer.corner)
        color: isDefault ? mixer.activeCardBg : mixer.cardBg
        border.width: isDefault ? 1 : (skin.material ? 0 : 1)
        border.color: isDefault ? Qt.alpha(mixer.accent, .48) : mixer.borderLine

        Connections {
            target: row.node
            function onPropertiesChanged(): void { mixer.scheduleRefresh() }
            function onReadyChanged(): void { mixer.scheduleRefresh() }
        }

        Column {
            id: rowCol
            x: 11
            y: 9
            width: parent.width - 22
            spacing: 6

            RowLayout {
                width: parent.width
                spacing: 8

                Glyph {
                    text: AudioRoutes.iconForNode(row.node, row.kind, row.muted)
                    font.pixelSize: 19
                    color: row.isDefault ? mixer.accent : mixer.ink
                }

                Column {
                    Layout.fillWidth: true
                    spacing: 1
                    Label {
                        width: parent.width
                        text: row.entry ? row.entry.title : ""
                        font.weight: row.isDefault ? 640 : 540
                    }
                    Label {
                        visible: !!text
                        width: parent.width
                        font.pixelSize: 11
                        font.weight: 440
                        color: mixer.soft
                        text: row.entry && row.entry.subtitle ? row.entry.subtitle
                            : row.kind === "recording" ? I18n.t("Gravando")
                            : row.kind === "playback" ? I18n.t("Reprodução") : ""
                    }
                }

                Controls.AbstractButton {
                    id: defaultBtn
                    visible: row.isDevice
                    enabled: row.live && !row.isDefault
                    hoverEnabled: true
                    focusPolicy: Qt.StrongFocus
                    padding: 0
                    implicitHeight: 26
                    implicitWidth: defaultBadgeRow.implicitWidth + 16
                    Accessible.name: row.isDefault
                        ? I18n.t("Padrão")
                        : (row.kind === "input" ? I18n.t("Definir como entrada padrão") : I18n.t("Definir como saída padrão"))
                    Accessible.checkable: true
                    Accessible.checked: row.isDefault
                    Controls.ToolTip.visible: hovered && !row.isDefault
                    Controls.ToolTip.text: row.kind === "input"
                        ? I18n.t("Definir como entrada padrão")
                        : I18n.t("Definir como saída padrão")
                    Controls.ToolTip.delay: 400
                    Keys.onReturnPressed: click()
                    Keys.onEnterPressed: click()
                    onClicked: mixer.setDefaultNode(row.node, row.kind)
                    background: Rectangle {
                        radius: height / 2
                        color: row.isDefault ? mixer.accent
                            : defaultBtn.hovered ? Qt.alpha(mixer.accent, .22) : Qt.alpha(mixer.ink, .10)
                        border.width: defaultBtn.visualFocus ? 2 : 0
                        border.color: mixer.ink
                    }
                    contentItem: Item {
                        Row {
                            id: defaultBadgeRow
                            anchors.centerIn: parent
                            spacing: 4
                            Glyph {
                                visible: row.isDefault
                                text: "check"
                                font.pixelSize: 14
                                color: mixer.accentForeground
                                anchors.verticalCenter: parent.verticalCenter
                            }
                            Label {
                                text: row.isDefault ? I18n.t("Padrão") : I18n.t("Usar")
                                font.pixelSize: 11
                                font.weight: 620
                                color: row.isDefault ? mixer.accentForeground : mixer.ink
                                anchors.verticalCenter: parent.verticalCenter
                            }
                        }
                    }
                }
            }

            RowLayout {
                width: parent.width
                spacing: 6

                IconBtn {
                    id: muteBtn
                    implicitWidth: 30
                    implicitHeight: 30
                    enabled: row.live
                    active: row.live && !row.muted
                    symbol: row.kind === "input" || row.kind === "recording"
                        ? (row.muted ? "mic_off" : "mic")
                        : (row.muted ? "volume_off" : "volume_up")
                    title: row.muted ? I18n.t("Ativar som") : I18n.t("Silenciar")
                    onClicked: mixer.toggleNodeMute(row.node)
                }

                Controls.Slider {
                    id: volSlider
                    Layout.fillWidth: true
                    implicitHeight: 30
                    enabled: row.live
                    focusPolicy: Qt.StrongFocus
                    from: 0
                    to: mixer.ceiling(row.kind)
                    stepSize: 0.01
                    Accessible.name: row.entry ? row.entry.title : I18n.t("Volume")
                    Accessible.description: row.live ? (row.percent + "%") : I18n.t("Indisponível")
                    onMoved: mixer.setNodeVolume(row.node, row.kind, value)
                    Binding {
                        target: volSlider
                        property: "value"
                        value: row.currentVolume
                        when: !volSlider.pressed
                    }
                    background: Rectangle {
                        x: volSlider.leftPadding
                        width: volSlider.availableWidth
                        anchors.verticalCenter: parent.verticalCenter
                        height: skin.material ? 12 : skin.mac ? 14 : skin.ubuntu ? 7 : 4
                        radius: height / 2
                        color: mixer.sliderTrack
                        Rectangle {
                            height: parent.height
                            width: volSlider.visualPosition * parent.width
                            radius: parent.radius
                            color: row.muted ? Qt.alpha(mixer.ink, .35) : (skin.mac ? "white" : mixer.accent)
                        }
                    }
                    handle: Rectangle {
                        visible: volSlider.enabled
                        x: volSlider.leftPadding + volSlider.visualPosition * (volSlider.availableWidth - width)
                        anchors.verticalCenter: parent.verticalCenter
                        width: skin.material ? 8 : 16
                        height: skin.material ? 24 : 16
                        radius: width / 2
                        color: skin.material ? mixer.accent : "white"
                        border.width: volSlider.visualFocus ? 2 : 1
                        border.color: volSlider.visualFocus ? mixer.ink : Qt.alpha(mixer.ink, .32)
                    }
                }

                Label {
                    Layout.preferredWidth: 38
                    horizontalAlignment: Text.AlignRight
                    font.pixelSize: 12
                    color: row.muted ? mixer.soft : mixer.ink
                    text: row.live ? (row.percent + "%") : "—"
                }
            }
        }
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: mixer.pad
        spacing: 10

        RowLayout {
            Layout.fillWidth: true
            spacing: 8

            IconBtn {
                id: backButton
                objectName: "mixer-back"
                symbol: "arrow_back"
                title: I18n.t("Voltar")
                onClicked: mixer.back()
            }

            Label {
                Layout.fillWidth: true
                text: I18n.t("Mixer de áudio")
                font.pixelSize: skin.material ? 18 : 16
                font.weight: 660
            }

            IconBtn {
                objectName: "mixer-close"
                symbol: "close"
                title: I18n.t("Fechar")
                flat: !skin.material && !skin.ubuntu
                onClicked: if (mixer.tools) mixer.tools.dismiss()
            }
        }

        RowLayout {
            Layout.fillWidth: true
            spacing: 6
            visible: mixer.pipewireReady

            TabPill { tabId: "all"; label: I18n.t("Tudo") }
            TabPill { tabId: "outputs"; label: I18n.t("Saídas"); count: mixer.outputs.length }
            TabPill { tabId: "inputs"; label: I18n.t("Entradas"); count: mixer.inputs.length }
            TabPill { tabId: "apps"; label: I18n.t("Aplicativos"); count: mixer.apps.length }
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
                width: Math.max(0, scrollArea.width - (scrollArea.contentHeight > scrollArea.height ? 8 : 0))
                spacing: 10

                EmptyNote {
                    visible: !mixer.canControl
                    symbol: mixer.locked ? "lock" : "tune"
                    headline: mixer.locked ? I18n.t("Áudio bloqueado") : I18n.t("Mixer disponível na sessão")
                    detail: mixer.locked
                        ? I18n.t("Desbloqueie a tela para ajustar dispositivos e volumes.")
                        : I18n.t("No editor ou sem sessão verificada, o áudio do sistema não é alterado.")
                }

                EmptyNote {
                    visible: mixer.canControl && !mixer.pipewireReady
                    symbol: "volume_off"
                    headline: I18n.t("Áudio indisponível")
                    detail: I18n.t("O serviço PipeWire não está pronto nesta sessão.")
                }

                EmptyNote {
                    visible: mixer.pipewireReady && !mixer.hasAnyRoutes && mixer.activeTab === "all"
                    symbol: "volume_off"
                    headline: I18n.t("Nenhum dispositivo de áudio")
                    detail: I18n.t("Conecte uma saída, um microfone ou reproduza áudio em um aplicativo.")
                }

                Column {
                    visible: mixer.pipewireReady && (mixer.activeTab === "all" || mixer.activeTab === "outputs")
                        && (mixer.outputs.length > 0 || mixer.activeTab === "outputs")
                    width: parent.width
                    spacing: 6

                    SectionTitle {
                        symbol: "volume_up"
                        title: I18n.t("Saídas")
                        count: mixer.outputs.length
                    }
                    EmptyNote {
                        visible: mixer.outputs.length === 0
                        symbol: "volume_off"
                        headline: I18n.t("Nenhuma saída de áudio conectada")
                    }
                    Repeater {
                        model: mixer.outputs
                        delegate: RouteRow {
                            required property var modelData
                            entry: modelData
                        }
                    }
                }

                Column {
                    visible: mixer.pipewireReady && (mixer.activeTab === "all" || mixer.activeTab === "inputs")
                        && (mixer.inputs.length > 0 || mixer.activeTab === "inputs")
                    width: parent.width
                    spacing: 6

                    SectionTitle {
                        symbol: "mic"
                        title: I18n.t("Entradas")
                        count: mixer.inputs.length
                    }
                    EmptyNote {
                        visible: mixer.inputs.length === 0
                        symbol: "mic_off"
                        headline: I18n.t("Nenhum microfone conectado")
                    }
                    Repeater {
                        model: mixer.inputs
                        delegate: RouteRow {
                            required property var modelData
                            entry: modelData
                        }
                    }
                }

                Column {
                    visible: mixer.pipewireReady && (mixer.activeTab === "all" || mixer.activeTab === "apps")
                        && (mixer.apps.length > 0 || mixer.activeTab === "apps")
                    width: parent.width
                    spacing: 6

                    SectionTitle {
                        symbol: "graphic_eq"
                        title: I18n.t("Aplicativos")
                        count: mixer.apps.length
                    }
                    EmptyNote {
                        visible: mixer.apps.length === 0
                        symbol: "music_off"
                        headline: I18n.t("Nenhum aplicativo usando áudio")
                    }
                    Repeater {
                        model: mixer.apps
                        delegate: RouteRow {
                            required property var modelData
                            entry: modelData
                        }
                    }
                }
            }
        }
    }
}
