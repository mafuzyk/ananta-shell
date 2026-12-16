"""Synthetic session-only login1 on an isolated bus. Never authenticates."""
import os
from pathlib import Path

if (Path(__file__).resolve()!=Path("/opt/ananta/login1.py") or
        os.environ.get("XDG_RUNTIME_DIR")!="/tmp/mafu-g" or
        any(Path(p).exists() for p in ("/home","/run/user","/dev/input","/run/dbus")) or
        not os.environ.get("DBUS_SESSION_BUS_ADDRESS","").startswith("unix:path=/tmp/mafu-g/")):
    raise SystemExit("private login fixture only")

from gi.repository import Gio, GLib

service="org.freedesktop.login1"
path="/org/freedesktop/login1"
session=path+"/session/c999"
bus=Gio.bus_get_sync(Gio.BusType.SESSION,None)
info=Gio.DBusNodeInfo.new_for_xml("""
<node>
 <interface name="org.freedesktop.login1.Manager">
  <method name="GetSession"><arg direction="in" type="s"/><arg direction="out" type="o"/></method>
  <method name="GetSessionByPID"><arg direction="in" type="u"/><arg direction="out" type="o"/></method>
  <method name="LockSession"><arg direction="in" type="s"/></method>
  <signal name="PrepareForSleep"><arg type="b"/></signal>
  <method name="Inhibit">
   <arg direction="in" type="s"/><arg direction="in" type="s"/>
   <arg direction="in" type="s"/><arg direction="in" type="s"/>
   <arg direction="out" type="h"/>
  </method>
  <method name="SimulateSleep"><arg direction="in" type="b"/></method>
  <method name="Held"><arg direction="out" type="b"/></method>
 </interface>
 <interface name="org.freedesktop.login1.Session">
  <signal name="Lock"/>
  <method name="Lock"/>
  <property name="Id" type="s" access="read"/>
  <property name="Active" type="b" access="read"/>
  <property name="LockedHint" type="b" access="read"/>
  <property name="Remote" type="b" access="read"/>
  <property name="Type" type="s" access="read"/>
  <property name="User" type="(uo)" access="read"/>
 </interface>
</node>""")
descriptor=None
def call(connection,sender,obj,iface,name,arguments,invocation):
    global descriptor
    if name in ("GetSession","GetSessionByPID"):
        invocation.return_value(GLib.Variant("(o)",(session,)))
    elif name=="Inhibit" and arguments.unpack()[::3]==("sleep","delay"):
        if descriptor is not None:
            os.close(descriptor)
        descriptor,other=os.pipe2(os.O_CLOEXEC|os.O_NONBLOCK)
        fds=Gio.UnixFDList.new()
        index=fds.append(other)
        os.close(other)
        invocation.return_value_with_unix_fd_list(GLib.Variant("(h)",(index,)),fds)
    elif name=="Held":
        held=False
        if descriptor is not None:
            try: os.read(descriptor,1)
            except BlockingIOError: held=True
        invocation.return_value(GLib.Variant("(b)",(held,)))
    elif name=="SimulateSleep":
        bus.emit_signal(None,path,service+".Manager","PrepareForSleep",arguments)
        invocation.return_value(None)
    elif name in ("LockSession","Lock"):
        bus.emit_signal(None,session,service+".Session","Lock",None)
        invocation.return_value(None)
    else:
        invocation.return_dbus_error("org.freedesktop.DBus.Error.UnknownMethod","Unknown")

def read(connection,sender,obj,iface,name):
    signature,value={
        "Active":("b",True), "Id":("s","c999"), "LockedHint":("b",False),
        "Remote":("b",False),"User":("(uo)",(os.getuid(),path+"/user/sample")),
        "Type":("s","wayland")}[name]
    return GLib.Variant(signature,value)

for obj,interface in zip((path,session),info.interfaces):
    bus.register_object(obj,interface,call,read,None)
Gio.bus_own_name_on_connection(bus,service,Gio.BusNameOwnerFlags.NONE,None,None)
# A single, inert tray client follows the watcher across both handoffs.
# Register by object path, just like an app without its own well-known name.
sni = "org.kde.StatusNotifierItem"
watcher = "org.kde.StatusNotifierWatcher"
tray = "/StatusNotifierItem"
values = {
    "Id":("s","ananta-fixture"), "Title":("s","Amostra"),
    "Category":("s","ApplicationStatus"), "Status":("s","Active"),
    "IconName":("s",""), "ItemIsMenu":("b",False),
    "IconPixmap":("a(iiay)",[(16,16,bytes([255,166,217,241])*256)])
}
sni_meta=Gio.DBusNodeInfo.new_for_xml(
    '<node><interface name="'+sni+'">'+
    ''.join('<property name="'+k+'" type="'+v[0]+'" access="read"/>' for k,v in values.items())+
    '</interface></node>')
def prop(connection,sender,obj,iface,name):
    return GLib.Variant(*values[name])
def subscribe(connection,name,owner):
    connection.call(owner,"/StatusNotifierWatcher",watcher,"RegisterStatusNotifierItem",
                    GLib.Variant("(s)",(tray,)),None,Gio.DBusCallFlags.NO_AUTO_START,1200,None,None,None)
bus.register_object(tray,sni_meta.interfaces[0],None,prop,None)
Gio.bus_watch_name_on_connection(bus,watcher,Gio.BusNameWatcherFlags.NONE,subscribe,None)

GLib.MainLoop().run()
