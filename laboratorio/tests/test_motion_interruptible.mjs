// Interruptible overlay contract: reversals clamp, trigger origins follow the
// pointer, keyboard opens stay crisp, and reduced motion disables retargeting.
import test from "node:test"
import assert from "node:assert/strict"
import {readFileSync} from "node:fs"
import {runInNewContext} from "node:vm"

const read = name => readFileSync(new URL("../" + name, import.meta.url), "utf8")
const motionSource = read("Motion.js")
const motion = {}
runInNewContext(motionSource.replace(/^\.pragma library\r?\n/, ""), motion, {filename: "Motion.js"})
const plain = value => JSON.parse(JSON.stringify(value))

const ownedQml = [
    "DesktopTools.qml", "DesktopBar.qml", "SystemBar.qml", "QuickControls.qml",
    "SystemControls.qml", "CalendarFlyout.qml", "Dashboard.qml", "WallpaperPicker.qml",
    "DesktopMenus.qml", "AppBrowser.qml", "ClassicLauncher.qml", "Overview.qml",
    "SystemSearch.qml", "Launcher.qml", "SpaceLauncher.qml", "PowerMenu.qml",
    "SessionExit.qml", "Utilities.qml", "ServicePanel.qml", "WindowSwitcher.qml",
    "SystemSwitcher.qml", "WidgetEditor.qml",
]

function motionBlocks(source) {
    const blocks = []
    const pattern = /\b(MotionNumber|MotionColor)\b/g
    let match
    while ((match = pattern.exec(source))) {
        if (source.slice(Math.max(0, match.index - 12), match.index).includes("import")) continue
        const open = source.indexOf("{", match.index + match[0].length)
        if (open < 0 || open - match.index > 140) continue
        let depth = 0
        let end = -1
        for (let i = open; i < source.length; ++i) {
            if (source[i] === "{") depth++
            else if (source[i] === "}" && --depth === 0) { end = i + 1; break }
        }
        if (end > 0) blocks.push(source.slice(match.index, end))
    }
    return blocks
}

const runToEndTokens = Object.entries(motion.TOKENS)
    .filter(([, spec]) => spec.runToEnd === true)
    .map(([name]) => name)

test("DesktopTools clamps the reversal, retargets mid-flight and clears trigger anchors at rest", () => {
    const tools = read("DesktopTools.qml")
    assert.match(tools, /property var triggerAnchor:\s*\(\{\s*valid:\s*false,\s*x:\s*0,\s*y:\s*0,\s*width:\s*0,\s*height:\s*0,\s*edge:\s*""\s*\}\)/)
    assert.match(tools, /function clearTrigger\(\): void \{[\s\S]*?valid:\s*false/)
    assert.match(tools, /function fromTrigger\(key: string, screen: var, item: Item\): void \{[\s\S]*?item\.mapToItem\(null, 0, 0\)/)
    assert.match(tools, /screen\.width - win\.width/)
    assert.match(tools, /screen\.height - win\.height/)
    assert.match(tools, /triggerAnchor = \(\{ valid: true, x: sx, y: sy, width: item\.width, height: item\.height, edge: prefs\.barEdge \|\| "" \}\)/)
    assert.match(tools, /function fromTrigger[\s\S]*?fromScreen\(key, screen\)/)
    assert.match(tools, /function open\(name: string, pointer: bool\): void \{[\s\S]*?if \(!pointer\) clearTrigger\(\)/)
    assert.match(tools, /name==="windows" \? \.35 : \.16/)
    assert.match(tools, /if \(reversing\) progress = Math\.min\(1, Math\.max\(0, progress\)\)/)
    assert.match(tools, /const duration = switching \? 110 : sizeable \? 210 : flyout \? \(pointerOpen \? 235 : 175\) : 155/)
    assert.match(tools, /glide\.duration = Motion\.retargetMs\(duration, progress, 1, prefs\)/)
    assert.match(tools, /easing\.bezierCurve:\s*Motion\.curve\(to === 0 \? "emphasizedAccel" :\s*\n\s*\(controller\.pointerOpen && controller\.flyout\) \? "expressiveDefaultSpatial" : "emphasizedDecel"\)/)
    assert.match(tools, /onFinished:\s*if \(!controller\.page\) \{ controller\.closing = ""; controller\.clearTrigger\(\) \}/)
    assert.match(tools, /function settle\(\):void \{[\s\S]*?if \(!page\) clearTrigger\(\)/)
    assert.match(tools, /glide\.duration = Motion\.retargetMs\(switching \? 100 : sizeable \? 165 : 140, progress, 0, prefs\)/)
    assert.match(tools, /if \(closing\) \{[\s\S]*?progress = Math\.min\(1, Math\.max\(0, progress\)\)[\s\S]*?glide\.to = 0/)
    assert.match(tools, /if \(!closing\) clearTrigger\(\)/)
    assert.match(tools, /function originFor\(px: real, py: real, pw: real, ph: real, fallback: int\): int \{[\s\S]*?Motion\.triggerVector\(triggerAnchor, \(\{ x: px, y: py, width: pw, height: ph \}\), prefs\.barEdge, 18\)[\s\S]*?case "TopLeft": return Item\.TopLeft[\s\S]*?default: return fallback/)
    assert.match(tools, /function triggerOffsetFor\(px: real, py: real, pw: real, ph: real, maxTravel: real\): var \{[\s\S]*?if \(!pointerOpen \|\| !triggerAnchor\?\.valid\) return \(\{ x: 0, y: 0 \}\)[\s\S]*?return Motion\.triggerVector/)
    assert.match(tools, /"menu","dashboard","wallpaper","windows"[\s\S]*?"notes","zones","layout"/)
    assert.match(tools, /WlrLayershell\.keyboardFocus: controller\.page\?WlrKeyboardFocus\.Exclusive:WlrKeyboardFocus\.None/)
    assert.match(tools, /width:controller\.page\?Math\.max\(0,parent\.width/)
})

test("DesktopMenus and WindowSwitcher drive one interruptible motion path", () => {
    const menus = read("DesktopMenus.qml")
    assert.doesNotMatch(menus, /\bshown\b/)
    assert.doesNotMatch(menus, /elementMoveEnter/)
    assert.doesNotMatch(menus, /\.85/)
    assert.match(menus, /transformOrigin:edgeOrigin/)
    assert.match(menus, /scale:1 - 0\.04 \* popup\.tools\.retreat/)
    assert.match(menus, /opacity:popup\.tools\.presence/)
    assert.match(menus, /Translate \{ y: \(popup\.prefs\.barEdge === "bottom" \? 8 : -8\) \* popup\.tools\.retreat \}/)

    const switcher = read("WindowSwitcher.qml")
    assert.doesNotMatch(switcher, /\bshown\b/)
    assert.doesNotMatch(switcher, /enterScale/)
    assert.doesNotMatch(switcher, /elementMoveEnter|elementMoveFast/)
    assert.doesNotMatch(switcher, /Behavior on opacity/)
    assert.match(switcher, /opacity: switcher\.tools\.presence/)
    assert.match(switcher, /scale: switcher\.scaleFactor \* \(1 - 0\.025 \* switcher\.tools\.retreat\)/)
    assert.match(switcher, /transform: Translate \{ y: 8 \* switcher\.tools\.retreat \}/)
})

test("Owned QML surfaces contain no Easing.OutCubic or alwaysRunToEnd behavior tokens", () => {
    for (const file of ownedQml) {
        const source = read(file)
        assert.doesNotMatch(source, /Easing\.OutCubic/, file)
        const blocks = motionBlocks(source)
        for (const block of blocks) {
            assert.match(block, /token:\s*"elementMove"/, file + ": " + block.slice(0, 120))
            const token = block.match(/token:\s*"([^"]+)"/)
            assert.equal(token?.[1], "elementMove", file + " behavior token")
            for (const name of runToEndTokens) {
                assert.ok(!new RegExp(`token:\\s*"${name}"`).test(block), `${file} uses run-to-end token ${name}`)
            }
        }
    }
})

test("Reduced motion and keyboard-vs-pointer paths stay explicit", () => {
    assert.equal(motion.reduced({motion: false}), true)
    assert.equal(motion.reduced({motion: true}), false)
    assert.equal(motion.retargetMs(220, .9, 1, {motion: false}), 0)
    assert.equal(motion.retargetMs(220, .9, 1, {motion: true}) > 0, true)

    for (const [file, needle] of [
        ["QuickControls.qml", /originFor\(/],
        ["QuickControls.qml", /triggerOffsetFor\([^)]*14\)/],
        ["SystemControls.qml", /originFor\(/],
        ["SystemControls.qml", /triggerOffsetFor\([^)]*14\)/],
        ["CalendarFlyout.qml", /originFor\(/],
        ["CalendarFlyout.qml", /triggerOffsetFor\([^)]*14\)/],
        ["AppBrowser.qml", /originFor\(/],
        ["AppBrowser.qml", /triggerOffsetFor\([^)]*14\)/],
        ["ClassicLauncher.qml", /originFor\(/],
        ["ClassicLauncher.qml", /triggerOffsetFor\([^)]*14\)/],
        ["Overview.qml", /originFor\(/],
        ["Overview.qml", /triggerOffsetFor\([^)]*14\)/],
        ["SystemSearch.qml", /originFor\(/],
        ["SystemSearch.qml", /triggerOffsetFor\([^)]*14\)/],
        ["Launcher.qml", /originFor\(/],
        ["Launcher.qml", /triggerOffsetFor\([^)]*14\)/],
        ["SpaceLauncher.qml", /originFor\(/],
        ["SpaceLauncher.qml", /triggerOffsetFor\([^)]*14\)/],
        ["Dashboard.qml", /originFor\(/],
        ["Dashboard.qml", /triggerOffsetFor\([^)]*14\)/],
        ["WallpaperPicker.qml", /originFor\(/],
        ["WallpaperPicker.qml", /triggerOffsetFor\([^)]*14\)/],
        ["Utilities.qml", /originFor\(/],
        ["Utilities.qml", /triggerOffsetFor\([^)]*14\)/],
    ]) {
        assert.match(read(file), needle, `${file} ${needle}`)
    }

    for (const file of ["ClassicLauncher.qml", "Overview.qml", "SystemSearch.qml", "Launcher.qml", "SpaceLauncher.qml"]) {
        assert.match(read(file), /1\s*-\s*\.?022\s*\*/, file + " keyboard fallback scale")
        assert.match(read(file), /pointerOpen\s*&&\s*[A-Za-z0-9_.]+\.triggerAnchor\.valid/, file + " pointer anchor gate")
    }

    const appBrowser = read("AppBrowser.qml")
    assert.match(appBrowser, /scale: 1 - \(browser\.tools\.pointerOpen \? 0\.032 : 0\.022\) \* browser\.tools\.retreat/)
    assert.match(appBrowser, /\(browser\.tools\.pointerOpen \? 16 : 10\) \* browser\.tools\.retreat/)
    assert.doesNotMatch(appBrowser, /ColorAnimation/)

    const quick = read("QuickControls.qml")
    assert.match(quick, /Binding on displayedDetail\s*\{[\s\S]*?restoreMode: Binding\.RestoreNone/)
    assert.match(quick, /enabled: !!quick\.detail\s+visible: enabled \|\| opacity > 0/)
    assert.match(quick, /active:detailCard\.visible && !!kind/)
    const power = read("PowerMenu.qml")
    assert.match(power, /height:Math\.max\(options\.height, confirmation\.height\)/)
    assert.ok(power.indexOf("text:menu.fallback") > power.indexOf("id:options"))
    assert.ok(power.indexOf("text:menu.fallback") < power.indexOf("id:confirmation"))
    assert.doesNotMatch(quick, /slide\.restart\(\)/)
    assert.match(quick, /Behavior on opacity\s*\{[\s\S]*?MotionNumber \{ prefs: quick\.prefs; token:"elementMove"; base:160; curveName:"expressiveFastEffects" \}/)
    assert.match(quick, /Behavior on shift\s*\{[\s\S]*?MotionNumber \{ prefs: quick\.prefs; token:"elementMove"; base:160; curveName:"expressiveFastEffects" \}/)

    const dashboard = read("Dashboard.qml")
    assert.match(dashboard, /scale:enabled && down \? 0\.97 : 1/)
    assert.match(dashboard, /Motion\.curve\("expressiveEffects"\)/)

    const dashboardMenus = motion.compositorPreset("reduced")
    assert.equal(dashboardMenus.animations.windowsMove.enabled, false)
    assert.deepEqual(plain(motion.compositorPreset("ananta").spring),
        {stiffness: 340, damping: 32, mass: 1.0})
})
