pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls as Controls
import Quickshell
import "DockRules.js" as DockRules
import "DockWindows.js" as DockWindows
import "Looks.js" as Looks
import "Motion.js" as Motion

// One dock surface for every style (cards, glass, rail), all four edges and
// the optional toolbar. All decisions (settings, grouping, scroll window,
// magnification and geometry) live in DockRules.js and are unit tested.
Item {
    id:dock
    objectName:"app-dock"
    required property var host
    property var output: host.output
    required property var theme
    readonly property var prefs:host.profile
    readonly property var tools:host.tools
    readonly property var compositor:host?.compositor || null
    readonly property bool hyprland:DockWindows.isHyprland(compositor)
    readonly property var snapshot:hyprland ? (compositor?.snapshot || null) : null
    readonly property var windows:hyprland ? DockWindows.hyprlandWindows(compositor,snapshot) :
        DockRules.list(tools?.windows || [])
    property var screenOrigin:({x:0,y:0})
    readonly property var activeWindow:hyprland ? DockWindows.activeWindow(windows) : (tools?.active || null)
    readonly property bool focusPermission:hyprland ? DockWindows.hasFocusPermission(compositor) : true
    readonly property bool focusAllowed:hyprland ? DockWindows.canFocus(compositor,tools,host?.guard) : true
    readonly property var setup:prefs && prefs.setup ? prefs.setup : ({})
    readonly property var cfg:DockRules.settings(setup,prefs)
    readonly property string edge:DockRules.edge(prefs.dockSide)
    readonly property bool vertical:DockRules.vertical(edge)
    readonly property bool atTop:edge==="top"
    readonly property string style:prefs.dockStyle==="glass" || prefs.dockStyle==="rail" ? prefs.dockStyle : "cards"
    readonly property bool fullBar:prefs.dockLayout==="bar"
    readonly property bool pinMenu:fullBar && style==="rail"
    readonly property bool ubuntu:style==="rail" && prefs.barTheme==="yaru"
    readonly property string skin:style==="glass" ? "apple" : style==="rail" ? "yaru" : "fluent"
    readonly property bool automatic:prefs.dockMode==="hover"
    readonly property real size:Number(prefs.dockSize ?? 48)>0 ? Number(prefs.dockSize) : 48
    // Preserve the original 10..95 scaling; 96..100 lifts the remaining gap
    // to full opacity instead of clamping everything at 95.
    readonly property real opacityLift:Math.max(0,Math.min(1,(cfg.opacity-95)/5))
    function surfaceAlpha(base:real):real {
        const scaled=Math.max(0,Math.min(1,base))*Math.min(1,Math.max(0,cfg.opacity)/95)
        return Math.min(1,scaled+(1-scaled)*opacityLift)
    }
    property real limit:vertical ? (host.output?.height || 1080) : (host.output?.width || 1080)

    // Scroll, hover and smooth-magnification state.
    property bool surfaceHovered:false
    property int scrollOffset:0
    property bool scrolling:false
    property int hoverIndex:-1
    property int frameHover:-1
    readonly property var pins:DockRules.orderPins(
        DockRules.withPins(basePins,prefs.dockPinChanges,key=>prefs.resolve(key)), prefs.dockOrder)
    readonly property var basePins:{
        const refresh = prefs?.entries?.length ?? 0
        if (style==="cards") return DockRules.pinList(prefs.menu || [])
        const keys = DockRules.stripKeys(prefs,style)
        const resolve = prefs?.resolve
        if (typeof resolve!=="function") return DockRules.pinList(prefs.menu || [])
        const list = []
        for (const key of keys) {
            const pin = resolve(key)
            if (pin && (!pin.missing || prefs.useFavorites===true)) list.push(pin)
        }
        return list
    }
    readonly property var allItems:{
        const lookup = function(id) { return DesktopEntries.heuristicLookup(id) }
        const opts = {
            showRunning:cfg.showRunning,
            session:host?.desktopMode===true,
            active:activeWindow,
            output:output?.name || "",
            onlyScreen:cfg.onlyScreen,
            lookup:lookup,
            launcher:style==="cards",
            menu:style==="rail"
        }
        if (style==="glass" || (pinMenu && ubuntu)) {
            const resolve = prefs?.resolve
            opts.trash = typeof resolve==="function" ? resolve("trash") : {id:"trash",name:I18n.t("Lixeira"),symbol:"delete"}
        }
        return DockRules.buildItems(pins,windows,opts)
    }
    // Give Ubuntu tiles a larger click target without rescaling the artwork.
    readonly property real tilePad:pinMenu && ubuntu ? Math.min(6,cfg.padding) : 0
    readonly property var metrics:({
        total:allItems.length,
        offset:scrollOffset,
        limit:cfg.limit,
        scroll:cfg.scroll,
        available:Math.max(1,limit),
        size:size,
        spacing:cfg.spacing+2*tilePad,
        padding:cfg.padding,
        indicators:cfg.indicators,
        pinEnd:pinMenu,
        magnify:cfg.magnify,
        controls:fullBar ? 48 : 40
    })
    readonly property var frame:fullBar ? DockRules.barFrame(metrics) : DockRules.frame(metrics)
    readonly property var visibleItems:{
        const start = frame.start, count = frame.count
        const items = allItems.slice(start,start+count)
        if (pinMenu) items.push(allItems[allItems.length-1])
        return items
    }
    readonly property int activeLocal:{
        if (!cfg.focusRunning || !cfg.indicators) return -1
        for (let i=0;i<visibleItems.length;++i)
            if (visibleItems[i] && visibleItems[i].active) return i
        return -1
    }
    readonly property int controlSpace:frame.overflow ? (fullBar ? 24 : 18) : 0
    readonly property var geometry:DockRules.layout(Object.assign({},metrics,{
        count:visibleItems.length,
        extent:fullBar ? metrics.available : 0,
        edge:edge,
        hover:frameHover,
        cascade:cfg.cascade,
        fit:frame.fit,
        active:activeLocal,
        lead:controlSpace,
        trail:controlSpace
    }))
    readonly property var visualScales:DockRules.magnification(visibleItems.length,hoverIndex,cfg.magnify,cfg.cascade,pinMenu)
    readonly property real panelWidth:Math.max(1,geometry.panel.width)
    readonly property real panelHeight:Math.max(1,geometry.panel.height)
    readonly property bool canScrollBack:frame.scrollable && frame.before>0
    readonly property bool canScrollForward:frame.scrollable && frame.after>0
    readonly property bool raised:actions.active || !automatic || hovering.hovered || surfaceHovered || closing.running
    readonly property var target:hit
    implicitWidth:Math.ceil(panelWidth)
    implicitHeight:Math.ceil(panelHeight)

    function animMs(ms:var):int {
        return DockRules.motionMs(prefs?.motion,prefs?.reduceMotion,ms,prefs?.animationSpeed)
    }
    function updateClosing():void {
        if (hovering.hovered || surfaceHovered || !visible) closing.stop()
        else if (automatic && raised) closing.restart()
    }
    function hoverItem(index:int):void {
        if (!raised) return
        collapseTimer.stop()
        hoverIndex = index
        frameHover = index
    }
    function leaveItem(index:int):void {
        if (hoverIndex!==index) return
        hoverIndex = -1
        const delay = animMs(240)
        if (delay>0) {
            collapseTimer.interval = delay
            collapseTimer.restart()
        } else frameHover = -1
    }
    function resetHover():void {
        collapseTimer.stop()
        hoverIndex = -1
        frameHover = -1
    }
    function scrollBy(steps:int):void {
        if (!frame.scrollable) return
        const next = DockRules.clampOffset(frame.offset+steps,frame.total,frame.count)
        if (next===frame.offset) return
        scrolling = true
        scrollSettle.restart()
        scrollOffset = next
        resetHover()
    }
    function wheel(angle:var):void {
        scrollBy(DockRules.wheelStep(angle))
    }
    ShellTip {
        id: dockTip
        edge: dock.edge
        theme: dock.theme
        host: dock.host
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
    onRaisedChanged:{
        if (raised) {
            surfaceHovered = surfaceHovering.hovered
            if (hovering.hovered || surfaceHovered) closing.stop()
        } else {
            surfaceHovered = false
            resetHover()
        }
    }
    onVisibleChanged:if (!visible) {
        surfaceHovered = false
        closing.stop()
        scrollSettle.stop()
        scrolling = false
        resetHover()
    }
    onVisibleItemsChanged:if (hoverIndex>=visibleItems.length) resetHover()

    Timer { id:closing; interval:dock.cfg.delay }
    Timer {
        id:collapseTimer; interval:240
        onTriggered:if (dock.hoverIndex<0) dock.frameHover=-1
    }
    Timer {
        id:scrollSettle; interval:160
        onTriggered:dock.scrolling=false
    }

    // The raised surface covers the resting handle together with its buttons,
    // so track hover on the root ancestor and let it hold only an already
    // raised dock. The handle alone reveals the dock while it is collapsed.
    HoverHandler {
        id:surfaceHovering
        onHoveredChanged:{
            if (!dock.raised) return
            dock.surfaceHovered = hovered
            dock.updateClosing()
        }
    }

    // Input region: full panel when raised, a thin handle on the edge at rest.
    Item {
        id:hit
        readonly property real handle:Math.min(5,Math.max(1,Math.min(dock.width,dock.height)))
        width:dock.vertical ? (dock.raised ? dock.width : handle) : dock.width
        height:dock.vertical ? dock.height : (dock.raised ? dock.height : handle)
        x:dock.vertical && dock.edge==="right" ? dock.width-width : 0
        y:!dock.vertical && dock.edge==="bottom" ? dock.height-height : 0
        HoverHandler {
            id:hovering
            onHoveredChanged:dock.updateClosing()
        }
        TapHandler {
            acceptedButtons:Qt.RightButton
            onTapped:dock.tools.fromScreen("customize",dock.output)
        }
        WheelHandler {
            orientation: Qt.Vertical
            acceptedDevices: PointerDevice.Mouse | PointerDevice.TouchPad
            onWheel: event => {
                const delta = event.angleDelta.y || event.pixelDelta.y
                if (!delta) return
                dock.wheel(delta)
                event.accepted = true
            }
        }
        WheelHandler {
            orientation: Qt.Horizontal
            acceptedDevices: PointerDevice.Mouse | PointerDevice.TouchPad
            onWheel: event => {
                const delta = event.angleDelta.x || event.pixelDelta.x
                if (!delta) return
                dock.wheel(delta)
                event.accepted = true
            }
        }
    }

    DockActions {
        id:actions
        objectName:"dock-actions"
        host:dock.host;theme:dock.theme;edge:dock.edge;output:dock.output;pins:dock.pins
        screenOrigin:dock.screenOrigin
    }
    component ShortcutItem:Controls.AbstractButton {
        id:btn
        required property var row
        required property int index
        readonly property var geo:dock.geometry.items[index] || null
        readonly property var app:row ? row.pin : null
        readonly property var win:row ? row.win : null
        readonly property var siblings:row ? row.windows : []
        readonly property var activeWindow:row ? row.active : null
        readonly property bool running:row ? row.running : false
        readonly property bool multiple:row ? row.multiple : false
        readonly property string kind:row ? row.kind : "pin"
        readonly property bool readOnly:dock.hyprland && !dock.focusAllowed
        readonly property int generation:dock.compositor?.generation ?? 0
        readonly property var entry:app?.entry || (win?.appId ? DesktopEntries.heuristicLookup(win.appId) : null)
        readonly property string label:{
            if (kind==="menu") return I18n.t("Mostrar aplicativos")
            return win?.title || app?.name || entry?.name || I18n.t("Aplicativos")
        }
        readonly property string itemName:{
            if (kind==="launcher") return "dock-item-launcher"
            if (kind==="menu") return "dock-item-menu"
            if (row?.key) return "dock-item-"+String(row.key)
            if (kind==="window") return "dock-item-window-"+String(win?.id || win?.appId || index)
            return "dock-item-"+index
        }
        objectName:itemName
        readonly property string logoSource:{
            if (!dock.prefs.colorful) return ""
            if (entry) return dock.host.iconUrl ? dock.host.iconUrl(entry.icon || "") : ""
            if (win?.appId) return dock.host.appIconUrl ? dock.host.appIconUrl(win.appId) : ""
            return ""
        }
        readonly property color activeColor:btn.hovered ? dock.theme.accent : dock.theme.ink
        readonly property real visualScale:dock.visualScales[index] ?? 1
        property var requestedWindow:null
        property real launchLift:0
        property real launchOpacity:1
        readonly property var launchVec:DockRules.launchVector(dock.edge,9)
        readonly property var launchMs:DockRules.launchFeedbackMs(dock.prefs?.motion,dock.prefs?.reduceMotion,dock.prefs?.animationSpeed)
        readonly property real pad:dock.tilePad*dock.frame.fit
        x:geo ? geo.base.x-pad : 0
        y:geo ? geo.base.y-pad : 0
        width:geo ? geo.base.width+2*pad : Math.max(1,dock.geometry.size)
        height:geo ? geo.base.height+2*pad : Math.max(1,dock.geometry.size)
        visible:!!geo
        Behavior on x {
            enabled: dock.raised && dock.prefs.motion && !dock.scrolling && !!btn.geo
            MotionNumber { prefs: dock.prefs; token: "elementMove"; base: 175; curveName: "standardDecel" }
        }
        Behavior on y {
            enabled: dock.raised && dock.prefs.motion && !dock.scrolling && !!btn.geo
            MotionNumber { prefs: dock.prefs; token: "elementMove"; base: 175; curveName: "standardDecel" }
        }
        function triggerLaunchFeedback():void {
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
        hoverEnabled:true
        onHoveredChanged:{
            if (hovered) {
                dock.hoverItem(index)
                if (dock.cfg.tooltips)
                    dockTip.show(btn, btn.multiple ? btn.label + " · " + I18n.n(siblings.length, "%1 janela", "%1 janelas") : btn.label, 380)
            } else {
                dock.leaveItem(index)
                dockTip.hide(btn)
            }
        }
        MouseArea {
            anchors.fill:parent
            acceptedButtons:Qt.RightButton
            onClicked:{
                dockTip.hide(btn)
                actions.open(btn,btn.kind==="pin" ? btn.app : null,btn.kind==="window" ? btn.entry : null)
            }
        }
        Accessible.name:label
        Accessible.description:readOnly ? (siblings.length ? I18n.n(siblings.length,"%1 janela","%1 janelas") : I18n.t("Abrir")) :
            multiple ? I18n.t("%1 janelas. Ativar a próxima.",[siblings.length]) :
            siblings.length ? I18n.t("Ativar janela") : I18n.t("Abrir")
        onPressed:dockTip.hide(btn)
        onGenerationChanged:{
            cycleWait.stop()
            requestedWindow=null
        }
        Timer { id:cycleWait; interval:350; onTriggered:btn.requestedWindow=null }
        SequentialAnimation {
            id:launchHop
            NumberAnimation {
                target:btn;property:"launchLift"
                from:0;to:1
                duration:btn.launchMs.hop
                easing.type:Easing.BezierSpline
                easing.bezierCurve:Motion.curve("emphasizedDecel")
            }
            NumberAnimation {
                target:btn;property:"launchLift"
                from:1;to:0
                duration:btn.launchMs.settle
                easing.type:Easing.BezierSpline
                easing.bezierCurve:Motion.curve("expressiveDefaultSpatial")
            }
        }
        NumberAnimation {
            id:reducedPulse
            target:btn;property:"launchOpacity"
            from:0.74;to:1
            duration:btn.launchMs.reducedPulse
            easing.type:Easing.BezierSpline
            easing.bezierCurve:Motion.curve("expressiveFastEffects")
        }
        onActiveWindowChanged:if (activeWindow && DockWindows.sameWindow(activeWindow,requestedWindow)) {
            cycleWait.stop()
            requestedWindow=null
        }
        background:Item {}
        contentItem:Item {
            Item {
                id:scaler
                anchors.centerIn:parent
                width:dock.geometry.size;height:width
                scale:btn.visualScale*(btn.down ? .94 : 1)
                opacity:btn.launchOpacity
                transform:Translate {
                    x:btn.launchVec.x*btn.launchLift
                    y:btn.launchVec.y*btn.launchLift
                }
                Behavior on scale {
                    MotionNumber { prefs: dock.prefs; token: "elementMove"; base: 140; curveName: "expressiveFastEffects" }
                }
                Rectangle {
                    id:cardRect
                    visible:dock.style==="cards"
                    width:dock.geometry.size*.9375;height:width
                    x:(parent.width-width)/2
                    y:(parent.height-height)/2
                    transform:Translate {
                        y:cardRect.visible && btn.hovered && !dock.vertical ? (dock.atTop ? 4 : -4) : 0
                        Behavior on y {
                            MotionNumber { prefs: dock.prefs; token: "elementMove"; base: 190; curveName: "expressiveDefaultSpatial" }
                        }
                    }
                    radius:dock.prefs.panelCurve==="square" ? 6 : width*.35
                    color:btn.kind==="launcher" ? dock.theme.accent : Qt.alpha(dock.theme.ink,btn.hovered ? .17 : .064)
                    Image {
                        id:logo
                        anchors.centerIn:parent
                        width:parent.width*.77;height:width
                        sourceSize:Qt.size(74,74);fillMode:Image.PreserveAspectFit
                        source:btn.logoSource
                    }
                    Text {
                        visible:logo.status!==Image.Ready
                        anchors.centerIn:parent
                        font.family:dock.theme.symbolFamily;font.pixelSize:parent.width*.58;font.features:({"liga":1})
                        color:btn.kind==="launcher" ? dock.theme.accentText : btn.activeColor
                        text:btn.app?.symbol || (btn.win ? "web_asset" : "apps")
                    }
                }
                Loader {
                    anchors.centerIn:parent
                    width:dock.geometry.size;height:width
                    active:dock.style!=="cards" && btn.kind!=="menu"
                    visible:active
                    sourceComponent:SystemIcon {
                        width:dock.geometry.size;height:width
                        host:dock.host;theme:dock.theme
                        name:btn.app?.id || ""
                        skin:dock.skin;entry:btn.entry;appId:btn.win?.appId || ""
                        fallback:btn.app?.symbol || "web_asset"
                    }
                }
                Loader {
                    anchors.centerIn:parent
                    width:Math.round(dock.geometry.size*.72);height:width
                    active:btn.kind==="menu"
                    visible:active
                    sourceComponent:LauncherIcon {
                        width:Math.round(dock.geometry.size*.72);height:width
                        host:dock.host;theme:dock.theme;skin:"yaru";neutral:"white"
                        ink:dock.prefs.dynamicColors ? dock.theme.dynamicAccent(false) :
                            (dock.prefs.barColors?.accent ?? dock.theme.accent)
                    }
                }
            }
        }
        onClicked:{
            dockTip.hide(btn)
            if (btn.kind==="launcher" || btn.kind==="menu") {
                dock.tools.fromTrigger ? dock.tools.fromTrigger("menu", dock.output, btn) : dock.tools.fromScreen("menu", dock.output)
                return
            }
            if (!siblings.length) {
                btn.triggerLaunchFeedback()
                dock.tools.fromTrigger ? dock.tools.fromTrigger(btn.app?.id || "menu", dock.output, btn) : dock.tools.fromScreen(btn.app?.id || "menu", dock.output)
                return
            }
            if (btn.app && dock.cfg.focusRunning===false) {
                btn.triggerLaunchFeedback()
                dock.tools.fromTrigger ? dock.tools.fromTrigger(btn.app.id, dock.output, btn) : dock.tools.fromScreen(btn.app.id, dock.output)
                return
            }
            if (dock.hyprland && !dock.focusAllowed) {
                // Read-only indicators still allow opening a pinned app when no
                // focus capability exists; temporary busy/blocked states do nothing.
                if (btn.app && !dock.focusPermission) {
                    btn.triggerLaunchFeedback()
                    dock.tools.fromTrigger ? dock.tools.fromTrigger(btn.app.id, dock.output, btn) : dock.tools.fromScreen(btn.app.id, dock.output)
                }
                return
            }
            const next=DockWindows.nextWindow(siblings,btn.activeWindow,btn.requestedWindow)
            if (!next) return
            requestedWindow=dock.hyprland ? next.id : next
            cycleWait.restart()
            if (dock.hyprland) {
                const result=dock.focusHyprland(next.id)
                if (result!=="pending") requestedWindow=null
            } else if (typeof next.activate==="function") next.activate()
        }
    }

    component ScrollButton:Controls.AbstractButton {
        id:scrollBtn
        property string glyph:"chevron_right"
        property string label:""
        width:22*dock.frame.fit;height:width
        hoverEnabled:true
        Accessible.name:label
        onPressed:dockTip.hide(scrollBtn)
        background:Rectangle {
            anchors.fill:parent;radius:width/2
            color:scrollBtn.hovered ? Qt.alpha(dock.theme.ink,.16) : Qt.alpha(dock.theme.panelColor,.62)
        }
        contentItem:Text {
            text:scrollBtn.glyph
            font.family:dock.theme.symbolFamily;font.pixelSize:16*dock.frame.fit;font.features:({"liga":1})
            color:dock.theme.ink;opacity:.84
            horizontalAlignment:Text.AlignHCenter;verticalAlignment:Text.AlignVCenter
        }
    }

    Rectangle {
        id:surface
        objectName:"dock-surface"
        width:dock.panelWidth;height:dock.panelHeight
        x:(parent.width-width)/2
        y:(parent.height-height)/2
        radius:dock.fullBar ? 0 : dock.style==="cards" ? Math.min((dock.theme.curve ?? 16)+4,Math.min(width,height)/2) :
            dock.style==="glass" ? Math.min(26,Math.min(width,height)*.31) : 0
        color:{
            if (!dock.cfg.background) return "transparent"
            if (dock.ubuntu) {
                const bar = Looks.barSurface(dock.prefs,dock.theme)
                return Qt.alpha(bar,dock.surfaceAlpha(bar.a))
            }
            if (dock.style==="rail") return Qt.rgba(.157,.141,.161,dock.surfaceAlpha(.863))
            if (dock.style==="glass") return Qt.rgba(.706,.718,.741,dock.surfaceAlpha(.553))
            return Qt.alpha(dock.theme.panelColor,dock.surfaceAlpha((dock.prefs.panelAlpha ?? 100)/100))
        }
        border.width:!dock.cfg.background ? 0 : dock.style==="cards" ? (dock.prefs.barBorder ? 1 : 0) :
            dock.style==="glass" ? 1 : 0
        border.color:dock.style==="glass" ? Qt.rgba(1,1,1,dock.surfaceAlpha(.533)) :
            Qt.alpha(dock.theme.ink,.19)
        gradient:dock.style==="glass" && dock.cfg.background ? frost : null
        Gradient {
            id:frost
            GradientStop {position:0;color:Qt.rgba(.961,.953,.961,dock.surfaceAlpha(.694))}
            GradientStop {position:1;color:Qt.rgba(.776,.804,.843,dock.surfaceAlpha(.549))}
        }
        transform:Translate {
            x:dock.raised ? 0 : (dock.vertical ? (dock.edge==="left" ? -1 : 1)*dock.width : 0)
            y:dock.raised ? 0 : (!dock.vertical ? (dock.edge==="top" ? -1 : 1)*dock.height : 0)
            Behavior on x {
                MotionNumber { prefs: dock.prefs; token: "elementMove"; base: 180; curveName: "standardDecel" }
            }
            Behavior on y {
                MotionNumber { prefs: dock.prefs; token: "elementMove"; base: 180; curveName: "standardDecel" }
            }
        }
        opacity:dock.raised ? 1 : 0
        enabled:dock.raised
        Behavior on opacity {
            MotionNumber { prefs: dock.prefs; token: "elementMove"; base: 130; curveName: "standardDecel" }
        }
        WheelHandler {
            orientation: Qt.Vertical
            acceptedDevices: PointerDevice.Mouse | PointerDevice.TouchPad
            onWheel: event => {
                const delta = event.angleDelta.y || event.pixelDelta.y
                if (!delta) return
                dock.wheel(delta)
                event.accepted = true
            }
        }
        WheelHandler {
            orientation: Qt.Horizontal
            acceptedDevices: PointerDevice.Mouse | PointerDevice.TouchPad
            onWheel: event => {
                const delta = event.angleDelta.x || event.pixelDelta.x
                if (!delta) return
                dock.wheel(delta)
                event.accepted = true
            }
        }
        MouseArea {anchors.fill:parent}

        Rectangle {
            readonly property int slot:dock.frame.count-1
            readonly property var trash:dock.geometry.items[slot]
            visible:dock.pinMenu && dock.ubuntu && slot>0 && dock.visibleItems[slot]?.kind==="trash" && dock.geometry.spacing>=3
            x:dock.vertical ? (parent.width-width)/2 : (trash?.base.x || 0)-dock.geometry.spacing/2
            y:dock.vertical ? (trash?.base.y || 0)-dock.geometry.spacing/2 : (parent.height-height)/2
            width:dock.vertical ? dock.geometry.size : 1
            height:dock.vertical ? 1 : dock.geometry.size
            color:Qt.alpha(dock.prefs.barColors?.ink || dock.theme.ink,.16)
        }

        Repeater {
            model:dock.visibleItems
            ShortcutItem {
                required property var modelData
                row:modelData
            }
        }

        // Running indicators are drawn above the icons so magnification never hides them.
        Repeater {
            model:dock.visibleItems
            Item {
                id:indicator
                objectName:"dock-indicator-"+index
                required property var modelData
                required property int index
                readonly property var geo:dock.geometry.items[index] || null
                readonly property bool lit:!!modelData && modelData.running && dock.cfg.indicators && !!geo
                readonly property color markColor:modelData && modelData.active && dock.cfg.focusRunning ?
                    dock.theme.accent : dock.theme.secondary
                opacity:indicator.lit ? 1 : 0
                visible:opacity > 0.001
                scale:indicator.lit ? 1 : 0.4
                Behavior on opacity {
                    MotionNumber { prefs: dock.prefs; token: "elementMove"; base: 160; curveName: "expressiveFastEffects" }
                }
                Behavior on scale {
                    MotionNumber { prefs: dock.prefs; token: "elementMove"; base: 160; curveName: "expressiveFastEffects" }
                }
                Rectangle {
                    x:indicator.geo ? indicator.geo.mark.x : 0
                    y:indicator.geo ? indicator.geo.mark.y : 0
                    width:indicator.geo ? indicator.geo.mark.width : 0
                    height:indicator.geo ? indicator.geo.mark.height : 0
                    radius:Math.min(width,height)/2
                    color:indicator.markColor
                    Behavior on x {
                        MotionNumber { prefs: dock.prefs; token: "elementMove"; base: 175; curveName: "standardDecel" }
                    }
                    Behavior on y {
                        MotionNumber { prefs: dock.prefs; token: "elementMove"; base: 175; curveName: "standardDecel" }
                    }
                    Behavior on width {
                        MotionNumber { prefs: dock.prefs; token: "elementMove"; base: 175; curveName: "standardDecel" }
                    }
                    Behavior on height {
                        MotionNumber { prefs: dock.prefs; token: "elementMove"; base: 175; curveName: "standardDecel" }
                    }
                    Behavior on color {
                        MotionColor { prefs: dock.prefs; token: "elementMove"; base: 145; curveName: "expressiveFastEffects" }
                    }
                }
                Rectangle {
                    opacity:(indicator.lit && indicator.modelData?.multiple) ? 1 : 0
                    visible:opacity > 0.001
                    scale:(indicator.modelData?.multiple) ? 1 : 0.4
                    x:indicator.geo ? indicator.geo.dot.x : 0
                    y:indicator.geo ? indicator.geo.dot.y : 0
                    width:indicator.geo ? indicator.geo.dot.width : 0
                    height:indicator.geo ? indicator.geo.dot.height : 0
                    radius:Math.min(width,height)/2
                    color:indicator.markColor
                    Behavior on opacity {
                        MotionNumber { prefs: dock.prefs; token: "elementMove"; base: 160; curveName: "expressiveFastEffects" }
                    }
                    Behavior on scale {
                        MotionNumber { prefs: dock.prefs; token: "elementMove"; base: 160; curveName: "expressiveFastEffects" }
                    }
                    Behavior on x {
                        MotionNumber { prefs: dock.prefs; token: "elementMove"; base: 175; curveName: "standardDecel" }
                    }
                    Behavior on y {
                        MotionNumber { prefs: dock.prefs; token: "elementMove"; base: 175; curveName: "standardDecel" }
                    }
                    Behavior on color {
                        MotionColor { prefs: dock.prefs; token: "elementMove"; base: 145; curveName: "expressiveFastEffects" }
                    }
                }
            }
        }

        ScrollButton {
            visible:dock.canScrollBack
            readonly property real inset:dock.fullBar ? dock.frame.fit : 2
            glyph:dock.vertical ? "expand_less" : "chevron_left"
            label:I18n.t("Itens anteriores")
            x:dock.vertical ? (surface.width-width)/2 : inset
            y:dock.vertical ? inset : (surface.height-height)/2
            onClicked:dock.scrollBy(-1)
        }
        ScrollButton {
            visible:dock.canScrollForward
            readonly property real start:dock.fullBar ? dock.geometry.trailStart+dock.frame.fit :
                (dock.vertical ? surface.height : surface.width)-width-2
            glyph:dock.vertical ? "expand_more" : "chevron_right"
            label:I18n.t("Próximos itens")
            x:dock.vertical ? (surface.width-width)/2 : start
            y:dock.vertical ? start : (surface.height-height)/2
            onClicked:dock.scrollBy(1)
        }
    }
}
