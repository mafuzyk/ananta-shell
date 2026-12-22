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
                if (!test.find(page, "channel-stable") || !test.find(page, "channel-beta") ||
                    !test.find(page, "channel-nightly") || !test.find(page, "channel-stable").current ||
                    test.find(page, "channel-beta").current || page.channel !== "stable" ||
                    updater.info.channel !== "stable") return test.fail("channel state")
                if (!test.find(page, "notes-empty") || test.find(page, "notes-text"))
                    return test.fail("notes empty startup")
                if (test.find(page, "channel-current").text.indexOf("stable") < 0 ||
                    test.find(page, "channel-current").text.indexOf("main") < 0)
                    return test.fail("channel copy")
                test.press("channel-beta")
                if (!page.confirming || updater.busy || updater.info.channel !== "stable" ||
                    test.find(page, "channel-beta").current || !test.find(page, "channel-stable").current)
                    return test.fail("channel confirmation")
                break
            case 1:
                if (status.text !== "Mudar de canal?" || !test.find(page, "cancel").activeFocus ||
                    test.find(page, "confirm").text !== "Usar este canal" ||
                    test.find(page, "detail").text.indexOf("beta") < 0)
                    return test.fail("channel confirmation copy")
                test.shot("channel-confirm")
                test.press("cancel")
                if (page.confirming || updater.info.channel !== "stable") return test.fail("channel cancel")
                test.press("channel-beta")
                test.press("confirm")
                if (!updater.busy || updater.info.channel !== "stable" || updater.changingChannel !== "beta")
                    return test.fail("channel not optimistic")
                break
            case 2:
                if (updater.completed !== "channel" || updater.info.channel !== "beta" ||
                    page.channel !== "beta" || !test.find(page, "channel-beta").current ||
                    test.find(page, "channel-stable").current) return test.fail("channel change")
                if (status.text !== "Canal de atualização alterado") return test.fail("channel changed copy")
                test.shot("channel-beta")
                test.press("check")
                break
            case 3: {
                const notes = test.find(page, "notes-text")
                if (!updater.canInstall || updater.info.channel !== "beta" ||
                    status.text !== "Atualização disponível" || !notes ||
                    notes.textFormat !== Text.PlainText || notes.text.indexOf("<b>Beta</b>") < 0 ||
                    notes.text.indexOf("<script>") < 0 ||
                    updater.info.notesTruncated !== false || test.find(page, "notes-limited"))
                    return test.fail("check notes")
                if (test.find(page, "detail").text.indexOf("beta") < 0) return test.fail("offer channel")
                test.shot("offer")
                test.press("install")
                if (updater.busy || !page.confirming) return test.fail("confirmation")
                I18n.language = "en"
                page.skin = nativeSkin
                break
            }
            case 4:
                if (!test.find(page, "cancel").activeFocus || status.text !== "Install this build from GitHub?")
                    return test.fail("safe focus")
                test.shot("confirm")
                break
            case 5:
                test.press("cancel")
                if (page.confirming || updater.busy || !updater.canInstall) return test.fail("cancel")
                test.press("install")
                test.press("confirm")
                break
            case 6:
                if (updater.completed !== "apply" || !updater.canPin || updater.canInstall ||
                    !updater.info.previous || updater.info.channel !== "beta" ||
                    !test.find(page, "notes-text") ||
                    test.find(page, "notes-text").textFormat !== Text.PlainText)
                    return test.fail("install")
                if (status.text !== "Installation complete") return test.fail("install copy")
                test.shot("installed")
                break
            case 7:
                test.press("pin")
                test.press("confirm")
                break
            case 8:
                if (updater.completed !== "pin" || updater.canPin) return test.fail("login pin")
                test.press("rollback")
                test.press("cancel")
                test.press("rollback")
                test.press("confirm")
                break
            case 9:
                if (updater.completed !== "rollback" || !updater.canPin ||
                    updater.info.channel !== "beta") return test.fail("rollback")
                test.press("check")
                break
            case 10:
                if (updater.error !== "network" || updater.canInstall || !test.find(page, "rollback") ||
                    !test.find(page, "notes-error") || !test.find(page, "channel-beta"))
                    return test.fail("offline")
                if (test.find(page, "notes-error").text !== "Couldn’t load the release notes.")
                    return test.fail("notes error copy")
                test.press("check")
                break
            case 11:
                if (updater.canInstall || status.text !== "Ananta is up to date" ||
                    !test.find(page, "notes-empty") ||
                    test.find(page, "notes-empty").text !== "This build has no release notes.")
                    return test.fail("current")
                test.press("rollback")
                updater.available = false
                updater.start("check")
                if (page.confirming || updater.busy || test.find(page, "confirm")) return test.fail("locked")
                prefs.settingsSkin = "breeze"
                updater.available = true
                break
            case 12:
                if (updater.completed !== "info" || updater.info.channel !== "beta" ||
                    !test.find(page, "channel-beta").current) return test.fail("unlock")
                test.press("check")
                break
            case 13:
                if (updater.error !== "invalid" || updater.canInstall) return test.fail("invalid response")
                test.press("check")
                break
            case 14:
                if (!updater.canInstall || !test.find(page, "notes-empty")) return test.fail("check without notes")
                test.press("install")
                test.press("confirm")
                break
            case 15:
                if (updater.error !== "network" || updater.canInstall || !test.find(page, "rollback"))
                    return test.fail("lost connection during download")
                if (test.find(page, "notes-empty") || !test.find(page, "notes-error"))
                    return test.fail("notes after interrupted download")
                test.press("channel-nightly")
                if (!page.confirming || updater.busy || updater.info.channel !== "beta")
                    return test.fail("nightly confirmation")
                break
            case 16:
                if (!test.find(page, "cancel").activeFocus) return test.fail("nightly safe focus")
                test.press("confirm")
                if (!updater.busy || updater.info.channel !== "beta" ||
                    updater.changingChannel !== "nightly") return test.fail("nightly not optimistic")
                break
            case 17:
                if (updater.completed !== "channel" || updater.info.channel !== "nightly" ||
                    !test.find(page, "channel-nightly").current ||
                    status.text !== "Update channel changed") return test.fail("nightly channel")
                test.press("check")
                break
            case 18:
                if (updater.error !== "nochannel" || updater.canInstall || !test.find(page, "rollback") ||
                    !test.find(page, "notes-error") ||
                    status.text !== "Couldn’t finish the update") return test.fail("missing channel branch")
                if (test.find(page, "detail").text !==
                    "The selected channel branch doesn’t exist on GitHub. Pick another channel and check again.")
                    return test.fail("nochannel copy")
                test.press("check")
                break
            case 19:
                if (updater.completed !== "check" || !updater.canInstall ||
                    updater.info.channel !== "nightly" || !test.find(page, "notes-empty"))
                    return test.fail("nightly offer")
                test.press("install")
                test.press("confirm")
                break
            case 20:
                if (updater.error !== "nochannel" || updater.canInstall || !test.find(page, "rollback") ||
                    !test.find(page, "notes-error") || !test.find(page, "channel-nightly").current ||
                    status.text !== "Couldn’t finish the update")
                    return test.fail("apply missing channel branch rollback")
                if (test.find(page, "detail").text !==
                    "The selected channel branch doesn’t exist on GitHub. Pick another channel and check again.")
                    return test.fail("apply nochannel copy")
                test.press("check")
                break
            case 21:
                if (updater.completed !== "check" || !updater.canInstall ||
                    updater.info.channel !== "nightly" || updater.info.notesTruncated !== true ||
                    !test.find(page, "notes-limited") || test.find(page, "notes-empty") ||
                    !test.find(page, "notes-text") ||
                    test.find(page, "notes-text").text !== "Notas resumidas do canal noturno." ||
                    test.find(page, "notes-limited").text !== "Notes limited to 8192 bytes.")
                    return test.fail("truncated notes flag")
                test.shot("truncated-notes")
                page.readLocal()
                break
            case 22:
                if (updater.error !== "managed" || test.find(page, "check") || test.find(page, "rollback"))
                    return test.fail("system-managed copy")
                if (test.find(page, "channel-stable") || test.find(page, "notes-text") ||
                    test.find(page, "notes-limited"))
                    return test.fail("managed hides channels")
                console.info("PANELS_OK Shell updates channels stable/beta/nightly, PT/EN, notes with truncation flag, check, confirmation, cancel, install, pin, rollback, offline, lock, invalid reply, interrupted download, missing channel branch on check and apply, and system-managed copy")
                stop()
                Qt.quit()
                break
            }
            ++test.step
        }
    }
}
