pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls.Basic as Controls
import "SettingsCatalog.js" as Catalog

Item {
    id: body
    required property var view
    readonly property var skin:view.skin
    readonly property string page:view.current
    readonly property var collection: modules.item || favorites.item
    readonly property var tuningPage: tuning.item
    readonly property var compositorPageItem: compositorView.item
    readonly property int launcherInset: launcherTabs.visible ? launcherTabs.y + launcherTabs.height + 4 : 0
    property real pagePhase: 1
    opacity: 0.84 + 0.16 * body.pagePhase
    transform: Translate { x: body.view.navDirection * 10 * (1 - body.pagePhase) }
    function resetScroll():void {
        if (scroll) scroll.contentY=0
        if (collection) collection.resetScroll()
        if (compositorView.status===Loader.Ready) compositorView.item.resetScroll()
    }
    function revealField():void {
        if (!view.highlight) return
        if (tuning.item) { tuning.item.reveal(view.highlight);return }
        if (compositorView.status===Loader.Ready) { compositorView.item.revealField();return }
        for (let i=0;i<groups.count;i++) {
            const line=groups.itemAt(i)?.find(view.highlight)
            if (!line) continue
            const y=line.mapToItem(column,0,0).y
            scroll.contentY=Math.max(0,Math.min(scroll.contentHeight-scroll.height,y-scroll.height*.33))
            return
        }
    }
    onPageChanged:{
        if(!scroll) return
        if(view.prefs.motion) {
            body.pagePhase=0
            enter.restart()
        } else body.pagePhase=1
        resetScroll()
    }
    MotionNumber {
        id:enter
        target:body
        property:"pagePhase"
        from:0
        to:1
        prefs:body.view.prefs
        token:"elementMove"
        base:145
        curveName:"expressiveFastEffects"
    }
    Loader {
        id:compositorView;anchors.fill:parent
        active:body.view.compositorPage
        sourceComponent:Component{SettingsCompositor {view:body.view}}
    }
    Loader {
        id: portable
        active: body.view.theme.portablePage && body.view.host.expanded
        anchors.fill: parent
        anchors.margins: 12
        anchors.leftMargin: body.skin.pad
        anchors.rightMargin: body.skin.pad
        sourceComponent: Component { PortableSettings { theme:body.view.theme; skin:body.skin } }
    }
    Loader {
        id: session
        active: body.page==="session"
        anchors.fill: parent
        anchors.margins: 12
        anchors.leftMargin: body.skin.pad
        anchors.rightMargin: body.skin.pad
        sourceComponent: Component { SessionOverview { theme:body.view.theme;skin:body.skin } }
    }
    Loader {
        id: shellUpdates
        active: body.page === "shellUpdates"
        anchors.fill: parent
        anchors.margins: 12
        anchors.leftMargin: body.skin.pad
        anchors.rightMargin: body.skin.pad
        sourceComponent: Component { ShellUpdatePage { theme: body.view.theme; skin: body.skin } }
    }
    Loader {
        id: tuning
        active: body.page==="tuning"
        anchors.fill:parent
        anchors.margins:12
        anchors.leftMargin:body.skin.pad
        anchors.rightMargin:Math.max(5,body.skin.pad-9)
        sourceComponent:Component {TuningPage {theme:body.view.theme;skin:body.skin}}
    }
    Loader {
        id:modules;active:body.page==="modules";anchors.fill:parent
        sourceComponent:Component {SettingsModules {view:body.view}}
    }
    LauncherTabs {
        id:launcherTabs
        visible:body.page==="menu" || body.page==="favorites"
        anchors.horizontalCenter:parent.horizontalCenter
        y:8
        width:Math.min(420,parent.width-2*body.skin.pad)
        corner:body.skin.corner
        theme:body.skin
        prefs:body.view.prefs
        favorites:body.page==="favorites"
        label:body.view.title
        onRequested: editFavorites => {
            if (editFavorites !== favorites) body.view.tab(editFavorites ? "favorites" : "menu")
        }
    }
    Loader {
        id:favorites;active:body.page==="favorites";anchors.fill:parent
        anchors.topMargin:body.launcherInset
        sourceComponent:Component {SettingsFavorites {view:body.view}}
    }
    Loader {
        id:logo;active:body.page==="launcherIcon";anchors.fill:parent
        sourceComponent:Component {
            Flickable {
                boundsBehavior:Flickable.StopAtBounds;clip:true
                contentWidth:width;contentHeight:icon.height+40
                Controls.ScrollBar.vertical:Controls.ScrollBar {}
                QtObject {
                    id:canvas
                    readonly property var model:body.view.host
                    readonly property color accent:body.skin.link
                    readonly property color accentText:body.skin.accentText
                    readonly property color faint:body.skin.muted
                    readonly property color chip:Qt.tint(body.skin.bg,body.skin.hovered)
                    readonly property color ink:body.skin.ink
                    readonly property string family:body.skin.family
                    readonly property string symbolFamily:body.skin.symbolFamily
                }
                LauncherIconSettings {
                    id:icon;theme:canvas
                    objectName:"settings-launcher-icon"
                    width:Math.min(640,parent.width-body.skin.pad*2);height:380
                    anchors.horizontalCenter:parent.horizontalCenter;y:17
                }
            }
        }
    }
    Loader {
        id: profiles
        active: body.page === "profiles"
        anchors.fill: parent
        anchors.leftMargin: body.skin.pad
        anchors.rightMargin: body.skin.pad
        anchors.topMargin: body.skin.mac ? 5 : 8
        anchors.bottomMargin: 14
        sourceComponent: Component { SettingsProfiles { view: body.view } }
    }
    Flickable {
        id:scroll
        anchors.fill:parent
        anchors.topMargin:body.launcherInset
        visible:!portable.active && !body.view.compositorPage && !profiles.active && !session.active && !shellUpdates.active && !tuning.active && !modules.active && !favorites.active && !logo.active
        boundsBehavior:Flickable.StopAtBounds
        clip:true
        contentWidth:width
        contentHeight:column.y+column.height+24
        Controls.ScrollBar.vertical:Controls.ScrollBar{width:7}
        Column {
            id:column
            x:Math.round((scroll.width-width)/2)
            y:body.skin.ubuntu?25:body.skin.mac?6:body.skin.kde?18:9
            width:Math.min(scroll.width-2*body.skin.pad,body.skin.ubuntu?596:body.skin.mac?655:body.skin.win?1000:820)
            spacing:body.skin.mac?15:body.skin.win?21:body.skin.ubuntu?23:16
            Loader {
                width:parent.width
                visible:active
                active:body.page==="colors" || body.page==="panels"
                sourceComponent:Component {SettingsAppearance {view:body.view}}
            }
            Loader {
                width:parent.width
                visible:active
                active:body.page==="looks"
                sourceComponent:Component {SettingsLooks {view:body.view}}
            }
            Loader {
                width:parent.width
                visible:active
                active:body.page==="languages"
                sourceComponent:Component {LanguageSettings {theme:body.view.theme;skin:body.skin}}
            }
            Loader {
                width:parent.width
                visible:active
                active:body.page==="wallpaper" || (body.skin.ubuntu && body.page==="colors")
                sourceComponent:Component {SettingsWalls {view:body.view}}
            }
            Loader {
                width:parent.width
                visible:active
                active:["overview","account","lock"].includes(body.page)
                sourceComponent:Component {
                    Column {
                        spacing:11
                        Row {
                            visible:body.page==="account"
                            spacing:16
                            RoundedArt {source:body.view.host.avatar;sampleWidth:170;radius:38;width:76;height:76}
                            DeskLabel {theme:body.skin;text:body.view.host.user;size:22;weight:635;anchors.verticalCenter:parent.verticalCenter}
                        }
                        DeskLabel {
                            objectName:"lock-availability"
                            visible:body.page==="lock" && (!body.view.host.tools.services.hasLock || body.view.host.tools.services.externalLock || !!body.view.host.guard.problem)
                            width:column.width;theme:body.skin
                            maximumLineCount:4;wrapMode:Text.WordWrap
                            size:body.skin.body
                            text:I18n.t(body.view.host.guard.problem) ||
                                (body.view.host.tools.services.externalLock ?
                                I18n.t("A prévia é da Ananta. O bloqueio da sessão usa o Hyprlock.") :
                                I18n.t("A prévia não protege sua sessão. Use o bloqueador de tela do seu desktop."))
                        }
                        DesktopSample {
                            visible:body.page!=="account"
                            width:Math.min(column.width,400);height:Math.round(width*.5625)
                            anchors.horizontalCenter:parent.horizontalCenter
                            view:body.view;path:body.view.host.activePath
                            mode:body.page==="lock"?"lock":"desktop"
                        }
                    }
                }
            }
            Repeater {
                id:groups
                model:body.view.sections[body.page] || []
                SettingsGroup {
                    required property var modelData
                    width:column.width;view:body.view;block:modelData
                }
            }
        }
    }
}
