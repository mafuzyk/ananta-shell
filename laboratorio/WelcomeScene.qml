pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls.Basic as Controls
import "Looks.js" as Looks

// Only an explicit choice on the last page changes the desktop. The example
// uses bundled artwork, the actual layout data and the configured key names.
Rectangle {
    id: scene
    required property var tools
    readonly property var prefs: tools.prefs
    readonly property var editor: tools.theme.nativeEditor
    readonly property string family: tools.theme.family
    readonly property string symbolFamily: tools.theme.symbolFamily
    readonly property color ink: "#fff7f5"
    readonly property color dim: "#dfcdd8"
    readonly property color accent: "#ffb6cb"
    readonly property color accentText: "#3f1228"
    readonly property bool animate: prefs.motion
    readonly property bool editable: prefs.ready && !prefs.conflicted && !tools.host.profiles.writing
    readonly property bool compact: height<715 || width<930
    readonly property bool narrow: width<666
    readonly property real unit: Math.min(1.65,Math.max(.85,Math.min(width/1440,height/890)))
    readonly property int gap: compact?14:Math.round(29*unit)
    readonly property bool bottomBar: spec.barEdge==="bottom" || (spec.dockMode==="fixed" && spec.dockEdge!=="left")
    property int step: 0
    property int style: 0
    property int demo: 0
    property bool tint: prefs.dynamicColors
    property bool commitStyle: false
    readonly property var styles: [
        {name:I18n.t("Lilás"),id:"lilas",data:Looks.factory(0,prefs.initialBars),color:"#d3bdff"},
        {name:"Ananta",id:"ananta",data:Looks.factory(3,prefs.initialBars),color:"#b8a8ff"},
        system("plasma","Plasma","#79cbfa"),
        system("ubuntu","Ubuntu","#ff986e"),
        system("windows","Windows","#8bbbff"),
        system("windows81","Windows 8.1","#4cc2ff"),
        system("macos","macOS","#ffa3b4")
    ]
    function system(id:string, label:string, color:string):var {
        const look = (prefs.systemLooks || []).find(x=>x.system===id)
        return {name:label,id:"system:"+id,data:look?.data,color}
    }
    readonly property var spec: styles[style].data || styles[0].data
    readonly property color sample: tint ? Looks.fitAccent(tools.theme.accent,"#342135") : styles[style].color
    readonly property var demos: [
        {name:I18n.t("Lançador"),key:"shell_launcher",glyph:"apps"},
        {name:"Dashboard",key:"shell_dashboard",glyph:"space_dashboard"},
        {name:I18n.t("Fundos"),key:"shell_wallpaper",glyph:"wallpaper"},
        {name:I18n.t("Trocar de janela"),key:"shell_next",glyph:"filter_none"}
    ]
    color:"#130d21"
    clip:true
    function shortcut(key:string):string {
        const ctx=tools.host.compositor
        // A retained editor can still hold the last backend's draft.
        if (!editor?.backendAvailable || !(editor.hyprland ? ctx?.hyprlandDesktop : ctx?.canUseJay))
            return I18n.t("Indisponível")
        if (editor.loading) return I18n.t("Carregando…")
        const value=editor.original?.[key]
        if (!editor.ready || editor.failure || typeof value!=="string" ||
                !editor.fields.some(f=>f.id===key && f.kind==="key")) return I18n.t("Indisponível")
        return value ? editor.keyLabel(value) : I18n.t("Sem atalho")
    }
    function leave(settings:bool,apply:bool) {
        if (tools.page!=="welcome" || tools.recording) return
        if (apply && commitStyle && !editable) return
        if (apply && commitStyle) {
            // A layout remains local and reversible. Never download the
            // system's wallpaper or replace a user's images on first use.
            const original = {dynamicColors:prefs.dynamicColors, follow:tools.host.follow, palette:tools.host.palette}
            prefs.cancelLook()
            prefs.finishLook({id:styles[style].id, data:spec, backdrop:null},null)
            prefs.previousLook=Object.assign({},prefs.previousLook,original)
            prefs.setOption("dynamicColors",tint)
        }
        if (!prefs.welcomeSeen && editable) {
            prefs.welcomeSeen=true
            prefs.save()
        }
        tools.dismiss()
        if (settings) tools.theme.showSettings("looks")
    }
    function advance():void {
        if (step<2) step++
        else leave(false,true)
    }
    function press(e:var):void {
        if(e.key===Qt.Key_Escape) { leave(false,false);return }
        if(e.key===Qt.Key_Backspace) { step=Math.max(0,step-1);return }
        if([Qt.Key_Return,Qt.Key_Enter,Qt.Key_Space].includes(e.key)) {
            if(!e.isAutoRepeat) advance()
            return
        }
        const delta=[Qt.Key_Right,Qt.Key_Down].includes(e.key)?1:[Qt.Key_Up,Qt.Key_Left].includes(e.key)?-1:0
        if (delta && step===1) style=(style+delta+styles.length)%styles.length
        else if (delta && step===2) demo=(demo+delta+demos.length)%demos.length
        else if (delta>0) advance()
        else {e.accepted=false;return}
        if(step) tools.focusOverlay()
    }

    // One reveal, synchronized with the first mapped frame. No idle timer.
    property real elapsed:0
    function beat(a:real, span:real):real {
        const t=1-Math.max(0,Math.min(1,(elapsed-a)/span))
        return 1-t*t*t
    }
    readonly property real rise:beat(0,1)
    readonly property real nameLift:beat(.19,.64)
    readonly property real sampleLift:beat(.16,.52)
    readonly property real hintLift:beat(.39,.55)
    function start():void {
        if(!animate || step || elapsed>=1) elapsed=1
        else if(!reveal.running) reveal.start()
    }
    NumberAnimation { id:reveal;target:scene;property:"elapsed";to:1;duration:scene.prefs.millis(935) }
    onAnimateChanged:if(!animate && reveal){reveal.stop();elapsed=1}
    onStepChanged: {
        reveal.stop()
        elapsed=1
        tools.focusOverlay()
        if (animate) enterPage.restart()
    }
    Connections {
        target:scene.tools
        function onWaitingFrameChanged():void { if(!scene.tools.waitingFrame && !scene.rise) scene.start() }
    }
    Component.onCompleted:Qt.callLater(function(){if(!scene.tools.waitingFrame)scene.start()})

    // The sky and close branches move on separate planes. Keep the horizon in
    // view at 4:3 and ultrawide, with all real controls in logical pixels.
    Item {
        id:landscape
        anchors.centerIn:parent
        width:Math.max(parent.width,parent.height*1.44)
        height:Math.max(parent.height,parent.width*.46)
        Image {
            anchors.fill:parent;source:"paisagem/entardecer.webp"
            sourceSize.width:Math.min(2880,Math.round(landscape.width/64)*64)
            fillMode:Image.Stretch
            opacity:.34+.66*scene.rise
            scale:1+.037*(1-scene.rise)
            Accessible.ignored:true
        }
        Image {
            anchors.fill:parent;source:"paisagem/cerejeira.webp"
            sourceSize.width:Math.min(2880,Math.round(landscape.width/64)*64)
            fillMode:Image.Stretch
            scale:1+.12*(1-scene.rise)
            opacity:scene.rise
            Accessible.ignored:true
        }
        Repeater {
            model:scene.animate && scene.elapsed<1?13:0
            Rectangle {
                required property int index
                width:Math.round(scene.unit*(index%3+2)*2.6);height:width*.45;radius:height
                x:landscape.width*(.013+(index*73%85)/270)+scene.elapsed*58+9*Math.sin(index+scene.elapsed*4)
                y:landscape.height*(.08+(index*47%83)/219)+scene.elapsed*(34+index*7)
                color:index%3===0?"#ff9da5":"#ed6e9b"
                opacity:Math.sin(Math.PI*scene.elapsed)*.82
                rotation:index*51+scene.elapsed*132
            }
        }
    }
    Rectangle {
        anchors.fill:parent
        gradient:Gradient {
            GradientStop {position:0;color:"#241b0f22"}
            GradientStop {position:.64;color:"#00170a25"}
            GradientStop {position:1;color:"#6b090721"}
        }
    }
    component Word:DeskLabel {theme:scene}
    component Shift:NumberAnimation {duration:scene.prefs.millis(255);easing.type:Easing.OutCubic}
    component Key:Controls.AbstractButton {
        id:button
        property string glyph:""
        property bool primary:false
        property bool quiet:false
        property bool trailing:false
        property bool marked:false
        property int textSize:scene.compact?14:16
        property string title:text
        property int gutter:scene.compact?13:18
        implicitWidth:Math.ceil(copy.implicitWidth+2*gutter+(glyph?textSize+13:0))
        implicitHeight:Math.round(Math.max(40,45*scene.unit))
        padding:0
        hoverEnabled:true;focusPolicy:Qt.StrongFocus
        opacity:enabled?1:.48
        Accessible.name:title
        Accessible.checked:marked
        HoverHandler {cursorShape:Qt.PointingHandCursor}
        Keys.onReturnPressed:e=>{if(!e.isAutoRepeat)clicked()}
        Keys.onEnterPressed:e=>{if(!e.isAutoRepeat)clicked()}
        background:Rectangle {
            radius:height/2
            color:button.primary?(button.down?"#ffd5e2":button.hovered?"#ffcfdd":scene.accent):
                  button.marked?"#38ff91bb":button.hovered?"#29ffffff":button.quiet?"transparent":"#701b1026"
            border.width:button.visualFocus?2:button.marked?1:0
            border.color:button.visualFocus?"#ffffff":scene.accent
            Behavior on color {ColorAnimation {duration:scene.prefs.millis(120)}}
        }
        contentItem:Item {
            Row {
                id:row;anchors.centerIn:parent;spacing:9
                layoutDirection:button.trailing?Qt.RightToLeft:Qt.LeftToRight
                Word {
                    glyph:button.glyph;visible:!!glyph;anchors.verticalCenter:parent.verticalCenter
                    size:button.textSize+4;color:copy.color
                }
                Word {
                    id:copy;anchors.verticalCenter:parent.verticalCenter
                    size:button.textSize;weight:button.primary?705:545
                    text:button.text;color:button.primary?scene.accentText:scene.ink
                }
            }
        }
    }
    component ShortcutChip:Controls.AbstractButton {
        id:choice
        required property int index
        required property var modelData
        required property bool shortcutMode
        readonly property bool chosen:shortcutMode?index===scene.demo:index===scene.style
        readonly property string badge:shortcutMode?scene.shortcut(modelData.key):""
        objectName:(shortcutMode?"intro-action-":"intro-style-")+index
        padding:0;hoverEnabled:true;focusPolicy:Qt.StrongFocus
        Accessible.role:Accessible.RadioButton;Accessible.checkable:true;Accessible.checked:chosen
        Accessible.name:modelData.name+(badge?", "+badge:"")
        HoverHandler {cursorShape:Qt.PointingHandCursor}
        Keys.onReturnPressed:e=>{if(!e.isAutoRepeat)clicked()}
        Keys.onEnterPressed:e=>{if(!e.isAutoRepeat)clicked()}
        onClicked:if(shortcutMode)scene.demo=index;else scene.style=index
        background:Rectangle {
            radius:scene.compact?13:18
            color:choice.chosen?scene.sample:choice.hovered?"#2cffffff":"#12ffffff"
            border.width:choice.visualFocus?2:0;border.color:"white"
            Behavior on color { ColorAnimation {duration:scene.prefs.millis(145)} }
        }
        contentItem:Item {
            Column {
                anchors.centerIn:parent;width:parent.width-6;spacing:4
                Word {
                    width:parent.width;horizontalAlignment:Text.AlignHCenter
                    color:choice.chosen?"#251329":scene.ink
                    size:scene.compact?14:16;weight:choice.chosen?695:535
                    text:choice.modelData.name
                    fontSizeMode:Text.HorizontalFit;minimumPixelSize:11
                }
                Word {
                    visible:choice.shortcutMode;width:parent.width;horizontalAlignment:Text.AlignHCenter
                    color:choice.chosen?"#321530":scene.dim
                    size:scene.compact?12:14;weight:540
                    text:choice.badge
                    fontSizeMode:Text.HorizontalFit;minimumPixelSize:11
                }
            }
        }
    }


    // No frame around a second desktop. The demonstration occupies the
    // same screen as the introduction and the controls stay above it.
    Loader {
        id:display
        anchors.fill:parent
        active:scene.step>0
        sourceComponent:Component {
            WelcomeSample {presentation:scene; availableHeight:sheet.y}
        }
    }

    Item {
        id:identity
        width:parent.width;height:parent.height
        visible:scene.step===0
        readonly property real edge:Math.min(191,Math.max(76,Math.min(width*.28,height*.151)))
        AnantaMark {
            objectName:"intro-identity"
            anchors.horizontalCenter:parent.horizontalCenter
            y:parent.height*.177+16*(1-scene.rise)
            edge:Math.round(identity.edge);theme:scene
            opacity:scene.rise
            tint: Looks.fitAccent(scene.tools.theme.accent, "#632646", 4.5)
        }
        Text {
            anchors.horizontalCenter:parent.horizontalCenter
            y:parent.height*.322+16*(1-scene.nameLift)
            width:parent.width-32
            text:"Ananta"
            font.family:"Noto Serif Display"
            font.pixelSize:Math.round(Math.min(identity.edge*.8,parent.width*.224))
            font.weight:Font.Medium
            font.letterSpacing:-identity.edge*.028
            horizontalAlignment:Text.AlignHCenter
            color:"#fff4eb";opacity:scene.nameLift
            renderType:Text.NativeRendering
            Accessible.role:Accessible.StaticText
            Accessible.name:"Ananta Shell"
        }
    }

    Key {
        id:skip
        objectName:"intro-skip"
        x:parent.width-width-scene.gap
        y:scene.step===0?scene.gap:Math.max(scene.gap,display.item?.barBottom || 0)+8
        visible:scene.step<2
        text:I18n.t("Pular")
        glyph:"close"
        title:I18n.t("Pular apresentação (Esc)")
        quiet:scene.step===0
        onClicked:scene.leave(false,false)
    }
    Key {
        visible:scene.step===0
        objectName:"intro-language"
        anchors.left:parent.left;anchors.leftMargin:scene.gap
        anchors.bottom:parent.bottom;anchors.bottomMargin:scene.gap
        text:I18n.code==="pt-BR"?(scene.narrow?"PT-BR":"Português (Brasil)"):"English"
        title:I18n.code==="pt-BR"?"English":"Português (Brasil)"
        glyph:"language"
        enabled:scene.editable
        quiet:true
        onClicked:scene.prefs.setOption("language",I18n.code==="pt-BR"?"en":"pt-BR")
        Controls.ToolTip.text:title;Controls.ToolTip.visible:hovered;Controls.ToolTip.delay:420
    }
    Key {
        visible:scene.step===0
        objectName:"intro-motion"
        anchors.right:parent.right;anchors.rightMargin:scene.gap
        anchors.bottom:parent.bottom;anchors.bottomMargin:scene.gap
        text:scene.narrow?"":I18n.t("Reduzir movimento")
        title:I18n.t("Reduzir movimento")
        glyph:marked?"check_box":"check_box_outline_blank"
        marked:scene.prefs.reduceMotion
        quiet:true
        enabled:scene.editable
        Accessible.checkable:true
        onClicked:scene.prefs.setOption("reduceMotion",!scene.prefs.reduceMotion)
    }
    property real phase:1
    NumberAnimation {
        id:enterPage;target:scene;property:"phase";from:0;to:1
        duration:scene.prefs.millis(225);easing.type:Easing.OutCubic
    }
    Rectangle {
        id:sheet
        visible:scene.step!==0
        readonly property int pad:scene.compact?14:21
        readonly property int padY:scene.compact?10:16
        readonly property int rail:scene.spec.barTheme==="yaru"?(display.item?.unit||32)+19:0
        width:Math.min(scene.width-rail-(scene.narrow?16:56),Math.round(785*Math.max(1,scene.unit)))
        height:footer.y+footer.height+padY
        anchors.horizontalCenter:parent.horizontalCenter
        anchors.horizontalCenterOffset:rail/2
        y:scene.height-height-scene.gap-(display.item?.bottomSpace || 0)
        radius:scene.compact?22:30
        color:"#f116101f"
        border.width:1;border.color:"#36fff1f9"
        Behavior on y {Shift {}}
        Row {
            x:sheet.pad; y:sheet.padY
            height:Math.max(42,Math.round(42*scene.unit))
            Word {
                anchors.verticalCenter:parent.verticalCenter
                width:Math.max(50,sheet.width-2*sheet.pad-action.width-9)
                text:scene.step===1?I18n.t("Escolha um estilo"):I18n.t("Teste os atalhos")
                size:scene.compact?19:24;weight:658
                fontSizeMode:Text.HorizontalFit;minimumPixelSize:13
            }
            Key {
                id:action
                objectName:scene.step===1?"intro-tint":"intro-settings"
                anchors.verticalCenter:parent.verticalCenter
                marked:scene.step===1 && scene.tint
                glyph:scene.step===1?(marked?"check_circle":"palette"):"settings"
                text:scene.step===1?I18n.t("Cores do fundo"):I18n.t("Abrir Ajustes")
                textSize:scene.compact?13:15
                Accessible.checkable:scene.step===1
                onClicked:if(scene.step===1)scene.tint=!scene.tint;else scene.leave(true,false)
            }
        }
        Grid {
            id:strip
            readonly property bool testing:scene.step===2
            x:sheet.pad;y:sheet.padY+action.height+(scene.compact?6:12)
            width:sheet.width-x*2
            columns:scene.narrow?(testing?2:3):4
            spacing:scene.compact?6:9
            opacity:scene.phase
            transform:Translate {y:10*(1-scene.phase)}
            Repeater {
                model:strip.testing?scene.demos:scene.styles
                ShortcutChip {
                    shortcutMode:strip.testing
                    width:Math.floor((strip.width-(strip.columns-1)*strip.spacing)/strip.columns)
                    height:Math.round(Math.max(38,scene.unit*(strip.testing?68:44)))
                }
            }
        }
        Item {
            id:footer
            x:sheet.pad;y:strip.y+strip.implicitHeight+(scene.compact?9:16)
            width:sheet.width-x*2
            height:back.height+(scene.narrow?43:0)
            Key {
                id:back
                objectName:"intro-back";quiet:true
                text:scene.narrow?"":I18n.t("Voltar");title:I18n.t("Voltar");glyph:"arrow_back"
                anchors.bottom:parent.bottom
                onClicked:scene.step--
            }
            Key {
                objectName:"intro-apply"
                anchors.horizontalCenter:parent.horizontalCenter
                visible:scene.step===1
                enabled:scene.editable
                marked:scene.commitStyle
                Accessible.checkable:true
                glyph:marked?"check_box":"check_box_outline_blank"
                text:I18n.t("Aplicar ao concluir")
                textSize:scene.compact?13:15
                quiet:true
                onClicked:scene.commitStyle=!scene.commitStyle
            }
            Word {
                anchors.horizontalCenter:parent.horizontalCenter
                width:scene.narrow?parent.width:Math.max(70,parent.width-2*next.width-15)
                height:back.height
                horizontalAlignment:Text.AlignHCenter
                color:scene.dim;size:scene.compact?13:14
                visible:scene.step===2
                text:scene.commitStyle?I18n.t("Estilo escolhido: %1",[scene.styles[scene.style].name]):I18n.t("Seu estilo será mantido")
            }
        }
    }
    Key {
        id:next
        objectName:"intro-next"
        primary:true
        enabled:scene.step!==2 || !scene.commitStyle || scene.editable
        glyph:scene.step===2?"check":"arrow_forward"
        trailing:scene.step!==2
        text:scene.step===0?I18n.t("Começar"):scene.step===1?I18n.t("Ver atalhos"):
            scene.commitStyle?I18n.t("Aplicar estilo"):I18n.t("Concluir")
        textSize:scene.step===0?Math.max(16,Math.round(18*scene.unit)):scene.compact?14:16
        x:scene.step===0?(scene.width-width)/2:sheet.x+sheet.width-width-sheet.pad
        y:scene.step===0?Math.min(scene.height*.812,scene.height-scene.gap-height*2-8)+9*(1-scene.hintLift):
            sheet.y+sheet.height-height-sheet.padY
        height:scene.step===0?Math.round(Math.max(46,52*scene.unit)):back.height
        gutter:scene.step===0?Math.round(29*scene.unit):scene.compact?15:22
        opacity:scene.hintLift
        onClicked:scene.advance()
    }
}
