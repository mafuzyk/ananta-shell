"""No normal bus, no apps, no clipboard, no notification ownership or screenshot."""
from pathlib import Path
import os
import shutil
import subprocess
import sys
import tempfile
import time

from portable_fixture import private_binaries, private_env

LAB=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(LAB/"adapters/hyprland"))
import service_owner
from service_owner import query

FAKE="""
from pathlib import Path
import json,sys,os
payload=json.loads(sys.stdin.readline())
kind=payload["target"]
assert payload=={"target":kind,"stamp":"a"*64}
assert kind in ("notices","clipboard","capture","region")
path=Path(os.environ["XDG_RUNTIME_DIR"])/"calls"
with path.open("a") as out:
    out.write(kind+"\\n")
count=path.read_text().splitlines().count(kind)
print(["external","absent","absent","bogus"][(count-1)%4])
"""


def private_bus(root,env):
    """Check negative answers on a new bus with no activatable services or names."""
    env.update(ANANTA_SESSION_ROLE="lab",DBUS_SESSION_BUS_ADDRESS="unix:path="+str(root/"runtime/bus"))
    config=root/"bus.conf"
    config.write_text("""<busconfig><type>session</type>
    <listen>"""+env["DBUS_SESSION_BUS_ADDRESS"]+"""</listen>
    <auth>EXTERNAL</auth>
    <policy context="default">
        <allow user="*"/>
        <deny own="*"/>
        <allow send_destination="org.freedesktop.DBus" send_interface="org.freedesktop.DBus" send_member="Hello"/>
        <allow send_destination="org.freedesktop.DBus" send_interface="org.freedesktop.DBus" send_member="NameHasOwner"/>
        <allow receive_sender="org.freedesktop.DBus"/>
    </policy></busconfig>""")
    daemon=subprocess.Popen(["/usr/bin/dbus-daemon","--config-file="+str(config),"--nofork",
                             "--nopidfile","--nosyslog"],cwd=root,env=env,stdin=subprocess.DEVNULL,
                            stderr=subprocess.PIPE,stdout=subprocess.DEVNULL)
    try:
        end=time.monotonic()+1.5
        while not (root/"runtime/bus").is_socket() and daemon.poll() is None and time.monotonic()<end:
            time.sleep(.01)
        if daemon.poll() is not None:
            raise RuntimeError("private bus failed: "+daemon.stderr.read(220).decode(errors="replace"))
        for kind in ("notices","clipboard","capture","region"):
            if query(kind,env)!="absent":
                raise RuntimeError("incorrect ownership on private bus: "+kind)
    finally:
        if daemon.poll() is None:
            daemon.terminate()
            daemon.wait(timeout=2)
        daemon.stderr.close()
    if query("notices",env)!="unknown":
        raise RuntimeError("missing bus is not an empty bus")
    print("[ok] NameHasOwner em barramento privado sem apps: 4 ausentes, barramento retirado ≠ ausência.")


def run():
    if (os.getuid()==0 or os.getenv("ANANTA_HYPRLAND_OFFSCREEN")!="1" or
            any(Path(p).exists() for p in ("/dev/dri","/dev/input","/dev/kfd","/dev/fb0"))):
        raise RuntimeError("Require isolated software-only service")
    with tempfile.TemporaryDirectory(prefix="validar-jay-",dir="/tmp") as directory:
        root=Path(directory)
        env=private_env(root)
        with private_binaries(service_owner.binaries, ("busctl",)):
            private_bus(root,dict(env))
        env["QT_QUICK_CONTROLS_STYLE"]="Basic"
        app=root/"ui"
        helper=app/"adapters/hyprland/service_owner.py"
        helper.parent.mkdir(mode=0o700,parents=True)
        helper.write_text(FAKE)
        for pattern in ("*.qml","*.js","tuning.json"):
            for path in LAB.glob(pattern):
                if path.name!="shell.qml":
                    shutil.copyfile(path,app/path.name)
        shutil.copyfile(LAB/"tests/ProviderProbe.qml",app/"shell.qml")
        try:
            child=subprocess.run(["/usr/bin/qs","-n","-p",str(app)],env=env,cwd=root,timeout=11,
                    stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
        except subprocess.TimeoutExpired as exc:
            raise RuntimeError((exc.output or b"").decode(errors="replace")[-2400:]) from exc
        log=child.stdout.decode(errors="replace")
        if child.returncode or "PROVIDERS_OK" not in log or any(w in log for w in (
                "PROVIDER_FAILURE","TypeError","ReferenceError","Binding loop","Unable to assign",
                "Cannot assign","Failed to load configuration","is not a function")):
            raise RuntimeError(log[-2500:])
        calls=(root/"runtime/calls").read_text().splitlines()
        expected=[k for k in ("notices","clipboard","capture","region") for _ in range(4)]
        if calls not in (expected,expected+["clipboard"]):
            raise RuntimeError("unexpected probe count")
        print("[ok] Serviços: 40 combinações Qt 1080p, teclado, ocupação de tecla, 16 respostas sintéticas e retirada.")


if __name__=="__main__":
    run()
