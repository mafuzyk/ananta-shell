// Run with HOME=/nonexistent node --test tests/test_connection_rows.mjs.
// Pure data only: no display, D-Bus, network, hardware or personal folders.
import test from "node:test"
import assert from "node:assert/strict"
import {readFileSync} from "node:fs"
import {runInNewContext} from "node:vm"

const source = readFileSync(new URL("../ConnectionRows.js", import.meta.url), "utf8")
const rows = {}
runInNewContext(source, rows, {filename: "ConnectionRows.js"})

test("Qt 6 pure JS compatibility and forbidden primitives guard", () => {
    for (const name of ["ratio", "percent", "percentText", "bars", "securityLabel", "wifiAction",
        "wifiFailure", "bluetoothAction", "sortWifi", "sortBluetooth", "deviceGlyph", "firstText"])
        assert.equal(typeof rows[name], "function", name)
    assert.equal(/^\s*\.pragma\b/m.test(source), false)
    assert.equal(/^\s*(?:export|import)\b/m.test(source), false)
    assert.equal(/\beval\s*\(/.test(source), false)
    assert.equal(/\bFunction\b/.test(source), false)
})

test("Signal and battery values normalize from 0..1 and 0..100", () => {
    assert.equal(rows.ratio(-1), -1)
    assert.equal(rows.ratio(NaN), -1)
    assert.equal(rows.ratio("50"), -1)
    assert.equal(rows.ratio(0), 0)
    assert.equal(rows.ratio(1), 1)
    assert.equal(rows.ratio(.42), .42)
    assert.equal(rows.ratio(42), .42)
    assert.equal(rows.ratio(100), 1)
    assert.equal(rows.ratio(140), 1)
    assert.equal(rows.percent(.004), 0)
    assert.equal(rows.percent(.005), 1)
    assert.equal(rows.percent(47), 47)
    assert.equal(rows.percent(100), 100)
    assert.equal(rows.percent(null), -1)
    assert.equal(rows.percentText(.47), "47%")
    assert.equal(rows.percentText(undefined), "")
    assert.deepEqual([-1, 0, .01, .25, .49, .5, .74, .75, 1].map(rows.bars),
        [0, 0, 1, 2, 2, 3, 3, 4, 4])
})

test("Wi-Fi security labels follow the qmltypes enum order", () => {
    assert.deepEqual([0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10].map(rows.securityLabel),
        ["WPA3 Suite-B", "WPA3", "WPA2 Enterprise", "WPA2", "WPA Enterprise", "WPA", "WEP",
            "WEP", "LEAP", "Aberta (OWE)", "Aberta"])
    assert.equal(rows.securityLabel(11), "")
    assert.equal(rows.securityLabel(undefined), "")
})

test("Wi-Fi rows offer only honest actions", () => {
    const action = values => rows.wifiAction(values)
    assert.equal(action({known: true}), "connect")
    assert.equal(action({known: false, security: 10}), "connect")
    assert.equal(action({known: false, security: 9}), "connect")
    assert.equal(action({known: false, security: 3}), "secrets")
    assert.equal(action({known: false, security: 11}), "secrets")
    assert.equal(action({known: true, connected: true}), "disconnect")
    assert.equal(action({known: true, connected: true, state: 1}), "pending")
    assert.equal(action({known: true, state: 3}), "pending")
    assert.equal(action({known: true, stateChanging: true}), "pending")
    assert.equal(action(null), "blocked")
    assert.equal(rows.wifiFailure(1), "Falta a senha desta rede.")
    assert.equal(rows.wifiFailure(2), "O sistema desconectou esta rede.")
    assert.equal(rows.wifiFailure(3), "Não foi possível conectar.")
    assert.equal(rows.wifiFailure(4), "A autenticação demorou demais.")
    assert.equal(rows.wifiFailure(5), "A rede saiu do alcance.")
    assert.equal(rows.wifiFailure(0), "A conexão falhou.")
    assert.equal(rows.wifiFailure(99), "A conexão falhou.")
})

test("Wi-Fi sorting is stable and keeps signal out of the key", () => {
    const input = [
        {name: "Beta", known: false, connected: false, strength: 99},
        {name: "Alfa", known: true, connected: false, strength: 12},
        {name: "Gama", known: false, connected: true, strength: 3},
        {name: "alto", known: true, connected: false, strength: 4}
    ]
    const before = JSON.stringify(input)
    const sorted = Array.from(rows.sortWifi(input))
    assert.deepEqual(sorted.map(row => row.name), ["Gama", "Alfa", "alto", "Beta"])
    assert.equal(JSON.stringify(input), before)
    assert.equal(rows.sortWifi([]).length, 0)
    assert.equal(rows.sortWifi(null).length, 0)
})

test("Bluetooth rows separate pair, connect, cancel and pending", () => {
    assert.equal(rows.bluetoothAction({state: 0}), "pair")
    assert.equal(rows.bluetoothAction({state: 0, paired: true}), "connect")
    assert.equal(rows.bluetoothAction({state: 0, bonded: true}), "connect")
    assert.equal(rows.bluetoothAction({state: 1}), "disconnect")
    assert.equal(rows.bluetoothAction({connected: true}), "disconnect")
    assert.equal(rows.bluetoothAction({state: 3, paired: true}), "pending")
    assert.equal(rows.bluetoothAction({state: 2, connected: true}), "pending")
    assert.equal(rows.bluetoothAction({pairing: true}), "pairing")
    assert.equal(rows.bluetoothAction({blocked: true}), "blocked")
    assert.equal(rows.bluetoothAction(null), "blocked")
    const input = [
        {name: "Fone", paired: true, connected: false},
        {name: "Mouse", paired: false, connected: false},
        {name: "Teclado", paired: true, connected: true}
    ]
    assert.deepEqual(Array.from(rows.sortBluetooth(input)).map(row => row.name), ["Teclado", "Fone", "Mouse"])
    assert.deepEqual(input.map(row => row.name), ["Fone", "Mouse", "Teclado"])
})

test("Bluetooth glyphs and display names degrade honestly", () => {
    assert.equal(rows.deviceGlyph("audio-card"), "headphones")
    assert.equal(rows.deviceGlyph("audio-headset"), "headphones")
    assert.equal(rows.deviceGlyph("audio-speakers"), "volume_up")
    assert.equal(rows.deviceGlyph("input-keyboard"), "keyboard")
    assert.equal(rows.deviceGlyph("input-mouse"), "mouse")
    assert.equal(rows.deviceGlyph("input-gaming"), "games")
    assert.equal(rows.deviceGlyph("phone"), "bluetooth")
    assert.equal(rows.deviceGlyph(undefined), "bluetooth")
    assert.equal(rows.firstText("", "  ", "Áudio"), "Áudio")
    assert.equal(rows.firstText(null, undefined, 42), "")
    assert.equal(rows.firstText("  Fone  ", "Outro"), "Fone")
})
