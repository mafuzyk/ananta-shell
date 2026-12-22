pragma ComponentBehavior: Bound

import QtQuick
import "SettingsCatalog.js" as Catalog
import "Looks.js" as Looks
import QtQuick.Controls as Controls
import QtQuick.Layouts
import Quickshell

Item {
    id: ui
    required property var model
    required property var colors
    required property string family
    required property string symbolFamily
    required property bool loading
    required property string problem
    required property bool exporting
    required property string exportMessage

    signal browse()
    signal generate()
    signal exportRequested()

    property real wallpaperProgress:1
    property color accent: colors.primary
    property color accentText: colors.on_primary
    property color secondary: colors.secondary
    property color tertiary: colors.tertiary
    property color ink: colors.on_surface
    property color base: colors.primary_container
    property color chip: colors.surface_container_highest
    function dynamicAccent(lightSurface: bool): color {
        const c = lightSurface ? (colors.source_color || colors.primary_container || accent) : accent
        return Looks.fitAccent(c,lightSurface ? "#e8e8e9" : "#242427")
    }
    readonly property var preferences: model.profile
    readonly property color frameColor: preferences.frameTone==="paper" ? Qt.tint("#fffaf3", Qt.alpha(accent,.20)) :
        preferences.frameTone==="accent" ? accent : preferences.frameTone==="black" ? "#060507" : colors.surface
    readonly property int curve: preferences.panelCurve==="square"?8:preferences.panelCurve==="soft"?21:36
    readonly property color panelColor: Qt.alpha(preferences.panelTone==="dark"?"#08080d":
        preferences.panelTone==="tinted"?Qt.darker(base,2.7):Qt.tint(Qt.darker(base,1.95),"#58090912"),
        (preferences.panelAlpha || 99)/100)
    readonly property color cardColor: Qt.alpha(Qt.darker(base,preferences.panelTone==="dark"?3.6:1.55),preferences.panelTone==="glass" ? .75 : 1)
    property color faint: Qt.alpha(ink, .77)
    readonly property color error: colors.error || "#ffb4ab"
    readonly property bool animate: model.profile?.motion ?? true
    readonly property var slots: {
        const samples = preferences.wallpaperFiles.slice(0,3)
        if (model.activePath && !samples.includes(model.activePath))
            samples[Math.min(samples.length, 2)] = model.activePath
        return samples.map(path => ({name:model.nameOf(path),path}))
    }
    // Nine schemes fit inside the 540px plate as two full 512px rows (5 + 4).
    // Each width leaves room for its 15px label in pt-BR and English.
    readonly property var schemeWidths: ({
        "tonal-spot": 81,
        "expressive": 121,
        "vibrant": 104,
        "fidelity": 96,
        "content": 94,
        "rainbow": 85,
        "neutral": 118,
        "fruit-salad": 111,
        "monochrome": 186
    })


    component Copy: Text {
        property int size: 15
        property int weight: 475
        font.family: ui.editor.family
        font.pixelSize: size
        font.weight: weight
        font.variableAxes: ({ "wght": weight })
        font.preferShaping: true
        color: ui.editor.ink
        renderType: Text.QtRendering
        verticalAlignment: Text.AlignVCenter
        elide: Text.ElideRight
        maximumLineCount: 1
        textFormat: Text.PlainText
    }

    component Glyph: Text {
        property int size: 20
        font.family: ui.symbolFamily
        font.pixelSize: size
        font.weight: 450
        font.preferShaping: true
        font.features: ({ "liga": 1 })
        color: ui.editor.accent
        verticalAlignment: Text.AlignVCenter
        horizontalAlignment: Text.AlignHCenter
        textFormat: Text.PlainText
        Accessible.ignored: true
    }

    component Pressable: Controls.AbstractButton {
        id: btn
        required property string title
        property string symbol: ""
        property string label: ""
        property bool active: false
        property bool plain: false
        property int symbolSize: 20
        property int textSize: 15
        property color surface: ui.editor.chip
        property color baseInk: ui.editor.ink
        property color fore: active ? ui.editor.accentText : baseInk
        implicitHeight: 40
        implicitWidth: Math.max(plain && !label ? 38 : implicitHeight, contents.implicitWidth + (label ? 25 : 12))
        hoverEnabled: true
        focusPolicy: Qt.StrongFocus
        Keys.onReturnPressed: click()
        Keys.onEnterPressed: click()
        Accessible.name: title
        opacity: enabled ? 1 : .52
        scale: down ? .965 : 1
        Behavior on scale { MotionNumber { prefs:ui.preferences; token:"elementMove"; base:110; curveName:"expressiveFastEffects" } }
        Controls.ToolTip.visible: (hovered || visualFocus) && !pressed && label.length === 0
        Controls.ToolTip.delay: 650
        Controls.ToolTip.text: title
        background: Rectangle {
            radius: ui.studioSkin?.corner ?? height / 2
            color: btn.active ? ui.editor.accent : btn.plain ? "transparent" : btn.surface
            border.width: btn.visualFocus ? 2 : 0
            border.color: "#ffffff"
            Rectangle {
                anchors.fill: parent
                radius: parent.radius
                color: "white"
                opacity: btn.hovered ? .09 : 0
            }
        }
        contentItem: Item {
            Row {
                id: contents
                anchors.centerIn: parent
                spacing: 8
                Glyph {
                    visible: !!btn.symbol
                    anchors.verticalCenter: parent.verticalCenter
                    text: btn.symbol
                    color: btn.fore
                    size: btn.symbolSize
                }
                Copy {
                    visible: !!btn.label
                    anchors.verticalCenter: parent.verticalCenter
                    text: btn.label
                    color: btn.fore
                    size: btn.textSize
                    weight: 570
                }
            }
        }
    }

    component Plate: Rectangle {
        color: ui.studioSkin?.cardColor || ui.sidebarColor || "#0e0e11"
        radius: ui.studioSkin?.radius ?? 23
    }

    component Badge: Item {
        id: badge
        required property string glyph
        property color tone: ui.editor.accent
        implicitWidth: 49
        implicitHeight: 49
        Repeater {
            model: 3
            Rectangle {
                required property int index
                anchors.centerIn: parent
                width: parent.width * .82
                height: parent.height * .82
                radius: width * .31
                color: badge.tone
                rotation: 30 * index + 12
            }
        }
        Glyph {
            anchors.centerIn: parent
            size: 24
            text: badge.glyph
            color: ui.editor.accentText
        }
    }

    component Caption: Column {
        id: copy
        required property string name
        required property string note
        property int maxWidth: 395
        spacing: 3
        Copy {
            text: copy.name
            size: 21
            weight: 570
            width: Math.min(implicitWidth, copy.maxWidth)
        }
        Copy {
            text: copy.note
            color: ui.editor.faint
            size: 13
            width: Math.min(implicitWidth, copy.maxWidth)
        }
    }

    component WallpaperChoice: Controls.AbstractButton {
        id: choice
        required property string path
        required property string name
        readonly property bool selected: ui.model.activePath === path
        readonly property real cornerRadius: 20
        implicitHeight: 136
        implicitWidth: 221
        hoverEnabled: true
        Accessible.name: name
        background: Rectangle {
            radius: choice.cornerRadius
            color: ui.editor.chip
            border.width: choice.selected || choice.visualFocus ? 3 : 0
            border.color: choice.visualFocus ? "#ffffff" : ui.editor.accent
        }
        contentItem: Item {
            RoundedArt {
                readonly property bool outlined: choice.selected || choice.visualFocus
                anchors.fill: parent
                anchors.margins: outlined ? 5 : 0
                source: choice.visible ? ui.model.fileUrl(choice.path) : ""
                sampleWidth: 640
                retainWhileLoading: false
                radius: choice.cornerRadius - anchors.margins
                shade: choice.hovered ? -.12 : 0
            }
            Rectangle {
                anchors.left: parent.left
                anchors.bottom: parent.bottom
                anchors.margins: 12
                width: Math.min(label.implicitWidth + 24, parent.width - (choice.selected ? 62 : 24))
                height: 29
                radius: 15
                color: "#de0c0b13"
                Copy { id: label; text: choice.name; width:parent.width-24; size: 14; weight: 580; anchors.centerIn: parent; color: "#fff" }
            }
            Rectangle {
                anchors.right: parent.right
                anchors.bottom: parent.bottom
                anchors.margins: 12
                visible: choice.selected
                width: 32
                height: width
                radius: width / 2
                color: ui.editor.accent
                Glyph { anchors.centerIn: parent; text: "check"; color: ui.editor.accentText; size: 21 }
            }
        }
        onClicked: ui.model.select(path)
    }

    // A área livre dá acesso ao desktop. Todas as teclas ficam na janela de teste.
    MouseArea {
        anchors.fill: parent
        onClicked: ui.model.expanded = !ui.model.expanded
    }

    // A session already has the desktop on each output. Only the standalone
    // editor needs this second copy for its interactive preview.
    Loader {
        anchors.fill: parent
        active: ui.model.editorVisible
        sourceComponent: Item {
            DesktopShortcut { anchors.fill:parent; host:ui.model; theme:ui; output:ui.model.output }
            WidgetLayer { host:ui.model;theme:ui;output:ui.model.output;transitionProgress:ui.wallpaperProgress }
            Loader {
                anchors.fill:parent
                active:!!ui.preferences.setup?.frameEnabled || !!ui.preferences.setup?.screenCornersEnabled
                sourceComponent:DisplayFrame {host:ui.model;theme:ui;output:ui.model.output}
            }
            DesktopBar {
                x:ui.preferences.barEdge==="right"?parent.width-width:0
                y:ui.preferences.barEdge==="bottom"?parent.height-height:0
                width:ui.preferences.vertical?implicitWidth:parent.width
                height:ui.preferences.vertical?parent.height:implicitHeight
                visible:ui.model.profile.barVisible
                host:ui.model;theme:ui
            }

            DockHost {
                readonly property string bar: prefs.barEdge
                readonly property real gap: prefs.inset
                readonly property int offset: prefs.dockOffset(edge,output)
                x:vertical ? (edge==="left" ? offset : parent.width-width-offset) : (parent.width-width+(bar==="left" ? gap : bar==="right" ? -gap:0))/2
                y:!vertical ? (edge==="top" ? offset : parent.height-height-offset) : (parent.height-height+(bar==="top" ? gap : bar==="bottom" ? -gap:0))/2
                host:ui.model;theme:ui;output:ui.model.output
                limit:vertical ? ui.height-prefs.dockOffset("top",output)-prefs.dockOffset("bottom",output)
                               : ui.width-prefs.dockOffset("left",output)-prefs.dockOffset("right",output)
                visible:ui.preferences.dockMode!=="off"
            }
        }
    }

    property string page: "colors"
    property bool studioMode: false
    property string studioOrigin: "colors"
    readonly property var pageOrder: ["looks","colors","bar","menu","lock","alerts","tuning","profiles","languages","session","shellUpdates","hyprland",portableBackend]
    property int tabDir: 1
    property string prevPage: "colors"
    property real tabProgress: 1
    onPageChanged: {
        const nextIdx = ui.pageOrder.indexOf(page)
        const prevIdx = ui.pageOrder.indexOf(ui.prevPage)
        if (nextIdx >= 0 && prevIdx >= 0 && nextIdx !== prevIdx)
            ui.tabDir = nextIdx < prevIdx ? -1 : 1
        else if (nextIdx >= 0 && prevIdx < 0)
            ui.tabDir = 1
        ui.prevPage = page
        if (ui.preferences.motion) {
            ui.tabProgress = 0
            tabAnim.restart()
        } else ui.tabProgress = 1
    }
    MotionNumber {
        id: tabAnim
        target: ui
        property: "tabProgress"
        from: 0
        to: 1
        prefs: ui.preferences
        token: "elementMove"
        base: 145
        curveName: "expressiveFastEffects"
    }
    readonly property var studioSkin: studioMode && preferences.settingsSkin!=="material" ? editorStyle : null
    readonly property var editor: studioSkin || ui
    // The desktop panel can stay dark even with a light Material palette.
    readonly property color editorPanel: studioSkin?.bg || Looks.popupSurface(ui)
    readonly property var sidebarColor: ink.hslLightness < .5 ? Qt.tint(colors.surface, Qt.alpha(accent,.08)) : null
    readonly property color editorCard: sidebarColor ? colors.surface : cardColor
    EditorStyle {
        id: editorStyle
        theme: ui
        accentChoice: ui.studioMode ? ui.preferences.settingsAccent : "auto"
    }
    readonly property bool themed: (!!preferences.visualBase || preferences.settingsSkin!=="material") && !studioMode
    readonly property bool hasHyprland: !!model.compositor?.hyprlandDesktop
    readonly property string portableBackend: model.compositor?.canEditPortableSettings ? model.compositor.backend : ""
    readonly property bool portablePage: !!portableBackend && page===portableBackend
    readonly property var portableEditor: waylandEditor
    PortableEditor { id:waylandEditor; theme:ui }
    onPortableBackendChanged: if (["labwc","niri","mangowc"].includes(page) && !portablePage) page="session"
    readonly property bool compositorPage: page==="jay" || page==="hyprland"
    readonly property bool jayPage: compositorPage
    // Keep the instance used by Jay profile import/export separate. The active
    // compositor's editor survives changes between the five settings skins.
    readonly property var nativeEditor: hyprEditor.item || jayEditor
    // Retain draft, transaction and cancellation handler if the preview lost
    // IPC. The shortcut provider is *not* kept, and writes still require the
    // verified desktop. The real attached session is deliberately unchanged.
    property bool keepPreviewEditor: false
    onHasHyprlandChanged: {
        if (hasHyprland && model.compositor.recoveryPreview) keepPreviewEditor=true
        if (!hasHyprland && page==="hyprland") page="session"
    }
    readonly property bool editingLook: (!themed && page==="looks" && !!appearance.operation)
        || !!tuning.item?.interacting || !!otherSettings.item?.interacting
        || (!themed && page === "hyprland" && !!hyprEditor.item?.searchInteracting)
    readonly property string section: themed ? (otherSettings.item?.current || page) : page
    readonly property var preferenceIcons: Object.keys(Catalog.entries).map(id=>Catalog.entry(id,"breeze").icon)
    function selectPage(next: string): void {
        if (next==="jay" || next==="hyprland")
            next=hasHyprland ? "hyprland" : (portableBackend || "session")
        page=next
        if (next==="menu" && !themed && menuPage.item) menuPage.item.choosing=false
        if (themed && otherSettings.status===Loader.Ready) otherSettings.item.external()
    }
    function showSettings(next:string):void {
        studioMode=false
        model.expanded=true
        selectPage(next)
        model.raisePanel()
    }
    function showTuning(field:string):void {
        showSettings("tuning")
        if (!field) return
        Qt.callLater(function() {
            if (ui.page !== "tuning" || !ui.model.expanded) return
            if (ui.themed) otherSettings.item?.go("tuning", field)
            else tuning.item?.reveal(field)
        })
    }
    function editLauncherIcon():void {
        if (themed) { selectPage("launcherIcon"); return }
        page="bar"
        barPage.active=true
        barPage.item?.editIcon()
    }
    function studio(next:string):void {
        if (!studioMode) studioOrigin=page
        if (next==="icon") {editLauncherIcon();return}
        if (next==="looks") {
            appearance.section=5
            appearance.category=appearance.sectionOf(preferences.lookId)
            appearance.operation=""
        }
        page=next
        studioMode=true
    }
    onThemedChanged: {
        if (!themed && !portablePage && !["looks","colors","bar","menu","lock","alerts","profiles","tuning","languages","jay","hyprland","session","shellUpdates"].includes(page)) page="looks"
        if (themed) appearance.operation=""
    }
    Connections {
        target:ui.model
        function onExpandedChanged():void {
            if (!ui.model.expanded) {
                nativeEditor?.stopRecording()
                ui.studioMode=false
            }
        }
    }
    function chooseSystemParts(): void {
        appearance.section=5
        appearance.operation=""
        page="looks"
    }
    Rectangle {
        id: board
        objectName:"appearance-editor"
        Accessible.name:I18n.t(Catalog.editorLabel(ui.preferences.settingsSkin))
        x: boardDrag.frameX
        y: boardDrag.frameY
        width: 982
        height: 574
        radius: ui.editor.curve===36?17:ui.editor.curve
        color: ui.editorPanel
        border.width: 1
        border.color: ui.studioSkin?.border || "#58e4dafa"
        transformOrigin: Item.TopLeft
        readonly property real fit: Math.min(boardDrag.availableWidth/width,boardDrag.availableHeight/height)
        property real editorPresence: enabled ? 1 : 0
        Behavior on editorPresence {
            MotionNumber {
                prefs: ui.preferences
                token: "elementMove"
                base: board.enabled ? 200 : 140
                curveName: board.enabled ? "emphasizedDecel" : "emphasizedAccel"
            }
        }
        readonly property real presentPhase: ui.model.editorVisible ? board.editorPresence : (ui.themed || ui.model.folderDialog ? 0 : (ui.model.settingsPresence ?? (board.enabled ? 1 : 0)))
        visible: presentPhase > 0.001
        enabled: ui.model.expanded && !ui.model.folderDialog && !ui.themed
        opacity: presentPhase
        scale: (boardDrag.maximized ? fit : Math.min(1,fit)) * (0.97 + 0.03 * presentPhase)
        transform: Translate { y: 12 * (1 - board.presentPhase) }
        MouseArea { anchors.fill: parent }
        WindowDrag {
            id: boardDrag
            objectName: "material-title-drag"
            frame: board
            prefs: ui.preferences
            zoom: board.scale
            width: parent.width
            height: 74
        }
        Rectangle {
            visible:!ui.studioMode && ui.model.editorVisible
            x: 18; y: 18
            width: 188; height: 44
            radius: 22
            color: "#0c0c0e"; border.width: 2; border.color: ui.editor.accent
            Row {
                anchors.centerIn: parent
                spacing: 9
                Image {
                    width:25; height:25; visible:status===Image.Ready; source:ui.model.fileUrl(ui.model.distro.logo)
                    sourceSize.width:56; fillMode:Image.PreserveAspectFit
                }
                Copy {
                    text:ui.model.distro.pretty; size:16; weight:540; anchors.verticalCenter:parent.verticalCenter
                    width: Math.min(implicitWidth,135)
                }
            }
        }
        Pressable {
            id:replay
            objectName: "welcome-replay"
            x:18;y:19;implicitWidth:188
            visible:!ui.studioMode && ui.model.desktopMode
            title:I18n.t("Rever apresentação"); label:I18n.t("Boas-vindas")
            contentItem:AnantaMark { theme:ui; label:replay.label; ink:replay.fore }
            onClicked:ui.model.tools.replayWelcome()
        }
        Pressable {
            x:18;y:19;width:190
            visible:ui.studioMode
            symbol:"arrow_back";title:I18n.t("Voltar aos ajustes");label:title
            objectName:"studio-back"
            onClicked:{ui.studioMode=false;ui.selectPage(ui.preferences.settingsSkin==="material" ? "looks" : ui.studioOrigin)}
        }
        Rectangle {
            y: 12
            width: pageTabs.width + 16; height: 56
            radius: ui.studioSkin?.radius ?? 30
            // Center the tabs between the two real button groups. Only the
            // current tab needs a caption, so changing language cannot shift
            // the trailing controls over the navigation.
            readonly property real leading: 18 + (ui.studioMode ? 190 : 188)
            x: Math.round(leading + (boardActions.x - leading - width) / 2)
            color: Qt.tint(ui.editorPanel, Qt.alpha(ui.editor.ink,.045))
            Row {
                id: pageTabs
                anchors.centerIn: parent
                spacing: 4
                Pressable {
                    symbol: "palette"; title: I18n.t("Estilos"); label: active ? title : ""
                    active: ui.page === "looks"; plain: true
                    onClicked: ui.selectPage("looks")
                }
                Pressable {
                    symbol: "wallpaper"; title: I18n.t("Fundo e cores"); label: active ? I18n.t("Cores") : ""
                    active: ui.page === "colors"; plain: true
                    onClicked: ui.selectPage("colors")
                }
                Pressable {
                    objectName:"bar-tab"
                    symbol: "view_compact"; title: I18n.t("Barra"); label: active ? title : ""
                    active: ui.page === "bar"; plain: true
                    onClicked: ui.selectPage("bar")
                }
                Pressable {
                    objectName:"launcher-tab"
                    symbol: "apps"; title: I18n.t("Lançador"); label: active ? title : ""
                    active: ui.page === "menu"; plain: true
                    onClicked: ui.selectPage("menu")
                }
                Pressable {
                    symbol: "lock"; title: I18n.t("Bloqueio"); label: active ? title : ""
                    active: ui.page === "lock"; plain: true
                    onClicked: ui.selectPage("lock")
                }
                Pressable {
                    objectName: "alerts-tab"
                    symbol: "notifications"; title: I18n.t("Notificações"); label: active ? I18n.t("Avisos") : ""
                    active: ui.page === "alerts"; plain: true
                    onClicked: ui.selectPage("alerts")
                }
                Pressable {
                    objectName:"tuning-tab"
                    symbol:"dashboard_customize";title:I18n.t("Ajustes finos");label:active?title:""
                    active:ui.page==="tuning";plain:true
                    onClicked:ui.selectPage("tuning")
                }
                Pressable {
                    objectName:"profiles-tab"
                    symbol: "import_export"; title: I18n.t("Perfis declarativos"); label: active ? I18n.t("Perfis") : ""
                    active: ui.page === "profiles"; plain: true
                    onClicked: ui.selectPage("profiles")
                }
                Pressable {
                    objectName: "languages-tab"
                    symbol: "language"; title: I18n.t("Idiomas"); label: active ? title : ""
                    active: ui.page === "languages"; plain: true
                    onClicked: ui.selectPage("languages")
                }
                Pressable {
                    objectName: "session-tab"
                    symbol: "desktop_windows"; title: I18n.t("Sessão"); label: active ? title : ""
                    active: ui.page==="session"; plain: true
                    onClicked: ui.selectPage("session")
                }
                Pressable {
                    objectName: "shellUpdates-tab"
                    symbol: "sync"; title: I18n.t("Atualizações"); label: active ? title : ""
                    active: ui.page === "shellUpdates"; plain: true
                    onClicked: ui.selectPage("shellUpdates")
                }
                Pressable {
                    objectName: ui.portableBackend+"-tab"
                    visible: !!ui.portableBackend
                    symbol: "tune"; title: waylandEditor.name; label: active ? title : ""
                    active: ui.portablePage; plain: true
                    onClicked: ui.studioSkin ? ui.showSettings(ui.portableBackend) : ui.selectPage(ui.portableBackend)
                }
                Pressable {
                    objectName: "hyprland-tab"
                    visible: ui.hasHyprland
                    symbol: "tune"; title: I18n.t("Hyprland"); label: active ? title : ""
                    active: ui.compositorPage; plain: true
                    onClicked: ui.studioSkin ? ui.showSettings("hyprland") : ui.selectPage("hyprland")
                }
            }
        }
        Row {
            id:boardActions
            anchors.right: parent.right
            anchors.rightMargin: 18
            y: 19
            spacing: 9
            Pressable {
                symbol: "space_dashboard"; title: I18n.t("Abrir Dashboard")
                onClicked: { ui.model.expanded = false; ui.model.tools.action("dashboard",true) }
            }
            Pressable {
                symbol: "visibility"; title: I18n.t("Ver o desktop (Esc)")
                onClicked: ui.model.expanded = false
            }
            Pressable {
                visible:ui.model.editorVisible
                symbol: "close"; title: I18n.t("Fechar a prévia (Ctrl+Q)")
                onClicked: ui.model.closePreview()
            }
        }
        Item {
            id: content
            x: 18; y: 80
            width: 946; height: 476
            opacity: 0.84 + 0.16 * ui.tabProgress
            transform: Translate { x: ui.tabDir * 10 * (1 - ui.tabProgress) }
            Loader {
                id: colorPage
                anchors.fill: parent
                active: ui.page === "colors" && !ui.themed && ui.model.expanded
                sourceComponent: Column {
                    spacing: 12
                    Plate {
                        width: parent.width; height: 231
                        Row {
                            x: 15; y: 14; spacing: 12
                            Badge { glyph: "wallpaper"; tone: ui.editor.tertiary }
                            Caption {
                                anchors.verticalCenter: parent.verticalCenter
                                name: I18n.t("Papel de parede")
                                note: ui.model.nameOf(ui.model.activePath)
                            }
                        }
                        Pressable {
                            anchors.right: parent.right
                            anchors.rightMargin: 17
                            y: 18
                            title: I18n.t("Abrir imagem (Ctrl+O)"); label: I18n.t("Abrir imagem"); active: true
                            symbol: "folder_open"
                            onClicked: ui.browse()
                        }
                        Row {
                            x: 16; y: 78; spacing: 10
                            Repeater {
                                model: ui.slots
                                WallpaperChoice {
                                    required property var modelData
                                    path: modelData.path
                                    name: modelData.name
                                }
                            }
                            Controls.AbstractButton {
                                id: customFile
                                implicitWidth: 221 + (3 - ui.slots.length) * 231; implicitHeight: 136
                                hoverEnabled: true
                                Accessible.name: I18n.t("Escolher uma imagem do computador")
                                background: Rectangle {
                                    radius: 20
                                    color: customFile.hovered ? Qt.lighter(ui.editor.chip, 1.24) : ui.editor.chip
                                    border.width: customFile.visualFocus ? 2 : 0; border.color: "#fff"
                                }
                                contentItem: Column {
                                    topPadding: 22
                                    spacing: 6
                                    Badge { glyph: "add"; anchors.horizontalCenter: parent.horizontalCenter; width: 42; height: 42 }
                                    Copy { text: I18n.t("Sua imagem"); size: 17; weight: 620; anchors.horizontalCenter: parent.horizontalCenter }
                                    Copy { text: I18n.t("Arraste aqui ou clique"); size: 13; color: ui.editor.faint; anchors.horizontalCenter: parent.horizontalCenter }
                                }
                                onClicked: ui.browse()
                            }
                        }
                    }
                    Row {
                        width: parent.width; height: 233
                        spacing: 12
                        Plate {
                            width: 540; height: parent.height
                            Row {
                                x: 15; y: 14; spacing: 12
                                Badge { glyph: "palette" }
                                Caption {
                                    anchors.verticalCenter: parent.verticalCenter
                                    name: I18n.t("Cores do Matugen")
                                    note: ui.loading ? I18n.t("Extraindo cores…") : I18n.t("Cor de origem   ") + ui.colors.source_color.toUpperCase()
                                }
                            }
                            Pressable {
                                anchors.right: parent.right; anchors.rightMargin: 16; y: 19
                                symbol: "refresh"; title: I18n.t("Extrair as cores de novo")
                                onClicked: ui.generate()
                                enabled: !ui.loading && !!ui.model.activePath
                            }
                            Row {
                                x: 17; y: 76; spacing: 6
                                Repeater {
                                    model: ["primary", "secondary", "tertiary", "primary_container", "surface_container_highest"]
                                    Rectangle {
                                        required property string modelData
                                        width: 96; height: 77; radius: 19
                                        color: ui.colors[modelData]
                                        Behavior on color { MotionColor { prefs:ui.preferences; token:"elementMoveFast" } }
                                        Copy {
                                            text: ui.colors[parent.modelData].toUpperCase()
                                            anchors.centerIn: parent
                                            size: 14; weight: 620
                                            color: ["primary_container", "surface_container_highest"].includes(parent.modelData) ? "#fff" : "#191526"
                                        }
                                    }
                                }
                            }
                            Flow {
                                x: 14; y: 158; width: 512; spacing: 4
                                Repeater {
                                    model: ui.model.schemes
                                    Pressable {
                                        required property var modelData
                                        title: modelData.label; label: title
                                        active: ui.model.selectedScheme === modelData.value
                                        width: ui.schemeWidths[modelData.value] || 94
                                        height: 32
                                        onClicked: {
                                            ui.model.selectedScheme = modelData.value
                                            ui.preferences.setPaletteFollowing(true)
                                        }
                                    }
                                }
                            }
                        }
                        Plate {
                            width: 394; height: parent.height
                            color: ui.studioSkin?.base || ui.sidebarColor || Qt.darker(ui.base, 1.5)
                            Row {
                                x: 16; y: 15; spacing: 12
                                Badge { glyph: ui.model.follow ? "sync" : "lock"; tone: ui.editor.secondary }
                                Caption {
                                    maxWidth: 302
                                    anchors.verticalCenter: parent.verticalCenter
                                    name: I18n.t("Seguir papel de parede")
                                    note: ui.model.follow ? I18n.t("A paleta acompanha o fundo.") : I18n.t("As cores atuais estão fixadas.")
                                }
                            }
                            Row {
                                x: 17; y: 81; spacing: 6
                                Pressable {
                                    title: I18n.t("Automático"); label: title; symbol: "auto_awesome"
                                    width: 176; active: ui.model.follow
                                    onClicked: ui.preferences.setPaletteFollowing(true)
                                }
                                Pressable {
                                    title: I18n.t("Fixar cores"); label: title; symbol: "lock"
                                    width: 176; active: !ui.model.follow
                                    onClicked: ui.preferences.setPaletteFollowing(false)
                                }
                            }
                            Copy {
                                x: 20; y: 135
                                text: ui.problem || I18n.message(ui.model.profile.error) || ui.exportMessage || I18n.t("Gere uma prévia do seu tema para o navegador.")
                                color: ui.problem ? (ui.studioSkin?.error || "#ffccc5") : ui.editor.ink
                                width: 355; size: 13; maximumLineCount: 2; wrapMode: Text.Wrap
                            }
                            Pressable {
                                x: 17; y: 173; width: 358; height: 43
                                title: I18n.t("Exportar prévia"); label: ui.exporting ? I18n.t("Preparando…") : title
                                symbol: "open_in_new"; active: true
                                enabled: !ui.exporting && !ui.loading && !!ui.model.activePath
                                onClicked: ui.exportRequested()
                            }
                        }
                    }
                }
            }
            LookSettings {
                id:appearance
                anchors.fill:parent
                visible:ui.page==="looks"
                theme:ui.editor
                prefs:ui.model.profile
            }
            // Load an editor on first use, then keep its in-progress
            // selection/search when the user switches tabs.
            component Editor: Loader {
                required property string tab
                anchors.fill: parent
                visible: ui.page === tab
                active: false
                onVisibleChanged: if (visible) active = true
                Component.onCompleted: if (visible) active = true
            }
            Editor {
                id: barPage
                tab: "bar"
                sourceComponent: BarSettings { theme: ui.editor; prefs: ui.model.profile }
            }
            Editor {
                id: menuPage
                tab: "menu"
                sourceComponent: MenuSettings { theme: ui.editor; prefs: ui.model.profile }
            }
            Loader {
                anchors.fill: parent
                active: ui.page === "lock"
                sourceComponent: Component { LockSettings { theme: ui.editor; host: ui.model } }
            }
            Loader {
                anchors.fill: parent
                active: ui.page === "alerts" && !ui.themed && ui.model.expanded
                sourceComponent: Component { NoticeSettings { theme: ui.editor } }
            }
            Loader {
                id:tuning
                anchors.fill:parent
                active:ui.page==="tuning" && !ui.themed && ui.model.expanded
                sourceComponent:Component {TuningPage {theme:ui;skin:ui.studioSkin}}
            }
            Loader {
                anchors.fill: parent
                active: ui.page === "profiles" && !ui.themed && ui.model.expanded
                sourceComponent: Component { ProfileSettings { theme: ui.editor } }
            }
            Loader {
                anchors.fill: parent
                active: ui.page === "languages" && !ui.themed && ui.model.expanded
                sourceComponent: Component { LanguageSettings { theme: ui; skin:ui.studioSkin } }
            }
            Loader {
                anchors.fill: parent
                active: ui.page==="session" && !ui.themed && ui.model.expanded
                sourceComponent: Component { SessionOverview { theme:ui;skin:ui.studioSkin } }
            }
            Loader {
                anchors.fill: parent
                active: ui.page === "shellUpdates" && !ui.themed && ui.model.expanded
                sourceComponent: Component { ShellUpdatePage { theme: ui; skin:ui.studioSkin } }
            }
            CompositorSettings {
                id: jayEditor
                anchors.fill: parent
                visible: false
                hyprland: false
                theme: ui
            }
            Loader {
                anchors.fill: parent
                active: ui.portablePage && !ui.themed && ui.model.expanded
                sourceComponent: Component { PortableSettings { theme:ui; skin:ui.studioSkin } }
            }
            Loader {
                id:hyprEditor
                anchors.fill:parent
                active:ui.hasHyprland || ui.keepPreviewEditor
                visible:ui.page==="hyprland"
                sourceComponent:Component { CompositorSettings { theme:ui; compositor:"hyprland"; hyprland:true } }
            }
            Loader {
                active:ui.hasHyprland && !!hyprEditor.item
                onActiveChanged:if (active)
                    setSource(Qt.resolvedUrl("adapters/hyprland/Shortcuts.qml"),{editor:hyprEditor.item,tools:ui.model.tools})
            }
        }
    }

    function openJay(value: bool): void {
        showSettings(value ? "jay" : "colors")
    }
    function settings(): var { return jayEditor }
    Shortcut {
        enabled: !ui.themed && ui.page === "hyprland" && ui.model.expanded && !ui.model.folderDialog &&
            !ui.model.tools.page && !ui.model.tools.recording && !!hyprEditor.item?.searchInteracting
        sequence: "Esc"
        onActivated: hyprEditor.item.clearSearch()
    }
    Loader {
        id:otherSettings
        anchors.fill:parent
        active:ui.themed && (ui.model.expanded || ui.model.settingsPresence > 0.001)
        enabled:!ui.model.folderDialog
        visible:enabled
        sourceComponent: Component { SettingsWindow { objectName:"native-settings"; theme:ui; jay:jayEditor } }
    }
    Loader {
        id: filePanel
        active:ui.model.folderDialog
        anchors.fill:parent
        z:20
        sourceComponent:Component {
            LocalImages {
                theme:ui
                mode:/^button[1-6]File$/.test(ui.model.pickMode)?"launcherIcon":ui.model.pickMode
                startPath:["profile","calendar","calendarFolder","paletteFolder","templateFolder","captureFolder"].includes(ui.model.pickMode) ? "" : ui.preferences.folder
                onChosen:path=>ui.model.closePicker(path)
                onCancelled:ui.model.closePicker("")
            }
        }
    }
    Rectangle {
        id:saveWarning
        property bool confirming:false
        property real warningPhase: (!!ui.preferences?.error && ui.model.expanded && !ui.model.folderDialog) ? 1 : 0
        Behavior on warningPhase {
            MotionNumber {
                prefs: ui.preferences
                token: "elementMove"
                base: 150
                curveName: "emphasizedDecel"
            }
        }
        visible:warningPhase > 0.001
        opacity:warningPhase
        transform: Translate { y: 10 * (1 - saveWarning.warningPhase) }
        onVisibleChanged:if (!visible) confirming=false
        anchors.horizontalCenter:parent.horizontalCenter
        anchors.bottom:parent.bottom;anchors.bottomMargin:22
        width:Math.min(660,parent.width-32);height:Math.max(70,warningText.implicitHeight+29)
        radius:16;z:23;color:ui.panelColor;border.width:1;border.color:ui.accent
        Text {
            id:warningText;x:16;anchors.verticalCenter:parent.verticalCenter
            width:parent.width-32-(reloadButton.visible?reloadButton.width+12:0)
            text:saveWarning.confirming?I18n.t("Descartar as alterações não salvas desta janela e reabrir o arquivo?"):I18n.message(ui.preferences?.error)
            textFormat:Text.PlainText;wrapMode:Text.WordWrap
            font.family:ui.family;font.pixelSize:15;color:ui.ink
            Accessible.role:Accessible.AlertMessage
        }
        DeskButton {
            id:reloadButton
            visible:!!ui.preferences?.conflicted
            anchors.right:parent.right;anchors.rightMargin:12;anchors.verticalCenter:parent.verticalCenter
            theme:ui;text:saveWarning.confirming?I18n.t("Descartar e reabrir"):I18n.t("Reabrir arquivo")
            title:text;outline:true
            onClicked:{
                if (saveWarning.confirming) ui.preferences.reloadFromDisk()
                else {saveWarning.confirming=true;confirmDelay.restart()}
            }
        }
        Timer {id:confirmDelay;interval:4500;onTriggered:saveWarning.confirming=false}
    }
    NoticeBanner {
        id: previewBanner
        availableWidth: ui.width
        visible: ui.model.editorVisible && !!ui.model.notices.banner
        z: 25
        host: ui.model
        theme: ui
        x: centered ? Math.round((parent.width - width) / 2) :
            atLeft ? Math.max(0, xPad - shadowPad) :
            Math.max(0, parent.width - width - Math.max(0, xPad - shadowPad))
        y: atBottom ? Math.max(0, parent.height - height - Math.max(0, yPad - shadowPad)) :
            Math.max(0, yPad - shadowPad)
    }
}
