pragma ComponentBehavior: Bound
import QtQuick

Item {
    id: side
    required property var host
    required property var theme
    required property bool leading
    readonly property var weather: host.weather
    readonly property var stats: host.stats
    readonly property var prefs: host.profile
    readonly property var player: leading && visible && prefs.lockMedia && host.tools.player?.isPlaying ? host.tools.player : null
    readonly property string localArtwork: localArt(player?.trackArtUrl)
    readonly property var nowPlaying: !!localArtwork && mediaPhoto.ready ? player : null
    readonly property bool climate: prefs.lockWeather && weather.available
    readonly property var date: host.now
    readonly property color plate: Qt.alpha(Qt.tint(theme.colors.surface,Qt.alpha(theme.base,.44)),.91)
    readonly property string uptime: stats.uptime < 0 ? I18n.t("Sessão ativa") :
        (stats.uptime>=3600 ? Math.floor(stats.uptime/3600)+" h " : "") + Math.floor(stats.uptime%3600/60)+I18n.t(" min de sessão")
    implicitWidth: 304
    implicitHeight: 422
    function title(s: string): string { return s.charAt(0).toUpperCase() + s.slice(1) }
    function localArt(value: var): string {
        const url = String(value || "")
        if (!/^file:\/\/\/(?!\/)[^?#]+$/.test(url)) return ""
        try {
            const path = decodeURIComponent(url.slice(7))
            if (/[\\\x00-\x1f\x7f]/.test(path) || path.slice(1).split("/").some(p=>!p || p==="." || p===".."))
                return ""
            return host.fileUrl(path)
        } catch (e) { return "" }
    }

    component Label: DeskLabel { theme: side.theme }
    component Card: Rectangle {
        radius: 36
        width: side.width
        color: side.plate
        border.width: 1
        border.color: Qt.alpha(side.theme.ink,.09)
    }

    Column {
        spacing: 12
        visible: side.leading
        Card {
            height: 126
            color: Qt.tint(side.theme.base,"#25000000")
            Petal {
                x: 16; y: 18; width: 90; height: 90; lobes: 10; depth: .05
                tone: side.theme.accent
                Label {
                    anchors.centerIn: parent; size: 45; color: side.theme.accentText
                    glyph: side.climate ? side.weather.glyph : "today"
                }
            }
            Label {
                x: 121; y: 14; width: 162; size: 17; weight: 575
                text: side.climate ? side.weather.place : side.title(side.host.locale.toString(side.date, "dddd"))
            }
            Label {
                x: 119; y: 34; height: 50; width: 167; size: 40; weight: 805
                color: side.theme.accent
                text: side.climate ? side.weather.temperature : side.host.locale.toString(side.date, I18n.t("dd MMM"))
            }
            Label {
                x: 122; y: 86; width: 166; size: 15; color: side.theme.faint
                text: side.climate ? side.weather.description : side.host.locale.toString(side.date,"yyyy")
            }
        }
        Card {
            height: 284
            RoundedArt {
                id: photo
                x: 10; y: 10; width: parent.width-20; height: 190
                radius: 28
                sampleWidth: 580
                visible: !side.nowPlaying
                source: side.leading && side.visible ? side.host.fileUrl(side.host.activePath) : ""
            }
            RoundedArt {
                id: mediaPhoto
                anchors.fill: photo
                radius: photo.radius
                sampleWidth: photo.sampleWidth
                visible: !!side.nowPlaying
                source: side.localArtwork
            }
            Label {
                anchors.centerIn: photo
                visible: !side.nowPlaying && !photo.ready; size: 64
                glyph: "wallpaper"
            }
            Rectangle {
                x: 19; y: 216; width: 50; height: 50; radius: 19
                color: Qt.alpha(side.theme.ink,.09)
                Image {
                    id: logo
                    anchors.centerIn: parent; width: 32; height: width
                    sourceSize.width: 72; fillMode: Image.PreserveAspectFit
                    source: side.leading && !side.nowPlaying ? side.host.fileUrl(side.host.distro.logo) : ""
                }
                Label {
                    anchors.centerIn: parent; visible: logo.status !== Image.Ready
                    glyph: side.nowPlaying ? "music_note" : "desktop_windows"; size: 25
                }
            }
            Label {
                x: 82; y: 217; width: side.width - 102; size: 19; weight: 690
                text: side.nowPlaying?.trackTitle || side.host.distro.name
            }
            Label {
                x: 82; y: 244; width: side.width - 102; size: 14; color: side.theme.faint
                text: side.nowPlaying?.trackArtist || (side.nowPlaying ? I18n.t("Tocando agora") : side.uptime)
            }
        }
    }

    Column {
        spacing: 12
        visible: !side.leading
        Card {
            height: 126
            Row {
                anchors.centerIn: parent; spacing: 9
                Repeater {
                    model: [["CPU","memory"],["RAM","developer_board"],[I18n.t("Disco"),"storage"]]
                    Item {
                        id: gauge
                        required property var modelData
                        required property int index
                        readonly property real percent: [side.stats.cpu, side.stats.memory, side.stats.disk][index]
                        readonly property color tone: [side.theme.accent,side.theme.tertiary,side.theme.secondary][index]
                        width: 82; height: 96
                        Canvas {
                            id: arc
                            width: 68; height: width
                            anchors.horizontalCenter: parent.horizontalCenter
                            property int fraction: Math.round(Math.max(0, gauge.percent))
                            property color ink: gauge.tone
                            onFractionChanged: requestPaint()
                            onInkChanged: requestPaint()
                            onPaint: {
                                const c = getContext("2d")
                                c.reset()
                                c.lineWidth = 6
                                c.lineCap = "round"
                                c.beginPath()
                                c.arc(34,34,30,-Math.PI/2,Math.PI*1.5)
                                c.strokeStyle = Qt.alpha(ink,.16)
                                c.stroke()
                                if (fraction > 0) {
                                    c.beginPath()
                                    c.arc(34,34,30,-Math.PI/2,Math.PI*(2*fraction/100-.5))
                                    c.strokeStyle = ink
                                    c.stroke()
                                }
                            }
                            Label {
                                anchors.centerIn: parent; size: 16; weight: 690
                                text: gauge.percent >= 0 ? arc.fraction+"%" : "–"
                                color: gauge.tone
                            }
                        }
                        Label {
                            anchors.horizontalCenter: parent.horizontalCenter
                            y: 75; size: 14; text: gauge.modelData[0]
                        }
                    }
                }
            }
        }
        Card {
            height: 284
            Label {
                x: 24; y: 20; width: 218; size: 20; weight: 675
                text: side.title(side.host.locale.toString(side.date, "MMMM yyyy"))
            }
            Label {
                anchors.right: parent.right; anchors.rightMargin: 23
                y: 20; glyph: "calendar_month"; size: 24
            }
            MonthView {
                x: 14; y: 56; width: 276; height: 209
                enabled: false
                weekStarts:side.prefs.setup.weekStarts
                compact: true; theme: side.theme; today: side.date
            }
        }
    }
}
