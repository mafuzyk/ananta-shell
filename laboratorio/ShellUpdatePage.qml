pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls.Basic as Controls
import QtQuick.Layouts
import "Looks.js" as Looks

Flickable {
    id: page
    objectName: "shell-updates"
    required property var theme
    property var skin: null
    readonly property var service: theme.model.shellUpdates
    readonly property var info: service?.info
    readonly property bool available: !!service?.available
    readonly property bool busy: !!service?.busy
    readonly property string channel: service ? service.channel : ""
    readonly property string notes: typeof info?.notes === "string" ? info.notes : ""
    readonly property bool notesBusy: busy && (service.operation === "check" || service.operation === "apply")
    readonly property bool notesError: !notesBusy && !!service.error &&
        (service.failed === "check" || service.failed === "apply")
    readonly property bool offer: !busy && !!service?.canInstall
    readonly property bool installed: !!info?.installed
    readonly property bool compact: width < 510
    readonly property int pad: compact ? 16 : 24
    readonly property int radius: skin ? skin.radius : Math.min(26, theme.curve)
    readonly property color surface: skin ? skin.surface : Qt.tint(Looks.popupSurface(theme), Qt.alpha(theme.ink,.046))
    property string pending: ""
    property string pendingChannel: ""
    readonly property bool confirming: pending !== ""
    clip: true
    boundsBehavior: Flickable.StopAtBounds
    contentWidth: width
    contentHeight: column.implicitHeight + 12
    Controls.ScrollBar.vertical: Controls.ScrollBar { width: 5 }

    QtObject {
        id: swatch
        readonly property var model: page.theme.model
        readonly property string family: (page.skin || page.theme).family
        readonly property string symbolFamily: page.theme.symbolFamily
        readonly property color ink: Looks.fitAccent((page.skin || page.theme).ink, page.surface, 7)
        readonly property color accent: Looks.fitAccent((page.skin || page.theme).accent, page.surface)
        readonly property color accentText: Looks.foregroundFor(accent)
        readonly property color muted: Qt.alpha(ink, .78)
    }
    function readLocal(): void {
        if (available && !busy) service.start("info")
    }
    Component.onCompleted: Qt.callLater(readLocal)
    onAvailableChanged: {
        pending = ""
        pendingChannel = ""
        if (available) Qt.callLater(readLocal)
    }
    function branch(name: string): string {
        return name === "beta" || name === "nightly" ? name : "main"
    }
    function channelDescription(name: string): string {
        if (name === "beta")
            return I18n.t("Recebe versões beta antes do canal estável. Mudanças podem falhar.")
        if (name === "nightly")
            return I18n.t("Recebe builds diárias não validadas. Use apenas para testar.")
        return I18n.t("Recebe versões testadas no canal estável. Hoje usa a branch main.")
    }
    function ask(action: string): void {
        if (!available || busy || confirming) return
        pending = action
        pendingChannel = ""
        contentY = 0
        cancel.forceActiveFocus()
    }
    function askChannel(name: string): void {
        if (!available || busy || confirming || !info?.key || !service?.channels.includes(name) ||
                name === channel) return
        pending = "channel"
        pendingChannel = name
        contentY = 0
        cancel.forceActiveFocus()
    }
    function dismiss(): void {
        pending = ""
        pendingChannel = ""
        check.forceActiveFocus()
    }
    Keys.onEscapePressed: event => {
        event.accepted = confirming
        if (confirming) dismiss()
    }
    function version(label: string, digest: string): string {
        return [label, digest.slice(0, 10)].filter(Boolean).join("  ·  ")
    }
    function headline(): string {
        if (!available || service.error === "managed") return I18n.t("Atualizações indisponíveis")
        if (pending === "channel") return I18n.t("Mudar de canal?")
        if (pending === "rollback") return I18n.t("Voltar à versão anterior?")
        if (pending === "pin") return I18n.t("Usar esta versão no próximo login?")
        if (pending === "apply") return I18n.t("Instalar a versão do GitHub?")
        if (busy) return service.operation === "channel" ? I18n.t("Trocando de canal…") :
            service.operation === "check" ? I18n.t("Verificando…") :
            service.operation === "apply" ? I18n.t("Baixando e instalando…") :
            service.operation === "info" ? I18n.t("Lendo a versão local…") : I18n.t("Aplicando alteração…")
        if (service.error) return I18n.t("Não foi possível concluir")
        if (service.completed === "channel") return I18n.t("Canal de atualização alterado")
        if (service.completed === "pin") return I18n.t("Versão definida para o próximo login")
        if (service.completed === "rollback") return I18n.t("Versão anterior restaurada")
        if (service.completed === "apply") return I18n.t("Instalação concluída")
        if (offer) return installed ? I18n.t("Atualização disponível") : I18n.t("Instalar nesta conta")
        if (service.completed === "check") return I18n.t("A Ananta está atualizada")
        return I18n.t("Atualizações da Ananta")
    }
    function description(): string {
        if (!available) return I18n.t("Abra os ajustes na sua sessão ou no editor local para atualizar.")
        if (pending === "channel")
            return I18n.t("Mudar do canal %1 para o canal %2? A oferta atual será descartada e será preciso verificar novamente. O download só começa após sua confirmação.",
                [channel || "—", pendingChannel])
        if (pending === "apply")
            return I18n.t("Instalar %1 de mafuzyk/ananta-shell para esta conta? A sessão aberta, o perfil e o início automático serão mantidos.",
                [version(info.remoteVersion, info.revision)])
        if (pending === "rollback")
            return I18n.t("O iniciador voltará à cópia %1. A sessão aberta e o início automático serão mantidos.", [info.previous.slice(0,10)])
        if (pending === "pin")
            return I18n.t("Trocar a cópia %1 por %2 no início automático? Seus atalhos e opções de tela serão mantidos.",
                [info.pin.slice(0,10), info.installed.slice(0,10)])
        if (busy) {
            if (service.operation === "check")
                return "github.com/mafuzyk/ananta-shell  ·  " + branch(channel)
            if (service.operation === "channel")
                return I18n.t("Trocando para o canal %1… O canal atual só muda após a resposta do atualizador.",
                    [service.changingChannel || "—"])
            return ""
        }
        switch (service.error) {
        case "managed": return I18n.t("Esta sessão do Jay é gerenciada pelo sistema. Use o instalador do sistema para atualizá-la.")
        case "python": return I18n.t("Não foi possível abrir o Python. Confira a instalação do Python 3.11 ou mais recente.")
        case "git": return I18n.t("Instale o Git para consultar e baixar versões da Ananta.")
        case "network": return I18n.t("Não foi possível acessar o GitHub. Verifique a conexão e tente novamente.")
        case "timeout": return I18n.t("O GitHub demorou para responder. Tente novamente.")
        case "changed": return I18n.t("A versão mudou desde a consulta. Verifique novamente antes de instalar.")
        case "local": return I18n.t("Confira o espaço livre e os arquivos da instalação. Tente novamente quando o instalador estiver fechado.")
        case "unavailable": return I18n.t("Abra os ajustes na sua sessão ou no editor local para atualizar.")
        case "nochannel": return I18n.t("A branch do canal selecionado não existe no GitHub. Escolha outro canal e verifique novamente.")
        case "invalid": return I18n.t("Não foi possível validar os arquivos da Ananta.")
        }
        if (service.completed === "channel")
            return I18n.t("Novo canal: %1 · branch %2. Verifique atualizações para buscar a oferta deste canal.",
                [channel, branch(channel)])
        if (service.completed === "pin") return I18n.t("A sessão atual continua aberta. A mudança vale no próximo login.")
        if (service.completed === "apply" || service.completed === "rollback")
            return I18n.t("A nova versão será usada na próxima vez que você abrir a Ananta pelo iniciador.")
        if (info?.revision) return "mafuzyk/ananta-shell  ·  " + (channel || "stable") + "  ·  " +
            branch(channel || "stable") + "  ·  " + version(info.remoteVersion, info.revision)
        return I18n.t("Consulte o canal %1 (branch %2) de mafuzyk/ananta-shell no GitHub. O download da shell só começa após sua confirmação.",
            [channel || "stable", branch(channel || "stable")])
    }

    component Label: DeskLabel {
        theme: swatch
        size: page.skin ? 14 : 15
        maximumLineCount: 8
        wrapMode: Text.Wrap
    }
    component Action: DeskButton {
        id: action
        theme: swatch
        roundness: page.skin ? page.skin.corner : 22
        height: 42
        title: text
        enabled: page.available && !page.busy
        focusPolicy: Qt.StrongFocus
        Rectangle {
            anchors.fill: parent
            anchors.margins: -3
            visible: action.visualFocus
            color: "transparent"
            radius: action.roundness + 3
            border.width: 2
            border.color: swatch.ink
        }
        Keys.onReturnPressed: click()
        Keys.onEnterPressed: click()
    }
    component ChannelOption: Controls.AbstractButton {
        id: option
        required property int index
        required property string modelData
        readonly property string name: modelData
        readonly property bool current: page.channel === name
        readonly property bool offered: page.pending === "channel" && page.pendingChannel === name
        objectName: "shell-update-channel-" + name
        text: name
        implicitWidth: 108
        implicitHeight: 40
        padding: 0
        hoverEnabled: true
        focusPolicy: Qt.StrongFocus
        activeFocusOnTab: current || activeFocus
        enabled: page.available && !page.busy && !page.confirming && !!page.info
        opacity: enabled ? 1 : .46
        Accessible.role: Accessible.RadioButton
        Accessible.name: I18n.t("Canal de atualização") + ": " + name
        Accessible.checkable: true
        Accessible.checked: current
        Accessible.description: page.channelDescription(name)
        function move(to: int): void {
            const next = channelOptions.itemAt((to + channelOptions.count) % channelOptions.count)
            if (next) next.forceActiveFocus(Qt.TabFocusReason)
        }
        onClicked: page.askChannel(name)
        Keys.onLeftPressed: move(index - 1)
        Keys.onRightPressed: move(index + 1)
        Keys.onUpPressed: move(index - 1)
        Keys.onDownPressed: move(index + 1)
        Keys.onPressed: event => {
            if (event.key === Qt.Key_Home || event.key === Qt.Key_End) {
                move(event.key === Qt.Key_Home ? 0 : channelOptions.count - 1)
                event.accepted = true
            }
        }
        Keys.onReturnPressed: click()
        Keys.onEnterPressed: click()
        background: Rectangle {
            radius: page.skin ? page.skin.corner : 13
            color: option.current ? swatch.accent :
                option.offered ? Qt.alpha(swatch.accent, .22) :
                option.hovered ? Qt.alpha(swatch.ink, .14) : Qt.alpha(swatch.ink, .06)
            border.width: option.visualFocus ? 2 : 1
            border.color: option.visualFocus ? swatch.ink :
                option.offered ? swatch.accent : Qt.alpha(swatch.ink, .18)
        }
        contentItem: DeskLabel {
            theme: swatch
            text: option.name
            size: 14
            weight: option.current ? 650 : 550
            color: option.current ? swatch.accentText : swatch.ink
            horizontalAlignment: Text.AlignHCenter
            verticalAlignment: Text.AlignVCenter
        }
    }
    Column {
        id: column
        width: Math.min(748, page.width - 12)
        anchors.horizontalCenter: parent.horizontalCenter
        y: 4
        spacing: 12
        Rectangle {
            width: column.width
            height: header.implicitHeight + 2 * page.pad
            radius: page.radius
            color: page.surface
            ColumnLayout {
                id: header
                x: page.pad; y: page.pad
                width: parent.width - 2*x
                spacing: 16
                RowLayout {
                    spacing: 14
                    AnantaMark { theme: swatch; edge: page.compact ? 40 : 51 }
                    ColumnLayout {
                        spacing: 2
                        Label { text: "Ananta Shell"; size: page.compact ? 21 : 25; weight: 690 }
                        Label {
                            objectName: "shell-update-version"
                            Layout.fillWidth: true
                            visible: !!page.info
                            color: swatch.muted
                            text: page.info ? I18n.t("Em uso") + "  " + page.version(page.info.runningVersion, page.info.running) : ""
                        }
                    }
                }
                Rectangle { Layout.fillWidth: true; implicitHeight: 1; color: Qt.alpha(swatch.ink, .12) }
                ColumnLayout {
                    spacing: 5
                    Label {
                        objectName: "shell-update-status"
                        Layout.fillWidth: true
                        size: page.skin ? 17 : 19
                        weight: 655
                        text: page.headline()
                        Accessible.role: Accessible.StaticText
                    }
                    Label {
                        objectName: "shell-update-detail"
                        Layout.fillWidth: true
                        text: page.description()
                        visible: !!text
                        color: swatch.muted
                    }
                }
                Controls.ProgressBar {
                    visible: page.busy
                    indeterminate: visible && page.theme.model.profile.motion
                    value: 1
                    Layout.fillWidth: true
                    palette.highlight: swatch.accent
                }
                Flow {
                    Layout.fillWidth: true
                    spacing: 10
                    visible: page.available && !page.busy && page.service.error !== "managed"
                    Action {
                        id: check
                        objectName: "shell-update-check"
                        visible: !page.confirming
                        glyph: "refresh"
                        primary: !page.offer
                        outline: !primary
                        text: page.info?.revision ? I18n.t("Verificar novamente") : I18n.t("Verificar atualizações")
                        onClicked: page.service.start("check")
                    }
                    Action {
                        objectName: "shell-update-install"
                        visible: !page.confirming && page.offer
                        primary: true
                        glyph: "download"
                        text: page.installed ? I18n.t("Instalar atualização") : I18n.t("Instalar nesta conta")
                        onClicked: page.ask("apply")
                    }
                    Action {
                        id: cancel
                        objectName: "shell-update-cancel"
                        visible: page.confirming
                        outline: true
                        text: I18n.t("Cancelar")
                        onClicked: page.dismiss()
                    }
                    Action {
                        objectName: "shell-update-confirm"
                        visible: page.confirming
                        primary: true
                        text: page.pending === "apply" ? I18n.t("Baixar e instalar") :
                            page.pending === "pin" ? I18n.t("Usar no próximo login") :
                            page.pending === "channel" ? I18n.t("Usar este canal") : I18n.t("Restaurar")
                        onClicked: {
                            const action = page.pending
                            const channel = page.pendingChannel
                            page.pending = ""
                            page.pendingChannel = ""
                            if (action === "channel") page.service.setChannel(channel)
                            else page.service.start(action)
                        }
                    }
                }
            }
        }
        Rectangle {
            objectName: "shell-update-channel-card"
            visible: page.available && !!page.info && !page.confirming && page.service.error !== "managed"
            width: column.width
            height: channelBody.implicitHeight + page.pad * 1.6
            radius: page.radius
            color: page.surface
            ColumnLayout {
                id: channelBody
                x: page.pad; y: page.pad * .8
                width: parent.width - 2*x
                spacing: 9
                Label {
                    Layout.fillWidth: true
                    weight: 640
                    text: I18n.t("Canal de atualização")
                    Accessible.role: Accessible.StaticText
                }
                Label {
                    objectName: "shell-update-channel-current"
                    Layout.fillWidth: true
                    color: swatch.muted
                    text: I18n.t("Canal atual: %1 · branch %2",
                        [page.channel || "—", page.branch(page.channel)])
                }
                Label {
                    objectName: "shell-update-channel-description"
                    Layout.fillWidth: true
                    color: swatch.muted
                    text: page.channelDescription(page.channel)
                    visible: !!text
                }
                Label {
                    objectName: "shell-update-channel-warning"
                    Layout.fillWidth: true
                    color: swatch.muted
                    visible: page.channel !== "" && page.channel !== "stable"
                    text: I18n.t("Canais beta e nightly podem mudar ou falhar sem aviso.")
                }
                Flow {
                    Layout.fillWidth: true
                    spacing: 8
                    Repeater {
                        id: channelOptions
                        model: page.service?.channels || []
                        delegate: ChannelOption {}
                    }
                }
            }
        }
        Rectangle {
            objectName: "shell-update-notes-card"
            visible: page.available && !!page.info && !page.confirming && page.service.error !== "managed"
            width: column.width
            height: notesBody.implicitHeight + page.pad * 1.6
            radius: page.radius
            color: page.surface
            ColumnLayout {
                id: notesBody
                x: page.pad; y: page.pad * .8
                width: parent.width - 2*x
                spacing: 9
                Label {
                    Layout.fillWidth: true
                    weight: 640
                    text: I18n.t("Notas de lançamento")
                    Accessible.role: Accessible.StaticText
                }
                Label {
                    objectName: "shell-update-notes-limit"
                    Layout.fillWidth: true
                    size: page.skin ? 13 : 14
                    color: swatch.muted
                    text: I18n.t("As notas são exibidas como texto puro, até 8192 bytes.")
                }
                Label {
                    objectName: "shell-update-notes-busy"
                    Layout.fillWidth: true
                    visible: page.notesBusy
                    color: swatch.muted
                    text: I18n.t("Carregando notas de lançamento…")
                }
                Text {
                    objectName: "shell-update-notes-text"
                    Layout.fillWidth: true
                    visible: !page.notesBusy && !!page.notes
                    text: page.notes
                    textFormat: Text.PlainText
                    wrapMode: Text.Wrap
                    maximumLineCount: 120
                    elide: Text.ElideRight
                    font.family: (page.skin || page.theme).family
                    font.pixelSize: page.skin ? 14 : 15
                    color: swatch.ink
                    Accessible.role: Accessible.StaticText
                    Accessible.name: I18n.t("Notas de lançamento")
                }
                Label {
                    objectName: "shell-update-notes-limited"
                    Layout.fillWidth: true
                    visible: !page.notesBusy && page.service.notesLimited
                    color: swatch.muted
                    text: I18n.t("Notas limitadas a 8192 bytes.")
                }
                Label {
                    objectName: "shell-update-notes-error"
                    Layout.fillWidth: true
                    visible: page.notesError && !page.notes
                    color: swatch.muted
                    text: I18n.t("Não foi possível carregar as notas de lançamento.")
                }
                Label {
                    objectName: "shell-update-notes-empty"
                    Layout.fillWidth: true
                    visible: !page.notesBusy && !page.notesError && !page.notes
                    color: swatch.muted
                    text: page.service.completed === "check" || page.service.completed === "apply"
                        ? I18n.t("Esta versão não tem notas de lançamento.")
                        : I18n.t("As notas de lançamento aparecem aqui após verificar uma atualização.")
                }
            }
        }
        Rectangle {
            visible: page.installed && !page.confirming && page.available
            width: column.width
            height: recovery.implicitHeight + page.pad * 1.6
            color: page.surface
            radius: page.radius
            ColumnLayout {
                id: recovery
                x: page.pad; y: page.pad * .8
                width: parent.width - 2*x
                spacing: 9
                Label {
                    objectName: "shell-update-installed"
                    Layout.fillWidth: true
                    weight: 640
                    text: page.installed ? I18n.t("Versão instalada") + "  " + page.version(page.info.version, page.info.installed) : ""
                }
                Label {
                    visible: !!text
                    Layout.fillWidth: true
                    color: swatch.muted
                    text: !page.installed ? "" : page.info.pin === "unknown" ? I18n.t("Não foi possível verificar o início automático.") :
                        page.service.canPin ? I18n.t("O início automático ainda usa a cópia %1.", [page.info.pin.slice(0,10)]) :
                        page.info.pin ? I18n.t("Esta versão também está definida para o próximo login.") : ""
                }
                Flow {
                    visible: !!page.service?.canPin || !!page.info?.previous
                    spacing: 10
                    Layout.fillWidth: true
                    Action {
                        objectName: "shell-update-pin"
                        visible: !!page.service?.canPin
                        glyph: "login"
                        outline: true
                        text: I18n.t("Usar no próximo login")
                        onClicked: page.ask("pin")
                    }
                    Action {
                        objectName: "shell-update-rollback"
                        visible: !!page.info?.previous
                        glyph: "history"
                        outline: true
                        text: I18n.t("Restaurar versão anterior")
                        onClicked: page.ask("rollback")
                    }
                }
            }
        }
    }
}
