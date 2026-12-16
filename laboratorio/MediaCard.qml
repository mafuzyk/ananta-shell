pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls as Controls

Rectangle {
    id:media
    required property var wall
    readonly property var theme:wall.theme
    readonly property var player:wall.player
    readonly property bool tile:wall.prefs.playerBox==="tile"
    readonly property bool narrow:wall.prefs.playerBox==="compact"
    readonly property bool banner:wall.prefs.playerBox==="banner"
    readonly property bool playing:!!player?.isPlaying
    radius:Math.min(30,theme.curve)
    color:wall.surface
    Rectangle {
        id:cover
        width:media.tile?media.width:media.narrow?103:media.banner?media.width:120
        height:media.banner?130:media.height
        radius:media.radius;color:Qt.alpha(media.theme.ink,.045)
        topRightRadius:media.tile||media.banner?radius:0
        bottomLeftRadius:media.banner?0:radius
        bottomRightRadius:media.tile?radius:0
        RoundedArt {
            id:art
            anchors.fill:parent;anchors.margins:6;sampleWidth:320;radius:20
            source:media.player?.trackArtUrl?.startsWith("file:")?media.player.trackArtUrl:""
        }
        DeskLabel {theme:media.theme;anchors.centerIn:parent;visible:!art.ready && !media.tile;glyph:"music_note";size:44}
    }
    Column {
        visible:!media.tile;spacing:3;x:media.banner?17:cover.width+14
        y:media.banner?143:15;width:media.width-x-12
        DeskLabel {theme:media.theme;text:media.player?.trackTitle||I18n.t("Sua música");size:16;weight:625;width:parent.width}
        DeskLabel {theme:media.theme;text:media.player?.trackArtist||media.player?.identity||I18n.t("Abrir um player");size:14;width:parent.width;color:media.theme.secondary}
    }
    MouseArea {anchors.fill:parent;cursorShape:Qt.PointingHandCursor;onClicked:media.wall.show("now")}
    Row {
        anchors.right:parent.right;anchors.rightMargin:media.tile?(media.width-width)/2:10
        anchors.bottom:parent.bottom;anchors.bottomMargin:media.tile?(media.height-height)/2:9
        spacing:2
        Repeater {
            model:["prev","toggle","next"]
            DeskButton {
                id:btn
                required property string modelData
                readonly property bool middle:modelData==="toggle"
                visible:middle||!media.tile
                width:middle?50:41;height:middle?50:41;anchors.verticalCenter:parent.verticalCenter
                glyph:middle?(media.playing?"pause":"play_arrow"):modelData==="prev"?"skip_previous":"skip_next"
                glyphSize:middle?28:21;theme:media.theme
                title:middle?(media.playing?I18n.t("Pausar"):I18n.t("Reproduzir")):modelData==="prev"?I18n.t("Faixa anterior"):I18n.t("Próxima faixa")
                roundness:middle?18:21;primary:middle;bare:!middle
                enabled:middle||!!media.player
                onClicked:media.wall.show(middle && !media.player?"media":modelData)
            }
        }
    }
}
