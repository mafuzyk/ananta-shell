// Optional, non-interactive OSD channels. Unknown is distinct from "off".
// Never turn a first observation (including unlock/reconnect) into an event.
var channels = {
    layout: "osdLayout", caps: "osdCaps", num: "osdNum", scroll: "osdScroll",
    dnd: "osdQuiet", awake: "osdAwake", energy: "osdPower", device: "osdDevice",
    workspace: "osdSpaces", music: "osdMedia", playing: "osdPlayback", rest: "osdBreak"
}

function label(value) {
    if (typeof value !== "string") return ""
    return Array.from(value.replace(/[\u0000-\u001f\u007f-\u009f\u202a-\u202e\u2066-\u2069]/g, " ")
        .trim().replace(/\s+/g, " ")).slice(0,80).join("")
}

function transition(before, after, setup) {
    if (!before || !after || !setup) return null
    for (const id of Object.keys(channels)) {
        if (setup[channels[id]] !== true) continue
        const old=before[id], value=after[id]
        if (typeof value !== typeof old || old === value) continue
        if (typeof value === "boolean") return {id:id, value:value}
        if (label(old) && label(value)) return {id:id, value:label(value)}
    }
    return null
}

function space(snapshot, screen) {
    if (!snapshot || !screen || !snapshot.spaces || !snapshot.outputs) return null
    const output=snapshot.outputs.find(item=>item.name===screen)
    if (!output) return null
    const active=snapshot.spaces.filter(row=>row.active && row.kind!=="special" &&
                                        row.outputIds && row.outputIds.includes(output.id))
    return active.length===1 ? label(active[0].name) || null : null
}

function layoutLabel(value, configured) {
    const l=typeof value==="string" ? value : ""
    if (/^[a-zA-Z]{2,3}$/.test(l)) return l.toUpperCase()
    return ({"us":"US", "intl":"US", "us-intl":"US", "us-altgr":"US", pt:"PT",
        br:"BR", abnt2:"BR", "br-plain":"BR"})[configured] || ""
}

function locks(state) {
    if (!state) return ""
    return [state.caps===true?"A":"", state.num===true?"1":"", state.scroll===true?"S":""]
        .filter(Boolean).join(" ")
}

