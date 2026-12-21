pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Controls as Controls
import Qt.labs.folderlistmodel
import Quickshell

// Seletor local de pastas, perfis declarativos e imagens.
// Só lê o sistema de arquivos: devolve um caminho absoluto por `chosen` ou fecha por `cancelled`.
FocusScope {
    id: root

    required property var theme
    required property string mode
    property string startPath: ""

    signal chosen(string path)
    signal cancelled()

    readonly property string homePath: Quickshell.env("HOME") || "/home"
    readonly property bool searchFolder:/^searchFolder[1-6]$/.test(root.mode)
    readonly property bool dirsOnly: searchFolder || ["folder","calendarFolder","paletteFolder","templateFolder","captureFolder"].includes(root.mode)
    readonly property bool calendarMode: root.mode==="calendar"
    readonly property bool videoMode: ["widgetVideoPath","lockScreenVideoPath","videoWallpaperPath"].includes(root.mode)
    readonly property bool soundMode: root.mode==="notificationSoundFile"
    readonly property bool profileMode: root.mode === "profile" || calendarMode || soundMode || videoMode
    readonly property bool compact: root.width < 900
    readonly property var prefs: root.theme?.model?.profile || null
    readonly property bool wallpaperMode: root.mode==="image" || root.mode==="folder"
    readonly property string skin: (wallpaperMode ? prefs?.wallpaperSkin : prefs?.settingsSkin) || "material"
    readonly property bool mac: skin==="apple"
    readonly property bool win: skin==="fluent"
    readonly property bool kde: skin==="breeze"
    readonly property bool gnome: skin==="yaru"
    readonly property bool styled: mac || win || kde || gnome
    readonly property bool showDetails: mac || ((win || kde) && (profileMode || dirsOnly))
    readonly property bool showPreview: mac && width>=670
    readonly property bool footerActions: styled && !gnome
    readonly property int margin: mac?14:win?16:kde?12:gnome?20:18
    readonly property color ink: styled ? visual.ink : theme.ink
    readonly property color muted: styled ? visual.muted : theme.faint
    readonly property color accent: styled ? visual.link : theme.accent
    readonly property color onAccent: styled ? visual.accentText : theme.accentText
    readonly property color edge: styled ? visual.border : Qt.alpha(theme.accent,.4)
    readonly property real controlRadius: mac?6:win?5:kde?4:gnome?20:20
    readonly property real tileRadius: mac?7:win?6:kde?3:gnome?11:Math.min(16,theme.curve)
    readonly property var selection: entries[selected] || null
    SettingsStyle {
        id: visual
        name: root.skin
        theme: root.theme
        accentChoice: "auto"
    }
    readonly property var modeInfo: {
        const modes = {
            notificationSoundFile:{title:I18n.t("Escolher som de notificação"),glyph:"music_note",accept:I18n.t("Usar som")},
            calendar: {title:I18n.t("Escolher calendário"),glyph:"calendar_month",accept:I18n.t("Usar calendário")},
            calendarFolder:{title:I18n.t("Pasta de calendários"),glyph:"folder_open",accept:I18n.t("Usar esta pasta")},
            captureFolder:{title:I18n.t("Pasta das capturas"),glyph:"screenshot_monitor",accept:I18n.t("Usar esta pasta")},
            paletteFolder:{title:I18n.t("Pasta de exportação"),glyph:"folder_open",accept:I18n.t("Usar esta pasta")},
            templateFolder:{title:I18n.t("Pasta de modelos"),glyph:"folder_open",accept:I18n.t("Usar esta pasta")},
            profile: { title: I18n.t("Abrir perfil da shell"), glyph: "description", accept: I18n.t("Comparar perfil") },
            folder:  { title: I18n.t("Escolher pasta"),          glyph: "folder_open", accept: I18n.t("Usar esta pasta") },
            image:   { title: I18n.t("Escolher papel de parede"), glyph: "wallpaper",   accept: I18n.t("Usar imagem") },
            convert: { title: I18n.t("Converter imagem"),         glyph: "crop",        accept: I18n.t("Escolher imagem") },
            launcherIcon: { title: I18n.t("Ícone do lançador"), glyph: "apps", accept: I18n.t("Usar ícone") },
            avatar:  { title: I18n.t("Foto do perfil"),           glyph: "person",      accept: I18n.t("Usar foto") },
            portrait:{ title: I18n.t("Ilustração do widget"),     glyph: "person",      accept: I18n.t("Usar ilustração") }
        }
        if (/^button[1-6]File$/.test(root.mode)) return { title: I18n.t("Escolher imagem do botão"), glyph: "image", accept: I18n.t("Usar imagem") }
        if (videoMode) return {title:I18n.t("Escolha um vídeo local"),glyph:"play_arrow",accept:I18n.t("Usar vídeo")}
        if (searchFolder) return {title:I18n.t("Pasta de busca"),glyph:"folder_open",accept:I18n.t("Usar esta pasta")}
        return modes[root.mode] || modes.image
    }
    readonly property var places: {
        const home = root.homePath
        const list = [
            { name: I18n.t("Início"), glyph: "home", path: home },
            { name: I18n.t("Imagens"), glyph: "photo_library", path: home + "/Imagens" },
            { name: "Pictures", glyph: "photo_library", path: home + "/Pictures" },
            { name: "Downloads", glyph: "download", path: home + "/Downloads" },
            { name: I18n.t("Documentos"), glyph: "description", path: home + "/Documentos" }
        ]
        if (root.profileMode || (root.dirsOnly && !root.wallpaperMode)) {
            const profiles = root.theme?.model?.profiles?.profilesDir
            const common = list.filter(p=>p.path===home || [home + "/Downloads",home + "/Documentos"].includes(p.path))
            if (root.videoMode) common.push({name:I18n.t("Vídeos"),glyph:"play_arrow",path:home+"/Vídeos"},
                {name:"Videos",glyph:"play_arrow",path:home+"/Videos"})
            if (root.soundMode) common.push({name:I18n.t("Música"),glyph:"music_note",path:home+"/Música"},
                {name:"Music",glyph:"music_note",path:home+"/Music"})
            if (root.mode==="profile" && profiles && root.theme.model.profiles.items.length)
                common.push({name:I18n.t("Perfis da shell"),glyph:"tune",path:profiles})
            return common
        }
        const pictures = root.normalize(Quickshell.env("XDG_PICTURES_DIR") || "")
        if (pictures && !list.some(p => p.path === pictures))
            list.push({ name: I18n.t("Fotos"), glyph: "photo_library", path: pictures })
        const backgrounds = root.theme.model.distro.backgrounds
        if (backgrounds && !list.some(p => p.path === backgrounds))
            list.push({ name: I18n.t("Fundos do sistema"), glyph: "wallpaper", path: backgrounds })
        const folder = root.normalize(String(root.prefs?.folder || ""))
        if (folder && !list.some(p => p.path === folder))
            list.push({ name: I18n.t("Pasta atual"), glyph: "folder", path: folder })
        return list
    }
    readonly property var recentPaths: {
        if (root.dirsOnly || root.profileMode) return []
        const source = root.prefs?.recent
        if (!Array.isArray(source)) return []
        return Array.from(new Set(source.filter(p => typeof p === "string" && p.charAt(0) === "/"))).slice(0, 5)
    }
    readonly property var railRows: {
        const rows = [{ header: true, label: I18n.t("Lugares") }]
        for (const place of root.places)
            rows.push({ header: false, recent: false, label: place.name, glyph: place.glyph, path: place.path })
        if (root.recentPaths.length) {
            rows.push({ header: true, label: I18n.t("Recentes") })
            for (const file of root.recentPaths)
                rows.push({ header: false, recent: true, label: root.shortName(file), glyph: "history", path: file })
        }
        return rows
    }

    property string path: root.initialFolder()
    property var entries: []
    property int selected: -1
    property string pending: ""
    property bool hidden: false
    property real reveal: (prefs?.motion === false) ? 1 : 0
    Behavior on reveal {
        MotionNumber {
            prefs: root.prefs
            token: "elementMove"
            base: 185
            curveName: "emphasizedDecel"
        }
    }

    focus: true
    activeFocusOnTab: false
    Accessible.name: root.modeInfo.title
    Keys.enabled: root.visible
    Keys.priority: Keys.BeforeItem
    Keys.onPressed: event => {
        if (event.key === Qt.Key_Escape) {
            event.accepted = true
            root.requestCancel()
        } else if (event.key === Qt.Key_Backspace) {
            event.accepted = true
            root.goUp()
        } else if ((event.key === Qt.Key_Return || event.key === Qt.Key_Enter)
                   && (event.modifiers & Qt.ControlModifier)) {
            event.accepted = true
            if (!event.isAutoRepeat) root.confirmSelection()
        } else if (event.key === Qt.Key_Return || event.key === Qt.Key_Enter) {
            event.accepted = true
            if (!event.isAutoRepeat) root.activateSelection()
        } else if (event.key === Qt.Key_Left) {
            event.accepted = true
            root.step(-1)
        } else if (event.key === Qt.Key_Right) {
            event.accepted = true
            root.step(1)
        } else if (event.key === Qt.Key_Up) {
            event.accepted = true
            root.step(-grid.perRow)
        } else if (event.key === Qt.Key_Down) {
            event.accepted = true
            root.step(grid.perRow)
        } else if (event.key === Qt.Key_Home) {
            event.accepted = true
            root.selected = root.entries.length ? 0 : -1
        } else if (event.key === Qt.Key_End) {
            event.accepted = true
            root.selected = root.entries.length - 1
        } else if (event.key === Qt.Key_PageUp) {
            event.accepted = true
            root.step(-grid.perRow * 3)
        } else if (event.key === Qt.Key_PageDown) {
            event.accepted = true
            root.step(grid.perRow * 3)
        } else if (event.key === Qt.Key_Tab || event.key === Qt.Key_Backtab) {
            event.accepted = true
            root.step(event.key === Qt.Key_Backtab || (event.modifiers & Qt.ShiftModifier) ? -1 : 1)
        } else if (event.key === Qt.Key_H && (event.modifiers & Qt.ControlModifier)) {
            event.accepted = true
            root.hidden = !root.hidden
            root.takeFocus()
        }
    }

    function initialFolder(): string {
        if (root.startPath.charAt(0) === "/") return root.normalize(root.startPath)
        if (root.profileMode || (root.dirsOnly && !root.wallpaperMode)) return root.homePath
        const current = root.normalize(String(root.prefs?.folder || ""))
        if (!root.dirsOnly && current) return current
        const pictures = Quickshell.env("XDG_PICTURES_DIR")
        if (pictures && pictures.charAt(0) === "/") return root.normalize(pictures)
        return root.homePath
    }
    function fileUrl(value: string): string {
        if (value.charAt(0) !== "/") return ""
        return "file://" + value.split("/").map(part => encodeURIComponent(part)).join("/")
    }
    function toPath(value: var): string {
        const text = String(value)
        if (text.slice(0, 7) !== "file://") return text
        try { return decodeURIComponent(text.slice(7)) } catch (error) { return text }
    }
    function normalize(value: string): string {
        let next = root.toPath(value)
        while (next.length > 1 && next.endsWith("/")) next = next.slice(0, -1)
        return next.charAt(0) === "/" ? next : ""
    }
    function navigate(target: string): void {
        const next = root.normalize(target)
        if (!next) return
        if (next === root.path) { root.refresh(); return }
        root.entries = []
        root.selected = -1
        root.path = next
    }
    function openFolder(target: string): void {
        root.pending = ""
        root.navigate(target)
        root.takeFocus()
    }
    function goUp(): void {
        if (root.path === "/") return
        const cut = root.path.lastIndexOf("/")
        root.openFolder(cut <= 0 ? "/" : root.path.slice(0, cut))
    }
    function revealPath(target: string): void {
        const clean = root.normalize(target)
        const cut = clean.lastIndexOf("/")
        if (cut < 0) return
        const folder = cut === 0 ? "/" : clean.slice(0, cut)
        root.pending = clean
        if (root.path === folder) root.refresh()
        else root.navigate(folder)
        root.takeFocus()
    }
    function refresh(): void {
        const keep = root.pending || (root.entries[root.selected]?.path || "")
        const list = []
        for (let index = 0; index < fileModel.count; index++) {
            const dir = !!fileModel.get(index, "fileIsDir")
            if (root.dirsOnly && !dir) continue
            list.push({
                name: String(fileModel.get(index, "fileName")),
                path: root.normalize(String(fileModel.get(index, "filePath"))),
                dir: dir,
                size: Number(fileModel.get(index, "fileSize") || 0)
            })
        }
        list.sort((a, b) => a.dir === b.dir ? a.name.localeCompare(b.name) : a.dir ? -1 : 1)
        root.entries = list
        let next = keep ? list.findIndex(entry => entry.path === keep) : -1
        if (next < 0 && root.mode === "image") {
            const active = root.normalize(String(root.theme?.model?.activePath || ""))
            next = active ? list.findIndex(entry => entry.path === active) : -1
        }
        if (next < 0) {
            if (root.dirsOnly) next = list.length ? 0 : -1
            else {
                const image = list.findIndex(entry => !entry.dir)
                next = image >= 0 ? image : (list.length ? 0 : -1)
            }
        }
        root.selected = next
        if (root.pending && next >= 0 && list[next].path === root.pending) root.pending = ""
    }
    function scheduleRefresh(): void { reload.restart() }
    function step(delta: int): void {
        const count = root.entries.length
        if (!count) return
        if (root.selected < 0) {
            root.selected = 0
            return
        }
        root.selected = Math.max(0, Math.min(count - 1, root.selected + delta))
    }
    function activateSelection(): void {
        const entry = root.entries[root.selected]
        if (entry) {
            if (entry.dir) root.openFolder(entry.path)
            else root.confirmSelection()
        } else if (root.dirsOnly) {
            root.confirmSelection()
        }
    }
    function confirmSelection(): void {
        if (!root.canAccept) return
        if (root.dirsOnly) {
            if (root.path.charAt(0) === "/") root.chosen(root.path)
            return
        }
        const entry = root.entries[root.selected]
        if (entry && !entry.dir) root.chosen(entry.path)
    }
    function requestCancel(): void { root.cancelled() }
    function takeFocus(): void { if (root.visible) root.forceActiveFocus() }
    function ensureVisible(): void {
        if (root.selected >= 0 && root.selected < grid.count)
            grid.positionViewAtIndex(root.selected, GridView.Contain)
    }
    function emptyText(): string {
        if (fileModel.status === FolderListModel.Loading) return I18n.t("Lendo pasta…")
        if (fileModel.status === FolderListModel.Error) return I18n.t("Não consegui abrir esta pasta.")
        if (root.videoMode) return I18n.t("Nenhum vídeo MP4, M4V, MOV, MKV, WebM ou OGV nesta pasta.")
        if (root.soundMode) return I18n.t("Nenhum arquivo WAV, Ogg ou FLAC nesta pasta.")
        if (root.calendarMode) return I18n.t("Nenhum calendário ICS nesta pasta.")
        if (root.profileMode) return I18n.t("Nenhum perfil TOML ou JSON nesta pasta.")
        return root.dirsOnly ? I18n.t("Nenhuma subpasta aqui.") : I18n.t("Nenhuma imagem compatível aqui.")
    }
    function countText(): string {
        const count = root.entries.length
        if (root.dirsOnly) return I18n.n(count, "%1 pasta", "%1 pastas")
        return I18n.n(count, "%1 item", "%1 itens")
    }
    function metaText(entry: var): string {
        if (entry.dir) return I18n.t("Pasta")
        const dot = entry.name.lastIndexOf(".")
        const ext = dot > 0 ? entry.name.slice(dot + 1).toUpperCase() : I18n.t("IMAGEM")
        if (!entry.size) return ext
        if (entry.size >= 1048576)
            return ext + " · " + I18n.number(entry.size / 1048576, entry.size >= 10485760 ? 0 : 1) + " MB"
        return ext + " · " + Math.max(1, Math.round(entry.size / 1024)) + " KB"
    }
    function shortName(value: string): string {
        const parts = value.split("/")
        return parts[parts.length - 1] || value
    }

    onVisibleChanged: {
        if (!root.visible) return
        root.scheduleRefresh()
        Qt.callLater(root.takeFocus)
        Qt.callLater(root.ensureVisible)
    }
    onSelectedChanged: if (root.selected >= 0) Qt.callLater(root.ensureVisible)
    Component.onCompleted: {
        root.scheduleRefresh()
        root.reveal = 1
        if (root.visible) Qt.callLater(root.takeFocus)
    }

    Timer {
        id: reload
        interval: 24
        onTriggered: root.refresh()
    }

    FolderListModel {
        id: fileModel
        folder: root.path ? root.fileUrl(root.path) : ""
        showDirs: true
        showFiles: !root.dirsOnly
        showHidden: root.hidden
        showDotAndDotDot: false
        sortField: FolderListModel.Name
        nameFilters: root.dirsOnly ? [] : root.videoMode ?
            ["*.mp4","*.MP4","*.m4v","*.M4V","*.mov","*.MOV","*.mkv","*.MKV","*.webm","*.WEBM","*.ogv","*.OGV"] : root.soundMode ?
            ["*.wav","*.WAV","*.ogg","*.OGG","*.oga","*.OGA","*.flac","*.FLAC"] : root.calendarMode ? ["*.ics","*.ICS","*.ical","*.ICAL"] : root.profileMode ? ["*.toml", "*.TOML", "*.json", "*.JSON"] :
            root.mode==="launcherIcon" ? ["*.svg","*.SVG","*.png","*.PNG","*.jpg","*.JPG","*.jpeg","*.JPEG","*.webp","*.WEBP"] : [
            "*.png", "*.PNG", "*.jpg", "*.JPG", "*.jpeg", "*.JPEG",
            "*.webp", "*.WEBP", "*.avif", "*.AVIF", "*.bmp", "*.BMP"
        ]
        onStatusChanged: {
            if (fileModel.status === FolderListModel.Ready) root.scheduleRefresh()
            else if (fileModel.status === FolderListModel.Error) {
                root.entries = []
                root.selected = -1
            }
        }
        onCountChanged: root.scheduleRefresh()
        onShowHiddenChanged: root.scheduleRefresh()
    }

    // Validate the same local URL that will be displayed on the button.
    Image {
        id:iconCheck
        visible:false
        source:root.mode==="launcherIcon" && root.selection && !root.selection.dir ? root.fileUrl(root.selection.path) : ""
        sourceSize:Qt.size(128,128);cache:false
    }
    readonly property bool canAccept: root.mode==="launcherIcon" && iconCheck.status!==Image.Ready ? false
        : fileModel.status === FolderListModel.Error ? false
        : root.dirsOnly ? root.path.charAt(0) === "/"
        : !!(root.entries[root.selected] && !root.entries[root.selected].dir)

    component Label: Text {
        property int size: 14
        property int weight: 540
        font.family: root.styled ? visual.family : root.theme.family
        font.pixelSize: size
        font.weight: weight
        font.variableAxes: ({ "wght": weight })
        font.preferShaping: true
        color: root.ink
        renderType: Text.QtRendering
        verticalAlignment: Text.AlignVCenter
        elide: Text.ElideRight
        maximumLineCount: 1
        textFormat: Text.PlainText
    }

    component Glyph: Text {
        property int size: 20
        font.family: root.theme.symbolFamily
        font.pixelSize: size
        font.weight: 450
        font.preferShaping: true
        font.features: ({ "liga": 1 })
        color: root.accent
        verticalAlignment: Text.AlignVCenter
        horizontalAlignment: Text.AlignHCenter
        textFormat: Text.PlainText
        Accessible.ignored: true
    }

    component Action: Controls.AbstractButton {
        id: act
        property string glyph: ""
        property string hint: text
        property bool emphasis: false
        readonly property color foreground: act.emphasis ? root.onAccent : root.ink
        implicitWidth: Math.max(40, actionRow.implicitWidth + 26)
        implicitHeight: root.mac?32:root.styled?36:40
        hoverEnabled: true
        activeFocusOnTab: false
        padding: 0
        opacity: enabled ? 1 : .42
        Accessible.name: act.hint
        scale: act.down && root.theme.animate ? .965 : 1
        Behavior on scale { MotionNumber { prefs: root.prefs; token: "elementMove"; base: 105; curveName: "expressiveFastEffects" } }
        HoverHandler { cursorShape: Qt.PointingHandCursor }
        background: Rectangle {
            radius: root.controlRadius
            color: act.emphasis ? (root.styled?visual.accent:root.theme.accent)
                : act.hovered ? Qt.alpha(root.ink,.14) : root.styled?visual.button:Qt.alpha(root.ink,.06)
            border.width: act.visualFocus ? 2 : root.styled && !act.emphasis?1:0
            border.color: act.visualFocus ? root.ink : root.edge
        }
        contentItem: Item {
            Row {
                id: actionRow
                anchors.centerIn: parent
                spacing: 7
                Glyph {
                    visible: !!act.glyph
                    anchors.verticalCenter: parent.verticalCenter
                    text: act.glyph
                    size: 18
                    color: act.foreground
                }
                Label {
                    visible: !!act.text
                    anchors.verticalCenter: parent.verticalCenter
                    text: act.text
                    size: root.mac?13:14
                    weight: 600
                    color: act.foreground
                }
            }
        }
        Controls.ToolTip.visible: act.hovered && !act.text
        Controls.ToolTip.text: act.hint
        Controls.ToolTip.delay: 600
    }

    Rectangle {
        anchors.fill: parent
        color: Qt.rgba(.015,.015,.024,root.styled?.59:.78)
    }
    // O fundo fecha o seletor; o painel consome os cliques internos.
    MouseArea {
        anchors.fill: parent
        onClicked: root.requestCancel()
    }

    Rectangle {
        id: panel
        anchors.centerIn: parent
        width: Math.min(Math.max(1,root.width-24),root.styled?(root.mac?950:root.gnome?1040:1120):Math.max(360,Math.min(1480,root.width-48)))
        height: Math.min(Math.max(1,root.height-24),root.styled?(root.mac?666:root.gnome?740:720):Math.max(360,Math.min(900,root.height-48)))
        radius: root.styled?visual.radius:Math.min(26,root.theme.curve)
        color: root.styled?visual.bg:root.theme.panelColor
        border.width: 1
        border.color: root.edge
        opacity: root.reveal
        scale: 0.97 + 0.03 * root.reveal
        transform: Translate { y: 10 * (1 - root.reveal) }
        clip: true
        MouseArea {
            anchors.fill: parent
            onPressed: root.takeFocus()
        }
        Rectangle {
            visible:root.styled; width:parent.width;height:root.gnome?60:root.mac?52:49
            color:root.win?visual.bg:visual.surface
            Rectangle {anchors.bottom:parent.bottom;width:parent.width;height:1;color:root.edge}
        }

        Item {
            id: header
            x:root.margin
            y:root.styled?6:16
            width:panel.width-2*x
            height:root.gnome?48:root.styled?39:48

            Rectangle {
                id: badge
                visible:!root.styled || root.win || root.kde
                anchors.verticalCenter: parent.verticalCenter
                width:root.styled?30:44
                height:width
                radius:root.styled?root.tileRadius:15
                color:root.styled?Qt.alpha(root.accent,.13):root.theme.accent
                Glyph {
                    anchors.centerIn: parent
                    text: root.modeInfo.glyph
                    size: root.styled?18:24
                    color: root.styled?root.accent:root.theme.accentText
                }
            }
            Label {
                x:root.gnome?Math.min(184,Math.floor(parent.width*.26)):root.mac?70:badge.width+13
                anchors.verticalCenter: parent.verticalCenter
                width: Math.max(1,parent.width-x-(root.gnome?x:root.mac?70:headerActions.width+12))
                horizontalAlignment:root.gnome || root.mac?Text.AlignHCenter:Text.AlignLeft
                text: root.modeInfo.title
                size:root.mac?14:root.styled?15:root.compact?17:20
                weight: 650
            }
            Action {
                visible:root.gnome
                anchors.verticalCenter:parent.verticalCenter
                text:I18n.t("Cancelar");hint:I18n.t("Cancelar (Esc)");onClicked:root.requestCancel()
            }
            Controls.AbstractButton {
                id:macClose
                visible:root.mac;width:28;height:28;anchors.verticalCenter:parent.verticalCenter
                hoverEnabled:true;activeFocusOnTab:false
                Accessible.name:I18n.t("Fechar (Esc)")
                Controls.ToolTip.text:Accessible.name
                Controls.ToolTip.visible:hovered
                onClicked:root.requestCancel()
                background:Rectangle {
                    anchors.centerIn:parent;width:13;height:13;radius:7
                    color:macClose.hovered?"#f0443e":"#ff6159"
                }
            }
            Row {
                id: headerActions
                anchors.right: parent.right
                anchors.verticalCenter: parent.verticalCenter
                spacing: 8
                Action {
                    glyph: root.hidden ? "visibility_off" : "visibility"
                    hint: root.hidden ? I18n.t("Ocultar arquivos ocultos") : I18n.t("Mostrar arquivos ocultos")
                    onClicked: {
                        root.hidden = !root.hidden
                        root.takeFocus()
                    }
                }
                Action {
                    visible:!root.styled
                    text: I18n.t("Cancelar")
                    glyph: "close"
                    hint: I18n.t("Cancelar (Esc)")
                    onClicked: root.requestCancel()
                }
                Action {
                    visible:!root.footerActions
                    text: root.modeInfo.accept
                    glyph:root.styled?"":"check"
                    hint: root.modeInfo.accept + (root.dirsOnly ? " (Ctrl+Enter)" : " (Enter)")
                    emphasis: true
                    enabled: root.canAccept
                    onClicked: root.confirmSelection()
                }
            }
        }

        Row {
            id: pathRow
            x:root.margin
            y:root.gnome?72:root.mac?59:root.styled?58:74
            width:panel.width-2*x
            height:root.mac?32:root.styled?36:40
            spacing: 8
            Action {
                id:upButton
                glyph:root.styled?"arrow_upward":"arrow_back"
                hint: I18n.t("Pasta acima (Backspace)")
                enabled: root.path !== "/"
                onClicked: root.goUp()
            }
            Rectangle {
                id: pathPlate
                width: Math.max(1,pathRow.width-(root.styled?upButton.width:44)-8-(countLabel.visible?countLabel.implicitWidth+8:0))
                height: pathRow.height
                radius:root.styled?root.controlRadius:height/2
                color:root.styled?visual.surface:Qt.alpha(root.theme.ink,.06)
                border.width:root.styled?1:0;border.color:root.edge
                Label {
                    anchors.fill: parent
                    anchors.leftMargin: 15
                    anchors.rightMargin: 15
                    text: root.path
                    size: 13
                    color: root.styled?root.ink:Qt.alpha(root.theme.ink,.8)
                    elide: Text.ElideMiddle
                }
            }
            Label {
                id: countLabel
                anchors.verticalCenter: parent.verticalCenter
                visible: root.entries.length > 0
                text: root.countText()
                size: 12
                color: root.muted
            }
        }

        Item {
            id: body
            x:root.margin
            y:root.styled?pathRow.y+pathRow.height+(root.gnome?14:11):128
            width:panel.width-2*x
            height:Math.max(1,panel.height-y-(root.footerActions?65:root.margin))

            Rectangle {
                id: rail
                width:root.mac?Math.min(166,Math.round(body.width*.24)):
                    root.styled?Math.max(106,Math.min(190,Math.round(body.width*(root.win?.23:.22)))):
                    Math.max(156,Math.min(196,Math.round(body.width*.165)))
                height: body.height
                radius:root.styled?root.tileRadius:Math.min(18,root.theme.curve)
                color: root.styled?(root.win?Qt.tint(visual.bg,Qt.alpha(root.ink,.045)):visual.side):Qt.alpha(root.ink,.045)
                border.width: 1
                border.color:root.styled?root.edge:Qt.alpha(root.ink,.07)

                ListView {
                    id: railList
                    x: 6
                    y: 8
                    width: rail.width - 12
                    height: rail.height - 16
                    model: root.railRows
                    spacing: 1
                    clip: true
                    boundsBehavior: Flickable.StopAtBounds
                    delegate: Item {
                        id: railRow
                        required property var modelData
                        width: railList.width
                        height:railRow.modelData.header?25:root.mac?29:root.kde?32:36

                        Label {
                            visible: railRow.modelData.header
                            x: 10
                            width: parent.width - 12
                            anchors.verticalCenter: parent.verticalCenter
                            text: railRow.modelData.label
                            size: 11
                            weight: 620
                            color: root.styled?root.muted:Qt.alpha(root.ink,.46)
                        }
                        Controls.AbstractButton {
                            id: railButton
                            readonly property bool current: railRow.modelData.recent
                                ? root.entries[root.selected]?.path === railRow.modelData.path
                                : root.path === railRow.modelData.path
                            visible: !railRow.modelData.header
                            anchors.fill: parent
                            anchors.leftMargin: 2
                            anchors.rightMargin: 2
                            hoverEnabled: true
                            activeFocusOnTab: false
                            padding: 0
                            Accessible.name: railRow.modelData.label
                            Accessible.selected: railButton.current
                            HoverHandler { cursorShape: Qt.PointingHandCursor }
                            background: Rectangle {
                                radius:root.styled?root.tileRadius:12
                                color: railButton.current ? Qt.alpha(root.accent,.18)
                                    : railButton.hovered ? Qt.alpha(root.ink,.09) : "transparent"
                            }
                            contentItem: Item {
                                Row {
                                    anchors.fill: parent
                                    anchors.leftMargin: 11
                                    anchors.rightMargin: 9
                                    spacing: 9
                                    Glyph {
                                        anchors.verticalCenter: parent.verticalCenter
                                        text: railRow.modelData.glyph || ""
                                        size: 17
                                        color: railButton.current ? root.accent : Qt.alpha(root.ink,.66)
                                    }
                                    Label {
                                        width: railButton.width - 46
                                        anchors.verticalCenter: parent.verticalCenter
                                        text: railRow.modelData.label
                                        size: 13
                                        weight: 540
                                        color: railButton.current ? root.ink : Qt.alpha(root.ink,.86)
                                    }
                                }
                            }
                            onClicked: {
                                if (railRow.modelData.recent) root.revealPath(railRow.modelData.path)
                                else root.openFolder(railRow.modelData.path)
                            }
                        }
                    }
                }
            }

            Item {
                id: browser
                x: rail.width + 12
                width:Math.max(1,body.width-x-(root.showPreview?preview.width+9:0))
                height: body.height

                Rectangle {
                    visible:root.styled;anchors.fill:parent;radius:root.tileRadius
                    color:visual.surface;border.width:root.kde || root.mac?1:0;border.color:root.edge
                }
                Rectangle {
                    id:detailsHeader
                    visible:root.showDetails
                    x:1;y:1;width:parent.width-2;height:root.showDetails?29:0
                    color:root.mac?visual.bg:visual.surface
                    Rectangle {anchors.bottom:parent.bottom;width:parent.width;height:1;color:root.edge}
                    Label {x:12;width:parent.width*.64-12;height:parent.height;text:I18n.t("Nome");size:12;weight:650}
                    Label {x:Math.round(parent.width*.67);width:parent.width-x-8;height:parent.height;text:I18n.t("Tipo / tamanho");size:12;weight:650}
                }
                GridView {
                    id: grid
                    readonly property int perRow: root.showDetails?1:Math.max(1,Math.floor(width/(root.gnome?172:root.win?144:158)))
                    anchors.fill: parent
                    anchors.topMargin:detailsHeader.height+(root.styled?3:0)
                    anchors.leftMargin:root.styled?3:0
                    anchors.rightMargin:root.styled?3:0
                    anchors.bottomMargin:root.styled?3:0
                    model: root.entries
                    cellWidth: width / perRow
                    cellHeight:root.showDetails?(root.mac?31:37):root.gnome?158:root.win?144:154
                    cacheBuffer: 280
                    clip: true
                    boundsBehavior: Flickable.StopAtBounds
                    keyNavigationEnabled: false
                    activeFocusOnTab: false
                    onCountChanged: Qt.callLater(root.ensureVisible)
                    delegate: Controls.AbstractButton {
                        id: tile
                        required property int index
                        required property var modelData
                        readonly property bool current: root.selected === tile.index
                        width:Math.max(1,grid.cellWidth-(root.showDetails?0:10))
                        height:Math.max(1,grid.cellHeight-(root.showDetails?1:10))
                        padding: 5
                        hoverEnabled: true
                        activeFocusOnTab: false
                        Accessible.name: tile.modelData.name + (tile.modelData.dir ? I18n.t(", pasta") : root.videoMode ? I18n.t(", vídeo") : root.soundMode ? I18n.t(", áudio") : root.calendarMode ? I18n.t(", calendário") : root.profileMode ? I18n.t(", perfil") : I18n.t(", imagem"))
                        Accessible.selected: tile.current
                        Accessible.description: tile.modelData.dir ? I18n.t("Abrir pasta") : root.modeInfo.accept
                        HoverHandler { cursorShape: Qt.PointingHandCursor }
                        onClicked: {
                            root.selected = tile.index
                            root.takeFocus()
                        }
                        onDoubleClicked: {
                            root.selected = tile.index
                            root.activateSelection()
                        }
                        background: Rectangle {
                            radius:root.showDetails?root.mac?5:2:root.tileRadius
                            color: tile.current ? Qt.alpha(root.accent,.2)
                                : tile.hovered ? Qt.alpha(root.ink,.09)
                                : root.showDetails?(tile.index%2===1?Qt.alpha(root.ink,.04):"transparent"):Qt.alpha(root.ink,.045)
                            border.width: tile.current?(root.showDetails?1:2):0
                            border.color: root.accent
                        }
                        contentItem: Item {
                            Item {
                                anchors.fill:parent;visible:root.showDetails
                                Glyph {
                                    x:6;width:18;anchors.verticalCenter:parent.verticalCenter;size:16;color:root.accent
                                    text:tile.modelData.dir?"folder":root.videoMode?"play_arrow":root.soundMode?"music_note":root.profileMode?"description":"image"
                                }
                                Label {
                                    id:detailsName
                                    x:29;width:Math.max(1,parent.width*.67-31);anchors.verticalCenter:parent.verticalCenter
                                    text:tile.modelData.name;size:13;weight:tile.current?650:500
                                }
                                Label {
                                    x:Math.round(parent.width*.67);width:parent.width-x-6;anchors.verticalCenter:parent.verticalCenter
                                    text:root.metaText(tile.modelData);size:12;color:root.muted
                                }
                            }
                            Item {
                                id: art
                                visible:!root.showDetails
                                anchors.left: parent.left
                                anchors.right: parent.right
                                anchors.top: parent.top
                                height: Math.max(54, parent.height - 38)
                                Rectangle {
                                    anchors.fill: parent
                                    radius:root.styled?root.tileRadius:Math.min(12,root.theme.curve)
                                    color: Qt.alpha(root.ink,.06)
                                }
                                RoundedArt {
                                    id: thumb
                                    anchors.fill: parent
                                    source:root.showDetails || tile.modelData.dir || root.profileMode?"":root.fileUrl(tile.modelData.path)
                                    sampleWidth: 360
                                    sampleHeight: 240
                                    retainWhileLoading: false
                                    radius:root.styled?root.tileRadius:Math.min(12,root.theme.curve)
                                }
                                Glyph {
                                    anchors.centerIn: parent
                                    visible: tile.modelData.dir || !thumb.ready
                                    text: tile.modelData.dir ? "folder" : root.videoMode?"play_arrow":root.soundMode?"music_note" : root.profileMode ? "description" : "image"
                                    size: tile.modelData.dir ? 28 : 24
                                    color: tile.modelData.dir ? Qt.alpha(root.accent,.9) : Qt.alpha(root.ink,.43)
                                }
                                Rectangle {
                                    visible: tile.current
                                    anchors.top: parent.top
                                    anchors.right: parent.right
                                    anchors.margins: 6
                                    width: 22
                                    height: 22
                                    radius: 11
                                    color:root.styled?visual.accent:root.theme.accent
                                    Glyph {
                                        anchors.centerIn: parent
                                        text: tile.modelData.dir ? "chevron_right" : "check"
                                        size: 15
                                        color: root.onAccent
                                    }
                                }
                            }
                            Column {
                                visible:!root.showDetails
                                anchors.left: parent.left
                                anchors.right: parent.right
                                anchors.bottom: parent.bottom
                                Label {
                                    id: tileName
                                    width: parent.width
                                    text: tile.modelData.name
                                    size: 13
                                    weight: 570
                                }
                                Label {
                                    width: parent.width
                                    text: root.metaText(tile.modelData)
                                    size: 11
                                    color: root.muted
                                }
                            }
                        }
                        Controls.ToolTip.visible: tile.hovered && (root.showDetails ? detailsName.truncated : tileName.truncated)
                        Controls.ToolTip.text: tile.modelData.name
                        Controls.ToolTip.delay: 700
                    }
                }

                Column {
                    anchors.centerIn: parent
                    visible: root.entries.length === 0
                    spacing: 8
                    Glyph {
                        anchors.horizontalCenter: parent.horizontalCenter
                        text: root.modeInfo.glyph
                        size: 34
                        color: Qt.alpha(root.ink,.38)
                    }
                    Label {
                        anchors.horizontalCenter: parent.horizontalCenter
                        text: root.emptyText()
                        size: 14
                        color: root.muted
                    }
                }
            }
            Rectangle {
                id:preview
                visible:root.showPreview
                anchors.right:parent.right
                width:Math.min(206,Math.round(body.width*.26));height:parent.height
                radius:root.tileRadius;color:visual.surface;border.width:1;border.color:root.edge
                Label {
                    x:12;y:10;width:parent.width-24;text:I18n.t("Prévia");size:13;weight:650
                }
                Item {
                    x:12;y:40;width:parent.width-24;height:Math.max(44,Math.min(170,parent.height-101))
                    Glyph {
                        visible:!artwork.visible || !artwork.ready
                        anchors.centerIn:parent
                        text:root.selection?.dir?"folder":root.modeInfo.glyph
                        size:34;color:root.accent
                    }
                    RoundedArt {
                        id:artwork
                        anchors.fill:parent;radius:root.tileRadius
                        visible:!!root.selection && !root.selection.dir && !root.profileMode
                        sampleWidth:340
                        source:preview.visible && visible?root.fileUrl(root.selection?.path || ""):""
                    }
                }
                Label {
                    x:12;y:Math.min(221,parent.height-52);width:parent.width-24;height:24
                    text:root.selection?.name || I18n.t("Nenhum item selecionado");size:13;weight:650
                }
                Label {
                    x:12;y:Math.min(246,parent.height-29);width:parent.width-24;height:17
                    text:root.selection?root.metaText(root.selection):"";size:12;color:root.muted
                }
            }
        }
        Rectangle {
            visible:root.footerActions
            anchors.left:parent.left;anchors.right:parent.right;anchors.bottom:parent.bottom
            height:54;color:root.win?visual.bg:visual.surface
            Rectangle {width:parent.width;height:1;color:root.edge}
            Label {
                anchors.left:parent.left;anchors.leftMargin:root.margin
                anchors.verticalCenter:parent.verticalCenter;width:Math.max(1,confirmActions.x-2*root.margin)
                text:root.dirsOnly?root.path:root.selection?.name || I18n.t("Nenhum item selecionado")
                size:root.mac?12:13;color:root.muted
                elide:root.dirsOnly?Text.ElideMiddle:Text.ElideRight
            }
            Row {
                id:confirmActions
                anchors.right:parent.right;anchors.rightMargin:root.margin
                anchors.verticalCenter:parent.verticalCenter;spacing:8
                Action {text:I18n.t("Cancelar");hint:I18n.t("Cancelar (Esc)");onClicked:root.requestCancel()}
                Action {
                    text:root.modeInfo.accept;emphasis:true;enabled:root.canAccept
                    hint:root.modeInfo.accept+(root.dirsOnly?" (Ctrl+Enter)":" (Enter)")
                    onClicked:root.confirmSelection()
                }
            }
        }
    }
}
