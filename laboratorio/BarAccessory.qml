pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Controls.Basic as C
import Quickshell.Networking
import Quickshell.Bluetooth
import "Looks.js" as Looks
import "TrayOrder.js" as TrayOrder

Loader {
    id:holder
    required property var bar
    required property string key
    property color ink:bar.ink
    property color accent:bar.accent
    readonly property var prefs:bar.prefs
    readonly property var services:bar.tools.services
    readonly property var setup:bar.setup
    readonly property bool vertical:bar.vertical
    readonly property var info:bar.host.info(key)
    readonly property bool reading:["ram","cpu","storage","temperature"].includes(key)
    readonly property bool volume:key==="audio" || key==="microphone"
    readonly property bool mic:key==="microphone"
    readonly property var audio:volume?(mic?services.mic:services.sink)?.audio:null
    readonly property string value:{
        if (key==="key-layout") return bar.tools.keyboard?.label || ""
        if (key==="key-locks" && !vertical) return bar.tools.keyboard?.locks || ""
        if (key==="wellbeing" && !vertical && selected) return bar.tools.wellbeing.label
        if (key==="timer" && setup.timerReadout && !vertical) return bar.tools.timekeeper?.label || ""
        if (key==="privacy" && setup.privacyLabel && !vertical) return bar.tools.privacy?.label || ""
        if (key==="record-screen" && bar.tools.screencast?.active && !vertical) return bar.tools.screencast.time
        if (key==="text") return setup.barText
        if (key==="energy" && setup.powerShow && !vertical) return bar.tools.energy?.profileLabel || ""
        if (volume && setup.volumeReadout && audio && !audio.muted) return bar.percent(audio.volume*100)
        if (!reading || !bar.stats?.ready) return ""
        if (key==="temperature") return bar.stats.temperature<0?"":Math.round(bar.stats.temperature)+"°"
        return bar.percent(key==="storage"?bar.stats.disk:key==="ram"?bar.stats.memory:bar.stats.cpu)
    }
    readonly property bool selected:{
        if (key==="key-locks") return !!bar.tools.keyboard?.locks
        if (key==="wellbeing") return !!bar.tools.wellbeing?.active
        if (key==="timer") return !!bar.tools.timekeeper?.active
        if (key==="privacy") return !!bar.tools.privacy?.active
        if (key==="record-screen") return !!bar.tools.screencast?.active
        if (volume) return !!audio && !audio.muted
        if (key==="night") return !!bar.tools.devices?.find(d=>d.name===bar.output?.name)?.lit
        if (key==="caffeine") return !!services.keepAwake
        if (key==="dnd") return prefs.doNotDisturb
        if (key==="themeMode") return prefs.darkFor(prefs.barTheme)
        if (key==="wifi") return !!services.desktop && Networking.wifiEnabled
        if (key==="bluetooth") return !!services.desktop && !!Bluetooth.defaultAdapter?.enabled
        return false
    }
    readonly property string icon:{
        if (key==="timer" && selected) return bar.tools.timekeeper.symbol
        if (key==="privacy" && selected) return bar.tools.privacy.symbol
        if (key==="record-screen" && selected) return "square"
        if (key==="audio" && !selected) return "volume_off"
        if (key==="microphone" && !selected) return "mic_off"
        if (key==="themeMode" && !selected) return "light_mode"
        if (key==="dnd" && !selected) return "notifications"
        return info?.symbol || "apps"
    }
    function activate():void {
        if (key==="key-layout" && bar.tools.keyboard) {bar.tools.keyboard.access();return}
        if (key==="themeMode") { prefs.setOption("settingsTone",selected?"light":"dark");return }
        if (mic) { services.toggleMute(true);return }
        if (reading) {bar.open("system");return}
        bar.open(key==="text"?"tuning":key)
    }

    active:key==="key-locks"?(selected || !setup.lockKeysAuto):key==="tray"?TrayOrder.trayActive(bar.host,setup.trayEnabled):
        key==="timer"?(!setup.timerAuto || selected):key!=="privacy" || !setup.privacyAuto || selected
    sourceComponent:key==="tray"?tray:key==="separator"?divider:key.startsWith("custom-")?userAction:button
    Component {
        id:userAction
        BarButton {
            bar:holder.bar;slot:Number(holder.key.slice(7))
            ink:holder.ink;accent:holder.accent
        }
    }
    Component {
        id:tray
        TrayStrip {
            id:trayButtons
            bar:holder.bar
            Binding {
                target: holder.bar
                property: "trayMenuOpen"
                when: trayButtons.menuOpen
                value: true
            }
            host:holder.bar.host;theme:holder.bar.theme
            vertical:holder.vertical;edge:holder.prefs.barEdge
            extent:holder.bar.h;ink:holder.ink;accent:holder.accent
            limit:holder.setup.trayLimit;iconSize:holder.setup.trayIconSize
            density:holder.setup.trayDensity/100
            monochrome:holder.setup.trayMono
            pinned:holder.prefs.listOption("trayPinned")
            hidden:holder.prefs.listOption("trayHidden")
            enableHyprland:holder.setup.trayEnabled
        }
    }
    Component {
        id:divider
        Item {
            implicitWidth:holder.vertical?holder.bar.h:holder.setup.barDivider
            implicitHeight:holder.vertical?holder.setup.barDivider:holder.bar.h
            Rectangle {
                anchors.centerIn:parent;visible:holder.setup.barDividerVisible
                width:holder.vertical?holder.bar.h*.48:1
                height:holder.vertical?1:holder.bar.h*.48
                color:Qt.alpha(holder.ink,.34)
            }
        }
    }
    Component {
        id:button
        C.AbstractButton {
            id:btn
            objectName:"bar-button-"+holder.key
            hoverEnabled:true;focusPolicy:Qt.StrongFocus
            readonly property bool showIcon:holder.key!=="text" && (!holder.vertical || !holder.value)
            implicitHeight:holder.bar.h-6
            implicitWidth:holder.vertical?holder.bar.h-6:Math.max(implicitHeight,content.implicitWidth+14)
            text:holder.key==="key-layout" && holder.bar.tools.keyboard ? holder.bar.tools.keyboard.detail :
                holder.key==="key-locks" && holder.bar.tools.keyboard ? holder.bar.tools.keyboard.ledText :
                holder.key==="privacy" && holder.bar.tools.privacy?.allowed?holder.bar.tools.privacy.summary:
                holder.key==="record-screen" && holder.selected?I18n.t("Parar gravação"):
                (holder.info?.name || "") + (holder.value?" · "+holder.value:"")
            Accessible.name:text;Accessible.checkable:!holder.reading && holder.key!=="text"
            Accessible.checked:holder.selected
            enabled:holder.key!=="caffeine" || holder.services.canChange
            onPressed: holder.bar.hideTip(btn)
            onClicked:holder.activate()
            Keys.onReturnPressed:click()
            onHoveredChanged: btn.hovered ? holder.bar.showTip(btn, btn.text, 420) : holder.bar.hideTip(btn)
            background:Rectangle {
                color:btn.hovered?Qt.alpha(holder.ink,.13):holder.selected && !holder.volume?Qt.alpha(holder.accent,.16):"transparent"
                radius:Math.min(height/2,holder.prefs.barRadius)
                border.width:btn.visualFocus?2:0;border.color:holder.accent
            }
            contentItem:Item {
                Row {
                    id:content;spacing:5; anchors.centerIn:parent
                    Text {
                        visible:btn.showIcon
                        text:holder.icon;color:holder.selected?holder.accent:holder.ink
                        font.family:holder.bar.theme.symbolFamily;font.features:({"liga":1})
                        font.pixelSize:Math.min(holder.bar.h-9,holder.setup.barIconSize || 19)
                        width:font.pixelSize+2;height:width;clip:true
                        horizontalAlignment:Text.AlignHCenter;verticalAlignment:Text.AlignVCenter
                        anchors.verticalCenter:parent.verticalCenter
                    }
                    Text {
                        visible:!!text
                        text:holder.value;color:holder.ink
                        textFormat:Text.PlainText;maximumLineCount:1;elide:Text.ElideRight
                        font.family:holder.bar.theme.family;font.pixelSize:holder.setup.barTextSize || 13
                        font.features:({"tnum":1})
                        fontSizeMode:Text.HorizontalFit;minimumPixelSize:10;horizontalAlignment:Text.AlignHCenter
                        width:Math.min(implicitWidth,holder.vertical?holder.bar.h-8:240)
                        anchors.verticalCenter:parent.verticalCenter
                    }
                }
            }
            TapHandler {
                acceptedButtons:Qt.MiddleButton
                enabled:holder.volume
                onTapped:holder.services.toggleMute(holder.mic)
            }
            WheelHandler {
                enabled:holder.volume
                acceptedDevices: PointerDevice.Mouse | PointerDevice.TouchPad
                onWheel:e=>{
                    const dy = e.angleDelta.y || e.pixelDelta.y
                    if (!dy) return
                    holder.services.stepVolume(holder.mic, dy)
                    e.accepted=true
                }
            }
        }
    }
}
