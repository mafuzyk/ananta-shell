#!/usr/bin/python3
"""One local test entry, never a login launcher. No compositor commands on the host."""
import argparse
import fcntl
import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tempfile
import time

HERE=Path(__file__).resolve()
LAB=HERE.parent/"laboratorio"
sys.path.insert(0, str(LAB))
from dependencies import COMPOSITOR_BIN
import guest_matrix

MODES={"icons":(224,48),"updates":(224,48),"hyprland":(288,48),"hyprland-real":(1024,128),"hyprland-daily":(896,128),"hyprland-delta":(832,128),"hyprland-video":(768,112),"contrato":(256,48),"interface":(224,48),"mesa":(192,48),"busca":(224,48),"widgets":(224,48)}
MODES["lancador"]=(224,48)
MODES["gravacao"]=(160,48)
MODES["wallpaper"]=(224,48)
MODES["clipboard"]=(224,48)
UI=("icons","updates","interface","mesa","busca","lancador","widgets","gravacao","wallpaper","clipboard")
MODES["hyprland-ux"]=(768,128)
STOCK=("hyprland-real","hyprland-daily","hyprland-delta","hyprland-video","hyprland-ux")
PY="/usr/bin/python3"


def check_host_usr(names=()):
    # PrivateDevices runs inside a user namespace. Inspect real ownership
    # while the host uid map still includes root, before starting that unit.
    if names:
        fixture=runpy.run_path(str(LAB/"tests/portable_fixture.py"))
        fixture["host_binaries_guard"](names)
    else:
        runpy.run_path(str(LAB/"tests/validar_hyprland.py"))["host_usr_guard"]()


def safety(reserve=0):
    mem=int(Path("/proc/meminfo").read_text().split("MemAvailable:")[1].split()[0])//1024
    psi=max(float(row.split()[1][6:]) for row in Path("/proc/pressure/memory").read_text().splitlines())
    if mem<6144+reserve or psi>.10:
        raise SystemExit(f"Teste suspenso: {mem} MiB disponíveis, PSI {psi:.2f}%.")
    return mem


def commands(mode, *, pure=False):
    if mode=="contrato":
        py = sys.executable if pure else PY
        node = (shutil.which("node") or "/usr/bin/node") if pure else "/usr/bin/node"
        yield [py,"-B","-m","unittest","test_session_identity","test_hyprland_lab","test_hyprland_settings","test_hyprland_motion","test_hyprland_fields","test_keyboard_state","test_hyprland_workspace","test_hyprland_focus","test_hyprland_services","test_visual_undo","test_shell_profile",
                "test_session","test_readme_contract","test_utilities","test_capture_edit","test_clipboard","test_clip_session","test_calendar_events","test_screen_record","test_launcher_files","test_session_sound","test_power_actions","test_screenshot_formats","test_palette_export","test_share_code","test_updates","test_guest_matrix","test_shell_update","test_icon_themes","test_forge_activity","test_local_video",
               "test_screenshot_freeze","test_daily_session","test_daily_install","test_display_light","test_binaries","test_hypr_guest_binaries","test_portable_fixture",
               "test_portable_config","test_portable_identity","test_portable_packages","test_portable_session","test_wayland_settings",
               "test_niri_settings","test_mangowc_settings","test_labwc_settings","test_performance_metrics","test_measure_performance","test_service_recovery",
               "test_end4_presets","test_gallery","test_dependencies","test_user_install","test_session_services","test_installer","test_installer_terminal","test_installer_matrix","test_export_preview","test_ananta_state","test_kde_theme_sync","test_default_apps","test_desktop_launch"]
        yield [node,"--jitless","--max-old-space-size=48","--test","--test-concurrency=1",
               *map(str,sorted((LAB/"tests").glob("test_*.mjs")))]
    elif mode in STOCK:
        yield [PY,"-ISB","tests/validar_hyprland.py"]
    elif mode=="icons":
        yield [PY,"-B","-m","unittest","test_icon_themes","test_shell_profile"]
        yield ["/usr/bin/node","--jitless","--max-old-space-size=48","--test","--test-isolation=none",
               "--test-concurrency=1","tests/test_tuning.mjs"]
        yield [PY,"-B","tests/validar_paineis.py"]
    elif mode=="updates":
        yield [PY,"-B","-m","unittest","test_updates","test_shell_update","test_shell_profile"]
        yield ["/usr/bin/node","--jitless","--max-old-space-size=48","--test","--test-isolation=none",
               "--test-concurrency=1","tests/test_update_rows.mjs"]
        yield [PY,"-B","tests/validar_paineis.py"]
    elif mode in ("mesa","busca","lancador","widgets","gravacao","wallpaper","clipboard"):
        yield [PY,"-B","tests/validar_paineis.py"]
    elif mode=="interface":
        yield [PY,"-B","tests/validar_paineis.py"]
        yield [PY,"-B","tests/validar_servicos.py"]
    elif mode=="hyprland":
        yield [PY,"-B","tests/test_hyprland_qml.py"]
        yield [PY,"-B","tests/validar_observador.py"]
        yield [PY,"-B","tests/validar_servicos.py"]
        yield [PY,"-B","tests/validar_provedores.py"]
        yield [PY,"-B","tests/validar_areas.py"]
        yield [PY,"-B","tests/validar_janelas.py"]


def run_pure():
    env = dict(os.environ, PYTHONPATH="tests", PYTHONDONTWRITEBYTECODE="1",
               LC_ALL="C.UTF-8", LANG="C.UTF-8")
    for command in commands("contrato", pure=True):
        result = subprocess.run(command, cwd=LAB, env=env, stdin=subprocess.DEVNULL)
        if result.returncode:
            raise SystemExit(result.returncode)


def group_memory(group):
    # Only this private cgroup. Do not inspect command lines, files or the host session.
    sizes=[]
    for name in (group/"cgroup.procs").read_text().split():
        try:
            raw=(Path("/proc")/name/"status").read_text()
            status=dict(line.split(":",1) for line in raw.splitlines() if ":" in line)
            sizes.append((int(status["RssAnon"].split()[0])//1024,status["Name"].strip()))
        except (OSError,ValueError,KeyError,IndexError):
            continue
    return " ".join(f"{app}={size}" for size,app in sorted(sizes,reverse=True)[:4])


def worker(mode,render,shots):
    cap,tasks=MODES[mode]
    group=Path("/sys/fs/cgroup")/Path("/proc/self/cgroup").read_text().strip().split("::",1)[1].lstrip("/")
    quota,period=map(int,(group/"cpu.max").read_text().split())
    if (not group.name.startswith("ananta-test-") or quota>period
            or int((group/"memory.max").read_text())!=cap*1024**2
            or int((group/"memory.swap.max").read_text())!=0
            or int((group/"pids.max").read_text())!=tasks):
        raise SystemExit("Limites de isolamento não confirmados.")
    low=safety(cap)
    failure=0
    next_usage=cap*7//10
    with tempfile.TemporaryDirectory(dir="/tmp",prefix="ananta-private-") as tmp:
        env=dict(PATH="/usr/bin:/bin",HOME=tmp,XDG_RUNTIME_DIR=tmp,XDG_DATA_HOME=tmp,XDG_CACHE_HOME=tmp,
                 XDG_STATE_HOME=tmp,XDG_CONFIG_HOME=tmp,TMPDIR=tmp,MAFU_NESTED="1",
                 LC_ALL="C.UTF-8",LANG="C.UTF-8",PYTHONPATH="tests",PYTHONDONTWRITEBYTECODE="1",
                 LP_NUM_THREADS="1",OMP_NUM_THREADS="1",OPENBLAS_NUM_THREADS="1",MAKEFLAGS="-j1")
        if mode in ("hyprland",*UI):
            env["ANANTA_HYPRLAND_OFFSCREEN"]="1"
            if mode in UI and shots: env["ANANTA_UI_SHOTS"]=shots
            if mode=="icons": env["ANANTA_ICONS_TEST"]="1"
            if mode=="updates": env["ANANTA_UPDATES_TEST"]="1"
            if mode=="mesa": env["ANANTA_DESKTOP_TEST"]="1"
            if mode=="busca": env["ANANTA_SEARCH_TEST"]="1"
            if mode=="lancador": env["ANANTA_LAUNCHER_TEST"]="1"
            if mode=="gravacao": env["ANANTA_WRITES_TEST"]="1"
            if mode=="widgets": env["ANANTA_WIDGET_TEST"]="1"
            if mode=="clipboard": env["ANANTA_CLIP_TEST"]="1"
            if mode=="wallpaper": env["ANANTA_WALLPAPER_TEST"]="1"
        if mode in STOCK:
            env["ANANTA_TEST_RENDER"]=render
            if mode=="hyprland-daily": env["ANANTA_TEST_DAILY"]="1"
            if mode=="hyprland-delta": env["ANANTA_TEST_DELTA"]="1"
            if mode=="hyprland-video": env["ANANTA_TEST_VIDEO"]="1"
            if mode=="hyprland-ux": env["ANANTA_TEST_UX"]="1"
            if shots:env["ANANTA_TEST_SHOTS"]=shots
        for command in commands(mode):
            safety(cap)
            child=subprocess.Popen(command,cwd=LAB,env=env,stdin=subprocess.DEVNULL)
            try:
                while child.poll() is None:
                    low=min(low,safety())
                    if mode in UI:
                        current=int((group/"memory.current").read_text())//1024**2
                        if current>=next_usage:
                            next_usage=current+(12 if mode in UI else 32)
                            stats=dict(line.split() for line in (group/"memory.stat").read_text().splitlines())
                            detail=" ".join(f"{k}={int(stats[k])//1024**2}" for k in ("anon","file","shmem","kernel") if k in stats)
                            print(f"[mem] {current}/{cap} MiB {detail} rssAnon {group_memory(group)}",flush=True)
                    time.sleep(.25)
            finally:
                if child.poll() is None:
                    child.terminate()
                    try:child.wait(timeout=3)
                    except subprocess.TimeoutExpired:
                        child.kill()
                        child.wait(timeout=2)
            if child.returncode:
                failure=child.returncode
                break
    peak=int((group/"memory.peak").read_text())//1024**2
    events=dict(line.split() for line in (group/"memory.events").read_text().splitlines())
    if int(events["oom"]) or int(events["oom_kill"]) or int((group/"memory.swap.current").read_text()):
        raise SystemExit("OOM ou swap no grupo de teste.")
    result="falha" if failure else "ok"
    print(f"[{result}] {mode}: pico {peak} MiB; mínimo disponível {low} MiB; swap/OOM zero",flush=True)
    if failure:
        raise SystemExit(failure)


def main():
    parser=argparse.ArgumentParser(description="Ananta: validação privada e sequencial, não instala nem inicia uma sessão pessoal.")
    parser.add_argument("modo",choices=(*MODES,"todos"),help="hyprland usa IPC sintético. Os modos hyprland-* exigem nó de render e monitor privado.")
    parser.add_argument("--matrix", "--matriz", action="store_true",
                        help="em contrato, apenas planeja a matriz do convidado em JSON; não executa compositores nem rede")
    parser.add_argument("--render-node",help="opt-in para renderização em monitor virtual. Exemplo: /dev/dri/renderD128")
    parser.add_argument("--capturas",type=Path,help="nova pasta para as capturas do Hyprland privado")
    parser.add_argument("--puro",action="store_true",help="Executa só o contrato sem systemd-run/cgroup.")
    parser.add_argument("--performance",type=Path,metavar="JSON",help="Mede quatro sessões descartáveis com ANANTA_TEST_PREFIX.")
    parser.add_argument("--isolado",action="store_true",help=argparse.SUPPRESS)
    args=parser.parse_args()
    if args.matrix:
        if args.modo != "contrato" or args.performance or args.puro or args.isolado or args.render_node or args.capturas:
            parser.error("--matrix exige contrato e não combina com opções de execução.")
        env=os.environ
        prefix=env.get("ANANTA_TEST_PREFIX", "")
        prefix_path=Path(prefix)
        prefix_bin=str(prefix_path / "bin") if prefix and prefix_path.is_dir() else ""
        search_path=os.pathsep.join(path for path in (prefix_bin, env.get("PATH", "")) if path)
        available={backend:shutil.which(binary, path=search_path) is not None
                   for backend,binary in COMPOSITOR_BIN.items()}
        available.update(prefix=bool(prefix and prefix_path.is_dir()),
                         display=bool(env.get("WAYLAND_DISPLAY")),
                         network=env.get("ANANTA_TEST_NETWORK") == "1")
        rows=guest_matrix.plan(available,env)
        print(json.dumps({"rows":rows,"summary":guest_matrix.summary(rows)},
                         sort_keys=True,separators=(",",":")))
        return 0
    if args.performance:
        if args.modo!='contrato' or args.puro or args.isolado or args.render_node or args.capturas:
            parser.error('Use contrato --performance JSON sem outros modos.')
        if not os.environ.get('ANANTA_TEST_PREFIX'):
            parser.error('Defina ANANTA_TEST_PREFIX para os compositores de teste.')
        return subprocess.call([PY,'-B',str(LAB/'measure_performance.py'),'--backend','all','--output',str(args.performance)])
    if args.puro and args.modo != "contrato":
        parser.error("--puro exige o modo contrato.")
    if args.puro and (args.isolado or args.render_node or args.capturas):
        parser.error("--puro não combina com opções de isolamento.")
    if args.modo in ("hyprland-delta", "hyprland-daily", "hyprland-video", "hyprland-ux") and args.render_node!="/dev/dri/renderD128":
        parser.error("O diferencial exige apenas --render-node /dev/dri/renderD128.")
    if args.modo in STOCK and not args.render_node:
        parser.error("O ensaio real exige --render-node /dev/dri/renderDNNN.")
    if args.render_node and args.modo not in ("todos",*STOCK):
        parser.error("Escolha um ensaio com compositor privado.")
    if args.capturas and not ((args.render_node and args.modo in (*STOCK,"todos")) or args.modo in UI):
        parser.error("Capturas disponíveis com --render-node ou no teste de interface.")
    if args.isolado:
        if args.modo not in MODES: parser.error("Escolha um teste por grupo privado.")
        return worker(args.modo,args.render_node,str(args.capturas) if args.capturas else None)
    with HERE.open("rb") as lock:
        try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:raise SystemExit("Já há um teste desta árvore em execução.")
        if args.puro:
            run_pure()
            return
        modes=("contrato","interface","hyprland") if args.modo=="todos" else (args.modo,)
        if args.modo=="todos" and args.render_node:
            modes+=("hyprland-real",)
        for mode in modes:
            cap,tasks=MODES[mode]
            extra=[]
            if mode in STOCK:
                check_host_usr()
                extra=["--render-node",args.render_node]
            elif mode == "hyprland":
                check_host_usr(("busctl",))
            elif mode == "interface":
                check_host_usr(("qrencode",))
            if mode in (*STOCK,*UI):
                if args.capturas and (mode in STOCK or args.modo in UI):
                    dest=args.capturas.absolute()
                    if dest.exists() or not dest.parent.is_dir() or dest.is_relative_to("/tmp"):
                        raise SystemExit("Use uma nova pasta fora de /tmp, com diretório pai existente.")
                    extra+=["--capturas",str(dest)]
            for sample in range(3):
                safety(cap+24)
                if sample<2:time.sleep(1)
            props=[f"MemoryMax={cap}M","MemorySwapMax=0","CPUQuota=100%",f"TasksMax={tasks}",
                   "LimitCORE=0","RuntimeMaxSec=110","TimeoutStopSec=5","Nice=10","PrivateTmp=yes",
                   "UMask=0077","NoNewPrivileges=yes"]
            if mode in ("contrato","hyprland",*UI):
                props.append("PrivateDevices=yes")
            props.append("RestrictAddressFamilies=AF_UNIX AF_NETLINK" if mode in STOCK
                         else "RestrictAddressFamilies=AF_UNIX")
            result=subprocess.run(["/usr/bin/systemd-run","--user","--wait","--quiet","--pipe","--collect",
                "--unit=ananta-test-"+os.urandom(8).hex(),"--working-directory="+str(LAB),
                *[item for prop in props for item in ("-p",prop)],
                "/usr/bin/env","-i","PATH=/usr/bin:/bin","LC_ALL=C.UTF-8",PY,"-I","-S","-B",str(HERE),
                mode,"--isolado",*extra],stdin=subprocess.DEVNULL)
            if result.returncode:
                raise SystemExit(result.returncode)


if __name__=="__main__":
    raise SystemExit(main())
