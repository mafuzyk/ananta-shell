pragma ComponentBehavior: Bound
import QtQuick
import "IndicatorEvents.js" as Events

// Collect only opted-in changes in an authenticated desktop. A lock, sharing
// or a disconnect invalidates the old sample before the next comparison.
QtObject {
    id: watch
    required property var tools
    required property bool observing
    required property string screenName
    signal changed(string id, string title, string value, string glyph)
    readonly property var config: tools.prefs.setup
    readonly property bool active: observing && tools.services?.canChange === true
    readonly property bool sharing: tools.privacy?.sharing === true || tools.screencast?.active === true
    // Showing a track or a workspace title requires a live privacy signal.
    readonly property bool privateTitles: active && !sharing && tools.privacy?.allowed === true &&
        tools.privacy?.pipewireReady === true
    readonly property var sample: {
        if (!active) return null
        const enabled = config
        const data = {}
        if (enabled.osdSpaces && privateTitles) data.workspace=Events.space(tools.host.compositor.snapshot, screenName)
        if (enabled.osdQuiet) data.dnd=tools.prefs.doNotDisturb
        if (enabled.osdAwake) data.awake=tools.services?.keepAwake
        if (enabled.osdPower) data.energy=tools.energy?.profileId
        if (enabled.osdDevice) data.device=Events.label(tools.services?.sink?.description || tools.services?.sink?.nickname)
        if (enabled.osdMedia && privateTitles) data.music=Events.label(tools.player?.trackTitle)
        if (enabled.osdPlayback) data.playing=tools.player?.isPlaying
        if (enabled.osdBreak && tools.wellbeing?.active) data.rest=tools.wellbeing.breakActive
        if (enabled.osdLayout) data.layout=tools.keyboard?.label
        if (enabled.osdCaps) data.caps=tools.keyboard?.current?.caps
        if (enabled.osdNum) data.num=tools.keyboard?.current?.num
        if (enabled.osdScroll) data.scroll=tools.keyboard?.current?.scroll
        return data
    }
    property var previous: null
    onSampleChanged: {
        const delta=Events.transition(previous,sample,config)
        previous=sample
        if (delta && active) describe(delta.id,delta.value)
    }
    function describe(id:string,value:var):void {
        const status = value ? I18n.t("Ligado") : I18n.t("Desligado")
        switch (id) {
        case "caps": changed(id,"Caps Lock",status,"keyboard_arrow_up");break
        case "num": changed(id,"Num Lock",status,"keyboard");break
        case "scroll": changed(id,"Scroll Lock",status,"keyboard");break
        case "layout": changed(id,I18n.t("Teclado"),tools.keyboard?.detail || value,"language");break
        case "workspace": changed(id,I18n.t("Espaço de trabalho"),String(value),"workspaces");break
        case "dnd": changed(id,I18n.t("Não perturbe"),status,value?"notifications_off":"notifications");break
        case "awake": changed(id,I18n.t("Manter a tela ligada"),status,"monitor");break
        case "energy": changed(id,I18n.t("Perfil de energia"),tools.energy?.profileLabel || String(value),"bolt");break
        case "rest": changed(id,I18n.t("Pausas"),value?I18n.t("Hora de pausar"):I18n.t("Pausa concluída"),value?"pause":"play_arrow");break
        case "device": changed(id,I18n.t("Saída de áudio"),String(value),"headphones");break
        case "music": changed(id,I18n.t("Reprodução"),String(value),"music_note");break
        case "playing": changed(id,I18n.t("Reprodução"),value?I18n.t("Reproduzindo"):I18n.t("Pausado"),value?"play_arrow":"pause");break
        }
    }
}
