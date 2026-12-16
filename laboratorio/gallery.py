"""Fetch a curated end4-pC look into the shell's own cache, on request only.

The manifest pins repository revisions, paths, sizes and Git blob IDs. No
remote setting, command, shortcut, template or application gets executed.
"""
from __future__ import annotations

import concurrent.futures
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import tempfile
from urllib.parse import quote
from urllib.request import urlopen

_HERE = str(Path(__file__).resolve().parent)
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
from end4_presets import scan

CATALOG = json.loads(Path(__file__).with_suffix(".json").read_text(encoding="utf-8"))
CACHE = Path(os.environ.get("JAY_PREVIEW_GALLERY") or
             Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "mafu-shell" / "end4")
REPOS = {"Blapples/wallpapers", "pctrade/end4-pCpresets"}
EXTENSIONS = {".png", ".webp", ".jpg", ".jpeg", ".json"}
MAX_BYTES = 32 * 1024 ** 2
EXTRA_INDEX = "catalog-extra.json"
MAX_EXTRA_BYTES = 4 * 1024 ** 2
TREE_API = "https://api.github.com/repos/{}/git/trees/HEAD?recursive=1"


def _safe_rel(rel) -> bool:
    if not isinstance(rel, str) or not 0 < len(rel) <= 512:
        return False
    if rel.startswith("/") or rel.endswith("/") or "\\" in rel or any(ord(c) < 32 or ord(c) == 127 for c in rel):
        return False
    return all(part not in {"", ".", ".."} for part in rel.split("/"))


def _allowed(rel: str) -> bool:
    return Path(rel).suffix in EXTENSIONS


def _valid_entry(key, source) -> bool:
    if (not isinstance(key, str) or not key or len(key) > 160 or Path(key).name != key
            or key in {".", "..", "assets"} or key + ".json" == EXTRA_INDEX
            or any(ord(c) < 32 or ord(c) == 127 for c in key)):
        return False
    if not isinstance(source, dict):
        return False
    repo = source.get("repo")
    revision = source.get("revision")
    author = source.get("author")
    files = source.get("files")
    if (repo not in REPOS or not isinstance(revision, str) or not re.fullmatch(r"[a-f0-9]{40}", revision)
            or not isinstance(author, str) or not author.strip() or not isinstance(files, dict) or not files):
        return False
    basenames = set()
    configs = 0
    for rel, meta in files.items():
        if not _safe_rel(rel) or not _allowed(rel):
            return False
        if not isinstance(meta, (list, tuple)) or len(meta) != 2:
            return False
        size, digest = meta
        if (not isinstance(size, int) or isinstance(size, bool) or not 0 < size <= MAX_BYTES
                or not isinstance(digest, str) or not re.fullmatch(r"[a-f0-9]{40}", digest)):
            return False
        base = rel.rsplit("/", 1)[-1]
        if base in basenames:
            return False
        basenames.add(base)
        if rel.endswith(".json"):
            configs += 1
    return configs == 1


def checked(data: bytes, size: int, digest: str) -> bool:
    header = f"blob {size}\0".encode("ascii")
    return len(data) == size and hashlib.sha1(header + data, usedforsecurity=False).hexdigest() == digest


def _extra_path(cache: Path) -> Path:
    return Path(cache) / EXTRA_INDEX


def _load_extra(cache: Path) -> dict:
    path = _extra_path(cache)
    try:
        if not path.is_file() or path.is_symlink() or path.stat().st_size > MAX_EXTRA_BYTES:
            return {}
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError, RecursionError):
        return {}
    if not isinstance(data, dict):
        return {}
    result = {}
    for key, source in list(data.items())[:2000]:
        if key not in CATALOG and _valid_entry(key, source):
            result[key] = source
    return result


def _write_extra(cache: Path, entries: dict) -> None:
    cache = Path(cache)
    if not isinstance(entries, dict) or len(entries) > 2000:
        raise ValueError("Índice de temas grande demais")
    try:
        encoded = json.dumps(entries, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    except (TypeError, ValueError, RecursionError) as exc:
        raise ValueError("Índice de temas inválido") from exc
    if len(encoded) > MAX_EXTRA_BYTES:
        raise ValueError("Índice de temas grande demais")
    cache.mkdir(mode=0o700, parents=True, exist_ok=True)
    target = _extra_path(cache)
    if target.is_symlink() or target.resolve() != cache.resolve() / EXTRA_INDEX:
        raise ValueError("Índice de temas inválido")
    temp = None
    try:
        with tempfile.NamedTemporaryFile("wb", dir=cache, delete=False) as stream:
            temp = Path(stream.name)
            stream.write(encoded)
            stream.flush()
            os.fsync(stream.fileno())
        if target.is_symlink():
            raise ValueError("Índice de temas inválido")
        temp.replace(target)
    finally:
        if temp:
            temp.unlink(missing_ok=True)


def _fetch(source: dict, rel: str, dest: Path) -> None:
    size, digest = source["files"][rel]
    if (not 0 < size <= MAX_BYTES or dest.suffix not in EXTENSIONS
            or not _safe_rel(rel)):
        raise ValueError("Arquivo de tema inválido")
    if dest.is_file() and not dest.is_symlink() and dest.stat().st_size == size and checked(dest.read_bytes(), size, digest):
        return
    url = "https://raw.githubusercontent.com/{}/{}/{}".format(
        source["repo"], source["revision"], quote(rel))
    with urlopen(url, timeout=22) as stream:
        data = stream.read(size + 1)
    if not checked(data, size, digest):
        raise ValueError("O arquivo diverge da versão esperada")
    if dest.suffix == ".json":
        json.loads(data)
    temp = None
    try:
        with tempfile.NamedTemporaryFile(dir=dest.parent, delete=False) as stream:
            temp = Path(stream.name)
            stream.write(data)
        temp.replace(dest)
    finally:
        if temp:
            temp.unlink(missing_ok=True)


def install(key: str, cache: Path = CACHE) -> None:
    source = CATALOG.get(key)
    if source is None:
        source = _load_extra(cache).get(key)
    if source is None:
        raise KeyError(key)
    if not _valid_entry(key, source):
        raise ValueError("Origem do tema inválida")
    cache = Path(cache)
    cache_root = cache.resolve()
    assets = cache / "assets"
    folder = assets / key
    expected_folder = cache_root / "assets" / key
    if assets.resolve() != cache_root / "assets" or folder.resolve() != expected_folder:
        raise ValueError("Pasta do tema inválida")
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    if assets.resolve() != cache_root / "assets" or folder.resolve() != expected_folder:
        raise ValueError("Pasta do tema inválida")
    config, = [rel for rel in source["files"] if rel.endswith(".json")]
    paths = [rel for rel in source["files"] if rel != config]
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
        work = [pool.submit(_fetch, source, rel, folder / Path(rel).name) for rel in paths]
        for task in work:
            task.result()
    # Publishing JSON last means an incomplete download never becomes a look.
    _fetch(source, config, cache / (key + ".json"))


def catalog(cache: Path = CACHE) -> list[dict]:
    local = {item["id"]: item for item in scan(cache)}
    entries = list(CATALOG.items()) + [
        (key, source) for key, source in _load_extra(cache).items() if key not in CATALOG
    ]
    result = []
    for key, source in entries:
        name = {"maomao":"Maomao v1", "maomao v2":"Maomao v2",
                "pctrade--Cealetia-Replica":"Caelestia Replica"}.get(key)
        item = local.get(key, {"id":key, "name":key.split("--")[-1].replace("_"," ").replace("-"," ").title()})
        result.append(dict(item, name=name or item["name"], remote=True,
                           adjustments=source.get("adjustments", {}),
                           author=source["author"], bytes=sum(f[0] for f in source["files"].values()),
                           repo=source["repo"], downloaded=key in local))
    return result


def _tree_payload(repo: str) -> dict:
    if repo not in REPOS:
        raise ValueError("Origem do tema inválida")
    with urlopen(TREE_API.format(repo), timeout=22) as stream:
        data = stream.read(8 * 1024 ** 2 + 1)
    if len(data) > 8 * 1024 ** 2:
        raise ValueError("Resposta grande demais")
    payload = json.loads(data.decode("utf-8"))
    if not isinstance(payload, dict) or not isinstance(payload.get("tree"), list):
        raise ValueError("Resposta inválida")
    if payload.get("truncated") is True:
        raise ValueError("Resposta truncada")
    return payload


def _pinned(repo: str) -> str:
    revisions = [source.get("revision") for source in CATALOG.values()
                 if isinstance(source, dict) and source.get("repo") == repo
                 and isinstance(source.get("revision"), str)
                 and re.fullmatch(r"[a-f0-9]{40}", source["revision"])]
    return revisions[0] if revisions else ""


def _tree_themes(repo: str, payload: dict, revision: str, author: str) -> dict:
    grouped: dict[str, dict] = {}
    invalid: set[str] = set()
    for item in payload.get("tree", [])[:50000]:
        if not isinstance(item, dict) or item.get("type") != "blob":
            continue
        rel = item.get("path")
        if not _safe_rel(rel):
            continue
        parts = rel.split("/")
        if len(parts) < 3 or parts[0] != "presets" or parts[1] in {"", ".", ".."}:
            continue
        directory = parts[1]
        if not _allowed(rel):
            continue
        if len(parts) == 3 and rel.endswith(".json"):
            pass
        elif rel.endswith(".json"):
            invalid.add(directory)
            continue
        size = item.get("size")
        sha = item.get("sha")
        if (not isinstance(size, int) or isinstance(size, bool) or not 0 < size <= MAX_BYTES
                or not isinstance(sha, str) or not re.fullmatch(r"[a-f0-9]{40}", sha)):
            invalid.add(directory)
            continue
        base = parts[-1]
        files = grouped.setdefault(directory, {})
        if base in {name.rsplit("/", 1)[-1] for name in files}:
            invalid.add(directory)
            continue
        files[rel] = [size, sha]
    entries = {}
    prefix = "pctrade--" if repo == "pctrade/end4-pCpresets" else ""
    for directory, files in grouped.items():
        if directory in invalid:
            continue
        configs = [rel for rel in files if rel.endswith(".json")]
        if len(configs) != 1:
            continue
        key = prefix + directory
        if key in CATALOG:
            continue
        source = {"repo": repo, "revision": revision, "author": author, "files": files}
        if _valid_entry(key, source):
            entries[key] = source
    return entries


def refresh(cache: Path = CACHE) -> dict:
    """Explicit opt-in: look up themes in the allowlisted GitHub trees.

    Never called by catalog() or install(). Only allows the two curated
    repositories, pinned-size Git blobs and the same media/JSON extensions
    accepted by the downloader.
    """
    cache = Path(cache)
    existing = _load_extra(cache)
    discovered: dict[str, dict] = {}
    for repo in sorted(REPOS):
        payload = _tree_payload(repo)
        tree_sha = payload.get("sha")
        revision = (tree_sha if isinstance(tree_sha, str) and re.fullmatch(r"[a-f0-9]{40}", tree_sha)
                    else _pinned(repo))
        if not revision:
            continue
        author = repo.split("/", 1)[0]
        for key, source in _tree_themes(repo, payload, revision, author).items():
            if key in CATALOG or key in existing or key in discovered:
                continue
            discovered[key] = source
    merged = dict(existing)
    merged.update(discovered)
    _write_extra(cache, merged)
    return discovered


def main(args: list[str]) -> int:
    try:
        if args and args[0] == "--refresh":
            found = refresh()
            result = {"ok":True, "items":catalog(), "refreshed":len(found), "error":""}
        else:
            if args:
                install(args[0])
            result = {"ok":True, "items":catalog(), "error":""}
    except (KeyError, ValueError, OSError, RuntimeError):
        result = {"ok":False, "items":[], "error":"Não consegui baixar o estilo. Confira a conexão e tente de novo."}
    print(json.dumps(result, ensure_ascii=False, separators=(",",":")))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
