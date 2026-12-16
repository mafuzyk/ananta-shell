import QtQuick

Text {
    required property var theme
    property int size:16
    property int weight:530
    property string glyph:""
    font.family:glyph?theme.symbolFamily:theme.family
    font.weight:glyph?450:weight
    font.variableAxes:glyph?({}):({"wght":weight})
    font.features:({"liga":1})
    font.pixelSize:size
    textFormat:Text.PlainText
    text:glyph
    color:glyph?theme.accent:theme.ink
    maximumLineCount:1
    verticalAlignment:Text.AlignVCenter
    horizontalAlignment:glyph?Text.AlignHCenter:Text.AlignLeft
    elide:Text.ElideRight
    Accessible.ignored:!!glyph
}
