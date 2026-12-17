"""Stock Hyprland nested under private KWin. Invoked by testar-portabilidade.py.

The only real device accepted is an explicitly named DRM render node. No input,
KMS, home directory, host Wayland display, persistent bus or network namespace.
"""
from pathlib import Path
import os
import re
import shutil
import stat
import struct
import subprocess
import tempfile

LAB = Path(__file__).resolve().parents[1]
FIXTURE = LAB / "tests/hyprland"
BASE = "/opt/ananta"
DAILY_SHOTS = ("diario-barra","diario-menu","diario-notificacoes","diario-clipboard","diario-ajustes","diario-espacos")
DELTA_SHOTS = ("ananta-alt-tab-1920x1080","ananta-area-1920x1080")
VIDEO_SHOTS = ("desktop","video","mp4","janela","tela-cheia","sem-pausa","retomada",
               "fundo-antes","fundo-debaixo","fundo-rodando","fundo-pausado")
UX_SHOTS = ("ux-tray", "ux-tray-end", "ux-tray-light", "ux-power", "ux-confirm", "ux-logout", "ux-region", "ux-frame", "ux-controls", "ux-before", "ux-captured", "ux-ubuntu", "ux-editor-yaru-dark", "ux-editor-yaru-light", "ux-editor-fluent-light", "ux-editor-apple-light", "ux-editor-breeze-light", "ux-editor-material-light")
SHOTS = ("retirada", "recuperada", "mantida", "restaurada", "desktop", "dupla", "espacos", "sessao", "fluent", "yaru", "breeze", "apple",
         "ajustes", "barra", "perfil", "desfeito", "lateral", "escala", "editor",
         "hyprland", "teclado", "atalhos", "confirmar", "hypr-fluent", "hypr-yaru", "hypr-breeze", "hypr-apple")
GUEST_USR_ROOTS = ("/usr/bin", "/usr/local/bin")
GUEST_BINARIES_HELPER = '''
# BEGIN test-only guest binaries fixture (injected into ephemeral copy)
_GUEST_USR_ROOTS = ("/usr/bin", "/usr/local/bin")
_GUEST_USR_ROOT_ALIASES = {"/usr/bin": "/usr/bin", "/bin": "/usr/bin", "/usr/local/bin": "/usr/local/bin"}


def _guest_overflow_owner() -> int | None:
    """Accept the unmapped host root only inside the disposable /opt/ananta guest."""
    try:
        module_path = Path(__file__).resolve()
        allowed = module_path == Path("/opt/ananta/laboratorio/binaries.py")
        if not allowed and module_path.name == "binaries.py" and module_path.parent.name == "laboratorio":
            version = module_path.parents[1].name
            allowed = (version != "" and len(version) == 64
                       and all(c in "0123456789abcdef" for c in version)
                       and module_path.parents[2].name == "releases"
                       and str(module_path.parents[2].parent) == "/tmp/mafu-g/home/.local/share/ananta/hyprland")
        if not allowed:
            return None
        if os.getuid() == 0 or any(Path(p).exists() for p in ("/home", "/run/user", "/dev/input", "/dev/tty")):
            return None
        if not Path("/opt/ananta/guest.py").is_file():
            return None
        rows = Path("/proc/self/uid_map").read_text().splitlines()
        if len(rows) != 1:
            return None
        inside, outside, count = map(int, rows[0].split())
        uid = os.getuid()
        if count != 1 or inside != uid or outside != uid:
            return None
        overflow = int(Path("/proc/sys/kernel/overflowuid").read_text().strip())
        if overflow in (0, uid) or Path("/usr/bin").stat().st_uid != overflow:
            return None
        return overflow
    except (OSError, ValueError):
        return None


def _guest_readonly_usr_path(path: Path, *, directory: bool) -> bool:
    if not path.is_absolute():
        return False
    try:
        real = path.resolve(strict=True)
    except OSError:
        return False
    if directory:
        expected = _GUEST_USR_ROOT_ALIASES.get(str(path))
        if expected is None:
            return False
        base = Path(expected)
        try:
            return real == base.resolve(strict=True) == base
        except OSError:
            return False
    for raw in _GUEST_USR_ROOTS:
        base = Path(raw)
        try:
            if base.resolve(strict=True) == base and real != base and real.is_relative_to(base):
                return True
        except OSError:
            continue
    return False


def _guest_owner_ok(path: Path, uid: int, trusted_uid: int | None, *, directory: bool) -> bool:
    if trusted_uid is not None:
        return uid == trusted_uid
    if uid == 0:
        return True
    overflow = _guest_overflow_owner()
    return overflow is not None and uid == overflow and _guest_readonly_usr_path(path, directory=directory)
# END test-only guest binaries fixture
'''
GUEST_LAUNCHER_HELPER = '''_guest_base() {
    local version
    [[ -f /opt/ananta/guest.py ]] || return 1
    case "$base" in
        /opt/ananta) [[ -d /opt/ananta/laboratorio ]] ;;
        /tmp/mafu-g/home/.local/share/ananta/hyprland/releases/*)
            version="${base##*/}"
            [[ "$base" == "/tmp/mafu-g/home/.local/share/ananta/hyprland/releases/$version" &&
               "$version" =~ ^[a-f0-9]{64}$ && -d "$base/laboratorio" && -x "$base/ananta-hyprland" ]] ;;
        *) return 1 ;;
    esac
}

_guest_readonly_python() {
    local real="$1" owner="$2" overflow mapped dir mode
    _guest_base || return 1
    [[ ! -e /home && ! -e /run/user && ! -e /dev/input && ! -e /dev/tty ]] || return 1
    [[ "$EUID" != "0" ]] || return 1
    overflow="$(cat /proc/sys/kernel/overflowuid 2>/dev/null || true)"
    [[ "$overflow" =~ ^[0-9]+$ && "$overflow" != "0" && "$overflow" != "$EUID" && "$owner" == "$overflow" ]] || return 1
    mapped="$(cat /proc/self/uid_map 2>/dev/null || true)"
    [[ "$mapped" =~ ^[[:space:]]*([0-9]+)[[:space:]]+([0-9]+)[[:space:]]+1[[:space:]]*$ ]] || return 1
    [[ "${BASH_REMATCH[1]}" == "$EUID" && "${BASH_REMATCH[2]}" == "$EUID" ]] || return 1
    case "$real" in
        /usr/bin/*|/usr/local/bin/*) ;;
        *) return 1 ;;
    esac
    dir="${real%/*}"
    [[ "$(stat -c '%u' -- "$dir" 2>/dev/null || echo x)" == "$overflow" ]] || return 1
    mode="$(stat -c '%a' -- "$dir" 2>/dev/null || echo 777)"
    [[ $(( 8#$mode & 0022 )) -eq 0 ]]
}

'''


def host_usr_guard(usr=Path("/usr"), *, trusted_uid=0):
    """Verify host /usr and its exact exposed roots before the read-only bind."""
    usr = Path(usr)
    info = usr.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != trusted_uid or info.st_mode & 0o022:
        raise RuntimeError("Raiz /usr do hospedeiro não é um diretório imutável.")
    allowed = []
    for raw in GUEST_USR_ROOTS:
        root = usr / Path(raw).relative_to("/usr")
        try:
            real = root.resolve(strict=True)
        except OSError:
            continue
        if real != root or not real.is_relative_to(usr):
            continue
        info = root.lstat()
        if not stat.S_ISDIR(info.st_mode) or info.st_uid != trusted_uid or info.st_mode & 0o022:
            raise RuntimeError(f"Raiz {raw} do hospedeiro não é um diretório imutável.")
        for entry in root.iterdir():
            try:
                target = entry.resolve(strict=True)
                target_info = target.lstat()
            except OSError:
                continue
            if target.is_relative_to(usr) and target_info.st_uid != trusted_uid:
                raise RuntimeError(f"Executável do hospedeiro sem dono confiável em {raw}.")
        allowed.append(raw)
    if "/usr/bin" not in allowed:
        raise RuntimeError("Raiz /usr/bin do hospedeiro ausente ou indireta.")
    return tuple(allowed)


def guest_binaries_fixture(path):
    """Adapt only the ephemeral copy so the guest can see read-only host /usr."""
    path = Path(path)
    text = path.read_text(encoding="utf-8")
    marker = "from typing import Iterable\n"
    if text.count(marker) != 1:
        raise ValueError("Binaries fixture marker missing")
    text = text.replace(marker, marker + GUEST_BINARIES_HELPER, 1)
    dir_check = "        stat.S_ISDIR(info.st_mode)\n        and info.st_uid == trusted_uid\n"
    file_check = "        stat.S_ISREG(info.st_mode)\n        and info.st_uid == trusted_uid\n"
    if (text.count(dir_check) != 1 or text.count(file_check) != 1
            or text.count("trusted_uid: int = 0,") != 5):
        raise ValueError("Binaries fixture owner checks missing")
    text = text.replace(dir_check, "        stat.S_ISDIR(info.st_mode)\n        and _guest_owner_ok(root, info.st_uid, trusted_uid, directory=True)\n", 1)
    text = text.replace(file_check, "        stat.S_ISREG(info.st_mode)\n        and _guest_owner_ok(target, info.st_uid, trusted_uid, directory=False)\n", 1)
    text = text.replace("trusted_uid: int = 0,", "trusted_uid: int | None = None,")
    path.write_text(text, encoding="utf-8")


def guest_launcher_fixture(path):
    """Adapt only the copied launcher's Python owner guard for the same guest."""
    path = Path(path)
    text = path.read_text(encoding="utf-8")
    anchor = 'base="$(cd -- "$(dirname -- "$(readlink -f -- "$0")")" && pwd)"\n'
    condition = '    [[ "$uid" == "0" && $(( 8#$mode & 0022 )) -eq 0 ]]\n'
    if text.count(anchor) != 1 or text.count(condition) != 1:
        raise ValueError("Launcher fixture markers missing")
    text = text.replace(anchor, anchor + GUEST_LAUNCHER_HELPER, 1)
    text = text.replace(condition, '    [[ $(( 8#$mode & 0022 )) -eq 0 ]] || return 1\n'
                        '    [[ "$uid" == "0" ]] || _guest_readonly_python "$real" "$uid"\n', 1)
    path.write_text(text, encoding="utf-8")


def gpu_args(node):
    """Bind just renderD* and the read-only PCI attributes Mesa/libdrm need."""
    if not re.fullmatch(r"/dev/dri/renderD[0-9]{3}", str(node)):
        raise ValueError("Use um nó de renderização explícito em /dev/dri, nunca cardN.")
    device = Path(node)
    info = device.lstat()
    if (not stat.S_ISCHR(info.st_mode) or os.major(info.st_rdev) != 226
            or not 128 <= os.minor(info.st_rdev) < 192 or device.name != f"renderD{os.minor(info.st_rdev)}"
            or device.resolve() != device):
        raise ValueError("Nó DRM de renderização inválido.")
    path = (Path("/sys/class/drm") / device.name).resolve(strict=True)
    pci = (path / "device").resolve(strict=True)
    driver = (pci / "driver").resolve(strict=True)
    dev_id = f"226:{os.minor(info.st_rdev)}"
    if (path != pci / "drm" / device.name or (path / "dev").read_text().strip() != dev_id
            or not pci.is_relative_to("/sys/devices") or driver.parent != Path("/sys/bus/pci/drivers")
            or (pci / "subsystem").resolve() != Path("/sys/bus/pci")):
        raise ValueError("Topologia gráfica não suportada neste teste.")
    args = ["--dev-bind", device, device, "--ro-bind", path, path,
            "--symlink", path, f"/sys/dev/char/{dev_id}",
            "--symlink", path, f"/sys/class/drm/{device.name}",
            "--dir", driver, "--symlink", driver, pci/"driver",
            "--symlink", "/sys/bus/pci", pci/"subsystem",
            "--symlink", pci, f"/sys/bus/pci/devices/{pci.name}"]
    for name in ("class", "device", "revision", "subsystem_device", "subsystem_vendor", "vendor", "uevent"):
        args.extend(["--ro-bind", pci / name, pci / name])
    return args


def inject(app, daily=False, ux=False, video=False):
    """Use an ephemeral copy. No QA IPC endpoint exists in installed Ananta."""
    lab = app / "laboratorio"
    shutil.copytree(LAB, lab, ignore=shutil.ignore_patterns("tests", "__pycache__", "*.pyc", ".venv", ".git"),
                    symlinks=True)
    if any(item.is_symlink() for item in lab.rglob("*")):
        raise ValueError("Unexpected symlink in shell copy")
    guest_binaries_fixture(lab/"binaries.py")
    if daily:
        # No QML injection or test-only endpoints in this test. Run exactly
        # the installed UI; only the previous shell and login are simulated.
        shutil.copy(LAB.parent/"ananta-hyprland",app/"ananta-hyprland")
        guest_launcher_fixture(app/"ananta-hyprland")
        shutil.copyfile(FIXTURE/"daily.py", app/"daily.py")
        shutil.copyfile(FIXTURE/"login1.py", app/"login1.py")
        shutil.copyfile(FIXTURE/"Previous.qml",app/"Previous.qml")
        shutil.copyfile(FIXTURE/"TestLock.qml",app/"TestLock.qml")
        shutil.copyfile(FIXTURE/"guest.py",app/"guest.py")
        shutil.copyfile(FIXTURE/"Client.qml",app/"Draft.qml")
        return
    shell = lab/"shell.qml"
    text = shell.read_text()
    mark = "    id: root\n"
    bar = "BarSurface { id:topBar;"
    dock = "    id:shortcutDock\n"
    if text.count(mark) != 1 or text.count(bar) != 1 or text.count(dock) != 1:
        raise ValueError("Desktop probe markers missing")
    probe = (FIXTURE/"Probe.qml.in").read_text()
    if video:
        # Instrument the disposable desktop only. The measurements follow
        # actual sink deliveries, not just MediaPlayer.playbackState.
        probe += (FIXTURE/"VideoProbe.qml.in").read_text()
        shutil.copyfile(FIXTURE/"wallpaper.py", app/"wallpaper.py")
        surface = "WallpaperSurface { id:wallpaper;"
        if text.count(surface) != 1:
            raise ValueError("Wallpaper probe marker missing")
        text = text.replace(surface, surface + " Component.onCompleted: root.testWallpaper=this;")
        for file, marker, insertion in (
            ("FilmSurface.qml", "    id: surface\n", "    property int testFrames: 0\n"),
            ("FilmSurface.qml", "                surface.frameSeen = true\n", "                ++surface.testFrames\n"),
            ("LocalFilm.qml", "    id: movie\n", "    readonly property var testDecoder: decoder.item\n"),
        ):
            path = lab/file
            source = path.read_text()
            if source.count(marker) != 1:
                raise ValueError("Video decoder marker missing")
            path.write_text(source.replace(marker, marker+insertion))
    if ux:
        probe += (FIXTURE/"UXProbe.qml.in").read_text()
        for name in ("ux.py", "ux_services.py"):
            shutil.copyfile(FIXTURE/name, app/name)
        shutil.copyfile(FIXTURE.parent/"tray_sample.py", app/"tray_sample.py")
    shell.write_text(text.replace("import QtQuick\n","import QtQuick\nimport QtTest\nimport QtQuick.Controls as Controls\n",1).replace(mark, mark+probe)
                     .replace(dock, dock+"                    Component.onCompleted:root.testDocks=root.testDocks.filter(Boolean).concat([this])\n")
                     .replace(bar, bar+" Component.onCompleted:root.testBars=root.testBars.filter(Boolean).concat([this.content]);"))
    tools = lab / "DesktopTools.qml"
    mark = "    id: controller\n"
    text = tools.read_text()
    if text.count(mark) != 1:
        raise ValueError("Missing overlay reference in lab copy")
    tools.write_text(text.replace(mark, mark + "    readonly property Item probeOverlay:overlayKeys\n"))
    # Expose diagnostics only to the private QTest harness. Never return the
    # selector map, the IPC payload or a native object from the adapter.
    for file, marker, probe in (
        ("SessionContext.qml","    id: ctx\n",
         "    function probeActions():var { return adapter.item?.probeActions() || {} }\n"),
        ("adapters/hyprland/Adapter.qml","    id: root\n","""
    function probeActions():var {
        const drops={}
        const live=binding.model.windowTargets(sessionContext,native.item,snapshot.generation,drops)
        const rows=Array.from(native.item?.toplevels || [])
        const areas=Array.from(native.item?.workspaces || []).map(w=>w?.lastIpcObject)
        return {eligible:live.size, drops, reason:lastReason,
                partial:rows.filter(w=>!w?.lastIpcObject?.address).length,
                numbered:areas.filter(a=>a?.type==="normal" && Number.isInteger(a.id)
                    && a.id>0 && a.address===String(a.id)).length}
    }
""")):
        path=lab/file
        source=path.read_text()
        if source.count(marker)!=1:
            raise ValueError("Missing action probe marker")
        path.write_text(source.replace(marker,marker+probe))
    shutil.copyfile(LAB.parent/"abrir.sh",app/"abrir.sh")
    (app/"client").mkdir()
    shutil.copyfile(FIXTURE/"Client.qml", app/"client/shell.qml")
    shutil.copyfile(FIXTURE/"guest.py", app/"guest.py")


def run(node, evidence=None, delta=False, video=False, daily=False, ux=False):
    group = Path("/sys/fs/cgroup") / Path("/proc/self/cgroup").read_text().strip().split("::",1)[1].lstrip("/")
    cap = 1024
    if (not group.name.startswith("ananta-test-") or int((group/"memory.max").read_text()) > cap*1024**2
            or (group/"memory.swap.max").read_text().strip() != "0" or os.getenv("WAYLAND_DISPLAY")
            or os.getenv("DISPLAY") or os.getenv("DBUS_SESSION_BUS_ADDRESS") or os.getuid() == 0):
        raise RuntimeError("Execute via testar-portabilidade.py em grupo privado.")
    if node!="/dev/dri/renderD128":
        raise ValueError("Apenas o nó de renderização 226:128 foi autorizado.")
    gpu = gpu_args(node)
    if sum((delta, video, daily, ux)) > 1:
        raise ValueError("Use apenas um ensaio por convidado.")
    if evidence is not None and (not evidence.is_absolute() or evidence.exists()):
        raise ValueError("Informe uma nova pasta de capturas.")
    with tempfile.TemporaryDirectory(dir="/tmp", prefix="ananta-hypr-") as stage:
        work = Path(stage)
        app = work/"app"
        out = work/"shots"
        out.mkdir()
        inject(app, daily, ux, video)
        command = ["/usr/bin/bwrap", "--unshare-all", "--unshare-user", "--disable-userns",
                   "--new-session", "--die-with-parent", "--ro-bind", "/usr", "/usr",
                   "--symlink", "usr/bin", "/bin", "--symlink", "usr/lib", "/lib",
                   "--symlink", "usr/lib", "/lib64", "--proc", "/proc", "--dir", "/dev", "--tmpfs", "/dev/shm",
                   "--dev-bind", "/dev/null", "/dev/null", "--dev-bind", "/dev/zero", "/dev/zero",
                   "--dev-bind", "/dev/random", "/dev/random", "--dev-bind", "/dev/urandom", "/dev/urandom",
                   "--symlink", "/proc/self/fd", "/dev/fd", "--symlink", "/proc/self/fd/0", "/dev/stdin",
                   "--symlink", "/proc/self/fd/1", "/dev/stdout", "--symlink", "/proc/self/fd/2", "/dev/stderr",
                   "--tmpfs", "/tmp", "--dir", "/run", "--dir", "/etc/fonts", "--dir", "/sys",
                   *gpu, "--ro-bind", app, BASE, "--bind", out, "/proof",
                   "--clearenv", "--setenv", "PATH", "/usr/bin:/bin", "--chdir", "/tmp",
                   "/usr/bin/python3", "-ISBu", BASE+"/guest.py", str(node)]
        if daily:
            command.append("--daily")
        elif ux:
            command.append("--ux")
        elif delta:
            command.append("--delta")
        elif video:
            command.append("--video")
        result = subprocess.run(command, stdin=subprocess.DEVNULL, timeout=110 if ux else 76)
        # Preserve only completed 1080p frames of this synthetic guest on a
        # partial differential result. An image is not the test verdict.
        if evidence and (not result.returncode or delta or daily or ux or video):
            evidence.mkdir(mode=0o700)
            for name in (DAILY_SHOTS if daily else UX_SHOTS if ux else DELTA_SHOTS if delta else VIDEO_SHOTS if video else SHOTS):
                file = out/(name+".png")
                if result.returncode and not file.exists():
                    continue
                if file.is_symlink() or not file.is_file() or not 1000 < file.stat().st_size < 12*1024*1024:
                    raise RuntimeError("Captura de teste ausente ou inválida.")
                with file.open("rb") as src:
                    head=src.read(24)
                    if (daily or delta or ux or video) and (head[:8]!=b"\x89PNG\r\n\x1a\n" or
                                  head[16:24]!=struct.pack(">II",1920,1080)):
                        raise RuntimeError("Esperava captura PNG nativa de 1920x1080.")
                    src.seek(0)
                    with (evidence/file.name).open("xb") as dest:
                        shutil.copyfileobj(src,dest)
        if result.returncode:
            raise SystemExit(f"Hyprland privado encerrou com código {result.returncode}.")


if __name__ == "__main__":
    target = os.getenv("ANANTA_TEST_SHOTS")
    run(os.environ["ANANTA_TEST_RENDER"], Path(target) if target else None, os.getenv("ANANTA_TEST_DELTA")=="1",
        os.getenv("ANANTA_TEST_VIDEO")=="1", os.getenv("ANANTA_TEST_DAILY")=="1",
        os.getenv("ANANTA_TEST_UX")=="1")

