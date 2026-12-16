pragma ComponentBehavior: Bound
import QtQuick
import Quickshell

Rectangle {
    id:box
    required property var wall
    readonly property var theme:wall.theme
    readonly property var desk:wall.desk
    color:wall.surface;radius:Math.min(30,theme.curve)
    DeskLabel {
        theme:box.theme;anchors.horizontalCenter:parent.horizontalCenter;y:16;size:11
        text:"PNG   ·   JPG   ·   WEBP   ·   AVIF   ·   BMP";weight:590;color:box.theme.faint
    }
    Rectangle {
        x:15;y:41;width:246;height:145;radius:24
        color:drop.containsDrag?box.theme.accentText:box.wall.inset
        border.width:drop.containsDrag?3:1;border.color:box.theme.accent
        Column {
            anchors.centerIn:parent;spacing:6
            DeskLabel {
                theme:box.theme;anchors.horizontalCenter:parent.horizontalCenter;size:30
                glyph:box.desk.converting?"schedule":box.desk.destination?"folder_open":"add_photo_alternate"
            }
            DeskLabel {
                theme:box.theme;width:214;horizontalAlignment:Text.AlignHCenter
                maximumLineCount:3;wrapMode:Text.WordWrap;size:15
                text:I18n.message(box.desk.conversion) || I18n.t("Solte imagens aqui ou\nclique para escolher")
            }
        }
        MouseArea {
            anchors.fill:parent;cursorShape:Qt.PointingHandCursor;enabled:!box.desk.converting
            onClicked:{
                if(box.desk.destination){
                    Qt.openUrlExternally(box.wall.host.fileUrl(box.desk.destination))
                    box.desk.destination="";box.desk.conversion=""
                } else {
                    box.wall.host.tools.output = box.wall.output
                    box.wall.host.chooseLocal("convert")
                }
            }
        }
        DropArea {
            id:drop
            anchors.fill:parent;enabled:!box.desk.converting && !box.wall.editing
            onDropped:event=>{
                if(!event.hasUrls) return
                const files=Array.from(event.urls,u=>box.wall.host.localPath(u.toString())).filter(path=>path)
                if(!files.length) return
                box.desk.convert(files)
                event.acceptProposedAction()
            }
        }
    }
    Row {
        x:14;y:198;spacing:4
        Repeater {
            model:["webp","png","jpg","avif"]
            DeskButton {
                id:key;required property string modelData
                theme:box.theme;title:I18n.t("Converter para ")+modelData.toUpperCase();width:59;height:40;primary:box.desk.format===modelData
                enabled:!box.desk.converting
                contentItem:DeskLabel {theme:box.theme;text:key.modelData.toUpperCase();size:12;color:key.ink;horizontalAlignment:Text.AlignHCenter}
                onClicked:{box.desk.format=modelData;box.desk.destination="";box.desk.conversion=""}
            }
        }
    }
}
