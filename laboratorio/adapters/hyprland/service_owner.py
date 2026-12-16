"""One explicit bus-name check. Never contact the provider or activate it."""
import os
from pathlib import Path
import re
import stat
import subprocess
import sys

_HERE = Path(__file__).resolve().parent
_LAB = _HERE.parents[1]
for _p in (str(_HERE), str(_LAB)):
    if _p not in sys.path:
        sys.path.insert(0, _p)
import binaries
from workspace import main


NAMES={"notices":"org.freedesktop.Notifications","clipboard":"org.kde.klipper",
       "capture":"org.freedesktop.portal.Desktop","region":"org.freedesktop.portal.Desktop"}


def valid(kind):
    return isinstance(kind,str) and kind in NAMES


def query(kind,env,run=subprocess.run):
    if not valid(kind) or env.get("ANANTA_SESSION_ROLE")!="lab":
        return "unknown"
    runtime=Path(env.get("XDG_RUNTIME_DIR",""))
    path=runtime/"bus"
    address="unix:path="+str(path)
    if (not runtime.is_relative_to("/tmp") or not re.fullmatch(r"/[a-zA-Z0-9._/-]+",str(path)) or
            env.get("DBUS_SESSION_BUS_ADDRESS")!=address):
        return "unknown"
    try:
        folder=runtime.lstat()
        before=path.lstat()
        if (folder.st_uid!=os.getuid() or before.st_uid!=os.getuid() or path.resolve()!=path or
                stat.S_IMODE(folder.st_mode)!=0o700 or not stat.S_ISSOCK(before.st_mode)):
            return "unknown"
        # Do not use --user, list services or call any application. A name
        # owner is not a promise of clipboard history or screenshot support.
        busctl_bin=binaries.resolve("busctl")
        trusted_path=binaries.trusted_path()
        if not busctl_bin or not trusted_path:
            return "unknown"
        args=[busctl_bin,"--address="+address,"--auto-start=no",
              "--allow-interactive-authorization=no","--no-pager","--timeout=600ms",
              "call","org.freedesktop.DBus","/org/freedesktop/DBus","org.freedesktop.DBus",
              "NameHasOwner","s",NAMES[kind]]
        response=run(args,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                     timeout=.85,env={"PATH":trusted_path,"HOME":"/nonexistent","LC_ALL":"C"})
        if (response.returncode or not os.path.samestat(folder,runtime.lstat()) or
                not os.path.samestat(before,path.lstat())):
            return "unknown"
        return {b"b true":"external",b"b false":"absent"}.get(response.stdout.strip(),"unknown")
    except (OSError,RuntimeError,subprocess.TimeoutExpired):
        return "unknown"


def report(peer,kind):
    state=query(kind,os.environ)
    if not all(os.path.samestat(info,p.lstat()) for p,info in peer.peers.items()):
        return False
    print(state)
    return True


if __name__=="__main__":
    # Status for the private lab only; no actual attached session is probed.
    if os.environ.get("ANANTA_SESSION_ROLE")!="lab":
        sys.exit(1)
    main(valid,report)
