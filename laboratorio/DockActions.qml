pragma ComponentBehavior: Bound
import QtQuick
import "DockRules.js" as DockRules

// One transient menu per dock, shared by pinned shortcuts and running apps.
Loader {
    id: actions
    required property var host
    required property var theme
    required property var pins
    required property string edge
    required property var output
    readonly property var prefs: host.profile
    property var screenOrigin:({x:0,y:0})
    property Item origin: null
    property var pin: null
    property bool pinned: false
    property string error: ""
    readonly property bool blocked: !!host.guard?.locked || !!host.guard?.secure
    active: !!origin && visible && !blocked
    onBlockedChanged: if (blocked) close()
    onVisibleChanged: if (!visible) close()
    function open(button:Item, shortcut:var, entry:var):void {
        if (blocked) return
        error=""
        pinned=!!shortcut
        pin=shortcut || (entry?.id ? {id:"app:"+entry.id,name:entry.name} : null)
        origin=button
    }
    function close():void { origin=null; pin=null }
    function change(app:var,keep:bool):void {
        if (!app || blocked) return
        const changes=DockRules.pinChange(prefs.dockPinChanges,app,keep)
        if (!prefs.validDockPinKey(DockRules.pinKey(app)) || changes.added.length>256 || changes.removed.length>256) {
            error=I18n.t("Não foi possível alterar os itens fixados.")
            return
        }
        close()
        prefs.dockPinChanges=changes
        prefs.save()
    }
    // Offscreen previews have no layer-shell backend.
    onActiveChanged: {
        if (active) setSource("DockMenu.qml",{actions:actions})
        else source=""
    }
}
