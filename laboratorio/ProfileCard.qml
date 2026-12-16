pragma ComponentBehavior: Bound
import QtQuick

Rectangle {
    id:card
    required property var wall
    readonly property var host:wall.host
    readonly property var theme:wall.theme
    readonly property var stats:wall.stats
    readonly property bool photo:wall.prefs.bannerArt==="wallpaper"
    readonly property int minutes:Math.max(0,Math.floor(stats.uptime / 60))
    radius:Math.min(30,theme.curve)
    color:wall.surface
    RoundedArt {
        anchors.fill:parent;radius:card.radius;sampleWidth:card.photo?720:84;shade:.13
        source:card.visible?(card.photo?card.host.fileUrl(card.host.activePath):card.host.avatar):"";blur:card.photo?0:.91
    }
    Rectangle {anchors.fill:parent;radius:card.radius;color:Qt.alpha(card.wall.surface,card.photo?.05:.3)}
    Rectangle {
        anchors.fill:parent;anchors.leftMargin:17;anchors.rightMargin:17;anchors.topMargin:81;anchors.bottomMargin:24
        radius:26;color:card.wall.surface
    }
    ProfilePicture {x:38;y:46;width:70;height:70;radius:35;host:card.host}
    DeskLabel {theme:card.theme;x:122;y:85;width:parent.width-153;text:card.host.user;size:18;weight:690}
    DeskLabel {
        theme:card.theme;x:122;y:108;width:parent.width-150;size:13;color:card.theme.faint
        text:card.stats.ready?(Math.floor(card.minutes/60)+" h "+card.minutes%60+" min"):I18n.t("Sessão ativa")
    }
    Row {
        x:33;y:139;spacing:6
        DeskLabel {theme:card.theme;glyph:"person";size:16;anchors.verticalCenter:parent.verticalCenter}
        DeskLabel {theme:card.theme;text:card.wall.now.getHours()<5?I18n.t("Boa madrugada"):card.wall.now.getHours()<12?I18n.t("Bom dia"):card.wall.now.getHours()<18?I18n.t("Boa tarde"):I18n.t("Boa noite")
            size:15;weight:505;width:card.width-85}
    }
    Row {
        x:32;y:174;spacing:8
        DeskButton {theme:card.theme;title:"Dashboard";text:I18n.t("Painel");glyph:"space_dashboard";glyphSize:18;width:card.width-162;primary:true;onClicked:card.wall.show("dashboard")}
        DeskButton {theme:card.theme;title:I18n.t("Configurações");glyph:"settings";width:40;outline:true;onClicked:card.wall.show("settings")}
        DeskButton {theme:card.theme;title:I18n.t("Controles rápidos");glyph:"tune";width:40;outline:true;onClicked:card.wall.show("controls")}
    }
}
