pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Controls as Controls
import QtQuick.Effects

Item {
    id: lock
    required property var host
    required property var theme
    property var guard: null
    property bool preview: false
    property bool miniature: false
    readonly property var prefs: host.profile
    readonly property bool systemFace:prefs.lockSkin!=="material"
    property bool signIn: false
    readonly property bool greeting:systemFace && !signIn && ["yaru","fluent"].includes(prefs.lockSkin)
    property real fog:systemFace && signIn && prefs.lockSkin==="fluent" ?
        Math.max(.62,prefs.lockBlur/100):prefs.lockBlur/100
    Behavior on fog {enabled:lock.animated;NumberAnimation {duration:lock.prefs.millis(245)}}
    readonly property bool full: prefs.lockPanels && width >= height * 1.05
    readonly property bool stack: prefs.lockClock === "stack"
    readonly property bool animated: prefs.motion && !miniature
    readonly property bool usable: !preview && !!guard?.secure
    readonly property string hint: preview ? I18n.t("Prévia de senha") : !usable ? I18n.t("Bloqueando…") :
        guard.waiting ? I18n.t("Verificando…") : guard.prompted ? I18n.t("Confirmação") : I18n.t("Senha da sessão")
    readonly property color base: Qt.tint(theme.colors.surface,Qt.alpha(theme.base,.36))
    readonly property real factor: Math.min(1.18, width/(full?1320:550),height/(stack?756:670))
    // The clock leads. Only artwork follows it; password input is never gated.
    property bool arrived: !animated
    property real reveal: 0
    function phase(begin:real, span:real):real {
        if (!animated) return 1
        const tail=1-Math.max(0,Math.min(1,(reveal-begin)/span))
        return 1-tail*tail*tail
    }
    readonly property real lift: phase(0,.71)
    readonly property real badge: phase(.14,.62)
    function showArtwork():void {
        if (arrived) return
        arrived=true
        if (animated) enter.start()
        else reveal=1
    }
    // Do not spend the first transition compiling the wallpaper blur.
    Connections {
        target: lock.arrived ? null : lock.Window.window
        function onFrameSwapped():void { lock.showArtwork() }
    }
    Timer { interval:600; running:!lock.arrived; onTriggered:lock.showArtwork() }
    NumberAnimation { id:enter; target:lock; property:"reveal"; to:1; duration:lock.prefs.millis(445) }
    onAnimatedChanged: if (!animated && enter) { enter.stop(); arrived=true; reveal=1 }
    property int examples: 0
    readonly property string day: {
        const label = host.locale.toString(host.now, I18n.t("dddd, d 'de' MMMM"))
        return label.charAt(0).toUpperCase() + label.slice(1)
    }
    clip: true
    function demonstrate(key: int): void {
        if (!preview || miniature) return
        if (greeting) {
            signIn=true
            if (key===Qt.Key_Return || key===Qt.Key_Space || key===Qt.Key_Enter) return
        }
        // Preview tracks the *number* of key presses only. It has no TextInput.
        if (key === Qt.Key_Backspace) examples = Math.max(0,examples-1)
        else if (key === Qt.Key_Return || key === Qt.Key_Enter) examples = 0
        else if (key >= Qt.Key_Space && key <= 0x10ffff) examples = Math.min(12,examples+1)
        forgetDemo.restart()
    }
    function submit(): void {
        if (greeting) { signIn=true;return }
        if (preview) { examples = examples ? 0 : 5; forgetDemo.restart(); return }
        if (usable && password.item) guard.submit(password.item)
    }
    Timer { id: forgetDemo; interval: 2300; onTriggered: lock.examples = 0 }
    component Label: DeskLabel { theme: lock.theme }

    Rectangle { anchors.fill: parent; color: lock.base }
    Image {
        id: wallpaper
        anchors.fill: parent
        source: lock.host.fileUrl(lock.host.activePath)
        sourceSize.width: lock.miniature ? 600 : lock.host.wallpaperWidth
        fillMode: Image.PreserveAspectCrop
        retainWhileLoading: true
        asynchronous: true
        autoTransform: true
        // Blur the wallpaper alone. No frame of the running session is sampled.
        visible: !effects.visible
        scale: 1.01
    }
    LocalFilm {
        id: film
        anchors.fill:parent
        path:lock.prefs.setup?.lockScreenVideoEnabled ? lock.prefs.setup.lockScreenVideoPath || "" : ""
        active:!!path && !discard
        discard:!lock.visible || !lock.animated || (!lock.preview && !lock.usable) ||
            (lock.prefs.setup?.pauseVideoWallpaperOnBattery!==false && !!lock.host.tools.energy?.onBattery)
        loop:lock.prefs.setup?.lockScreenVideoCycling!==false
        // Let the shader sample the decoded video without displaying a sharp
        // second copy underneath the translucent unlock controls.
        opacity:effects.visible ? 0 : 1
    }
    MultiEffect {
        id: effects
        anchors.fill: parent
        visible: lock.fog > 0
        source: film.ready ? film : wallpaper
        blurEnabled: true
        blur: lock.fog
        blurMax: lock.miniature ? 16 : 48
        autoPaddingEnabled: false
        scale: 1.045
    }
    Rectangle {
        anchors.fill: parent
        color: Qt.alpha(Qt.darker(lock.base,1.6), lock.prefs.lockShade/100)
    }
    Rectangle {
        anchors.fill: parent
        gradient: Gradient {
            GradientStop { position: 0; color: "#1700000c" }
            GradientStop { position: .44; color: "#2e060617" }
            GradientStop { position: 1; color: "#48060611" }
        }
    }
    MouseArea {
        anchors.fill: parent
        onPressed:{ lock.signIn=true; password.item?.forceActiveFocus() }
        onWheel:wheel=>{ lock.signIn=true;wheel.accepted=true }
    }
    SystemLock {
        id: other
        anchors.fill:parent
        visible:lock.systemFace
        lock:lock
    }

    Item {
        id: stage
        width: 1220
        height: lock.stack ? 572 : 495
        scale: lock.factor
        anchors.centerIn: parent
        anchors.verticalCenterOffset: -7*scale
        component Wing: LockCards {
            id: wing
            host: lock.host; theme: lock.theme
            anchors.verticalCenter: parent.verticalCenter
            x: leading ? 0 : stage.width-width
            readonly property real spread: lock.phase(leading?.22:.31,.69)
            opacity: spread
            transform: Translate {
                x: (wing.leading ? 71 : -71)*(1-wing.spread)
                y: 9*(1-wing.spread)
            }
        }
        Loader {
            anchors.fill: parent
            active: lock.full
            sourceComponent: Item {
                Wing { leading:true }
                Wing { leading:false }
            }
        }
        Item {
            id: center
            visible:!lock.systemFace
            width: 466; height: parent.height
            anchors.horizontalCenter: parent.horizontalCenter
            LockClock {
                id: clock
                y: 39*(1-lock.lift)
                scale: 1+.05*(1-lock.lift)
                host: lock.host; theme: lock.theme
                anchors.horizontalCenter: parent.horizontalCenter
            }
            Label {
                id: date
                anchors.horizontalCenter: parent.horizontalCenter
                y: clock.y + clock.height + (lock.stack ? 8 : 0)
                opacity: .58+.42*lock.lift
                text: lock.day + (lock.prefs.use24Hour ? "" : "  ·  "+I18n.locale.toString(lock.host.now,"AP"))
                color: clock.white
                weight: 595; size: 23
                style: Text.Raised; styleColor: "#770b0918"
            }
            Item {
                id: person
                anchors.horizontalCenter: parent.horizontalCenter
                y: clock.height+63; width: 132; height: width
                scale:.78+.22*lock.badge
                opacity:.36+.64*lock.badge
                Rectangle {
                    anchors.centerIn:parent
                    visible:lock.animated && lock.reveal>0 && lock.reveal<1
                    width:parent.width+84*lock.reveal
                    height:width; radius:width/2
                    color:"transparent"; border.color:lock.theme.accent; border.width:2
                    opacity:.65*(1-lock.reveal)
                }
                Petal {
                    anchors.fill: parent; tone: lock.theme.accent
                    lobes: 12; depth: .046
                    rotation: 7-34*(1-lock.badge)
                }
                RoundedArt {
                    id: avatar
                    width: 108; height: width; radius: 54
                    anchors.centerIn: parent; sampleWidth: 240
                    source: lock.prefs.lockAvatar ? lock.host.avatar : ""
                }
                Label {
                    visible: !avatar.ready
                    anchors.centerIn: parent
                    glyph: "lock"; size: 57; color: lock.theme.accentText
                }
                Rectangle {
                    visible: avatar.ready
                    x: 88; y: 89; width: 40; height: 40; radius: 20
                    color: lock.theme.accent; border.width: 3; border.color: lock.base
                    Label { anchors.centerIn: parent; glyph: "lock"; color: lock.theme.accentText; size: 21 }
                }
            }
            Label {
                y: person.y+person.height+7
                opacity:.6+.4*lock.badge
                width: parent.width
                horizontalAlignment: Text.AlignHCenter
                text: lock.host.user
                size: 25; weight: 690; color: clock.white
            }

            Rectangle {
                id: entry
                parent:lock.systemFace?other.login:center
                anchors.horizontalCenter: parent.horizontalCenter
                y:lock.systemFace?0:person.y+187
                width:lock.systemFace?other.login.width:374
                height:lock.systemFace?other.login.height:68
                radius:!lock.systemFace || other.mac?height/2:other.ubuntu?10:5
                color:lock.systemFace?other.fieldBase:Qt.alpha(lock.base,.94)
                border.width:lock.systemFace && other.mac?1:1.5
                border.color:lock.guard?.message && !lock.guard.prompted ? lock.theme.tertiary :
                    lock.systemFace ? (other.win?"#33ffffff":other.ring) :
                    Qt.alpha(lock.theme.accent,lock.usable && password.item?.activeFocus ? 1 : .56)
                readonly property int inset:lock.systemFace?14:62
                readonly property color ink:lock.systemFace?other.fieldInk:lock.theme.ink
                Rectangle {
                    visible:lock.systemFace && other.win
                    width:parent.width-4;height:3;radius:2
                    x:2;y:parent.height-height;color:other.ring
                }
                transform: Translate { id: shake }
                Label {
                    visible:!lock.systemFace
                    x: 23; anchors.verticalCenter: parent.verticalCenter
                    glyph: "key"; size: 25
                }
                Label {
                    x:entry.inset; width:submitButton.x-x-6; anchors.verticalCenter: parent.verticalCenter
                    visible: lock.preview || !password.item?.length
                    color:lock.systemFace ? Qt.alpha(entry.ink,.87):lock.examples ? lock.theme.accent : lock.theme.faint
                    text: lock.examples ? "●".repeat(lock.examples) : lock.hint
                    font.letterSpacing: lock.examples ? 4 : 0
                    size:lock.systemFace?(other.mac?13:15):lock.examples ? 14 : 18
                }
                Loader {
                    id: password
                    x:entry.inset; width:submitButton.x-x-6; height:parent.height
                    focus: true
                    active: lock.usable
                    sourceComponent: TextInput {
                        id: field
                        focus: true
                        Accessible.name: I18n.t("Senha da sessão")
                        color:entry.ink
                        selectionColor: lock.theme.accent; selectedTextColor: lock.theme.accentText
                        font.family: lock.theme.family; font.pixelSize:lock.systemFace?16:22; font.letterSpacing: 3
                        echoMode: TextInput.Password
                        passwordMaskDelay: 0
                        inputMethodHints: Qt.ImhSensitiveData | Qt.ImhNoPredictiveText | Qt.ImhHiddenText
                        selectByMouse: false
                        readOnly: lock.guard?.waiting ?? true
                        verticalAlignment: TextInput.AlignVCenter
                        clip: true
                        Component.onCompleted: forceActiveFocus()
                        onAccepted: lock.submit()
                        onTextEdited: inactivity.restart()
                        Keys.onPressed: event=>{
                            if (event.key===Qt.Key_Escape) {
                                clear()
                                if (!lock.guard?.prompted) lock.signIn=false
                                event.accepted=true
                            } else if (lock.greeting) {
                                lock.signIn=true
                                event.accepted=[Qt.Key_Return,Qt.Key_Enter,Qt.Key_Space].includes(event.key)
                            }
                        }
                        Keys.onTabPressed: e => e.accepted = true
                        Keys.onBacktabPressed: e => e.accepted = true
                        Timer { id: inactivity; interval: 30000; onTriggered: field.clear() }
                        Connections {
                            target: lock.guard
                            function onResetInputs() { field.clear(); field.forceActiveFocus() }
                        }
                    }
                }
                Controls.AbstractButton {
                    id: submitButton
                    x:parent.width-width-y;y:lock.systemFace?3:8
                    width:height;height:parent.height-2*y
                    focusPolicy: Qt.NoFocus
                    enabled: lock.preview || (lock.usable && !lock.guard.waiting)
                    hoverEnabled: true
                    Accessible.name: lock.preview ? I18n.t("Animar prévia") : I18n.t("Desbloquear")
                    background: Rectangle {
                        color: lock.systemFace ? Qt.alpha(entry.ink,submitButton.hovered?.21:.045) : submitButton.hovered ? Qt.lighter(lock.theme.accent,1.09) : lock.theme.accent
                        radius: 26
                    }
                    contentItem: Label {
                        glyph: lock.guard?.waiting ? "hourglass_top" : "arrow_forward"
                        color:lock.systemFace?entry.ink:lock.theme.accentText; size:lock.systemFace?19:26
                    }
                    onClicked: lock.submit()
                }
            }
            Label {
                parent:entry.parent
                anchors.horizontalCenter: parent.horizontalCenter
                y:entry.y+entry.height+(lock.systemFace?8:13); size: 16; weight: 650
                color: clock.white
                text: I18n.t(lock.guard?.message)
            }
            Connections {
                target: lock.guard
                function onAttemptsChanged() {
                    if (lock.guard?.attempts && lock.animated) reject.restart()
                }
            }
            SequentialAnimation {
                id: reject
                NumberAnimation {target:shake;property:"x";to:-9;duration:lock.prefs.millis(50)}
                NumberAnimation {target:shake;property:"x";to:7;duration:lock.prefs.millis(68)}
                NumberAnimation {target:shake;property:"x";to:-3;duration:lock.prefs.millis(58)}
                NumberAnimation {target:shake;property:"x";to:0;duration:lock.prefs.millis(53)}
            }
        }
    }
    DeskButton {
        visible: lock.preview && !lock.miniature
        theme: lock.theme
        title: I18n.t("Fechar prévia")
        objectName: "preview-indicator"
        text: I18n.t("Prévia  ·  Tela desbloqueada  ·  Esc para voltar")
        glyph: "close"; primary: !lock.systemFace
        anchors.top: parent.top; anchors.topMargin: 22
        anchors.right: parent.right; anchors.rightMargin: 24
        onClicked: lock.host.tools.dismiss()
    }
}
