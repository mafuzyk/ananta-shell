pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls as Controls

Item {
    id: desk
    required property var output
    required property var host
    required property var theme
    readonly property var prefs:host.profile
    opacity:prefs.edgeOpacity
    readonly property bool home:prefs.desktopIcon==="home"
    function margin(edge:string):int {
        return (prefs.barEdge===edge ? prefs.barSpace(output) : 0)
            + (prefs.dockVisible(output) && prefs.dockSide===edge ? prefs.dockWidth : 0)
    }
    readonly property int rows: Math.max(1, Math.floor((height-margin("top")-margin("bottom")-12)/92))
    readonly property var shortcuts: prefs.desktopApps.map(key=>prefs.apps.find(app=>app.id===key)).filter(Boolean)
    Repeater {
        model: desk.shortcuts
        delegate: Controls.AbstractButton {
            id: shortcut
            required property int index
            required property var modelData
            readonly property int slot: index+(desk.prefs.desktopIcon==="trash"?1:0)
            x: desk.margin("left")+4+Math.floor(slot/desk.rows)*94
            y: desk.margin("top")+5+(slot%desk.rows)*92
            width: 92; height: 90; padding: 0
            hoverEnabled: true
            Accessible.name: modelData.name
            Accessible.onPressAction: desk.host.tools.fromScreen(modelData.id,desk.output)
            onDoubleClicked: desk.host.tools.fromScreen(modelData.id,desk.output)
            Controls.ToolTip.visible: hovered && label.truncated
            Controls.ToolTip.delay: 500
            Controls.ToolTip.text: modelData.name
            background: Rectangle {
                color: shortcut.hovered?"#29ffffff":"transparent"
                border.color: shortcut.hovered?"#60ffffff":"transparent"
                radius: 3
            }
            contentItem: Item {
                SystemIcon {
                    anchors.horizontalCenter: parent.horizontalCenter
                    y: 4; width: 46; height: width
                    host: desk.host; theme: desk.theme; skin: desk.prefs.barTheme
                    name: shortcut.modelData.id; entry: shortcut.modelData.entry
                }
                Text {
                    id: label
                    y: 53; width: parent.width-4; x: 2
                    text: shortcut.modelData.name; textFormat: Text.PlainText
                    horizontalAlignment: Text.AlignHCenter
                    font.family: desk.theme.family; font.pixelSize: 12
                    color: "white"; style: Text.Outline; styleColor: "#ba000000"
                    wrapMode: Text.Wrap; maximumLineCount: 2; elide: Text.ElideRight
                }
            }
        }
    }
    Loader {
        active:desk.prefs.desktopIcon!=="off"
        x:desk.home ? desk.width-width-desk.margin("right")-13 : desk.margin("left")+4
        y:desk.home ? desk.height-height-desk.margin("bottom")-15 : desk.margin("top")+5
        sourceComponent: Component {
            Rectangle {
                id: link
                width:desk.home ? 104:82;height:desk.home ? 93:80
                radius:desk.home?8:3
                color:mouse.containsMouse?"#29ffffff":"transparent"
                border.color:mouse.containsMouse?"#60ffffff":"transparent"
                Accessible.role:Accessible.Button
                Accessible.name:title.text
                Accessible.onPressAction: launch()
                function launch():void {
                    desk.host.tools.fromScreen(desk.home?"files":"trash",desk.output)
                }
                SystemIcon {
                    visible:desk.home
                    anchors.horizontalCenter:parent.horizontalCenter
                    y:7;width:54;height:width
                    host:desk.host;theme:desk.theme;name:"files";skin:"yaru"
                    DeskLabel {
                        anchors.centerIn:parent;anchors.verticalCenterOffset:7
                        glyph:"home";size:19;color:"#e6e8ed";theme:desk.theme
                    }
                }
                Canvas {
                    visible:!desk.home
                    width:45;height:48
                    anchors.horizontalCenter:parent.horizontalCenter
                    y:4
                    onPaint:{
                        const c=getContext("2d")
                        c.reset()
                        const bg=c.createLinearGradient(2,0,42,0)
                        bg.addColorStop(0,"#a2c3e2");bg.addColorStop(.3,"#f8fcff")
                        bg.addColorStop(.67,"#e5f1f9");bg.addColorStop(1,"#8eb5dd")
                        c.beginPath(); c.moveTo(3,7); c.lineTo(42,7); c.lineTo(37,42)
                        c.quadraticCurveTo(23,49,8,42); c.closePath()
                        c.fillStyle=bg;c.fill();c.strokeStyle="#8dabc4";c.stroke()
                        c.beginPath();c.ellipse(2,2,41,11);c.fillStyle="#eef8ff";c.fill()
                        c.beginPath();c.ellipse(4,4,37,7);c.fillStyle="#acccdf";c.fill()
                    }
                    DeskLabel {anchors.centerIn:parent;anchors.verticalCenterOffset:3;glyph:"recycling";color:"#0976cf";size:23;theme:desk.theme}
                }
                Text {
                    id:title
                    anchors.horizontalCenter:parent.horizontalCenter
                    y:desk.home?65:55
                    text:desk.home?I18n.t("Pasta pessoal"):I18n.t("Lixeira")
                    color:"white";style:Text.Raised;styleColor:"#b0000000"
                    font.family:desk.theme.family;font.pixelSize:desk.home?14:12
                }
                MouseArea {
                    id:mouse;anchors.fill:parent;hoverEnabled:true
                    onDoubleClicked:link.launch()
                }
            }
        }
    }
}
