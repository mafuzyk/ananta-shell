pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Controls as Controls
import "FilmRules.js" as FilmRules

// Self-contained local video tile. It reads wall.prefs.setup.widgetVideoPath,
// widgetVideoMuted and widgetVideoLoop, paints its own card with the wall skin
// and never starts by itself: only a click raises the play intent. Lock, the
// positioning editor, hidden widgets and session exit block every interaction
// and clear the intent, so leaving a block never resumes playback implicitly.
Item {
    id: tile
    objectName: "local-video-tile"
    required property var wall
    anchors.fill: parent
    implicitWidth: 380
    implicitHeight: 245

    readonly property var theme: wall.theme
    readonly property var filmConfig: FilmRules.settings(wall && wall.prefs ? wall.prefs.setup : null)
    readonly property string mediaPath: filmConfig.path
    readonly property var gateState: FilmRules.gate({
        locked: FilmRules.isLocked(wall ? wall.host : null),
        editing: !!(wall && wall.editing),
        visible: !!wall && wall.visible !== false && wall.enabled !== false,
        exiting: FilmRules.isExiting(wall ? wall.host : null)
    })
    readonly property bool blocked: gateState.blocked
    readonly property bool broken: film.failed || filmConfig.rejected
    readonly property bool canPlay: FilmRules.shouldPlay(true, tile.blocked, tile.broken, tile.mediaPath.length > 0)
    readonly property color inkColor: wall.textColor
    readonly property color faintInk: theme && theme.faint !== undefined ? theme.faint : Qt.alpha(wall.textColor, 0.72)
    readonly property color cardColor: wall.surface
    readonly property real radius: Math.min(30, theme.curve)
    readonly property real inset: Math.max(8, Math.ceil(radius * 0.3))

    property bool wanted: false
    property bool muted: true
    property bool loop: true
    property real volume: 0.6
    property string appliedPath: ""

    enabled: !tile.blocked
    Accessible.role: Accessible.Grouping
    Accessible.name: I18n.t("Vídeo")

    function applyPreferences(): void {
        tile.muted = tile.filmConfig.muted
        tile.loop = tile.filmConfig.loop
        tile.volume = 0.6
        if (tile.appliedPath !== tile.mediaPath) {
            tile.appliedPath = tile.mediaPath
            tile.wanted = false
        }
    }

    function togglePlayback(): void {
        if (tile.blocked || tile.broken || tile.mediaPath.length === 0) return
        const next = FilmRules.intent(tile.wanted, tile.blocked, film.playing, "toggle")
        tile.wanted = next
        if (next) film.play()
        else film.pause()
    }

    onFilmConfigChanged: tile.applyPreferences()
    onBlockedChanged: tile.wanted = FilmRules.afterBlock(tile.wanted, tile.blocked)
    onBrokenChanged: if (tile.broken) tile.wanted = false
    onMediaPathChanged: tile.wanted = false
    Component.onCompleted: tile.applyPreferences()

    component Copy: Text {
        property int size: 13
        property int weight: 560
        property bool tabular: false
        font.family: tile.theme.family
        font.pixelSize: size
        font.weight: weight
        font.variableAxes: ({ "wght": weight })
        font.features: tabular ? ({ "tnum": 1 }) : ({})
        textFormat: Text.PlainText
        verticalAlignment: Text.AlignVCenter
        maximumLineCount: 1
        elide: Text.ElideRight
        color: tile.inkColor
        Accessible.ignored: true
    }

    component Glyph: Text {
        property string glyph: ""
        property int size: 18
        font.family: tile.theme.symbolFamily
        font.pixelSize: size
        font.features: ({ "liga": 1 })
        color: tile.inkColor
        horizontalAlignment: Text.AlignHCenter
        verticalAlignment: Text.AlignVCenter
        textFormat: Text.PlainText
        text: glyph
        Accessible.ignored: true
    }

    component IconButton: Controls.AbstractButton {
        id: button
        property string glyph: ""
        property string title: ""
        property int glyphSize: 19
        property bool primary: false
        property bool selected: false
        implicitWidth: 30
        implicitHeight: 32
        hoverEnabled: true
        padding: 0
        opacity: enabled ? 1 : 0.42
        Accessible.name: button.title
        HoverHandler { cursorShape: Qt.PointingHandCursor }
        background: Rectangle {
            radius: button.primary ? width / 2 : 8
            color: button.primary
                ? (button.hovered ? Qt.lighter(tile.theme.accent, 1.08) : tile.theme.accent)
                : button.hovered ? Qt.alpha(tile.theme.ink, 0.16)
                : button.selected ? Qt.alpha(tile.theme.accent, 0.18) : "transparent"
            border.width: button.visualFocus ? 2 : 0
            border.color: tile.inkColor
        }
        contentItem: Item {
            Glyph {
                anchors.centerIn: parent
                glyph: button.glyph
                size: button.glyphSize
                color: button.primary ? tile.theme.accentText
                    : button.selected ? tile.theme.accent : tile.inkColor
            }
        }
        Controls.ToolTip.visible: button.hovered && button.enabled
        Controls.ToolTip.text: button.title
        Controls.ToolTip.delay: 500
    }

    Rectangle {
        id: card
        anchors.fill: parent
        radius: tile.radius
        color: tile.cardColor
        border.width: 1
        border.color: Qt.alpha(tile.theme.ink, 0.07)
        antialiasing: true
    }

    Item {
        id: viewport
        anchors.fill: parent
        anchors.margins: tile.inset
        clip: true

        Rectangle {
            anchors.fill: parent
            radius: Math.max(6, tile.radius - 8)
            color: Qt.alpha(tile.theme.ink, 0.055)
        }

        LocalFilm {
            discard: tile.blocked
            id: film
            objectName: "widget-film"
            anchors.fill: parent
            path: tile.mediaPath
            active: FilmRules.shouldPlay(tile.wanted, tile.blocked, tile.broken, tile.mediaPath.length > 0)
            muted: tile.muted
            loop: tile.loop
            volume: tile.volume
            cover: true
        }

        Rectangle {
            id: coverState
            anchors.fill: parent
            visible: !tile.broken && !film.ready
            color: Qt.alpha(tile.theme.ink, 0.045)
            Rectangle {
                width: 62
                height: 62
                radius: width / 2
                anchors.centerIn: parent
                anchors.verticalCenterOffset: -28
                color: Qt.alpha(tile.theme.accent, 0.16)
                Glyph {
                    anchors.centerIn: parent
                    glyph: tile.mediaPath.length > 0 ? "play_arrow" : "image"
                    size: 32
                    color: tile.theme.accent
                }
            }
            Copy {
                visible: tile.mediaPath.length === 0
                anchors.horizontalCenter: parent.horizontalCenter
                y: parent.height / 2 + 8
                width: Math.max(1, parent.width - 24)
                horizontalAlignment: Text.AlignHCenter
                size: 15
                weight: 630
                text: I18n.t("Nenhum vídeo selecionado")
            }
            Copy {
                visible: tile.mediaPath.length === 0
                anchors.horizontalCenter: parent.horizontalCenter
                y: parent.height / 2 + 29
                width: Math.max(1, parent.width - 24)
                horizontalAlignment: Text.AlignHCenter
                size: 12
                weight: 520
                text: I18n.t("Escolha um vídeo local")
                color: tile.faintInk
            }
        }

        Rectangle {
            id: errorState
            anchors.fill: parent
            visible: tile.broken
            color: Qt.alpha(tile.theme.ink, 0.07)
            Glyph {
                anchors.horizontalCenter: parent.horizontalCenter
                y: parent.height / 2 - 42
                glyph: "error_outline"
                size: 34
                color: tile.theme.tertiary
            }
            Copy {
                anchors.horizontalCenter: parent.horizontalCenter
                y: parent.height / 2 + 2
                width: Math.max(1, parent.width - 28)
                horizontalAlignment: Text.AlignHCenter
                size: 15
                weight: 640
                text: I18n.t("Vídeo indisponível")
                color: tile.theme.tertiary
            }
        }

        MouseArea {
            id: stage
            anchors.fill: parent
            enabled: tile.canPlay && !film.playing
            hoverEnabled: enabled
            acceptedButtons: Qt.LeftButton
            cursorShape: enabled ? Qt.PointingHandCursor : Qt.ArrowCursor
            onClicked: tile.togglePlayback()
        }

        Rectangle {
            id: centerPlay
            visible: film.ready && !film.playing && tile.canPlay
            anchors.centerIn: parent
            width: 54
            height: 54
            radius: 27
            color: Qt.alpha(tile.theme.accent, 0.92)
            border.width: 1
            border.color: Qt.alpha(tile.theme.accentText, 0.35)
            Glyph {
                anchors.centerIn: parent
                glyph: "play_arrow"
                size: 30
                color: tile.theme.accentText
            }
        }

        Rectangle {
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.bottom: parent.bottom
            height: Math.min(96, parent.height)
            gradient: Gradient {
                GradientStop { position: 0; color: Qt.alpha(tile.theme.base, 0) }
                GradientStop { position: 0.55; color: Qt.alpha(Qt.darker(tile.theme.base, 1.15), 0.66) }
                GradientStop { position: 1; color: Qt.alpha(Qt.darker(tile.theme.base, 1.22), 0.92) }
            }
        }

        Column {
            id: controls
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.bottom: parent.bottom
            anchors.leftMargin: 10
            anchors.rightMargin: 10
            anchors.bottomMargin: 8
            spacing: 3

            Item {
                id: seekRow
                width: parent.width
                height: 20
                Copy {
                    id: timeLabel
                    anchors.left: parent.left
                    anchors.verticalCenter: parent.verticalCenter
                    width: 86
                    size: 11
                    weight: 570
                    tabular: true
                    text: FilmRules.clockText(film.position) + " / " + FilmRules.clockText(film.duration)
                    color: tile.inkColor
                    opacity: 0.9
                }
                Item {
                    id: seek
                    anchors.left: timeLabel.right
                    anchors.leftMargin: 6
                    anchors.right: parent.right
                    anchors.verticalCenter: parent.verticalCenter
                    height: 20
                    Rectangle {
                        anchors.verticalCenter: parent.verticalCenter
                        width: parent.width
                        height: 4
                        radius: 2
                        color: Qt.alpha(tile.inkColor, 0.24)
                    }
                    Rectangle {
                        anchors.verticalCenter: parent.verticalCenter
                        width: Math.round(seek.width * film.progress)
                        height: 4
                        radius: 2
                        color: tile.theme.accent
                    }
                    Rectangle {
                        anchors.verticalCenter: parent.verticalCenter
                        x: Math.max(0, Math.min(seek.width - width, Math.round(seek.width * film.progress) - width / 2))
                        width: 10
                        height: 10
                        radius: 5
                        color: tile.theme.accent
                        border.width: 1
                        border.color: Qt.alpha(tile.theme.accentText, 0.4)
                    }
                    MouseArea {
                        id: seekArea
                        anchors.fill: parent
                        enabled: !tile.blocked && !tile.broken && film.duration > 0
                        hoverEnabled: true
                        preventStealing: true
                        cursorShape: enabled ? Qt.PointingHandCursor : Qt.ArrowCursor
                        function scrub(px: real): void {
                            film.seekFraction(px / Math.max(1, seekArea.width))
                        }
                        onPressed: function (mouse) { seekArea.scrub(mouse.x) }
                        onPositionChanged: function (mouse) { if (pressed) seekArea.scrub(mouse.x) }
                    }
                }
            }

            Item {
                id: buttons
                width: parent.width
                height: 34
                IconButton {
                    id: playButton
                    anchors.left: parent.left
                    anchors.verticalCenter: parent.verticalCenter
                    width: 34
                    height: 34
                    primary: true
                    glyph: film.playing ? "pause" : "play_arrow"
                    glyphSize: 22
                    title: film.playing ? I18n.t("Pausar") : I18n.t("Reproduzir")
                    enabled: tile.canPlay
                    onClicked: tile.togglePlayback()
                }
                IconButton {
                    id: muteButton
                    anchors.left: playButton.right
                    anchors.leftMargin: 7
                    anchors.verticalCenter: parent.verticalCenter
                    width: 30
                    height: 32
                    glyph: tile.muted ? "volume_off" : "volume_up"
                    title: tile.muted ? I18n.t("Ativar som") : I18n.t("Silenciar som")
                    enabled: !tile.blocked && !tile.broken && tile.mediaPath.length > 0
                    onClicked: tile.muted = !tile.muted
                }
                Item {
                    id: volume
                    anchors.left: muteButton.right
                    anchors.leftMargin: 4
                    anchors.verticalCenter: parent.verticalCenter
                    width: 74
                    height: 32
                    enabled: !tile.blocked && !tile.broken && tile.mediaPath.length > 0
                    opacity: enabled ? 1 : 0.42
                    Accessible.role: Accessible.Slider
                    Accessible.name: I18n.t("Volume")
                    Accessible.description: Math.round(tile.volume * 100) + "%"
                    Rectangle {
                        anchors.verticalCenter: parent.verticalCenter
                        width: parent.width
                        height: 4
                        radius: 2
                        color: Qt.alpha(tile.inkColor, 0.24)
                    }
                    Rectangle {
                        anchors.verticalCenter: parent.verticalCenter
                        width: Math.round(volume.width * FilmRules.clampVolume(tile.volume, 0.6))
                        height: 4
                        radius: 2
                        color: tile.muted ? Qt.alpha(tile.inkColor, 0.5) : tile.theme.accent
                    }
                    Rectangle {
                        anchors.verticalCenter: parent.verticalCenter
                        x: Math.max(0, Math.min(volume.width - width, Math.round(volume.width * FilmRules.clampVolume(tile.volume, 0.6)) - width / 2))
                        width: 10
                        height: 10
                        radius: 5
                        color: tile.muted ? tile.inkColor : tile.theme.accent
                    }
                    MouseArea {
                        id: volumeArea
                        anchors.fill: parent
                        anchors.topMargin: 4
                        anchors.bottomMargin: 4
                        enabled: parent.enabled
                        hoverEnabled: true
                        preventStealing: true
                        cursorShape: enabled ? Qt.PointingHandCursor : Qt.ArrowCursor
                        function apply(px: real): void {
                            tile.volume = FilmRules.clampVolume(px / Math.max(1, volumeArea.width), 0.6)
                        }
                        onPressed: function (mouse) { volumeArea.apply(mouse.x) }
                        onPositionChanged: function (mouse) { if (pressed) volumeArea.apply(mouse.x) }
                    }
                }
                IconButton {
                    id: loopButton
                    anchors.right: parent.right
                    anchors.verticalCenter: parent.verticalCenter
                    width: 30
                    height: 32
                    glyph: "sync"
                    title: I18n.t("Repetir")
                    selected: tile.loop
                    onClicked: tile.loop = !tile.loop
                }
            }
        }
    }
}
