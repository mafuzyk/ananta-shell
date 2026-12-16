pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Controls.impl as Impl
import Quickshell

// The semantic action determines what opens. The skin determines its artwork.
Item {
    id: icon
    required property var host
    required property var theme
    required property string name
    required property string skin
    property var entry: null
    property string fallback: "apps"
    property string appId: ""
    readonly property bool apple: skin === "apple"
    readonly property bool windows: skin === "fluent"
    readonly property string realUrl: entry?.icon ? host.iconUrl(entry.icon) : host.appIconUrl(appId || "")
    readonly property bool systemFile: name === "files" && (apple || windows || skin === "yaru")
    readonly property bool mark: name === "menu"
    // KDE's plasma menu icon lives in different places across distros. Prefer
    // a resolved icon-theme entry, then the standard Breeze path, and let the
    // image fall back to the bundled Ananta glyph when no system icon exists.
    readonly property string kdeMark: {
        if (!mark || skin !== "breeze") return ""
        const themed = host && typeof host.iconUrl === "function"
            ? host.iconUrl("start-here-kde-plasma") : ""
        return themed || "file:///usr/share/icons/breeze/places/64/start-here-kde-plasma.svg"
    }
    readonly property string markPrimary: apple ? "icons/apple.svg"
        : skin === "yaru" ? "icons/ubuntu.svg"
            : kdeMark || "icons/ananta-symbolic.svg"
    readonly property bool customTile: apple && !name.startsWith("app:") && !!name
    readonly property bool drawn: systemFile || customTile ||
        (!mark && (!realUrl || actual.status === Image.Error))
    readonly property real side: Math.min(width,height)
    Image {
        id: actual
        visible: !icon.mark && !icon.drawn
        anchors.fill: parent
        source: !icon.mark && !icon.systemFile && !icon.customTile ? icon.realUrl : ""
        sourceSize.width: 104; sourceSize.height: 104
        fillMode: Image.PreserveAspectFit
    }

    // Only create the artwork in use. A launcher page can contain dozens
    // of icons, most of which need just the image above.
    Loader {
        anchors.fill: parent
        sourceComponent: icon.mark ? (icon.windows ? windowsMark : desktopMark) :
            icon.systemFile ? folderArt : icon.drawn ? fallbackTile : null
    }
    Component {
        id: fallbackTile
        Rectangle {
            id: tile
            readonly property var art: ({
                apps: ["#d2d2dd","#8b8e97","apps"], agenda: ["#ffffff","#fff5ef","calendar_month"],
                settings:["#bfc5d1","#737984","settings"], controls:["#747f8c","#343d52","tune"],
                media:["#fe6978","#f31241","music_note"], now:["#ff6275","#eb1342","music_note"],
                dashboard:["#16afff","#006cea","space_dashboard"], wallpaper:["#7adde1","#1553cc","landscape"],
                notes:["#ffde73","#e4a82b","edit_note"], images:["#ff5e82","#7529e1","photo_library"],
                browser:["#3dc0ff","#0469f5","explore"], terminal:["#464950","#0e0e0e","terminal"],
                files:["#5bcaff","#0087f5","folder"], trash:["#eeeff3","#aeb9c3","delete"],
                calc:["#777a83","#31323a","calculate"], editor:["#7cd0ff","#1894ec","edit_note"],
                chat:["#78e771","#10bc39","chat_bubble"], games:["#6091cd","#17254c","sports_esports"]
            })[icon.name] || ["#b6cbf9","#4c699d",icon.fallback]
            radius: icon.apple ? width*.223 : width*.19
            gradient: Gradient {
                GradientStop {position:0;color:tile.art[0]}
                GradientStop {position:1;color:tile.art[1]}
            }
            border.width: 1; border.color: "#45ffffff"
            DeskLabel {
                anchors.centerIn: parent; theme: icon.theme
                visible: !artwork.sourceComponent
                size: icon.side * (icon.name==="settings" ? .79 : .69)
                glyph: tile.art[2]
                color: icon.name==="trash" ? "#68747d" : "white"
            }
            Loader {
                id: artwork
                anchors.centerIn: parent
                sourceComponent: icon.name === "agenda" ? calendarFace :
                    icon.apple && icon.name === "apps" ? appGrid : null
            }
        }
    }
    Component {
        id: calendarFace
        Column {
            Text {
                width:icon.side; horizontalAlignment:Text.AlignHCenter
                font.family:icon.theme.family;font.pixelSize:icon.side*.20;font.weight:650;color:"#e03132"
                text:icon.name==="agenda" ? icon.host.locale.toString(icon.host.now,"ddd").replace(".","").toUpperCase() : ""
            }
            Text {
                width:icon.side; horizontalAlignment:Text.AlignHCenter
                font.family:icon.theme.family;font.pixelSize:icon.side*.51; font.weight:480;color:"#151515"
                text:icon.name==="agenda" ? icon.host.now.getDate() : ""
            }
        }
    }
    Component {
        id: appGrid
        Grid {
            columns: 3; spacing: icon.side*.051
            Repeater {
                model: ["#88f17a","#ffa73e","#4bb4fa","#2396fe","#fafafa","#e62454","#307de7","#6227cf","#65ec91"]
                Rectangle { required property string modelData; color:modelData; width:icon.side*.195;height:width;radius:width*.24 }
            }
        }
    }
    Component {
        id: folderArt
        Canvas {
            onVisibleChanged: if (visible) requestPaint()
            property string styleName: icon.skin
            onStyleNameChanged: if (visible) requestPaint()
            onPaint: {
                const c = getContext("2d")
                c.reset()
                if (!visible) return
                c.scale(width/100,height/100)
                if (icon.apple) {
                    const g=c.createLinearGradient(0,0,0,99)
                    g.addColorStop(0,"#4bbdff"); g.addColorStop(1,"#0875e9")
                    c.beginPath(); c.roundedRect(0,0,100,100,22,22); c.fillStyle=g; c.fill(); c.clip()
                    c.beginPath();c.moveTo(62,-2);c.quadraticCurveTo(49,22,43,58)
                    c.lineTo(61,58);c.quadraticCurveTo(56,80,68,102)
                    c.lineTo(103,102);c.lineTo(103,-2);c.closePath();c.fillStyle="#e4f4ff";c.fill()
                    c.strokeStyle="#0d2445";c.lineCap="round";c.lineWidth=4
                    c.beginPath();c.moveTo(28,24);c.lineTo(28,35);c.moveTo(77,24);c.lineTo(77,35);c.stroke()
                    c.beginPath();c.moveTo(16,65);c.quadraticCurveTo(50,86,84,65);c.stroke()
                } else {
                    c.fillStyle=icon.windows?"#e6a11e":"#e65b23"
                    c.beginPath();c.roundedRect(4,10,42,25,6,6);c.fill()
                    c.beginPath();c.roundedRect(4,18,92,67,7,7);c.fill()
                    c.fillStyle=icon.windows?"#fff5c7":"#ded7d6"
                    c.beginPath();c.roundedRect(9,28,82,43,3,3);c.fill()
                    c.fillStyle=icon.windows?"#ffcd4c":"#918888"
                    c.beginPath();c.roundedRect(2,34,96,55,7,7);c.fill()
                    c.fillStyle=icon.windows?"#318ce8":"#57585e"
                    c.beginPath();c.roundedRect(icon.windows?27:41,icon.windows?64:45,icon.windows?46:18,icon.windows?26:4,3,3);c.fill()
                }
            }
        }
    }
    Component {
        id: windowsMark
        Item {
            Grid {
                anchors.centerIn: parent
                columns: 2; spacing: icon.side*.064
                Repeater {
                    model: ["#37b5ff","#23a5fb","#1388ee","#0368de"]
                    Rectangle { required property string modelData; color:modelData; width:icon.side*.468; height:width;radius:width*.075 }
                }
            }
        }
    }
    Component {
        id: desktopMark
        Impl.IconImage {
            readonly property string bundled: "icons/ananta-symbolic.svg"
            property string failedFor: ""
            source: !visible ? "" : failedFor === icon.markPrimary ? bundled : icon.markPrimary
            onVisibleChanged: if (visible) failedFor = ""
            onStatusChanged: if (status === Image.Error && failedFor !== icon.markPrimary)
                failedFor = icon.markPrimary
            sourceSize.width:88; sourceSize.height:88; fillMode:Image.PreserveAspectFit
            color: visible && failedFor === icon.markPrimary ? "white" : "transparent"
        }
    }
}
