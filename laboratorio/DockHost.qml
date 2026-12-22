pragma ComponentBehavior: Bound

import QtQuick
import "DockRules.js" as DockRules

// Host contract used by shell.qml, Overview and ThemeLab. Every visual style
// is rendered by AppDock now, so magnification, scrolling, indicators, delay
// and the four edges behave the same for cards, glass and rail.
Item {
    id:dock
    required property var host
    required property var theme
    required property var output
    required property real limit
    readonly property var prefs:host.profile
    readonly property var setup:prefs && prefs.setup ? prefs.setup : ({})
    property var screenOrigin:({x:0,y:0})
    readonly property var cfg:DockRules.settings(setup,prefs)
    readonly property bool vertical:DockRules.vertical(prefs.dockSide)
    readonly property string edge:DockRules.edge(prefs.dockSide)
    readonly property bool old:prefs.dockStyle==="cards" && !vertical
    readonly property bool rail:prefs.dockStyle!=="glass"
    readonly property bool automatic:prefs.dockMode==="hover"
    readonly property bool start:edge==="top" || edge==="left"
    readonly property bool allowed:DockRules.outputAllowed(prefs,output?.name || "")
    readonly property real depth:Number(prefs.dockWidth || 0)
    readonly property real desired:dock.vertical ? (loader.item?.geometry.panel.height || 0) : (loader.item?.geometry.panel.width || 0)
    readonly property real extent:dock.desired
    readonly property real ratio:1
    opacity:dock.allowed ? (prefs.edgeOpacity ?? 1) : 0
    implicitWidth:dock.allowed ? Math.max(1,Math.ceil(loader.item?.implicitWidth || 1)) : 1
    implicitHeight:dock.allowed ? Math.max(1,Math.ceil(loader.item?.implicitHeight || 1)) : 1
    readonly property var target:dock.allowed && loader.item && loader.item.target ? loader.item.target : hidden
    Item { id:hidden; width:0; height:0; visible:false }

    Loader {
        id:loader
        anchors.fill:parent
        active:dock.allowed && dock.prefs.dockMode!=="off"
        sourceComponent:AppDock {
            host:dock.host;theme:dock.theme;output:dock.output;limit:dock.limit
            screenOrigin:dock.screenOrigin
        }
    }
}
