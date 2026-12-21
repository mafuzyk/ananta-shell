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
        ({key:"barStyle",label:I18n.t("Formato da barra"),values:["islands","floating","flush","clear","inset","concave"]}),
        ({key:"controlsTheme",label:I18n.t("Estilo dos controles"),values:["material","apple","fluent","breeze","yaru"]}),
        ({key:"launcherMode",label:I18n.t("Lançador"),values:["radial","list","grid","kickoff","start","launchpad","overview","spaces"]}),
        ({key:"panelCurve",label:I18n.t("Cantos dos painéis"),values:["soft","round","square"]}),
        ({key:"panelTone",label:I18n.t("Tom dos painéis"),values:["dark","tinted","glass"]}),
        ({key:"settingsTheme",label:I18n.t("Estilo dos ajustes"),values:["auto","material","apple","fluent","breeze","yaru"]}),
        ({key:"calendarTheme",label:I18n.t("Estilo do calendário"),values:["auto","material","apple","fluent","breeze","yaru"]}),
        ({key:"widgetTone",label:I18n.t("Tom dos widgets"),values:["tonal","subtle","varied"]}),
        ({key:"widgetLayout",label:I18n.t("Layout dos widgets"),values:["sides","center","column","canvas"]}),
        ({key:"dockStyle",label:I18n.t("Estilo do dock"),values:["cards","glass","rail"]}),
        ({key:"dockMode",label:I18n.t("Modo do dock"),values:["off","fixed","hover"]}),
        ({key:"animationSpeed",label:I18n.t("Velocidade das animações"),values:[75,100,125,150]})
    ]
    readonly property var presetNames:["ananta","windows81","material","apple","fluent","breeze","yaru"]
    readonly property var presetValues:({
        ananta:{lookId:"ananta",barTheme:"material",controlsTheme:"material",settingsTheme:"material",calendarTheme:"material",wallpaperTheme:"material",dashboardTheme:"material",lockTheme:"material",notificationsTheme:"material",switcherTheme:"material",barStyle:"concave",launcherMode:"radial",panelCurve:"round",panelTone:"glass",widgetTone:"tonal",widgetLayout:"sides",dockStyle:"glass",dockMode:"hover",animationSpeed:100},
        windows81:{lookId:"system:windows81",barTheme:"fluent",controlsTheme:"fluent",settingsTheme:"fluent",calendarTheme:"fluent",wallpaperTheme:"fluent",dashboardTheme:"fluent",lockTheme:"fluent",notificationsTheme:"fluent",switcherTheme:"fluent",barStyle:"flush",launcherMode:"grid",panelCurve:"square",panelTone:"glass",widgetTone:"tonal",widgetLayout:"canvas",dockStyle:"cards",dockMode:"off",animationSpeed:100},
        material:{barTheme:"material",controlsTheme:"material",settingsTheme:"material",calendarTheme:"material",wallpaperTheme:"material",dashboardTheme:"material",lockTheme:"material",notificationsTheme:"material",switcherTheme:"material"},
        apple:{barTheme:"apple",controlsTheme:"apple",settingsTheme:"apple",calendarTheme:"apple",wallpaperTheme:"apple",dashboardTheme:"apple",lockTheme:"apple",notificationsTheme:"apple",switcherTheme:"apple"},
        fluent:{barTheme:"fluent",controlsTheme:"fluent",settingsTheme:"fluent",calendarTheme:"fluent",wallpaperTheme:"fluent",dashboardTheme:"fluent",lockTheme:"fluent",notificationsTheme:"fluent",switcherTheme:"fluent"},
        breeze:{barTheme:"breeze",controlsTheme:"breeze",settingsTheme:"breeze",calendarTheme:"breeze",wallpaperTheme:"breeze",dashboardTheme:"breeze",lockTheme:"breeze",notificationsTheme:"breeze",switcherTheme:"breeze"},
        yaru:{barTheme:"yaru",controlsTheme:"yaru",settingsTheme:"yaru",calendarTheme:"yaru",wallpaperTheme:"yaru",dashboardTheme:"yaru",lockTheme:"yaru",notificationsTheme:"yaru",switcherTheme:"yaru"}
    })
    property var base: ({})
    property var history: History.create({})
    modal:true;focus:true;closePolicy:Controls.Popup.NoAutoClose
    padding:0
    parent:editor.view?.Controls.Overlay.overlay || null
    width:Math.min(parent ? parent.width-32 : 720,720);height:Math.min(parent ? parent.height-32 : 620,620)
    anchors.centerIn:parent
    background:Rectangle {
        radius:editor.skin.radius
        color:editor.skin.bg
        border.width:1
        border.color:editor.skin.border
    }
    function snapshot():var {
        const result={barScreenGap:prefs.barScreenGap,barGapBeforeConcave:prefs.barGapBeforeConcave}
        for (const field of choices) result[field.key]=prefs[field.key]
        for (const name of Object.keys(presetValues))
            for (const key of Object.keys(presetValues[name])) result[key]=prefs[key]
        return result
    }
    function withBarTransition(prev:var,next:var):var {
        if (prev.barStyle!==next.barStyle) {
            if (next.barStyle==="concave") {
                next.barGapBeforeConcave=prev.barScreenGap
                next.barScreenGap=0
            } else if (prev.barStyle==="concave") {
                if (prev.barGapBeforeConcave>=0) next.barScreenGap=prev.barGapBeforeConcave
                next.barGapBeforeConcave=-1
            }
        }
        return next
    }
    function applyDraft(values:var):void {
        for (const key of Object.keys(values)) { const value=values[key]; prefs[key] = value }
    }
    function preview(key:string,value:var):void {
        if (history.current[key]===value) return
        const next=withBarTransition(history.current,Object.assign({},history.current,{[key]:value}))
        history=History.record(history,next);applyDraft(next)
    }
    function applyPreset(name:string):void {
        const next=withBarTransition(history.current,Object.assign({},history.current,presetValues[name] || {}))
        history=History.record(history,next);applyDraft(next)
    }
    function undo():void { history=History.undo(history);applyDraft(history.current) }
    function redo():void { history=History.redo(history);applyDraft(history.current) }
    function cancel():void { applyDraft(base);close();view.dialog="" }
    function accept():void { prefs.save();close();view.dialog="" }
    onOpened: { base=snapshot();history=History.create(base) }
    onClosed: if (view.dialog==="visual") view.dialog=""
    contentItem: Item {
        Column {
            anchors.fill:parent
            anchors.margins:20
            spacing:12
            Text { text:I18n.t("Editor visual");color:editor.skin.ink;font.pixelSize:24;font.bold:true }
            Text { text:I18n.t("As mudanças aparecem imediatamente e só são gravadas ao aplicar.");color:editor.skin.muted;wrapMode:Text.Wrap;width:parent.width }
            Flickable {
                id:fieldScroll
                width:parent.width
                height:Math.max(120,editor.height-184)
                clip:true
                boundsBehavior:Flickable.StopAtBounds
                contentWidth:width
                contentHeight:fieldsCol.implicitHeight
                Controls.ScrollBar.vertical: Controls.ScrollBar { width:6 }
                Column {
                    id:fieldsCol
                    width:fieldScroll.width-14
                    spacing:12
                    Flow {
                        width:parent.width;spacing:6
                        Repeater {
                            model:editor.presetNames
                            delegate:Controls.Button {
                                required property string modelData
                                text:modelData==="windows81"?"Windows 8.1":modelData==="ananta"?"Ananta":modelData
                                onClicked:editor.applyPreset(modelData)
                            }
                        }
                    }
                    Repeater {
                        model:editor.choices
                        delegate:Row {
                            required property var modelData
                            width:parent.width;spacing:10
                            Text { width:parent.width-210;text:I18n.t(modelData.label);color:editor.skin.ink;verticalAlignment:Text.AlignVCenter;elide:Text.ElideRight }
                            Controls.ComboBox {
                                width:200;model:modelData.values
                                currentIndex:modelData.values.indexOf(editor.history.current[modelData.key])
                                onActivated:index=>editor.preview(modelData.key,modelData.values[index])
                            }
                        }
                    }
                }
            }
            Item {
                width:parent.width
                height:Math.max(leftActions.implicitHeight,rightActions.implicitHeight)
                Row {
                    id:leftActions
                    anchors.left:parent.left
                    anchors.verticalCenter:parent.verticalCenter
                    spacing:8
                    Controls.Button { text:I18n.t("Desfazer");enabled:editor.history.past.length>0;onClicked:editor.undo() }
                    Controls.Button { text:I18n.t("Refazer");enabled:editor.history.future.length>0;onClicked:editor.redo() }
                }
                Row {
                    id:rightActions
                    anchors.right:parent.right
                    anchors.verticalCenter:parent.verticalCenter
                    spacing:8
                    Controls.Button { text:I18n.t("Cancelar");onClicked:editor.cancel() }
                    Controls.Button { text:I18n.t("Aplicar");onClicked:editor.accept() }
                }
            }
        }
    }
}
