pragma ComponentBehavior: Bound
import QtQuick
import Quickshell

ShellRoot {
    id:test
    readonly property var profile:prefs
    readonly property var publisher:publish
    PalettePublisher {id:publish;host:test}
    readonly property var modules:["menu","spaces","controls","settings","dashboard","agenda","weather","now","dock","system","windows","custom-2"].map(id=>({id}))
    readonly property var distro:({backgrounds:""})
    readonly property string initialPath:""
    readonly property string nordPath:""
    readonly property string distroPath:""
    readonly property string lorePath:""
    readonly property string landscapePath:""
    readonly property string defaultAvatar:""
    readonly property string assets:Quickshell.shellPath("paisagem")
    readonly property int wallpaperWidth:1920
    readonly property string activePath:""
    readonly property string selectedScheme:"tonal-spot"
    readonly property var schemes:[]
    readonly property var tools:({recording:false,page:""})
    readonly property bool folderDialog:false
    property bool follow:true
    readonly property var palette:preview.colors
    Matugen {id:preview;follow:false}
    readonly property date now:new Date(2026,11,13,20,15,41)
    function fileUrl(path:string):string {return path ? "file://"+path : ""}
    DesktopProfile {id:prefs;host:test}
    FontLoader {id:symbols;source:Qt.resolvedUrl("fontes/icons.woff2")}
    FontLoader {id:regular;source:Qt.resolvedUrl("fontes/sans-web.woff2")}
    QtObject {
        id:colors
        readonly property var model:test
        property string family:regular.name || "Noto Sans"
        property string symbolFamily:symbols.name || "Noto Sans"
        property color accent:"#c1bfff"
        property color accentText:"#232258"
        property color ink:"#f0ebfa"
        property color base:"#292558"
        property color faint:"#c5c3da"
        property color chip:"#393952"
        property color panelColor:"#16151e"
        property int curve:22
        function dynamicAccent(light:bool):color {return accent}
    }
    SettingsStyle {id:style;theme:colors}
    readonly property var skins:["material","apple","fluent","yaru","breeze"]
    property int step:0
    readonly property int index:Number(Quickshell.env("ANANTA_PROBE_INDEX") || "0")
    property bool saving:false
    property int groupIndex:0
    readonly property string folder:Quickshell.env("ANANTA_SHOTS") || ""
    Window {
        id:surface
        visible:true;width:1220;height:736
        color:plate.color
        Rectangle {
            id:plate
            width:[1172,469,746,608,685][test.index]
            height:664
            anchors.centerIn:parent
            color:page.material ? colors.panelColor : style.bg
            TuningPage {
                id:page
                anchors.fill:parent;anchors.margins:14
                theme:colors;skin:test.index?style:null
            }
        }
    }
    function find(node:var,name:string):var {
        if (!node?.visible) return null
        if (node.objectName===name) return node
        for (const c of node.children||[]) {
            const found=find(c,name)
            if (found) return found
        }
        return null
    }
    function fail(why:string):void {
        console.error("PANELS_FAIL",step,index,why)
        tick.stop()
        Qt.exit(3)
    }
    function shot(name:string):void {
        if (!folder) return
        saving=true
        if (!plate.grabToImage(r=>{
                if (!r.saveToFile(folder+"/"+name+".png")) test.fail("save")
                test.saving=false
                Qt.callLater(gc)
            })) fail("grab")
    }
    TextMetrics {
        id:probeIcon
        font.family:symbols.name
        font.pixelSize:24
        font.features:({"liga":1})
    }
    Timer {
        id:tick
        interval:65;repeat:true;running:true
        onTriggered:{
            if (prefs.error) return test.fail(prefs.error)
            if (!prefs.ready || test.saving) return
            switch(test.step) {
            case 0:
                if (Quickshell.env("ANANTA_UI_TEST")!=="1" || !prefs.tuneGroups.length) return test.fail("catalog")
                // Compile-only checks run in a fresh process before this interactive probe.
                if (symbols.status!==FontLoader.Ready) return test.fail("symbol font unavailable")
                for (const token of prefs.tuneGroups.map(g=>g.icon).concat(["tune","dashboard_customize","lightbulb","volume_up","bluetooth","devices","monitor","headset","restart_alt","arrow_upward","arrow_downward"])) {
                    probeIcon.text=token
                    if (probeIcon.advanceWidth>25 || probeIcon.advanceWidth<=0) return test.fail("missing symbol "+token)
                }
                prefs.reduceMotion=true
                if (test.index) {
                    prefs.settingsTheme=test.skins[test.index]
                    prefs.settingsTone=test.index%2?"light":"dark"
                    I18n.language=test.index%2?"en":"pt-BR"
                    page.select("panel")
                    test.step=5
                    return
                }
                page.select("clock")
                break
            case 1:
                test.find(page,"tune-clockSeconds").click()
                if (!prefs.setup.clockSeconds || prefs.clockBar(test.now)!=="20:15:41") return test.fail("seconds")
                test.find(page,"tune-reset-clockSeconds").click()
                if (prefs.setup.clockSeconds) return test.fail("reset")
                test.find(page,"tune-clockSeconds").click()
                const field=test.find(page,"tune-clockDate")
                field.forceActiveFocus()
                field.text="oops"
                page.cancelInput()
                if (prefs.setup.clockDate || field.text!=="") return test.fail("cancel")
                field.forceActiveFocus()
                field.text="dd/MM"
                test.find(page,"tune-clockSeconds").forceActiveFocus()
                if (prefs.setup.clockDate!=="dd/MM") return test.fail("commit on blur")
                test.find(page,"tune-reset-clockDate").click()
                page.select("tray")
                break
            case 2:
                test.find(page,"tune-trayEnabled").click()
                if (prefs.appearance().deviceOptions || !prefs.deviceOptions.trayEnabled) return test.fail("privacy")
                page.select("night")
                test.step=20
                return
            case 20:
                const timeEdit=test.find(page,"tune-input-nightStart")
                const tempEdit=test.find(page,"tune-input-nightTemp")
                if (!timeEdit || !tempEdit || timeEdit.text!=="18:30") return test.fail("numeric text")
                timeEdit.forceActiveFocus();timeEdit.text="19:25"
                tempEdit.forceActiveFocus()
                if (prefs.setup.nightStart!==1165 || timeEdit.text!=="19:25") return test.fail("time edit")
                tempEdit.text="1901"
                if (tempEdit.valid) return test.fail("bad temp")
                timeEdit.forceActiveFocus()
                if (prefs.setup.nightTemp!==3900 || tempEdit.text!=="3900 K") return test.fail("bad step")
                timeEdit.text="03:40";page.cancelInput()
                if (prefs.setup.nightStart!==1165 || timeEdit.text!=="19:25") return test.fail("cancel time")
                tempEdit.forceActiveFocus();tempEdit.text="4100";tempEdit.accepted()
                if (prefs.setup.nightTemp!==4100) return test.fail("kelvin")
                test.shot("material-noite")
                break
            case 21:
                test.find(page,"tune-reset-nightStart").click()
                test.find(page,"tune-reset-nightTemp").click()
                page.select("controls")
                test.step=3
                return
            case 3:
                test.find(page,"tune-down-controlTiles-0").click()
                if (prefs.setup.controlTiles[0]!=="bluetooth") return test.fail("reorder")
                test.shot("material-controles")
                break
            case 4:
                page.find()
                test.find(page,"tune-search").text="relogio"
                if (page.rows.length<4) return test.fail("search")
                page.cancelInput()
                if (page.query || page.interacting) return test.fail("clear")
                page.select("panel")
                break
            case 5:
                test.shot(test.skins[test.index]+"-barra")
                break
            case 6:
                page.reveal("clockSeconds")
                break
            case 7:
                const clock=test.find(page,"tune-clockSeconds")
                if (!clock || clock.width<30 || page.group!=="clock") return test.fail("deep link")
                test.shot(test.skins[test.index]+"-relogio")
                test.step=30
                return
            case 30:
                page.select("buttons")
                break
            case 31:
                test.find(page,"tune-button-slot").choose("2")
                break
            case 32: {
                const label=test.find(page,"tune-button2Text")
                const zone=test.find(page,"tune-button-zone")
                if (!label || !zone || page.buttonSlot!==2) return test.fail("slot 2")
                label.forceActiveFocus()
                label.text=test.index%2?"My notes":"Minhas notas"
                label.accepted()
                zone.choose("1")
                test.find(page,"tune-button2Left").choose("notepad")
                zone.forceActiveFocus()
                if (zone.current!=="1" || !prefs.bars[prefs.deckStyle][1].includes("custom-2") ||
                    prefs.setup.button2Left!=="notepad" || prefs.setup.button1Left==="notepad" ||
                    prefs.setup.button2Text!==label.text) return test.fail("button actions or zone")
                break
            }
            case 33:
                test.shot(test.skins[test.index]+"-botoes")
                break
            case 34:
                page.reveal("button6Middle")
                break
            case 35:
                if (page.buttonSlot!==6 || !test.find(page,"tune-button6Middle")) return test.fail("button deep link")
                gc()
                test.step=test.index ? 8 : 9
                return
            case 8:
                if (test.groupIndex<prefs.tuneGroups.length) {
                    if (test.groupIndex%4===0) gc()
                    page.select(prefs.tuneGroups[test.groupIndex++].id)
                    return
                }
                if (test.index) {
                    stop()
                    console.info("PANELS_OK",test.skins[test.index],I18n.code,"all groups")
                    Qt.quit()
                    return
                }
                gc()
                test.step=16
                return
            case 9:
                I18n.language="pt-BR"
                page.select("export")
                prefs.setTune("paletteFolder",Quickshell.env("XDG_STATE_HOME"))
                break
            case 10: {
                const app=test.find(page,"tune-appFormats-ghostty")
                if (!app || !app.enabled) return test.fail("formats")
                app.click()
                if(!prefs.setup.appFormats.includes("ghostty")) return test.fail("format ignored")
                test.find(page,"palette-preview").click()
                break
            }
            case 11:
                if (publish.busy) return
                if (!publish.canWrite || !publish.files.includes("ghostty.conf") || !publish.sample) return test.fail("preview "+publish.problem)
                test.find(page,"tune-fields").positionViewAtEnd()
                break
            case 12:
                test.shot("exportar")
                break
            case 13:
                test.find(page,"palette-write").click()
                break
            case 14:
                if (publish.busy) return
                if (!publish.canUndo || publish.outcome!=="write") return test.fail("write "+publish.problem)
                test.find(page,"palette-undo").click()
                break
            case 15:
                if (publish.busy) return
                if (publish.outcome!=="undo") return test.fail("undo "+publish.problem)
                prefs.setTune("paletteFolder","")
                prefs.setTune("appFormats",prefs.tuneIndex.appFormats.value)
                if (publish.canWrite || publish.canUndo) return test.fail("stale target")
                gc()
                test.step=8
                return
            case 16:
                if (prefs.saving) return
                prefs.reloadFromDisk()
                break
            default:
                if (prefs.setup.button2Text!=="Minhas notas" || prefs.setup.button2Left!=="notepad" ||
                    !prefs.bars[prefs.deckStyle][1].includes("custom-2") || prefs.setup.controlTiles[0]!=="bluetooth" || !prefs.setup.clockSeconds || !prefs.deviceOptions.trayEnabled)
                    return test.fail("reload")
                stop()
                console.info("PANELS_OK",Object.keys(prefs.tuneIndex).length,"fields, material, save/reload, app themes preview/export/undo")
                Qt.quit()
                return
            }
            ++test.step
        }
    }
}
