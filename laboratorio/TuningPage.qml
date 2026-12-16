pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls.Basic as C
import "SettingsCatalog.js" as Catalog
import "Looks.js" as Looks
import "DayCycle.js" as Cycle

// One form for all five settings families. The renderer has no separate
// persistence or desktop commands. The catalog is bundled with the shell.
FocusScope {
    id: root
    required property var theme
    property var skin: null
    readonly property var prefs: theme.model.profile
    readonly property var groups: prefs.tuneGroups
    readonly property bool material: !skin
    readonly property bool wide: width >= 755
    readonly property int radius: material ? Math.min(theme.curve,22) : skin.radius
    readonly property int small: material ? Math.min(theme.curve,13) : skin.corner
    readonly property int fontSize: material ? 15 : skin.body
    readonly property var ui: skin || theme
    readonly property color soft: skin ? skin.muted : theme.faint
    readonly property color fill: skin ? skin.surface : Qt.alpha(ui.ink,.055)
    readonly property color edge: skin ? skin.border : Qt.alpha(ui.ink,.13)
    readonly property color tint: skin ? skin.link : theme.accent
    readonly property bool english: I18n.code==="en"
    readonly property bool interacting: search.activeFocus || !!editing || !!query
    readonly property bool filterPending: !!query && !editing && !search.activeFocus
    property var editing: null
    property string group: groups[0]?.id || ""
    property bool changedOnly: false
    property string mark: ""
    property int buttonSlot: 1
    readonly property string query: Catalog.normalized(search.text)
    readonly property bool hyprland: theme.model.compositor?.backend==="hyprland"
    readonly property var rows: {
        const out=[]
        const terms=query.split(/\s+/).filter(Boolean)
        for (const g of groups) {
            if (!terms.length && g.id!==group) continue
            for (const f of g.fields) {
                if (f.slot && !terms.length && !changedOnly && f.slot!==buttonSlot) continue
                if (changedOnly && !changed(f)) continue
                if (terms.length) {
                    const choices=f.choices?f.choices.map(o=>(o[1]||"")+" "+(o[2]||"")).join(" "):""
                    const words=Catalog.normalized([f.id,f.title,f.en,g.title,g.en,f.tip,f.hint,choices,f.slot?"Botão "+f.slot+" Button "+f.slot:""].join(" "))
                    if (!terms.every(t=>words.includes(t))) continue
                }
                out.push(f)
            }
        }
        return out
    }
    function changed(f:var):bool {
        return Object.prototype.hasOwnProperty.call(f.local ? prefs.deviceOptions : prefs.tuning, f.id)
    }
    function title(item:var):string {
        const text=(english?item?.en:item?.title) || ""
        return item?.slot && (query || changedOnly) ? I18n.t("Botão %1",[item.slot])+" · "+text : text
    }
    function delayInactive(f:var):bool {
        return (f.id==="barRevealDelay" || f.id==="barHideDelay") && !prefs.setup.barHide
    }
    function fieldInactive(f:var):bool {
        if (delayInactive(f)) return true
        if (f.id==="frameCustomColor") return prefs.setup.frameColorMode!=="custom"
        if (f.id==="captureHyprland" || f.id==="clipHyprland") return !hyprland
        return false
    }
    function describe(f:var):string {
        if (delayInactive(f)) return I18n.t("Ative a ocultação automática para ajustar este atraso.")
        const notes=[]
        if ((f.id==="captureHyprland" || f.id==="clipHyprland") && !hyprland) notes.push(I18n.t("Só no Hyprland"))
        if (f.id==="weatherAuto" && !theme.model.desktopMode) notes.push(I18n.t("Ativo na sessão da área de trabalho"))
        return [english?f.hint:f.tip, f.local ? I18n.t("Só neste computador") : ""].concat(notes).filter(Boolean).join(" · ")
    }
    function select(id:string):void {
        neutralFocus.forceActiveFocus()
        search.clear()
        group=id
        rail.revealGroup()
        list.positionViewAtBeginning()
    }
    function reveal(id:string):void {
        const g=groups.find(g=>g.fields.some(f=>f.id===id))
        if (!g) return
        changedOnly=false
        if (prefs.tuneIndex[id]?.slot) buttonSlot=prefs.tuneIndex[id].slot
        select(g.id)
        mark=id
        clearMark.restart()
        Qt.callLater(function(){
            const index=rows.findIndex(f=>f.id===id)
            if (index>=0) list.positionViewAtIndex(index,ListView.Contain)
        })
    }
    function cancelInput():void {
        if (editing) editing.cancelEdit()
        else {search.clear();neutralFocus.forceActiveFocus()}
    }
    function find():void {search.forceActiveFocus();search.selectAll()}
    onRowsChanged: if (list) list.positionViewAtBeginning()
    Item {id:neutralFocus}
    Timer {id:clearMark;interval:1800;onTriggered:root.mark=""}
    Shortcut {
        sequence:"Esc"
        enabled:root.material && root.filterPending && root.visible && root.enabled &&
            !root.theme.model.folderDialog && !root.theme.model.tools.page && !root.theme.model.tools.recording
        onActivated:root.cancelInput()
    }
    Shortcut {
        sequence:"Ctrl+F"; enabled:root.material && root.visible && root.enabled && !root.theme.model.folderDialog &&
            !root.theme.model.tools.page && !root.theme.model.tools.recording
        onActivated:root.find()
    }
    component Label: Text {
        textFormat:Text.PlainText
        font.family:root.ui.family
        font.pixelSize:root.fontSize
        color:root.ui.ink
        elide:Text.ElideRight
        verticalAlignment:Text.AlignVCenter
    }
    component Glyph: Label {
        font.family:root.theme.symbolFamily
        font.features:({"liga":1})
        font.pixelSize:20
        horizontalAlignment:Text.AlignHCenter
        Accessible.ignored:true
        elide:Text.ElideNone
        clip:true
        maximumLineCount:1
    }
    component SmallButton:C.AbstractButton {
        id:btn
        required property string glyph
        property bool selected:false
        implicitWidth:33;implicitHeight:33
        hoverEnabled:true
        focusPolicy:Qt.StrongFocus
        opacity:enabled?1:.36
        Accessible.name:text
        C.ToolTip.visible:(hovered || visualFocus) && !pressed;C.ToolTip.text:text;C.ToolTip.delay:440
        Keys.onReturnPressed:click()
        Keys.onEnterPressed:click()
        background:Rectangle {
            color:btn.selected?root.ui.accent:btn.down?Qt.alpha(root.tint,.23):btn.hovered?Qt.alpha(root.ui.ink,.115):"transparent"
            radius:root.material?height/2:root.small
            border.width:btn.visualFocus?2:0;border.color:root.tint
        }
        contentItem:Glyph {text:btn.glyph;color:btn.selected?root.ui.accentText:root.soft}
    }
    component Edit:C.TextField {
        id:input
        height:36
        selectByMouse:true
        leftPadding:11;rightPadding:9
        font.family:root.ui.family;font.pixelSize:root.fontSize
        color:root.ui.ink
        placeholderTextColor:root.soft
        selectionColor:root.ui.accent
        selectedTextColor:root.ui.accentText
        background:Rectangle {
            color:Qt.alpha(root.ui.ink,.055);radius:root.small
            border.width:input.activeFocus?2:1;border.color:input.activeFocus?root.tint:root.edge
        }
    }
    component Select:C.ComboBox {
        id:box
        required property var options
        required property string current
        signal choose(string key)
        model:options.map(o=>o[root.english?2:1])
        currentIndex:options.findIndex(o=>o[0]===current)
        height:36
        leftPadding:12;rightPadding:30
        onActivated:i=>{if (options[i]) choose(options[i][0])}
        font.family:root.ui.family;font.pixelSize:root.fontSize
        palette.window:root.skin?root.skin.bg:root.theme.panelColor
        palette.base:root.skin?root.skin.bg:root.theme.panelColor
        palette.button:root.skin?root.skin.bg:root.theme.panelColor
        palette.windowText:root.ui.ink
        palette.buttonText:root.ui.ink
        palette.text:root.ui.ink
        palette.highlight:root.ui.accent
        palette.highlightedText:root.ui.accentText
        indicator:Glyph {x:box.width-width-7;y:(box.height-height)/2;text:"expand_more";color:root.soft}
        background:Rectangle {
            color:Qt.alpha(root.ui.ink,box.hovered?.115:.054)
            radius:root.small;border.width:box.visualFocus?2:1;border.color:box.visualFocus?root.tint:root.edge
        }
        contentItem:Label {text:box.displayText}
        delegate:C.ItemDelegate {
            id:opt
            required property var modelData
            required property int index
            width:ListView.view?.width || box.width
            height:36
            highlighted:index===box.highlightedIndex
            contentItem:Label {text:opt.modelData;color:opt.highlighted?root.ui.accentText:root.ui.ink}
            background:Rectangle { color:opt.highlighted?root.ui.accent:opt.hovered?Qt.alpha(root.ui.ink,.08):"transparent";radius:root.small }
        }
    }
    component Switch:C.AbstractButton {
        id:sw
        required property bool on
        width:root.material?51:42;height:34
        Accessible.name:text;Accessible.checkable:true;Accessible.checked:on
        focusPolicy:Qt.StrongFocus
        Keys.onReturnPressed:click()
        background:Item {
            Rectangle {
                width:parent.width;height:root.material?29:23;anchors.centerIn:parent
                radius:height/2;color:sw.on?root.ui.accent:Qt.alpha(root.ui.ink,.16)
                border.width:sw.visualFocus?2:sw.on?0:1;border.color:sw.visualFocus?root.ui.ink:root.soft
                Rectangle {
                    height:parent.height-8;width:height;radius:height/2;anchors.verticalCenter:parent.verticalCenter
                    color:sw.on?root.ui.accentText:root.soft
                    x:sw.on?parent.width-width-4:4
                    Behavior on x { NumberAnimation {duration:root.prefs.millis(145);easing.type:Easing.OutCubic} }
                }
            }
        }
    }
    component NumberField:Row {
        id:counter
        required property var field
        required property int value
        readonly property int step:field.step||1
        readonly property bool useTheme:value<0 || (value===0 && ["barTextSize","barIconSize","noticeWidth","noticeTitleSize","noticeBodySize"].includes(field.id))
        readonly property string label:root.title(field)
        spacing:2
        SmallButton {
            text:I18n.t("Reduzir %1",[counter.label]);glyph:"remove";autoRepeat:true
            enabled:counter.value>counter.field.min
            onClicked:root.prefs.setTune(counter.field.id,counter.value-counter.step)
        }
        Edit {
            id:digits
            objectName:"tune-input-"+counter.field.id
            Accessible.name:counter.label
            width:82;height:33;horizontalAlignment:Text.AlignHCenter
            leftPadding:3;rightPadding:3
            placeholderText:counter.useTheme?I18n.t("Padrão do tema"):""
            maximumLength:24
            readonly property bool clock:!!counter.field.clock
            readonly property int number:clock?Cycle.minutes(text):/^-?\d+$/.test(text.trim())?Number(text):-2147483648
            readonly property bool valid:!activeFocus || Looks.validPreference(counter.field,number)
            readonly property string display:counter.useTheme?I18n.t("Padrão do tema"):clock?Cycle.time(counter.value):String(counter.value)+counter.field.unit
            readonly property string plain:clock?Cycle.time(counter.value):String(counter.value)
            font.pixelSize:!activeFocus && display.length>9?10:!activeFocus && display.length>7?12:root.fontSize
            font.features:({"tnum":1})
            color:valid?root.ui.ink:root.skin?.error || "#ffb4ab"
            C.ToolTip.visible:!valid
            C.ToolTip.text:clock?"00:00 – 23:59":counter.field.min+" – "+counter.field.max+counter.field.unit+"  (±"+counter.step+")"
            Component.onCompleted:text=display
            onDisplayChanged:if (!activeFocus) text=display
            property bool cancelling:false
            function cancelEdit():void {cancelling=true;neutralFocus.forceActiveFocus();cancelling=false}
            function move(direction:int):void {
                const n=Math.max(counter.field.min,Math.min(counter.field.max,(valid?number:counter.value)+direction*counter.step))
                text=clock?Cycle.time(n):String(n)
                selectAll()
            }
            onActiveFocusChanged:{
                if (activeFocus) {
                    root.editing=digits
                    text=counter.useTheme?"":plain
                    selectAll()
                } else {
                    if (root.editing===digits) root.editing=null
                    if (!cancelling && Looks.validPreference(counter.field,number))
                        root.prefs.setTune(counter.field.id,number)
                    text=display
                }
            }
            onAccepted:if (valid) neutralFocus.forceActiveFocus()
            Keys.onEscapePressed:cancelEdit()
            Keys.onUpPressed:move(1)
            Keys.onDownPressed:move(-1)
        }
        SmallButton {
            text:I18n.t("Aumentar %1",[counter.label]);glyph:"add";autoRepeat:true
            enabled:counter.value<counter.field.max
            onClicked:root.prefs.setTune(counter.field.id,counter.value+counter.step)
        }
    }
    component Order:Column {
        id:order
        required property var f
        readonly property var values:root.prefs.setup[f.id]
        readonly property var rest:f.choices.filter(o=>!values.includes(o[0]))
        function move(i:int,j:int):void {
            if (i===j || i<0 || j<0 || i>=values.length || j>=values.length) return
            const out=values.slice()
            out.splice(j,0,out.splice(i,1)[0])
            root.prefs.setTune(f.id,out)
        }
        function assign(i:int,id:string):void {
            const out=values.slice(),at=out.indexOf(id)
            if (at>=0) out[at]=out[i]
            out[i]=id
            root.prefs.setTune(f.id,out)
        }
        spacing:4
        Repeater {
            model:order.values.length
            Column {
                id:place
                required property int index
                readonly property string key:order.values[index] || ""
                readonly property string label:order.f.choices.find(o=>o[0]===key)?.[root.english?2:1] || key
                readonly property bool hiddenSlot: order.f.id==="controlTiles" && index>=4 && root.prefs.controlsTheme==="material"
                spacing:2
                Label {
                    visible:place.hiddenSlot
                    width:order.width
                    color:root.soft
                    font.pixelSize:root.fontSize-2
                    text:I18n.t("Oculto no Material")
                }
                Row {
                    spacing:4
                    Select {
                        width:order.width-74-(del.visible?37:0)
                        objectName:"tune-slot-"+order.f.id+"-"+place.index
                        options:order.f.choices;current:place.key
                        Accessible.name:root.title(order.f)+" "+(place.index+1)
                        Accessible.description:place.hiddenSlot ? I18n.t("Oculto no Material") : ""
                        onChoose:key=>order.assign(place.index,key)
                    }
                    SmallButton {
                        objectName:"tune-up-"+order.f.id+"-"+place.index
                        enabled:place.index>0
                        text:I18n.t("Mover para cima")+" · "+place.label;glyph:"arrow_upward"
                        onClicked:order.move(place.index,place.index-1)
                    }
                    SmallButton {
                        objectName:"tune-down-"+order.f.id+"-"+place.index
                        enabled:place.index<order.values.length-1
                        text:I18n.t("Mover para baixo")+" · "+place.label;glyph:"arrow_downward"
                        onClicked:order.move(place.index,place.index+1)
                    }
                    SmallButton {
                        id:del;visible:order.values.length>order.f.min
                        text:I18n.t("Remover %1",[place.label]);glyph:"remove_circle"
                        onClicked:root.prefs.setTune(order.f.id,order.values.filter((k,i)=>i!==place.index))
                    }
                }
            }
        }
        SmallButton {
            text:order.f.id==="powerMenuActions"?I18n.t("Adicionar ação"):I18n.t("Adicionar atalho")
            glyph:"add";selected:true
            visible:order.values.length<order.f.max && order.rest.length>0
            onClicked:root.prefs.setTune(order.f.id,order.values.concat([order.rest[0][0]]))
        }
    }
    component RowField:Rectangle {
        id:row
        required property var modelData
        required property int index
        readonly property var f:modelData
        readonly property var value:root.prefs.setup[f.id]
        readonly property bool changed:root.changed(f)
        readonly property bool inactive:root.fieldInactive(f)
        readonly property bool order:f.type==="order"
        readonly property bool custom:!!f.type && !order
        readonly property bool stack:order || (width<370 && typeof value!=="boolean") || (custom && width<650)
        readonly property int pad:root.material?17:root.skin.mac?12:14
        readonly property real controlWidth:stack?width-2*pad:typeof value==="boolean"?53:
            typeof value==="number"?(width>605 && !f.clock ? Math.min(320,width*.445):152):Math.min(300,width*.43)
        readonly property bool first:index===0
        readonly property bool last:index===list.count-1
        readonly property bool separate:root.material || !!root.skin?.win
        objectName:"tune-field-"+f.id
        width:Math.max(0,list.width-9)
        height:stack ? copyBlock.height+control.height+2*pad+12 : Math.max(root.material ? 66 : root.skin.height,copyBlock.height+22,control.height+14)
        color:root.mark===f.id?Qt.alpha(root.tint,.20):root.fill
        topLeftRadius:first?root.radius:separate?root.small:0
        topRightRadius:topLeftRadius
        bottomLeftRadius:last?root.radius:separate?root.small:0
        bottomRightRadius:bottomLeftRadius
        border.width:root.mark===f.id?2:root.skin?.win?1:0
        border.color:root.mark===f.id?root.tint:root.edge
        Rectangle {visible:!row.first && !row.separate;height:1;width:parent.width-2*row.pad;x:row.pad;color:root.edge}
        Column {
            id:copyBlock
            x:row.pad; y:row.stack?row.pad:(parent.height-height)/2
            width:reset.x-x-5
            spacing:3
            Label {
                width:parent.width;text:root.title(row.f);font.weight:root.material?570:480
                wrapMode:Text.WordWrap;maximumLineCount:3
            }
            Label {
                width:parent.width;text:root.describe(row.f);visible:!!text
                color:root.soft;font.pixelSize:root.fontSize-2
                wrapMode:Text.Wrap;maximumLineCount:5
            }
        }
        SmallButton {
            id:reset
            objectName:"tune-reset-"+row.f.id
            x:(row.stack?parent.width-row.pad:control.x-5)-width
            y:row.stack?Math.max(3,row.pad+(copyBlock.height-height)/2):(parent.height-height)/2
            glyph:"restart_alt";text:I18n.t("Restaurar %1",[root.title(row.f)])
            visible:row.changed
            onClicked:root.prefs.setTune(row.f.id,row.f.value)
        }
        Loader {
            id:control
            enabled:!row.inactive
            opacity:enabled ? 1 : .42
            width:row.controlWidth
            x:parent.width-row.pad-width;y:row.stack?copyBlock.y+copyBlock.height+12:(parent.height-height)/2
            sourceComponent:row.f.type==="iconTheme"?iconThemeEntry:row.f.type==="alarms"?alarmEntry:row.f.multi?multiEntry:row.order?listEntry:row.f.choices?choiceEntry:row.custom?textEntry:
                typeof row.f.value==="boolean"?boolEntry:intEntry
        }
        Component {
            id: iconThemeEntry
            Column {
                id: picker
                spacing: 5
                readonly property var service: root.theme.model.appThemes ?? null
                readonly property var options: {
                    const defaults = I18n.t("Padrão do sistema")
                    const list = [["", defaults, defaults]]
                    const themes = service?.themes || []
                    for (const item of themes) {
                        const name = themes.some(t => t.id !== item.id && t.name === item.name)
                            ? item.name + " · " + item.id : item.name
                        list.push([item.id, name, name])
                    }
                    if (row.value && !list.some(t => t[0] === row.value))
                        list.push([row.value, row.value, row.value])
                    return list
                }
                readonly property string note: {
                    if (!service?.allowed) return I18n.t("Indisponível")
                    if (service.busy) return I18n.t("Carregando…")
                    if (service.error === "missing") return I18n.t("Tema ausente. Usando o padrão do sistema.")
                    if (service.error === "empty") return I18n.t("Nenhum tema de ícones disponível.")
                    if (service.error === "no-match") return I18n.t("Sem ícones correspondentes. Usando o padrão.")
                    if (service.error) return I18n.t("Não foi possível ler os ícones. Tente novamente.")
                    return ""
                }
                Row {
                    spacing: 5
                    width: parent.width
                    Select {
                        id: chooser
                        objectName: "tune-appIconTheme"
                        width: Math.max(32, parent.width - rescan.width - 5)
                        options: picker.options
                        current: row.value
                        enabled: !!picker.service?.allowed
                        Accessible.name: root.title(row.f)
                        Accessible.description: picker.note || displayText
                        onChoose: key => {
                            if (enabled && (!key || picker.service.themes.some(t => t.id === key)))
                                root.prefs.setTune(row.f.id, key)
                        }
                        Connections {
                            target: chooser.popup
                            function onAboutToShow(): void {
                                if (!picker.service?.listed) picker.service?.discover()
                            }
                        }
                    }
                    SmallButton {
                        id: rescan
                        objectName: "tune-appIconTheme-refresh"
                        glyph: "refresh"
                        text: I18n.t("Procurar temas de ícones")
                        enabled: !!picker.service?.allowed && !picker.service.busy
                        onClicked: picker.service.discover()
                    }
                }
                Label {
                    objectName: "tune-appIconTheme-status"
                    width: parent.width
                    visible: !!text
                    text: picker.note
                    color: root.soft
                    font.pixelSize: root.fontSize - 2
                    wrapMode: Text.Wrap
                    maximumLineCount: 3
                }
                Row {
                    spacing: 8
                    visible: !picker.note && children.length > 1
                    Repeater {
                        model: picker.service?.allowed ? Object.values(picker.service.icons).slice(0, 4) : []
                        Image {
                            required property string modelData
                            objectName: "tune-icon-sample"
                            width: 26; height: 26
                            sourceSize.width: 26; sourceSize.height: 26
                            fillMode: Image.PreserveAspectFit
                            cache: false; asynchronous: true
                            source: root.theme.model.fileUrl(modelData)
                            Accessible.ignored: true
                        }
                    }
                }
            }
        }
        Component {
            id:alarmEntry
            C.AbstractButton {
                id:alarms
                objectName:"tune-clockAlarms"
                implicitHeight:36
                hoverEnabled:true;focusPolicy:Qt.StrongFocus
                text:row.value?.length?I18n.t("Editar alarmes (%1)",[row.value.length]):I18n.t("Configurar alarmes")
                Accessible.name:text
                onClicked:root.theme.model.tools.action("alarms",true)
                Keys.onReturnPressed:click()
                background:Rectangle {
                    color:Qt.alpha(root.tint,alarms.hovered?.21:.10)
                    radius:root.material?height/2:root.small
                    border.width:alarms.visualFocus?2:0;border.color:root.tint
                }
                contentItem:Label {text:alarms.text;color:root.tint;horizontalAlignment:Text.AlignHCenter}
            }
        }
        Component {
            id:boolEntry
            Item {
                implicitHeight:34
                Switch {
                    objectName:"tune-"+row.f.id;anchors.right:parent.right
                    on:!!row.value;text:root.title(row.f)
                    onClicked:root.prefs.setTune(row.f.id,!on)
                }
            }
        }
        Component {
            id:choiceEntry
            Select {
                objectName:"tune-"+row.f.id
                options:row.f.choices;current:row.value;Accessible.name:root.title(row.f)
                onChoose:key=>root.prefs.setTune(row.f.id,key)
            }
        }
        Component {id:listEntry;Order {f:row.f}}
        Component {
            id:multiEntry
            Flow {
                spacing:5
                Repeater {
                    model:row.f.choices
                    delegate:C.AbstractButton {
                        id:chip
                        required property var modelData
                        readonly property string key:modelData[0]
                        readonly property bool on:row.value.includes(key)
                        objectName:"tune-"+row.f.id+"-"+key
                        implicitWidth:tag.implicitWidth+28;implicitHeight:34
                        hoverEnabled:true
                        enabled:on?row.value.length>row.f.min:row.value.length<row.f.max
                        opacity:enabled?1:.68
                        text:modelData[root.english?2:1]
                        Accessible.name:text;Accessible.checkable:true;Accessible.checked:on
                        Keys.onReturnPressed:click()
                        background:Rectangle {
                            radius:root.material?17:root.small
                            color:chip.on?root.ui.accent:Qt.alpha(root.ui.ink,chip.hovered ? .145 : .055)
                            border.width:chip.visualFocus?2:1
                            border.color:chip.visualFocus?root.ui.ink:chip.on?"transparent":root.edge
                        }
                        contentItem:Label {
                            id:tag;text:chip.text;horizontalAlignment:Text.AlignHCenter
                            color:chip.on?root.ui.accentText:root.ui.ink
                            font.weight:chip.on?620:470
                        }
                        onClicked:root.prefs.setTune(row.f.id,on?row.value.filter(x=>x!==key):row.value.concat([key]))
                    }
                }
            }
        }
        Component {
            id:intEntry
            Item {
                implicitHeight:33
                C.Slider {
                    id:track
                    visible:width>78 && !row.f.clock
                    width:Math.max(0,stepper.x-10)
                    height:33
                    from:row.f.min;to:row.f.max;stepSize:row.f.step||1
                    snapMode:C.Slider.SnapAlways
                    value:row.value
                    leftPadding:9;rightPadding:9
                    Accessible.name:root.title(row.f)
                    objectName:"tune-slider-"+row.f.id
                    onMoved:if (!pressed) root.prefs.setTune(row.f.id,Math.round(value))
                    onPressedChanged:if (!pressed && visible) root.prefs.setTune(row.f.id,Math.round(value))
                    background:Rectangle {
                        x:track.leftPadding;y:(track.height-height)/2
                        width:track.availableWidth
                        height:root.material?7:4;radius:height/2;color:Qt.alpha(root.ui.ink,.13)
                        Rectangle {height:parent.height;width:parent.width*track.visualPosition;radius:parent.radius;color:root.tint}
                    }
                    handle:Rectangle {
                        x:track.leftPadding+(track.availableWidth-width)*track.visualPosition
                        y:(track.height-height)/2
                        width:track.pressed?19:16;height:width;radius:width/2
                        color:root.tint;border.color:root.ui.ink;border.width:track.visualFocus?2:0
                    }
                }
                NumberField {
                    id:stepper
                    objectName:"tune-"+row.f.id;anchors.right:parent.right;value:track.pressed?Math.round(track.value):row.value;field:row.f
                }
            }
        }
        Component {
            id:textEntry
            Edit {
                id:request
                objectName:"tune-"+row.f.id
                Accessible.name:root.title(row.f)
                placeholderText:row.f.type==="color"?I18n.t("Digite uma cor em #rrggbb"):I18n.t("Usar padrão")
                maximumLength:row.f.type==="list"?row.f.max*97:row.f.max || 7
                rightPadding:row.f.type==="color"?41:row.f.browseDir?79:row.f.browse?42:9
                Row {
                    anchors.right:parent.right;anchors.rightMargin:3;anchors.verticalCenter:parent.verticalCenter
                    SmallButton {
                        objectName:"tune-browse-file-"+row.f.id
                        visible:!!row.f.browse;glyph:"description";text:I18n.t("Escolher arquivo")
                        onClicked:{neutralFocus.forceActiveFocus();root.theme.model.chooseLocal(row.f.browse)}
                    }
                    SmallButton {
                        objectName:"tune-browse-dir-"+row.f.id
                        visible:!!row.f.browseDir;glyph:"folder_open";text:I18n.t("Escolher pasta")
                        onClicked:{neutralFocus.forceActiveFocus();root.theme.model.chooseLocal(row.f.browseDir)}
                    }
                }
                Item {
                    visible:row.f.type==="color"
                    anchors.right:parent.right;anchors.rightMargin:7;anchors.verticalCenter:parent.verticalCenter
                    width:24;height:24
                    Accessible.ignored:true
                    Rectangle {
                        id:swatch
                        anchors.fill:parent
                        readonly property string hex:String(request.text||"").trim()
                        readonly property bool valid:/^#[0-9a-fA-F]{6}$/.test(hex)
                        radius:Math.min(7,root.small)
                        border.width:1;border.color:root.edge
                        color:valid?hex:"transparent"
                        Grid {
                            visible:!swatch.valid
                            anchors.fill:parent;anchors.margins:4;columns:2
                            Repeater {
                                model:4
                                Rectangle {
                                    required property int index
                                    width:(swatch.width-8)/2;height:width
                                    color:index===0||index===3?Qt.alpha(root.ui.ink,.16):"transparent"
                                }
                            }
                        }
                    }
                }
                readonly property bool ok:Looks.validPreference(row.f,text)
                color:ok?root.ui.ink:root.skin?.error || "#ffb4ab"
                C.ToolTip.visible:activeFocus && !ok
                C.ToolTip.text:I18n.t("Campo inválido")
                readonly property string saved:row.value
                Component.onCompleted:text=saved
                onSavedChanged:if (!activeFocus) text=saved
                function cancelEdit():void {text=saved;neutralFocus.forceActiveFocus()}
                function commitEdit():void {
                    if (ok && saved!==text) root.prefs.setTune(row.f.id,text)
                    if (!activeFocus) text=saved
                }
                onActiveFocusChanged:{
                    if (activeFocus) root.editing=request
                    else {
                        if (root.editing===request) root.editing=null
                        commitEdit()
                    }
                }
                onAccepted:commitEdit()
                Keys.onEscapePressed:cancelEdit()
            }
        }
    }
    Row {
        id:header
        width:parent.width-8;spacing:8
        readonly property bool soundPreview:root.group==="sounds" && !!root.theme.model.tools?.sounds?.usable
        readonly property bool showPreview:(root.group==="osd" || soundPreview) && !root.query && !!root.theme.model.desktopMode
        Select {
            width:Math.min(192,header.width*.417)
            objectName:"tune-groups"
            visible:!root.wide;options:root.groups.map(g=>[g.id,g.title,g.en])
            current:root.group
            Accessible.name:I18n.t("Categoria")
            onChoose:key=>root.select(key)
        }
        Edit {
            id:search
            objectName:"tune-search"
            width:header.width-(root.wide?0:Math.min(192,header.width*.417)+header.spacing)-42-(header.showPreview?41:0)
            leftPadding:36;rightPadding:text?35:10
            placeholderText:I18n.t("Procurar um ajuste"); Accessible.name:placeholderText
            Keys.onEscapePressed:root.cancelInput()
            Glyph {x:10;height:parent.height;text:"search";color:root.soft}
            SmallButton {
                anchors.right:parent.right;anchors.verticalCenter:parent.verticalCenter
                glyph:"close";text:I18n.t("Limpar busca");visible:!!search.text
                onClicked:{search.clear();search.forceActiveFocus()}
            }
        }
        SmallButton {
            objectName:header.soundPreview?"tune-preview-sound":"tune-preview-osd"
            enabled:!header.soundPreview || !root.theme.model.tools.sounds.testing
            anchors.verticalCenter:parent.verticalCenter
            visible:header.showPreview
            text:header.soundPreview?I18n.t("Testar som de notificação"):I18n.t("Testar indicador");glyph:"play_arrow"
            onClicked:if (header.soundPreview) root.theme.model.tools.sounds.play("test")
                      else root.theme.model.previewLevel("")
        }
        SmallButton {
            anchors.verticalCenter:parent.verticalCenter
            text:I18n.t("Exibir só os ajustes alterados");glyph:"tune";selected:root.changedOnly
            Accessible.checked:selected;Accessible.checkable:true
            onClicked:root.changedOnly=!root.changedOnly
        }
    }
    ListView {
        id:rail
        clip:true
        anchors.top:header.bottom;anchors.bottom:parent.bottom;anchors.topMargin:13
        width:root.wide?Math.min(255,root.width*.25):0; visible:root.wide
        model:root.groups;spacing:4
        function revealGroup():void {
            if (!visible || !count) return
            const index=root.groups.findIndex(g=>g.id===root.group)
            if (index>=0) positionViewAtIndex(index,ListView.Contain)
        }
        onContentHeightChanged:if (visible) Qt.callLater(revealGroup)
        onVisibleChanged:if (visible) Qt.callLater(revealGroup)
        onHeightChanged:if (visible) Qt.callLater(revealGroup)
        boundsBehavior:Flickable.StopAtBounds
        C.ScrollBar.vertical:C.ScrollBar {width:5}
        delegate:C.AbstractButton {
            id:groupButton
            required property var modelData
            readonly property bool current:root.group===modelData.id && !root.query
            objectName:"tune-group-"+modelData.id
            text:root.title(modelData)
            width:rail.width-8;height:root.material?50:42
            Keys.onReturnPressed:click()
            onClicked:root.select(modelData.id)
            background:Rectangle {
                color:groupButton.current?root.ui.accent:groupButton.hovered?Qt.alpha(root.tint,.12):"transparent"
                radius:root.material?24:root.small
                border.width:groupButton.visualFocus?2:0;border.color:root.ui.ink
            }
            contentItem:Item {
                Glyph {
                    x:11;width:24;height:parent.height;text:groupButton.modelData.icon
                    color:groupButton.current?root.ui.accentText:root.tint
                }
                Label {
                    x:45;width:parent.width-x-10;height:parent.height;text:groupButton.text
                    color:groupButton.current?root.ui.accentText:root.ui.ink
                }
            }
        }
    }
    Component {
        id:exportActions
        Column {
            id:actions
            readonly property var engine:root.theme.model.publisher
            width:Math.max(0,list.width-9);spacing:10;topPadding:12;bottomPadding:12
            Row {
                spacing:6
                Repeater {
                    model:["preview","write","undo"]
                    delegate:C.AbstractButton {
                        id:op
                        required property string modelData
                        objectName:"palette-"+modelData
                        enabled:!actions.engine.busy && (modelData==="preview" ||
                            (modelData==="write"?actions.engine.canWrite:actions.engine.canUndo))
                        text:modelData==="preview"?I18n.t("Prévia"):modelData==="write"?I18n.t("Exportar"):I18n.t("Desfazer")
                        hoverEnabled:true;opacity:enabled?1:.46
                        implicitWidth:txt.implicitWidth+28;implicitHeight:39
                        Keys.onReturnPressed:click()
                        background:Rectangle {
                            radius:root.material?20:root.small
                            color:op.modelData==="write"?root.ui.accent:Qt.alpha(root.ui.ink,op.hovered ? .16 : .08)
                            border.width:op.visualFocus?2:0;border.color:root.ui.ink
                        }
                        contentItem:Label {
                            id:txt;text:op.text;horizontalAlignment:Text.AlignHCenter
                            color:op.modelData==="write"?root.ui.accentText:root.ui.ink;font.weight:590
                        }
                        onClicked:{neutralFocus.forceActiveFocus();actions.engine.run(modelData)}
                    }
                }
            }
            Label {
                width:parent.width;text:actions.engine.message;wrapMode:Text.Wrap
                color:actions.engine.problem?root.ui.ink:root.soft;font.pixelSize:root.fontSize-1
            }
            Rectangle {
                width:parent.width;height:196;visible:!!actions.engine.sample
                color:root.fill;radius:root.small;border.color:root.edge
                Flickable {
                    anchors.fill:parent;anchors.margins:10;clip:true
                    boundsBehavior:Flickable.StopAtBounds
                    contentWidth:width;contentHeight:code.height
                    C.ScrollBar.vertical:C.ScrollBar {width:5}
                    TextEdit {
                        id:code
                        width:parent.width-10
                        text:actions.engine.sample;readOnly:true;selectByMouse:true
                        textFormat:TextEdit.PlainText;wrapMode:TextEdit.Wrap
                        font.family:"monospace";font.pixelSize:Math.max(12,root.fontSize-1)
                        color:root.ui.ink;selectionColor:root.ui.accent;selectedTextColor:root.ui.accentText
                    }
                }
            }
        }
    }
    Row {
        id:buttons
        anchors.top:header.bottom;anchors.topMargin:13
        anchors.left:rail.right;anchors.leftMargin:root.wide?11:0
        anchors.right:parent.right;anchors.rightMargin:9
        spacing:7
        visible:root.group==="buttons" && !root.query && !root.changedOnly
        height:visible?43:0
        Select {
            objectName:"tune-button-slot"
            width:Math.max(60,buttons.width*.48-4)
            options:Array.from({length:6},(_,i)=>{
                const label=I18n.t("Botão %1",[i+1])
                return [String(i+1),label,label]
            })
            current:String(root.buttonSlot)
            onChoose:key=>{
                neutralFocus.forceActiveFocus()
                root.buttonSlot=Number(key)
                list.positionViewAtBeginning()
            }
        }
        Select {
            objectName:"tune-button-zone"
            readonly property string keyId:"custom-"+root.buttonSlot
            width:Math.max(60,buttons.width*.52-3)
            current:String(root.prefs.bars[root.prefs.deckStyle].findIndex(zone=>zone.includes(keyId)))
            options:(root.prefs.vertical?[I18n.t("Fora da barra"),I18n.t("Topo"),I18n.t("Centro"),I18n.t("Base")]:
                [I18n.t("Fora da barra"),I18n.t("Esquerda"),I18n.t("Centro"),I18n.t("Direita")])
                .map((label,i)=>[String(i-1),label,label])
            onChoose:key=>{if (key!==current) root.prefs.assignBar(keyId,Number(key),-1)}
        }
    }
    Label {
        id:sampleResult
        anchors.top:buttons.bottom;anchors.right:parent.right;anchors.left:rail.right
        anchors.leftMargin:root.wide?11:0
        visible:!!text
        text:header.soundPreview && !root.query ? root.theme.model.tools.sounds.previewResult || "" : ""
        wrapMode:Text.WordWrap;elide:Text.ElideNone;color:root.soft
        height:visible?implicitHeight+12:0
    }
    ListView {
        id:list
        objectName:"tune-fields"
        anchors.top:sampleResult.bottom;anchors.right:parent.right;anchors.left:rail.right
        anchors.leftMargin:root.wide?11:0;anchors.bottom:parent.bottom
        currentIndex:-1
        model:root.rows
        footer: root.group==="export" && !root.query && !root.changedOnly && root.theme.model.publisher ? exportActions : null
        cacheBuffer:90
        spacing:root.material?3:root.skin?.win?4:0
        delegate:RowField {}
        boundsBehavior:Flickable.StopAtBounds;clip:true
        C.ScrollBar.vertical:C.ScrollBar {width:6}
        Label {
            visible:list.count===0
            width:parent.width;y:36;horizontalAlignment:Text.AlignHCenter;color:root.soft
            text:root.changedOnly?I18n.t("Sem alterações neste grupo"):I18n.t("Nenhum ajuste encontrado")
        }
    }
}
