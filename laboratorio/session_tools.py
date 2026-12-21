"""Build native helpers for the Ananta launch session.

No extra capabilities are granted to Quickshell. An unavailable optional
dependency leaves its control disabled, without preventing the session.
"""
from __future__ import annotations

import os
from pathlib import Path
import shlex
import stat
import subprocess
import tempfile

import binaries

HERE = Path(__file__).resolve().parent
ENV = ("ANANTA_WORKSPACE_HELPER", "ANANTA_CLIPBOARD_HELPER", "ANANTA_GAMMA_HELPER", "ANANTA_GRIM",
       "ANANTA_RECORDER", "ANANTA_WL_COPY", "ANANTA_CLIP_IMAGES", "ANANTA_HARDWARE", "ANANTA_PREVIEW_JAY", "ANANTA_PREVIEW_CROP")
NATIVE = {
    "clipboard": ("clipboard_agent.c", "ext-data-control-v1", "data-control"),
    "gamma": ("display_gamma.c", "wlr-gamma-control-unstable-v1", "gamma-control-manager"),
}


def build(kind: str, directory: Path) -> Path:
    """Only publish a complete helper, at a stable path."""
    source, stem, _ = NATIVE[kind]
    directory = directory / "ananta-tools"
    directory.mkdir(mode=0o700, exist_ok=True)
    info = directory.lstat()
    if (not directory.is_absolute() or not stat.S_ISDIR(info.st_mode)
            or info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) != 0o700):
        raise ValueError("a pasta de ferramentas deve ser particular")
    dest = directory.resolve() / ("ananta-" + kind)
    with tempfile.TemporaryDirectory(dir=directory) as temp:
        work = Path(temp)
        env = {"PATH": binaries.trusted_path() or "/usr/bin:/bin", "TMPDIR": temp, "LC_ALL": "C"}

        def run(*args):
            proc = subprocess.run(args, cwd=work, env=env, check=True, stdin=subprocess.DEVNULL,
                                  capture_output=True, text=True, timeout=20)
            return proc.stdout.strip()

        xml = HERE / "protocols" / (stem + ".xml")
        if kind == "clipboard":
            base = Path(run("pkg-config", "--variable=pkgdatadir", "wayland-protocols"))
            xml = base / "staging" / stem.removesuffix("-v1") / (stem + ".xml")
        flags = shlex.split(run("pkg-config", "--cflags", "--libs", "wayland-client"))
        run("wayland-scanner", "client-header", xml, stem + "-client-protocol.h")
        run("wayland-scanner", "private-code", xml, "protocol.c")
        run("cc", "-std=gnu11", "-O2", "-Wall", "-Wextra", "-Werror", "-D_FORTIFY_SOURCE=2",
            "-fstack-protector-strong", "-I.", HERE / source, "protocol.c", *flags, "-lm", "-o", "agent")
        (work / "agent").chmod(0o500)
        os.replace(work / "agent", dest)
    return dest
