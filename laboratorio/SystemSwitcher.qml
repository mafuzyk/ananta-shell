pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Controls as Controls
import Quickshell
import "Looks.js" as Looks

// Styled Alt+Tab window switcher. Shares tools.sequence, tools.current,
// confirmation, pointer click/wheel and dismiss behavior with WindowSwitcher.
Item {
    id: switcher
    required property var tools

    readonly property var prefs: tools.prefs
    readonly property var theme: tools.theme
    readonly property var host: tools.host || tools.theme.model
    readonly property var items: tools.sequence || []
    readonly property int currentIndex: tools.current
    readonly property var target: (currentIndex >= 0 && currentIndex < items.length) ? items[currentIndex] : null

    readonly property string rawSkin: String(prefs?.switcherSkin || "breeze")
    readonly property string skin: (["breeze", "fluent", "apple", "yaru"].includes(rawSkin)) ? rawSkin : "breeze"
    readonly property bool isBreeze: skin === "breeze"
    readonly property bool isFluent: skin === "fluent"
    readonly property bool isApple: skin === "apple"
    readonly property bool isYaru: skin === "yaru"

    readonly property bool motion: prefs?.motion !== false
    readonly property bool compact: !!prefs?.titleOnly
    readonly property bool dark: prefs.darkFor(skin)

    readonly property real k: Math.max(0.76, Math.min(1.75, Math.min(width / 1440, height / 900)))
    readonly property int screenPad: Math.round(18 * k)
    readonly property real availW: Math.max(260, width - screenPad * 2)
    readonly property real availH: Math.max(160, height - screenPad * 2)
    readonly property string uiFamily: isApple ? "Adwaita Sans" : isYaru ? "Cantarell" : "Noto Sans"
    readonly property string glyphFamily: theme?.symbolFamily || "Material Symbols Rounded"

    readonly property color backdropColor: isApple ? (dark ? "#44000000" : "#26000000") :
                                           isYaru ? "#4c040406" :
                                           isFluent ? (dark ? "#4606080d" : "#26091322") :
                                           (dark ? "#4c0a0d12" : "#2e0f1720")

    readonly property string headline: target ? windowTitle(target) : I18n.t("Nenhuma janela disponível")
    readonly property string selectedAppName: target ? appName(target) : I18n.t("Nenhuma janela disponível")

    readonly property bool entered: tools.page==="windows" && tools.presence>=.995
    property real wheelAccum: 0

    function animMs(ms: real): int {
        if (!motion) return 0
        return typeof prefs?.millis === "function" ? prefs.millis(ms) : Math.round(ms)
    }

    onVisibleChanged: wheelAccum = 0

    function appEntry(win: var): var {
        const id = win?.appId || ""
        return id ? DesktopEntries.heuristicLookup(id) : null
    }

    function appName(win: var): string {
        const id = win?.appId || ""
        if (id === "org.quickshell" || id === "quickshell") return "Quickshell"
        return appEntry(win)?.name || (id ? id.split(".").pop() : "") || I18n.t("Janela")
    }

    function windowTitle(win: var): string {
        const raw = (win?.title || "").trim()
        return raw || appName(win)
    }

    function appIcon(win: var): string {
        const id = win?.appId || ""
        if (!id) return ""
        const icon = appEntry(win)?.icon
        return icon ? host.iconUrl(icon) : host.appIconUrl(id)
    }

    component Label: Text {
        property int weight: 520
        font.family: switcher.uiFamily
        font.weight: weight
        font.variableAxes: ({ "wght": weight })
        font.pixelSize: Math.round(14 * switcher.k)
        color: switcher.theme?.ink || "#f5f5f7"
        textFormat: Text.PlainText
        elide: Text.ElideRight
        maximumLineCount: 1
        verticalAlignment: Text.AlignVCenter
    }

    component Glyph: Text {
        font.family: switcher.glyphFamily
        font.pixelSize: Math.round(22 * switcher.k)
        font.weight: 450
        font.features: ({ "liga": 1 })
        color: switcher.theme?.accent || "#3daee9"
        textFormat: Text.PlainText
        verticalAlignment: Text.AlignVCenter
        horizontalAlignment: Text.AlignHCenter
        Accessible.ignored: true
    }

    component AppBadge: Item {
        id: badge
        required property var win
        required property string name
        property bool selected: false
        property color badgeBg: "#2e3540"
        property real cornerRadius: Math.round(width * 0.24)

        Image {
            id: iconImg
            anchors.fill: parent
            source: switcher.appIcon(badge.win)
            sourceSize: Qt.size(160, 160)
            fillMode: Image.PreserveAspectFit
            asynchronous: false
            visible: status === Image.Ready
        }

        Rectangle {
            visible: !iconImg.visible
            anchors.fill: parent
            radius: badge.cornerRadius
            color: badge.badgeBg
            border.width: 1
            border.color: Qt.alpha("#ffffff", badge.selected ? 0.28 : 0.14)

            Label {
                anchors.centerIn: parent
                text: badge.name.charAt(0).toUpperCase()
                weight: 720
                font.pixelSize: Math.max(12, Math.round(badge.height * 0.48))
                color: Looks.foregroundFor(badge.badgeBg)
            }
        }
    }

    MouseArea {
        anchors.fill: parent
        acceptedButtons: Qt.LeftButton | Qt.RightButton
        onClicked: switcher.tools.dismiss()
    }

    Loader {
        id: stage
        active: switcher.tools.page==="windows"
        anchors.fill: parent
        sourceComponent: switcher.isApple ? appleSkin :
                         switcher.isYaru ? yaruSkin :
                         switcher.isFluent ? fluentSkin : breezeSkin
    }

    // =========================================================================
    // 1. macOS Sonoma (apple): Horizontal frosted dock with large icons & name
    // =========================================================================
    Component {
        id: appleSkin
        Item {
            id: appleRoot
            readonly property color surface: switcher.dark ? "#e8242428" : "#ecf3f3f7"
            readonly property color rim: switcher.dark ? "#38ffffff" : "#ccffffff"
            readonly property color outerRing: switcher.dark ? "#60000000" : "#1c000000"
            readonly property color ink: switcher.dark ? "#f5f5f7" : "#1d1d1f"
            readonly property color muted: switcher.dark ? "#b6b6c0" : "#5e5e65"
            readonly property color selectFill: switcher.dark ? "#32ffffff" : "#21000000"
            readonly property color selectRim: switcher.dark ? "#56ffffff" : "#70ffffff"
            readonly property color hoverFill: switcher.dark ? "#17ffffff" : "#0e000000"
            readonly property color accent: switcher.prefs.dynamicColors ? switcher.theme.dynamicAccent(!switcher.dark) : (switcher.dark ? "#0a84ff" : "#007aff")

            readonly property int padX: Math.round(18 * switcher.k)
            readonly property int padY: Math.round(16 * switcher.k)
            readonly property int cellW: Math.round((switcher.compact ? 160 : switcher.tools.previewMode ? 168 : 104) * switcher.k)
            readonly property int cellH: switcher.compact ? Math.round(44 * switcher.k) : Math.round(104 * switcher.k)
            readonly property int maxVisible: Math.max(1, Math.floor((switcher.availW - padX * 2) / cellW))
            readonly property int listW: Math.min(switcher.items.length, maxVisible) * cellW
            readonly property int footerH: switcher.compact ? Math.round(24 * switcher.k) : Math.round(46 * switcher.k)
            readonly property int dockW: switcher.items.length
                ? Math.min(switcher.availW, Math.max(Math.round(280 * switcher.k), listW + padX * 2))
                : Math.min(switcher.availW, Math.round(310 * switcher.k))
            readonly property int dockH: switcher.items.length
                ? Math.min(switcher.availH, padY * 2 + cellH + Math.round(10 * switcher.k) + footerH)
                : Math.min(switcher.availH, Math.round(84 * switcher.k))

            Rectangle {
                id: appleDock
                anchors.centerIn: parent
                width: appleRoot.dockW
                height: appleRoot.dockH
                radius: Math.round(26 * switcher.k)
                color: appleRoot.surface
                border.width: 1
                border.color: appleRoot.outerRing
                scale: 1 * (1 - 0.025 * switcher.tools.retreat)
                transform: Translate { y: 8 * switcher.tools.retreat }

                // Inner glass highlight rim
                Rectangle {
                    anchors.fill: parent
                    anchors.margins: 1
                    radius: Math.max(1, parent.radius - 1)
                    color: "transparent"
                    border.width: 1
                    border.color: appleRoot.rim
                }

                MouseArea {
                    anchors.fill: parent
                    acceptedButtons: Qt.LeftButton | Qt.RightButton
                }

                Label {
                    visible: switcher.items.length === 0
                    anchors.centerIn: parent
                    width: parent.width - appleRoot.padX * 2
                    horizontalAlignment: Text.AlignHCenter
                    text: I18n.t("Nenhuma janela disponível")
                    weight: 560
                    font.pixelSize: Math.round(15 * switcher.k)
                    color: appleRoot.muted
                }

                ListView {
                    id: appleList
                    visible: switcher.items.length > 0
                    anchors.horizontalCenter: parent.horizontalCenter
                    y: appleRoot.padY
                    width: Math.min(parent.width - appleRoot.padX * 2, appleRoot.listW)
                    height: appleRoot.cellH
                    orientation: ListView.Horizontal
                    clip: true
                    interactive: false
                    model: switcher.items
                    highlightMoveDuration: switcher.entered && switcher.motion ? switcher.animMs(150) : 0
                    highlightMoveVelocity: -1

                    function syncPosition(): void {
                        const idx = switcher.currentIndex
                        if (idx >= 0 && idx < count) {
                            currentIndex = idx
                            positionViewAtIndex(idx, ListView.Contain)
                        }
                    }

                    Component.onCompleted: Qt.callLater(syncPosition)
                    onCountChanged: Qt.callLater(syncPosition)
                    onModelChanged: Qt.callLater(syncPosition)
                    onWidthChanged: Qt.callLater(syncPosition)

                    Connections {
                        target: switcher
                        function onCurrentIndexChanged(): void { Qt.callLater(appleList.syncPosition) }
                        function onVisibleChanged(): void { if (switcher.visible) Qt.callLater(appleList.syncPosition) }
                    }

                    delegate: Controls.AbstractButton {
                        id: appleItem
                        required property int index
                        required property var modelData
                        readonly property bool selected: index === switcher.currentIndex
                        readonly property string name: switcher.appName(modelData)
                        readonly property string caption: Looks.switchCaption(modelData,switcher.items,name,switcher.compact)
                        readonly property bool showTitle: caption!==name && !switcher.compact
                        width: appleRoot.cellW
                        height: appleRoot.cellH
                        padding: 0
                        hoverEnabled: true
                        focusPolicy: Qt.NoFocus
                        Accessible.name: caption===name ? switcher.windowTitle(modelData) : name + ": " + caption
                        Accessible.selected: selected
                        onClicked: {
                            switcher.tools.current = index
                            switcher.tools.confirm("")
                        }

                        background: Rectangle {
                            anchors.fill: parent
                            anchors.margins: Math.round(4 * switcher.k)
                            radius: switcher.compact ? Math.round(12 * switcher.k) : Math.round(19 * switcher.k)
                            color: appleItem.selected ? appleRoot.selectFill :
                                   appleItem.hovered ? appleRoot.hoverFill : "transparent"
                            border.width: appleItem.selected ? 1 : 0
                            border.color: appleRoot.selectRim
                            Behavior on color {
                                enabled: switcher.motion
                                MotionColor { prefs: switcher.prefs; token: "elementMove"; base: 150; curveName: "expressiveFastEffects" }
                            }
                        }

                        contentItem: Item {
                            WindowThumbnail {
                                id: appleFrame
                                tools: switcher.tools; position: appleItem.index
                                anchors.centerIn: parent
                                anchors.verticalCenterOffset: appleItem.showTitle ? -Math.round(10*switcher.k) : 0
                                width: parent.width - Math.round(22*switcher.k)
                                height: Math.round((appleItem.showTitle ? 58 : 75)*switcher.k)
                            }
                            AppBadge {
                                visible: !switcher.compact && !appleFrame.visible
                                anchors.centerIn: parent
                                anchors.verticalCenterOffset: appleItem.showTitle ? -Math.round(10*switcher.k) : 0
                                width: Math.round((appleItem.showTitle ? 57 : 72) * switcher.k)
                                height: width
                                win: appleItem.modelData
                                name: appleItem.caption
                                selected: appleItem.selected
                                cornerRadius: Math.round(17 * switcher.k)
                                badgeBg: appleItem.selected ? appleRoot.accent : (switcher.dark ? "#3b3b42" : "#6c6e76")
                                scale: appleItem.selected ? 1.07 : appleItem.hovered ? 1.03 : 1.0
                                Behavior on scale {
                                    enabled: switcher.motion
                                    MotionNumber { prefs: switcher.prefs; token: "elementMove"; base: 150; curveName: "expressiveFastEffects" }
                                }
                            }

                            Label {
                                visible: appleItem.showTitle
                                anchors.horizontalCenter: parent.horizontalCenter
                                anchors.bottom: parent.bottom
                                anchors.bottomMargin: Math.round(10 * switcher.k)
                                width: parent.width - Math.round(18 * switcher.k)
                                horizontalAlignment: Text.AlignHCenter
                                text: appleItem.caption
                                weight: appleItem.selected ? 660 : 530
                                font.pixelSize: Math.max(11,Math.round(12.5 * switcher.k))
                                color: appleRoot.ink
                            }
                            Rectangle {
                                visible: !switcher.compact && !appleItem.showTitle && !!appleItem.modelData?.activated
                                anchors.horizontalCenter: parent.horizontalCenter
                                anchors.bottom: parent.bottom
                                anchors.bottomMargin: Math.round(6 * switcher.k)
                                width: Math.round(5 * switcher.k)
                                height: width
                                radius: width / 2
                                color: appleItem.selected ? appleRoot.ink : appleRoot.muted
                            }

                            Label {
                                visible: switcher.compact
                                anchors.centerIn: parent
                                width: parent.width - Math.round(20 * switcher.k)
                                horizontalAlignment: Text.AlignHCenter
                                text: appleItem.caption
                                weight: appleItem.selected ? 650 : 500
                                font.pixelSize: Math.round(13 * switcher.k)
                                color: appleItem.selected ? appleRoot.ink : appleRoot.muted
                            }
                        }
                    }
                }

                Column {
                    visible: switcher.items.length > 0
                    anchors.horizontalCenter: parent.horizontalCenter
                    anchors.bottom: parent.bottom
                    anchors.bottomMargin: appleRoot.padY - Math.round(2 * switcher.k)
                    width: parent.width - appleRoot.padX * 2
                    spacing: Math.round(2 * switcher.k)

                    Label {
                        width: parent.width
                        horizontalAlignment: Text.AlignHCenter
                        text: switcher.selectedAppName
                        weight: 660
                        font.pixelSize: Math.round(15 * switcher.k)
                        color: appleRoot.ink
                    }

                    Label {
                        visible: !switcher.compact && !!switcher.target && switcher.headline !== switcher.selectedAppName
                        width: parent.width
                        horizontalAlignment: Text.AlignHCenter
                        text: switcher.headline
                        weight: 460
                        font.pixelSize: Math.round(12 * switcher.k)
                        color: appleRoot.muted
                    }
                }
            }
        }
    }

    // =========================================================================
    // 2. Ubuntu GNOME (yaru): Dark GNOME Shell OSD with icons, names & Yaru ring
    // =========================================================================
    Component {
        id: yaruSkin
        Item {
            id: yaruRoot
            readonly property color surface: switcher.dark ? "#f71b1b1e" : "#f726262b"
            readonly property color rim: "#2affffff"
            readonly property color selectFill: switcher.dark ? "#3a3a41" : "#42424a"
            readonly property color hoverFill: "#1effffff"
            readonly property color orange: switcher.prefs.dynamicColors ? switcher.theme.accent : "#e95420"
            readonly property color ink: "#ffffff"
            readonly property color muted: "#c6c6ce"
            readonly property color divider: "#1effffff"

            readonly property int padX: Math.round(18 * switcher.k)
            readonly property int padY: Math.round(16 * switcher.k)
            readonly property int cellW: Math.round((switcher.compact ? 176 : switcher.tools.previewMode ? 164 : 122) * switcher.k)
            readonly property int cellH: switcher.compact ? Math.round(46 * switcher.k) : Math.round(132 * switcher.k)
            readonly property int maxVisible: Math.max(1, Math.floor((switcher.availW - padX * 2) / cellW))
            readonly property int listW: Math.min(switcher.items.length, maxVisible) * cellW
            readonly property int footerH: Math.round(38 * switcher.k)
            readonly property int osdW: switcher.items.length
                ? Math.min(switcher.availW, Math.max(Math.round(320 * switcher.k), listW + padX * 2))
                : Math.min(switcher.availW, Math.round(320 * switcher.k))
            readonly property int osdH: switcher.items.length
                ? Math.min(switcher.availH, padY * 2 + cellH + Math.round(12 * switcher.k) + footerH)
                : Math.min(switcher.availH, Math.round(88 * switcher.k))

            Rectangle {
                id: yaruPanel
                anchors.centerIn: parent
                width: yaruRoot.osdW
                height: yaruRoot.osdH
                radius: Math.round(22 * switcher.k)
                color: yaruRoot.surface
                border.width: 1
                border.color: yaruRoot.rim
                scale: 1 * (1 - 0.025 * switcher.tools.retreat)
                transform: Translate { y: 8 * switcher.tools.retreat }

                MouseArea {
                    anchors.fill: parent
                    acceptedButtons: Qt.LeftButton | Qt.RightButton
                }

                Label {
                    visible: switcher.items.length === 0
                    anchors.centerIn: parent
                    width: parent.width - yaruRoot.padX * 2
                    horizontalAlignment: Text.AlignHCenter
                    text: I18n.t("Nenhuma janela disponível")
                    weight: 560
                    font.pixelSize: Math.round(15 * switcher.k)
                    color: yaruRoot.muted
                }

                ListView {
                    id: yaruList
                    visible: switcher.items.length > 0
                    anchors.horizontalCenter: parent.horizontalCenter
                    y: yaruRoot.padY
                    width: Math.min(parent.width - yaruRoot.padX * 2, yaruRoot.listW)
                    height: yaruRoot.cellH
                    orientation: ListView.Horizontal
                    clip: true
                    interactive: false
                    model: switcher.items
                    highlightMoveDuration: switcher.entered && switcher.motion ? switcher.animMs(150) : 0
                    highlightMoveVelocity: -1

                    function syncPosition(): void {
                        const idx = switcher.currentIndex
                        if (idx >= 0 && idx < count) {
                            currentIndex = idx
                            positionViewAtIndex(idx, ListView.Contain)
                        }
                    }

                    Component.onCompleted: Qt.callLater(syncPosition)
                    onCountChanged: Qt.callLater(syncPosition)
                    onModelChanged: Qt.callLater(syncPosition)
                    onWidthChanged: Qt.callLater(syncPosition)

                    Connections {
                        target: switcher
                        function onCurrentIndexChanged(): void { Qt.callLater(yaruList.syncPosition) }
                        function onVisibleChanged(): void { if (switcher.visible) Qt.callLater(yaruList.syncPosition) }
                    }

                    delegate: Controls.AbstractButton {
                        id: yaruItem
                        required property int index
                        required property var modelData
                        readonly property bool selected: index === switcher.currentIndex
                        readonly property string name: switcher.appName(modelData)
                        readonly property string caption: Looks.switchCaption(modelData,switcher.items,name,switcher.compact)
                        width: yaruRoot.cellW
                        height: yaruRoot.cellH
                        padding: 0
                        hoverEnabled: true
                        focusPolicy: Qt.NoFocus
                        Accessible.name: caption===name ? switcher.windowTitle(modelData) : name + ": " + caption
                        Accessible.selected: selected
                        onClicked: {
                            switcher.tools.current = index
                            switcher.tools.confirm("")
                        }

                        background: Rectangle {
                            anchors.fill: parent
                            anchors.margins: Math.round(4 * switcher.k)
                            radius: Math.round(14 * switcher.k)
                            color: yaruItem.selected ? yaruRoot.selectFill :
                                   yaruItem.hovered ? yaruRoot.hoverFill : "transparent"
                            border.width: yaruItem.selected ? 2 : 1
                            border.color: yaruItem.selected ? yaruRoot.orange :
                                          yaruItem.hovered ? "#2cffffff" : "transparent"
                            Behavior on color {
                                enabled: switcher.motion
                                MotionColor { prefs: switcher.prefs; token: "elementMove"; base: 150; curveName: "expressiveFastEffects" }
                            }

                            Rectangle {
                                visible: yaruItem.selected && !switcher.compact
                                anchors.horizontalCenter: parent.horizontalCenter
                                anchors.bottom: parent.bottom
                                anchors.bottomMargin: Math.round(5 * switcher.k)
                                width: Math.round(28 * switcher.k)
                                height: Math.round(3 * switcher.k)
                                radius: height / 2
                                color: yaruRoot.orange
                            }
                        }

                        contentItem: Item {
                            WindowThumbnail {
                                id: yaruFrame
                                tools: switcher.tools; position: yaruItem.index
                                anchors.horizontalCenter: parent.horizontalCenter
                                y: Math.round(13 * switcher.k)
                                width: parent.width - Math.round(24 * switcher.k)
                                height: Math.round(60 * switcher.k)
                            }
                            AppBadge {
                                visible: !switcher.compact && !yaruFrame.visible
                                anchors.horizontalCenter: parent.horizontalCenter
                                y: Math.round(15 * switcher.k)
                                width: Math.round(58 * switcher.k)
                                height: width
                                win: yaruItem.modelData
                                name: yaruItem.caption
                                selected: yaruItem.selected
                                cornerRadius: Math.round(14 * switcher.k)
                                badgeBg: yaruItem.selected ? yaruRoot.orange : "#45454e"
                                scale: yaruItem.selected ? 1.05 : 1.0
                                Behavior on scale {
                                    enabled: switcher.motion
                                    MotionNumber { prefs: switcher.prefs; token: "elementMove"; base: 150; curveName: "expressiveFastEffects" }
                                }
                            }

                            Label {
                                visible: !switcher.compact
                                anchors.horizontalCenter: parent.horizontalCenter
                                y: Math.round(80 * switcher.k)
                                width: parent.width - Math.round(20 * switcher.k)
                                height: Math.round(36 * switcher.k)
                                horizontalAlignment: Text.AlignHCenter
                                verticalAlignment: Text.AlignTop
                                wrapMode: Text.Wrap
                                maximumLineCount: 2
                                text: yaruItem.caption
                                weight: yaruItem.selected ? 660 : 500
                                font.pixelSize: Math.round(12.5 * switcher.k)
                                color: yaruItem.selected ? yaruRoot.ink : yaruRoot.muted
                            }

                            Label {
                                visible: switcher.compact
                                anchors.centerIn: parent
                                width: parent.width - Math.round(22 * switcher.k)
                                horizontalAlignment: Text.AlignHCenter
                                text: yaruItem.caption
                                weight: yaruItem.selected ? 660 : 500
                                font.pixelSize: Math.round(13 * switcher.k)
                                color: yaruItem.selected ? yaruRoot.ink : yaruRoot.muted
                            }
                        }
                    }
                }

                Rectangle {
                    visible: switcher.items.length > 0
                    x: yaruRoot.padX
                    y: yaruRoot.osdH - yaruRoot.footerH - Math.round(10 * switcher.k)
                    width: parent.width - yaruRoot.padX * 2
                    height: 1
                    color: yaruRoot.divider
                }

                Item {
                    visible: switcher.items.length > 0
                    x: yaruRoot.padX
                    y: yaruRoot.osdH - yaruRoot.footerH - Math.round(4 * switcher.k)
                    width: parent.width - yaruRoot.padX * 2
                    height: yaruRoot.footerH - Math.round(6 * switcher.k)

                    Rectangle {
                        id: yaruDot
                        anchors.verticalCenter: parent.verticalCenter
                        width: Math.round(8 * switcher.k)
                        height: width
                        radius: width / 2
                        color: yaruRoot.orange
                    }

                    Label {
                        anchors.left: yaruDot.right
                        anchors.leftMargin: Math.round(9 * switcher.k)
                        anchors.right: yaruCount.left
                        anchors.rightMargin: Math.round(10 * switcher.k)
                        anchors.verticalCenter: parent.verticalCenter
                        text: switcher.headline
                        weight: 600
                        font.pixelSize: Math.round(13.5 * switcher.k)
                        color: yaruRoot.ink
                    }

                    Rectangle {
                        id: yaruCount
                        anchors.right: parent.right
                        anchors.verticalCenter: parent.verticalCenter
                        width: yaruCountLabel.implicitWidth + Math.round(16 * switcher.k)
                        height: Math.round(24 * switcher.k)
                        radius: height / 2
                        color: "#1effffff"
                        Label {
                            id: yaruCountLabel
                            anchors.centerIn: parent
                            text: (switcher.currentIndex + 1) + " / " + switcher.items.length
                            weight: 620
                            font.pixelSize: Math.round(12 * switcher.k)
                            color: yaruRoot.muted
                        }
                    }
                }
            }
        }
    }

    // =========================================================================
    // 3. Windows 11 (fluent): Mica card with stylized window tiles (real data)
    // =========================================================================
    Component {
        id: fluentSkin
        Item {
            id: fluentRoot
            readonly property color surface: switcher.dark ? "#f520232a" : "#f5eef4fb"
            readonly property color rim: switcher.dark ? "#28ffffff" : "#22000000"
            readonly property color sheen: switcher.dark ? "#22ffffff" : "#96ffffff"
            readonly property color accent: switcher.prefs.dynamicColors ? switcher.theme.dynamicAccent(!switcher.dark) : (switcher.dark ? "#60cdff" : "#0067c0")
            readonly property color ink: switcher.dark ? "#f4f6f9" : "#171a21"
            readonly property color muted: switcher.dark ? "#aeb6c4" : "#565e6b"
            readonly property color cardIdle: switcher.dark ? "#242831" : "#f3f7fc"
            readonly property color cardHover: switcher.dark ? "#292e39" : "#f9fbff"
            readonly property color cardSelected: switcher.dark ? "#2f3542" : "#ffffff"
            readonly property color paneIdle: switcher.dark ? "#181b22" : "#e3ebf5"
            readonly property color paneSelected: switcher.dark ? "#1d2735" : "#e6f1fc"
            readonly property color paneBorder: switcher.dark ? "#18ffffff" : "#14000000"

            readonly property int padX: Math.round(16 * switcher.k)
            readonly property int padY: Math.round(14 * switcher.k)
            readonly property int headerH: Math.round(38 * switcher.k)
            readonly property int idealTileW: switcher.compact ? Math.round(204 * switcher.k) : Math.round(234 * switcher.k)
            readonly property int idealTileH: switcher.compact ? Math.round(52 * switcher.k) : Math.round(166 * switcher.k)
            readonly property int cols: switcher.items.length
                ? Math.max(1, Math.min(4, switcher.items.length, Math.floor((switcher.availW - padX * 2) / Math.max(138, idealTileW))))
                : 1
            readonly property int tileW: Math.min(idealTileW, Math.floor((switcher.availW - padX * 2) / cols))
            readonly property int rows: switcher.items.length ? Math.ceil(switcher.items.length / cols) : 1
            readonly property int maxGridH: Math.max(idealTileH, switcher.availH - padY * 2 - headerH - Math.round(10 * switcher.k))
            readonly property int visibleRows: Math.max(1, Math.min(rows, Math.floor(maxGridH / idealTileH)))
            readonly property int tileH: Math.min(idealTileH, Math.floor(maxGridH / visibleRows))
            readonly property int gridW: cols * tileW
            readonly property int gridH: visibleRows * tileH
            readonly property int panelW: switcher.items.length
                ? Math.min(switcher.availW, Math.max(Math.round(330 * switcher.k), gridW + padX * 2))
                : Math.min(switcher.availW, Math.round(340 * switcher.k))
            readonly property int panelH: switcher.items.length
                ? Math.min(switcher.availH, padY * 2 + headerH + Math.round(8 * switcher.k) + gridH)
                : Math.min(switcher.availH, Math.round(96 * switcher.k))

            Rectangle {
                id: fluentPanel
                anchors.centerIn: parent
                width: fluentRoot.panelW
                height: fluentRoot.panelH
                radius: Math.round(12 * switcher.k)
                color: fluentRoot.surface
                border.width: 1
                border.color: fluentRoot.rim
                clip: true
                scale: 1 * (1 - 0.025 * switcher.tools.retreat)
                transform: Translate { y: 8 * switcher.tools.retreat }

                // Windows 11 top specular highlight
                Rectangle {
                    anchors { top: parent.top; left: parent.left; right: parent.right; margins: 1 }
                    anchors.leftMargin: parent.radius
                    anchors.rightMargin: parent.radius
                    height: 1
                    color: fluentRoot.sheen
                }

                MouseArea {
                    anchors.fill: parent
                    acceptedButtons: Qt.LeftButton | Qt.RightButton
                }

                Label {
                    visible: switcher.items.length === 0
                    anchors.centerIn: parent
                    width: parent.width - fluentRoot.padX * 2
                    horizontalAlignment: Text.AlignHCenter
                    text: I18n.t("Nenhuma janela disponível")
                    weight: 560
                    font.pixelSize: Math.round(15 * switcher.k)
                    color: fluentRoot.muted
                }

                Item {
                    visible: switcher.items.length > 0
                    x: fluentRoot.padX
                    y: fluentRoot.padY - Math.round(2 * switcher.k)
                    width: parent.width - fluentRoot.padX * 2
                    height: fluentRoot.headerH

                    Label {
                        anchors.left: parent.left
                        anchors.right: fluentCount.left
                        anchors.rightMargin: Math.round(10 * switcher.k)
                        anchors.verticalCenter: parent.verticalCenter
                        text: switcher.headline
                        weight: 620
                        font.pixelSize: Math.round(15 * switcher.k)
                        color: fluentRoot.ink
                    }

                    Rectangle {
                        id: fluentCount
                        anchors.right: parent.right
                        anchors.verticalCenter: parent.verticalCenter
                        width: fluentCountText.implicitWidth + Math.round(16 * switcher.k)
                        height: Math.round(24 * switcher.k)
                        radius: Math.round(6 * switcher.k)
                        color: Qt.alpha(fluentRoot.accent, switcher.dark ? 0.16 : 0.12)
                        Label {
                            id: fluentCountText
                            anchors.centerIn: parent
                            text: (switcher.currentIndex + 1) + " / " + switcher.items.length
                            weight: 630
                            font.pixelSize: Math.round(12 * switcher.k)
                            color: fluentRoot.accent
                        }
                    }
                }

                GridView {
                    id: fluentGrid
                    visible: switcher.items.length > 0
                    anchors.horizontalCenter: parent.horizontalCenter
                    y: fluentRoot.padY + fluentRoot.headerH + Math.round(4 * switcher.k)
                    width: fluentRoot.gridW
                    height: fluentRoot.gridH
                    cellWidth: fluentRoot.tileW
                    cellHeight: fluentRoot.tileH
                    clip: true
                    interactive: false
                    model: switcher.items
                    highlightMoveDuration: switcher.entered && switcher.motion ? switcher.animMs(150) : 0
                    Controls.ScrollBar.vertical: Controls.ScrollBar {
                        policy: fluentRoot.rows > fluentRoot.visibleRows ? Controls.ScrollBar.AsNeeded : Controls.ScrollBar.AlwaysOff
                    }

                    function syncPosition(): void {
                        const idx = switcher.currentIndex
                        if (idx >= 0 && idx < count) {
                            currentIndex = idx
                            positionViewAtIndex(idx, GridView.Contain)
                        }
                    }

                    Component.onCompleted: Qt.callLater(syncPosition)
                    onCountChanged: Qt.callLater(syncPosition)
                    onModelChanged: Qt.callLater(syncPosition)
                    onWidthChanged: Qt.callLater(syncPosition)
                    onHeightChanged: Qt.callLater(syncPosition)

                    Connections {
                        target: switcher
                        function onCurrentIndexChanged(): void { Qt.callLater(fluentGrid.syncPosition) }
                        function onVisibleChanged(): void { if (switcher.visible) Qt.callLater(fluentGrid.syncPosition) }
                    }

                    delegate: Controls.AbstractButton {
                        id: fluentTile
                        required property int index
                        required property var modelData
                        readonly property bool selected: index === switcher.currentIndex
                        readonly property string name: switcher.appName(modelData)
                        readonly property string titleText: Looks.switchCaption(modelData,switcher.items,name,true)
                        width: fluentRoot.tileW
                        height: fluentRoot.tileH
                        padding: 0
                        hoverEnabled: true
                        focusPolicy: Qt.NoFocus
                        Accessible.name: titleText
                        Accessible.selected: selected
                        onClicked: {
                            switcher.tools.current = index
                            switcher.tools.confirm("")
                        }

                        background: Rectangle {
                            anchors.fill: parent
                            anchors.margins: Math.round(5 * switcher.k)
                            radius: Math.round(8 * switcher.k)
                            color: fluentTile.selected ? fluentRoot.cardSelected :
                                   fluentTile.hovered ? fluentRoot.cardHover : fluentRoot.cardIdle
                            border.width: fluentTile.selected ? 2 : 1
                            border.color: fluentTile.selected ? fluentRoot.accent :
                                          fluentTile.hovered ? Qt.alpha(fluentRoot.ink, 0.24) :
                                          Qt.alpha(fluentRoot.ink, 0.10)
                            Behavior on color {
                                enabled: switcher.motion
                                MotionColor { prefs: switcher.prefs; token: "elementMove"; base: 150; curveName: "expressiveFastEffects" }
                            }
                        }

                        contentItem: Item {
                            // Compact titleOnly mode
                            Row {
                                visible: switcher.compact
                                anchors.fill: parent
                                anchors.leftMargin: Math.round(14 * switcher.k)
                                anchors.rightMargin: Math.round(14 * switcher.k)
                                spacing: Math.round(8 * switcher.k)
                                Rectangle {
                                    anchors.verticalCenter: parent.verticalCenter
                                    width: Math.round(3 * switcher.k)
                                    height: Math.round(16 * switcher.k)
                                    radius: width / 2
                                    visible: fluentTile.selected
                                    color: fluentRoot.accent
                                }
                                Label {
                                    width: parent.width - (fluentTile.selected ? Math.round(14 * switcher.k) : 0)
                                    height: parent.height
                                    text: fluentTile.titleText
                                    weight: fluentTile.selected ? 640 : 500
                                    font.pixelSize: Math.round(13 * switcher.k)
                                    color: fluentRoot.ink
                                }
                            }

                            // Full Windows 11 stylized tile (header + stylized window surface)
                            Item {
                                visible: !switcher.compact
                                anchors.fill: parent
                                anchors.margins: Math.round(10 * switcher.k)

                                // Windows 11 card header: small real icon + real window title
                                Item {
                                    id: fluentCardHeader
                                    width: parent.width
                                    height: Math.round(24 * switcher.k)

                                    AppBadge {
                                        id: fluentSmallIcon
                                        anchors.left: parent.left
                                        anchors.verticalCenter: parent.verticalCenter
                                        width: Math.round(18 * switcher.k)
                                        height: width
                                        win: fluentTile.modelData
                                        name: fluentTile.name
                                        selected: fluentTile.selected
                                        cornerRadius: Math.round(4 * switcher.k)
                                        badgeBg: fluentRoot.accent
                                    }

                                    Label {
                                        anchors.left: fluentSmallIcon.right
                                        anchors.leftMargin: Math.round(7 * switcher.k)
                                        anchors.right: parent.right
                                        anchors.rightMargin: fluentActiveDot.visible ? Math.round(14 * switcher.k) : 0
                                        anchors.verticalCenter: parent.verticalCenter
                                        text: fluentTile.titleText
                                        weight: fluentTile.selected ? 640 : 510
                                        font.pixelSize: Math.round(12 * switcher.k)
                                        color: fluentRoot.ink
                                    }

                                    Rectangle {
                                        id: fluentActiveDot
                                        visible: !!fluentTile.modelData?.activated
                                        anchors.right: parent.right
                                        anchors.verticalCenter: parent.verticalCenter
                                        width: Math.round(6 * switcher.k)
                                        height: width
                                        radius: width / 2
                                        color: fluentRoot.accent
                                    }
                                }

                                // Prefer a single compositor-provided frame over the fallback badge.
                                Rectangle {
                                    anchors.top: fluentCardHeader.bottom
                                    anchors.topMargin: Math.round(6 * switcher.k)
                                    anchors.left: parent.left
                                    anchors.right: parent.right
                                    anchors.bottom: parent.bottom
                                    radius: Math.round(6 * switcher.k)
                                    color: fluentTile.selected ? fluentRoot.paneSelected : fluentRoot.paneIdle
                                    border.width: 1
                                    border.color: fluentRoot.paneBorder

                                    WindowThumbnail {
                                        id: fluentFrame
                                        tools: switcher.tools; position: fluentTile.index
                                        anchors.fill: parent; anchors.margins: Math.round(5 * switcher.k)
                                    }
                                    AppBadge {
                                        visible: !fluentFrame.visible
                                        anchors.centerIn: parent
                                        anchors.verticalCenterOffset: Math.round(-7 * switcher.k)
                                        width: Math.round(Math.min(54 * switcher.k, parent.height * 0.56))
                                        height: width
                                        win: fluentTile.modelData
                                        name: fluentTile.name
                                        selected: fluentTile.selected
                                        cornerRadius: Math.round(12 * switcher.k)
                                        badgeBg: fluentTile.selected ? fluentRoot.accent : (switcher.dark ? "#363d4a" : "#6b7788")
                                        scale: fluentTile.selected ? 1.05 : 1.0
                                        Behavior on scale {
                                            enabled: switcher.motion
                                            MotionNumber { prefs: switcher.prefs; token: "elementMove"; base: 150; curveName: "expressiveFastEffects" }
                                        }
                                    }

                                    Label {
                                        visible: !fluentFrame.visible
                                        anchors.horizontalCenter: parent.horizontalCenter
                                        anchors.bottom: parent.bottom
                                        anchors.bottomMargin: Math.round(6 * switcher.k)
                                        width: parent.width - Math.round(16 * switcher.k)
                                        horizontalAlignment: Text.AlignHCenter
                                        text: fluentTile.name
                                        weight: 530
                                        font.pixelSize: Math.round(11 * switcher.k)
                                        color: fluentRoot.muted
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
    }

    // =========================================================================
    // 4. KDE Plasma 6 (breeze): Breeze frame tiles with titlebar & cyan highlight
    // =========================================================================
    Component {
        id: breezeSkin
        Item {
            id: breezeRoot
            readonly property color surface: switcher.dark ? "#f6232629" : "#f7eff0f1"
            readonly property color border: switcher.dark ? "#464d55" : "#bdc3c7"
            readonly property color divider: switcher.dark ? "#3a4046" : "#cfd5da"
            readonly property color accent: switcher.prefs.dynamicColors ? switcher.theme.dynamicAccent(!switcher.dark) : "#3daee9"
            readonly property color ink: switcher.dark ? "#eff0f1" : "#232629"
            readonly property color muted: switcher.dark ? "#a5aeb6" : "#61676e"
            readonly property color titlebarIdle: switcher.dark ? "#31363b" : "#dfe3e7"
            readonly property color titlebarSelected: switcher.dark ? "#264860" : "#cce7f8"
            readonly property color frameBody: switcher.dark ? "#1b1e20" : "#fcfcfc"
            readonly property color frameBorder: switcher.dark ? "#485058" : "#bcc3c9"

            readonly property int padX: Math.round(16 * switcher.k)
            readonly property int padY: Math.round(13 * switcher.k)
            readonly property int headerH: Math.round(40 * switcher.k)
            readonly property int idealTileW: switcher.compact ? Math.round(196 * switcher.k) : Math.round(228 * switcher.k)
            readonly property int idealTileH: switcher.compact ? Math.round(48 * switcher.k) : Math.round(168 * switcher.k)
            readonly property int cols: switcher.items.length
                ? Math.max(1, Math.min(4, switcher.items.length, Math.floor((switcher.availW - padX * 2) / Math.max(136, idealTileW))))
                : 1
            readonly property int tileW: Math.min(idealTileW, Math.floor((switcher.availW - padX * 2) / cols))
            readonly property int rows: switcher.items.length ? Math.ceil(switcher.items.length / cols) : 1
            readonly property int maxGridH: Math.max(idealTileH, switcher.availH - padY * 2 - headerH - Math.round(14 * switcher.k))
            readonly property int visibleRows: Math.max(1, Math.min(rows, Math.floor(maxGridH / idealTileH)))
            readonly property int tileH: Math.min(idealTileH, Math.floor(maxGridH / visibleRows))
            readonly property int gridW: cols * tileW
            readonly property int gridH: visibleRows * tileH
            readonly property int panelW: switcher.items.length
                ? Math.min(switcher.availW, Math.max(Math.round(330 * switcher.k), gridW + padX * 2))
                : Math.min(switcher.availW, Math.round(340 * switcher.k))
            readonly property int panelH: switcher.items.length
                ? Math.min(switcher.availH, padY * 2 + headerH + Math.round(10 * switcher.k) + gridH)
                : Math.min(switcher.availH, Math.round(92 * switcher.k))

            Rectangle {
                id: breezePanel
                anchors.centerIn: parent
                width: breezeRoot.panelW
                height: breezeRoot.panelH
                radius: Math.round(7 * switcher.k)
                color: breezeRoot.surface
                border.width: 1
                border.color: breezeRoot.border
                scale: 1 * (1 - 0.025 * switcher.tools.retreat)
                transform: Translate { y: 8 * switcher.tools.retreat }

                MouseArea {
                    anchors.fill: parent
                    acceptedButtons: Qt.LeftButton | Qt.RightButton
                }

                Label {
                    visible: switcher.items.length === 0
                    anchors.centerIn: parent
                    width: parent.width - breezeRoot.padX * 2
                    horizontalAlignment: Text.AlignHCenter
                    text: I18n.t("Nenhuma janela disponível")
                    weight: 560
                    font.pixelSize: Math.round(15 * switcher.k)
                    color: breezeRoot.muted
                }

                Item {
                    visible: switcher.items.length > 0
                    x: breezeRoot.padX
                    y: breezeRoot.padY - Math.round(3 * switcher.k)
                    width: parent.width - breezeRoot.padX * 2
                    height: breezeRoot.headerH

                    Glyph {
                        id: breezeGlyph
                        anchors.left: parent.left
                        anchors.verticalCenter: parent.verticalCenter
                        text: "filter_none"
                        color: breezeRoot.accent
                        font.pixelSize: Math.round(20 * switcher.k)
                    }

                    Label {
                        anchors.left: breezeGlyph.right
                        anchors.leftMargin: Math.round(9 * switcher.k)
                        anchors.right: breezeCount.left
                        anchors.rightMargin: Math.round(10 * switcher.k)
                        anchors.verticalCenter: parent.verticalCenter
                        text: switcher.headline
                        weight: 620
                        font.pixelSize: Math.round(15 * switcher.k)
                        color: breezeRoot.ink
                    }

                    Rectangle {
                        id: breezeCount
                        anchors.right: parent.right
                        anchors.verticalCenter: parent.verticalCenter
                        width: breezeCountLabel.implicitWidth + Math.round(16 * switcher.k)
                        height: Math.round(24 * switcher.k)
                        radius: Math.round(4 * switcher.k)
                        color: Qt.alpha(breezeRoot.accent, 0.16)
                        border.width: 1
                        border.color: Qt.alpha(breezeRoot.accent, 0.45)

                        Label {
                            id: breezeCountLabel
                            anchors.centerIn: parent
                            text: (switcher.currentIndex + 1) + " / " + switcher.items.length
                            weight: 620
                            font.pixelSize: Math.round(12 * switcher.k)
                            color: breezeRoot.accent
                        }
                    }
                }

                Rectangle {
                    visible: switcher.items.length > 0
                    x: breezeRoot.padX
                    y: breezeRoot.padY + breezeRoot.headerH
                    width: parent.width - breezeRoot.padX * 2
                    height: 1
                    color: breezeRoot.divider
                }

                GridView {
                    id: breezeGrid
                    visible: switcher.items.length > 0
                    anchors.horizontalCenter: parent.horizontalCenter
                    y: breezeRoot.padY + breezeRoot.headerH + Math.round(8 * switcher.k)
                    width: breezeRoot.gridW
                    height: breezeRoot.gridH
                    cellWidth: breezeRoot.tileW
                    cellHeight: breezeRoot.tileH
                    clip: true
                    interactive: false
                    model: switcher.items
                    highlightMoveDuration: switcher.entered && switcher.motion ? switcher.animMs(150) : 0
                    Controls.ScrollBar.vertical: Controls.ScrollBar {
                        policy: breezeRoot.rows > breezeRoot.visibleRows ? Controls.ScrollBar.AsNeeded : Controls.ScrollBar.AlwaysOff
                    }

                    function syncPosition(): void {
                        const idx = switcher.currentIndex
                        if (idx >= 0 && idx < count) {
                            currentIndex = idx
                            positionViewAtIndex(idx, GridView.Contain)
                        }
                    }

                    Component.onCompleted: Qt.callLater(syncPosition)
                    onCountChanged: Qt.callLater(syncPosition)
                    onModelChanged: Qt.callLater(syncPosition)
                    onWidthChanged: Qt.callLater(syncPosition)
                    onHeightChanged: Qt.callLater(syncPosition)

                    Connections {
                        target: switcher
                        function onCurrentIndexChanged(): void { Qt.callLater(breezeGrid.syncPosition) }
                        function onVisibleChanged(): void { if (switcher.visible) Qt.callLater(breezeGrid.syncPosition) }
                    }

                    delegate: Controls.AbstractButton {
                        id: breezeTile
                        required property int index
                        required property var modelData
                        readonly property bool selected: index === switcher.currentIndex
                        readonly property string name: switcher.appName(modelData)
                        readonly property string titleText: Looks.switchCaption(modelData,switcher.items,name,true)
                        width: breezeRoot.tileW
                        height: breezeRoot.tileH
                        padding: 0
                        hoverEnabled: true
                        focusPolicy: Qt.NoFocus
                        Accessible.name: titleText
                        Accessible.selected: selected
                        onClicked: {
                            switcher.tools.current = index
                            switcher.tools.confirm("")
                        }

                        background: Rectangle {
                            anchors.fill: parent
                            anchors.margins: Math.round(4 * switcher.k)
                            radius: Math.round(5 * switcher.k)
                            color: breezeTile.selected ? Qt.alpha(breezeRoot.accent, switcher.dark ? 0.22 : 0.16) :
                                   breezeTile.hovered ? Qt.alpha(breezeRoot.ink, 0.06) : "transparent"
                            border.width: breezeTile.selected ? 2 : 1
                            border.color: breezeTile.selected ? breezeRoot.accent :
                                          breezeTile.hovered ? breezeRoot.border : "transparent"
                            Behavior on color {
                                enabled: switcher.motion
                                MotionColor { prefs: switcher.prefs; token: "elementMove"; base: 150; curveName: "expressiveFastEffects" }
                            }
                        }

                        contentItem: Item {
                            // Compact titleOnly mode
                            Label {
                                visible: switcher.compact
                                anchors.centerIn: parent
                                width: parent.width - Math.round(24 * switcher.k)
                                horizontalAlignment: Text.AlignHCenter
                                text: breezeTile.titleText
                                weight: breezeTile.selected ? 650 : 500
                                font.pixelSize: Math.round(13 * switcher.k)
                                color: breezeRoot.ink
                            }

                            // Full Plasma 6 Breeze stylized window frame + caption below
                            Item {
                                visible: !switcher.compact
                                anchors.fill: parent
                                anchors.margins: Math.round(10 * switcher.k)

                                Rectangle {
                                    id: breezeFrame
                                    anchors.top: parent.top
                                    anchors.left: parent.left
                                    anchors.right: parent.right
                                    anchors.bottom: breezeCaption.top
                                    anchors.bottomMargin: Math.round(7 * switcher.k)
                                    radius: Math.round(5 * switcher.k)
                                    color: breezeRoot.frameBody
                                    border.width: 1
                                    border.color: breezeTile.selected ? breezeRoot.accent : breezeRoot.frameBorder

                                    // Breeze window titlebar strip
                                    Rectangle {
                                        id: breezeBar
                                        anchors.top: parent.top
                                        anchors.left: parent.left
                                        anchors.right: parent.right
                                        anchors.margins: 1
                                        height: Math.round(22 * switcher.k)
                                        topLeftRadius: Math.max(1, parent.radius - 1)
                                        topRightRadius: Math.max(1, parent.radius - 1)
                                        color: breezeTile.selected ? breezeRoot.titlebarSelected : breezeRoot.titlebarIdle

                                        Label {
                                            anchors.left: parent.left
                                            anchors.leftMargin: Math.round(8 * switcher.k)
                                            anchors.right: breezeDots.left
                                            anchors.rightMargin: Math.round(6 * switcher.k)
                                            anchors.verticalCenter: parent.verticalCenter
                                            text: breezeTile.name
                                            weight: 600
                                            font.pixelSize: Math.round(10.5 * switcher.k)
                                            color: breezeRoot.ink
                                        }

                                        Row {
                                            id: breezeDots
                                            anchors.right: parent.right
                                            anchors.rightMargin: Math.round(7 * switcher.k)
                                            anchors.verticalCenter: parent.verticalCenter
                                            spacing: Math.round(4 * switcher.k)
                                            Repeater {
                                                model: 3
                                                Rectangle {
                                                    required property int index
                                                    width: Math.round(5 * switcher.k)
                                                    height: width
                                                    radius: width / 2
                                                    color: index === 2 && breezeTile.selected
                                                           ? breezeRoot.accent
                                                           : Qt.alpha(breezeRoot.ink, 0.36)
                                                }
                                            }
                                        }
                                    }

                                    WindowThumbnail {
                                        id: breezePreview
                                        tools: switcher.tools; position: breezeTile.index
                                        anchors.top: breezeBar.bottom
                                        anchors.left: parent.left; anchors.right: parent.right
                                        anchors.bottom: parent.bottom
                                        anchors.margins: Math.round(5 * switcher.k)
                                    }
                                    AppBadge {
                                        visible: !breezePreview.visible
                                        anchors.horizontalCenter: parent.horizontalCenter
                                        anchors.verticalCenter: parent.verticalCenter
                                        anchors.verticalCenterOffset: Math.round(breezeBar.height * 0.48)
                                        width: Math.round(Math.min(54 * switcher.k, (parent.height - breezeBar.height) * 0.68))
                                        height: width
                                        win: breezeTile.modelData
                                        name: breezeTile.name
                                        selected: breezeTile.selected
                                        cornerRadius: Math.round(8 * switcher.k)
                                        badgeBg: breezeTile.selected ? breezeRoot.accent : (switcher.dark ? "#353b42" : "#6c7680")
                                        scale: breezeTile.selected ? 1.05 : 1.0
                                        Behavior on scale {
                                            enabled: switcher.motion
                                            MotionNumber { prefs: switcher.prefs; token: "elementMove"; base: 150; curveName: "expressiveFastEffects" }
                                        }
                                    }

                                    Rectangle {
                                        visible: !!breezeTile.modelData?.activated
                                        anchors.right: parent.right
                                        anchors.bottom: parent.bottom
                                        anchors.margins: Math.round(6 * switcher.k)
                                        width: breezeActiveTxt.implicitWidth + Math.round(10 * switcher.k)
                                        height: Math.round(16 * switcher.k)
                                        radius: Math.round(3 * switcher.k)
                                        color: Qt.alpha(breezeRoot.accent, 0.18)
                                        Label {
                                            id: breezeActiveTxt
                                            anchors.centerIn: parent
                                            text: I18n.t("Ativa")
                                            weight: 640
                                            font.pixelSize: Math.round(9.5 * switcher.k)
                                            color: breezeRoot.accent
                                        }
                                    }
                                }

                                Label {
                                    id: breezeCaption
                                    anchors.left: parent.left
                                    anchors.right: parent.right
                                    anchors.bottom: parent.bottom
                                    height: Math.round(20 * switcher.k)
                                    horizontalAlignment: Text.AlignHCenter
                                    text: breezeTile.titleText
                                    weight: breezeTile.selected ? 660 : 490
                                    font.pixelSize: Math.round(12 * switcher.k)
                                    color: breezeRoot.ink
                                }
                            }
                        }
                    }
                }
            }
        }
    }

    WheelHandler {
        acceptedDevices: PointerDevice.Mouse | PointerDevice.TouchPad
        onWheel: event => {
            if (!switcher.visible) return
            const delta = event.angleDelta.y || event.angleDelta.x || event.pixelDelta.y || event.pixelDelta.x
            if (!delta) return
            if ((delta > 0 && switcher.wheelAccum < 0) || (delta < 0 && switcher.wheelAccum > 0))
                switcher.wheelAccum = 0
            switcher.wheelAccum += delta
            if (Math.abs(switcher.wheelAccum) >= 40) {
                switcher.tools.step(switcher.wheelAccum < 0 ? 1 : -1)
                switcher.wheelAccum = 0
            }
        }
    }
}
