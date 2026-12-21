pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls.Basic as Controls
import "EditorHistory.js" as History

Controls.Popup {
    id: editor
    required property var view
    readonly property var prefs: view.prefs
    readonly property var skin: view.skin
    readonly property var choices: [
        ({key:"barTheme",label:I18n.t("Estilo da barra"),values:["material","apple","fluent","breeze","yaru"]}),
        ({key:"controlsTheme",label:I18n.t("Estilo dos controles"),values:["material","apple","fluent","breeze","yaru"]}),
        ({key:"settingsTheme",label:I18n.t("Estilo dos ajustes"),values:["auto","material","apple","fluent","breeze","yaru"]}),
        ({key:"calendarTheme",label:I18n.t("Estilo do calendário"),values:["auto","material","apple","fluent","breeze","yaru"]}),
        ({key:"widgetTone",label:I18n.t("Tom dos widgets"),values:["tonal","subtle","varied"]}),
        ({key:"widgetLayout",label:I18n.t("Layout dos widgets"),values:["sides","center","column","canvas"]}),
        ({key:"dockStyle",label:I18n.t("Estilo do dock"),values:["cards","glass","rail"]}),
        ({key:"dockMode",label:I18n.t("Modo do dock"),values:["off","fixed","hover"]})
    ]
    readonly property var presetNames:["material","apple","fluent","breeze","yaru"]
    readonly property var presetValues:({
        material:{barTheme:"material",controlsTheme:"material",settingsTheme:"material",calendarTheme:"material",wallpaperTheme:"material",dashboardTheme:"material",lockTheme:"material",notificationsTheme:"material",switcherTheme:"material"},
        apple:{barTheme:"apple",controlsTheme:"apple",settingsTheme:"apple",calendarTheme:"apple",wallpaperTheme:"apple",dashboardTheme:"apple",lockTheme:"apple",notificationsTheme:"apple",switcherTheme:"apple"},
        fluent:{barTheme:"fluent",controlsTheme:"fluent",settingsTheme:"fluent",calendarTheme:"fluent",wallpaperTheme:"fluent",dashboardTheme:"fluent",lockTheme:"fluent",notificationsTheme:"fluent",switcherTheme:"fluent"},
        breeze:{barTheme:"breeze",controlsTheme:"breeze",settingsTheme:"breeze",calendarTheme:"breeze",wallpaperTheme:"breeze",dashboardTheme:"breeze",lockTheme:"breeze",notificationsTheme:"breeze",switcherTheme:"breeze"},
        yaru:{barTheme:"yaru",controlsTheme:"yaru",settingsTheme:"yaru",calendarTheme:"yaru",wallpaperTheme:"yaru",dashboardTheme:"yaru",lockTheme:"yaru",notificationsTheme:"yaru",switcherTheme:"yaru"}
    })
    property var base: ({})
    property var history: History.create({})
    modal:true;focus:true;closePolicy:Controls.Popup.NoAutoClose
    width:Math.min(parent ? parent.width-32 : 720,720);height:Math.min(parent ? parent.height-32 : 620,620)
    anchors.centerIn:Overlay.overlay
    function snapshot():var {
        const result={};
        for (const field of choices) result[field.key]=prefs[field.key]
        for (const name of Object.keys(presetValues.material)) result[name]=prefs[name]
        return result
    }
    function applyDraft(values:var):void {
        for (const key of Object.keys(values)) { const value=values[key]; prefs[key] = value }
    }
    function preview(key:string,value:var):void {
        if (history.current[key]===value) return
        const next=Object.assign({},history.current);next[key]=value
        history=History.record(history,next);applyDraft(next)
    }
    function applyPreset(name:string):void {
        const next=Object.assign({},history.current,presetValues[name] || {})
        history=History.record(history,next);applyDraft(next)
    }
    function undo():void { history=History.undo(history);applyDraft(history.current) }
    function redo():void { history=History.redo(history);applyDraft(history.current) }
    function cancel():void { applyDraft(base);close();view.dialog="" }
    function accept():void { prefs.save();close();view.dialog="" }
    onOpened: { base=snapshot();history=History.create(base) }
    onClosed: if (view.dialog==="visual") view.dialog=""
    contentItem: Column {
        spacing:12;padding:20
        Text { text:I18n.t("Editor visual");color:editor.skin.ink;font.pixelSize:24;font.bold:true }
        Text { text:I18n.t("As mudanças aparecem imediatamente e só são gravadas ao aplicar.");color:editor.skin.muted;wrapMode:Text.Wrap;width:parent.width }
        Flow { width:parent.width;spacing:6
            Repeater { model:editor.presetNames
                delegate:Controls.Button { required property string modelData;text:modelData;onClicked:editor.applyPreset(modelData) }
            }
        }
        Repeater {
            model:editor.choices
            delegate:Row {
                required property var modelData
                width:parent.width;spacing:10
                Text { width:parent.width-210;text:I18n.t(modelData.label);color:editor.skin.ink;verticalAlignment:Text.AlignVCenter }
                Controls.ComboBox {
                    width:200;model:modelData.values
                    currentIndex:model.indexOf(editor.history.current[modelData.key])
                    onActivated:index=>editor.preview(modelData.key,modelData.values[index])
                }
            }
        }
        Row { spacing:8
            Controls.Button { text:I18n.t("Desfazer");enabled:editor.history.past.length>0;onClicked:editor.undo() }
            Controls.Button { text:I18n.t("Refazer");enabled:editor.history.future.length>0;onClicked:editor.redo() }
            Item { width:Math.max(1,parent.width-420);height:1 }
            Controls.Button { text:I18n.t("Cancelar");onClicked:editor.cancel() }
            Controls.Button { text:I18n.t("Aplicar");onClicked:editor.accept() }
        }
    }
}
