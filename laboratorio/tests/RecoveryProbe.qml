pragma ComponentBehavior: Bound
import QtQuick
import Quickshell

ShellRoot {
    id: test
    readonly property var shellUpdates: updates
    readonly property var shellRecovery: recovery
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
    ShellUpdateService { id: updates; available: false }
    RecoveryService { id: recovery; available: true }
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
        if (item.objectName === "recovery-"+key) return item
        for (const c of item.children || []) {
            const child = find(c, key)
            if (child) return child
        }
        return null
    }
    function fail(msg: string): void {
        console.error("PANELS_FAIL", step, msg, recovery.error, page.recoveryStatus())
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
            if (!result.saveToFile(folder + "/recovery-" + name + ".png")) test.fail("saving")
            test.saving = false
        })) fail("capture")
    }
    Timer {
        id: tick
        interval: 90; repeat: true; running: true
        onTriggered: {
            if (test.saving || recovery.busy) return
            const status = test.find(page, "status")
            if (!status || status.truncated) return test.fail("headline")
            switch (test.step) {
            case 0: {
                if (recovery.completed !== "read" || recovery.error !== "" ||
                    recovery.report?.safeMode !== "rollback") return test.fail("startup")
                if (status.text !== "Recuperação disponível" ||
                    test.find(page, "safe-mode").text !== "Modo seguro: voltar à versão anterior")
                    return test.fail("safe mode state")
                if (test.find(page, "summary").text.indexOf("versão anterior") < 0 ||
                    test.find(page, "safety").text.indexOf("nunca apaga") < 0)
                    return test.fail("summary safety")
                const rollback = test.find(page, "step-rollback")
                if (!rollback?.enabled || test.find(page, "step-finish") ||
                    test.find(page, "step-repair") || test.find(page, "step-profile"))
                    return test.fail("available step")
                if (recovery.apply("bogus") || recovery.apply("finish") || recovery.busy ||
                    recovery.completed !== "read") return test.fail("invalid apply guard")
                test.press("step-rollback")
                if (!page.recoveryConfirming || recovery.busy ||
                    recovery.report.safeMode !== "rollback") return test.fail("confirmation")
                break
            }
            case 1:
                if (status.text !== "Voltar à versão anterior?" ||
                    !test.find(page, "cancel").activeFocus ||
                    test.find(page, "confirm").text !== "Voltar à versão anterior" ||
                    test.find(page, "detail").text.indexOf("dados pessoais") < 0)
                    return test.fail("confirmation copy")
                test.shot("confirm")
                test.press("cancel")
                if (page.recoveryConfirming || recovery.busy || !recovery.report ||
                    recovery.report.safeMode !== "rollback") return test.fail("cancel")
                break
            case 2:
                if (!test.find(page, "step-rollback").activeFocus) return test.fail("cancel focus")
                test.press("step-rollback")
                test.press("confirm")
                if (!recovery.busy || recovery.report.safeMode !== "rollback" ||
                    recovery.completed !== "") return test.fail("not optimistic")
                break
            case 3:
                if (recovery.completed !== "rollback" || recovery.error !== "" ||
                    recovery.report.safeMode !== "healthy" ||
                    status.text !== "Versão anterior restaurada" ||
                    !test.find(page, "success") ||
                    test.find(page, "success").text.indexOf("dados pessoais") < 0 ||
                    test.find(page, "step-rollback"))
                    return test.fail("rollback success")
                test.shot("success")
                test.press("check")
                if (!recovery.busy) return test.fail("check launch")
                break
            case 4:
                if (recovery.completed !== "read" || recovery.error !== "" ||
                    recovery.report.safeMode !== "healthy" ||
                    status.text !== "Nada para recuperar" || !test.find(page, "empty"))
                    return test.fail("healthy empty")
                test.press("check")
                break
            case 5:
                if (recovery.error !== "invalid" ||
                    status.text !== "Não foi possível concluir a recuperação" ||
                    !test.find(page, "error") ||
                    test.find(page, "error").text.indexOf("validação estrita") < 0 ||
                    recovery.report.safeMode !== "healthy" ||
                    !test.find(page, "summary"))
                    return test.fail("invalid protocol")
                I18n.language = "en"
                page.skin = nativeSkin
                break
            case 6: {
                if (status.text !== "Couldn’t finish recovery" ||
                    test.find(page, "error").text !==
                        "The recovery tool reply failed strict validation. Nothing was changed." ||
                    test.find(page, "safe-mode").text !== "Safe mode: healthy" ||
                    test.find(page, "safety").text.indexOf("never deletes") < 0 ||
                    test.find(page, "summary").text !==
                        "The installation is intact and doesn’t need recovery.")
                    return test.fail("english layout")
                for (const key of ["error", "safety", "summary"]) {
                    const label = test.find(page, key)
                    if (!label || label.truncated || label.contentHeight > label.height + 1)
                        return test.fail("clipping "+key)
                }
                test.shot("english-error")
                test.press("check")
                break
            }
            case 7: {
                if (recovery.completed !== "read" || recovery.error !== "" ||
                    recovery.report.safeMode !== "editor" ||
                    status.text !== "Recovery available" ||
                    test.find(page, "safe-mode").text !== "Safe mode: restore profile")
                    return test.fail("profile step")
                const profileLabel = test.find(page, "step-profile")
                if (!profileLabel || profileLabel.text !== "Restore last profile" ||
                    test.find(page, "reason-profile").text !==
                        "A profile restore is available; it requires an explicit call." ||
                    test.find(page, "step-repair") || recovery.apply("profile"))
                    return test.fail("profile copy")
                test.press("check")
                break
            }
            case 8: {
                if (recovery.completed !== "read" || recovery.report.safeMode !== "repair" ||
                    status.text !== "Recovery available" ||
                    test.find(page, "safe-mode").text !== "Safe mode: repair session")
                    return test.fail("repair step")
                const repair = test.find(page, "step-repair")
                if (!repair?.enabled || repair.text !== "Repair session configuration" ||
                    test.find(page, "reason-repair").text.indexOf("repaired") < 0)
                    return test.fail("repair available")
                test.press("step-repair")
                if (!page.recoveryConfirming) return test.fail("repair confirmation")
                break
            }
            case 9:
                if (status.text !== "Repair session configuration?" ||
                    !test.find(page, "cancel").activeFocus ||
                    test.find(page, "confirm").text !== "Repair session")
                    return test.fail("repair confirm copy")
                test.press("cancel")
                if (page.recoveryConfirming || recovery.busy) return test.fail("repair cancel")
                break
            case 10:
                if (!test.find(page, "step-repair").activeFocus) return test.fail("repair cancel focus")
                test.press("step-repair")
                test.press("confirm")
                if (!recovery.busy || recovery.report.safeMode !== "repair")
                    return test.fail("repair not optimistic")
                break
            case 11:
                if (recovery.completed !== "repair" || recovery.report.safeMode !== "healthy" ||
                    status.text !== "Session configuration repaired" ||
                    !test.find(page, "success") ||
                    test.find(page, "success").text.indexOf("without restarting") < 0 ||
                    test.find(page, "step-repair"))
                    return test.fail("repair success")
                test.shot("repair-success")
                test.press("check")
                break
            case 12:
                if (recovery.error !== "managed" ||
                    status.text !== "Recovery managed by the system" ||
                    test.find(page, "check") ||
                    test.find(page, "error").text.indexOf("system installer") < 0 ||
                    recovery.report.safeMode !== "healthy" ||
                    test.find(page, "summary").text !==
                        "The installation is intact and doesn’t need recovery." ||
                    recovery.read() || recovery.apply("repair") || recovery.busy)
                    return test.fail("managed block")
                recovery.available = false
                break
            case 13:
                if (status.text !== "Recovery unavailable" ||
                    test.find(page, "check") || test.find(page, "step-repair") ||
                    test.find(page, "detail").text.indexOf("verified, unlocked session") < 0 ||
                    recovery.read() || recovery.apply("repair") || recovery.busy)
                    return test.fail("unavailable block")
                console.info("PANELS_OK Recovery read-only, strict protocol, rollback/repair confirmation, cancel/focus, profile step, PT/EN, clipping, managed/unavailable blocks")
                stop()
                Qt.quit()
                break
            }
            ++test.step
        }
    }
}
