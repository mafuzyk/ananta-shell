pragma ComponentBehavior: Bound
import QtQuick
import Quickshell
import Quickshell.Io

// Two homonyms and one window assigned to a second workspace by the guest Lua profile.
ShellRoot {
    id: fixture
    readonly property bool isolated: Quickshell.env("ANANTA_GUEST")==="1" &&
        Quickshell.env("MAFU_NESTED")==="1" && !Quickshell.env("WAYLAND_SOCKET") &&
        Quickshell.env("XDG_RUNTIME_DIR")==="/tmp/mafu-g" && Quickshell.env("WAYLAND_DISPLAY")==="wayland-1"
    property bool changed: false
    property bool paired: false
    property bool extra: false
    property bool revealSides: false
    property int topTaps: 0
    property int bottomTaps: 0
    property string sampleFrame: ""

    // The cherry tree is a transparent foreground layer. Use it over the
    // landscape so the second homonym can also be identified visually.
    component Scene: Item {
        id: scene
        property bool blossoms: false
        anchors.fill: parent
        clip: true
        Image {
            anchors.fill: parent
            source: "file:///opt/ananta/laboratorio/paisagem/entardecer.webp"
            fillMode: Image.PreserveAspectCrop
            horizontalAlignment: scene.blossoms ? Image.AlignRight : Image.AlignLeft
            sourceSize.width: 1440
        }
        Image {
            anchors.fill: parent
            visible: scene.blossoms
            source: visible ? "file:///opt/ananta/laboratorio/paisagem/cerejeira.webp" : ""
            fillMode: Image.PreserveAspectCrop
            horizontalAlignment: Image.AlignLeft
            sourceSize.width: 1440
        }
    }
    FloatingWindow {
        id: first
        visible: fixture.isolated
        title: fixture.changed ? "Entardecer" : "Rascunho"
        implicitWidth: 480
        implicitHeight: 320
        color: "transparent"
        TapHandler {
            onTapped: point => {
                if (point.position.y < 42) ++fixture.topTaps
                if (point.position.y >= first.height - 5) ++fixture.bottomTaps
            }
        }
        Rectangle { anchors.fill: parent; color: "#21152f"; visible: !fixture.revealSides }
        Scene {
            anchors.leftMargin: fixture.revealSides ? Math.floor(first.width * .18) : 0
            anchors.rightMargin: anchors.leftMargin
        }
        Rectangle {
            anchors.centerIn: parent
            width: 900; height: 670
            visible: !!fixture.sampleFrame
            color: fixture.sampleFrame === "before" ? "#2876b8" : "#c05849"
            Rectangle { x: 125; y: 180; width: 224; height: 88; color: "#9ec974" }
        }
        Rectangle {
            visible: draft.length > 0
            anchors.centerIn: parent
            width: Math.min(parent.width - 32, 520)
            height: draft.implicitHeight + 36
            radius: 12
            color: "#ed21152f"
            TextEdit {
                id: draft
                anchors.centerIn: parent
                width: parent.width - 40
                color: "white"; font.pixelSize: 24
                horizontalAlignment: Text.AlignHCenter
                textFormat: TextEdit.PlainText
                wrapMode: TextEdit.Wrap
            }
        }
    }
    FloatingWindow {
        visible: fixture.isolated && fixture.paired
        title: first.title
        implicitWidth: 480
        implicitHeight: 320
        color: "#21152f"
        Scene { blossoms: true }
    }
    FloatingWindow {
        visible: fixture.isolated && fixture.extra
        title: "Cerejeira"
        implicitWidth: 480
        implicitHeight: 320
        color: "#21152f"
        Scene { blossoms: true }
    }
    IpcHandler {
        enabled: fixture.isolated
        target: "client"
        function typeDraft(): void { draft.insert(draft.length, "Ananta · edição sem salvar") }
        function draftIntact(): bool { return draft.text==="Ananta · edição sem salvar" && draft.canUndo &&
            draft.contentWidth <= draft.width && draft.contentHeight <= draft.height &&
            draft.x >= 0 && draft.y >= 0 }
        function rename(): void { fixture.changed=true }
        function frame(before:bool): bool {
            fixture.sampleFrame = before ? "before" : "after"
            return true
        }
        function twin(show:bool): void { fixture.paired=show }
        function extra(show:bool): void { fixture.extra=show }
        function revealSides(): bool { fixture.revealSides=true; return fixture.revealSides }
        function edgeTaps(): string { return fixture.topTaps + "/" + fixture.bottomTaps }
        function done(): void { Qt.quit() }
    }
}
