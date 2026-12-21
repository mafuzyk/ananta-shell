pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls as Controls
import QtQuick.Layouts
import Quickshell
import "ClipRules.js" as Clips

// These are the same actions in the launcher, bar, control center and Jay IPC.
Item {
    id: ui
    required property var tools
    readonly property var theme: tools.theme
    readonly property string page: parent?.objectName === "utility-base" ? tools.contentPage : tools.presented
    readonly property var capture: tools.capture
    readonly property var recorder: tools.screencast
    readonly property bool video: !!tools.videoMode
    readonly property bool canCrop: video ? recorder.available : capture.canRegion
    function shoot(box:var):void {
        if (video) recorder.take(box)
        else capture.take(box)
    }
    readonly property var history: tools.clip
    readonly property bool screenMode: page === "capture"
    readonly property bool pasting: page === "clipboard"
    readonly property bool display: page === "display"
    readonly property bool selecting: page === "region"
    readonly property int selectionWidth: region.selection.width
    readonly property var outputs: tools.devices
    property string selectedOutput: tools.output?.name || ""
    readonly property var device: outputs.find(d => d.name === selectedOutput) || outputs[0] || null

    DesktopSurface { id: skin; theme: ui.theme; name: ui.tools.prefs.controlsTheme }
    readonly property var style: skin.ui
    readonly property color ink: style.ink
    readonly property color accent: style.accent
    readonly property color accentInk: style.accentText
    readonly property color secondary: Qt.alpha(ink, .74)
    readonly property color tile: Qt.alpha(ink, .079)
    readonly property color plate: Qt.alpha(style.panelColor, .985)
    readonly property int curve: skin.material ? Math.min(26, theme.curve) : skin.curve
    readonly property int corner: Math.min(curve, skin.buttonRadius)
    readonly property int normal: skin.mac ? 14 : 15
    readonly property int gap: skin.material ? 20 : 17
    readonly property bool narrow: width < 645
    readonly property string family: style.family
    readonly property real fit: Math.min(1, (width-20) / panel.width, (height-20) / panel.height)
    property string filterKind:"all"
    readonly property var config:tools.prefs.setup
    property int textId:-1
    property bool qr:false
    readonly property var shareCode:share.item
    property var removal:null
    readonly property var reading:textId<0 ? null : rows.find(r=>r.id===textId && !r.key) || null
    readonly property bool inList:!preview && !reading && !removal
    function showText(index:int,code:bool):void {
        const row=rows[index]
        if (!pasting || !row || row.key || (code && !config.clipQR)) return
        current=index
        textId=row.id
        qr=code
        detail.forceActiveFocus()
    }
    function askRemoval(id:var):void {
        if (!pasting || removal) return
        const plan=Clips.removal(history.entries,id)
        if (!plan) return
        if (!config.clipConfirm && !plan.pins) {
            history.erase(plan,true)
            backToList()
            return
        }
        removal=plan
        safeButton.forceActiveFocus()
    }
    function confirmRemoval(includePins:bool):void {
        if (!removal) return
        const plan=removal
        removal=null
        history.erase(plan,includePins)
        if (plan.all) field.clear()
        backToList()
    }
    function refuseRemoval():void {
        removal=null
        if (reading) detail.forceActiveFocus()
        else if (preview) enlarged.forceActiveFocus()
        else field.forceActiveFocus()
    }
    onReadingChanged:if (!reading && textId>=0) backToList()
    readonly property var filters:history.images?["all","pins","text","pictures"]:["all","pins"]
    readonly property var filterNames:({all:I18n.t("Tudo"),pins:I18n.t("Favoritos"),text:I18n.t("Textos"),pictures:I18n.t("Imagens")})
    readonly property bool masked:!!tools.prefs.setup.clipMask
    readonly property var rows: Clips.filter(history.entries,field.text,filterKind,I18n.t("Imagem"))
    function changeFilter():void {
        filterKind=filters[(filters.indexOf(filterKind)+1)%filters.length]
        history.lastFilter=config.clipRemember ? filterKind : ""
        current=0
        field.forceActiveFocus()
    }
    function pinItem(index:int):void {
        const row=rows[index]
        if (!row) return
        history.pin(row.id)
        current=Math.max(0,rows.findIndex(r=>r.id===row.id))
        field.forceActiveFocus()
    }
    property int current: 0
    property string previewKey: ""
    readonly property var preview: previewKey ? rows.find(r => r.key === previewKey) ?? null : null
    readonly property bool imageSelected: !!rows[current]?.key
    readonly property string warning: history.excluded ? I18n.t("Histórico pausado pelo app em foco") :
        history.restored && !history.sessionMemory ? I18n.t("Reiniciar a Ananta limpará o histórico.") :
        history.issue==="full" ? I18n.t("Histórico cheio. Libere um favorito.") :
        history.issue === "copy" ? I18n.t("Não foi possível copiar a imagem.") :
        history.issue === "too-large" ? I18n.t("Limite por imagem de 16 MiB e 24 MP.") :
        history.issue === "invalid" ? I18n.t("Não foi possível abrir a imagem.") : ""
    function imageInfo(row: var): string {
        return row ? row.width + " × " + row.height + " px" : ""
    }
    function imageSize(row: var): string {
        if (!row) return ""
        return row.size >= 1048576 ? I18n.number(row.size/1048576, 1) + " MiB" :
            Math.max(1, Math.round(row.size/1024)) + " KiB"
    }
    function showImage(index: int): void {
        const row = rows[index]
        if (!row?.key) return
        current = index
        previewKey = row.key
        enlarged.forceActiveFocus()
    }
    function backToList(): void {
        textId=-1
        qr=false
        previewKey = ""
        field.forceActiveFocus()
        list.positionViewAtIndex(current, ListView.Contain)
    }
    onRowsChanged: {
        if (previewKey) {
            const index = rows.findIndex(row => row.key === previewKey)
            if (index < 0) backToList()
            else current = index
        }
        current = Math.max(0, Math.min(current, rows.length-1))
        if (rows.length) list.positionViewAtIndex(current, ListView.Contain)
    }
    function enter(): void {
        if (display && device) device.light("read", 0)
        if (pasting) {
            const initial=(config.clipRemember && history.lastFilter) || config.clipFilter
            filterKind=filters.includes(initial)?initial:"all"
            removal=null
            textId=-1
            qr=false
            previewKey = ""
            field.clear()
            current = 0
            list.positionViewAtBeginning()
            if (history.optedIn) field.forceActiveFocus()
        }
    }
    function step(n: int): void {
        if (!rows.length) return
        current = (current + rows.length + n) % rows.length
        list.positionViewAtIndex(current, ListView.Contain)
    }
    function key(event: var): void {
        const k = event.key
        event.accepted = true
        if (pasting && removal) {
            if (k===Qt.Key_Escape || k===Qt.Key_Backspace) refuseRemoval()
            else event.accepted=false
            return
        }
        if (pasting && reading) {
            if (k===Qt.Key_Escape || k===Qt.Key_Backspace || k===Qt.Key_Space) backToList()
            else if (k===Qt.Key_Delete) askRemoval(reading.id)
            else if (k===Qt.Key_R && (event.modifiers & Qt.ControlModifier) && config.clipQR) qr=!qr
            else if (k===Qt.Key_Return || k===Qt.Key_Enter) history.restore(reading.id)
            else event.accepted=false
            return
        }
        if (pasting && preview) {
            if (k === Qt.Key_Escape || k === Qt.Key_Space || k === Qt.Key_Backspace) backToList()
            else if (k === Qt.Key_Enter || k === Qt.Key_Return) history.restore(preview.id)
            else if (k === Qt.Key_Delete) askRemoval(preview.id)
            else if ([Qt.Key_Left,Qt.Key_Up,Qt.Key_Right,Qt.Key_Down].includes(k)) {
                const direction = (k === Qt.Key_Up || k === Qt.Key_Left) ? -1 : 1
                for (let offset=1; offset<rows.length; ++offset) {
                    const next = (current + rows.length + direction*offset) % rows.length
                    if (rows[next].key) { showImage(next); break }
                }
            } else event.accepted = false
            return
        }
        if (k === Qt.Key_Escape) {
            if (pasting && field.text) { field.clear(); return }
            tools.dismiss()
        } else if (screenMode && k===Qt.Key_V && !event.isAutoRepeat) tools.videoMode=!video
        else if (screenMode && (k === Qt.Key_Return || k === Qt.Key_Enter) && !event.isAutoRepeat) shoot(null)
        else if (screenMode && k === Qt.Key_R && canCrop) tools.open("region", false)
        else if (pasting && !history.optedIn && (k === Qt.Key_Return || k === Qt.Key_Enter) && history.available)
            activate.click()
        else if (pasting && history.optedIn) {
            const item = rows[current]
            if (k === Qt.Key_Down || k === Qt.Key_Up) step(k === Qt.Key_Down ? 1 : -1)
            else if (k===Qt.Key_P && (event.modifiers & Qt.ControlModifier)) pinItem(current)
            else if (k===Qt.Key_F && (event.modifiers & Qt.ControlModifier)) changeFilter()
            else if (item?.key && k === Qt.Key_Space) showImage(current)
            else if (item && !item.key && k===Qt.Key_R && (event.modifiers & Qt.ControlModifier) && config.clipQR) showText(current,true)
            else if (item && !item.key && k===Qt.Key_Space && config.clipPreview) showText(current,false)
            else if (item && (k === Qt.Key_Return || k === Qt.Key_Enter)) history.restore(item.id)
            else if (item && k === Qt.Key_Delete && (!field.text || (event.modifiers & Qt.ShiftModifier)))
                askRemoval(item.id)
            else event.accepted = false
        } else event.accepted = false
    }

    component Label: Text {
        font.family: ui.family
        font.pixelSize: ui.normal
        color: ui.ink
        elide: Text.ElideRight
        maximumLineCount: 1
        textFormat: Text.PlainText
        verticalAlignment: Text.AlignVCenter
    }
    component Icon: Text {
        font.family: ui.theme.symbolFamily
        font.features: ({"liga":1})
        font.pixelSize: 22
        color: ui.ink
        verticalAlignment: Text.AlignVCenter
        horizontalAlignment: Text.AlignHCenter
        Accessible.ignored: true
    }
    component Command: Controls.AbstractButton {
        id: command
        property string symbol: ""
        property string hint: text
        property bool filled: false
        property bool flat: false
        property bool chosen: false
        property color tint: filled ? ui.accentInk : ui.ink
        // Mouse toggles should leave Enter bound to the default action.
        // Keyboard users can still Tab to and activate each control.
        focusPolicy: Qt.TabFocus
        hoverEnabled: true
        Accessible.name: hint
        implicitHeight: 40
        implicitWidth: text ? pair.implicitWidth + 28 : 40
        opacity: enabled ? 1 : .47
        scale: down && ui.tools.prefs.motion ? .96 : 1
        Behavior on scale { MotionNumber { prefs: ui.tools.prefs; token: "elementMove"; base: 90; curveName: "expressiveFastEffects" } }
        Controls.ToolTip.visible: (hovered || visualFocus) && !pressed && !!hint && (!text || hint !== text)
        Controls.ToolTip.delay: 410
        Controls.ToolTip.text: hint
        Keys.onReturnPressed: click()
        Keys.onEnterPressed: click()
        background: Rectangle {
            radius: Math.min(height / 2, ui.corner)
            color: command.filled ? ui.accent : command.chosen ? Qt.alpha(ui.accent,.22) :
                command.hovered ? Qt.alpha(ui.ink,.155) : command.flat ? "transparent" : ui.tile
            border.width: command.visualFocus ? 2 : command.chosen ? 1 : 0
            border.color: command.filled ? ui.ink : ui.accent
        }
        contentItem: Item {
            Row {
                id: pair
                anchors.centerIn: parent
                spacing: 8
                Icon { visible: !!text; height: command.height; text: command.symbol; color: command.tint; font.pixelSize: 21 }
                Label {
                    visible: !!text; height: command.height; text: command.text
                    color: command.tint; font.weight: 600; font.pixelSize: ui.normal - 1
                }
            }
        }
    }
    component Track: Item {
        id: control
        required property string label
        required property string symbol
        required property real start
        required property real end
        required property real step
        required property real amount
        property bool available: true
        property bool pending: false
        property string format: "%"
        signal change(real value)
        signal commit(real value)
        height: 45
        opacity: available ? 1 : .57
        Icon { id: icon; x: 0; width: 26; height: parent.height; text: control.symbol; font.pixelSize: 21 }
        Label { id: desc; x: 36; width: 132; height: parent.height; text: control.label }
        Controls.Slider {
            id: slider
            x: 170; width: parent.width - x - 76; height: parent.height
            focusPolicy: Qt.StrongFocus
            enabled: control.available
            from: control.start; to: control.end; stepSize: control.step
            objectName: control.objectName ? control.objectName + "-slider" : ""
            // Keep drag ownership until release. A late monitor reading must
            // not move the handle under the pointer or replace the next target.
            property real draft: NaN
            Binding on value {
                when: !slider.pressed && !control.pending
                value: control.amount
                restoreMode: Binding.RestoreNone
            }
            Accessible.name: control.label
            snapMode: Controls.Slider.SnapAlways
            onMoved: {
                control.change(value)
                if (pressed) draft = value
                else control.commit(value)
            }
            onPressedChanged: {
                if (!pressed && enabled && Number.isFinite(draft)) control.commit(draft)
                draft = NaN
            }
            background: Rectangle {
                anchors.verticalCenter: parent.verticalCenter
                x: slider.leftPadding; width: slider.availableWidth
                height: skin.material ? 9 : 5; radius: height / 2
                color: Qt.alpha(ui.ink, .16)
                Rectangle {
                    width: slider.visualPosition * parent.width; height: parent.height; radius: parent.radius
                    color: ui.accent
                }
            }
            handle: Rectangle {
                x: slider.leftPadding + slider.visualPosition * (slider.availableWidth - width)
                anchors.verticalCenter: parent.verticalCenter
                width: slider.pressed || slider.visualFocus ? 23 : 19; height: width; radius: width/2
                color: ui.accent; border.width: slider.visualFocus ? 3 : 2
                border.color: slider.visualFocus ? ui.ink : ui.plate
            }
        }
        Label {
            anchors.right: parent.right
            height: parent.height; width: 72
            horizontalAlignment: Text.AlignRight
            text: !control.available ? "—" : control.format === "gamma" ?
                I18n.number(slider.value,2) : Math.round(slider.value) + control.format
            font.weight: 600
        }
    }
    Rectangle {
        anchors.fill: parent
        color: ui.screenMode || ui.selecting ? "transparent" : "#4104050a"
        MouseArea { anchors.fill: parent; acceptedButtons: Qt.LeftButton | Qt.RightButton; onClicked: ui.tools.dismiss() }
    }
    Rectangle {
        id: panel
        visible: !ui.selecting
        width: ui.screenMode ? 604 : ui.display ? 562 : 512
        height: ui.screenMode ? 165 : ui.display ? 514 : ui.history.optedIn ? 504 : 355
        radius: ui.curve
        color: ui.plate
        border.width: 1; border.color: Qt.alpha(ui.ink, .19)
        anchors.horizontalCenter: parent.horizontalCenter
        y: ui.screenMode ? Math.max(0, (ui.height - height*ui.fit-32)/2 + Math.min(ui.height*.24, (ui.height-height*ui.fit)/2-4)) :
            (ui.height - height*ui.fit)/2
        readonly property bool anchored: ui.tools.pointerOpen && ui.tools.triggerAnchor.valid
        readonly property var triggerShift: ui.tools.triggerOffsetFor(x, y, width, height, 14)
        transformOrigin: panel.anchored ? ui.tools.originFor(x, y, width, height, Item.Top) : Item.Top
        scale: ui.fit * (1 - ui.tools.retreat * .034)
        transform: Translate {
            x: panel.anchored ? panel.triggerShift.x * ui.tools.retreat :
                (ui.tools.prefs.vertical ? (ui.tools.prefs.barEdge === "left" ? -12 : 12) * ui.tools.retreat : 0)
            y: panel.anchored ? panel.triggerShift.y * ui.tools.retreat :
                (ui.tools.prefs.vertical ? 0 : (ui.tools.prefs.barEdge === "bottom" ? 12 : -12) * ui.tools.retreat)
        }
        Behavior on height { MotionNumber { prefs: ui.tools.prefs; token: "elementMove"; base: 180; curveName: "standardDecel" } }
        MouseArea { anchors.fill: parent }
        RowLayout {
            id: head
            x: ui.gap; y: 14; width: parent.width - 2*x; height: 42; spacing: 10
            Icon { text: ui.screenMode ? ui.video?"lens":"screenshot_monitor" : ui.pasting ? "content_paste" : "brightness_6"; color: ui.accent }
            Label {
                Layout.fillWidth: true; font.pixelSize: skin.material ? 21 : 17
                font.weight: 660
                text: ui.pasting ? I18n.t("Área de transferência") : ui.screenMode ? ui.video?I18n.t("Gravar tela"):I18n.t("Capturar tela") : I18n.t("Brilho e cor")
            }
            Command {
                objectName:"utility-mode"
                visible:ui.screenMode
                symbol:ui.video?"photo_camera":"lens"
                text:ui.video?I18n.t("Foto"):I18n.t("Vídeo")
                hint:text+"  ·  V"
                onClicked:ui.tools.videoMode=!ui.video
            }
            Command {
                visible: ui.display && ui.outputs.length > 1
                text: ui.device?.name || ""
                symbol: "monitor"
                hint: I18n.t("Trocar de monitor")
                onClicked: {
                    const index = ui.outputs.indexOf(ui.device)
                    ui.selectedOutput = ui.outputs[(index+1)%ui.outputs.length].name
                    ui.device?.light("read", 0)
                }
            }
            Label { visible: ui.display && ui.outputs.length === 1; text: ui.device?.name || ""; color: ui.secondary }
            Command {
                visible: ui.pasting && ui.history.optedIn
                objectName: "utility-pause"
                symbol: ui.history.paused ? "play_arrow" : "pause"
                chosen: ui.history.paused
                hint: ui.history.paused ? I18n.t("Retomar histórico") : I18n.t("Pausar histórico")
                onClicked: ui.history.paused = !ui.history.paused
            }
            Command {
                visible: ui.pasting && ui.history.optedIn
                objectName: "utility-disable"; symbol: "power_settings_new"; hint: I18n.t("Desativar e limpar")
                onClicked: { ui.history.enable(false, false); field.clear() }
            }
            Command { symbol: "close"; flat: true; hint: I18n.t("Fechar"); onClicked: ui.tools.dismiss() }
        }
        Item {
            id: area
            x: ui.gap; y: 67
            width: parent.width - 2*x
            height: parent.height - y - 17

            Column {
                visible: ui.screenMode
                width: parent.width; spacing: 9
                RowLayout {
                    width: parent.width; spacing: 8
                    Command {
                        symbol: "screenshot_region"; text: I18n.t("Selecionar região")
                        hint: I18n.t("Selecionar região") + "  ·  R"
                        enabled: ui.canCrop
                        onClicked: ui.tools.open("region", true)
                    }
                    Command {
                        visible: !ui.video && !ui.capture.embedded
                        symbol: ui.capture.cursor ? "mouse" : "mouse_lock_off"
                        chosen: ui.capture.cursor
                        hint: I18n.t("Incluir o cursor")
                        Accessible.checkable: true; Accessible.checked: chosen
                        onClicked: ui.tools.prefs.setTune("capturePointer",!ui.capture.cursor)
                    }
                    Command {
                        visible:!ui.video
                        objectName:"utility-review";symbol:"edit"
                        chosen:ui.capture.review
                        hint:I18n.t("Anotar antes de salvar ou copiar")
                        Accessible.checkable:true;Accessible.checked:chosen
                        onClicked:ui.tools.prefs.setTune("captureReview",!ui.capture.review)
                    }
                    Command {
                        objectName:"record-audio"
                        visible:ui.video
                        chosen:!!ui.tools.prefs.setup.recordAudio
                        symbol:chosen?"mic":"mic_off"
                        hint:I18n.t("Gravar áudio do dispositivo padrão")
                        Accessible.checkable:true;Accessible.checked:chosen
                        onClicked:ui.tools.prefs.setTune("recordAudio",!chosen)
                    }
                    Command {
                        objectName: "utility-delay"
                        symbol: "timer"
                        text: ui.capture.delay ? ui.capture.delay + " s" : I18n.t("Sem atraso")
                        hint: I18n.t("Temporizador")
                        onClicked: ui.tools.prefs.setTune("captureDelay",ui.capture.delay===0?3:ui.capture.delay===3?5:0)
                    }
                    Item { Layout.fillWidth: true }
                    Command {
                        symbol: ui.video?"lens":"fullscreen"
                        text: ui.video?I18n.t("Gravar tela"):I18n.t("Tela inteira")
                        filled: true
                        hint: text + "  ·  Enter"
                        enabled: ui.video?ui.recorder.available:ui.capture.available
                        onClicked: ui.shoot(null)
                    }
                }
                RowLayout {
                    width: parent.width; spacing: 3
                    Command {
                        visible: ui.video
                        text: (ui.tools.prefs.setup.recordFormat || "mkv").toUpperCase()
                        hint:I18n.t("Formato do vídeo")
                        flat:true;implicitHeight:33
                        onClicked:ui.tools.prefs.setTune("recordFormat",text==="MKV"?"mp4":"mkv")
                    }
                    Command {
                        visible:ui.video
                        text: (ui.tools.prefs.setup.recordRate || "30")+" fps"
                        hint:I18n.t("Quadros por segundo")
                        flat:true;implicitHeight:33
                        onClicked:ui.tools.prefs.setTune("recordRate",text==="30 fps"?"60":"30")
                    }
                    Command {
                        visible: !ui.video && ui.capture.available
                        objectName: "utility-destination"
                        text: ui.capture.destination === "both" ? I18n.t("Salvar e copiar") :
                            ui.capture.destination === "copy" ? I18n.t("Só copiar") : I18n.t("Só salvar")
                        symbol: ui.capture.destination === "copy" ? "content_copy" : "save"
                        flat: true; implicitHeight: 33; enabled: ui.capture.canCopy || ui.capture.destination==="copy"
                        onClicked: ui.tools.prefs.setTune("captureDestination",ui.capture.destination==="both"?"copy":ui.capture.destination==="copy"?"save":"both")
                    }
                    Label {
                        Layout.fillWidth: true; horizontalAlignment: Text.AlignRight
                        color: ui.secondary; font.pixelSize: ui.normal-2
                        textFormat: Text.PlainText
                        text: ui.video ? ui.recorder.explanation : ui.capture.embedded && !ui.capture.available ? I18n.t("A prévia exige uma única tela.") :
                            !ui.capture.available ? I18n.t("Instale o grim e reinicie a shell.") :
                            ui.capture.destination === "copy" ? I18n.t("Nenhum arquivo será criado.") :
                            ui.capture.embedded ? I18n.t("O arquivo será apagado ao fechar a prévia.") :
                            (ui.capture.fileFormat || "png").toUpperCase()+"   ·   "+(ui.capture.folder ? ui.capture.folder.split("/").filter(Boolean).slice(-2).join(" / ") : I18n.t("Imagens / Capturas de tela"))
                    }
                }
            }

            Item {
                visible: ui.pasting && !ui.history.optedIn
                anchors.fill: parent
                Rectangle {
                    anchors.horizontalCenter: parent.horizontalCenter
                    y: 4; width: 88; height: 82; radius: 26
                    rotation: -10; color: Qt.alpha(ui.accent, .20)
                    Rectangle {
                        x: 12; y: 8; rotation: 19
                        width: 75; height: 73; radius: 20; color: ui.accent
                        Icon { anchors.centerIn: parent; color: ui.accentInk; text: "content_paste"; font.pixelSize: 40 }
                    }
                }
                Label {
                    width: parent.width; y: 108
                    horizontalAlignment: Text.AlignHCenter; font.pixelSize: 20; font.weight: 630
                    text: ui.history.canIncludeImages ? I18n.t("O que a Ananta deve guardar?") :
                        ui.history.available ? I18n.t("Volte ao que copiou") : I18n.t("Histórico indisponível")
                }
                Label {
                    width: parent.width-24; x: 12; y: 143; wrapMode: Text.WordWrap; maximumLineCount: 4
                    horizontalAlignment: Text.AlignHCenter; font.pixelSize: 14; lineHeight: 1.18; color: ui.secondary
                    text: !ui.history.available ? I18n.t("O histórico requer suporte a ext-data-control.") :
                        ui.history.failed && ui.history.erasePending ? I18n.t("Não foi possível limpar o histórico.") :
                        ui.history.canIncludeImages ? I18n.t("A Ananta lembra sua escolha. Até %1 itens, incluindo 8 imagens, ficam na memória até bloquear a tela ou sair. Pause antes de copiar dados privados.",[ui.tools.prefs.setup.clipLimit]) :
                        I18n.t("A Ananta lembra sua escolha. Até %1 textos ficam na memória até bloquear a tela ou sair. Pause antes de copiar dados privados.",[ui.tools.prefs.setup.clipLimit])
                }
                Row {
                    anchors.horizontalCenter: parent.horizontalCenter
                    anchors.bottom: parent.bottom; anchors.bottomMargin: 3
                    spacing: 10
                    Command {
                        objectName: "utility-text-only"
                        visible: ui.history.canIncludeImages
                        text: I18n.t("Só texto")
                        onClicked: { ui.history.enable(true, false); field.forceActiveFocus() }
                    }
                    Command {
                        id: activate; objectName: "utility-enable"
                        filled: true
                        text: ui.history.canIncludeImages ? I18n.t("Texto e imagens") :
                            ui.history.available ? I18n.t("Ativar histórico") : I18n.t("Fechar")
                        onClicked: {
                            if (!ui.history.available) { ui.tools.dismiss(); return }
                            ui.history.enable(true, ui.history.canIncludeImages)
                            field.forceActiveFocus()
                        }
                    }
                }
            }
            Item {
                visible: ui.pasting && ui.history.optedIn && ui.inList
                anchors.fill: parent; clip: true
                Rectangle {
                    width: parent.width; height: 44; radius: Math.min(height/2, ui.corner)
                    color: ui.tile; border.width: field.activeFocus ? 1 : 0; border.color: ui.accent
                    Icon { x: 13; height: parent.height; text: "search"; color: ui.secondary }
                    Controls.TextField {
                        id: field
                        objectName:"utility-search"
                        x: 41; width: filterBtn.x-x-38; height: parent.height
                        color: ui.ink; font.family: ui.family; font.pixelSize: ui.normal
                        selectByMouse: true
                        placeholderText: ui.history.paused || ui.history.excluded ? I18n.t("Histórico pausado") : I18n.t("Buscar no histórico")
                        placeholderTextColor: ui.secondary
                        selectionColor: ui.accent; selectedTextColor: ui.accentInk
                        Accessible.name: placeholderText
                        background: null
                        onTextChanged: ui.current = 0
                        Keys.onPressed: event => {
                            if ([Qt.Key_Up,Qt.Key_Down,Qt.Key_Return,Qt.Key_Enter,Qt.Key_Escape].includes(event.key) ||
                                ([Qt.Key_P,Qt.Key_F,Qt.Key_R].includes(event.key) && (event.modifiers & Qt.ControlModifier)) ||
                                (event.key === Qt.Key_Space && (ui.imageSelected || ui.config.clipPreview) && (!text || (event.modifiers & Qt.ControlModifier))) ||
                                (event.key === Qt.Key_Delete && (!text || (event.modifiers & Qt.ShiftModifier)))) ui.key(event)
                            else event.accepted = false
                        }
                    }
                    Command {
                        id:filterBtn
                        objectName:"utility-filter"
                        anchors.right:parent.right;anchors.rightMargin:4;anchors.verticalCenter:parent.verticalCenter
                        hint:I18n.t("Alternar filtro · Ctrl+F")
                        symbol:ui.filterKind==="pins"?"star":"tune";text:ui.filterNames[ui.filterKind]
                        chosen:ui.filterKind!=="all";implicitHeight:35
                        onClicked:ui.changeFilter()
                    }
                    Command {
                        anchors.right: filterBtn.left; anchors.verticalCenter: parent.verticalCenter
                        symbol: "close"; flat: true; visible: !!field.text
                        hint: I18n.t("Limpar busca"); onClicked: { field.clear(); field.forceActiveFocus() }
                    }
                }
                ListView {
                    id: list
                    y: 56; width: parent.width; height: Math.max(35, parent.height-y-53)
                    clip: true; spacing: 5; boundsBehavior: Flickable.StopAtBounds
                    currentIndex: ui.current; model: ui.rows
                    Controls.ScrollBar.vertical: Controls.ScrollBar { policy: Controls.ScrollBar.AsNeeded }
                    delegate: Rectangle {
                        id: entry
                        required property int index
                        required property var modelData
                        readonly property bool picture: !!modelData.key
                        readonly property bool canExpand: picture || ui.config.clipPreview || ui.config.clipQR
                        width: list.width - 7; height: picture ? 85 : 63; radius: Math.min(16, ui.corner)
                        readonly property bool selected: ui.current === index
                        color: selected ? Qt.alpha(ui.accent, .18) : content.hovered ? ui.tile : "transparent"
                        border.width: selected || content.visualFocus ? 1 : 0
                        border.color: ui.accent
                        Controls.AbstractButton {
                            id: content
                            width: parent.width - (entry.canExpand ? 135 : 88); height: parent.height
                            focusPolicy: Qt.StrongFocus; hoverEnabled: true
                            Accessible.name: entry.picture ? I18n.t("Copiar imagem") + " " + entry.modelData.format +
                                " " + ui.imageInfo(entry.modelData) : I18n.t("Copiar texto") + " " + (entry.index + 1)
                            onClicked: ui.history.restore(entry.modelData.id)
                            onVisualFocusChanged: if (visualFocus) ui.current = entry.index
                            Keys.onReturnPressed: click()
                            Keys.onEnterPressed: click()
                            Keys.onSpacePressed: event => {
                                if (entry.picture) ui.showImage(entry.index)
                                else if (entry.canExpand) ui.showText(entry.index,!ui.config.clipPreview)
                                else event.accepted = false
                            }
                            contentItem: Item {
                                Icon {
                                    visible: !entry.picture
                                    x: 13; height: parent.height
                                    text: entry.selected ? "content_copy" : "notes"
                                    color: entry.selected ? ui.accent : ui.secondary
                                }
                                Label {
                                    visible: !entry.picture
                                    x: 48; width: parent.width - x - 8; height: parent.height
                                    maximumLineCount: 2; wrapMode: Text.WrapAnywhere
                                    text: entry.picture ? "" : ui.masked?"••••••••":entry.modelData.text.slice(0, 512).trim()
                                }
                                Rectangle {
                                    visible: entry.picture
                                    x: 10; y: 9; width: 112; height: 67
                                    color: Qt.alpha(ui.ink,.075); radius: Math.min(10,ui.corner)
                                    Image {
                                        anchors.fill: parent; anchors.margins: 3
                                        fillMode: Image.PreserveAspectFit
                                        cache: false
                                        asynchronous: true
                                        source: entry.picture && !ui.masked ? entry.modelData.preview : ""
                                    }
                                }
                                Column {
                                    visible: entry.picture; x: 136; width: parent.width-x-4
                                    anchors.verticalCenter: parent.verticalCenter; spacing: 5
                                    Label {
                                        width: parent.width; font.weight: 620
                                        text: entry.picture ? ui.imageInfo(entry.modelData) : ""
                                    }
                                    Label {
                                        width: parent.width; color: ui.secondary; font.pixelSize: ui.normal-2
                                        text: entry.picture ? entry.modelData.format + "   ·   " + ui.imageSize(entry.modelData) +
                                            "   ·   " + ui.tools.prefs.minutes(new Date(entry.modelData.time)) : ""
                                    }
                                }
                            }
                        }
                        Command {
                            objectName:"utility-pin-"+entry.index
                            anchors.right:parent.right;anchors.rightMargin:entry.canExpand?91:47
                            anchors.verticalCenter:parent.verticalCenter
                            symbol:"star";flat:!chosen;chosen:!!entry.modelData.pinned
                            hint:chosen?I18n.t("Desafixar · Ctrl+P"):I18n.t("Fixar · Ctrl+P")
                            Accessible.checkable:true;Accessible.checked:chosen
                            onClicked:ui.pinItem(entry.index)
                        }
                        Command {
                            objectName: "utility-enlarge-" + entry.index
                            anchors.right: parent.right; anchors.rightMargin: 47; anchors.verticalCenter: parent.verticalCenter
                            visible:entry.canExpand;symbol:entry.picture?"open_in_full":ui.config.clipQR?"grid_on":"notes";flat:true
                            hint:entry.picture?I18n.t("Ver imagem inteira · Espaço"):ui.config.clipQR?
                                I18n.t("Mostrar QR Code · Ctrl+R"):I18n.t("Ler texto · Espaço")
                            onClicked:entry.picture?ui.showImage(entry.index):ui.showText(entry.index,ui.config.clipQR)
                        }
                        Command {
                            anchors.right: parent.right; anchors.rightMargin: 3; anchors.verticalCenter: parent.verticalCenter
                            flat: true; symbol: "close"; hint: I18n.t("Remover do histórico")
                            onClicked:ui.askRemoval(entry.modelData.id)
                        }
                    }
                    Column {
                        visible: !ui.rows.length || ui.history.failed
                        anchors.centerIn: parent; width: parent.width - 36; spacing: 12
                        Icon { anchors.horizontalCenter: parent.horizontalCenter; font.pixelSize: 38; color: ui.secondary;
                            text: ui.history.failed ? "error" : field.text ? "search_off" : ui.history.paused ? "pause" : "content_paste" }
                        Label {
                            width: parent.width; horizontalAlignment: Text.AlignHCenter; color: ui.secondary
                            maximumLineCount: 3; wrapMode: Text.WordWrap
                            text: ui.history.failed ? (ui.history.erasePending ? I18n.t("Não foi possível limpar o histórico.") :
                                ui.history.attached ? I18n.t("Não foi possível iniciar o histórico no Hyprland.") :
                                I18n.t("O Jay não autorizou o histórico.")) :
                                field.text ? I18n.t("Nenhum item encontrado.") : ui.history.paused ? I18n.t("Histórico pausado") :
                                !ui.history.ready ? I18n.t("Conectando…") :
                                ui.history.images ? I18n.t("Copie um texto ou uma imagem para ver aqui.") : I18n.t("Copie um texto para ele aparecer aqui.")
                        }
                        Command { objectName:"utility-retry"; visible: ui.history.failed; text: I18n.t("Tentar de novo"); anchors.horizontalCenter: parent.horizontalCenter
                            onClicked: ui.history.retry() }
                    }
                }
                RowLayout {
                    anchors.bottom: parent.bottom; width: parent.width
                    Label { Layout.fillWidth: true; color: ui.secondary; font.pixelSize: ui.normal-2
                        text: ui.warning || (ui.history.paused ? I18n.t("Histórico pausado") :
                            ui.imageSelected ? (field.text ? I18n.t("Ctrl+Espaço amplia  ·  Enter copia") : I18n.t("Espaço amplia  ·  Enter copia")) :
                            ui.history.entries.length ? I18n.t("Enter recopia  ·  Delete remove") : I18n.t("Até bloquear a tela ou sair")) }
                    Command {
                        objectName:"utility-clear"; symbol: "delete"; text: I18n.t("Limpar tudo"); enabled: ui.history.entries.length > 0
                        onClicked:ui.askRemoval(null)
                    }
                }
            }


            Item {
                id:detail
                anchors.fill:parent
                visible:ui.pasting && ui.history.optedIn && !!ui.reading && !ui.removal
                Keys.onPressed:e=>ui.key(e)
                RowLayout {
                    width:parent.width
                    Command {symbol:"arrow_back";hint:I18n.t("Voltar");onClicked:ui.backToList()}
                    Label {Layout.fillWidth:true;font.weight:620;text:ui.qr ? "QR Code":I18n.t("Texto")}
                    Command {
                        visible:ui.config.clipQR && ui.config.clipPreview
                        symbol:ui.qr?"notes":"grid_on";text:ui.qr?I18n.t("Ler texto"):"QR Code"
                        onClicked:{ui.qr=!ui.qr;detail.forceActiveFocus()}
                    }
                }
                Loader {
                    id:share
                    objectName:"clip-code"
                    x:1;y:50;width:parent.width-2;height:parent.height-y-58
                    active:detail.visible && ui.pasting && ui.qr && ui.config.clipQR && !ui.history.suspended
                    sourceComponent:ClipCode {surface:ui.style;payload:ui.reading?.text || ""}
                }
                Flickable {
                    id:scrollText
                    x:1;y:50;width:parent.width-2;height:parent.height-y-58
                    visible:detail.visible && !ui.qr
                    clip:true;boundsBehavior:Flickable.StopAtBounds
                    onVisibleChanged:contentY=0
                    contentWidth:width;contentHeight:original.implicitHeight+16
                    Controls.ScrollBar.vertical:Controls.ScrollBar {}
                    Text {
                        id:original
                        x:10;y:8;width:scrollText.width-24
                        textFormat:Text.PlainText;wrapMode:Text.WrapAnywhere
                        color:ui.ink;font.family:ui.family;font.pixelSize:ui.normal
                        text:scrollText.visible ? ui.reading?.text || "" : ""
                    }
                }
                RowLayout {
                    width:parent.width;anchors.bottom:parent.bottom
                    Command {symbol:"delete";hint:I18n.t("Remover do histórico");onClicked:if(ui.reading)ui.askRemoval(ui.reading.id)}
                    Label {Layout.fillWidth:true;color:ui.secondary;font.pixelSize:ui.normal-2;maximumLineCount:2;wrapMode:Text.WordWrap
                        text:ui.qr?I18n.t("Quem escanear o código verá este texto."):I18n.t("Esc para voltar")}
                    Command {symbol:"content_copy";text:I18n.t("Copiar texto");filled:true
                        onClicked:if (ui.reading)ui.history.restore(ui.reading.id)}
                }
            }

            Column {
                id:removeBox
                anchors.centerIn:parent
                width:parent.width;spacing:16
                visible:ui.pasting && ui.history.optedIn && !!ui.removal
                Keys.onEscapePressed:ui.refuseRemoval()
                Icon {width:parent.width;text:ui.removal?.pins?"star":"delete";font.pixelSize:34;color:ui.accent}
                Label {
                    width:parent.width;horizontalAlignment:Text.AlignHCenter;font.weight:630;font.pixelSize:19
                    text:ui.removal?.all?I18n.t("Limpar o histórico?"):ui.removal?.pins?
                        I18n.t("Remover este favorito?"):I18n.t("Remover este item?")
                }
                Label {
                    width:parent.width-30;anchors.horizontalCenter:parent.horizontalCenter
                    horizontalAlignment:Text.AlignHCenter;color:ui.secondary
                    maximumLineCount:4;wrapMode:Text.WordWrap
                    text:ui.removal?.all && ui.removal?.pins?
                        I18n.t("Itens selecionados: %1. Favoritos: %2.").arg(ui.removal.ids.length).arg(ui.removal.pins):
                        I18n.t("Esta ação não pode ser desfeita.")
                }
                Row {
                    spacing:8;anchors.horizontalCenter:parent.horizontalCenter
                    Command { id:safeButton;objectName:"utility-cancel-clear";text:I18n.t("Cancelar");onClicked:ui.refuseRemoval() }
                    Command {
                        visible:!!ui.removal?.all && ui.removal.pins>0 && ui.removal.pins<ui.removal.ids.length
                        text:I18n.t("Manter favoritos");objectName:"utility-keep-pins"
                        onClicked:ui.confirmRemoval(false)
                    }
                    Command {
                        objectName:"utility-confirm-clear";text:ui.removal?.all?I18n.t("Limpar tudo"):I18n.t("Remover")
                        filled:true;onClicked:ui.confirmRemoval(true)
                    }
                }
            }

            Item {
                id: enlarged
                visible: ui.pasting && ui.history.optedIn && !!ui.preview && !ui.removal
                anchors.fill: parent
                Keys.onPressed: event => ui.key(event)
                RowLayout {
                    width: parent.width; height: 40; spacing: 10
                    Command {
                        objectName: "utility-back"
                        symbol: "arrow_back"; hint: I18n.t("Voltar"); onClicked: ui.backToList()
                    }
                    Label { Layout.fillWidth: true; font.weight: 620; text: ui.imageInfo(ui.preview) }
                    Label {
                        color: ui.secondary; font.pixelSize: ui.normal-2
                        text: ui.preview ? ui.preview.format + "   ·   " + ui.imageSize(ui.preview) : ""
                    }
                }
                Rectangle {
                    x: 1; y: 51; width: parent.width-2; height: parent.height-y-58
                    color: ui.tile; radius: Math.min(14, ui.corner)
                    Image {
                        id: large; objectName: "utility-full-image"
                        anchors.fill: parent; anchors.margins: 6
                        source: ui.preview?.preview || ""
                        cache: false
                        fillMode: Image.PreserveAspectFit
                    }
                    MouseArea { anchors.fill: parent; onClicked: ui.backToList() }
                }
                RowLayout {
                    anchors.bottom: parent.bottom; width: parent.width; spacing: 10
                    Command {
                        symbol: "delete"; hint: I18n.t("Remover do histórico")
                        onClicked: if (ui.preview) ui.askRemoval(ui.preview.id)
                    }
                    Label {
                        Layout.fillWidth: true; color: ui.secondary; font.pixelSize: ui.normal-2
                        maximumLineCount: 2; wrapMode: Text.WordWrap
                        text: ui.warning || (ui.rows.filter(row => !!row.key).length > 1 ?
                            I18n.t("← → trocar  ·  Esc voltar") : I18n.t("Esc para voltar"))
                    }
                    Command {
                        objectName: "utility-recopy"
                        filled: true; symbol: "content_copy"
                        text: I18n.t("Copiar imagem")
                        enabled: !ui.history.copying
                        onClicked: if (ui.preview) ui.history.restore(ui.preview.id)
                    }
                }
            }

            Column {
                visible: ui.display
                width: parent.width
                Item {
                    width: parent.width; height: 108
                    layer.enabled: ui.display && !ui.device?.active
                    layer.effect: ShaderEffect {
                        property variant source
                        property real exponent: 1 / (ui.device?.gamma || 1)
                        property real warmth: (ui.device?.kelvin || 6500)/100
                        property real strength: (ui.device?.dim || 100)/100
                        fragmentShader: Qt.resolvedUrl("color-preview.frag.qsb")
                    }
                    RoundedArt {
                        width: parent.width; height: 84; radius: Math.min(16, ui.curve)
                        sampleWidth: 940
                        source: ui.display ? (ui.tools.host.fileUrl(ui.tools.host.activePath) ||
                            Qt.resolvedUrl("paisagem/entardecer.webp")) : ""
                    }
                    Row {
                        y: 90; width: parent.width; spacing: 2
                        Repeater {
                            model: ui.display ? 17 : 0
                            Rectangle {
                                required property int index
                                width: (parent.width - 32)/17; height: 14; radius: 3
                                color: Qt.rgba(index/16,index/16,index/16,1)
                            }
                        }
                    }
                }
                Item { width: 1; height: 9 }
                Track {
                    width: parent.width
                    objectName: "utility-brightness"
                    symbol: "light_mode"; label: I18n.t("Brilho")
                    pending: !!ui.device?.lightBusy
                    available: (ui.device?.brightness ?? -1) >= 0
                    start: 5; end: 100; step: 1; amount: ui.device?.brightness ?? -1
                    onCommit: n => {
                        if (available && (pending || ui.device.reason === "unconfirmed" || Math.round(n) !== ui.device.brightness))
                            ui.device.light("set", Math.round(n))
                    }
                }
                RowLayout {
                    width: parent.width; height: 27
                    Label {
                        Layout.fillWidth: true; leftPadding: 2
                        color: ui.secondary; font.pixelSize: ui.normal-2
                        text: ui.device?.lightStatus || ""
                    }
                    Command {
                        visible: !!ui.device?.hardware; enabled: !ui.device?.lightBusy
                        implicitHeight: 30; flat: true
                        symbol: "refresh"; hint: I18n.t("Consultar brilho")
                        onClicked: ui.device.light("read", 0)
                    }
                }
                Item { width: parent.width; height: 18
                    Rectangle { anchors.centerIn: parent; width: parent.width; height: 1; color: Qt.alpha(ui.ink, .14) }
                }
                Track {
                    width: parent.width; symbol: "nightlight"; label: I18n.t("Luz noturna")
                    start: 2000; end: 6500; step: 100; amount: ui.device?.kelvin ?? 6500; format: " K"
                    onChange: n => { if (ui.device) { ui.device.kelvin = Math.round(n); ui.device.update() } }
                }
                Track {
                    width: parent.width; symbol: "exposure"; label: "Gamma"
                    start: .5; end: 2; step: .05; amount: ui.device?.gamma ?? 1; format: "gamma"
                    onChange: n => { if (ui.device) { ui.device.gamma = n; ui.device.update() } }
                }
                Track {
                    width: parent.width; symbol: "brightness_4"; label: I18n.t("Intensidade")
                    start: 10; end: 100; step: 1; amount: ui.device?.dim ?? 100
                    onChange: n => { if (ui.device) { ui.device.dim = Math.round(n); ui.device.update() } }
                }
                Label {
                    width: parent.width; height: 40; color: ui.secondary
                    text: ui.device?.status || I18n.t("Monitor desconectado")
                    font.pixelSize: ui.normal-2; maximumLineCount: 2; wrapMode: Text.WordWrap
                }
                RowLayout {
                    width: parent.width; height: 46
                    Command { objectName:"utility-reset"; text: I18n.t("Restaurar"); symbol: "restart_alt"; enabled: !!ui.device
                        onClicked: ui.device.reset() }
                    Item { Layout.fillWidth: true }
                    Command {
                        objectName: "utility-night"; symbol: ui.device?.kelvin < 6500 ? "light_mode" : "nightlight"
                        hint: ui.device?.kelvin < 6500 ? I18n.t("Desligar luz noturna") : I18n.t("Ligar luz noturna")
                        chosen: ui.device?.kelvin < 6500
                        enabled: !!ui.device
                        onClicked: { ui.device.kelvin = ui.device.kelvin < 6500 ? 6500 : 3800; ui.device.update() }
                    }
                    Command {
                        text: ui.device?.canAdjust && !ui.device.active ? I18n.t("Aplicar ao monitor") : I18n.t("Concluir")
                        filled: true; enabled: !ui.device?.starting && !ui.device?.stopping
                        onClicked: {
                            if (ui.device?.canAdjust && !ui.device.active) ui.device.apply()
                            else ui.tools.dismiss()
                        }
                    }
                }
            }
        }
    }
    Item {
        id: region
        visible: ui.selecting
        anchors.fill: parent
        readonly property bool ready: ui.video || frame.status === Image.Ready
        Image {
            id: frame
            objectName: "region-frozen"
            anchors.fill: parent
            source: ui.selecting && !ui.video && ui.capture.frozenFrame ?
                    ui.tools.host.fileUrl(ui.capture.frozenFrame.source) : ""
            fillMode: Image.Stretch
            asynchronous: true
            cache: false
            onStatusChanged: if (status === Image.Error) {
                ui.capture.cancel()
                ui.tools.host.notices.feedback(I18n.t("Não foi possível capturar a tela."), "")
            }
        }
        property point origin: Qt.point(0,0)
        property point end: Qt.point(0,0)
        readonly property rect selection: Qt.rect(Math.min(origin.x,end.x), Math.min(origin.y,end.y),
            Math.abs(end.x-origin.x), Math.abs(end.y-origin.y))
        readonly property bool valid: selection.width >= 2 && selection.height >= 2
        readonly property var pixels: ready && valid && !ui.video ? ui.capture.cropPixels(selection) : null
        readonly property color shade: ready ? "#7a070913" : "transparent"
        Rectangle { width: parent.width; height: region.selection.y; color: region.shade }
        Rectangle { width: parent.width; y: region.selection.y+region.selection.height; height: parent.height-y; color: region.shade }
        Rectangle { width: region.selection.x; y: region.selection.y; height: region.selection.height; color: region.shade }
        Rectangle { x: region.selection.x+region.selection.width; width: parent.width-x
            y: region.selection.y; height: region.selection.height; color: region.shade }
        Rectangle {
            visible: region.ready && region.valid
            x: region.selection.x-2; y: region.selection.y-2
            width: region.selection.width+4; height: region.selection.height+4
            color: "transparent"; border.width: 2; border.color: ui.accent
            Repeater {
                model: 4
                Rectangle {
                    required property int index
                    width: 11; height: width; radius: 6; color: "white"
                    x: index % 2 ? parent.width-width/2 : -width/2
                    y: index > 1 ? parent.height-height/2 : -height/2
                    border.width: 2; border.color: "#292934"
                }
            }
        }
        Rectangle {
            objectName:"region-hint"
            readonly property real leftLimit: ui.tools.prefs.panelInset("left") + 12
            readonly property real rightLimit: parent.width - ui.tools.prefs.panelInset("right") - 12
            readonly property real upper: ui.tools.prefs.panelInset("top") + 12
            readonly property real lower: parent.height - ui.tools.prefs.panelInset("bottom") - 12 - height
            readonly property bool intersectsX: region.valid && region.selection.x < x + width + 4 &&
                region.selection.x + region.selection.width > x - 4
            readonly property bool above: !intersectsX || region.selection.y > upper + height + 4 ||
                region.selection.y + region.selection.height < upper - 4
            visible: region.ready && lower >= upper && width > 48 && (above || region.selection.y + region.selection.height < lower - 4)
            width: Math.max(0, Math.min(rightLimit - leftLimit, legend.implicitWidth + 40)); height: 45
            color: ui.plate; radius: Math.min(height/2, ui.curve)
            x: Math.round((leftLimit + rightLimit - width)/2)
            y: above ? upper : lower
            Label {
                id: legend
                width: Math.max(0, parent.width - 32); elide:Text.ElideRight
                horizontalAlignment:Text.AlignHCenter
                anchors.centerIn: parent; font.weight: 600
                text: region.valid ? (region.pixels?.[2] ?? region.selection.width) + " × " +
                    (region.pixels?.[3] ?? region.selection.height) + "   ·   " +
                    (ui.video ? I18n.t("Solte para gravar") : I18n.t("Solte para capturar")) :
                    I18n.t("Arraste para selecionar  ·  Esc cancela")
            }
        }
        MouseArea {
            anchors.fill: parent
            cursorShape: Qt.CrossCursor
            acceptedButtons: Qt.LeftButton | Qt.RightButton
            preventStealing: true
            function position(mouse: var): point {
                return Qt.point(Math.min(width, Math.max(0,Math.round(mouse.x))),
                                Math.min(height, Math.max(0,Math.round(mouse.y))))
            }
            onPressed: mouse => {
                if (mouse.button === Qt.RightButton) { ui.tools.dismiss(); return }
                region.origin = region.end = position(mouse)
            }
            onPositionChanged: mouse => { if (pressed) region.end = position(mouse) }
            onReleased: mouse => {
                if (mouse.button !== Qt.LeftButton) return
                region.end = position(mouse)
                if (region.valid) ui.shoot(region.selection)
            }
            onCanceled: region.end = region.origin
        }
    }
}
