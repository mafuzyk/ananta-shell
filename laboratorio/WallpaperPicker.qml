pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Controls as Controls
import Quickshell
import "Looks.js" as Looks
import "Motion.js" as Motion

Item {
    id: gallery
    required property var tools
    readonly property var prefs: tools.prefs
    readonly property var theme: tools.theme
    readonly property var host: tools.host
    property var files: []
    property int current: 0
    property bool revealed: false
    property bool dragged: false
    property bool pointerNavigation: false
    property string path: files[current] || ""
    property string readyPath: ""
    property string backing: ""
    property string issue: ""
    property bool roomy: false
    readonly property bool valid: readyPath === path && !!readyPath && !issue
    // The shell already extracted the active picture. Only sample a different
    // selection, or retry after invalidation, an error or a scheme change.
    readonly property bool useActivePalette: !!path && path === host.activePath && host.paletteIsCurrent
    readonly property bool hasSample: host.follow && !useActivePalette && !!path &&
        !samples.busy && !samples.error && samples.appliedPath === path && samples.appliedScheme === host.selectedScheme &&
        samples.appliedMode === samples.mode && samples.appliedOled === !!host.paletteOled
    readonly property var colors: hasSample ? samples.colors : host.palette
    readonly property string skin: prefs.wallpaperSkin || "material"
    readonly property bool win: skin==="fluent"
    readonly property bool mac: skin==="apple"
    readonly property bool kde: skin==="breeze"
    readonly property bool gnome: skin==="yaru"
    readonly property bool isSystem: win || mac || kde || gnome
    readonly property bool dark: prefs.darkFor(skin)
    readonly property bool film: !isSystem || mac
    readonly property string family: mac?"Adwaita Sans":gnome?"Cantarell":isSystem?"Noto Sans":theme.family
    readonly property color ink: isSystem ? (dark?"#f4f4f6":"#242428") : colors.on_surface
    readonly property color basePlate: win?(dark?"#202227":"#edf3fb"):mac?(dark?"#202021":"#f5f5f7"):
        kde?(dark?"#292e31":"#eff0f1"):gnome?(dark?"#242424":"#fafafa"):Qt.tint(Qt.darker(colors.primary_container,2.8),"#860e0d12")
    readonly property color plate: isSystem && prefs.dynamicColors ? Qt.tint(basePlate,Qt.alpha(colors.primary_container,dark?.19:.08)) : basePlate
    readonly property color sheet: isSystem ? Qt.tint(plate,Qt.alpha(ink,dark?.055:.035)) : plate
    readonly property color edge: Qt.alpha(ink,dark?.17:.14)
    readonly property color systemAccent: win?(dark?"#60cdff":"#0067c0"):mac?(dark?"#569cff":"#005abb"):
        kde?(dark?"#62c5ff":"#116ea9"):(dark?"#ff986d":"#ba3c10")
    readonly property color accent: isSystem ? (prefs.dynamicColors ?
        (hasSample ? Looks.fitAccent(dark?colors.primary:colors.source_color,plate) : theme.dynamicAccent(!dark))
        : systemAccent) : colors.primary
    readonly property color accentText: isSystem ? Looks.foregroundFor(accent) : colors.on_primary
    readonly property real curve: mac?15:win?9:kde?5:gnome?16:theme.curve
    readonly property real tileCurve: mac?8:win?6:kde?2:gnome?10:14
    readonly property int rail: mac?164:kde?182:0
    readonly property int gutter: mac?16:gnome?28:20
    readonly property int columns: win?2:kde?3:gnome?4:1
    readonly property string imageName: path?host.nameOf(path):I18n.t("Nenhuma imagem")
    readonly property string statusText: !files.length ? "" : I18n.t(issue) || (samples.error && host.follow && !useActivePalette ? I18n.message(samples.error) :
        !host.follow ? I18n.t("Cores fixas") : !useActivePalette && !hasSample ? I18n.t("Extraindo paleta…") :
        "Matugen  ·  " + (host.schemes.find(s=>s.value===host.selectedScheme)?.label || host.selectedScheme))
    readonly property real fit: Math.min(1, Math.max(.51,(width-42)/1056),Math.max(.54,(height-8)/540))
    readonly property int deckHeight: 256
    readonly property bool move: prefs.motion && revealed

    function present(): void {
        pointerNavigation = false
        roomy = false
        backing = host.activePath
        files = prefs.wallpaperFiles
        current = Math.max(0,files.indexOf(host.activePath))
        if (path && cover.status === Image.Ready) readyPath = path
        revealed = true
        Qt.callLater(gallery.positionSelection)
    }
    function positionSelection(): void {
        if (files.length) reel.positionViewAtIndex(current,GridView.Contain)
    }
    function select(n: int, pointer: bool): void {
        if (!files.length) return
        pointerNavigation = pointer
        const idx = (n+files.length)%files.length
        if (idx !== current) {
            issue = ""
            current = idx
            positionSelection()
        }
    }
    function chooseFolder(): void { tools.dismiss(); host.chooseFolder() }
    function shuffle(): void {
        if (files.length>1) select(current+1+Math.floor(Math.random()*(files.length-1)),true)
    }
    function accept(): void {
        if (!valid) return
        host.applyWallpaper(path, hasSample ? samples.colors : null)
        tools.dismiss()
    }
    function press(e: var): void {
        if (e.key === Qt.Key_Escape) tools.dismiss()
        else if (e.key === Qt.Key_O && (e.modifiers & Qt.ControlModifier)) chooseFolder()
        else if (e.key === Qt.Key_Up && !film) select(Math.max(0,current-columns),false)
        else if (e.key === Qt.Key_Down && !film) select(Math.min(files.length-1,current+columns),false)
        else if ([Qt.Key_Left,Qt.Key_Up,Qt.Key_Backtab].includes(e.key)) select(current-1,false)
        else if ([Qt.Key_Right,Qt.Key_Down,Qt.Key_Tab].includes(e.key)) select(current+1,false)
        else if (e.key === Qt.Key_Home) select(0,false)
        else if (e.key === Qt.Key_End) select(files.length-1,false)
        else if (e.key === Qt.Key_PageUp) select(Math.max(0,current-5),false)
        else if (e.key === Qt.Key_PageDown) select(Math.min(files.length-1,current+5),false)
        else if (e.key === Qt.Key_Return || e.key === Qt.Key_Enter) accept()
        else if (e.key === Qt.Key_Space && !e.isAutoRepeat) revealed = !revealed
        else if (e.key === Qt.Key_R && files.length > 1) select(current+1+Math.floor(Math.random()*(files.length-1)),false)
    }
    Component.onCompleted: if (visible && !revealed) present()
    onVisibleChanged: {
        if (visible) present()
        else { revealed = false; files = []; readyPath = ""; issue = "" }
    }
    Connections {
        target: gallery.prefs
        function onWallpaperFilesChanged() {
            if (gallery.visible) {
                const selected = gallery.path
                gallery.files = gallery.prefs.wallpaperFiles
                gallery.current = Math.max(0,gallery.files.indexOf(selected))
                Qt.callLater(gallery.positionSelection)
            }
        }
    }
    // A fila do Qt decodifica as imagens em série. Aqueça só a primeira fileira.
    Timer { interval: 450; running: true; onTriggered: warm.model = gallery.prefs.wallpaperFiles.slice(0,5) }
    Repeater {
        id: warm
        model: []
        Image {
            required property string modelData
            sourceSize.width:430
            visible:false
            source:gallery.host.fileUrl(modelData)
            asynchronous:true; cache:true; autoTransform:true
            fillMode: Image.PreserveAspectCrop
        }
    }
    Matugen {
        id: samples
        wallpaper: gallery.visible && gallery.valid && !gallery.useActivePalette ? gallery.readyPath : ""
        scheme: gallery.host.selectedScheme
        mode: gallery.host.currentTone || "dark"
        oled: !!gallery.host.paletteOled
        follow: gallery.visible && gallery.host.follow && !!wallpaper
    }
    component Label: Text {
        property int weight: 520
        font.family: gallery.family
        font.pixelSize: 15
        font.weight: weight
        font.variableAxes: ({"wght":weight})
        color: gallery.ink
        textFormat: Text.PlainText
        maximumLineCount: 1
        elide: Text.ElideRight
        verticalAlignment: Text.AlignVCenter
    }
    component Glyph: Text {
        font.family: gallery.theme.symbolFamily
        font.features: ({"liga":1})
        font.pixelSize: 22
        color: gallery.accent
        Accessible.ignored: true
    }
    component Action: Controls.AbstractButton {
        id: action
        required property string symbol
        required property string label
        property bool emphasis: false
        property bool quiet: false
        property string title: label
        hoverEnabled: true
        implicitWidth: label ? 138 : 44
        implicitHeight: gallery.mac?34:gallery.isSystem?38:44
        opacity: enabled ? 1 : .5
        Accessible.name: title
        background: Rectangle {
            color: action.emphasis ? gallery.accent : Qt.alpha(gallery.ink,action.hovered?.14:action.quiet?0:.08)
            radius: gallery.gnome || !gallery.isSystem?height/2:gallery.kde?3:5
            border.width: action.visualFocus ? 2:gallery.kde && !action.quiet && !action.emphasis?1:0
            border.color: action.visualFocus ? gallery.ink : gallery.edge
        }
        contentItem: Item {
            Row {
                anchors.centerIn: parent
                spacing: 7
                Glyph {
                    visible:!!action.symbol
                    text:action.symbol; color:action.emphasis?gallery.accentText:gallery.ink
                    font.pixelSize:gallery.mac?17:gallery.isSystem?19:22
                }
                Label {
                    visible: !!action.label; text: action.label; weight: 650
                    color: action.emphasis ? gallery.accentText : gallery.ink
                    font.pixelSize:gallery.mac?13:gallery.isSystem?14:15
                    anchors.verticalCenter: parent.verticalCenter
                }
            }
        }
        Controls.ToolTip.visible: (hovered || visualFocus) && title!=="" && (!label || title!==label)
        Controls.ToolTip.text: title
        Controls.ToolTip.delay: 610
    }
    Rectangle { anchors.fill: parent; color: gallery.plate }
    // Os dois planos evitam um quadro vazio durante a leitura do próximo arquivo.
    Image {
        id: previous
        visible: cover.status !== Image.Ready || cover.opacity < 1 || !!gallery.issue
        anchors.fill: parent
        fillMode: Image.PreserveAspectCrop
        autoTransform: true
        sourceSize.width: gallery.host.wallpaperWidth
        source: gallery.visible ? gallery.host.fileUrl(gallery.backing) : ""
        asynchronous: true
        retainWhileLoading: true
    }
    Image {
        id: cover
        anchors.fill: parent
        fillMode: Image.PreserveAspectCrop
        autoTransform: true
        asynchronous: true
        retainWhileLoading: true
        sourceSize.width: previous.sourceSize.width
        source: gallery.visible ? gallery.host.fileUrl(gallery.path) : ""
        onStatusChanged: {
            if (!gallery.visible) return
            if (status === Image.Ready) {
                gallery.issue = ""
                gallery.readyPath = gallery.path
                if (gallery.prefs.motion && previous.source.toString() !== source.toString()) {
                    fade.restart()
                } else { opacity = 1; gallery.backing = gallery.readyPath }
            } else if (status === Image.Error) {
                gallery.issue = "Não consegui abrir esta imagem."
            }
        }
        MotionNumber on opacity {
            id: fade; running: false; from: 0; to: 1
            prefs: gallery.prefs; token: "elementMove"; base: 220; curveName: "expressiveFastEffects"
            onFinished: if (cover.status === Image.Ready) gallery.backing = gallery.readyPath
        }
    }
    MouseArea {
        anchors.fill: parent
        acceptedButtons: Qt.LeftButton | Qt.RightButton
        onClicked: e => {
            if (e.button === Qt.RightButton) gallery.tools.dismiss()
            else gallery.revealed = !gallery.revealed
        }
    }
    WheelHandler {
        acceptedDevices: PointerDevice.Mouse | PointerDevice.TouchPad
        onWheel: e => {
            if (gallery.revealed && gallery.isSystem && !gallery.film && reel.contains(reel.mapFromItem(gallery,e.x,e.y))) {
                e.accepted=false
                return
            }
            if (Math.abs(e.angleDelta.y) > 15) gallery.select(gallery.current+(e.angleDelta.y < 0 ? 1:-1),true)
            e.accepted = true
        }
    }
    Rectangle {
        width: parent.width; height: Math.min(460,parent.height*.6)
        anchors.bottom: parent.bottom
        gradient: Gradient {
            GradientStop { position: 0; color: "#0005040c" }
            GradientStop { position: 1; color: "#a6070610" }
        }
        opacity: deck.lift
    }
    Rectangle {
        id: deck
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.bottom: parent.bottom
        anchors.bottomMargin: gallery.isSystem?(gallery.height-height)/2:(height*gallery.fit-height)/2+35*gallery.fit
        width: gallery.isSystem ? Math.max(1,Math.min(gallery.width-28,gallery.roomy?1140:gallery.mac?880:gallery.gnome?890:970)) : 1056
        height: gallery.isSystem ? Math.min(gallery.height-30,gallery.roomy?670:gallery.gnome?560:520) : gallery.deckHeight
        property real lift: gallery.revealed ? 1 : 0
        readonly property real retreat: Math.max(gallery.tools.retreat, 1-lift)
        readonly property bool anchored: gallery.tools.pointerOpen && gallery.tools.triggerAnchor.valid
        readonly property var triggerShift: gallery.tools.triggerOffsetFor(x, y, width, height, 14)
        Behavior on lift {
            enabled:gallery.visible && gallery.prefs.motion
            MotionNumber { prefs:gallery.prefs; token:"elementMove"; base:gallery.revealed ? 215 : 145; curveName:"standardDecel" }
        }
        transformOrigin: deck.anchored ? gallery.tools.originFor(x, y, width, height, Item.Center) : Item.Center
        scale: gallery.isSystem ? 1-.018*retreat : gallery.fit
        radius: gallery.curve
        color: gallery.isSystem?gallery.plate:Qt.alpha(gallery.plate,gallery.prefs.panelAlpha/100)
        border.width: 1
        border.color: gallery.isSystem?gallery.edge:Qt.alpha(gallery.accent,.40)
        enabled: gallery.revealed
        opacity: lift
        transform: Translate {
            x: deck.anchored ? deck.triggerShift.x * deck.retreat : 0
            y: (deck.anchored ? deck.triggerShift.y : (gallery.isSystem ? 22 : 36)) * deck.retreat
        }
        MouseArea { anchors.fill: parent }
        Item {
            anchors.fill:parent
            visible:gallery.isSystem
            Rectangle {
                width:gallery.rail;height:parent.height
                visible:width>0
                color:gallery.sheet
                topLeftRadius:deck.radius;bottomLeftRadius:deck.radius
                Rectangle {anchors.right:parent.right;width:1;height:parent.height;color:gallery.edge}
                Row {
                    visible:gallery.mac;x:14;y:14;spacing:8
                    Repeater {
                        model:[["#ff5f57",I18n.t("Fechar")],["#febc2e",I18n.t("Ver imagem inteira")],["#28c840",I18n.t("Alternar tamanho da janela")]]
                        Controls.AbstractButton {
                            id:dot
                            required property int index
                            required property var modelData
                            width:20;height:22;hoverEnabled:true
                            Accessible.name:modelData[1]
                            Controls.ToolTip.text:Accessible.name
                            Controls.ToolTip.visible:hovered || visualFocus
                            background:Rectangle {
                                anchors.centerIn:parent;width:12;height:12;radius:6
                                color:dot.modelData[0];border.width:dot.visualFocus?2:0;border.color:gallery.ink
                            }
                            onClicked:{
                                if (index===0) gallery.tools.dismiss()
                                else if (index===1) gallery.revealed=false
                                else { gallery.roomy=!gallery.roomy; Qt.callLater(gallery.positionSelection) }
                            }
                        }
                    }
                }
                Column {
                    x:12;y:gallery.mac?58:62;width:parent.width-24;spacing:10
                    Label {
                        width:parent.width;text:gallery.mac?I18n.t("Fontes"):I18n.t("Origem");font.pixelSize:13;weight:670
                        color:Qt.alpha(gallery.ink,.79)
                    }
                    Action {
                        width:parent.width;symbol:"folder_open";label:gallery.mac?I18n.t("Pastas"):I18n.t("Escolher pasta")
                        title:I18n.t("Escolher pasta de imagens");onClicked:gallery.chooseFolder()
                    }
                    Row {
                        width:parent.width;spacing:7
                        Glyph {text:"photo_library";font.pixelSize:17;color:gallery.accent}
                        Label {text:I18n.t("Coleção atual");font.pixelSize:13;weight:620;width:parent.width-24}
                    }
                    Label {
                        width:parent.width;text:I18n.n(gallery.files.length, "%1 imagem", "%1 imagens");font.pixelSize:12
                        color:Qt.alpha(gallery.ink,.8)
                    }
                }
            }
            Rectangle {
                visible:gallery.win || gallery.gnome
                width:parent.width;height:gallery.gnome?54:47;topLeftRadius:deck.radius;topRightRadius:deck.radius
                color:gallery.sheet
                Rectangle {anchors.bottom:parent.bottom;width:parent.width;height:1;color:gallery.edge}
            }
            Label {
                x:gallery.rail+gallery.gutter
                y:gallery.win?7:gallery.gnome?13:15
                height:29
                width:gallery.gnome?parent.width-2*x:parent.width-x-124
                horizontalAlignment:gallery.gnome || gallery.mac?Text.AlignHCenter:Text.AlignLeft
                text:gallery.win?I18n.t("Personalização  ›  Tela de fundo"):gallery.gnome?I18n.t("Plano de fundo"):
                    gallery.kde?I18n.t("Papel de parede da área de trabalho"):I18n.t("Papel de Parede")
                font.pixelSize:gallery.win?14:gallery.kde?18:15;weight:gallery.mac?660:680
            }
            Row {
                visible:!gallery.mac
                anchors.right:parent.right;anchors.rightMargin:gallery.gutter
                y:gallery.gnome?8:5;spacing:7
                Action {
                    visible:!gallery.kde;symbol:"folder_open";label:gallery.gnome?I18n.t("Adicionar…"):I18n.t("Procurar…")
                    title:I18n.t("Escolher pasta de imagens");width:125;onClicked:gallery.chooseFolder()
                }
                Action {width:38;quiet:true;symbol:"close";label:"";title:I18n.t("Cancelar · Esc");onClicked:gallery.tools.dismiss()}
            }
            Label {
                visible:gallery.win || gallery.kde
                x:gallery.rail+gallery.gutter;y:gallery.win?61:57;width:reel.x+reel.width-x
                text:gallery.win?I18n.t("Personalize seu plano de fundo"):I18n.t("Imagens disponíveis")
                font.pixelSize:gallery.win?24:15;weight:gallery.win?670:620
            }
            Rectangle {
                id: previewPane
                readonly property real inset:gallery.kde?reel.x+reel.width+15:gallery.rail+gallery.gutter
                x:gallery.gnome?Math.round((parent.width-width)/2):inset
                y:gallery.win || gallery.kde?97:65
                width:Math.max(1,gallery.win?reel.x-inset-18:
                    gallery.gnome?Math.min(parent.width-2*gallery.gutter,Math.round(height*1.78)):parent.width-inset-gallery.gutter)
                height:Math.max(1,(gallery.win || gallery.kde?parent.height-75:reel.y-22)-y)
                radius:gallery.tileCurve;color:gallery.sheet
                border.width:1;border.color:gallery.edge
                RoundedArt {
                    anchors.fill:parent;anchors.margins:1
                    sampleWidth:Math.min(760,Math.max(160,Math.ceil(width*1.5)))
                    source:gallery.visible && gallery.isSystem?gallery.host.fileUrl(gallery.valid?gallery.path:gallery.backing):""
                    radius:gallery.tileCurve
                }
                Label {
                    visible:!gallery.valid && !gallery.backing
                    anchors.centerIn:parent;width:parent.width-18;horizontalAlignment:Text.AlignHCenter
                    text:gallery.files.length?(I18n.t(gallery.issue) || I18n.t("Carregando prévia…")):I18n.t("Nenhuma imagem")
                }
                Rectangle {
                    visible:!!gallery.path
                    height:29;width:Math.min(parent.width-12,caption.implicitWidth+16)
                    anchors.bottom:parent.bottom;anchors.bottomMargin:6
                    anchors.left:parent.left;anchors.leftMargin:6
                    radius:gallery.tileCurve;color:"#e51d1d21"
                    Label {
                        id:caption;anchors.fill:parent;anchors.leftMargin:8;anchors.rightMargin:8
                        text:gallery.imageName;font.pixelSize:13;weight:600;color:"white"
                    }
                }
            }
            Label {
                visible:gallery.gnome || gallery.mac
                x:reel.x;y:reel.y-22;height:20;width:reel.width
                text:gallery.gnome?I18n.t("Coleção de papéis de parede"):I18n.t("Imagens da coleção")
                font.pixelSize:13;weight:670
            }
            Rectangle {
                anchors.bottom:parent.bottom;width:parent.width-gallery.rail
                x:gallery.rail;height:gallery.mac?53:59;bottomRightRadius:deck.radius
                bottomLeftRadius:gallery.rail?0:deck.radius;color:gallery.sheet
                Rectangle {width:parent.width;height:1;color:gallery.edge}
            }
        }
        Row {
            visible:!gallery.isSystem
            x: 25; y: 17; height: 43; spacing: 13
            Rectangle {
                width: 42; height: 42; radius: 15; color: gallery.accent
                Glyph { anchors.centerIn: parent; text:"wallpaper"; color: gallery.accentText; font.pixelSize:26 }
            }
            Label { text: I18n.t("Papéis de parede"); font.pixelSize: 22; weight: 660; anchors.verticalCenter: parent.verticalCenter }
            Label {
                text: gallery.files.length ? (gallery.current+1) + " / " + gallery.files.length : I18n.t("Sem imagens")
                color: Qt.alpha(gallery.ink,.68); font.pixelSize: 15
                anchors.verticalCenter: parent.verticalCenter
            }
        }
        Row {
            visible:!gallery.isSystem
            y: 17; anchors.right: parent.right; anchors.rightMargin: 22; spacing: 8
            Action { symbol:"folder_open"; label:I18n.t("Pasta"); title:I18n.t("Escolher pasta"); width:104; onClicked:gallery.chooseFolder() }
            Action { symbol:"shuffle"; enabled:gallery.files.length>1; label:""; title:I18n.t("Sortear outro fundo"); onClicked:gallery.shuffle() }
            Action { symbol:"visibility"; label:""; title:I18n.t("Ver imagem inteira · Espaço"); onClicked: gallery.revealed = false }
            Action { symbol:"close"; label:""; title:I18n.t("Cancelar · Esc"); onClicked: gallery.tools.dismiss() }
        }
        Label {
            anchors.centerIn:reel;z:1
            visible:!gallery.files.length
            text:I18n.t("Escolha uma pasta com imagens para começar.")
            width:Math.max(1,reel.width-14);horizontalAlignment:Text.AlignHCenter;wrapMode:Text.WordWrap;maximumLineCount:2
            color:Qt.alpha(gallery.ink,.8)
        }
        GridView {
            id: reel
            x:gallery.win?Math.round(parent.width*.52):gallery.isSystem?gallery.rail+gallery.gutter:18
            y:gallery.win || gallery.kde?96:gallery.mac?parent.height-155:gallery.gnome?Math.round(parent.height*.54):69
            width:Math.max(1,gallery.kde?Math.floor((parent.width-x)*.57):parent.width-x-(gallery.isSystem?gallery.gutter:18))
            height:!gallery.isSystem?117:gallery.mac?89:Math.max(1,parent.height-y-66)
            cellWidth:!gallery.isSystem?204:gallery.mac?134:Math.max(1,Math.floor(width/gallery.columns))
            cellHeight:!gallery.isSystem?117:gallery.mac?89:gallery.gnome?92:110
            model: gallery.files
            currentIndex: gallery.current
            flow: gallery.film?GridView.FlowTopToBottom:GridView.FlowLeftToRight
            snapMode: gallery.film?GridView.SnapToRow:GridView.NoSnap
            boundsBehavior: Flickable.StopAtBounds
            highlightMoveDuration: 0
            clip: true
            cacheBuffer: 450
            Controls.ScrollBar.vertical: Controls.ScrollBar {
                policy:gallery.film?Controls.ScrollBar.AlwaysOff:Controls.ScrollBar.AsNeeded
                width:7
            }
            delegate: Controls.AbstractButton {
                id: thumb
                required property int index
                required property string modelData
                readonly property bool selected: index===gallery.current
                property real introOpacity: 0
                property real introSpread: 0
                width:reel.cellWidth;height:reel.cellHeight
                hoverEnabled: true
                Accessible.name: gallery.host.nameOf(modelData)
                Accessible.selected: selected
                opacity: gallery.prefs.motion ? introOpacity : 1
                scale: gallery.isSystem || !gallery.prefs.motion || selected ? 1 : hovered ? .986 : .952
                transform: [
                    Translate { y: gallery.prefs.motion ? (1 - thumb.introSpread) * 8 : 0 },
                    Scale {
                        origin.x: thumb.width/2; origin.y: thumb.height/2
                        xScale: gallery.prefs.motion ? .94 + .06 * thumb.introSpread : 1
                        yScale: xScale
                    }
                ]
                Behavior on scale { enabled: gallery.move; MotionNumber { prefs: gallery.prefs; token: "elementMove"; base:150; curveName:"expressiveFastEffects" } }
                Component.onCompleted: {
                    if (gallery.prefs.motion && thumb.index < 20) introAnim.restart()
                    else { introOpacity = 1; introSpread = 1 }
                }
                SequentialAnimation {
                    id: introAnim
                    PauseAnimation { duration: Math.min(Math.max(0, thumb.index), 20) * 16 }
                    ParallelAnimation {
                        MotionNumber {
                            target: thumb; property: "introOpacity"; from: 0; to: 1
                            prefs: gallery.prefs; token: "elementMove"; base:200; curveName: "expressiveFastEffects"
                        }
                        MotionNumber {
                            target: thumb; property: "introSpread"; from: 0; to: 1
                            prefs: gallery.prefs; token: "elementMove"; base:350; curveName: "expressiveFastSpatial"
                        }
                    }
                }
                onClicked: gallery.select(index,true)
                onDoubleClicked: if (selected) gallery.accept()
                background: Rectangle {
                    anchors.fill: parent; anchors.margins: 2
                    radius: gallery.tileCurve+3; color: gallery.isSystem?gallery.sheet:gallery.plate
                    border.width: thumb.selected || thumb.visualFocus ? (gallery.isSystem?2:3):0
                    border.color: thumb.visualFocus ? gallery.ink : gallery.accent
                }
                contentItem: Item {
                    RoundedArt {
                        id: small
                        anchors.fill: parent; anchors.margins:gallery.isSystem?5:7
                        anchors.bottomMargin:gallery.kde || gallery.win?24:gallery.isSystem?5:7
                        source: gallery.host.fileUrl(thumb.modelData)
                        sampleWidth: 430
                        retainWhileLoading: false
                        radius: gallery.tileCurve
                        shade: thumb.hovered ? -.075 : 0
                    }
                    Rectangle {
                        anchors.fill:small; radius:gallery.tileCurve
                        visible: !small.ready
                        color:Qt.alpha(gallery.ink,.08)
                        Label {
                            anchors.centerIn:parent
                            text:small.failed ? I18n.t("Indisponível") : I18n.t("Carregando…")
                            color:Qt.alpha(gallery.ink,.83)
                        }
                    }
                    Label {
                        visible:gallery.kde || gallery.win
                        x:8;width:parent.width-16;anchors.bottom:parent.bottom;anchors.bottomMargin:4
                        height:17;font.pixelSize:12;weight:thumb.selected?650:490
                        text:gallery.host.nameOf(thumb.modelData)
                    }
                    Rectangle {
                        visible: thumb.modelData === gallery.host.activePath
                        x:gallery.isSystem?10:15;y:x;width:gallery.isSystem?22:27;height:width;radius:width/2;color:gallery.accent
                        Glyph { anchors.centerIn: parent; font.pixelSize:gallery.isSystem?15:19; color:gallery.accentText;text:"check" }
                    }
                }
            }
        }
        Row {
            id:footer
            x:gallery.isSystem?gallery.rail+gallery.gutter:23
            anchors.verticalCenter:apply.verticalCenter
            spacing:gallery.isSystem?5:8
            Action { enabled:gallery.files.length>1; label:""; symbol:"chevron_left"; title:I18n.t("Anterior"); onClicked: gallery.select(gallery.current-1,true) }
            Action { enabled:gallery.files.length>1; label:""; symbol:"chevron_right"; title:I18n.t("Próximo"); onClicked: gallery.select(gallery.current+1,true) }
            Action {
                visible:gallery.isSystem;label:"";symbol:"shuffle";title:I18n.t("Sortear · R")
                width:34;quiet:true;enabled:gallery.files.length>1;onClicked:gallery.shuffle()
            }
            Action {
                visible:gallery.isSystem;label:"";symbol:"visibility";title:I18n.t("Ver imagem inteira · Espaço")
                width:34;quiet:true;onClicked:gallery.revealed=false
            }
            Column {
                anchors.verticalCenter: parent.verticalCenter;leftPadding:gallery.isSystem?2:7;spacing:2
                width:gallery.isSystem?Math.max(1,swatches.x-footer.x-190):350
                Label {
                    width:parent.width-parent.leftPadding;text:gallery.isSystem?
                        (gallery.files.length?(gallery.current+1)+I18n.t(" de ")+gallery.files.length:gallery.imageName):gallery.imageName
                    font.pixelSize:gallery.isSystem?13:17;weight:630
                }
                Label {
                    text:gallery.statusText;color:Qt.alpha(gallery.ink,.81)
                    width:parent.width-parent.leftPadding;font.pixelSize:gallery.isSystem?12:13
                }
            }
        }
        Row {
            id:swatches
            visible:!!gallery.path
            anchors.verticalCenter:apply.verticalCenter;anchors.right:apply.left
            anchors.rightMargin:gallery.isSystem?12:22;spacing:gallery.isSystem?-2:-5
            Repeater {
                model: [gallery.colors.primary,gallery.colors.secondary,gallery.colors.tertiary,gallery.colors.primary_container,gallery.colors.surface_container_highest]
                Rectangle {
                    required property string modelData
                    width:gallery.isSystem?19:37;height:width;radius:width/2
                    border.width:gallery.isSystem?2:3;border.color:gallery.isSystem?gallery.sheet:gallery.plate
                    color: modelData
                    Behavior on color { MotionColor { prefs:gallery.prefs; token:"elementMove"; base:160; curveName:"expressiveFastEffects" } }
                }
            }
        }
        Action {
            id: apply
            y:gallery.isSystem?parent.height-height-(gallery.mac?9:10):197
            anchors.right:parent.right;anchors.rightMargin:gallery.isSystem?gallery.gutter:23
            width:gallery.mac?112:gallery.isSystem?144:165
            symbol:gallery.mac || gallery.kde?"":"check";label:gallery.mac?I18n.t("Definir"):gallery.kde?I18n.t("Aplicar"):I18n.t("Usar fundo");emphasis:true
            enabled: gallery.valid
            onClicked: gallery.accept()
        }
    }
}
