pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls as Controls

Item {
    id: picker
    required property var theme
    readonly property var host: theme.model
    readonly property var prefs: host.profile
    readonly property string selected: prefs.launcherIcon
    readonly property bool custom: selected==="custom"
    readonly property var entries: [
        ["auto", I18n.t("Automático")], ["ananta", "Ananta"], ["plasma","KDE"], ["windows","Windows"],
        ["macos","macOS"], ["ubuntu","Ubuntu"], ["grid",I18n.t("Grade")], ["distro",host.distro.name || "Linux"]
    ]
    component Label: DeskLabel {theme:picker.theme}
    component Option: Controls.AbstractButton {
        id: button
        property bool active: false
        property bool quiet: false
        padding:0
        hoverEnabled:true
        Accessible.name:text
        background: Rectangle {
            radius:16
            color:button.down ? Qt.alpha(picker.theme.accent,.27) : button.active ?
                Qt.alpha(picker.theme.accent,.18) : button.hovered ? Qt.lighter(picker.theme.chip,1.34) :
                button.quiet ? "transparent" : "#1c1c22"
            border.width:button.visualFocus?2:button.active?1:0
            border.color:button.visualFocus?picker.theme.ink:picker.theme.accent
            Behavior on color { ColorAnimation { duration:picker.prefs.millis(130) } }
        }
    }
    Label {
        x:3; y:2; size:18; weight:630
        text:I18n.t("Ícone do lançador")
    }
    Option {
        id: tryIt
        objectName:"icon-try"
        anchors.right:parent.right; y:-5
        width:Math.max(101, tryRow.implicitWidth + 24); height:35
        text:I18n.t("Testar")
        onClicked:picker.host.tools.action("menu",true)
        contentItem: Item {
            Row {
                id: tryRow
                anchors.centerIn: parent
                spacing: 6
                Label {glyph:"play_arrow";size:18;anchors.verticalCenter:parent.verticalCenter}
                Label {text:tryIt.text;size:14;anchors.verticalCenter:parent.verticalCenter}
            }
        }
    }
    Grid {
        width:parent.width; columns:4; spacing:6; y:41
        Repeater {
            model:picker.entries
            Option {
                id: sample
                required property var modelData
                readonly property string kind:modelData[0]
                objectName:"icon-option-"+kind
                height:82; width:(picker.width-18)/4
                text:modelData[1]
                active:picker.selected===kind
                Accessible.checkable:true;Accessible.checked:active
                onClicked:picker.prefs.setOption("launcherIcon",kind)
                contentItem:Item {
                    LauncherIcon {
                        host:picker.host;theme:picker.theme;kind:sample.kind
                        anchors.horizontalCenter:parent.horizontalCenter
                        y:12;width:32;height:width
                    }
                    Label {
                        x:3;width:parent.width-6;y:50;height:23
                        text:sample.text;size:13;weight:sample.active?680:510
                        color:sample.active?picker.theme.accent:picker.theme.ink
                        horizontalAlignment:Text.AlignHCenter
                    }
                    Label {
                        x:parent.width-width-6;y:5
                        visible:sample.active; glyph:"check";size:15;weight:640
                    }
                }
            }
        }
    }
    Option {
        id: file
        objectName:"icon-file"
        y:221;width:parent.width;height:70
        active:picker.custom
        text:picker.prefs.launcherIconPath ? I18n.t("Meu ícone") : I18n.t("Usar arquivo")
        onClicked:{
            if (!picker.custom && picker.prefs.launcherIconPath && !local.fallback)
                picker.prefs.setOption("launcherIcon","custom")
            else picker.host.chooseLocal("launcherIcon")
        }
        contentItem:Item {
            Label {
                x:10;width:40;height:parent.height;size:27;glyph:"add"
                visible:!local.visible
            }
            LauncherIcon {
                id:local; x:14;width:32;height:width;anchors.verticalCenter:parent.verticalCenter
                host:picker.host;theme:picker.theme;kind:"custom"
                visible:!!picker.prefs.launcherIconPath
            }
            Column {
                x:58;spacing:3;anchors.verticalCenter:parent.verticalCenter
                Label {text:file.text;size:15;weight:620}
                Label {
                    width:picker.width-155;elide:Text.ElideMiddle
                    size:13;color:picker.theme.faint
                    text:!local.visible?"SVG, PNG, WebP, JPG":local.fallback?I18n.t("Arquivo indisponível"):picker.prefs.launcherIconPath.split("/").pop()
                }
            }
            Label {
                anchors.right:parent.right;anchors.rightMargin:13
                visible:!local.visible;height:parent.height;glyph:"folder_open"
            }
        }
    }
    Option {
        id: change
        objectName:"icon-replace"
        y:file.y+15;height:40;width:81;anchors.right:parent.right;anchors.rightMargin:8
        visible:local.visible; text:I18n.t("Trocar")
        onClicked:picker.host.chooseLocal("launcherIcon")
        contentItem:Label {text:change.text;size:14;color:picker.theme.accent;horizontalAlignment:Text.AlignHCenter}
    }
    Option {
        id: tint
        objectName:"icon-tint"
        y:301;width:parent.width;height:71;quiet:true
        text:I18n.t("Usar a cor do tema")
        Accessible.checkable:true;Accessible.checked:picker.prefs.launcherIconTint
        onClicked:picker.prefs.setOption("launcherIconTint",!picker.prefs.launcherIconTint)
        contentItem:Item {
            Column {
                x:4;anchors.verticalCenter:parent.verticalCenter;spacing:4
                Label {text:tint.text;size:16;weight:590}
                Label {
                    size:13;color:picker.theme.faint;width:picker.width-72
                    text:picker.custom ? I18n.t("Use um ícone com fundo transparente.") :
                        picker.prefs.launcherIconTint ? I18n.t("Acompanha as mudanças da paleta.") : I18n.t("Mantém as cores originais.")
                }
            }
            Rectangle {
                id: rail
                readonly property bool on:picker.prefs.launcherIconTint
                anchors.verticalCenter:parent.verticalCenter
                anchors.right:parent.right;anchors.rightMargin:5
                width:48;height:28;radius:14;color:on?picker.theme.accent:picker.theme.chip
                border.width:on?0:1;border.color:picker.theme.faint
                Rectangle {
                    anchors.verticalCenter:parent.verticalCenter
                    width:20;height:20;radius:10;x:rail.on?24:4
                    color:rail.on?picker.theme.accentText:picker.theme.faint
                    Behavior on x {NumberAnimation{duration:picker.prefs.millis(155);easing.type:Easing.OutCubic}}
                }
            }
        }
    }
}
