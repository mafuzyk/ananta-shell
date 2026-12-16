// Run with: HOME=/nonexistent node --test laboratorio/tests/test_tray_order.mjs
// Pure data and authorization decisions. No display, service, D-Bus or files.
import test from "node:test"
import assert from "node:assert/strict"
import {readFileSync} from "node:fs"
import {runInNewContext} from "node:vm"

const source = readFileSync(new URL("../TrayOrder.js", import.meta.url), "utf8")
const tray = {}
runInNewContext(source, tray, {filename: "TrayOrder.js"})

const host = (overrides = {}) => {
    const context = {
        identityValid: true,
        role: "managed",
        backend: "jay",
        canUseJay: true,
        hyprlandDesktop: false,
        ...(overrides.context || {})
    }
    return {
        compositor: context,
        guard: {locked: false, secure: false, ...(overrides.guard || {})},
        jayServices: overrides.jayServices === undefined ? true : overrides.jayServices
    }
}
const dailyHost = (context = {}, guard = {}, flags = {}) => {
    const result = host({
        context: {
            backend: "hyprland",
            role: "attached",
            identityValid: true,
            canUseJay: false,
            hyprlandDesktop: true,
            ...context
        },
        guard
    })
    result.hyprlandDaily = flags.hyprlandDaily === undefined ? true : flags.hyprlandDaily
    result.dailyTray = flags.dailyTray === undefined ? true : flags.dailyTray
    return result
}
const order = items => items.map(item => item.id).join(",")
const titles = items => items.map(item => item.title).join(",")
const plain = value => JSON.parse(JSON.stringify(value))
const wheel = (...args) => {
    const result = tray.scrollCommand(...args)
    return result ? [result.delta, result.horizontal] : null
}

test("Qt 6 pure JS compatibility and forbidden primitives guard", () => {
    for (const name of ["clampLimit", "notificationsAllowed", "serviceAllowed",
        "trayVisible", "trayActive", "arrange", "layout", "slots",
        "nameOf", "descriptionOf", "tooltipOf", "initial", "escapeTooltip", "scrollCommand"])
        assert.equal(typeof tray[name], "function", name)
    assert.equal(/^\s*\.pragma\b/m.test(source), false)
    assert.equal(/^\s*(?:export|import)\b/m.test(source), false)
    assert.equal(/\beval\s*\(/.test(source), false)
    assert.equal(/\bFunction\b/.test(source), false)
})

test("Limit accepts only 1..12 and keeps a stable default", () => {
    assert.equal(tray.clampLimit(undefined), 6)
    assert.equal(tray.clampLimit(null), 6)
    assert.equal(tray.clampLimit(""), 6)
    assert.equal(tray.clampLimit("nope"), 6)
    assert.equal(tray.clampLimit(0), 1)
    assert.equal(tray.clampLimit(-4), 1)
    assert.equal(tray.clampLimit(1), 1)
    assert.equal(tray.clampLimit(6.9), 6)
    assert.equal(tray.clampLimit("7"), 7)
    assert.equal(tray.clampLimit(12), 12)
    assert.equal(tray.clampLimit(13), 12)
    assert.equal(tray.clampLimit(999), 12)
})

test("Only a verified managed desktop with complete host data may start the service", () => {
    assert.equal(tray.serviceAllowed(null, true), false)
    assert.equal(tray.serviceAllowed({}, true), false)
    assert.equal(tray.serviceAllowed({compositor: {}, guard: {}}, true), false)
    assert.equal(tray.serviceAllowed({compositor: host().compositor}, true), false)

    assert.equal(tray.serviceAllowed(host(), false), true)
    assert.equal(tray.serviceAllowed(host({jayServices: false}), true), false)
    assert.equal(tray.serviceAllowed(host({context: {canUseJay: false}}), true), false)
    assert.equal(tray.serviceAllowed(host({context: {identityValid: false}}), true), false)
    assert.equal(tray.serviceAllowed(host({context: {role: "lab"}}), true), false)
    assert.equal(tray.serviceAllowed(host({context: {role: "attached"}}), true), false)
    assert.equal(tray.serviceAllowed(host({context: {role: "editor"}}), true), false)
    assert.equal(tray.serviceAllowed(host({context: {backend: "none"}}), true), false)
    assert.equal(tray.serviceAllowed(host({guard: {locked: true}}), true), false)
    assert.equal(tray.serviceAllowed(host({guard: {secure: true}}), true), false)

    const hyprland = host({context: {backend: "hyprland", canUseJay: false, hyprlandDesktop: true}})
    assert.equal(tray.serviceAllowed(hyprland, false), false)
    assert.equal(tray.serviceAllowed(hyprland, true), true)
    assert.equal(tray.serviceAllowed(hyprland, "yes"), false)
    assert.equal(tray.serviceAllowed(host({context: {
        backend: "hyprland", canUseJay: false, hyprlandDesktop: false
    }}), true), false)
    assert.equal(tray.serviceAllowed(host({context: {backend: "hyprland", hyprlandDesktop: true},
        guard: {locked: true}}), true), false)
})

test("Daily notifications require the confirmed attached Hyprland context and survive lock", () => {
    assert.equal(tray.notificationsAllowed(null), false)
    assert.equal(tray.notificationsAllowed({}), false)
    assert.equal(tray.notificationsAllowed(dailyHost()), true)
    assert.equal(tray.notificationsAllowed(dailyHost({}, {locked: true})), true)
    assert.equal(tray.notificationsAllowed(dailyHost({}, {secure: true})), true)
    assert.equal(tray.notificationsAllowed(dailyHost({}, {}, {hyprlandDaily: false})), false)
    assert.equal(tray.notificationsAllowed(dailyHost({}, {}, {hyprlandDaily: "true"})), false)
    for (const context of [{backend: "jay"}, {identityValid: false}, {role: "managed"},
        {role: "lab"}, {role: "editor"}, {hyprlandDesktop: false}, {backend: "none"}])
        assert.equal(tray.notificationsAllowed(dailyHost(context)), false, JSON.stringify(context))
})

test("Daily tray owns the SNI service without managed-only flags and blocks on lock", () => {
    assert.equal(tray.serviceAllowed(dailyHost(), false), true)
    assert.equal(tray.serviceAllowed(dailyHost(), true), true)
    assert.equal(tray.serviceAllowed(dailyHost(), "yes"), true)
    assert.equal(tray.serviceAllowed(dailyHost({}, {}, {dailyTray: false}), true), false)
    assert.equal(tray.serviceAllowed(dailyHost({}, {}, {dailyTray: "true"}), true), false)
    assert.equal(tray.serviceAllowed(dailyHost({}, {}, {hyprlandDaily: false}), true), false)
    assert.equal(tray.serviceAllowed(dailyHost({}, {locked: true}), true), false)
    assert.equal(tray.serviceAllowed(dailyHost({}, {secure: true}), true), false)
    for (const context of [{backend: "jay"}, {identityValid: false}, {role: "managed"},
        {role: "lab"}, {role: "editor"}, {hyprlandDesktop: false}])
        assert.equal(tray.serviceAllowed(dailyHost(context), false), false, JSON.stringify(context))
    assert.equal(tray.serviceAllowed(dailyHost({}, {}, {dailyTray: false}), true), false)
})

test("Tray slot visibility and activation preserve managed/Jay while enabling daily opt-in", () => {
    assert.equal(tray.trayVisible(dailyHost(), false), true)
    assert.equal(tray.trayVisible(dailyHost(), true), true)
    assert.equal(tray.trayVisible(dailyHost({}, {}, {dailyTray: false}), false), false)
    assert.equal(tray.trayVisible(dailyHost({}, {}, {dailyTray: false}), true), false)
    assert.equal(tray.trayVisible(dailyHost({}, {}, {hyprlandDaily: false}), false), false)
    assert.equal(tray.trayVisible(dailyHost({role: "lab"}), false), false)
    assert.equal(tray.trayVisible(host(), true), true)
    assert.equal(tray.trayVisible(host(), false), false)
    assert.equal(tray.trayVisible(host({context: {role: "attached"}}), true), false)
    assert.equal(tray.trayVisible(host({context: {role: "lab"}}), true), false)

    assert.equal(tray.trayActive(dailyHost(), false), true)
    assert.equal(tray.trayActive(dailyHost(), true), true)
    assert.equal(tray.trayActive(dailyHost({}, {locked: true}), false), false)
    assert.equal(tray.trayActive(dailyHost({}, {secure: true}), false), false)
    assert.equal(tray.trayActive(dailyHost({}, {}, {dailyTray: false}), false), false)
    assert.equal(tray.trayActive(dailyHost({}, {}, {hyprlandDaily: false}), true), false)
    assert.equal(tray.trayActive(host(), false), false)
    assert.equal(tray.trayActive(host(), true), true)
    assert.equal(tray.trayActive(host({jayServices: false}), true), false)
    const managedHyprland = host({context: {
        backend: "hyprland", canUseJay: false, hyprlandDesktop: true
    }})
    assert.equal(tray.trayActive(managedHyprland, true), true)
    assert.equal(tray.trayActive(managedHyprland, false), false)
})

test("QML callers use the shared daily gates and keep server ownership while locked", () => {
    const read = name => readFileSync(new URL("../" + name, import.meta.url), "utf8")
    const notice = read("NoticeCenter.qml")
    assert.match(notice, /TrayOrder\.notificationsAllowed\(host\)/)
    assert.match(notice, /host\?\.jayServices \|\| hyprlandDaily/)
    assert.match(notice, /active:\s*state\.ready && center\.canReceive/)
    assert.match(notice, /function invoke\([^\n]*\): void \{\s*if \(state\.locked\) return/)
    assert.match(notice, /function dismiss\([^\n]*\): void \{\s*if \(state\.locked\) return/)
    assert.match(notice, /function clear\(\): void \{\s*if \(state\.locked\) return/)
    assert.match(notice, /function test\(\): void \{\s*if \(state\.locked\) return/)
    assert.match(read("BarAccessory.qml"),
        /TrayOrder\.trayActive\(bar\.host,setup\.trayEnabled\)/)
    assert.match(read("DesktopBar.qml"),
        /TrayOrder\.trayVisible\(bar\.host,bar\.setup\.trayEnabled\)/)
    assert.match(read("SystemBar.qml"),
        /TrayOrder\.trayVisible\(strip\.host,strip\.setup\.trayEnabled\)/)
    const strip = read("TrayStrip.qml")
    assert.match(strip, /active:\s*strip\.canUse/)
    assert.match(strip, /SystemTray\.items/)
})

test("Pinned ids lead, hidden ids disappear and service order is preserved", () => {
    const items = [{id: "a"}, {id: "b"}, {id: "c"}, {id: "d"}]
    assert.equal(order(tray.arrange(items, [], [])), "a,b,c,d")
    assert.equal(order(tray.arrange(items, ["c", "a"], [])), "c,a,b,d")
    assert.equal(order(tray.arrange(items, [], ["b", "d"])), "a,c")
    assert.equal(order(tray.arrange(items, ["missing", "d"], ["missing"])), "d,a,b,c")
    assert.equal(order(tray.arrange(items, ["c", "c", "a"], [])), "c,a,b,d")
    assert.equal(order(tray.arrange(items, [""], [""])), "a,b,c,d")
    assert.equal(order(tray.arrange([], ["a"], [])), "")
    assert.equal(order(tray.arrange(null, null, null)), "")
})

test("Pinned and hidden match ids and names case-insensitively", () => {
    const items = () => [
        {id: "org.kde.StatusNotifierItem-1234-1", title: "Telegram", tooltipTitle: "Telegram Desktop"},
        {id: "chrome_status_icon_1", title: "Steam", tooltipTitle: "Steam"},
        {id: "nm-applet", title: "Network", tooltipTitle: "Wi-Fi"},
        {id: "discord1", title: "", tooltipTitle: "Discord"},
        {id: "fallback-only"}
    ]
    const source = items()
    const snapshot = JSON.stringify(source)
    // Hidden tokens match trimmed, case-insensitively by id, title, tooltip title and display name.
    assert.equal(order(tray.arrange(source, [], ["  ORG.KDE.STATUSNOTIFIERITEM-1234-1  "])),
        "chrome_status_icon_1,nm-applet,discord1,fallback-only")
    assert.equal(order(tray.arrange(source, [], ["steam"])),
        "org.kde.StatusNotifierItem-1234-1,nm-applet,discord1,fallback-only")
    assert.equal(order(tray.arrange(source, [], ["Telegram Desktop"])),
        "chrome_status_icon_1,nm-applet,discord1,fallback-only")
    assert.equal(order(tray.arrange(source, [], ["WI-FI"])),
        "org.kde.StatusNotifierItem-1234-1,chrome_status_icon_1,discord1,fallback-only")
    assert.equal(order(tray.arrange(source, [], ["discord", "FALLBACK-ONLY"])),
        "org.kde.StatusNotifierItem-1234-1,chrome_status_icon_1,nm-applet")
    // Partial matches stay ignored, as before.
    assert.equal(order(tray.arrange(source, [], ["tele", "Steam Deck"])),
        "org.kde.StatusNotifierItem-1234-1,chrome_status_icon_1,nm-applet,discord1,fallback-only")
    // Pinned tokens accept names too while preserving requested order, then service order.
    assert.equal(order(tray.arrange(source, ["WI-FI", "CHROME_STATUS_ICON_1", "telegram"], [])),
        "nm-applet,chrome_status_icon_1,org.kde.StatusNotifierItem-1234-1,discord1,fallback-only")
    assert.equal(order(tray.arrange(source, ["Telegram Desktop", "discord"], [])),
        "org.kde.StatusNotifierItem-1234-1,discord1,chrome_status_icon_1,nm-applet,fallback-only")
    assert.equal(order(tray.arrange(source, ["tele"], [])),
        "org.kde.StatusNotifierItem-1234-1,chrome_status_icon_1,nm-applet,discord1,fallback-only")
    // Hidden wins over a pinned token even when case or matched field differs.
    assert.equal(order(tray.arrange(source, ["Steam"], ["STEAM"])),
        "org.kde.StatusNotifierItem-1234-1,nm-applet,discord1,fallback-only")
    assert.equal(JSON.stringify(source), snapshot)
})

test("Duplicate ids and malformed values do not duplicate or mutate the source", () => {
    const first = {id: "same", title: "First"}
    const second = {id: "same", title: "Second"}
    const nameless = {id: "", title: "No id"}
    const items = [first, second, nameless]
    const snapshot = JSON.stringify(items)
    const result = tray.arrange(items, ["same"], ["same"])
    assert.equal(order(result), "")
    assert.equal(JSON.stringify(items), snapshot)
    const pinned = tray.arrange(items, ["same"], [])
    assert.equal(titles(pinned), "First,Second,No id")
    assert.equal(pinned[0], first)
    assert.equal(pinned[1], second)
    assert.equal(pinned[2], nameless)
    assert.equal(tray.arrange(items, ["same", "same"], []).length, 3)
})

test("Layout shows the limit, keeps hidden items and expands without losing any", () => {
    const items = [{id: "a"}, {id: "b"}, {id: "c"}, {id: "d"}, {id: "e"}]
    const empty = tray.layout([], 3, false)
    assert.equal(empty.shown.length, 0)
    assert.equal(empty.hidden.length, 0)
    assert.equal(empty.overflow, 0)
    assert.equal(empty.hasOverflow, false)
    assert.equal(empty.total, 0)

    const short = tray.layout(items.slice(0, 2), 3, false)
    assert.equal(order(short.shown), "a,b")
    assert.equal(short.hidden.length, 0)
    assert.equal(short.overflow, 0)
    assert.equal(short.hasOverflow, false)

    const full = tray.layout(items.slice(0, 3), 3, false)
    assert.equal(order(full.shown), "a,b,c")
    assert.equal(full.overflow, 0)
    assert.equal(full.hasOverflow, false)

    const overflow = tray.layout(items, 3, false)
    assert.equal(order(overflow.shown), "a,b,c")
    assert.equal(order(overflow.hidden), "d,e")
    assert.equal(overflow.overflow, 2)
    assert.equal(overflow.hasOverflow, true)
    assert.equal(overflow.expanded, false)

    const expanded = tray.layout(items, 3, true)
    assert.equal(order(expanded.shown), "a,b,c,d,e")
    assert.equal(expanded.hidden.length, 0)
    assert.equal(expanded.overflow, 0)
    assert.equal(expanded.hasOverflow, true)
    assert.equal(expanded.expanded, true)

    const single = tray.layout(items, 1, false)
    assert.equal(order(single.shown), "a")
    assert.equal(single.overflow, 4)
    assert.equal(single.hasOverflow, true)
})

test("Slots expose one overflow sentinel and never hide the remaining items", () => {
    const items = [{id: "a"}, {id: "b"}, {id: "c"}]
    assert.equal(order(tray.slots(items, 5, false)), "a,b,c")
    const collapsed = tray.slots(items, 2, false)
    assert.equal(order(collapsed.slice(0, 2)), "a,b")
    assert.equal(collapsed.length, 3)
    assert.equal(collapsed[2].trayOverflow, true)
    assert.equal(collapsed[2].count, 1)
    assert.equal(collapsed[2].expanded, false)
    const expanded = tray.slots(items, 2, true)
    assert.equal(order(expanded.slice(0, 3)), "a,b,c")
    assert.equal(expanded[3].trayOverflow, true)
    assert.equal(expanded[3].count, 0)
    assert.equal(expanded[3].expanded, true)
})

test("Accessible names, tooltips and fallbacks prefer application data", () => {
    assert.equal(tray.nameOf({id: "spotify", title: "Spotify"}, "Application"), "Spotify")
    assert.equal(tray.nameOf({id: "spotify", title: "", tooltipTitle: "Player"}, "Application"), "Player")
    assert.equal(tray.nameOf({id: "spotify", title: "  ", tooltipTitle: " "}, "Application"), "spotify")
    assert.equal(tray.nameOf({id: "", title: ""}, "Application"), "Application")
    assert.equal(tray.nameOf(null, "Application"), "Application")
    assert.equal(tray.descriptionOf({tooltipDescription: "  Playing  "}), "Playing")
    assert.equal(tray.descriptionOf({}), "")
    assert.equal(tray.tooltipOf({title: "Spotify", tooltipDescription: "Playing"}, ""), "Spotify\nPlaying")
    assert.equal(tray.tooltipOf({title: "Spotify"}, ""), "Spotify")
    assert.equal(tray.initial("Áudio"), "Á")
    assert.equal(tray.initial("  player  "), "P")
    assert.equal(tray.initial("🐧 Linux"), "🐧")
    assert.equal(tray.initial(""), "?")
    assert.equal(tray.escapeTooltip("A & B <tag> > end"), "A &amp; B &lt;tag&gt; &gt; end")
})

test("Wheel input follows the StatusNotifierItem scroll contract", () => {
    assert.deepEqual(plain(wheel(0, 120, 0, 0)), [1, false])
    assert.deepEqual(plain(wheel(0, -240, 0, 0)), [-2, false])
    assert.deepEqual(plain(wheel(120, 0, 0, 0)), [1, true])
    assert.deepEqual(plain(wheel(-120, 0, 0, 0)), [-1, true])
    assert.deepEqual(plain(wheel(120, 240, 0, 0)), [2, false])
    assert.deepEqual(plain(wheel(15, 0, 0, 0)), [1, true])
    assert.deepEqual(plain(wheel(0, 0, 0, -40)), [-1, false])
    assert.deepEqual(plain(wheel(0, 0, -5, 0)), [-1, true])
    assert.equal(wheel(0, 0, 0, 0), null)
    assert.equal(wheel(undefined, undefined, undefined, undefined), null)
})
