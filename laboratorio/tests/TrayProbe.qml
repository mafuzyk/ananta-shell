pragma ComponentBehavior: Bound
import QtQuick
import QtTest
import Quickshell
import Quickshell.Io
import Quickshell.Wayland

// Replaces shell.qml only in a disposable VO-Lab directory.
ShellRoot {
    id: probe
    readonly property bool isolated: Quickshell.env("MAFU_NESTED") === "1" &&
        /^\/tmp\/validar-jay-[\w-]+\/runtime$/.test(Quickshell.env("XDG_RUNTIME_DIR")) &&
        Quickshell.screens.length === 1 && Quickshell.screens[0].name === "VO-Lab"
    readonly property var compositor: ({backend:"jay", role:"managed", identityValid:isolated, canUseJay:isolated})
    property bool blocked: false
    readonly property var guard: ({locked:blocked, secure:false})
    property bool reduceMotion: false
    property bool moved: false
    readonly property var profile: ({motion:!reduceMotion, animationSpeed:50})
    readonly property var theme: ({family:"Noto Sans", symbolFamily:"", panelColor:"#191729",
        ink:"#f4f5fb", accent:"#b9c4ff", accentText:"#1c285d", curve:24})
    property bool testKeys: false
    property bool ownsKeyboard: false
    Timer { id: returnKeys; interval: 75; onTriggered: probe.ownsKeyboard = true }
    TestEvent { id: events }
    PanelWindow {
        id: bar
        visible: probe.isolated
        anchors { top:true; left:true; right:true }
        implicitHeight: 48
        WlrLayershell.namespace: "teste-bandeja"
        WlrLayershell.layer: WlrLayer.Top
        WlrLayershell.keyboardFocus: probe.ownsKeyboard ? WlrKeyboardFocus.Exclusive : WlrKeyboardFocus.None
        TrayStrip {
            id: strip
            anchors.centerIn: parent
            host: probe
            theme: probe.theme
            // A second simultaneous Exclusive request is ignored by Jay.
            onMenuOpenChanged: {
                if (menuOpen) probe.ownsKeyboard = false
                else if (probe.testKeys) returnKeys.restart()
            }
        }
    }
    function find(node:var, key:string):var {
        if (!node?.visible) return null
        if (node.objectName === key) return node
        for (const child of node.children || []) {
            const item = find(child,key)
            if (item) return item
        }
        return null
    }
    readonly property var button: strip.count ? find(strip,"tray-item-0") : null
    function popup(): var {
        return strip.children.find(item => item.item?.menuHandle)?.item
    }
    function surface(menu:var): var {
        return menu?.children.find(item => item.item?.contentItem)?.item
    }
    Connections {
        target: probe.popup() ?? null
        function onRevealChanged(): void {
            if (target.reveal < 1 && target.reveal > 0) probe.moved = true
        }
    }
    IpcHandler {
        enabled: probe.isolated
        target: "bandeja"
        function status(): string {
            const menu = probe.popup()
            const win = probe.surface(menu)
            const actions = probe.find(win?.contentItem, "tray-actions")
            return JSON.stringify({ready: !!probe.button?.entry?.hasMenu && !!probe.button?.entry?.onlyMenu,
                opened: strip.menuOpen, count: menu?.entries.length ?? 0, index: menu?.selected ?? -1,
                moved: probe.moved, settled: menu?.reveal === 1,
                keys: strip.menuKeyboard, focus: !!actions?.Window.active, anchor: !!probe.button?.activeFocus,
                barActive: !!bar.contentItem.Window.active, buttonFocus: !!probe.button?.focus,
                ownsKeyboard: probe.ownsKeyboard, tip: !!strip.children.find(item => item.armed === true),
                layer: !!win?.visible && win.screen?.name === "VO-Lab" && win.width === 1920 && win.height === 1080})
        }
        function action(name:string): bool {
            if (!probe.isolated) return false
            const win = probe.surface(probe.popup())
            if (name === "outside") return !!win && events.mouseClick(win.contentItem, 150, 480, Qt.LeftButton, Qt.NoModifier, 5)
            if (name === "block") { probe.blocked = true; return true }
            const b = probe.button
            if (!b || !b.visible) return false
            if (name === "focus") {
                probe.reduceMotion = true
                probe.moved = false
                probe.testKeys = true
                probe.ownsKeyboard = true
                b.forceActiveFocus(Qt.TabFocusReason)
                return true
            }
            return name === "right" && events.mouseClick(b,b.width/2,b.height/2,Qt.RightButton,Qt.NoModifier,5)
        }
    }
}
