pragma ComponentBehavior: Bound
import QtQuick

Item {
    id: face
    required property var theme
    required property var host
    readonly property var prefs: host.profile
    readonly property bool stack: prefs.lockClock === "stack"
    readonly property bool slim: prefs.lockClock === "slim"
    readonly property string hour: String(prefs.use24Hour ? host.now.getHours() : host.now.getHours() % 12 || 12).padStart(2, "0")
    readonly property string minute: I18n.locale.toString(host.now, "mm")
    readonly property color light: Qt.tint(theme.accent, "#46ffffff")
    readonly property color white: Qt.tint(theme.ink, "#61ffffff")
    readonly property string label: hour + ":" + minute + (prefs.use24Hour ? "" : " " + I18n.locale.toString(host.now, "AP"))
    implicitWidth: 460
    implicitHeight: stack ? 236 : 161
    Accessible.role: Accessible.StaticText
    Accessible.name: label
    component Numeral: Text {
        required property string part
        required property bool first
        font.family: face.theme.family
        font.weight: face.slim ? 340 : 840
        font.variableAxes: ({"wght":face.slim ? 335 : face.stack ? 900 : 805, "wdth":94})
        font.features: ({"tnum":1})
        font.letterSpacing: face.slim ? -4 : -8
        font.pixelSize: face.stack ? 153 : face.slim ? 144 : 156
        text: part
        height: face.stack ? 116 : face.height
        width: face.stack ? face.width : (face.width-31)/2
        fontSizeMode: Text.HorizontalFit
        minimumPixelSize: 83
        horizontalAlignment: face.stack ? Text.AlignHCenter : first ? Text.AlignRight : Text.AlignLeft
        verticalAlignment: Text.AlignVCenter
        color: face.slim || first ? face.white : face.light
        style: Text.Raised
        styleColor: "#36090513"
        Accessible.ignored: true
        onPartChanged: if (face.visible && face.prefs.motion) lift.restart()
        transform: Translate { id: drift }
        NumberAnimation {
            id: lift
            target: drift; property: "y"; from: 8; to: 0
            duration: 235; easing.type: Easing.OutCubic
        }
    }
    Numeral { part: face.hour; first: true; x: face.stack ? 0 : -6 }
    Numeral { part: face.minute; first: false; x: face.stack ? 0 : face.width-width; y: face.stack ? 113 : 0 }
    Column {
        visible: !face.stack
        anchors.centerIn: parent
        anchors.verticalCenterOffset: 5
        spacing: face.slim ? 30 : 21
        Repeater {
            model: 2
            Petal {
                required property int index
                width: face.slim ? 13 : 23
                height: width; lobes: 6; depth: face.slim ? 0 : .075
                tone: face.slim ? face.white : face.theme.tertiary
                rotation: index*30
            }
        }
    }
}
