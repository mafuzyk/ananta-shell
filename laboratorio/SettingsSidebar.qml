pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls.Basic as Controls
import "SettingsCatalog.js" as Catalog
import "Motion.js" as Motion

Item {
    id: nav
    required property var view
    readonly property var skin: view.skin
    readonly property bool searching: !!field.text.trim()
    readonly property bool interacting: searching || searchOpen || field.activeFocus
    readonly property var items: searching ? Catalog.filter(view.destinations,field.text) : view.navigation
    readonly property int margin:skin.kde?7:skin.mac?10:skin.win?14:9
    property bool searchOpen:false
    function find():void {
        searchOpen=true
        field.forceActiveFocus()
        field.selectAll()
    }
    function clear():void {
        field.clear()
        searchOpen=false
        if (field.activeFocus) view.forceActiveFocus()
        if (list) Qt.callLater(reposition)
    }
    function reposition():void {
        if (searching) return
        const index=items.findIndex(item=>item.id===view.section)
        if (index>=0) list.positionViewAtIndex(index,ListView.Contain)
    }
    function choose(index:int):void {
        const item=items[index]
        if (item && !item.header) view.go(item.page || item.id,item.field || "")
    }
    Connections {target:nav.view;function onCurrentChanged():void {Qt.callLater(nav.reposition)}}
    Component.onCompleted:Qt.callLater(reposition)

    component Word:DeskLabel {theme:nav.skin}
    component Button:SettingsButton {skin:nav.skin;plain:true}
    Row {
        visible:nav.skin.ubuntu
        x:9;y:7;spacing:3
        Button {hint:I18n.t("Pesquisar");glyph:"search";width:37;onClicked:nav.searchOpen?nav.clear():nav.find()}
        Word {
            text:I18n.t("Configurações");size:16;weight:735
            height:35;width:nav.width-98;horizontalAlignment:Text.AlignHCenter
        }
        Button {hint:I18n.t(Catalog.editorLabel(nav.skin.name));glyph:"menu";width:37;onClicked:nav.view.go("workbench","")}
    }
    Button {
        visible:nav.skin.kde
        x:nav.width-45;y:7;width:36;height:32
        glyph:"menu";hint:I18n.t(Catalog.editorLabel(nav.skin.name))
        onClicked:nav.view.go("workbench","")
    }
    Controls.AbstractButton {
        id:profile
        x:nav.margin;y:nav.skin.win?8:90;width:nav.width-x*2;height:nav.skin.win?70:63
        visible:nav.skin.mac || nav.skin.win
        hoverEnabled:true;padding:0
        Accessible.name:I18n.t("Perfil de ")+nav.view.host.user
        background:Rectangle {
            radius:7
            color:profile.hovered?nav.skin.hovered:nav.view.current==="account"?nav.skin.selection:"transparent"
            border.width:profile.visualFocus?2:0;border.color:nav.skin.link
        }
        contentItem:Item {
            Rectangle {
                id:photo
                width:nav.skin.mac?43:56;height:width;radius:width/2
                x:nav.skin.mac?6:10;anchors.verticalCenter:parent.verticalCenter;color:nav.skin.button
                Word {anchors.centerIn:parent;glyph:"person";size:24;visible:!avatar.ready}
                RoundedArt {id:avatar;anchors.fill:parent;radius:photo.radius;sampleWidth:128;source:nav.view.host.avatar}
            }
            Column {
                x:photo.x+photo.width+12;width:parent.width-x-5
                anchors.verticalCenter:parent.verticalCenter
                Word {width:parent.width;text:nav.view.host.user;size:nav.skin.mac?15:16;weight:655}
                Word {width:parent.width;text:nav.skin.mac?I18n.t("Perfil local"):I18n.t("Conta local");size:12
                    color:nav.skin.mac && nav.view.current==="account"?nav.skin.accentText:nav.skin.muted}
            }
        }
        onClicked:nav.view.go("account","")
    }
    Rectangle {
        id:box
        visible:!nav.skin.ubuntu || nav.searchOpen
        x:nav.skin.kde?10:nav.margin+2
        y:nav.skin.win?91:nav.skin.kde?7:nav.skin.ubuntu?58:52
        width:nav.width-x*2-(nav.skin.kde?36:0)
        height:nav.skin.mac?28:nav.skin.ubuntu?36:32
        radius:nav.skin.win?5:nav.skin.kde?4:7
        color:nav.skin.mac?Qt.alpha(nav.skin.ink,nav.skin.dark?.15:.07):nav.skin.button
        border.color:field.activeFocus && !nav.skin.win ? nav.skin.accent : nav.skin.border
        border.width:field.activeFocus && !nav.skin.win?2:1
        Rectangle {
            visible:nav.skin.win
            y:parent.height-height;width:parent.width-4;x:2
            height:field.activeFocus?2:1;radius:1
            color:field.activeFocus?nav.skin.accent:nav.skin.muted
        }
        Word {
            visible:!nav.skin.win || !field.text
            x:nav.skin.win?parent.width-29:8;height:parent.height
            glyph:"search";size:nav.skin.mac?17:19;color:nav.skin.muted
        }
        Controls.TextField {
            id:field
            x:nav.skin.win?10:nav.skin.mac?28:33
            width:parent.width-x-32;height:parent.height
            background:null;padding:0
            placeholderText:nav.skin.win?I18n.t("Localizar uma configuração"):nav.skin.mac?I18n.t("Buscar"):I18n.t("Pesquisar…")
            Accessible.name:I18n.t("Pesquisar configurações")
            placeholderTextColor:nav.skin.muted;color:nav.skin.ink
            selectionColor:nav.skin.accent;selectedTextColor:nav.skin.accentText
            font.family:nav.skin.family;font.pixelSize:nav.skin.mac?13:14
            selectByMouse:true;maximumLength:80
            onTextChanged:{list.currentIndex=0;list.positionViewAtBeginning()}
            onAccepted:if (nav.searching) nav.choose(Math.max(0,list.currentIndex))
            Keys.onDownPressed:if(nav.searching) list.incrementCurrentIndex()
            Keys.onUpPressed:if(nav.searching) list.decrementCurrentIndex()
            Keys.onEscapePressed:nav.clear()
        }
        Button {
            visible:!!field.text
            hint:I18n.t("Limpar busca");glyph:"close";iconSize:15
            width:24;height:24;anchors.right:parent.right;anchors.rightMargin:4;anchors.verticalCenter:parent.verticalCenter
            onClicked:nav.clear()
        }
    }
    Rectangle {
        visible:nav.skin.kde;y:nav.skin.heading-1;width:parent.width;height:1;color:nav.skin.border
    }
    ListView {
        id:list
        objectName:"settings-nav"
        x:nav.margin;width:parent.width-2*x
        y:nav.skin.win?142:nav.skin.kde?54:nav.skin.mac?160:nav.searchOpen?103:58
        height:Math.max(0,(welcome.visible?welcome.y:footer.y)-y-8)
        clip:true;spacing:nav.skin.mac?1:2
        boundsBehavior:Flickable.StopAtBounds
        model:nav.items
        currentIndex:0
        highlightMoveDuration:Motion.ms(110,nav.view.prefs)
        Controls.ScrollBar.vertical:Controls.ScrollBar {width:5}
        delegate:Controls.AbstractButton {
            id:row
            required property var modelData
            objectName:!nav.searching && ["languages","session","shellUpdates","hyprland","niri","mangowc","labwc"].includes(modelData.id) ? modelData.id+"-tab" :
                    modelData.child ? "native-group-"+modelData.id.slice(5) : ""
            required property int index
            readonly property bool selected:nav.searching?index===list.currentIndex:
                modelData.id===nav.view.section || (nav.skin.win && modelData.id==="colors" &&
                ["bar","wallpaper","looks","lock","widgets","theme","panels"].includes(nav.view.current))
            readonly property bool heading:!!modelData.header
            readonly property bool details:!!modelData.subtitle
            readonly property color fg:nav.skin.mac && selected?nav.skin.accentText:nav.skin.ink
            enabled:!heading
            padding:0;hoverEnabled:true
            width:list.width;height:heading?modelData.label?32:nav.skin.ubuntu?18:10:details?51:nav.skin.navHeight
            Accessible.name:modelData.label
            Accessible.selected:selected
            Accessible.ignored:heading && !modelData.label
            Controls.ToolTip.text:modelData.label
            Controls.ToolTip.visible:hovered && label.truncated
            Controls.ToolTip.delay:480
            background:Rectangle {
                radius:nav.skin.ubuntu?8:nav.skin.mac?6:4
                color:row.selected?nav.skin.selection:row.hovered?nav.skin.hovered:"transparent"
                border.width:row.visualFocus?2:row.selected && nav.skin.kde?1:0
                border.color:nav.skin.accent
                Rectangle {
                    visible:nav.skin.win && row.selected
                    x:1;width:3;height:17;anchors.verticalCenter:parent.verticalCenter
                    radius:2;color:nav.skin.accent
                }
                Rectangle {
                    visible:nav.skin.ubuntu && row.heading;width:parent.width-12;height:1
                    anchors.centerIn:parent;color:nav.skin.border
                }
            }
            contentItem:Item {
                SettingsIcon {
                    id:symbol
                    x:nav.skin.mac?7:nav.skin.kde?9:13
                    anchors.verticalCenter:parent.verticalCenter
                    visible:!row.heading
                    skin:nav.skin
                    entry:nav.searching?Catalog.entry(row.modelData.page,nav.skin.name):row.modelData
                }
                Column {
                    x:row.heading?9:symbol.x+symbol.width+(row.modelData.child?10:0)+(nav.skin.mac?7:nav.skin.kde?9:13)
                    anchors.verticalCenter:parent.verticalCenter
                    width:parent.width-x-(nav.skin.kde?25:7)
                    Word {
                        id:label
                        width:parent.width
                        text:row.modelData.label
                        color:row.heading?nav.skin.muted:row.fg
                        weight:row.heading?670:nav.skin.ubuntu?550:470
                        size:row.heading?13:nav.skin.body+nav.skin.zoom
                    }
                    Word {
                        width:parent.width;visible:row.details;size:11
                        text:row.modelData.subtitle||"";color:row.fg;opacity:.78
                    }
                }
                Word {
                    visible:nav.skin.kde && !row.heading && !nav.searching && ["input","shortcuts","monitors","panels","windows","spaces","system"].includes(row.modelData.id)
                    glyph:"chevron_right";size:18;x:parent.width-24;height:parent.height;color:nav.skin.muted
                }
            }
            onClicked:nav.choose(index)
        }
        Word {
            visible:nav.searching && !list.count
            anchors.horizontalCenter:parent.horizontalCenter;y:21
            text:I18n.t("Nenhum resultado");color:nav.skin.muted;size:13
        }
    }
    Button {
        id:welcome
        objectName:"welcome-replay"
        visible:nav.view.host.desktopMode
        x:footer.x;width:footer.width;height:footer.height
        anchors.bottom:footer.top;anchors.bottomMargin:4
        text:I18n.t("Boas-vindas");hint:I18n.t("Rever apresentação")
        contentItem:AnantaMark {
            theme:nav.skin; label:welcome.text; ink:welcome.fg
            textSize:welcome.textSize; weight:nav.skin.ubuntu?650:490
        }
        onClicked:nav.view.host.tools.replayWelcome()
    }
    Button {
        id:footer
        x:nav.margin;width:parent.width-x*2;height:nav.skin.mac?31:38
        anchors.bottom:parent.bottom;anchors.bottomMargin:9
        primary:nav.view.current==="profiles"
        glyph:"import_export";text:I18n.t("Perfis da shell");hint:I18n.t("Exportar ou importar um perfil")
        onClicked:nav.view.go("profiles","")
    }
}
