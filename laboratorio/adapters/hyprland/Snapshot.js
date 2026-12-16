// One projection per adapter. No imports, IPC, persistence or implicit commands.
function validGeneration(value) {
    return Number.isInteger(value) && value > 0 && value <= 2147483647
}

function list(value) {
    // Qt exposes model.values as a sequence, not necessarily an Array.
    return value && typeof value === "object" && Number.isInteger(value.length) && value.length >= 0
}

function validContext(ctx) {
    return ctx && ctx.backend === "hyprland" && ctx.identityValid === true
        && (ctx.role === "lab" || ctx.role === "managed" || ctx.role === "attached")
        && validGeneration(ctx.generation) && list(ctx.outputs)
}

function text(value) {
    return typeof value === "string" ? value : ""
}

// Lua workspaces can have a display name unrelated to their type.
function specialSpace(space) {
    const name=text(space?.name)
    return space?.lastIpcObject?.type==="special" || name==="special" || name.startsWith("special:")
}

function logicalOutputs(records) {
    const outputs = new Map()
    for (let i = 0; i < records.length; ++i) {
        const out = records[i]
        if (!out || out.isPlaceholder || out.placeholder || !text(out.name).trim()
            || out.id !== out.name) continue
        const {id, name, x, y, width, height, scale} = out
        // Remember invalid names too: a hotplug permutation cannot disambiguate a duplicate.
        if (outputs.has(name) || !Number.isInteger(x) || !Number.isInteger(y)
            || !Number.isInteger(width) || width <= 0 || !Number.isInteger(height) || height <= 0
            || !Number.isFinite(scale) || scale <= 0) {
            outputs.set(name, null)
            continue
        }
        outputs.set(name, {id, name, x, y, width, height, scale})
    }
    return Array.from(outputs.values()).filter(Boolean)
}

function distinct(objects) {
    const seen = new Set()
    for (let i = 0; i < objects.length; ++i) {
        const obj = objects[i]
        if (obj && typeof obj === "object") seen.add(obj)
    }
    return Array.from(seen)
}

function matchMonitors(outputs, monitors) {
    const byName = new Map()
    for (const monitor of distinct(monitors)) {
        const name = monitor.name
        byName.set(name, byName.has(name) ? null : monitor)
    }
    const matches = new Map()
    for (const out of outputs) {
        const monitor = byName.get(out.name)
        if (monitor) matches.set(monitor, out.id)
    }
    return matches
}

function createSession() {
    let generation = null
    let retired = false
    let seenSpace = false
    let seenWindow = false
    let serial = 0
    // Retain only the current native model. Qt's JS engine can crash when
    // looking up a QObject in a WeakMap after GC and workspace destruction.
    let ids = new Map()
    let owners = new Map()
    function fingerprint(win) {
        const info=win.lastIpcObject
        // openwindow provides bare hex on the QObject before j/clients
        // supplies the full owner. This provisional key is never actionable.
        if (!info?.address && info?.pid==null && info?.stableId==null)
            return "pending:"+text(win.address).replace(/^0x/,"").toLowerCase()
        return JSON.stringify([info?.address,info?.pid,info?.stableId])
    }

    function accepts(ctx) {
        if (!retired && validContext(ctx)) {
            if (generation === null) generation = ctx.generation
            if (ctx.generation === generation) return true
        }
        // The Hyprland singleton belongs to one peer. Never silently reattach it.
        retired = true
        ids.clear()
        owners.clear()
        return false
    }

    function project(ctx, source, failed) {
        const valid = accepts(ctx)
        const outputs = valid ? logicalOutputs(ctx.outputs) : []
        const result = {
            version: 1, backend: "hyprland",
            generation: ctx && validGeneration(ctx.generation) ? ctx.generation : 0,
            phase: valid ? "starting" : "detached",
            outputs, spaces: [], windows: [], capabilities: {}
        }
        const caps = result.capabilities
        caps.observeOutputs = !valid ? {state:"unavailable", reason:"detached"}
            : outputs.length ? {state:"available", reason:""} : {state:"pending", reason:"outputs"}

        function finish(state, reason) {
            caps.observeSpaces = {state, reason}
            caps.observeWindows = {state, reason}
            if (valid && state !== "pending") result.phase = "ready"
            return result
        }

        if (!valid) return finish("unavailable", "detached")
        if (failed) return finish("unavailable", "module")
        if (!source || !outputs.length) return finish("pending", "loading")
        const {monitors, workspaces, toplevels} = source
        if (!list(monitors) || !list(workspaces) || !list(toplevels))
            return finish("unavailable", "models")
        const matches = matchMonitors(outputs, monitors)
        if (!matches.size) return finish("pending", "monitors")
        function outputIds(monitor) {
            return matches.has(monitor) ? [matches.get(monitor)] : []
        }

        // Preserve identity across title, focus, order and monitor changes.
        // A complete update releases every handle absent from the next model.
        const nextIds = new Map()
        const nextOwners = new Map()
        function idFor(obj, kind) {
            let previous=ids.get(obj)
            if (kind==="w") {
                const stamp=fingerprint(obj), old=owners.get(obj)
                const address=text(obj.lastIpcObject?.address)
                const hydrated=/^0x[0-9a-fA-F]{1,16}$/.test(address) &&
                    old==="pending:"+address.slice(2).toLowerCase()
                if (old!==stamp && !hydrated) previous=null
                nextOwners.set(obj,stamp)
            }
            const id = previous || "h:" + generation + ":" + kind + ":" + (++serial)
            nextIds.set(obj, id)
            return id
        }
        const spaceIds = new Map()
        for (const space of distinct(workspaces)) {
            const id = idFor(space, "s")
            const name = text(space.name)
            spaceIds.set(space, id)
            result.spaces.push({
                id, name, outputIds: outputIds(space.monitor),
                active: space.active === true, focused: source.focusedWorkspace === space,
                urgent: space.urgent === true,
                kind: specialSpace(space) ? "special" : "normal"
            })
        }
        for (const win of distinct(toplevels)) {
            // A title or activation event can precede openwindow. Such a stub
            // is not a visible, identified toplevel yet.
            const handle = win.wayland
            const details = win.lastIpcObject
            if (details && details.mapped === false) continue
            const appId = text(handle && handle.appId) || text(details && details["class"])
            if (!handle && !appId && !spaceIds.has(win.workspace) && !matches.has(win.monitor)
                && !(details && details.mapped === true)) continue
            const window = {
                id: idFor(win, "w"), appId, title: text(win.title),
                outputIds: outputIds(win.monitor), spaceId: spaceIds.get(win.workspace) || null,
                active: source.activeToplevel === win
            }
            // Hyprland uses flag 2 for fullscreen, 1 for maximized.
            if (handle?.fullscreen === true || [2, 3].includes(details?.fullscreen)) window.fullscreen = true
            result.windows.push(window)
        }
        ids = nextIds
        owners = nextOwners
        // Quickshell has no ready flag for an initially empty object model.
        // Once observed, a transition back to zero is a confirmed empty list.
        seenSpace = seenSpace || result.spaces.length > 0
        seenWindow = seenWindow || result.windows.length > 0
        function observed(seen) {
            return seen ? {state:"available", reason:""} : {state:"pending", reason:"no-observation"}
        }
        result.phase = "ready"
        caps.observeSpaces = observed(seenSpace)
        caps.observeWindows = observed(seenWindow)
        return result
    }

    function perform(ctx, requestedGeneration) {
        return accepts(ctx) && requestedGeneration === generation ? "unsupported" : "stale"
    }

    // Private lookup for a click, not part of the data-only observation v1.
    // Never let a name, array index or native number stand in for the live ID.
    function target(ctx, source, key, epoch) {
        if (retired || !validContext(ctx) || ctx.generation!==generation || epoch!==generation ||
            ctx.hyprlandDesktop!==true || !["lab","attached"].includes(ctx.role) ||
            !list(source?.workspaces) || !list(source.monitors)) return null
        const space=Array.from(source.workspaces).find(w=>w && ids.get(w)===key)
        const output=space?.monitor, name=text(space?.name)
        // QS 0.3.2 may expose -1 for every Workspace.id on the Lua backend.
        // Keep the live QObject association and resolve its full IPC record.
        const row=space?.lastIpcObject, raw=row?.id ?? space?.id
        const address=text(row?.address)
        const id=raw===-1 || raw==null ? null : raw
        const legacy=/^0x[0-9a-fA-F]{1,16}$/.test(address) && !/^0x0+$/.test(address)
        if (row?.type!==undefined && row.type!=="normal") return null
        if (id===null && !legacy) {
            if (row?.type!=="normal" || !address || address.length>512 ||
                    /[\x00-\x1f\x7f]/.test(address) || /^[-+]?[0-9]+$/.test(address) ||
                    address.startsWith("0x") || address==="special" || address.startsWith("special:")) return null
        } else if (address && !legacy && (id<=0 || address!==String(id))) return null
        if (row && ((row.name!==undefined && row.name!==name) ||
            (row.monitor!==undefined && row.monitor!==output?.name) ||
            (row.monitorID!==undefined && row.monitorID!==output?.id))) return null
        if (!output || !Number.isInteger(output.id) || output.id<0 ||
            (id!==null && (!Number.isInteger(id) || (id>=-99 && id<=0))) || !name || specialSpace(space) ||
            !matchMonitors(logicalOutputs(ctx.outputs),source.monitors).has(output)) return null
        return {id,name,monitor:output.name,monitorID:output.id,address}
    }

    // Private order and selectors for the switcher. Only opaque IDs may
    // leave this adapter. Ambiguous or stale addresses never become targets.
    function windowTargets(ctx,source,epoch,rejected) {
        // An optional counter for the private fixture. Never pass a selector
        // or any client-supplied text to the reporter.
        function drop(reason) {
            if (rejected) rejected[reason]=(rejected[reason] || 0)+1
        }
        const live=new Map()
        if (retired || !validContext(ctx) || ctx.generation!==generation || epoch!==generation ||
            ctx.hyprlandDesktop!==true || !["lab","attached"].includes(ctx.role) ||
            !list(source?.toplevels) || !list(source.monitors)) return live
        const matches=matchMonitors(logicalOutputs(ctx.outputs),source.monitors)
        const byAddress=new Map()
        for (const win of distinct(source.toplevels)) {
            const info=win.lastIpcObject, address=text(info?.address)
            if (!address) { drop("missing-address"); continue }
            if (byAddress.has(address)) {
                if (byAddress.get(address)) drop("duplicate-address")
                drop("duplicate-address")
                byAddress.set(address,null)
            } else byAddress.set(address,win)
        }
        const ordered=[]
        for (const [address,win] of byAddress) {
            if (!win) continue
            const info=win.lastIpcObject, pid=info.pid, stable=info.stableId ?? ""
            const name=text(win.workspace?.name)
            const reason=!ids.has(win) ? "unobserved"
                : !matches.has(win.monitor) ? "monitor"
                : !/^0x[0-9a-fA-F]{1,16}$/.test(address) || /^0x0+$/.test(address) ? "address"
                : owners.get(win)!==fingerprint(win) ? "owner"
                : info.mapped!==true ? "mapped"
                : info.hidden!==false ? "hidden"
                : !Number.isInteger(pid) || pid<=1 || pid>2147483647 ? "pid"
                : !name ? "workspace"
                : specialSpace(win.workspace) || info.workspace?.type==="special" ? "special"
                : typeof stable!=="string" || stable.length>256 || stable.includes("\0") ? "stable-id" : ""
            if (reason) { drop(reason); continue }
            const rank=source.activeToplevel===win ? -1 :
                Number.isInteger(info.focusHistoryID) && info.focusHistoryID>=0 ? info.focusHistoryID : 2147483647
            ordered.push({id:ids.get(win),rank,selector:{address,pid,stable}})
        }
        ordered.sort((a,b)=>a.rank-b.rank)
        for (const item of ordered) live.set(item.id,item.selector)
        return live
    }

    return {accepts, project, perform, target, windowTargets}
}
