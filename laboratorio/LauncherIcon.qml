pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls.impl as Impl

// One renderer for the live button, the editor and the native docks. An icon
// changes artwork only. The registered launcher action remains independent.
Item {
    id: icon
    required property var host
    required property var theme
    readonly property var prefs: host.profile
    property string kind: prefs.launcherIcon
    property string skin: prefs.barTheme
    property bool tinted: prefs.launcherIconTint
    property color ink: theme.accent
    property color neutral: theme.ink
    property string path: prefs.launcherIconPath
    readonly property string choice: kind!=="auto" ? kind :
        ({breeze:"plasma",fluent:"windows",apple:"macos",yaru:"ubuntu"})[skin] || "ananta"
    readonly property bool fromFile: choice==="custom" || choice==="distro"
    readonly property string url: {
        switch (choice) {
        case "distro": return host.fileUrl(host.distro?.logo || "")
        case "custom": return host.fileUrl(path)
        case "macos": return "icons/apple.svg"
        case "ubuntu": return "icons/ubuntu.svg"
        case "ananta": return tinted ? "icons/ananta-symbolic.svg" : "icons/ananta.png"
        default: return ""
        }
    }
    readonly property bool fallback: fromFile && (!url || art.status===Image.Error)
    readonly property real edge: Math.min(width,height)
    readonly property color pigment: tinted ? ink : choice==="macos" ? neutral :
        choice==="ubuntu" ? (kind==="auto" ? neutral : "#ed612c") : "transparent"
    Accessible.ignored: true

    Impl.IconImage {
        id: art
        objectName: "launcher-art"
        anchors.centerIn: parent
        width: icon.edge; height: width
        source: icon.visible ? icon.url : ""
        sourceSize: Qt.size(Math.max(1, Math.round(width*2)),Math.max(1, Math.round(height*2)))
        fillMode: Image.PreserveAspectFit
        color: icon.pigment
        asynchronous: icon.fromFile
        visible: !!icon.url && !icon.fallback
        mipmap: true
    }
    Impl.IconImage {
        anchors.fill: parent
        visible: icon.fallback
        source: visible ? "icons/ananta-symbolic.svg" : ""
        sourceSize: Qt.size(96,96)
        fillMode: Image.PreserveAspectFit
        color: icon.ink
    }
    Grid {
        anchors.centerIn: parent
        visible: icon.choice==="windows"
        columns: 2; spacing: Math.max(1,Math.round(icon.edge*.065))
        Repeater {
            model: icon.choice==="windows" ? ["#37b5ff","#23a5fb","#1388ee","#0368de"] : []
            Rectangle {
                required property string modelData
                width: (icon.edge-parent.spacing)/2; height: width
                color: icon.tinted ? icon.ink : modelData
                radius: width*.07
            }
        }
    }
    // Three progressively larger circles and the Plasma chevron, independent
    // of the installed desktop icon theme.
    Item {
        visible: icon.choice==="plasma"
        anchors.centerIn: parent
        width: icon.edge; height: width
        Repeater {
            model: icon.choice==="plasma" ? [[.28,.155,.11,"#fa8865"],[.17,.47,.21,"#28b7ed"],[.51,.81,.325,"#25be9b"]] : []
            Rectangle {
                required property var modelData
                x: icon.edge*modelData[0]-width/2; y: icon.edge*modelData[1]-height/2
                width: icon.edge*modelData[2]; height: width; radius: width/2
                color: icon.tinted ? icon.ink : modelData[3]
            }
        }
        Repeater {
            model: icon.choice==="plasma" ? [-1,1] : []
            Rectangle {
                required property int modelData
                x: icon.edge*.73-width/2; y: icon.edge*(.335+modelData*.112)-height/2
                width: icon.edge*.445; height: icon.edge*.133
                rotation: -modelData*45
                color: icon.tinted ? icon.ink : icon.neutral
            }
        }
    }
    DeskLabel {
        anchors.centerIn: parent; visible: icon.choice==="grid"
        theme: icon.theme; glyph:"apps"; size: Math.round(icon.edge*1.1)
        color: icon.tinted ? icon.ink : icon.neutral
    }
}
