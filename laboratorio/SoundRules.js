// Map only the shell's known event identifiers. Profile values never become
// a program, a flag or a URL, even on a hand-edited profile.
const options={login:"soundLogin",notification:"soundNotification",volume:"soundVolume",
               plug:"soundPower",unplug:"soundPower",timer:"soundClock","break":"soundBreak"}
function plan(event,setup,context) {
    if (!setup || !context?.live || context.locked || context.preview || context.busy) return null
    const test=event==="test"
    if (!test) {
        if (!Object.prototype.hasOwnProperty.call(options,event) || !setup.soundEnabled || !setup[options[event]]) return null
        if (context.quiet || (setup.soundMuteMedia!==false && context.playing)) return null
    }
    const theme=["ananta","freedesktop","ocean","yaru","system"].includes(setup.soundTheme)?setup.soundTheme:"ananta"
    const volume=Number.isInteger(setup.soundLevel) ? Math.max(1,Math.min(100,setup.soundLevel)):42
    const args=[event,"--theme",theme,"--volume",String(volume)]
    const file=setup.notificationSoundFile
    if ((event==="notification" || test) && typeof file==="string" && file.startsWith("/") && file.length<=1024)
        args.push("--file",file)
    return args
}
function plug(before,after) {
    if (typeof before!=="boolean" || typeof after!=="boolean" || before===after) return ""
    return after?"unplug":"plug"
}

