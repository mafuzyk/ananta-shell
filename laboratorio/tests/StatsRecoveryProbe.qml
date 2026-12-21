import QtQuick
import Quickshell

ShellRoot {
    id: test
    SystemStats { id: stats; active: true }
    property int step: 0
    Timer {
        interval:100; repeat:true; running:true
        onTriggered: {
            if (test.step===0 && stats.exhausted) {
                if (stats.restartCount!==3 || stats.ready) return Qt.exit(3)
                stats.active=false
                test.step=1
            } else if (test.step===1) {
                stats.active=true
                test.step=2
            } else if (test.step===2 && stats.ready && stats.cpu===23) {
                stats.active=false
                if (stats.restartCount || stats.exhausted) return Qt.exit(4)
                console.info("PANELS_OK bounded stats recovery, manual reopen and fresh sample")
                Qt.quit()
            }
        }
    }
    Timer { interval:18000; running:true; onTriggered:Qt.exit(5) }
}
