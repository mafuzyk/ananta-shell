pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Effects
import QtQuick.Controls.Basic as Controls
import "SettingsCatalog.js" as Catalog

Item {
    id: view
    required property var theme
    required property var jay
    readonly property var host: theme.model
    readonly property var prefs: host.profile
    readonly property var skin: visual
    readonly property bool hasJay: false
    readonly property var nativeEditor: theme.nativeEditor
    readonly property var hyprGroups:theme.hasHyprland && nativeEditor?.hyprland ? nativeEditor.visibleGroups : null
    readonly property var sections: Catalog.pages(visual.name,hasJay)
    readonly property var destinations: {
        const result=Catalog.indexOfSettings(visual.name,sections,jay.groups,s=>I18n.t(s),hasJay,hyprGroups)
        if (theme.portableBackend) {
            const name=theme.portableEditor.name
            result.push({page:theme.portableBackend,field:"",label:name,subtitle:I18n.t("Sessão"),glyph:"tune",
                         terms:Catalog.normalized(name+" compositor atalhos shortcuts")})
        }
        for (const group of prefs.tuneGroups || []) {
            for (const f of group.fields)
                result.push({page:"tuning",field:f.id,label:(f.slot?I18n.t("Botão %1",[f.slot])+" · ":"")+(I18n.code==="en"?f.en:f.title),
                    subtitle:I18n.t("Ajustes finos")+" · "+(I18n.code==="en"?group.en:group.title),glyph:group.icon,
                    terms:Catalog.normalized([group.title,group.en,f.title,f.en,f.id,f.tip,f.hint].join(" "))})
        }
        return result
    }
    readonly property var navigation: Catalog.nav(visual.name,s=>I18n.t(s),hasJay,hyprGroups ? (compositorPage?hyprGroups:[]) : null,theme.portableBackend)
    readonly property string current: theme.page==="hyprland" && hyprGroups ? "hypr/"+(nativeEditor.group.id || "windows") :
        theme.compositorPage ? (jay.group.id || "windows") : theme.page
    readonly property string section: current === "favorites" ? "menu" : current
    readonly property string title: I18n.t(Catalog.entry(section,visual.name).label)
    readonly property bool compositorPage: theme.compositorPage
    readonly property bool jayPage: compositorPage
    readonly property bool interacting: !!body.collection?.editing || sidebar.interacting || !!body.tuningPage?.interacting || !!body.compositorPageItem?.interacting || !!overlay || !!dialog
    readonly property bool keysEnabled: visible && enabled && !host.tools.page &&
        !host.tools.recording && !host.folderDialog && !overlay && !dialog
    readonly property real availW: move.availableWidth
    readonly property real availH: move.availableHeight
    readonly property real k: Math.min(1,availW/(visual.mac?710:875),availH/565)
    readonly property real workWidth: Math.floor(availW/k)
    readonly property real workHeight: Math.floor(availH/k)
    readonly property bool maximized: move.maximized
    property var backStack:[]
    property var forwardStack:[]
    property string highlight:""
    property var overlay:null
    property string dialog:""
    property real entry:0
    property int navDirection:1

    SettingsStyle { id:visual;theme:view.theme }
    function external():void {
        dialog=""
        sidebar.clear()
        highlight=""
        backStack=[]
        forwardStack=[]
        body.resetScroll()
    }
    function change(dest:string,field:string,directionOverride):void {
        dialog=""
        const fromCurrent=current
        const hypr=dest==="hyprland" || dest.startsWith("hypr/")
        if ((!hasJay && Catalog.compositorOnly(dest)) || (hypr && !hyprGroups)) dest="session"
        const group=hasJay && jay.groups.find(g=>g.id===dest)
        let targetNav=dest
        if (hypr && hyprGroups) {
            const groupId=dest==="hyprland" ? (nativeEditor.group.id || "windows") : dest.slice(5)
            targetNav="hypr/"+groupId
        }
        if (directionOverride === -1 || directionOverride === 1) navDirection=directionOverride
        else {
            const fromIdx=navigation.findIndex(item=>item.id===fromCurrent)
            const toIdx=navigation.findIndex(item=>item.id===targetNav)
            if (fromIdx >= 0 && toIdx >= 0 && fromIdx !== toIdx) navDirection=toIdx < fromIdx ? -1 : 1
            else if (toIdx >= 0) navDirection=1
        }
        if (hypr && hyprGroups) {
            if (dest!=="hyprland") nativeEditor.selectGroup(dest.slice(5))
            if (field && nativeEditor.group.id==="shortcuts") nativeEditor.keyGroup="Todos"
            theme.page="hyprland"
        } else if (group) {
            jay.selectGroup(dest)
            if (dest==="shortcuts") jay.keyGroup=field?"Todos":"Shell"
            theme.page="jay"
        } else theme.page=dest
        highlight=field
        sidebar.clear()
        body.resetScroll()
        if (field) {
            Qt.callLater(body.revealField)
            unmark.restart()
        }
    }
    function go(dest:string,field:string):void {
        if (!dest) return
        if (dest==="workbench") { theme.studio("looks");return }
        if (dest==="example") { host.notices.test();return }
        if (dest.startsWith("editor:")) { theme.studio(dest.slice(7));return }
        if (dest.startsWith("action:")) { host.tools.action(dest.slice(7),true);return }
        if (dest==="choose" || dest==="avatar") { host.chooseLocal(dest==="choose"?"image":"avatar");return }
        if (current!==dest) {
            backStack=backStack.slice(-31).concat(current)
            forwardStack=[]
        }
        change(dest,field||"")
    }
    function tab(dest:string):void {
        if (!dest || current===dest) return
        change(dest,"")
    }
    function travel(reverse:bool):void {
        const stack=reverse?backStack:forwardStack
        if (!stack.length) return
        const dest=stack[stack.length-1]
        if (reverse) {
            backStack=stack.slice(0,-1)
            forwardStack=forwardStack.concat(current)
        } else {
            forwardStack=stack.slice(0,-1)
            backStack=backStack.concat(current)
        }
        navDirection = reverse ? -1 : 1
        change(dest,"",navDirection)
    }
    function applyCompositor():void {
        if (nativeEditor?.ready && nativeEditor.validKeys(nativeEditor.values)) nativeEditor.request("save")
    }
    function applyJay():void { applyCompositor() }
    function close(reset:bool):void {
        if (host.tools.recording) return
        if (reset) theme.page="colors"
        host.expanded=false
    }
    function maximize():void { move.maximized = !move.maximized }
    function finishOverlay():void {
        if (overlay) overlay.close()
        else if (dialog) dialog=""
        else if (sidebar.interacting) sidebar.clear()
        else if (body.tuningPage?.interacting) body.tuningPage.cancelInput()
        else if (body.compositorPageItem?.interacting) body.compositorPageItem.cancelInput()
        else if (body.collection?.editing) body.collection.cancelInput()
        else close(false)
    }
    onCurrentChanged: if (body) body.resetScroll()
    Timer {id:unmark;interval:2200;onTriggered:view.highlight=""}
    Shortcut {enabled:view.keysEnabled;sequence:"Ctrl+F";onActivated:body.tuningPage?body.tuningPage.find():body.collection?body.collection.find():sidebar.find()}
    Shortcut {enabled:view.keysEnabled;sequence:"Ctrl+W";onActivated:view.close(true)}
    Shortcut {enabled:view.keysEnabled && view.compositorPage && view.nativeEditor?.modified>0;sequence:"Ctrl+S";onActivated:view.applyCompositor()}
    Shortcut {enabled:view.keysEnabled && !sidebar.interacting;sequence:"Alt+Left";onActivated:view.travel(true)}
    Shortcut {enabled:view.keysEnabled && !sidebar.interacting;sequence:"Alt+Right";onActivated:view.travel(false)}
    Shortcut {
        enabled:view.keysEnabled && (sidebar.interacting || !!body.tuningPage?.filterPending || !!body.compositorPageItem?.interacting)
        sequence:"Esc"
        onActivated:view.finishOverlay()
    }

    Component.onCompleted: {
        if (prefs.motion) entry=1
        else {
            entryBehavior.enabled=false
            entry=1
            entryBehavior.enabled=true
        }
    }
    Behavior on entry {
        id: entryBehavior
        MotionNumber { prefs:view.prefs; token:"elementMove"; base:200; curveName:"emphasizedDecel" }
    }
    readonly property real present: view.host.desktopMode ? (view.host.settingsPresence ?? view.entry) : view.entry
    Loader {
        anchors.fill:parent
        active:view.dialog === "visual"
        focus:active
        sourceComponent:AppearanceEditor { view:visualMode.viewRoot }
        readonly property var viewRoot: view
        id:visualMode
    }
    Connections {
        target:view.host
        function onExpandedChanged():void { if (!view.host.expanded && visualMode.active) view.dialog="" }
    }
    MouseArea {visible:!visualMode.active;anchors.fill:parent;onClicked:view.finishOverlay()}
    Item {
        id:box
        visible:!visualMode.active
        readonly property real naturalWidth:visual.mac?748:visual.kde?1028:visual.win?1124:1000
        readonly property real naturalHeight:visual.mac?684:visual.kde?692:visual.win?740:694
        width:view.maximized?view.workWidth:Math.min(naturalWidth,view.workWidth)
        height:view.maximized?view.workHeight:Math.min(naturalHeight,view.workHeight)
        x:move.frameX
        y:move.frameY
        scale:view.k*(0.975+0.025*view.present);transformOrigin:Item.TopLeft;opacity:view.present
        transform: Translate { y: 12 * (1 - view.present) }
        MouseArea {anchors.fill:parent}
        RectangularShadow {
            anchors.fill:parent;radius:visual.radius
            blur:visual.mac?48:34;offset:Qt.vector2d(0,13)
            color:visual.mac?"#4e090817":"#39060914"
        }
        RectangularShadow {
            anchors.fill:parent;radius:visual.radius;blur:7
            offset:Qt.vector2d(0,2);color:"#29050a0f"
        }
        Rectangle {
            anchors.fill:parent;radius:visual.radius
            color:visual.mac?visual.side:visual.bg
            gradient:visual.win?mica:undefined
            Gradient {
                id:mica
                GradientStop {position:0;color:Qt.tint(visual.bg,Qt.alpha(visual.accent,visual.dark?.055:.075))}
                GradientStop {position:1;color:visual.dark?"#202021":"#f4f4f5"}
            }
        }
        Rectangle {
            visible:visual.mac;anchors.right:parent.right
            width:box.width-visual.sideWidth;height:parent.height
            color:visual.bg;topRightRadius:visual.radius;bottomRightRadius:visual.radius
        }
        Rectangle {
            visible:!visual.win && !visual.mac;y:visual.kde?visual.titleHeight:0
            width:visual.sideWidth;height:parent.height-y
            color:visual.side;topLeftRadius:visual.kde?0:visual.radius;bottomLeftRadius:visual.radius
        }
        Rectangle {
            visible:!visual.win
            x:visual.sideWidth-1;y:visual.kde?visual.titleHeight:0
            width:1;height:parent.height-y;color:visual.border
        }
        WindowDrag {
            id:move
            objectName:"settings-title-drag"
            frame:box
            prefs:view.prefs
            zoom:view.k
            width:parent.width;height:visual.titleHeight
        }
        SettingsSidebar {
            id:sidebar;view:view
            width:visual.sideWidth
            y:visual.win||visual.kde?visual.titleHeight:0
            height:parent.height-y
        }
        SettingsTitle {
            view:view
            width:parent.width;height:visual.titleHeight+visual.heading
        }
        SettingsBody {
            id:body;view:view
            x:visual.sideWidth; y:visual.titleHeight+visual.heading
            width:parent.width-x;height:parent.height-y
        }
        Rectangle {
            anchors.fill:parent;color:"transparent";radius:visual.radius
            border.width:1;border.color:visual.dark?"#3affffff":"#39000000"
        }
    }
}
