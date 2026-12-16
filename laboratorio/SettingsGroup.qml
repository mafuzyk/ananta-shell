pragma ComponentBehavior: Bound
import QtQuick

Column {
    id: group
    required property var view
    required property var block
    readonly property var skin:view.skin
    spacing:9

    function find(key:string):var {
        for(let i=0;i<rows.count;++i) {
            const child=rows.itemAt(i)
            if(child?.field.id===key) return child
        }
        return null
    }
    DeskLabel {
        visible:!!text
        theme:group.skin;text:I18n.t(group.block.label)
        size:group.skin.body+(group.skin.mac?0:1);weight:670;width:parent.width
    }
    Rectangle {
        width:parent.width
        height:fields.height+2
        radius:group.skin.corner
        color:group.skin.win?"transparent":group.skin.border
        Column {
            id:fields;x:1;y:1;width:parent.width-2
            spacing:group.skin.line
            Repeater {
                id:rows
                model:group.block.items
                SettingsField {
                    required property int index
                    required property var modelData
                    width:fields.width
                    view:group.view;field:modelData
                    first:index===0;last:index===rows.count-1
                }
            }
        }
    }
}
