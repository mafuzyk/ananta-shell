#!/usr/bin/env python3
"""GitHub public-events sample backend for ForgeTile.

CLI contract:
    python3 -B forge_activity.py  < request.json  > reply.json
    stdin: one JSON line {"account":"<public GitHub name>"}
    stdout: one JSON line
        {"ok":bool,"reason":str,
         "days":[{"date":"YYYY-MM-DD","count":int}],"total":int,"partial":bool}

The widget only calls this on an explicit refresh, never on a timer.  Dates are
UTC calendar days (created_at Z timestamps are already UTC).  ``days`` holds
only dates with events, sorted ascending; ``total`` is their sum.  The API
returns at most one page of 100 public events, so ``partial`` is true when the
page is full: older events may exist beyond this sample.  This is a sample of
public events, never a complete contribution total.

Security and privacy contract:
- Request validation happens first and never touches the session or network.
- Before any network access the same session gate as power_actions applies:
  MAFU_NESTED or WAYLAND_SOCKET (even empty), editor/lab roles, missing
  inherited Jay intent (JAY_SHELL_SESSION=1) and mixed/undeclared Hyprland
  intent are refused.  Only Jay managed or Hyprland attached with
  ANANTA_DESKTOP=1 passes, then session_identity.identify(env) must confirm
  the same backend and role.
- Only GET https://api.github.com/users/<account>/events/public?per_page=100
  is requested, through http.client HTTPSConnection with certificate and
  hostname verification, fixed host and port, fixed headers, no redirects
  followed, no proxies (environment proxy variables are never read), no
  tokens/cookies/caller-supplied headers, a short timeout and a strict
  response byte limit.  There are no retries.
- No disk cache, no files written, no logging.  Repository names, payloads,
  titles and the raw reply never leave this process: only the validated
  account, UTC dates, counts and the sample flags cross the boundary.

Reason codes: "", usage, invalid, blocked, unverified, timeout, http,
redirect, limit, protocol, unavailable, error.  Exit code is 0 only on ok=true.
"""
from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime, timezone
import http.client
import json
import os
from pathlib import Path
import re
import socket
import ssl
import sys
from typing import Callable, Sequence

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import session_identity  # noqa: E402

API_HOST = "api.github.com"
API_PORT = 443
API_TARGET = "/users/{account}/events/public?per_page=100"
API_URL = "https://api.github.com/users/{account}/events/public?per_page=100"
REQUEST_TIMEOUT = 4.0
MAX_RESPONSE_BYTES = 1024 * 1024
MAX_EVENTS = 100
MAX_INPUT_BYTES = 4096
REQUEST_HEADERS = {
    "Accept": "application/vnd.github+json",
    "User-Agent": "ananta-forge-activity",
}
ACCOUNT_RE = re.compile(r"[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*")
CREATED_RE = re.compile(r"([0-9]{4})-([0-9]{2})-([0-9]{2})T([0-9]{2}):([0-9]{2}):([0-9]{2})Z")
REASONS = frozenset((
    "", "usage", "invalid", "blocked", "unverified", "timeout", "http",
    "redirect", "limit", "protocol", "unavailable", "error",
))
FETCH_REASONS = frozenset(("timeout", "http", "redirect", "limit", "protocol", "unavailable"))
Fetcher = Callable[[str], bytes]


class FetchError(Exception):
    """Fixed transport failure reason; never carries response data."""

    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


class RequestError(Exception):
    """Fixed request-shape failure reason."""

    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


# ---------------------------------------------------------------------------
# Result contract.
# ---------------------------------------------------------------------------

def _failure(reason: object) -> dict:
    clean = reason if isinstance(reason, str) and reason in REASONS and reason else "error"
    return {
        "ok": False,
        "reason": clean,
        "days": [],
        "total": 0,
        "partial": False,
    }


def _success(days: list[dict], total: int, partial: bool) -> dict:
    clean = []
    for entry in days:
        if (type(entry) is dict and type(entry.get("date")) is str
                and type(entry.get("count")) is int and entry["count"] >= 0):
            clean.append({"date": entry["date"], "count": entry["count"]})
    clean.sort(key=lambda item: item["date"])
    return {
        "ok": True,
        "reason": "",
        "days": clean,
        "total": total if type(total) is int and total >= 0 else 0,
        "partial": partial is True,
    }


def valid_account(value: object) -> bool:
    """Public GitHub name: 1-39 ASCII letters/digits/hyphen, no double/edge hyphen."""
    return (type(value) is str and 1 <= len(value) <= 39
            and ACCOUNT_RE.fullmatch(value) is not None)


# ---------------------------------------------------------------------------
# Session gate (same rules as power_actions.py).  Nothing below _gate() may
# touch the network.
# ---------------------------------------------------------------------------

def _preflight(env: object) -> tuple[str, str]:
    if not isinstance(env, Mapping):
        return "blocked", ""
    if "MAFU_NESTED" in env or "WAYLAND_SOCKET" in env:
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
    try:
        report = session_identity.identify(env)
    except Exception:
        return False
    if not isinstance(report, dict) or report.get("identityValid") is not True:
        return False
    expected_role = "managed" if backend == "jay" else "attached"
    return report.get("backend") == backend and report.get("role") == expected_role


def _gate(env: object) -> str:
    reason, backend = _preflight(env)
    if reason:
        return reason
    if not _identify(env, backend):  # type: ignore[arg-type]
        return "unverified"
    return ""


# ---------------------------------------------------------------------------
# Request parsing.
# ---------------------------------------------------------------------------

def _reject_constant(_value: str):
    raise ValueError("non-finite number")


def _unique_object(pairs):
    document = {}
    for key, value in pairs:
        if key in document:
            raise ValueError("duplicate key")
        document[key] = value
    return document


def _parse_request(raw: object) -> str:
    if isinstance(raw, bytes):
        if len(raw) > MAX_INPUT_BYTES:
            raise RequestError("usage")
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            raise RequestError("usage")
    elif isinstance(raw, str):
        try:
            size = len(raw.encode("utf-8"))
        except UnicodeEncodeError:
            raise RequestError("usage")
        if size > MAX_INPUT_BYTES:
            raise RequestError("usage")
        text = raw
    else:
        raise RequestError("usage")
    if text.endswith("\r\n"):
        text = text[:-2]
    elif text.endswith("\n"):
        text = text[:-1]
    if not text or "\n" in text or "\r" in text:
        raise RequestError("usage")
    try:
        doc = json.loads(text, parse_constant=_reject_constant,
                         object_pairs_hook=_unique_object)
    except (ValueError, TypeError, RecursionError):
        raise RequestError("usage")
    if type(doc) is not dict or set(doc.keys()) != {"account"}:
        raise RequestError("usage")
    account = doc.get("account")
    if type(account) is not str:
        raise RequestError("usage")
    return account


# ---------------------------------------------------------------------------
# Fixed HTTPS transport.  No shell, no redirects, no proxies, no retries, no
# inherited secrets, no caller headers.
# ---------------------------------------------------------------------------

def _default_fetch(account: str, *, timeout: float | None = None,
                   max_bytes: int | None = None) -> bytes:
    if not valid_account(account):
        raise FetchError("invalid")
    limit_timeout = REQUEST_TIMEOUT if timeout is None else timeout
    limit_bytes = MAX_RESPONSE_BYTES if max_bytes is None else max_bytes
    if type(limit_bytes) is not int or limit_bytes <= 0:
        raise FetchError("error")
    context = ssl.create_default_context()
    connection = http.client.HTTPSConnection(
        API_HOST, API_PORT, timeout=limit_timeout, context=context)
    try:
        connection.request(
            "GET", API_TARGET.format(account=account), headers=dict(REQUEST_HEADERS))
        response = connection.getresponse()
        status = response.status
        if 300 <= status < 400:
            raise FetchError("redirect")
        if status != 200:
            raise FetchError("http")
        declared = response.getheader("Content-Length")
        if declared is not None:
            try:
                length = int(declared.strip())
            except (AttributeError, TypeError, ValueError):
                raise FetchError("protocol")
            if length < 0:
                raise FetchError("protocol")
            if length > limit_bytes:
                raise FetchError("limit")
        body = response.read(limit_bytes + 1)
        if not isinstance(body, (bytes, bytearray)):
            raise FetchError("protocol")
        if len(body) > limit_bytes:
            raise FetchError("limit")
        return bytes(body)
    except FetchError:
        raise
    except (socket.timeout, TimeoutError):
        raise FetchError("timeout")
    except ssl.SSLError:
        raise FetchError("unavailable")
    except (OSError, http.client.HTTPException, ValueError):
        raise FetchError("unavailable")
    finally:
        try:
            connection.close()
        except Exception:
            pass


# ---------------------------------------------------------------------------
# Event summarisation: UTC dates and counts only.
# ---------------------------------------------------------------------------

def _utc_day(value: object) -> str | None:
    if type(value) is not str:
        return None
    match = CREATED_RE.fullmatch(value)
    if match is None:
        return None
    try:
        stamp = datetime(*(int(part) for part in match.groups()), tzinfo=timezone.utc)
    except ValueError:
        return None
    return stamp.date().isoformat()


def _summarise(document: object) -> tuple[dict | None, str]:
    if type(document) is not list:
        return None, "protocol"
    if len(document) > MAX_EVENTS:
        return None, "limit"
    counts: dict[str, int] = {}
    for event in document:
        if type(event) is not dict:
            return None, "protocol"
        day = _utc_day(event.get("created_at"))
        if day is None:
            return None, "protocol"
        public = event.get("public", True)
        if public is False:
            continue
        if public is not True:
            return None, "protocol"
        counts[day] = counts.get(day, 0) + 1
    days = [{"date": day, "count": counts[day]} for day in sorted(counts)]
    total = sum(counts.values())
    return _success(days, total, len(document) >= MAX_EVENTS), ""


# ---------------------------------------------------------------------------
# Public API and CLI.
# ---------------------------------------------------------------------------

def activity(account: object, env: Mapping[str, str] | None = None, *,
             fetcher: Fetcher | None = None) -> dict:
    """Fetch and summarise public events for one validated account."""
    if not valid_account(account):
        return _failure("invalid")
    source = os.environ if env is None else env
    refused = _gate(source)
    if refused:
        return _failure(refused)
    call = _default_fetch if fetcher is None else fetcher
    try:
        body = call(account)  # type: ignore[arg-type]
    except FetchError as error:
        return _failure(error.reason if error.reason in FETCH_REASONS else "error")
    except Exception:
        return _failure("error")
    if type(body) is not bytes:
        return _failure("protocol")
    if len(body) > MAX_RESPONSE_BYTES:
        return _failure("limit")
    try:
        text = body.decode("utf-8")
    except UnicodeDecodeError:
        return _failure("protocol")
    try:
        document = json.loads(text, parse_constant=_reject_constant)
    except (ValueError, TypeError, RecursionError):
        return _failure("protocol")
    result, error = _summarise(document)
    if error or result is None:
        return _failure(error or "protocol")
    return result


def execute(raw: object, env: Mapping[str, str] | None = None, *,
            fetcher: Fetcher | None = None) -> dict:
    try:
        account = _parse_request(raw)
    except RequestError as error:
        return _failure(error.reason if error.reason in REASONS else "usage")
    return activity(account, env, fetcher=fetcher)


def main(argv: Sequence[str] | None = None, env: Mapping[str, str] | None = None,
         *, fetcher: Fetcher | None = None, stream=None, input_stream=None) -> int:
    try:
        args = list(sys.argv[1:] if argv is None else argv)
        if args:
            result = _failure("usage")
        else:
            source_in = sys.stdin.buffer if input_stream is None else input_stream
            # One line only: the widget keeps stdin open after writing its
            # JSON line, so waiting for EOF would hang.  The bound prevents
            # an unterminated line from growing without limit.
            raw = source_in.readline(MAX_INPUT_BYTES + 1)
            if isinstance(raw, (bytes, bytearray)) and len(raw) > MAX_INPUT_BYTES:
                result = _failure("usage")
            else:
                source_env = os.environ if env is None else env
                result = execute(raw, source_env, fetcher=fetcher)
    except Exception:
        result = _failure("error")
    line = json.dumps(result, ensure_ascii=True, separators=(",", ":")) + "\n"
    output = sys.stdout if stream is None else stream
    try:
        output.write(line)
        output.flush()
    except (BrokenPipeError, OSError, ValueError):
        pass
    return 0 if result.get("ok") is True else 1


if __name__ == "__main__":
    raise SystemExit(main())
