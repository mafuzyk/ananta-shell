// A crop must remain inside the selected logical output. Invalid coordinates
// never fall back to a full-screen capture.
function plan(screen, box, options, name) {
    if (!screen || !/^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$/.test(screen.name || "") ||
        ![screen.x,screen.y,screen.width,screen.height].every(Number.isInteger) ||
        screen.width < 2 || screen.height < 2) return null
    const args=[name,"--monitor",screen.name,"--fps",options.recordRate==="60"?"60":"30",
        "--format",options.recordFormat==="mp4"?"mp4":"mkv"]
    if (options.recordAudio === true) args.push("--audio")
    if (box !== null) {
        if (!box || ![box.x,box.y,box.width,box.height].every(Number.isInteger) ||
            box.width < 2 || box.height < 2 || box.x < 0 || box.y < 0 ||
            box.x+box.width>screen.width || box.y+box.height>screen.height) return null
        args.push("--region",String(screen.x+box.x),String(screen.y+box.y),
                  String(box.width - box.width%2),String(box.height - box.height%2))
    }
    return {screen, name:screen.name, x:screen.x, y:screen.y, width:screen.width, height:screen.height,
        audio:options.recordAudio === true, args}
}
function matches(job, screen) {
    return !!job && !!screen && ["x","y","width","height","name"].every(k=>screen[k]===job[k])
}
function duration(seconds) {
    const s=Math.max(0,Math.floor(seconds)||0)
    const pad=n=>n<10?"0"+n:String(n)
    return (s>=3600?Math.floor(s/3600)+":":"")+pad(Math.floor(s/60)%60)+":"+pad(s%60)
}
const TRUSTED_HELPER_RE = /^(?:\/(?:usr\/(?:local\/)?bin|bin|run\/(?:current-system\/(?:sw|profile)|wrappers)\/bin)|\/nix\/store\/[a-z0-9]+-[A-Za-z0-9._+-]+\/bin)\/wf-recorder$/
function allowed(context) {
    return !!context && context.valid===true && context.desktop===true && !context.locked &&
        !context.nested && typeof context.helper==="string" && !/\.\./.test(context.helper) &&
        TRUSTED_HELPER_RE.test(context.helper) &&
        ((context.role==="managed" && context.backend==="jay") ||
         (context.role==="attached" && ["hyprland","mangowc","labwc"].includes(context.backend) && context.attached===true))
}

