pragma ComponentBehavior: Bound

import QtQuick

// Hold no widget scene, timers or chart textures on a hidden desktop.
Loader {
    id:layer
    required property var host
    required property var theme
    required property var output
    required property real transitionProgress
    anchors.fill:parent
    active:host.profile.widgetsVisible
    function mount():void {
        if (!active) {source="";return}
        setSource("DesktopWidgets.qml",{host:host,theme:theme,output:Qt.binding(()=>layer.output),
                  wallpaperProgress:Qt.binding(()=>layer.transitionProgress)})
    }
    property bool loadedOnce:false
    Component.onCompleted:{loadedOnce=true;mount()}
    onActiveChanged:if(loadedOnce) mount()
}
