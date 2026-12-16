pragma ComponentBehavior: Bound

import QtQuick
import Quickshell
import Quickshell.Services.UPower
import "EnergyReadings.js" as Readings

// Energy snapshot for the shell: battery (UPower.displayDevice), extra
// batteries, health, peripherals and power profiles (power-profiles-daemon).
// System singletons are only read in a verified desktop session, profile
// writes need tools.services.canChange plus an explicit user gesture, and
// nothing here changes a profile automatically.
Scope {
    id: service
    required property var tools

    readonly property var host: tools ? tools.host : null
    readonly property var prefs: tools ? tools.prefs : null
    readonly property bool desktop: tools?.services?.desktop === true
    readonly property bool locked: !!(host && host.guard && (host.guard.locked || host.guard.secure))
    readonly property bool canChange: desktop && tools?.services?.canChange === true && !locked
    readonly property bool canNotify: desktop && !locked

    // Every system singleton read below is gated by the verified session flag.
    readonly property var battery: desktop ? UPower.displayDevice : null
    readonly property var deviceModel: desktop ? UPower.devices : null
    readonly property bool onBattery: desktop ? UPower.onBattery === true : false
    readonly property int profileValue: desktop ? Readings.profileValue(PowerProfiles.profile) : -1
    readonly property bool hasPerformanceProfile: desktop ? PowerProfiles.hasPerformanceProfile === true : false
    readonly property int degradationReason: desktop ? Readings.degradationReason(PowerProfiles.degradationReason) : 0
    readonly property var holdList: desktop ? PowerProfiles.holds : []

    // Bumped when a device or the devices model reports a change.
    property int revision: 0
    property var alertState: Readings.initialAlertState()

    readonly property var deviceList: deviceModel && deviceModel.values ? deviceModel.values : []
    readonly property var batteries: {
        const _rev = revision
        return desktop ? Readings.collectBatteries(deviceList) : []
    }
    readonly property var peripherals: {
        const _rev = revision
        return desktop ? Readings.collectPeripherals(deviceList) : []
    }
    readonly property var primary: {
        const _rev = revision
        const _ac = onBattery // AC transitions also re-evaluate alerts
        return desktop ? Readings.primaryReading(battery, deviceList, _ac) : null
    }
    readonly property bool visibleBattery: primary !== null
    readonly property int percent: primary ? primary.percent : -1
    readonly property bool charging: primary ? primary.charging : false
    readonly property string batteryIcon: Readings.iconForBattery(primary)
    readonly property bool healthAvailable: !!primary && primary.healthPercent >= 0
    readonly property string healthLabel: healthAvailable ? primary.healthPercent + "%" : I18n.t("Não informada")
    readonly property string batteryTitle: primary && primary.model ? primary.model : I18n.t("Bateria")
    readonly property string modeLabel: statusLabel(primary)

    readonly property string profileId: Readings.profileId(profileValue)
    readonly property string profileLabel: {
        const label = Readings.profileLabel(profileValue)
        return label ? I18n.t(label) : I18n.t("Indisponível")
    }
    readonly property string degradationNotice: {
        const notice = Readings.degradationLabel(degradationReason)
        return notice ? I18n.t(notice) : ""
    }
    readonly property string performanceNote: {
        const note = Readings.performanceNote(hasPerformanceProfile, degradationReason)
        return note ? I18n.t(note) : ""
    }
    readonly property var profileOptions: desktop
        ? Readings.collectProfiles(profileValue, hasPerformanceProfile) : []
    readonly property var profileHolds: desktop ? Readings.mapHolds(holdList) : []
    readonly property string holdNote: {
        const names = []
        for (const hold of profileHolds) {
            const label = hold.applicationId || hold.reason ||
                (hold.profileLabel ? I18n.t(hold.profileLabel) : "")
            if (label) names.push(label)
        }
        return names.length ? I18n.t("Em uso por: %1", [names.join(", ")]) : ""
    }

    readonly property var alertConfig: Readings.config(prefs ? prefs.setup : null)
    readonly property bool alertsEnabled: alertConfig.alerts === true
    readonly property int lowThreshold: alertConfig.low
    readonly property int criticalThreshold: alertConfig.critical

    function touch(): void {
        revision += 1
    }

    function durationText(seconds: real): string {
        const d = Readings.duration(seconds)
        if (d.key === "under-minute") return I18n.t("menos de 1 min")
        if (d.key === "minutes") return I18n.t("%1 min", [d.minutes])
        if (d.key === "hours") return I18n.t("%1 h", [d.hours])
        if (d.key === "hours-minutes") return I18n.t("%1 h %2 min", [d.hours, d.minutes])
        return ""
    }

    function statusText(info: var): string {
        if (!info) return ""
        const time = durationText(info.seconds)
        switch (info.key) {
        case "charging-time": return I18n.t("Carregando · %1 restantes", [time])
        case "charging": return I18n.t("Carregando")
        case "pending-charge": return I18n.t("Aguardando carga")
        case "discharging-time": return I18n.t("Descarregando · %1 restantes", [time])
        case "discharging": return I18n.t("Na bateria")
        case "pending-discharge": return I18n.t("Aguardando descarga")
        case "empty": return I18n.t("Bateria vazia")
        case "full": return I18n.t("Carga completa")
        case "plugged": return I18n.t("Ligado à tomada")
        case "on-battery": return I18n.t("Na bateria")
        case "unknown": return I18n.t("Estado desconhecido")
        default: return ""
        }
    }

    // The shell-wide AC state is only meaningful for batteries and UPS units.
    function statusLabel(reading: var): string {
        if (!reading) return ""
        const flag = Readings.isBatteryLike(reading.type) ? onBattery : undefined
        return statusText(Readings.statusOf(reading, flag))
    }

    // Writes happen only from a pointer/keyboard activation in a verified,
    // unlocked session. A profile is never changed as a side effect.
    function selectProfile(input: var): bool {
        if (!canChange) return false
        const value = Readings.profileValue(input)
        if (value < 0) return false
        if (value === Readings.PROFILE.PERFORMANCE && !hasPerformanceProfile) return false
        if (Readings.profileValue(desktop ? PowerProfiles.profile : -1) === value) return true
        try {
            PowerProfiles.profile = value
        } catch (_err) {
            return false
        }
        return true
    }

    function evaluateAlerts(): void {
        const reading = primary
        if (!reading || reading.percent < 0) return
        const step = Readings.stepAlert(alertState, {
            percent: reading.percent,
            state: reading.state,
            onBattery: onBattery
        }, alertConfig)
        alertState = step.state
        if (!step.fire || !alertsEnabled || !canNotify) return
        const notices = tools && tools.host ? tools.host.notices : null
        if (!notices || typeof notices.feedback !== "function") return
        if (step.fire === "critical") {
            notices.feedback(I18n.t("Bateria crítica"),
                I18n.t("Restam %1%. Conecte o carregador agora.", [reading.percent]))
        } else {
            notices.feedback(I18n.t("Bateria fraca"),
                I18n.t("Restam %1%. Conecte o carregador.", [reading.percent]))
        }
    }

    // primary is a fresh reading object whenever a tracked property changes,
    // so this also covers a fallback battery that is not displayDevice.
    onPrimaryChanged: evaluateAlerts()

    Connections {
        target: service.desktop ? service.battery : null
        function onPercentageChanged(): void { service.touch() }
        function onStateChanged(): void { service.touch() }
        function onTimeToEmptyChanged(): void { service.touch() }
        function onTimeToFullChanged(): void { service.touch() }
        function onHealthPercentageChanged(): void { service.touch() }
        function onHealthSupportedChanged(): void { service.touch() }
        function onIsPresentChanged(): void { service.touch() }
        function onTypeChanged(): void { service.touch() }
        function onReadyChanged(): void { service.touch() }
        function onModelChanged(): void { service.touch() }
        function onNativePathChanged(): void { service.touch() }
    }

    Connections {
        target: service.desktop ? UPower.devices : null
        function onValuesChanged(): void { service.touch() }
    }
}
