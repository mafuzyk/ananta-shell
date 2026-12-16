pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Controls as Controls
import Quickshell
import "Looks.js" as Looks

// Only the detached preview owns the process. A desktop settings overlay
// can be dismissed, but must never terminate the shell.
FloatingWindow {
    id: preview
    required property var host
    required property var theme
    required property Timer delayedSave
    required property bool busy
    required property bool hasDraft
    required property bool shortcutEnabled
    readonly property var prefs: host.profile
    readonly property bool waiting: delayedSave.running || prefs.saving || busy
    readonly property bool confirmingClose: warning.visible
    property bool closeRequested: false
    visible: host.editorVisible

    function requestClose(): void {
        if (!host.editorVisible || host.desktopMode || closeRequested || warning.visible) return
        closeRequested = true
        delayedSave.stop()
        // LocalState keeps this request queued across a profile write.
        prefs.save()
        Qt.callLater(finishClose)
    }
    function finishClose(): void {
        if (!closeRequested || waiting) return
        closeRequested = false
        if (!host.editorVisible || host.desktopMode) return
        if (!prefs.error && !prefs.conflicted && !hasDraft) {
            Qt.quit()
            return
        }
        host.expanded = true
        Qt.callLater(showWarning)
    }
    function showWarning(): void {
        if (!visible || !host.editorVisible) return
        contentItem.Window.window?.requestActivate()
        warning.open()
    }
    onWaitingChanged: if (closeRequested && !waiting) Qt.callLater(finishClose)
    // Keep the backing window and its overlay alive while a native close is
    // pending. A failed write must leave a usable Cancel button.
    Connections {
        target: preview.contentItem.Window.window
        function onClosing(event) {
            if (!preview.host.editorVisible || preview.host.desktopMode) return
            event.accepted = false
            preview.requestClose()
        }
    }
    onClosed: {
        if (host.desktopMode) host.expanded = false
        else requestClose()
    }
    Shortcut {
        enabled: preview.host.editorVisible && preview.shortcutEnabled && !warning.visible
        sequence: "Ctrl+Q"
        onActivated: preview.requestClose()
    }
    Controls.Popup {
        id: warning
        objectName: "preview-unsaved"
        parent: preview.contentItem
        anchors.centerIn: parent
        modal: true
        focus: true
        padding: 20
        width: Math.min(450, parent.width - 24)
        onOpened: keep.forceActiveFocus(Qt.TabFocusReason)
        background: Rectangle {
            color: Looks.popupSurface(preview.theme)
            radius: 20
            border.color: Qt.alpha(preview.theme.ink, .16)
        }
        contentItem: Column {
            spacing: 14
            DeskLabel {
                theme: preview.theme
                size: 20
                weight: 640
                text: I18n.t("Descartar alterações?")
            }
            DeskLabel {
                theme: preview.theme
                width: parent.width
                size: 15
                maximumLineCount: 6
                wrapMode: Text.WordWrap
                text: I18n.message(preview.prefs.error) || I18n.t("Há alterações não salvas na prévia.")
                Accessible.role: Accessible.AlertMessage
            }
            Row {
                spacing: 10
                anchors.right: parent.right
                DeskButton {
                    theme: preview.theme
                    text: I18n.t("Descartar e fechar")
                    title: text
                    outline: true
                    enabled: !preview.waiting
                    onClicked: if (preview.host.editorVisible && !preview.host.desktopMode) Qt.quit()
                }
                DeskButton {
                    id: keep
                    theme: preview.theme
                    text: I18n.t("Cancelar")
                    title: text
                    primary: true
                    onClicked: warning.close()
                }
            }
        }
    }
}
