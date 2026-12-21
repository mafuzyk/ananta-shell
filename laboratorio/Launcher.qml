pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Controls as Controls
import Quickshell
import "Looks.js" as Looks

Item {
    id: launcher
    required property var tools
    readonly property var prefs: tools.prefs
    readonly property var theme: tools.theme
    // Material radial surfaces follow the resolved palette and fit text
    // against the opaque paper, including the dark custom panel on light tone.
    readonly property color surface: Qt.alpha(Looks.popupSurface(theme), 1)
    readonly property bool lightSurface: Looks.luminance(surface) >= .5
    readonly property color paper: Qt.tint(surface, Qt.alpha(lightSurface ? theme.ink : theme.accent, lightSurface ? .045 : .066))
    readonly property color ink: Looks.fitAccent(theme.ink, paper, 7)
    readonly property color faintInk: Looks.fitAccent(Qt.tint(paper, theme.faint), paper, 5.5)
    readonly property color accentOnPaper: Looks.fitAccent(theme.accent, paper, 5)
    readonly property color accentFill: theme.accent
    readonly property color accentInk: Looks.fitAccent(theme.accentText, accentFill, 5.5)
    readonly property color chip: Qt.tint(paper, Qt.alpha(ink, lightSurface ? .065 : .11))
    readonly property color rowHover: Qt.tint(paper, Qt.alpha(ink, lightSurface ? .07 : .11))
    property int selected: -1
    property bool browsing: false
    property string query: ""
    readonly property bool searchMode: browsing && query.length > 0
    property int offset: 0
    property bool pointer: false
    property real pressX: 0
    property real pressY: 0
    property real wheelAccum: 0
    readonly property real diameter: Math.min(width-24,height-137,515*prefs.size/100)
    readonly property bool pointerAnchored: tools.pointerOpen && tools.triggerAnchor.valid
    readonly property real edgeX: prefs.vertical ? (prefs.barEdge === "left" ? -12 : 12) : 0
    readonly property real edgeY: prefs.vertical ? 0 : (prefs.barEdge === "bottom" ? 12 : -12)
    readonly property var matches:!visible?[]:query.trim()?tools.finder.search(query):prefs.apps
    readonly property var choices: {
        if (!browsing) return prefs.menu
        return matches.slice(offset,offset+8)
    }
    onMatchesChanged: {
        if (!browsing) return
        if (offset+Math.max(0,selected) >= matches.length) {
            offset = 0
            selected = searchMode && matches.length ? 0 : -1
        } else if (searchMode && selected < 0) selected = 0
    }
    function openApps(): void { browsing = true; offset = 0; query = ""; selected = -1 }
    function back(): void {
        if (browsing) {
            if (query) query = ""
            else browsing = false
            offset = 0; selected = -1; tools.error = ""
        } else tools.dismiss()
    }
    function choose(n: int): void {
        if (n < 0) { if (browsing) launcher.back(); else openApps(); return }
        const key = choices[n]?.id
        if (!key) return
        tools.finder.activate(choices[n],pointer)
    }
    function turn(delta: int): void {
        const length = browsing ? matches.length : choices.length
        if (length === 0) return
        const actual = (selected < 0 ? (delta < 0 ? 0 : -1) : offset+selected)
        const cursor = (actual+delta+length) % length
        offset = Math.floor(cursor/8)*8
        selected = cursor-offset
    }
    function movePage(delta: int): void {
        if (!browsing || matches.length <= 8) { turn(delta); return }
        const n = Math.ceil(matches.length/8)
        const page = ((Math.floor(offset/8)+delta)%n+n)%n
        offset = 8*page
        selected = 0
    }
    function press(e: var): void {
        pointer = false
        if (e.key === Qt.Key_Comma && (e.modifiers & Qt.ControlModifier)) {
            if (!e.isAutoRepeat) tools.action("customize", false)
            return
        }
        if (e.key === Qt.Key_Escape) { launcher.back(); return }
        if (e.key === Qt.Key_PageUp || e.key === Qt.Key_PageDown) { movePage(e.key === Qt.Key_PageDown ? 1:-1); return }
        if (e.key === Qt.Key_Tab || e.key === Qt.Key_Backtab) { turn(e.key === Qt.Key_Backtab || (e.modifiers & Qt.ShiftModifier) ? -1:1); return }
        if ([Qt.Key_Up,Qt.Key_Down,Qt.Key_Right,Qt.Key_Left].includes(e.key)) {
            if (searchMode) { turn(e.key === Qt.Key_Left || e.key === Qt.Key_Up ? -1 : 1); return }
            const d = e.key === Qt.Key_Up ? [0,-1] : e.key === Qt.Key_Down ? [0,1] : e.key === Qt.Key_Left ? [-1,0] : [1,0]
            const n = petals.hit(d[0]*250,d[1]*250)
            if (choices[n]?.id && n !== selected) selected = n
            else turn(d[0]+d[1])
            return
        }
        if ([Qt.Key_Return, Qt.Key_Enter].includes(e.key) || (e.key === Qt.Key_Space && !query)) {
            if (!e.isAutoRepeat && (!searchMode || selected >= 0)) choose(selected)
            return
        }
        if (e.key === Qt.Key_Backspace) {
            if (!query) launcher.back()
            else { query = query.slice(0,-1); offset = 0; selected = matches.length && query ? 0 : -1 }
            return
        }
        if (e.key >= Qt.Key_1 && e.key <= Qt.Key_8 && !query) {
            if (!e.isAutoRepeat) choose(e.key-Qt.Key_1)
        } else if (e.text && !/[\x00-\x1f]/.test(e.text) && !(e.modifiers & (Qt.ControlModifier|Qt.AltModifier|Qt.MetaModifier))) {
            browsing = true
            offset = 0
            query = (query+e.text).slice(0,45)
            selected = matches.length ? 0:-1
            tools.error = ""
        }
    }
    function handleWheel(delta: real): void {
        if (!delta) return
        if ((delta > 0 && wheelAccum < 0) || (delta < 0 && wheelAccum > 0)) wheelAccum = 0
        wheelAccum += delta
        if (Math.abs(wheelAccum) >= 60) {
            const direction = wheelAccum < 0 ? 1 : -1
            wheelAccum = 0
            movePage(direction)
        }
    }
    function reset(): void {
        browsing = false; offset = 0; selected = -1; query = ""; pointer = false; wheelAccum = 0
    }
    onVisibleChanged: {
        if (visible) reset()
        else wheelAccum = 0
    }
    component Label: Text {
        font.family: launcher.theme.family
        font.variableAxes: ({"wght":550})
        font.pixelSize: 15
        color: launcher.ink
        verticalAlignment: Text.AlignVCenter
        textFormat: Text.PlainText
        elide: Text.ElideRight
        maximumLineCount: 1
    }
    Rectangle {
        anchors.fill: parent
        color: "#80090618"
    }
    RadialMenu {
        id: petals
        visible: !launcher.searchMode
        width: launcher.diameter; height: width
        anchors.centerIn: parent
        theme: launcher.theme; prefs: launcher.prefs
        selected: launcher.selected
        choices: launcher.choices
        child: launcher.browsing
        centerTitle: !child ? I18n.t("Favoritos") : !launcher.matches.length ? I18n.t("Sem resultados") : I18n.t("Aplicativos")
        centerNote: child ? I18n.t("Voltar")
            : (selected < 0 ? I18n.t("Todos os apps") : (current?.id === "apps" ? I18n.t("Ver todos") : I18n.t("Selecionar")))
        retreat: launcher.tools.retreat
        pointerMotion: launcher.pointer
        readonly property var triggerShift: launcher.tools.triggerOffsetFor(x, y, width, height, 14)
        transformOrigin: launcher.pointerAnchored ? launcher.tools.originFor(x, y, width, height, Item.Center) : Item.Center
        scale: 1 - .022 * launcher.tools.retreat
        transform: Translate {
            x: launcher.pointerAnchored ? petals.triggerShift.x * launcher.tools.retreat : launcher.edgeX * launcher.tools.retreat
            y: launcher.pointerAnchored ? petals.triggerShift.y * launcher.tools.retreat : launcher.edgeY * launcher.tools.retreat
        }
    }
    MouseArea {
        id: track
        enabled: !launcher.searchMode
        anchors.fill: parent
        hoverEnabled: true
        acceptedButtons: Qt.RightButton | Qt.LeftButton
        function trackAt(mx: real, my: real): void {
            launcher.pointer = true
            const dx = mx-width/2, dy = my-height/2
            if (Math.hypot(dx,dy) > launcher.diameter*.52 && !pressed) {
                launcher.selected = -1
                return
            }
            const i = petals.hit(dx,dy)
            launcher.selected = launcher.choices[i]?.id ? i : -1
        }
        onPositionChanged: e => trackAt(e.x,e.y)
        onPressed: e => {
            launcher.pressX = e.x
            launcher.pressY = e.y
            trackAt(e.x,e.y)
        }
        onReleased: e => {
            const dx = e.x-width/2, dy = e.y-height/2
            const startedInside = Math.hypot(launcher.pressX-width/2,launcher.pressY-height/2) < launcher.diameter*.52
            if (e.button === Qt.RightButton) { launcher.back(); return }
            if (!startedInside) { launcher.tools.dismiss(); return }
            launcher.choose(petals.hit(dx,dy))
        }
        onWheel: e => launcher.handleWheel(e.angleDelta.y || e.pixelDelta.y)
    }
    MouseArea {
        visible: launcher.searchMode
        anchors.fill: parent
        acceptedButtons: Qt.LeftButton | Qt.RightButton
        onClicked: e => { if (e.button === Qt.RightButton) launcher.back(); else launcher.tools.dismiss() }
    }
    Rectangle {
        id: results
        visible: launcher.searchMode
        anchors.centerIn: parent
        width: Math.min(522,parent.width-24)
        height: Math.min(launcher.height-28,118+Math.max(1,launcher.choices.length)*67)
        radius: launcher.theme.curve
        border.width: 1; border.color: Qt.alpha(launcher.accentOnPaper,.4)
        color: launcher.paper
        readonly property var triggerShift: launcher.tools.triggerOffsetFor(x, y, width, height, 14)
        transformOrigin: launcher.pointerAnchored ? launcher.tools.originFor(x, y, width, height, Item.Center) : Item.Center
        scale: 1 - .022 * launcher.tools.retreat
        transform: Translate {
            x: launcher.pointerAnchored ? results.triggerShift.x * launcher.tools.retreat : launcher.edgeX * launcher.tools.retreat
            y: launcher.pointerAnchored ? results.triggerShift.y * launcher.tools.retreat : launcher.edgeY * launcher.tools.retreat
        }
        MouseArea { anchors.fill: parent }
        Text {
            x: 25; y: 21; font.family: launcher.theme.symbolFamily; font.features: ({"liga":1})
            font.pixelSize:30; text:"search"; color:launcher.accentOnPaper
        }
        Label {
            x:69; y: 7; height:59; width: parent.width-148
            font.pixelSize:24; text: launcher.query
        }
        Controls.AbstractButton {
            id: backButton
            width: 40; height: 40; x:parent.width-57; y:15
            padding: 0; hoverEnabled: true
            Accessible.name:I18n.t("Voltar ao menu")
            background:Rectangle {
                radius:21; color:backButton.hovered ? launcher.rowHover : launcher.chip
                border.width: backButton.activeFocus || backButton.visualFocus ? 2 : 0
                border.color: launcher.accentOnPaper
            }
            contentItem: Text {
                font.family:launcher.theme.symbolFamily; font.features:({"liga":1})
                font.pixelSize:22; text:"arrow_back"; color:launcher.ink
                horizontalAlignment:Text.AlignHCenter; verticalAlignment:Text.AlignVCenter
            }
            onClicked: launcher.back()
        }
        Label {
            visible: !launcher.matches.length
            x:26; y:70; height:55; width:parent.width-52
            text:I18n.t("Não encontrei esse aplicativo."); color: launcher.faintInk
        }
        ListView {
            id: found
            x: 13; y: 68
            height: results.height-113; width:results.width-26
            clip: true
            model: launcher.searchMode ? launcher.choices : []
            currentIndex: launcher.selected
            highlightMoveDuration: 0
            onCurrentIndexChanged: if (currentIndex >= 0) positionViewAtIndex(currentIndex,ListView.Contain)
            delegate: Controls.AbstractButton {
                id: line
                required property var modelData
                required property int index
                readonly property bool active: index === launcher.selected
                width: found.width; height: 67
                hoverEnabled: true
                Accessible.name: modelData.name
                onClicked: launcher.choose(index)
                Controls.ToolTip.visible: (hovered || activeFocus) && (lineName.truncated || lineHint.truncated)
                Controls.ToolTip.delay: 500
                Controls.ToolTip.text: lineHint.text ? lineName.text + " · " + lineHint.text : lineName.text
                background: Rectangle {
                    anchors.fill: parent; anchors.margins: 2; radius:19
                    color: line.active ? launcher.accentFill : line.hovered ? launcher.rowHover : "transparent"
                    border.width: (line.activeFocus || line.visualFocus) && !line.active ? 2 : 0
                    border.color: launcher.accentOnPaper
                }
                contentItem: Item {
                    Rectangle {
                        width:43; height:43; x:15; y:12; radius:14
                        color: line.active ? Qt.tint(launcher.accentFill, Qt.alpha(launcher.accentInk, .17))
                            : launcher.chip
                        Image {
                            id: logo
                            anchors.centerIn: parent
                            width:32; height:32; sourceSize: Qt.size(54,54)
                            source: line.modelData.entry?.icon ? launcher.theme.model.iconUrl(line.modelData.entry.icon) : ""
                            fillMode:Image.PreserveAspectFit
                        }
                        Label {
                            visible: logo.status !== Image.Ready
                            anchors.centerIn:parent
                            font.family:launcher.theme.symbolFamily;font.features:({"liga":1})
                            text:line.modelData.symbol || "apps";font.pixelSize:22
                            color: line.active ? launcher.accentInk : launcher.accentOnPaper
                        }
                    }
                    Label {
                        id: lineName
                        x:72; height:line.modelData.hint?parent.height*.62:parent.height; width:parent.width-127
                        text:line.modelData.name; font.pixelSize:18
                        color: line.active ? launcher.accentInk : launcher.ink
                    }
                    Label {
                        id: lineHint
                        x:72; y:parent.height*.53; height:parent.height*.4; width:parent.width-127
                        text:line.modelData.hint || "";font.pixelSize:12
                        color: line.active ? launcher.accentInk : launcher.faintInk
                    }
                    Text {
                        x: parent.width-47; anchors.verticalCenter: parent.verticalCenter
                        visible:line.active; font.family:launcher.theme.symbolFamily; font.features:({"liga":1})
                        text:"keyboard_return"; color:launcher.accentInk; font.pixelSize:24
                    }
                }
            }
        }
        Label {
            anchors.bottom: parent.bottom; anchors.bottomMargin:14; anchors.horizontalCenter: parent.horizontalCenter
            font.pixelSize:13; color:launcher.faintInk
            text: launcher.matches.length > 1 ? I18n.t("↑ ↓  Escolher     ·     Enter  Abrir     ·     Esc  Voltar") : I18n.t("Esc  Voltar")
        }
    }
    Rectangle {
        anchors.horizontalCenter: parent.horizontalCenter
        y: (parent.height - launcher.diameter)/2 - height - 12
        color: launcher.paper
        border.width: 1; border.color: Qt.alpha(launcher.ink, .14)
        radius: 23; height: 43
        visible: !launcher.searchMode && (launcher.browsing || !!launcher.tools.error)
        width: Math.min(parent.width - 30, Math.max(260, description.implicitWidth+48))
        Label {
            id: description
            anchors.centerIn: parent
            width: Math.min(implicitWidth,parent.width-32)
            color: launcher.ink
            horizontalAlignment: Text.AlignHCenter
            text: I18n.t(launcher.tools.error) || I18n.t("Digite para buscar nos aplicativos")
        }
    }
    // Na busca, a roda pagina os resultados; no anel, track.onWheel mantém os gestos.
    WheelHandler {
        enabled: launcher.searchMode
        acceptedDevices: PointerDevice.Mouse | PointerDevice.TouchPad
        onWheel: e => {
            launcher.handleWheel(e.angleDelta.y || e.pixelDelta.y)
            e.accepted = true
        }
    }
    Rectangle {
        objectName: "radial-hint"
        anchors.horizontalCenter: parent.horizontalCenter
        width: hint.implicitWidth + 36
        height: 41
        radius: height / 2
        color: launcher.paper
        border.width: 1; border.color: Qt.alpha(launcher.ink, .12)
        visible: !launcher.searchMode && launcher.prefs.showHints && width <= launcher.width - 24
        y: (parent.height + launcher.diameter)/2 + 15
        transform: Translate { y: 12 * launcher.tools.retreat }
        opacity: Math.max(0, 1-1.5*launcher.tools.retreat)
        Label {
            id: hint
            anchors.centerIn: parent
            font.pixelSize: 14
            color: launcher.ink
            text: launcher.browsing ? (launcher.matches.length > 8 ? I18n.t("Role para ver mais   ·   Esc volta") : I18n.t("Esc volta")) : I18n.t("Arraste do centro ou digite para buscar")
        }
    }
}
