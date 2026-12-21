pragma ComponentBehavior: Bound

import QtQuick
import Quickshell
import Quickshell.Io
import Quickshell.Services.Pipewire

// The same capabilities drive the panel and keyboard actions. A demo is
// offered explicitly, never as the result of a request for protection.
Scope {
    id: services
    required property var host
    readonly property bool desktop: host.desktopMode && !!host.compositor?.identityValid &&
        ["managed","attached"].includes(host.compositor?.role) && !Quickshell.env("MAFU_NESTED")
    readonly property bool canChange: desktop && !host.guard.locked && !host.guard.secure && !host.tools?.recording
    readonly property real maxVolume: (host.profile.setup?.volumeLimit ?? 100)/100
    readonly property var sink: desktop ? Pipewire.defaultAudioSink : null
    readonly property var mic: desktop ? Pipewire.defaultAudioSource : null
    PwObjectTracker { objects: [services.sink,services.mic].filter(node=>!!node) }

    // This is explicitly transient. A look, reload or profile must never
    // leave the desktop inhibiting idle on the user's behalf.
    property bool keepAwake:false
    function toggleInhibit():void {
        if (canChange) keepAwake=!keepAwake
    }
    onCanChangeChanged: if (!canChange) keepAwake=false
    readonly property string loginSession: Quickshell.env("ANANTA_DAILY_LOCK") || ""
    readonly property bool externalLock: desktop && (host.hyprlandDaily===true || host.portableDaily===true) && /^[a-zA-Z0-9_-]{1,64}$/.test(loginSession)
    readonly property bool hasLock: externalLock || (host.guard.canLock && !!host.guard.serviceDir)
    function lockFailure():void {
        host.guard.problem="O Hyprlock não confirmou o bloqueio. Confira a sessão."
        host.notices.feedback(I18n.t("Tela de bloqueio"),I18n.t(host.guard.problem))
    }
    Process {
        id: loginLock
        command:[Quickshell.env("ANANTA_LOGINCTL") || "loginctl","lock-session",services.loginSession]
        onExited: code => { if (code!==0 && services.externalLock) services.lockFailure() }
    }
    readonly property string lockAction: hasLock ? "lock" : "lock-preview"
    readonly property string lockLabel: hasLock ? I18n.t("Bloquear tela") : I18n.t("Ver prévia do bloqueio")
    readonly property string lockGlyph: hasLock ? "lock" : "visibility"

    function requestLock():void {
        const guard=host.guard
        if (guard.locked || guard.secure) return
        if (externalLock && canChange && !loginLock.running) {
            host.tools.dismiss()
            host.expanded=false
            guard.problem=""
            loginLock.running=true
            return
        }
        if (guard.canLock) {
            guard.start()
            return
        }
        guard.problem="A Ananta não bloqueou a tela. Use o bloqueador da sua sessão."
        host.tools.action("lock-settings",true)
    }
    function setVolume(input:bool, volume:real):void {
        if (!canChange || !Number.isFinite(volume)) return
        const audio=(input ? mic : sink)?.audio
        if (!audio) return
        audio.volume=Math.min(input?1:maxVolume,Math.max(0,volume))
        if (!input && volume>0 && (host.profile.setup?.volumeUnmute??true)) audio.muted=false
    }
    function stepVolume(input:bool, direction:int):void {
        const audio=(input?mic:sink)?.audio
        if (!audio || !canChange || !direction) return
        setVolume(input,audio.volume+(direction>0?1:-1)*(host.profile.setup?.volumeStep ?? 5)/100)
    }
    function toggleMute(input:bool):void {
        if (!host.desktopMode || host.guard.locked || host.guard.secure) return
        const audio=(input ? mic : sink)?.audio
        if (typeof audio?.muted!=="boolean") {
            host.notices.feedback(input ? I18n.t("Microfone indisponível") : I18n.t("Áudio indisponível"),"")
            return
        }
        if (canChange) audio.muted=!audio.muted
    }
}
