pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Controls as Controls
import "TrailRules.js" as Rules

// Trilha das Constelações: minijogo original da Ananta. A trilha cresce ao
// colher estrelas e flores de luz num jardim desenhado em Canvas com a paleta
// do DesktopSurface. A lógica pura mora em TrailRules.js e é testada no Node.
// O componente não instala atalhos globais: o hospedeiro chama key(e), enter()
// e pause() e conecta closed()/scoreChangedByUser()/launchRequested().
Item {
    id: root
    objectName: "trail-game"
    required property var tools
    property bool miniature: false
    property int best: 0

    signal scoreChangedByUser(int points)
    signal closed()
    signal launchRequested()

    implicitWidth: root.miniature ? 240 : 880
    implicitHeight: root.miniature ? 200 : 576

    readonly property var prefs: root.tools && root.tools.prefs ? root.tools.prefs : null
    readonly property var host: root.tools && root.tools.host ? root.tools.host : null
    readonly property var guard: root.host && root.host.guard ? root.host.guard : null
    readonly property bool contextBlocked: !root.tools || root.tools.page !== "trail" ||
        root.tools.recording === true ||
        !!(root.guard && (root.guard.locked === true || root.guard.secure === true))
    readonly property bool blocked: root.contextBlocked || !root.visible

    DesktopSurface {
        id: skin
        theme: root.tools.theme
        name: root.prefs && root.prefs.controlsTheme ? root.prefs.controlsTheme : "material"
    }
    readonly property var style: skin.ui
    readonly property var palette: root.tools.theme
    readonly property color ink: root.style.ink
    readonly property color soft: root.style.faint
    readonly property color accent: root.style.accent
    readonly property color accentInk: root.style.accentText
    readonly property color tileBg: skin.material ? Qt.alpha(root.ink, .075) : skin.cardColor
    readonly property color tileBorder: Qt.alpha(root.ink, skin.material ? .10 : .16)
    readonly property int cardRadius: skin.material ? Math.min(28, Math.max(16, root.palette.curve)) : Math.max(10, skin.curve + 2)
    readonly property int tileRadius: skin.material ? 16 : Math.max(6, skin.buttonRadius + 1)
    readonly property int buttonRadius: skin.material ? 18 : skin.buttonRadius
    readonly property int fieldRadius: Math.max(10, root.cardRadius - 6)
    readonly property bool calm: !!(root.prefs && root.prefs.motion === false) || skin.animate === false
    readonly property int animMs: root.calm ? 0 : (skin.animate ? 110 : 0)

    // Cores do jardim derivadas da paleta do tema; o campo é sempre profundo o
    // bastante para as estrelas brilharem, em tema claro ou escuro.
    readonly property color fieldBase: Qt.tint(Qt.darker(skin.bg, skin.dark ? 1.55 : 3.4), Qt.alpha(root.palette.base, .28))
    readonly property color fieldDeep: Qt.darker(root.fieldBase, 1.35)
    readonly property color fieldTop: Qt.tint(root.fieldBase, Qt.alpha(root.palette.secondary, .20))
    readonly property color fieldInk: Qt.tint("#ffffff", Qt.alpha(root.accent, .10))
    readonly property color glowAccent: Qt.tint(root.accent, Qt.rgba(1, 1, 1, skin.dark ? .18 : .30))
    readonly property color glowSecondary: Qt.tint(root.palette.secondary, Qt.rgba(1, 1, 1, .28))
    readonly property color glowTertiary: Qt.tint(root.palette.tertiary, Qt.rgba(1, 1, 1, .26))
    readonly property color colSecondary: Qt.tint(root.palette.secondary, Qt.rgba(1, 1, 1, .38))
    readonly property color colTertiary: Qt.tint(root.palette.tertiary, Qt.rgba(1, 1, 1, .34))
    readonly property color colAccent: Qt.tint(root.accent, Qt.rgba(1, 1, 1, .32))
    readonly property color trailHead: Qt.tint(root.accent, Qt.rgba(1, 1, 1, .44))
    readonly property color trailMid: Qt.tint(root.palette.secondary, Qt.rgba(1, 1, 1, .34))
    readonly property color trailTail: Qt.tint(root.palette.tertiary, Qt.rgba(1, 1, 1, .20))
    readonly property color starCore: Qt.tint(root.accent, Qt.rgba(1, 1, 1, .72))
    readonly property color bloomCore: Qt.tint(root.palette.tertiary, Qt.rgba(1, 1, 1, .46))

    property var game: Rules.create({})
    property bool newRecord: false
    property var lastBurstCell: null
    property real burstProgress: 1
    property real veilPresence: root.game.status !== "playing" ? 1 : 0
    Behavior on veilPresence {
        MotionNumber {
            prefs: root.calm ? ({motion:false}) : root.prefs
            token: "elementMove"
            base: 165
            curveName: root.game.status !== "playing" ? "emphasizedDecel" : "emphasizedAccel"
        }
    }

    readonly property string statusGlyph: root.game.status === "idle" ? "auto_awesome" :
        root.game.status === "paused" ? "pause" :
        root.game.status === "won" ? "star" : "explore"
    readonly property string veilTitle: {
        const status = root.game.status
        if (status === "idle") return I18n.t("Colha as estrelas")
        if (status === "paused") return I18n.t("Pausado")
        if (status === "won") return I18n.t("Jardim completo!")
        return root.game.reason === "wall" ? I18n.t("A trilha tocou a borda") : I18n.t("A trilha se cruzou")
    }
    readonly property string veilText: {
        const status = root.game.status
        if (status === "idle") return I18n.t("A trilha cresce a cada ponto. Evite cruzar seu caminho.")
        if (status === "paused") return I18n.t("A trilha espera por você. Retome quando quiser.")
        if (status === "won") return I18n.t("Você ocupou toda a grade e colheu %1 pontos.", [root.game.score])
        return root.game.score > 0 ?
            I18n.t("Você colheu %1 pontos nesta trilha.", [root.game.score]) :
            I18n.t("Toque em Reiniciar para tentar outra vez.")
    }
    readonly property string borderNote: root.game.borders ?
        I18n.t("Bordas sólidas: tocar a borda encerra a trilha.") :
        I18n.t("Bordas abertas: a trilha atravessa para o lado oposto.")

    // ---- API do hospedeiro -------------------------------------------------

    function pause(): void {
        if (root.miniature) return
        if (root.game.status === "playing") {
            root.game = Rules.pause(root.game)
            root.settleBurst()
        }
    }

    function enter(): void {
        if (root.miniature) return
        root.settleBurst()
        root.newRecord = false
        if (root.game.status !== "idle") root.game = Rules.reset(root.game)
        root.forceActiveFocus()
    }

    function startGame(): void {
        if (root.miniature || root.blocked) return
        if (root.game.status !== "idle") return
        root.newRecord = false
        root.settleBurst()
        root.game = Rules.start(root.game)
    }

    function restartGame(): void {
        if (root.miniature || root.blocked) return
        root.newRecord = false
        root.settleBurst()
        root.game = Rules.restart(root.game)
    }

    function resumeGame(): void {
        if (root.miniature || root.blocked) return
        if (root.game.status === "paused") root.game = Rules.resume(root.game)
    }

    function togglePauseGame(): void {
        if (root.miniature || root.blocked) return
        if (root.game.status === "playing") root.pause()
        else if (root.game.status === "paused") root.resumeGame()
    }

    function primaryAction(): void {
        if (root.miniature) return
        const status = root.game.status
        if (status === "idle") root.startGame()
        else if (status === "playing") root.pause()
        else if (status === "paused") root.resumeGame()
        else root.restartGame()
    }

    // O hospedeiro conecta closed() ao fechamento da camada (como no Notepad).
    function requestClose(): void {
        if (root.miniature) return
        root.pause()
        root.settleBurst()
        root.closed()
    }

    function setSpeed(index: int): void {
        root.game = Rules.setSpeed(root.game, index)
    }

    function setBorders(on: bool): void {
        root.game = Rules.setBorders(root.game, on)
    }

    function settleBurst(): void {
        burstAnim.stop()
        root.burstProgress = 1
        root.lastBurstCell = null
    }

    function steer(name: string): void {
        if (root.game.status === "playing") root.game = Rules.turn(root.game, name)
    }

    function step(): void {
        if (root.miniature || root.blocked) return
        const before = root.game
        if (before.status !== "playing") return
        const next = Rules.tick(before)
        if (next === before) return
        const gained = next.score - before.score
        root.game = next
        if (next.status !== "playing") root.settleBurst()
        if (gained > 0) {
            if (next.score > root.best) {
                root.best = next.score
                root.newRecord = true
                root.scoreChangedByUser(root.best)
            }
            if (before.item && next.status === "playing") {
                root.lastBurstCell = { x: before.item.x, y: before.item.y }
                if (root.calm) root.burstProgress = 1
                else {
                    root.burstProgress = 0
                    burstAnim.restart()
                }
            }
        }
    }

    // Teclas: setas/WASD, Espaço/Enter, P, R, B, 1-3, Esc/Voltar.
    function key(e: var): void {
        if (!e || root.miniature) return
        const k = e.key
        const repeat = e.isAutoRepeat === true

        let direction = ""
        if (k === Qt.Key_Up || k === Qt.Key_W) direction = "up"
        else if (k === Qt.Key_Down || k === Qt.Key_S) direction = "down"
        else if (k === Qt.Key_Left || k === Qt.Key_A) direction = "left"
        else if (k === Qt.Key_Right || k === Qt.Key_D) direction = "right"
        if (direction.length) {
            e.accepted = true
            if (!repeat) root.steer(direction)
            return
        }
        if (k === Qt.Key_Escape || k === Qt.Key_Back) {
            e.accepted = true
            if (!repeat) root.requestClose()
            return
        }
        if (k === Qt.Key_Space || k === Qt.Key_Return || k === Qt.Key_Enter) {
            e.accepted = true
            if (!repeat) root.primaryAction()
            return
        }
        if (k === Qt.Key_P) {
            e.accepted = true
            if (!repeat) root.togglePauseGame()
            return
        }
        if (k === Qt.Key_R) {
            e.accepted = true
            if (!repeat) root.restartGame()
            return
        }
        if (k === Qt.Key_B) {
            e.accepted = true
            if (!repeat) root.setBorders(!root.game.borders)
            return
        }
        if (k === Qt.Key_1 || k === Qt.Key_2 || k === Qt.Key_3) {
            e.accepted = true
            if (!repeat) root.setSpeed(k - Qt.Key_1)
            return
        }
        e.accepted = false
    }

    onBlockedChanged: if (root.blocked) root.pause()
    onVisibleChanged: if (!root.visible) root.pause()
    onMiniatureChanged: if (root.miniature) {
        root.pause()
        root.settleBurst()
    }

    Timer {
        id: ticker
        interval: Rules.interval(root.game)
        repeat: true
        running: !root.miniature && root.game.status === "playing" && !root.blocked
        onTriggered: root.step()
    }

    MotionNumber {
        id: burstAnim
        target: root
        property: "burstProgress"
        from: 0
        to: 1
        prefs: root.calm ? ({motion:false}) : root.prefs
        token: "elementMove"
        base: 380
        curveName: "expressiveFastEffects"
    }

    // ---- Desenho em Canvas ------------------------------------------------

    function paintEmblem(canvas, ctx) {
        const w = canvas.width
        const h = canvas.height
        if (w < 2 || h < 2) return
        const cx = w / 2
        const cy = h / 2
        const r = Math.min(w, h) * .44
        ctx.reset()
        ctx.beginPath()
        ctx.arc(cx, cy, r, 0, Math.PI * 2)
        ctx.fillStyle = Qt.alpha(root.accent, .16)
        ctx.fill()
        ctx.strokeStyle = Qt.alpha(root.accent, .42)
        ctx.lineWidth = 1
        ctx.stroke()
        ctx.beginPath()
        ctx.moveTo(cx - r * .58, cy + r * .28)
        ctx.quadraticCurveTo(cx - r * .22, cy + r * .56, cx + r * .04, cy + r * .06)
        ctx.quadraticCurveTo(cx + r * .26, cy - r * .46, cx + r * .62, cy - r * .28)
        ctx.strokeStyle = root.accent
        ctx.lineWidth = Math.max(1.8, r * .16)
        ctx.lineCap = "round"
        ctx.stroke()
        const dots = [
            [cx - r * .58, cy + r * .28, root.colSecondary, .14],
            [cx + r * .04, cy + r * .06, root.colTertiary, .14],
            [cx + r * .62, cy - r * .28, root.starCore, .20]
        ]
        for (let i = 0; i < dots.length; ++i) {
            const dot = dots[i]
            ctx.beginPath()
            ctx.arc(dot[0], dot[1], Math.max(1.6, r * dot[3]), 0, Math.PI * 2)
            ctx.fillStyle = dot[2]
            ctx.fill()
        }
    }

    function smoothPath(ctx, points) {
        if (!points.length) return
        ctx.beginPath()
        ctx.moveTo(points[0].x, points[0].y)
        if (points.length === 1) {
            ctx.lineTo(points[0].x + .01, points[0].y)
            return
        }
        if (points.length === 2) {
            ctx.lineTo(points[1].x, points[1].y)
            return
        }
        for (let i = 1; i < points.length - 1; ++i) {
            const point = points[i]
            const next = points[i + 1]
            ctx.quadraticCurveTo(point.x, point.y, (point.x + next.x) / 2, (point.y + next.y) / 2)
        }
        const last = points[points.length - 1]
        ctx.lineTo(last.x, last.y)
    }

    // Quebra a trilha em trechos contíguos: com bordas abertas, o salto de uma
    // borda à outra não deve virar uma linha atravessando o jardim.
    function trailRuns(trail) {
        const runs = []
        let run = []
        for (let i = 0; i < trail.length; ++i) {
            const cell = trail[i]
            if (run.length) {
                const previous = run[run.length - 1]
                const dx = Math.abs(cell.x - previous.x)
                const dy = Math.abs(cell.y - previous.y)
                if (!((dx === 1 && dy === 0) || (dx === 0 && dy === 1))) {
                    runs.push(run)
                    run = []
                }
            }
            run.push(cell)
        }
        if (run.length) runs.push(run)
        return runs
    }

    function drawTrailRun(ctx, points, cell, calm) {
        if (!points.length) return
        let gradient = root.colAccent
        if (points.length > 1) {
            gradient = ctx.createLinearGradient(points[0].x, points[0].y, points[points.length - 1].x, points[points.length - 1].y)
            gradient.addColorStop(0, root.trailHead)
            gradient.addColorStop(.52, root.trailMid)
            gradient.addColorStop(1, root.trailTail)
        }
        ctx.save()
        ctx.lineCap = "round"
        ctx.lineJoin = "round"
        if (points.length > 1) {
            if (!calm) {
                ctx.globalAlpha = .16
                ctx.strokeStyle = root.glowAccent
                ctx.lineWidth = cell * 1.16
                smoothPath(ctx, points)
                ctx.stroke()
                ctx.globalAlpha = .24
                ctx.strokeStyle = root.glowSecondary
                ctx.lineWidth = cell * .72
                smoothPath(ctx, points)
                ctx.stroke()
            }
            ctx.globalAlpha = 1
            ctx.strokeStyle = gradient
            ctx.lineWidth = cell * (calm ? .34 : .40)
            smoothPath(ctx, points)
            ctx.stroke()
            ctx.strokeStyle = Qt.alpha(root.fieldInk, calm ? .42 : .60)
            ctx.lineWidth = Math.max(1.2, cell * .12)
            smoothPath(ctx, points)
            ctx.stroke()
        }
        const dot = Math.max(1.3, cell * (calm ? .17 : .155))
        for (let i = 0; i < points.length; ++i) {
            ctx.beginPath()
            ctx.arc(points[i].x, points[i].y, dot, 0, Math.PI * 2)
            ctx.fillStyle = i === 0 ? root.trailHead : root.trailMid
            ctx.globalAlpha = i === 0 ? 1 : .82
            ctx.fill()
        }
        ctx.restore()
    }

    function drawHead(ctx, x, y, cell, calm, pulse) {
        ctx.save()
        const reach = cell * 1.6
        const halo = ctx.createRadialGradient(x, y, 0, x, y, reach)
        halo.addColorStop(0, Qt.alpha(root.glowAccent, calm ? .45 : .62))
        halo.addColorStop(.42, Qt.alpha(root.glowAccent, calm ? .14 : .24))
        halo.addColorStop(1, Qt.alpha(root.glowAccent, 0))
        ctx.fillStyle = halo
        ctx.beginPath()
        ctx.arc(x, y, reach, 0, Math.PI * 2)
        ctx.fill()
        if (!calm) {
            ctx.beginPath()
            ctx.arc(x, y, cell * (.56 + pulse * .22), 0, Math.PI * 2)
            ctx.strokeStyle = Qt.alpha(root.fieldInk, .32 - pulse * .16)
            ctx.lineWidth = Math.max(1, cell * .06)
            ctx.stroke()
        }
        ctx.strokeStyle = Qt.alpha(root.starCore, calm ? .55 : .78)
        ctx.lineWidth = Math.max(1, cell * .07)
        ctx.lineCap = "round"
        const spin = calm ? 0 : pulse * .5
        for (let i = 0; i < 4; ++i) {
            const angle = spin + i * Math.PI / 2 + Math.PI / 4
            const inner = cell * .46
            const outer = cell * (calm ? .58 : .66)
            ctx.beginPath()
            ctx.moveTo(x + Math.cos(angle) * inner, y + Math.sin(angle) * inner)
            ctx.lineTo(x + Math.cos(angle) * outer, y + Math.sin(angle) * outer)
            ctx.stroke()
        }
        ctx.beginPath()
        ctx.arc(x, y, cell * .35, 0, Math.PI * 2)
        ctx.fillStyle = root.trailHead
        ctx.fill()
        ctx.beginPath()
        ctx.arc(x - cell * .04, y - cell * .04, cell * .17, 0, Math.PI * 2)
        ctx.fillStyle = root.fieldInk
        ctx.fill()
        ctx.restore()
    }

    function drawStar(ctx, x, y, r, calm, phase) {
        ctx.save()
        const halo = ctx.createRadialGradient(x, y, 0, x, y, r * 3.2)
        halo.addColorStop(0, Qt.alpha(root.glowAccent, calm ? .40 : .56))
        halo.addColorStop(.5, Qt.alpha(root.glowAccent, calm ? .10 : .16))
        halo.addColorStop(1, Qt.alpha(root.glowAccent, 0))
        ctx.fillStyle = halo
        ctx.beginPath()
        ctx.arc(x, y, r * 3.2, 0, Math.PI * 2)
        ctx.fill()
        const beat = calm ? 0 : Math.sin(phase)
        if (!calm) {
            ctx.beginPath()
            ctx.arc(x, y, r * (1.95 + beat * .18), 0, Math.PI * 2)
            ctx.strokeStyle = Qt.alpha(root.glowAccent, .26 - beat * .08)
            ctx.lineWidth = Math.max(1, r * .11)
            ctx.stroke()
        }
        ctx.beginPath()
        for (let i = 0; i < 8; ++i) {
            const angle = -Math.PI / 2 + i * Math.PI / 4
            const radius = i % 2 === 0 ? r * 1.5 : r * .48
            const px = x + Math.cos(angle) * radius
            const py = y + Math.sin(angle) * radius
            if (i === 0) ctx.moveTo(px, py)
            else ctx.lineTo(px, py)
        }
        ctx.closePath()
        ctx.fillStyle = root.starCore
        ctx.fill()
        ctx.beginPath()
        ctx.arc(x, y, r * .36, 0, Math.PI * 2)
        ctx.fillStyle = root.fieldInk
        ctx.fill()
        ctx.restore()
    }

    function drawBloom(ctx, x, y, r, calm, phase) {
        ctx.save()
        const halo = ctx.createRadialGradient(x, y, 0, x, y, r * 3.5)
        halo.addColorStop(0, Qt.alpha(root.glowTertiary, calm ? .42 : .58))
        halo.addColorStop(.5, Qt.alpha(root.glowTertiary, calm ? .10 : .16))
        halo.addColorStop(1, Qt.alpha(root.glowTertiary, 0))
        ctx.fillStyle = halo
        ctx.beginPath()
        ctx.arc(x, y, r * 3.5, 0, Math.PI * 2)
        ctx.fill()
        const turn = phase * .35
        for (let i = 0; i < 5; ++i) {
            const angle = turn + i * Math.PI * 2 / 5
            const px = x + Math.cos(angle) * r * .74
            const py = y + Math.sin(angle) * r * .74
            ctx.beginPath()
            ctx.arc(px, py, r * .58, 0, Math.PI * 2)
            ctx.fillStyle = Qt.alpha(root.bloomCore, .94)
            ctx.fill()
        }
        ctx.beginPath()
        ctx.arc(x, y, r * .50, 0, Math.PI * 2)
        ctx.fillStyle = root.starCore
        ctx.fill()
        ctx.beginPath()
        ctx.arc(x, y, r * .22, 0, Math.PI * 2)
        ctx.fillStyle = root.fieldDeep
        ctx.fill()
        ctx.restore()
    }

    function drawItem(ctx, item, x, y, cell, calm, twinkle) {
        if (!item) return
        if (item.kind === "bloom") {
            drawBloom(ctx, x, y, cell * .50, calm, calm ? 0 : twinkle * .12 + item.x * .5)
        } else {
            const phase = calm ? 0 : twinkle * .95 + item.x * 1.3 + item.y * .7
            drawStar(ctx, x, y, cell * .50, calm, phase)
        }
    }

    function paintGarden(canvas, ctx) {
        const w = canvas.width
        const h = canvas.height
        if (w < 2 || h < 2) return
        const preview = canvas.preview === true
        const compact = canvas.compact === true
        const calm = root.calm || preview
        const state = canvas.game
        const cols = !preview && state ? state.cols : 15
        const rows = !preview && state ? state.rows : 11
        const cw = w / cols
        const ch = h / rows
        const cell = Math.min(cw, ch)
        const px = x => (x + .5) * cw
        const py = y => (y + .5) * ch
        ctx.reset()

        const bg = ctx.createLinearGradient(0, 0, w * .88, h)
        bg.addColorStop(0, root.fieldTop)
        bg.addColorStop(1, root.fieldDeep)
        ctx.fillStyle = bg
        ctx.fillRect(0, 0, w, h)

        let wash = ctx.createRadialGradient(w * .18, h * .10, 0, w * .18, h * .10, Math.max(w, h) * .72)
        wash.addColorStop(0, Qt.alpha(root.glowAccent, .30))
        wash.addColorStop(1, Qt.alpha(root.glowAccent, 0))
        ctx.fillStyle = wash
        ctx.fillRect(0, 0, w, h)
        wash = ctx.createRadialGradient(w * .94, h * .94, 0, w * .94, h * .94, Math.max(w, h) * .64)
        wash.addColorStop(0, Qt.alpha(root.glowSecondary, .26))
        wash.addColorStop(1, Qt.alpha(root.glowSecondary, 0))
        ctx.fillStyle = wash
        ctx.fillRect(0, 0, w, h)

        ctx.save()
        ctx.strokeStyle = Qt.alpha(root.fieldInk, .055)
        ctx.lineWidth = 1
        const ringBase = Math.min(w, h)
        for (let ring = 0; ring < 3; ++ring) {
            ctx.beginPath()
            ctx.arc(w * .80, h * .18, ringBase * (.30 + ring * .17), 0, Math.PI * 2)
            ctx.stroke()
        }
        ctx.restore()

        // Estrelas e constelações de fundo determinísticas (sem relógio).
        let seed = 20261215
        const rand = () => {
            seed = (seed * 1664525 + 1013904223) % 4294967296
            return seed / 4294967296
        }
        const twinkle = calm ? 0 : (canvas.twinkle || 0)
        const starCount = compact ? 16 : 38
        const stars = []
        for (let i = 0; i < starCount; ++i) {
            const x = rand() * w
            const y = rand() * h
            const radius = (compact ? .55 : .85) + rand() * (compact ? 1.0 : 1.5)
            const pick = Math.floor(rand() * 4)
            const tone = pick === 0 ? root.fieldInk : pick === 1 ? root.colSecondary : pick === 2 ? root.colTertiary : root.colAccent
            const alpha = .28 + rand() * .42
            const phase = rand() * Math.PI * 2
            stars.push({ x: x, y: y, r: radius, tone: tone, alpha: alpha, phase: phase })
        }
        ctx.save()
        ctx.lineWidth = 1
        const links = compact ? 5 : 10
        for (let i = 0; i < links; ++i) {
            const a = stars[(i * 2) % stars.length]
            const b = stars[(i * 2 + 1) % stars.length]
            if (!a || !b) continue
            const dx = b.x - a.x
            const dy = b.y - a.y
            if (Math.sqrt(dx * dx + dy * dy) > Math.min(w, h) * .46) continue
            ctx.beginPath()
            ctx.moveTo(a.x, a.y)
            ctx.quadraticCurveTo((a.x + b.x) / 2 + dy * .16, (a.y + b.y) / 2 - dx * .16, b.x, b.y)
            ctx.strokeStyle = Qt.alpha(root.colSecondary, .20)
            ctx.stroke()
        }
        ctx.restore()
        for (let i = 0; i < stars.length; ++i) {
            const star = stars[i]
            const beat = calm ? 1 : .72 + .28 * Math.sin(twinkle * .85 + star.phase)
            ctx.beginPath()
            ctx.arc(star.x, star.y, star.r * (calm ? 1 : .86 + .14 * beat), 0, Math.PI * 2)
            ctx.fillStyle = Qt.alpha(star.tone, star.alpha * beat)
            ctx.fill()
        }

        if (!preview) {
            ctx.save()
            ctx.fillStyle = Qt.alpha(root.fieldInk, .075)
            const dot = Math.max(.7, cell * .035)
            for (let y = 0; y < rows; ++y) {
                for (let x = 0; x < cols; ++x) {
                    ctx.beginPath()
                    ctx.arc(px(x), py(y), dot, 0, Math.PI * 2)
                    ctx.fill()
                }
            }
            ctx.restore()
        }

        if (preview) {
            const route = [
                [2.1, 8.5], [3.3, 7.6], [4.6, 7.2], [5.8, 6.2], [7.0, 5.2],
                [8.2, 4.8], [9.4, 5.2], [10.6, 6.4], [11.8, 6.9], [13.0, 6.2], [14.0, 4.8]
            ]
            const points = []
            for (let i = 0; i < route.length; ++i) points.push({ x: px(route[i][0]), y: py(route[i][1]) })
            drawTrailRun(ctx, points, cell, true)
            const starSize = cell * (compact ? .46 : .50)
            drawStar(ctx, px(11.8), py(2.1), starSize, true, 0)
            drawBloom(ctx, px(2.2), py(3.3), cell * (compact ? .46 : .48), true, 0)
            drawStar(ctx, px(7.1), py(9.5), starSize * .78, true, 0)
            drawStar(ctx, px(13.3), py(8.9), starSize * .58, true, 0)
            drawHead(ctx, points[0].x, points[0].y, cell, true, 0)
        } else if (state) {
            const runs = trailRuns(state.trail)
            for (let r = 0; r < runs.length; ++r) {
                const points = []
                for (let i = 0; i < runs[r].length; ++i) points.push({ x: px(runs[r][i].x), y: py(runs[r][i].y) })
                drawTrailRun(ctx, points, cell, calm)
            }
            if (state.item) drawItem(ctx, state.item, px(state.item.x), py(state.item.y), cell, calm, twinkle)
            if (state.trail && state.trail.length) {
                const head = state.trail[0]
                const beat = calm ? 0 : .5 + .5 * Math.sin(twinkle * 1.1)
                drawHead(ctx, px(head.x), py(head.y), cell, calm, beat)
            }
        }

        if (!preview && state && !calm && canvas.burst < 1 && canvas.burstCell) {
            const t = canvas.burst
            const bx = px(canvas.burstCell.x)
            const by = py(canvas.burstCell.y)
            ctx.save()
            ctx.globalAlpha = (1 - t) * .8
            ctx.strokeStyle = root.colAccent
            ctx.lineWidth = Math.max(1.2, cell * .10 * (1 - t * .45))
            ctx.beginPath()
            ctx.arc(bx, by, cell * (.5 + t * 1.7), 0, Math.PI * 2)
            ctx.stroke()
            for (let i = 0; i < 6; ++i) {
                const angle = i * Math.PI / 3 + t * 1.4
                const radius = cell * (.7 + t * 1.5)
                ctx.beginPath()
                ctx.arc(bx + Math.cos(angle) * radius, by + Math.sin(angle) * radius, Math.max(1, cell * .07 * (1 - t)), 0, Math.PI * 2)
                ctx.fillStyle = root.colSecondary
                ctx.fill()
            }
            ctx.restore()
        }

        if (!preview && state) {
            ctx.save()
            const inset = 2.5
            const dashed = !state.borders
            ctx.strokeStyle = dashed ? Qt.alpha(root.fieldInk, .26) : Qt.alpha(root.colAccent, .36)
            ctx.lineWidth = dashed ? 1.5 : 2
            if (dashed && typeof ctx.setLineDash === "function") ctx.setLineDash([Math.max(4, cell * .34), Math.max(4, cell * .42)])
            ctx.beginPath()
            ctx.rect(inset, inset, w - inset * 2, h - inset * 2)
            ctx.stroke()
            if (dashed && typeof ctx.setLineDash === "function") ctx.setLineDash([])
            ctx.restore()
        }
    }

    // ---- Componentes internos ---------------------------------------------

    component Label: Text {
        property int size: 14
        property int weight: 540
        property int maxLines: 1
        font.family: root.style.family
        font.pixelSize: size
        font.weight: weight
        font.variableAxes: ({ "wght": weight })
        font.preferShaping: true
        color: root.ink
        textFormat: Text.PlainText
        elide: maxLines > 1 ? Text.ElideNone : Text.ElideRight
        maximumLineCount: maxLines
        verticalAlignment: Text.AlignVCenter
        renderType: Text.QtRendering
    }

    component GlyphText: Text {
        property int size: 20
        font.family: skin.symbolFamily
        font.pixelSize: size
        font.weight: 450
        font.preferShaping: true
        font.features: ({ "liga": 1 })
        color: root.accent
        textFormat: Text.PlainText
        verticalAlignment: Text.AlignVCenter
        horizontalAlignment: Text.AlignHCenter
        Accessible.ignored: true
    }

    component ActionButton: Controls.AbstractButton {
        id: action
        property string glyph: ""
        property bool primary: false
        property bool selected: false
        property bool compactButton: false
        property bool roundButton: false
        hoverEnabled: true
        focusPolicy: Qt.NoFocus
        padding: 0
        Accessible.name: action.text
        Accessible.role: Accessible.Button
        HoverHandler { cursorShape: action.enabled ? Qt.PointingHandCursor : Qt.ArrowCursor }
        background: Rectangle {
            radius: action.roundButton ? height / 2 : root.buttonRadius
            color: !action.enabled ? Qt.alpha(root.ink, .05) :
                action.primary || action.selected ?
                    (action.down ? Qt.darker(root.accent, 1.12) : action.hovered ? Qt.lighter(root.accent, 1.08) : root.accent) :
                action.down ? Qt.alpha(root.ink, .18) : action.hovered ? Qt.alpha(root.ink, .13) : root.tileBg
            border.width: action.primary || action.selected ? 0 : 1
            border.color: action.primary || action.selected ? "transparent" : root.tileBorder
            Behavior on color { ColorAnimation { duration: root.animMs } }
        }
        contentItem: Item {
            Row {
                anchors.centerIn: parent
                spacing: action.compactButton ? 5 : 7
                GlyphText {
                    visible: action.glyph.length > 0
                    text: action.glyph
                    size: action.compactButton ? 15 : 19
                    color: action.primary || action.selected ? root.accentInk : root.ink
                }
                Label {
                    visible: action.text.length > 0
                    text: action.text
                    size: action.compactButton ? 12 : 14
                    weight: 610
                    color: action.primary || action.selected ? root.accentInk : root.ink
                }
            }
        }
    }

    component Emblem: Canvas {
        id: emblem
        property var paintStamp: [root.accent, root.colSecondary, root.colTertiary, root.starCore]
        antialiasing: true
        onPaintStampChanged: requestPaint()
        onWidthChanged: requestPaint()
        onHeightChanged: requestPaint()
        onVisibleChanged: if (visible) requestPaint()
        onPaint: {
            const ctx = getContext("2d")
            root.paintEmblem(emblem, ctx)
        }
    }

    component GardenCanvas: Canvas {
        id: garden
        property var game: null
        property bool preview: true
        property bool compact: false
        property var burstCell: null
        property real burst: 1
        property int twinkle: 0
        property bool calm: root.calm
        property var paintStamp: [
            root.fieldTop, root.fieldDeep, root.glowAccent, root.glowSecondary, root.glowTertiary,
            root.colSecondary, root.colTertiary, root.colAccent, root.fieldInk,
            root.starCore, root.bloomCore, root.trailHead, root.trailMid, root.trailTail
        ]
        antialiasing: true
        onPaintStampChanged: requestPaint()
        onGameChanged: requestPaint()
        onPreviewChanged: requestPaint()
        onCompactChanged: requestPaint()
        onBurstCellChanged: requestPaint()
        onBurstChanged: requestPaint()
        onTwinkleChanged: requestPaint()
        onCalmChanged: requestPaint()
        onWidthChanged: requestPaint()
        onHeightChanged: requestPaint()
        onVisibleChanged: if (visible) requestPaint()
        onPaint: {
            const ctx = getContext("2d")
            root.paintGarden(garden, ctx)
        }
    }

    // ---- Overlay em tela cheia --------------------------------------------

    Item {
        id: overlay
        visible: !root.miniature
        anchors.fill: parent

        readonly property real fit: {
            if (root.width < 2 || root.height < 2) return 1
            return Math.max(.25, Math.min(1, (root.width - 16) / 880, (root.height - 16) / 576))
        }

        Rectangle {
            anchors.fill: parent
            color: skin.dark ? "#9405060c" : "#7a05060c"
        }
        MouseArea {
            anchors.fill: parent
            onClicked: root.requestClose()
        }
        Item {
            id: cardSlot
            width: 880 * overlay.fit
            height: 576 * overlay.fit
            anchors.centerIn: parent
            Item {
                id: card
                width: 880
                height: 576
                transformOrigin: Item.TopLeft
                scale: overlay.fit * (1 - 0.03 * (root.tools?.retreat ?? 0))
                transform: Translate { y: 12 * (root.tools?.retreat ?? 0) }

                Rectangle {
                    anchors.fill: parent
                    radius: root.cardRadius
                    color: Qt.alpha(root.style.panelColor, .985)
                    border.width: 1
                    border.color: skin.material ? Qt.alpha(root.accent, .30) : skin.border
                }
                MouseArea { anchors.fill: parent }

                Emblem { x: 26; y: 18; width: 46; height: 46 }
                Label {
                    x: 84; y: 14; width: 560
                    text: I18n.t("Trilha das Constelações")
                    size: 22; weight: 660
                }
                Label {
                    x: 84; y: 42; width: 600
                    text: I18n.t("Jardim da Ananta")
                    size: 12; weight: 520; color: root.soft
                }
                ActionButton {
                    x: 816; y: 20; width: 38; height: 38
                    glyph: "close"; roundButton: true
                    Accessible.name: I18n.t("Fechar")
                    onClicked: root.requestClose()
                }
                Rectangle {
                    x: 26; y: 76; width: 828; height: 1
                    color: Qt.alpha(root.ink, .09)
                }

                Rectangle {
                    id: fieldFrame
                    x: 26; y: 88; width: 570; height: 418
                    radius: root.fieldRadius
                    color: root.fieldDeep
                    border.width: 1
                    border.color: skin.material ? Qt.alpha(root.accent, .22) : skin.border
                    clip: true

                    GardenCanvas {
                        id: fieldCanvas
                        anchors.fill: parent
                        game: root.game
                        preview: root.game.status === "idle"
                        compact: false
                        burstCell: root.lastBurstCell
                        burst: root.burstProgress
                        twinkle: root.game.status === "idle" ? 0 : root.game.tick
                    }

                    Rectangle {
                        id: veil
                        anchors.fill: parent
                        visible: root.veilPresence > 0.001
                        enabled: root.game.status !== "playing"
                        opacity: root.veilPresence
                        color: Qt.alpha(root.fieldDeep, root.calm ? .86 : .80)
                        Column {
                            anchors.centerIn: parent
                            width: parent.width - 72
                            spacing: 10
                            GlyphText {
                                anchors.horizontalCenter: parent.horizontalCenter
                                text: root.statusGlyph
                                size: 36
                                color: root.colAccent
                            }
                            Label {
                                width: parent.width
                                horizontalAlignment: Text.AlignHCenter
                                text: root.veilTitle
                                size: 24; weight: 660
                                color: root.fieldInk
                            }
                            Label {
                                width: parent.width
                                horizontalAlignment: Text.AlignHCenter
                                wrapMode: Text.WordWrap
                                maxLines: 3
                                text: root.veilText
                                size: 14; weight: 500
                                color: Qt.alpha(root.fieldInk, .86)
                            }
                            Label {
                                visible: root.newRecord && (root.game.status === "over" || root.game.status === "won")
                                width: parent.width
                                horizontalAlignment: Text.AlignHCenter
                                text: I18n.t("Novo recorde!")
                                size: 14; weight: 640
                                color: root.colAccent
                            }
                            Item { width: 1; height: 4 }
                            Row {
                                anchors.horizontalCenter: parent.horizontalCenter
                                spacing: 10
                                ActionButton {
                                    visible: root.game.status === "idle"
                                    width: 196; height: 46
                                    text: I18n.t("Iniciar"); glyph: "play_arrow"; primary: true
                                    onClicked: root.startGame()
                                }
                                ActionButton {
                                    visible: root.game.status === "paused"
                                    width: 156; height: 44
                                    text: I18n.t("Retomar"); glyph: "play_arrow"; primary: true
                                    onClicked: root.resumeGame()
                                }
                                ActionButton {
                                    visible: root.game.status === "paused" || root.game.status === "over" || root.game.status === "won"
                                    width: 156; height: 44
                                    text: I18n.t("Reiniciar"); glyph: "restart_alt"; primary: root.game.status !== "paused"
                                    onClicked: root.restartGame()
                                }
                            }

                        }
                    }
                }

                Item {
                    id: sidebar
                    x: 616; y: 88; width: 238; height: 418

                    Rectangle {
                        x: 0; y: 0; width: 115; height: 72
                        radius: root.tileRadius
                        color: root.tileBg
                        border.width: 1
                        border.color: root.tileBorder
                        Label { x: 12; y: 10; width: parent.width - 24; text: I18n.t("Pontuação"); size: 12; weight: 560; color: root.soft }
                        Label { x: 12; y: 29; width: parent.width - 24; text: String(root.game.score); size: 27; weight: 690 }
                    }
                    Rectangle {
                        x: 123; y: 0; width: 115; height: 72
                        radius: root.tileRadius
                        color: root.tileBg
                        border.width: 1
                        border.color: root.tileBorder
                        Label { x: 12; y: 10; width: parent.width - 24; text: I18n.t("Recorde"); size: 12; weight: 560; color: root.soft }
                        Label { x: 12; y: 29; width: parent.width - 24; text: String(root.best); size: 27; weight: 690; color: root.accent }
                    }

                    Label { x: 2; y: 88; text: I18n.t("Velocidade"); size: 13; weight: 610; color: root.soft }
                    Row {
                        x: 0; y: 110
                        spacing: 6
                        Repeater {
                            model: [I18n.t("Devagar"), I18n.t("Normal"), I18n.t("Rápida")]
                            ActionButton {
                                required property int index
                                required property string modelData
                                compactButton: true
                                width: (238 - 12) / 3
                                height: 34
                                text: modelData
                                selected: root.game.speed === index
                                onClicked: root.setSpeed(index)
                            }
                        }
                    }

                    Label { x: 2; y: 160; text: I18n.t("Bordas"); size: 13; weight: 610; color: root.soft }
                    Row {
                        x: 0; y: 182
                        spacing: 6
                        ActionButton {
                            compactButton: true
                            width: 116; height: 34
                            text: I18n.t("Sólidas"); glyph: "border_outer"
                            selected: root.game.borders
                            onClicked: root.setBorders(true)
                        }
                        ActionButton {
                            compactButton: true
                            width: 116; height: 34
                            text: I18n.t("Abertas"); glyph: "sync"
                            selected: !root.game.borders
                            onClicked: root.setBorders(false)
                        }
                    }

                    Rectangle {
                        x: 0; y: 234; width: 238; height: 76
                        radius: root.tileRadius
                        color: Qt.alpha(root.ink, skin.material ? .045 : .04)
                        border.width: 1
                        border.color: root.tileBorder
                        Row {
                            x: 12; y: 12; spacing: 8
                            GlyphText { text: "star"; size: 17; color: root.accent }
                            Label { text: I18n.t("Estrela +10 · cresce 1"); size: 12; weight: 560 }
                        }
                        Row {
                            x: 12; y: 40; spacing: 8
                            GlyphText { text: "auto_awesome"; size: 17; color: root.palette.tertiary }
                            Label { text: I18n.t("Flor +25 · cresce 2"); size: 12; weight: 560 }
                        }
                    }

                    Label {
                        x: 4; y: 322; width: 230
                        text: root.borderNote
                        maxLines: 2; wrapMode:Text.WordWrap
                        size: 12; weight: 500; color: root.soft
                    }

                    Row {
                        x: 0; y: 372
                        spacing: 8
                        visible: root.game.status === "playing"
                        ActionButton {
                            width: 115; height: 46
                            text: I18n.t("Pausar"); glyph: "pause"; primary: true
                            onClicked: root.pause()
                        }
                        ActionButton {
                            width: 115; height: 46
                            text: I18n.t("Reiniciar"); glyph: "restart_alt"
                            onClicked: root.restartGame()
                        }
                    }
                }

                Label {
                    x: 28; y: 526; width: 566
                    text: I18n.t("Setas ou WASD · Espaço pausa · R reinicia · Esc fecha")
                    size: 12; weight: 530; color: root.soft
                }

            }
        }
    }

    // ---- Miniatura 240 x 200 ----------------------------------------------

    Item {
        id: mini
        visible: root.miniature
        anchors.fill: parent

        readonly property real fit: root.width > 0 && root.height > 0 ?
            Math.max(.2, Math.min(1, root.width / 240, root.height / 200)) : 1

        Item {
            id: miniCard
            width: 240
            height: 200
            anchors.centerIn: parent
            scale: mini.fit
            transformOrigin: Item.Center

            Rectangle {
                anchors.fill: parent
                radius: skin.material ? 22 : Math.min(18, skin.curve + 4)
                color: Qt.alpha(root.style.panelColor, .97)
                border.width: 1
                border.color: skin.material ? Qt.alpha(root.accent, .28) : skin.border
            }
            Rectangle {
                x: 9; y: 9; width: 222; height: 142
                radius: Math.max(8, (skin.material ? 22 : Math.min(18, skin.curve + 4)) - 7)
                color: root.fieldDeep
                border.width: 1
                border.color: Qt.alpha(root.colAccent, .22)
                clip: true

                GardenCanvas {
                    anchors.fill: parent
                    preview: true
                    compact: true
                    game: null
                    burst: 1
                    burstCell: null
                    twinkle: 0
                }
                Label {
                    x: 11; y: 7; width: parent.width - 78
                    text: I18n.t("Trilha das Constelações")
                    size: 12; weight: 660
                    color: root.fieldInk
                }
                Row {
                    anchors.right: parent.right
                    anchors.rightMargin: 11
                    y: 7
                    spacing: 4
                    GlyphText { text: "star"; size: 14; color: root.colAccent }
                    Label { text: String(root.best); size: 12; weight: 640; color: root.fieldInk }
                }
            }
            ActionButton {
                x: 9; y: 158; width: 222; height: 33
                compactButton: true
                text: I18n.t("Iniciar"); glyph: "play_arrow"; primary: true
                onClicked: root.launchRequested()
            }
        }
    }
}
