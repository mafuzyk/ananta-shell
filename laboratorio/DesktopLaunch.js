// Pure Qt 6 QML JavaScript helpers for DesktopTools' launcher.
// No DOM, Node, file system or network globals live here; tests load this
// file in an empty node:vm context.

function text(value) {
    return value === undefined || value === null ? "" : String(value)
}

function needsHelper(entry, envTheme) {
    if (!entry) return false
    const execString = text(entry.execString)
    if (execString.indexOf("'") >= 0) return true
    if (execString.indexOf("%k") >= 0) return true
    if (execString.indexOf("%i") >= 0) return true
    if (execString.indexOf("%c") >= 0) return true
    if (entry.runInTerminal === true) return true
    if (!!entry.workingDirectory) return true
    if (!Array.isArray(entry.command) || !entry.command.length) return true
    if (!envTheme && !!execString) return true
    return false
}

function helperArgs(pythonBin, scriptPath, entry, terminalCmd) {
    const args = [text(pythonBin) || "python3", "-ISB", text(scriptPath)]
    const item = entry || {}
    if (item.id) args.push("--id", text(item.id))
    if (item.execString) args.push("--exec", text(item.execString))
    if (item.workingDirectory) args.push("--workdir", text(item.workingDirectory))
    if (item.name) args.push("--name", text(item.name))
    if (item.icon) args.push("--icon", text(item.icon))
    if (item.runInTerminal === true) args.push("--terminal")
    if (terminalCmd) args.push("--terminal-cmd", text(terminalCmd))
    return args
}
