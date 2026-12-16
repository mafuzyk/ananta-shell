pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Controls as Controls
import "Ink.js" as Ink

// Editor de anotações para uma captura já salva. Não grava nem lê arquivos: a
// única leitura é a Image abaixo, e o resultado sai como dados por submitted().
// O sistema de coordenadas é sempre o PNG original (Ink.js); o corte só limita
// a saída. Textos deste editor (pt-BR → en; os cinco últimos já existiam no catálogo):
//   "Editar captura": "Edit screenshot" · "Exportar": "Export" · "Exportando…": "Exporting…"
//   "Carregando imagem…": "Loading image…" · "Não foi possível abrir a captura.": "Could not open screenshot."
//   "Volte e tente capturar de novo.": "Go back and try capturing again." · "Corte: %1 × %2 px": "Crop: %1 × %2 px"
//   "Lápis": "Pencil" · "Seta": "Arrow" · "Retângulo": "Rectangle" · "Oval": "Oval"
//   "Marcador numerado": "Numbered marker" · "Ocultar": "Redact" · "Cortar": "Crop" · "Refazer": "Redo" · "Cor": "Color"
//   "Arraste para desenhar.": "Drag to draw." · "Arraste para traçar a seta.": "Drag to draw the arrow."
//   "Arraste para contornar a área.": "Drag to outline the area." · "Clique para numerar.": "Click to add a number."
//   "Arraste para cobrir a área.": "Drag to cover the area." · "Clique na imagem para escrever.": "Click the image to enter text."
//   "Arraste para definir o corte.": "Drag to set the crop." · "Enter confirma · Esc cancela": "Enter confirms · Esc cancels"
//   "Limite de %1 operações atingido.": "Reached the limit of %1 edits." · "Limite de %1 pontos atingido.": "Reached the limit of %1 points."
//   "Limite de %1 caracteres atingido.": "Reached the %1-character limit." · "Imagem da captura": "Screenshot"
//   Já no catálogo: "Cancelar": "Cancel" · "Voltar": "Back" · "Texto": "Text" · "Desfazer": "Undo" · "Espessura": "Thickness"
Item {
    id: root
    required property var tools
    required property string sourcePath
    property bool busy: false
    property string problem: ""
    signal cancelled()
    signal submitted(var operations)

    objectName: "capture-editor"
    implicitWidth: 1080
    implicitHeight: 720
    focus: true
    clip: true

    readonly property var host: tools ? tools.host : null
    readonly property var prefs: tools ? tools.prefs : null
    readonly property var theme: tools ? tools.theme : null
    readonly property string symbolFamily: theme ? theme.symbolFamily : ""
    readonly property string titleGlyph: "edit"
    readonly property string errorGlyph: "error_outline"
    readonly property var toolModel: [
        {id: "pen", glyph: "edit", label: I18n.t("Lápis")},
        {id: "arrow", glyph: "arrow_forward", label: I18n.t("Seta")},
        {id: "box", glyph: "square", label: I18n.t("Retângulo")},
        {id: "oval", glyph: "radio_button_unchecked", label: I18n.t("Oval")},
        {id: "point", glyph: "lens", label: I18n.t("Marcador numerado")},
        {id: "redact", glyph: "visibility_off", label: I18n.t("Ocultar")},
        {id: "text", glyph: "text_fields", label: I18n.t("Texto")},
        {id: "crop", glyph: "crop", label: I18n.t("Cortar")}
    ]

    DesktopSurface {
        id: skin
        theme: root.theme
        name: root.prefs ? root.prefs.controlsTheme : "material"
    }
    readonly property var style: skin.ui
    readonly property bool material: skin.material
    readonly property color ink: style.ink
    readonly property color soft: skin.faint
    readonly property color accent: style.accent
    readonly property color onAccent: style.accentText
    readonly property color cardBg: style.cardColor
    readonly property color borderLine: material ? Qt.alpha(ink, .14) : skin.border
    readonly property color toolHover: Qt.alpha(ink, .10)
    readonly property color trackBg: Qt.alpha(ink, .20)
    readonly property int corner: material ? Math.min(26, theme.curve) : skin.curve
    readonly property int btnRadius: material ? 20 : skin.buttonRadius
    readonly property int animMs: prefs ? prefs.millis(130) : 0
    readonly property real u: Math.max(0.8, Math.min(2, Math.min(width / 1280, height / 800)))
    readonly property color backdrop: Qt.tint("#0b0c11", Qt.alpha(ink, skin.dark ? .06 : .04))
    readonly property real margin: Math.round(14 * u)
    readonly property real gap: Math.round(10 * u)
    readonly property real headerHeight: Math.round(56 * u)
    readonly property real toolSize: Math.round(40 * u)
    readonly property real optHeight: Math.round(30 * u)
    readonly property real barPad: Math.round(10 * u)
    readonly property real barGap: Math.round(6 * u)

    property var history: Ink.createState()
    readonly property var operations: history.ops
    readonly property bool canUndo: history.ops.length > 0
    readonly property bool canRedo: history.undone.length > 0
    property string tool: "pen"
    property string inkColor: Ink.DEFAULT_COLOR
    property int inkWidth: Ink.DEFAULT_WIDTH
    property var draft: null
    property bool pointCapped: false
    property bool editingText: false
    readonly property string textDraft: inlineText.text
    property int textX: 0
    property int textY: 0
    property int natW: 0
    property int natH: 0
    property string note: ""

    readonly property bool ready: shot.status === Image.Ready && natW > 0 && natH > 0
    readonly property bool failed: !sourcePath || shot.status === Image.Error
    readonly property bool canExport: ready && !busy
    readonly property var view: Ink.fitTransform(stage.width, stage.height, natW, natH)
    readonly property var cropRect: Ink.activeCrop(history.ops)
    readonly property string previewText: Ink.cleanText(textDraft)
    readonly property int textFont: Ink.fontPx(inkWidth)
    readonly property int markerNext: Ink.nextNumber(history.ops)
    readonly property string statusText: {
        if (root.failed) return I18n.t("Não foi possível abrir a captura.")
        if (!root.ready) return I18n.t("Carregando imagem…")
        var text = root.natW + " × " + root.natH + " px"
        const crop = root.cropRect
        if (crop) text += "  ·  " + I18n.t("Corte: %1 × %2 px", [crop.x2 - crop.x + 1, crop.y2 - crop.y + 1])
        return text
    }
    readonly property string hint: {
        if (root.editingText) return I18n.t("Enter confirma · Esc cancela")
        if (!root.ready) return ""
        switch (root.tool) {
        case "pen": return I18n.t("Arraste para desenhar.")
        case "arrow": return I18n.t("Arraste para traçar a seta.")
        case "box":
        case "oval": return I18n.t("Arraste para contornar a área.")
        case "point": return I18n.t("Clique para numerar.")
        case "redact": return I18n.t("Arraste para cobrir a área.")
        case "text": return I18n.t("Clique na imagem para escrever.")
        case "crop": return I18n.t("Arraste para definir o corte.")
        default: return ""
        }
    }

    // ---- keyboard and public actions --------------------------------------

    function enter(): void {
        root.forceActiveFocus()
    }

    function key(event: var): bool {
        if (!event || root.busy) return false
        const k = event.key
        const mods = event.modifiers || 0
        const cmd = (mods & (Qt.ControlModifier | Qt.MetaModifier)) !== 0
        const shift = (mods & Qt.ShiftModifier) !== 0
        if (root.editingText) {
            if (k === Qt.Key_Escape) { root.cancelText(); return true }
            if (k === Qt.Key_Return || k === Qt.Key_Enter) { root.commitText(); return true }
            if (k === Qt.Key_S && cmd) { root.commitText(); root.submit(); return true }
            // The focused TextInput handles selection, IME, navigation and paste.
            return false
        }
        if (k === Qt.Key_Escape) { root.cancel(); return true }
        if (k === Qt.Key_S && cmd) { root.submit(); return true }
        if (k === Qt.Key_Z && cmd) { if (shift) root.redo(); else root.undo(); return true }
        if (k === Qt.Key_Y && cmd) { root.redo(); return true }
        if (k === Qt.Key_Return || k === Qt.Key_Enter) { root.submit(); return true }
        return false
    }

    function cancel(): void {
        if (root.busy) return
        root.abortDrag()
        root.cancelText()
        root.cancelled()
    }

    function submit(): void {
        if (!root.canExport) return
        if (root.editingText) root.commitText()
        root.abortDrag()
        root.submitted(Ink.exportOperations(root.history))
    }

    function reset(): void {
        root.history = Ink.createState()
        root.draft = null
        root.pointCapped = false
        root.editingText = false
        if (inlineText) inlineText.clear()
        root.note = ""
        root.natW = 0
        root.natH = 0
    }
    onSourcePathChanged: root.reset()

    function flash(message: string): void {
        root.note = message
        noteTimer.restart()
    }

    function chooseTool(id: string): void {
        if (root.busy || !Ink.KINDS.includes(id)) return
        if (root.editingText) root.commitText()
        root.draft = null
        root.tool = id
    }

    function chooseColor(value: string): void {
        if (root.busy) return
        const c = Ink.normalizeColor(value, "")
        if (c) root.inkColor = c
    }

    function setWidth(value: int): void {
        if (root.busy) return
        root.inkWidth = Ink.clampWidth(value)
    }

    function add(op: var): bool {
        const next = Ink.addOperation(root.history, op)
        if (!next) {
            root.flash(I18n.t("Limite de %1 operações atingido.", [Ink.MAX_OPS]))
            return false
        }
        root.history = next
        return true
    }

    function undo(): void {
        if (root.busy || root.draft) return
        if (root.editingText) root.cancelText()
        const next = Ink.undo(root.history)
        if (next !== root.history) root.history = next
    }

    function redo(): void {
        if (root.busy || root.draft) return
        if (root.editingText) root.cancelText()
        const next = Ink.redo(root.history)
        if (next !== root.history) root.history = next
    }

    // ---- pointer drafting --------------------------------------------------

    function press(px: real, py: real): void {
        if (root.busy || !root.ready) return
        if (root.editingText) root.commitText()
        const p = Ink.toPixel(px, py, root.view)
        if (root.tool === "text") {
            root.textX = p.x
            root.textY = p.y
            inlineText.clear()
            root.editingText = true
            inlineText.forceActiveFocus(Qt.MouseFocusReason)
            return
        }
        if (root.tool === "point") {
            root.add({kind: "point", color: root.inkColor, width: root.inkWidth,
                      x: p.x, y: p.y, x2: p.x, y2: p.y, text: String(root.markerNext)})
            return
        }
        if (!Ink.KINDS.includes(root.tool)) return
        const d = {kind: root.tool, color: root.inkColor, width: root.inkWidth,
                   x: p.x, y: p.y, x2: p.x, y2: p.y}
        if (root.tool === "redact") { d.color = Ink.REDACT_COLOR; d.width = 1 }
        if (root.tool === "pen") d.points = [[p.x, p.y]]
        root.pointCapped = false
        root.draft = d
    }

    function drag(px: real, py: real): void {
        const d = root.draft
        if (!d || root.busy) return
        const p = Ink.toPixel(px, py, root.view)
        if (d.kind === "pen") {
            const pts = d.points
            const last = pts[pts.length - 1]
            if (last[0] === p.x && last[1] === p.y) return
            if (pts.length >= Ink.MAX_POINTS) {
                if (!root.pointCapped) {
                    root.pointCapped = true
                    root.flash(I18n.t("Limite de %1 pontos atingido.", [Ink.MAX_POINTS]))
                }
                return
            }
            root.draft = Object.assign({}, d, {points: pts.concat([[p.x, p.y]]), x2: p.x, y2: p.y})
        } else {
            if (d.x2 === p.x && d.y2 === p.y) return
            root.draft = Object.assign({}, d, {x2: p.x, y2: p.y})
        }
    }

    function releaseDrag(px: real, py: real): void {
        if (!root.draft) return
        root.drag(px, py)
        const finished = Ink.finishDraft(root.draft, root.natW, root.natH)
        root.draft = null
        root.pointCapped = false
        if (finished) root.add(finished)
    }

    function abortDrag(): void {
        root.draft = null
        root.pointCapped = false
    }

    // ---- inline text -------------------------------------------------------

    function commitText(): void {
        if (!root.editingText) return
        const text = root.previewText
        const tx = root.textX
        const ty = root.textY
        root.editingText = false
        inlineText.clear()
        root.forceActiveFocus()
        if (!text) return
        const op = Ink.finishDraft({kind: "text", color: root.inkColor, width: root.inkWidth,
                                    x: tx, y: ty, text: text}, root.natW, root.natH)
        if (op) root.add(op)
    }

    function cancelText(): void {
        if (!root.editingText) return
        root.editingText = false
        inlineText.clear()
        root.forceActiveFocus()
    }

    // ---- canvas ------------------------------------------------------------

    function paintBoard(ctx: var): void {
        if (!ctx) return
        ctx.reset()
        if (!root.ready || root.natW <= 0 || root.natH <= 0 || board.width <= 0 || board.height <= 0) return
        const w = board.width
        const h = board.height
        const s = w / root.natW
        ctx.save()
        ctx.scale(w / root.natW, h / root.natH)
        const ops = root.history.ops
        for (let i = 0; i < ops.length; i++) Ink.drawOperation(ctx, ops[i])
        const d = root.draft
        if (d && d.kind !== "crop" && d.kind !== "text") {
            if (d.kind === "pen" || d.kind === "arrow") Ink.drawOperation(ctx, d)
            else if (d.x !== d.x2 || d.y !== d.y2) Ink.drawOperation(ctx, d)
        }
        const crop = d && d.kind === "crop"
            ? Ink.normalizeRect(d.x, d.y, d.x2, d.y2, root.natW, root.natH)
            : root.cropRect
        if (crop) {
            const x1 = crop.x
            const y1 = crop.y
            const x2 = crop.x2 + 1
            const y2 = crop.y2 + 1
            ctx.fillStyle = "rgba(6, 7, 11, 0.62)"
            if (y1 > 0) ctx.fillRect(0, 0, root.natW, y1)
            if (y2 < root.natH) ctx.fillRect(0, y2, root.natW, root.natH - y2)
            if (x1 > 0) ctx.fillRect(0, y1, x1, y2 - y1)
            if (x2 < root.natW) ctx.fillRect(x2, y1, root.natW - x2, y2 - y1)
            ctx.strokeStyle = "rgba(0, 0, 0, 0.55)"
            ctx.lineWidth = 4 / s
            ctx.strokeRect(x1, y1, x2 - x1, y2 - y1)
            ctx.strokeStyle = "#ffffff"
            ctx.lineWidth = 2 / s
            ctx.strokeRect(x1, y1, x2 - x1, y2 - y1)
            const arm = Math.min(18 / s, (x2 - x1) / 3, (y2 - y1) / 3)
            ctx.lineWidth = 3 / s
            ctx.lineCap = "butt"
            ctx.lineJoin = "miter"
            ctx.beginPath()
            ctx.moveTo(x1, y1 + arm); ctx.lineTo(x1, y1); ctx.lineTo(x1 + arm, y1)
            ctx.moveTo(x2 - arm, y1); ctx.lineTo(x2, y1); ctx.lineTo(x2, y1 + arm)
            ctx.moveTo(x2, y2 - arm); ctx.lineTo(x2, y2); ctx.lineTo(x2 - arm, y2)
            ctx.moveTo(x1 + arm, y2); ctx.lineTo(x1, y2); ctx.lineTo(x1, y2 - arm)
            ctx.stroke()
        }
        ctx.restore()
    }

    // ---- components --------------------------------------------------------

    component PillButton: Controls.AbstractButton {
        id: pill
        property string glyph: ""
        property bool primary: false
        hoverEnabled: true
        focusPolicy: Qt.NoFocus
        implicitWidth: Math.min(Math.round(root.width * .42), row.implicitWidth + Math.round(30 * root.u))
        implicitHeight: Math.round(36 * root.u)
        Accessible.name: text
        background: Rectangle {
            radius: root.material ? height / 2 : root.btnRadius
            color: !pill.enabled ? Qt.alpha(pill.primary ? root.accent : root.ink, .16)
                : pill.primary ? (pill.pressed ? Qt.darker(root.accent, 1.12) : root.accent)
                : pill.hovered ? Qt.alpha(root.ink, .10) : "transparent"
            border.width: pill.primary ? 0 : 1
            border.color: root.borderLine
            Behavior on color { ColorAnimation { duration: root.animMs } }
        }
        contentItem: Item {
            Row {
                id: row
                anchors.centerIn: parent
                spacing: Math.round(6 * root.u)
                Text {
                    visible: pill.glyph.length > 0
                    text: pill.glyph
                    font.family: root.symbolFamily
                    font.pixelSize: Math.round(17 * root.u)
                    font.features: ({"liga": 1})
                    color: pill.primary ? root.onAccent : root.ink
                    anchors.verticalCenter: parent.verticalCenter
                }
                Text {
                    text: pill.text
                    font.family: root.style.family
                    font.pixelSize: Math.max(9, Math.round(skin.textSize * root.u))
                    font.weight: 600
                    font.variableAxes: ({"wght": 600})
                    color: pill.primary ? root.onAccent : root.ink
                    anchors.verticalCenter: parent.verticalCenter
                }
            }
        }
        opacity: enabled ? 1 : (primary ? .7 : .45)
    }

    component GlyphButton: Controls.AbstractButton {
        id: gbtn
        property string glyph: ""
        property string title: ""
        hoverEnabled: true
        focusPolicy: Qt.NoFocus
        implicitWidth: Math.round(36 * root.u)
        implicitHeight: Math.round(36 * root.u)
        Accessible.name: title
        opacity: enabled ? 1 : .34
        background: Rectangle {
            radius: root.material ? height / 2 : root.btnRadius
            color: gbtn.hovered && gbtn.enabled ? root.toolHover : "transparent"
        }
        contentItem: Text {
            text: gbtn.glyph
            font.family: root.symbolFamily
            font.pixelSize: Math.round(19 * root.u)
            font.features: ({"liga": 1})
            color: root.ink
            horizontalAlignment: Text.AlignHCenter
            verticalAlignment: Text.AlignVCenter
        }
        Controls.ToolTip.visible: gbtn.hovered
        Controls.ToolTip.text: gbtn.title
        Controls.ToolTip.delay: 420
    }

    component StrokeSlider: Item {
        id: slider
        property int value: 4
        signal moved(int next)
        implicitWidth: Math.round(118 * root.u)
        implicitHeight: Math.round(26 * root.u)
        Accessible.role: Accessible.Slider
        Accessible.name: I18n.t("Espessura")
        function pick(px: real): void {
            const pad = 8 * root.u
            const span = Math.max(1, slider.width - pad * 2)
            const t = Math.max(0, Math.min(1, (px - pad) / span))
            slider.moved(1 + Math.round(t * 31))
        }
        Rectangle {
            id: rail
            x: Math.round(8 * root.u)
            width: slider.width - Math.round(16 * root.u)
            height: Math.round(4 * root.u)
            anchors.verticalCenter: parent.verticalCenter
            radius: height / 2
            color: root.trackBg
            Rectangle {
                width: parent.width * ((slider.value - 1) / 31)
                height: parent.height
                radius: parent.radius
                color: root.accent
            }
        }
        Rectangle {
            width: Math.round(16 * root.u)
            height: width
            radius: width / 2
            x: Math.round(8 * root.u) + (slider.width - Math.round(16 * root.u) - width) * ((slider.value - 1) / 31)
            anchors.verticalCenter: parent.verticalCenter
            color: root.cardBg
            border.width: Math.max(1, Math.round(2 * root.u))
            border.color: root.accent
            Rectangle {
                anchors.centerIn: parent
                width: Math.round(5 * root.u)
                height: width
                radius: width / 2
                color: root.accent
            }
        }
        MouseArea {
            anchors.fill: parent
            cursorShape: Qt.PointingHandCursor
            preventStealing: true
            onPressed: e => slider.pick(e.x)
            onPositionChanged: e => { if (pressed) slider.pick(e.x) }
        }
    }

    // ---- backdrop ----------------------------------------------------------

    Rectangle {
        anchors.fill: parent
        color: root.backdrop
    }
    MouseArea {
        anchors.fill: parent
        onClicked: {
            if (root.editingText) root.commitText()
            root.forceActiveFocus()
        }
    }

    // ---- header ------------------------------------------------------------

    Rectangle {
        id: header
        x: root.margin
        y: root.margin
        width: Math.max(0, root.width - root.margin * 2)
        height: root.headerHeight
        radius: root.corner
        color: Qt.alpha(root.cardBg, .97)
        border.width: 1
        border.color: root.borderLine

        Rectangle {
            id: badge
            x: Math.round(12 * root.u)
            anchors.verticalCenter: parent.verticalCenter
            width: Math.round(34 * root.u)
            height: width
            radius: root.material ? width / 2 : root.btnRadius
            color: Qt.alpha(root.accent, .16)
            Text {
                anchors.centerIn: parent
                text: root.titleGlyph
                font.family: root.symbolFamily
                font.pixelSize: Math.round(19 * root.u)
                font.features: ({"liga": 1})
                color: root.accent
            }
        }
        Column {
            id: titleBlock
            x: badge.x + badge.width + Math.round(10 * root.u)
            anchors.verticalCenter: parent.verticalCenter
            width: Math.max(0, header.width - titleBlock.x - actions.width - Math.round(24 * root.u))
            spacing: Math.round(1 * root.u)
            Text {
                width: parent.width
                text: I18n.t("Editar captura")
                elide: Text.ElideRight
                font.family: root.style.family
                font.pixelSize: Math.max(11, Math.round(16 * root.u))
                font.weight: 640
                font.variableAxes: ({"wght": 640})
                color: root.ink
            }
            Text {
                width: parent.width
                text: root.statusText
                elide: Text.ElideRight
                font.family: root.style.family
                font.pixelSize: Math.max(8, Math.round(12.5 * root.u))
                font.weight: 480
                color: root.soft
            }
        }
        Row {
            id: actions
            anchors.verticalCenter: parent.verticalCenter
            anchors.right: parent.right
            anchors.rightMargin: Math.round(10 * root.u)
            spacing: Math.round(8 * root.u)
            PillButton {
                glyph: "close"
                text: I18n.t("Cancelar")
                enabled: !root.busy
                onClicked: root.cancel()
            }
            PillButton {
                primary: true
                glyph: root.busy ? "hourglass_top" : "check"
                text: root.busy ? I18n.t("Exportando…") : I18n.t("Exportar")
                enabled: root.canExport || (root.busy && root.ready)
                onClicked: root.submit()
            }
        }
    }

    // ---- stage -------------------------------------------------------------

    Item {
        id: stage
        x: root.margin
        y: root.margin + root.headerHeight + root.gap
        width: Math.max(0, root.width - root.margin * 2)
        height: Math.max(0, toolbar.y - root.gap - y)

        MouseArea {
            anchors.fill: parent
            onClicked: {
                if (root.editingText) root.commitText()
                root.forceActiveFocus()
            }
        }

        Rectangle {
            visible: root.ready
            x: shot.x
            y: shot.y + Math.round(5 * root.u)
            width: shot.width
            height: shot.height
            color: "#38000000"
            radius: Math.round(6 * root.u)
        }

        Image {
            id: shot
            x: root.view.x
            y: root.view.y
            width: root.view.w
            height: root.view.h
            visible: root.ready
            source: root.host && root.sourcePath ? root.host.fileUrl(root.sourcePath) : ""
            asynchronous: false
            cache: false
            smooth: true
            mipmap: true
            fillMode: Image.Stretch
            Accessible.name: I18n.t("Imagem da captura")
            onStatusChanged: {
                if (status === Image.Ready) {
                    root.natW = Math.round(implicitWidth)
                    root.natH = Math.round(implicitHeight)
                } else if (status === Image.Error) {
                    root.natW = 0
                    root.natH = 0
                }
            }
        }

        Canvas {
            id: board
            x: root.view.x
            y: root.view.y
            width: root.view.w
            height: root.view.h
            visible: root.ready
            renderStrategy: Canvas.Cooperative
            renderTarget: Canvas.FramebufferObject
            antialiasing: true
            onPaint: root.paintBoard(getContext("2d"))
            onWidthChanged: requestPaint()
            onHeightChanged: requestPaint()
            Connections {
                target: root
                function onHistoryChanged() { board.requestPaint() }
                function onDraftChanged() { board.requestPaint() }
                function onNatWChanged() { board.requestPaint() }
                function onNatHChanged() { board.requestPaint() }
                function onReadyChanged() { board.requestPaint() }
            }
        }

        MouseArea {
            id: pointer
            objectName: "capture-canvas"
            x: root.view.x
            y: root.view.y
            width: root.view.w
            height: root.view.h
            visible: root.ready
            enabled: root.ready && !root.busy
            acceptedButtons: Qt.LeftButton
            hoverEnabled: true
            preventStealing: true
            cursorShape: root.editingText || root.tool === "text" ? Qt.IBeamCursor : Qt.CrossCursor
            onPressed: e => {
                root.forceActiveFocus()
                root.press(e.x, e.y)
            }
            onPositionChanged: e => { if (pointer.pressed) root.drag(e.x, e.y) }
            onReleased: e => { if (root.draft) root.releaseDrag(e.x, e.y) }
            onCanceled: root.abortDrag()
        }

        Rectangle {
            id: textFrame
            visible: root.editingText
            readonly property real pad: Math.round(4 * root.u)
            readonly property real span: Math.max(1, Math.min(parent.width, root.view.x + root.view.w))
            readonly property real minimum: Math.min(span, Math.round(58 * root.u))
            x: Math.max(0, Math.min(span - minimum, Math.round(root.view.x + root.textX * root.view.scale) - pad))
            y: Math.max(0, Math.min(parent.height - height, Math.round(root.view.y + root.textY * root.view.scale) - pad))
            width: Math.min(span - x, Math.max(minimum, Math.ceil(inlineText.implicitWidth) + 2 * pad + 3))
            height: Math.max(Math.round(20 * root.u), inlineText.implicitHeight + 2 * pad)
            radius: Math.round(4 * root.u)
            color: Qt.alpha(Ink.contrastInk(root.inkColor), .65)
            border.width: Math.max(1, Math.round(1.5 * root.u))
            border.color: root.accent
            TextInput {
                id: inlineText
                objectName: "capture-inline-text"
                anchors.fill: parent
                anchors.margins: textFrame.pad
                clip: true
                enabled: root.editingText && !root.busy
                selectByMouse: true
                autoScroll: true
                maximumLength: 4096
                font.family: "sans-serif"
                font.bold: true
                font.pixelSize: Math.max(1, Math.round(root.textFont * root.view.scale))
                color: root.inkColor
                selectionColor: root.accent
                selectedTextColor: root.onAccent
                Accessible.name: I18n.t("Texto")
                onTextEdited: {
                    const edit = Ink.editText(text, cursorPosition)
                    if (edit.text !== text) {
                        text = edit.text
                        cursorPosition = edit.cursor
                    }
                    if (edit.truncated) root.flash(I18n.t("Limite de %1 caracteres atingido.", [Ink.MAX_TEXT]))
                }
                Keys.onPressed: event => {
                    if (!inputMethodComposing && root.key(event)) event.accepted = true
                }
            }
        }

        // Loading and error states.
        Column {
            visible: !root.ready
            anchors.centerIn: parent
            spacing: Math.round(9 * root.u)
            width: Math.min(parent.width, Math.round(440 * root.u))
            Text {
                anchors.horizontalCenter: parent.horizontalCenter
                text: root.failed ? "error_outline" : "hourglass_top"
                font.family: root.symbolFamily
                font.pixelSize: Math.round(42 * root.u)
                font.features: ({"liga": 1})
                color: root.failed ? skin.error : root.accent
            }
            Text {
                anchors.horizontalCenter: parent.horizontalCenter
                width: parent.width
                horizontalAlignment: Text.AlignHCenter
                wrapMode: Text.Wrap
                text: root.failed ? I18n.t("Não foi possível abrir a captura.") : I18n.t("Carregando imagem…")
                font.family: root.style.family
                font.pixelSize: Math.max(11, Math.round(16 * root.u))
                font.weight: 640
                font.variableAxes: ({"wght": 640})
                color: root.ink
            }
            Text {
                visible: root.failed
                anchors.horizontalCenter: parent.horizontalCenter
                width: parent.width
                horizontalAlignment: Text.AlignHCenter
                wrapMode: Text.Wrap
                text: I18n.t("Volte e tente capturar de novo.")
                font.family: root.style.family
                font.pixelSize: Math.max(9, Math.round(13 * root.u))
                color: root.soft
            }
            PillButton {
                visible: root.failed
                anchors.horizontalCenter: parent.horizontalCenter
                glyph: "arrow_back"
                text: I18n.t("Voltar")
                enabled: !root.busy
                onClicked: root.cancel()
            }
        }

        // Backend problem, then contextual hint or transient limit note.
        Rectangle {
            id: problemBanner
            visible: root.problem.length > 0
            anchors.horizontalCenter: parent.horizontalCenter
            y: Math.round(8 * root.u)
            width: Math.min(parent.width - Math.round(16 * root.u), problemRow.implicitWidth + Math.round(24 * root.u))
            height: Math.round(32 * root.u)
            radius: height / 2
            color: Qt.alpha(root.cardBg, .97)
            border.width: Math.max(1, Math.round(1.2 * root.u))
            border.color: skin.error
            Row {
                id: problemRow
                anchors.centerIn: parent
                spacing: Math.round(7 * root.u)
                Text {
                    text: root.errorGlyph
                    font.family: root.symbolFamily
                    font.pixelSize: Math.round(17 * root.u)
                    font.features: ({"liga": 1})
                    color: skin.error
                    anchors.verticalCenter: parent.verticalCenter
                }
                Text {
                    width: Math.min(implicitWidth, stage.width - Math.round(96 * root.u))
                    text: root.problem
                    elide: Text.ElideRight
                    font.family: root.style.family
                    font.pixelSize: Math.max(9, Math.round(12.5 * root.u))
                    font.weight: 560
                    font.variableAxes: ({"wght": 560})
                    color: skin.error
                    anchors.verticalCenter: parent.verticalCenter
                }
            }
        }
        Rectangle {
            id: hintChip
            visible: root.ready && (root.note.length > 0 || root.hint.length > 0)
            anchors.horizontalCenter: parent.horizontalCenter
            y: problemBanner.visible ? problemBanner.y + problemBanner.height + Math.round(6 * root.u) : Math.round(8 * root.u)
            width: hintRow.implicitWidth + Math.round(22 * root.u)
            height: Math.round(28 * root.u)
            radius: height / 2
            color: root.note.length > 0 ? Qt.alpha(root.accent, .94) : "#9e0a0b0f"
            border.width: 1
            border.color: "#26ffffff"
            Row {
                id: hintRow
                anchors.centerIn: parent
                spacing: Math.round(6 * root.u)
                Text {
                    visible: root.editingText || root.note.length > 0
                    text: root.note.length > 0 ? "info" : "edit_note"
                    font.family: root.symbolFamily
                    font.pixelSize: Math.round(15 * root.u)
                    font.features: ({"liga": 1})
                    color: root.note.length > 0 ? root.onAccent : "#f4f5f8"
                    anchors.verticalCenter: parent.verticalCenter
                }
                Text {
                    text: root.note.length > 0 ? root.note : root.hint
                    font.family: root.style.family
                    font.pixelSize: Math.max(9, Math.round(12.5 * root.u))
                    font.weight: 560
                    font.variableAxes: ({"wght": 560})
                    color: root.note.length > 0 ? root.onAccent : "#f4f5f8"
                    anchors.verticalCenter: parent.verticalCenter
                }
            }
        }
    }

    // ---- toolbar -----------------------------------------------------------

    Rectangle {
        x: toolbar.x
        y: toolbar.y + Math.round(4 * root.u)
        width: toolbar.width
        height: toolbar.height
        radius: toolbar.radius
        color: "#30000000"
    }
    Rectangle {
        id: toolbar
        width: Math.min(root.width - root.margin * 2, Math.max(toolRow.width, optionRow.width) + root.barPad * 2 + Math.round(4 * root.u))
        height: root.barPad * 2 + root.toolSize + root.barGap + root.optHeight
        x: Math.round((root.width - width) / 2)
        y: root.height - root.margin - height
        radius: root.corner
        color: Qt.alpha(root.cardBg, .975)
        border.width: 1
        border.color: root.borderLine
        opacity: root.busy ? .72 : 1
        Behavior on opacity { NumberAnimation { duration: root.animMs } }

        Column {
            x: root.barPad
            y: root.barPad
            width: toolbar.width - root.barPad * 2
            spacing: root.barGap

            Row {
                id: toolRow
                height: root.toolSize
                anchors.horizontalCenter: parent.horizontalCenter
                spacing: Math.round(4 * root.u)
                Repeater {
                    model: root.toolModel
                    delegate: Controls.AbstractButton {
                        id: toolBtn
                        objectName: "capture-tool-" + modelData.id
                        readonly property bool marker: modelData.id === "point"
                        required property var modelData
                        readonly property bool chosen: root.tool === toolBtn.modelData.id
                        width: root.toolSize
                        height: root.toolSize
                        hoverEnabled: true
                        focusPolicy: Qt.NoFocus
                        enabled: !root.busy
                        Accessible.name: toolBtn.modelData.label
                        background: Rectangle {
                            radius: root.material ? height / 2 : root.btnRadius
                            color: toolBtn.chosen ? root.accent : toolBtn.hovered ? root.toolHover : "transparent"
                            Behavior on color { ColorAnimation { duration: root.animMs } }
                        }
                        contentItem: Text {
                            text: toolBtn.marker ? "①" : toolBtn.modelData.glyph
                            font.family: toolBtn.marker ? "sans-serif" : root.symbolFamily
                            font.pixelSize: Math.round(21 * root.u)
                            font.features: ({"liga": 1})
                            font.weight: toolBtn.chosen ? 560 : 440
                            color: toolBtn.chosen ? root.onAccent : root.ink
                            horizontalAlignment: Text.AlignHCenter
                            verticalAlignment: Text.AlignVCenter
                        }
                        onClicked: {
                            root.chooseTool(toolBtn.modelData.id)
                            root.forceActiveFocus()
                        }
                        Controls.ToolTip.visible: toolBtn.hovered
                        Controls.ToolTip.text: toolBtn.modelData.label
                        Controls.ToolTip.delay: 420
                    }
                }
            }

            Row {
                id: optionRow
                height: root.optHeight
                anchors.horizontalCenter: parent.horizontalCenter
                spacing: 0

                Row {
                    height: root.optHeight
                    anchors.verticalCenter: parent.verticalCenter
                    spacing: Math.round(2 * root.u)
                    opacity: root.tool === "redact" ? .38 : 1
                    Repeater {
                        model: Ink.COLORS
                        delegate: Controls.AbstractButton {
                            id: swatch
                            required property string modelData
                            readonly property bool chosen: root.inkColor.toLowerCase() === swatch.modelData
                            width: Math.round(24 * root.u)
                            height: width
                            hoverEnabled: true
                            focusPolicy: Qt.NoFocus
                            enabled: root.tool !== "redact" && !root.busy
                            Accessible.name: I18n.t("Cor") + " " + swatch.modelData
                            background: Rectangle {
                                radius: width / 2
                                color: "transparent"
                                border.width: swatch.chosen ? Math.max(2, Math.round(2 * root.u)) : swatch.hovered ? 1.5 : 0
                                border.color: swatch.chosen ? root.accent : Qt.alpha(root.ink, .4)
                            }
                            contentItem: Item {
                                Rectangle {
                                    anchors.centerIn: parent
                                    width: Math.round((swatch.chosen ? 13 : 16) * root.u)
                                    height: width
                                    radius: width / 2
                                    color: swatch.modelData
                                    border.width: 1
                                    border.color: Qt.alpha(root.ink, .3)
                                }
                            }
                            onClicked: {
                                root.chooseColor(swatch.modelData)
                                root.forceActiveFocus()
                            }
                            Controls.ToolTip.visible: swatch.hovered
                            Controls.ToolTip.text: I18n.t("Cor") + " " + swatch.modelData
                            Controls.ToolTip.delay: 500
                        }
                    }
                }
                Item {
                    width: Math.round(17 * root.u)
                    height: 1
                    anchors.verticalCenter: parent.verticalCenter
                    Rectangle {
                        anchors.centerIn: parent
                        width: 1
                        height: Math.round(20 * root.u)
                        color: root.borderLine
                    }
                }
                Row {
                    height: root.optHeight
                    anchors.verticalCenter: parent.verticalCenter
                    spacing: Math.round(4 * root.u)
                    opacity: root.tool === "redact" ? .38 : 1
                    enabled: root.tool !== "redact" && !root.busy
                    Item {
                        width: Math.round(22 * root.u)
                        height: width
                        anchors.verticalCenter: parent.verticalCenter
                        Rectangle {
                            anchors.centerIn: parent
                            width: Math.round(22 * root.u)
                            height: Math.max(2, Math.min(Math.round(16 * root.u), root.inkWidth * 0.55 * root.u))
                            radius: height / 2
                            color: root.ink
                        }
                    }
                    StrokeSlider {
                        width: Math.round(118 * root.u)
                        height: Math.round(26 * root.u)
                        anchors.verticalCenter: parent.verticalCenter
                        value: root.inkWidth
                        onMoved: next => {
                            root.setWidth(next)
                            root.forceActiveFocus()
                        }
                    }
                    Text {
                        width: Math.round(44 * root.u)
                        anchors.verticalCenter: parent.verticalCenter
                        text: root.inkWidth + " px"
                        horizontalAlignment: Text.AlignRight
                        font.family: root.style.family
                        font.pixelSize: Math.max(8, Math.round(12.5 * root.u))
                        font.weight: 540
                        color: root.soft
                    }
                }
                Item {
                    width: Math.round(17 * root.u)
                    height: 1
                    anchors.verticalCenter: parent.verticalCenter
                    Rectangle {
                        anchors.centerIn: parent
                        width: 1
                        height: Math.round(20 * root.u)
                        color: root.borderLine
                    }
                }
                Row {
                    height: root.optHeight
                    anchors.verticalCenter: parent.verticalCenter
                    spacing: Math.round(4 * root.u)
                    GlyphButton {
                        anchors.verticalCenter: parent.verticalCenter
                        glyph: "undo"
                        title: I18n.t("Desfazer")
                        enabled: root.canUndo && !root.busy
                        onClicked: {
                            root.undo()
                            root.forceActiveFocus()
                        }
                    }
                    GlyphButton {
                        anchors.verticalCenter: parent.verticalCenter
                        glyph: "refresh"
                        title: I18n.t("Refazer")
                        enabled: root.canRedo && !root.busy
                        onClicked: {
                            root.redo()
                            root.forceActiveFocus()
                        }
                    }
                }
            }
        }
    }

    Timer {
        id: noteTimer
        interval: 2800
        onTriggered: root.note = ""
    }
    Keys.onPressed: event => {
        if (root.key(event)) event.accepted = true
    }
    Component.onCompleted: root.forceActiveFocus()
}
