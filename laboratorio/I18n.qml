pragma Singleton

import QtQuick
import Quickshell
import "Translations.js" as Catalog

// The shell owns persistence. Bindings read code at display time, never on write.
Singleton {
    property string language: "pt-BR"
    readonly property string code: Catalog.normalize(language)
    readonly property var locale: Qt.locale(code === "en" ? "en_US" : "pt_BR")
    // The calendar grid always starts on Monday.
    readonly property var weekdays: [1,2,3,4,5,6,0].map(day => locale.dayName(day, Locale.NarrowFormat).toUpperCase())

    // Qt tooltips use AutoText. Keep device names and user labels literal.
    function tooltip(value:string):string {
        if (!value.includes("<")) return value
        return "<span>"+value.replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;")+"</span>"
    }

    function t(source, args) {
        return Catalog.translate(code, source, args)
    }
    function isAlias(source, name) {
        return Catalog.isAlias(source, name)
    }
    function option(field, label) {
        return Catalog.option(code, field, label)
    }
    function n(count, one, other) {
        return Catalog.plural(code, count, one, other)
    }
    function number(value, digits) {
        const precision = digits === undefined ? (String(value).split(".")[1] || "").length : digits
        return Number(value).toLocaleString(locale, "f", precision)
    }
    function message(source) {
        return Catalog.message(code, source)
    }
}
