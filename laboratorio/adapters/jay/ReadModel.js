// Each generation holds only the latest live model. Avoid WeakMap on QObjects
// for the same reason as the Hyprland adapter (GC after a native removal).
function createReader() {
    let seen=new Map()
    let generation=null, retired=false, sequence=0
    let sawSpaces=false, sawWindows=false
    function accepts(eligible,current) {
        if (retired) return false
        if (eligible && generation===null) generation=current
        if (!eligible || generation!==current) {
            retired=true
            seen.clear()
        }
        return !retired
    }
    function observation(visible) {
        return visible ? {state:"available",reason:""} : {state:"pending",reason:"no-observation"}
    }
    function read(context,nativeSpaces,nativeWindows,active) {
        const next=new Map()
        function idFor(kind,native) {
            const id=seen.get(native) || "j:"+generation+":"+kind+":"+(++sequence)
            next.set(native,id)
            return id
        }
        const outputs=context.outputs
        const spaces=Array.from(nativeSpaces).filter(w=>w && w.shouldDisplay && w.projection).map(w=>({
            id:idFor("s",w),name:w.name || "",outputIds:projection(w.projection.screens,outputs),
            active:!!w.active,focused:false,urgent:!!w.urgent,kind:"normal"
        }))
        const windows=Array.from(nativeWindows).filter(Boolean).map(w=>({
            id:idFor("w",w),appId:w.appId || "",title:w.title || "",
            outputIds:projection(w.screens,outputs),spaceId:null,active:w===active
        }))
        seen=next
        // A window's appId/title is not workspace membership. An active
        // workspace per output does not tell us which monitor has focus.
        sawSpaces=sawSpaces || spaces.length>0
        sawWindows=sawWindows || windows.length>0
        return {version:1,backend:"jay",generation:context.generation,phase:"ready",outputs,spaces,windows,
            capabilities:{observeOutputs:observation(outputs.length>0),
                          observeSpaces:observation(sawSpaces),observeWindows:observation(sawWindows)}}
    }
    return {accepts,read}
}

function projection(screens,outputs) {
    const list=Array.from(screens || [])
    return outputs.filter(out=>list.some(screen=>screen?.name===out.name)).map(out=>out.id)
}
