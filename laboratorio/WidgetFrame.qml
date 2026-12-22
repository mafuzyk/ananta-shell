pragma ComponentBehavior: Bound
import QtQuick

// Distâncias normalizadas na área útil, para a posição sobreviver a mudanças de resolução.
Item {
    id: tile
    required property var canvas
    required property string widgetId
    required property real originX
    required property real originY
    readonly property var pose: canvas.placements[widgetId]
    readonly property real zoom: pose?.zoom || 1
    readonly property real spaceX: Math.max(0,canvas.areaWidth-width*scale)
    readonly property real spaceY: Math.max(0,canvas.areaHeight-height*scale)
    readonly property bool focusTile: canvas.editing && canvas.picked===tile
    transformOrigin: Item.TopLeft
    scale: Math.min(canvas.areaWidth/width,canvas.areaHeight/height,canvas.ratio*zoom)
    x: canvas.leftEdge + (pose ? pose.x*spaceX : Math.max(0,Math.min(spaceX,originX-canvas.leftEdge)))
    y: canvas.topEdge + (pose ? pose.y*spaceY : Math.max(0,Math.min(spaceY,originY-canvas.topEdge)))
    z: focusTile?3:0

    function place(px:real,py:real,z:real):void {
        canvas.picked=tile
        canvas.editPosition(widgetId,(px-canvas.leftEdge)/Math.max(1,spaceX),
            (py-canvas.topEdge)/Math.max(1,spaceY),z)
    }
    function nudge(dx:real,dy:real,dz:real):void {
        place(x+dx,y+dy,Math.round(100*(zoom+dz))/100)
    }
    function cancelPlacement():void {
        tile.canvas.draft=mouse.fromDraft
        tile.canvas.history=mouse.fromHistory
        tile.canvas.placementFinished()
    }
    Rectangle {
        visible:tile.canvas.editing
        anchors.fill:parent;anchors.margins:-5
        z:90
        radius:Math.min(36,tile.canvas.theme.curve+3)
        color:mouse.pressed?"#18000000":"transparent"
        border.color:tile.focusTile?"white":Qt.alpha(tile.canvas.theme.accent,.84)
        border.width:tile.focusTile?3:2
        Rectangle {
            visible:tile.focusTile
            anchors.right:parent.right;anchors.top:parent.top
            width:66;height:31;radius:16;color:tile.canvas.theme.accent
            Text {
                anchors.centerIn:parent
                color:tile.canvas.theme.accentText
                font.family:tile.canvas.theme.family;font.pixelSize:15;font.bold:true
                text:Math.round(tile.zoom*100)+"%"
            }
        }
        MouseArea {
            id:mouse
            anchors.fill:parent
            property point start
            property real fromX
            property real fromY
            property var fromDraft
            property var fromHistory
            cursorShape:pressed?Qt.ClosedHandCursor:Qt.OpenHandCursor
            preventStealing:true
            onPressed:e=>{
                start=mouse.mapToItem(tile.canvas,e.x,e.y)
                fromX=tile.x
                fromY=tile.y
                fromDraft=tile.canvas.draft
                fromHistory=tile.canvas.history
                tile.canvas.picked=tile
            }
            onPositionChanged:e=>{
                if (!pressed) return
                const p=mouse.mapToItem(tile.canvas,e.x,e.y)
                let px=fromX+p.x-start.x, py=fromY+p.y-start.y
                const cx=(tile.canvas.width-tile.width*tile.scale)/2
                const cy=(tile.canvas.height-tile.height*tile.scale)/2
                if (Math.abs(px-cx)<8) px=cx
                if (Math.abs(py-cy)<8) py=cy
                tile.place(px,py,tile.zoom)
            }
            onReleased:tile.canvas.placementFinished()
            onCanceled:tile.cancelPlacement()
            onWheel:e=>{
                tile.nudge(0,0,e.angleDelta.y>0 ? .05 : -.05)
                tile.canvas.placementFinished()
                e.accepted=true
            }
        }
    }
}
