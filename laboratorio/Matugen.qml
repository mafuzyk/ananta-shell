import QtQuick
import Quickshell
import Quickshell.Io
import "Looks.js" as Looks

// Extrai uma paleta Material 3 de um papel de parede local usando o Matugen.
// O processo roda sempre com --dry-run e uma configuração própria deste
// componente, então nenhum template ou configuração do usuário é tocado.
Item {
    id: root

    visible: false
    width: 0
    height: 0

    // Contrato público.
    property string wallpaper: ""
    property string scheme: "tonal-spot"
    property string mode: "dark"
    property bool oled: false
    property bool follow: true

    property bool busy: false
    property string error: ""
    property var colors: ({
        primary: "#c1c1ff",
        secondary: "#c6c4dd",
        tertiary: "#e9b9d3",
        primary_container: "#404178",
        on_primary: "#292a60",
        surface: "#131318",
        on_surface: "#e5e1e9",
        surface_container_highest: "#35343a",
        source_color: "#25265c"
    })
    property string appliedPath: ""
    property string appliedScheme: ""
    property string appliedMode: "dark"
    property bool appliedOled: false
    property int debounceMs: 200

    function _effectiveMode() {
        return mode === "light" ? "light" : "dark"
    }

    // Use a successful preview without starting the same extraction again.
    function acceptPreview(palette, paletteMode) {
        if (!follow || !palette || !wallpaper) return
        _cancel()
        var resolvedMode = (paletteMode === "light" || paletteMode === "dark") ? paletteMode : _effectiveMode()
        // _cancel() also cancelled any queued extraction for this key.
        _lastAutomaticKey = resolvedMode === _effectiveMode() ? _automaticKey() : ""
        appliedPath = wallpaper
        appliedScheme = scheme
        appliedMode = resolvedMode
        appliedOled = root.oled
        colors = root.oled ? Looks.withOled(palette, resolvedMode) : palette
        error = ""
        if (resolvedMode !== _effectiveMode())
            Qt.callLater(root._scheduleAutomatic)
    }

    readonly property var _schemes: ["tonal-spot", "expressive", "vibrant", "fidelity", "content", "rainbow", "neutral", "fruit-salad", "monochrome"]

    // Caminho absoluto do matugen.toml que acompanha este componente.
    readonly property string _configPath: {
        var resolved = String(Qt.resolvedUrl("matugen.toml"))
        if (resolved.indexOf("file://") === 0) {
            resolved = resolved.substring(7)
            try {
                resolved = decodeURIComponent(resolved)
            } catch (e) {
                // Mantém o caminho bruto caso a decodificação falhe.
            }
        }
        return resolved
    }

    property int _requestId: 0
    property int _runningId: 0
    property bool _pending: false
    property bool _timedOut: false
    property string _runningWallpaper: ""
    property string _runningMode: "dark"
    property string _lastAutomaticKey: ""

    function refresh() {
        root._queue(true)
    }

    function _schemeProblem(value) {
        if (root._schemes.indexOf(value) !== -1)
            return ""
        return "Esquema de cores não suportado: \"" + value + "\"."
    }

    function _wallpaperProblem(path) {
        if (path.length === 0)
            return "Nenhum papel de parede definido."
        if (path.charAt(0) !== "/")
            return "O caminho do papel de parede precisa ser absoluto."
        return ""
    }

    function _automaticKey() {
        return root.wallpaper + "\u001f" + root.scheme + "\u001f" + root._effectiveMode() + "\u001f" + (root.oled ? "oled" : "standard")
    }

    function _scheduleAutomatic() {
        if (!root.follow)
            return

        var key = root._automaticKey()
        if (key === root._lastAutomaticKey)
            return

        root._lastAutomaticKey = key

        // Sem papel de parede definido, apenas mantém a paleta atual.
        if (root.wallpaper.length === 0)
            return

        root._queue(false)
    }

    function _queue(manual) {
        // Qualquer pedido novo invalida um resultado que ainda esteja em voo.
        root._requestId += 1
        debounce.stop()
        root._pending = false

        var problem = root._wallpaperProblem(root.wallpaper)
        if (problem.length === 0)
            problem = root._schemeProblem(root.scheme)

        if (problem.length > 0) {
            root._abortProcess()
            root.busy = false
            root.error = problem
            return
        }

        if (!manual && !root.follow)
            return

        root.busy = true
        root.error = ""
        root._pending = true
        debounce.restart()
    }

    function _startLatest() {
        debounce.stop()

        if (matugenProcess.running) {
            root._pending = true
            return
        }

        var problem = root._wallpaperProblem(root.wallpaper)
        if (problem.length === 0)
            problem = root._schemeProblem(root.scheme)

        if (problem.length > 0) {
            root._pending = false
            root.busy = false
            root.error = problem
            return
        }

        root._pending = false
        root._timedOut = false
        root._runningId = root._requestId
        root._runningWallpaper = root.wallpaper
        root._runningMode = root._effectiveMode()

        matugenProcess.command = [
            "matugen",
            "--dry-run",
            "-c", root._configPath,
            "--source-color-index", "0",
            "--mode", root.mode === "light" ? "light" : "dark",
            "--type", "scheme-" + root.scheme,
            "--json", "hex",
            "image", root.wallpaper
        ]
        matugenProcess.running = true
        timeout.restart()
    }

    function _abortProcess() {
        timeout.stop()
        if (matugenProcess.running)
            matugenProcess.running = false
    }

    function _cancel() {
        root._requestId += 1
        debounce.stop()
        root._pending = false
        root.busy = false
        root._abortProcess()
    }

    function _stripAnsi(value) {
        return String(value || "").replace(/\u001b\[[0-9;]*m/g, "")
    }

    function _exitErrorMessage(exitCode, stderrText) {
        var text = root._stripAnsi(stderrText).toLowerCase()

        if (text.indexOf("config file") !== -1 || text.indexOf("could not find the provided config") !== -1)
            return "A configuração local do Matugen não foi encontrada."
        if (text.indexOf("is a directory") !== -1)
            return "O caminho informado é uma pasta, não uma imagem."
        if (text.indexOf("permission denied") !== -1)
            return "Sem permissão para ler o papel de parede."
        if (text.indexOf("failed to decode image") !== -1 || text.indexOf("unexpected end of file") !== -1)
            return "Não foi possível ler a imagem do papel de parede."
        if (text.indexOf("no such file or directory") !== -1)
            return "Papel de parede não encontrado."
        if (exitCode === 127)
            return "O Matugen não está instalado ou não foi encontrado."

        return "Não foi possível extrair as cores do papel de parede."
    }

    function _parsePalette(stdoutText, paletteMode) {
        var parsed = null
        try {
            parsed = JSON.parse(String(stdoutText || ""))
        } catch (e) {
            return null
        }

        if (!parsed || typeof parsed !== "object" || !parsed.colors)
            return null

        var wanted = paletteMode === "light" ? "light" : "dark"
        var fallback = wanted === "light" ? "dark" : "light"
        var keys = [
            "primary", "secondary", "tertiary", "primary_container",
            "on_primary", "surface", "on_surface",
            "surface_container_highest", "source_color"
        ]
        var palette = {}

        for (var i = 0; i < keys.length; ++i) {
            var key = keys[i]
            var group = null
            if (key === "source_color")
                group = parsed.source_color || parsed.colors.source_color
            else
                group = parsed.colors[key]

            var value = ""
            if (typeof group === "string") {
                value = group
            } else if (group && typeof group === "object") {
                var variant = group[wanted] || group[fallback]
                if (typeof variant === "string")
                    value = variant
                else if (variant && typeof variant === "object" && typeof variant.color === "string")
                    value = variant.color
            }
            if (typeof value !== "string" || !/^#[0-9a-fA-F]{6}$/.test(value))
                return null

            palette[key] = value.toLowerCase()
        }

        return palette
    }

    function _finish(exitCode, stdoutText, stderrText) {
        timeout.stop()

        var timedOut = root._timedOut
        root._timedOut = false
        var finishedId = root._runningId

        if (finishedId !== root._requestId) {
            // Resultado de uma troca anterior: nunca aplica por cima da atual.
            if (!debounce.running && root._pending)
                Qt.callLater(root._startLatest)
            return
        }

        root._pending = false

        if (timedOut) {
            root.busy = false
            root.error = "O Matugen demorou demais para responder."
            return
        }

        if (exitCode !== 0) {
            root.busy = false
            root.error = root._exitErrorMessage(exitCode, stderrText)
            return
        }

        var palette = root._parsePalette(stdoutText, root._runningMode)
        if (palette === null) {
            root.busy = false
            root.error = "O Matugen retornou uma paleta de cores inválida."
            return
        }
        if (root.oled)
            palette = Looks.withOled(palette, root._runningMode)

        root.colors = palette
        root.appliedScheme = root.scheme
        root.appliedMode = root._runningMode
        root.appliedOled = root.oled
        root.appliedPath = root._runningWallpaper
        root.error = ""
        root.busy = false
    }

    Timer {
        id: debounce
        interval: root.debounceMs
        repeat: false
        onTriggered: root._startLatest()
    }

    Timer {
        id: timeout
        interval: 15000
        repeat: false
        onTriggered: {
            if (matugenProcess.running) {
                root._timedOut = true
                matugenProcess.running = false
                return
            }

            if (!root.busy)
                return

            // O processo não chegou a iniciar (por exemplo, Matugen ausente).
            root._requestId += 1
            root._pending = false
            root.busy = false
            root.error = "Não foi possível executar o Matugen."
        }
    }

    Process {
        id: matugenProcess

        stdout: StdioCollector {
            id: stdoutCollector
            waitForEnd: true
        }

        stderr: StdioCollector {
            id: stderrCollector
            waitForEnd: true
        }

        onExited: (exitCode, exitStatus) => {
            root._finish(exitCode, stdoutCollector.text, stderrCollector.text)
        }
    }

    onWallpaperChanged: root._scheduleAutomatic()
    onSchemeChanged: root._scheduleAutomatic()
    onModeChanged: root._scheduleAutomatic()
    onOledChanged: {
        if (root.oled && root.colors)
            root.colors = Looks.withOled(root.colors, root.appliedMode)
        root._scheduleAutomatic()
    }

    onFollowChanged: {
        if (root.follow) {
            // Reativar deve refazer a extração mesmo com os mesmos valores.
            root._lastAutomaticKey = ""
            root._scheduleAutomatic()
        } else {
            // Desligar mantém a paleta atual e descarta pedidos em andamento.
            root._cancel()
        }
    }

    Component.onCompleted: {
        if (root.follow)
            root._scheduleAutomatic()
    }
}
