import QtQuick
import Quickshell

ShellRoot {
    Timer {
        interval:1;running:true
        onTriggered:{
            for (const name of ["SettingsWindow","ThemeLab","UpdatesPanel","UpdateService","DesktopBar","SystemBar","LauncherSearch","ClassicLauncher","SpaceLauncher","Launcher","Overview","AppBrowser","SystemSearch","TrayStrip","AudioMixer","ConnectionPicker","AgendaService","Dashboard","CalendarFlyout","LocalImages","ScreenRecorder"]) {
               const c=Qt.createComponent(Qt.resolvedUrl(name+".qml"),Component.PreferSynchronous)
               if (c.status!==Component.Ready)  {console.error("PANELS_FAIL",name,c.errorString());Qt.exit(3);return}
            }
            console.info("PANELS_OK","components")
            Qt.quit()
        }
    }
}
