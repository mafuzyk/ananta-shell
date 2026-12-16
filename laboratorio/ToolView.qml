pragma ComponentBehavior: Bound
import QtQuick

// Keep the view alive through its exit animation. The controller supplies
// only local component names, never a path from a profile or IPC request.
Loader {
    id: pane
    required property var tools
    required property string view
    property bool initialized: false
    anchors.fill: parent
    function mount(): void {
        if (!view) source = ""
        else setSource(Qt.resolvedUrl(view + ".qml"), {tools: tools})
    }
    Component.onCompleted: { initialized = true; mount() }
    onViewChanged: if (initialized) mount()
    onStatusChanged: if (status === Loader.Error) {
        const failed = view
        Qt.callLater(function () {
            if (pane.view === failed && pane.status === Loader.Error && pane.tools.page)
                pane.tools.dismiss()
        })
    }
}
