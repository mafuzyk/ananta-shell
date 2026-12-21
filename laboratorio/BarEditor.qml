pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls as Controls
import "DockRules.js" as DockRules

Item {
    id: editor
    required property var tools
    readonly property var prefs: tools.prefs
    readonly property var theme: tools.theme
    property var draft: []
    property var pinChanges: ({added:[], removed:[]})
    readonly property var candidates: ["files","apps","browser","images","agenda","notes","now","wallpaper","calc","editor","terminal","settings"]
    function key(item:var):string { return item?.entry?.id ? "app:"+item.entry.id : String(item?.id || item) }
    function reset():void {
        const saved=Array.isArray(prefs.dockOrder) ? prefs.dockOrder : []
        draft=saved.length ? saved.slice() : (prefs.menu || []).map(key)
        pinChanges={added:(prefs.dockPinChanges?.added || []).slice(),removed:(prefs.dockPinChanges?.removed || []).slice()}
    }
    function move(index:int,delta:int):void {
        const next=draft.slice(), target=index+delta
        if (index<0 || target<0 || target>=next.length) return
        const item=next.splice(index,1)[0]; next.splice(target,0,item); draft=next
    }
    function remove(index:int):void {
        const pin=prefs.resolve(draft[index]); if (!pin) return
        pinChanges=DockRules.pinChange(pinChanges,pin,false)
        const next=draft.slice();next.splice(index,1);draft=next
    }
    function add(key:string):void {
        if (draft.includes(key)) return
        const pin=prefs.resolve(key);if (!pin || pin.missing) return
        pinChanges=DockRules.pinChange(pinChanges,pin,true);draft=draft.concat([key])
    }
    function accept():void { prefs.dockOrder = draft; prefs.dockPinChanges = pinChanges; prefs.save(); tools.dismiss() }
    Component.onCompleted: reset()
    Rectangle { anchors.fill:parent;color:theme.base }
    Column {
        anchors.centerIn:parent;width:Math.min(parent.width-40,650);spacing:10
        Text { text:I18n.t("Personalizar barra e dock");color:theme.ink;font.pixelSize:24;font.bold:true }
        Text { text:I18n.t("Reordene, remova ou adicione itens. As alterações só serão gravadas ao concluir.");color:theme.muted;wrapMode:Text.Wrap;width:parent.width }
        ListView {
            width:parent.width;height:Math.min(360,Math.max(90,draft.length*46));clip:true;model:editor.draft
            delegate:Row {
                required property string modelData;required property int index;width:ListView.view.width;spacing:5;height:40
                Rectangle {
                    width:28;height:parent.height;color:"transparent"
                    Text { anchors.centerIn:parent;text:"⋮⋮";color:editor.theme.muted }
                    MouseArea {
                        id:drag;anchors.fill:parent;cursorShape:Qt.OpenHandCursor
                        property int startIndex:-1
                        drag.target: row;drag.axis:Drag.YAxis
                        onPressed:startIndex=row.index
                        onReleased: {
                            const target=Math.max(0,Math.min(editor.draft.length-1,Math.round(row.y/row.height)))
                            editor.move(startIndex,target-startIndex)
                            row.y=0
                            startIndex=-1
                        }
                    }
                }
                Text { width:parent.width-210;text:editor.prefs.resolve(modelData)?.name || modelData;color:editor.theme.ink;elide:Text.ElideRight;verticalAlignment:Text.AlignVCenter }
                Controls.Button { text:"↑";enabled:index>0;onClicked:editor.move(index,-1) }
                Controls.Button { text:"↓";enabled:index+1<editor.draft.length;onClicked:editor.move(index,1) }
                Controls.Button { text:I18n.t("Remover");onClicked:editor.remove(index) }
            }
        }
        Flow { width:parent.width;spacing:6
            Repeater { model:editor.candidates.filter(k=>!editor.draft.includes(k))
                delegate:Controls.Button { required property string modelData;text:I18n.t("Adicionar")+" · "+modelData;onClicked:editor.add(modelData) }
            }
        }
        Row { spacing:8
            Controls.Button { text:I18n.t("Cancelar");onClicked:tools.dismiss() }
            Controls.Button { text:I18n.t("Concluir");onClicked:editor.accept() }
        }
    }
}
