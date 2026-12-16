"""Real MP4 and window-state checks in guest.py's private Hyprland only."""
import json
import hashlib
import os
from pathlib import Path
import subprocess as sp
import time


def make_clip(g):
    g.require(Path(__file__).resolve()==g.BASE/"wallpaper.py" and Path.cwd()==g.ROOT and
              not Path("/run/user").exists() and not Path("/home").exists(), "Fora do convidado.")
    # Color changes across the image also allow pixel checks outside a small client.
    movie=g.ROOT/"home/Fundo de teste #2.mp4"
    sp.run(["ffmpeg","-nostdin","-v","error","-filter_threads","1",
            "-f","lavfi","-i","testsrc2=size=3840x2160:rate=60:duration=2",
            "-vf","hue=h=180*t","-c:v","libx264","-threads","1","-preset","ultrafast",
            "-tune","zerolatency","-crf","22","-g","60","-pix_fmt","yuv420p","-an",str(movie)],check=True,timeout=18)
    print("[fonte] MP4 H.264 3840x2160 60 fps, 120 quadros", movie.stat().st_size, "bytes")


def wait_for_preparation(g, shell):
    # Sample the shell's own ffmpeg process while it creates the first cache.
    folder=g.ROOT/"cache/ananta/wallpapers"
    peak=0
    encoders=set()
    start=time.monotonic()
    def complete():
        nonlocal peak
        for comm in Path("/proc").glob("[0-9]*/comm"):
            try:
                if comm.read_text().strip()=="ffmpeg":
                    command=(comm.parent/"cmdline").read_bytes().split(b"\0")
                    for codec in (b"h264_vaapi", b"libx264"):
                        if codec in command: encoders.add(codec.decode())
                    peak=max(peak,memory(int(comm.parent.name))["Pss"])
            except (ProcessLookupError,FileNotFoundError):
                continue
        return any(folder.glob("*.mp4"))
    g.until("primeiro cache MP4 gerado pela Ananta",shell,complete,28)
    print("[preparo] Alta pela shell,",sorted(encoders),"PSS amostrado do FFmpeg até",peak,"MiB em",round(time.monotonic()-start,2),"s")


def memory(owner):
    # PSS apportions shared pages. Do not add the compositor or test client.
    lines=Path(f"/proc/{owner}/smaps_rollup").read_text().splitlines()
    sizes={r.split(':')[0]:int(r.split()[1]) for r in lines if r.startswith(("Pss:", "Pss_Anon:", "Rss:"))}
    return {k:round(v/1024,1) for k,v in sizes.items()}


def gpu(owner):
    # One open file description may have several FDs. Count each DRM client
    # once. Some drivers omit engine accounting, so do not infer decoding.
    clients={}
    for fd in Path(f"/proc/{owner}/fdinfo").iterdir():
        try:
            fields=dict(line.split(":",1) for line in fd.read_text().splitlines() if line.startswith("drm-"))
        except FileNotFoundError:
            continue
        if "drm-client-id" in fields:
            key=fields["drm-client-id"].strip()
            clients[key]=(fields["drm-driver"].strip(), {k[11:]:int(v.split()[0]) for k,v in fields.items()
                         if k.startswith("drm-engine-") and v.endswith(" ns")})
    return clients


def cache(g):
    entries={}
    for path in (g.ROOT/"cache/ananta/wallpapers").glob("*.mp4"):
        probe=sp.check_output(["ffprobe","-v","error","-show_entries",
            "stream=codec_type,codec_name,width,height,avg_frame_rate","-of","json",str(path)],timeout=3)
        [video]=json.loads(probe)["streams"]
        g.require(video["codec_type"]=="video" and video["codec_name"]=="h264","Cache não é H.264 silencioso.")
        # Cache hits refresh the LRU timestamp. Check the actual file and bytes.
        with path.open("rb") as stream:
            entries[(video["width"],video["height"],video["avg_frame_rate"])]=(
                path.stat().st_ino,hashlib.file_digest(stream,"sha256").digest())
    return entries


def run(g, stack, output, hypr, shell, owner):
    def same_session():
        g.require(os.environ.get("ANANTA_GUEST")=="1" and g.peer("wayland-1",hypr)
                  and g.ui_pid(shell)==owner and output=="WAYLAND-1", "Sessão do ensaio foi alterada.")

    def state():
        data=json.loads(g.ipc(g.LAB,"film","state"))
        g.require(not data["failed"], "Erro do vídeo: "+str(data))
        return data

    def change(option):
        g.require(g.ipc(g.LAB,"film","change",option)=="true", "Opção inválida: "+option)

    def wait(label, seconds=5, **expected):
        seen={}
        def match():
            seen.update(state())
            return all(seen.get(k)==value for k,value in expected.items())
        try:
            g.until(label,shell,match,seconds)
        except RuntimeError:
            print("[última leitura]",label,seen)
            print(Path("qs.log").read_text(errors="replace")[-1050:])
            raise

    def dispatch(expr):
        same_session()
        reply=sp.check_output(["hyprctl","dispatch","hl.dsp."+expr],text=True,timeout=3).strip()
        g.require(reply in ("ok",""),"Despacho não confirmado: "+reply)

    def measure(label, playing, seconds=1.6):
        same_session()
        before=gpu(owner)
        first=state()
        readings=[]
        until=time.monotonic()+seconds
        while time.monotonic()<until:
            readings.append(memory(owner))
            time.sleep(.2)
        last=state()
        after=gpu(owner)
        engines={}
        for key in before.keys() & after.keys():
            for engine,ns in after[key][1].items():
                work=ns-before[key][1].get(engine,ns)
                if work>0:
                    engines[engine]=round(engines.get(engine,0)+work/1e6,2)
        elapsed=(last["time"]-first["time"])/1000
        count=last["frames"]-first["frames"]
        print("[medida]",label, "frames",count, "seg",round(elapsed,3),
              "fps",round(count/elapsed,1), "MiB", {key:(min(v[key] for v in readings),
              max(v[key] for v in readings)) for key in readings[0]},
              "posição ms",first["position"],last["position"],"decoder",last["loaded"],
              "DRM",sorted({driver for driver,_ in after.values()}), "GPU ms", engines,flush=True)
        g.require(all(s["loaded"]==playing and s["playing"]==playing and s["ready"]==playing and
                      s["active"]==playing and s["discard"]!=playing for s in (first,last)),label+": "+str(last))
        g.require(count>2 if playing else count==0, "Contador de quadros inesperado em "+label)

    def pixels():
        image=g.frame(output)
        # Sample the exposed wallpaper above and below the desktop widgets
        # and outside the central client, including when its sides are clear.
        rows=(*range(168,367,32), *range(714,922,32))
        return [tuple(image[i:i+3]) for x in (105,268,1630,1780) for y in rows
                for i in [3*(y*1920+x)]]

    def capture(label):
        # Compare the background item itself as well as the compositor output.
        # A fullscreen client's opaque region can hide an entire lower layer.
        path=g.PROOF/("fundo-"+label+".png")
        g.require(g.ipc(g.LAB,"film","capture",label)=="true","Captura recusada: "+label)
        def saved():
            if not path.exists() or path.stat().st_size<8:
                return False
            with path.open("rb") as png:
                png.seek(-8,os.SEEK_END)
                return png.read()==b"IEND\xaeB\x60\x82"
        g.until(label,shell,saved,3)
        return hashlib.sha256(path.read_bytes()).digest()

    def painted(label):
        start=pixels()
        time.sleep(.26)
        changed=sum(max(abs(a-b) for a,b in zip(left,right))>18 for left,right in zip(start,pixels()))
        g.require(changed>10, f"{label}: sem movimento visível ({changed}/{len(start)})")
        print("[pixels]",label,changed,"de",len(start),"mudaram fora do centro")

    def window(flag, floating=None):
        def correct():
            rows=g.observe("clients")
            if len(rows)!=1: return False
            w=rows[0]
            return (w["pid"]==client.pid and w["mapped"] and not w["hidden"] and
                    w["fullscreen"]==flag and (floating is None or w["floating"]==floating))
        g.until(f"cliente, fullscreen={flag}, floating={floating}",client,correct)
        w=g.observe("clients")[0]
        print("[janela]",w["size"],"floating",w["floating"],"fullscreen",w["fullscreen"])
        return w

    def edges(label, hidden=False, auto=False):
        # Hidden strips still intercept input. Check actual layer removal,
        # including the four frame reservations, independently of Qt state.
        wanted=[] if hidden else ["mafu-barra","mafu-dock"]
        reservation=[0,0,0,0] if hidden or auto else [8,72,8,8]
        def correct():
            layers=g.observe("layers")[output]["levels"]
            names=[p["namespace"] for level in layers.values() for p in level if p["pid"]==owner]
            head=next(m for m in g.observe("monitors") if m["name"]==output)
            return ("mafu-desktop" in names and head["reserved"]==reservation and
                    sorted(n for n in names if n in ("mafu-barra","mafu-dock"))==wanted and
                    sum(n.startswith("ananta-moldura-") for n in names)==(0 if hidden or auto else 4))
        g.until("bordas "+label,shell,correct)
        print("[bordas]",label,wanted,"reserva",reservation)

    def taps(round_number):
        same_session()
        click(100,38,272)
        click(100,1,272)
        click(960,1078,272)
        expected=f"{2*round_number}/{round_number}"
        g.until("cliques nas bordas entregues ao aplicativo",client,
                lambda:g.ipc(client_dir,"client","edgeTaps")==expected,2)
        print("[ok] Cliente em tela cheia recebeu cliques no topo e na base, total",expected)

    same_session()
    wait("imagem estática",active=False,loaded=False,staticReady=True,pause=True)
    change("frame")
    edges("início")
    measure("estático",False,1)
    base=pixels()
    original=capture("antes")
    g.require(not cache(g),"A primeira conversão exige cache vazio.")
    started=time.monotonic()
    change("high")
    wait_for_preparation(g,shell)
    wait("cache de alta qualidade",ready=True,playing=True,cache=True,quality="high")
    print("[primeiro quadro] observado após",round(time.monotonic()-started,3),"s em Alta, cache frio")
    files=cache(g)
    g.require((1920,1080,"30/1") in files, "Cache sem 1080p30: "+str(files.keys()))
    print("[ok] MP4 convertido e aberto pelo Qt. Cache:",list(files))
    measure("desktop",True,3.2)
    painted("desktop")
    g.shot("mp4")
    client_dir=g.BASE/"client"
    # The client tests input and occlusion. Leave the render node and the
    # limited worker threads to the actual shell, decoder and compositors.
    client=g.launch(stack,"client",["qs","-n","-p",str(client_dir)],
                    env=dict(os.environ,QT_QUICK_BACKEND="software"))
    w=window(0,True)
    g.require(w["size"][0]<1300 and w["size"][1]<900,"A janela deveria ser pequena.")
    measure("flutuante",True,2.4)
    painted("flutuante")
    g.shot("janela")
    dispatch('window.float({action="toggle"})')
    window(0,False)
    measure("mosaico",True)
    maximize='window.fullscreen({mode="maximized",action="toggle"})'
    fullscreen='window.fullscreen({mode="fullscreen",action="toggle"})'
    dispatch(maximize)
    window(1)
    measure("maximizada",True,2.4)
    edges("maximizada")
    dispatch(maximize)
    window(0)
    dispatch(fullscreen)
    window(2)
    wait("descarte em tela cheia",fullscreen=True,loaded=False,staticReady=True)
    edges("tela cheia",hidden=True)
    click=g.pointer(stack,hypr)
    taps(1)
    measure("tela-cheia",False,2)
    # Keep the fullscreen surface mapped. Transparent sides let grim observe
    # the real wallpaper under the same client without leaving fullscreen.
    g.require(g.ipc(client_dir,"client","revealSides")=="true","Falha ao abrir as laterais.")
    time.sleep(.35)
    window(2)
    masked=pixels()
    time.sleep(.32)
    still=sum(a==b for a,b in zip(masked,pixels()))
    g.require(still>len(base)*.8,"Fundo variando atrás da tela cheia.")
    matches=sum(a==b for a,b in zip(masked,base))
    print("[pixels] tela cheia",still,"de",len(base),"estáveis,",matches,"iguais ao fundo inicial")
    g.shot("tela-cheia")
    g.require(capture("debaixo")==original,"A superfície atrás do cliente difere da imagem inicial.")
    print("[ok] A camada do fundo em tela cheia é idêntica à imagem antes de ativar o vídeo.")
    dispatch("focus({workspace=2})")
    wait("área livre",fullscreen=False,playing=True,ready=True,cache=True)
    edges("outra área")
    measure("outra-área",True)
    dispatch("focus({workspace=1})")
    window(2)
    wait("volta à tela cheia",fullscreen=True,loaded=False)
    change("continue")
    wait("pausa desativada em tela cheia",fullscreen=True,pause=False,ready=True,playing=True)
    edges("tela cheia com vídeo tocando",hidden=True)
    measure("pausa-desligada",True)
    g.require(capture("rodando")!=original,"A camada do vídeo ficou estática com a pausa desligada.")
    g.shot("sem-pausa")
    g.require(matches>len(base)*.8,"Laterais do cliente não mostram o fundo original.")
    painted("tela-cheia-sem-pausa")
    change("pause")
    wait("pausa reativada",fullscreen=True,pause=True,loaded=False)
    time.sleep(.3)
    still=sum(a==b for a,b in zip(masked,pixels()))
    g.require(still>len(base)*.8,"Fundo estático diferente após reativar a pausa.")
    g.require(capture("pausado")==original,"Imagem incorreta depois de reativar a pausa.")
    dispatch(fullscreen)
    window(0)
    wait("retorno do vídeo",fullscreen=False,cache=True,playing=True,ready=True)
    edges("saída da tela cheia")
    # Repeatedly drop and reload the decoder without PNG snapshots, which
    # allocate their own render targets and would skew the memory samples.
    cycles=[]
    for _ in range(8):
        dispatch(fullscreen)
        wait("pausa do ciclo",fullscreen=True,loaded=False,playing=False,staticReady=True)
        dispatch(fullscreen)
        wait("retomada do ciclo",fullscreen=False,loaded=True,ready=True,playing=True,cache=True)
        time.sleep(.3)
        cycles.append(memory(owner)["Pss"])
    print("[ciclos] 8 pausas e retomadas da mesma janela, PSS da shell em MiB",cycles)
    edges("após 8 ciclos")
    change("disable")
    change("autohide")
    wait("imagem sem vídeo ou moldura",active=False,loaded=False,staticReady=True)
    edges("ocultação automática",auto=True)
    dispatch(fullscreen)
    window(2)
    wait("tela cheia sem vídeo ou moldura",fullscreen=True,loaded=False)
    edges("tela cheia sem vídeo ou moldura",hidden=True)
    taps(2)
    dispatch(fullscreen)
    window(0)
    edges("retorno da ocultação automática",auto=True)
    change("frame")
    change("high")
    wait("reativação do vídeo",fullscreen=False,cache=True,playing=True,ready=True)
    edges("retorno com moldura")
    g.ipc(client_dir,"client","done")
    g.require(client.wait(timeout=3)==0 and not g.observe("clients"),"Cliente ainda em execução.")
    measure("retomada",True,3.2)
    painted("retomada")
    g.shot("retomada")
    g.require(files==cache(g), "Cache substituído durante as trocas de estado.")
    change("disable")
    wait("desativado",active=False,loaded=False,staticReady=True)
    measure("desativado",False,1)
    still=sum(a==b for a,b in zip(base,pixels()))
    g.require(still>len(base)*.8,"Não voltou à imagem inicial.")
    print("[ok] Janela, mosaico, maximização, tela cheia, área, desativação da pausa e retomada. Imagem original",still,"/",len(base))
    # Replace the source, keeping the exact same configured file name.
    replacement=g.ROOT/"home/replacement.mp4"
    sp.run(["ffmpeg","-nostdin","-v","error","-filter_threads","1","-f","lavfi","-i",
            "color=c=0xb14212:size=320x180:rate=12:duration=1","-an","-c:v","libx264",
            "-threads","1","-pix_fmt","yuv420p","-colorspace","bt709",str(replacement)],check=True,timeout=6)
    replacement.replace(g.ROOT/"home/Fundo de teste #2.mp4")
    change("high")
    wait("fonte substituída no mesmo caminho",cache=False,ready=True,playing=True,preparing=False)
    def replaced():
        rgb=(177,66,18)
        return all(max(abs(c-ref) for c,ref in zip(sample,rgb))<=12 for sample in pixels())
    g.until("pixels do MP4 substituto",shell,replaced,3)
    change("disable")
    wait("saída da reprodução direta",active=False,loaded=False,staticReady=True)
    print("[ok] MP4 trocado no mesmo caminho abriu diretamente, com a nova cor nos",len(base),"pontos.")
