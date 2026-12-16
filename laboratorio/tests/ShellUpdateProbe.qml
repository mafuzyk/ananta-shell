pragma ComponentBehavior: Bound
import QtQuick
import Quickshell

ShellRoot {
    id: test
    readonly property var shellUpdates: updater
    readonly property var profile: prefs
    readonly property var palette: ({primary:"#eab9f3",source_color:"#eab9f3"})
    readonly property bool follow: true
    readonly property string activePath: ""
    readonly property string selectedScheme: "tonal-spot"
    readonly property string folder: Quickshell.env("ANANTA_SHOTS") || ""
    property int step: 0
    property bool saving: false
    FontLoader { id:symbols; source:Qt.resolvedUrl("fontes/icons.woff2") }
    FontLoader { id:regular; source:Qt.resolvedUrl("fontes/sans-web.woff2") }
    QtObject {
        id: prefs
        property bool motion: false
        property string settingsSkin: "fluent"
        property string settingsAccent: "auto"
        property string settingsDensity: "normal"
        property bool dynamicColors: false
        function darkFor(name: string): bool {return name === "breeze"}
    }
    QtObject {
        id: colors
        readonly property var model: test
        readonly property string family: regular.name || "Noto Sans"
        readonly property string symbolFamily: symbols.name || "Noto Sans"
        property color accent: "#eab9f3"
        property color ink: "#f0ebfa"
        property color panelColor: "#241528"
        property int curve: 24
    }
    ShellUpdateService { id: updater; available: true }
    SettingsStyle { id: nativeSkin; theme: colors }
    Window {
        visible: true
        width: 946; height: 476
        Rectangle {
            id: frame
            width: page.skin ? 456 : 946
            height: parent.height
            color: page.skin ? nativeSkin.bg : colors.panelColor
            ShellUpdatePage { id: page; anchors.fill: parent; theme: colors }
        }
    }
    function find(item: var, key: string): var {
        if (!item?.visible) return null
        if (item.objectName === "shell-update-"+key) return item
        for (const c of item.children || []) {
            const child = find(c, key)
            if (child) return child
        }
        return null
    }
    function fail(msg: string): void {
        console.error("PANELS_FAIL", step, msg, updater.error, page.headline())
        tick.stop()
        Qt.exit(3)
    }
    function press(name: string): void {
        const button = find(page, name)
        if (!button?.enabled) return fail("missing "+name)
        button.click()
    }
    function shot(name: string): void {
        if (!folder) return
        saving = true
        if (!frame.grabToImage(result => {
            if (!result.saveToFile(folder + "/shell-update-" + name + ".png")) test.fail("saving")
            test.saving = false
        })) fail("capture")
    }
    Timer {
        id: tick
        interval: 90; repeat: true; running: true
        onTriggered: {
            if (test.saving || updater.busy) return
            const status = test.find(page, "status")
            if (!status || status.truncated) return test.fail("headline")
            switch (test.step) {
            case 0:
                if (updater.completed !== "info" || updater.canInstall) return test.fail("startup")
                test.press("check")
                break
            case 1:
                if (!updater.canInstall || status.text !== "Atualização disponível") return test.fail("offer")
                test.shot("offer")
                break
            case 2:
                test.press("install")
                if (updater.busy || !page.confirming) return test.fail("confirmation")
                I18n.language = "en"
                page.skin = nativeSkin
                break
            case 3:
                if (!test.find(page,"cancel").activeFocus || status.text !== "Install this build from GitHub?")
                    return test.fail("safe focus")
                test.shot("confirm")
                break
            case 4:
                test.press("cancel")
                if (page.confirming || updater.busy || !updater.canInstall) return test.fail("cancel")
                test.press("install")
                test.press("confirm")
                break
            case 5:
                if (updater.completed !== "apply" || !updater.canPin || updater.canInstall ||
                    !updater.info.previous) return test.fail("install")
                test.shot("installed")
                break
            case 6:
                test.press("pin")
                test.press("confirm")
                break
            case 7:
                if (updater.completed !== "pin" || updater.canPin) return test.fail("login pin")
                test.press("rollback")
                test.press("cancel")
                test.press("rollback")
                test.press("confirm")
                break
            case 8:
                if (updater.completed !== "rollback" || !updater.canPin) return test.fail("rollback")
                test.press("check")
                break
            case 9:
                if (updater.error !== "network" || updater.canInstall || !test.find(page, "rollback"))
                    return test.fail("offline")
                test.press("check")
                break
            case 10:
                if (updater.canInstall || status.text !== "Ananta is up to date") return test.fail("current")
                test.press("rollback")
                updater.available = false
                updater.start("check")
                if (page.confirming || updater.busy || test.find(page, "confirm")) return test.fail("locked")
                prefs.settingsSkin = "breeze"
                updater.available = true
                break
            case 11:
                if (updater.completed !== "info") return test.fail("unlock")
                test.press("check")
                break
            case 12:
                if (updater.error !== "invalid" || updater.canInstall) return test.fail("invalid response")
                test.press("check")
                break
            case 13:
                test.press("install")
                test.press("confirm")
                break
            case 14:
                if (updater.error !== "network" || updater.canInstall || !test.find(page, "rollback"))
                    return test.fail("lost connection during download")
                page.readLocal()
                break
            case 15:
                if (updater.error !== "managed" || test.find(page, "check") || test.find(page, "rollback"))
                    return test.fail("system-managed copy")
                console.info("PANELS_OK Shell updates, PT/EN, check, confirmation, cancel, install, pin, rollback, offline, lock, invalid reply, interrupted download and system-managed copy")
                stop()
                Qt.quit()
                break
            }
            ++test.step
        }
    }
}
