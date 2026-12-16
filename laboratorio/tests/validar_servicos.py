"""Qt software controls against absent services. Never mount lock/PAM or Wayland."""
import os
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

from portable_fixture import private_env

LAB=Path(__file__).resolve().parents[1]


def run(welcome=False):
    if (os.getuid()==0 or os.getenv("ANANTA_HYPRLAND_OFFSCREEN")!="1" or
            any(Path(p).exists() for p in ("/dev/dri","/dev/input","/dev/kfd","/dev/fb0"))):
        raise RuntimeError("Require a private offscreen service with PrivateDevices=yes")
    with tempfile.TemporaryDirectory(prefix="validar-jay-",dir="/tmp") as name:
        root=Path(name)
        env=private_env(root)
        env["QT_QUICK_CONTROLS_STYLE"]="Basic"
        app=root/"controls"
        app.mkdir(mode=0o700)
        # Compile production components by URL only; never instantiate their
        # entry point, identity probe, lock, or the Wayland compositor.
        for pattern in ("*.qml","*.js","tuning.json","adapters/*/*.qml","adapters/*/*.js"):
            for source in LAB.glob(pattern):
                if source.name=="shell.qml":
                    continue  # PanelWindow needs a Wayland backend, unavailable offscreen.
                dest=app/source.relative_to(LAB)
                dest.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
                shutil.copyfile(source,dest)
        if welcome:
            for file in ("paisagem/entardecer.webp","paisagem/cerejeira.webp","icons/ananta-symbolic.svg"):
                target=app/file
                target.parent.mkdir(mode=0o700,exist_ok=True)
                shutil.copyfile(LAB/file,target)
            source=(LAB/"tests/WelcomeProbe.qml").read_text()
            for backend,key in (("jay.json","__JAY_FIELDS__"),("adapters/hyprland/settings.json","__HYPR_FIELDS__")):
                groups=json.loads((LAB/backend).read_text())["groups"]
                keys=[{"id":f["id"],"kind":"key"} for g in groups for f in g["fields"] if f["kind"]=="key"]
                source=source.replace(key,json.dumps(keys))
            (app/"shell.qml").write_text(source)
        else:
            shutil.copyfile(LAB/"tests/ServicePanels.qml",app/"shell.qml")
        try:
            result=subprocess.run(["/usr/bin/qs","-n","-p",str(app)],env=env,cwd=root,timeout=8,
                                  stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
        except subprocess.TimeoutExpired as exc:
            raise RuntimeError((exc.output or b"").decode(errors="replace")[-2600:]) from exc
        log=result.stdout.decode(errors="replace")
        if result.returncode or ("INTRO_OK" if welcome else "SERVICES_OK 5x2") not in log or any(p in log for p in
                ("TypeError", "ReferenceError", "Unable to assign", "Cannot assign",
                 "Binding loop", "SERVICE_FAILURE","Failed to load configuration")):
            raise RuntimeError(log[-3000:])
        if welcome:
            print("[ok] Boas-vindas, botões reais PT/EN: Jay, Hyprland, ausente e falha sem atalho inventado.")
            return
        print("[ok] Qt software: serviços ausentes, controle de prévia ≠ ação de proteger, 5 skins × pt-BR/en; sem PAM, dispositivos ou compositor.")


if __name__=="__main__":
    run()
    run(welcome=True)
