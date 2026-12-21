pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls as C
import "PowerRules.js" as Rules

Item {
    id: menu
    objectName:"power-menu"
    required property var tools
    readonly property var power:tools.powerMenu
    readonly property var prefs:tools.prefs
    readonly property var entries:power.entries
    readonly property int columns:prefs.setup.powerMenuGrid===false ? 1 : Math.min(3,entries.length)
    readonly property bool grid:columns>1
    readonly property int holdTime:Rules.hold(prefs.setup.powerHold)
    readonly property int count:Math.ceil(entries.length/columns)
    readonly property var ui:skin.ui
    readonly property int pad:skin.material?24:skin.mac?17:20
    readonly property int gap:skin.win?5:skin.mac?6:8
    readonly property bool waiting:power.busy || power.checking
    readonly property bool confirming:!!chosen
    readonly property string holdLabel:({
        suspend:I18n.t("Segure para suspender"), hibernate:I18n.t("Segure para hibernar"),
        reboot:I18n.t("Segure para reiniciar"), poweroff:I18n.t("Segure para desligar")
    })[chosen] || ""
    readonly property string fallback:!power.desktop?I18n.t("Ações de energia disponíveis na sessão verificada."):
        power.checking?I18n.t("Consultando o sistema…"):power.busy?I18n.t("Aguardando o sistema…"):
        power.message || (index<0?I18n.t("Nenhuma ação disponível."):"")
    readonly property var titles:({
        lock:I18n.t("Bloquear"), logout:I18n.t("Sair da sessão"), suspend:I18n.t("Suspender"),
        hibernate:I18n.t("Hibernar"), reboot:I18n.t("Reiniciar"), poweroff:I18n.t("Desligar")
    })
    readonly property var descriptions:({
        suspend:I18n.t("Suspender o computador?"),hibernate:I18n.t("Hibernar o computador?"),
        reboot:I18n.t("Reiniciar o computador?"),poweroff:I18n.t("Desligar o computador?")
    })
    property int index:-1
    property string chosen:""
    property bool accepting:false
    property int heldKey:0
    property real fraction:0
    property bool shortPress:false
    property bool holding:false
    DesktopSurface {id:skin;theme:menu.tools.theme;name:menu.prefs.controlsTheme}

    function info(id:string):string {
        if (power.checking && Rules.systemAction(id)) return I18n.t("Verificando…")
        const v=power.states[id]
        return v==="challenge"?I18n.t("Pode pedir autorização."):
               v==="no-lock"?I18n.t("Bloqueio da tela indisponível."):
               v==="no"?I18n.t("Bloqueado pelo sistema."):
               !Rules.enabled(v)?I18n.t("Indisponível"):""
    }
    function cancelHold():void {
        progress.stop()
        holding=false
        heldKey=0
        fraction=0
    }
    function enter():void {
        cancelHold()
        chosen=""
        accepting=false
        shortPress=false
        index=Rules.initial(entries,prefs.setup.powerDefault,power.states)
    }
    function reconcileSelection():void {
        if (confirming && !entries.includes(chosen)) {enter();return}
        index=Rules.reconcile(entries,power.states,index,columns)
    }
    function back():void {
        cancelHold()
        if (power.busy) return
        if (!chosen) {tools.dismiss();return}
        chosen=""
        accepting=false
        shortPress=false
    }
    function pick(row:int):void {
        const key=entries[row]
        if (tools.page!=="power-menu" || power.busy || (power.checking && Rules.systemAction(key)) ||
                confirming || !Rules.enabled(power.states[key])) return
        index=row
        if (!Rules.systemAction(key)) {power.request(key,false);return}
        accepting=false
        shortPress=false
        chosen=key
    }
    function begin(key:int):void {
        if (!confirming || waiting || holding || !Rules.enabled(power.states[chosen]) || tools.page!=="power-menu") return
        accepting=true
        shortPress=false
        heldKey=key
        holding=true
        if (holdTime) progress.restart()
        else fraction=1
    }
    function finish():void {
        if (!holding) return
        const commit=fraction>=1
        cancelHold()
        if (!commit) {shortPress=true;return}
        const key=chosen
        if (tools.page!=="power-menu" || !confirming || !Rules.enabled(power.states[key]) || waiting) return
        chosen=""
        accepting=false
        power.request(key,true)
    }
    function press(e:var):void {
        if (e.isAutoRepeat || tools.page!=="power-menu") return
        const key=e.key
        if ([Qt.Key_Escape,Qt.Key_Back,Qt.Key_Backspace].includes(key)) {back();return}
        const submit=[Qt.Key_Return,Qt.Key_Enter,Qt.Key_Space].includes(key)
        if (holding) return
        if (confirming) {
            if (submit) {if (accepting) begin(key); else back()}
            else if ([Qt.Key_Left,Qt.Key_Right,Qt.Key_Tab,Qt.Key_Backtab].includes(key)) accepting=!accepting
            return
        }
        if (submit) {if (index>=0) pick(index);return}
        if (key===Qt.Key_Up || key===Qt.Key_Down) {
            index=Rules.moveVertical(entries,power.states,index,key===Qt.Key_Up?-1:1,columns)
            return
        }
        const delta=key===Qt.Key_Left || key===Qt.Key_Backtab || (key===Qt.Key_Tab && (e.modifiers & Qt.ShiftModifier))?-1:
            key===Qt.Key_Right || key===Qt.Key_Tab?1:0
        if (delta) index=Rules.move(entries,power.states,index,delta)
    }
    function release(e:var):void {
        if (!e.isAutoRepeat && heldKey && heldKey===e.key) finish()
    }
    onVisibleChanged:if (!visible) cancelHold()
    onConfirmingChanged:if (!confirming) cancelHold()
    Connections {
        target:menu.power
        function onUpdated():void {menu.enter()}
        function onStatesChanged():void {
            if (menu.confirming && !Rules.enabled(menu.power.states[menu.chosen])) menu.enter()
            else menu.reconcileSelection()
        }
        function onEntriesChanged():void {menu.reconcileSelection()}
    }
    Connections {
        target:menu.tools
        function onPageChanged():void {if (menu.tools.page!=="power-menu") menu.cancelHold();else menu.enter()}
    }
    NumberAnimation {
        id:progress;target:menu;property:"fraction";from:0;to:1;duration:menu.holdTime
        easing.type:Easing.Linear
    }
    Component.onCompleted:enter()

    component Label:Text {
        color:menu.ui.ink
        font.family:menu.ui.family
        font.pixelSize:skin.textSize
        textFormat:Text.PlainText
        elide:Text.ElideRight
        verticalAlignment:Text.AlignVCenter
    }
    component Tile:C.AbstractButton {
        id:tile
        property bool selected:false
        property bool primary:false
        hoverEnabled:true
        focusPolicy:Qt.NoFocus
        Accessible.name:text
        background:Rectangle {
            radius:skin.material ? Math.min(23,height/2) : skin.buttonRadius
            color:tile.primary?menu.ui.accent:
                tile.pressed?Qt.alpha(menu.ui.accent,.26):
                tile.hovered || tile.selected?Qt.alpha(menu.ui.accent,.15):
                skin.material?Qt.alpha(menu.ui.ink,.075):skin.cardColor
            border.width:tile.selected?2:skin.win || skin.kde?1:0
            border.color:tile.selected?(tile.primary?menu.ui.ink:menu.ui.accent):skin.border
        }
        contentItem:Label {
            text:tile.text
            font.weight:600;horizontalAlignment:Text.AlignHCenter
            minimumPixelSize:11;fontSizeMode:Text.HorizontalFit
            leftPadding:8;rightPadding:8
            color:tile.primary?menu.ui.accentText:menu.ui.ink
        }
    }
    Rectangle {anchors.fill:parent;color:"#61040712"}
    MouseArea {anchors.fill:parent;onClicked:menu.back()}
    Rectangle {
        id:card
        objectName:"power-card"
        anchors.centerIn:parent
        width:menu.grid?505:384
        height:body.height+2*menu.pad
        radius:skin.material?32:skin.curve
        color:menu.ui.panelColor
        border.width:1;border.color:skin.material?Qt.alpha(menu.ui.ink,.12):skin.border
        scale:Math.min(1.25,(menu.width-28)/width,(menu.height-28)/height,Math.max(1,menu.height/1200)) * (1 - 0.035 * menu.tools.retreat)
        transform: Translate { y: 10 * menu.tools.retreat }
        MouseArea {anchors.fill:parent}
        Column {
            id:body
            x:menu.pad;y:menu.pad;width:card.width-2*x
            spacing:15
            Item {
                width:parent.width;height:36
                Label {
                    anchors.left:parent.left;anchors.right:close.left;anchors.rightMargin:9;anchors.verticalCenter:parent.verticalCenter
                    font.pixelSize:skin.titleSize;font.weight:650
                    minimumPixelSize:14;fontSizeMode:Text.HorizontalFit
                    text:menu.confirming?menu.descriptions[menu.chosen]:I18n.t("Menu de energia")
                }
                Tile {
                    id:close;objectName:"power-back"
                    text:menu.confirming?I18n.t("Voltar"):I18n.t("Fechar")
                    width:34;height:34
                    anchors.right:parent.right
                    enabled:!menu.power.busy
                    contentItem:Label {
                        font.family:menu.tools.theme.symbolFamily;font.pixelSize:20
                        text:menu.confirming?"arrow_back":"close"
                        horizontalAlignment:Text.AlignHCenter
                    }
                    onClicked:menu.back()
                }
            }
            Item {
                width:parent.width
                height:Math.max(options.height, confirmation.height)
                Column {
                    id:options
                    width:parent.width;spacing:15
                    visible:opacity > 0
                    enabled:!menu.confirming
                    opacity:menu.confirming ? 0 : 1
                    Behavior on opacity {
                        enabled:menu.prefs.motion
                        MotionNumber { prefs: menu.prefs; token: "elementMove"; base: 150; curveName: "expressiveFastEffects" }
                    }
                    Grid {
                        id:choices
                        columns:menu.columns;spacing:menu.gap
                        width:parent.width
                        Repeater {
                            model:menu.entries
                            Tile {
                                id:option
                                required property int index
                                required property string modelData
                                objectName:"power-"+modelData
                                text:menu.titles[modelData]
                                readonly property string reason:menu.info(modelData)
                                readonly property int reasonHeight:reason ? 17 : 0
                                Accessible.description:reason
                                enabled:!menu.power.busy && (!menu.power.checking || !Rules.systemAction(modelData)) &&
                                        Rules.enabled(menu.power.states[modelData])
                                selected:enabled && menu.index===index
                                width:(choices.width-menu.gap*(menu.columns-1))/menu.columns
                                height:menu.grid?(skin.mac?84:96):Math.max(48,skin.rowHeight+8)
                                opacity:enabled?1:.72
                                onClicked:menu.pick(index)
                                contentItem:Item {
                                    Label {
                                        id:icon
                                        height:menu.grid?32:parent.height
                                        width:36
                                        x:menu.grid?(parent.width-width)/2:8
                                        y:menu.grid?(parent.height-height-22-option.reasonHeight)/2:0
                                        visible:option.modelData!=="logout"
                                        horizontalAlignment:Text.AlignHCenter
                                        font.family:menu.tools.theme.symbolFamily;font.pixelSize:menu.grid?27:22
                                        text:Rules.symbols[option.modelData]
                                        color:option.selected?menu.ui.accent:menu.ui.ink
                                    }
                                    ExitIcon {
                                        x:icon.x;y:icon.y;width:icon.width;height:icon.height
                                        ink:menu.ui.ink;size:menu.grid?24:19
                                        visible:option.modelData==="logout"
                                    }
                                    Label {
                                        id:caption
                                        x:menu.grid?3:50
                                        width:parent.width-x-3
                                        height:22
                                        y:menu.grid?icon.y+icon.height:(parent.height-height-option.reasonHeight)/2
                                        horizontalAlignment:menu.grid?Text.AlignHCenter:Text.AlignLeft
                                        minimumPixelSize:11;fontSizeMode:Text.HorizontalFit
                                        text:option.text
                                    }
                                    // Disabled buttons don't receive hover or keyboard focus.
                                    Label {
                                        objectName:"power-reason-"+option.modelData
                                        visible:!!option.reason
                                        x:caption.x;y:caption.y+caption.height
                                        width:caption.width;height:option.reasonHeight
                                        text:option.reason
                                        font.pixelSize:12;minimumPixelSize:10;fontSizeMode:Text.HorizontalFit
                                        horizontalAlignment:caption.horizontalAlignment
                                        Accessible.ignored:true
                                    }
                                }
                            }
                        }
                    }
                    Label {
                        width:parent.width;visible:!!text
                        wrapMode:Text.WordWrap;elide:Text.ElideNone
                        color:menu.ui.faint;font.pixelSize:skin.textSize-1
                        text:menu.fallback || menu.info(menu.entries[menu.index] || "")
                    }
                }
                Column {
                    id:confirmation
                    anchors.verticalCenter:parent.verticalCenter
                    width:parent.width
                    spacing:15
                    visible: opacity > 0
                    enabled: menu.confirming
                    opacity: menu.confirming ? 1 : 0
                    Behavior on opacity {
                        enabled: menu.prefs.motion
                        MotionNumber { prefs: menu.prefs; token: "elementMove"; base: 150; curveName: "expressiveFastEffects" }
                    }
                    Label {
                        width:parent.width
                        visible:!!text
                        wrapMode:Text.WordWrap;elide:Text.ElideNone
                        color:menu.ui.faint;font.pixelSize:skin.textSize-1
                        text:Rules.sleeping(menu.chosen)?
                                 (menu.power.lockFirst?I18n.t("A Ananta vai bloquear a tela antes de suspender."):
                                     I18n.t("A sessão poderá voltar sem pedir senha."))
                                 :I18n.t("Salve seu trabalho. Os aplicativos serão fechados.")
                    }
                    Label {
                        objectName:"power-hold-hint"
                        width:parent.width;visible:menu.holdTime>0
                        height:Math.ceil(font.pixelSize*3)
                        wrapMode:Text.WordWrap;elide:Text.ElideNone
                        font.pixelSize:skin.textSize-1
                        color:menu.shortPress?menu.ui.error:menu.ui.faint
                        text:menu.fraction>=1?I18n.t("Solte para confirmar."):
                            menu.shortPress?I18n.t("Clique curto. Segure até a barra encher e solte."):
                            I18n.t("Segure o botão ou a tecla Enter por %1 s e solte.",[I18n.number(menu.holdTime/1000)])
                        Accessible.role:Accessible.StaticText
                        Accessible.name:text
                    }
                    Row {
                        id:actions
                        width:parent.width;height:44;spacing:10
                        readonly property real buttonWidth:(width-spacing)/2
                        Tile {
                            objectName:"power-cancel"
                            width:actions.buttonWidth;height:actions.height;selected:!menu.accepting
                            text:I18n.t("Cancelar");onClicked:menu.back()
                        }
                        Tile {
                            id:yes
                            objectName:"power-confirm"
                            width:actions.buttonWidth;height:actions.height;selected:menu.accepting
                            text:!menu.holdTime?(menu.titles[menu.chosen] || ""):
                                 menu.fraction>=1?I18n.t("Solte para confirmar."):menu.holdLabel
                            primary:true
                            onPressed:menu.begin(0)
                            onClicked:if (menu.heldKey===0) menu.finish()
                            onCanceled:menu.cancelHold()
                            Rectangle {
                                visible:menu.holdTime>0
                                anchors.horizontalCenter:parent.horizontalCenter
                                anchors.bottom:parent.bottom;anchors.bottomMargin:5
                                height:4;radius:2;width:Math.max(0,parent.width-34)
                                color:Qt.alpha(menu.ui.accentText,.22)
                                Rectangle {
                                    height:parent.height;radius:parent.radius
                                    width:parent.width*menu.fraction
                                    color:menu.ui.accentText
                                }
                            }
                        }
                    }
                }
            }
        }
    }
}

