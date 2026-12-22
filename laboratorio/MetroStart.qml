pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls.Basic as Controls
import "MetroLayout.js" as Layout

Rectangle {
    id: start
    required property var browser
    readonly property var tools: browser.tools
    readonly property var prefs: browser.prefs
    readonly property var host: tools.host
    readonly property bool dark: prefs.darkFor("fluent")
    readonly property color ink: dark ? "#ffffff" : "#172035"
    readonly property int inset: Math.round(width*.074)
    readonly property int gap: Math.max(5, Math.round(height*.009))
    readonly property int pitch: Layout.tilePitch(width,height)
    readonly property int rows: 4
    readonly property real wheelFactor: 1.65
    readonly property real split: .36
    readonly property var pinned: Layout.pack((prefs.menu || []).filter(a=>a.id!=="blank" && a.id!=="dashboard"),rows)
    readonly property real dashX: pinned.reduce((n,t)=>Math.max(n,t.x+t.w),0)+(pinned.length?split:0)
    readonly property real appsX: dashX+2+split
    readonly property var sections: [
        {x:0,y:0,w:2,h:1,item:{id:"dashboard",name:I18n.t("Hoje"),symbol:"space_dashboard"}},
        {x:0,y:1,w:2,h:1,item:{id:"weather",name:I18n.t("Tempo"),symbol:"partly_cloudy_day"}},
        {x:0,y:2,w:1,h:1,item:{id:"agenda",name:I18n.t("Agenda"),symbol:"calendar_month"}},
        {x:1,y:2,w:1,h:1,item:{id:"now",name:I18n.t("Música"),symbol:"music_note"}},
        {x:0,y:3,w:2,h:1,item:{id:"system",name:I18n.t("Sistema"),symbol:"query_stats"}}
    ]
    readonly property int firstApp: pinned.length+sections.length
    readonly property var tiles: pinned.concat(sections.map(t=>Object.assign({},t,{x:t.x+dashX})),
        browser.apps.map((item,i)=>({x:appsX+Math.floor(i/rows),y:i%rows,w:1,h:1,item})))
    property int cursor: 0
    property bool keyboardNavigation: false
    readonly property var currentTile: cells.itemAt(cursor)?.item ?? null
    property string tab: ""
    color: dark ? "#16152f" : "#e8eff9"
    function resetScroll():void {
        wheel.stop();strip.cancelFlick();strip.contentX=0
        cursor=0;keyboardNavigation=false;tab=""
    }
    function reveal():void {
        wheel.stop();strip.cancelFlick()
        const t=tiles[cursor]
        if (!t) return
        const left=t.x*pitch, right=left+t.w*pitch+2*inset
        strip.contentX=Math.max(0,Math.min(strip.contentWidth-strip.width,Math.min(left,Math.max(strip.contentX,right-width))))
    }
    function apps():void {
        if (browser.apps.length) { cursor=firstApp; reveal() }
    }
    function activate(i:int,pointer:bool):void {
        keyboardNavigation=!pointer
        const t=tiles[i]
        if (!t) return
        if (i>=firstApp) browser.openApp(i-firstApp,pointer)
        else if (t.item.id==="apps") apps()
        else tools.action(t.item.id,pointer)
    }
    function press(e:var):bool {
        if (dashboard.item) { dashboard.item.key(e); return true }
        const k=e.key
        if (k===Qt.Key_Left || k===Qt.Key_Right || k===Qt.Key_Up || k===Qt.Key_Down)
            cursor=Layout.neighbor(tiles,cursor,Number(k===Qt.Key_Right)-Number(k===Qt.Key_Left),Number(k===Qt.Key_Down)-Number(k===Qt.Key_Up))
        else if (k===Qt.Key_Home) cursor=0
        else if (k===Qt.Key_End) cursor=tiles.length-1
        else if (k===Qt.Key_Tab || k===Qt.Key_Backtab || k===Qt.Key_PageDown || k===Qt.Key_PageUp) {
            const stops=[0,pinned.length,firstApp].filter((n,i,a)=>n<tiles.length && a.indexOf(n)===i)
            cursor=k===Qt.Key_Backtab || k===Qt.Key_PageUp || (e.modifiers & Qt.ShiftModifier)
                ? (stops.reverse().find(n=>n<cursor)??stops[0]) : (stops.find(n=>n>cursor)??0)
        } else if ([Qt.Key_Return,Qt.Key_Enter,Qt.Key_Space].includes(k)) {
            if (!e.isAutoRepeat) activate(cursor,false)
        } else return false
        keyboardNavigation=true
        reveal()
        return true
    }
    onTilesChanged: if (cursor>=tiles.length) cursor=0
    Text {
        x:start.inset; y:start.height*.041
        text:I18n.t("Iniciar"); color:start.ink
        font.family:start.browser.theme.family; font.pixelSize:Math.round(start.height*.069); font.weight:300
    }
    Row {
        anchors.right:parent.right; anchors.rightMargin:start.inset
        y:start.height*.062; spacing:8
        Text {
            text:start.host.user; textFormat:Text.PlainText; color:start.ink
            width:Math.min(implicitWidth,start.width*.21); elide:Text.ElideRight
            font.pixelSize:Math.round(start.height*.028); font.weight:start.height<640?400:350
            anchors.verticalCenter:parent.verticalCenter
        }
        Repeater {
            model:[["search",I18n.t("Pesquisar")],["palette",I18n.t("Personalizar")],["close",I18n.t("Fechar")]]
            delegate: Controls.AbstractButton {
                id: cmd
                required property var modelData
                width:Math.max(36,Math.round(start.height*.046));height:width
                Accessible.name:modelData[1];hoverEnabled:true
                Controls.ToolTip.visible:hovered;Controls.ToolTip.text:modelData[1]
                background:Rectangle { color:Qt.alpha(start.ink,cmd.hovered || cmd.visualFocus?.2:.07) }
                contentItem:DeskLabel {theme:start.browser.theme;glyph:cmd.modelData[0];size:21;color:start.ink}
                onClicked: {
                    if (modelData[0]==="close") start.tools.dismiss()
                    else if (modelData[0]==="search") start.browser.searchRequested=true
                    else start.tools.action("customize",true)
                }
            }
        }
    }
    Flickable {
        id:strip
        visible:!start.tab
        width:parent.width; y:start.height*.16; height:parent.height-y
        contentWidth:Math.max(width,2*start.inset+(start.appsX+Math.ceil(start.browser.apps.length/start.rows))*start.pitch)
        contentHeight:height; boundsBehavior:Flickable.StopAtBounds
        onMovementStarted:{wheel.stop();start.keyboardNavigation=false}
        onVisibleChanged:if (!visible) {wheel.stop();cancelFlick()}
        onContentWidthChanged:wheel.stop()
        onWidthChanged:wheel.stop()
        WheelScroll {id:wheel;target:strip;property:"contentX";prefs:start.prefs}
        flickableDirection:Flickable.HorizontalFlick
        Controls.ScrollBar.horizontal:Controls.ScrollBar {}
        WheelHandler {
            target:null; acceptedDevices:PointerDevice.Mouse | PointerDevice.TouchPad
            onWheel:event=>{
                start.keyboardNavigation=false
                const pixels=event.pixelDelta.x || event.pixelDelta.y
                const raw=pixels || (event.angleDelta.x || event.angleDelta.y)*start.pitch/120
                const d=raw*start.wheelFactor
                wheel.move(-d,strip.contentWidth-strip.width,!!pixels)
                event.accepted=true
            }
        }
        Repeater {
            model:[[0,I18n.t("Favoritos"),start.pinned.length],[start.dashX,"Dashboard",true],[start.appsX,I18n.t("Aplicativos"),start.browser.apps.length]]
            delegate:Text {
                required property var modelData
                visible:!!modelData[2]
                x:start.inset+Math.max(modelData[0]*start.pitch,modelData[0]===start.appsX?strip.contentX:0)
                text:modelData[1];color:start.ink;font.pixelSize:Math.round(start.height*.029);font.weight:start.height<640?400:350
            }
        }
        Repeater {
            id:cells
            model:start.tiles
            delegate:Loader {
                id:cell
                required property int index
                required property var modelData
                x:Math.round(start.inset+modelData.x*start.pitch); y:Math.round(start.height*.048)+modelData.y*start.pitch
                width:modelData.w*start.pitch-start.gap;height:modelData.h*start.pitch-start.gap
                active:x+width>=strip.contentX-start.pitch && x<=strip.contentX+strip.width+start.pitch
                sourceComponent:MetroTile { menu:start; tile:cell.modelData; position:cell.index }
            }
        }
    }
    Text {
        visible:!start.tab && !start.browser.metroSearch
        x:start.inset; width:start.width-2*x; anchors.bottom:parent.bottom; anchors.bottomMargin:12
        text:start.browser.errorText || (start.keyboardNavigation && start.currentTile?.clippedLabel ? start.currentTile.fullLabel : "")
        color:start.ink; textFormat:Text.PlainText; elide:Text.ElideRight
        font.family:start.browser.theme.family; font.pixelSize:Math.max(13,Math.round(start.pitch*.09))
    }
    Loader {
        id:dashboard
        active:!!start.tab; x:start.inset-22; width:start.width-2*x; y:start.height*.14; height:start.height-y
        sourceComponent:Dashboard {
            tools:start.tools; embedded:true
            onBackRequested:{start.tab="";start.tools.focusOverlay()}
            Component.onCompleted:resetView(start.tab)
        }
    }
}
