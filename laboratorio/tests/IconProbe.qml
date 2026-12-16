pragma ComponentBehavior: Bound
import QtQuick
import Quickshell
import "Looks.js" as Looks

ShellRoot {
    id: test
    // TUNING_PROFILE
    // FILE_URL
    // ICON_ROUTING
    // FIND_AND_FAIL
    readonly property var iconFiles: ({atlas:"/sample/default.svg",fallback:"/sample/default extra.svg"})
    readonly property var appThemes: service
    readonly property var compositor: context
    readonly property var guard: guardMock
    readonly property bool desktopMode: context.identityValid
    QtObject {
        id: context
        property bool requested: true
        property bool identityValid: true
        property string backend: "hyprland"
        property string role: "attached"
        property int generation: 2
    }
    QtObject {
        id: guardMock
        property bool secure: false
        property bool locked: false
    }
    ApplicationThemes {
        id:service
        host:test
        entries: ["atlas","cafe","nova","fallback","atlas","/not-sent.svg","../private"]
            .concat(Array.from({length:130},(_,i) => "extra-"+i)).map(name=>({icon:name}))
    }
    Window {
        visible:true
        width:1920; height:1080
        color: backdrop.color
        Rectangle {
            id: backdrop
            anchors.fill:parent
            color:page.material ? colors.panelColor : style.bg
            // The same consumer used in the launcher. It is not a widget pasted onto the proof.
            SystemIcon {
                id: appIcon
                visible:false
                width:32; height:32
                host:test; theme:colors; skin:test.skins[test.index]
                name:"app:nova"
                entry:({icon:"nova"})
            }
            TuningPage {
                id:page
                anchors.centerIn:parent
                width:[1190,469,980,608,685][test.index];height:913
                theme:colors;skin:test.index?style:null
            }
        }
    }
    function proof():void {
        if (!folder || index>1) return
        saving=true
        if (!backdrop.grabToImage(result=>{
            if (backdrop.width!==1920 || backdrop.height!==1080 ||
                !result.saveToFile(folder+"/icons-"+(test.index?"en":"br")+".png")) test.fail("FHD")
            test.saving=false
        })) fail("grab")
    }
    function themed(id:string):bool {
        return !appIcon.drawn && appIcon.realUrl.endsWith("/"+id+"/48x48/apps/nova.svg") &&
            appIconUrl("atlas").endsWith("/"+id+"/48x48/apps/atlas.svg") &&
            iconUrl("extra-129").endsWith("/"+id+"/48x48/apps/extra-129.svg") &&
            iconUrl("fallback")==="file:///sample/default%20extra.svg" &&
            iconUrl("/some.svg")==="file:///some.svg" && appIconUrl("/some.svg")==="" &&
            appIconUrl("../not-a-key")===""
    }
    property int ticks:0
    property int waitFrom:0
    Timer {
        id:tick
        interval:90;repeat:true;running:true
        onTriggered:{
            if (++test.ticks>210) return test.fail("stuck "+service.error+" selected="+service.selected)
            if (prefs.error) return test.fail(prefs.error)
            if (!prefs.ready || test.saving) return
            const picker=test.find(page,"tune-appIconTheme")
            switch(test.step) {
            case 0:
                prefs.reduceMotion=true
                if (test.index) {
                    prefs.settingsTheme=test.skins[test.index]
                    prefs.settingsTone=test.index%2?"light":"dark"
                }
                I18n.language=test.index%2?"en":"pt-BR"
                if (service.busy || service.listed || service.selected || !service.allowed) return test.fail("default")
                page.reveal("appIconTheme")
                break
            case 1:
                if (!picker) return
                picker.forceActiveFocus()
                if (!picker.activeFocus || picker.displayText!==I18n.t("Padrão do sistema")) return test.fail("focus or language")
                picker.popup.open()
                break
            case 2:
                if (service.busy) return
                if (service.error || service.themes.length!==4 || picker.count!==5 || !picker.popup.visible)
                    return test.fail("catalog: "+service.error+"/"+picker.count)
                picker.popup.close()
                picker.activated(picker.options.findIndex(row=>row[0]==="Violet"))
                break
            case 3:
                if (service.busy || prefs.saving) return
                if (!test.themed("Violet") || picker.displayText!=="Violeta" || service.error)
                    return test.fail("Violet: "+service.error+" / "+service.selected+" / "+test.appIconUrl("atlas"))
                if (prefs.deviceOptions.appIconTheme!=="Violet" || JSON.stringify(prefs.appearance()).includes("Violet"))
                    return test.fail("export leak")
                const sample=test.find(page,"tune-icon-sample")
                if (!sample || sample.status===Image.Loading) return
                if (sample.status!==Image.Ready) return test.fail("image")
                test.proof()
                break
            case 4:
                prefs.reloadFromDisk()
                break
            case 5:
                if (service.busy || prefs.saving) return
                if (!test.themed("Violet") || prefs.setup.appIconTheme!=="Violet") return test.fail("disk")
                prefs.setTune("appIconTheme","Slow")
                test.waitFrom=test.ticks
                break
            case 6:
                if (test.ticks-test.waitFrom<3) return
                if (!service.busy || service.pathFor("atlas")) return test.fail("stale pending result")
                prefs.setTune("appIconTheme","Ocean")
                test.waitFrom=test.ticks
                break
            case 7:
                if (service.busy || test.ticks-test.waitFrom<7) return
                if (!test.themed("Ocean") || service.error) return test.fail("stale "+service.error)
                guardMock.secure=true
                break
            case 8:
                if (service.allowed || service.busy || service.themes.length ||
                    Object.keys(service.icons).length || !appIcon.drawn || appIcon.realUrl || picker.enabled) return test.fail("privacy")
                guardMock.secure=false
                break
            case 9:
                if (service.busy) return
                if (!test.themed("Ocean")) return test.fail("guard release")
                context.identityValid=false
                context.role="editor"
                context.generation++
                break
            case 10:
                if (service.allowed || service.busy || picker.enabled ||
                    test.iconUrl("atlas")!=="file:///sample/default.svg") return test.fail("peer gone")
                context.backend="none"
                context.requested=false
                break
            case 11:
                if (service.busy) return
                if (!service.allowed || !test.themed("Ocean")) return test.fail("explicit editor")
                prefs.setTune("appIconTheme","Empty")
                break
            case 12:
                if (service.busy) return
                if (service.error!=="no-match" || service.pathFor("atlas")) return test.fail("empty theme")
                prefs.setTune("appIconTheme","Missing")
                break
            case 13:
                if (service.busy) return
                const label=test.find(page,"tune-appIconTheme-status")
                if (service.error!=="missing" || test.iconUrl("atlas")!=="file:///sample/default.svg" ||
                    label?.text!==I18n.t("Tema ausente. Usando o padrão do sistema.")) return test.fail("missing")
                test.find(page,"tune-reset-appIconTheme").click()
                break
            default:
                if (prefs.saving) return
                if (service.busy || service.error || service.selected || service.pathFor("atlas") ||
                    prefs.deviceOptions.appIconTheme!==undefined || picker.displayText!==I18n.t("Padrão do sistema"))
                    return test.fail("reset "+service.selected+" "+service.error)
                console.info("PANELS_OK",test.skins[test.index],I18n.language,
                             "icons: profile/2 batches/late reply/withdrawal/fallback/reset")
                Qt.quit()
                return
            }
            ++test.step
        }
    }
}
