// Static contract checks for shell window transitions, directional tabs,
// interruptible built-in app motion, dialogs, menus and tooltips.
import test from "node:test"
import assert from "node:assert/strict"
import {readFileSync} from "node:fs"

const source = name => readFileSync(new URL("../" + name, import.meta.url), "utf8")
const between = (text, start, end) => {
    const from = text.indexOf(start)
    assert.notEqual(from, -1, "missing " + start)
    const to = end ? text.indexOf(end, from + start.length) : text.length
    assert.notEqual(to, -1, "missing " + end)
    return text.slice(from, to)
}
const count = (text, needle) => text.split(needle).length - 1

const owned = [
    "shell.qml", "ThemeLab.qml", "SettingsWindow.qml", "SettingsBody.qml", "SettingsSidebar.qml",
    "Notepad.qml", "DeskEditor.qml", "DeskNotes.qml", "TrailGame.qml", "LocalImages.qml",
    "ColorPicker.qml", "HyprCustomShortcutDialog.qml", "CompositorSettings.qml", "DockMenu.qml",
    "TrayMenu.qml", "ShellTip.qml", "LevelOsd.qml"
]

test("shell keeps the settings overlay mounted for exit and releases input immediately", () => {
    const shell = source("shell.qml")
    assert.match(shell, /property real settingsPresence:\s*expanded \? 1 : 0/)
    const presence = between(shell, "Behavior on settingsPresence", "}")
    assert.match(presence, /MotionNumber/)
    assert.match(presence, /prefs:\s*options/)
    assert.match(presence, /token:\s*"elementMove"/)
    assert.match(presence, /base:\s*root\.expanded \? 220 : 150/)
    assert.match(presence, /curveName:\s*root\.expanded \? "emphasizedDecel" : "emphasizedAccel"/)
    assert.match(shell, /\(root\.expanded \|\| root\.folderDialog \|\| root\.settingsPresence > 0\.001\)/)
    assert.match(shell, /color:\s*Qt\.alpha\("#030414",\s*0\.173 \* \(root\.folderDialog \? 1 : root\.settingsPresence\)\)/)
    assert.match(shell, /WlrLayershell\.keyboardFocus:\s*\(root\.expanded \|\| root\.folderDialog\) && !desktop\.page \? WlrKeyboardFocus\.Exclusive : WlrKeyboardFocus\.None/)
    assert.match(shell, /mask:\s*Region \{ item: settingsOverlayMask \}/)
    const mask = between(shell, "id: settingsOverlayMask", "}")
    assert.match(mask, /width:\s*\(root\.expanded \|\| root\.folderDialog\) \? parent\.width : 0/)
    assert.match(mask, /height:\s*\(root\.expanded \|\| root\.folderDialog\) \? parent\.height : 0/)
    assert.match(shell, /visible:\s*root\.desktopMode && root\.displays\.length > 0 && bannerToast\.activeOverlay/)
})

test("ThemeLab keeps settings mounted during exit and animates tabs and save warnings", () => {
    const lab = source("ThemeLab.qml")
    assert.match(lab, /active:\s*ui\.themed && \(ui\.model\.expanded \|\| ui\.model\.settingsPresence > 0\.001\)/)
    assert.match(lab, /property real editorPresence:\s*enabled \? 1 : 0/)
    const board = between(lab, "id: board", "id: content")
    assert.match(board, /Behavior on editorPresence[\s\S]*?MotionNumber[\s\S]*?base:\s*board\.enabled \? 200 : 140/)
    assert.match(board, /readonly property real presentPhase:[\s\S]*?ui\.model\.settingsPresence/)
    assert.match(board, /visible:\s*presentPhase > 0\.001/)
    assert.match(board, /opacity:\s*presentPhase/)
    assert.match(board, /scale:[\s\S]*?\(0\.97 \+ 0\.03 \* presentPhase\)/)
    assert.match(board, /transform:\s*Translate \{ y:\s*12 \* \(1 - board\.presentPhase\) \}/)
    assert.match(lab, /Behavior on scale \{ MotionNumber \{ prefs:ui\.preferences; token:"elementMove"; base:110; curveName:"expressiveFastEffects" \} \}/)

    assert.match(lab, /readonly property var pageOrder:\s*\["looks","colors","bar","menu","lock","alerts","tuning","profiles","languages","session","shellUpdates","hyprland",portableBackend\]/)
    assert.match(lab, /property int tabDir:\s*1/)
    assert.match(lab, /property string prevPage:\s*"colors"/)
    assert.match(lab, /property real tabProgress:\s*1/)
    const tabAnim = between(lab, "id: tabAnim", "}")
    assert.match(tabAnim, /property:\s*"tabProgress"/)
    assert.match(tabAnim, /token:\s*"elementMove"/)
    assert.match(tabAnim, /base:\s*145/)
    assert.match(tabAnim, /curveName:\s*"expressiveFastEffects"/)
    const content = between(lab, "id: content", "id: colorPage")
    assert.match(content, /opacity:\s*0\.84 \+ 0\.16 \* ui\.tabProgress/)
    assert.match(content, /transform:\s*Translate \{ x:\s*ui\.tabDir \* 10 \* \(1 - ui\.tabProgress\) \}/)

    const warning = between(lab, "id:saveWarning", "id:reloadButton")
    assert.match(warning, /property real warningPhase:/)
    assert.match(warning, /Behavior on warningPhase[\s\S]*?MotionNumber[\s\S]*?base:\s*150/)
    assert.match(warning, /visible:\s*warningPhase > 0\.001/)
    assert.match(warning, /opacity:\s*warningPhase/)
    assert.match(warning, /transform:\s*Translate \{ y:\s*10 \* \(1 - saveWarning\.warningPhase\) \}/)
})

test("widget editor keeps a local undo and redo history", () => {
    const widgets = source("DesktopWidgets.qml")
    const editor = source("WidgetEditor.qml")
    assert.match(widgets, /import "EditorHistory\.js" as History/)
    assert.match(widgets, /function undo\(\):void/)
    assert.match(widgets, /function redo\(\):void/)
    assert.match(editor, /Qt\.ControlModifier.*Qt\.Key_Z/)
    assert.match(editor, /layout\.history\.past\.length/)
    assert.match(editor, /layout\.history\.future\.length/)
})

test("bar editor exposes a draft that can reorder, remove and add pins", () => {
    const tools = source("DesktopTools.qml")
    const editor = source("BarEditor.qml")
    assert.match(tools, /contentPage === "bar-editor" \? "BarEditor"/)
    assert.match(editor, /function move\(/)
    assert.match(editor, /function remove\(/)
    assert.match(editor, /function add\(/)
    assert.match(editor, /prefs\.dockOrder = draft/)
    assert.match(editor, /drag\.target: row/)
    assert.match(editor, /editor\.move\(startIndex,target-startIndex\)/)
})

test("appearance editor previews changes and restores the base on cancel", () => {
    const editor = source("AppearanceEditor.qml")
    const looks = source("SettingsLooks.qml")
    assert.match(editor, /function preview\(/)
    assert.match(editor, /function undo\(/)
    assert.match(editor, /function redo\(/)
    assert.match(editor, /function cancel\(/)
    assert.match(editor, /prefs\[key\] = value/)
    assert.match(source("SettingsWindow.qml"), /dialog === "visual"/)
    assert.match(editor, /DesktopWidgets\s*\{/)
    assert.doesNotMatch(editor, /Controls\.(Popup|ComboBox)/)
    assert.match(editor, /presetNames\s*:\s*\[[^\]]*"ananta"[^\]]*"windows81"[^\]]*"material"[^\]]*"apple"[^\]]*"fluent"[^\]]*"breeze"[^\]]*"yaru"/)
    assert.match(editor, /function applyPreset\(/)
    assert.match(editor, /"barStyle"/)
    assert.match(editor, /"launcherMode"/)
    assert.match(editor, /"panelCurve"/)
    assert.match(editor, /"animationSpeed"/)
    assert.match(editor, /Flickable/)
    assert.match(editor, /barScreenGap:\s*prefs\.barScreenGap/)
    assert.match(editor, /barGapBeforeConcave:\s*prefs\.barGapBeforeConcave/)
    assert.match(editor, /function withBarTransition\(/)
    assert.match(editor, /function preview\([\s\S]*?withBarTransition\(history\.current/)
    assert.match(editor, /function applyPreset\([\s\S]*?withBarTransition\(history\.current/)
})

test("appearance editor keeps Material mounted, isolates snapshotLocal and guards widget positions", () => {
    const editor = source("AppearanceEditor.qml")
    const profile = source("DesktopProfile.qml")
    const lab = source("ThemeLab.qml")
    const win = source("SettingsWindow.qml")
    const widgets = source("DesktopWidgets.qml")
    const shell = source("shell.qml")
    const looks = source("SettingsLooks.qml")

    // Material preset must not unmount the editor during live preview.
    assert.match(lab, /readonly property bool themed:\s*\(!!preferences\.visualBase \|\| preferences\.settingsSkin!=="material"\) && !studioMode/)
    assert.match(win, /Loader\s*\{[\s\S]*?active:view\.dialog === "visual"[\s\S]*?sourceComponent:AppearanceEditor/)
    assert.match(win, /function onExpandedChanged\(\):void\s*\{\s*if \(!view\.host\.expanded && visualMode\.active\) view\.dialog=""/)
    assert.match(shell, /readonly property bool settingsDraft:\s*!!options\.visualBase\b/)
    assert.match(looks, /text:I18n\.t\("Editar visualmente"\);enabled:gallery\.prefs\.ready && !gallery\.prefs\.preparing && !gallery\.prefs\.conflicted;onClicked:gallery\.view\.dialog="visual"/)

    // snapshotLocal must keep visualBase values during preview.
    assert.match(profile, /property var visualBase:\s*null/)
    assert.match(profile, /function snapshotLocal\(\):\s*var\s*\{[\s\S]*?,\s*visualBase \|\| \{\}\)/)

    // Esc/cancel restores base and clears visualBase; accept clears visualBase before save; destruction restores if still active.
    assert.match(editor, /Keys\.onEscapePressed:cancel\(\)/)
    assert.match(editor, /Shortcut\s*\{\s*sequence:"Ctrl\+Z";\s*onActivated:editor\.undo\(\)\s*\}/)
    assert.match(editor, /Shortcut\s*\{\s*sequence:"Ctrl\+Shift\+Z";\s*onActivated:editor\.redo\(\)\s*\}/)
    assert.match(editor, /Shortcut\s*\{\s*sequence:"Ctrl\+S";\s*onActivated:editor\.accept\(\)\s*\}/)
    assert.match(editor, /function cancel\(\):void\s*\{[\s\S]*?applyDraft\(base\)[\s\S]*?prefs\.visualBase=null[\s\S]*?view\.dialog=""/)
    assert.match(editor, /function accept\(\):void\s*\{[\s\S]*?prefs\.visualBase=null[\s\S]*?if \(dirty\) prefs\.save\(\)[\s\S]*?view\.dialog=""/)
    assert.match(editor, /Component\.onDestruction:\s*\{[\s\S]*?if \(prefs\?\.visualBase\)[\s\S]*?prefs\.visualBase=null/)
    assert.match(editor, /hint:I18n\.t\("Trocar lado"\);plain:true;onClicked:editor\.onRight=!editor\.onRight/)
    assert.match(editor, /hint:I18n\.t\("Ocultar painel"\);plain:true;onClicked:editor\.inspector=false/)

    // Invalid or non-finite widget positions must never enter draft or persist.
    const editPos = between(widgets, "function editPosition(", "function selectNext(")
    assert.match(editPos, /Number\.isFinite\(px\)/)
    assert.match(editPos, /Number\.isFinite\(py\)/)
    assert.match(editPos, /Number\.isFinite\(zoom\)/)
    assert.match(editPos, /if \(!prefs\.visualBase\) history=History\.record\(history,next\)/)
})

test("welcome screen offers Ananta and Windows 8.1 Revamped with Metro and Ananta previews", () => {
    const scene = source("WelcomeScene.qml")
    const sample = source("WelcomeSample.qml")
    assert.match(scene, /id:"ananta"/)
    assert.match(scene, /system\("windows81"/)
    assert.match(scene, /prefs\.systemLooks\s*\|\|\s*\[\]/)
    assert.match(sample, /styleId\s*===\s*"system:windows81"/)
    assert.match(sample, /styleId\s*===\s*"ananta"/)
    assert.match(sample, /text:\s*I18n\.t\("Iniciar"\)/)
    assert.doesNotMatch(sample, /text:\s*"Start"/)
    assert.match(sample, /Barra Metro embaixo e grade de Live Tiles/)
    assert.match(sample, /visible\s*:\s*screen\.yaru\s*\|\|\s*screen\.apple\s*\|\|\s*screen\.signatureAnanta/)
    assert.match(sample, /screen\.metroTiles/)
    assert.match(sample, /screen\.metro\?2:15/)
})

test("settings window and body animate presence and directional page changes", () => {
    const window = source("SettingsWindow.qml")
    assert.match(window, /property real entry:\s*0/)
    assert.match(window, /Behavior on entry[\s\S]*?MotionNumber[\s\S]*?token:\s*"elementMove"[\s\S]*?base:\s*200[\s\S]*?curveName:\s*"emphasizedDecel"/)
    assert.match(window, /readonly property real present:\s*view\.host\.desktopMode \? \(view\.host\.settingsPresence \?\? view\.entry\) : view\.entry/)
    assert.doesNotMatch(window, /y:\s*move\.frameY\s*\+\s*\(1-view\.entry\)\s*\*\s*11/)
    assert.match(window, /y:\s*move\.frameY\b/)
    assert.match(window, /scale:\s*view\.k\*\(0\.975\+0\.025\*view\.present\)/)
    assert.match(window, /transform:\s*Translate \{ y:\s*12 \* \(1 - view\.present\) \}/)
    assert.match(window, /property int navDirection:\s*1/)
    assert.match(window, /navDirection\s*=\s*reverse \? -1 : 1/)
    assert.match(window, /change\(dest,"",navDirection\)/)

    const body = source("SettingsBody.qml")
    assert.match(body, /property real pagePhase:\s*1/)
    assert.match(body, /opacity:\s*0\.84 \+ 0\.16 \* body\.pagePhase/)
    assert.match(body, /transform:\s*Translate \{ x:\s*body\.view\.navDirection \* 10 \* \(1 - body\.pagePhase\) \}/)
    const enter = between(body, "id:enter", "}")
    assert.match(enter, /token:\s*"elementMove"/)
    assert.match(enter, /base:\s*145/)
    assert.match(enter, /curveName:\s*"expressiveFastEffects"/)

    const sidebar = source("SettingsSidebar.qml")
    assert.match(sidebar, /import "Motion\.js" as Motion/)
    assert.match(sidebar, /highlightMoveDuration:\s*Motion\.ms\(110,\s*nav\.view\.prefs\)/)
})

test("built-in apps follow tools presence and retreat and animate their overlays", () => {
    const notepad = source("Notepad.qml")
    assert.match(notepad, /objectName: "notepad-backdrop"[\s\S]{0,300}opacity: notepad\.tools\.presence/)
    assert.match(notepad, /scale:\s*1 - 0\.025 \* notepad\.tools\.retreat/)
    assert.match(notepad, /transform:\s*Translate \{ y:\s*12 \* notepad\.tools\.retreat \}/)
    const undo = between(notepad, "id: undoBar", "id: flashBar")
    assert.match(undo, /opacity:\s*\(!!notepad\.lastDeleted && notepad\.dialog\.length === 0\) \? 1 : 0/)
    assert.match(undo, /visible:\s*opacity > 0\.001/)
    assert.match(undo, /enabled:\s*!!notepad\.lastDeleted && notepad\.dialog\.length === 0/)
    assert.match(undo, /Behavior on opacity[\s\S]*?MotionNumber[\s\S]*?token:\s*"elementMove"[\s\S]*?base:\s*150[\s\S]*?curveName:\s*"emphasizedDecel"/)
    assert.match(undo, /transform:\s*Translate \{ y:\s*8 \* \(1 - undoBar\.opacity\) \}/)
    const flash = between(notepad, "id: flashBar", "id: dialogLayer")
    assert.match(flash, /visible:\s*opacity > 0\.001/)
    assert.match(flash, /enabled:\s*notepad\.flash\.length > 0 && notepad\.dialog\.length === 0/)
    assert.match(flash, /Behavior on opacity[\s\S]*?MotionNumber[\s\S]*?base:\s*150[\s\S]*?curveName:\s*"emphasizedDecel"/)
    const dialog = between(notepad, "id: dialogLayer")
    assert.match(dialog, /property real dialogPhase:\s*notepad\.dialog\.length > 0 \? 1 : 0/)
    assert.match(dialog, /Behavior on dialogPhase[\s\S]*?base:\s*notepad\.dialog\.length > 0 \? 165 : 115[\s\S]*?curveName:\s*notepad\.dialog\.length > 0 \? "emphasizedDecel" : "emphasizedAccel"/)
    assert.match(dialog, /visible:\s*dialogPhase > 0\.001/)
    assert.match(dialog, /enabled:\s*notepad\.dialog\.length > 0/)
    assert.match(dialog, /opacity:\s*dialogPhase/)
    assert.match(dialog, /scale:\s*0\.96 \+ 0\.04 \* dialogLayer\.dialogPhase/)
    assert.match(dialog, /transform:\s*Translate \{ y:\s*8 \* \(1 - dialogLayer\.dialogPhase\) \}/)

    const desk = source("DeskEditor.qml")
    assert.equal(count(desk, "editor.tools.presence"), 2)
    assert.match(desk, /scale:[\s\S]*?\(1-0\.032\*editor\.tools\.retreat\)/)
    assert.match(desk, /transform:\s*Translate \{ y:\s*12 \* editor\.tools\.retreat \}/)

    const notes = source("DeskNotes.qml")
    assert.match(notes, /id:notepadBtn/)
    assert.match(notes, /doc\.wall\.host\.tools\.fromTrigger \? doc\.wall\.host\.tools\.fromTrigger\("notepad", doc\.wall\.output, notepadBtn\)[\s\S]*?: doc\.wall\.host\.tools\.fromScreen\("notepad", doc\.wall\.output\)/)

    const trail = source("TrailGame.qml")
    assert.match(trail, /scale:\s*overlay\.fit \* \(1 - 0\.03 \* \(root\.tools\?\.retreat \?\? 0\)\)/)
    assert.match(trail, /transform:\s*Translate \{ y:\s*12 \* \(root\.tools\?\.retreat \?\? 0\) \}/)
    assert.match(trail, /property real veilPresence:[\s\S]*?Behavior on veilPresence[\s\S]*?MotionNumber/)
    assert.match(trail, /visible:\s*root\.veilPresence > 0\.001/)
    assert.match(trail, /opacity:\s*root\.veilPresence/)
})

test("dialogs, pickers, menus, tooltips and OSD use interruptible transitions", () => {
    const images = source("LocalImages.qml")
    assert.match(images, /property real reveal:\s*\(prefs\?\.motion === false\) \? 1 : 0/)
    assert.match(images, /Behavior on reveal[\s\S]*?MotionNumber[\s\S]*?base:\s*185[\s\S]*?curveName:\s*"emphasizedDecel"/)
    const completed = between(images, "Component.onCompleted: {", "}")
    assert.match(completed, /root\.reveal = 1/)
    const panel = between(images, "id: panel", "id: header")
    assert.match(panel, /opacity:\s*root\.reveal/)
    assert.match(panel, /scale:\s*0\.97 \+ 0\.03 \* root\.reveal/)
    assert.match(panel, /transform:\s*Translate \{ y:\s*10 \* \(1 - root\.reveal\) \}/)

    for (const [name, prefsPattern] of [
        ["ColorPicker.qml", /prefs:\s*picker\.theme\?\.preferences \|\| picker\.theme\?\.model\?\.profile \|\| null/],
        ["HyprCustomShortcutDialog.qml", /prefs:\s*dlg\.prefs/],
    ]) {
        const src = source(name)
        const enter = between(src, "enter: Transition", "exit: Transition")
        const exit = between(src, "exit: Transition", "\n    function ")
        for (const block of [enter, exit]) {
            assert.doesNotMatch(block, /property: "(scale|opacity)"; from:/)
            assert.match(block, /property:\s*"opacity"/)
            assert.match(block, /property:\s*"scale"/)
            assert.match(block, /token:\s*"elementMove"/)
            assert.match(block, prefsPattern)
        }
        assert.match(enter, /base:\s*165[\s\S]*?curveName:\s*"emphasizedDecel"/)
        assert.match(exit, /base:\s*110[\s\S]*?curveName:\s*"emphasizedAccel"/)
    }
    assert.match(source("ColorPicker.qml"), /picker\.accepted\(hex\.text\.toLowerCase\(\)\)/)

    const compositor = source("CompositorSettings.qml")
    const confirmBlock = between(compositor, "id:confirmDisplay", "ColorPicker {")
    const recordBlock = between(compositor, "id: record", "contentItem: Item {")
    for (const popup of [confirmBlock, recordBlock]) {
        assert.doesNotMatch(popup, /property: "(scale|opacity)"; from:/)
        assert.match(popup, /enter:\s*Transition/)
        assert.match(popup, /exit:\s*Transition/)
        assert.match(popup, /property:\s*"opacity"/)
        assert.match(popup, /property:\s*"scale"/)
        assert.match(popup, /base:\s*165[\s\S]*?curveName:\s*"emphasizedDecel"/)
        assert.match(popup, /base:\s*110[\s\S]*?curveName:\s*"emphasizedAccel"/)
        assert.match(popup, /prefs:\s*panel\.theme\.preferences \|\| panel\.theme\.model\?\.profile \|\| null/)
    }
    assert.match(compositor, /String\(result\)\.slice\(-7\)\.toLowerCase\(\)/)

    const dock = source("DockMenu.qml")
    const card = between(dock, "id:card", "radius:14")
    assert.match(card, /property real reveal:\s*actions\.prefs\.motion \? 0 : 1/)
    assert.match(card, /Behavior on reveal[\s\S]*?base:\s*145[\s\S]*?curveName:\s*"emphasizedDecel"/)
    assert.match(card, /Component\.onCompleted:\s*reveal = 1/)
    assert.match(card, /opacity:\s*reveal/)
    assert.match(card, /scale:\s*0\.96 \+ 0\.04 \* reveal/)
    assert.match(card, /transform:\s*Translate/)
    assert.match(card, /actions\.edge === "left" \? -6 \* \(1 - card\.reveal\)/)
    assert.match(card, /actions\.edge === "top" \? -6 \* \(1 - card\.reveal\)/)

    const tray = source("TrayMenu.qml")
    const enterMenu = between(tray, "id: enterMenu", "}")
    assert.match(enterMenu, /token:\s*"elementMove"/)
    assert.match(enterMenu, /base:\s*135/)
    assert.match(enterMenu, /curveName:\s*"expressiveFastEffects"/)
    assert.equal(count(tray, "MotionColor { prefs: root.host?.profile; token: \"elementMove\"; base: 90; curveName: \"expressiveFastEffects\" }"), 2)
    assert.match(tray, /x:\s*root\.edge === "left" \? -6 \* \(1 - root\.reveal\)/)
    assert.match(tray, /y:\s*root\.edge === "top" \? -6 \* \(1 - root\.reveal\)/)

    const tip = source("ShellTip.qml")
    assert.match(tip, /base:\s*fadeBehavior\.targetValue > 0 \? 135 : 85/)
    const tipAnim = between(tip, "Behavior on fade", "}")
    assert.match(tipAnim, /token:\s*"elementMove"/)
    assert.match(tip, /scale:\s*0\.97 \+ 0\.03 \* root\.fade/)
    assert.match(tip, /transform:\s*Translate/)
    assert.match(tip, /root\.edge === "left" \? -4 \* \(1 - root\.fade\)/)
    assert.match(tip, /root\.edge === "top" \? -4 \* \(1 - root\.fade\)/)

    const osd = source("LevelOsd.qml")
    assert.equal(count(osd, "MotionNumber { prefs: osd.prefs; token: \"elementMove\"; base: LevelReadings.FILL_MS; curveName: \"expressiveFastEffects\" }"), 3)
})

test("dock context menu adds the dock surface screen origin and keeps clamping/placement", () => {
    const shell = source("shell.qml")
    assert.match(shell, /import "DockRules\.js" as DockRules/)
    const win = between(shell, "id:dockWindow", "implicitWidth:")
    assert.match(win, /readonly property bool anchorTop:/)
    assert.match(win, /readonly property bool anchorBottom:/)
    assert.match(win, /readonly property bool anchorLeft:/)
    assert.match(win, /readonly property bool anchorRight:/)
    assert.match(win, /readonly property int marginTop:/)
    assert.match(win, /readonly property int marginBottom:/)
    assert.match(win, /readonly property int marginLeft:/)
    assert.match(win, /readonly property int marginRight:/)
    assert.match(win, /DockRules\.surfaceOrigin\(\{[\s\S]*?anchors:\{[\s\S]*?screenWidth:monitor\.modelData\.width[\s\S]*?screenHeight:monitor\.modelData\.height[\s\S]*?width:dockWindow\.width[\s\S]*?height:dockWindow\.height/)
    assert.match(shell, /screenOrigin:dockWindow\.screenOrigin/)

    const host = source("DockHost.qml")
    assert.match(host, /property var screenOrigin:\s*\(\{x:0,y:0\}\)/)
    assert.match(host, /screenOrigin:dock\.screenOrigin/)
    const appDock = source("AppDock.qml")
    assert.match(appDock, /property var screenOrigin:\s*\(\{x:0,y:0\}\)/)
    assert.match(appDock, /screenOrigin:dock\.screenOrigin/)
    const actions = source("DockActions.qml")
    assert.match(actions, /property var screenOrigin:\s*\(\{x:0,y:0\}\)/)

    const menu = source("DockMenu.qml")
    assert.match(menu, /readonly property real originX:\s*Number\(actions\.screenOrigin\?\.x\)\s*\|\|\s*0/)
    assert.match(menu, /readonly property real originY:\s*Number\(actions\.screenOrigin\?\.y\)\s*\|\|\s*0/)
    const center = between(menu, "readonly property point center:", "readonly property int inset:")
    assert.match(center, /mapToItem\(null,actions\.origin\.width\/2,actions\.origin\.height\/2\)/)
    assert.match(center, /point\.x \+ originX/)
    assert.match(center, /point\.y \+ originY/)
    assert.match(menu, /x:Math\.round\(Math\.max\(8,Math\.min\(popup\.width-width-8,\s*popup\.vertical \? \(actions\.edge==="left" \? popup\.inset : popup\.width-popup\.inset-width\) : popup\.center\.x-width\/2\)\)\)/)
    assert.match(menu, /y:Math\.round\(Math\.max\(8,Math\.min\(popup\.height-height-8,\s*popup\.vertical \? popup\.center\.y-height\/2 : \(actions\.edge==="top" \? popup\.inset : popup\.height-popup\.inset-height\)\)\)/)
})

test("owned QML files have no OutCubic, no new dark error hex and no on-color regressions", () => {
    const allowedHex = {"ThemeLab.qml": 1, "HyprCustomShortcutDialog.qml": 1, "CompositorSettings.qml": 1}
    const allowedOnColor = {"LocalImages.qml": 1, "LevelOsd.qml": 1}
    for (const name of owned) {
        const src = source(name)
        assert.doesNotMatch(src, /Easing\.OutCubic/, name + " still uses Easing.OutCubic")
        for (const hex of ["#ffb4aa", "#ffb4ab", "#ffc9c2"]) {
            const hits = src.toLowerCase().split(hex).length - 1
            const limit = hex === "#ffb4ab" ? (allowedHex[name] || 0) : 0
            assert.ok(hits <= limit, name + " introduces forbidden dark hex " + hex)
        }
        const onColor = src.match(/\bproperty color on[A-Z]/g) || []
        assert.ok(onColor.length <= (allowedOnColor[name] || 0), name + " introduces property color on[A-Z]")
    }
})
