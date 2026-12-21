pragma ComponentBehavior: Bound

import QtQuick

// Only presentation lives here. All appearances share the original secure
// password input and the session lock owned by SessionGuard.
Item {
    id: screen
    required property var lock
    readonly property var host: lock.host
    readonly property var prefs: lock.prefs
    readonly property string skin:prefs.lockSkin
    readonly property bool mac:skin==="apple"
    readonly property bool win:skin==="fluent"
    readonly property bool kde:skin==="breeze"
    readonly property bool ubuntu:skin==="yaru"
    readonly property real zoom:Math.max(.01,Math.min(1.35,width/570,height/675))
    readonly property bool first: (win || ubuntu) && !lock.signIn
    property real progress: first ? 0:1
    readonly property string family:mac?"Adwaita Sans":ubuntu?"Cantarell":"Noto Sans"
    readonly property int photoSize:mac?72:kde?120:win?152:128
    readonly property color fieldBase:mac?"#9c1d1f26":win?"#deffffff":kde?"#f1fcfcfc":"#d3444447"
    readonly property color fieldInk:mac || ubuntu ? "#ffffff":"#17212c"
    readonly property color ring:prefs.dynamicColors?lock.theme.accent:(mac?"#75ffffff":win?"#0078d4":kde?"#3daee9":"#e95420")
    readonly property alias login:slot
    Behavior on progress {enabled:screen.lock.animated;NumberAnimation {duration:screen.prefs.millis(310);easing.type:Easing.OutCubic}}
    component White:DeskLabel {
        theme:screen.lock.theme
        font.family:glyph?screen.lock.theme.symbolFamily:screen.family
        color:"white"
        horizontalAlignment:Text.AlignHCenter
        style:Text.Raised;styleColor:"#44000000"
    }
    Item {
        id:canvas
        width:screen.width/screen.zoom;height:screen.height/screen.zoom
        scale:screen.zoom;transformOrigin:Item.TopLeft
        // Native login controls stay fully visible and immediately usable.
        opacity:screen.lock.preview ? .64+.36*screen.lock.lift : 1
        Item {
            id:clock
            width:parent.width;height:screen.mac?183:screen.ubuntu?156:screen.win?153:140
            y:(screen.ubuntu ? (parent.height-height)*.434 : screen.kde?parent.height*.102:screen.mac?parent.height*.09:parent.height*.169)
                -(screen.ubuntu || screen.win ? screen.progress*115:0)
            opacity:screen.kde || screen.mac?1:1-screen.progress
            White {
                width:parent.width
                y:screen.mac?27:0
                height:screen.mac?145:screen.ubuntu?113:screen.win?111:105
                text:screen.prefs.minutes(screen.host.now)
                size:screen.mac?126:screen.ubuntu?99:screen.win?95:83
                font.letterSpacing:screen.mac?-5:screen.win?-2:-1
                weight:screen.mac?665:screen.ubuntu?745:screen.win?610:330
                opacity:screen.mac?.93:1
            }
            White {
                width:parent.width;height:40
                y:screen.mac?0:screen.ubuntu?111:screen.win?112:97
                text:screen.lock.day
                size:screen.mac?26:screen.ubuntu?23:screen.win?23:22
                font.capitalization:Font.MixedCase
                weight:screen.mac || screen.win?620:screen.kde?400:560
            }
        }
        Column {
            anchors.horizontalCenter:parent.horizontalCenter
            y:parent.height-115-screen.progress*24;spacing:6
            visible:(screen.win || screen.ubuntu) && screen.progress<1
            opacity:(1-screen.progress)*.89
            White {
                anchors.horizontalCenter:parent.horizontalCenter
                glyph:"expand_less";size:29
            }
            White {
                text:screen.ubuntu?I18n.t("Deslize para cima para desbloquear"):I18n.t("Pressione uma tecla para entrar")
                size:14;weight:540
            }
        }
        Item {
            id:person
            width:430
            height:screen.photoSize+(screen.mac?110:screen.kde?148:179)
            anchors.horizontalCenter:parent.horizontalCenter
            y:(screen.mac ? canvas.height-height-41 :
                (canvas.height-height)*(screen.kde?.59:.52))+(1-screen.progress)*92
            opacity:screen.progress
            Rectangle {
                width:screen.photoSize;height:width;radius:width/2
                anchors.horizontalCenter:parent.horizontalCenter
                color:"#33ffffff"
                RoundedArt {
                    id:picture
                    anchors.fill:parent;radius:width/2;sampleWidth:320
                    source:screen.visible && screen.prefs.lockAvatar?screen.host.avatar:""
                }
                White {visible:!picture.ready;anchors.centerIn:parent;glyph:"person";size:screen.photoSize*.64}
                Rectangle {anchors.fill:parent;radius:width/2;color:"transparent";border.color:"#59ffffff";border.width:1}
            }
            White {
                y:screen.photoSize+(screen.mac?7:13)
                width:parent.width;height:screen.mac?27:41
                text:screen.host.user
                size:screen.mac?19:screen.kde?25:screen.win?29:27
                weight:screen.mac?660:screen.kde?470:620
            }
            Item {
                id:slot
                anchors.horizontalCenter:parent.horizontalCenter
                width:screen.mac?206:screen.kde?292:screen.win?303:318
                height:screen.mac?33:screen.kde?39:screen.win?41:48
                y:screen.photoSize+(screen.mac?44:screen.kde?70:83)
            }
        }
        White {
            visible:screen.kde;glyph:"lock";size:24;opacity:.83
            anchors.horizontalCenter:parent.horizontalCenter
            y:parent.height-68
        }
    }
}
