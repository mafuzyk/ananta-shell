pragma ComponentBehavior: Bound

import QtQuick
import Quickshell
import Quickshell.Io
import Quickshell.Services.Pam
import Quickshell.Wayland

Scope {
    id: guard
    required property var host
    required property var theme
    readonly property bool canLock: host.jayServices && host.compositor.role === "managed" && !Quickshell.env("MAFU_NESTED")
    onCanLockChanged: if (canLock && !serviceDir && !probe.running) probe.check()
    // Hyprlock is a different Wayland client. `external` suppresses private UI
    // while it starts/runs; `externalConfirmed` is only set after the supervisor
    // reads locked=true directly from the compositor.
    property bool external: false
    property bool externalConfirmed: false
    readonly property bool locked: session.locked || external
    onExternalChanged: {
        if (!external) {
            externalConfirmed = false
            return
        }
        host.expanded = false
        host.folderDialog = false
        if (!host.tools.unsavedNote) host.tools.dismiss()
    }
    readonly property bool secure: session.secure || (external && externalConfirmed)
    readonly property bool waiting: auth.active && !auth.responseRequired
    property string message: ""
    property string problem: ""
    property string serviceDir: ""
    property bool prompted: false
    property var sender: null
    property int attempts: 0
    signal resetInputs()

    // Select a system service, never a profile-supplied PAM configuration.
    readonly property var directories: ["/etc/pam.d", "/usr/share/defaults/pam.d", "/usr/lib/pam.d"]
    Process {
        id: probe
        property int choice: 0
        function check(): void {
            if (choice === guard.directories.length) {
                guard.problem = "Serviço de autenticação do sistema indisponível."
                return
            }
            // Never assume a test binary at a fixed /usr/bin path exists
            // (NixOS, image-based distros). Python is a shell dependency and
            // checks the exact fixed path without a shell or profile input.
            command = [
                Quickshell.env("ANANTA_PYTHON") || "python3",
                "-ISB", "-c",
                "import os,sys; sys.exit(0 if os.access(sys.argv[1], os.R_OK) else 1)",
                guard.directories[choice] + "/login"
            ]
            probeGuard.restart()
            running = true
        }
        onExited: code => {
            probeGuard.stop()
            if (code === 0) guard.serviceDir = guard.directories[choice]
            else { ++choice; Qt.callLater(probe.check) }
        }
    }
    Timer {
        id: probeGuard
        interval: 3000
        onTriggered: {
            probe.running = false
            if (!guard.serviceDir) guard.problem = "Serviço de autenticação do sistema indisponível."
        }
    }

    function start(): void {
        if (locked || !canLock) return
        if (!serviceDir) {
            problem = "Bloqueio indisponível. Verifique o serviço de autenticação."
            host.tools.action("lock-settings", true)
            return
        }
        problem = ""
        message = ""
        attempts = 0
        host.folderDialog = false
        host.expanded = false
        host.tools.dismiss()
        session.locked = true
        if (!session.locked) {
            problem = "O Jay não confirmou o bloqueio. Verifique a permissão da shell."
            host.tools.action("lock-settings", true)
        }
    }

    function clear(): void {
        sender = null
        prompted = false
        resetInputs()
    }
    function submit(input: var): void {
        if (!secure || !locked || waiting || !input.length) return
        message = ""
        if (auth.active && auth.responseRequired) {
            auth.respond(input.text)
            clear()
            return
        }
        // The text stays in the masked field until the first PAM prompt.
        sender = input
        if (!auth.start()) {
            clear()
            message = "Não foi possível iniciar a autenticação."
        }
    }
    PamContext {
        id: auth
        config: "login"
        configDirectory: guard.serviceDir || "/etc/pam.d"
        // PamContext uses the current uid. No name or password travels through IPC.
        onPamMessage: {
            if (!responseRequired || !guard.secure) return
            if (guard.sender && guard.sender.length && !responseVisible) {
                respond(guard.sender.text)
                guard.clear()
            } else {
                guard.clear()
                guard.prompted = true
                guard.message = "O sistema pediu outra confirmação."
            }
        }
        onCompleted: result => {
            guard.clear()
            if (!guard.secure || !guard.locked) return
            if (result === PamResult.Success) {
                guard.message = ""
                session.locked = false
            } else {
                guard.attempts++
                guard.message = result === PamResult.Failed ? "Senha incorreta. Tente novamente."
                    : result === PamResult.MaxTries ? "Aguarde antes de tentar de novo."
                    : "Falha ao verificar com o sistema."
            }
        }
        onError: {
            guard.clear()
            guard.message = "Falha na autenticação do sistema."
        }
    }
    WlSessionLock {
        id: session
        onLockStateChanged: {
            if (!locked) {
                if (auth.active) auth.abort()
                guard.clear()
            }
        }
        WlSessionLockSurface {
            id: surface
            color: "#100f19"
            LockView {
                anchors.fill: parent
                host: guard.host
                theme: guard.theme
                guard: guard
                focus: true
            }
        }
    }
}
