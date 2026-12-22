pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls.Basic as Controls
import "EditorHistory.js" as History

import "SettingsCatalog.js" as Catalog

FocusScope {
    id: editor
    required property var view
    readonly property var prefs: view.prefs
    readonly property var skin: view.skin
    readonly property var choices: [
        ({key:"barTheme",label:I18n.t("Estilo da barra"),values:["material","apple","fluent","breeze","yaru"]}),
        ({key:"barEdge",label:I18n.t("Posição da barra"),values:["top","bottom","left","right"]}),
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
    function snapshot():var {
        const result={positions:prefs.positions,widgetsVisible:prefs.widgetsVisible,barScreenGap:prefs.barScreenGap,barGapBeforeConcave:prefs.barGapBeforeConcave}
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
        layout.draft=values.positions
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
    readonly property var host:view.host
    readonly property bool dirty:JSON.stringify(history.current)!==JSON.stringify(base)
    property int section:0
    property bool inspector:true
    property bool onRight:false
    readonly property var groups:[
        ["palette",I18n.t("Temas"),[]],
        ["dock_to_bottom",I18n.t("Barra e dock"),["barTheme","barEdge","barStyle","dockStyle","dockMode"]],
        ["apps",I18n.t("Lançador"),["launcherMode","controlsTheme","calendarTheme"]],
        ["widgets",I18n.t("Widgets"),["widgetTone","widgetLayout"]],
        ["tune",I18n.t("Interface"),["panelCurve","panelTone","settingsTheme","animationSpeed"]]
    ]
    function label(value:var):string {
        if (typeof value==="number") return value+"%"
        const known=Catalog.linked.concat(Catalog.faces,Catalog.edges).find(pair=>pair[0]===value)
        if (known) return I18n.t(known[1])
        const names={ananta:"Ananta",windows81:"Windows 8.1",islands:"Ilhas",floating:"Flutuante",flush:"Inteira",clear:"Transparente",inset:"Recuada",concave:"Côncava",soft:"Suaves",round:"Redondos",square:"Retos",dark:"Escura",tinted:"Tonal",glass:"Vidro",tonal:"Tonal",subtle:"Sutil",varied:"Variado",sides:"Laterais",center:"Centro",column:"Coluna",canvas:"Livre",cards:"Cartões",rail:"Trilho",off:"Desativado",fixed:"Fixo",hover:"Ao passar o mouse"}
        return I18n.t(names[value] || value)
    }
    function cancel():void {
        applyDraft(base)
        prefs.visualBase=null
        view.dialog=""
    }
    function accept():void {
        prefs.visualBase=null
        if (dirty) prefs.save()
        view.dialog=""
    }
    Component.onCompleted:{
        base=snapshot();history=History.create(base);prefs.visualBase=base
        layout.reset();editor.forceActiveFocus()
    }
    Component.onDestruction:{
        if (prefs?.visualBase) {
            for (const key of Object.keys(base)) prefs[key]=base[key]
            prefs.visualBase=null
        }
    }
    Keys.onEscapePressed:cancel()
    Shortcut { sequence:"Ctrl+Z";onActivated:editor.undo() }
    Shortcut { sequence:"Ctrl+Shift+Z";onActivated:editor.redo() }
    Shortcut { sequence:"Ctrl+S";onActivated:editor.accept() }
    component Action:SettingsButton { skin:editor.skin;height:36 }
    component Surface:Rectangle { color:editor.skin.bg;radius:editor.skin.radius;border.color:editor.skin.border }
    Rectangle { anchors.fill:parent;color:editor.skin.bg }
    Image {
        anchors.fill:parent;source:editor.host.fileUrl(editor.host.activePath)
        sourceSize.width:Math.min(3200,editor.width);fillMode:Image.PreserveAspectCrop;asynchronous:true;autoTransform:true
    }
    DesktopBar {
        enabled:false;visible:editor.prefs.barVisible
        x:editor.prefs.barEdge==="right"?parent.width-width:0
        y:editor.prefs.barEdge==="bottom"?parent.height-height:0
        width:editor.prefs.vertical?implicitWidth:parent.width
        height:editor.prefs.vertical?parent.height:implicitHeight
        output:editor.host.tools.output || editor.host.output
        host:editor.host;theme:editor.view.theme
    }
    DesktopWidgets {
        id:layout
        anchors.fill:parent;host:editor.host;theme:editor.view.theme;editing:true
        visible:editor.prefs.widgetsVisible
        onPlacementFinished:{
            if (JSON.stringify(draft)!==JSON.stringify(editor.history.current.positions))
                editor.preview("positions",draft)
        }
    }
    Surface {
        id:toolbar
        anchors.horizontalCenter:parent.horizontalCenter
        y:editor.prefs.panelInset("top")+12;width:actions.width+16;height:52
        Row {
            id:actions;anchors.centerIn:parent;spacing:6
            Action { glyph:"tune";text:editor.width>900?I18n.t("Modo de edição"):"";hint:I18n.t("Modo de edição");primary:editor.inspector;onClicked:editor.inspector=!editor.inspector }
            Action { glyph:"undo";hint:I18n.t("Desfazer");enabled:editor.history.past.length>0;onClicked:editor.undo() }
            Action { glyph:"redo";hint:I18n.t("Refazer");enabled:editor.history.future.length>0;onClicked:editor.redo() }
            DeskLabel { theme:editor.skin;visible:editor.width>760;height:36;size:13;color:editor.skin.muted;text:editor.dirty?I18n.t("Alterações pendentes"):I18n.t("Sem alterações") }
            Action { text:I18n.t("Cancelar");onClicked:editor.cancel() }
            Action { glyph:"check";text:editor.dirty?I18n.t("Aplicar"):I18n.t("Concluir");primary:true;onClicked:editor.accept() }
        }
    }
    Surface {
        id:panel
        visible:editor.inspector
        width:Math.min(354,editor.width-32);height:Math.min(630,editor.height-y-editor.prefs.panelInset("bottom")-12)
        x:editor.onRight?editor.width-width-editor.prefs.panelInset("right")-12:editor.prefs.panelInset("left")+12
        y:toolbar.y+toolbar.height+10
        Row {
            x:12;y:12;spacing:4
            Repeater {
                model:editor.groups
                Action {
                    required property var modelData
                    required property int index
                    width:46;glyph:modelData[0];hint:modelData[1];primary:index===editor.section;plain:true
                    Accessible.selected:primary
                    onClicked:{editor.section=index;scroll.contentY=0}
                }
            }
            Action {glyph:"swap_horiz";hint:I18n.t("Trocar lado");plain:true;onClicked:editor.onRight=!editor.onRight}
            Action {glyph:"close";hint:I18n.t("Ocultar painel");plain:true;onClicked:editor.inspector=false}
        }
        DeskLabel {x:16;y:60;theme:editor.skin;size:20;weight:650;text:editor.groups[editor.section][1]}
        Flickable {
            id:scroll
            x:14;y:98;width:parent.width-24;height:parent.height-y-12;clip:true
            contentWidth:width;contentHeight:fields.implicitHeight;boundsBehavior:Flickable.StopAtBounds
            Controls.ScrollBar.vertical:Controls.ScrollBar {width:5}
            Column {
                id:fields;width:scroll.width-8;spacing:14
                Grid {
                    visible:editor.section===0;columns:2;spacing:10
                    Repeater {
                        model:editor.section===0?editor.presetNames:[]
                        SettingsTile {
                            required property string modelData
                            width:(fields.width-10)/2;height:108;view:editor.view;path:"";mode:"look"
                            title:editor.label(modelData);checkmark:true;tone:editor.skin.dark?"dark":"light"
                            spec:Object.assign({},editor.history.current,editor.presetValues[modelData])
                            chosen:editor.presetNames.find(n=>Object.keys(editor.presetValues[n]).every(k=>editor.history.current[k]===editor.presetValues[n][k]))===modelData
                            onClicked:editor.applyPreset(modelData)
                        }
                    }
                }
                Action {
                    visible:editor.section===3;width:parent.width;glyph:"widgets"
                    text:editor.prefs.widgetsVisible?I18n.t("Ocultar widgets"):I18n.t("Mostrar widgets")
                    onClicked:editor.preview("widgetsVisible",!editor.prefs.widgetsVisible)
                }
                Repeater {
                    model:editor.choices.filter(c=>editor.groups[editor.section][2].includes(c.key))
                    Column {
                        id:field
                        required property var modelData
                        width:fields.width;spacing:6
                        DeskLabel {theme:editor.skin;size:14;weight:600;text:field.modelData.label}
                        Flow {
                            width:parent.width;spacing:5
                            Repeater {
                                model:field.modelData.values
                                Action {
                                    required property var modelData
                                    text:editor.label(modelData);primary:editor.history.current[field.modelData.key]===modelData
                                    glyph:primary?"check":"";width:Math.max(implicitWidth,(fields.width-5)/2)
                                    Accessible.selected:primary
                                    onClicked:editor.preview(field.modelData.key,modelData)
                                }
                            }
                        }
                    }
                }
            }
        }
    }
}
