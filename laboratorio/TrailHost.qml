pragma ComponentBehavior: Bound
import QtQuick

ToolView {
    id:host
    enabled: !tools.covering
    view: (tools.contentPage === "trail") ? "TrailGame" : ""
    onLoaded:{
        item.best=tools.prefs.trailBest
        item.scoreChangedByUser.connect(tools.prefs.recordTrail)
        item.closed.connect(tools.dismiss)
        item.enter()
    }
}
