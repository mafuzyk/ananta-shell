pragma ComponentBehavior: Bound
import QtQuick
import "Looks.js" as Looks

SettingsTile {
    id:preview
    required property var item
    property bool captions:true
    readonly property string sample: item.source?.preview || item.backdrop?.wallpaper || ""
    readonly property bool sourceImage: !!item.source && !item.system && !!sample
    readonly property bool online: !!item.source && (!item.data || (!!item.system && !sample && view.prefs.includeBackdrop))
    path:sample
    fill:item.backdrop?.colors?.primary || ({"bruma":"#388c96","lilas":"#9e90fc","orbita":"#d69677","ananta":"#b8a8ff"})[item.id] || view.skin.accent
    readonly property string displayName:Looks.lookName(item,I18n)
    title:captions?displayName:""
    hint:displayName+(online?I18n.t(" · Baixar e aplicar"):"")
    pending:view.prefs.downloading===item.id
    mode:sourceImage?"wall":"look"
    spec:item.data || view.prefs
    tone:item.data && item.system ? item.data.settingsTone : "dark"
    checkmark:captions
    chosen:view.prefs.lookId===item.id
    onClicked:if (!pending) view.prefs.useLook(item.id)
}
