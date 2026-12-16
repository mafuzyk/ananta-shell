pragma ComponentBehavior: Bound
import QtQuick

Item {
    id: clock
    required property var wall
    readonly property var theme:wall.theme
    readonly property var prefs:wall.prefs
    readonly property date now:wall.now
    readonly property bool stack:prefs.clockFace==="stack"
    readonly property bool wide:prefs.clockFace==="wide"
    readonly property bool flower:prefs.clockFace==="flower"
    readonly property string digits: {
        const hour=prefs.use24Hour ? now.getHours() : (now.getHours()%12 || 12)
        return String(hour).padStart(2,"0")+I18n.locale.toString(now,"mm")
    }
    implicitWidth:wall.dimensions("clock")[0]
    implicitHeight:wall.dimensions("clock")[1]

    component Copy:Text {
        property int weight:570
        font.family:clock.theme.family; font.variableAxes:({"wght":weight})
        font.weight:weight; verticalAlignment:Text.AlignVCenter
        horizontalAlignment:Text.AlignHCenter
        color:clock.theme.ink
        maximumLineCount:1
    }

    Grid {
        anchors.centerIn:parent;visible:clock.stack
        columns:2;rowSpacing:-8;columnSpacing:-9
        Repeater {
            model:4
            Copy {
                required property int index
                width:98;height:129
                text:clock.digits.charAt(index)
                font.pixelSize:clock.prefs.fontMode==="flex"?167:146
                weight:945
                // Opposite edges keep each pair legible on both sunlit and
                // dark areas of the wallpaper without adding a solid card.
                readonly property bool deep: index === 0 || index === 3
                style: Text.Outline
                styleColor: deep ? Qt.alpha(clock.theme.ink,.57) : Qt.alpha(clock.theme.colors.surface,.56)
                color: deep ? Qt.darker(clock.theme.base,1.38) : Qt.tint(clock.theme.accent, Qt.alpha(clock.theme.ink,.15))
            }
        }
    }
    Rectangle {
        visible:clock.wide
        anchors.fill:parent;radius:clock.theme.curve
        color:Qt.alpha(clock.theme.panelColor,clock.prefs.widgetAlpha/100)
        Copy {
            x:16;y:6;width:parent.width-32;height:114
            text:clock.prefs.minutes(clock.now)
            font.pixelSize:clock.prefs.use24Hour ? 111:82
            fontSizeMode:Text.Fit;minimumPixelSize:38
            weight:760;color:clock.theme.accent
        }
        Copy {
            x:15;y:114;width:parent.width-30;height:37
            font.pixelSize:20;weight:545
            text:clock.wall.title(clock.wall.host.locale.toString(clock.now,I18n.t("dddd, d 'de' MMMM")))
        }
    }
    Rectangle {
        visible:clock.prefs.clockFace==="analog"
        anchors.fill:parent;radius:width/2
        color:Qt.alpha(clock.theme.panelColor,clock.prefs.widgetAlpha/100)
        border.width:1;border.color:Qt.alpha(clock.theme.accent,.56)
        Repeater {
            model:60
            Item {
                required property int index
                anchors.fill:parent;rotation:index*6
                Rectangle {
                    readonly property bool major:parent.index%5===0
                    anchors.horizontalCenter:parent.horizontalCenter;y:13
                    width:major?7:3;height:major?15:3;radius:5
                    color:major?clock.theme.accent:Qt.alpha(clock.theme.secondary,.6)
                }
            }
        }
        Copy {
            anchors.horizontalCenter:parent.horizontalCenter;y:62
            text:clock.wall.host.locale.toString(clock.now,"ddd, d").toUpperCase()
            color:clock.theme.ink;font.pixelSize:17;weight:680
        }
        Copy {
            anchors.horizontalCenter:parent.horizontalCenter;y:189
            text:clock.prefs.minutes(clock.now)
            color:clock.theme.accent;font.pixelSize:22;weight:630
        }
        Repeater {
            model:2
            Rectangle {
                required property int index
                width:index?9:14;height:index?100:67;radius:8
                anchors.horizontalCenter:parent.horizontalCenter
                y:parent.height/2-height
                transformOrigin:Item.Bottom
                rotation:index?clock.now.getMinutes()*6:(clock.now.getHours()%12)*30+clock.now.getMinutes()/2
                color:index?clock.theme.tertiary:clock.theme.accent
                border.width:1;border.color:clock.theme.accentText
            }
        }
        Rectangle {width:21;height:21;radius:11;color:clock.theme.ink;anchors.centerIn:parent
            Rectangle {width:9;height:9;radius:5;color:clock.theme.base;anchors.centerIn:parent}
        }
    }
    Column {
        visible:clock.prefs.clockFace==="slim"
        anchors.left:parent.left;anchors.bottom:parent.bottom;anchors.bottomMargin:8
        spacing:-8
        Repeater {
            model:[clock.digits.slice(0,2),clock.digits.slice(2)]
            Copy {
                required property string modelData
                text:modelData;font.pixelSize:88;weight:337
                height:81;horizontalAlignment:Text.AlignLeft
                color:clock.prefs.frameTone==="black"?clock.theme.ink:clock.theme.colors.surface
                font.variableAxes:({"wght":337,"wdth":75})
                font.letterSpacing:-4
            }
        }
        Item {width:1;height:16}
        Copy {text:clock.wall.title(clock.wall.host.locale.toString(clock.now,I18n.t("ddd, dd/MM")))
            font.pixelSize:17;weight:530;color:clock.prefs.frameTone==="black"?clock.theme.ink:clock.theme.colors.surface}
    }
    Rectangle {
        visible:clock.prefs.clockFace==="daily"
        anchors.fill:parent;radius:32;color:Qt.alpha(clock.theme.accent,clock.prefs.widgetAlpha/100)
        Copy {x:16;y:7;text:clock.wall.title(clock.wall.host.locale.toString(clock.now,"MMM"))
            font.pixelSize:94;weight:450;color:clock.theme.accentText}
        Copy {x:16;y:121;text:clock.wall.title(clock.wall.host.locale.toString(clock.now,"dddd, d"))
            font.pixelSize:31;weight:640;color:clock.theme.accentText}
        Copy {x:17;y:183;text:clock.prefs.minutes(clock.now);font.pixelSize:28;weight:460;color:clock.theme.accentText}
    }
    Item {
        visible:clock.flower
        anchors.fill:parent
        Canvas {
            id:bloom
            anchors.fill:parent
            property int petals:clock.prefs.clockSides
            property color tone:clock.wall.surface
            onToneChanged:requestPaint()
            onPetalsChanged:requestPaint()
            onVisibleChanged:if(visible)requestPaint()
            onPaint:{
                const ctx=getContext("2d")
                ctx.reset()
                ctx.beginPath()
                for(let i=0;i<=288;i++){
                    const a=i*Math.PI/144
                    const r=width*(.471+.021*Math.cos(petals*(a+Math.PI/2)))
                    const x=width/2+r*Math.cos(a), y=height/2+r*Math.sin(a)
                    if(!i) ctx.moveTo(x,y)
                    else ctx.lineTo(x,y)
                }
                ctx.closePath()
                ctx.fillStyle=tone
                ctx.fill()
            }
        }
        Column {
            anchors.centerIn:parent;spacing:-9
            opacity:.54
            Repeater {
                model:[clock.digits.slice(0,2),clock.digits.slice(2)]
                Copy {required property string modelData;text:modelData;weight:545;color:clock.theme.accent;font.pixelSize:63;height:62}
            }
        }
        Repeater {
            model:2
            Rectangle {
                required property int index
                width:index?18:23;height:index?79:57;radius:width/2
                anchors.horizontalCenter:parent.horizontalCenter
                y:parent.height/2-height+7
                transformOrigin:Item.Bottom
                rotation:index?clock.now.getMinutes()*6:(clock.now.getHours()%12)*30+clock.now.getMinutes()/2
                color:index?clock.theme.tertiary:clock.theme.accent
            }
        }
        Rectangle {width:13;height:13;anchors.centerIn:parent;radius:7;color:clock.theme.accentText}
        Repeater {
            model:2
            Rectangle {
                required property int index
                width:58;height:58;radius:29
                x:index?parent.width-width:0;y:index?parent.height-height:0
                color:index?clock.wall.alternate:clock.wall.warm
                Copy {
                    anchors.centerIn:parent;font.pixelSize:23;weight:700
                    text:I18n.locale.toString(clock.now, I18n.t("dd/MM").split("/")[parent.index])
                }
            }
        }
    }
    MouseArea {anchors.fill:parent;cursorShape:Qt.PointingHandCursor;onClicked:clock.wall.show("dashboard")}
}
