pragma ComponentBehavior: Bound
import QtQuick
import Quickshell
import Quickshell.Io
import Quickshell.WindowManager
import "WorkspaceView.js" as WorkspaceView

// ext-workspace owns activation and membership. Jay's tree fills in window
// geometry only while this view is shown. Layout changes never move windows.
// On Hyprland the view is read from SessionContext's observation snapshot:
// spaces and windows keep opaque IDs and only SessionContext performs switches.
Item {
    id: map
    required property var tools
    required property bool viewing
    required property bool sample
    required property int offset
    readonly property string output: tools.output?.name || ""
    readonly property string helper: Quickshell.env("ANANTA_WORKSPACE_HELPER") || ""
    readonly property var context: tools.host?.compositor || null
    readonly property bool hyprland: WorkspaceView.isHyprland(context)
    readonly property bool fromSnapshot: hyprland && !sample
    readonly property bool live: viewing && tools.host.session && !!tools.host.compositor?.canUseJay && !tools.recording && !!output
    readonly property bool canCreate: live && !hyprland && helper.startsWith("/")
    readonly property bool busy: create.running
    property string issue: ""
    property var snapshot: []
    property int revision: 0
    readonly property var hyprlandSpaces: fromSnapshot ? WorkspaceView.spaces(context, output) : []
    readonly property var hyprlandWindows: fromSnapshot ? WorkspaceView.windows(context) : []
    readonly property string statusText: {
        if (!hyprland || sample || !viewing) return ""
        const state=WorkspaceView.spacesState(context)
        if (state==="available") return ""
        if (state==="starting" || state==="pending") return I18n.t("Aguardando dados da sessão")
        if (state==="detached") return I18n.t("Sem compositor conectado")
        return I18n.t("Indisponível")
    }
    readonly property var spaces: {
        if (!viewing) return []
        if (hyprland) return hyprlandSpaces
        if (!tools.host.compositor?.canUseJay) return []
        return WindowManager.windowsets.filter(w =>
            w && w.shouldDisplay && w.projection &&
            (!w.projection.screens?.length || w.projection.screens.some(s=>s.name===output)))
    }
    readonly property var names: {
        const base=Array.from({length:10},(_,i)=>String(i+1))
        if (hyprland) return sample ? base : hyprlandSpaces.map(w=>w.name || "—")
        const other=spaces.map(w=>w.name).filter(n=>!!n && !base.includes(n))
        return base.concat(other.sort((a,b)=>a.localeCompare(b,undefined,{numeric:true})))
    }
    readonly property string current: {
        if (hyprland) return hyprlandSpaces.find(w=>w.active)?.name || ""
        return spaces.find(w=>w.active)?.name || ""
    }
    readonly property int currentIndex: {
        if (hyprland) return hyprlandSpaces.findIndex(w=>w.active)
        return names.indexOf(current)
    }
    readonly property var identities: live || remembering ? tools.windows.map(w=>[w?.appId,w?.title]) : []
    readonly property var tiles: {
        if (!live) return []
        const seen=identities
        return snapshot.filter(rect=>spaces.some(w=>w.name===rect.space)).map(rect=>{
            const matches=tools.windows.filter(w=>w && w.appId===rect.app && w.title===rect.title)
            return Object.assign({},rect,{win:matches.length===1 ? matches[0] : null})
        })
    }
    readonly property int tileCount: {
        if (hyprland) {
            let count=0
            for (const space of hyprlandSpaces)
                for (const win of hyprlandWindows) if (win.spaceId===space.id) ++count
            return count
        }
        return tiles.length
    }
    readonly property var deck: !live || !tools.previewMode ? [] :
        tiles.filter(t=>t.visible && t.space===current && names.slice(offset,offset+10).includes(t.space) && t.win).map(t=>t.win)
    // A local, opt-in snapshot of the space just left through this view.
    // Never capture in the background, or keep pixels for a different title,
    // app, screen, lock state or launcher mode.
    readonly property bool remembering: !sample && !hyprland && tools.previewMode && tools.prefs.rememberPreviews &&
        tools.prefs.launcherMode==="spaces" && !tools.recording && tools.page!=="lock-preview"
    property var previous: []
    readonly property int retained: previous.length
    onIdentitiesChanged: {
        if (previous.length) {
            const keep=previous.filter(item=>matches(item))
            if (!keep.length) forget()
            else if (keep.length!==previous.length) previous=keep
        }
        if (live) refresh()
    }
    onRememberingChanged: if (!remembering) forget()
    function matches(item:var):bool {
        return !!item.win && item.win.appId===item.app && item.win.title===item.title &&
            tools.windows.includes(item.win) && !tools.windows.some(w=>w!==item.win && w?.appId===item.app && w?.title===item.title)
    }
    function remember(target:string):void {
        if (!remembering || !current || current===target) return
        const bundle=[]
        for (let i=0; i<Math.min(deck.length,8); ++i) {
            const win=deck[i], frame=shots.item?.imageFor(i)
            if (win && frame) bundle.push({win, app:win.appId, title:win.title, name:current, output, frame})
        }
        if (!bundle.length) {forget();return}
        previous=bundle
        expire.restart()
    }
    function forget():void {
        expire.stop()
        previous=[]
    }
    Timer {id:expire;interval:30000;onTriggered:map.forget()}
    function lastImage(t:var):string {
        if (!remembering || !live || !t.win || t.space===current) return ""
        return previous.find(item=>item.win===t.win && item.name===t.space && item.output===output && matches(item))?.frame || ""
    }
    readonly property int frameCount: shots.item?.count || 0
    function imageFor(win:var):string {
        const index=win ? deck.indexOf(win) : -1
        return index<0 ? "" : shots.item?.imageFor(index) || ""
    }
    function keyAt(index:int):string {
        if (index<0 || index>=names.length) return ""
        if (hyprland) return hyprlandSpaces[index]?.id || ""
        return names[index] || ""
    }
    function rowAt(index:int):var {
        if (index<0 || index>=names.length) return null
        if (hyprland) return hyprlandSpaces[index] || null
        return spaces.find(w=>w.name===names[index]) || null
    }
    function spaceActionable(index:int):bool {
        if (!hyprland || sample || !context) return false
        const row=hyprlandSpaces[index]
        if (!row) return false
        return WorkspaceView.spaceTarget(context,row.id,context.generation,tools,tools.host?.guard).ok
    }
    function windowActionable(win:var):bool {
        if (!hyprland || sample || !win || !context) return false
        return WorkspaceView.windowTarget(context,win.id,context.generation,tools,tools.host?.guard).ok
    }
    function selectSpace(index:int):bool {
        if (!hyprland || sample || !context) return false
        const row=hyprlandSpaces[index]
        if (!row) return false
        const target=WorkspaceView.spaceTarget(context,row.id,context.generation,tools,tools.host?.guard)
        if (!target.ok) return false
        context.switchWorkspace(target.key,target.generation)
        tools.dismiss()
        return true
    }
    function focusWindow(win:var):bool {
        if (!hyprland || sample || !win || !context) return false
        const target=WorkspaceView.windowTarget(context,win.id,context.generation,tools,tools.host?.guard)
        if (!target.ok) return false
        context.focusWindow(target.key,target.generation)
        tools.dismiss()
        return true
    }
    function refresh():void {
        ++revision
        if (!live) {
            snapshot=[]
            issue=""
            tick.stop()
            if (reader.running) reader.running=false
            if (create.running) create.running=false
        } else tick.restart()
    }
    function activate(name:string):void {
        if (hyprland) return
        if (!viewing || busy || tools.recording || !name) return
        issue=""
        if (!live) {issue=I18n.t("Abra a sessão do Jay para trocar de espaço.");return}
        const w=spaces.find(s=>s.name===name)
        if (w) {
            remember(name)
            w.activate()
            tools.dismiss()
            return
        }
        if (!canCreate || !/^(?:[1-9]|10)$/.test(name)) {
            issue=I18n.t("Criação de espaços indisponível nesta sessão.")
            return
        }
        remember(name)
        create.command=[helper,"--output",output,"--space",name]
        create.running=true
    }
    onLiveChanged:refresh()
    onSpacesChanged:refresh()
    onOutputChanged:{ snapshot=[];forget();refresh() }
    Component.onCompleted:refresh()
    Timer {
        id:tick;interval:55
        onTriggered:{
            if (!map.live) return
            if (reader.running) {restart();return}
            reader.job=map.revision
            reader.command=[(Quickshell.env("ANANTA_PYTHON") || "python3"),"-B",Quickshell.shellPath("workspace_tree.py"),map.output]
            reader.running=true
        }
    }
    Process {
        id:reader
        property int job:0
        stdout:StdioCollector {id:tree;waitForEnd:true}
        onExited:(code,status)=>{
            if (!map.live || map.revision!==job) return
            let items=[]
            try { if (!code && !status) items=JSON.parse(tree.text) } catch (_) {}
            map.snapshot=Array.isArray(items)?items:[]
        }
    }
    Process {
        id:create
        stdout:StdioCollector {id:result;waitForEnd:true}
        onExited:(code,status)=>{
            if (!map.live) return
            let reply={}
            try {reply=JSON.parse(result.text)}catch(_){}
            if (!code && !status && reply.ok) {map.tools.dismiss();return}
            map.issue=reply.reason==="other-output" ? I18n.t("Esse espaço está em outro monitor.") :
                I18n.t("Não consegui abrir esse espaço no Jay.")
        }
    }
    Loader {
        id:shots
        active:map.live && map.deck.length>0
        sourceComponent:WindowPreviews {
            tools:map.tools; watching:map.live; deck:map.deck; pivot:0
        }
    }
}
