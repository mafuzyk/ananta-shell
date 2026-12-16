pragma ComponentBehavior: Bound

import QtQuick
import Quickshell
import Quickshell.Services.Pipewire
import "PrivacyRules.js" as PrivacyRules

// Read-only privacy snapshot for the shell: microphone, camera and screen
// capture inferred from active PipeWire links, plus local screen recording from
// tools.screencast. PipeWire singletons are only touched in a verified,
// unlocked desktop session with indicators enabled and no editor recording;
// outside of that (editor, lab, lock screen) every PipeWire read is skipped,
// following the same late-access pattern as EnergyService.
Scope {
    id: service
    required property var tools

    readonly property var host: tools ? tools.host : null
    readonly property var prefs: tools ? tools.prefs : null
    readonly property bool desktop: tools?.services?.desktop === true
    readonly property bool locked: !!(host && host.guard && (host.guard.locked || host.guard.secure))
    readonly property bool recording: !!(tools && tools.recording)

    readonly property bool indicatorsEnabled: prefs?.setup?.privacyIndicators !== false
    readonly property bool allowed: desktop && !locked && !recording && indicatorsEnabled

    // Bumped when PipeWire objects change or by the guarded watcher below.
    property int revision: 0

    // Every PipeWire singleton read below is gated by allowed.
    readonly property bool pipewireReady: allowed ? Pipewire.ready === true : false
    readonly property var liveNodes: {
        if (!allowed || !pipewireReady) return []
        return Pipewire.nodes && Pipewire.nodes.values ? Pipewire.nodes.values : []
    }
    readonly property var liveLinks: {
        if (!allowed || !pipewireReady) return []
        return Pipewire.links && Pipewire.links.values ? Pipewire.links.values : []
    }
    // Only acquire metadata for connected endpoints. Without a tracker
    // Quickshell can report unbound objects indefinitely.
    PwObjectTracker {
        objects: {
            if (!service.allowed || !service.pipewireReady) return []
            const endpoints = new Set()
            for (const link of service.liveLinks) {
                if (!link) continue
                endpoints.add(link)
                if (link.source) endpoints.add(link.source)
                if (link.target) endpoints.add(link.target)
            }
            return Array.from(endpoints)
        }
    }
    readonly property var nodeTypes: allowed && pipewireReady ? PwNodeType : null
    readonly property var linkStates: allowed && pipewireReady ? PwLinkState : null
    readonly property bool localCast: allowed && tools?.screencast?.active === true

    readonly property var snapshot: {
        const _rev = revision
        if (!allowed) return PrivacyRules.emptySnapshot()
        return PrivacyRules.snapshot({
            ready: pipewireReady,
            nodes: liveNodes,
            links: liveLinks,
            nodeType: nodeTypes,
            linkState: linkStates,
            screencastActive: localCast
        })
    }

    readonly property bool active: snapshot.active === true
    readonly property bool microphone: snapshot.microphone === true
    readonly property bool camera: snapshot.camera === true
    readonly property bool sharing: snapshot.sharing === true
    readonly property string symbol: snapshot.symbol || ""

    readonly property var labels: {
        const keys = snapshot.labels || []
        const out = []
        for (let i = 0; i < keys.length; ++i) out.push(I18n.t(keys[i]))
        return out
    }
    readonly property string label: labels.join(" + ")
    readonly property string summary: labels.length
        ? I18n.t("Em uso: %1", [labels.join(", ")])
        : I18n.t("Nenhum acesso ativo pelo PipeWire")

    readonly property var items: {
        const raw = snapshot.items || []
        const out = []
        for (let i = 0; i < raw.length; ++i) {
            const item = raw[i]
            out.push({
                id: item.id,
                kind: item.kind,
                symbol: item.symbol,
                title: item.subject || I18n.t(item.subjectKey),
                detail: item.device ? I18n.t(item.detailKey) + " · " + item.device : I18n.t(item.detailKey),
                detailKey: item.detailKey,
                device: item.device,
                origin: item.origin,
                confidence: item.confidence
            })
        }
        return out
    }

    function touch(): void {
        revision += 1
    }

    onAllowedChanged: revision += 1

    // Link state changes (Paused -> Active) and late node properties do not
    // emit model signals, so a slow read-only refresh runs only while allowed.
    Timer {
        interval: 600
        repeat: true
        running: service.allowed && service.pipewireReady
        onTriggered: service.touch()
    }

    Connections {
        target: service.allowed ? Pipewire : null
        function onReadyChanged(): void { service.touch() }
    }
}
