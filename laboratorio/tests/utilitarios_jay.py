"""QtTest actions in a private, tagged Jay only. Never read or write the host clipboard."""
import __main__ as suite
import re
from pathlib import Path
import struct
import subprocess
import time


def verificar_utilitarios(env, qs, pid, monitor, jay, capturas, tamanho, raiz, perfil):
    runtime = raiz / "runtime"
    if not (env.get("MAFU_NESTED") == "1" and env.get("XDG_RUNTIME_DIR") == str(runtime)
            and re.fullmatch(r"/tmp/validar-jay-[\w-]+/runtime", str(runtime)) and not runtime.is_symlink()
            and re.fullmatch(r"wayland-\d+", env.get("WAYLAND_DISPLAY", ""))
            and (runtime / env["WAYLAND_DISPLAY"]).is_socket() and "WAYLAND_SOCKET" not in env
            and env["HOME"] == str(raiz / "home") and not env.get("ANANTA_HARDWARE")):
        raise suite.Falha("o teste exige um Jay virtual privado")

    def call(*args):
        return suite.ipc(env, qs, pid, *args)

    def step(name):
        call("laboratorio", "passo", name)

    def state():
        data = suite.ipc_json(env, qs, pid, "laboratorio", "utilitarios")
        if data.get("problem"):
            raise suite.Falha(data["problem"], permanente=True)
        return data

    def verify(**expect):
        last = {}
        def check():
            last.update(state())
            return all(last.get(k) == v for k,v in expect.items())
        try:
            suite.esperar(str(expect), check, 5, monitor)
        except suite.Falha as exc:
            raise suite.Falha(f"{exc} · último estado {last}") from exc

    def open_page(name):
        call("shell", "acao", name)
        verify(page=name)
        time.sleep(.33)

    def close():
        call("shell", "fechar")
        verify(page="")
        time.sleep(.21)

    def snap(label):
        if capturas:
            time.sleep(.29)
            suite.capturar(env, jay, capturas / f"{label}-{tamanho[0]}x{tamanho[1]}.png")

    def copy(text, *flags, mime="text/plain;charset=utf-8"):
        cmd = ["/usr/bin/wl-copy", *flags, "--type", mime]
        data = text.encode() if isinstance(text, str) else text
        proc = subprocess.run(cmd, input=data, env=env, stdout=subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL, timeout=5)
        if proc.returncode:
            raise suite.Falha("wl-copy não conseguiu criar o item de teste")
        time.sleep(.08)

    def paste(mime):
        proc = subprocess.run(["/usr/bin/wl-paste", "-n", "--type", mime], env=env,
                              capture_output=True, timeout=4)
        if proc.returncode:
            raise suite.Falha("wl-paste não recebeu o tipo esperado no Jay privado")
        return proc.stdout

    print(f"  [..] controles e utilitários em {tamanho}")
    verify(output="VO-Lab", hardware=False, ready=False, opt=False, count=0, available=True, capture=True)
    open_page("controls")
    snap("01-controles")
    step("quick-display")
    verify(page="display", preview=6500)
    snap("02-brilho")
    step("utility-night")
    verify(preview=3800, hardware=False)
    snap("03-luz-noturna")
    step("utility-reset")
    verify(preview=6500)
    close()
    print("    [ok] brilho isolado, luz noturna e restauração")
    copy("Antes da ativação")
    open_page("controls")
    step("quick-clipboard")
    verify(page="clipboard", ready=False)
    snap("04-privacidade")
    step("utility-text-only")
    verify(ready=True, count=0, failed=False, images=False)
    wallpaper = Path(__file__).resolve().parents[1] / "paisagem/entardecer.webp"
    copy(wallpaper.read_bytes(), mime="image/webp")
    copy("conteúdo sigiloso", "--sensitive")
    copy("a" * 65537)
    verify(count=0)
    text = "Bom dia, Aurora!\nRevisar o tema da área de trabalho às 14h."
    copy(text)
    verify(count=1)
    copy("Ananta • 壁紙 • 🌸")
    copy("Jardim na montanha, vista do lago")
    copy("Jardim na montanha, vista do lago")
    copy("Super + C  →  Papéis de parede")
    verify(count=4)
    snap("05-historico")
    step("tools-search")
    verify(matches=1)
    step("intro-enter")
    verify(page="")
    if paste("text/plain").decode() != text:
        raise suite.Falha("o item restaurado diverge do original")
    open_page("clipboard")
    step("tools-remove")
    step("utility-confirm-clear")
    verify(count=3)
    step("utility-pause")
    verify(ready=False, paused=True)
    copy("em pausa")
    verify(count=3)
    step("utility-pause")
    verify(ready=True, paused=False, count=3)
    step("tools-rapid")
    verify(ready=True, paused=False, count=3, failed=False)
    copy("retomou")
    verify(count=4)
    open_page("lock-preview")
    verify(count=0, ready=False)
    close()
    verify(ready=True, count=0)
    open_page("clipboard")
    step("utility-disable")
    verify(opt=False, ready=False, count=0)
    close()
    if "Aurora!" in perfil.read_text():
        raise suite.Falha("histórico de cópia foi persistido")
    print("    [ok] texto UTF-8, busca, cópia, limite de tamanho, dica de senha, pausa e bloqueio")

    folder = Path(env["HOME"]) / "Imagens" / "Capturas de tela"
    original = set(folder.glob("*.png"))
    open_page("controls")
    step("quick-capture")
    verify(page="capture")
    snap("06-captura")
    step("tools-input")
    verify(page="region")
    step("intro-esc")
    verify(page="", busy=False)
    if original != set(folder.glob("*.png")):
        raise suite.Falha("captura criada após cancelar")
    open_page("capture")
    step("utility-delay")
    verify(delay=3)
    step("intro-enter")
    verify(page="", busy=True, remaining=3)
    snap("06-temporizador")
    call("shell", "acao", "capture")
    verify(page="", busy=False, remaining=0)
    open_page("capture")
    step("intro-enter")
    verify(page="", busy=True)
    open_page("clipboard")
    verify(busy=False, remaining=0)
    close()
    if original != set(folder.glob("*.png")):
        raise suite.Falha("o temporizador ignorou o cancelamento")
    open_page("capture")
    step("utility-destination")
    verify(destination="copy")
    step("intro-enter")
    verify(page="", busy=True)
    verify(busy=False)
    if original != set(folder.glob("*.png")) or not paste("image/png").startswith(b"\x89PNG"):
        raise suite.Falha("a captura para o clipboard deve existir só em memória")
    open_page("capture")
    step("utility-delay")
    step("utility-delay")
    step("utility-destination")
    step("utility-destination")
    verify(delay=0, destination="both")
    close()
    print("    [ok] contagem regressiva, cancelamento, privacidade e cópia sem arquivo")
    open_page("clipboard")
    step("utility-enable")
    verify(ready=True, images=True, count=0, failed=False)
    close()
    copy("Jardim na montanha, vista do lago")
    verify(count=1)
    for label, expected in (("region", (360,240)), ("capture", tamanho)):
        open_page(label)
        if label == "region":
            step("tools-drag-start")
            verify(regionWidth=360)
            snap("07-selecao")
            step("tools-drag-end")
        else:
            step("intro-enter")
        verify(page="", busy=False)
        new = set(folder.glob("*.png")) - original
        if len(new) != 1:
            raise suite.Falha(f"esperava uma captura de {label} · {state()}")
        original |= new
        capture = new.pop()
        data = capture.read_bytes()
        if struct.unpack(">II", data[16:24]) != expected:
            raise suite.Falha(f"dimensões erradas na captura {label}")
        if capture.stat().st_mode & 0o077:
            raise suite.Falha("arquivo de captura acessível por terceiros")
        if paste("image/png") != data:
            raise suite.Falha("a cópia não é idêntica ao PNG salvo")
    print("    [ok] cancelar, recorte reverso de 360×240, monitor, PNG privado e cópia")
    verify(count=3, pictures=2, issue="")
    copy(data, mime="image/png")
    copy("Super + C  →  Papéis de parede")
    verify(count=4, pictures=2)
    copy(data, mime="image/png")
    open_page("clipboard")
    verify(count=4, pictures=2, matches=4)
    snap("10-imagens")
    step("space")
    verify(enlarged=True, shown=True)
    snap("11-previa")
    step("next")
    verify(enlarged=True, shown=True)
    step("intro-esc")
    verify(page="clipboard", enlarged=False)
    step("tools-png")
    verify(matches=2)
    step("tools-large")
    verify(enlarged=True, shown=True)
    step("intro-enter")
    verify(page="")
    if paste("image/png") != data:
        raise suite.Falha("a prévia substituiu o PNG original")
    webp = wallpaper.read_bytes()
    jpg = subprocess.run(["/usr/bin/ffmpeg", "-v", "error", "-threads", "1", "-filter_threads", "1",
                          "-i", "pipe:0", "-vf", "scale=280:452", "-threads", "1",
                          "-frames:v", "1", "-c:v", "mjpeg", "-f", "image2pipe", "pipe:1"],
                         input=webp, capture_output=True, env=env, check=True, timeout=6).stdout
    copy(webp, "--sensitive", mime="image/webp")
    copy(b"not an image", mime="image/png")
    verify(count=4, pictures=2, issue="invalid")
    copy(webp, mime="image/webp")
    verify(count=5, pictures=3, issue="")
    copy(jpg, mime="image/jpeg")
    verify(count=6, pictures=4)
    open_page("clipboard")
    step("utility-enlarge-0")
    verify(shown=True)
    step("utility-recopy")
    verify(page="")
    if paste("image/jpeg") != jpg:
        raise suite.Falha("o JPEG restaurado foi alterado")
    open_page("clipboard")
    step("utility-pause")
    verify(ready=False, paused=True, count=6, pictures=4)
    copy("texto durante a pausa")
    step("tools-next")
    step("space")
    verify(shown=True)
    step("intro-enter")
    verify(page="", count=6, pictures=4)
    if paste("image/webp") != webp:
        raise suite.Falha("não foi possível restaurar o WebP em pausa")
    open_page("clipboard")
    step("utility-pause")
    verify(ready=True, paused=False, count=6, pictures=4)
    step("space")
    verify(shown=True)
    step("tools-remove")
    step("utility-confirm-clear")
    verify(page="clipboard", count=5, pictures=3, enlarged=False)
    step("utility-clear")
    step("utility-confirm-clear")
    verify(count=0, pictures=0, ready=True)
    copy(data, mime="image/png")
    step("utility-pause")
    verify(ready=False, paused=True)
    step("utility-clear")
    step("utility-confirm-clear")
    step("utility-pause")
    verify(ready=True, count=0, pictures=0)
    copy(data, mime="image/png")
    verify(count=1, pictures=1)
    step("space")
    verify(shown=True)
    open_page("lock-preview")
    verify(count=0, pictures=0, ready=False)
    close()
    verify(ready=True, count=0, pictures=0)
    open_page("clipboard")
    step("utility-disable")
    verify(opt=False, ready=False, count=0)
    close()
    if "data:image/" in perfil.read_text() or "Jardim na montanha" in perfil.read_text():
        raise suite.Falha("dados da área de transferência no perfil")
    print("    [ok] PNG, JPEG e WebP, prévia Qt, original idêntico, pausa, exclusão e bloqueio")
    for name in ("plasma","windows","macos","ubuntu"):
        call("shell","estilo","system:"+name)
        time.sleep(.45)
        open_page("controls")
        snap("08-"+name)
        step("quick-display")
        verify(page="display")
        snap("09-"+name)
        close()
    print("    [ok] comandos por clique nas quatro interfaces de sistema")
