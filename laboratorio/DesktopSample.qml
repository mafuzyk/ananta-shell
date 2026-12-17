pragma ComponentBehavior: Bound
import QtQuick
import "Looks.js" as Looks

// Draw the chrome at thumbnail size so previews follow the selected palette,
// panel edge and wallpaper without a screenshot of the user's windows.
Item {
    id: preview
    required property var view
    required property string path
    property string mode:"tone"
    property string tone:"light"
    property var spec: view.prefs
    property color fill: view.skin.accent
    property int rounding: 7
    property bool profiling: false
    readonly property bool grouped: profiling && spec?.barStyle === "islands"
    readonly property bool dark: tone==="dark"
    readonly property bool scene: mode==="tone" || mode==="look"
    readonly property bool night:mode==="lock"
    readonly property real r:Math.max(1,Math.min(width,height))
    readonly property bool large:width>200
    readonly property bool showBar:!night && mode!=="wall" && (!scene || view.skin.kde)
    readonly property bool vertical:spec?.barEdge==="left" || spec?.barEdge==="right"
    readonly property string barSide:["top","bottom","left","right"].includes(spec?.barEdge)?spec.barEdge:"top"
    readonly property bool barShown:showBar && spec?.barVisible!==false
    readonly property color barSurface:spec?.barTheme==="yaru" ? Qt.alpha(spec?.tuning?.bgColor || "#131313",(spec.barAlpha??100)/100) : dark || ["apple","yaru","material"].includes(spec?.barTheme)?"#cd19191d":"#e5f8faff"
    readonly property string dockLayout:spec?.dockLayout==="bar"?"bar":"compact"
    readonly property bool dockBar:dockLayout==="bar"
    readonly property string dockSide:spec?.dockSide ||
        (["top","bottom","left","right"].includes(spec?.dockEdge)?spec.dockEdge:(spec?.barEdge==="bottom"?"top":"bottom"))
    readonly property bool dockVertical:dockSide==="left" || dockSide==="right"
    readonly property bool ubuntuDock:dockBar && spec?.barTheme==="yaru" && spec?.dockStyle==="rail"
    readonly property real barDepth:!barShown?0:grouped?Math.max(2,r*.022)+Math.max(3.5,r*.061):
        (barSide==="left" || barSide==="right"?r*.056:r*.066)
    readonly property var dockIcons:["#2194ed","#efa840","#157bdc","#8c55d6","#f05277","#df5030","#20bc8e","#6287af","#a1a5ae"]
    Rectangle {
        anchors.fill:parent;radius:preview.rounding
        gradient:Gradient {
            GradientStop {position:0;color:Qt.lighter(preview.fill,1.42)}
            GradientStop {position:1;color:Qt.darker(preview.fill,1.62)}
        }
    }
    RoundedArt {
        anchors.fill:parent
        sampleWidth:Math.max(145,Math.ceil(preview.width*1.8))
        source:preview.path?preview.view.host.fileUrl(preview.path):""
        radius:preview.rounding
        shade:preview.night?preview.view.prefs.lockShade/100:0
        blur:preview.night?preview.view.prefs.lockBlur*.01:0
        visible:!!preview.path
    }
    Rectangle {
        visible:preview.scene && preview.view.skin.ubuntu && preview.mode==="tone"
        anchors.fill:parent;radius:preview.rounding
        color:preview.dark?"#44241f2a":"#21ffffff"
    }
    component SampleWindow: Rectangle {
        id: sample
        property bool dim:preview.dark
        property bool back:false
        property color highlight:preview.fill
        radius:Math.ceil(preview.r*.035)
        border.color:"#37000000";border.width:1
        color:dim?"#343538":"#fdfdff"
        Rectangle {
            x:1;y:1;width:parent.width-2;height:parent.height*.22
            color:sample.dim?"#1d1d21":"#dee3e9"
            topLeftRadius:sample.radius;topRightRadius:sample.radius
        }
        Row {
            visible:preview.view.skin.mac || preview.mode==="look"
            x:parent.width*.06;y:parent.height*.09
            spacing:Math.max(1,preview.r*.014)
            Repeater {
                model:["#fb6559","#ffb429","#48c450"]
                Rectangle {
                    required property string modelData
                    width:Math.max(1.5,preview.r*.027);height:width;radius:width
                    color:modelData
                }
            }
        }
        Rectangle {
            visible:!sample.back
            x:1;y:parent.height*.22;width:parent.width*.31;height:parent.height-y-1
            color:sample.dim?"#242428":"#ecedf3"
            bottomLeftRadius:sample.radius
            Rectangle {
                anchors.horizontalCenter:parent.horizontalCenter
                y:parent.height*.29;width:parent.width*.87;height:parent.height*.18;radius:height*.23
                color:sample.highlight
            }
        }
        Column {
            x:parent.width*.4;y:parent.height*.38;spacing:parent.height*.094
            Repeater {
                model:3
                Rectangle {
                    required property int index
                    height:Math.max(1,sample.height*.055);radius:height
                    width:sample.width*(index===1?.37:.5)
                    color:index===0 && preview.mode!=="look" ? sample.highlight:sample.dim?"#83848c":"#cdd2da"
                }
            }
        }
        Rectangle {
            visible:!sample.back && preview.view.skin.ubuntu
            x:parent.width*.735;y:parent.height*.64
            width:parent.width*.185;height:parent.height*.165
            radius:height/2;color:sample.highlight
            Rectangle {
                x:parent.width-width-1;y:1;height:parent.height-2;width:height
                radius:height/2;color:"white"
            }
        }
    }
    Item {
        anchors.fill:parent
        visible:preview.scene
        SampleWindow {
            x:parent.width*.12;y:parent.height*.16
            width:parent.width*.62;height:parent.height*.58
            back:true
        }
        SampleWindow {
            x:parent.width*.27;y:parent.height*.29
            width:parent.width*.62;height:parent.height*.57
            dim:preview.dark || preview.tone==="auto"
        }
    }
    // Profile thumbnails model chrome only. They do not render live windows,
    // contacts, photographs or the contents of a user's notes.
    Item {
        id: sampleBar
        visible: preview.grouped && preview.barShown
        readonly property real unit: Math.max(3.5,preview.r * .061)
        readonly property real available: preview.vertical ? height : width
        readonly property var groups: preview.spec?.groups || preview.spec?.bars?.[preview.spec?.deckStyle || 0] || [[],[],[]]
        anchors.fill: parent
        anchors.margins: Math.max(2,preview.r*.022)
        Repeater {
            model: sampleBar.visible ? 3 : 0
            Rectangle {
                id: sampleGroup
                required property int index
                readonly property var entries: sampleBar.groups[index] || []
                readonly property real extent: Math.min(sampleBar.available*.31, (entries.length*.72+.65)*sampleBar.unit)
                readonly property real along: (sampleBar.available-extent)*index/2
                visible: entries.length > 0
                width: preview.vertical ? sampleBar.unit : extent
                height: preview.vertical ? extent : sampleBar.unit
                x: preview.vertical ? (preview.spec?.barEdge==="right" ? parent.width-width : 0) : along
                y: preview.vertical ? along : (preview.spec?.barEdge==="bottom" ? parent.height-height : 0)
                color: Qt.alpha(Qt.darker(preview.fill,6), Math.max(.38,(preview.spec?.barAlpha ?? 93)/100))
                radius: Math.min(width,height)/2
                border.width: preview.spec?.barBorder && preview.large ? .5 : 0
                border.color: Qt.alpha(preview.fill,.7)
                Grid {
                    columns: preview.vertical ? 1 : Math.min(5,sampleGroup.entries.length)
                    anchors.centerIn: parent
                    spacing: sampleBar.unit*.18
                    Repeater {
                        model: sampleGroup.entries.slice(0,5)
                        Rectangle {
                            required property string modelData
                            width: Math.min(sampleBar.unit*.42,sampleGroup.extent*.13)
                            height: width
                            radius: modelData === "menu" ? .4 : width/2
                            color: modelData === "dashboard" ? "white" : Qt.lighter(preview.fill,1.2)
                        }
                    }
                }
            }
        }
    }
    Item {
        id: sampleTiles
        anchors.fill: parent
        anchors.margins: preview.r*.085
        visible: preview.profiling && !!preview.spec?.widgetsVisible && preview.large
        readonly property var more: Looks.extraWidgets(preview.spec?.tuning)
        readonly property var dynamic: Looks.placeWidgets(more,preview.spec?.positions || {},[],1920,760,1)
        readonly property var icons: ({calendar:"calendar_month",clock:"schedule",weather:"partly_cloudy_day",
            identity:"person",player:"music_note",stats:"query_stats",timers:"timer",world:"public",
            portrait:"image",convert:"photo_library",notes:"edit_note",tasks:"task_alt"})
        readonly property var aligned: ({calendar:[0,.5],clock:preview.spec?.widgetLayout==="center" ? [.5,.04] :
            preview.spec?.widgetLayout==="column" ? [0,.92] : [preview.spec?.widgetCalendar ? .27 : 0,.5],
            identity:[.81,.42],weather:[.81,.58],player:[1,.5]})
        Repeater {
            model: sampleTiles.visible ? Object.keys(sampleTiles.icons).filter(k=>
                preview.spec?.[Looks.widgetInfo[k][1]] && (preview.spec?.positions?.[k] || sampleTiles.aligned[k])).concat(sampleTiles.more.map(item=>item.id)) : []
            Rectangle {
                id: tile
                required property string modelData
                readonly property var extra:sampleTiles.dynamic[modelData]
                readonly property var pose: preview.spec.positions?.[modelData] || (extra?
                    {x:extra.x/Math.max(1,1920-extra.w),y:extra.y/Math.max(1,760-extra.h)}:null)
                readonly property var size: Looks.tileSize(modelData,preview.spec) || [260,160]
                readonly property real ratio: Math.min(sampleTiles.width/1920,sampleTiles.height/760) *
                    (preview.spec.widgetScale ?? 100)/100 * (pose?.zoom || 1)
                width: Math.min(parent.width,size[0]*ratio)
                height: Math.min(parent.height,size[1]*ratio)
                x: (parent.width-width)*(pose?.x ?? sampleTiles.aligned[modelData]?.[0] ?? 0)
                y: (parent.height-height)*(pose?.y ?? sampleTiles.aligned[modelData]?.[1] ?? 0)
                color: Qt.alpha(Qt.darker(preview.fill,5),(preview.spec?.widgetAlpha ?? 87)/100)
                radius: Math.min(width,height)*.22
                DeskLabel {
                    theme: preview.view.skin
                    anchors.centerIn: parent
                    glyph: sampleTiles.icons[tile.modelData] || Looks.metricIcons[tile.modelData]
                    color: Qt.lighter(preview.fill,1.2)
                    size: Math.max(4,Math.min(tile.width,tile.height)*.58)
                }
            }
        }
    }
    Rectangle {
        visible:preview.barShown && !preview.grouped
        x:preview.barSide==="right"?parent.width-width:0
        y:preview.barSide==="bottom"?parent.height-height:0
        width:preview.vertical?preview.r*.056:parent.width
        height:preview.vertical?parent.height:preview.r*.066
        radius:preview.ubuntuDock?0:2
        color:preview.barSurface
        Row {
            visible:!preview.vertical
            x:preview.spec?.barTheme==="fluent"?(parent.width-width)/2:preview.r*.018
            anchors.verticalCenter:parent.verticalCenter
            spacing:preview.r*.017
            Repeater {
                model:["#0786f4","#f9b707","#5184e9","#13b595","#854ee2"]
                Rectangle {
                    required property string modelData
                    width:preview.r*.04;height:width;radius:width*.18;color:modelData
                }
            }
        }
    }
    Rectangle {
        id:dockPanel
        visible:preview.mode==="desktop" && preview.spec?.dockMode!=="off"
        readonly property bool side:preview.dockVertical
        readonly property real leftEdge:preview.barShown && preview.barSide==="left"?preview.barDepth:0
        readonly property real rightEdge:parent.width-(preview.barShown && preview.barSide==="right"?preview.barDepth:0)
        readonly property real topEdge:preview.barShown && preview.barSide==="top"?preview.barDepth:0
        readonly property real bottomEdge:parent.height-(preview.barShown && preview.barSide==="bottom"?preview.barDepth:0)
        // Compact follows the old floating pill. Bar fills the edge segment left
        // free by the main bar, so thumbnails never stack the two surfaces.
        width:preview.dockBar?(side?preview.r*.072:rightEdge-leftEdge):(side?preview.r*.072:parent.width*.44)
        height:preview.dockBar?(side?bottomEdge-topEdge:preview.r*.079):(side?parent.height*.69:preview.r*.079)
        radius:preview.dockBar?0:4
        x:preview.dockBar?(side?(preview.dockSide==="left"?leftEdge:rightEdge-width):leftEdge):
            (side?(preview.dockSide==="left"?4:parent.width-width-4):(parent.width-width)/2)
        y:preview.dockBar?(side?topEdge:(preview.dockSide==="top"?topEdge:bottomEdge-height)):
            (side?(parent.height-height)/2:(preview.dockSide==="top"?4:parent.height-height-4))
        color:preview.ubuntuDock?preview.barSurface:(preview.spec?.dockStyle==="glass"?"#99fafaff":"#d91b1c21")
        Grid {
            columns:dockPanel.side?1:9
            spacing:preview.r*.024
            x:preview.dockBar && !dockPanel.side ? spacing : (parent.width-width)/2
            y:preview.dockBar && dockPanel.side ? spacing : (parent.height-height)/2
            Repeater {
                model:preview.dockIcons
                Rectangle {
                    required property string modelData
                    width:preview.r*.048;height:width;radius:width*.24;color:modelData
                }
            }
        }
        Item {
            id:barContent
            visible:preview.dockBar
            anchors.fill:parent
            readonly property real icon:preview.r*.048
            readonly property real pad:preview.r*.024
            // Ubuntu keeps the launcher apart at the far end of the dark panel.
            Rectangle {
                visible:preview.ubuntuDock
                width:barContent.icon;height:width;radius:width*.24
                x:preview.dockVertical?Math.round((parent.width-width)/2):parent.width-width-barContent.pad
                y:preview.dockVertical?parent.height-height-barContent.pad:Math.round((parent.height-height)/2)
                color:"#f2f2f4"
                Grid {
                    anchors.centerIn:parent;columns:2;spacing:Math.max(.7,barContent.icon*.1)
                    Repeater {
                        model:4
                        Rectangle {
                            width:Math.max(1,barContent.icon*.18);height:width
                            radius:width*.25;color:"#2b2b30"
                        }
                    }
                }
            }
        }
    }
    DeskLabel {
        visible:preview.night
        theme:preview.view.skin
        anchors.centerIn:parent;anchors.verticalCenterOffset:-preview.r*.13
        size:preview.r*.22;weight:560;color:"white";text:preview.view.prefs.minutes(preview.view.host.now)
    }
    Rectangle {
        anchors.fill:parent;color:"transparent";border.width:1
        radius:preview.rounding;border.color:"#221c1e23"
    }
}
