pragma ComponentBehavior: Bound

import QtQuick
import Quickshell
import Quickshell.Services.Notifications
import "NoticeRules.js" as Rules
import "TrayOrder.js" as TrayOrder

// Non-visual volatile notification center backed by Quickshell's native NotificationServer.
Scope {
    id: center
    signal incoming()

    required property var host
    readonly property var prefs: host ? host.profile : null

    readonly property var setup:prefs?.setup || ({})
    onSetupChanged: if (state?.ready) state.filterCurrent()
    // The daily attached Hyprland session owns the Freedesktop service without
    // the Jay/managed flags. Locking never revokes ownership here: it only
    // blocks banners and actions below.
    readonly property bool hyprlandDaily: TrayOrder.notificationsAllowed(host)
    readonly property bool canReceive: !!prefs?.ready && setup.noticeDaemon!==false &&
        (!!host?.jayServices || hyprlandDaily)
    readonly property int duration: state.bannerTimeoutMs
    readonly property bool paused: state.held
    readonly property real progress: state.progress

    property var items: []
    property var banner: null
    readonly property int unread: items.reduce((count, item) => count + (item && !item.read ? 1 : 0), 0)
    readonly property bool available: Boolean(serverLoader.item)

    Component.onCompleted: {
        Qt.callLater(() => {
            state.ready = true
            if (state.inNotices) {
                center.hideBanner()
                center.markRead()
            }
        })
    }

    Component.onDestruction: {
        bannerTimer.stop()
        const keys = Object.keys(state.live)
        for (let i = 0; i < keys.length; ++i) state.detachLive(keys[i])
        state.live = ({})
        state.pendingUpdates = ({})
    }

    // Only claim org.freedesktop.Notifications inside the real session (Jay or
    // the confirmed daily Hyprland session), after shell completion. The guard
    // lock does not deactivate this loader.
    LazyLoader {
        id: serverLoader
        active: state.ready && center.canReceive
        component: Component {
            NotificationServer {
                id: server
                keepOnReload: true
                persistenceSupported: true
                bodySupported: true
                bodyMarkupSupported: false
                bodyHyperlinksSupported: false
                bodyImagesSupported: false
                actionsSupported: true
                actionIconsSupported: false
                imageSupported: false
                inlineReplySupported: false

                onNotification: notification => state.receive(notification)
                Component.onCompleted: state.hydrateTracked(server)
            }
        }
    }

    Connections {
        target: serverLoader.item ? serverLoader.item.trackedNotifications : null
        function onValuesChanged(): void {
            state.hydrateTracked(serverLoader.item)
        }
    }

    Timer {
        id: bannerTimer
        repeat: false
        onTriggered: center.hideBanner()
    }

    function invoke(id: string, action: string): void {
        if (state.locked) return
        const key = String(id || "")
        if (!key) return

        if (key === "ananta-feedback") { hideBanner(); return }
        if (key === state.demoId) {
            state.removeItem(key)
            if (banner && banner.id === key) state.clearBannerState()
            return
        }

        const live = state.live[key]
        if (!live || !live.notif) return

        const list = live.notif.actions || []
        const wanted = String(action || "") || "default"
        let chosen = null
        for (let i = 0; i < list.length; ++i) {
            if (list[i] && list[i].identifier === wanted) {
                chosen = list[i]
                break
            }
        }
        if (!chosen) return

        state.markItemRead(key)
        if (banner && banner.id === key) state.clearBannerState()

        try {
            chosen.invoke()
        } catch (_) {}
    }

    function dismiss(id: string): void {
        if (state.locked) return
        const key = String(id || "")
        if (!key) return

        state.removeItem(key)
        if (banner && banner.id === key) state.clearBannerState()

        const notif = state.detachLive(key)
        if (notif) {
            try {
                notif.dismiss()
            } catch (_) {}
        }
    }

    function clear(): void {
        if (state.locked) return
        state.clearBannerState()

        const toDismiss = []
        const keys = Object.keys(state.live)
        for (let i = 0; i < keys.length; ++i) {
            const notif = state.detachLive(keys[i])
            if (notif) toDismiss.push(notif)
        }
        state.live = ({})
        state.pendingUpdates = ({})
        items = []

        for (let i = 0; i < toDismiss.length; ++i) {
            try {
                toDismiss[i].dismiss()
            } catch (_) {}
        }
    }

    function markRead(): void {
        let changed = false
        const next = items.map(item => {
            if (!item || item.read) return item
            changed = true
            return Object.assign({}, item, { read: true })
        })
        if (changed) items = next
        if (banner && !banner.read) banner = Object.assign({}, banner, { read: true })
    }

    function hideBanner(): void {
        const currentId = banner ? banner.id : ""
        state.clearBannerState()
        if (!currentId) return

        const live = state.live[currentId]
        if (live && live.transient) {
            const notif = state.detachLive(currentId)
            if (notif) {
                try {
                    notif.expire()
                } catch (_) {}
            }
        }
    }

    function hold(value: bool): void {
        const next = Boolean(value)
        if (state.held === next) return
        state.held = next

        if (!banner || state.bannerTimeoutMs <= 0) return

        if (next) {
            if (bannerTimer.running) {
                const elapsed = Math.max(0, Date.now() - state.bannerStartedAt)
                state.bannerRemainingMs = Math.max(state.minResumeMs, state.bannerRemainingMs - elapsed)
                bannerTimer.stop()
            }
        } else {
            state.bannerStartedAt = Date.now()
            bannerTimer.interval = Math.max(state.minResumeMs, state.bannerRemainingMs || state.bannerTimeoutMs)
            bannerTimer.restart()
        }
        state.updateProgress()
    }

    function example(): var {
        return {
            id: state.demoId,
            app: "Ananta",
            summary: "Notificação de teste",
            body: "Você pode mudar o estilo e a posição nos ajustes.",
            icon: "preferences-desktop-notification",
            time: Date.now(),
            urgent: false,
            actions: [
                { id: "view", label: "Ajustar avisos" },
                { id: "dismiss", label: "Dispensar" }
            ],
            read: state.inNotices
        }
    }

    function feedback(title: string, detail: string): void {
        if (state.suppressed) return
        state.showBanner({id:"ananta-feedback", app:"Ananta", summary:title, body:detail,
                          icon:"", time:Date.now(), urgent:false, actions:[], read:true}, 3200)
    }

    function test(): void {
        if (state.locked) return
        const item = example()
        state.deliver(item,-1,true)
    }

    QtObject {
        id: state

        readonly property int maxItems: center.setup.noticeLimit || 60
        readonly property int minResumeMs: 1200
        readonly property string demoId: "demo-notice"

        property bool ready: false
        property bool held: false
        property real progress:1
        property NumberAnimation countdown: NumberAnimation {
            target:state
            property:"progress"
            to:0
        }
        property int bannerTimeoutMs: 0
        property int bannerRemainingMs: 0
        property real bannerStartedAt: 0
        property var live: ({})
        property var pendingUpdates: ({})

        readonly property bool inNotices: Boolean(center.host && center.host.tools && center.host.tools.page === "notices")
        // Locked or secure: keep receiving and tracking notifications for the
        // session, but never expose banners or allow actions on its items.
        readonly property bool locked: !!center.host?.guard?.locked || !!center.host?.guard?.secure
        readonly property bool lockPreview: Boolean(center.host && center.host.tools && center.host.tools.page === "lock-preview")
        readonly property bool dnd: Boolean(center.prefs && center.prefs.doNotDisturb)
        readonly property bool sharing: center.setup.privacyMute!==false &&
            (!!center.host?.tools?.screencast?.active || !!center.host?.tools?.privacy?.sharing)
        readonly property bool restricted: sharing || !center.prefs?.ready || locked || lockPreview || inNotices ||
            !!center.host?.tools?.capture?.request || center.prefs?.showBanners === false
        readonly property bool suppressed: restricted || dnd
        function filterCurrent():void {
            if (center.banner && (restricted || !Rules.evaluate(center.banner,center.setup,-1,dnd).toast))
                center.hideBanner()
        }
        onDndChanged: filterCurrent()
        onRestrictedChanged: filterCurrent()
        onMaxItemsChanged: {
            if (center.items.length>maxItems) {
                const evicted=center.items.slice(maxItems)
                center.items=center.items.slice(0,maxItems)
                retire(evicted)
            }
        }
        function updateProgress():void {
            countdown.stop()
            progress=bannerTimeoutMs>0?Math.min(1,bannerRemainingMs/bannerTimeoutMs):1
            if (!held && bannerTimeoutMs>0 && center.setup.noticeProgress!==false && center.prefs?.motion) {
                countdown.duration=bannerRemainingMs
                countdown.from=progress
                countdown.start()
            }
        }
        onInNoticesChanged: {
            if (inNotices) {
                center.hideBanner()
                center.markRead()
            }
        }

        function clearBannerState(): void {
            bannerTimer.stop()
            countdown.stop()
            progress=1
            bannerTimeoutMs = 0
            bannerRemainingMs = 0
            bannerStartedAt = 0
            held = false
            if (center.banner !== null) center.banner = null
        }

        function showBanner(item: var, timeoutMs: int): void {
            if (restricted || !item) return
            if (center.banner && center.banner.id!==item.id && live[center.banner.id]?.transient) center.hideBanner()
            const keepHeld = center.banner !== null && held

            bannerTimer.stop()
            center.banner = item
            bannerTimeoutMs = timeoutMs > 0 ? timeoutMs : 0
            bannerRemainingMs = bannerTimeoutMs
            held = keepHeld
            updateProgress()

            if (bannerTimeoutMs > 0 && !held) {
                bannerStartedAt = Date.now()
                bannerTimer.interval = bannerTimeoutMs
                bannerTimer.restart()
            }
        }

        function hydrateTracked(server: var): void {
            if (!server || !server.trackedNotifications) return
            const list = server.trackedNotifications.values || []
            for (let i = 0; i < list.length; ++i) {
                const notif = list[i]
                if (!notif) continue
                const id = String(notif.id)
                if (live[id]) continue
                attachLive(id, notif)
                applyNotification(notif, !notif.lastGeneration, Boolean(notif.lastGeneration))
            }
        }

        function receive(notification: var): void {
            if (!notification) return
            const id = String(notification.id)
            const initial=!live[id] && !notification.lastGeneration
            delete pendingUpdates[id]

            attachLive(id, notification)
            try {
                notification.tracked = true
            } catch (_) {}
            applyNotification(notification, !notification.lastGeneration, Boolean(notification.lastGeneration))
            if (initial && center.banner?.id===id && !suppressed) center.incoming()
        }

        function attachLive(id: string, notif: var): void {
            const existing = live[id]
            if (existing && existing.notif === notif) return
            if (existing) detachLive(id)

            const onUpdate = () => state.scheduleUpdate(id)
            const onClosed = () => state.handleClosed(id, notif)

            const signals = [
                "appNameChanged",
                "appIconChanged",
                "summaryChanged",
                "bodyChanged",
                "urgencyChanged",
                "actionsChanged",
                "expireTimeoutChanged",
                "residentChanged",
                "transientChanged",
                "desktopEntryChanged"
            ]

            const connected = []
            for (let i = 0; i < signals.length; ++i) {
                const sig = notif[signals[i]]
                if (sig && typeof sig.connect === "function") {
                    sig.connect(onUpdate)
                    connected.push({ signal: sig, handler: onUpdate })
                }
            }
            if (notif.closed && typeof notif.closed.connect === "function") {
                notif.closed.connect(onClosed)
                connected.push({ signal: notif.closed, handler: onClosed })
            }

            live[id] = {
                notif: notif,
                transient: Boolean(notif.transient),
                connected: connected
            }
        }

        function detachLive(id: string): var {
            delete pendingUpdates[id]
            const entry = live[id]
            if (!entry) return null
            delete live[id]

            const list = entry.connected || []
            for (let i = 0; i < list.length; ++i) {
                try {
                    list[i].signal.disconnect(list[i].handler)
                } catch (_) {}
            }
            return entry.notif || null
        }

        function scheduleUpdate(id: string): void {
            if (!live[id] || pendingUpdates[id]) return
            pendingUpdates[id] = true
            Qt.callLater(() => state.flushUpdate(id))
        }

        function flushUpdate(id: string): void {
            if (!pendingUpdates[id]) return
            delete pendingUpdates[id]
            const entry = live[id]
            if (!entry || !entry.notif) return
            applyNotification(entry.notif, true, false)
        }

        function handleClosed(id: string, notif: var): void {
            const entry = live[id]
            if (!entry || entry.notif !== notif) return
            detachLive(id)
            removeItem(id)
            if (center.banner && center.banner.id === id) clearBannerState()
        }

        function applyNotification(notif: var, allowBanner: bool, forceRead: bool): void {
            const id = String(notif.id)
            const item=snapshot(notif,forceRead)
            deliver(item,Number(notif.expireTimeout),allowBanner)
        }

        function deliver(item:var, raw:int, allowBanner:bool):void {
            const rule=Rules.evaluate(item,center.setup,raw,dnd)
            const id=item.id
            const entry=live[id]
            // In-memory only. An excluded message must not linger as a tracked
            // object when it is neither displayed nor saved.
            if (entry) entry.transient=!rule.history
            if (rule.history) {
                const next=Rules.prepend(item,center.items,maxItems,!!center.setup.noticeDedupe)
                center.items=next.items
                item=next.items[0]
                retire(next.removed)
            } else removeItem(id)
            if (allowBanner && !restricted && rule.toast) showBanner(item,rule.timeout)
            else {
                if (center.banner?.id===id) clearBannerState()
                if (!rule.history) {
                    const detached=detachLive(id)
                    if (detached) {
                        try { detached.expire() } catch (_) {}
                    }
                }
            }
        }
        function retire(removed:var):void {
            for (const old of removed) {
                if (center.banner?.id===old.id) clearBannerState()
                const notif=detachLive(old.id)
                if (notif) {
                    try { notif.dismiss() } catch (_) {}
                }
            }
        }

        function removeItem(id: string): void {
            const next = center.items.filter(entry => entry && entry.id !== id)
            if (next.length !== center.items.length) center.items = next
        }

        function markItemRead(id: string): void {
            let changed = false
            const next = center.items.map(entry => {
                if (!entry || entry.id !== id || entry.read) return entry
                changed = true
                return Object.assign({}, entry, { read: true })
            })
            if (changed) center.items = next
        }

        function snapshot(notif: var, forceRead: bool): var {
            const desktop = desktopEntry(notif.desktopEntry)
            const app = plainText(notif.appName, 120, true)
                || plainText(desktop ? desktop.name : "", 120, true)
                || plainText(notif.desktopEntry, 120, true)
            const summary = plainText(notif.summary, 240, true)
            const body = plainText(notif.body, 1000, false)
            const icon = sanitizeIcon(notif.appIcon)
                || sanitizeIcon(desktop ? desktop.icon : "")
                || sanitizeIcon(notif.desktopEntry)
            const urgent = notif.urgency === NotificationUrgency.Critical
            const actions = extractActions(notif.actions)

            return {
                id: String(notif.id),
                app: app,
                desktop: plainText(notif.desktopEntry,160,true),
                level: urgent ? "critical" : notif.urgency===NotificationUrgency.Low ? "low" : "normal",
                transient: Boolean(notif.transient),
                summary: summary,
                body: body,
                icon: icon,
                time: Date.now(),
                urgent: urgent,
                actions: actions,
                read: Boolean(forceRead || inNotices)
            }
        }

        function extractActions(rawActions: var): var {
            if (!rawActions || !rawActions.length) return []
            const result = []
            const seen = ({})
            for (let i = 0; i < rawActions.length && result.length < 8; ++i) {
                const act = rawActions[i]
                if (!act) continue
                const id = String(act.identifier || "").trim()
                if (!id || seen[id]) continue
                seen[id] = true
                const label = plainText(act.text, 80, true) || (id === "default" ? I18n.t("Abrir") : plainText(id, 80, true))
                if (!label) continue
                result.push({ id: id, label: label })
            }
            return result
        }

        function desktopEntry(rawId: var): var {
            const value = String(rawId || "").trim()
            if (!value || value.includes("/") || value.includes("\\") || value.includes(":")) return null
            const clean = value.replace(/\.desktop$/i, "")
            try {
                return DesktopEntries.byId(value) || (clean !== value ? DesktopEntries.byId(clean) : null) || null
            } catch (_) {
                return null
            }
        }

        function sanitizeIcon(raw: var): string {
            const value = String(raw || "").trim()
            if (!value || value.length >= 230) return ""
            if (value === "." || value === "..") return ""
            if (value.includes("/") || value.includes("\\") || value.includes(":")) return ""
            return /^[A-Za-z0-9][A-Za-z0-9._+-]*$/.test(value) ? value : ""
        }

        function plainText(raw: var, maxLen: int, singleLine: bool): string {
            if (raw === null || raw === undefined) return ""
            let text = String(raw)
            if (!text) return ""

            text = text.replace(/\r\n?/g, "\n")
            text = text.replace(/[\u0000-\u0008\u000B\u000C\u000E-\u001F\u007F]/g, "")
            text = text.replace(/<!--[\s\S]*?-->/g, "")
            text = text.replace(/<(script|style)\b[^>]*>[\s\S]*?<\/\1>/gi, "")
            text = text.replace(/<br\s*\/?>/gi, "\n")
            text = text.replace(/<\/(p|div|li|tr|h[1-6])>/gi, "\n")
            text = text.replace(/<\/?[a-zA-Z!?][^>]*>/g, "")

            const entities = {
                "&amp;": "&",
                "&lt;": "<",
                "&gt;": ">",
                "&quot;": "\"",
                "&apos;": "'",
                "&#39;": "'",
                "&#x27;": "'",
                "&nbsp;": " "
            }
            text = text.replace(/&(?:amp|lt|gt|quot|apos|#39|#x27|nbsp);/gi, m => entities[m.toLowerCase()] || m)

            // Re-strip after entity decoding so double-encoded markup can never become executable.
            text = text.replace(/<!--[\s\S]*?-->/g, "")
            text = text.replace(/<(script|style)\b[^>]*>[\s\S]*?<\/\1>/gi, "")
            text = text.replace(/<\/?[a-zA-Z!?][^>]*>/g, "")

            // Remove remote and potentially executable URIs.
            text = text.replace(/\b(?:https?|ftps?|wss?|file|qrc|image):\/\/[^\s<>()\[\]"']+/gi, "")
            text = text.replace(/\b(?:javascript|vbscript|data):[^\s<>()\[\]"']+/gi, "")

            // Neutralize any unclosed tag prefix so Qt AutoText cannot parse rich text.
            text = text.replace(/<(?=[a-zA-Z\/!?])/g, "")

            if (singleLine) {
                text = text.replace(/\s+/g, " ").trim()
            } else {
                text = text
                    .split("\n")
                    .map(line => line.replace(/[ \t]+/g, " ").trim())
                    .join("\n")
                    .replace(/\n{3,}/g, "\n\n")
                    .trim()
            }

            if (maxLen > 1 && text.length > maxLen) {
                text = text.slice(0, maxLen - 1).replace(/\s+$/, "") + "…"
            }
            return text
        }
    }
}
