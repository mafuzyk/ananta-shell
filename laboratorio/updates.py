#!/usr/bin/env python3
"""Read-only update inventory backend for an explicitly opted-in Ananta desktop.

CLI contract:
    python3 -B updates.py
    stdin: one UTF-8 JSON line
        {"flatpak":bool,"brew":bool,"aur":bool,
         "ignored":[names without glob, up to 128],"online":bool}
    stdout: one JSON line
        {"ok":bool,"reason":str,"partial":bool,
         "sources":[{"id":str,"strategy":str,"ok":bool,"reason":str,"count":int}],
         "items":[{"name":str,"version":str,"next":str,"source":str}],
         "total":int}

Update policy:
- This backend only *reports* candidate updates. It never runs update,
  upgrade, install, refresh, removal, sudo or shell commands, and never executes
  anything supplied by the caller. Package names and versions are data only.
- Local sources are queried only when their fixed absolute binary exists in a
  trusted immutable distro root: pacman -Qu (local sync db), apt list
  --upgradable (local lists, cache dir redirected to /nonexistent and locking
  disabled), dnf check-update with --cacheonly, moss pkg list --sync, zypper
  --non-interactive --no-refresh list-updates, dnf5 check-update with
  --cacheonly, apk version -l '<' and xbps-install -un (no sync). Metadata is
  never refreshed here, so results reflect whatever local metadata already
  exists. NixOS/Guix do not get a fake local command; their package stores are
  immutable and their updates are not guessed from a cache.
- Network sources run only when the caller sets online=true *and* requests the
  source: flatpak remote-ls --updates, brew outdated --json with
  HOMEBREW_NO_AUTO_UPDATE=1 (no metadata refresh; system flatpak installation
  only because HOME is isolated), and the AUR RPC v5 over HTTPS only when
  aur=true. AUR sends only explicit names obtained from local pacman -Qm
  (minus ignored names, validated and batched); no other local data is sent.
- Network sources that cannot be verified/contacted, or requested while
  offline, are left unavailable for that source with a short reason code;
  local sources still run.
- Flags and ignored names are validated strictly. Names are exact matches
  (never globs), ASCII, 1..128 chars, starting with an alphanumeric. At most
  128 ignored names are accepted. stdin, subprocess output, HTTP responses,
  timeouts and item counts are bounded; at most 500 items are returned.

Reason codes:
  top-level: "", usage, blocked, unverified, error
  per-source: "", offline, missing, timeout, unavailable, protocol, error
Exit code is 0 only on ok=true. Raw errors, stderr and payloads are never
echoed.

Security gate:
- Same gate as power_actions.py. Before any binary detection or subprocess,
  reject MAFU_NESTED, ANANTA_GUEST or WAYLAND_SOCKET (even empty), editor/lab
  roles, missing inherited Jay intent and mixed/undeclared Hyprland intent.
  Only Jay managed or Hyprland attached with ANANTA_DESKTOP=1 passes, then
  session_identity.identify(env) must confirm the same backend and role.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import select
import socket
import subprocess
import sys
import time
from typing import Callable, Mapping, Sequence
import urllib.error
import urllib.parse
import urllib.request

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import binaries  # noqa: E402
import session_identity  # noqa: E402

# Fixed absolute binary candidates. No PATH lookup is ever performed; only
# trusted immutable distro roots are consulted, in this order.
TRUSTED_BIN_DIRS = (
    "/usr/bin",
    "/bin",
    "/sbin",
    "/usr/sbin",
    "/usr/local/bin",
    "/run/current-system/sw/bin",
    "/run/current-system/profile/bin",
)


def _trusted_candidates(name: str) -> tuple[str, ...]:
    return tuple(root + "/" + name for root in TRUSTED_BIN_DIRS)


BINARY_CANDIDATES = {
    "pacman": _trusted_candidates("pacman"),
    "apt": _trusted_candidates("apt"),
    "dnf": _trusted_candidates("dnf"),
    "moss": _trusted_candidates("moss"),
    "zypper": _trusted_candidates("zypper"),
    "dnf5": _trusted_candidates("dnf5"),
    "apk": _trusted_candidates("apk"),
    "xbps-install": _trusted_candidates("xbps-install"),
    "flatpak": _trusted_candidates("flatpak"),
    # Homebrew's user-owned /home/linuxbrew prefix is intentionally excluded:
    # only root-owned immutable distro roots are trusted below.
    "brew": _trusted_candidates("brew"),
}

PACKAGE_TIMEOUT = 3.0
NETWORK_TIMEOUT = 8.0
AUR_TIMEOUT = 6.0
MAX_INPUT_BYTES = 32768
MAX_OUTPUT_BYTES = 1048576
MAX_RESPONSE_BYTES = 1048576
MAX_PARSED_ITEMS = 2000
MAX_ITEMS = 500
MAX_IGNORED = 128
AUR_BATCH = 50
AUR_MAX_NAMES = 150
AUR_ENDPOINT = "https://aur.archlinux.org/rpc/v5/info"

CHILD_ENV = {
    "PATH": "/usr/bin:/bin",
    "HOME": "/nonexistent",
    "LC_ALL": "C",
    "LANG": "C",
    "XDG_CACHE_HOME": "/nonexistent",
    "XDG_CONFIG_HOME": "/nonexistent",
    "XDG_STATE_HOME": "/nonexistent",
}
BREW_ENV = {
    "HOMEBREW_NO_AUTO_UPDATE": "1",
    "HOMEBREW_NO_ANALYTICS": "1",
    "HOMEBREW_NO_INSTALL_CLEANUP": "1",
    "HOMEBREW_NO_ENV_HINTS": "1",
    "HOMEBREW_NO_COLOR": "1",
}

TOP_REASONS = frozenset(("usage", "blocked", "unverified", "error"))
SOURCE_REASONS = frozenset((
    "", "offline", "missing", "timeout", "unavailable", "protocol", "error",
))

REQUEST_KEYS = ("flatpak", "brew", "aur", "ignored", "online")
NAME_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9@._+:-]{0,127}\Z")
PACMAN_RE = re.compile(
    r"([A-Za-z0-9][A-Za-z0-9@._+-]{0,127})\s+(\S+)\s+->\s+(\S+)"
    r"(?:\s+\[ignored\])?\s*\Z"
)
APT_RE = re.compile(
    r"([A-Za-z0-9][A-Za-z0-9@._+-]{0,127})/(\S+)\s+(\S+)\s+(\S+)"
    r"(?:\s+\[upgradable from:\s+(\S+)\])?\s*\Z"
)
ANSI_ESCAPE_RE = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]")
MOSS_RE = re.compile(
    r"([A-Za-z0-9][A-Za-z0-9@._+:-]{0,127})\s+(\S+)"
    r"(?:\s+=>\s+(\S+))?\s+-\s*(.*)\Z"
)
ZYPPER_SEPARATOR_RE = re.compile(r"[-+| ]+\Z")
APK_RE = re.compile(r"(\S+)\s+<\s+(\S+)\Z")
XBPS_RE = re.compile(r"(\S+)\s+update\s+(\S+)\Z")

Runner = Callable[..., subprocess.CompletedProcess]
Fetcher = Callable[[str, float], tuple[int, bytes]]


class OutputLimitError(Exception):
    """Raised by the default transports when bounded output is exceeded."""


class _ProtocolError(Exception):
    """Internal signal for malformed tool output; never exposed verbatim."""


# ---------------------------------------------------------------------------
# Result helpers.
# ---------------------------------------------------------------------------

def _failure(reason: str) -> dict:
    if not isinstance(reason, str) or reason not in TOP_REASONS:
        reason = "error"
    return {
        "ok": False,
        "reason": reason,
        "partial": False,
        "sources": [],
        "items": [],
        "total": 0,
    }


def _source(source_id: str, strategy: str, ok: bool, reason: str = "",
            count: int = 0) -> dict:
    if not isinstance(reason, str) or reason not in SOURCE_REASONS:
        reason = "error"
    if ok is True and reason == "":
        ok = True
    else:
        ok = False
        if reason == "":
            reason = "error"
        count = 0
    if type(count) is not int or count < 0:
        count = 0
    return {
        "id": source_id,
        "strategy": strategy,
        "ok": ok,
        "reason": reason,
        "count": count,
    }


def _success(sources: list[dict], items: list[dict],
             partial: bool) -> dict:
    counts: dict[str, int] = {}
    for item in items:
        sid = item["source"]
        counts[sid] = counts.get(sid, 0) + 1
    clean_sources = []
    for source in sources:
        clean_sources.append(_source(
            source["id"], source["strategy"], source["ok"],
            source["reason"], counts.get(source["id"], 0)))
    return {
        "ok": True,
        "reason": "",
        "partial": bool(partial),
        "sources": clean_sources,
        "items": items,
        "total": len(items),
    }


# ---------------------------------------------------------------------------
# Session gate (identical contract to power_actions.py).
# Nothing below _gate() touches files, network, IPC or subprocesses.
# ---------------------------------------------------------------------------

def _preflight(env: object) -> tuple[str, str]:
    """Validate the inherited opt-in intent before calling identify()."""
    if not isinstance(env, Mapping):
        return "blocked", ""
    if any(key in env for key in ("MAFU_NESTED", "ANANTA_GUEST", "WAYLAND_SOCKET")):
        return "blocked", ""
    legacy = env.get("JAY_SHELL_SESSION") == "1"
    backend = env.get("ANANTA_SESSION_BACKEND", "jay" if legacy else "none")
    role = env.get("ANANTA_SESSION_ROLE", "managed" if legacy else "editor")
    if role in ("editor", "lab") or role not in ("managed", "attached"):
        return "blocked", ""
    if backend == "jay" and role == "managed" and legacy:
        return "", "jay"
    if ((backend == 'hyprland' or (backend in ('niri', 'mangowc', 'labwc') and env.get('ANANTA_DAILY') == '1')) and role == "attached"
            and env.get("ANANTA_DESKTOP") == "1"
            and not env.get("JAY_SHELL_SESSION")):
        return "", backend
    return "blocked", ""


def _identify(env: Mapping[str, str], backend: str) -> bool:
    """Confirm the exact existing session with the shared identity contract."""
    try:
        report = session_identity.identify(env)
    except Exception:
        return False
    if not isinstance(report, dict) or report.get("identityValid") is not True:
        return False
    expected_role = "managed" if backend == "jay" else "attached"
    return report.get("backend") == backend and report.get("role") == expected_role


def _gate(env: Mapping[str, str]) -> dict | None:
    reason, backend = _preflight(env)
    if reason:
        return _failure(reason)
    if not _identify(env, backend):
        return _failure("unverified")
    return None


# ---------------------------------------------------------------------------
# Request validation and stdin decoding.
# ---------------------------------------------------------------------------

def _validate_request(doc: object) -> dict | None:
    if type(doc) is not dict or set(doc) != set(REQUEST_KEYS):
        return None
    for key in ("flatpak", "brew", "aur", "online"):
        if type(doc[key]) is not bool:
            return None
    ignored = doc["ignored"]
    if type(ignored) is not list or len(ignored) > MAX_IGNORED:
        return None
    clean_ignored = set()
    for name in ignored:
        if type(name) is not str or not NAME_RE.fullmatch(name):
            return None
        clean_ignored.add(name)
    return {
        "flatpak": doc["flatpak"],
        "brew": doc["brew"],
        "aur": doc["aur"],
        "ignored": frozenset(clean_ignored),
        "online": doc["online"],
    }


def _read_request(stream) -> dict | None:
    """Read one bounded UTF-8 JSON line from a text or binary stream."""
    try:
        if stream is None:
            stream = sys.stdin
        source = getattr(stream, "buffer", stream)
        data = source.read(MAX_INPUT_BYTES + 1)
    except (OSError, ValueError, TypeError):
        return None
    if isinstance(data, bytes):
        if len(data) > MAX_INPUT_BYTES:
            return None
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            return None
    elif isinstance(data, str):
        try:
            encoded = data.encode("utf-8")
        except UnicodeEncodeError:
            return None
        if len(encoded) > MAX_INPUT_BYTES:
            return None
        text = data
    else:
        return None
    if text.endswith("\n"):
        text = text[:-1]
    if not text or "\n" in text or "\r" in text:
        return None
    try:
        return json.loads(text)
    except (ValueError, TypeError):
        return None


# ---------------------------------------------------------------------------
# Fixed-path detection and fixed-argv transport. No shell, no sudo, no retries.
# ---------------------------------------------------------------------------

def _binary_path(tool: str) -> str | None:
    candidates = BINARY_CANDIDATES.get(tool)
    if not candidates:
        return None
    for candidate in candidates:
        try:
            if binaries.is_trusted(candidate, expected_name=tool,
                                   roots=TRUSTED_BIN_DIRS):
                return candidate
        except (OSError, ValueError, RuntimeError):
            continue
    return None


def _run(cmd: list[str], *, timeout: float, runner: Runner,
         extra_env: Mapping[str, str] | None = None
         ) -> tuple[subprocess.CompletedProcess | None, str]:
    env = dict(CHILD_ENV)
    if extra_env:
        env.update(extra_env)
    try:
        proc = runner(cmd, timeout=timeout, env=env)
    except subprocess.TimeoutExpired:
        return None, "timeout"
    except OutputLimitError:
        return None, "protocol"
    except (OSError, ValueError, subprocess.SubprocessError):
        return None, "unavailable"
    except Exception:
        return None, "error"
    if proc is None or type(getattr(proc, "returncode", None)) is not int:
        return None, "unavailable"
    return proc, ""


def _stdout_text(proc: subprocess.CompletedProcess) -> str:
    raw = getattr(proc, "stdout", None)
    if isinstance(raw, bytes):
        if len(raw) > MAX_OUTPUT_BYTES:
            raise _ProtocolError()
        try:
            return raw.decode("utf-8")
        except UnicodeDecodeError:
            raise _ProtocolError() from None
    if isinstance(raw, str):
        try:
            size = len(raw.encode("utf-8"))
        except UnicodeEncodeError:
            raise _ProtocolError() from None
        if size > MAX_OUTPUT_BYTES:
            raise _ProtocolError()
        return raw
    raise _ProtocolError()


def _default_runner(cmd: list[str], *, timeout: float,
                    env: Mapping[str, str]) -> subprocess.CompletedProcess:
    proc = subprocess.Popen(
        cmd,
        shell=False,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        env=dict(env),
        close_fds=True,
    )
    try:
        stdout = getattr(proc, "stdout", None)
        if stdout is None:
            raise OSError("no-stdout")
        fd = stdout.fileno()
        os.set_blocking(fd, False)
        deadline = time.monotonic() + timeout
        chunks: list[bytes] = []
        total = 0
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                proc.kill()
                proc.wait()
                raise subprocess.TimeoutExpired(cmd, timeout)
            ready, _, _ = select.select([fd], [], [], min(remaining, 0.1))
            if ready:
                try:
                    chunk = os.read(fd, 65536)
                except BlockingIOError:
                    chunk = None
                if chunk == b"":
                    break
                if chunk:
                    total += len(chunk)
                    if total > MAX_OUTPUT_BYTES:
                        proc.kill()
                        proc.wait()
                        raise OutputLimitError()
                    chunks.append(chunk)
            elif proc.poll() is not None:
                # Process exited; give the pipe a brief moment to reach EOF.
                time.sleep(min(remaining, 0.01))
        try:
            returncode = proc.wait(timeout=max(0.0, deadline - time.monotonic()))
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
            raise
        return subprocess.CompletedProcess(
            cmd, returncode, b"".join(chunks), b"")
    finally:
        if proc.poll() is None:
            try:
                proc.kill()
            except Exception:
                pass
            try:
                proc.wait()
            except Exception:
                pass
        try:
            proc.stdout.close()
        except Exception:
            pass


# ---------------------------------------------------------------------------
# Output parsers. Every accepted field is bounded and validated; any malformed
# non-empty record rejects the source as "protocol".
# ---------------------------------------------------------------------------

def _valid_name(value: object) -> str:
    if not isinstance(value, str) or not NAME_RE.fullmatch(value):
        raise _ProtocolError()
    return value


def _valid_token(value: object, *, allow_empty: bool = False) -> str:
    if not isinstance(value, str):
        raise _ProtocolError()
    if not value:
        if allow_empty:
            return value
        raise _ProtocolError()
    if len(value) > 128:
        raise _ProtocolError()
    for char in value:
        code = ord(char)
        if code < 0x21 or code > 0x7E:
            raise _ProtocolError()
    return value


def _parse_pacman(text: str) -> list[tuple[str, str, str]]:
    entries = []
    for line in text.splitlines():
        if not line.strip():
            continue
        match = PACMAN_RE.fullmatch(line)
        if match is None:
            raise _ProtocolError()
        name = _valid_name(match.group(1))
        version = _valid_token(match.group(2))
        next_version = _valid_token(match.group(3))
        entries.append((name, version, next_version))
        if len(entries) >= MAX_PARSED_ITEMS:
            break
    return entries


def _parse_apt(text: str) -> list[tuple[str, str, str]]:
    entries = []
    for line in text.splitlines():
        if not line.strip() or line.startswith("Listing..."):
            continue
        match = APT_RE.fullmatch(line)
        if match is None:
            raise _ProtocolError()
        name = _valid_name(match.group(1))
        _valid_token(match.group(2))
        next_version = _valid_token(match.group(3))
        _valid_token(match.group(4))
        version = _valid_token(match.group(5) or "", allow_empty=True)
        entries.append((name, version, next_version))
        if len(entries) >= MAX_PARSED_ITEMS:
            break
    return entries


def _parse_dnf(text: str) -> list[tuple[str, str, str]]:
    entries = []
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        if stripped.startswith((
                "Last metadata", "Loaded plugins", "Updating",
                "Metadata", "Security:")):
            continue
        if (stripped == "Upgrades" or stripped.startswith("Upgrades (")
                or stripped == "Repositories loaded."):
            continue
        if stripped.startswith("Obsoleting"):
            break
        parts = stripped.split()
        if len(parts) != 3:
            raise _ProtocolError()
        first, next_version, repo = parts
        if "." not in first:
            raise _ProtocolError()
        name, arch = first.rsplit(".", 1)
        name = _valid_name(name)
        _valid_token(arch)
        next_version = _valid_token(next_version)
        _valid_token(repo)
        entries.append((name, "", next_version))
        if len(entries) >= MAX_PARSED_ITEMS:
            break
    return entries


def _valid_label(value: object) -> str:
    """Bounded printable single-line label (repository names may have spaces)."""
    if not isinstance(value, str) or not value or len(value) > 128:
        raise _ProtocolError()
    for char in value:
        code = ord(char)
        if code < 0x20 or code > 0x7E:
            raise _ProtocolError()
    return value


def _split_name_version(token: str) -> tuple[str, str]:
    """Split name-version at the rightmost hyphen whose suffix starts a digit.

    Alpine versions end in -rN and Void versions in _N, while package names
    may contain extra hyphens, so a plain rsplit would cut the version.
    """
    for index in range(len(token) - 1, 0, -1):
        if token[index] == "-" and token[index + 1:index + 2].isdigit():
            return token[:index], token[index + 1:]
    raise _ProtocolError()


def _parse_moss(text: str) -> list[tuple[str, str, str]]:
    entries = []
    for raw_line in text.splitlines():
        line = ANSI_ESCAPE_RE.sub("", raw_line)
        if not line.strip():
            continue
        match = MOSS_RE.fullmatch(line)
        if match is None:
            raise _ProtocolError()
        name = _valid_name(match.group(1))
        version = _valid_token(match.group(2))
        if match.group(3) is None:
            next_version = ""
        else:
            next_version = _valid_token(match.group(3))
        entries.append((name, version, next_version))
        if len(entries) >= MAX_PARSED_ITEMS:
            break
    return entries


def _parse_zypper(text: str) -> list[tuple[str, str, str]]:
    entries = []
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        if stripped.startswith((
                "Loading repository data", "Reading installed packages",
                "No updates found", "Warning:", "Retrieving")):
            continue
        if ZYPPER_SEPARATOR_RE.fullmatch(stripped) is not None:
            continue
        parts = [part.strip() for part in stripped.split("|")]
        if len(parts) != 6:
            raise _ProtocolError()
        status, repo, raw_name, current, available, arch = parts
        if status == "S":
            continue  # column header row
        if status != "v":
            raise _ProtocolError()
        _valid_label(repo)
        name = _valid_name(raw_name)
        version = _valid_token(current)
        next_version = _valid_token(available)
        _valid_token(arch)
        entries.append((name, version, next_version))
        if len(entries) >= MAX_PARSED_ITEMS:
            break
    return entries


def _parse_apk(text: str) -> list[tuple[str, str, str]]:
    entries = []
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        if stripped.startswith("Installed:"):
            continue
        match = APK_RE.fullmatch(stripped)
        if match is None:
            raise _ProtocolError()
        name, version = _split_name_version(match.group(1))
        name = _valid_name(name)
        version = _valid_token(version)
        next_version = _valid_token(match.group(2))
        entries.append((name, version, next_version))
        if len(entries) >= MAX_PARSED_ITEMS:
            break
    return entries


def _parse_xbps(text: str) -> list[tuple[str, str, str]]:
    entries = []
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        match = XBPS_RE.fullmatch(stripped)
        if match is None:
            raise _ProtocolError()
        name, version = _split_name_version(match.group(1))
        name = _valid_name(name)
        version = _valid_token(version)
        next_version = _valid_token(match.group(2))
        entries.append((name, version, next_version))
        if len(entries) >= MAX_PARSED_ITEMS:
            break
    return entries


def _parse_flatpak(text: str) -> list[tuple[str, str, str]]:
    entries = []
    for line in text.splitlines():
        if not line.strip():
            continue
        parts = line.split("\t")
        if len(parts) == 1:
            raw_name, raw_version = parts[0], ""
        elif len(parts) == 2:
            raw_name, raw_version = parts
        else:
            raise _ProtocolError()
        # flatpak trims trailing tabs with g_strchomp() when version is empty.
        name = _valid_name(raw_name.strip())
        next_version = _valid_token(raw_version.strip(), allow_empty=True)
        entries.append((name, "", next_version))
        if len(entries) >= MAX_PARSED_ITEMS:
            break
    return entries


def _parse_brew(text: str) -> list[tuple[str, str, str]]:
    try:
        doc = json.loads(text)
    except (ValueError, TypeError):
        raise _ProtocolError() from None
    if isinstance(doc, list):
        formulae, casks = doc, []
    elif isinstance(doc, dict):
        if "formulae" not in doc and "casks" not in doc:
            raise _ProtocolError()
        formulae = doc.get("formulae", [])
        casks = doc.get("casks", [])
        if not isinstance(formulae, list) or not isinstance(casks, list):
            raise _ProtocolError()
    else:
        raise _ProtocolError()
    entries = []
    for entry in list(formulae) + list(casks):
        if not isinstance(entry, dict):
            raise _ProtocolError()
        name = entry.get("name")
        if not isinstance(name, str):
            name = entry.get("token")
        if not isinstance(name, str):
            raise _ProtocolError()
        _valid_name(name)
        current = entry.get("current_version")
        if not isinstance(current, str):
            raise _ProtocolError()
        _valid_token(current, allow_empty=True)
        if "installed_versions" in entry:
            installed = entry.get("installed_versions")
            if not isinstance(installed, list):
                raise _ProtocolError()
            if installed:
                if not all(isinstance(value, str) for value in installed):
                    raise _ProtocolError()
                version = installed[0]
            else:
                version = ""
        else:
            version = ""
        _valid_token(version, allow_empty=True)
        if version == current:
            continue
        entries.append((name, version, current))
        if len(entries) >= MAX_PARSED_ITEMS:
            break
    return entries


def _parse_foreign(text: str) -> dict[str, str]:
    installed: dict[str, str] = {}
    for line in text.splitlines():
        if not line.strip():
            continue
        parts = line.split()
        if len(parts) != 2:
            raise _ProtocolError()
        name = _valid_name(parts[0])
        version = _valid_token(parts[1])
        installed[name] = version
        if len(installed) >= MAX_PARSED_ITEMS:
            break
    return installed


def _parse_aur(text: str, installed: Mapping[str, str],
               requested: set[str]) -> list[tuple[str, str, str]]:
    try:
        doc = json.loads(text)
    except (ValueError, TypeError):
        raise _ProtocolError() from None
    if not isinstance(doc, dict) or doc.get("type") != "multiinfo":
        raise _ProtocolError()
    results = doc.get("results")
    if not isinstance(results, list):
        raise _ProtocolError()
    found: dict[str, tuple[str, str, str]] = {}
    for entry in results:
        if not isinstance(entry, dict):
            raise _ProtocolError()
        name = entry.get("Name")
        version = entry.get("Version")
        if not isinstance(name, str) or not isinstance(version, str):
            raise _ProtocolError()
        if name not in requested or name not in installed:
            continue
        _valid_name(name)
        _valid_token(version)
        if version != installed[name]:
            found[name] = (name, installed[name], version)
        if len(found) >= MAX_PARSED_ITEMS:
            break
    return list(found.values())


def _finish_entries(entries: list[tuple[str, str, str]],
                    ignored: frozenset[str]) -> list[tuple[str, str, str]]:
    clean = []
    seen = set()
    for entry in entries:
        name = entry[0]
        if name in ignored:
            continue
        if entry in seen:
            continue
        seen.add(entry)
        clean.append(entry)
    clean.sort(key=lambda entry: (entry[0], entry[1], entry[2]))
    return clean[:MAX_PARSED_ITEMS]


# ---------------------------------------------------------------------------
# Source collectors.
# ---------------------------------------------------------------------------

LOCAL_SOURCES = (
    ("pacman", "pacman", ("--color", "never", "-Qu"), _parse_pacman,
     PACKAGE_TIMEOUT, (0,), (1,)),
    ("apt", "apt", (
        "-o", "Debug::NoLocking=true",
        "-o", "Dir::Cache=/nonexistent",
        "-o", "Dir::Cache::archives=/nonexistent",
        "list", "--upgradable",
    ), _parse_apt, PACKAGE_TIMEOUT, (0,), ()),
    ("dnf", "dnf", (
        "--cacheonly", "--quiet", "--color=never", "check-update",
    ), _parse_dnf, PACKAGE_TIMEOUT, (0, 100), ()),
    ("moss", "moss", ("pkg", "list", "--sync"), _parse_moss,
     PACKAGE_TIMEOUT, (0,), ()),
    ("zypper", "zypper", (
        "--non-interactive", "--no-refresh", "list-updates",
    ), _parse_zypper, PACKAGE_TIMEOUT, (0,), ()),
    ("dnf5", "dnf5", (
        "check-update", "--cacheonly", "--quiet", "--color=never",
    ), _parse_dnf, PACKAGE_TIMEOUT, (0, 100), ()),
    ("apk", "apk", ("version", "-l", "<"), _parse_apk,
     PACKAGE_TIMEOUT, (0,), ()),
    ("xbps", "xbps-install", ("-un",), _parse_xbps,
     PACKAGE_TIMEOUT, (0,), ()),
)


def _collect_tool(source_id: str, strategy: str, binary: str,
                  args: Sequence[str], parser, timeout: float, runner: Runner,
                  extra_env: Mapping[str, str] | None,
                  ignored: frozenset[str],
                  ok_codes: tuple[int, ...],
                  empty_ok_codes: tuple[int, ...] = ()) -> tuple[dict, list]:
    proc, error = _run([binary, *args], timeout=timeout, runner=runner,
                       extra_env=extra_env)
    if error:
        return _source(source_id, strategy, False, error), []
    if proc.returncode not in ok_codes:
        # pacman -Qu exits 1 with empty stdout when there is nothing to
        # upgrade; any output or higher exit status is still a failure.
        if proc.returncode in empty_ok_codes:
            try:
                text = _stdout_text(proc)
            except _ProtocolError:
                return _source(source_id, strategy, False, "unavailable"), []
            if text.strip() == "":
                return _source(source_id, strategy, True, "", 0), []
        return _source(source_id, strategy, False, "unavailable"), []
    try:
        entries = parser(_stdout_text(proc))
    except _ProtocolError:
        return _source(source_id, strategy, False, "protocol"), []
    entries = _finish_entries(entries, ignored)
    return _source(source_id, strategy, True, "", len(entries)), entries


def _call_fetcher(fetcher: Fetcher, url: str,
                  timeout: float) -> tuple[str | None, str]:
    try:
        response = fetcher(url, timeout)
    except (TimeoutError, socket.timeout):
        return None, "timeout"
    except OutputLimitError:
        return None, "protocol"
    except (OSError, ValueError, subprocess.SubprocessError):
        return None, "unavailable"
    except Exception:
        return None, "error"
    if not isinstance(response, tuple) or len(response) != 2:
        return None, "protocol"
    status, body = response
    if type(status) is not int:
        return None, "protocol"
    if status != 200:
        return None, "unavailable"
    if isinstance(body, bytes):
        if len(body) > MAX_RESPONSE_BYTES:
            return None, "protocol"
        try:
            text = body.decode("utf-8")
        except UnicodeDecodeError:
            return None, "protocol"
    elif isinstance(body, str):
        try:
            size = len(body.encode("utf-8"))
        except UnicodeEncodeError:
            return None, "protocol"
        if size > MAX_RESPONSE_BYTES:
            return None, "protocol"
        text = body
    else:
        return None, "protocol"
    return text, ""


def _aur_url(names: Sequence[str]) -> str:
    query = "&".join(
        "arg[]=" + urllib.parse.quote(name, safe="") for name in names)
    return AUR_ENDPOINT + "?" + query


def _default_fetcher(url: str, timeout: float) -> tuple[int, bytes]:
    parsed = urllib.parse.urlsplit(url)
    if (parsed.scheme != "https" or parsed.netloc != "aur.archlinux.org"
            or parsed.path != "/rpc/v5/info" or parsed.query == ""):
        raise ValueError("invalid-endpoint")

    class _NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, newurl):
            return None

    opener = urllib.request.build_opener(
        urllib.request.ProxyHandler({}), _NoRedirect())
    request = urllib.request.Request(
        url, method="GET",
        headers={"Accept": "application/json", "User-Agent": "ananta-updates/1"})
    try:
        with opener.open(request, timeout=timeout) as response:
            status = getattr(response, "status", None)
            if type(status) is not int:
                return 0, b""
            if getattr(response, "geturl", lambda: url)() != url:
                return 0, b""
            if status != 200:
                return status, b""
            data = response.read(MAX_RESPONSE_BYTES + 1)
            if not isinstance(data, bytes):
                return 0, b""
            if len(data) > MAX_RESPONSE_BYTES:
                raise OutputLimitError()
            return status, data
    except urllib.error.HTTPError as error:
        code = error.code if type(error.code) is int else 0
        try:
            error.close()
        except Exception:
            pass
        return code, b""
    except urllib.error.URLError as error:
        if isinstance(error.reason, (TimeoutError, socket.timeout)):
            raise TimeoutError("timeout") from error
        raise OSError("network") from error


def _collect_aur(pacman_binary: str, runner: Runner, fetcher: Fetcher,
                 ignored: frozenset[str]) -> tuple[dict, list]:
    proc, error = _run([pacman_binary, "--color", "never", "-Qm"],
                       timeout=PACKAGE_TIMEOUT, runner=runner)
    if error:
        return _source("aur", "network", False, error), []
    if proc.returncode not in (0, 1):
        return _source("aur", "network", False, "unavailable"), []
    try:
        text = _stdout_text(proc)
    except _ProtocolError:
        return _source("aur", "network", False, "protocol"), []
    if proc.returncode == 1:
        if text.strip() != "":
            return _source("aur", "network", False, "unavailable"), []
        installed: dict[str, str] = {}
    else:
        try:
            installed = _parse_foreign(text)
        except _ProtocolError:
            return _source("aur", "network", False, "protocol"), []
    # Ignored names are removed before any network request is built.
    names = sorted(name for name in installed if name not in ignored)
    names = names[:AUR_MAX_NAMES]
    if not names:
        return _source("aur", "network", True, "", 0), []
    found: dict[str, tuple[str, str, str]] = {}
    for start in range(0, len(names), AUR_BATCH):
        batch = names[start:start + AUR_BATCH]
        text, error = _call_fetcher(fetcher, _aur_url(batch), AUR_TIMEOUT)
        if error:
            return _source("aur", "network", False, error), []
        try:
            entries = _parse_aur(text, installed, set(batch))
        except _ProtocolError:
            return _source("aur", "network", False, "protocol"), []
        for entry in entries:
            found[entry[0]] = entry
    entries = _finish_entries(list(found.values()), ignored)
    return _source("aur", "network", True, "", len(entries)), entries


# ---------------------------------------------------------------------------
# Public API and CLI.
# ---------------------------------------------------------------------------

def list_updates(request: Mapping, env: Mapping[str, str] | None = None, *,
                 runner: Runner | None = None,
                 fetcher: Fetcher | None = None) -> dict:
    parsed = _validate_request(request)
    if parsed is None:
        return _failure("usage")
    source_env = os.environ if env is None else env
    refused = _gate(source_env)
    if refused is not None:
        return refused
    actual_runner = _default_runner if runner is None else runner
    actual_fetcher = _default_fetcher if fetcher is None else fetcher
    ignored = parsed["ignored"]
    collected: list[tuple[dict, list]] = []

    # Local sources: only present fixed binaries are attempted; absent ones are
    # simply not applicable and are omitted. dnf5 is Fedora 41+'s fallback: it
    # runs when dnf is absent, or when /usr/bin/dnf5 itself is present.
    detected_binaries: dict[str, str | None] = {}
    for (source_id, tool, args, parser, timeout, ok_codes,
         empty_ok_codes) in LOCAL_SOURCES:
        try:
            binary = _binary_path(tool)
        except Exception:
            binary = None
        detected_binaries[tool] = binary
        if binary is None:
            continue
        if tool == "dnf5":
            dnf_binary = detected_binaries.get("dnf")
            if dnf_binary is not None and binary != "/usr/bin/dnf5":
                continue
        try:
            outcome = _collect_tool(
                source_id, "local", binary, args, parser, timeout,
                actual_runner, None, ignored, ok_codes, empty_ok_codes)
        except Exception:
            outcome = _source(source_id, "local", False, "error"), []
        collected.append(outcome)

    # Flatpak: network only when online=true and explicitly requested.
    if parsed["flatpak"]:
        if not parsed["online"]:
            collected.append(
                (_source("flatpak", "network", False, "offline"), []))
        else:
            try:
                binary = _binary_path("flatpak")
                if binary is None:
                    outcome = (_source("flatpak", "network", False, "missing"),
                               [])
                else:
                    outcome = _collect_tool(
                        "flatpak", "network", binary, (
                            "remote-ls", "--updates",
                            "--columns=application,version",
                        ), _parse_flatpak, NETWORK_TIMEOUT, actual_runner,
                        None, ignored, (0,))
            except Exception:
                outcome = _source("flatpak", "network", False, "error"), []
            collected.append(outcome)

    # Brew: network only when online=true and explicitly requested.
    if parsed["brew"]:
        if not parsed["online"]:
            collected.append((_source("brew", "network", False, "offline"), []))
        else:
            try:
                binary = _binary_path("brew")
                if binary is None:
                    outcome = (_source("brew", "network", False, "missing"),
                               [])
                else:
                    outcome = _collect_tool(
                        "brew", "network", binary, ("outdated", "--json"),
                        _parse_brew, NETWORK_TIMEOUT, actual_runner, BREW_ENV,
                        ignored, (0,))
            except Exception:
                outcome = _source("brew", "network", False, "error"), []
            collected.append(outcome)

    # AUR: HTTPS RPC only when online=true and aur=true.
    if parsed["aur"]:
        if not parsed["online"]:
            collected.append((_source("aur", "network", False, "offline"), []))
        else:
            try:
                pacman_binary = _binary_path("pacman")
                if pacman_binary is None:
                    outcome = (_source("aur", "network", False, "missing"), [])
                else:
                    outcome = _collect_aur(
                        pacman_binary, actual_runner, actual_fetcher, ignored)
            except Exception:
                outcome = _source("aur", "network", False, "error"), []
            collected.append(outcome)

    items: list[dict] = []
    sources: list[dict] = []
    for source, entries in collected:
        sources.append(source)
        if not source["ok"]:
            continue
        for name, version, next_version in entries:
            items.append({
                "name": name,
                "version": version,
                "next": next_version,
                "source": source["id"],
            })
    items = items[:MAX_ITEMS]
    partial = any(not source["ok"] for source in sources)
    return _success(sources, items, partial)


def main(argv: Sequence[str] | None = None,
         env: Mapping[str, str] | None = None, *,
         runner: Runner | None = None,
         fetcher: Fetcher | None = None,
         stdin=None, stdout=None) -> int:
    try:
        args = list(sys.argv[1:] if argv is None else argv)
        if any(type(arg) is not str for arg in args) or args:
            result = _failure("usage")
        else:
            doc = _read_request(sys.stdin if stdin is None else stdin)
            if doc is None:
                result = _failure("usage")
            else:
                source = os.environ if env is None else env
                result = list_updates(
                    doc, source, runner=runner, fetcher=fetcher)
    except Exception:
        result = _failure("error")
    line = json.dumps(result, ensure_ascii=True, separators=(",", ":")) + "\n"
    output = sys.stdout if stdout is None else stdout
    try:
        output.write(line)
        output.flush()
    except (BrokenPipeError, OSError, ValueError):
        pass
    return 0 if result.get("ok") is True else 1


if __name__ == "__main__":
    raise SystemExit(main())
