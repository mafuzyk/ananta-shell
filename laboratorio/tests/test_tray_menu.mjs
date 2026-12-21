// Static design/accessibility contract for the themed StatusNotifierItem menu.
import test from "node:test"
import assert from "node:assert/strict"
import {readFileSync} from "node:fs"
import {runInNewContext} from "node:vm"

const read = name => readFileSync(new URL("../" + name, import.meta.url), "utf8")
const menu = read("TrayMenu.qml")
const strip = read("TrayStrip.qml")
const layer = read("TrayMenuLayer.qml")

test("Tray right-click uses the themed PopupWindow menu instead of the platform QsMenuAnchor", () => {
    assert.doesNotMatch(strip, /QsMenuAnchor\s*\{/)
    assert.match(strip, /TrayMenu\s*\{/)
    assert.match(strip, /function openMenuFor\(button, fromKey\): void/)
    assert.match(strip, /if \(mouse\.button === Qt\.RightButton && button\.entry\?\.hasMenu\) button\.openMenu\(false\)/)
    assert.match(strip, /button\.openMenu\(true\)/)
    assert.match(menu, /PopupWindow\s*\{/)
    assert.match(menu, /QsMenuOpener\s*\{/)
    assert.doesNotMatch(menu, /grabFocus:\s*true/)
    assert.match(menu, /HyprlandFocusGrab\s*\{[\s\S]*windows: \[window\][\s\S]*onCleared: if \(window\.visible\) root\.dismissed\(false\)/)
    assert.match(menu, /else setSource\("TrayMenuLayer.qml", \{menu: root\}\)/)
    assert.match(layer, /screen: menu\.barWindow\?\.screen/)
    assert.match(layer, /keyboardFocus: WlrKeyboardFocus\.Exclusive/)
    assert.match(layer, /onPressed: layer\.menu\.dismissed\(false\)/)
    assert.match(menu, /parent: surface\.item\?\.contentItem/)
})

test("Tray menu supports separators, check/radio items, icons, disabled rows and submenus", () => {
    for (const token of [
        "modelData.isSeparator", "modelData.buttonType", "modelData.checkState",
        "modelData.hasChildren", "modelData.enabled", "modelData.icon",
        "QsMenuButtonType.CheckBox", "QsMenuButtonType.RadioButton",
        "function push(entry): void", "function back(): void", "function activate(entry, viaKey): void"
    ]) assert.ok(menu.includes(token), token)
    assert.match(menu, /readonly property bool hasCheckable:/)
    assert.match(menu, /readonly property bool hasIcons:/)
    assert.match(menu, /readonly property bool hasSubmenu:/)
    assert.match(menu, /history\.length \? I18n\.t\("Voltar"\)/)
    assert.match(menu, /I18n\.t\("Nenhuma ação disponível\."\)/)
    assert.match(menu, /last\.opener\.destroy\(\)/)
    assert.match(menu, /labelMeasure\.advanceWidth\(item\.text\)/)
    assert.match(menu, /labelMeasure\.advanceWidth\(submenuTitle\)/)
    assert.match(menu, /currentIndex: root\.keyboardMode \? root\.selected : -1/)
})

test("Tray menu keyboard and screen-reader contract", () => {
    for (const key of ["Qt.Key_Up", "Qt.Key_Down", "Qt.Key_Home", "Qt.Key_End",
        "Qt.Key_Return", "Qt.Key_Enter", "Qt.Key_Space", "Qt.Key_Right",
        "Qt.Key_Left", "Qt.Key_Escape"]) assert.ok(menu.includes(key), key)
    assert.match(menu, /Accessible\.role:\s*Accessible\.PopupMenu/)
    assert.match(menu, /Accessible\.role:\s*Accessible\.MenuItem/)
    assert.match(menu, /Accessible\.name:\s*(?:row\.)?labelText/)
    assert.match(menu, /Accessible\.checkable:/)
    assert.match(menu, /Accessible\.checked:\s*(?:row\.)?isChecked/)
    assert.match(menu, /border\.width:\s*row\.activeRow && root\.keyboardMode \? 2 : 0/)
    assert.match(menu, /Accessible\.ignored: sep/)
    assert.match(menu, /Accessible\.onPressAction: if \(root\.history\.length\) root\.back\(\)/)
    assert.match(menu, /label\.truncated && \(root\.keyboardMode \? row\.activeRow : actions\.hoverIndex === row\.index/)
    assert.match(menu, /headLabel\.truncated \|\| subLabel\.truncated/)
    assert.match(menu, /Text\.PlainText \? value : TrayOrder\.escapeTooltip\(value\)/)
    assert.doesNotMatch(strip, /openedMenu/)
    assert.match(strip, /button\.openMenu\(fromKey\)/)
})

test("Tray menu uses shell theme tokens, concentric radii and motion preference", () => {
    for (const token of ["Looks.popupSurface(theme)", "theme?.ink", "theme?.accent", "theme?.accentText",
        "theme.family", "theme.symbolFamily", "theme?.curve"]) assert.ok(menu.includes(token), token)
    assert.match(menu, /outerRadius: Math\.min\(22, Math\.max\(12, Math\.round\(\(theme\?\.curve \|\| 24\) \* 0\.65\)\)\)/)
    assert.match(menu, /innerRadius: Math\.max\(8, outerRadius - 6\)/)
    assert.match(menu, /animated: host\?\.profile\?\.motion !== false && theme\?\.animate !== false/)
    assert.match(menu, /Behavior on color \{\s*enabled: root\.animated\s*MotionColor \{ prefs: root\.host\?\.profile; token: "elementMove"; base: 90; curveName: "expressiveFastEffects" \}/)
    assert.match(menu, /color: root\.accentText/)
    assert.match(menu, /color ink: Looks\.fitAccent\(.*root\.panel, 7\)/)
    assert.doesNotMatch(menu, /row\.enabledItem \? root\.ink : Qt\.alpha/)
    assert.match(menu, /anchors\.leftMargin: 10[\s\S]*anchors\.rightMargin: 10[\s\S]*spacing: 0/)
})

test("Only a keyboard dismissal of a keyboard-opened menu restores the trigger", () => {
    const body = strip.match(/function closeMenu\(restoreFocus: bool\): void \{([\s\S]*?)\n    \}/)[1]
    for (const menuKeyboard of [false, true]) for (const restoreFocus of [false, true]) {
        for (const blocked of [false, true]) {
            const deferred = []
            let focus = 0
            const state = {
                closingMenu:false, menuOpen:true, menuKeyboard, menuBlocked:false,
                menuAnchor:{ visible:true, forceActiveFocus(){ focus++ } }, menuHandle:{},
                Qt:{callLater: fn => deferred.push(fn)}
            }
            runInNewContext("function closeMenu(restoreFocus){" + body + "}", state)
            state.closeMenu(restoreFocus)
            state.closeMenu(true)
            state.menuBlocked = blocked
            deferred.forEach(fn => fn())
            assert.equal(focus, Number(menuKeyboard && restoreFocus && !blocked))
            assert.equal(state.menuHandle, null)
            assert.equal(state.menuAnchor, null)
            assert.equal(state.menuOpen, false)
        }
    }
})
