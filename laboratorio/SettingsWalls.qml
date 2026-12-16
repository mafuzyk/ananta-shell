pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls.Basic as Controls

Column {
    id: wall
    required property var view
    readonly property var prefs:view.prefs
    readonly property var skin:view.skin
    readonly property var paths:{
        const selected=[view.host.activePath].concat(prefs.recent.filter(path=>prefs.knownImages.includes(path)),
            Object.values(prefs.systemFiles),prefs.wallpaperFiles)
        return Array.from(new Set(selected.filter(p=>p && p.startsWith("/")))).slice(0,12)
    }
    readonly property int columns:width<450?2:3
    spacing:8
    Row {
        width:parent.width
        DeskLabel {
            theme:wall.skin;text:wall.skin.ubuntu?I18n.t("Plano de fundo"):I18n.t("Papéis de parede")
            size:wall.skin.body+1;weight:680
            width:parent.width-choose.width;height:choose.height
        }
        SettingsButton {
            id:choose;skin:wall.skin;text:I18n.t("Adicionar imagem…")
            onClicked:wall.view.host.chooseLocal("image")
        }
    }
    Grid {
        columns:wall.columns
        spacing:6
        Repeater {
            model:wall.paths
            SettingsTile {
                required property string modelData
                view:wall.view
                width:Math.floor((wall.width-(wall.columns-1)*6)/wall.columns)
                height:Math.round(width*.618)
                path:modelData;hint:wall.view.host.nameOf(modelData)
                chosen:wall.view.host.activePath===modelData;checkmark:true
                onClicked: {
                    wall.view.host.select(modelData)
                    wall.prefs.remember(modelData)
                }
            }
        }
    }
    DeskLabel {
        visible:!!text
        theme:wall.skin;size:13;text:wall.view.theme.problem;color:wall.skin.error
        width:parent.width
    }
}
