#!/usr/bin/env python3
"""Prepare e confira uma versão da Ananta. A troca para o próximo login é manual."""
from __future__ import annotations

import argparse
import fcntl
import hashlib
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
PREFIX = Path("/usr/local")
BASE = PREFIX / "lib/ananta-jay"
ENTRY = PREFIX / "share/wayland-sessions/ananta-jay.desktop"
START = PREFIX / "bin/ananta-jay"


sys.path.insert(0, str(HERE.parent / "laboratorio"))
from release_bundle import _digest, _manifest, _plain, verify
from daily_install import RELEASE_FILES
from binaries import resolve_jay


def stage(dest: Path, jay: Path) -> str:
    lab = HERE.parent / "laboratorio"
    _plain(lab)
    if dest.resolve().is_relative_to(lab):
        raise ValueError("Prepare a candidata fora do laboratório.")
    dest.mkdir()
    shutil.copytree(lab, dest / "laboratorio", symlinks=True, copy_function=shutil.copy,
                    ignore=shutil.ignore_patterns("tests", "__pycache__", "*.pyc", ".lock", ".venv", ".git"))
    for name in RELEASE_FILES:
        source = HERE.parent / name
        if source.is_file():
            _plain(source)
            (dest / name).parent.mkdir(exist_ok=True)
            shutil.copyfile(source, dest / name)
    (dest / "bin").mkdir()
    shutil.copyfile(jay, dest / "bin/jay")
    for name in ("BUILD", "LICENSE"):
        source = jay.parent.parent / name
        if source.is_symlink():
            raise ValueError(f"Metadados indiretos do Jay: {source}")
        if source.is_file():
            shutil.copyfile(source, dest / ("LICENSE.jay" if name == "LICENSE" else name))
    if not (dest / "BUILD").exists():
        (dest / "BUILD").write_text("Jay · build local\n", encoding="utf-8")
    data = _manifest(dest, normalize=True)
    manifest = dest / "SHA256SUMS"
    manifest.write_bytes(data)
    manifest.chmod(0o644)
    return hashlib.sha256(data).hexdigest()


def prepare(jay: Path, candidates: Path | None = None) -> str:
    if not jay.is_file() or not os.access(jay, os.X_OK):
        raise ValueError("Indique o executável do Jay com --jay.")
    if candidates is not None:
        _plain(candidates)
        if candidates.absolute().is_relative_to(HERE.parent / "laboratorio"):
            raise ValueError("Guarde as candidatas fora do laboratório.")
        candidates.mkdir(mode=0o700, parents=True, exist_ok=True)
    bash = shutil.which("bash") or "/usr/bin/bash"
    with tempfile.TemporaryDirectory(prefix=".ananta-", dir=candidates) as directory:
        home = Path(directory).absolute()
        bundle = home / "bundle"
        digest = stage(bundle, jay)
        # Do not inherit the desktop bus, custom XDG paths, Python paths, or session tag.
        env = dict(HOME=str(home), TMPDIR=str(home), XDG_RUNTIME_DIR=str(home),
                   PATH="/usr/local/bin:/usr/bin:/bin:/run/current-system/sw/bin:/run/wrappers/bin",
                   MAFU_JAY=str(bundle / "bin/jay"),
                   PYTHONDONTWRITEBYTECODE="1")
        for command in ([bash, "-n", HERE / "ananta-jay"],
                        [env["MAFU_JAY"], "version"],
                        [sys.executable, "-B", bundle / "laboratorio/session.py", "--diagnostico"]):
            subprocess.run(command, check=True, cwd=home, env=env)
        verify(bundle, digest)
        if candidates is not None:
            target = candidates / digest
            if os.path.lexists(target):
                verify(target, digest)
            else:
                bundle.rename(target)
        return digest


def candidate(candidates: Path, digest: str) -> Path:
    bundle = candidates / _digest(digest)
    verify(bundle, digest)
    return bundle


def current(base: Path) -> str | None:
    _plain(base / "releases")
    try:
        link = os.readlink(base / "current")
    except FileNotFoundError:
        return None
    if not re.fullmatch("releases/[0-9a-f]{16}", link):
        raise ValueError("Destino de current inválido.")
    digest = verify(base / link)
    if link != "releases/" + digest[:16]:
        raise ValueError("O ID em current não corresponde à distribuição.")
    return digest


def previous(base: Path, digest: str) -> str | None:
    record = base / (".anterior-" + _digest(digest))
    if not os.path.lexists(record):
        return None
    if not stat.S_ISREG(record.lstat().st_mode):
        raise ValueError("Registro da versão anterior inválido.")
    return _digest(record.read_text(encoding="ascii").removesuffix("\n"))


def select_release(base: Path, digest: str, expected: str, *, candidates: Path | None = None) -> None:
    """Select an exact candidate, or roll back to the recorded predecessor."""
    _plain(base)
    target = base / "releases" / _digest(digest)[:16]
    fd = os.open(base, os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if current(base) != _digest(expected) or digest == expected:
            raise ValueError("Base ausente, desatualizada ou já selecionada. Confira --estado.")
        with tempfile.TemporaryDirectory(prefix=".ananta-", dir=base) as directory:
            tmp = Path(directory)
            if candidates is None:
                if previous(base, expected) != digest:
                    raise ValueError("A versão informada não é a anterior.")
            else:
                source = candidate(candidates, digest)
                if not os.path.lexists(target):
                    staged = tmp / "release"
                    shutil.copytree(source, staged, symlinks=True, copy_function=shutil.copy)
                    verify(staged, digest)
                    staged.rename(target)
            verify(target, digest)
            # A failed final rename must leave the current release's rollback intact.
            (tmp / "previous").write_text(expected + "\n", encoding="ascii")
            (tmp / "next").symlink_to(target.relative_to(base))
            os.replace(tmp / "previous", base / (".anterior-" + digest))
            os.replace(tmp / "next", base / "current")
    finally:
        os.close(fd)


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--preparar", action="store_true", help="Verifica e guarda a candidata pelo SHA-256.")
    mode.add_argument("--verificar", nargs="?", type=_digest, metavar="SHA",
                      help="Sem SHA, faz diagnóstico temporário. Com SHA, confere a candidata sem executá-la.")
    mode.add_argument("--estado", action="store_true", help="Mostra a seleção para o próximo login.")
    mode.add_argument("--promover", metavar="SHA", help="Seleciona uma candidata verificada.")
    mode.add_argument("--reverter", metavar="SHA", help="Volta à distribuição anterior.")
    parser.add_argument("--jay", type=Path,
                        default=Path(os.environ.get("MAFU_JAY") or resolve_jay() or "jay"))
    parser.add_argument("--candidatas", type=Path, default=Path.home() / ".local/state/ananta-jay/candidatas")
    parser.add_argument("--prefixo", type=Path, default=PREFIX, help="Prefixo existente (padrão: /usr/local).")
    parser.add_argument("--base", metavar="SHA", help="SHA-256 esperado em current, obrigatório na troca.")
    args = parser.parse_args()
    if not os.geteuid():
        parser.error("Rode no seu usuário, sem elevação.")
    prefix = args.prefixo.expanduser().absolute()
    # On AerynOS only the standard OS alias /usr/local -> /var/local is expected.
    # Do not follow arbitrary links inside the installation or test prefixes.
    if prefix == Path("/usr/local") and prefix.resolve() == Path("/var/local"):
        prefix = Path("/var/local")
    base = prefix / "lib/ananta-jay"
    candidates = args.candidatas.expanduser().absolute()
    if args.promover is not None or args.reverter is not None:
        if not args.base:
            parser.error("A troca exige --base com o SHA-256 completo da seleção atual.")
        if args.promover is not None:
            select_release(base, args.promover, args.base, candidates=candidates)
        else:
            select_release(base, args.reverter, args.base)
        print(f"Próximo login: {args.promover or args.reverter}\nAnterior: {args.base}")
    elif args.base is not None:
        parser.error("--base só vale com --promover ou --reverter.")
    elif args.estado:
        selected = current(base)
        print("Próximo login:", selected or "sem seleção")
        print("Anterior:", (previous(base, selected) if selected else None) or "sem registro")
    elif args.verificar:
        print("Candidata conferida:", candidate(candidates, args.verificar))
    elif args.preparar:
        if candidates.resolve().is_relative_to(base.resolve()):
            parser.error("Mantenha as candidatas fora da instalação.")
        selected = current(base)
        digest = prepare(args.jay.expanduser().resolve(), candidates)
        print(f"Candidata: {candidates / digest}\nSHA-256: {digest}\nBase: {selected or 'sem seleção'}")
    else:
        print("Versão verificada (temporária):", prepare(args.jay.expanduser().resolve()))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        sys.exit(str(exc))
