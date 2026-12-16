"""Shared inert tray item, only registered by the two private compositor tests."""
import gi
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import Gio, GLib, GdkPixbuf


def attach(directory, icon_path, *, menu_only=False):
    bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
    item = "org.kde.StatusNotifierItem"
    watcher = "org.kde.StatusNotifierWatcher"
    tray = "/StatusNotifierItem"
    dbusmenu = "com.canonical.dbusmenu"
    icon = GdkPixbuf.Pixbuf.new_from_file_at_scale(str(icon_path), 32, 32, True)
    logo = icon.save_to_bufferv("png", [], [])[1]
    rgba = icon.get_pixels()
    argb = b"".join(rgba[i+3:i+4] + rgba[i:i+3] for i in range(0, len(rgba), 4))
    values = {
        "Id": ("s", "ananta-fixture"), "Title": ("s", "Amostra"),
        "Category": ("s", "ApplicationStatus"), "Status": ("s", "Active"),
        "IconName": ("s", ""), "ItemIsMenu": ("b", menu_only), "Menu": ("o", "/Menu"),
        "IconPixmap": ("a(iiay)", [(32, 32, argb)]),
    }
    menu_values = {"Version": ("u", 4), "TextDirection": ("s", "ltr"),
                   "Status": ("s", "normal"), "IconThemePath": ("as", [])}
    methods = {
        "GetLayout": (["i", "i", "as"], ["u", "(ia{sv}av)"]),
        "GetGroupProperties": (["ai", "as"], ["a(ia{sv})"]),
        "AboutToShow": (["i"], ["b"]), "Event": (["i", "s", "v", "u"], []),
        "AboutToShowGroup": (["ai"], ["ai", "ai"]),
        "EventGroup": (["a(isvu)"], ["ai"]),
    }


    def register(path, interface, properties, functions, handler):
        xml = '<node><interface name="' + interface + '">'
        for name, (signature, _) in properties.items():
            xml += f'<property name="{name}" type="{signature}" access="read"/>'
        for name, (args, results) in functions.items():
            xml += f'<method name="{name}">'
            for direction, fields in (("in", args), ("out", results)):
                for signature in fields:
                    xml += f'<arg direction="{direction}" type="{signature}"/>'
            xml += '</method>'
        meta = Gio.DBusNodeInfo.new_for_xml(xml + '</interface></node>')

        def read(connection, sender, obj, iface, name):
            return GLib.Variant(*properties[name])

        def call(connection, sender, obj, iface, name, arguments, request):
            result = handler(name, arguments.unpack())
            request.return_value(GLib.Variant("(" + "".join(functions[name][1]) + ")", result))

        bus.register_object(path, meta.interfaces[0], call, read, None)


    def record(event):
        with (directory / "service-events").open("a") as stream:
            print(event, file=stream)


    def activate(name, args):
        record(name)
        return ()


    def menu(name, args):
        record(name)
        def row(index, label, **extra):
            props = {"label": GLib.Variant("s", label)}
            props.update({k: GLib.Variant(*v) for k, v in extra.items()})
            return index, props

        rows = [row(1, "Abrir amostra", **{"icon-data": ("ay", logo)}),
                row(2, "Preferências"), row(3, "", type=("s", "separator")),
                row(4, "Mostrar avisos", **{"toggle-type": ("s", "checkmark"), "toggle-state": ("i", 1)}),
                row(5, "Sincronizar agora", enabled=("b", False)),
                row(6, "Perfis", **{"children-display": ("s", "submenu")}),
                row(7, "", type=("s", "separator")), row(8, "Sair da amostra")]
        profiles = [row(i + 100, f"Perfil {i+1}", **{"toggle-type": ("s", "radio"),
                        "toggle-state": ("i", int(i == 0))}) for i in range(36)]
        if name == "GetLayout":
            parent, depth, _ = args
            record(f"layout-{parent}-{depth}")
            def subtree(index, props, levels):
                children = rows if index == 0 else profiles if index == 6 else []
                return index, props, [GLib.Variant("(ia{sv}av)", subtree(i, values, levels-1))
                                      for i, values in children if levels]
            return (1, subtree(parent, {"children-display": GLib.Variant("s", "submenu")}, depth))
        if name == "GetGroupProperties":
            return ([item for item in rows + profiles if item[0] in args[0]],)
        if name == "AboutToShow":
            return (False,)
        if name == "AboutToShowGroup":
            return ([], [])
        if name in ("Event", "EventGroup"):
            for event in [args] if name == "Event" else args[0]:
                if event[1] == "clicked":
                    record("click-" + str(event[0]))
        return ([],) if name == "EventGroup" else ()


    def subscribe(connection, name, owner):
        connection.call(owner, "/StatusNotifierWatcher", watcher, "RegisterStatusNotifierItem",
                        GLib.Variant("(s)", (tray,)), None, Gio.DBusCallFlags.NO_AUTO_START,
                        1200, None, None, None)


    register(tray, item, values, {"Activate": (["i", "i"], []), "SecondaryActivate": (["i", "i"], []),
                                 "Scroll": (["i", "s"], [])}, activate)
    register("/Menu", dbusmenu, menu_values, methods, menu)
    Gio.bus_watch_name_on_connection(bus, watcher, Gio.BusNameWatcherFlags.NONE, subscribe, None)
    return bus, register, record
