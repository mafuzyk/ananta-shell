pragma ComponentBehavior: Bound
import QtQuick
import Quickshell
import "Looks.js" as Looks

ShellRoot {
    id:test
    readonly property var profile:prefs
    // Replaced during staging with the live module catalog (titles and icons).
    __MODULES__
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
    readonly property var tools:controller
    readonly property bool session:false
    readonly property bool desktopMode:true
    readonly property var output:({name:"VO-1",width:plate.width,height:plate.height})
    readonly property var locale: I18n.locale
    property int workspace:0
    readonly property var compositor:({identityValid:false,role:"lab",backend:"hyprland",
        canUseJay:false,canFocusWindow:false,canSwitchWorkspace:false,snapshot:{windows:[],
            spaces:workspace ? ["1","Dev"].map((name,i)=>({id:name,name,outputIds:["VO-1"],active:workspace===i+1})) : []}})
    function workspaceMatches():bool {
        const pill = find(bar,"workspace-indicator")
        const selected = pill?.parent.current
        if (!selected || selected.spaceKey !== (workspace === 1 ? "1" : "Dev")) return false
        const center = pill.mapToItem(selected,pill.width/2,pill.height/2)
        return Math.abs(center.x-selected.width/2)<.51 && Math.abs(center.y-selected.height/2)<.51
    }
    readonly property var notices:feed
    readonly property bool jayServices:false
    readonly property var guard:gate
    readonly property var stats:({cpu:8,memory:42,disk:33,temperature:48,ready:true,down:1043,up:73,
            memoryUsed:7,memoryTotal:16,diskUsed:324,diskTotal:980,
            uptime:3692,history:[4,8,10,35,15,9,27,52,39,18,9,8].map(n=>({cpu:n,memory:36+n/4,down:700*n,up:80*n}))})
    readonly property var desk:({})
    readonly property bool showTime:true
    readonly property bool showWeather:false
    property var audioTrail:[]
    readonly property var weather:({available:false,glyph:"sunny"})
    readonly property string avatar:""
    readonly property string user:"Ananta"
    function iconUrl(icon:string):string {return ""}
    function appIconUrl(id:string):string {return ""}
    function info(key:string):var {return modules.find(m=>m.id===key) || prefs.builtin.find(m=>m.id===key) || null}
    QtObject {
        id:gate
        property bool locked:false
        property bool secure:false
        property bool canLock:false
        property string serviceDir:""
        property string problem:""
    }
    NoticeCenter {id:feed;host:test}
    PanelServices {id:policy;host:test}
    LauncherSearch {id:finderImpl;tools:controller}
    // Only the supplied FileProvider sees this synthetic desktop policy.
    // The real services above remain unavailable. No document is opened.
    readonly property string searchRoot:Quickshell.env("HOME")+"/Documentos"
    property bool fileTest:false
    property string validatedFile:""
    property int fileEpoch:7
    QtObject {
        id:fakeFiles
        readonly property var services:({desktop:test.fileTest})
        readonly property var host:({compositor:{identityValid:true,generation:test.fileEpoch},guard:gate,info:(id)=>test.info(id)})
        readonly property var prefs:controller.prefs
        readonly property var currentMenu:menu.item
        readonly property string page:controller.page
        readonly property string contentPage:controller.contentPage
        readonly property bool recording:controller.recording
        function openLocalFile(path:string):bool {test.validatedFile=path;return true}
        function dismiss():void {controller.dismiss()}
    }
    LauncherSearch {id:fileFinder;tools:fakeFiles}
    PrivacyService {id:privacyMonitor;tools:controller}
    // Small, entirely local OSD fixture. No PipeWire or compositor singleton here.
    IndicatorWatch {
        id: privacyEvents
        screenName: "Virtual"
        observing: !gate.locked
        property bool shared: false
        property bool monitoring: true
        property bool recording: false
        property string track: "one"
        property var changes: []
        tools: ({
            prefs:{setup:{osdMedia:true}},
            services:{canChange:!gate.locked},
            player:{trackTitle:track},
            privacy:{sharing:shared, allowed:monitoring, pipewireReady:monitoring},
            screencast:{active:recording}
        })
        onChanged: (id,title,value,glyph) => changes.push(value)
        function simulate():bool {
            track="two"
            shared=true
            track="in a call"
            shared=false
            track="after the call"
            recording=true
            track="recorded"
            recording=false
            monitoring=false
            track="unverified"
            monitoring=true
            gate.locked=true
            track="locked"
            gate.locked=false
            track="last"
            return changes.join("|")==="two|after the call|last"
        }
    }
    Timekeeper {id:clocks;tools:controller}
    WellbeingService {id:habits;tools:controller}
    EnergyService {id:power;tools:controller}
    readonly property var modes:onlyCatalog ? ["list","grid","kickoff","start"] :
        ["list","grid","radial","kickoff","start","launchpad","overview","spaces","search"]
    property int launchIndex:-1
    property Item outgoingPage:null
    property bool pageMoved:false
    readonly property string mode: modes[launchIndex] || ""
    QtObject {
        id:controller
        readonly property var finder:test.fileTest?fileFinder:finderImpl
        property var screencast:({active:false})
        readonly property var privacy:sampleAccess?({
            desktop:true,indicatorsEnabled:true,allowed:true,active:true,microphone:true,camera:false,sharing:true,
            label:"Microfone + Tela",summary:"Em uso: microfone e tela",symbol:"screenshot_monitor",
            items:[{id:"1",kind:"microphone",title:"Chamadas",device:"Headset USB",detail:"Microfone · Headset USB",symbol:"mic",origin:"app",confidence:"source"},
                {id:"2",kind:"screen",title:"Gravador",device:"VO-1",detail:"Tela compartilhada · VO-1",symbol:"screenshot_monitor",origin:"monitor",confidence:"source"}]
        }):privacyMonitor
        property bool sampleAccess:false
        property int clockTab:0
        readonly property var timekeeper:clocks
        readonly property var wellbeing:habits
        readonly property var energy:power
        readonly property var windows:[]
        readonly property var recent:[]
        readonly property bool previewMode:false
        readonly property real retreat:0
        readonly property bool pointerOpen:false
        function triggerOffsetFor() { return {x:0,y:0} }
        function originFor(x,y,w,h,fallback) { return fallback }
        property string error:""
        readonly property var prefs:test.profile
        readonly property var host:test
        readonly property var output:test.output
        readonly property var theme:colors
        readonly property var active:null
        property var player:null
        readonly property var devices:[]
        readonly property var services:policy
        readonly property bool canLogout:false
        property bool recording:false
        property string page:"controls"
        property string presented:page
        readonly property string contentPage:presented
        property string controlDetail:""
        property string last:""
        function action(key:string,pointer:bool):void {last=key}
        function fromScreen(key:string,screen:var):void {last=key}
        function openDesktop(key:string,x:real,screen:var):void {last=key}
        function dismiss():void {last="closed"}
    }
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
        readonly property color frameColor:accent
        property color accentText:"#232258"
        property color ink:"#f0ebfa"
        property color base:"#292558"
        property color error:"#ffb4ab"
        property color faint:"#c5c3da"
        readonly property var colors:test.palette
        property color secondary:"#cac5ff"
        property color tertiary:"#f4b8c8"
        property color cardColor:"#292736"
        property color chip:"#393952"
        property color panelColor:"#16151e"
        property int curve:22
        function dynamicAccent(light:bool):color {return accent}
    }

    readonly property var skins:["material","apple","fluent","yaru","breeze"]
    readonly property var edges:["top","left","bottom","right","top"]
    function backId(key:string):string {return (key==="timer"?"time":key)+"-back"}
    function fromFooter(key:string):bool {return !["audio","wifi","bluetooth"].includes(key)}
    readonly property var kinds:["audio","wifi","bluetooth","energy","privacy","timer","wellbeing"]
    readonly property string folder: Quickshell.env("ANANTA_SHOTS") || ""
    readonly property bool onlyCatalog:runIndex===5
    readonly property bool onlyFiles:runIndex===1
    readonly property int runIndex:Number(Quickshell.env("ANANTA_PROBE_INDEX")||0)
    property int videoWait: 0
    property int visStage: 0
    property int visWait: 0
    property real lastOpacity: 0
    readonly property string movie:Quickshell.env("ANANTA_TEST_VIDEO") || ""
    property int step:onlyFiles || onlyCatalog?18:runIndex===3?96:runIndex===4?100:0
    property int index:runIndex===2?2:0
    property int which:0
    property bool saving:false
    property int settle:0
    Window {
        width:test.runIndex===6 && test.index===7 ? 480 : 1152;height:744;visible:true
        ToolTipSkin { id:sharedTip; theme:colors; suppressed:gate.locked || gate.secure }
        Rectangle {
            id:plate
            anchors.fill:parent
            gradient:Gradient {
                GradientStop {position:0;color:"#626297"}
                GradientStop {position:1;color:"#9282a4"}
            }
            Rectangle {
                visible:test.runIndex===6
                anchors.fill:parent;color:"transparent"
                border.color:colors.frameColor;border.width:prefs.frameDepth(test.output)
            }
            BarSurface {
                id:bar
                host:test;theme:colors;output:test.output
                width:prefs.vertical?prefs.barDepthFor(test.output):parent.width
                height:prefs.vertical?parent.height:prefs.barDepthFor(test.output)
                x:prefs.barEdge==="right"?parent.width-width:0
                y:prefs.barEdge==="bottom"?parent.height-height:0
            }
            Loader {
                anchors.fill:parent;z:20;active:test.step===22
                sourceComponent:ScreenProbe {
                    tools:controller;saving:test.saving
                    onFail:reason=>test.fail(reason)
                    onSnapshot:name=>test.shot(name)
                    onPassed:{test.step=23}
                }
            }
            Loader {
                anchors.fill:parent;z:20;active:test.step===23
                sourceComponent:CalendarProbe {
                    tools:controller;saving:test.saving
                    onFail:reason=>test.fail(reason)
                    onSnapshot:name=>test.shot(name)
                    onPassed:{test.step=24;tick.start()}
                }
            }
            Loader {
                id:widgets
                anchors.fill:parent
                active:false
                sourceComponent:WidgetLayer {
                    host:test;theme:colors;output:test.output;transitionProgress:1
                }
            }
            TrailHost {id:trailPane;tools:controller}
            Loader {
                id:quick
                anchors.fill:parent
                active:!test.onlyFiles && !test.onlyCatalog && test.runIndex!==4 && test.runIndex!==6
                sourceComponent:QuickControls {tools:controller}
            }
            LevelOsd {id:level;tools:controller;output:test.output}
            NoticeBanner {id:toast;host:test;theme:colors;anchors.centerIn:parent;availableWidth:plate.width}
            Loader {
                id:menu
                anchors.fill:parent
                active:!!test.mode
                sourceComponent:({"list":browser,"grid":browser,"radial":circle,"kickoff":classic,
                                  "start":classic,"launchpad":overview,"overview":overview,
                                  "spaces":grid,"search":spotlight})[test.mode] || null
                Component {id:browser;AppBrowser {tools:controller}}
                Component {id:circle;Launcher {tools:controller}}
                Component {id:classic;ClassicLauncher {tools:controller}}
                Component {id:overview;Overview {tools:controller}}
                Component {id:grid;SpaceLauncher {tools:controller}}
                Component {id:spotlight;SystemSearch {tools:controller}}
            }
        }
    }
    property var staleFile:null
    function typeSearch(text:string):void {
        if (mode==="spaces") find(menu.item,"space-input").text=text
        else menu.item.query=text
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
    function checkCurves():void {
        if (!step) {
            prefs.reduceMotion=true
            prefs.barVisible=true
            prefs.barStyle="concave"
            prefs.barTheme=index<4?"material":skins[index-3]
            prefs.barEdge=index<4?["top","left","bottom","right"][index]:index%2?"bottom":"top"
            prefs.barScreenGap=0
            prefs.barMargin=index===6?10:0
            prefs.barRadius=20
            prefs.barBorder=index===5
            prefs.barAlpha=index===4?75:100
            prefs.showFrame=index!==4 && index!==6
            prefs.frameSize=index%2?18:4
            prefs.deviceOptions={}
            prefs.tuning={}
            prefs.deckStyle=0
            prefs.bars=[[["menu","active"],["agenda","settings"],["controls","tuning"]],...prefs.initialBars.slice(1)]
            step=1
            return
        }
        const middle=find(bar,"bar-curve-1")
        const first=find(bar,"bar-curve-0"), last=find(bar,"bar-curve-2")
        if (!first || !middle || !last || middle.edge!==prefs.barEdge ||
                middle.startCurve<=0 || middle.endCurve<=0 || !middle.width || !middle.height)
            return fail("missing shoulders "+prefs.barEdge)
        const frame=prefs.frameDepth(test.output)
        const tip=middle.mapToItem(plate,prefs.barEdge==="right"?middle.width:0,prefs.barEdge==="bottom"?middle.height:0)
        const distance=prefs.vertical?(bar.start?tip.x:plate.width-tip.x):(bar.start?tip.y:plate.height-tip.y)
        if (Math.abs(distance-frame)>.01 || first.startCurve!==prefs.barMargin || last.endCurve!==prefs.barMargin)
            return fail("curve detached from frame "+[distance,frame,first.startCurve,last.endCurve])
        const strip=find(bar,"bar-content").item
        const ink=prefs.barTheme==="material" || prefs.vertical ? bar.content.ink : strip.ink
        if (Looks.contrastRatio(ink,middle.fill)<4.5) return fail("curve ink "+[ink,middle.fill])
        if (step===1) {
            shot("curve-"+index+"-"+prefs.barEdge)
            step=2
            return
        }
        if (index===7) {
            tick.stop()
            console.info("PANELS_OK concave groups, 4 edges, frame, 5 skins and compact width")
            Qt.quit()
            return
        }
        ++index
        step=0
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
            if (!prefs.ready || test.saving) return
            if (test.runIndex===6) return test.checkCurves()
            const title="bar-"+test.skins[test.index]
            const detail=test.kinds[test.which]
            switch(test.step) {
            case 0:
                if (!prefs.setup.clockSeconds || !prefs.setup.trayEnabled || policy.desktop ||
                    policy.canChange || policy.sink || policy.mic) return test.fail("session or persistence")
                for (const m of test.modules) {
                    probeIcon.text=m.symbol
                    if (probeIcon.advanceWidth>25 || probeIcon.advanceWidth<=0) return test.fail("symbol "+m.id+" "+m.symbol)
                }
                prefs.reduceMotion=true
                prefs.showFrame=false
                prefs.tuning=Object.assign({},prefs.tuning,{controlActions:["energy","privacy","timer","wellbeing"]})
                prefs.deckStyle=0
                prefs.setTune("button1Text","Ler")
                prefs.setTune("button1Left","notepad")
                prefs.setTune("button1Middle","calendar")
                prefs.setTune("button1Up","timer")
                prefs.setTune("button1Down","energy")
                prefs.bars=[[["custom-1","text","cpu","ram","temperature"],["spaces","agenda"],["audio","microphone","wifi","bluetooth","tuning","tray"]],...prefs.initialBars.slice(1)]
                break
            case 1:
                test.workspace=1
                prefs.spaceStyle=["dots","icons","names","dots","dots"][test.index]
                prefs.barEdge=test.edges[test.index]
                prefs.barVisible=true
                prefs.barScreenGap=4
                prefs.barWindowGap=19
                prefs.reserveSpace=true
                prefs.barTheme=test.skins[test.index]
                prefs.controlsTheme=test.skins[test.index]
                test.which=0
                break
            case 2:
                const content=test.find(bar,"bar-content")
                if (!content || prefs.barDepth!==prefs.barHeight+4 || bar.depth!==prefs.barDepth ||
                        prefs.barReservation!==prefs.barDepth+19 || prefs.inset!==prefs.barReservation)
                    return test.fail("bar reservation "+[prefs.barEdge,!!content,prefs.barHeight,prefs.barDepth,bar.depth,prefs.barReservation,prefs.inset])
                const edgeOffset=prefs.vertical ? (bar.start ? content.x : bar.width-content.width-content.x)
                    : (bar.start ? content.y : bar.height-content.height-content.y)
                if (edgeOffset!==4 || (prefs.vertical ? content.width : content.height)!==prefs.barHeight)
                    return test.fail("bar screen gap "+prefs.barEdge)
                prefs.barVisible=false
                if (prefs.barReservation!==0 || prefs.inset!==0) return test.fail("hidden bar reservation")
                prefs.barVisible=true
                prefs.reserveSpace=false
                if (prefs.barReservation!==0 || prefs.inset!==prefs.barDepth) return test.fail("bar overlay")
                prefs.reserveSpace=true
                const tuning=test.find(bar,"bar-button-tuning")
                if (!tuning || !tuning.enabled || !tuning.width || !tuning.height) return test.fail("button")
                controller.last=""
                tuning.click()
                if (controller.last!=="tuning") return test.fail("tuning")
                const custom=test.find(bar,"bar-button-custom-1")
                if (!custom || !custom.width || custom.label!=="Ler") return test.fail("custom button")
                custom.click()
                if (controller.last!=="notepad") return test.fail("custom click")
                custom.trigger("Middle")
                if (controller.last!=="calendar") return test.fail("custom middle")
                custom.scroll(120)
                if (controller.last!=="timer") return test.fail("custom up")
                custom.scroll(-120)
                if (controller.last!=="energy") return test.fail("custom down")
                if (test.find(bar,"tray-strip") || policy.keepAwake) return test.fail("lab side effects")
                if (!test.workspaceMatches()) return test.fail("initial workspace "+title)
                test.workspace=2
                test.shot(title)
                break
            case 3:
                if (!test.workspaceMatches()) return test.fail("workspace focus "+title)
                const btn=test.find(quick,test.fromFooter(detail)?"quick-"+detail:"quick-detail-"+detail)
                controller.sampleAccess=detail==="privacy" && test.index!==0
                if (!btn || !btn.enabled) return test.fail("link "+detail)
                btn.click()
                if (controller.controlDetail!==detail) return test.fail("link target "+detail)
                break
            case 4:
                const link=test.find(quick,detail==="audio"?"mixer-back":test.fromFooter(detail)?test.backId(detail):"connection-picker")
                if (!link) return test.fail("panel "+detail)
                if (detail==="timer") {
                    const timer=test.find(quick,"time-panel")
                    if (!timer || !Qt.colorEqual(timer.accentForeground, timer.style.accentText) ||
                            Looks.contrastRatio(timer.accentForeground, timer.accent) < 4.5)
                        return test.fail("timer action contrast " + title)
                    if (test.index===0) {
                        test.find(timer,"time-stopwatch-toggle").click()
                        if (!clocks.stopwatchRunning || !clocks.active) return test.fail("start clock")
                        test.find(timer,"time-stopwatch-toggle").click()
                        test.find(timer,"time-stopwatch-reset").click()
                    } else if (test.index===1) {
                        timer.tab=1
                        test.find(timer,"time-countdown-more").click()
                        if (clocks.countdownSetting!==6) return test.fail("increase timer")
                        test.find(timer,"time-countdown-toggle").click()
                        test.find(timer,"time-countdown-reset").click()
                    } else if (test.index===2) {
                        timer.tab=2
                        test.find(timer,"time-pomodoro-toggle").click()
                        if (!clocks.pomodoroRunning) return test.fail("start focus")
                        test.find(timer,"time-pomodoro-reset").click()
                    } else if (test.index===3) {
                        timer.tab=3
                        test.find(timer,"time-alarm-add").click()
                        if (clocks.alarms.length!==1 || !clocks.toggleAlarm(0) || !clocks.shiftAlarm(0,25)) return test.fail("alarm edit")
                    } else {
                        timer.tab=3
                        if (prefs.deviceOptions.clockAlarms?.[0]!=="07:25:0:1111111" || clocks.active) return test.fail("alarms across skins")
                    }
                }
                if (detail==="privacy" && (privacyMonitor.allowed || privacyMonitor.active || privacyMonitor.items.length)) return test.fail("privacy isolation")
                if (detail==="wellbeing" && (habits.active || habits.optedIn || habits.testTick(1,"ignored",true).ok)) return test.fail("wellbeing isolation")
                if (detail==="energy" && (power.canChange || power.battery || power.batteries.length)) return test.fail("energy isolation")
                if (["wifi","bluetooth"].includes(detail) && (!link.actionsBlocked || link.wifiDevices.length || link.btAdapters.length))
                    return test.fail("network isolation")
                if (detail==="privacy" && controller.sampleAccess) {
                    const m=test.find(quick,"privacy-pill-microphone"), c=test.find(quick,"privacy-pill-camera")
                    if (!m || !c || m.width<105 || c.x<m.x+m.width) return test.fail("privacy pill geometry")
                }
                if (detail==="timer" || test.index===0 || test.index===4) test.shot(title+"-"+detail)
                break
            case 5:
                if (detail==="audio") test.find(quick,"mixer-back").click()
                else if (test.fromFooter(detail)) test.find(quick,test.backId(detail)).click()
                else test.find(quick,"connection-picker").back()
                controller.sampleAccess=false
                if (controller.controlDetail) return test.fail("stuck "+detail)
                if (++test.which<test.kinds.length) {test.step=3;return}
                level.preview("output")
                break
            case 6:
                if (!level.showing || !level.sample || level.kind!=="output") return test.fail("osd")
                if (test.index===0) test.shot(title+"-osd")
                test.step=80
                return
            case 80:
                prefs.setTune("osdCaps",true)
                level.messageEvent("caps","Caps Lock",I18n.t("Ligado"),"keyboard_arrow_up")
                test.step=81
                return
            case 81:
                if (!level.message || level.kind!=="caps" || !test.find(level,"osd-message")) return test.fail("event popup")
                if (test.index===2) test.shot(title+"-lock-keys")
                test.step=82
                return
            case 82:
                if (!test.index && !privacyEvents.simulate()) return test.fail("OSD leaked or replayed metadata "+privacyEvents.changes.join(","))
                if (!test.index) {
                    // The simulated lock above deliberately discarded the previous indicator.
                    level.preview("output")
                    prefs.animationSpeed=50
                    prefs.reduceMotion=false
                    level.dismiss()
                    test.step=83
                    return
                }
                gate.locked=true
                test.step=7
                return
            case 83: {
                const at=level.reveal
                if (at===1) return
                if (!level.showing || level.open || at<=0) return test.fail("OSD exit cut short")
                level.preview("output")
                level.present("output",{percent:68,sample:true})
                if (!level.open || level.reveal!==at || level.valuePercent!==68)
                    return test.fail("OSD jump on repeated adjustment")
                prefs.reduceMotion=true
                prefs.animationSpeed=100
                if (level.reveal!==1) return test.fail("OSD retained motion")
                gate.locked=true
                test.step=7
                return
            }
            case 7:
                if (level.showing || level.observing) return test.fail("osd after lock")
                gate.locked=false
                prefs.setTune("barHide",true)
                bar.revealed=false
                break
            case 8:
                if (bar.expanded || bar.content.enabled || bar.fold!==3 || prefs.barReservation!==0 || prefs.inset!==3) return test.fail("collapse")
                bar.revealed=true
                break
            case 9:
                if (!bar.expanded || !bar.content.enabled || bar.fold!==bar.depth) return test.fail("reveal")
                prefs.setTune("barHide",false)
                if (test.runIndex===0 && test.index===1) {test.step=94;return}
                if (test.index+1<test.skins.length) {++test.index;test.step=1;return}
                quick.visible=false
                if (feed.available || !prefs.ready) return test.fail("unexpected notifications service")
                prefs.notificationsTheme="material"
                prefs.notificationPlace="bottomCenter"
                prefs.reduceMotion=false
                feed.test()
                if (!feed.banner) return test.fail("initial banner")
                controller.screencast={active:true}
                if (feed.banner) return test.fail("live banner while recording")
                feed.test()
                if (feed.banner || !feed.unread) return test.fail("sharing policy")
                controller.screencast={active:false}
                feed.test()
                if (!feed.banner) return test.fail("unmute after recording")
                break
            case 10:
                if (!feed.banner || feed.items.length!==1 || !toast.centered || !toast.atBottom || feed.duration!==5500)
                    return test.fail("banner and history")
                feed.hold(true)
                break
            case 11:
                if (!feed.paused || feed.progress>=1 || feed.progress<=0) return test.fail("hold")
                feed.hold(false)
                prefs.doNotDisturb=true
                break
            case 12:
                if (feed.banner || feed.unread!==1) return test.fail("DND")
                prefs.doNotDisturb=false
                feed.clear()
                prefs.deviceOptions=Object.assign({},prefs.deviceOptions,{noticeHistory:false,noticePrivate:true})
                feed.test()
                break
            case 13:
                if (!feed.banner || feed.items.length || !toast.visible) return test.fail("privacy")
                gate.secure=true
                break
            case 14:
                if (feed.banner) return test.fail("secure")
                gate.secure=false
                prefs.setTune("noticeHistory",true)
                prefs.setTune("noticePrivate",false)
                feed.test()
                break
            case 15:
                if (!feed.banner || !toast.visible || test.index!==4) return test.fail("demo")
                if (++test.settle<5) return
                test.shot("notice-material")
                break
            case 16:
                controller.page="notices"
                break
            case 17:
                if (feed.banner || feed.unread || feed.items.length!==1) return test.fail("read")
                prefs.reduceMotion=true
                if (finderImpl.search(":gato").every(m=>m.kind!=="copy") ||
                    finderImpl.search("10 km em m").every(m=>m.kind!=="copy")) return test.fail("local providers")
                controller.recording=true
                if (finderImpl.search("2+2").length) return test.fail("search in recording")
                controller.recording=false
                test.step=95
                return
            case 94:
            case 95:
                if (prefs.saving) return
                if (prefs.error || prefs.conflicted) return test.fail("persist panels "+prefs.error)
                console.info("PANELS_OK",test.step===94?"Material + Apple, bars, networks, mixer, OSD":
                    "Fluent + Yaru + Breeze, alarms across skins, 4 borders, mixer, OSD, notifications, privacy")
                tick.stop()
                Qt.quit()
                return
            case 100:
                prefs.reduceMotion=true
                prefs.showFrame=false
                prefs.widgetScale=130
                prefs.widgetLayout="sides"
                prefs.positions=({})
                prefs.barEdge="top"
                prefs.widgetTone="varied"
                for (const key of ["Clock","Calendar","Identity","Weather","Player","Stats","Timers","World","Image","Convert","Notes","Tasks"])
                    prefs["widget"+key]=false
                prefs.tuning=Object.assign({},prefs.tuning,{
                    metricCpu:"graph",metricRam:"graph",metricTemp:"minimal",metricDisk:"ring",
                    metricBattery:"ring",metricUptime:"minimal",metricWellbeing:"ring",metricNetwork:"graph"
                })
                prefs.widgetsVisible=true
                widgets.active=true
                break
            case 101: {
                const wall=widgets.item?.item
                if (!wall || wall.addedTiles.length!==8 || !prefs.showMetrics || !prefs.anyWidget)
                    return test.fail("metric count "+wall?.addedTiles?.length)
                for (const tile of wall.addedTiles) {
                    const item=test.find(plate,"desktop-"+tile.widgetId)
                    if (item!==tile || tile.width<100 || !tile.children.some(c=>c.item?.metric)) return test.fail(tile.widgetId)
                    for (const other of wall.addedTiles) {
                        if (other===tile) continue
                        if (tile.x<other.x+other.width*other.scale && tile.x+tile.width*tile.scale>other.x &&
                            tile.y<other.y+other.height*other.scale && tile.y+tile.height*tile.scale>other.y)
                            return test.fail("overlap "+tile.widgetId+" "+other.widgetId)
                    }
                }
                test.shot("indicadores")
                break
            }
            case 102: {
                const wall=widgets.item.item
                const tile=test.find(plate,"desktop-metricCpu")
                controller.last=""
                tile.children.find(c=>c.item?.metric).item.activated()
                if (controller.last!=="system") return test.fail("metric action")
                wall.editing=true
                wall.reset()
                wall.selectNext(1)
                if (wall.picked!==tile) return test.fail("metric focus")
                tile.nudge(10,20,.05)
                if (wall.draft.metricCpu?.zoom!==1.05 || prefs.positions.metricCpu) return test.fail("metric draft")
                controller.last=""
                tile.children.find(c=>c.item?.metric).item.activated()
                if (controller.last) return test.fail("action while editing")
                wall.editing=false
                prefs.widgetClock=true
                prefs.widgetCalendar=true
                prefs.tuning=Object.assign({},prefs.tuning,{metricCpu:"off",metricRam:"ring"})
                break
            }
            case 103:
                if (widgets.item.item.addedTiles.length!==7 || test.find(plate,"desktop-metricCpu") ||
                    test.find(plate,"desktop-metricRam")?.height!==145) return test.fail("metric toggle")
                test.shot("indicadores-relogio")
                break
            case 104:
                prefs.tuning=Object.assign({},prefs.tuning,{trailWidget:true})
                break
            case 105: {
                const mini=test.find(plate,"desktop-trail")?.children.find(c=>c.item?.miniature)?.item
                if (!mini || mini.game.status!=="idle") return test.fail("trail miniature")
                controller.last=""
                mini.launchRequested()
                if (controller.last!=="trail") return test.fail("trail action")
                test.shot("trilha-desktop")
                break
            }
            case 106:
                controller.page="trail"
                break
            case 107:
                if (!trailPane.item || trailPane.item.game.status!=="idle") return test.fail("game load")
                test.shot("trilha")
                break
            case 108: {
                const game=trailPane.item
                game.key({key:Qt.Key_Space})
                if (game.game.status!=="playing") return test.fail("game start")
                game.key({key:Qt.Key_Up})
                test.shot("trilha-jogando")
                break
            }
            case 109:
                gate.locked=true
                break
            case 110:
                if (trailPane.item.game.status!=="paused") return test.fail("game on lock")
                gate.locked=false
                trailPane.item.key({key:Qt.Key_Escape})
                if (controller.last!=="closed") return test.fail("close game")
                controller.page=""
                prefs.widgetsVisible=false
                break
            case 111:
                if (widgets.item?.item || trailPane.item) return test.fail("inactive desktop")
                prefs.widgetCalendar=false
                prefs.widgetClock=false
                prefs.widgetScale=100
                prefs.tuning=({widgetVideoEnabled:true,forgeTile:"wide"})
                prefs.deviceOptions=Object.assign({},prefs.deviceOptions,{widgetVideoPath:test.movie,forgeAccount:"ananta-fixture"})
                prefs.widgetsVisible=true
                break
            case 112: {
                const video=test.find(plate,"local-video-tile")
                const forge=test.find(plate,"desktop-forge")
                if (!video || !forge || forge.width!==540 || video.wanted || test.find(plate,"widget-film").playing)
                    return test.fail("video/forge initial state")
                if (!forge.children.some(c=>c.item?.account==="ananta-fixture" && c.item.permitted===false))
                    return test.fail("GitHub without network")
                const sample=forge.children.find(c=>c.item?.account==="ananta-fixture").item
                sample.accept({ok:true,days:[{date:"2026-12-01",count:1},{date:"2026-12-03",count:4},
                              {date:"2026-12-05",count:3},{date:"2026-12-09",count:2},{date:"2026-12-12",count:5}],
                              total:15,partial:false})
                if (sample.phase!=="ok" || sample.heatDays.filter(d=>d.count>0).length!==5)
                    return test.fail("activity fixture")
                test.shot("video-github")
                if (test.movie) video.togglePlayback()
                break
            }
            case 113: {
                const film=test.find(plate,"widget-film")
                if (test.movie) {
                    if (!film || film.failed) return test.fail("movie error")
                    if (!film.ready || !film.playing || film.position<=0) {
                        if (++test.videoWait>90) return test.fail("no decoded video "+JSON.stringify([film.ready,film.playing,film.position,film.duration,film.active,film.discard]))
                        return
                    }
                    console.info("MOVIE_OK")
                    test.shot("video-local")
                }
                break
            }
            case 114:
                gate.locked=true
                break
            case 115:
                if (test.find(plate,"widget-film")?.playing) return test.fail("video on lock")
                gate.locked=false
                break
            case 116:
                if (test.find(plate,"local-video-tile")?.wanted || test.find(plate,"widget-film")?.playing)
                    return test.fail("unexpected video resume")
                prefs.visualizer=true
                prefs.reduceMotion=false
                prefs.animationSpeed=50
                controller.player=({isPlaying:true})
                test.audioTrail=[]
                test.visWait=0
                test.visStage=0
                break
            case 117: {
                const wall=widgets.item.item
                const eq=wall.children.find(c=>c.objectName==="desktop-visualizer")
                if (!eq) return test.fail("missing visualizer")
                const bars=eq.children.filter(c=>c.level!==undefined)
                const shape=()=>bars.length===120 && bars.every(b=>
                    b.opacity===1 && Math.abs(b.height-b.level*eq.height)<1)
                const fading=()=>eq.visible && eq.opacity>0 && eq.opacity<.76 && shape()
                const empty=()=>!eq.visible && !eq.present && !eq.opacity && !bars.length && !eq.levels.length
                if (++test.visWait>70) return test.fail("visualizer stage "+test.visStage+" timed out")
                switch (test.visStage) {
                case 0:
                    if (!empty()) return test.fail("visualizer initial state")
                    test.audioTrail=new Array(120).fill(0)
                    break
                case 1:
                    if (!empty()) return test.fail("silent startup")
                    test.audioTrail=[.25,.75,.5]
                    break
                case 2:
                    if (!fading() || bars[0].level!==.25 || bars[119].level!==.5)
                        return test.fail("uniform fade across short history "+eq.opacity)
                    test.audioTrail=Array.from({length:120},(_,i)=>.25+.5*((i%5)/4))
                    break
                case 3:
                    if (eq.opacity<.76) return
                    if (!shape() || eq.levels.length!==120) return test.fail("visualizer full")
                    test.audioTrail=[0].concat(eq.levels.slice(0,119))
                    break
                case 4:
                    if (!eq.sounding || !shape() || eq.opacity!==.76) return test.fail("beat gap")
                    test.audioTrail=new Array(120).fill(0)
                    break
                case 5:
                    // The monitor keeps producing silent frames while playing.
                    test.audioTrail=new Array(120).fill(0)
                    if (eq.opacity===.76) return
                    if (!fading() || bars[0].level!==.25 || bars[119].level!==.75)
                        return test.fail("silent stream lost last shape "+eq.opacity)
                    if (eq.opacity>.45) return
                    test.lastOpacity=eq.opacity
                    test.audioTrail=eq.levels.slice()
                    if (Math.abs(eq.opacity-test.lastOpacity)>.01) return test.fail("resume jumped")
                    break
                case 6:
                    if (eq.opacity<test.lastOpacity || !shape()) return test.fail("resume flicker")
                    if (eq.opacity<.76) return
                    controller.player=({isPlaying:false})
                    break
                case 7:
                    if (!fading() || eq.levels.length!==120) return test.fail("pause fade "+eq.opacity)
                    test.lastOpacity=eq.opacity
                    test.audioTrail=[]
                    break
                case 8:
                    if (eq.opacity>test.lastOpacity) return test.fail("fade reversed on unload")
                    if (eq.present) return
                    if (!empty()) return test.fail("visualizer cleanup")
                    prefs.reduceMotion=true
                    controller.player=({isPlaying:true})
                    test.audioTrail=[.4,.6,.8]
                    break
                case 9:
                    if (eq.opacity!==.76 || !shape()) return test.fail("reduced motion show")
                    test.audioTrail=[]
                    break
                default:
                    if (!empty()) return test.fail("reduced motion hide")
                    prefs.visualizer=false
                    prefs.animationSpeed=100
                    controller.player=null
                    console.info("PANELS_OK","8 metric tiles, placement, draft, lazy desktop, game, pause on lock, local video, GitHub offline, visualizer uniform opacity, silence, resume, pause, cleanup, reduced motion")
                    tick.stop()
                    Qt.quit()
                    return
                }
                ++test.visStage
                return
            }
            case 96:
                if (clocks.alarms?.[0]!=="07:25:0:1111111") return test.fail("initial alarm from previous run")
                quick.visible=false
                tick.stop()
                test.step=22
                return
            case 18:
                controller.last=""
                ++test.launchIndex
                prefs.launcherMode=test.mode==="search"?"list":test.mode
                prefs.barTheme=({"kickoff":"breeze","start":"fluent","launchpad":"apple","overview":"yaru","search":"apple"})[test.mode] || "material"
                controller.page=test.mode==="search"?"search":"menu"
                break
            case 19:
                if (!menu.item) return test.fail("missing "+test.mode)
                if (test.onlyCatalog) {
                    prefs.reduceMotion=true
                    menu.item.openApps()
                    test.step=124
                    return
                }
                if (["overview","launchpad"].includes(test.mode)) {
                    prefs.reduceMotion=true
                    menu.item.query=":a"
                    menu.item.flip(1)
                    test.step=120
                    return
                }
                if (test.mode==="spaces") test.find(menu.item,"space-input").text="2+3,5"
                else {
                    if (test.mode==="radial") menu.item.openApps()
                    menu.item.query="2+3,5"
                }
                break
            case 124: {
                const view=test.find(menu.item,"launcher-results")
                if (!view || view.count!==180 || !view.itemAtIndex(0) || view.itemAtIndex(179) ||
                    (view.columns===1)!==(test.mode==="list"))
                    return test.fail("initial rows "+test.mode+" "+view?.count+" "+view?.columns)
                menu.item.press({key:Qt.Key_End})
                break
            }
            case 125: {
                const view=test.find(menu.item,"launcher-results")
                const last=view.itemAtIndex(179)
                if (!last?.active || view.currentIndex!==179 || view.itemAtIndex(0) ||
                    last.mapToItem(view,0,0).y < -1 ||
                    last.mapToItem(view,last.width,last.height).y>view.height+1 ||
                    last.mapToItem(view,last.width,last.height).x>view.width+1)
                    return test.fail("End "+test.mode+" "+view.currentIndex+" "+view.contentY)
                last.click()
                if (controller.last!==prefs.apps[179].id || last.modelData.name!=="Fixture 179")
                    return test.fail("last app "+test.mode+" "+controller.last)
                prefs.reduceMotion=false
                menu.item.press({key:Qt.Key_Home})
                break
            }
            case 126:
                prefs.reduceMotion=true
                break
            case 127: {
                const view=test.find(menu.item,"launcher-results")
                if (!view.itemAtIndex(0)?.active || Math.abs(view.contentY-view.originY)>1)
                    return test.fail("Home "+test.mode+" "+view.contentY)
                view.itemAtIndex(0).click()
                if (controller.last!==prefs.apps[0].id || view.itemAtIndex(0).modelData.name!=="Fixture 000")
                    return test.fail("first app "+test.mode+" "+controller.last)
                if (test.launchIndex<test.modes.length-1) {test.step=18;return}
                console.info("PANELS_OK","180 desktop entries, bounded delegates, End, Home, clicks and reduced motion in 4 layouts")
                tick.stop()
                Qt.quit()
                return
            }
            case 120: {
                const grid=menu.item
                test.outgoingPage=test.find(grid,"app-page-1")
                if (grid.count<4 || grid.page!==1 || !test.outgoingPage ||
                    Math.abs(test.outgoingPage.mapToItem(grid, test.outgoingPage.width/2, 0).x-grid.width/2)>1)
                    return test.fail("jump to second page "+test.mode)
                test.pageMoved=false
                prefs.animationSpeed=50
                prefs.reduceMotion=false
                grid.flip(1)
                break
            }
            case 121: {
                const grid=menu.item
                const out=test.outgoingPage, next=test.find(grid,"app-page-2")
                if (grid.page!==2 || grid.selected!==2*grid.pageSize || !next) return test.fail("page selection")
                const x=next.mapToItem(grid,next.width/2,0).x-grid.width/2
                if (x>1) {
                    if (!out || out.objectName!=="app-page-1" || Math.abs(out.mapToItem(next,0,0).x+next.width)>1)
                        return test.fail("replaced outgoing grid")
                    if (x<next.width-1) test.pageMoved=true
                    return
                }
                if (!test.pageMoved || Math.abs(x)>1) return test.fail("middle page jumped "+test.mode)
                prefs.reduceMotion=true
                prefs.animationSpeed=100
                grid.flip(-1)
                break
            }
            case 122: {
                const grid=menu.item, back=test.find(grid,"app-page-1")
                if (!back || grid.page!==1 || Math.abs(back.mapToItem(grid, back.width/2, 0).x-grid.width/2)>1)
                    return test.fail("reduced motion page "+test.mode+" "+grid.page+" "+back?.mapToItem(grid,back.width/2,0).x)
                test.outgoingPage=null
                grid.press({key:Qt.Key_End})
                break
            }
            case 123: {
                const grid=menu.item, last=test.find(grid,"app-page-"+(grid.count-1))
                if (!last || grid.selected!==grid.matches.length-1 || grid.page!==grid.count-1 ||
                    Math.abs(last.mapToItem(grid,last.width/2,0).x-grid.width/2)>1)
                    return test.fail("End on last page "+test.mode)
                grid.query="2+3,5"
                test.step=20
                return
            }
            case 20: {
                const first=(menu.item.matches || menu.item.results)[0]
                if (first?.kind!=="copy" || first.text!=="5,5") return test.fail("result "+test.mode)
                if (["list","radial","spaces"].includes(test.mode)) test.shot("search-"+test.mode)
                break
            }
            case 21:
                if (test.mode==="search") menu.item.launch(0)
                else if (test.mode==="list" || test.mode==="grid") menu.item.openApp(0,false)
                else menu.item.choose(0)
                if (controller.last!=="closed" || Quickshell.clipboardText!=="5,5") return test.fail("copy "+test.mode)
                Quickshell.clipboardText=""
                test.fileTest=true
                test.validatedFile=""
                if (test.launchIndex===0) {
                    // Prepare a long result list once, before measuring any page turns.
                    prefs.setTune("searchLimit",180)
                    prefs.setTune("searchFolder1",test.searchRoot)
                }
                test.typeSearch("/inexistente")
                test.typeSearch("/cafe mac")
                test.step=90
                return
            case 90: {
                const entries=menu.item.matches || menu.item.results
                if (fileFinder.files.busy) return
                if (entries.length!==1 || entries[0]?.kind!=="file" || entries[0].name!=="Café com maçã #1.txt" ||
                    menu.item.selected!==0) return test.fail("local file result "+test.mode+" "+entries[0]?.kind+" "+menu.item.selected)
                if (test.mode==="list") test.shot("busca-arquivo")
                test.staleFile=entries[0]
                fileFinder.activate(entries[0],true)
                break
            }
            case 91:
                if (fileFinder.files.busy) return
                if (test.validatedFile!==test.searchRoot+"/Café com maçã #1.txt") return test.fail("file validation "+test.mode)
                test.validatedFile=""
                test.typeSearch("/cafe")
                fileFinder.activate(test.staleFile,true)
                break
            case 92:
                if (fileFinder.files.busy) return
                if (test.validatedFile || fileFinder.files.matches.length!==2) return test.fail("superseded file or links "+test.mode)
                fileFinder.activate(fileFinder.files.matches[0],true)
                if (test.launchIndex%3===0) gate.locked=true
                else if (test.launchIndex%3===1) controller.page=""
                else ++test.fileEpoch
                if (fileFinder.files.matches.length) return test.fail("stale file names")
                break
            case 93:
                if (test.validatedFile) return test.fail("opened after loss of permission")
                test.fileTest=false
                gate.locked=false
                test.staleFile=null
                if (test.launchIndex<test.modes.length-1) {test.step=18;return}
                console.info("PANELS_OK","private files, 9 search modes, grid slide and End, reduced motion, lock and stale generations")
                menu.active=false
                tick.stop()
                Qt.quit()
                return
            case 24:
                if (prefs.saving) return
                if (prefs.error || prefs.conflicted) return test.fail("persist "+prefs.error)
                prefs.reloadFromDisk()
                break
            case 25:
                if (clocks.alarms?.[0]!=="07:25:0:1111111") return test.fail("reload alarm")
                console.info("PANELS_OK","alarms after reload, ICS, clipboard, recording gates, annotations, lock, private services")
                tick.stop()
                Qt.quit()
                return
            }
            ++test.step
        }
    }
}
