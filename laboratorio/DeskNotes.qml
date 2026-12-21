pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls as Controls

Rectangle {
    id:doc
    required property var wall
    required property bool tasks
    readonly property var theme:wall.theme
    readonly property var prefs:wall.prefs
    readonly property string today:Qt.formatDate(wall.now,"yyyy-MM-dd")
    readonly property var items:tasks?prefs.todos.filter(t=>t.date===today):prefs.notes
    function add():void {
        if(tasks) wall.host.tools.day(wall.now,wall.output)
        else wall.host.tools.note(-1,wall.output)
    }
    color:wall.surface;radius:Math.min(30,theme.curve)
    DeskLabel {theme:doc.theme;text:doc.tasks?I18n.t("Tarefas"):I18n.t("Notas");x:19;y:16;size:21;weight:595}
    DeskButton {
        id:notepadBtn
        visible:!doc.tasks;theme:doc.theme;title:I18n.t("Bloco de notas");glyph:"notes"
        width:39;height:39;x:178;y:11;roundness:13
        onClicked: doc.wall.host.tools.fromTrigger ? doc.wall.host.tools.fromTrigger("notepad", doc.wall.output, notepadBtn)
            : doc.wall.host.tools.fromScreen("notepad", doc.wall.output)
    }
    DeskButton {theme:doc.theme;title:doc.tasks?I18n.t("Adicionar tarefa"):I18n.t("Nova nota");glyph:"add";width:39;height:39;x:223;y:11;roundness:13;onClicked:doc.add()}
    ListView {
        id:rows;x:12;y:59;width:252;height:180;spacing:6;model:doc.items;clip:true
        boundsBehavior:Flickable.StopAtBounds
        delegate:Controls.AbstractButton {
            id:row
            required property int index
            required property var modelData
            readonly property color tone:doc.wall.varied?[doc.theme.accent,doc.theme.secondary,doc.theme.tertiary][index%3]:doc.theme.accent
            width:252;height:55;padding:0;hoverEnabled:true
            Accessible.name:label.text
            background:Rectangle {radius:17;color:row.hovered?Qt.lighter(row.tone,1.1):row.tone}
            contentItem:Item {
                DeskLabel {theme:doc.theme;x:11;height:parent.height;size:21;visible:doc.tasks
                    glyph:row.modelData?.done?"check_circle":"radio_button_unchecked";color:doc.theme.accentText}
                DeskLabel {
                    id:label;theme:doc.theme;x:doc.tasks?39:13;height:parent.height;width:parent.width-x-12
                    text:doc.tasks?row.modelData.name:String(row.modelData).split("\n")[0]
                    size:15;weight:550;color:doc.theme.accentText
                    font.strikeout:doc.tasks && !!row.modelData.done
                }
            }
            onClicked:{
                if(!doc.tasks) { doc.wall.host.tools.note(index,doc.wall.output);return }
                doc.prefs.toggleTask(modelData.uid)
            }
            HoverHandler {cursorShape:Qt.PointingHandCursor}
        }
        Controls.ScrollBar.vertical:Controls.ScrollBar{}
    }
    Rectangle {
        visible:!doc.items.length;x:12;y:59;width:252;height:180;radius:20;color:doc.wall.inset
        Column {
            anchors.centerIn:parent;spacing:10
            DeskLabel {theme:doc.theme;glyph:doc.tasks?"task_alt":"edit_note";size:38;anchors.horizontalCenter:parent.horizontalCenter}
            DeskLabel {theme:doc.theme;text:doc.tasks?I18n.t("Adicionar tarefa"):I18n.t("Escrever uma nota");size:15}
        }
        MouseArea {anchors.fill:parent;cursorShape:Qt.PointingHandCursor;onClicked:doc.add()}
    }
}
