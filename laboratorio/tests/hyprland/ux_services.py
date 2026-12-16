"""Inert SNI, DBusMenu and power services on the disposable guest bus."""
import os
from pathlib import Path

ROOT = Path("/tmp/mafu-g")
if (Path(__file__).resolve() != Path("/opt/ananta/ux_services.py")
        or Path.cwd() != ROOT or os.environ.get("ANANTA_GUEST") != "1"
        or os.environ.get("XDG_RUNTIME_DIR") != str(ROOT)
        or not os.environ.get("DBUS_SESSION_BUS_ADDRESS", "").startswith("unix:path=/tmp/mafu-g/")
        or any(Path(p).exists() for p in ("/run/user", "/home", "/dev/input"))):
    raise SystemExit("private guest only")

import runpy
from gi.repository import Gio, GLib

attach = runpy.run_path("/opt/ananta/tray_sample.py")["attach"]
bus, register, record = attach(ROOT, Path("/opt/ananta/laboratorio/icons/ananta.png"))
manager = "org.freedesktop.login1.Manager"


def power(name, args):
    record(name)
    if name.startswith("Can"):
        # A malformed answer for one capability must not disable the others.
        return ("unknown" if name == "CanHibernate" else "yes",)
    assert args == (True,)
    return ()


actions = ("PowerOff", "Reboot", "Hibernate", "Suspend")
register("/org/freedesktop/login1", manager, {},
         {"Can" + key: ([], ["s"]) for key in actions} | {key: (["b"], []) for key in actions}, power)
Gio.bus_own_name_on_connection(bus, "org.freedesktop.login1", Gio.BusNameOwnerFlags.NONE, None, None)
GLib.MainLoop().run()
