pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls.Basic as Controls

Item {
    id: row
    required property var view
    required property var field
    property bool isJay: false
    property bool first: false
    property bool last: false
    property bool grouped: true
    readonly property var skin:view.skin
    readonly property var prefs:view.prefs
    readonly property var editor:view.nativeEditor
    readonly property var value:isJay ? (editor.values[field.id] ?? field.default) : prefs[field.id]
    readonly property bool dirty:isJay && value!==editor.original[field.id]
    readonly property bool linked:field.kind==="link"
    readonly property bool ranged:field.kind==="range"
    readonly property bool compact:skin.mac || width<525
    readonly property bool stacked:ranged && width<555
    readonly property bool symbol:!!field.glyph && (skin.win || (linked && !skin.kde))
    readonly property string title:isJay?editor.labelFor(field):I18n.t(field.label)
    readonly property bool noReservation: !isJay && field.id==="barWindowGap" && (!prefs.reserveSpace || !!prefs.setup?.barHide)
    readonly property string hintText:noReservation ? I18n.t("Requer espaço reservado e barra sempre visível.") : I18n.t(field.hint || field.help)
    readonly property bool showHint:!!hintText && (!!field.lockedDefault || (noReservation && !stacked) || ((!skin.mac || linked) && width>475))
    readonly property bool marked:view.highlight===field.id
    readonly property bool off: !isJay && (
        ((field.id==="lockWeather" || field.id==="lockMedia") && !prefs.lockPanels)
        || (field.id==="action:layout" && (!prefs.widgetsVisible || !prefs.anyWidget))
        || noReservation || (field.id==="barMargin" && prefs.barStyle==="flush")
        || (field.id==="angle" && prefs.launcherMode!=="radial"))
    readonly property real pad:skin.mac?12:skin.kde?14:17
    readonly property real corner:grouped?skin.corner:0
    height:stacked?72:Math.max(skin.height,showHint?59:0)
    enabled:isJay?editor.ready && !field.lockedDefault:!off
    opacity:enabled?1:.51

    function setValue(next:var,record:bool):void {
        if (isJay) editor.change(field.id,next,record)
        else prefs.setOption(field.id,next)
    }
    function activate():void {
        if (!enabled) return
        switch (field.kind) {
        case "link":view.go(field.id,""); break
        case "bool":setValue(!value,true);break
        case "key":editor.recordFor(field);break
        case "choice":bot.item?.showOptions();break
        case "color":editor.pickColor(field);break
        }
    }
    component Word:DeskLabel { theme:row.skin }
    Rectangle {
        anchors.fill:parent
        topLeftRadius:row.first || row.skin.win ? row.corner:0;topRightRadius:topLeftRadius
        bottomLeftRadius:row.last || row.skin.win ? row.corner:0;bottomRightRadius:bottomLeftRadius
        border.color:row.marked || labelButton.visualFocus ? row.skin.accent : row.skin.border
        border.width:row.marked || labelButton.visualFocus?2:row.grouped && row.skin.win?1:0
        color:row.marked ? Qt.tint(row.skin.surface,Qt.alpha(row.skin.accent,.16)) :
            (labelButton.hovered && !row.ranged?Qt.tint(row.skin.surface,row.skin.hovered):row.grouped?row.skin.surface:"transparent")
        Behavior on color {ColorAnimation {duration:row.prefs.motion?105:0}}
    }
    Rectangle {
        visible:!row.skin.win && !row.last && row.grouped
        x:row.pad;width:parent.width-2*x;y:parent.height;height:1;color:row.skin.border
    }
    Rectangle {
        visible:row.dirty
        anchors.verticalCenter:parent.verticalCenter;x:4;width:3;height:17;radius:2
        color:row.skin.accent
    }
    Controls.AbstractButton {
        id:labelButton
        anchors.fill:parent
        enabled:!row.ranged
        hoverEnabled:true
        focusPolicy:row.linked?Qt.StrongFocus:Qt.NoFocus
        Accessible.name:row.title
        Accessible.ignored:!row.linked
        Controls.ToolTip.text:row.title
        Controls.ToolTip.visible:hovered && label.truncated
        Controls.ToolTip.delay:450
        onClicked:row.activate()
    }
    Word {
        visible:row.symbol
        x:row.pad;size:row.skin.win?22:18;height:parent.height
        color:row.skin.ink;glyph:row.field.glyph || ""
    }
    Column {
        id:caption
        x:row.pad+(row.symbol?(row.skin.win?38:30):0)
        width:Math.max(5,(row.stacked?row.width-row.pad:bot.x)-x-9)
        y:row.stacked?8:Math.round((parent.height-height)/2)
        spacing:2
        Word {
            id:label
            text:row.title;size:row.skin.body;weight:row.skin.ubuntu?545:row.skin.mac?480:450
            width:parent.width
        }
        Word {
            visible:row.showHint;width:parent.width
            text:row.hintText;color:row.skin.muted;size:row.skin.ubuntu?13:12
        }
    }
    Loader {
        id:bot
        anchors.right:parent.right;anchors.rightMargin:row.pad
        y:row.stacked?31:Math.round((parent.height-height)/2)
        sourceComponent:({bool:toggle,range:slider,choice:pick,key:button,color:button,link:arrow})[row.field.kind]
    }
    Component {
        id:arrow
        Word {size:19;glyph:"chevron_right";color:row.skin.muted}
    }
    Component {
        id:button
        SettingsButton {
            id:chooser
            skin:row.skin
            readonly property bool isColor:row.field.kind==="color"
            implicitWidth:Math.min(row.width*.48,Math.max(83,display.implicitWidth+(isColor?48:26)))
            hint:row.title + " · " + display.text
            onClicked:row.activate()
            contentItem:Item {
                Word {
                    id:display
                    x:12;width:parent.width-(chooser.isColor?48:24);height:parent.height
                    text:row.editor.display(row.field,row.value)
                    size:row.skin.mac?12:13;horizontalAlignment:Text.AlignHCenter
                }
                Rectangle {
                    visible:chooser.isColor
                    anchors.right:parent.right;anchors.rightMargin:8;anchors.verticalCenter:parent.verticalCenter
                    width:24;height:15;radius:4;border.width:1;border.color:row.skin.border
                    color:visible ? String(row.value) : "transparent"
                }
            }
        }
    }
    Component {
        id:toggle
        Controls.AbstractButton {
            id:check
            readonly property bool box:row.skin.kde
            readonly property real railWidth:box?21:row.skin.ubuntu?46:row.skin.mac?34:40
            readonly property bool held:pressed || down
            implicitWidth:railWidth+(row.skin.win && row.width>510?97:0)
            implicitHeight:32
            padding:0;hoverEnabled:true
            Accessible.name:row.title
            Accessible.role:Accessible.CheckBox
            Accessible.checkable:true
            Accessible.checked:!!row.value
            onClicked:row.activate()
            contentItem:Item {
                Word {
                    visible:check.width>check.railWidth
                    text:row.value?I18n.t("Ativado"):I18n.t("Desativado")
                    width:parent.width-check.railWidth-11;height:parent.height
                    horizontalAlignment:Text.AlignRight;size:13
                }
                Rectangle {
                    id:rail
                    width:check.railWidth;height:check.box?21:row.skin.ubuntu?25:row.skin.mac?20:21
                    anchors.right:parent.right;anchors.verticalCenter:parent.verticalCenter
                    radius:check.box?4:height/2
                    border.width:check.visualFocus?2:row.skin.win && !row.value || check.box?1:0
                    border.color:check.visualFocus?row.skin.link:check.box && row.value?row.skin.accent:row.skin.muted
                    color:row.value ? (check.box?Qt.alpha(row.skin.accent,.33):row.skin.accent) :
                        check.box?row.skin.button:Qt.alpha(row.skin.ink,row.skin.win?.04:.21)
                    Behavior on color { MotionColor { prefs:row.prefs; token:"elementMoveFast" } }
                    Word {
                        visible:check.box && !!row.value
                        glyph:"check";color:row.skin.ink;size:19;anchors.centerIn:parent
                    }
                    Rectangle {
                        visible:!check.box
                        readonly property int space:row.skin.win?4:2
                        readonly property real restWidth:rail.height-2*space
                        readonly property real targetWidth:restWidth+(check.held?3:0)
                        x:row.value?rail.width-space-targetWidth:space
                        width:targetWidth;height:restWidth;y:space;radius:height/2
                        color:row.skin.win?!row.value?row.skin.muted:row.skin.accentText:"#ffffff"
                        Behavior on x { MotionNumber { prefs:row.prefs; base:190; curveName:"switchThumb" } }
                        Behavior on width { MotionNumber { prefs:row.prefs; base:160; curveName:"switchThumb" } }
                    }
                }
            }
        }
    }
    Component {
        id:slider
        Item {
            implicitWidth:row.stacked?row.width-2*row.pad:Math.min(320,row.width*.48)
            implicitHeight:34
            Controls.Slider {
                id:range
                objectName:"settings-slider-"+row.field.id
                property bool recorded:false
                from:row.field.min;to:row.field.max;stepSize:row.field.step;value:row.value
                width:parent.width-83;height:parent.height
                snapMode:Controls.Slider.SnapAlways
                Accessible.name:row.title
                onPressedChanged:if(!pressed) recorded=false
                onMoved:{
                    const numeric=Number(value.toFixed(4))
                    if (row.value!==numeric) {
                        if(row.isJay) row.setValue(numeric,!recorded)
                        else row.prefs.setOption(row.field.id,numeric)
                        recorded=pressed
                    }
                }
                background:Rectangle {
                    x:range.leftPadding
                    anchors.verticalCenter:parent.verticalCenter
                    width:range.availableWidth;height:5;radius:3
                    color:Qt.alpha(row.skin.ink,.17)
                    Rectangle {width:parent.width*range.visualPosition;height:parent.height;radius:3;color:row.skin.accent}
                }
                handle:Rectangle {
                    x:range.leftPadding+range.visualPosition*(range.availableWidth-width)
                    anchors.verticalCenter:parent.verticalCenter
                    width:18;height:18;radius:10
                    border.width:range.visualFocus?2:1;border.color:range.visualFocus?row.skin.link:row.skin.border
                    color:row.skin.ubuntu?row.skin.accent:row.skin.button
                    Rectangle {
                        visible:row.skin.win;width:12;height:12;radius:6;anchors.centerIn:parent;color:row.skin.accent
                    }
                }
            }
            Word {
                x:parent.width-80;width:80;height:parent.height
                size:row.skin.body-1;horizontalAlignment:Text.AlignRight
                font.features:({"tnum":1})
                text:row.isJay?row.editor.display(row.field,row.value):I18n.number(row.value)+row.field.unit
            }
        }
    }
    Component {
        id:pick
        Controls.ComboBox {
            id:combo
            objectName:"settings-choice-"+row.field.id
            implicitWidth:Math.min(row.width*.43,Math.max(row.skin.mac?105:144,display.implicitWidth+54))
            implicitHeight:row.skin.mac?26:row.skin.ubuntu?36:32
            model:row.field.choices.map(c=>({value:c.value,label:I18n.option(row.field.id,c.label)}))
            textRole:"label";valueRole:"value"
            currentIndex:row.field.choices.findIndex(c=>c.value===row.value)
            Accessible.name:row.title
            onActivated:index=>row.setValue(row.field.choices[index].value,true)
            function showOptions():void { forceActiveFocus();popup.open() }
            contentItem:Word {
                id:display
                leftPadding:10;rightPadding:30;size:row.skin.body-1
                text:combo.currentText
                horizontalAlignment:row.skin.ubuntu?Text.AlignRight:Text.AlignLeft
            }
            background:Rectangle {
                color:row.skin.ubuntu?"transparent":row.skin.button
                radius:row.skin.mac?6:5
                border.color:combo.visualFocus?row.skin.accent:row.skin.border
                border.width:combo.visualFocus?2:row.skin.ubuntu?0:1
            }
            indicator:Rectangle {
                x:combo.width-width-5;anchors.verticalCenter:parent.verticalCenter
                width:17;height:17;radius:5
                color:row.skin.mac?row.skin.accent:"transparent"
                Word {
                    anchors.centerIn:parent;glyph:row.skin.mac?"unfold_more":"expand_more"
                    size:row.skin.mac?15:18;color:row.skin.mac?row.skin.accentText:row.skin.ink
                }
            }
            delegate:Controls.ItemDelegate {
                required property var modelData
                required property int index
                width:combo.popup.width-8;height:row.skin.mac?28:35
                highlighted:combo.highlightedIndex===index
                contentItem:Word {leftPadding:5;size:row.skin.body-1;text:modelData.label}
                background:Rectangle {
                    radius:4;color:parent.highlighted?Qt.alpha(row.skin.accent,.22):"transparent"
                }
            }
            popup:Controls.Popup {
                id:menu
                width:Math.max(186,combo.width);x:combo.width-width;y:combo.height+2
                implicitHeight:Math.min(278,choices.contentHeight+8)
                padding:4;margins:10
                onAboutToShow:row.view.overlay=menu
                onClosed:if(row.view.overlay===menu) row.view.overlay=null
                background:Rectangle {radius:8;color:row.skin.button;border.color:row.skin.border;border.width:1}
                contentItem:ListView {
                    id:choices
                    clip:true;model:combo.popup.visible?combo.delegateModel:null
                    currentIndex:combo.highlightedIndex
                    Controls.ScrollBar.vertical:Controls.ScrollBar{}
                }
            }
        }
    }
}
