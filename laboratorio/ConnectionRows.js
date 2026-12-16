// Pure data helpers for ConnectionPicker.qml. No Qt imports, no side effects:
// the panel owns every hardware call. States follow Quickshell's qmltypes order
// (ConnectionState: Unknown, Connecting, Connected, Disconnecting, Disconnected;
// BluetoothDeviceState: Disconnected, Connected, Disconnecting, Connecting).

var WIFI_CONNECTING = 1;
var WIFI_CONNECTED = 2;
var WIFI_DISCONNECTING = 3;
var BLUETOOTH_DISCONNECTED = 0;
var BLUETOOTH_CONNECTED = 1;
var BLUETOOTH_DISCONNECTING = 2;
var BLUETOOTH_CONNECTING = 3;

// Newer Quickshell builds expose signal strength and battery either as 0..1
// or 0..100. Normalize both, but keep an unknown value distinguishable.
function ratio(value) {
    if (typeof value !== "number" || !isFinite(value) || value < 0) return -1;
    return Math.max(0, Math.min(1, value > 1 ? value / 100 : value));
}

function percent(value) {
    var level = ratio(value);
    return level < 0 ? -1 : Math.round(level * 100);
}

function percentText(value) {
    var level = percent(value);
    return level < 0 ? "" : level + "%";
}

function bars(value) {
    var level = ratio(value);
    if (level < 0) return 0;
    if (level >= .75) return 4;
    if (level >= .5) return 3;
    if (level >= .25) return 2;
    return level > 0 ? 1 : 0;
}

function securityLabel(type) {
    switch (Number(type)) {
    case 0: return "WPA3 Suite-B";
    case 1: return "WPA3";
    case 2: return "WPA2 Enterprise";
    case 3: return "WPA2";
    case 4: return "WPA Enterprise";
    case 5: return "WPA";
    case 6:
    case 7: return "WEP";
    case 8: return "LEAP";
    case 9: return "Aberta (OWE)";
    case 10: return "Aberta";
    default: return "";
    }
}

// Open and OWE networks need no saved secret, so connect() can request them
// safely. Saved profiles may ask NetworkManager for stored secrets; this panel
// never collects or writes a password itself. 9 and 10 are WifiSecurityType.Owe
// and WifiSecurityType.Open in Quickshell's qmltypes order.
function wifiAction(item) {
    if (!item) return "blocked";
    if (item.stateChanging) return "pending";
    if (item.state === WIFI_CONNECTING || item.state === WIFI_DISCONNECTING) return "pending";
    if (item.connected || item.state === WIFI_CONNECTED) return "disconnect";
    if (item.known || item.security === 9 || item.security === 10) return "connect";
    return "secrets";
}

function wifiFailure(reason) {
    switch (Number(reason)) {
    case 1: return "Falta a senha desta rede.";
    case 2: return "O sistema desconectou esta rede.";
    case 3: return "Não foi possível conectar.";
    case 4: return "A autenticação demorou demais.";
    case 5: return "A rede saiu do alcance.";
    default: return "A conexão falhou.";
    }
}

function bluetoothAction(item) {
    if (!item) return "blocked";
    if (item.blocked) return "blocked";
    if (item.pairing) return "pairing";
    if (item.state === BLUETOOTH_CONNECTING || item.state === BLUETOOTH_DISCONNECTING) return "pending";
    if (item.connected || item.state === BLUETOOTH_CONNECTED) return "disconnect";
    if (item.paired || item.bonded) return "connect";
    return "pair";
}

function compareText(left, right) {
    var a = String(left || "").toLowerCase();
    var b = String(right || "").toLowerCase();
    return a < b ? -1 : a > b ? 1 : 0;
}

// Signal strength changes constantly, so callers keep it out of the sort key.
// Only connected and saved profiles move; otherwise the order stays readable.
function sortWifi(items) {
    return (items || []).slice().sort(function(a, b) {
        return (b.connected ? 1 : 0) - (a.connected ? 1 : 0) ||
            (b.known ? 1 : 0) - (a.known ? 1 : 0) ||
            compareText(a.name, b.name);
    });
}

function sortBluetooth(items) {
    return (items || []).slice().sort(function(a, b) {
        return (b.connected ? 1 : 0) - (a.connected ? 1 : 0) ||
            (b.paired ? 1 : 0) - (a.paired ? 1 : 0) ||
            compareText(a.name, b.name);
    });
}

// BlueZ icon names arrive from the remote device; unknown values fall back to
// the generic Bluetooth glyph rather than inventing a category.
function deviceGlyph(icon) {
    var value = String(icon || "").toLowerCase();
    if (value.indexOf("head") >= 0 || value.indexOf("audio-card") >= 0) return "headphones";
    if (value.indexOf("speaker") >= 0) return "volume_up";
    if (value.indexOf("keyboard") >= 0) return "keyboard";
    if (value.indexOf("mouse") >= 0 || value.indexOf("pointing") >= 0) return "mouse";
    if (value.indexOf("gam") >= 0 || value.indexOf("joystick") >= 0) return "games";
    return "bluetooth";
}

function firstText() {
    for (var i = 0; i < arguments.length; i++) {
        var value = arguments[i];
        if (typeof value === "string" && value.trim()) return value.trim();
    }
    return "";
}
