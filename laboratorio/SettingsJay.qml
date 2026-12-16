pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls.Basic as Controls

Item {
    id: page
    required property var view
    readonly property var editor:view.nativeEditor
    readonly property var skin:view.skin
    readonly property bool keys:editor.group.id==="shortcuts"
    readonly property bool monitors:editor.group.id==="monitors"
    readonly property bool themeColors:editor.group.id==="theme"
    readonly property var categories:["Shell","Janelas","Espaços","Apps e som","Favoritos","Todos"]
    readonly property real margin:skin.pad
    function revealField():void {
        const i=editor.filtered.findIndex(f=>f.id===view.highlight)
        if(i>=0) list.positionViewAtIndex(i,ListView.Center)
    }
    function resetScroll():void { list.positionViewAtBeginning() }
    component Label:DeskLabel { theme:page.skin;size:page.skin.body }
    component Button:SettingsButton { skin:page.skin }

    Item {
        id:context
        x:page.margin;y:page.skin.mac?3:13
        width:page.width-2*x
        height:page.keys || page.monitors || page.themeColors?43:24
        Row {
            width:parent.width
            spacing:3
            Repeater {
                model:page.keys?page.categories:[]
                Button {
                    required property string modelData
                    required property int index
                    width:(context.width-15)/6+(index===3 || index===4?12:-6)
                    text:I18n.t(modelData)
                    textSize:page.skin.mac?12:13
                    primary:page.editor.keyGroup===modelData
                    onClicked:{page.editor.keyGroup=modelData;page.resetScroll()}
                }
            }
        }
        Label {
            visible:!page.keys
            width:parent.width-(page.monitors || page.themeColors?180:0)
            text:page.monitors?I18n.t("Tela atual  ·  ")+page.editor.usedConnector:I18n.t(page.editor.group.help)
            size:page.skin.body;weight:610
            height:page.monitors || page.themeColors?32:20
        }
        Button {
            visible:page.monitors || page.themeColors
            anchors.right:parent.right
            text:page.monitors?I18n.t("Próxima tela"):I18n.t("Usar cores da shell")
            enabled:page.editor.ready && (!page.monitors || (!page.editor.modified && page.editor.monitors.length>1))
            onClicked:page.monitors?page.editor.cycleOutput(1):page.editor.takePalette()
        }
    }
    ListView {
        id:list
        x:page.margin;y:context.y+context.height+5
        width:parent.width-2*x;height:Math.max(1,footer.y-y-9)
        model:page.editor.filtered
        boundsBehavior:Flickable.StopAtBounds
        clip:true;reuseItems:true
        spacing:page.skin.line
        Controls.ScrollBar.vertical:Controls.ScrollBar {width:6}
        delegate:SettingsField {
            required property var modelData
            required property int index
            field:modelData;isJay:true;view:page.view
            width:list.width-6;first:index===0;last:index===list.count-1
        }
    }
    Rectangle {
        id:footer
        y:parent.height-height;width:parent.width;height:page.skin.mac?81:92
        color:"transparent"
        Rectangle {width:parent.width;height:1;color:page.skin.border}
        Label {
            id:note
            x:page.margin;y:6;height:24;width:parent.width-2*x
            text:page.editor.loading?I18n.t("Aguarde…"):page.editor.unavailable || I18n.message(page.editor.status) ||
                (page.editor.modified===0?page.editor.resting:I18n.n(page.editor.modified, "Uma alteração pendente", "%1 alterações pendentes"))
            color:page.editor.failure?page.skin.error:page.skin.muted;size:page.skin.mac?12:13
            Controls.ToolTip.text:text;Controls.ToolTip.visible:over.hovered && truncated
            HoverHandler{id:over}
        }
        Button {
            x:page.margin;y:36
            text:I18n.t("Padrões");hint:I18n.t("Restaurar padrões desta seção");glyph:"restart_alt"
            enabled:page.editor.ready
            onClicked:page.editor.defaults()
        }
        Row {
            anchors.right:parent.right;anchors.rightMargin:page.margin;y:36;spacing:7
            Button {
                objectName:"native-undo"
                text:page.editor.history.length?I18n.t("Desfazer"):I18n.t("Restaurar")
                hint:page.editor.history.length?I18n.t("Desfazer alteração"):I18n.t("Recuperar o último perfil salvo")
                enabled:page.editor.ready && (!!page.editor.history.length || (!page.editor.modified && page.editor.hasBackup))
                onClicked:page.editor.undoDraft()
            }
            Button {
                objectName:"native-reset"
                text:page.editor.failure?I18n.t("Recarregar"):I18n.t("Redefinir")
                enabled:page.editor.backendAvailable && !page.editor.loading && (page.editor.modified>0 || page.editor.failure)
                onClicked:page.editor.request("read")
            }
            Button {
                objectName:"native-save"
                text:page.editor.hyprland || page.skin.kde?I18n.t("Aplicar"):I18n.t("Salvar")
                hint:page.editor.hint
                primary:true
                enabled:page.editor.ready && (page.editor.modified>0 || !page.editor.exists)
                onClicked:page.view.applyJay()
            }
        }
    }
}
