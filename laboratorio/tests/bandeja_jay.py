"""Check Jay's layer focus with an inert tray item and the verified VO-Lab keyboard."""
import shutil
from threading import Thread

from atalhos_jay import isolated, keyboard, lab, require


def verify(root, copy, env, qs, jay, monitor):
    runtime = isolated(root, env)
    require(copy.resolve() == root/"copia/laboratorio" and
            env.get("DBUS_SESSION_BUS_ADDRESS", "").startswith(f"unix:path={runtime}/") and
            env.get("WAYLAND_DISPLAY", "").startswith("wayland-") and
            (runtime/env["WAYLAND_DISPLAY"]).is_socket(), "O teste exige o barramento privado do VO-Lab.")
    from gi.repository import GLib
    from tray_sample import attach
    shutil.copyfile(copy/"tests/TrayProbe.qml", copy/"shell.qml")
    log = root/"qs.log"
    loop = GLib.MainLoop()
    thread = Thread(target=loop.run, daemon=True)
    with keyboard(root, env, monitor, jay) as send:
        attach(runtime, copy/"icons/ananta.png", menu_only=True)
        thread.start()
        shell = None
        try:
            shell = lab.iniciar_processo([str(qs), "-n", "--no-color", "-p", str(copy)], env, log, root)

            def status():
                return lab.ipc_json(env, qs, shell.pid, "bandeja", "status")

            def expect(**wanted):
                def matches():
                    actual = status()
                    return all(actual.get(key) == value for key, value in wanted.items())
                try:
                    lab.esperar(str(wanted), matches, 8 if "ready" in wanted else 3, shell)
                except lab.Falha:
                    if shell.poll() is None:
                        print("Estado da bandeja no VO-Lab", status())
                    raise

            def action(name):
                require(lab.ipc(env, qs, shell.pid, "bandeja", "action", name) == "true", name)

            expect(ready=True, opened=False)
            action("right")
            expect(opened=True, count=8, focus=True, layer=True, moved=True, settled=True)
            send(107)  # End
            expect(index=7)
            action("outside")
            expect(opened=False, layer=False)
            action("focus")
            expect(anchor=True)
            send(28)  # Enter on an ItemIsMenu-only application
            expect(keys=True, count=8, index=0, focus=True, moved=False, settled=True)
            send(1)  # Escape
            expect(opened=False, layer=False, anchor=True)
            send(57)  # Space
            expect(keys=True, count=8, index=0, focus=True, moved=False, settled=True)
            for _ in range(3):
                send(108)  # Down
            expect(index=5)
            send(106)  # Right
            expect(count=36, index=0)
            send(107)
            expect(index=35)
            send(28)
            expect(opened=False, layer=False, anchor=True)
            events = (runtime/"service-events").read_text().splitlines()
            require([s for s in events if s.startswith("click-") or s == "Activate"] == ["click-135"],
                    "Uma tecla acionou o item errado ou duplicou a ação.")
            action("right")
            expect(count=8, layer=True)
            action("block")
            expect(opened=False, layer=False)
            lab.conferir_log(log)
            print("[ok] Jay, SNI, abertura a 50% e sem movimento, teclado libei, Enter, Espaço, submenu, Escape, clique fora e bloqueio simulado.")
        finally:
            lab.encerrar_processo(shell)
            loop.quit()
            thread.join(timeout=2)
