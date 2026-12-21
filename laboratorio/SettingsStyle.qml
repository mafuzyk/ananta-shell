pragma ComponentBehavior: Bound

import QtQuick
import "Looks.js" as Looks

QtObject {
    id: colors
    required property var theme
    readonly property var host: theme.model
    readonly property var prefs: host.profile
    property string name: prefs.settingsSkin
    property string accentChoice: prefs.settingsAccent
    // A wallpaper accent in this window doesn't unpin the desktop's palette.
    readonly property Matugen wallpaperSample: Matugen {
        follow: colors.accentChoice === "wallpaper" && !colors.host.follow
        wallpaper: colors.host.activePath
        scheme: colors.host.selectedScheme
        mode: colors.dark ? "dark" : "light"
    }
    readonly property var wallpaperColors: !host.follow && wallpaperSample.appliedPath === host.activePath &&
        wallpaperSample.appliedScheme === host.selectedScheme && wallpaperSample.appliedMode === wallpaperSample.mode ? wallpaperSample.colors : host.palette
    readonly property bool mac: name==="apple"
    readonly property bool kde: name==="breeze"
    readonly property bool win: name==="fluent"
    readonly property bool metro: win && prefs.lookId==="system:windows81"
    readonly property bool ubuntu: name==="yaru"
    readonly property bool dark: prefs.darkFor(name)
    readonly property int zoom: prefs.settingsDensity==="compact"?-1:prefs.settingsDensity==="large"?1:0
    readonly property string family: ubuntu ? "Cantarell" : mac ? "Adwaita Sans" : "Noto Sans"
    readonly property string symbolFamily: theme.symbolFamily
    readonly property int body: mac?13:ubuntu?15:14
    readonly property int height: mac?40:win?65:ubuntu?54:48
    readonly property int sideWidth: (mac?212:win?288:kde?261:248)+zoom*17
    readonly property int navHeight: (mac?29:win?38:kde?36:44)+zoom*4
    readonly property int radius: mac?11:metro?6:win?8:ubuntu?12:6
    readonly property int corner: mac?9:metro?2:win?5:ubuntu?12:5
    readonly property int line: mac?1:win?4:ubuntu?1:1
    readonly property int pad: mac?18:win?32:kde?22:28
    readonly property int titleHeight: mac?51:ubuntu?49:win?43:32
    readonly property int heading: win?57:kde?47:0
    readonly property color ink: dark?(kde?"#eff0f1":"#f6f6f7"):(mac?"#212124":kde?"#232629":ubuntu?"#262626":"#191a1d")
    readonly property color muted: dark?"#c2c2c9":mac?"#656569":ubuntu?"#606061":"#565a60"
    readonly property bool dynamic: prefs.dynamicColors
    readonly property color rawBg: metro?(dark?"#14181f":"#eef2f6"):win?(dark?"#202227":"#f0f4f9"):mac?(dark?"#202021":"#f6f6f7"):
        kde?(dark?"#292e31":"#eff0f1"):(dark?"#242424":"#fafafa")
    readonly property color rawSide: win?"transparent":mac?(dark?"#ee26262a":"#eeecedf1"):kde?(dark?"#1b1e20":"#fcfcfc"):(dark?"#303030":"#ebebeb")
    readonly property color bg: dynamic ? Qt.tint(rawBg, Qt.alpha(theme.base, dark ? .20 : .07)) : rawBg
    readonly property color side: win ? "transparent" : (dynamic ? Qt.tint(rawSide, Qt.alpha(theme.base, dark ? .17 : .06)) : rawSide)
    readonly property color surface: win?(dark?"#20ffffff":"#a6ffffff"):mac?(dark?"#2b2b2d":"#ededee"):
        kde?(dark?"#232629":"#fcfcfc"):(dark?"#313132":"#ffffff")
    readonly property color button: dark?(mac?"#535356":kde?"#31363b":"#414142"):(ubuntu?"#e5e5e6":kde?"#f6f6f6":"#ffffff")
    readonly property color border: Qt.alpha(ink,kde?.23:win?.083:mac?.106:.13)
    readonly property color hovered: Qt.alpha(ink,dark?.12:.063)
    readonly property color error: dark?"#ffa2a4":"#b11d32"
    readonly property color primary: metro?(dark?"#4cc2ff":"#0067c0"):win?(dark?"#60cdff":"#0067c0"):mac?(dark?"#0a84ff":"#007aff"):
        kde?"#3daee9":ubuntu?"#e95420":theme.dynamicAccent(!dark)
    readonly property var paints: ({
        blue:[I18n.t("Azul"),"#007aff"],purple:[I18n.t("Roxo"),"#a14ebc"],pink:[I18n.t("Rosa"),"#e84186"],red:[I18n.t("Vermelho"),"#e73e3a"],
        orange:[I18n.t("Laranja"),"#fa8f16"],yellow:[I18n.t("Amarelo"),"#ffbe19"],green:[I18n.t("Verde"),"#31b353"],graphite:[I18n.t("Grafite"),"#86888c"],
        bark:[I18n.t("Casca"),"#787859"],sage:[I18n.t("Sálvia"),"#5c865c"],olive:[I18n.t("Oliva"),"#427b42"],viridian:[I18n.t("Viridiano"),"#408973"],
        prussian:[I18n.t("Azul da Prússia"),"#3275a1"],magenta:["Magenta","#ad4585"]
    })
    readonly property var swatches: ubuntu?
        ["auto","bark","sage","olive","viridian","prussian","purple","magenta","pink","red","wallpaper"]:
        ["auto","blue","purple","pink","red","orange","yellow","green","graphite","wallpaper"]
    function paint(key:string):color {
        if (key==="wallpaper") return Looks.fitAccent(dark?wallpaperColors.primary:wallpaperColors.source_color,bg)
        if (key==="auto") return dynamic ? theme.dynamicAccent(!dark) : primary
        return paints[key]?.[1] || primary
    }
    function colorName(key:string):string {
        return key==="wallpaper" ? I18n.t("Do papel de parede") : key==="auto" ? (ubuntu?I18n.t("Laranja do Ubuntu"):mac?I18n.t("Multicolorido"):I18n.t("Padrão")) : paints[key]?.[0]||I18n.t("Padrão")
    }
    function luminance(c:color):real {
        return Looks.luminance(c)
    }
    readonly property color accent: paint(accentChoice)
    readonly property color accentText: Looks.foregroundFor(accent)
    readonly property color link: Looks.fitAccent(accent,bg)
    readonly property color selection: mac?accent:win?Qt.alpha(ink,.056):kde?Qt.alpha(accent,.26):Qt.alpha(ink,.104)
}
