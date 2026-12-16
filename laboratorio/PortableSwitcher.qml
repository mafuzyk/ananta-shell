pragma ComponentBehavior: Bound

import QtQml

// Keep only opaque keys between invocations. Titles and icons live in the
// existing overlay's sequence and disappear synchronously on close.
QtObject {
    id: picker
    required property var tools
    readonly property var ctx: tools.host.compositor
    readonly property bool blocked: tools.recording || tools.host.guard.locked || tools.host.guard.secure ||
        tools.page==="lock-preview" || !!ctx.windowPending || !!ctx.workspacePending
    readonly property var rows: {
        if (!ctx.canFocusWindow) return []
        const byId=new Map(ctx.snapshot.windows.map(w=>[w.id,w]))
        return ctx.windowIds.map(key=>byId.get(key)).filter(Boolean)
    }
    readonly property bool available: !blocked && rows.length>0
    property var recent:[]
    property int epoch:0
    onRowsChanged: Qt.callLater(reconcile)
    onBlockedChanged: if (blocked && epoch && tools.page==="windows") tools.dismiss()

    function reconcile():void {
        const byId=new Map(rows.map(row=>[row.id,row]))
        const active=rows.find(row=>row.active)
        const order=recent.filter(key=>byId.has(key) && key!==active?.id)
        if (active) order.unshift(active.id)
        recent=order
        if (!epoch || tools.page!=="windows") return
        const selected=tools.sequence[tools.current]?.id
        if (ctx.generation!==epoch || !available || !byId.has(selected)) {
            tools.dismiss()
            return
        }
        // Freeze the order while the user is choosing. Never silently select
        // the next surviving window after their chosen window disappears.
        const kept=tools.sequence.map(w=>byId.get(w.id)).filter(Boolean)
        tools.sequence=kept
        tools.current=kept.findIndex(w=>w.id===selected)
    }
    function begin(delta:int,modifier:string):bool {
        if (!available) return false
        const opened=tools.page==="windows"
        reconcile()
        if (opened && tools.page!=="windows") return false
        if (tools.page==="windows") {
            tools.step(delta)
            tools.held=modifier
            return true
        }
        const byId=new Map(rows.map(row=>[row.id,row]))
        const order=recent.concat(rows.map(row=>row.id).filter(key=>!recent.includes(key)))
        tools.sequence=order.map(key=>byId.get(key))
        tools.current=0
        tools.held=modifier
        epoch=ctx.generation
        if (order.length>1 && delta && (tools.sequence[0].active || delta<0)) tools.step(delta)
        tools.open("windows",!!tools.preferredOutput)
        return tools.page==="windows"
    }
    function confirm(modifier:string):string {
        if (tools.page!=="windows" || (modifier && modifier!==tools.held)) return "ignored"
        const key=tools.sequence[tools.current]?.id
        const selectedEpoch=epoch
        const valid=available && ctx.generation===selectedEpoch && rows.some(row=>row.id===key)
        tools.dismiss()
        if (!valid) return "stale"
        return ctx.focusWindow(key,selectedEpoch)
    }
}
