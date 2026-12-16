pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Effects

Item {
    id:art
    required property var wall
    readonly property string shape:wall.prefs.artShape
    readonly property bool software: GraphicsInfo.api === GraphicsInfo.Software
    Image {
        id:sourceImage;anchors.fill:parent;visible:false;layer.enabled:!art.software
        source:art.visible?art.wall.host.fileUrl(art.wall.prefs.portraitPath||art.wall.prefs.avatarPath)||art.wall.host.avatar:""
        sourceSize.width:544;asynchronous:true;autoTransform:true;retainWhileLoading:true
        fillMode:Image.PreserveAspectCrop
    }
    ArtMask {
        id:stencil
        anchors.fill:parent
        picture: sourceImage
        maskOnly: !art.software
        property string style:art.shape
        onStyleChanged:requestPaint()
        onOutline: ctx => {
            const w = width, h = height
            if (style==="arch") {
                ctx.moveTo(0,h-22)
                ctx.lineTo(0,h/2)
                ctx.arc(w/2,h/2,w/2,Math.PI,Math.PI*2)
                ctx.lineTo(w,h-22)
                ctx.quadraticCurveTo(w,h,w-22,h)
                ctx.lineTo(22,h)
                ctx.quadraticCurveTo(0,h,0,h-22)
            } else if (style==="bun") {
                ctx.moveTo(.29*w,0)
                ctx.lineTo(.71*w,0)
                ctx.bezierCurveTo(w,0,1.06*w,.32*h,.91*w,.46*h)
                ctx.quadraticCurveTo(.86*w,.5*h,.91*w,.54*h)
                ctx.bezierCurveTo(1.06*w,.68*h,w,h,.71*w,h)
                ctx.lineTo(.29*w,h)
                ctx.bezierCurveTo(0,h,-.06*w,.68*h,.09*w,.54*h)
                ctx.quadraticCurveTo(.14*w,.5*h,.09*w,.46*h)
                ctx.bezierCurveTo(-.06*w,.32*h,0,0,.29*w,0)
            } else if (style==="clover") {
                for(let i=0;i<=256;i++){
                    const a=i*Math.PI/128,r=w*(.465+.033*Math.cos(8*a))
                    ctx.lineTo(w/2+r*Math.cos(a),h/2+r*Math.sin(a))
                }
            } else if (style==="square") ctx.roundedRect(0,0,w,h,23,23)
            else ctx.arc(w/2,h/2,w/2,0,Math.PI*2)
        }
    }
    MultiEffect {source:sourceImage;anchors.fill:parent;visible:!art.software;maskEnabled:true;maskSource:stencil}
    MouseArea {
        anchors.fill:parent;cursorShape:Qt.PointingHandCursor
        onClicked:art.wall.host.chooseLocal("portrait")
        Accessible.name:I18n.t("Trocar foto")
    }
}
