pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Controls as Controls
import "NoteRules.js" as NoteRules

FocusScope {
    id:editor
    required property var tools
    DesktopSurface { id: skin; theme:editor.tools.theme }
    readonly property var theme:skin.ui
    readonly property int titleHeight:skin.mac?50:skin.kde?48:62
    readonly property bool centered:skin.mac || skin.ubuntu
    readonly property int topInset:prefs.panelInset("top")
    readonly property int bottomInset:prefs.panelInset("bottom")
    readonly property int leftInset:prefs.panelInset("left")
    readonly property int rightInset:prefs.panelInset("right")
    readonly property var prefs:tools.prefs
    readonly property var desk:tools.host.desk
    readonly property bool timezone:tools.contentPage==="zones"
    readonly property int index:tools.deskIndex
    property string original: ""
    property bool saving: false
    property bool failed: false
    readonly property bool conflict: !timezone && index>=0 && prefs.notes[index]!==original
    readonly property bool creating: index<0 || conflict
    readonly property var matches:{
        const q=search.text.trim().toLowerCase().replace(/ /g,"_")
        if (!q) return desk.zones
        return desk.zones.filter(s=>s.toLowerCase().includes(q))
    }
    property bool remove:false
    property bool arrived:false
    function enter():void {
        if(timezone) {desk.listZones();search.forceActiveFocus()}
        else {
            if (!arrived) original=index>=0 ? prefs.notes[index] || "" : ""
            body.forceActiveFocus()
            body.cursorPosition=body.length
        }
        arrived=true
    }
    function pick(id:string):void {
        const next=prefs.worldZones.slice()
        next[index]=id
        prefs.worldZones=next
        prefs.save()
        tools.dismiss()
    }
    function write():void {
        if (saving || timezone || !arrived) return
        const change=remove && !creating ? NoteRules.removeNote(prefs.notes,index) :
            NoteRules.saveNote(prefs.notes,creating ? -1 : index,body.text)
        if (!change.ok) return
        failed=false
        saving=prefs.saveNotes(change.notes)
        if (!saving) failed=true
    }
    Connections {
        target: editor.prefs
        function onNotesSaved(ok:bool):void {
            if (!editor.saving) return
            editor.saving=false
            editor.failed=!ok
            if (ok && editor.tools.page==="notes") editor.tools.dismiss()
            else if (editor.conflict) editor.remove=false
        }
    }
    function navigate(e:var):void {
        e.accepted=true
        if (saving) return
        if(e.key===Qt.Key_Escape) tools.dismiss()
        else if(timezone && e.key===Qt.Key_Down) list.incrementCurrentIndex()
        else if(timezone && e.key===Qt.Key_Up) list.decrementCurrentIndex()
        else if(e.key===Qt.Key_Return || e.key===Qt.Key_Enter) {
            if(timezone && matches[list.currentIndex]) pick(matches[list.currentIndex])
            else if(!timezone && (e.modifiers & Qt.ControlModifier)) write()
            else e.accepted=false
        } else e.accepted=false
    }
    Rectangle {anchors.fill:parent;color:"#6603040a";MouseArea {anchors.fill:parent;onClicked:if (!editor.saving) editor.tools.dismiss()}}
    Rectangle {
        anchors.centerIn:parent;width:547;height:editor.timezone?527:414
        anchors.horizontalCenterOffset:(editor.leftInset-editor.rightInset)/2
        anchors.verticalCenterOffset:(editor.topInset-editor.bottomInset)/2
        scale:Math.min(1,(editor.width-24-editor.leftInset-editor.rightInset)/width,
            (editor.height-24-editor.topInset-editor.bottomInset)/height)*(editor.arrived?1:.965)
        opacity:editor.arrived?1:0
        Behavior on opacity {NumberAnimation {duration:editor.prefs.millis(145)}}
        Behavior on scale {NumberAnimation {duration:editor.prefs.millis(225);easing.type:Easing.OutCubic}}
        radius:editor.theme.curve;color:Qt.alpha(editor.theme.panelColor,.996)
        border.width:1;border.color:Qt.alpha(editor.theme.accent,.2)
        MouseArea {anchors.fill:parent}
        Rectangle {
            visible:skin.mac || skin.kde || skin.ubuntu
            x:1;y:1;width:parent.width-2;height:editor.titleHeight
            color:editor.theme.chip;topLeftRadius:parent.radius;topRightRadius:parent.radius
            Rectangle {width:parent.width;height:1;anchors.bottom:parent.bottom;color:skin.border}
        }
        DeskLabel {
            x:editor.centered?61:23;y:0;width:editor.centered?425:443;height:editor.titleHeight
            horizontalAlignment:editor.centered?Text.AlignHCenter:Text.AlignLeft
            theme:editor.theme;size:skin.titleSize;weight:skin.kde?590:665
            text:editor.timezone?I18n.t("Fuso horário"):editor.index<0?I18n.t("Nova nota"):editor.remove?I18n.t("Excluir nota?"):I18n.t("Editar nota")
        }
        DeskButton {
            x:skin.mac?11:parent.width-width-13;y:(editor.titleHeight-height)/2
            width:skin.material?40:34;height:width
            bare:!skin.material;roundness:skin.buttonRadius
            enabled:!editor.saving
            theme:editor.theme;glyph:"close";title:I18n.t("Cancelar");onClicked:editor.tools.dismiss()
        }
        Rectangle {
            x:20;y:editor.titleHeight+9;width:507
            height:(editor.timezone?124:322)-y;radius:skin.material?19:skin.buttonRadius
            color:editor.theme.cardColor
            border.width:skin.win?1:search.activeFocus||body.activeFocus?2:1
            border.color:search.activeFocus||body.activeFocus?skin.material?editor.theme.accent:skin.link:skin.border
            Rectangle {
                visible:skin.win && (search.activeFocus || body.activeFocus)
                anchors.bottom:parent.bottom;anchors.horizontalCenter:parent.horizontalCenter
                height:3;width:parent.width-4;radius:2;color:editor.theme.accent
            }
            DeskLabel {x:14;visible:editor.timezone;anchors.verticalCenter:parent.verticalCenter;glyph:"search";theme:editor.theme}
            Controls.TextField {
                id:search
                visible:editor.timezone;x:44;height:parent.height;width:parent.width-x-12
                font.family:editor.theme.family;font.pixelSize:skin.textSize
                placeholderText:I18n.t("Buscar cidade ou região")
                placeholderTextColor:editor.theme.faint;color:editor.theme.ink
                selectionColor:editor.theme.accent;selectedTextColor:editor.theme.accentText
                background:Item{}
                onTextChanged:list.currentIndex=0
                Keys.onPressed:e=>editor.navigate(e)
            }
            Controls.ScrollView {
                visible:!editor.timezone
                anchors.fill:parent;anchors.margins:13
                Controls.TextArea {
                    id:body
                    placeholderText:I18n.t("Escreva uma nota")
                    text:editor.original
                    readOnly:editor.saving
                    textFormat:TextEdit.PlainText
                    wrapMode:TextEdit.Wrap
                    color:editor.theme.ink;placeholderTextColor:editor.theme.faint
                    font.family:editor.theme.family;font.pixelSize:skin.textSize+1
                    selectionColor:editor.theme.accent;selectedTextColor:editor.theme.accentText
                    background:Item{}
                    Keys.onPressed:e=>editor.navigate(e)
                    onTextChanged:editor.remove=false
                }
            }
        }
        ListView {
            id:list;visible:editor.timezone
            x:20;y:137;width:507;height:365;clip:true;spacing:4
            model:editor.matches
            boundsBehavior:Flickable.StopAtBounds;highlightMoveDuration:editor.prefs.millis(90)
            Controls.ScrollBar.vertical:Controls.ScrollBar{}
            delegate:Controls.AbstractButton {
                id:zone
                required property int index
                required property string modelData
                width:495;height:skin.rowHeight;padding:0
                readonly property bool selected:index===list.currentIndex
                hoverEnabled:true;Accessible.name:modelData
                background:Rectangle {radius:skin.material?15:skin.buttonRadius;color:zone.selected?editor.theme.accent:zone.hovered?editor.theme.chip:"transparent"}
                contentItem:DeskLabel {
                    theme:editor.theme;size:skin.textSize;leftPadding:13;text:zone.modelData.replace(/_/g," ")
                    color:zone.selected?editor.theme.accentText:editor.theme.ink
                }
                onClicked:editor.pick(modelData)
            }
            DeskLabel {
                visible:!list.count;theme:editor.theme;anchors.centerIn:parent
                text:editor.desk.zones.length?I18n.t("Nenhum fuso encontrado"):I18n.t("Carregando fusos…")
            }
        }
        DeskLabel {
            x:24;y:352;width:256;visible:!editor.timezone;theme:editor.theme
            text:editor.saving?I18n.t("Salvando…"):body.length>2400?I18n.t("Limite de 2.400 caracteres"):
                editor.prefs.notes.length>=120&&editor.creating?I18n.t("Limite de 120 notas"):
                editor.conflict?I18n.t("A nota mudou fora deste editor"):editor.failed?I18n.t("Não foi possível salvar a nota"):I18n.t("Ctrl + Enter para salvar")
            size:skin.material?14:skin.body;color:body.length>2400||editor.failed||editor.conflict?skin.error:editor.theme.faint
        }
        Row {
            visible:!editor.timezone;enabled:!editor.saving;x:292;y:skin.material?340:346;spacing:9
            DeskButton {
                visible:!editor.creating;theme:editor.theme;width:86;height:skin.material?48:38;roundness:skin.buttonRadius;outline:!skin.material
                glyph:editor.remove?"undo":"delete";title:editor.remove?I18n.t("Voltar"):I18n.t("Excluir")
                onClicked:editor.remove=!editor.remove
            }
            Item {width:86;height:1;visible:editor.creating}
            DeskButton {
                theme:editor.theme;primary:true;width:139;height:skin.material?48:38;roundness:skin.buttonRadius
                text:editor.conflict?I18n.t("Salvar como nova"):editor.remove?I18n.t("Excluir"):I18n.t("Salvar");title:text
                enabled:(editor.remove && !editor.creating) || (body.text.trim().length>0 && body.length<=2400 && (!editor.creating||editor.prefs.notes.length<120))
                onClicked:editor.write()
            }
        }
    }
}
