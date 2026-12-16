pragma ComponentBehavior: Bound
import QtQuick

// Preserve an unsaved draft across overlays and lock without retaining a
// focusable surface. A completed close releases the component entirely.
ToolView {
    id: editor
    readonly property bool shown: tools.contentPage === "notepad"
    property bool retained: false
    visible: shown
    enabled: tools.page === "notepad"
    view: shown || retained ? "Notepad" : ""
    onLoaded: item.closed.connect(() => {
        if (tools.page === "notepad") tools.dismiss()
    })
    onShownChanged: if (!shown) retained = !!item?.dirty || !!item?.conflictKind || !!item?.saving
    Connections {
        target: editor.item
        function onDirtyChanged(): void {
            if (editor.shown) editor.retained = !!editor.item.dirty
        }
        function onSavingChanged(): void {
            if (!editor.item?.saving && !editor.shown) Qt.callLater(editor.releaseIfClean)
        }
    }
    function releaseIfClean(): void {
        if (!shown && !item?.saving && !item?.dirty && !item?.conflict) retained = false
    }
}
