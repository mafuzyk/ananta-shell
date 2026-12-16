pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Controls.Basic as Controls

// A shared, observation-only view. Selecting a chip filters this list locally.
// Titles, app IDs and connector names are untrusted plain text.
Item {
    id: page
    objectName: "session-overview"
    required property var theme
    property var skin: null
    readonly property var style: skin || theme
    readonly property var host: theme.model
    readonly property var context: host.compositor
    readonly property var retry: host.recovery
    readonly property color inkColor: style.ink
    readonly property var dataSet: context.snapshot
    readonly property bool connected: context.identityValid && dataSet.phase==="ready"
    readonly property string compositor: context.backend==="jay" ? "Jay" : "Hyprland"
    readonly property var outputs: dataSet.outputs
    readonly property var spaces: dataSet.spaces
    readonly property bool identified: dataSet.windows.some(win=>win.spaceId!==null)
    readonly property color panel: skin ? skin.surface : theme.cardColor
    readonly property color subtle: skin ? skin.muted : theme.faint
    readonly property color link: skin ? skin.link : theme.accent
    readonly property int curve: skin ? skin.radius : Math.min(22,theme.curve)
    readonly property bool narrow: width < 690
    readonly property int gap: skin ? 12 : 16
    readonly property int pad: skin ? 14 : 19
    property string filter: ""
    readonly property var windows: !filter ? dataSet.windows : dataSet.windows.filter(w=>w.spaceId===filter)
    onIdentifiedChanged: if (!identified) filter=""
    onSpacesChanged: if (filter && !spaces.some(s=>s.id===filter)) filter=""
    onFilterChanged: if (rows) rows.positionViewAtBeginning()

    function detail(win:var):string {
        const space=spaces.find(s=>s.id===win.spaceId)
        return [win.appId, space ? I18n.t("Espaço ")+(space.name || "—") : "",
            win.outputIds.join(", ")].filter(Boolean).join("  ·  ")
    }

    component Label: DeskLabel {
        theme: page.style
        size: page.skin ? 14 : 16
    }
    component Plate: Rectangle {
        radius: page.curve
        color: page.panel
        border.width: page.skin ? 1 : 0
        border.color: page.skin ? page.skin.border : "transparent"
    }
    Column {
        visible: !page.connected
        spacing: 10
        anchors.centerIn: parent
        Label { anchors.horizontalCenter: parent.horizontalCenter; glyph: "desktop_windows"; size: 40 }
        Label {
            anchors.horizontalCenter: parent.horizontalCenter
            text: page.dataSet.phase==="starting" ? I18n.t("Aguardando dados da sessão") : I18n.t("Sem compositor conectado")
            size: 19; weight: 640
        }
        Label {
            anchors.horizontalCenter: parent.horizontalCenter
            text: I18n.t("Ajustes locais e perfis continuam disponíveis.")
            color: page.subtle
        }
        Label {
            anchors.horizontalCenter: parent.horizontalCenter
            visible: page.retry.visible
            width: Math.max(30,Math.min(page.width-24,460))
            maximumLineCount: 3
            wrapMode: Text.WordWrap
            horizontalAlignment: Text.AlignHCenter
            color: page.inkColor
            text: !visible ? "" : page.retry.draft ? I18n.t("O rascunho do Hyprland continua aqui. Desfaça as edições para reconectar.") :
                !page.retry.idle ? I18n.t("Conclua as tarefas pendentes antes de reconectar.") :
                page.retry.refused ? I18n.t("Não foi possível verificar a mesma sessão. O editor continua aberto.") :
                I18n.t("A Ananta vai reabrir. Seus aplicativos ficam abertos.")
            size: page.skin ? 13 : 14
        }
        Controls.AbstractButton {
            id: reconnect
            objectName: "session-reconnect"
            anchors.horizontalCenter: parent.horizontalCenter
            visible: page.retry.visible
            enabled: visible && page.retry.idle && !page.retry.busy &&
                (!page.retry.draft || !!page.retry.editor?.history.length)
            implicitHeight: 44
            implicitWidth: Math.min(page.width-12,caption.implicitWidth+36)
            padding: 0
            hoverEnabled: true
            focusPolicy: Qt.StrongFocus
            Accessible.name: caption.text
            onClicked: {
                if (page.retry.draft) page.retry.undoLocal()
                else page.retry.check()
            }
            background: Rectangle {
                radius: page.skin ? Math.min(10,page.curve) : 22
                color: !reconnect.enabled ? Qt.alpha(page.inkColor,.09) : reconnect.down ?
                    Qt.darker(page.style.accent,1.12) : reconnect.hovered ? Qt.lighter(page.style.accent,1.06) : page.style.accent
                border.color: page.inkColor
                border.width: reconnect.visualFocus ? 2 : 0
            }
            contentItem: Label {
                id: caption
                horizontalAlignment: Text.AlignHCenter
                text: page.retry.draft ? I18n.t("Desfazer última edição") :
                    page.retry.busy ? I18n.t("Verificando sessão…") : I18n.t("Reconectar ao Hyprland")
                color: reconnect.enabled ? page.style.accentText : page.subtle
                weight: 640
            }
        }
    }
    Flickable {
        id: scroll
        visible: page.connected
        anchors.fill: parent
        clip: true
        contentWidth: width
        contentHeight: Math.max(height,windowsPanel.y+windowsPanel.height,outputsPanel.y+outputsPanel.height)
        boundsBehavior: Flickable.StopAtBounds
        Controls.ScrollBar.vertical: Controls.ScrollBar { width: 6 }
        Column {
            id: outputsPanel
            width: page.narrow ? scroll.width : Math.round(scroll.width*.394)
            spacing: page.gap
            Plate {
                width: parent.width
                height: monitors.height+2*page.pad
                color: page.skin ? page.panel : Qt.tint(page.panel,Qt.alpha(page.theme.accent,.095))
                Column {
                    id: monitors
                    x: page.pad; y: page.pad
                    width: parent.width-2*page.pad
                    spacing: page.skin ? 12 : 17
                    Row {
                        width: parent.width; spacing: 10
                        Label { text: page.compositor; size: page.skin ? 18 : 22; weight: 660 }
                        Label {
                            width: Math.max(0,parent.width-x)
                            anchors.verticalCenter: parent.verticalCenter
                            text: I18n.t("Somente leitura"); size: 13
                            horizontalAlignment: Text.AlignRight
                            color: page.subtle
                        }
                    }
                    Repeater {
                        model: page.outputs.length
                        Item {
                            id: display
                            required property int index
                            readonly property var output: page.outputs[index]
                            readonly property bool compact: page.outputs.length>1
                            width: monitors.width
                            height: compact ? Math.max(panelArt.height,details.height) : panelArt.height+details.height+12
                            // Only the current wallpaper is used here, never a screen capture.
                            Rectangle {
                                id: panelArt
                                width: display.compact ? Math.round(display.width*.30) : display.width
                                height: display.compact ? Math.round(width*.625) :
                                    page.narrow ? 84 : Math.min(171,Math.round(width*.52))
                                radius: display.compact ? 7 : page.curve*.66
                                y: display.compact ? Math.round((display.height-height)/2) : 0
                                color: Qt.alpha(page.style.ink,.07)
                                RoundedArt {
                                    anchors.fill: parent
                                    source: page.host.fileUrl(page.host.activePath)
                                    sampleWidth: 720; radius: panelArt.radius
                                }
                            }
                            Row {
                                id: details
                                x: display.compact ? panelArt.width+12 : 0
                                y: display.compact ? Math.round((display.height-height)/2) : parent.height-height
                                width: parent.width-x; spacing: 10
                                Label {
                                    visible: !display.compact
                                    glyph: "desktop_windows"; size: 25
                                    anchors.verticalCenter: parent.verticalCenter
                                    color: page.link
                                }
                                Column {
                                    width: parent.width-(display.compact?0:35)
                                    spacing: 2
                                    Label {
                                        width: parent.width
                                        text: display.output?.name || I18n.t("Monitor")
                                        weight: 630
                                    }
                                    Label {
                                        width: parent.width
                                        text: display.output ? display.output.width+" × "+display.output.height+"  ·  "+
                                            (display.compact ? "" : I18n.t("Escala")+" ")+I18n.number(display.output.scale*100,1).replace(/[.,]0$/,"")+"%" : ""
                                        color: page.subtle; size: 13
                                    }
                                }
                            }
                        }
                    }
                }
            }
            Plate {
                width: parent.width
                height: choices.y+choices.height+page.pad+(spaceHint.visible ? spaceHint.height+10 : 0)
                Label {
                    id: groupTitle
                    x: page.pad; y: page.pad
                    text: I18n.t("Espaços de trabalho")
                    weight: 640
                }
                Label {
                    id: spaceHint
                    x: page.pad; y: choices.y+choices.height+10
                    visible: !page.identified && page.dataSet.windows.length>0
                    width: parent.width-2*page.pad
                    maximumLineCount: 4
                    wrapMode: Text.WordWrap
                    size: 13
                    color: page.subtle
                    text: I18n.t("O compositor não informou o espaço das janelas.")
                }
                Flow {
                    id: choices
                    x: page.pad; y: groupTitle.y+groupTitle.height+12
                    width: parent.width-2*page.pad
                    spacing: 7
                    Repeater {
                        model: page.spaces.length+1
                        Controls.AbstractButton {
                            id: chip
                            required property int index
                            readonly property var space: index ? page.spaces[index-1] : null
                            readonly property bool chosen: page.filter===(space?.id || "")
                            readonly property bool lit: !!space?.active
                            objectName: "filter-space-"+index
                            Accessible.name: space ? I18n.t("Espaço ")+space.name : I18n.t("Todas as janelas")
                            Accessible.selected: chosen
                            enabled: !space || page.identified
                            hoverEnabled: true
                            implicitHeight: 34
                            width: Math.min(choices.width,Math.max(42,caption.implicitWidth+26+(lit?13:0)))
                            padding: 0
                            onClicked: page.filter=space?.id || ""
                            background: Rectangle {
                                radius: page.skin ? Math.min(9,page.curve) : 18
                                color: chip.chosen ? page.style.accent : Qt.alpha(page.style.ink,chip.hovered?.14:.075)
                                border.width: chip.visualFocus ? 2 : 0
                                border.color: page.style.ink
                            }
                            contentItem: Item {
                                readonly property color foreground: chip.chosen ? page.style.accentText : page.style.ink
                                Rectangle {
                                    anchors.verticalCenter: parent.verticalCenter
                                    x: 7; width: 7; height: 7; radius: 4
                                    visible: chip.lit
                                    color: chip.chosen ? parent.foreground : page.link
                                }
                                Label {
                                    id: caption
                                    anchors.verticalCenter: parent.verticalCenter
                                    x: chip.lit ? 16 : 0
                                    width: Math.max(0,parent.width-x)
                                    horizontalAlignment: Text.AlignHCenter
                                    text: chip.space ? chip.space.name || "—" : I18n.t("Todos")
                                    size: 14; weight: 605
                                    color: parent.foreground
                                }
                            }
                        }
                    }
                }
            }
        }
        Plate {
            id: windowsPanel
            x: page.narrow ? 0 : outputsPanel.width+page.gap
            y: page.narrow ? outputsPanel.height+page.gap : 0
            width: scroll.width-x
            height: page.narrow ? Math.max(155,Math.min(325,80+page.windows.length*62)) : scroll.height
            Label {
                id: windowTitle
                x: page.pad; y: page.pad
                text: I18n.t("Janelas abertas")
                weight: 640; size: page.skin ? 16 : 19
            }
            Label {
                anchors.right: parent.right; anchors.rightMargin: page.pad
                anchors.verticalCenter: windowTitle.verticalCenter
                text: page.dataSet.capabilities.observeWindows.state==="available" ? I18n.number(page.windows.length) : "—"
                color: page.link; weight: 650
            }
            ListView {
                id: rows
                anchors.fill: parent
                anchors.margins: 8
                anchors.topMargin: windowTitle.y+windowTitle.height+14
                clip: true
                boundsBehavior: Flickable.StopAtBounds
                Controls.ScrollBar.vertical: Controls.ScrollBar { width: 5 }
                model: page.windows.length
                delegate: Rectangle {
                    id: line
                    required property int index
                    readonly property var win: page.windows[index]
                    objectName: "session-window-"+index
                    width: rows.width
                    height: page.skin ? 58 : 66
                    color: win?.active ? Qt.alpha(page.link,.11) : "transparent"
                    radius: page.skin ? page.curve*.6 : 14
                    Label {
                        id: icon
                        x: 9; width: 32; size: 24
                        anchors.verticalCenter: parent.verticalCenter
                        glyph: "web_asset"
                        color: line.win?.active ? page.link : page.subtle
                    }
                    Column {
                        anchors.verticalCenter: parent.verticalCenter
                        x: 51; width: Math.max(0,parent.width-x-12-(focusText.visible ? focusText.width+10 : 0))
                        spacing: 3
                        Label {
                            width: parent.width
                            text: line.win?.title || line.win?.appId || I18n.t("Sem título")
                            weight: 610
                        }
                        Label {
                            width: parent.width
                            text: line.win ? page.detail(line.win) : ""
                            color: page.subtle; size: 13
                            visible: !!text
                        }
                    }
                    Label {
                        id: focusText
                        anchors.right: parent.right; anchors.rightMargin: 14
                        anchors.verticalCenter: parent.verticalCenter
                        text: I18n.t("Em foco"); color: page.link; size: 13
                        visible: !!line.win?.active
                    }
                }
                Label {
                    visible: !rows.count
                    anchors.centerIn: parent
                    width: parent.width-16
                    horizontalAlignment: Text.AlignHCenter
                    color: page.subtle
                    text: page.dataSet.capabilities.observeWindows.state==="pending" ? I18n.t("Aguardando dados da sessão") :
                        page.dataSet.capabilities.observeWindows.state!=="available" ? I18n.t("Sem acesso às janelas") :
                        page.filter ? I18n.t("Nenhuma janela neste espaço") : I18n.t("Nenhuma janela aberta")
                }
            }
        }
    }
}
