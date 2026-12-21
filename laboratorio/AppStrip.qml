pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Controls as Controls
import Quickshell
import "DockRules.js" as DockRules
import "DockWindows.js" as DockWindows
import "Motion.js" as Motion

// One task model for bottom panels, the vertical dock and the glass dock.
Item {
    id: strip
    objectName: "app-strip"
    required property var host
    required property var theme
    required property string skin
    required property var output
    required property real side
    property bool vertical: false
    property bool populate: true
    readonly property var prefs: host.profile
    readonly property var tools: host.tools
    readonly property var compositor: host?.compositor || null
    readonly property bool hyprland: DockWindows.isHyprland(compositor)
    readonly property var snapshot: hyprland ? (compositor?.snapshot || null) : null
    readonly property var currentWindows: hyprland ? DockWindows.hyprlandWindows(compositor,snapshot) :
        (tools?.windows || [])
    readonly property var activeWindow: hyprland ? DockWindows.activeWindow(currentWindows) : (tools?.active || null)
    readonly property bool focusPermission: hyprland ? DockWindows.hasFocusPermission(compositor) : true
    readonly property bool focusAllowed: hyprland ? DockWindows.canFocus(compositor,tools,host?.guard) : true
    readonly property bool apple: skin === "apple"
    readonly property bool rail: skin === "yaru"
    readonly property bool kde: skin === "breeze"
    readonly property bool metro: skin === "fluent" && prefs.lookId === "system:windows81"
    readonly property var defaults: ({
        breeze:["files","browser","terminal","editor","settings","images"],
        fluent:["files","browser","images","terminal","games","editor","settings"],
        apple:["files","apps","browser","images","agenda","notes","now","wallpaper","calc","editor","terminal","settings"],
        yaru:["browser","files","editor","images","terminal","games","calc","settings"]
    })[skin] || []
    readonly property var pinned: {
        if (!populate) return []
        const refresh = prefs.entries.length
        const keys = prefs.useFavorites ? prefs.slots.slice(0,prefs.count) : defaults
        const base=keys.filter(k => k !== "blank" && k !== "trash")
            .map(k => prefs.resolve(k)).filter(p => !p.missing || prefs.useFavorites)
        return DockRules.withPins(base,prefs.dockPinChanges,key=>prefs.resolve(key))
    }
    DockActions {
        id:actions
        objectName:"strip-actions"
        host:strip.host;theme:strip.theme;edge:strip.prefs.barEdge;output:strip.output;pins:strip.pinned
    }
    readonly property var unpinned: populate && prefs.dockRunning ? strip.currentWindows.filter(w => w &&
        !pinned.some(p=>strip.same(p,w)) && (host.desktopMode || w.appId!=="org.quickshell")) : []
    readonly property var items: {
        if (!populate) return []
        const list = pinned.map(p=>({pin:p, win:null})).concat(unpinned.map(w=>({pin:null,win:w})))
        if (apple) list.push({pin:prefs.resolve("trash"),win:null})
        return list
    }
    readonly property real step: side+(apple?11:rail?13:kde?11:19)
    property int selected: -1
    implicitWidth: vertical ? step : buttons.implicitWidth
    implicitHeight: vertical ? buttons.implicitHeight : step
    function same(pin: var, win: var): bool {
        const appId=pin?.entry?.id || (pin?.id?.startsWith("app:")?pin.id.slice(4):"")
        if (!appId || !win?.appId) return false
        return appId===win.appId || appId===DesktopEntries.heuristicLookup(win.appId)?.id
    }
    ShellTip {
        id: stripTip
        edge: strip.prefs.barEdge
        theme: strip.theme
        host: strip.host
    }
    // ShellTip renders labels as plain text, so DockWindows.tooltip() escaping
    // is no longer needed here.
    function focusHyprland(key:string):string {
        const context = compositor
        if (!hyprland || !context) return "unsupported"
        const epoch = context.generation
        const target = DockWindows.focusTarget(context,key,epoch,tools,host?.guard)
        if (!target.ok) return target.reason
        return context.focusWindow(target.key,target.generation)
    }
    Grid {
        id: buttons
        anchors.centerIn: parent
        columns: strip.vertical ? 1 : Math.max(1,strip.items.length)
        Repeater {
            model: strip.items
            Controls.AbstractButton {
                id: button
                required property int index
                required property var modelData
                readonly property var pin: modelData.pin
                readonly property var siblings: modelData.win ? [modelData.win] : pin ?
                    strip.currentWindows.filter(w=>strip.same(pin,w)) : []
                readonly property var activeWindow: {
                    const current=siblings.find(w=>DockWindows.sameWindow(w,strip.activeWindow))
                    return current || siblings.find(w=>w.activated) || null
                }
                readonly property bool readOnly: strip.hyprland && !strip.focusAllowed
                readonly property int generation: strip.compositor?.generation ?? 0
                readonly property string itemName: {
                    if (modelData?.pin?.id) return "strip-item-"+String(modelData.pin.id)
                    if (modelData?.win?.id) return "strip-item-window-"+String(modelData.win.id)
                    if (modelData?.win) return "strip-item-window-"+index
                    return "strip-item-"+index
                }
                objectName: itemName
                readonly property var windowItem: activeWindow || siblings[0] || null
                readonly property var entry: pin?.entry || (windowItem?.appId ? DesktopEntries.heuristicLookup(windowItem.appId) : null)
                readonly property bool trash: pin?.id === "trash"
                readonly property bool running: strip.prefs.dockRunning && !!windowItem
                readonly property bool lit: running && !!activeWindow
                readonly property bool multiple: siblings.length > 1
                property var requestedWindow: null
                property real launchLift: 0
                property real launchOpacity: 1
                readonly property var launchVec: DockRules.launchVector(strip.prefs.barEdge, 7)
                readonly property var launchMs: DockRules.launchFeedbackMs(strip.prefs?.motion, strip.prefs?.reduceMotion, strip.prefs?.animationSpeed)
                function triggerLaunchFeedback(): void {
                    const ms = launchMs
                    if (ms.hop > 0) {
                        reducedPulse.stop()
                        launchOpacity = 1
                        launchHop.restart()
                    } else {
                        launchHop.stop()
                        launchLift = 0
                        launchOpacity = 0.74
                        reducedPulse.restart()
                    }
                }
                readonly property real extra: trash ? 18 : 0
                readonly property real bump: strip.selected === -1 ? 0 :
                    strip.selected === index ? 1 : Math.abs(strip.selected-index)===1 ? .32 : 0
                width: strip.step + (!strip.vertical ? extra : 0)
                height: strip.step + (strip.vertical ? extra : 0)
                hoverEnabled: true
                Accessible.name: pin?.name || windowItem?.title || entry?.name || I18n.t("Janela")
                Accessible.description: readOnly ? (siblings.length ? I18n.n(siblings.length,"%1 janela","%1 janelas") : I18n.t("Abrir")) :
                    multiple?I18n.t("%1 janelas. Ativar a próxima.", [siblings.length]):windowItem?I18n.t("Ativar janela"):I18n.t("Abrir")
                onGenerationChanged: {
                    cycleWait.stop()
                    requestedWindow=null
                }
                // Rapid successive clicks may precede the focus notification.
                Timer {id:cycleWait;interval:350;onTriggered:button.requestedWindow=null}
                SequentialAnimation {
                    id: launchHop
                    NumberAnimation {
                        target: button; property: "launchLift"
                        from: 0; to: 1
                        duration: button.launchMs.hop
                        easing.type: Easing.BezierSpline
                        easing.bezierCurve: Motion.curve("emphasizedDecel")
                    }
                    NumberAnimation {
                        target: button; property: "launchLift"
                        from: 1; to: 0
                        duration: button.launchMs.settle
                        easing.type: Easing.BezierSpline
                        easing.bezierCurve: Motion.curve("expressiveDefaultSpatial")
                    }
                }
                NumberAnimation {
                    id: reducedPulse
                    target: button; property: "launchOpacity"
                    from: 0.74; to: 1
                    duration: button.launchMs.reducedPulse
                    easing.type: Easing.BezierSpline
                    easing.bezierCurve: Motion.curve("expressiveFastEffects")
                }
                onActiveWindowChanged: if (activeWindow && DockWindows.sameWindow(activeWindow,requestedWindow)) {
                    cycleWait.stop()
                    requestedWindow=null
                }
                onHoveredChanged: {
                    if (hovered) {
                        strip.selected=index
                        stripTip.show(button, button.multiple ? button.Accessible.name + " · " + I18n.n(button.siblings.length, "%1 janela", "%1 janelas") : button.Accessible.name, 400)
                    } else {
                        if (strip.selected===index) strip.selected=-1
                        stripTip.hide(button)
                    }
                }
                onPressed: stripTip.hide(button)
                MouseArea {
                    anchors.fill:parent
                    acceptedButtons:Qt.RightButton
                    onClicked:{
                        stripTip.hide(button)
                        actions.open(button,button.trash ? null : button.pin,button.trash ? null : button.entry)
                    }
                }
                onClicked: {
                    if (!siblings.length) {
                        if (pin) {
                            button.triggerLaunchFeedback()
                            strip.tools.fromTrigger ? strip.tools.fromTrigger(pin.id, strip.output, button) : strip.tools.fromScreen(pin.id, strip.output)
                        }
                        return
                    }
                    if (strip.hyprland && !strip.focusAllowed) {
                        // Read-only indicators still allow opening a pinned app
                        // without focus capability; busy/blocked states do nothing.
                        if (pin && !strip.focusPermission) {
                            button.triggerLaunchFeedback()
                            strip.tools.fromTrigger ? strip.tools.fromTrigger(pin.id, strip.output, button) : strip.tools.fromScreen(pin.id, strip.output)
                        }
                        return
                    }
                    const next=DockWindows.nextWindow(siblings,button.activeWindow,button.requestedWindow)
                    if (!next) return
                    requestedWindow=strip.hyprland ? next.id : next
                    cycleWait.restart()
                    if (strip.hyprland) {
                        const result=strip.focusHyprland(next.id)
                        if (result!=="pending") button.requestedWindow=null
                    } else if (typeof next.activate==="function") next.activate()
                }
                background: Item {
                    Rectangle {
                        visible: button.trash
                        width: strip.vertical?strip.side:1;height:strip.vertical?1:strip.side
                        x:7;y:7;color:"#6685868b"
                    }
                    Rectangle {
                        anchors.centerIn: parent
                        width: strip.step-3;height:width;radius:strip.rail?10:strip.metro?2:5
                        color: strip.apple ? "transparent" : button.lit ?
                            (strip.metro ? Qt.alpha(strip.prefs.darkFor("fluent") ? "#4cc2ff" : "#0067c0", .26) : strip.rail?"#48ffffff":"#bdf6faff") : button.hovered ?
                            (strip.metro ? Qt.alpha(strip.prefs.darkFor("fluent") ? "#4cc2ff" : "#0067c0", .15) : strip.rail?"#25ffffff":"#92ffffff") : "transparent"
                    }
                    Rectangle {
                        id:runningMark
                        objectName: "strip-indicator-"+button.index
                        opacity: button.running ? 1 : 0
                        visible: opacity > 0.001
                        scale: button.running ? 1 : 0.4
                        width: strip.vertical ? (strip.rail?6:4) : button.lit && !strip.apple ? 17 : strip.rail ? 6 : 5
                        height: strip.vertical ? (strip.rail?6:13) : strip.rail ? 6 : 4
                        radius: strip.metro ? 0 : 4
                        x: strip.vertical ? 0 : (parent.width-width)/2
                        y: strip.vertical ? (parent.height-height)/2 : parent.height-height+1
                        color: strip.rail ? "#f3732e" : strip.apple ? "#303032" : strip.metro ? (strip.prefs.darkFor("fluent") ? (button.lit ? "#4cc2ff" : "#9fb3c8") : (button.lit ? "#0067c0" : "#5c6d80")) : button.lit?"#1675d6":"#7c8186"
                        Behavior on opacity {
                            MotionNumber { prefs: strip.prefs; token: "elementMove"; base: 160; curveName: "expressiveFastEffects" }
                        }
                        Behavior on scale {
                            MotionNumber { prefs: strip.prefs; token: "elementMove"; base: 160; curveName: "expressiveFastEffects" }
                        }
                        Behavior on width {
                            MotionNumber { prefs: strip.prefs; token: "elementMove"; base: 120; curveName: "standardDecel" }
                        }
                        Behavior on height {
                            MotionNumber { prefs: strip.prefs; token: "elementMove"; base: 120; curveName: "standardDecel" }
                        }
                        Behavior on x {
                            MotionNumber { prefs: strip.prefs; token: "elementMove"; base: 175; curveName: "standardDecel" }
                        }
                        Behavior on y {
                            MotionNumber { prefs: strip.prefs; token: "elementMove"; base: 175; curveName: "standardDecel" }
                        }
                        Behavior on color {
                            MotionColor { prefs: strip.prefs; token: "elementMove"; base: 145; curveName: "expressiveFastEffects" }
                        }
                    }
                    Rectangle {
                        objectName: "strip-dot-"+button.index
                        opacity: button.running && button.multiple ? 1 : 0
                        visible: opacity > 0.001
                        scale: button.multiple ? 1 : 0.4
                        width:strip.vertical?runningMark.width:4
                        height:strip.vertical?4:Math.min(4,runningMark.height)
                        radius:strip.metro?0:2;color:runningMark.color
                        x:strip.vertical?runningMark.x:runningMark.x+runningMark.width+2
                        y:strip.vertical?runningMark.y+runningMark.height+2:runningMark.y+(runningMark.height-height)/2
                        Behavior on opacity {
                            MotionNumber { prefs: strip.prefs; token: "elementMove"; base: 160; curveName: "expressiveFastEffects" }
                        }
                        Behavior on scale {
                            MotionNumber { prefs: strip.prefs; token: "elementMove"; base: 160; curveName: "expressiveFastEffects" }
                        }
                        Behavior on x {
                            MotionNumber { prefs: strip.prefs; token: "elementMove"; base: 175; curveName: "standardDecel" }
                        }
                        Behavior on y {
                            MotionNumber { prefs: strip.prefs; token: "elementMove"; base: 175; curveName: "standardDecel" }
                        }
                        Behavior on color {
                            MotionColor { prefs: strip.prefs; token: "elementMove"; base: 145; curveName: "expressiveFastEffects" }
                        }
                    }
                }
                contentItem: Item {
                    id: iconBox
                    opacity: button.launchOpacity
                    transform: Translate {
                        x: button.launchVec.x * button.launchLift
                        y: button.launchVec.y * button.launchLift
                    }
                    Loader {
                        id: pinLogo
                        active:button.pin?.id==="apps" && strip.prefs.launcherIcon!=="auto"
                        width:strip.side;height:width
                        anchors.centerIn:parent
                        scale:button.down?.95:1+button.bump*.135
                        sourceComponent: Rectangle {
                            color: "#e61e202a"; radius: width*.226
                            LauncherIcon {
                                anchors.fill:parent;anchors.margins:Math.round(parent.width*.12)
                                theme:strip.theme;host:strip.host
                            }
                        }
                    }
                    SystemIcon {
                        visible:!pinLogo.active
                        width: strip.side; height: width
                        x: (parent.width-width)/2 + (strip.vertical ? 0 : button.extra/2)
                        y: (parent.height-height)/2 + (strip.vertical ? button.extra/2 : 0) -
                            (strip.apple && !strip.vertical ? 2+4*button.bump : 0)
                        host: strip.host; theme: strip.theme
                        name: button.pin?.id || ""
                        skin: strip.skin; entry: button.entry; appId: button.windowItem?.appId || ""
                        fallback: button.pin?.symbol || "web_asset"
                        scale: button.down ? .95 : strip.apple ? 1 + button.bump*.135 : button.hovered ? 1.045 : 1
                        Behavior on scale {
                            MotionNumber { prefs: strip.prefs; token: "elementMove"; base: 140; curveName: "expressiveFastEffects" }
                        }
                        Behavior on y {
                            MotionNumber { prefs: strip.prefs; token: "elementMove"; base: 145; curveName: "expressiveDefaultSpatial" }
                        }
                    }
                }
            }
        }
    }
}
