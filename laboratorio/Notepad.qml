pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Controls as Controls
import "NoteRules.js" as NoteRules

// Desktop note editor. Notes stay in tools.prefs.notes; this surface never
// copies note text to a network service, command or IPC channel.
Item {
    id: notepad
    objectName: "notepad"
    anchors.fill: parent
    required property var tools
    readonly property var prefs: tools.prefs
    DesktopSurface { id: skin; theme: notepad.tools.theme }
    readonly property var ui: skin.ui
    readonly property var setup: prefs.setup || ({})
    readonly property var look: NoteRules.appearance(setup)

    signal closed()

    readonly property color ink: ui.ink
    readonly property color faint: ui.faint
    readonly property color accent: ui.accent
    readonly property color accentInk: ui.accentText
    readonly property color card: ui.cardColor
    readonly property color panelBase: ui.panelColor
    readonly property color dangerColor: skin.error
    readonly property color hairline: Qt.alpha(ink, skin.kde ? .2 : skin.win ? .09 : skin.mac ? .12 : .12)
    readonly property color fieldColor: skin.win ? Qt.alpha(ink, .04) : skin.kde ? Qt.alpha(ink, .065) : Qt.alpha(ink, .06)
    readonly property color rowHover: Qt.alpha(ink, skin.dark ? .1 : .06)
    readonly property color rowSelectedBg: skin.material || skin.kde || skin.ubuntu ? accent : skin.win ? Qt.alpha(ink, .07) : Qt.alpha(accent, .2)
    readonly property color rowSelectedInk: skin.material || skin.kde || skin.ubuntu ? accentInk : ink
    readonly property color sidebarBase: skin.win ? "transparent" :
        skin.mac || skin.kde ? Qt.tint(panelBase, skin.side) :
        skin.ubuntu ? Qt.darker(panelBase, 1.06) : Qt.tint(panelBase, Qt.alpha(ink, .045))
    readonly property real surfaceAlpha: look.opacity / 100
    readonly property color sidebarColor: skin.win ? "transparent" : Qt.alpha(sidebarBase, surfaceAlpha)

    readonly property real panelWidth: titleDrag.maximized ? titleDrag.availableWidth :
        Math.min(titleDrag.availableWidth, look.compact ? 920 : 1140, Math.max(420, width * .84))
    readonly property real panelHeight: titleDrag.maximized ? titleDrag.availableHeight :
        Math.min(titleDrag.availableHeight, look.compact ? 620 : 760, Math.max(320, height * .82))
    readonly property int panelCorner: Math.max(4, (skin.material ? 24 : skin.mac ? 13 : skin.win ? 8 : skin.kde ? 6 : skin.ubuntu ? 14 : 10) - (look.compact ? 4 : 0))
    readonly property int buttonCorner: skin.material ? 18 : skin.mac ? 7 : skin.win ? 4 : skin.kde ? 4 : skin.ubuntu ? 10 : 6
    readonly property int sheetCorner: Math.max(4, (skin.material ? 18 : skin.mac ? 10 : skin.win ? 8 : skin.kde ? 6 : skin.ubuntu ? 12 : 8) - (look.compact ? 3 : 0))
    readonly property int rowCorner: skin.material ? 22 : skin.mac ? 6 : skin.win ? 4 : skin.kde ? 4 : skin.ubuntu ? 10 : 6
    readonly property real sidebarWidth: Math.min(look.compact ? 198 : (skin.mac ? 232 : skin.win ? 258 : skin.kde ? 244 : skin.ubuntu ? 248 : 268), Math.max(150, panelWidth * .4))
    readonly property int contentPad: look.compact ? 12 : 18
    readonly property int editorTopPad: look.compact ? 10 : 16
    readonly property string editorFamily: look.monospace ? "monospace" : look.font.length ? look.font : ui.family

    readonly property string title: index < 0 ?
        (NoteRules.canonical(draft).length ? NoteRules.titleOf(draft, I18n.t("Sem título")) : I18n.t("Nova nota")) :
        NoteRules.titleOf(draft, I18n.t("Sem título"))
    readonly property string countText: query.trim().length ?
        I18n.t("%1 de %2 notas", [rows.length, snapshot.length]) :
        I18n.t("%1 de %2 notas", [snapshot.length, NoteRules.MAX_NOTES])
    readonly property bool statusProblem: conflict || metrics.tooLong || issueCode.length > 0 ||
        (dirty && (metrics.empty || (index < 0 && snapshot.length >= NoteRules.MAX_NOTES)))
    readonly property string statusGlyph: conflict || metrics.tooLong || issueCode.length > 0 ||
        (dirty && (metrics.empty || (index < 0 && snapshot.length >= NoteRules.MAX_NOTES))) ? "error_outline" :
        dirty ? "edit_note" : index < 0 ? "notes" : "check_circle"
    readonly property color statusTone: statusProblem ? dangerColor : dirty ? accent : faint
    readonly property string statusText: {
        if (saving) return I18n.t("Salvando…")
        if (conflict) return conflictKind === "missing" ?
            I18n.t("A nota foi removida da lista") : I18n.t("A nota mudou fora deste editor")
        if (metrics.tooLong) return I18n.t("Limite de 2.400 caracteres")
        if (issueCode.length) return issueFor(issueCode)
        if (dirty && metrics.empty) return I18n.t("A nota precisa de algum texto")
        if (dirty && index < 0 && snapshot.length >= NoteRules.MAX_NOTES) return I18n.t("Limite de 120 notas")
        if (dirty) return look.autosave ? I18n.t("Alterações pendentes") : I18n.t("Não salvo")
        if (index < 0) return I18n.t("Nova nota")
        return I18n.t("Salvo")
    }
    readonly property string conflictTitle: conflictKind === "missing" ?
        I18n.t("A nota saiu da lista") : I18n.t("A nota mudou em outro lugar")
    readonly property string conflictDetail: conflictKind === "missing" ?
        I18n.t("Seu rascunho foi preservado. Salve como nova nota ou recarregue a lista.") :
        I18n.t("Seu rascunho foi preservado e não foi sobrescrito. Salve como nova nota ou recarregue.")
    readonly property string dialogTitle: dialog === "delete" ? I18n.t("Excluir nota?") :
        index < 0 ? I18n.t("Descartar rascunho?") : I18n.t("Descartar alterações?")
    readonly property string dialogIcon: dialog === "delete" ? "delete_outline" : "edit_note"
    readonly property string dialogDetail: dialog === "delete" ?
        (dirty ? I18n.t("A nota será excluída. As alterações não salvas também serão descartadas.") :
            I18n.t("A nota será excluída. Você poderá desfazer em seguida.")) :
        conflict ? I18n.t("Há um conflito com a lista de notas. Fechar agora descarta este rascunho.") :
        I18n.t("Há alterações não salvas nesta nota. Salve antes de fechar ou descarte o rascunho.")

    // Session state. "snapshot" is the last prefs.notes state this editor saw.
    property bool started: false
    property bool entered: false
    property var snapshot: []
    property int index: -1
    property string baseText: ""
    property string draft: ""
    property string query: ""
    property string conflictKind: ""
    property string issueCode: ""
    property string dialog: ""
    property string flash: ""
    property var lastDeleted: null
    property var pending: null
    readonly property bool saving: pending !== null
    property int cursorPos: 0

    readonly property bool conflict: conflictKind.length > 0
    readonly property bool dirty: started && NoteRules.isDirty(draft, baseText)
    readonly property var check: NoteRules.validate(draft)
    readonly property var metrics: NoteRules.counts(draft, cursorPos)
    readonly property var rows: NoteRules.filterNotes(snapshot, query)
    readonly property int gutterWidth: Math.max(34, String(metrics.lines).length * Math.round(look.size * (look.monospace ? .64 : .6)) + 22)
    readonly property string gutterBefore: NoteRules.numberRange(1, metrics.line - 1)
    readonly property string gutterCurrent: String(metrics.line)
    readonly property string gutterAfter: NoteRules.numberRange(metrics.line + 1, metrics.lines)
    readonly property real editorScrollY: scroll.contentItem ? scroll.contentItem.contentY : 0

    function duration(ms: int): int {
        return typeof notepad.prefs.millis === "function" ? notepad.prefs.millis(ms) : ms
    }
    function issueFor(code: string): string {
        if (code === "empty") return I18n.t("A nota precisa de algum texto")
        if (code === "limit") return I18n.t("Limite de 2.400 caracteres")
        if (code === "limit-notes") return I18n.t("Limite de 120 notas")
        if (code === "missing") return I18n.t("A nota não está mais na lista")
        if (code === "conflict") return I18n.t("Resolva o conflito antes de continuar")
        return I18n.t("Não foi possível salvar a nota")
    }
    function errorCode(error: string): string {
        return ["empty", "limit", "limit-notes", "missing"].includes(error) ? error : "save"
    }
    function focusBody(): void { body.forceActiveFocus() }
    function focusSearch(): void {
        searchInput.forceActiveFocus()
        searchInput.selectAll()
    }
    function placeCursor(pos: int): void {
        const safe = Math.max(0, Math.min(body.length, pos))
        body.cursorPosition = safe
        cursorPos = safe
    }
    function positionDraft(): void {
        if (visible && draft === baseText) placeCursor(draft.length)
    }
    function focusConfirmation(): void {
        if (visible && dialog.length) confirmCancel.forceActiveFocus()
    }
    function reveal(): void { entered = true }
    function start(): void {
        if (started) return
        started = true
        snapshot = NoteRules.readNotes(prefs.notes)
        const wanted = Math.floor(Number(tools.deskIndex))
        if (isFinite(wanted) && wanted >= 0 && wanted < snapshot.length) {
            index = wanted
            baseText = snapshot[wanted]
            draft = baseText
            cursorPos = draft.length
            Qt.callLater(notepad.positionDraft)
        } else {
            index = -1
            baseText = ""
            draft = ""
            cursorPos = 0
        }
    }
    function enter(): void {
        if (!started) start()
        entered = true
        if (dialog.length) Qt.callLater(notepad.focusConfirmation)
        else {
            focusBody()
            placeCursor(body.length)
        }
    }
    function loadAt(i: int): void {
        if (i < 0 || i >= snapshot.length) { startDraft(); return }
        index = i
        baseText = snapshot[i]
        draft = snapshot[i]
        conflictKind = ""
        issueCode = ""
        cursorPos = draft.length
        autosaveTimer.stop()
        Qt.callLater(notepad.positionDraft)
    }
    function startDraft(): void {
        index = -1
        baseText = ""
        draft = ""
        conflictKind = ""
        issueCode = ""
        cursorPos = 0
        autosaveTimer.stop()
        Qt.callLater(notepad.positionDraft)
    }
    function flashMessage(text: string): void {
        flash = text
        flashTimer.restart()
    }
    function scheduleAutosave(): void {
        autosaveTimer.stop()
        if (!saving && NoteRules.autosaveAllowed({autosave: look.autosave, dirty: dirty, valid: check.ok,
                conflict: conflictKind.length > 0, dialog: dialog.length > 0, index: index, count: snapshot.length}))
            autosaveTimer.restart()
    }
    function autosave(): void {
        if (!started || !look.autosave || dialog.length || conflictKind.length) return
        const latest = NoteRules.readNotes(prefs.notes)
        if (!NoteRules.sameNotes(latest, snapshot)) externalChanged()
        if (!NoteRules.autosaveAllowed({autosave: look.autosave, dirty: dirty, valid: check.ok,
                conflict: conflictKind.length > 0, dialog: dialog.length > 0, index: index, count: snapshot.length})) return
        commitCurrent(null)
    }
    function editText(value: string): void {
        if (dialog.length || value === draft) return
        flash = ""
        draft = value
        cursorPos = body.cursorPosition
        issueCode = ""
        if (saving) return
        if (conflictKind.length && !NoteRules.isDirty(draft, baseText)) {
            settleCleanConflict()
            return
        }
        scheduleAutosave()
    }
    function settleCleanConflict(): void {
        if (!conflictKind.length) return
        const where = NoteRules.locate(snapshot, index, baseText)
        if (where.state === "same" || where.state === "moved") {
            index = where.index
            conflictKind = ""
        } else {
            conflictKind = ""
            if (where.state === "missing" && !snapshot.length) startDraft()
            else loadAt(where.state === "missing" ? Math.min(Math.max(index, 0), snapshot.length - 1) : where.index)
            return
        }
        scheduleAutosave()
    }
    function externalChanged(): void {
        if (!started || saving) return
        const latest = NoteRules.readNotes(prefs.notes)
        if (NoteRules.sameNotes(latest, snapshot)) return
        const plan = NoteRules.reconcile(latest, index, baseText, draft)
        snapshot = plan.snapshot
        if (plan.action === "keep") {
            if (!autosaveTimer.running) scheduleAutosave()
            return
        }
        if (plan.action === "follow") {
            index = plan.index
            if (conflictKind.length) {
                conflictKind = ""
                if (!autosaveTimer.running) scheduleAutosave()
            }
            return
        }
        conflictKind = ""
        if (plan.action === "reload") {
            loadAt(plan.index)
            flashMessage(I18n.t("A nota foi atualizada"))
            return
        }
        if (plan.action === "reload-fallback") {
            if (!snapshot.length) startDraft()
            else loadAt(plan.index)
            flashMessage(I18n.t("A nota foi removida da lista"))
            return
        }
        conflictKind = plan.conflict || "changed"
        index = plan.index
        autosaveTimer.stop()
    }
    // A result is a proposed list, never an acknowledgement. Keep the old
    // baseline until LocalState has confirmed this request, including retries.
    function submit(result: var, after: var): void {
        if (saving) return
        autosaveTimer.stop()
        flash = ""
        if (!result.ok) { issueCode = errorCode(result.error); return }
        issueCode = ""
        pending = { result, draft, after }
        if (!prefs.saveNotes(result.notes)) written(false)
    }
    function written(ok: bool): void {
        const request = pending
        if (!request) return
        if (!ok) {
            pending = null
            issueCode = "save"
            externalChanged()
            if (visible && enabled) focusBody()
            return
        }
        const result = request.result
        snapshot = result.notes
        if (result.value !== undefined) {
            index = result.index
            baseText = result.value
            conflictKind = ""
        }
        pending = null
        // Typing during a write must not finish an old close, change the
        // selection or label newer text as saved.
        if (draft !== request.draft) { scheduleAutosave(); return }
        if (request.after) request.after()
    }
    function commitCurrent(after: var): void {
        if (!started || dialog.length || saving) return
        externalChanged()
        if (conflict || dialog.length) return
        if (!dirty) { if (after) after(); return }
        submit(NoteRules.saveNote(snapshot, index, draft), after)
    }
    function saveNow(): void {
        if (dialog.length || saving) return
        externalChanged()
        if (conflict) { saveAsNew(null); return }
        if (!dirty) return
        commitCurrent(() => flashMessage(I18n.t("Nota salva")))
    }
    function saveAsNew(after: var): void {
        if (!started || saving) return
        submit(NoteRules.saveNote(snapshot, -1, draft), after || (() => flashMessage(I18n.t("Nota salva como nova"))))
    }
    function reloadConflict(): void {
        if (saving || !conflictKind.length) return
        snapshot = NoteRules.readNotes(prefs.notes)
        conflictKind = ""
        issueCode = ""
        autosaveTimer.stop()
        if (index >= 0 && index < snapshot.length) {
            loadAt(index)
            flashMessage(I18n.t("Nota recarregada"))
        } else if (snapshot.length) {
            loadAt(Math.min(Math.max(index, 0), snapshot.length - 1))
            flashMessage(I18n.t("Nota recarregada"))
        } else startDraft()
        focusBody()
    }
    function newNote(): void {
        if (dialog.length || saving) return
        const latest = NoteRules.readNotes(prefs.notes)
        if (!NoteRules.sameNotes(latest, snapshot)) externalChanged()
        if (conflictKind.length) { flashMessage(I18n.t("Resolva o conflito antes de continuar")); return }
        if (index < 0 && !dirty) {
            if (snapshot.length >= NoteRules.MAX_NOTES) { issueCode = "limit-notes"; return }
            query = ""
            issueCode = ""
            focusBody()
            return
        }
        if (dirty) { commitCurrent(newNote); return }
        if (snapshot.length >= NoteRules.MAX_NOTES) { issueCode = "limit-notes"; return }
        query = ""
        issueCode = ""
        startDraft()
        focusBody()
        placeCursor(0)
    }
    function select(target: int, expected: var): void {
        if (dialog.length || saving) return
        const latest = NoteRules.readNotes(prefs.notes)
        if (!NoteRules.sameNotes(latest, snapshot)) externalChanged()
        if (conflictKind.length) { flashMessage(I18n.t("Resolva o conflito antes de continuar")); return }
        let at = target
        if (typeof expected === "string") {
            const where = NoteRules.locate(snapshot, target, expected)
            if (where.index < 0) return
            at = where.index
        }
        if (at < 0 || at >= snapshot.length) return
        if (at === index) { focusBody(); return }
        if (dirty) {
            const text = snapshot[at], next = index < 0 ? at + 1 : at
            commitCurrent(() => select(next, text))
            return
        }
        loadAt(at)
        focusBody()
    }
    function duplicateCurrent(): void {
        if (dialog.length || saving) return
        const latest = NoteRules.readNotes(prefs.notes)
        if (!NoteRules.sameNotes(latest, snapshot)) externalChanged()
        if (conflictKind.length) { flashMessage(I18n.t("Resolva o conflito antes de continuar")); return }
        const checkNow = NoteRules.validate(draft)
        if (!checkNow.ok) { issueCode = checkNow.reason; return }
        if (dirty) { commitCurrent(duplicateCurrent); return }
        if (index < 0 || index >= snapshot.length) { issueCode = "missing"; return }
        const result = NoteRules.duplicateNote(snapshot, index)
        submit(result, () => {
            loadAt(result.index)
            flashMessage(I18n.t("Nota duplicada"))
            focusBody()
        })
    }
    function askDelete(): void {
        if (dialog.length || saving) return
        const latest = NoteRules.readNotes(prefs.notes)
        if (!NoteRules.sameNotes(latest, snapshot)) externalChanged()
        if (conflictKind.length) { flashMessage(I18n.t("Resolva o conflito antes de continuar")); return }
        if (index < 0) {
            if (dirty) openDialog("close")
            else requestClose()
            return
        }
        if (index >= snapshot.length) { startDraft(); return }
        openDialog("delete")
    }
    function openDialog(kind: string): void {
        dialog = kind
        issueCode = ""
        autosaveTimer.stop()
        Qt.callLater(notepad.focusConfirmation)
    }
    function cancelDialog(): void {
        if (!dialog.length) return
        dialog = ""
        focusBody()
        placeCursor(body.length)
        scheduleAutosave()
    }
    function confirmDelete(): void {
        if (dialog !== "delete") return
        dialog = ""
        const latest = NoteRules.readNotes(prefs.notes)
        if (!NoteRules.sameNotes(latest, snapshot)) externalChanged()
        if (conflictKind.length) { flashMessage(I18n.t("Resolva o conflito antes de continuar")); return }
        if (index < 0 || index >= snapshot.length) { startDraft(); focusBody(); return }
        const result = NoteRules.removeNote(snapshot, index)
        const oldIndex = index
        submit(result, () => {
            lastDeleted = result.removed
            loadAt(Math.min(oldIndex, snapshot.length - 1))
            undoExpire.restart()
            focusBody()
        })
    }
    function undoDelete(): void {
        if (dialog.length || saving || !lastDeleted) return
        externalChanged()
        if (conflict) { flashMessage(I18n.t("Resolva o conflito antes de continuar")); return }
        if (dirty) { commitCurrent(undoDelete); return }
        const result = NoteRules.restoreNote(snapshot, lastDeleted)
        submit(result, () => {
            lastDeleted = null
            undoExpire.stop()
            loadAt(result.index)
            flashMessage(I18n.t("Nota restaurada"))
            focusBody()
        })
    }
    function requestClose(): void {
        if (dialog.length || saving) return
        const latest = NoteRules.readNotes(prefs.notes)
        if (!NoteRules.sameNotes(latest, snapshot)) externalChanged()
        if (dirty || conflictKind.length) { openDialog("close"); return }
        finishClose()
    }
    function finishClose(): void {
        autosaveTimer.stop()
        flashTimer.stop()
        undoExpire.stop()
        dialog = ""
        closed()
    }
    function discardAndClose(): void {
        autosaveTimer.stop()
        if (index >= 0 && index < snapshot.length) draft = baseText
        else { index = -1; baseText = ""; draft = "" }
        conflictKind = ""
        issueCode = ""
        dialog = ""
        finishClose()
    }
    function dialogAccept(): void {
        if (dialog === "delete") confirmDelete()
        else if (dialog === "close") discardAndClose()
    }
    function dialogSave(): void {
        if (dialog !== "close") return
        dialog = ""
        if (conflict) saveAsNew(finishClose)
        else commitCurrent(finishClose)
    }
    // Routed by the parent overlay while this surface is open. It does not
    // install a global shortcut handler; unhandled keys return accepted=false.
    function key(e: var): void {
        if (!e) return
        const mods = e.modifiers || 0
        const ctrl = (mods & Qt.ControlModifier) !== 0
        if (e.key === Qt.Key_Escape) {
            if (dialog.length) cancelDialog()
            else requestClose()
            e.accepted = true
            return
        }
        if (ctrl && e.key === Qt.Key_S) { saveNow(); e.accepted = true; return }
        if (ctrl && e.key === Qt.Key_N) { newNote(); e.accepted = true; return }
        if (ctrl && e.key === Qt.Key_F) { focusSearch(); e.accepted = true; return }
        if (ctrl && e.key === Qt.Key_Z) {
            if ((mods & Qt.ShiftModifier) !== 0) {
                if (!dialog.length && !body.readOnly && typeof body.redo === "function") body.redo()
                e.accepted = true
                return
            }
            if (!dialog.length && lastDeleted && !conflictKind.length) { undoDelete(); e.accepted = true; return }
            if (!dialog.length && !body.readOnly && typeof body.undo === "function") body.undo()
            e.accepted = true
            return
        }
        if (ctrl && e.key === Qt.Key_Y) {
            if (!dialog.length && !body.readOnly && typeof body.redo === "function") body.redo()
            e.accepted = true
            return
        }
        e.accepted = false
    }
    function localKey(e: var): void { key(e) }

    Connections {
        target: notepad.prefs
        function onNotesChanged(): void { notepad.externalChanged() }
        function onNotesSaved(ok: bool): void { notepad.written(ok) }
    }
    onLookChanged: if (started && !dialog.length) scheduleAutosave()
    Component.onCompleted: {
        start()
        Qt.callLater(notepad.reveal)
    }

    Timer {
        id: autosaveTimer
        interval: NoteRules.AUTOSAVE_MS
        repeat: false
        onTriggered: notepad.autosave()
    }
    Timer { id: flashTimer; interval: 2600; repeat: false; onTriggered: notepad.flash = "" }
    Timer { id: undoExpire; interval: 10000; repeat: false; onTriggered: notepad.lastDeleted = null }

    component Glyph: Text {
        property int size: 20
        font.family: skin.symbolFamily
        font.features: ({ "liga": 1 })
        font.pixelSize: size
        textFormat: Text.PlainText
        verticalAlignment: Text.AlignVCenter
        horizontalAlignment: Text.AlignHCenter
        maximumLineCount: 1
        Accessible.ignored: true
    }

    component PadButton: Controls.AbstractButton {
        id: control
        property string glyph: ""
        property string tone: "neutral"
        property string hint: ""
        property int glyphSize: notepad.look.compact ? 17 : 18
        readonly property bool prominent: tone === "primary"
        readonly property bool dangerous: tone === "danger"
        readonly property bool quiet: tone === "ghost"
        readonly property color mark: prominent ? notepad.accentInk : dangerous ? notepad.dangerColor : notepad.ink
        hoverEnabled: true
        implicitHeight: notepad.look.compact ? 32 : 36
        implicitWidth: Math.max(implicitHeight, contentRow.implicitWidth + (notepad.look.compact ? 18 : 24))
        padding: 0
        opacity: enabled ? 1 : .42
        Accessible.role: Accessible.Button
        Accessible.name: text.length ? text : hint
        Accessible.description: hint.length > 0 && hint !== text ? hint : ""
        HoverHandler { cursorShape: Qt.PointingHandCursor }
        background: Rectangle {
            radius: notepad.buttonCorner
            color: control.prominent ? (control.hovered ? Qt.lighter(notepad.accent, 1.08) : notepad.accent) :
                control.dangerous ? Qt.alpha(notepad.dangerColor, control.hovered ? .24 : .14) :
                control.quiet ? (control.hovered ? Qt.alpha(notepad.ink, .09) : "transparent") :
                control.hovered ? Qt.alpha(notepad.ink, .16) :
                (skin.kde ? skin.button : Qt.alpha(notepad.ink, .07))
            border.width: control.visualFocus ? 2 : (control.prominent || control.quiet ? 0 : skin.kde ? 1 : 0)
            border.color: control.visualFocus ? (control.prominent ? notepad.accentInk : notepad.accent) : notepad.hairline
        }
        contentItem: Item {
            Row {
                id: contentRow
                spacing: 6
                anchors.centerIn: parent
                Glyph {
                    visible: control.glyph.length > 0
                    text: control.glyph
                    size: control.glyphSize
                    color: control.mark
                    anchors.verticalCenter: parent.verticalCenter
                }
                Text {
                    visible: control.text.length > 0
                    text: control.text
                    textFormat: Text.PlainText
                    color: control.mark
                    font.family: notepad.ui.family
                    font.pixelSize: notepad.look.compact ? 13 : 14
                    font.weight: 600
                    elide: Text.ElideRight
                    anchors.verticalCenter: parent.verticalCenter
                }
            }
        }
        Controls.ToolTip.visible: hovered && hint.length > 0 && text.length === 0
        Controls.ToolTip.text: hint
        Controls.ToolTip.delay: 450
    }

    Rectangle {
        anchors.fill: parent
        objectName: "notepad-backdrop"
        color: "#7a05070d"
        opacity: notepad.tools.presence
        MouseArea { anchors.fill: parent; onClicked: notepad.requestClose() }
    }

    Rectangle {
        id: panel
        objectName: "notepad-panel"
        x: titleDrag.frameX
        y: titleDrag.frameY
        width: notepad.panelWidth
        height: notepad.panelHeight
        radius: notepad.panelCorner
        color: Qt.alpha(notepad.panelBase, notepad.surfaceAlpha)
        border.width: 1
        border.color: notepad.hairline
        clip: true
        opacity: notepad.tools.presence
        scale: 1 - 0.025 * notepad.tools.retreat
        transform: Translate { y: 12 * notepad.tools.retreat }
        Accessible.role: Accessible.Pane
        Accessible.name: I18n.t("Notas")
        MouseArea { anchors.fill: parent; onClicked: {} }

        Rectangle {
            id: sidebar
            objectName: "notepad-sidebar"
            x: 0; y: 0
            width: notepad.sidebarWidth
            height: parent.height
            color: notepad.sidebarColor
            topLeftRadius: panel.radius
            bottomLeftRadius: panel.radius
            Rectangle {
                visible: !skin.material
                anchors.right: parent.right
                width: 1
                height: parent.height
                color: notepad.hairline
            }
            Item {
                id: sidebarBody
                anchors.fill: parent
                anchors.leftMargin: notepad.look.compact ? 10 : 14
                anchors.rightMargin: notepad.look.compact ? 10 : 14
                anchors.topMargin: notepad.look.compact ? 12 : (skin.mac ? 14 : 18)
                Column {
                    id: sideTop
                    width: parent.width
                    spacing: notepad.look.compact ? 8 : 10
                    Item {
                        width: parent.width
                        height: notepad.look.compact ? 26 : 30
                        Row {
                            anchors.left: parent.left
                            anchors.verticalCenter: parent.verticalCenter
                            spacing: 8
                            Glyph { text: "notes"; size: notepad.look.compact ? 18 : 20; color: notepad.accent; anchors.verticalCenter: parent.verticalCenter }
                            Text {
                                text: I18n.t("Notas")
                                textFormat: Text.PlainText
                                color: notepad.ink
                                font.family: notepad.ui.family
                                font.pixelSize: notepad.look.compact ? 16 : skin.mac ? 16 : 19
                                font.weight: 680
                                anchors.verticalCenter: parent.verticalCenter
                            }
                        }
                        Text {
                            objectName: "notepad-count"
                            anchors.right: parent.right
                            anchors.verticalCenter: parent.verticalCenter
                            width: Math.min(implicitWidth, Math.max(0, parent.width - 108))
                            text: notepad.countText
                            textFormat: Text.PlainText
                            color: notepad.faint
                            font.family: notepad.ui.family
                            font.pixelSize: notepad.look.compact ? 11 : 12
                            elide: Text.ElideLeft
                            horizontalAlignment: Text.AlignRight
                        }
                    }
                    PadButton {
                        objectName: "notepad-new"
                        width: parent.width
                        text: I18n.t("Nova nota")
                        glyph: "add"
                        hint: I18n.t("Nova nota")
                        tone: skin.material || skin.win || skin.ubuntu ? "primary" : "neutral"
                        onClicked: notepad.newNote()
                    }
                    Rectangle {
                        id: searchBox
                        objectName: "notepad-search-box"
                        width: parent.width
                        height: notepad.look.compact ? 32 : 36
                        radius: notepad.buttonCorner
                        color: notepad.fieldColor
                        border.width: searchInput.activeFocus ? 2 : 1
                        border.color: searchInput.activeFocus ? notepad.accent : notepad.hairline
                        Glyph {
                            id: searchIcon
                            text: "search"
                            size: notepad.look.compact ? 16 : 18
                            color: notepad.faint
                            x: 10
                            anchors.verticalCenter: parent.verticalCenter
                        }
                        TextInput {
                            id: searchInput
                            objectName: "notepad-search"
                            anchors.left: searchIcon.right
                            anchors.leftMargin: 7
                            anchors.right: clearSearch.visible ? clearSearch.left : parent.right
                            anchors.rightMargin: 8
                            anchors.verticalCenter: parent.verticalCenter
                            text: notepad.query
                            color: notepad.ink
                            selectionColor: notepad.accent
                            selectedTextColor: notepad.accentInk
                            font.family: notepad.ui.family
                            font.pixelSize: notepad.look.compact ? 13 : 14
                            clip: true
                            selectByMouse: true
                            Accessible.role: Accessible.EditableText
                            Accessible.name: I18n.t("Buscar notas")
                            Accessible.description: I18n.t("Busca sem diferenciar acentos")
                            onTextEdited: notepad.query = text
                            Keys.onPressed: e => notepad.localKey(e)
                            Text {
                                anchors.fill: parent
                                verticalAlignment: Text.AlignVCenter
                                visible: !searchInput.text.length && !searchInput.preeditText
                                enabled: false
                                text: I18n.t("Buscar notas")
                                textFormat: Text.PlainText
                                color: notepad.faint
                                font.family: notepad.ui.family
                                font.pixelSize: notepad.look.compact ? 13 : 14
                                elide: Text.ElideRight
                                Accessible.ignored: true
                            }
                        }
                        PadButton {
                            id: clearSearch
                            objectName: "notepad-search-clear"
                            visible: notepad.query.length > 0
                            anchors.right: parent.right
                            anchors.rightMargin: 3
                            anchors.verticalCenter: parent.verticalCenter
                            glyph: "close"
                            glyphSize: 14
                            tone: "ghost"
                            hint: I18n.t("Limpar busca")
                            implicitWidth: 26
                            implicitHeight: 26
                            onClicked: { notepad.query = ""; searchInput.forceActiveFocus() }
                        }
                    }
                }
                Item {
                    id: listArea
                    anchors.left: parent.left
                    anchors.right: parent.right
                    anchors.top: sideTop.bottom
                    anchors.topMargin: notepad.look.compact ? 8 : 10
                    anchors.bottom: parent.bottom
                    ListView {
                        id: noteList
                        objectName: "notepad-list"
                        anchors.fill: parent
                        clip: true
                        spacing: notepad.look.compact ? 2 : 4
                        model: notepad.rows
                        boundsBehavior: Flickable.StopAtBounds
                        Controls.ScrollBar.vertical: Controls.ScrollBar { policy: Controls.ScrollBar.AsNeeded }
                        delegate: Controls.AbstractButton {
                            id: row
                            required property var modelData
                            required property int index
                            readonly property bool current: row.modelData.index === notepad.index
                            objectName: "notepad-row-" + row.modelData.index
                            width: noteList.width - 4
                            height: notepad.look.compact ? 40 : (row.modelData.preview.length ? (skin.mac ? 48 : 56) : (skin.mac ? 44 : 50))
                            padding: 0
                            hoverEnabled: true
                            Accessible.role: Accessible.ListItem
                            Accessible.name: row.modelData.title.length ? row.modelData.title : I18n.t("Sem título")
                            Accessible.description: row.modelData.preview.length ? row.modelData.preview :
                                I18n.n(row.modelData.length, "%1 caractere", "%1 caracteres")
                            background: Item {
                                Rectangle {
                                    anchors.fill: parent
                                    radius: notepad.rowCorner
                                    color: row.current ? notepad.rowSelectedBg : row.hovered ? notepad.rowHover : "transparent"
                                }
                                Rectangle {
                                    visible: skin.win && row.current
                                    width: 3
                                    height: parent.height - (notepad.look.compact ? 12 : 16)
                                    radius: 1.5
                                    color: notepad.accent
                                    anchors.left: parent.left
                                    anchors.leftMargin: 2
                                    anchors.verticalCenter: parent.verticalCenter
                                }
                            }
                            contentItem: Item {
                                Text {
                                    id: rowTitle
                                    x: skin.win ? 14 : 12
                                    y: notepad.look.compact ? 10 : (skin.mac ? 6 : 8)
                                    width: parent.width - x - 10
                                    text: row.modelData.title.length ? row.modelData.title : I18n.t("Sem título")
                                    textFormat: Text.PlainText
                                    color: row.current ? notepad.rowSelectedInk : notepad.ink
                                    font.family: notepad.ui.family
                                    font.pixelSize: notepad.look.compact ? 13 : skin.mac ? 13 : 14
                                    font.weight: row.current ? 650 : 560
                                    elide: Text.ElideRight
                                    maximumLineCount: 1
                                }
                                Text {
                                    visible: !notepad.look.compact
                                    x: rowTitle.x
                                    y: rowTitle.y + rowTitle.implicitHeight + 1
                                    width: parent.width - x - 10
                                    text: row.modelData.preview.length ? row.modelData.preview :
                                        I18n.n(row.modelData.length, "%1 caractere", "%1 caracteres")
                                    textFormat: Text.PlainText
                                    color: row.current ? Qt.alpha(notepad.rowSelectedInk, .78) : notepad.faint
                                    font.family: notepad.ui.family
                                    font.pixelSize: 12
                                    elide: Text.ElideRight
                                    maximumLineCount: 1
                                }
                            }
                            onClicked: notepad.select(row.modelData.index, row.modelData.text)
                            HoverHandler { cursorShape: Qt.PointingHandCursor }
                        }
                    }
                    Item {
                        visible: notepad.rows.length === 0
                        anchors.fill: parent
                        Column {
                            anchors.centerIn: parent
                            width: parent.width - 16
                            spacing: 6
                            Glyph {
                                text: notepad.query.trim().length ? "search_off" : "edit_note"
                                size: notepad.look.compact ? 28 : 34
                                color: notepad.faint
                                anchors.horizontalCenter: parent.horizontalCenter
                            }
                            Text {
                                objectName: "notepad-empty"
                                width: parent.width
                                horizontalAlignment: Text.AlignHCenter
                                text: notepad.query.trim().length ? I18n.t("Nenhuma nota encontrada") : I18n.t("Nenhuma nota ainda")
                                textFormat: Text.PlainText
                                color: notepad.ink
                                font.family: notepad.ui.family
                                font.pixelSize: 14
                                font.weight: 600
                                elide: Text.ElideRight
                            }
                            Text {
                                width: parent.width
                                horizontalAlignment: Text.AlignHCenter
                                text: notepad.query.trim().length ? I18n.t("Tente buscar por outro termo.") : I18n.t("Use Nova nota para escrever a primeira.")
                                textFormat: Text.PlainText
                                color: notepad.faint
                                font.family: notepad.ui.family
                                font.pixelSize: 12
                                wrapMode: Text.Wrap
                                maximumLineCount: 2
                                elide: Text.ElideRight
                            }
                        }
                    }
                }
            }
        }

        Item {
            id: content
            objectName: "notepad-content"
            x: sidebar.width
            y: 0
            width: panel.width - sidebar.width
            height: panel.height

            Item {
                id: header
                objectName: "notepad-header"
                anchors.left: parent.left
                anchors.right: parent.right
                anchors.top: parent.top
                anchors.leftMargin: notepad.contentPad
                anchors.rightMargin: notepad.contentPad
                height: notepad.look.compact ? 46 : skin.win ? 56 : 62
                WindowDrag {
                    id: titleDrag
                    objectName: "notepad-title-drag"
                    anchors.fill: parent
                    frame: panel
                    prefs: notepad.prefs
                    output: notepad.tools.output
                    margin: notepad.look.gap
                    alignment: notepad.look.side === "left" ? 0 : notepad.look.side === "right" ? 1 : .5
                }
                Text {
                    objectName: "notepad-title"
                    anchors.left: parent.left
                    anchors.right: actions.left
                    anchors.rightMargin: 10
                    anchors.verticalCenter: parent.verticalCenter
                    text: notepad.title
                    textFormat: Text.PlainText
                    color: notepad.ink
                    font.family: notepad.ui.family
                    font.pixelSize: notepad.look.compact ? 17 : skin.mac ? 17 : 21
                    font.weight: 680
                    elide: Text.ElideRight
                    maximumLineCount: 1
                }
                Row {
                    id: actions
                    enabled: !notepad.saving
                    anchors.right: parent.right
                    anchors.verticalCenter: parent.verticalCenter
                    spacing: notepad.look.compact ? 4 : 6
                    PadButton {
                        objectName: "notepad-duplicate"
                        glyph: "content_copy"
                        hint: I18n.t("Duplicar nota")
                        tone: "ghost"
                        enabled: !notepad.conflict && notepad.check.ok
                        onClicked: notepad.duplicateCurrent()
                    }
                    PadButton {
                        objectName: "notepad-delete"
                        glyph: "delete_outline"
                        hint: I18n.t("Excluir nota")
                        tone: "ghost"
                        enabled: !notepad.conflict && (notepad.index >= 0 || notepad.draft.length > 0)
                        onClicked: notepad.askDelete()
                    }
                    PadButton {
                        objectName: "notepad-save"
                        glyph: "save"
                        hint: I18n.t("Salvar")
                        text: notepad.panelWidth >= 900 ? I18n.t("Salvar") : ""
                        tone: notepad.dirty && !notepad.conflict ? "primary" : "neutral"
                        enabled: !notepad.conflict && notepad.check.ok && notepad.dirty
                        onClicked: { notepad.saveNow(); notepad.focusBody() }
                    }
                    PadButton {
                        objectName: "notepad-close"
                        glyph: "close"
                        hint: I18n.t("Fechar")
                        tone: "ghost"
                        onClicked: notepad.requestClose()
                    }
                }
            }

            Rectangle {
                id: conflictBanner
                enabled: !notepad.saving
                objectName: "notepad-conflict"
                visible: notepad.conflict
                anchors.left: parent.left
                anchors.right: parent.right
                anchors.top: header.bottom
                anchors.leftMargin: notepad.contentPad
                anchors.rightMargin: notepad.contentPad
                height: visible ? (notepad.look.compact ? 102 : 110) : 0
                radius: notepad.sheetCorner
                color: Qt.alpha(notepad.dangerColor, skin.dark ? .16 : .09)
                border.width: 1
                border.color: Qt.alpha(notepad.dangerColor, .35)
                Glyph {
                    id: conflictIcon
                    text: "error_outline"
                    color: notepad.dangerColor
                    size: 20
                    x: 12
                    y: notepad.look.compact ? 10 : 12
                }
                Text {
                    id: conflictTitleText
                    anchors.left: conflictIcon.right
                    anchors.leftMargin: 8
                    anchors.right: parent.right
                    anchors.rightMargin: 10
                    y: notepad.look.compact ? 8 : 10
                    text: notepad.conflictTitle
                    textFormat: Text.PlainText
                    color: notepad.ink
                    font.family: notepad.ui.family
                    font.pixelSize: notepad.look.compact ? 13 : 14
                    font.weight: 650
                    elide: Text.ElideRight
                }
                Text {
                    anchors.left: conflictTitleText.left
                    anchors.right: conflictTitleText.right
                    anchors.top: conflictTitleText.bottom
                    anchors.topMargin: 1
                    text: notepad.conflictDetail
                    textFormat: Text.PlainText
                    color: notepad.faint
                    font.family: notepad.ui.family
                    font.pixelSize: notepad.look.compact ? 11 : 12
                    wrapMode: Text.Wrap
                    maximumLineCount: 2
                    elide: Text.ElideRight
                }
                Row {
                    anchors.right: parent.right
                    anchors.rightMargin: 8
                    anchors.bottom: parent.bottom
                    anchors.bottomMargin: 7
                    spacing: 6
                    PadButton {
                        objectName: "notepad-conflict-save"
                        text: I18n.t("Salvar como nova")
                        glyph: "add"
                        glyphSize: 15
                        tone: "primary"
                        implicitHeight: notepad.look.compact ? 28 : 30
                        onClicked: { notepad.saveAsNew(null); notepad.focusBody() }
                    }
                    PadButton {
                        objectName: "notepad-conflict-reload"
                        text: I18n.t("Recarregar")
                        glyph: "refresh"
                        glyphSize: 15
                        tone: "neutral"
                        implicitHeight: notepad.look.compact ? 28 : 30
                        onClicked: notepad.reloadConflict()
                    }
                }
            }

            Rectangle {
                id: sheet
                objectName: "notepad-sheet"
                anchors.left: parent.left
                anchors.right: parent.right
                anchors.top: notepad.conflict ? conflictBanner.bottom : header.bottom
                anchors.topMargin: notepad.look.compact ? 4 : 6
                anchors.bottom: statusBar.top
                anchors.bottomMargin: notepad.look.compact ? 2 : 4
                anchors.leftMargin: notepad.contentPad
                anchors.rightMargin: notepad.contentPad
                radius: notepad.sheetCorner
                color: Qt.alpha(notepad.card, notepad.surfaceAlpha)
                border.width: 1
                border.color: body.activeFocus ? Qt.alpha(notepad.accent, .6) : notepad.hairline
                clip: true

                Rectangle {
                    id: gutter
                    objectName: "notepad-gutter"
                    visible: notepad.look.numbers
                    width: notepad.gutterWidth
                    height: parent.height
                    color: Qt.alpha(notepad.ink, .045)
                    topLeftRadius: parent.radius
                    bottomLeftRadius: parent.radius
                    clip: true
                    Item {
                        anchors.fill: parent
                        clip: true
                        Column {
                            x: 5
                            y: notepad.editorTopPad - notepad.editorScrollY
                            width: gutter.width - 12
                            Text {
                                visible: notepad.gutterBefore.length > 0
                                width: parent.width
                                horizontalAlignment: Text.AlignRight
                                text: notepad.gutterBefore
                                textFormat: Text.PlainText
                                color: notepad.faint
                                font.family: notepad.editorFamily
                                font.pixelSize: notepad.look.size
                                Accessible.ignored: true
                            }
                            Text {
                                width: parent.width
                                horizontalAlignment: Text.AlignRight
                                text: notepad.gutterCurrent
                                textFormat: Text.PlainText
                                color: notepad.accent
                                font.family: notepad.editorFamily
                                font.pixelSize: notepad.look.size
                                font.weight: 650
                                Accessible.ignored: true
                            }
                            Text {
                                visible: notepad.gutterAfter.length > 0
                                width: parent.width
                                horizontalAlignment: Text.AlignRight
                                text: notepad.gutterAfter
                                textFormat: Text.PlainText
                                color: notepad.faint
                                font.family: notepad.editorFamily
                                font.pixelSize: notepad.look.size
                                Accessible.ignored: true
                            }
                        }
                    }
                }
                Rectangle {
                    visible: gutter.visible
                    x: gutter.width
                    width: 1
                    height: parent.height
                    color: notepad.hairline
                }
                Controls.ScrollView {
                    id: scroll
                    objectName: "notepad-scroll"
                    background: Item {}
                    anchors.left: gutter.visible ? gutter.right : parent.left
                    anchors.leftMargin: gutter.visible ? 1 : 0
                    anchors.right: parent.right
                    anchors.top: parent.top
                    anchors.bottom: parent.bottom
                    clip: true
                    Controls.ScrollBar.vertical: Controls.ScrollBar { policy: Controls.ScrollBar.AsNeeded }
                    Controls.ScrollBar.horizontal: Controls.ScrollBar {
                        policy: notepad.look.numbers ? Controls.ScrollBar.AsNeeded : Controls.ScrollBar.AlwaysOff
                    }
                    Controls.TextArea {
                        id: body
                        objectName: "notepad-body"
                        text: notepad.draft
                        textFormat: TextEdit.PlainText
                        wrapMode: notepad.look.numbers ? TextEdit.NoWrap : TextEdit.Wrap
                        width: wrapMode === TextEdit.NoWrap ? Math.max(scroll.availableWidth, implicitWidth) : scroll.availableWidth
                        font.family: notepad.editorFamily
                        font.pixelSize: notepad.look.size
                        color: notepad.ink
                        placeholderText: I18n.t("Escreva sua nota…")
                        placeholderTextColor: notepad.faint
                        selectionColor: notepad.accent
                        selectedTextColor: notepad.accentInk
                        leftPadding: notepad.look.compact ? 12 : 16
                        rightPadding: notepad.look.compact ? 12 : 18
                        topPadding: notepad.editorTopPad
                        bottomPadding: notepad.editorTopPad + 24
                        background: Item {}
                        selectByMouse: true
                        enabled: notepad.dialog.length === 0
                        readOnly: notepad.saving && notepad.pending.result.value === undefined
                        Accessible.role: Accessible.EditableText
                        Accessible.name: I18n.t("Texto da nota")
                        Accessible.description: I18n.t("Texto simples sem formatação")
                        onTextChanged: if (text !== notepad.draft) notepad.editText(text)
                        onCursorPositionChanged: notepad.cursorPos = cursorPosition
                        Keys.onPressed: e => notepad.localKey(e)
                    }
                }
            }

            Rectangle {
                id: statusBar
                objectName: "notepad-statusbar"
                anchors.left: parent.left
                anchors.right: parent.right
                anchors.bottom: parent.bottom
                anchors.leftMargin: notepad.contentPad
                anchors.rightMargin: notepad.contentPad
                height: notepad.look.compact ? 26 : 32
                color: "transparent"
                Row {
                    id: statusLeft
                    anchors.left: parent.left
                    anchors.verticalCenter: parent.verticalCenter
                    spacing: 6
                    width: Math.max(40, parent.width - statusRight.width - 16)
                    Glyph {
                        text: notepad.statusGlyph
                        size: notepad.look.compact ? 15 : 16
                        color: notepad.statusTone
                        anchors.verticalCenter: parent.verticalCenter
                    }
                    Text {
                        objectName: "notepad-status"
                        width: parent.width - 24
                        text: notepad.statusText
                        textFormat: Text.PlainText
                        color: notepad.statusTone
                        font.family: notepad.ui.family
                        font.pixelSize: notepad.look.compact ? 11 : 12
                        elide: Text.ElideRight
                        maximumLineCount: 1
                        anchors.verticalCenter: parent.verticalCenter
                    }
                }
                Row {
                    id: statusRight
                    anchors.right: parent.right
                    anchors.verticalCenter: parent.verticalCenter
                    spacing: notepad.look.compact ? 9 : 14
                    Text {
                        objectName: "notepad-line"
                        text: I18n.t("Linha %1 de %2 · Coluna %3", [notepad.metrics.line, notepad.metrics.lines, notepad.metrics.column])
                        textFormat: Text.PlainText
                        color: notepad.faint
                        font.family: notepad.ui.family
                        font.pixelSize: notepad.look.compact ? 11 : 12
                        anchors.verticalCenter: parent.verticalCenter
                    }
                    Text {
                        objectName: "notepad-chars"
                        text: I18n.t("%1/%2 caracteres", [notepad.metrics.chars, NoteRules.MAX_CHARS])
                        textFormat: Text.PlainText
                        color: notepad.metrics.tooLong ? notepad.dangerColor : notepad.faint
                        font.family: notepad.ui.family
                        font.pixelSize: notepad.look.compact ? 11 : 12
                        anchors.verticalCenter: parent.verticalCenter
                    }
                    Text {
                        objectName: "notepad-words"
                        text: I18n.n(notepad.metrics.words, "%1 palavra", "%1 palavras")
                        textFormat: Text.PlainText
                        color: notepad.faint
                        font.family: notepad.ui.family
                        font.pixelSize: notepad.look.compact ? 11 : 12
                        anchors.verticalCenter: parent.verticalCenter
                    }
                }
            }

            Rectangle {
                id: undoBar
                objectName: "notepad-undo-bar"
                opacity: (!!notepad.lastDeleted && notepad.dialog.length === 0) ? 1 : 0
                visible: opacity > 0.001
                enabled: !!notepad.lastDeleted && notepad.dialog.length === 0
                Behavior on opacity {
                    MotionNumber {
                        prefs: notepad.prefs
                        token: "elementMove"
                        base: 150
                        curveName: "emphasizedDecel"
                    }
                }
                transform: Translate { y: 8 * (1 - undoBar.opacity) }
                anchors.horizontalCenter: parent.horizontalCenter
                anchors.bottom: statusBar.top
                anchors.bottomMargin: 10
                width: undoRow.implicitWidth + 24
                height: notepad.look.compact ? 36 : 40
                radius: height / 2
                color: Qt.alpha("#1c1f26", .96)
                border.width: 1
                border.color: Qt.alpha("#ffffff", .12)
                Row {
                    id: undoRow
                    anchors.centerIn: parent
                    spacing: 8
                    Glyph { text: "delete_outline"; size: 17; color: "#f4f4f5"; anchors.verticalCenter: parent.verticalCenter }
                    Text {
                        text: I18n.t("Nota excluída")
                        textFormat: Text.PlainText
                        color: "#f4f4f5"
                        font.family: notepad.ui.family
                        font.pixelSize: 13
                        anchors.verticalCenter: parent.verticalCenter
                    }
                    Controls.AbstractButton {
                        id: undoButton
                        objectName: "notepad-undo"
                        hoverEnabled: true
                        implicitWidth: undoButtonRow.implicitWidth + 24
                        implicitHeight: 28
                        padding: 0
                        Accessible.role: Accessible.Button
                        Accessible.name: I18n.t("Desfazer")
                        background: Rectangle {
                            radius: 14
                            color: undoButton.hovered ? Qt.alpha("#ffffff", .16) : Qt.alpha("#ffffff", .08)
                        }
                        contentItem: Item {
                            Row {
                                id: undoButtonRow
                                spacing: 5
                                anchors.centerIn: parent
                                Glyph { text: "undo"; size: 15; color: "#ffffff"; anchors.verticalCenter: parent.verticalCenter }
                                Text {
                                    id: undoLabel
                                    text: I18n.t("Desfazer")
                                    textFormat: Text.PlainText
                                    color: "#ffffff"
                                    font.family: notepad.ui.family
                                    font.pixelSize: 13
                                    font.weight: 600
                                    anchors.verticalCenter: parent.verticalCenter
                                }
                            }
                        }
                        onClicked: notepad.undoDelete()
                    }
                }
            }

            Rectangle {
                id: flashBar
                objectName: "notepad-flash"
                opacity: (notepad.flash.length > 0 && notepad.dialog.length === 0) ? 1 : 0
                visible: opacity > 0.001
                enabled: notepad.flash.length > 0 && notepad.dialog.length === 0
                Behavior on opacity {
                    MotionNumber {
                        prefs: notepad.prefs
                        token: "elementMove"
                        base: 150
                        curveName: "emphasizedDecel"
                    }
                }
                transform: Translate { y: 8 * (1 - flashBar.opacity) }
                anchors.horizontalCenter: parent.horizontalCenter
                anchors.bottom: undoBar.visible ? undoBar.top : statusBar.top
                anchors.bottomMargin: 8
                width: flashText.implicitWidth + 26
                height: notepad.look.compact ? 28 : 32
                radius: 16
                color: notepad.accent
                Text {
                    id: flashText
                    anchors.centerIn: parent
                    text: notepad.flash
                    textFormat: Text.PlainText
                    color: notepad.accentInk
                    font.family: notepad.ui.family
                    font.pixelSize: 12
                    font.weight: 620
                }
            }
        }
    }

    Rectangle {
        id: dialogLayer
        objectName: "notepad-dialog-layer"
        property real dialogPhase: notepad.dialog.length > 0 ? 1 : 0
        Behavior on dialogPhase {
            MotionNumber {
                prefs: notepad.prefs
                token: "elementMove"
                base: notepad.dialog.length > 0 ? 165 : 115
                curveName: notepad.dialog.length > 0 ? "emphasizedDecel" : "emphasizedAccel"
            }
        }
        anchors.fill: parent
        z: 100
        visible: dialogPhase > 0.001
        enabled: notepad.dialog.length > 0
        opacity: dialogPhase
        color: "#9904070d"
        MouseArea { anchors.fill: parent }
        Rectangle {
            id: dialogCard
            objectName: "notepad-confirm"
            anchors.centerIn: parent
            width: Math.min(notepad.panelWidth - 32, 470)
            height: dialogColumn.implicitHeight + (notepad.look.compact ? 32 : 40)
            radius: notepad.sheetCorner + 2
            scale: 0.96 + 0.04 * dialogLayer.dialogPhase
            transform: Translate { y: 8 * (1 - dialogLayer.dialogPhase) }
            color: Qt.alpha(notepad.panelBase, .99)
            border.width: 1
            border.color: notepad.hairline
            Accessible.role: Accessible.Dialog
            Accessible.name: notepad.dialogTitle
            MouseArea { anchors.fill: parent }
            Column {
                id: dialogColumn
                anchors.left: parent.left
                anchors.right: parent.right
                anchors.top: parent.top
                anchors.leftMargin: notepad.look.compact ? 18 : 24
                anchors.rightMargin: notepad.look.compact ? 18 : 24
                anchors.topMargin: notepad.look.compact ? 18 : 22
                spacing: 12
                Row {
                    width: parent.width
                    spacing: 10
                    Rectangle {
                        width: notepad.look.compact ? 34 : 38
                        height: width
                        radius: width / 2
                        color: Qt.alpha(notepad.dangerColor, .14)
                        Glyph {
                            anchors.centerIn: parent
                            text: notepad.dialogIcon
                            size: notepad.look.compact ? 19 : 21
                            color: notepad.dangerColor
                        }
                    }
                    Column {
                        width: parent.width - 52
                        spacing: 3
                        Text {
                            objectName: "notepad-confirm-title"
                            width: parent.width
                            text: notepad.dialogTitle
                            textFormat: Text.PlainText
                            color: notepad.ink
                            font.family: notepad.ui.family
                            font.pixelSize: notepad.look.compact ? 16 : 18
                            font.weight: 680
                            elide: Text.ElideRight
                            maximumLineCount: 1
                        }
                        Text {
                            objectName: "notepad-confirm-detail"
                            width: parent.width
                            text: notepad.dialogDetail
                            textFormat: Text.PlainText
                            color: notepad.faint
                            font.family: notepad.ui.family
                            font.pixelSize: notepad.look.compact ? 12 : 13
                            wrapMode: Text.Wrap
                            lineHeight: 1.12
                        }
                    }
                }
                Row {
                    anchors.right: parent.right
                    spacing: 8
                    PadButton {
                        id: confirmCancel
                        objectName: "notepad-confirm-cancel"
                        text: I18n.t("Cancelar")
                        tone: "neutral"
                        onClicked: notepad.cancelDialog()
                    }
                    PadButton {
                        objectName: "notepad-confirm-accept"
                        text: notepad.dialog === "delete" ? I18n.t("Excluir") : I18n.t("Descartar")
                        tone: "danger"
                        onClicked: notepad.dialogAccept()
                    }
                    PadButton {
                        objectName: "notepad-confirm-save"
                        visible: notepad.dialog === "close" && notepad.check.ok
                        text: I18n.t("Salvar e fechar")
                        tone: "primary"
                        onClicked: notepad.dialogSave()
                    }
                }
            }
        }
    }
}
