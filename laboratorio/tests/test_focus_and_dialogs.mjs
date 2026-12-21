// Static contract checks for focus restoration, keyboard navigation,
// layered Esc dismissal and small-screen dialog layouts.
import test from "node:test"
import assert from "node:assert/strict"
import {readFileSync} from "node:fs"

const source = name => readFileSync(new URL("../" + name, import.meta.url), "utf8")
const files = {
    shortcut: source("HyprCustomShortcutDialog.qml"),
    picker: source("ColorPicker.qml"),
    defaultApps: source("HyprDefaultApps.qml"),
    previewCard: source("HyprPreviewCard.qml"),
    compositor: source("CompositorSettings.qml"),
    settingsCompositor: source("SettingsCompositor.qml"),
    settingsBody: source("SettingsBody.qml"),
    settingsWindow: source("SettingsWindow.qml"),
    themeLab: source("ThemeLab.qml"),
    dockMenu: source("DockMenu.qml"),
}
const flat = text => text.replace(/\s+/g, " ")
test('deferred border sync and enabled hover target for missing apps',()=>{
    assert.match(files.compositor,/borderSyncPending/)
    assert.match(files.compositor,/onBorderSyncEligibleChanged/)
    assert.match(files.defaultApps,/openAppHover\.hovered/)
    assert.doesNotMatch(files.defaultApps,/hovered && !enabled/)
})
const forbiddenDarkHex = ["#101013", "#15151d", "#1b1b22", "#202026", "#ffb4af", "#ffbeb3"]

test("custom shortcut dialog clamps size, cancels recording on Esc and focuses the right field", () => {
    const src = files.shortcut
    assert.match(src, /width:\s*Math\.max\(300,\s*Math\.min\(620,\s*\(parent\?\.width \|\| 644\) - 24\)\)/)
    assert.match(src, /height:\s*Math\.max\(320,\s*Math\.min\(556,\s*\(parent\?\.height \|\| 580\) - 24\)\)/)
    assert.match(flat(src), /closePolicy: recording \? Controls\.Popup\.CloseOnPressOutside : \(Controls\.Popup\.CloseOnEscape \| Controls\.Popup\.CloseOnPressOutside\)/)
    assert.match(flat(src), /recording = false captureBtn\.forceActiveFocus\(Qt\.TabFocusReason\)/)
    assert.match(flat(src), /Qt\.callLater\(\(\) => \(editingItem \? nameField : searchField\)\.forceActiveFocus\(Qt\.TabFocusReason\)\)/)
})

test("custom shortcut dialog wraps the pointer composer and scrolls middle content", () => {
    const src = files.shortcut
    assert.match(src, /Flow\s*\{\s*id:\s*composerFlow\s+width:\s*parent\.width\s*spacing:\s*5/)
    assert.match(src, /implicitWidth:\s*Math\.min\(64,\s*Math\.max\(48,\s*Math\.floor\(\(composerFlow\.width - 20\) \/ 4\)\)\)/)
    assert.doesNotMatch(src, /Rectangle\s*\{\s*width:\s*1\s+height:\s*20\s+color:\s*dlg\.rimColor/)
    assert.match(flat(src), /id: middleFlick anchors\.top: header\.bottom anchors\.topMargin: 10 anchors\.bottom: footerRow\.top anchors\.bottomMargin: 8 anchors\.left: parent\.left anchors\.right: parent\.right clip: true boundsBehavior: Flickable\.StopAtBounds contentWidth: width contentHeight: form\.y \+ form\.implicitHeight Controls\.ScrollBar\.vertical: Controls\.ScrollBar \{ policy: Controls\.ScrollBar\.AsNeeded; width: 6 \}/)
    assert.match(flat(src), /id: kindRow y: 0/)
    assert.match(flat(src), /id: listBox .*?height: Math\.max\(84, middleFlick\.height - listBox\.y - form\.implicitHeight - 10\)/)
    assert.match(flat(src), /id: footerRow anchors\.bottom: parent\.bottom anchors\.right: parent\.right/)
})

test("color picker keeps color normalization, clamps size and restores focus", () => {
    const src = files.picker
    assert.match(src, /picker\.accepted\(hex\.text\.toLowerCase\(\)\)/)
    for (const literal of forbiddenDarkHex) assert.equal(src.includes(literal), false, literal)
    assert.match(flat(src), /width:Math\.max\(296,Math\.min\(480,\(parent\?\.width \|\| 504\)-24\)\)/)
    assert.match(flat(src), /height:Math\.max\(320,Math\.min\(468,\(parent\?\.height \|\| 492\)-24\)\)/)
    assert.match(flat(src), /padding:width < 380 \? 14 : 21/)
    assert.match(flat(src), /onOpened:\{ setColor\(selectedColor\) Qt\.callLater\(\(\) => hex\.forceActiveFocus\(Qt\.TabFocusReason\)\) \}/)
})

test("color picker footer, swatches, rainbow and field anchor without overlap", () => {
    const src = files.picker
    assert.match(flat(src), /Flow \{ id:footerRow;x:0;anchors\.bottom:parent\.bottom;width:parent\.width;spacing:8 readonly property bool stacked:width < 368 readonly property int rowHeight:stacked \? 38 : \(parent\.height < 360 \? 40 : 49\)/)
    assert.match(flat(src), /id:swatchBox width:footerRow\.stacked \? 48 : 56;height:footerRow\.rowHeight/)
    assert.match(flat(src), /id:hex width:footerRow\.stacked \? Math\.max\(82,footerRow\.width-swatchBox\.width-footerRow\.spacing\) : Math\.max\(92,footerRow\.width-swatchBox\.width-cancelBtn\.width-chooseBtn\.width-3\*footerRow\.spacing\) height:footerRow\.rowHeight/)
    assert.match(flat(src), /id:cancelBtn .*?width:footerRow\.stacked \? Math\.floor\(\(footerRow\.width-footerRow\.spacing\)\/2\) : Math\.min\(109,Math\.max\(84,Math\.floor\(\(footerRow\.width-196\)\/2\)\)\) height:footerRow\.rowHeight/)
    assert.match(flat(src), /id:chooseBtn .*?width:footerRow\.stacked \? footerRow\.width-cancelBtn\.width-footerRow\.spacing : Math\.min\(124,Math\.max\(92,Math\.floor\(\(footerRow\.width-176\)\/2\)\)\) height:footerRow\.rowHeight/)
    assert.match(flat(src), /id:swatchRow;anchors\.bottom:footerRow\.top;anchors\.bottomMargin:9;width:parent\.width;spacing:width < 320 \? 5 : 9/)
    assert.match(flat(src), /width:Math\.max\(16,Math\.floor\(\(swatchRow\.width-7\*swatchRow\.spacing\)\/8\)\);height:footerRow\.stacked \? 32 : 42/)
    assert.match(flat(src), /id:rainbow;anchors\.bottom:swatchRow\.top;anchors\.bottomMargin:9;width:parent\.width;height:footerRow\.stacked \? 34 : 40/)
    assert.match(flat(src), /id:field;x:0;width:parent\.width;radius:18 anchors\.top:parent\.top;anchors\.topMargin:48 anchors\.bottom:rainbow\.top;anchors\.bottomMargin:9/)
    assert.doesNotMatch(src, /height:Math\.max\(110/)
    assert.doesNotMatch(src, /y:rainbow\.y\+49/)

    // Numeric layout-fit verification across narrow and wide popup sizes
    for (const popupW of [296, 320, 360, 396, 410, 480]) {
        const pad = popupW < 380 ? 14 : 21
        const contentW = popupW - 2 * pad
        const swGap = contentW < 320 ? 5 : 9
        const toneW = Math.max(16, Math.floor((contentW - 7 * swGap) / 8))
        assert.ok(8 * toneW + 7 * swGap <= contentW, `swatches fit at popupW=${popupW}`)
        const stacked = contentW < 368
        const sp = 8
        const swatchBoxW = stacked ? 48 : 56
        const cancelW = stacked ? Math.floor((contentW - sp) / 2) : Math.min(109, Math.max(84, Math.floor((contentW - 196) / 2)))
        const chooseW = stacked ? contentW - cancelW - sp : Math.min(124, Math.max(92, Math.floor((contentW - 176) / 2)))
        const hexW = stacked ? Math.max(82, contentW - swatchBoxW - sp) : Math.max(92, contentW - swatchBoxW - cancelW - chooseW - 3 * sp)
        if (stacked) {
            assert.ok(swatchBoxW + sp + hexW <= contentW, `stacked row 1 fits at popupW=${popupW}`)
            assert.ok(cancelW + sp + chooseW <= contentW, `stacked row 2 fits at popupW=${popupW}`)
        } else {
            assert.ok(swatchBoxW + hexW + cancelW + chooseW + 3 * sp <= contentW, `single row fits at popupW=${popupW}`)
        }
        const footerH = stacked ? 38 * 2 + sp : 49
        const rainbowH = stacked ? 34 : 40
        const swatchH = stacked ? 32 : 42
        const minContentH = 320 - 2 * pad
        const fieldH = minContentH - 48 - 9 - rainbowH - 9 - swatchH - 9 - footerH
        assert.ok(fieldH >= 50, `field keeps usable height (${fieldH}px) at popupW=${popupW}, height=320`)
    }
})

test("default apps picker clamps size, restores return focus and marks pickingApp", () => {
    const src = files.defaultApps
    assert.match(src, /property Item returnFocus: null/)
    assert.match(src, /readonly property bool pickerOpen: picker\.visible/)
    assert.match(src, /readonly property bool searchInteracting: searchInput\.activeFocus \|\| !!searchInput\.text/)
    assert.match(src, /function closePicker\(\): void \{ if \(picker\.visible\) picker\.close\(\) \}/)
    assert.match(src, /function clearSearch\(\): void \{ searchInput\.text = ""; root\.query = ""; root\.forceActiveFocus\(\) \}/)
    assert.match(flat(src), /onTextChanged: root\.query = text Keys\.onEscapePressed: root\.clearSearch\(\)/)
    assert.match(flat(src), /root\.returnFocus = root\.Window\.window\?\.activeFocusItem \?\? null/)
    assert.match(flat(src), /onVisibleChanged: if \(root\.editor && "pickingApp" in root\.editor\) root\.editor\.pickingApp = visible/)
    assert.match(flat(src), /onClosed: \{ const target = root\.returnFocus root\.returnFocus = null if \(target\?\.visible && target\.enabled\) Qt\.callLater\(\(\) => target\.forceActiveFocus\(Qt\.TabFocusReason\)\) \}/)
    assert.match(flat(src), /closePolicy: pickerSearch\.text \? Controls\.Popup\.CloseOnPressOutside : \(Controls\.Popup\.CloseOnEscape \| Controls\.Popup\.CloseOnPressOutside\)/)
    assert.match(flat(src), /Keys\.onEscapePressed: event => \{ if \(text\) \{ text = ""; event\.accepted = true \} else \{ picker\.close\(\); event\.accepted = true \} \}/)
    assert.match(src, /width:\s*Math\.max\(280,\s*Math\.min\(480,\s*\(parent\?\.width \|\| 504\) - 24\)\)/)
    assert.match(src, /height:\s*Math\.max\(260,\s*Math\.min\(470,\s*\(parent\?\.height \|\| 494\) - 24\)\)/)
    assert.match(flat(src), /ListView \{ anchors\.top: pSearchWrap\.bottom anchors\.topMargin: 8 anchors\.bottom: pFooter\.top anchors\.bottomMargin: 8/)
    assert.match(flat(src), /id: pFooter anchors\.bottom: parent\.bottom anchors\.right: parent\.right/)
    assert.match(flat(src), /width: Math\.max\(60, parent\.width - xdgBtn\.width - 8\)/)
    assert.match(flat(src), /Component\.onDestruction: if \(editor && "pickingApp" in editor && picker\.visible\) editor\.pickingApp = false/)
})

test("compositor settings wires pickingApp, return focus and layered Esc", () => {
    const src = files.compositor
    for (const literal of forbiddenDarkHex) assert.equal(src.includes(literal), false, literal)
    assert.match(src, /property bool pickingApp: false/)
    assert.match(src, /property Item returnFocus: null/)
    assert.match(src, /readonly property bool recordingKey: record\.visible \|\| confirmDisplay\.visible \|\| customDialog\.visible \|\| pickingApp/)
    assert.match(flat(src), /HyprDefaultApps \{ id: studioDefaultApps visible: panel\.isAppsGroup/)
    assert.match(src, /readonly property bool searchInteracting: isAppsGroup \? studioDefaultApps\.searchInteracting : \(studioSearch\.activeFocus \|\| !!studioSearch\.text\)/)
    assert.match(flat(src), /function clearSearch\(\): void \{ if \(isAppsGroup\) studioDefaultApps\.clearSearch\(\) else \{ studioSearch\.text = ""; query = ""; panel\.forceActiveFocus\(\) \} \}/)
    assert.match(flat(src), /function captureReturnFocus\(\): void \{ returnFocus = panel\.Window\.window\?\.activeFocusItem \?\? null \}/)
    assert.match(flat(src), /function restoreReturnFocus\(\): void \{ const target = returnFocus returnFocus = null if \(panel\.visible && panel\.theme\.model\.expanded && target\?\.visible && target\.enabled\) Qt\.callLater\(\(\) => target\.forceActiveFocus\(Qt\.TabFocusReason\)\) \}/)
    assert.ok((src.match(/captureReturnFocus\(\)/g) || []).length >= 4)
    assert.match(flat(src), /function pickColor\(f:var\):void \{ if \(!ready \|\| !f \|\| !picker\.parent\) return captureReturnFocus\(\)/)
    assert.match(flat(src), /function recordFor\(f: var\): void \{ if \(!ready \|\| !f \|\| !record\.parent\) return captureReturnFocus\(\)/)
    assert.match(flat(src), /function openCustomShortcutDialog\(existingItem: var\): void \{ if \(!ready \|\| !hyprland \|\| !customDialog\.parent\) return captureReturnFocus\(\)/)
    assert.match(flat(src), /onClosed: \{ panel\.colorField=null; panel\.restoreReturnFocus\(\) \}/)
    assert.match(flat(src), /onClosed: \{ freshOpen = true; panel\.shortcut = null; panel\.pendingMeta = ""; panel\.heldKeys = \[\]; panel\.restoreReturnFocus\(\) \}/)
    assert.match(flat(src), /onSaved: item => panel\.saveCustomShortcut\(item\) onClosed: panel\.restoreReturnFocus\(\)/)
    assert.match(flat(src), /studioDefaultApps\.closePicker\(\) pickingApp = false/)
    assert.match(src, /onAccepted:result=>\{if\(panel\.colorField\) panel\.change\(panel\.colorField\.id,String\(result\)\.slice\(-7\)\.toLowerCase\(\),true\)\}/)
    assert.match(flat(src), /onTextChanged: if \(panel\.query !== text\) \{ panel\.query = text; list\.contentY = 0 \} Keys\.onEscapePressed: panel\.clearSearch\(\)/)
})

test("compositor confirm and record popups fit short screens reliably", () => {
    const src = files.compositor
    assert.match(flat(src), /height:Math\.min\(Math\.max\(172,confirmBody\.implicitHeight\+40\),\(parent\?\.height \|\| 220\)-24\)/)
    assert.match(flat(src), /contentItem:Column \{ id: confirmBody/)
    assert.match(flat(src), /id:keepBtn;objectName:"display-keep"/)
    assert.match(src, /objectName:"display-revert"/)
    assert.match(flat(src), /onOpened: keepBtn\.forceActiveFocus\(Qt\.TabFocusReason\)/)
    assert.match(flat(src), /closePolicy: Controls\.Popup\.CloseOnPressOutside onOpened: grab\.forceActiveFocus\(\)/)
    assert.match(src, /width:\s*Math\.max\(300,\s*Math\.min\(588,\s*\(parent\?\.width \|\| 612\) - 24\)\)/)
    assert.match(src, /height:\s*Math\.max\(280,\s*Math\.min\(455,\s*\(parent\?\.height \|\| 479\) - 24\)\)/)
    assert.match(flat(src), /id: recordHeader anchors\.top: parent\.top anchors\.left: parent\.left anchors\.right: parent\.right height: implicitHeight/)
    assert.match(flat(src), /id: recordFooter anchors\.bottom: parent\.bottom anchors\.horizontalCenter: parent\.horizontalCenter/)
    assert.match(flat(src), /anchors\.top: recordHeader\.bottom anchors\.topMargin: 8 anchors\.bottom: recordFooter\.top anchors\.bottomMargin: 10 anchors\.left: parent\.left anchors\.right: parent\.right clip: true boundsBehavior: Flickable\.StopAtBounds contentWidth: width contentHeight: keyPad\.implicitHeight/)
    assert.match(flat(src), /id: keyPad y: 0; width: parent\.width; spacing: 10/)
})

test("settings wrapper restores focus and dismisses interactive compositor input first", () => {
    assert.match(flat(files.settingsCompositor), /HyprDefaultApps \{ id: defaultAppsView visible: page\.appsPage/)
    assert.match(files.settingsCompositor, /readonly property bool interacting: appsPage \? defaultAppsView\.searchInteracting : \(searchInput\.activeFocus \|\| !!searchInput\.text\)/)
    assert.match(flat(files.settingsCompositor), /function cancelInput\(\): void \{ if \(appsPage\) defaultAppsView\.clearSearch\(\) else \{ searchInput\.text = ""; page\.editor\.query = ""; page\.forceActiveFocus\(\) \} \}/)
    assert.match(flat(files.settingsCompositor), /Keys\.onEscapePressed: page\.cancelInput\(\)/)
    assert.match(files.settingsBody, /readonly property var compositorPageItem: compositorView\.item/)
    assert.match(files.settingsWindow, /readonly property bool interacting: .*?!!body\.compositorPageItem\?\.interacting/)
    assert.match(flat(files.settingsWindow), /else if \(body\.compositorPageItem\?\.interacting\) body\.compositorPageItem\.cancelInput\(\) else if \(body\.collection\?\.editing\)/)
    assert.match(flat(files.settingsWindow), /enabled:view\.keysEnabled && \(sidebar\.interacting \|\| !!body\.tuningPage\?\.filterPending \|\| !!body\.compositorPageItem\?\.interacting\) sequence:"Esc"/)
})

test("studio Hyprland clears search on Esc before closing the editor", () => {
    const src = files.themeLab
    assert.match(flat(src), /readonly property bool editingLook: .*?\|\| \(!themed && page === "hyprland" && !!hyprEditor\.item\?\.searchInteracting\)/)
    assert.match(flat(src), /Shortcut \{ enabled: !ui\.themed && ui\.page === "hyprland" && ui\.model\.expanded && !ui\.model\.folderDialog && !ui\.model\.tools\.page && !ui\.model\.tools\.recording && !!hyprEditor\.item\?\.searchInteracting sequence: "Esc" onActivated: hyprEditor\.item\.clearSearch\(\) \}/)
})

test("dock menu Esc is layered and the app picker list stays inside the screen", () => {
    const src = files.dockMenu
    assert.match(flat(src), /function handleEscape\(\): void \{ if \(popup\.picking\) \{ if \(search\.text\) search\.clear\(\) else \{ popup\.picking = false; card\.forceActiveFocus\(\) \} \} else actions\.close\(\) \}/)
    assert.match(flat(src), /focus:true Keys\.onEscapePressed:popup\.handleEscape\(\)/)
    assert.match(flat(src), /onAccepted:if \(apps\.currentItem\) actions\.change\(apps\.currentItem\.modelData,true\) Keys\.onEscapePressed:popup\.handleEscape\(\)/)
    assert.match(flat(src), /width:card\.width-12;height:Math\.max\(39,Math\.min\(273,Math\.max\(39,popup\.height-116\),Math\.max\(1,count\)\*39\)\)/)
})

test("default apps, preview card and shortcut dialog center contentItem, reserve icons and avoid duplicate CTAs", () => {
    assert.match(flat(files.defaultApps), /contentItem: Item \{ Row \{ id: btnRow anchors\.centerIn: parent/)
    assert.match(flat(files.previewCard), /contentItem: Item \{ Row \{ id: cbRow anchors\.centerIn: parent/)
    assert.match(flat(files.shortcut), /contentItem: Item \{ Row \{ id: abRow anchors\.centerIn: parent/)

    // H2 button states: no hover highlight when disabled and focus-only ring
    for (const src of [files.defaultApps, files.previewCard, files.shortcut]) {
        assert.match(flat(src), /padding: 0 opacity: enabled \? 1 : 0\.42/)
    }
    assert.match(flat(files.defaultApps), /opacity: btn\.enabled && btn\.hovered \? 0\.08 : 0/)
    assert.match(flat(files.defaultApps), /border\.width: btn\.visualFocus \? 2 : 0 border\.color: root\.inkColor/)
    assert.match(flat(files.previewCard), /opacity: cb\.enabled && cb\.hovered \? 0\.08 : 0/)
    assert.match(flat(files.previewCard), /border\.width: cb\.visualFocus \? 2 : 0 border\.color: card\.inkColor/)
    assert.match(flat(files.shortcut), /opacity: ab\.enabled && ab\.hovered \? 0\.08 : 0/)
    assert.match(flat(files.shortcut), /border\.width: ab\.visualFocus \? 2 : 0 border\.color: dlg\.inkColor/)

    // M2 reserved icon containers
    assert.match(flat(files.defaultApps), /Item \{ width: 24 height: 24 anchors\.verticalCenter: parent\.verticalCenter Image \{ id: appRowIcon anchors\.fill: parent visible: !!appRow\.modelData\.entry\?\.icon && status === Image\.Ready/)
    assert.match(flat(files.defaultApps), /text: root\.activeCategoryObj\?\.glyph \|\| "apps" size: 18 color: root\.mutedColor/)
    assert.match(flat(files.defaultApps), /Item \{ width: 20 height: 20 anchors\.verticalCenter: parent\.verticalCenter Sym \{ anchors\.centerIn: parent visible: appRow\.active text: "check_circle" size: 18 \} \}/)
    assert.match(flat(files.defaultApps), /width: Math\.max\(80, appRow\.width - 84\)/)
    assert.match(flat(files.shortcut), /Item \{ width: 20 height: 20 anchors\.verticalCenter: parent\.verticalCenter Image \{ id: optImg anchors\.fill: parent visible: !!opt\.modelData\.iconName && status === Image\.Ready/)
    assert.match(flat(files.shortcut), /text: opt\.modelData\.glyph \|\| "apps" size: 17 color: opt\.selected \? dlg\.accentColor : dlg\.mutedColor/)
    assert.match(flat(files.shortcut), /Item \{ width: 20 height: 20 anchors\.verticalCenter: parent\.verticalCenter Sym \{ anchors\.centerIn: parent visible: opt\.selected text: "check_circle" size: 18 \} \}/)
    assert.match(flat(files.shortcut), /width: Math\.max\(80, opt\.width - 78\)/)

    // M3 preview card no longer duplicates the toolbar's shortcut CTA
    assert.equal(files.previewCard.includes("Novo atalho"), false)
    assert.match(flat(files.previewCard), /text: I18n\.t\("Salvo automaticamente neste computador"\)/)

    // M6 default apps empty states
    assert.match(flat(files.defaultApps), /visible: root\.filteredCategories\.length === 0/)
    assert.match(flat(files.defaultApps), /text: I18n\.t\("Nenhuma categoria encontrada"\)/)
    assert.match(flat(files.defaultApps), /visible: root\.pickerApps\.length === 0/)
    assert.match(flat(files.defaultApps), /text: I18n\.t\("Nenhum aplicativo encontrado"\)/)
    assert.equal((flat(files.defaultApps).match(/I18n\.t\("Limpar busca"\)/g) || []).length, 2)
    assert.match(flat(files.defaultApps), /onClicked: root\.clearSearch\(\)/)
    assert.match(flat(files.defaultApps), /onClicked: pickerSearch\.text = ""/)

    // M5 missing app state keeps Alterar active while explaining open_in_new
    assert.match(flat(files.defaultApps), /hint: row\.resolved\?\.entry \? I18n\.t\("Abrir aplicativo"\) : I18n\.t\("Aplicativo configurado ausente"\)/)
    assert.match(flat(files.defaultApps), /Controls\.ToolTip\.visible: !openAppBtn.enabled && openAppHover.hovered Controls\.ToolTip\.delay: 400 Controls\.ToolTip\.text: I18n\.t\("Aplicativo configurado ausente"\)/)
})

test("preview card renders independent focus rings, matugen borders and modal scrims", () => {
    const src = files.previewCard
    assert.ok((flat(src).match(/Looks\.fitAccent\(card\.accentColor, card\.stageBg, 3\.0\)/g) || []).length >= 3)
    assert.ok((flat(src).match(/visible: parent\.visualFocus anchors\.fill: parent anchors\.margins: -3/g) || []).length >= 3)
    assert.match(flat(src), /radius: card\.skin\.metro \? 5 : 12/)
    assert.match(flat(src), /radius: width \/ 2/)
    assert.match(flat(src), /radius: Math\.min\(31, \(card\.v\.decoration_rounding \|\| 0\) \* \(card\.compact \? 0\.45 : 0\.68\) \+ 3\)/)
    assert.match(flat(src), /border\.width: Math\.min\(6, card\.v\.theme_border_width \?\? 2\)/)
    assert.doesNotMatch(flat(src), /Math\.max\(tileBtn\.visualFocus \? 2 : 0/)
    assert.match(flat(src), /card\.prefs\?\.setup\?\.hyprMatugenBorders === true \? \(tileBtn\.focused \? card\.accentColor : card\.mutedColor\)/)
    assert.match(flat(src), /border\.width: compact \? 1 : 0/)

    assert.match(flat(files.defaultApps), /Controls\.Overlay\.modal: Rectangle \{ color: Qt\.alpha\(root\.isLight \? "#101218" : "#050609", root\.isLight \? 0\.30 : 0\.58\) \}/)
    assert.match(flat(files.shortcut), /Controls\.Overlay\.modal: Rectangle \{ color: Qt\.alpha\(dlg\.isLight \? "#101218" : "#050609", dlg\.isLight \? 0\.30 : 0\.58\) \}/)
})

test("edited QML files avoid forbidden dark hex literals", () => {
    for (const name of ["defaultApps", "previewCard", "shortcut"]) {
        for (const literal of ["#ffb4aa", "#ffb4ab", "#ffc9c2"]) {
            assert.equal(files[name].toLowerCase().includes(literal), false, `${name}: ${literal}`)
        }
    }
})
