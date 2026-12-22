pragma ComponentBehavior: Bound
import QtQuick
import QtQml.Models
import Quickshell.Hyprland

// Loaded only for a verified layer-shell desktop. No subprocess launch strings
// in the compositor, and no hooks into the passive observation adapter.
Item {
    id: bridge
    required property var editor
    required property var tools
    visible:false
    function trigger(field:var):void {
        if (!field || !editor?.backendAvailable || tools.recording) return
        if (field.kind==="app") {
            tools.action("app:"+field.target,false)
            return
        }
        if (field.kind==="action") {
            if (field.target==="toggle-theme") {
                const dark=tools.prefs.darkFor(tools.prefs.barTheme)
                tools.prefs.setOption("settingsTone",dark?"light":"dark")
            } else {
                tools.action(field.target,false)
            }
            return
        }
        const command=field.command
        if (field.id==="shell_next" || field.id==="shell_previous") {
            const value=editor.original[field.id]
            if (!value || !editor.ready || editor.transactionBusy || !tools.host.compositor.canFocusWindow) return
            // A GlobalShortcut release is the trigger key (often Tab), not
            // proof that the held modifier went up. Only the active overlay
            // accepts a matching release. Ambiguous chords use Enter/click.
            const mods=value.split("-").slice(0,-1)
            const primary=mods.filter(m=>m!=="shift")
            const held=primary.length===1 ? primary[0] : mods.length===1 ? "shift" : "enter"
            tools.switchWindow(field.id==="shell_next"?1:-1,held)
        } else if (command.startsWith("slot_")) {
            const index=Number(command.slice(5))-1
            if (index>=0 && index<tools.prefs.count) tools.action(tools.prefs.slots[index],false)
        } else tools.action(command,false)
    }
    Instantiator {
        model:bridge.tools.host.hyprlandDaily ? [] : ["shell_launcher_tap"]
        delegate:GlobalShortcut {
            required property var modelData
            appid:"ananta"
            name:modelData
            onReleased:bridge.trigger(bridge.editor?.fields.find(f=>f.id==="shell_launcher"))
        }
    }
    Instantiator {
        model:(bridge.editor?.fields.filter(f=>f.command && bridge.editor.original[f.id] &&
            !(bridge.tools.host.hyprlandDaily && ["shell_launcher","shell_settings","shell_wallpaper","shell_bar","shell_keys"].includes(f.id))) || []).concat(
            (bridge.editor?.originalCustomShortcuts || []).filter(c=>c.key && (c.kind==="app" || c.kind==="action"))
        )
        delegate:GlobalShortcut {
            required property var modelData
            appid:"ananta"
            name:modelData.id
            description:modelData.label
            onPressed:bridge.trigger(modelData)
        }
    }
    Connections {
        target:Hyprland
        function onRawEvent(event):void {
            if (event.name==="configreloaded") bridge.editor?.configurationReloaded()
        }
    }
}
