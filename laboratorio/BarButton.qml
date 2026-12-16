pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls.Basic as C
import QtQuick.Controls.impl as Impl

// Six optional independent modules. Commands come only from the fixed action
// catalog and the user's favorites. A profile never supplies executable code.
C.AbstractButton {
    id: button
    required property var bar
    required property int slot
    required property color ink
    required property color accent
    readonly property var prefs:bar.prefs
    readonly property var setup:bar.setup
    readonly property var host:bar.host
    readonly property string prefix:"button"+slot
    readonly property string label:setup[prefix+"Text"] || ""
    readonly property string file:setup[prefix+"File"] || ""
    readonly property string glyph:setup[prefix+"Glyph"] || "favorite"
    readonly property color pigment:setup[prefix+"Accent"] ? accent : ink
    readonly property bool bindsWheel:bindingFor("Up")!=="off" || bindingFor("Down")!=="off"
    readonly property bool hoverOnly:!!setup[prefix+"Hover"]
    readonly property bool showText:!bar.vertical && !!label && (!hoverOnly || revealed || visualFocus)
    readonly property int size:Math.max(12,Math.min(bar.h-10,setup.barIconSize || 19))
    property bool revealed:false
    property real remainder:0
    function bindingFor(name:string):string {return setup[prefix+name] || "off"}
    function trigger(name:string):void {
        if (!enabled || !visible || bar.tools.recording || host.guard?.locked || host.guard?.secure) return
        const key=bindingFor(name)
        const options=prefs.tuneIndex[prefix+"Left"]?.choices || []
        if (key==="off" || !options.some(row=>row[0]===key)) return
        if (key==="edit") {bar.theme.showTuning(prefix+"Glyph");return}
        if (key==="space-next" || key==="space-prev") {
            if (bar.canStep) bar.step(key==="space-next"?1:-1)
            return
        }
        if (key==="wall-next" || key==="wall-prev") {prefs.cycleWallpaper(key==="wall-next"?1:-1,false);return}
        if (key.startsWith("slot-")) {
            const choice=prefs.menu[Number(key.slice(5))-1]
            if (choice && choice.id!=="blank") bar.open(choice.id)
            else bar.open("customize")
            return
        }
        bar.open(key)
    }
    function scroll(delta:real):void {
        if (!bindsWheel || !delta) return
        if (remainder*delta < 0) remainder=0
        remainder+=delta
        if (Math.abs(remainder)<50) return
        trigger(remainder>0?"Up":"Down")
        remainder=0
    }
    objectName:"bar-button-custom-"+slot
    implicitHeight:Math.max(18,bar.h-6)
    implicitWidth:bar.vertical ? implicitHeight : Math.max(implicitHeight,Math.ceil(size+15+revealWidth))
    readonly property int extra:Math.min(155,labelText.implicitWidth)+6
    property real revealWidth:showText ? extra : 0
    Behavior on revealWidth {NumberAnimation {duration:button.prefs.millis(145);easing.type:Easing.OutCubic}}
    hoverEnabled:true
    focusPolicy:Qt.StrongFocus
    text:label || setup[prefix+"Tip"] || bar.host.info("custom-"+slot)?.name || ""
    Accessible.name:text
    readonly property string tipText: setup[prefix+"Tip"] || (showText ? "" : text)
    Keys.onReturnPressed:click()
    Keys.onEnterPressed:click()
    Keys.onMenuPressed:trigger("Right")
    onPressed: bar.hideTip(button)
    onClicked:trigger("Left")
    onHoveredChanged:{
        if (hovered && tipText.length > 0) bar.showTip(button, tipText, 460)
        else bar.hideTip(button)
        if (hovered) {
            bar.hoveringAction=button
            reveal.restart()
        } else {
            if (bar.hoveringAction===button) bar.hoveringAction=null
            revealed=false
            remainder=0
            reveal.stop()
        }
    }
    Timer {
        id:reveal
        interval:button.setup[button.prefix+"Delay"] ?? 100
        onTriggered:button.revealed=button.hovered
    }
    MouseArea {
        anchors.fill:parent
        acceptedButtons:Qt.MiddleButton|Qt.RightButton
        onClicked:mouse=>button.trigger(mouse.button===Qt.MiddleButton?"Middle":"Right")
        onWheel:e=>{
            const d=e.angleDelta.y || e.angleDelta.x || (e.pixelDelta.y || e.pixelDelta.x)*2
            e.accepted=button.bindsWheel && !!d
            if (e.accepted) button.scroll(d)
        }
    }
    background:Rectangle {
        radius:Math.min(height/2,button.prefs.barRadius)
        color:Qt.alpha(button.ink,button.down?.19:button.hovered?.11:0)
        border.width:button.visualFocus?2:0
        border.color:button.accent
    }
    contentItem:Item {
        clip:true
        Row {
            anchors.centerIn:parent
            layoutDirection:button.setup[button.prefix+"After"]?Qt.RightToLeft:Qt.LeftToRight
            Item {
                anchors.verticalCenter:parent.verticalCenter
                width:button.size+2;height:width
                Impl.IconImage {
                    id:art
                    anchors.fill:parent
                    source:button.file.startsWith("/")?button.host.fileUrl(button.file):""
                    sourceSize:Qt.size(width*2,height*2)
                    asynchronous:true
                    fillMode:Image.PreserveAspectFit
                    color:button.setup[button.prefix+"Tint"]?button.pigment:"transparent"
                    visible:status===Image.Ready
                }
                Text {
                    anchors.fill:parent
                    horizontalAlignment:Text.AlignHCenter;verticalAlignment:Text.AlignVCenter
                    font.family:button.bar.theme.symbolFamily;font.features:({"liga":1});font.pixelSize:button.size
                    color:button.pigment;text:button.glyph;visible:!art.visible
                }
            }
            Text {
                id:labelText
                anchors.verticalCenter:parent.verticalCenter
                width:Math.max(0,button.revealWidth)
                leftPadding:parent.layoutDirection===Qt.LeftToRight?6:0
                rightPadding:6-leftPadding
                font.family:button.bar.theme.family;font.pixelSize:button.setup.barTextSize || 14
                text:button.label;textFormat:Text.PlainText
                color:button.ink;elide:Text.ElideRight
                visible:width>0
            }
        }
    }
}

