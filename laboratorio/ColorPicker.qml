pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Controls as Controls
import "Looks.js" as Looks

Controls.Popup {
    id:picker
    required property var theme
    property string title
    property color selectedColor
    property real hue:0
    property real saturation:0
    property real brightness:0
    readonly property color current:Qt.hsva(hue,saturation,brightness,1)
    readonly property color surface:Looks.popupSurface(picker.theme)
    readonly property bool lightSurface:Looks.luminance(surface)>=0.5
    readonly property color rimColor:Qt.alpha(picker.theme.ink,lightSurface?0.18:0.24)
    signal accepted(color result)
    anchors.centerIn:parent
    width:Math.min(480,(parent?.width || 504)-24)
    height:Math.min(468,(parent?.height || 492)-24)
    padding:21
    modal:true;focus:true
    closePolicy:Controls.Popup.CloseOnEscape | Controls.Popup.CloseOnPressOutside
    function setColor(c:color):void {
        if(c.hsvHue>=0) hue=c.hsvHue
        saturation=c.hsvSaturation
        brightness=c.hsvValue
        hex.text=c.toString().slice(-7).toUpperCase()
    }
    function sync():void {hex.text=current.toString().toUpperCase()}
    function apply():void {
        if(!hex.acceptableInput) return
        picker.accepted(hex.text.toLowerCase())
        close()
    }
    onOpened:setColor(selectedColor)
    background:Rectangle {radius:28;color:picker.surface;border.width:1;border.color:picker.rimColor}
    contentItem:Item {
        DeskLabel {x:2;theme:picker.theme;size:21;weight:620;text:picker.title;width:parent.width-48}
        DeskButton {anchors.right:parent.right;y:-6;title:I18n.t("Fechar");glyph:"close";theme:picker.theme;onClicked:picker.close()}
        Rectangle {
            id:field;x:0;y:48;width:parent.width;height:Math.max(110,parent.height-243);radius:18
            gradient:Gradient {
                orientation:Gradient.Horizontal
                GradientStop {position:0;color:"white"}
                GradientStop {position:1;color:Qt.hsva(picker.hue,1,1,1)}
            }
            Rectangle {
                anchors.fill:parent;radius:parent.radius
                gradient:Gradient {
                    GradientStop {position:0;color:"#00000000"}
                    GradientStop {position:1;color:"#ff000000"}
                }
            }
            Rectangle {
                width:21;height:21;radius:11
                x:picker.saturation*parent.width-10;y:(1-picker.brightness)*parent.height-10
                color:picker.current;border.width:3;border.color:"white"
                Rectangle {anchors.fill:parent;radius:11;color:"transparent";border.width:1;border.color:"#7006050d"}
            }
            MouseArea {
                anchors.fill:parent;cursorShape:Qt.CrossCursor
                function change(px:real,py:real):void {
                    picker.saturation=Math.max(0,Math.min(1,px/width))
                    picker.brightness=1-Math.max(0,Math.min(1,py/height))
                    picker.sync()
                }
                onPressed:e=>change(e.x,e.y)
                onPositionChanged:e=>{if(pressed) change(e.x,e.y)}
            }
        }
        Controls.Slider {
            id:rainbow;y:field.y+field.height+9;width:parent.width;height:40
            value:picker.hue;from:0;to:1
            Accessible.name:I18n.t("Matiz")
            onMoved:{picker.hue=value;picker.sync()}
            background:Rectangle {
                x:4;anchors.verticalCenter:parent.verticalCenter;width:parent.width-8;height:17;radius:9
                gradient:Gradient {
                    orientation:Gradient.Horizontal
                    GradientStop {position:0;color:"#ff0000"}
                    GradientStop {position:.1667;color:"#ffff00"}
                    GradientStop {position:.3333;color:"#00ff00"}
                    GradientStop {position:.5;color:"#00ffff"}
                    GradientStop {position:.6667;color:"#0000ff"}
                    GradientStop {position:.8333;color:"#ff00ff"}
                    GradientStop {position:1;color:"#ff0000"}
                }
            }
            handle:Rectangle {
                x:rainbow.leftPadding+rainbow.visualPosition*(rainbow.availableWidth-width)
                width:18;height:30;anchors.verticalCenter:parent.verticalCenter;radius:9
                border.width:3;border.color:picker.theme.ink;color:Qt.hsva(picker.hue,1,1,1)
            }
        }
        Row {
            y:rainbow.y+49;width:parent.width;spacing:9
            Repeater {
                model:["primary","secondary","tertiary","primary_container","surface","on_surface","surface_container_highest","source_color"]
                Controls.AbstractButton {
                    id:tone
                    required property string modelData
                    width:Math.max(28,(parent.width-63)/8);height:42
                    Accessible.name:picker.theme.colors[modelData]
                    background:Rectangle {
                        color:picker.theme.colors[tone.modelData];radius:15;border.color:tone.visualFocus?picker.theme.ink:picker.rimColor;border.width:tone.visualFocus?2:1
                    }
                    onClicked:picker.setColor(picker.theme.colors[modelData])
                }
            }
        }
        Row {
            x:0;anchors.bottom:parent.bottom;width:parent.width;spacing:8
            Rectangle {
                width:56;height:49;radius:14;color:picker.current
                border.width:1;border.color:picker.rimColor
                Rectangle {width:16;height:parent.height;radius:parent.radius;topRightRadius:0;bottomRightRadius:0;color:picker.selectedColor}
            }
            Controls.TextField {
                id:hex;width:Math.max(96,parent.width-313);height:49
                font.family:"monospace";font.pixelSize:17;color:picker.theme.ink
                selectByMouse:true;maximumLength:7;horizontalAlignment:Text.AlignHCenter
                validator:RegularExpressionValidator {regularExpression:/^#[a-fA-F0-9]{6}$/}
                Accessible.name:I18n.t("Cor hexadecimal")
                background:Rectangle {radius:14;color:picker.theme.chip;border.width:hex.activeFocus?2:1;border.color:hex.activeFocus?picker.theme.accent:picker.rimColor}
                onTextEdited:if(acceptableInput) picker.setColor(text)
                onAccepted:picker.apply()
            }
            DeskButton {theme:picker.theme;text:I18n.t("Cancelar");title:text;width:109;height:49;onClicked:picker.close()}
            DeskButton {theme:picker.theme;text:I18n.t("Escolher");title:text;primary:true;width:124;height:49;enabled:hex.acceptableInput;onClicked:picker.apply()}
        }
    }
}
