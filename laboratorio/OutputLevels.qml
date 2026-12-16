pragma ComponentBehavior: Bound

import QtQuick
import Quickshell.Services.Pipewire

// A single monitor follows playback. It is unloaded while media is paused.
Item {
    id: levels
    property var samples:[]
    visible:false
    // Some sinks expose peaks before mute and volume are applied.
    PwObjectTracker { objects: meter.node ? [meter.node] : [] }
    PwNodePeakMonitor {
        id:meter
        node:Pipewire.defaultAudioSink
        enabled: !!node?.ready && !!node.audio && !node.audio.muted &&
            (!node.audio.volumes.length || node.audio.volume > 0)
        onEnabledChanged: if (!enabled) levels.samples=[]
        onNodeChanged: levels.samples=[]
    }
    Timer {
        interval:55
        repeat:true
        running:meter.enabled
        onTriggered: {
            const v=Math.min(1,Math.sqrt(Math.max(0,meter.peak || 0)))
            levels.samples=[v].concat(levels.samples.slice(0,119))
        }
    }
}
