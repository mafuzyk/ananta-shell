pragma ComponentBehavior: Bound
import QtQuick
import Quickshell
import Quickshell.Io

// Constructed on an explicit request, destroyed as soon as the view is closed.
// Copy text goes to stdin. No argument, URL, filename or diagnostic contains it.
Item {
    id:code
    required property string payload
    required property var surface
    readonly property bool ready: picture.status===Image.Ready
    property string png:""
    property string issue:""
    Process {
        id:generate
        command:[(Quickshell.env("ANANTA_PYTHON") || "python3"),"-ISB",Quickshell.shellPath("share_code.py")]
        stdinEnabled:true
        onStarted:write(JSON.stringify(code.payload)+"\n")
        stdout:StdioCollector { id:result; waitForEnd:true }
        stderr:StdioCollector {}
        onExited:{
            let response
            try { response=JSON.parse(result.text) } catch (_) {}
            if (response?.ok && response.image) code.png="data:image/png;base64,"+response.image
            else code.issue=response?.reason==="large"?I18n.t("O QR Code aceita até 1536 bytes."):
                I18n.t("Instale qrencode para gerar o código neste dispositivo.")
        }
        Component.onDestruction: if (running) running=false
    }
    Component.onCompleted: {
        if (!payload.trim()) issue=I18n.t("Escolha um texto para gerar o QR Code.")
        else if (payload.length>1536) issue=I18n.t("O QR Code aceita até 1536 bytes.")
        else generate.running=true
    }
    Image {
        id:picture
        objectName:"clip-qr-image"
        anchors.centerIn:parent
        height:Math.floor(Math.min(parent.width,parent.height))
        width:height
        fillMode:Image.PreserveAspectFit
        cache:false
        smooth:false
        source:code.png
        Accessible.name:I18n.t("QR Code do texto selecionado")
        onStatusChanged:if (status===Image.Error) code.issue=I18n.t("Não foi possível criar o QR Code.")
    }
    Text {
        anchors.centerIn:parent
        width:parent.width-28
        horizontalAlignment:Text.AlignHCenter
        wrapMode:Text.Wrap
        font.family:code.surface.family
        font.pixelSize:15
        textFormat:Text.PlainText
        color:code.surface.ink
        visible:!code.ready
        text:code.issue || I18n.t("Gerando QR Code…")
    }
}

