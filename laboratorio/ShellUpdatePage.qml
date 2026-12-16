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
    readonly property bool confirming: pending !== ""
    readonly property bool offer: !busy && !!service?.canInstall
    readonly property bool installed: !!info?.installed
    readonly property bool compact: width < 510
    readonly property int pad: compact ? 16 : 24
    readonly property int radius: skin ? skin.radius : Math.min(26, theme.curve)
    readonly property color surface: skin ? skin.surface : Qt.tint(Looks.popupSurface(theme), Qt.alpha(theme.ink,.046))
    property string pending: ""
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
        if (available) Qt.callLater(readLocal)
    }
    function ask(action: string): void {
        if (!available || busy || confirming) return
        pending = action
        contentY = 0
        cancel.forceActiveFocus()
    }
    function dismiss(): void {
        pending = ""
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
        if (pending === "rollback") return I18n.t("Voltar à versão anterior?")
        if (pending === "pin") return I18n.t("Usar esta versão no próximo login?")
        if (pending === "apply") return I18n.t("Instalar a versão do GitHub?")
        if (busy) return service.operation === "check" ? I18n.t("Verificando…") :
            service.operation === "apply" ? I18n.t("Baixando e instalando…") :
            service.operation === "info" ? I18n.t("Lendo a versão local…") : I18n.t("Aplicando alteração…")
        if (service.error) return I18n.t("Não foi possível concluir")
        if (service.completed === "pin") return I18n.t("Versão definida para o próximo login")
        if (service.completed === "rollback") return I18n.t("Versão anterior restaurada")
        if (service.completed === "apply") return I18n.t("Instalação concluída")
        if (offer) return installed ? I18n.t("Atualização disponível") : I18n.t("Instalar nesta conta")
        if (service.completed === "check") return I18n.t("A Ananta está atualizada")
        return I18n.t("Atualizações da Ananta")
    }
    function description(): string {
        if (!available) return I18n.t("Abra os ajustes na sua sessão ou no editor local para atualizar.")
        if (pending === "apply")
            return I18n.t("Instalar %1 de mafuzyk/ananta-shell para esta conta? A sessão aberta, o perfil e o início automático serão mantidos.",
                [version(info.remoteVersion, info.revision)])
        if (pending === "rollback")
            return I18n.t("O iniciador voltará à cópia %1. A sessão aberta e o início automático serão mantidos.", [info.previous.slice(0,10)])
        if (pending === "pin")
            return I18n.t("Trocar a cópia %1 por %2 no início automático? Seus atalhos e opções de tela serão mantidos.",
                [info.pin.slice(0,10), info.installed.slice(0,10)])
        if (busy) return service.operation === "check" ? "github.com/mafuzyk/ananta-shell  ·  main" : ""
        switch (service.error) {
        case "managed": return I18n.t("Esta sessão do Jay é gerenciada pelo sistema. Use o instalador do sistema para atualizá-la.")
        case "python": return I18n.t("Não foi possível abrir o Python. Confira a instalação do Python 3.11 ou mais recente.")
        case "git": return I18n.t("Instale o Git para consultar e baixar versões da Ananta.")
        case "network": return I18n.t("Não foi possível acessar o GitHub. Verifique a conexão e tente novamente.")
        case "timeout": return I18n.t("O GitHub demorou para responder. Tente novamente.")
        case "changed": return I18n.t("A versão mudou desde a consulta. Verifique novamente antes de instalar.")
        case "local": return I18n.t("Confira o espaço livre e os arquivos da instalação. Tente novamente quando o instalador estiver fechado.")
        case "unavailable": return I18n.t("Abra os ajustes na sua sessão ou no editor local para atualizar.")
        case "invalid": return I18n.t("Não foi possível validar os arquivos da Ananta.")
        }
        if (service.completed === "pin") return I18n.t("A sessão atual continua aberta. A mudança vale no próximo login.")
        if (service.completed === "apply" || service.completed === "rollback")
            return I18n.t("A nova versão será usada na próxima vez que você abrir a Ananta pelo iniciador.")
        if (info?.revision) return "mafuzyk/ananta-shell  ·  main  ·  " + version(info.remoteVersion, info.revision)
        return I18n.t("Consulte a branch main de mafuzyk/ananta-shell no GitHub. O download da shell só começa após sua confirmação.")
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
                            page.pending === "pin" ? I18n.t("Usar no próximo login") : I18n.t("Restaurar")
                        onClicked: {
                            const action = page.pending
                            page.pending = ""
                            page.service.start(action)
                        }
                    }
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
