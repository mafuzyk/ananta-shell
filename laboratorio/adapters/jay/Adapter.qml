pragma ComponentBehavior: Bound
import QtQuick
import Quickshell.Wayland
import Quickshell.WindowManager
import "../../Observation.js" as Observation
import "ReadModel.js" as Model

QtObject {
    id: adapter
    required property var sessionContext
    readonly property var reader: Model.createReader()
    readonly property bool valid: reader.accepts(Observation.eligible(sessionContext,"jay"),sessionContext.generation)
    readonly property var snapshot: valid
        ? reader.read(sessionContext,WindowManager.windowsets,ToplevelManager.toplevels.values,
                      ToplevelManager.activeToplevel)
        : Observation.blank("jay",sessionContext.generation,"detached","wrong-context")

    function perform(action:string,targetId:string,generation:int):string {
        return !valid || generation!==sessionContext.generation ? "stale" : "unsupported"
    }
}
