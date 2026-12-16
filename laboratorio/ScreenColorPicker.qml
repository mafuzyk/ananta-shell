pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Controls as Controls
import "PixelColors.js" as PixelColors

// Reads a memory-backed PNG. Only the chosen pixel is sent to the caller.
Item {
    id: root
    required property var tools
    required property string sourcePath
    property string format: "hex"
    property var history: []
    signal cancelled()
    signal picked(string hex, string text)

    objectName: "screen-color-picker"
    focus: true
    clip: true
    implicitWidth: 1280
    implicitHeight: 800

    Accessible.role: Accessible.Pane
    Accessible.name: I18n.t("Conta-gotas")
    Accessible.description: I18n.t("Escolha um pixel da captura para copiar a cor.") + " "
        + I18n.t("Setas movem 1 px · Shift move 10 px") + ". " + I18n.t("Enter copia · Esc cancela") + "."

    readonly property var host: tools ? tools.host : null
    readonly property var prefs: tools ? tools.prefs : null
    readonly property var theme: tools ? tools.theme : null
    readonly property string symbolFamily: theme ? (theme.symbolFamily || "") : ""
    readonly property string imageUrl: host && typeof host.fileUrl === "function" && sourcePath
        ? String(host.fileUrl(sourcePath) || "") : ""

    // Screenshot and sample state, all in original PNG pixel indices.
    property int natW: 0
    property int natH: 0
    property int pixelX: 0
    property int pixelY: 0
    property bool hasPixel: false
    property real anchorX: 0
    property real anchorY: 0
    property string sampledHex: ""
    property int sampleX: -1
    property int sampleY: -1
    property bool sampleValid: false
    property bool pendingPick: false
    property bool canvasReady: false
    property var pixelCache: null
    property string zone: "canvas"
    property int historyFocus: 0

    readonly property bool failed: !sourcePath || !host || !imageUrl || shot.status === Image.Error
    readonly property bool ready: !failed && shot.status === Image.Ready && natW > 0 && natH > 0
    readonly property var entries: PixelColors.cleanHistory(history)
    readonly property bool hasHistory: entries.length > 0
    readonly property string currentFormat: PixelColors.normalizeFormat(format)
    readonly property string currentHex: sampleValid ? sampledHex : ""
    readonly property string currentText: currentHex ? PixelColors.formatColor(currentHex, currentFormat) : "—"
    readonly property var geometry: PixelColors.layout(width, height, natW, natH)
    readonly property var view: geometry.view
    readonly property var loupeGeom: geometry.loupe
    readonly property real u: geometry.u
    readonly property var loupePos: PixelColors.loupePosition(anchorX, anchorY,
        loupeGeom.w, loupeGeom.h, geometry.stage, loupeGeom.offset, loupeGeom.offset)
    readonly property string statusText: {
        if (root.failed) return I18n.t("Não foi possível abrir a captura.")
        if (!root.ready) return I18n.t("Carregando imagem…")
        var text = root.natW + " × " + root.natH + " px"
        if (root.hasPixel) text += "  ·  " + root.pixelX + ", " + root.pixelY + " px"
        return text
    }
    readonly property var formatModel: [
        {id: "hex", label: "HEX"},
        {id: "rgb", label: "RGB"},
        {id: "hsl", label: "HSL"}
    ]

    DesktopSurface {
        id: skin
        theme: root.theme
        name: root.prefs && root.prefs.controlsTheme ? root.prefs.controlsTheme : "material"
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
    readonly property color backdrop: skin.dark
        ? Qt.tint("#0b0c11", Qt.alpha(ink, .07)) : Qt.darker(skin.bg, 1.16)
    readonly property string family: style.family || "Noto Sans"
    readonly property int corner: material ? Math.min(26, theme ? theme.curve : 18) : skin.curve
    readonly property int btnRadius: material ? 18 : skin.buttonRadius
    readonly property int animMs: prefs && prefs.millis ? prefs.millis(130) : 0

    // ---- sampling and history ---------------------------------------------

    function cachedHex(x: int, y: int): string {
        const cache = root.pixelCache
        if (!cache || x < cache.x || y < cache.y || x >= cache.x + cache.w || y >= cache.y + cache.h)
            return ""
        return PixelColors.hexFromImageData(cache.data, x - cache.x, y - cache.y,
            cache.w, cache.h, cache.dw, cache.dh)
    }

    function applySample(hex: string): void {
        if (!hex) return
        root.sampledHex = hex
        root.sampleX = root.pixelX
        root.sampleY = root.pixelY
        root.sampleValid = true
    }

    function updateSampleFromCache(): void {
        if (!root.hasPixel) return
        const hex = root.cachedHex(root.pixelX, root.pixelY)
        if (hex) root.applySample(hex)
        else {
            root.sampledHex = ""
            root.sampleValid = false
        }
        if (root.pendingPick) Qt.callLater(root.flushPick)
    }

    function setPixel(x: int, y: int): void {
        if (root.natW < 1 || root.natH < 1) return
        const nx = PixelColors.clamp(Math.round(x), 0, root.natW - 1)
        const ny = PixelColors.clamp(Math.round(y), 0, root.natH - 1)
        if (!root.hasPixel || nx !== root.pixelX || ny !== root.pixelY) {
            root.pendingPick = false
            root.hasPixel = true
            root.pixelX = nx
            root.pixelY = ny
            const hex = root.cachedHex(nx, ny)
            if (hex) root.applySample(hex)
            else {
                root.sampledHex = ""
                root.sampleX = -1
                root.sampleY = -1
                root.sampleValid = false
            }
            loupe.requestPaint()
        }
    }

    function pointerAt(lx: real, ly: real): void {
        if (!root.ready) return
        const p = PixelColors.pixelAt(lx, ly, root.view)
        if (!p) return
        root.anchorX = lx
        root.anchorY = ly
        if (!root.hasPixel || p.x !== root.pixelX || p.y !== root.pixelY)
            root.setPixel(p.x, p.y)
    }

    function startSample(): void {
        if (root.natW < 1 || root.natH < 1) return
        root.pixelX = Math.floor(root.natW / 2)
        root.pixelY = Math.floor(root.natH / 2)
        root.hasPixel = true
        root.sampledHex = ""
        root.sampleX = root.pixelX
        root.sampleY = root.pixelY
        root.sampleValid = false
        root.pendingPick = false
        const center = PixelColors.pixelCenter(root.view, root.pixelX, root.pixelY)
        root.anchorX = center.x
        root.anchorY = center.y
        if (root.ready) loupe.requestPaint()
    }

    function resetImage(): void {
        root.natW = 0
        root.natH = 0
        root.hasPixel = false
        root.sampledHex = ""
        root.sampleX = -1
        root.sampleY = -1
        root.sampleValid = false
        root.pendingPick = false
        root.canvasReady = false
        root.pixelCache = null
        root.zone = "canvas"
        root.historyFocus = 0
    }

    function reloadCanvas(): void {
        root.canvasReady = false
        root.pixelCache = null
        if (!root.imageUrl) return
        if (loupe.isImageLoaded(root.imageUrl)) {
            root.canvasReady = true
            loupe.requestPaint()
            return
        }
        if (!loupe.isImageLoading(root.imageUrl)) loupe.loadImage(root.imageUrl)
    }

    function flushPick(): void {
        if (!root.pendingPick) return
        if (!root.sampleValid || root.sampleX !== root.pixelX || root.sampleY !== root.pixelY) {
            root.pendingPick = false
            return
        }
        root.pendingPick = false
        root.emitPick()
    }

    function emitPick(): string {
        const hex = root.currentHex
        if (!hex) return ""
        const text = PixelColors.formatColor(hex, root.currentFormat)
        root.picked(hex, text)
        return text
    }

    function confirm(): void {
        if (!root.ready || !root.hasPixel) return
        const hex = root.cachedHex(root.pixelX, root.pixelY)
        if (hex) {
            root.applySample(hex)
            root.emitPick()
            return
        }
        root.pendingPick = true
        if (root.canvasReady) loupe.requestPaint()
    }

    function cancel(): void {
        root.pendingPick = false
        root.cancelled()
    }

    function chooseFormat(value: string): void {
        root.format = PixelColors.normalizeFormat(value)
    }

    function pickHistory(index: int): bool {
        const list = root.entries
        if (index < 0 || index >= list.length) return false
        const hex = list[index]
        root.picked(hex, PixelColors.formatColor(hex, root.currentFormat))
        return true
    }

    function copyPrevious(): bool {
        const hex = PixelColors.previousColor(root.entries)
        if (!hex) return false
        root.picked(hex, PixelColors.formatColor(hex, root.currentFormat))
        return true
    }

    function move(dx: int, dy: int, fast: bool): void {
        if (!root.ready || !root.hasPixel) return
        const next = PixelColors.movePixel(root.pixelX, root.pixelY, dx, dy, root.natW, root.natH, fast)
        root.setPixel(next.x, next.y)
        const center = PixelColors.pixelCenter(root.view, root.pixelX, root.pixelY)
        root.anchorX = center.x
        root.anchorY = center.y
    }

    // ---- keyboard and focus zones -----------------------------------------

    function zones(): var {
        const list = ["canvas", "format-hex", "format-rgb", "format-hsl"]
        if (root.hasHistory) {
            list.push("copy")
            list.push("history")
        }
        return list
    }

    function cycleZone(direction: int): void {
        const list = root.zones()
        const at = list.indexOf(root.zone)
        const next = ((at < 0 ? 0 : at) + direction + list.length) % list.length
        root.zone = list[next]
        if (root.zone === "history")
            root.historyFocus = Math.max(0, Math.min(root.entries.length - 1, root.historyFocus))
    }

    function stepHistory(direction: int): void {
        const n = root.entries.length
        if (!n) return
        root.historyFocus = ((root.historyFocus + direction) % n + n) % n
    }

    function activate(): void {
        if (root.zone === "format-hex") { root.chooseFormat("hex"); root.zone = "canvas"; return }
        if (root.zone === "format-rgb") { root.chooseFormat("rgb"); root.zone = "canvas"; return }
        if (root.zone === "format-hsl") { root.chooseFormat("hsl"); root.zone = "canvas"; return }
        if (root.zone === "copy") { root.copyPrevious(); root.zone = "canvas"; return }
        if (root.zone === "history") { root.pickHistory(root.historyFocus); return }
        root.confirm()
    }

    function key(event: var): bool {
        if (!event) return false
        const k = event.key
        const mods = event.modifiers || 0
        const shift = (mods & Qt.ShiftModifier) !== 0
        const ctrl = (mods & (Qt.ControlModifier | Qt.MetaModifier)) !== 0
        const alt = (mods & Qt.AltModifier) !== 0
        if (k === Qt.Key_Escape || k === Qt.Key_Back) { root.cancel(); return true }
        if (k === Qt.Key_Return || k === Qt.Key_Enter) { root.activate(); return true }
        if (k === Qt.Key_Tab || k === Qt.Key_Backtab) {
            root.cycleZone((k === Qt.Key_Backtab || shift) ? -1 : 1)
            return true
        }
        if (k === Qt.Key_Space) {
            if (root.zone === "canvas") root.confirm()
            else root.activate()
            return true
        }
        if (ctrl) {
            if (k === Qt.Key_C) { root.copyPrevious(); return true }
            return false
        }
        if (alt) return false
        if (root.zone === "history" && root.hasHistory &&
                (k === Qt.Key_Left || k === Qt.Key_Right)) {
            root.stepHistory(k === Qt.Key_Left ? -1 : 1)
            return true
        }
        if (k === Qt.Key_Left || k === Qt.Key_Right || k === Qt.Key_Up || k === Qt.Key_Down) {
            if (root.zone !== "canvas") root.zone = "canvas"
            const dx = k === Qt.Key_Left ? -1 : k === Qt.Key_Right ? 1 : 0
            const dy = k === Qt.Key_Up ? -1 : k === Qt.Key_Down ? 1 : 0
            root.move(dx, dy, shift)
            return true
        }
        if (k === Qt.Key_1) { root.chooseFormat("hex"); return true }
        if (k === Qt.Key_2) { root.chooseFormat("rgb"); return true }
        if (k === Qt.Key_3) { root.chooseFormat("hsl"); return true }
        if (k === Qt.Key_H) {
            if (!root.hasHistory) return false
            root.zone = "history"
            root.historyFocus = Math.max(0, Math.min(root.entries.length - 1, root.historyFocus))
            return true
        }
        if (k === Qt.Key_C) {
            if (!root.hasHistory) return false
            root.copyPrevious()
            return true
        }
        return false
    }

    function enter(): void {
        root.forceActiveFocus()
    }

    // ---- loupe painting (real pixels, nearest neighbour) --------------------

    function paintLoupe(ctx: var): void {
        if (!ctx) return
        ctx.reset()
        if (!root.ready || !root.hasPixel || !root.canvasReady || !root.imageUrl) {
            root.pixelCache = null
            return
        }
        const grid = root.loupeGeom.grid
        const cell = root.loupeGeom.cell
        const roi = PixelColors.loupeRoi(root.pixelX, root.pixelY, root.natW, root.natH, grid)
        if (!roi.valid || cell <= 0) return

        // 1:1 ROI drawn first so getImageData() reads exact source pixels.
        ctx.save()
        ctx.imageSmoothingEnabled = false
        var data = null
        var dataW = roi.w
        var dataH = roi.h
        try {
            ctx.drawImage(root.imageUrl, roi.x, roi.y, roi.w, roi.h, 0, 0, roi.w, roi.h)
            const img = ctx.getImageData(0, 0, roi.w, roi.h)
            if (img && img.data) {
                data = img.data
                if (img.width > 0 && img.height > 0) {
                    dataW = img.width
                    dataH = img.height
                }
            }
        } catch (e) {
            data = null
        }
        ctx.restore()
        ctx.reset()
        ctx.imageSmoothingEnabled = false

        // Crisp pixel cells (no filtering): read colours from the ROI buffer.
        for (var r = 0; r < grid; r++) {
            for (var c = 0; c < grid; c++) {
                const sx = c - roi.col
                const sy = r - roi.row
                const inside = sx >= 0 && sy >= 0 && sx < roi.w && sy < roi.h
                if (inside && data) {
                    const p = PixelColors.pixelFromRgba(data,
                        PixelColors.sampleOffset(sx, sy, roi.w, roi.h, dataW, dataH))
                    ctx.fillStyle = p ? ("rgba(" + p.r + "," + p.g + "," + p.b + "," + (p.a / 255) + ")") : "#2a2d3a"
                } else if (inside) {
                    ctx.fillStyle = "#2a2d3a"
                } else {
                    ctx.fillStyle = ((c + r) % 2 === 0) ? "#15161d" : "#1d1f29"
                }
                ctx.fillRect(c * cell, r * cell, cell, cell)
            }
        }
        if (data) {
            root.pixelCache = {x: roi.x, y: roi.y, w: roi.w, h: roi.h, dw: dataW, dh: dataH, data: data}
        } else {
            // Fallback when getImageData() is unavailable: nearest-neighbour blit.
            try {
                ctx.drawImage(root.imageUrl, roi.x, roi.y, roi.w, roi.h,
                    roi.col * cell, roi.row * cell, roi.w * cell, roi.h * cell)
            } catch (e2) {}
            root.pixelCache = null
        }

        // Centre sample: dark outer stroke + white inner stroke.
        const half = roi.half
        const cx = half * cell
        const cy = half * cell
        ctx.lineJoin = "miter"
        const darkW = Math.max(2, Math.round(cell * 0.28))
        ctx.strokeStyle = "rgba(0, 0, 0, 0.82)"
        ctx.lineWidth = darkW
        ctx.strokeRect(cx - darkW / 2, cy - darkW / 2, cell + darkW, cell + darkW)
        const lightW = Math.max(1, Math.round(cell * 0.12))
        ctx.strokeStyle = "#ffffff"
        ctx.lineWidth = lightW
        ctx.strokeRect(cx - lightW / 2, cy - lightW / 2, cell + lightW, cell + lightW)
        ctx.strokeStyle = "rgba(0, 0, 0, 0.55)"
        ctx.lineWidth = 1
        const total = grid * cell
        ctx.strokeRect(0.5, 0.5, total - 1, total - 1)

        if (data) root.updateSampleFromCache()
        else if (root.pendingPick) Qt.callLater(root.flushPick)
    }

    // ---- inline components -------------------------------------------------

    component PickerButton: Controls.AbstractButton {
        id: pbtn
        property string glyph: ""
        property bool primary: false
        property string tip: ""
        property string zone: ""
        hoverEnabled: true
        focusPolicy: Qt.NoFocus
        implicitHeight: Math.round(34 * root.u)
        implicitWidth: Math.max(implicitHeight, body.implicitWidth + Math.round(24 * root.u))
        opacity: enabled ? 1 : .46
        Accessible.name: pbtn.tip.length > 0 ? pbtn.tip : pbtn.text
        background: Rectangle {
            radius: root.material ? height / 2 : root.btnRadius
            color: !pbtn.enabled ? Qt.alpha(pbtn.primary ? root.accent : root.ink, .14)
                : pbtn.primary ? (pbtn.pressed ? Qt.darker(root.accent, 1.12) : root.accent)
                : (pbtn.zone.length > 0 && root.zone === pbtn.zone) ? Qt.alpha(root.accent, .20)
                : pbtn.hovered ? root.toolHover : "transparent"
            border.width: (pbtn.zone.length > 0 && root.zone === pbtn.zone) ? 2 : (pbtn.primary ? 0 : 1)
            border.color: (pbtn.zone.length > 0 && root.zone === pbtn.zone) ? root.accent : root.borderLine
            Behavior on color { ColorAnimation { duration: root.animMs } }
        }
        contentItem: Item {
            Row {
                id: body
                anchors.centerIn: parent
                spacing: Math.round(6 * root.u)
                Text {
                    visible: pbtn.glyph.length > 0
                    text: pbtn.glyph
                    font.family: root.symbolFamily
                    font.pixelSize: Math.round(17 * root.u)
                    font.features: ({"liga": 1})
                    color: pbtn.primary ? root.onAccent : root.ink
                    anchors.verticalCenter: parent.verticalCenter
                }
                Text {
                    visible: pbtn.text.length > 0
                    text: pbtn.text
                    font.family: root.family
                    font.pixelSize: Math.max(8, Math.round(skin.textSize * .9 * root.u))
                    font.weight: 600
                    font.variableAxes: ({"wght": 600})
                    color: pbtn.primary ? root.onAccent : root.ink
                    anchors.verticalCenter: parent.verticalCenter
                    textFormat: Text.PlainText
                }
            }
        }
        Controls.ToolTip.visible: pbtn.hovered && pbtn.tip.length > 0
        Controls.ToolTip.text: pbtn.tip
        Controls.ToolTip.delay: 480
    }

    // ---- backdrop and screenshot -------------------------------------------

    Rectangle {
        anchors.fill: parent
        color: root.backdrop
    }
    MouseArea {
        anchors.fill: parent
        onClicked: root.forceActiveFocus()
    }

    Rectangle {
        visible: root.ready
        x: root.view.x - root.geometry.border
        y: root.view.y - root.geometry.border + Math.round(4 * root.u)
        width: root.view.w + root.geometry.border * 2
        height: root.view.h + root.geometry.border * 2
        radius: Math.round(4 * root.u)
        color: "#38000000"
    }
    Image {
        id: shot
        objectName: "color-image"
        x: root.view.x
        y: root.view.y
        width: root.ready ? root.view.w : 1
        height: root.ready ? root.view.h : 1
        visible: root.ready
        source: root.imageUrl
        asynchronous: false
        cache: false
        smooth: true
        mipmap: true
        fillMode: Image.Stretch
        Accessible.ignored: true
        onStatusChanged: {
            if (status === Image.Ready) {
                root.natW = Math.round(implicitWidth)
                root.natH = Math.round(implicitHeight)
                if (root.natW > 0 && root.natH > 0) root.startSample()
                root.reloadCanvas()
            } else if (status === Image.Error) {
                root.natW = 0
                root.natH = 0
                root.hasPixel = false
                root.sampleValid = false
                root.sampledHex = ""
            }
        }
    }
    Rectangle {
        visible: root.ready
        x: root.view.x - root.geometry.border
        y: root.view.y - root.geometry.border
        width: root.view.w + root.geometry.border * 2
        height: root.view.h + root.geometry.border * 2
        radius: Math.round(2 * root.u)
        color: "transparent"
        border.width: root.geometry.border
        border.color: root.material ? Qt.alpha(root.ink, .30) : root.borderLine
    }

    // Crosshair and sample box over the selected real pixel.
    Item {
        id: marker
        objectName: "pixel-marker"
        enabled: false
        visible: root.ready && root.hasPixel
        readonly property var center: PixelColors.pixelCenter(root.view, root.pixelX, root.pixelY)
        readonly property real cellSize: Math.max(
            root.natW > 0 ? root.view.w / root.natW : 1,
            root.natH > 0 ? root.view.h / root.natH : 1)
        Rectangle {
            x: marker.center.x - width / 2
            y: root.view.y
            width: Math.max(2, Math.round(3 * root.u))
            height: root.view.h
            color: "#4d000000"
        }
        Rectangle {
            x: marker.center.x - width / 2
            y: root.view.y
            width: Math.max(1, Math.round(1 * root.u))
            height: root.view.h
            color: "#ccffffff"
        }
        Rectangle {
            x: root.view.x
            y: marker.center.y - height / 2
            width: root.view.w
            height: Math.max(2, Math.round(3 * root.u))
            color: "#4d000000"
        }
        Rectangle {
            x: root.view.x
            y: marker.center.y - height / 2
            width: root.view.w
            height: Math.max(1, Math.round(1 * root.u))
            color: "#ccffffff"
        }
        Rectangle {
            readonly property real box: Math.max(Math.round(10 * root.u), marker.cellSize + Math.round(4 * root.u))
            x: Math.round(marker.center.x - box / 2)
            y: Math.round(marker.center.y - box / 2)
            width: box
            height: box
            radius: Math.round(3 * root.u)
            color: "transparent"
            border.width: Math.max(2, Math.round(2 * root.u))
            border.color: "#dd000000"
            Rectangle {
                anchors.fill: parent
                anchors.margins: Math.max(1, Math.round(root.u))
                radius: Math.max(1, parent.radius - 1)
                color: "transparent"
                border.width: Math.max(1, Math.round(root.u))
                border.color: "#ffffffff"
            }
        }
    }

    MouseArea {
        id: imagePointer
        objectName: "color-image-pointer"
        x: root.view.x
        y: root.view.y
        width: root.ready ? root.view.w : 0
        height: root.ready ? root.view.h : 0
        visible: root.ready
        enabled: root.ready
        acceptedButtons: Qt.LeftButton
        hoverEnabled: true
        preventStealing: true
        cursorShape: Qt.CrossCursor
        Accessible.role: Accessible.Button
        Accessible.name: I18n.t("Imagem da captura")
        Accessible.description: I18n.t("Clique na imagem para copiar a cor.")
        Accessible.onPressAction: root.confirm()
        onPressed: e => {
            root.zone = "canvas"
            root.forceActiveFocus()
            root.pointerAt(e.x + root.view.x, e.y + root.view.y)
        }
        onPositionChanged: e => root.pointerAt(e.x + root.view.x, e.y + root.view.y)
        onClicked: e => {
            root.zone = "canvas"
            root.pointerAt(e.x + root.view.x, e.y + root.view.y)
            root.confirm()
        }
    }

    // ---- loupe -------------------------------------------------------------

    Rectangle {
        visible: loupeCard.visible
        x: loupeCard.x + Math.round(3 * root.u)
        y: loupeCard.y + Math.round(5 * root.u)
        width: loupeCard.width
        height: loupeCard.height
        radius: root.corner
        color: "#33000000"
    }
    Rectangle {
        id: loupeCard
        objectName: "color-loupe"
        enabled: false
        visible: root.ready && root.hasPixel
        x: root.loupePos.x
        y: root.loupePos.y
        width: root.loupeGeom.w
        height: root.loupeGeom.h
        radius: root.corner
        color: Qt.alpha(root.cardBg, .97)
        border.width: 1
        border.color: root.borderLine
        Accessible.role: Accessible.Pane
        Accessible.name: I18n.t("Lupa")
        Accessible.description: root.currentText + " · " + root.pixelX + ", " + root.pixelY
        onVisibleChanged: if (visible) loupe.requestPaint()

        Canvas {
            id: loupe
            objectName: "color-loupe-canvas"
            x: root.loupeGeom.pad
            y: root.loupeGeom.pad
            width: root.loupeGeom.pixels
            height: root.loupeGeom.pixels
            renderStrategy: Canvas.Cooperative
            renderTarget: Canvas.Image
            antialiasing: false
            onImageLoaded: {
                if (root.imageUrl && loupe.isImageLoaded(root.imageUrl)) {
                    root.canvasReady = true
                    loupe.requestPaint()
                }
            }
            onPaint: root.paintLoupe(getContext("2d"))
            onWidthChanged: requestPaint()
            onHeightChanged: requestPaint()
        }
        Rectangle {
            x: loupe.x - 1
            y: loupe.y - 1
            width: loupe.width + 2
            height: loupe.height + 2
            radius: Math.round(2 * root.u)
            color: "transparent"
            border.width: 1
            border.color: Qt.alpha(root.ink, .35)
        }
        Item {
            id: loupeInfo
            x: root.loupeGeom.pad
            y: root.loupeGeom.pad + root.loupeGeom.pixels + root.loupeGeom.gap
            width: root.loupeGeom.pixels
            height: root.loupeGeom.infoH
            Rectangle {
                id: loupeSwatch
                anchors.left: parent.left
                anchors.verticalCenter: parent.verticalCenter
                width: Math.round(root.loupeGeom.infoH * .78)
                height: width
                radius: root.material ? width / 2 : Math.round(width * .28)
                color: root.sampleValid ? root.sampledHex : "transparent"
                border.width: 1
                border.color: Qt.alpha(root.ink, .34)
            }
            Text {
                anchors.left: loupeSwatch.right
                anchors.leftMargin: Math.round(6 * root.u)
                anchors.right: parent.right
                anchors.verticalCenter: parent.verticalCenter
                text: root.currentText
                elide: Text.ElideRight
                font.family: "monospace"
                font.pixelSize: Math.max(8, Math.round(12 * root.u))
                font.weight: 640
                color: root.ink
                textFormat: Text.PlainText
            }
        }
    }
    Connections {
        target: root
        function onPixelXChanged() { loupe.requestPaint() }
        function onPixelYChanged() { loupe.requestPaint() }
        function onNatWChanged() { loupe.requestPaint() }
        function onNatHChanged() { loupe.requestPaint() }
        function onReadyChanged() { if (root.ready) loupe.requestPaint() }
        function onCanvasReadyChanged() { if (root.canvasReady) loupe.requestPaint() }
        function onGeometryChanged() { loupe.requestPaint() }
    }

    // ---- loading / failure state -------------------------------------------

    Column {
        id: statePanel
        objectName: "picker-state"
        visible: !root.ready
        anchors.centerIn: parent
        width: Math.max(0, Math.min(root.width - Math.round(32 * root.u), Math.round(440 * root.u)))
        spacing: Math.round(9 * root.u)
        Accessible.role: Accessible.StaticText
        Accessible.name: root.failed ? I18n.t("Não foi possível abrir a captura.") : I18n.t("Carregando imagem…")
        Rectangle {
            anchors.horizontalCenter: parent.horizontalCenter
            width: Math.round(58 * root.u)
            height: width
            radius: root.material ? width / 2 : root.btnRadius
            color: Qt.alpha(root.failed ? skin.error : root.accent, .16)
            Text {
                anchors.centerIn: parent
                text: root.failed ? "error_outline" : "hourglass_top"
                font.family: root.symbolFamily
                font.pixelSize: Math.round(28 * root.u)
                font.features: ({"liga": 1})
                color: root.failed ? skin.error : root.accent
            }
        }
        Text {
            anchors.horizontalCenter: parent.horizontalCenter
            width: parent.width
            horizontalAlignment: Text.AlignHCenter
            wrapMode: Text.Wrap
            text: root.failed ? I18n.t("Não foi possível abrir a captura.") : I18n.t("Carregando imagem…")
            font.family: root.family
            font.pixelSize: Math.max(11, Math.round(16 * root.u))
            font.weight: 640
            font.variableAxes: ({"wght": 640})
            color: root.ink
            textFormat: Text.PlainText
        }
        Text {
            visible: root.failed
            anchors.horizontalCenter: parent.horizontalCenter
            width: parent.width
            horizontalAlignment: Text.AlignHCenter
            wrapMode: Text.Wrap
            text: I18n.t("Volte e tente capturar de novo.")
            font.family: root.family
            font.pixelSize: Math.max(9, Math.round(13 * root.u))
            color: root.soft
            textFormat: Text.PlainText
        }
        PickerButton {
            visible: root.failed
            anchors.horizontalCenter: parent.horizontalCenter
            glyph: "arrow_back"
            text: I18n.t("Voltar")
            onClicked: root.cancel()
        }
    }

    // ---- header ------------------------------------------------------------

    Rectangle {
        id: header
        objectName: "picker-header"
        x: root.geometry.margin
        y: root.geometry.margin
        width: Math.max(0, root.width - root.geometry.margin * 2)
        height: root.geometry.headerH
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
                text: "colors"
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
                text: I18n.t("Conta-gotas")
                elide: Text.ElideRight
                font.family: root.family
                font.pixelSize: Math.max(10, Math.round(16 * root.u))
                font.weight: 640
                font.variableAxes: ({"wght": 640})
                color: root.ink
                textFormat: Text.PlainText
            }
            Text {
                width: parent.width
                text: root.statusText
                elide: Text.ElideRight
                font.family: root.family
                font.pixelSize: Math.max(8, Math.round(12 * root.u))
                font.weight: 480
                color: root.soft
                textFormat: Text.PlainText
            }
        }
        Row {
            id: actions
            anchors.verticalCenter: parent.verticalCenter
            anchors.right: parent.right
            anchors.rightMargin: Math.round(10 * root.u)
            spacing: Math.round(8 * root.u)
            PickerButton {
                objectName: "picker-cancel"
                glyph: "close"
                text: I18n.t("Cancelar")
                tip: I18n.t("Cancelar")
                onClicked: root.cancel()
            }
            PickerButton {
                objectName: "picker-confirm"
                primary: true
                glyph: "check"
                text: I18n.t("Copiar cor")
                tip: I18n.t("Copiar cor")
                enabled: root.ready && root.hasPixel
                onClicked: root.confirm()
            }
        }
    }

    // ---- footer: format, current colour, previous colour and history -------

    Rectangle {
        id: footer
        objectName: "picker-footer"
        x: root.geometry.margin
        y: root.height - root.geometry.margin - root.geometry.footerH
        width: Math.max(0, root.width - root.geometry.margin * 2)
        height: root.geometry.footerH
        radius: root.corner
        color: Qt.alpha(root.cardBg, .97)
        border.width: 1
        border.color: root.borderLine

        Item {
            id: footerRow
            x: root.geometry.footerPad
            y: root.geometry.footerPad
            width: Math.max(0, footer.width - root.geometry.footerPad * 2)
            height: root.geometry.rowH

            Rectangle {
                id: currentSwatch
                objectName: "current-swatch"
                anchors.left: parent.left
                anchors.verticalCenter: parent.verticalCenter
                width: Math.round(30 * root.u)
                height: width
                radius: root.material ? width / 2 : Math.round(7 * root.u)
                color: root.sampleValid ? root.sampledHex : "transparent"
                border.width: 1
                border.color: Qt.alpha(root.ink, .34)
                Text {
                    anchors.centerIn: parent
                    visible: !root.sampleValid
                    text: "?"
                    font.family: root.family
                    font.pixelSize: Math.round(14 * root.u)
                    color: root.soft
                }
                Accessible.role: Accessible.StaticText
                Accessible.name: I18n.t("Cor selecionada") + ": " + root.currentText
            }

            Row {
                id: formatGroup
                anchors.right: parent.right
                anchors.verticalCenter: parent.verticalCenter
                spacing: Math.round(2 * root.u)
                Repeater {
                    model: root.formatModel
                    delegate: Controls.AbstractButton {
                        id: formatBtn
                        required property var modelData
                        required property int index
                        readonly property string fmtId: String(formatBtn.modelData.id)
                        readonly property bool chosen: root.currentFormat === fmtId
                        readonly property bool focused: root.zone === "format-" + fmtId
                        objectName: "format-" + fmtId
                        width: Math.round(48 * root.u)
                        height: root.geometry.rowH
                        hoverEnabled: true
                        focusPolicy: Qt.NoFocus
                        Accessible.role: Accessible.RadioButton
                        Accessible.name: I18n.t("Formato") + " " + formatBtn.modelData.label
                        Accessible.checkable: true
                        Accessible.checked: chosen
                        Accessible.focused: focused
                        background: Rectangle {
                            radius: root.material ? height / 2 : root.btnRadius
                            color: formatBtn.chosen ? root.accent
                                : formatBtn.hovered || formatBtn.focused ? root.toolHover : "transparent"
                            border.width: formatBtn.focused ? 2 : 0
                            border.color: root.accent
                            Behavior on color { ColorAnimation { duration: root.animMs } }
                        }
                        contentItem: Text {
                            text: formatBtn.modelData.label
                            font.family: root.family
                            font.pixelSize: Math.max(8, Math.round(12 * root.u))
                            font.weight: 650
                            font.variableAxes: ({"wght": 650})
                            color: formatBtn.chosen ? root.onAccent : root.ink
                            horizontalAlignment: Text.AlignHCenter
                            verticalAlignment: Text.AlignVCenter
                            textFormat: Text.PlainText
                        }
                        onClicked: {
                            root.chooseFormat(formatBtn.fmtId)
                            root.forceActiveFocus()
                        }
                        Controls.ToolTip.visible: formatBtn.hovered
                        Controls.ToolTip.text: I18n.t("Formato") + " " + formatBtn.modelData.label
                        Controls.ToolTip.delay: 500
                    }
                }
            }

            PickerButton {
                id: copyPreviousBtn
                objectName: "copy-previous"
                anchors.right: formatGroup.left
                anchors.rightMargin: root.geometry.gap
                anchors.verticalCenter: parent.verticalCenter
                zone: "copy"
                glyph: "content_copy"
                text: I18n.t("Copiar anterior")
                tip: I18n.t("Copiar cor anterior")
                enabled: root.hasHistory
                onClicked: {
                    root.copyPrevious()
                    root.forceActiveFocus()
                }
            }

            Column {
                id: valueBlock
                anchors.left: currentSwatch.right
                anchors.leftMargin: root.geometry.gap
                anchors.right: copyPreviousBtn.left
                anchors.rightMargin: root.geometry.gap
                anchors.verticalCenter: parent.verticalCenter
                spacing: Math.round(1 * root.u)
                Text {
                    objectName: "current-value"
                    width: parent.width
                    text: root.currentText
                    elide: Text.ElideRight
                    font.family: "monospace"
                    font.pixelSize: Math.max(9, Math.round(15 * root.u))
                    font.weight: 640
                    color: root.ink
                    textFormat: Text.PlainText
                    Accessible.role: Accessible.StaticText
                    Accessible.name: I18n.t("Cor selecionada") + ": " + root.currentText
                }
                Text {
                    objectName: "pixel-coords"
                    width: parent.width
                    text: root.hasPixel ? (root.pixelX + ", " + root.pixelY + " px") : "—"
                    elide: Text.ElideRight
                    font.family: root.family
                    font.pixelSize: Math.max(8, Math.round(11 * root.u))
                    font.weight: 500
                    color: root.soft
                    textFormat: Text.PlainText
                    Accessible.role: Accessible.StaticText
                    Accessible.name: I18n.t("Coordenadas do pixel") + ": " + text
                }
            }
        }

        Item {
            id: historyRow
            objectName: "history-row"
            x: root.geometry.footerPad
            y: root.geometry.footerPad + root.geometry.rowH + root.geometry.footerGap
            width: Math.max(0, footer.width - root.geometry.footerPad * 2)
            height: root.geometry.historyH

            Text {
                id: historyLabel
                anchors.left: parent.left
                anchors.verticalCenter: parent.verticalCenter
                text: I18n.t("Histórico de cores")
                font.family: root.family
                font.pixelSize: Math.max(8, Math.round(11 * root.u))
                font.weight: 600
                color: root.soft
                textFormat: Text.PlainText
                Accessible.role: Accessible.StaticText
                Accessible.name: text
            }

            Text {
                id: historyHint
                anchors.right: parent.right
                anchors.verticalCenter: parent.verticalCenter
                visible: root.width >= 1000 && root.hasHistory
                text: I18n.t("Setas movem 1 px · Shift move 10 px") + "  ·  " + I18n.t("Enter copia · Esc cancela")
                font.family: root.family
                font.pixelSize: Math.max(8, Math.round(11 * root.u))
                font.weight: 480
                color: root.soft
                elide: Text.ElideRight
                textFormat: Text.PlainText
            }

            Item {
                id: historyHost
                readonly property int swatchGap: Math.round(5 * root.u)
                readonly property int swatchPx: PixelColors.swatchSize(width, root.entries.length,
                    Math.round(21 * root.u), swatchGap, 10)
                anchors.left: historyLabel.right
                anchors.leftMargin: root.geometry.gap
                anchors.right: historyHint.visible ? historyHint.left : parent.right
                anchors.rightMargin: historyHint.visible ? root.geometry.gap : 0
                anchors.verticalCenter: parent.verticalCenter
                height: parent.height
                clip: true

                Text {
                    visible: !root.hasHistory
                    width: parent.width
                    anchors.left: parent.left
                    anchors.verticalCenter: parent.verticalCenter
                    text: I18n.t("Sem cores no histórico.")
                    elide: Text.ElideRight
                    font.family: root.family
                    font.pixelSize: Math.max(8, Math.round(11.5 * root.u))
                    color: root.soft
                    textFormat: Text.PlainText
                }

                Row {
                    id: swatchRow
                    visible: root.hasHistory
                    anchors.left: parent.left
                    anchors.verticalCenter: parent.verticalCenter
                    spacing: historyHost.swatchGap
                    Repeater {
                        model: root.entries
                        delegate: Controls.AbstractButton {
                            id: swatch
                            required property string modelData
                            required property int index
                            readonly property bool selected: root.zone === "history" && root.historyFocus === index
                            objectName: "history-" + index
                            width: historyHost.swatchPx
                            height: historyHost.swatchPx
                            visible: historyHost.swatchPx > 0
                            hoverEnabled: true
                            focusPolicy: Qt.NoFocus
                            Accessible.role: Accessible.Button
                            Accessible.name: I18n.t("Copiar cor do histórico") + " " + swatch.modelData
                            Accessible.description: swatch.modelData
                            background: Rectangle {
                                radius: root.material ? width / 2 : Math.round(width * .3)
                                color: "transparent"
                                border.width: swatch.selected ? Math.max(2, Math.round(2 * root.u))
                                    : Math.max(1, Math.round(root.u))
                                border.color: swatch.selected ? root.accent : Qt.alpha(root.ink, .38)
                            }
                            contentItem: Rectangle {
                                anchors.centerIn: parent
                                width: Math.max(2, parent.width - (swatch.selected
                                    ? Math.round(7 * root.u) : Math.round(5 * root.u)))
                                height: width
                                radius: root.material ? width / 2 : Math.round(width * .26)
                                color: swatch.modelData
                                border.width: 1
                                border.color: Qt.alpha("#000000", .22)
                            }
                            onClicked: {
                                root.forceActiveFocus()
                                root.pickHistory(swatch.index)
                            }
                            Controls.ToolTip.visible: swatch.hovered
                            Controls.ToolTip.text: I18n.t("Copiar cor do histórico") + " " + swatch.modelData
                            Controls.ToolTip.delay: 480
                        }
                    }
                }
            }
        }
    }

    // ---- lifecycle and keys -------------------------------------------------

    onSourcePathChanged: {
        root.resetImage()
        root.reloadCanvas()
    }
    onImageUrlChanged: root.reloadCanvas()
    onEntriesChanged: {
        if ((root.zone === "history" || root.zone === "copy") && !root.hasHistory)
            root.zone = "canvas"
        if (root.entries.length)
            root.historyFocus = Math.max(0, Math.min(root.entries.length - 1, root.historyFocus))
        else
            root.historyFocus = 0
    }
    Keys.onPressed: event => {
        if (root.key(event)) event.accepted = true
    }
    Component.onCompleted: {
        root.reloadCanvas()
        root.forceActiveFocus()
    }
}
