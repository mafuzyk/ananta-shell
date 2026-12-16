"""Optional, disposable Jay preview helper. The installed shell never gains capture access."""
from __future__ import annotations

import os
from pathlib import Path
import shlex
import stat
import subprocess
import sys
import tempfile

_HERE = str(Path(__file__).resolve().parent)
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
from jay_config import tomlkit
import binaries
import bindings

HERE = Path(__file__).resolve().parent
PROTOCOLS = ("ext-foreign-toplevel-list", "ext-image-capture-source", "ext-image-copy-capture")
OPT_IN = "JAY_WINDOW_PREVIEWS"


def build(runtime: Path) -> Path:
    """Compile serially into a new 0700 directory; never use a public or cached helper."""
    if not runtime.is_absolute() or runtime != runtime.resolve():
        raise ValueError("runtime inválido")
    info = runtime.stat()
    if info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) != 0o700:
        raise ValueError("o diretório da prévia deve ser particular")
    folder = runtime / "jay-miniaturas"
    folder.mkdir(mode=0o700)
    binary = folder / "window-preview"
    env = {"PATH": binaries.trusted_path() or "/usr/bin:/bin", "TMPDIR": str(folder), "LC_ALL": "C"}

    def run(*args):
        result = subprocess.run(args, cwd=folder, env=env, check=True, stdin=subprocess.DEVNULL,
                                capture_output=True, text=True, timeout=20)
        return result.stdout.strip()

    protocols = Path(run("pkg-config", "--variable=pkgdatadir", "wayland-protocols")) / "staging"
    flags = shlex.split(run("pkg-config", "--cflags", "--libs", "wayland-client", "libpng"))
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        generated = Path(tmp)
        sources = [HERE / "window_preview.c"]
        for name in PROTOCOLS:
            stem = name + "-v1"
            xml = protocols / name / (stem + ".xml")
            run("wayland-scanner", "client-header", xml, generated / (stem + ".h"))
            sources.append(generated / (stem + ".c"))
            run("wayland-scanner", "private-code", xml, sources[-1])
        run("cc", "-std=gnu11", "-O2", "-Wall", "-Wextra", "-Werror", "-D_FORTIFY_SOURCE=2",
            "-fstack-protector-strong", "-I", generated, *sources, *flags, "-o", binary)
    binary.chmod(0o500)
    return binary


def enable(doc, runtime: Path) -> None:
    """Only for a fresh private nested compositor. Never rewrites a session file."""
    launch = doc["on-graphics-initialized"]["exec"]
    if launch.get("tag") != bindings.TAG or launch.get("args") != ["-n", "-p", str(bindings.HERE)]:
        raise ValueError("inicialização de shell inesperada")
    clients = doc["clients"]
    if len(clients) != 1 or clients[0]["match"].get("tag") != bindings.TAG:
        raise ValueError("perfil de teste inesperado")
    helper = build(runtime)
    rule = tomlkit.table()
    rule["match"] = bindings.inline({"tag": bindings.TAG, "exe": str(helper)})
    rule["capabilities"] = ["foreign-toplevel-list", "screencopy"]
    clients.append(rule)
    launch["env"][OPT_IN] = "1"
