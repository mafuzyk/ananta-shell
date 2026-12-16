#!/usr/bin/env python3
"""Local name search for the launcher (stdlib only, Python 3.11+).

CLI:
    python3 -ISB launcher_files.py

Reads exactly one JSON line from stdin::

    {"folders":["/home/user/Documentos"],"query":"relatorio",
     "files":true,"dirs":true,"hidden":false,"limit":12,"depth":5}

and writes exactly one JSON line to stdout::

    {"ok":true,"partial":false,"reason":"",
     "items":[{"name":"Relatório.pdf","path":"/home/user/Documentos/Relatório.pdf",
               "dir":false,"subtitle":"~/Documentos"}]}

Contract:
- No configured folders (missing, null or []) returns ok=true with no items
  and performs zero filesystem queries. No persistent index is written.
- Folders are authorized only when absolute, strictly below the physical HOME
  (HOME resolved through realpath), at most six, without "." or ".." segments,
  control/format/escape characters, symlinks or symlinked ancestors. The
  physical HOME itself is refused. Folders on another filesystem than HOME
  are refused.
- The walk never follows symlinks, stays on HOME's filesystem, never probes
  /proc, /dev or /sys, reads no file contents, lists only regular files and
  directories, discards .git/node_modules/cache directories, ignores hidden
  entries unless hidden=true, and never suggests .desktop or executable files.
- Name search is accent-insensitive and case-insensitive, supports multiple
  whitespace-separated terms (all must occur), requires at least two valid
  alphanumeric characters (query at most 128 characters), and orders results
  exact > prefix > contains with deterministic tie-breaking.
- Scan time is bounded to SCAN_BUDGET_SECONDS (~220 ms), entries to
  MAX_ENTRIES, directories opened to MAX_DIRS and depth to MAX_DEPTH.
  OSError is tolerated. partial=true means the answer may be incomplete
  (time/entry/directory budget, an I/O error, or more matches than limit).
- validate_target(path, folders) revalidates a candidate before any external
  opener is invoked. It only inspects metadata and never opens/reads a
  regular file, launches programs or changes state.

Reason codes: "" (success), "bad-request", "invalid-query",
"too-many-folders", "invalid-folder", "internal-error".
Exit status is 0 only when ok=true.
"""
from __future__ import annotations

import json
import os
import stat
import sys
import time
import unicodedata

MAX_FOLDERS = 6
MIN_QUERY_VALID_CHARS = 2
MAX_QUERY_CHARS = 128
DEFAULT_LIMIT = 12
MAX_LIMIT = 50
DEFAULT_DEPTH = 5
MAX_DEPTH = 8
MAX_PATH_CHARS = 4096
MAX_INPUT_BYTES = 65536

SCAN_BUDGET_SECONDS = 0.220
MAX_ENTRIES = 4000
MAX_DIRS = 500

HOME_ENV = "HOME"
BLOCKED_PREFIXES = ("/proc", "/dev", "/sys")
NOISE_DIR_NAMES = frozenset({
    ".git", ".hg", ".svn", "node_modules", "__pycache__",
    ".cache", "cache", "caches",
    ".pytest_cache", ".mypy_cache", ".ruff_cache", ".tox",
    ".npm", ".yarn", ".pnpm-store", ".cargo", ".gradle",
})

O_DIR_FLAGS = (
    os.O_RDONLY
    | getattr(os, "O_DIRECTORY", 0)
    | getattr(os, "O_NOFOLLOW", 0)
    | getattr(os, "O_CLOEXEC", 0)
)


def _failure(reason: str) -> dict:
    return {"ok": False, "partial": False, "reason": reason, "items": []}


def _success(items: list, partial: bool = False) -> dict:
    return {
        "ok": True,
        "partial": bool(partial),
        "reason": "",
        "items": items,
    }


def _has_control(text: str) -> bool:
    for ch in text:
        if unicodedata.category(ch) in ("Cc", "Cf", "Cs"):
            return True
    return False


def _path_syntax(raw) -> str | None:
    """Return the clean absolute path, or None when Policy rejects it."""
    if type(raw) is not str or not raw or len(raw) > MAX_PATH_CHARS:
        return None
    if not raw.startswith("/"):
        return None
    if "\\" in raw or _has_control(raw):
        return None
    for segment in raw.split("/"):
        if segment in (".", ".."):
            return None
    try:
        norm = os.path.normpath(raw)
    except (TypeError, ValueError):
        return None
    if norm == "/" or not norm.startswith("/"):
        return None
    # Reject non-canonical spellings such as //, /./ or /../; a single
    # trailing slash is tolerated and removed.
    if norm != raw and norm != raw.rstrip("/"):
        return None
    if norm.endswith("//"):
        return None
    return norm


def _in_blocked(path: str) -> bool:
    for prefix in BLOCKED_PREFIXES:
        if path == prefix or path.startswith(prefix + "/"):
            return True
    return False


def physical_home(home: str | None = None) -> str | None:
    """Physical HOME (realpath of the explicit home or the HOME env var)."""
    if home is None:
        home = os.environ.get(HOME_ENV)
    norm = _path_syntax(home)
    if norm is None or _in_blocked(norm):
        return None
    try:
        real = os.path.realpath(norm)
    except (OSError, ValueError):
        return None
    if type(real) is not str or not real.startswith("/") or real == "/":
        return None
    if "\\" in real or _has_control(real) or _in_blocked(real):
        return None
    if real != norm:
        cleaned = _path_syntax(real)
        if cleaned is None or cleaned != real:
            return None
    return real


def _relative_parts(path: str, home_real: str) -> list[str] | None:
    if path == home_real:
        return None
    prefix = home_real.rstrip("/") + "/"
    if not path.startswith(prefix):
        return None
    rel = path[len(prefix):]
    if not rel:
        return None
    parts = rel.split("/")
    if any(part in ("", ".", "..") for part in parts):
        return None
    return parts


def _close_fd(fd: int | None) -> None:
    if fd is None:
        return
    try:
        os.close(fd)
    except OSError:
        pass


def _close_iter(it) -> None:
    if it is None:
        return
    try:
        it.close()
    except Exception:
        pass


def _close_roots(roots: list) -> None:
    for _, fd, _ in roots:
        _close_fd(fd)


def _open_relative_dir(root_fd: int, parts: list[str]) -> int | None:
    cur = None
    try:
        cur = os.dup(root_fd)
        for part in parts:
            nxt = os.open(part, O_DIR_FLAGS, dir_fd=cur)
            os.close(cur)
            cur = nxt
        fd = cur
        cur = None
        return fd
    except OSError:
        _close_fd(cur)
        return None


def _authorize_folders(folders, home_real: str | None) -> list | None:
    if home_real is None:
        return None
    if not isinstance(folders, (list, tuple)):
        return None
    if not folders or len(folders) > MAX_FOLDERS:
        return None
    try:
        home_fd = os.open(home_real, O_DIR_FLAGS)
    except OSError:
        return None
    roots: list = []
    ok = True
    try:
        try:
            home_st = os.fstat(home_fd)
        except OSError:
            return None
        if not stat.S_ISDIR(home_st.st_mode):
            return None
        home_dev = home_st.st_dev
        seen: set[str] = set()
        for raw in folders:
            norm = _path_syntax(raw)
            if norm is None or _in_blocked(norm):
                ok = False
                break
            parts = _relative_parts(norm, home_real)
            if parts is None:
                ok = False
                break
            if norm in seen:
                continue
            fd = _open_relative_dir(home_fd, parts)
            if fd is None:
                ok = False
                break
            try:
                st = os.fstat(fd)
                good = stat.S_ISDIR(st.st_mode) and st.st_dev == home_dev
            except OSError:
                good = False
            if not good:
                _close_fd(fd)
                ok = False
                break
            seen.add(norm)
            roots.append((norm, fd, home_dev))
    except Exception:
        ok = False
    finally:
        _close_fd(home_fd)
    if not ok:
        _close_roots(roots)
        return None
    return roots


def _normalize(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text)
    stripped = "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")
    folded = stripped.casefold()
    return " ".join(folded.split())


def _parse_query(raw) -> tuple[str, list[str]] | None:
    if type(raw) is not str or len(raw) > MAX_QUERY_CHARS or _has_control(raw):
        return None
    normalized = _normalize(raw)
    if not normalized:
        return None
    valid_chars = sum(1 for ch in normalized if ch.isalnum())
    if valid_chars < MIN_QUERY_VALID_CHARS:
        return None
    terms = [term for term in normalized.split(" ") if term]
    if not terms:
        return None
    return " ".join(terms), terms


def _is_noise_dir(name: str) -> bool:
    low = name.casefold()
    if low in NOISE_DIR_NAMES:
        return True
    if low.endswith("_cache") or low.endswith("-cache") or low.endswith(".cache"):
        return True
    if low.endswith("cache") or low.endswith("caches"):
        return True
    return False


def _name_forbidden(name: str) -> bool:
    return _has_control(name)


def _file_forbidden(name: str, st: os.stat_result) -> bool:
    if name.casefold().endswith(".desktop"):
        return True
    if st.st_mode & 0o111:
        return True
    return False


def _tilde(path: str, home_real: str) -> str:
    if path == home_real:
        return "~/"
    prefix = home_real.rstrip("/") + "/"
    if path.startswith(prefix):
        return "~/" + path[len(prefix):]
    return path


def _make_item(name: str, path: str, is_dir: bool, home_real: str) -> dict:
    parent = path.rsplit("/", 1)[0] or "/"
    return {
        "name": name,
        "path": path,
        "dir": is_dir,
        "subtitle": _tilde(parent, home_real),
    }


def _open_child_dir(parent_fd: int, name: str) -> int | None:
    try:
        return os.open(name, O_DIR_FLAGS, dir_fd=parent_fd)
    except OSError:
        return None


def _scan_roots(
    roots: list,
    home_real: str,
    full_query: str,
    terms: list[str],
    want_files: bool,
    want_dirs: bool,
    hidden: bool,
    limit: int,
    max_depth: int,
    clock,
) -> tuple[list, bool]:
    deadline = clock() + SCAN_BUDGET_SECONDS
    matches: list = []
    seen_paths: set[str] = set()
    entries_seen = 0
    dirs_opened = 0
    partial = False
    stopped = False
    stack: list = []
    consumed = 0
    try:
        for idx, (root_path, root_fd, root_dev) in enumerate(roots):
            if stopped:
                break
            consumed = idx + 1
            stack.append([root_path, root_fd, 0, None])
            while stack:
                if clock() >= deadline:
                    partial = True
                    stopped = True
                    break
                frame = stack[-1]
                path, fd, depth, it = frame
                if it is None:
                    try:
                        it = os.scandir(fd)
                    except OSError:
                        partial = True
                        stack.pop()
                        _close_fd(fd)
                        continue
                    frame[3] = it
                try:
                    entry = next(it)
                except StopIteration:
                    _close_iter(it)
                    stack.pop()
                    _close_fd(fd)
                    continue
                except OSError:
                    partial = True
                    _close_iter(it)
                    stack.pop()
                    _close_fd(fd)
                    continue

                entries_seen += 1
                if entries_seen > MAX_ENTRIES:
                    partial = True
                    stopped = True
                    break

                try:
                    name = entry.name
                    st = entry.stat(follow_symlinks=False)
                except OSError:
                    partial = True
                    continue
                if type(name) is not str or not name:
                    continue
                mode = st.st_mode
                is_dir = stat.S_ISDIR(mode)
                is_file = stat.S_ISREG(mode)
                if not (is_dir or is_file):
                    continue
                if st.st_dev != root_dev:
                    continue
                if _name_forbidden(name):
                    continue
                if not hidden and name.startswith("."):
                    continue
                if _is_noise_dir(name):
                    continue

                child_path = path + "/" + name
                if is_dir:
                    nname = None
                    if want_dirs and child_path not in seen_paths:
                        nname = _normalize(name)
                        if nname and all(term in nname for term in terms):
                            seen_paths.add(child_path)
                            if nname == full_query:
                                rank = 0
                            elif nname.startswith(full_query):
                                rank = 1
                            else:
                                rank = 2
                            matches.append((
                                rank,
                                nname,
                                child_path,
                                _make_item(name, child_path, True, home_real),
                            ))
                    if depth < max_depth:
                        if dirs_opened >= MAX_DIRS:
                            partial = True
                        else:
                            child_fd = _open_child_dir(fd, name)
                            if child_fd is None:
                                partial = True
                            else:
                                try:
                                    cst = os.fstat(child_fd)
                                    good = (
                                        stat.S_ISDIR(cst.st_mode)
                                        and cst.st_dev == root_dev
                                    )
                                except OSError:
                                    good = False
                                if good:
                                    dirs_opened += 1
                                    stack.append([child_path, child_fd, depth + 1, None])
                                else:
                                    _close_fd(child_fd)
                elif is_file:
                    if not want_files or _file_forbidden(name, st):
                        continue
                    if child_path in seen_paths:
                        continue
                    nname = _normalize(name)
                    if not nname or not all(term in nname for term in terms):
                        continue
                    seen_paths.add(child_path)
                    if nname == full_query:
                        rank = 0
                    elif nname.startswith(full_query):
                        rank = 1
                    else:
                        rank = 2
                    matches.append((
                        rank,
                        nname,
                        child_path,
                        _make_item(name, child_path, False, home_real),
                    ))

                if clock() >= deadline:
                    partial = True
                    stopped = True
                    break
            if stopped:
                break
    finally:
        for frame in stack:
            _close_iter(frame[3])
            _close_fd(frame[1])
        for j in range(consumed, len(roots)):
            _close_fd(roots[j][1])

    matches.sort(key=lambda m: (m[0], m[1], m[2]))
    if len(matches) > limit:
        partial = True
    items = [m[3] for m in matches[:limit]]
    return items, partial


def search(request, *, home: str | None = None, clock=None) -> dict:
    if type(request) is not dict:
        return _failure("bad-request")

    folders = request.get("folders")
    if folders is None:
        folders = []
    if type(folders) is not list:
        return _failure("bad-request")
    if len(folders) > MAX_FOLDERS:
        return _failure("too-many-folders")

    parsed_query = _parse_query(request.get("query"))
    if parsed_query is None:
        return _failure("invalid-query")
    full_query, terms = parsed_query

    want_files = request.get("files", True)
    want_dirs = request.get("dirs", True)
    hidden = request.get("hidden", False)
    if type(want_files) is not bool or type(want_dirs) is not bool or type(hidden) is not bool:
        return _failure("bad-request")

    limit = request.get("limit", DEFAULT_LIMIT)
    if type(limit) is not int or limit < 1:
        return _failure("bad-request")
    limit = min(limit, MAX_LIMIT)

    depth = request.get("depth", DEFAULT_DEPTH)
    if type(depth) is not int or depth < 0:
        return _failure("bad-request")
    depth = min(depth, MAX_DEPTH)

    # No configured folders: return before resolving HOME or touching disk.
    if not folders:
        return _success([])

    home_real = physical_home(home)
    roots = _authorize_folders(folders, home_real)
    if roots is None:
        return _failure("invalid-folder")

    if not want_files and not want_dirs:
        _close_roots(roots)
        return _success([])

    # Never suggest anything from a cache/VCS/dependency tree, even when such
    # a directory was explicitly configured as a root.
    kept_roots = []
    for root in roots:
        parts = _relative_parts(root[0], home_real) or []
        if any(_is_noise_dir(part) for part in parts):
            _close_fd(root[1])
        else:
            kept_roots.append(root)
    roots = kept_roots
    if not roots:
        return _success([])

    if clock is None:
        clock = time.monotonic
    items, partial = _scan_roots(
        roots,
        home_real,
        full_query,
        terms,
        want_files,
        want_dirs,
        hidden,
        limit,
        depth,
        clock,
    )
    return _success(items, partial)


def validate_target(path, folders, *, home: str | None = None) -> bool:
    """Revalidate a candidate path before opening it.

    Returns True only for a non-executable, non-.desktop regular file or a
    directory strictly inside one of the authorized folders, with no symlink
    anywhere below the physical HOME and on HOME's filesystem. Metadata only:
    a regular target file is never opened or read.
    """
    if type(folders) not in (list, tuple):
        return False
    folder_list = list(folders)
    home_real = physical_home(home)
    roots = _authorize_folders(folder_list, home_real)
    if roots is None:
        return False
    folder_paths = [root[0] for root in roots]
    _close_roots(roots)

    norm = _path_syntax(path)
    if norm is None or _in_blocked(norm):
        return False
    if not any(norm.startswith(folder + "/") for folder in folder_paths):
        return False
    parts = _relative_parts(norm, home_real)
    if parts is None:
        return False

    home_fd = None
    cur = None
    try:
        home_fd = os.open(home_real, O_DIR_FLAGS)
        home_st = os.fstat(home_fd)
        if not stat.S_ISDIR(home_st.st_mode):
            return False
        home_dev = home_st.st_dev
        cur = os.dup(home_fd)
        for part in parts[:-1]:
            nxt = os.open(part, O_DIR_FLAGS, dir_fd=cur)
            _close_fd(cur)
            cur = nxt
            st = os.fstat(cur)
            if not stat.S_ISDIR(st.st_mode) or st.st_dev != home_dev:
                return False
        last = parts[-1]
        st = os.stat(last, dir_fd=cur, follow_symlinks=False)
        if st.st_dev != home_dev:
            return False
        if stat.S_ISDIR(st.st_mode):
            nxt = os.open(last, O_DIR_FLAGS, dir_fd=cur)
            try:
                dst = os.fstat(nxt)
            finally:
                _close_fd(nxt)
            return stat.S_ISDIR(dst.st_mode) and dst.st_dev == home_dev
        if stat.S_ISREG(st.st_mode):
            # Never open or read the regular file itself.
            return not _file_forbidden(last, st)
        return False
    except OSError:
        return False
    finally:
        _close_fd(cur)
        _close_fd(home_fd)


def _reject_constant(value: str):
    raise ValueError("invalid json constant")


def _decode_request(data) -> tuple[bool, object]:
    if isinstance(data, (bytes, bytearray)):
        if len(data) > MAX_INPUT_BYTES:
            return False, None
        try:
            text = bytes(data).decode("utf-8")
        except UnicodeDecodeError:
            return False, None
    elif isinstance(data, str):
        if len(data.encode("utf-8", "surrogatepass")) > MAX_INPUT_BYTES:
            return False, None
        text = data
    else:
        return False, None
    if text.endswith("\r\n"):
        body = text[:-2]
    elif text.endswith("\n"):
        body = text[:-1]
    else:
        body = text
    if "\n" in body or "\r" in body or not body.strip():
        return False, None
    try:
        parsed = json.loads(body, parse_constant=_reject_constant)
    except (ValueError, TypeError, RecursionError):
        return False, None
    return True, parsed


def process_line(data, *, home: str | None = None, clock=None) -> dict:
    ok, request = _decode_request(data)
    if not ok:
        return _failure("bad-request")
    if type(request) is dict and "target" in request:
        if set(request) != {"target", "folders"} or not request["folders"]:
            return _failure("bad-request")
        if not validate_target(request["target"], request["folders"], home=home):
            return _failure("invalid-target")
        return _success([])
    return search(request, home=home, clock=clock)


def _write_result(out, result: dict) -> None:
    line = json.dumps(result, ensure_ascii=True, separators=(",", ":")) + "\n"
    out.write(line)
    try:
        out.flush()
    except Exception:
        pass


def main(argv=None, *, stdin=None, stdout=None, home=None, clock=None) -> int:
    in_stream = stdin if stdin is not None else getattr(sys.stdin, "buffer", sys.stdin)
    out_stream = stdout if stdout is not None else sys.stdout
    try:
        data = in_stream.read(MAX_INPUT_BYTES + 1)
        result = process_line(data, home=home, clock=clock)
    except Exception:
        result = _failure("internal-error")
    try:
        _write_result(out_stream, result)
    except Exception:
        return 1
    return 0 if result.get("ok") is True else 1


if __name__ == "__main__":
    raise SystemExit(main())
