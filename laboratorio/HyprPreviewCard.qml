pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls.Basic as Controls
import "Looks.js" as Looks

// Interactive live preview card shared by CompositorSettings (Studio) and SettingsCompositor
// (themed Settings window). Reflects the draft values in real time.
Rectangle {
    id: card
    required property var editor
    required property var skin
    property bool compact: false

    readonly property var v: editor.values || ({})
    readonly property string groupId: editor.group?.id || ""
    readonly property var prefs: editor.theme?.preferences || skin.prefs || null
    readonly property var host: editor.theme?.model || skin.host || null
    readonly property color surfaceBase: skin.sidebarColor || skin.surface || skin.editorCard || Looks.popupSurface(skin)
    readonly property bool isLight: Looks.luminance(surfaceBase) >= 0.5
    readonly property color inkColor: Looks.fitAccent(skin.ink || "#f4f6fb", surfaceBase, 4.5)
    readonly property color mutedColor: Looks.fitAccent(skin.muted || skin.faint || Qt.alpha(inkColor, 0.72), surfaceBase, 4.5)
    readonly property color accentColor: skin.link || skin.accent || "#60cdff"
    readonly property color accentInk: Looks.foregroundFor(accentColor)
    readonly property color chipColor: skin.button || skin.chip || Qt.alpha(inkColor, isLight ? 0.08 : 0.14)
    readonly property color borderLine: skin.border || Qt.alpha(inkColor, isLight ? 0.16 : 0.2)
    readonly property color tileBg: isLight ? "#dbe2eb" : "#22242e"
    readonly property color stageBg: isLight ? "#e8edf3" : "#121319"
    readonly property string uiFamily: skin.family || "Noto Sans"
    readonly property string symFamily: skin.symbolFamily || "Material Symbols Rounded"
    readonly property real cardRadius: compact ? (skin.corner ?? 10) : 21
    readonly property int customCount: (editor.customShortcuts || []).length
    readonly property int boundCount: (editor.fields || []).filter(f => f.kind === "key" && !!card.v[f.id]).length
    readonly property int defaultAppsCount: Object.keys(prefs?.defaultApps || ({})).length
    readonly property bool isShortcuts: groupId === "shortcuts"
    readonly property bool isApps: groupId === "apps"
    readonly property bool isMonitors: groupId === "monitors"
    readonly property bool isInput: groupId === "input"
    readonly property bool isKeyboard: editor.hyprland && groupId === "keyboard"
    readonly property bool isDesktop: !isMonitors && !isShortcuts && !isInput && !isKeyboard && !isApps

    implicitHeight: compact ? 104 : 251
    height: implicitHeight
    radius: cardRadius
    color: surfaceBase
    border.width: compact ? 1 : 0
    border.color: borderLine

    function cycleLayout(): void {
        if (!editor.ready || !editor.fields.some(f => f.id === "general_layout")) return
        const order = ["dwindle", "master", "monocle"]
        const cur = order.indexOf(card.v.general_layout || "dwindle")
        editor.change("general_layout", order[(cur + 1) % order.length], true)
    }

    function cycleKeymap(): void {
        if (!editor.ready || !editor.fields.some(f => f.id === "keyboard_layout")) return
        const order = ["br", "us", "intl", "pt"]
        const cur = order.indexOf(card.v.keyboard_layout || "us")
        editor.change("keyboard_layout", order[(cur + 1) % order.length], true)
    }

    function toggleHand(): void {
        if (!editor.ready || !editor.fields.some(f => f.id === "pointer_left_handed")) return
        editor.change("pointer_left_handed", !card.v.pointer_left_handed, true)
    }

    component Txt: Text {
        property int size: 13
        property int weight: 520
        font.family: card.uiFamily
        font.pixelSize: size
        font.weight: weight
        font.variableAxes: ({ "wght": weight })
        textFormat: Text.PlainText
        color: card.inkColor
        elide: Text.ElideRight
        maximumLineCount: 1
        verticalAlignment: Text.AlignVCenter
    }
    component Sym: Text {
        property int size: 19
        font.family: card.symFamily
        font.pixelSize: size
        font.features: ({ "liga": 1 })
        color: card.accentColor
        verticalAlignment: Text.AlignVCenter
        horizontalAlignment: Text.AlignHCenter
        Accessible.ignored: true
    }
    component ChipBtn: Controls.AbstractButton {
        id: cb
        property string glyph: ""
        property bool primary: false
        property string hint: text
        implicitHeight: 34
        implicitWidth: Math.max(34, cbRow.implicitWidth + 20)
        padding: 0
        opacity: enabled ? 1 : 0.42
        hoverEnabled: true
        focusPolicy: Qt.StrongFocus
        Accessible.name: hint
        Keys.onReturnPressed: click()
        Keys.onEnterPressed: click()
        scale: down && card.prefs?.motion !== false ? 0.97 : 1
        Behavior on scale { MotionNumber { prefs: card.prefs; base: 120; curveName: "expressiveFastEffects" } }
        background: Rectangle {
            radius: Math.min(height / 2, card.compact ? (card.skin.corner ?? 6) + 2 : 17)
            color: cb.primary ? card.accentColor : card.chipColor
            border.width: cb.visualFocus ? 2 : 0
            border.color: card.inkColor
            Rectangle {
                anchors.fill: parent
                radius: parent.radius
                color: card.inkColor
                opacity: cb.enabled && cb.hovered ? 0.08 : 0
            }
        }
        contentItem: Item {
            Row {
                id: cbRow
                anchors.centerIn: parent
                spacing: 6
                Sym {
                    visible: !!cb.glyph
                    text: cb.glyph
                    size: 17
                    color: cb.primary ? card.accentInk : card.inkColor
                    anchors.verticalCenter: parent.verticalCenter
                }
                Txt {
                    visible: !!cb.text
                    text: cb.text
                    size: 13
                    weight: 580
                    color: cb.primary ? card.accentInk : card.inkColor
                    anchors.verticalCenter: parent.verticalCenter
                }
            }
        }
    }

    // Header shown in non-compact (Studio) mode
    Row {
        id: fullHeader
        visible: !card.compact
        x: 15
        y: 14
        spacing: 12
        Rectangle {
            width: 44
            height: 44
            radius: card.skin.metro ? 4 : 15
            color: card.accentColor
            Sym {
                anchors.centerIn: parent
                text: card.editor.group?.icon || "tune"
                size: 22
                color: card.accentInk
            }
        }
        Column {
            anchors.verticalCenter: parent.verticalCenter
            spacing: 2
            Txt { text: I18n.t(card.editor.group?.title || ""); size: 19; weight: 630 }
            Txt { text: I18n.t(card.editor.group?.help || ""); size: 12; color: card.mutedColor }
        }
    }

    // Stage area holding the active preview
    Item {
        id: stage
        x: card.compact ? 12 : 15
        y: card.compact ? 10 : 72
        width: card.compact ? Math.min(220, card.width * 0.42) : card.width - 30
        height: card.compact ? card.height - 20 : 163

        // MONITORS preview
        Item {
            visible: card.isMonitors
            anchors.fill: parent
            Rectangle {
                id: monitorRect
                anchors.horizontalCenter: parent.horizontalCenter
                anchors.top: parent.top
                anchors.topMargin: card.compact ? 4 : 10
                width: card.compact ? 92 : 135
                height: card.compact ? 52 : 76
                rotation: card.editor.hyprland ? -90 * (card.v.monitor_transform || 0) : -Number(String(card.v.monitor_transform ?? "").split("-")[1] || 0)
                scale: Math.abs(rotation % 180) === 90 ? 0.68 : 1
                Behavior on scale { MotionNumber { prefs: card.prefs; base: 180; curveName: "standardDecel" } }
                color: card.stageBg
                border.width: 3
                border.color: card.accentColor
                radius: card.skin.metro ? 2 : 8
                Image {
                    anchors.fill: parent
                    anchors.margins: 4
                    source: card.host?.fileUrl(card.host?.activePath || "") || ""
                    sourceSize.width: 320
                    fillMode: Image.PreserveAspectCrop
                    Accessible.ignored: true
                }
                Rectangle {
                    width: (card.compact ? 18 : 24) * (card.v.monitor_scale || 1)
                    height: width
                    radius: width / 2
                    anchors.centerIn: parent
                    color: card.accentColor
                    Txt {
                        text: String(Math.max(1, card.editor.monitors.indexOf(card.editor.usedConnector) + 1))
                        size: card.compact ? 11 : 15
                        weight: 680
                        color: card.accentInk
                        anchors.centerIn: parent
                        font.features: ({ "tnum": 1 })
                    }
                }
            }
            Repeater {
                model: card.isMonitors && card.editor.monitors.length > 1 ? [-1, 1] : []
                ChipBtn {
                    required property int modelData
                    width: 32
                    height: 32
                    y: card.compact ? 16 : 28
                    x: modelData < 0 ? 2 : stage.width - 34
                    enabled: card.editor.ready && !card.editor.modified
                    hint: modelData < 0 ? I18n.t("Monitor anterior") : I18n.t("Próximo monitor")
                    glyph: modelData < 0 ? "chevron_left" : "chevron_right"
                    onClicked: card.editor.cycleOutput(modelData)
                }
            }
            Txt {
                visible: !card.compact
                anchors.horizontalCenter: parent.horizontalCenter
                y: 102
                text: card.editor.usedConnector
                size: 16
                weight: 620
            }
            Txt {
                anchors.horizontalCenter: parent.horizontalCenter
                anchors.bottom: parent.bottom
                anchors.bottomMargin: card.compact ? 2 : 12
                text: I18n.t("Escala de ") + Math.round((card.v.monitor_scale || 1) * 100) + "%"
                size: card.compact ? 12 : 14
                color: card.mutedColor
                font.features: ({ "tnum": 1 })
            }
        }

        // KEYBOARD interactive preview
        Item {
            visible: card.isKeyboard
            anchors.fill: parent
            Column {
                anchors.centerIn: parent
                spacing: card.compact ? 6 : 12
                Controls.AbstractButton {
                    anchors.horizontalCenter: parent.horizontalCenter
                    implicitWidth: keyRow.implicitWidth
                    implicitHeight: keyRow.implicitHeight
                    hoverEnabled: true
                    focusPolicy: Qt.StrongFocus
                    Accessible.name: I18n.t("Alternar layout do teclado")
                    Keys.onReturnPressed: click()
                    Keys.onEnterPressed: click()
                    onClicked: card.cycleKeymap()
                    contentItem: Row {
                        id: keyRow
                        spacing: 5
                        Repeater {
                            model: card.v.keyboard_layout === "br" || card.v.keyboard_layout === "pt" ? ["J", "K", "L", "Ç"] : ["J", "K", "L", ";"]
                            Rectangle {
                                required property string modelData
                                width: card.compact ? 34 : 48
                                height: card.compact ? 34 : 48
                                radius: card.skin.metro ? 3 : 10
                                color: modelData === "Ç" ? card.accentColor : card.chipColor
                                border.width: 1
                                border.color: card.borderLine
                                Txt {
                                    anchors.centerIn: parent
                                    text: parent.modelData
                                    size: card.compact ? 14 : 18
                                    weight: 650
                                    color: parent.modelData === "Ç" ? card.accentInk : card.inkColor
                                }
                            }
                        }
                    }
                    Rectangle {
                        visible: parent.visualFocus
                        anchors.fill: parent
                        anchors.margins: -3
                        radius: card.skin.metro ? 5 : 12
                        color: "transparent"
                        border.width: 2
                        border.color: Looks.fitAccent(card.accentColor, card.stageBg, 3.0)
                        z: 5
                    }
                }
                Txt {
                    anchors.horizontalCenter: parent.horizontalCenter
                    text: I18n.t(card.editor.fields.find(f => f.id === "keyboard_layout")?.choices.find(c => c.value === card.v.keyboard_layout)?.label || "")
                    size: card.compact ? 12 : 14
                    color: card.mutedColor
                }
            }
        }

        // MOUSE interactive preview
        Item {
            visible: card.isInput
            anchors.fill: parent
            Controls.AbstractButton {
                anchors.centerIn: parent
                implicitWidth: card.compact ? 56 : 72
                implicitHeight: card.compact ? 64 : 92
                hoverEnabled: true
                focusPolicy: Qt.StrongFocus
                Accessible.name: I18n.t("Trocar botões do mouse")
                Keys.onReturnPressed: click()
                Keys.onEnterPressed: click()
                onClicked: card.toggleHand()
                contentItem: Rectangle {
                    anchors.fill: parent
                    radius: width / 2
                    color: card.chipColor
                    border.color: card.accentColor
                    border.width: 2
                    Rectangle {
                        width: parent.width * 0.38
                        height: parent.height * 0.36
                        radius: width / 2
                        x: card.v.pointer_left_handed ? parent.width - width - 5 : 5
                        y: 7
                        color: card.accentColor
                        Behavior on x { MotionNumber { prefs: card.prefs; base: 160; curveName: "expressiveFastEffects" } }
                    }
                    Rectangle {
                        width: card.compact ? 8 : 11
                        height: card.compact ? 14 : 20
                        radius: 6
                        y: parent.height * 0.17
                        anchors.horizontalCenter: parent.horizontalCenter
                        color: card.inkColor
                    }
                }
                Rectangle {
                    visible: parent.visualFocus
                    anchors.fill: parent
                    anchors.margins: -3
                    radius: width / 2
                    color: "transparent"
                    border.width: 2
                    border.color: Looks.fitAccent(card.accentColor, card.stageBg, 3.0)
                    z: 5
                }
            }
        }

        // SHORTCUTS summary
        Item {
            visible: card.isShortcuts
            anchors.fill: parent
            Column {
                anchors.centerIn: parent
                width: parent.width
                spacing: card.compact ? 6 : 12
                Row {
                    anchors.horizontalCenter: parent.horizontalCenter
                    spacing: 12
                    Txt {
                        text: I18n.n(card.boundCount, "%1 atalho ativo", "%1 atalhos ativos")
                        size: card.compact ? 13 : 15
                        weight: 600
                        font.features: ({ "tnum": 1 })
                    }
                }
                Txt {
                    anchors.horizontalCenter: parent.horizontalCenter
                    text: I18n.n(card.customCount, "%1 personalizado", "%1 personalizados")
                    size: 12
                    color: card.mutedColor
                    font.features: ({ "tnum": 1 })
                }
            }
        }

        // DEFAULT APPS summary
        Item {
            visible: card.isApps
            anchors.fill: parent
            Column {
                anchors.centerIn: parent
                width: parent.width
                spacing: card.compact ? 4 : 10
                Sym {
                    anchors.horizontalCenter: parent.horizontalCenter
                    text: "apps"
                    size: card.compact ? 26 : 36
                }
                Txt {
                    anchors.horizontalCenter: parent.horizontalCenter
                    text: I18n.n(card.defaultAppsCount, "%1 app personalizado", "%1 apps personalizados")
                    size: card.compact ? 12 : 14
                    weight: 600
                    font.features: ({ "tnum": 1 })
                }
                Txt {
                    visible: !card.compact
                    width: parent.width
                    horizontalAlignment: Text.AlignHCenter
                    wrapMode: Text.Wrap
                    elide: Text.ElideNone
                    maximumLineCount: 2
                    text: I18n.t("Salvo automaticamente neste computador")
                    size: 12
                    color: card.mutedColor
                }
            }
        }

        // DESKTOP (Windows / Theme / Effects / Spaces) interactive preview
        Rectangle {
            visible: card.isDesktop
            anchors.fill: parent
            radius: card.skin.metro ? 4 : 12
            color: card.stageBg
            border.width: 1
            border.color: card.borderLine

            readonly property real barSize: card.v.show_bar ? Math.max(9, (card.v.theme_bar_height || 28) * 0.42) : 0
            readonly property bool blurOn: card.v.decoration_blur_enabled !== false
            readonly property bool shadowOn: card.v.decoration_shadow_enabled !== false

            Rectangle {
                visible: !!card.v.show_bar
                x: 6
                width: parent.width - 12
                height: parent.barSize
                y: card.v.theme_bar_position === "top" ? 5 : parent.height - height - 5
                color: card.v.theme_bar_bg_color || card.chipColor
                radius: 3
            }
            Row {
                readonly property real gap: card.editor.hyprland
                    ? Math.min(card.compact ? 14 : 24, 3 + (card.v.general_gaps_out || 0) * (card.compact ? 0.2 : 0.36))
                    : 7
                x: gap
                spacing: card.editor.hyprland
                    ? Math.min(card.compact ? 18 : 30, 3 + (card.v.general_gaps_in || 0) * (card.compact ? 0.35 : 0.65))
                    : 4
                width: parent.width - 2 * x
                y: gap + (card.v.theme_bar_position === "top" ? parent.barSize : 0)
                height: Math.max(12, parent.height - 2 * gap - parent.barSize)
                Repeater {
                    model: [I18n.t("Arquivos"), "Terminal"]
                    Controls.AbstractButton {
                        id: tileBtn
                        required property int index
                        required property string modelData
                        readonly property bool focused: index === 0
                        readonly property real ratio: card.v.general_layout === "master"
                            ? (card.v.master_mfact || 0.55)
                            : card.v.general_layout === "monocle" ? 1 : 0.56
                        width: Math.max(0, (parent.width - parent.spacing) * (focused ? ratio : 1 - ratio))
                        visible: width > 8
                        height: parent.height
                        hoverEnabled: true
                        focusPolicy: Qt.StrongFocus
                        Accessible.name: card.groupId === "theme"
                            ? (focused ? I18n.t("Borda em foco") : I18n.t("Borda sem foco"))
                            : I18n.t("Organização das janelas")
                        Keys.onReturnPressed: click()
                        Keys.onEnterPressed: click()
                        Behavior on width { MotionNumber { prefs: card.prefs; base: 160; curveName: "standardDecel" } }
                        onClicked: {
                            if (card.groupId === "theme") {
                                const fid = focused ? "theme_focused_border_color" : "theme_border_color"
                                const field = card.editor.fields.find(f => f.id === fid)
                                if (field) card.editor.pickColor(field)
                            } else {
                                card.cycleLayout()
                            }
                        }
                        background: Rectangle {
                            radius: Math.min(28, (card.v.decoration_rounding || 0) * (card.compact ? 0.45 : 0.68))
                            opacity: (tileBtn.focused ? card.v.decoration_active_opacity : card.v.decoration_inactive_opacity) ?? 1
                            color: card.v.decoration_dim_inactive && !tileBtn.focused ? Qt.darker(card.tileBg, 1.35) : card.tileBg
                            border.width: Math.min(6, card.v.theme_border_width ?? 2)
                            border.color: card.prefs?.setup?.hyprMatugenBorders === true
                                ? (tileBtn.focused ? card.accentColor : card.mutedColor)
                                : ((tileBtn.focused ? card.v.theme_focused_border_color : card.v.theme_border_color) || card.accentColor)
                            Behavior on radius { MotionNumber { prefs: card.prefs; base: 140; curveName: "expressiveFastEffects" } }
                        }
                        contentItem: Item {
                            Sym {
                                anchors.centerIn: parent
                                text: tileBtn.focused ? "folder" : "terminal"
                                size: card.compact ? 17 : 24
                                color: tileBtn.focused ? card.accentColor : card.mutedColor
                            }
                        }
                        Rectangle {
                            visible: parent.visualFocus
                            anchors.fill: parent
                            anchors.margins: -3
                            radius: Math.min(31, (card.v.decoration_rounding || 0) * (card.compact ? 0.45 : 0.68) + 3)
                            color: "transparent"
                            border.width: 2
                            border.color: Looks.fitAccent(card.accentColor, card.stageBg, 3.0)
                            z: 5
                        }
                    }
                }
            }
        }
    }

    // Compact summary column (right side of SettingsCompositor banner)
    Column {
        visible: card.compact
        x: stage.x + stage.width + 14
        width: Math.max(40, card.width - x - 14)
        anchors.verticalCenter: parent.verticalCenter
        spacing: 5
        Row {
            width: parent.width
            spacing: 8
            Txt {
                text: I18n.t(card.editor.group?.title || "")
                size: 16
                weight: 640
            }
            Txt {
                visible: card.isDesktop && card.editor.hyprland
                text: "·  " + String(card.v.general_layout || "dwindle")
                size: 12
                color: card.accentColor
                weight: 600
            }
        }
        Txt {
            width: parent.width
            size: 12
            color: card.mutedColor
            maximumLineCount: 2
            wrapMode: Text.Wrap
            text: {
                if (card.isKeyboard) return I18n.t("Clique nas teclas para alternar o layout.")
                if (card.isInput) return I18n.t("Sensibilidade") + " " + I18n.number(card.v.input_sensitivity || 0)
                if (card.isMonitors) return card.editor.usedConnector || I18n.t("Escala e imagem")
                if (card.isShortcuts) return I18n.t("Crie atalhos para apps, ações da shell ou Hyprland.")
                if (card.isApps) return I18n.t("Escolha os aplicativos padrões da shell e do XDG.")
                if (card.groupId === "theme") return I18n.t("Clique nas janelas para editar a cor da borda.")
                return I18n.t("Clique na prévia para alternar o modo das janelas.")
            }
        }
        Row {
            spacing: 6
            visible: card.isDesktop && card.editor.hyprland
            Rectangle {
                height: 20
                width: gapTxt.implicitWidth + 12
                radius: 10
                color: card.chipColor
                Txt {
                    id: gapTxt
                    anchors.centerIn: parent
                    size: 11
                    color: card.mutedColor
                    font.features: ({ "tnum": 1 })
                    text: (card.v.general_gaps_in ?? 0) + " / " + (card.v.general_gaps_out ?? 0) + " px"
                }
            }
            Rectangle {
                height: 20
                width: roundTxt.implicitWidth + 12
                radius: 10
                color: card.chipColor
                Txt {
                    id: roundTxt
                    anchors.centerIn: parent
                    size: 11
                    color: card.mutedColor
                    font.features: ({ "tnum": 1 })
                    text: "r " + (card.v.decoration_rounding ?? 0) + " px"
                }
            }
        }
    }
}
