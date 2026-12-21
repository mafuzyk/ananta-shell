pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls.Basic as Controls
import "SettingsCatalog.js" as Catalog

Column {
    id:gallery
    required property var view
    readonly property var skin:view.skin
    readonly property var prefs:view.prefs
    readonly property bool custom: prefs.customLooks.some(item=>item.id===prefs.lookId)
    readonly property int count:width<510?2:3
    property int section:prefs.lookId.startsWith("system:")?0:prefs.lookId.startsWith("web:")?2:
        prefs.lookId.startsWith("end4:")?3:1
    property string query:""
    property string origin:"all"
    readonly property int pageSize:18
    property int limit:pageSize
    readonly property var sourceOrigins:[["all",I18n.t("Todos")],["pctrade","pctrade"],["blapples","Blapples"],["downloaded",I18n.t("Baixados")]]
    function normalize(value:string):string {
        return String(value||"").normalize("NFD").replace(/[\u0300-\u036f]/g,"").toLowerCase().trim()
    }
    function matchesOrigin(item:var):bool {
        const source=item&&item.source||({})
        if(origin==="pctrade") return source.repo==="pctrade/end4-pCpresets"
        if(origin==="blapples") return source.repo==="Blapples/wallpapers"
        if(origin==="downloaded") return source.downloaded===true||!!item.data
        return true
    }
    readonly property var filteredWeb:{
        const terms=normalize(query).split(/\s+/).filter(Boolean)
        return (prefs.webLooks||[]).filter(item=>{
            if(!matchesOrigin(item)) return false
            if(!terms.length) return true
            const source=item.source||({})
            const haystack=normalize([item.name,source.name,source.author,source.id,source.repo,source.scheme,source.namedScheme].filter(Boolean).join(" "))
            return terms.every(term=>haystack.includes(term))
        })
    }
    readonly property var entries:section===2?filteredWeb.slice(0,limit):
        [prefs.systemLooks,prefs.ownLooks,prefs.webLooks,prefs.localLooks][section]
    readonly property int remaining:section===2?Math.max(0,filteredWeb.length-entries.length):0
    onSectionChanged:limit=pageSize
    spacing:14
    component Button:SettingsButton {skin:gallery.skin}
    component Word:DeskLabel {theme:gallery.skin;size:gallery.skin.body}
    function save():void {
        if (prefs.storeLook(name.text,view.dialog==="replace")) {
            view.dialog=""
            section=1
        }
    }
    function edit(operation:string):void {
        prefs.styleNotice=""
        view.dialog=operation
        name.text=operation==="new"?"":prefs.currentLook.name
        name.forceActiveFocus();name.selectAll()
    }
    Shortcut {
        enabled:!!gallery.view.dialog && !gallery.view.host.tools.recording && !gallery.view.overlay
        sequence:"Esc";onActivated:gallery.view.dialog=""
    }
    Row {
        width:parent.width;spacing:6
        Repeater {
            model:[I18n.t("Sistemas"),I18n.t("Meus"),"Web","end4-pC"]
            Button {
                required property string modelData
                required property int index
                text:modelData;width:(gallery.width-62)/4
                primary:gallery.section===index
                onClicked:{gallery.view.dialog="";gallery.section=index;gallery.limit=gallery.pageSize}
            }
        }
    Button {width:38;glyph:"refresh";hint:I18n.t("Atualizar temas");onClicked:gallery.prefs.refreshLooks()}
    }
    AppearanceEditor {
        view:gallery.view
        visible: gallery.view.dialog === "visual"
    }
    Row {
        visible:gallery.section===2
        width:parent.width;spacing:6
        Controls.TextField {
            id:webSearch
            width:parent.width;height:33;maximumLength:64
            text:gallery.query
            Accessible.name:I18n.t("Buscar");placeholderText:I18n.t("Buscar")
            color:gallery.skin.ink;placeholderTextColor:gallery.skin.muted
            selectionColor:gallery.skin.accent;selectedTextColor:gallery.skin.accentText
            background:Rectangle {
                color:gallery.skin.button;radius:6;border.width:1
                border.color:webSearch.activeFocus?gallery.skin.accent:Qt.alpha(gallery.skin.ink,.16)
            }
            onTextChanged:{ if(gallery.query!==text){gallery.query=text;gallery.limit=gallery.pageSize} }
        }
    }
    Row {
        visible:gallery.section===2
        width:parent.width;spacing:6
        Repeater {
            model:gallery.section===2?gallery.sourceOrigins:[]
            Button {
                required property var modelData
                text:modelData[1]
                width:(gallery.width-3*6)/4
                primary:gallery.origin===modelData[0]
                onClicked:{gallery.origin=modelData[0];gallery.limit=gallery.pageSize}
            }
        }
    }
    SettingsGroup {
        width:parent.width;view:gallery.view
        block:Catalog.group("",[Catalog.pick("settingsTone","Modo",Catalog.modes,"dark_mode"),
            Catalog.pick("settingsTheme","Estilo dos ajustes",Catalog.linked,"settings","Automático acompanha o estilo da barra"),
            Catalog.toggle("dynamicColors","Cores dinâmicas do papel de parede","palette","Puxa a paleta do wallpaper mesmo em presets de sistema ou end4"),
            Catalog.pick("includeBackdrop","Aplicar estilo",[[true,"Completo"],[false,"Só layout"]],"wallpaper",
                gallery.prefs.includeBackdrop?"Inclui fundo, paleta, avatar e retrato.":"Mantém seu fundo, sua paleta e suas fotos."),
            Catalog.toggle("widgetGlass",I18n.t("Vidro nos widgets"),"blur_on"),
            Catalog.toggle("includeZones","Usar fusos do preset end4","public","Com a opção desligada, seus relógios mantêm as cidades escolhidas.")])
    }
    DesktopAppPicker {
        width:parent.width; prefs:gallery.prefs; ink:gallery.skin.ink; surface:gallery.skin.button
        accent:gallery.skin.accent; accentText:gallery.skin.accentText
    }
    Row {
        visible:!gallery.view.dialog
        spacing:6
        Button {text:I18n.t("Salvar como novo");onClicked:gallery.edit("new")}
        Button {visible:gallery.custom;text:I18n.t("Atualizar");onClicked:gallery.edit("replace")}
        Button {text:I18n.t("Editar visualmente");onClicked:gallery.view.dialog="visual"}
        Button {visible:gallery.custom;hint:I18n.t("Excluir tema");glyph:"delete";onClicked:gallery.edit("remove")}
        Button {
            glyph:"undo";hint:I18n.t("Desfazer troca de tema");enabled:!!gallery.prefs.previousLook || gallery.prefs.preparing
            onClicked:gallery.prefs.preparing ? gallery.prefs.cancelLook() : gallery.prefs.undoLook()
        }
        Button {glyph:"import_export";hint:I18n.t("Perfis da shell");onClicked:gallery.view.go("profiles","")}
    }
    Row {
        visible:!!gallery.view.dialog && gallery.view.dialog!=="visual";width:parent.width;spacing:7
        Controls.TextField {
            id:name
            width:gallery.width-saveButton.width-cancel.width-14
            enabled:gallery.view.dialog!=="remove"
            height:33;maximumLength:32
            Accessible.name:I18n.t("Nome do tema");placeholderText:I18n.t("Nome do tema")
            color:gallery.skin.ink;placeholderTextColor:gallery.skin.muted
            selectionColor:gallery.skin.accent;selectedTextColor:gallery.skin.accentText
            background:Rectangle {color:gallery.skin.button;radius:6;border.width:1;border.color:gallery.skin.accent}
            onAccepted:gallery.save()
        }
        Button {id:cancel;text:I18n.t("Cancelar");onClicked:gallery.view.dialog=""}
        Button {
            id:saveButton;text:gallery.view.dialog==="remove"?I18n.t("Excluir"):I18n.t("Salvar");primary:true
            onClicked:{
                if(gallery.view.dialog==="remove") {gallery.prefs.removeLook();gallery.view.dialog=""}
                else gallery.save()
            }
        }
    }
    Word {
        width:parent.width;visible:!!text;color:gallery.skin.muted
        text:I18n.message(gallery.prefs.styleNotice) || (!gallery.entries.length ?
            (gallery.section===3 ? I18n.t("Nenhum tema encontrado no cache do end4-pC.") :
            gallery.section===2 && gallery.filteredWeb.length===0 && (gallery.prefs.webLooks||[]).length ? I18n.t("Nenhum resultado") :
            I18n.t("Lendo temas…")):"")
    }
    Grid {
        visible:gallery.entries.length>0
        columns:gallery.count;spacing:10
        Repeater {
            model:gallery.entries
            LookThumbnail {
                required property var modelData
                width:Math.floor((gallery.width-(gallery.count-1)*10)/gallery.count)
                height:Math.round(width*.594)+24
                item:modelData;view:gallery.view
            }
        }
    }
    Button {
        visible:gallery.section===2 && gallery.remaining>0
        width:parent.width
        glyph:"expand_more"
        text:I18n.t("Mostrar mais")+" ("+gallery.remaining+")"
        onClicked:gallery.limit=Math.min(gallery.filteredWeb.length,gallery.limit+gallery.pageSize)
    }
    SettingsGroup {
        width:parent.width;view:gallery.view
        block:Catalog.group("Combinar estilos",[
            Catalog.pick("barTheme","Barra",Catalog.families,"view_compact"),
            Catalog.pick("controlsTheme","Controles rápidos",Catalog.families,"tune"),
            Catalog.pick("calendarTheme","Calendário",Catalog.linked,"calendar_month"),
            Catalog.pick("dashboardTheme","Dashboard",Catalog.linked,"space_dashboard"),
            Catalog.pick("wallpaperTheme","Seletor de fundos",Catalog.linked,"wallpaper"),
            Catalog.pick("lockTheme","Tela de bloqueio",Catalog.linked,"lock"),
            Catalog.pick("notificationsTheme","Notificações",Catalog.linked,"notifications"),
            Catalog.pick("switcherTheme","Alt+Tab",Catalog.linked,"filter_none"),
            ...(gallery.view.host.tools.previewCapable ? [
                Catalog.toggle("titleOnly","Mostrar só nomes","text_fields"),
                ...(!gallery.prefs.titleOnly ? [Catalog.toggle("showThumbnails","Miniaturas das janelas","photo","Uma prévia ao abrir o Alt+Tab, sem gravar imagens.")] : [])
            ] : []),
            Catalog.pick("launcherMode","Lançador",Catalog.faces,"apps"),
            Catalog.jump("bar","Dock e posição da barra","","view_sidebar"),
            Catalog.jump("workbench",Catalog.editorLabel(gallery.skin.name),"","dashboard_customize")
        ])
    }
}
