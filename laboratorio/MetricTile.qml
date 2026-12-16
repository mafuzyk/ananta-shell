pragma ComponentBehavior: Bound

import QtQuick
import "MetricTiles.js" as MetricTiles

// One self-contained metric tile: CPU, RAM, temperature, disk, battery,
// uptime, digital wellbeing or network. It only reads real values already
// exposed by wall.stats and wall.host.tools (energy, wellbeing); it never
// starts, stops or reconfigures those services and owns no timers,
// subprocesses, files or network access. The parent Tile supplies position
// and size; this item paints the rounded wall skin and its own content.
Item {
    id: tile
    required property var wall
    required property string metric
    property string style: "graph"
    signal activated()

    readonly property var theme: wall.theme
    readonly property var stats: wall.stats
    readonly property var energy: wall.host && wall.host.tools && wall.host.tools.energy ? wall.host.tools.energy : null
    readonly property var wellbeing: wall.host && wall.host.tools && wall.host.tools.wellbeing ? wall.host.tools.wellbeing : null

    readonly property color inkColor: wall.textColor
    readonly property color faintInk: theme && theme.faint !== undefined ? theme.faint : Qt.alpha(wall.textColor, 0.74)
    readonly property bool motion: wall.prefs.motion && !wall.editing

    // Boot instant rounded to the minute (-1 when unknown), only for uptime.
    readonly property real bootMs: metric === "uptime" && stats && stats.ready === true && stats.uptime > 0 && wall.now
        ? Math.round((wall.now.getTime() - stats.uptime * 1000) / 60000) * 60000
        : -1
    readonly property string sinceText: {
        if (!(bootMs > 0) || !wall.host || !wall.host.locale) return ""
        const boot = new Date(bootMs)
        const locale = wall.host.locale
        return locale.toString(boot, I18n.code === "en" ? "ddd, MMM d" : "ddd, d MMM") + " · " + locale.toString(boot, "HH:mm")
    }

    readonly property var model: MetricTiles.present(I18n.code, metric, {
        stats: stats,
        energy: energy,
        wellbeing: wellbeing,
        since: sinceText
    })
    readonly property var frame: MetricTiles.layout(width, height, style)
    readonly property bool ready: model.state === "ok"
    readonly property int toneIndex: Math.max(0, Math.min(2, model.tone))
    readonly property color toneColor: wall.varied
        ? [theme.accent, theme.secondary, theme.tertiary][toneIndex]
        : theme.accent
    // Same skin roles as InfoStrip: surface, alternate and warm only differ
    // when the wall uses the varied tone; otherwise all three are surface.
    readonly property color cardColor: wall.alternate && wall.warm
        ? [wall.surface, wall.alternate, wall.warm][toneIndex]
        : wall.surface

    function copy(key,args) { return I18n.t(key || "",args) }
    function plural(count,one,other) { return I18n.n(count,one,other) }

    readonly property string titleText: copy(model ? model.titleKey : "")
    readonly property string detailLine: {
        if (!model) return ""
        if (model.state !== "ok") return copy(model.messageKey)
        if (model.detailKey) return copy(model.detailKey, model.detailArgs)
        return model.detailText || ""
    }
    readonly property string accessibleName: titleText + ": " + (model ? model.value : "–") + (detailLine ? ", " + detailLine : "")
    // Charts are decorative; screen readers get the number of real samples behind them.
    readonly property string accessibleDetail: ready && model.samples >= 2
        ? plural(model.samples, "%1 amostra no histórico", "%1 amostras no histórico")
        : ""
    readonly property bool showMessage: !!model && model.state !== "ok"
    // Absent data hides the chart and shows the short message on the bottom line.
    readonly property var detailBox: showMessage ? ({
        x: frame.pad,
        y: height - frame.pad - frame.detail.h,
        w: Math.max(1, width - 2 * frame.pad),
        h: frame.detail.h,
        size: frame.detail.size,
        align: "left"
    }) : frame.detail
    readonly property var viz: model.viz
    readonly property bool sparkReady: ready && viz.kind === "spark"
    readonly property bool barsReady: ready && (viz.kind === "week" || viz.kind === "days")
    readonly property bool gaugeReady: ready && viz.kind === "gauge"

    activeFocusOnTab: true
    Accessible.role: Accessible.Button
    Accessible.name: accessibleName
    Accessible.description: accessibleDetail
    Accessible.focusable: true
    Accessible.onPressAction: tile.activated()
    Keys.onReturnPressed: tile.activated()
    Keys.onEnterPressed: tile.activated()
    Keys.onSpacePressed: tile.activated()

    component Copy: Text {
        property int size: 13
        property int weight: 560
        property real tracking: 0
        property bool tabular: false
        font.family: tile.theme.family
        font.pixelSize: size
        font.weight: weight
        font.variableAxes: ({ "wght": weight })
        font.letterSpacing: tracking
        font.features: tabular ? ({ "tnum": 1 }) : ({})
        textFormat: Text.PlainText
        verticalAlignment: Text.AlignVCenter
        maximumLineCount: 1
        elide: Text.ElideRight
        color: tile.inkColor
        Accessible.ignored: true
    }

    component Glyph: Text {
        property int size: 16
        font.family: tile.theme.symbolFamily
        font.pixelSize: size
        font.features: ({ "liga": 1 })
        color: tile.toneColor
        horizontalAlignment: Text.AlignHCenter
        verticalAlignment: Text.AlignVCenter
        textFormat: Text.PlainText
        Accessible.ignored: true
    }

    // Line and area sparkline. Series[0] is the metric tone with soft fill;
    // an optional Series[1] (network upload) is drawn as a thinner ink line.
    component Spark: Canvas {
        property var series: []
        property real weight: 2
        property color tone: tile.toneColor
        property color ink: tile.inkColor
        onSeriesChanged: if (visible) requestPaint()
        onToneChanged: if (visible) requestPaint()
        onInkChanged: if (visible) requestPaint()
        onWeightChanged: if (visible) requestPaint()
        onVisibleChanged: if (visible) requestPaint()
        onPaint: {
            if (width <= 1 || height <= 1) return
            const ctx = getContext("2d")
            ctx.reset()
            const left = 1.5
            const right = Math.max(2, weight + 2.5)
            const top = Math.max(2, weight)
            const bottom = height - 1
            const plotW = Math.max(1, width - left - right)
            const plotH = Math.max(1, bottom - top)

            ctx.lineWidth = 1
            ctx.strokeStyle = Qt.alpha(ink, 0.09)
            for (let guide = 0; guide < 3; ++guide) {
                const gy = Math.round(top + plotH * guide / 2) + 0.5
                ctx.beginPath()
                ctx.moveTo(0, gy)
                ctx.lineTo(width, gy)
                ctx.stroke()
            }

            const list = series || []
            for (let index = 0; index < list.length; ++index) {
                const entry = list[index]
                const points = entry && entry.points ? entry.points : []
                const count = points.length
                if (!count) continue
                const primary = index === 0
                const stroke = primary ? tone : Qt.alpha(ink, 0.46)
                const xAt = function (i) { return count === 1 ? left + plotW : left + plotW * i / (count - 1) }
                const yAt = function (v) {
                    const level = Math.max(0, Math.min(1, Number(v) || 0))
                    return bottom - plotH * level
                }
                if (count >= 2) {
                    if (primary) {
                        const fill = ctx.createLinearGradient(0, top, 0, bottom)
                        fill.addColorStop(0, Qt.alpha(tone, 0.26))
                        fill.addColorStop(1, Qt.alpha(tone, 0.02))
                        ctx.fillStyle = fill
                        ctx.beginPath()
                        ctx.moveTo(xAt(0), bottom)
                        for (let i = 0; i < count; ++i) ctx.lineTo(xAt(i), yAt(points[i]))
                        ctx.lineTo(xAt(count - 1), bottom)
                        ctx.closePath()
                        ctx.fill()
                    }
                    ctx.strokeStyle = stroke
                    ctx.lineWidth = primary ? weight : Math.max(1.25, weight * 0.75)
                    ctx.lineJoin = "round"
                    ctx.lineCap = "round"
                    ctx.beginPath()
                    for (let i = 0; i < count; ++i) {
                        const px = xAt(i)
                        const py = yAt(points[i])
                        if (i === 0) ctx.moveTo(px, py)
                        else ctx.lineTo(px, py)
                    }
                    ctx.stroke()
                }
                if (primary) {
                    const ex = xAt(count - 1)
                    const ey = yAt(points[count - 1])
                    const radius = Math.max(2.4, weight * 1.45)
                    ctx.fillStyle = tone
                    ctx.beginPath()
                    ctx.arc(ex, ey, radius, 0, Math.PI * 2)
                    ctx.fill()
                }
            }
        }
    }

    // Rounded columns for the real wellbeing week and for uptime days.
    component Bars: Item {
        id: bars
        property var values: []
        property int highlight: -1
        property color tone: tile.toneColor
        readonly property var entries: {
            const list = values && values.length ? values : []
            const out = []
            for (let i = 0; i < list.length; ++i)
                out.push({ level: Math.max(0, Math.min(1, Number(list[i]) || 0)), slot: i })
            return out
        }
        readonly property real spacing: Math.max(3, Math.min(10, Math.round(width * 0.07)))
        readonly property real barWidth: entries.length ? Math.max(1, (width - spacing * (entries.length - 1)) / entries.length) : 1
        readonly property real corner: Math.max(1.5, Math.min(5, barWidth * 0.32))
        Row {
            anchors.fill: parent
            spacing: bars.spacing
            Repeater {
                model: bars.entries
                Rectangle {
                    id: column
                    required property var modelData
                    width: bars.barWidth
                    height: bars.height
                    radius: bars.corner
                    color: Qt.alpha(bars.tone, 0.10)
                    Rectangle {
                        anchors.left: parent.left
                        anchors.right: parent.right
                        anchors.bottom: parent.bottom
                        height: column.modelData.level > 0
                            ? Math.max(Math.min(column.height, bars.corner * 2), column.modelData.level * column.height)
                            : 0
                        radius: bars.corner
                        color: bars.highlight < 0 || column.modelData.slot === bars.highlight
                            ? bars.tone
                            : column.modelData.slot < bars.highlight
                                ? Qt.alpha(bars.tone, 0.46)
                                : Qt.alpha(bars.tone, 0.22)
                    }
                }
            }
        }
    }

    // Horizontal meter for disk, temperature, battery and the week fallback.
    component Gauge: Item {
        id: gauge
        property real fraction: 0
        property color tone: tile.toneColor
        readonly property real bar: Math.max(6, Math.min(12, Math.round(height * 0.26)))
        readonly property bool ticks: height >= 46
        readonly property real trackY: ticks ? Math.round((height - bar) * 0.40) : Math.round((height - bar) / 2)
        Rectangle {
            x: 0
            y: gauge.trackY
            width: gauge.width
            height: gauge.bar
            radius: gauge.bar / 2
            color: Qt.alpha(gauge.tone, 0.15)
        }
        Rectangle {
            x: 0
            y: gauge.trackY
            width: gauge.fraction > 0 ? Math.max(gauge.bar, gauge.width * Math.max(0, Math.min(1, Number(gauge.fraction) || 0))) : 0
            height: gauge.bar
            radius: gauge.bar / 2
            color: gauge.tone
        }
        Item {
            visible: gauge.ticks
            x: 0
            y: gauge.trackY + gauge.bar + Math.round(gauge.bar * 0.75)
            width: gauge.width
            height: 5
            Repeater {
                model: 5
                Rectangle {
                    required property int index
                    x: Math.round((gauge.width - 1) * index / 4)
                    width: 1
                    height: 5
                    radius: 0.5
                    color: Qt.alpha(tile.inkColor, index === 0 || index === 4 ? 0.24 : 0.13)
                }
            }
        }
    }

    // Circular gauge: track plus clockwise arc from the top.
    component Ring: Canvas {
        property real fraction: 0
        property real thickness: 6
        property color tone: tile.toneColor
        onFractionChanged: if (visible) requestPaint()
        onThicknessChanged: if (visible) requestPaint()
        onToneChanged: if (visible) requestPaint()
        onVisibleChanged: if (visible) requestPaint()
        onPaint: {
            const diameter = Math.min(width, height)
            if (diameter <= 2) return
            const ctx = getContext("2d")
            ctx.reset()
            const stroke = Math.max(2, Math.min(thickness, diameter * 0.24))
            const radius = Math.max(1, (diameter - stroke) / 2 - 0.5)
            const cx = width / 2
            const cy = height / 2
            ctx.lineWidth = stroke
            ctx.lineCap = "round"
            ctx.strokeStyle = Qt.alpha(tone, 0.16)
            ctx.beginPath()
            ctx.arc(cx, cy, radius, 0, Math.PI * 2)
            ctx.stroke()
            const amount = Math.max(0, Math.min(1, Number(fraction) || 0))
            if (amount > 0.004) {
                ctx.strokeStyle = tone
                ctx.beginPath()
                ctx.arc(cx, cy, radius, -Math.PI / 2, -Math.PI / 2 + Math.PI * 2 * amount, false)
                ctx.stroke()
            }
        }
    }

    Rectangle {
        id: card
        anchors.fill: parent
        radius: Math.min(30, tile.theme.curve)
        color: tile.cardColor
        border.width: 1
        border.color: Qt.alpha(tile.theme.ink, 0.07)
        antialiasing: true
    }

    Rectangle {
        anchors.fill: parent
        radius: card.radius
        color: tile.inkColor
        opacity: interaction.pressed ? 0.075 : interaction.hovered ? 0.035 : 0
        Behavior on opacity {
            enabled: tile.motion
            NumberAnimation { duration: 120; easing.type: Easing.OutCubic }
        }
    }

    Rectangle {
        x: tile.frame.chip.x
        y: tile.frame.chip.y
        width: tile.frame.chip.size
        height: width
        radius: Math.round(width * 0.32)
        color: Qt.alpha(tile.toneColor, 0.16)
        Glyph {
            anchors.centerIn: parent
            size: tile.frame.iconSize
            text: tile.model.icon
        }
    }

    Copy {
        x: tile.frame.title.x
        y: tile.frame.title.y
        width: tile.frame.title.w
        height: tile.frame.title.h
        size: tile.frame.title.size
        weight: 630
        tracking: 0.7 * tile.frame.scale
        text: tile.titleText
        font.capitalization: Font.AllUppercase
        color: tile.inkColor
        opacity: 0.88
    }

    Copy {
        x: tile.frame.value.x
        y: tile.frame.value.y
        width: tile.frame.value.w
        height: tile.frame.value.h
        size: tile.frame.value.size
        weight: 690
        tabular: true
        text: tile.model.value
        color: tile.ready ? tile.toneColor : tile.faintInk
        fontSizeMode: Text.HorizontalFit
        minimumPixelSize: 11
        horizontalAlignment: Text.AlignLeft
        clip: true
    }

    Copy {
        visible: tile.showMessage || tile.frame.detail.show
        x: tile.detailBox.x
        y: tile.detailBox.y
        width: tile.detailBox.w
        height: tile.detailBox.h
        size: tile.detailBox.size
        weight: 520
        text: tile.detailLine
        color: tile.faintInk
        horizontalAlignment: tile.detailBox.align === "right" ? Text.AlignRight : Text.AlignLeft
    }

    Item {
        id: vizArea
        visible: tile.frame.viz.show && tile.ready
        x: tile.frame.viz.x
        y: tile.frame.viz.y
        width: tile.frame.viz.w
        height: tile.frame.viz.h

        Spark {
            anchors.fill: parent
            visible: tile.sparkReady
            series: tile.sparkReady ? tile.viz.series : []
            weight: Math.max(1.5, 2 * tile.frame.scale)
        }
        Bars {
            anchors.fill: parent
            visible: tile.barsReady
            values: tile.barsReady ? tile.viz.values : []
            highlight: tile.barsReady && tile.viz.kind === "week" && tile.viz.highlight !== undefined ? tile.viz.highlight : -1
        }
        Gauge {
            anchors.fill: parent
            visible: tile.gaugeReady
            fraction: tile.gaugeReady ? tile.viz.fraction : 0
        }
    }

    Ring {
        visible: tile.frame.ring.show && tile.ready
        x: tile.frame.ring.x
        y: tile.frame.ring.y
        width: tile.frame.ring.d
        height: tile.frame.ring.d
        fraction: tile.model.ring
        thickness: tile.frame.ring.thickness
    }

    Rectangle {
        anchors.fill: parent
        radius: card.radius
        color: "transparent"
        border.width: 2
        border.color: tile.toneColor
        visible: tile.activeFocus && tile.enabled
        z: 4
    }

    MouseArea {
        id: interaction
        anchors.fill: parent
        hoverEnabled: true
        cursorShape: Qt.PointingHandCursor
        acceptedButtons: Qt.LeftButton
        onClicked: {
            tile.forceActiveFocus(Qt.MouseFocusReason)
            tile.activated()
        }
    }
}
