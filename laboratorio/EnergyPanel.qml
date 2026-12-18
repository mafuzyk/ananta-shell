pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Controls as Controls
import QtQuick.Layouts
import "EnergyReadings.js" as Readings

// Energy detail panel for the control center (448 x 582, inside the same
// detail card as AudioMixer). It only reads battery, profile and peripheral
// snapshots from tools.energy; the single write is the profile chosen by an
// explicit pointer or keyboard activation while services.canChange is true.
Item {
    id: panel
    objectName: "energy-panel"
    required property var tools
    signal back()
    implicitWidth: 448
    implicitHeight: 582

    readonly property var host: tools ? tools.host : null
    readonly property var prefs: tools ? tools.prefs : null
    readonly property var theme: tools ? tools.theme : null
    readonly property var energy: tools ? tools.energy : null
    readonly property bool serviceReady: !!energy && energy.desktop === true
    readonly property bool canChange: serviceReady && energy.canChange === true
    readonly property bool showBattery: serviceReady && energy.visibleBattery === true
    readonly property int displayPercent: showBattery ? energy.percent : -1
    readonly property real displayFraction: Readings.chargeFraction(displayPercent)
    readonly property int lowThreshold: serviceReady ? energy.lowThreshold : 20
    readonly property int criticalThreshold: serviceReady ? energy.criticalThreshold : 8
    readonly property bool alertsEnabled: serviceReady && energy.alertsEnabled === true
    readonly property bool chargeCritical: showBattery && displayPercent >= 0 && displayPercent <= criticalThreshold
    readonly property string batteryTitle: showBattery ? energy.batteryTitle : I18n.t("Bateria")
    readonly property string percentText: showBattery && displayPercent >= 0 ? displayPercent + "%" : "—"
    readonly property string modeText: showBattery ? (energy.modeLabel || "") : ""
    readonly property string batteryIcon: showBattery ? energy.batteryIcon : "battery_full"
    readonly property string healthText: showBattery ? energy.healthLabel : I18n.t("Não informada")
    readonly property string degradationNotice: serviceReady && energy.degradationNotice ? energy.degradationNotice : ""
    readonly property string performanceNote: serviceReady && energy.performanceNote ? energy.performanceNote : ""
    readonly property string holdNote: serviceReady && energy.holdNote ? energy.holdNote : ""
    readonly property var profileOptions: serviceReady && energy.profileOptions ? energy.profileOptions : []
    readonly property var peripherals: {
        if (!serviceReady || !energy.peripherals) return []
        const primaryId = energy.primary ? energy.primary.id : ""
        return energy.peripherals.filter(entry => !primaryId || entry.id !== primaryId)
    }
    readonly property var extraBatteries: {
        if (!serviceReady || !energy.batteries) return []
        const primaryId = energy.primary ? energy.primary.id : ""
        return energy.batteries.filter(entry => !primaryId || entry.id !== primaryId)
    }
    readonly property string alertsNote: {
        if (!serviceReady) return ""
        return alertsEnabled
            ? I18n.t("Avisos de bateria fraca em %1% e crítica em %2%.", [lowThreshold, criticalThreshold])
            : I18n.t("Avisos de bateria desativados nos ajustes.")
    }

    DesktopSurface {
        id: skin
        theme: panel.theme
        name: panel.prefs ? panel.prefs.controlsTheme : "material"
    }
    readonly property var style: skin.ui
    readonly property bool material: skin.material
    readonly property color ink: style.ink
    readonly property color soft: material ? theme.faint : skin.muted
    readonly property color accent: style.accent
    readonly property color accentForeground: style.accentText
    readonly property color focusColor: material ? accent : style.link
    readonly property color cardBg: material ? Qt.alpha(ink, .085) : skin.cardColor
    readonly property color activeCardBg: Qt.alpha(accent, material ? .15 : .14)
    readonly property color controlBg: material ? Qt.alpha(ink, .11) : skin.button
    readonly property color borderLine: material ? Qt.alpha(ink, .14) : skin.border
    readonly property color trackBg: material ? theme.chip : Qt.alpha(ink, .20)
    readonly property int corner: material ? Math.min(20, theme.curve) : skin.curve
    readonly property int btnRadius: material ? 18 : skin.buttonRadius
    readonly property int pad: skin.mac ? 12 : skin.win ? 18 : skin.ubuntu ? 16 : 16
    readonly property bool compact: width > 0 && width < 380
    readonly property int bodySize: material ? 15 : skin.textSize
    readonly property int smallSize: material ? 13 : Math.max(11, skin.textSize - 2)
    readonly property int animMs: prefs ? prefs.millis(120) : 0

    focus: true
    Keys.onPressed: event => key(event)

    function enter(): void {
        backButton.forceActiveFocus(Qt.TabFocusReason)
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
            if (moveProfileFocus(pressed === Qt.Key_Down ? 1 : -1)) event.accepted = true
            return
        }
        if (pressed === Qt.Key_Tab || pressed === Qt.Key_Backtab) {
            const backwards = pressed === Qt.Key_Backtab || (event.modifiers & Qt.ShiftModifier) !== 0
            if (cycleFocus(backwards ? -1 : 1)) event.accepted = true
            return
        }
        event.accepted = false
    }

    // Tab and Shift+Tab wrap inside the panel: back, usable profiles, close.
    function cycleFocus(delta: int): bool {
        const profiles = profileButtons()
        const ring = [backButton].concat(profiles, [closeButton])
        const index = ring.findIndex(entry => entry.activeFocus)
        if (index < 0) return false
        const next = ring[(index + delta + ring.length) % ring.length]
        if (!next) return false
        next.forceActiveFocus(Qt.TabFocusReason)
        if (profiles.includes(next)) reveal(next)
        return true
    }

    function profileButtons(): var {
        const out = []
        for (let i = 0; i < profileRepeater.count; ++i) {
            const button = profileRepeater.itemAt(i)
            if (button && button.enabled && button.visible) out.push(button)
        }
        return out
    }

    function moveProfileFocus(delta: int): bool {
        const buttons = profileButtons()
        if (!buttons.length) return false
        let index = buttons.findIndex(button => button.activeFocus)
        if (index < 0) index = delta > 0 ? -1 : 0
        const next = buttons[(index + delta + buttons.length) % buttons.length]
        if (!next) return false
        next.forceActiveFocus(Qt.TabFocusReason)
        reveal(next)
        return true
    }

    // Keeps a focused profile option inside the scroll viewport.
    function reveal(item: var): void {
        if (!item) return
        const top = item.mapToItem(body, 0, 0).y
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

    function select(id: string): void {
        if (!serviceReady || !canChange || !energy) return
        energy.selectProfile(id)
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
        implicitWidth: 34
        implicitHeight: 34
        hoverEnabled: true
        focusPolicy: Qt.StrongFocus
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
            font.pixelSize: 19
            color: panel.ink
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
            color: panel.accent
        }
        Label {
            Layout.fillWidth: true
            text: sec.title
            font.pixelSize: 12
            font.weight: 660
            color: panel.soft
        }
        Label {
            visible: sec.count > 0
            text: String(sec.count)
            font.pixelSize: 11
            color: panel.soft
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
        border.width: 1
        border.color: panel.borderLine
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
                color: panel.soft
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
                font.pixelSize: panel.smallSize
                font.weight: 440
                color: panel.soft
                wrapMode: Text.WordWrap
                maximumLineCount: 4
            }
        }
    }

    component ProfileOption: Controls.AbstractButton {
        id: optionBtn
        required property var entry
        readonly property bool chosen: !!entry && entry.selected === true
        readonly property bool usable: !!entry && entry.available !== false
        objectName: "energy-profile-" + (entry ? entry.id : "")
        width: parent ? parent.width : 0
        implicitHeight: panel.compact ? 64 : 68
        hoverEnabled: true
        focusPolicy: Qt.StrongFocus
        enabled: panel.canChange && usable
        opacity: enabled ? 1 : (usable ? .62 : .5)
        Accessible.name: entry ? I18n.t(entry.label) : ""
        Accessible.description: entry ? I18n.t(entry.description) : ""
        Accessible.checkable: true
        Accessible.checked: chosen
        Keys.onReturnPressed: click()
        Keys.onEnterPressed: click()
        onClicked: if (entry) panel.select(entry.id)
        onActiveFocusChanged: if (activeFocus) panel.reveal(optionBtn)
        background: Rectangle {
            radius: Math.min(18, panel.corner)
            color: optionBtn.chosen ? panel.activeCardBg
                : optionBtn.hovered && optionBtn.enabled ? Qt.alpha(panel.ink, .09)
                : panel.cardBg
            border.width: optionBtn.visualFocus ? 2 : (optionBtn.chosen ? 1 : (skin.material ? 0 : 1))
            border.color: optionBtn.visualFocus ? panel.focusColor
                : (optionBtn.chosen ? Qt.alpha(panel.accent, .52) : panel.borderLine)
            Behavior on color { ColorAnimation { duration: panel.animMs } }
        }
        contentItem: Item {
            RowLayout {
                anchors.fill: parent
                anchors.leftMargin: 12
                anchors.rightMargin: 12
                spacing: 10
                Rectangle {
                    Layout.preferredWidth: 34
                    Layout.preferredHeight: 34
                    radius: 17
                    color: optionBtn.chosen ? panel.accent : Qt.alpha(panel.ink, .08)
                    Glyph {
                        anchors.centerIn: parent
                        text: optionBtn.entry && optionBtn.entry.icon ? optionBtn.entry.icon : "tune"
                        font.pixelSize: 19
                        color: optionBtn.chosen ? panel.accentForeground : panel.ink
                    }
                }
                Column {
                    Layout.fillWidth: true
                    spacing: 1
                    Label {
                        width: parent.width
                        text: optionBtn.entry ? I18n.t(optionBtn.entry.label) : ""
                        font.pixelSize: panel.bodySize
                        font.weight: optionBtn.chosen ? 660 : 560
                        color: panel.ink
                    }
                    Label {
                        width: parent.width
                        text: optionBtn.entry ? I18n.t(optionBtn.entry.description) : ""
                        font.pixelSize: panel.smallSize
                        font.weight: 440
                        color: panel.soft
                    }
                }
                Glyph {
                    visible: optionBtn.chosen
                    text: "check"
                    font.pixelSize: 20
                    color: panel.accent
                }
                Label {
                    visible: !optionBtn.usable
                    text: I18n.t("Indisponível")
                    font.pixelSize: panel.smallSize - 1
                    color: panel.soft
                }
            }
        }
    }

    component DeviceRow: Rectangle {
        id: deviceRow
        required property var entry
        required property string heading
        width: parent ? parent.width : 0
        implicitHeight: deviceCol.implicitHeight + 18
        radius: Math.min(16, panel.corner)
        color: panel.cardBg
        border.width: skin.material ? 0 : 1
        border.color: panel.borderLine
        RowLayout {
            id: deviceCol
            x: 12
            y: 9
            width: parent.width - 24
            spacing: 10
            Glyph {
                text: deviceRow.entry && deviceRow.entry.icon ? deviceRow.entry.icon : "devices"
                font.pixelSize: 20
                color: panel.accent
            }
            Column {
                Layout.fillWidth: true
                spacing: 1
                Label {
                    width: parent.width
                    text: deviceRow.heading
                    font.weight: 560
                    color: panel.ink
                }
                Label {
                    width: parent.width
                    visible: !!text
                    text: panel.serviceReady && panel.energy ? panel.energy.statusLabel(deviceRow.entry) : ""
                    font.pixelSize: panel.smallSize
                    font.weight: 440
                    color: panel.soft
                }
            }
            Label {
                text: deviceRow.entry && deviceRow.entry.percent >= 0 ? deviceRow.entry.percent + "%" : "—"
                font.pixelSize: panel.bodySize
                font.weight: 640
                color: panel.ink
            }
        }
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
                objectName: "energy-back"
                symbol: "arrow_back"
                title: I18n.t("Voltar")
                onClicked: panel.back()
            }

            Label {
                Layout.fillWidth: true
                text: I18n.t("Energia")
                font.pixelSize: skin.material ? 18 : 16
                font.weight: 660
            }

            IconBtn {
                id: closeButton
                objectName: "energy-close"
                symbol: "close"
                title: I18n.t("Fechar")
                flat: !skin.material && !skin.ubuntu
                onClicked: if (panel.tools) panel.tools.dismiss()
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
                width: Math.max(0, scrollArea.width - (scrollArea.contentHeight > scrollArea.height ? 8 : 0))
                spacing: 10

                EmptyNote {
                    visible: !panel.serviceReady
                    symbol: "power_settings_new"
                    headline: I18n.t("Energia indisponível")
                    detail: I18n.t("O estado da bateria e os perfis de energia só ficam disponíveis em uma sessão verificada do desktop.")
                }

                EmptyNote {
                    visible: panel.serviceReady && !panel.showBattery
                    symbol: "battery_full"
                    headline: I18n.t("Sem bateria")
                    detail: I18n.t("Nenhuma bateria foi encontrada nesta sessão. Os perfis de energia continuam disponíveis.")
                }

                Rectangle {
                    id: batteryCard
                    visible: panel.showBattery
                    width: parent ? parent.width : 0
                    implicitHeight: batteryCol.implicitHeight + 28
                    radius: Math.min(20, panel.corner)
                    color: panel.chargeCritical ? Qt.alpha(skin.error, .13) : panel.cardBg
                    border.width: panel.chargeCritical ? 1 : (skin.material ? 0 : 1)
                    border.color: panel.chargeCritical ? Qt.alpha(skin.error, .45) : panel.borderLine
                    Behavior on color { ColorAnimation { duration: panel.animMs } }

                    Column {
                        id: batteryCol
                        x: 14
                        y: 14
                        width: parent.width - 28
                        spacing: 10

                        RowLayout {
                            width: parent.width
                            spacing: 12

                            Rectangle {
                                Layout.preferredWidth: 54
                                Layout.preferredHeight: 54
                                radius: 27
                                color: panel.chargeCritical ? Qt.alpha(skin.error, .18) : Qt.alpha(panel.accent, .16)
                                Glyph {
                                    anchors.centerIn: parent
                                    text: panel.batteryIcon
                                    font.pixelSize: 28
                                    color: panel.chargeCritical ? skin.error : panel.accent
                                }
                            }

                            Column {
                                Layout.fillWidth: true
                                spacing: 1

                                Label {
                                    width: parent.width
                                    text: panel.batteryTitle
                                    font.pixelSize: panel.smallSize
                                    font.weight: 560
                                    color: panel.soft
                                }
                                Label {
                                    width: parent.width
                                    text: panel.percentText
                                    font.pixelSize: panel.compact ? 28 : 32
                                    font.weight: 700
                                    color: panel.ink
                                }
                                Label {
                                    width: parent.width
                                    visible: !!text
                                    text: panel.modeText
                                    font.pixelSize: panel.smallSize
                                    font.weight: 480
                                    color: panel.soft
                                    wrapMode: Text.WordWrap
                                    maximumLineCount: 2
                                    elide: Text.ElideNone
                                }
                            }
                        }

                        Rectangle {
                            width: parent.width
                            height: skin.ubuntu ? 8 : 10
                            radius: height / 2
                            color: panel.trackBg

                            Rectangle {
                                height: parent.height
                                width: parent.width * panel.displayFraction
                                radius: height / 2
                                color: panel.chargeCritical ? skin.error : panel.accent
                                Behavior on width { NumberAnimation { duration: panel.animMs; easing.type: Easing.OutCubic } }
                                Behavior on color { ColorAnimation { duration: panel.animMs } }
                            }
                        }

                        RowLayout {
                            width: parent.width
                            spacing: 8

                            Glyph {
                                text: "favorite"
                                font.pixelSize: 17
                                color: panel.soft
                            }
                            Label {
                                Layout.fillWidth: true
                                text: I18n.t("Saúde da bateria")
                                font.pixelSize: panel.smallSize
                                font.weight: 480
                                color: panel.soft
                            }
                            Label {
                                text: panel.healthText
                                font.pixelSize: panel.smallSize
                                font.weight: 620
                                color: panel.ink
                            }
                        }
                    }
                }

                EmptyNote {
                    visible: panel.serviceReady && !panel.canChange
                    symbol: "lock"
                    headline: I18n.t("Perfis de energia bloqueados")
                    detail: I18n.t("Desbloqueie a tela e saia do editor para trocar o perfil de energia.")
                }

                Column {
                    visible: panel.serviceReady && panel.profileOptions.length > 0
                    width: parent ? parent.width : 0
                    spacing: 6

                    SectionTitle {
                        symbol: "tune"
                        title: I18n.t("Perfis de energia")
                    }

                    Rectangle {
                        visible: panel.degradationNotice.length > 0
                        width: parent ? parent.width : 0
                        implicitHeight: warningRow.implicitHeight + 20
                        radius: Math.min(16, panel.corner)
                        color: Qt.alpha(skin.error, .13)
                        border.width: 1
                        border.color: Qt.alpha(skin.error, .42)

                        RowLayout {
                            id: warningRow
                            x: 12
                            y: 10
                            width: parent.width - 24
                            spacing: 8

                            Glyph {
                                Layout.alignment: Qt.AlignTop
                                text: "error_outline"
                                font.pixelSize: 19
                                color: skin.error
                            }
                            Label {
                                Layout.fillWidth: true
                                text: panel.degradationNotice
                                font.pixelSize: panel.smallSize
                                font.weight: 520
                                wrapMode: Text.WordWrap
                                maximumLineCount: 3
                                elide: Text.ElideNone
                            }
                        }
                    }

                    Repeater {
                        id: profileRepeater
                        model: panel.profileOptions
                        delegate: ProfileOption {
                            required property var modelData
                            entry: modelData
                        }
                    }

                    RowLayout {
                        visible: panel.performanceNote.length > 0
                        width: parent ? parent.width : 0
                        spacing: 6

                        Glyph {
                            text: "info"
                            font.pixelSize: 16
                            color: panel.soft
                        }
                        Label {
                            Layout.fillWidth: true
                            text: panel.performanceNote
                            font.pixelSize: panel.smallSize
                            font.weight: 440
                            color: panel.soft
                            wrapMode: Text.WordWrap
                            maximumLineCount: 3
                            elide: Text.ElideNone
                        }
                    }

                    RowLayout {
                        visible: panel.holdNote.length > 0
                        width: parent ? parent.width : 0
                        spacing: 6

                        Glyph {
                            text: "info"
                            font.pixelSize: 16
                            color: panel.soft
                        }
                        Label {
                            Layout.fillWidth: true
                            text: panel.holdNote
                            font.pixelSize: panel.smallSize
                            font.weight: 440
                            color: panel.soft
                            wrapMode: Text.WordWrap
                            maximumLineCount: 3
                            elide: Text.ElideNone
                        }
                    }
                }

                Rectangle {
                    visible: panel.serviceReady && panel.alertsNote.length > 0
                    width: parent ? parent.width : 0
                    implicitHeight: alertsRow.implicitHeight + 20
                    radius: Math.min(16, panel.corner)
                    color: panel.cardBg
                    border.width: skin.material ? 0 : 1
                    border.color: panel.borderLine

                    RowLayout {
                        id: alertsRow
                        x: 12
                        y: 10
                        width: parent.width - 24
                        spacing: 8

                        Glyph {
                            text: panel.alertsEnabled ? "notifications_active" : "notifications_off"
                            font.pixelSize: 18
                            color: panel.alertsEnabled ? panel.accent : panel.soft
                        }
                        Label {
                            Layout.fillWidth: true
                            text: panel.alertsNote
                            font.pixelSize: panel.smallSize
                            font.weight: 480
                            color: panel.ink
                            wrapMode: Text.WordWrap
                            maximumLineCount: 3
                            elide: Text.ElideNone
                        }
                    }
                }

                Column {
                    visible: panel.extraBatteries.length > 0
                    width: parent ? parent.width : 0
                    spacing: 6

                    SectionTitle {
                        symbol: "battery_full"
                        title: I18n.t("Baterias")
                        count: panel.extraBatteries.length
                    }
                    Repeater {
                        model: panel.extraBatteries
                        delegate: DeviceRow {
                            required property var modelData
                            required property int index
                            entry: modelData
                            heading: modelData.model || I18n.t("Bateria %1", [index + 2])
                        }
                    }
                }

                Column {
                    visible: panel.peripherals.length > 0
                    width: parent ? parent.width : 0
                    spacing: 6

                    SectionTitle {
                        symbol: "devices"
                        title: I18n.t("Dispositivos periféricos")
                        count: panel.peripherals.length
                    }
                    Repeater {
                        model: panel.peripherals
                        delegate: DeviceRow {
                            required property var modelData
                            entry: modelData
                            heading: modelData.model || I18n.t(modelData.typeLabel)
                        }
                    }
                }
            }
        }
    }
}
