#!/usr/bin/env python3
"""Read-only local ICS agenda backend (Python 3.11 standard library only).

CLI contract::

    python3 -B calendar_events.py [--local] /absolute/file.ics-or-directory YYYY-MM-DD YYYY-MM-DD

The command prints exactly one compact JSON line and exits 0 when ``ok`` is
true, otherwise 1.  The date range is inclusive and may span at most 93 days.

Each event item is one occurrence with its start date.  Timed values are shown
as wall-clock times in the event's own timezone (floating values stay floating,
TZID values use their ZoneInfo zone, UTC values use UTC).  ``continues`` is true
when the occurrence ends on a later local calendar date; for all-day events it
is true only when the event spans more than one day.  Recurring occurrences
have ids ``UID@slot``; single events use ``UID``. With --local, project aware
times and alerts into the system zone, include lastDate (inclusive) and look
back up to a month to include events already in progress.

The module never writes files, never follows symlinks, never opens special
files for reading, never accesses the network, and never includes ICS content in
error results.
"""

from __future__ import annotations

import calendar
import errno
import json
import os
import re
import stat
import sys
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta, timezone, tzinfo
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

__all__ = ["Limits", "DEFAULT_LIMITS", "read_calendar", "main"]


# ---------------------------------------------------------------------------
# Limits and result contract
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Limits:
    """All resource bounds used by the reader.  Tests may pass a modified copy."""

    max_range_days: int = 93
    max_files: int = 64
    max_dir_entries: int = 4096
    max_file_bytes: int = 2 * 1024 * 1024
    max_total_bytes: int = 8 * 1024 * 1024
    max_lines_per_file: int = 40_000
    max_unfolded_line_chars: int = 16_384
    max_components_per_file: int = 20_000
    max_properties_per_file: int = 100_000
    max_props_per_component: int = 512
    max_component_depth: int = 16
    max_vevents_per_file: int = 2_000
    max_events: int = 2_000
    max_occurrences_per_event: int = 500
    max_alarms_per_event: int = 16
    max_rrule_steps_per_event: int = 25_000
    max_rrule_steps_total: int = 100_000
    max_tzids: int = 128
    max_text_chars: int = 4_096
    max_uid_chars: int = 1_024
    max_tzid_chars: int = 255
    max_duration_days: int = 36_600


DEFAULT_LIMITS = Limits()

_REASON_ORDER = ("limit", "permission", "invalid", "unsupported", "missing", "failed")
_ICAL_SUFFIXES = (".ics", ".ical")


class CalendarError(Exception):
    """Internal error carrying only a fixed reason token (never ICS content)."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


class _EventProblem(CalendarError):
    """A problem isolated to one VEVENT; other events may still be usable."""


def _result(ok: bool, events: list[dict[str, Any]] | None = None,
            partial: bool = False, reason: str = "") -> dict[str, Any]:
    return {
        "ok": bool(ok),
        "events": events if events is not None else [],
        "partial": bool(partial),
        "reason": reason,
    }


def _error(reason: str) -> dict[str, Any]:
    return _result(False, [], False, reason)


def _success(events: list[dict[str, Any]], reason: str = "") -> dict[str, Any]:
    return _result(True, events, bool(reason), reason)


def _priority(issues: set[str]) -> str:
    for reason in _REASON_ORDER:
        if reason in issues:
            return reason
    return "limit" if issues else ""


# ---------------------------------------------------------------------------
# Small date/time helpers
# ---------------------------------------------------------------------------

_DATE8_RE = re.compile(r"^(\d{4})(\d{2})(\d{2})$")
_DT_RE = re.compile(
    r"^(\d{4})(\d{2})(\d{2})[Tt](\d{2})(\d{2})(\d{2})?([Zz])?$"
)
_ISO_DATE_RE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})$")
_DURATION_RE = re.compile(
    r"^([+-])?[Pp](?:(\d{1,9})[Ww]|(?:(\d{1,9})[Dd])?"
    r"(?:[Tt](?:(\d{1,9})[Hh])?(?:(\d{1,9})[Mm])?(?:(\d{1,9})[Ss])?)?)$"
)
_COMPONENT_RE = re.compile(r"^[A-Z0-9-]+$")
_PROPERTY_RE = re.compile(r"^[A-Za-z0-9-]+$")
_BYDAY_RE = re.compile(r"^([+-]?\d{1,2})?(MO|TU|WE|TH|FR|SA|SU)$")
_WEEKDAYS = {"MO": 0, "TU": 1, "WE": 2, "TH": 3, "FR": 4, "SA": 5, "SU": 6}
_SUPPORTED_FREQS = {"DAILY", "WEEKLY", "MONTHLY", "YEARLY"}


def _fmt_date(value: date) -> str:
    return f"{value.year:04d}-{value.month:02d}-{value.day:02d}"


def _fmt_hm(value: datetime) -> str:
    return f"{value.hour:02d}:{value.minute:02d}"


def _fmt_alarm(value: datetime) -> str:
    return (
        f"{value.year:04d}-{value.month:02d}-{value.day:02d}"
        f"T{value.hour:02d}:{value.minute:02d}"
    )


def _fmt_stamp(value: datetime) -> str:
    return (
        f"{value.year:04d}{value.month:02d}{value.day:02d}T"
        f"{value.hour:02d}{value.minute:02d}{value.second:02d}"
    )


def _parse_date8(raw: str) -> date:
    match = _DATE8_RE.fullmatch(raw)
    if not match:
        raise _EventProblem("invalid")
    try:
        return date(int(match.group(1)), int(match.group(2)), int(match.group(3)))
    except ValueError as exc:
        raise _EventProblem("invalid") from exc


def _parse_iso_date(raw: Any) -> date:
    if isinstance(raw, datetime):
        raise CalendarError("invalid")
    if isinstance(raw, date):
        return raw
    if not isinstance(raw, str):
        raise CalendarError("invalid")
    match = _ISO_DATE_RE.fullmatch(raw)
    if not match:
        raise CalendarError("invalid")
    try:
        return date(int(match.group(1)), int(match.group(2)), int(match.group(3)))
    except ValueError as exc:
        raise CalendarError("invalid") from exc


def _parse_duration(raw: str) -> timedelta:
    """Parse a bounded RFC 5545 duration."""
    raw = raw.strip()
    if not raw or len(raw) > 24:
        raise _EventProblem("invalid")
    match = _DURATION_RE.fullmatch(raw)
    if not match:
        raise _EventProblem("invalid")
    sign, weeks, days, hours, minutes, seconds = match.groups()
    if all(part is None for part in (weeks, days, hours, minutes, seconds)):
        raise _EventProblem("invalid")
    if "T" in raw.upper() and all(part is None for part in (hours, minutes, seconds)):
        raise _EventProblem("invalid")
    try:
        delta = timedelta(
            weeks=int(weeks) if weeks else 0,
            days=int(days) if days else 0,
            hours=int(hours) if hours else 0,
            minutes=int(minutes) if minutes else 0,
            seconds=int(seconds) if seconds else 0,
        )
    except (OverflowError, ValueError) as exc:
        raise _EventProblem("invalid") from exc
    if sign == "-":
        delta = -delta
    return delta


# ---------------------------------------------------------------------------
# ICS content-line parsing
# ---------------------------------------------------------------------------


def _unfold_lines(text: str, limits: Limits) -> list[str]:
    if "\x00" in text:
        raise CalendarError("invalid")
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    physical = normalized.split("\n")
    line_count = len(physical) - 1 if physical and physical[-1] == "" else len(physical)
    if line_count > limits.max_lines_per_file:
        raise CalendarError("limit")

    lines: list[str] = []
    last_index = -1
    last_physical = len(physical) - 1
    for index, line in enumerate(physical):
        if index == last_physical and line == "":
            break
        if line.startswith((" ", "\t")):
            if last_index < 0:
                raise CalendarError("invalid")
            lines[last_index] += line[1:]
            if len(lines[last_index]) > limits.max_unfolded_line_chars:
                raise CalendarError("limit")
        elif line == "":
            last_index = -1
        else:
            if len(line) > limits.max_unfolded_line_chars:
                raise CalendarError("limit")
            lines.append(line)
            last_index = len(lines) - 1
    return lines


def _decode_param_value(raw: str) -> str:
    if raw.startswith('"'):
        if len(raw) < 2 or not raw.endswith('"'):
            raise CalendarError("invalid")
        raw = raw[1:-1]
    out: list[str] = []
    index = 0
    while index < len(raw):
        char = raw[index]
        if char == "^" and index + 1 < len(raw):
            nxt = raw[index + 1]
            if nxt == "^":
                out.append("^")
            elif nxt in ("n", "N"):
                out.append("\n")
            elif nxt == "'":
                out.append('"')
            else:
                out.append("^" + nxt)
            index += 2
            continue
        out.append(char)
        index += 1
    return "".join(out)


def _parse_content_line(line: str) -> tuple[str, dict[str, str], str]:
    in_quotes = False
    colon = -1
    for index, char in enumerate(line):
        if char == '"':
            in_quotes = not in_quotes
        elif char == ":" and not in_quotes:
            colon = index
            break
    if colon <= 0 or in_quotes:
        raise CalendarError("invalid")

    head = line[:colon]
    value = line[colon + 1:]
    parts: list[str] = []
    current: list[str] = []
    in_quotes = False
    for char in head:
        if char == '"':
            in_quotes = not in_quotes
            current.append(char)
        elif char == ";" and not in_quotes:
            parts.append("".join(current))
            current = []
        else:
            current.append(char)
    if in_quotes:
        raise CalendarError("invalid")
    parts.append("".join(current))

    name = parts[0]
    if not _PROPERTY_RE.fullmatch(name):
        raise CalendarError("invalid")
    params: dict[str, str] = {}
    for part in parts[1:]:
        if "=" not in part:
            raise CalendarError("invalid")
        key, raw_value = part.split("=", 1)
        if not _PROPERTY_RE.fullmatch(key):
            raise CalendarError("invalid")
        params[key.upper()] = _decode_param_value(raw_value)
    return name.upper(), params, value


def _unescape_text(value: str) -> str:
    out: list[str] = []
    index = 0
    length = len(value)
    while index < length:
        char = value[index]
        if char == "\\" and index + 1 < length:
            nxt = value[index + 1]
            if nxt in ("n", "N"):
                out.append("\n")
            elif nxt in ("\\", ",", ";"):
                out.append(nxt)
            else:
                out.append(nxt)
            index += 2
        else:
            out.append(char)
            index += 1
    return "".join(out)


# ---------------------------------------------------------------------------
# Timezone and date-time parsing
# ---------------------------------------------------------------------------


class _ReadContext:
    def __init__(self, limits: Limits) -> None:
        self.limits = limits
        self.zones: dict[str, tzinfo] = {}
        self._order = 0

    def next_order(self) -> int:
        value = self._order
        self._order += 1
        return value

    def zone(self, tzid: str) -> tzinfo:
        if tzid in self.zones:
            return self.zones[tzid]
        if not tzid or len(tzid) > self.limits.max_tzid_chars:
            raise _EventProblem("unsupported")
        if len(self.zones) >= self.limits.max_tzids:
            raise _EventProblem("limit")
        try:
            zone = ZoneInfo(tzid)
        except (ZoneInfoNotFoundError, ValueError, OSError, KeyError):
            raise _EventProblem("unsupported") from None
        self.zones[tzid] = zone
        return zone


@dataclass
class _When:
    all_day: bool
    value: date | datetime
    tz: tzinfo | None


def _parse_datetime_token(raw: str, tzid: str | None,
                          ctx: _ReadContext) -> tuple[datetime, tzinfo | None]:
    match = _DT_RE.fullmatch(raw)
    if not match:
        raise _EventProblem("invalid")
    year, month, day, hour, minute, second, zulu = match.groups()
    try:
        naive = datetime(
            int(year), int(month), int(day), int(hour), int(minute),
            int(second) if second else 0,
        )
    except ValueError as exc:
        raise _EventProblem("invalid") from exc
    if zulu:
        return naive.replace(tzinfo=timezone.utc), timezone.utc
    if tzid:
        zone = ctx.zone(tzid)
        return naive.replace(tzinfo=zone), zone
    return naive, None


def _parse_when_token(raw: str, value_type: str, tzid: str | None,
                      ctx: _ReadContext) -> _When:
    raw = raw.strip()
    value_type = value_type.strip().upper()
    if value_type == "DATE":
        return _When(True, _parse_date8(raw), None)
    if value_type == "DATE-TIME":
        if _DATE8_RE.fullmatch(raw):
            raise _EventProblem("invalid")
        value, zone = _parse_datetime_token(raw, tzid, ctx)
        return _When(False, value, zone)
    if value_type:
        raise _EventProblem("unsupported")
    if _DATE8_RE.fullmatch(raw):
        return _When(True, _parse_date8(raw), None)
    value, zone = _parse_datetime_token(raw, tzid, ctx)
    return _When(False, value, zone)


def _normalize_to_ctx(value: date | datetime, all_day: bool,
                      ctx_tz: tzinfo | None) -> date | datetime:
    if all_day:
        if isinstance(value, datetime):
            return value.date()
        return value
    if ctx_tz is not None:
        if isinstance(value, datetime):
            if value.tzinfo is None:
                return value.replace(tzinfo=ctx_tz)
            return value.astimezone(ctx_tz)
        return datetime.combine(value, time.min, tzinfo=ctx_tz)
    if isinstance(value, datetime):
        if value.tzinfo is not None:
            return value.astimezone(timezone.utc).replace(tzinfo=None)
        return value
    return datetime.combine(value, time.min)


def _key_for_start(value: date | datetime, all_day: bool,
                   ctx_tz: tzinfo | None) -> tuple[str, Any]:
    if all_day:
        if isinstance(value, datetime):
            value = value.date()
        return ("d", value)
    if not isinstance(value, datetime):
        value = datetime.combine(value, time.min)
    if ctx_tz is not None:
        if value.tzinfo is None:
            value = value.replace(tzinfo=ctx_tz)
        value = value.astimezone(ctx_tz)
        return ("a", value.astimezone(timezone.utc))
    if value.tzinfo is not None:
        value = value.astimezone(timezone.utc).replace(tzinfo=None)
    return ("n", value)


def _key_suffix(key: tuple[str, Any], display_tz: tzinfo | None) -> str:
    tag, value = key
    if tag == "d":
        return f"{value.year:04d}{value.month:02d}{value.day:02d}"
    if tag == "a":
        if display_tz is not None:
            value = value.astimezone(display_tz)
        else:
            value = value.astimezone(timezone.utc)
    return _fmt_stamp(value)


# ---------------------------------------------------------------------------
# Event model and VEVENT parsing
# ---------------------------------------------------------------------------


@dataclass
class _Alarm:
    kind: str  # "relative" or "absolute"
    delta: timedelta | None = None
    related_end: bool = False
    absolute: datetime | None = None


@dataclass
class _Rule:
    freq: str
    interval: int = 1
    count: int | None = None
    until: tuple[str, Any] | None = None
    byday: list[tuple[int | None, int]] = field(default_factory=list)
    wkst: int = 0


@dataclass
class _EventDef:
    uid: str
    order: int
    cancelled: bool = False
    all_day: bool = True
    dtstart: date | datetime | None = None
    tz: tzinfo | None = None
    duration_days: int = 1
    duration_td: timedelta = timedelta(0)
    rrule: _Rule | None = None
    rdates: list[date | datetime] = field(default_factory=list)
    exdates: list[date | datetime] = field(default_factory=list)
    recurrence_id: date | datetime | None = None
    alarms: list[_Alarm] = field(default_factory=list)
    title: str = ""
    location: str = ""
    sequence: int = 0
    rank_time: tuple[tuple[int, datetime], tuple[int, datetime]] = (
        (0, datetime.min), (0, datetime.min)
    )


_Prop = tuple[str, dict[str, str], str]


def _first_prop(props: list[_Prop], name: str) -> _Prop | None:
    for prop in props:
        if prop[0] == name:
            return prop
    return None


def _all_props(props: list[_Prop], name: str) -> list[_Prop]:
    return [prop for prop in props if prop[0] == name]


def _rank_dt(raw: str) -> tuple[int, datetime]:
    raw = raw.strip()
    match = _DT_RE.fullmatch(raw)
    if not match:
        return (0, datetime.min)
    year, month, day, hour, minute, second, zulu = match.groups()
    try:
        value = datetime(
            int(year), int(month), int(day), int(hour), int(minute),
            int(second) if second else 0,
        )
    except ValueError:
        return (0, datetime.min)
    return (1, value)


def _parse_rrule(raw: str, all_day: bool, ctx_tz: tzinfo | None,
                 ctx: _ReadContext) -> _Rule:
    if not raw or len(raw) > 2048:
        raise _EventProblem("invalid" if not raw else "limit")
    allowed = {"FREQ", "UNTIL", "COUNT", "INTERVAL", "BYDAY", "WKST"}
    values: dict[str, str] = {}
    for part in raw.split(";"):
        if "=" not in part:
            raise _EventProblem("invalid")
        key, value = part.split("=", 1)
        key = key.strip().upper()
        value = value.strip()
        if key not in allowed:
            raise _EventProblem("unsupported")
        if key in values:
            raise _EventProblem("invalid")
        values[key] = value
    freq_raw = values.get("FREQ")
    if not freq_raw:
        raise _EventProblem("invalid")
    freq = freq_raw.upper()
    if freq not in _SUPPORTED_FREQS:
        raise _EventProblem("unsupported")

    interval = 1
    if "INTERVAL" in values:
        raw_interval = values["INTERVAL"]
        if not re.fullmatch(r"\d{1,9}", raw_interval):
            raise _EventProblem("invalid")
        interval = int(raw_interval)
        if interval <= 0:
            raise _EventProblem("invalid")

    count: int | None = None
    if "COUNT" in values:
        raw_count = values["COUNT"]
        if not re.fullmatch(r"\d{1,9}", raw_count):
            raise _EventProblem("invalid")
        count = int(raw_count)
        if count <= 0:
            raise _EventProblem("invalid")

    until: tuple[str, Any] | None = None
    if "UNTIL" in values:
        raw_until = values["UNTIL"]
        if _DATE8_RE.fullmatch(raw_until):
            until_date = _parse_date8(raw_until)
            until = ("date", until_date)
        else:
            parsed = _parse_when_token(raw_until, "DATE-TIME", None, ctx)
            assert isinstance(parsed.value, datetime)
            dt = parsed.value
            if all_day:
                if dt.tzinfo is not None:
                    until = ("date", dt.astimezone(timezone.utc).date())
                else:
                    until = ("date", dt.date())
            elif ctx_tz is not None:
                aware = dt if dt.tzinfo is not None else dt.replace(tzinfo=ctx_tz)
                until = ("utc", aware.astimezone(timezone.utc))
            else:
                if dt.tzinfo is not None:
                    until = ("naive", dt.astimezone(timezone.utc).replace(tzinfo=None))
                else:
                    until = ("naive", dt)
    if count is not None and until is not None:
        raise _EventProblem("invalid")

    byday: list[tuple[int | None, int]] = []
    if "BYDAY" in values:
        raw_byday = values["BYDAY"]
        if not raw_byday:
            raise _EventProblem("invalid")
        seen_byday: set[tuple[int | None, int]] = set()
        for token in raw_byday.split(","):
            token = token.strip().upper()
            match = _BYDAY_RE.fullmatch(token)
            if not match:
                raise _EventProblem("invalid")
            ordinal = int(match.group(1)) if match.group(1) else None
            if ordinal is not None and (ordinal == 0 or abs(ordinal) > 53):
                raise _EventProblem("invalid")
            item = (ordinal, _WEEKDAYS[match.group(2)])
            if item not in seen_byday:
                seen_byday.add(item)
                byday.append(item)
        if not byday:
            raise _EventProblem("invalid")
        if freq in ("DAILY", "WEEKLY") and any(ord_ is not None for ord_, _ in byday):
            raise _EventProblem("invalid")

    wkst = 0
    if "WKST" in values:
        raw_wkst = values["WKST"].upper()
        match = _BYDAY_RE.fullmatch(raw_wkst)
        if not match or match.group(1) is not None:
            raise _EventProblem("invalid")
        wkst = _WEEKDAYS[match.group(2)]

    return _Rule(
        freq=freq, interval=interval, count=count, until=until,
        byday=byday, wkst=wkst,
    )


def _parse_trigger(prop: _Prop, ctx: _ReadContext,
                   limits: Limits) -> _Alarm:
    _, params, raw = prop
    raw = raw.strip()
    if not raw:
        raise _EventProblem("invalid")
    value_type = params.get("VALUE", "").strip().upper()
    tzid = params.get("TZID") or None
    if value_type == "DATE-TIME":
        parsed = _parse_when_token(raw, "DATE-TIME", tzid, ctx)
        if parsed.all_day or not isinstance(parsed.value, datetime):
            raise _EventProblem("invalid")
        return _Alarm(kind="absolute", absolute=parsed.value)
    if value_type not in ("", "DURATION"):
        raise _EventProblem("unsupported")
    if raw[0] in "+-Pp":
        delta = _parse_duration(raw)
        if abs(delta) > timedelta(days=limits.max_duration_days):
            raise _EventProblem("invalid")
        related = params.get("RELATED", "START").strip().upper()
        if related not in ("START", "END"):
            raise _EventProblem("invalid")
        return _Alarm(
            kind="relative", delta=delta, related_end=(related == "END")
        )
    parsed = _parse_when_token(raw, "DATE-TIME", tzid, ctx)
    if parsed.all_day or not isinstance(parsed.value, datetime):
        raise _EventProblem("invalid")
    return _Alarm(kind="absolute", absolute=parsed.value)


def _parse_alarms(raw_alarms: list[list[_Prop]], ctx: _ReadContext,
                  limits: Limits, issues: set[str]) -> list[_Alarm]:
    alarms: list[_Alarm] = []
    display_seen = 0
    for props in raw_alarms:
        action = _first_prop(props, "ACTION")
        if action is None or action[2].strip().upper() != "DISPLAY":
            continue
        display_seen += 1
        if display_seen > limits.max_alarms_per_event:
            issues.add("limit")
            continue
        trigger = _first_prop(props, "TRIGGER")
        if trigger is None:
            continue
        try:
            alarms.append(_parse_trigger(trigger, ctx, limits))
        except CalendarError:
            # A broken alarm must not hide the event; non-display alarms are ignored.
            continue
    return alarms


def _parse_date_list(prop: _Prop, ctx: _ReadContext) -> list[date | datetime]:
    _, params, raw = prop
    value_type = params.get("VALUE", "").strip().upper()
    if value_type == "PERIOD":
        raise _EventProblem("unsupported")
    tzid = params.get("TZID") or None
    result: list[date | datetime] = []
    if not raw.strip():
        raise _EventProblem("invalid")
    for token in raw.split(","):
        token = token.strip()
        if not token:
            raise _EventProblem("invalid")
        parsed = _parse_when_token(token, value_type, tzid, ctx)
        result.append(parsed.value)
    return result


def _parse_event(props: list[_Prop], raw_alarms: list[list[_Prop]], order: int,
                 ctx: _ReadContext, limits: Limits,
                 issues: set[str]) -> _EventDef:
    uid_prop = _first_prop(props, "UID")
    if uid_prop is None:
        raise _EventProblem("invalid")
    uid = _unescape_text(uid_prop[2]).strip()
    if not uid:
        raise _EventProblem("invalid")
    if len(uid) > limits.max_uid_chars:
        raise _EventProblem("limit")

    status_prop = _first_prop(props, "STATUS")
    status = status_prop[2].strip().upper() if status_prop is not None else ""
    cancelled = status == "CANCELLED"

    sequence = 0
    seq_prop = _first_prop(props, "SEQUENCE")
    if seq_prop is not None:
        raw_seq = seq_prop[2].strip()
        if re.fullmatch(r"\d{1,9}", raw_seq):
            sequence = int(raw_seq)

    last_mod = _first_prop(props, "LAST-MODIFIED")
    dtstamp = _first_prop(props, "DTSTAMP")
    rank_time = (
        _rank_dt(last_mod[2]) if last_mod is not None else (0, datetime.min),
        _rank_dt(dtstamp[2]) if dtstamp is not None else (0, datetime.min),
    )

    rec_id: date | datetime | None = None
    rec_prop = _first_prop(props, "RECURRENCE-ID")
    if rec_prop is not None:
        if rec_prop[1].get("RANGE", "").strip():
            # RANGE=THISANDFUTURE changes all following instances and is not
            # interpreted here; skipping the component is safer than treating
            # it as a single-instance override.
            raise _EventProblem("unsupported")
        parsed_rec = _parse_when_token(
            rec_prop[2], rec_prop[1].get("VALUE", ""),
            rec_prop[1].get("TZID") or None, ctx,
        )
        rec_id = parsed_rec.value

    ds_prop = _first_prop(props, "DTSTART")
    if ds_prop is None:
        if cancelled:
            return _EventDef(
                uid=uid, order=order, cancelled=True, recurrence_id=rec_id,
                sequence=sequence, rank_time=rank_time,
            )
        raise _EventProblem("invalid")

    # A cancelled component may omit or contain imperfect timing details; its
    # UID / RECURRENCE-ID are what suppress a master or an occurrence.
    if cancelled:
        all_day = False
        start_value: date | datetime | None = None
        start_tz: tzinfo | None = None
        try:
            parsed_ds = _parse_when_token(
                ds_prop[2], ds_prop[1].get("VALUE", ""),
                ds_prop[1].get("TZID") or None, ctx,
            )
            all_day = parsed_ds.all_day
            start_value = parsed_ds.value
            start_tz = None if all_day else parsed_ds.tz
        except CalendarError:
            pass
        return _EventDef(
            uid=uid, order=order, cancelled=True, all_day=all_day,
            dtstart=start_value, tz=start_tz, recurrence_id=rec_id,
            sequence=sequence, rank_time=rank_time,
        )

    parsed_ds = _parse_when_token(
        ds_prop[2], ds_prop[1].get("VALUE", ""),
        ds_prop[1].get("TZID") or None, ctx,
    )
    all_day = parsed_ds.all_day
    start_value = parsed_ds.value
    ctx_tz = None if all_day else parsed_ds.tz

    dtend_prop = _first_prop(props, "DTEND")
    duration_prop = _first_prop(props, "DURATION")
    if dtend_prop is not None and duration_prop is not None:
        raise _EventProblem("invalid")

    duration_days = 1
    duration_td = timedelta(0)
    if all_day:
        assert isinstance(start_value, date) and not isinstance(start_value, datetime)
        if dtend_prop is not None:
            parsed_end = _parse_when_token(
                dtend_prop[2], dtend_prop[1].get("VALUE", ""),
                dtend_prop[1].get("TZID") or None, ctx,
            )
            if not parsed_end.all_day or not isinstance(parsed_end.value, date):
                raise _EventProblem("invalid")
            if parsed_end.value <= start_value:
                raise _EventProblem("invalid")
            duration_days = (parsed_end.value - start_value).days
        elif duration_prop is not None:
            delta = _parse_duration(duration_prop[2])
            if delta <= timedelta(0):
                raise _EventProblem("invalid")
            if delta.total_seconds() % 86400 != 0:
                raise _EventProblem("invalid")
            duration_days = delta.days
        if duration_days <= 0:
            raise _EventProblem("invalid")
        if duration_days > limits.max_duration_days:
            raise _EventProblem("limit")
        duration_td = timedelta(days=duration_days)
    else:
        assert isinstance(start_value, datetime)
        if dtend_prop is not None:
            parsed_end = _parse_when_token(
                dtend_prop[2], dtend_prop[1].get("VALUE", ""),
                dtend_prop[1].get("TZID") or None, ctx,
            )
            if parsed_end.all_day or not isinstance(parsed_end.value, datetime):
                raise _EventProblem("invalid")
            end_dt = parsed_end.value
            if ctx_tz is not None:
                if end_dt.tzinfo is None:
                    end_dt = end_dt.replace(tzinfo=ctx_tz)
                delta = end_dt.astimezone(timezone.utc) - start_value.astimezone(timezone.utc)
            else:
                if end_dt.tzinfo is not None:
                    raise _EventProblem("invalid")
                delta = end_dt - start_value
            if delta.total_seconds() < 0:
                raise _EventProblem("invalid")
            duration_td = delta
        elif duration_prop is not None:
            delta = _parse_duration(duration_prop[2])
            if delta.total_seconds() < 0:
                raise _EventProblem("invalid")
            duration_td = delta
        if duration_td > timedelta(days=limits.max_duration_days):
            raise _EventProblem("limit")

    rdates: list[date | datetime] = []
    for prop in _all_props(props, "RDATE"):
        for value in _parse_date_list(prop, ctx):
            rdates.append(_normalize_to_ctx(value, all_day, ctx_tz))

    exdates: list[date | datetime] = []
    for prop in _all_props(props, "EXDATE"):
        for value in _parse_date_list(prop, ctx):
            exdates.append(_normalize_to_ctx(value, all_day, ctx_tz))

    rrule: _Rule | None = None
    rrule_prop = _first_prop(props, "RRULE")
    if rrule_prop is not None:
        rrule = _parse_rrule(rrule_prop[2], all_day, ctx_tz, ctx)

    alarms = _parse_alarms(raw_alarms, ctx, limits, issues)

    title_prop = _first_prop(props, "SUMMARY")
    title = _unescape_text(title_prop[2]) if title_prop is not None else ""
    if len(title) > limits.max_text_chars:
        title = title[:limits.max_text_chars]
        issues.add("limit")
    location_prop = _first_prop(props, "LOCATION")
    location = _unescape_text(location_prop[2]) if location_prop is not None else ""
    if len(location) > limits.max_text_chars:
        location = location[:limits.max_text_chars]
        issues.add("limit")

    return _EventDef(
        uid=uid, order=order, cancelled=False, all_day=all_day,
        dtstart=start_value, tz=ctx_tz, duration_days=duration_days,
        duration_td=duration_td, rrule=rrule, rdates=rdates, exdates=exdates,
        recurrence_id=rec_id, alarms=alarms, title=title, location=location,
        sequence=sequence, rank_time=rank_time,
    )


# ---------------------------------------------------------------------------
# Top-level ICS document parsing (bounded component stack)
# ---------------------------------------------------------------------------


@dataclass
class _Component:
    name: str
    keep: bool = False
    props: list[_Prop] = field(default_factory=list)
    alarms: list[list[_Prop]] = field(default_factory=list)


def _parse_ics(text: str, ctx: _ReadContext, limits: Limits,
               issues: set[str]) -> list[_EventDef]:
    lines = _unfold_lines(text, limits)
    stack: list[_Component] = []
    raw_events: list[tuple[list[_Prop], list[list[_Prop]]]] = []
    calendar_props: list[_Prop] = []
    cal_seen = False
    cal_closed = False
    components_seen = 0
    properties_seen = 0
    vevents_seen = 0

    for line in lines:
        name, params, value = _parse_content_line(line)
        if name == "BEGIN":
            comp_name = value.strip().upper()
            if not _COMPONENT_RE.fullmatch(comp_name):
                raise CalendarError("invalid")
            components_seen += 1
            if components_seen > limits.max_components_per_file:
                raise CalendarError("limit")
            if len(stack) >= limits.max_component_depth:
                raise CalendarError("limit")
            if not stack:
                if comp_name != "VCALENDAR" or cal_seen:
                    raise CalendarError("invalid")
                cal_seen = True
                stack.append(_Component("VCALENDAR", keep=True))
                continue
            if cal_closed or comp_name == "VCALENDAR":
                raise CalendarError("invalid")
            parent = stack[-1]
            if comp_name == "VEVENT":
                if parent.name != "VCALENDAR":
                    raise CalendarError("invalid")
                vevents_seen += 1
                keep = vevents_seen <= limits.max_vevents_per_file
                if not keep:
                    issues.add("limit")
                stack.append(_Component("VEVENT", keep=keep))
            elif comp_name == "VALARM":
                if parent.name != "VEVENT":
                    raise CalendarError("invalid")
                stack.append(_Component("VALARM", keep=parent.keep))
            else:
                stack.append(_Component(comp_name, keep=False))
            continue

        if name == "END":
            comp_name = value.strip().upper()
            if not _COMPONENT_RE.fullmatch(comp_name):
                raise CalendarError("invalid")
            if not stack or stack[-1].name != comp_name:
                raise CalendarError("invalid")
            finished = stack.pop()
            if comp_name == "VCALENDAR":
                if stack:
                    raise CalendarError("invalid")
                cal_closed = True
            elif comp_name == "VEVENT":
                if finished.keep:
                    raw_events.append((finished.props, finished.alarms))
            elif comp_name == "VALARM":
                if stack and stack[-1].name == "VEVENT" and stack[-1].keep:
                    stack[-1].alarms.append(finished.props)
            continue

        if not stack or cal_closed:
            raise CalendarError("invalid")
        properties_seen += 1
        if properties_seen > limits.max_properties_per_file:
            raise CalendarError("limit")
        top = stack[-1]
        if top.name == "VCALENDAR":
            if len(calendar_props) >= limits.max_props_per_component:
                raise CalendarError("limit")
            calendar_props.append((name, params, value))
        elif top.name == "VEVENT":
            if top.keep:
                if len(top.props) >= limits.max_props_per_component:
                    raise CalendarError("limit")
                top.props.append((name, params, value))
        elif top.name == "VALARM":
            if top.keep:
                if len(top.props) >= limits.max_props_per_component:
                    raise CalendarError("limit")
                top.props.append((name, params, value))
        # Properties of VTIMEZONE, STANDARD, DAYLIGHT and unknown components are ignored.

    if not cal_seen or not cal_closed or stack:
        raise CalendarError("invalid")

    method_prop = _first_prop(calendar_props, "METHOD")
    method_cancel = (
        method_prop is not None and method_prop[2].strip().upper() == "CANCEL"
    )

    defs: list[_EventDef] = []
    for props, raw_alarms in raw_events:
        order = ctx.next_order()
        try:
            event = _parse_event(props, raw_alarms, order, ctx, limits, issues)
        except CalendarError as exc:
            issues.add(exc.reason)
            continue
        if method_cancel:
            event.cancelled = True
        defs.append(event)
    return defs


# ---------------------------------------------------------------------------
# RRULE expansion (bounded work, window-aware fast-forward)
# ---------------------------------------------------------------------------


class _Budget:
    def __init__(self, limit: int) -> None:
        self.limit = limit
        self.used = 0


def _month_candidates(year: int, month: int, start_day: int,
                      byday: list[tuple[int | None, int]]) -> list[date]:
    last_day = calendar.monthrange(year, month)[1]
    if not byday:
        if start_day <= last_day:
            try:
                return [date(year, month, start_day)]
            except ValueError:
                return []
        return []
    chosen: set[int] = set()
    for ordinal, weekday in byday:
        matches = [
            day for day in range(1, last_day + 1)
            if date(year, month, day).weekday() == weekday
        ]
        if ordinal is None:
            chosen.update(matches)
        else:
            index = ordinal - 1 if ordinal > 0 else len(matches) + ordinal
            if 0 <= index < len(matches):
                chosen.add(matches[index])
    return [date(year, month, day) for day in sorted(chosen)]


def _year_candidates(year: int, start_month: int, start_day: int,
                     byday: list[tuple[int | None, int]]) -> list[date]:
    jan1 = date(year, 1, 1)
    dec31 = date(year, 12, 31)
    if not byday:
        try:
            return [date(year, start_month, start_day)]
        except ValueError:
            return []
    chosen: set[date] = set()
    for ordinal, weekday in byday:
        first = jan1 + timedelta(days=(weekday - jan1.weekday()) % 7)
        if ordinal is None:
            current = first
            while current <= dec31:
                chosen.add(current)
                current += timedelta(days=7)
        elif ordinal > 0:
            current = first + timedelta(days=7 * (ordinal - 1))
            if current <= dec31:
                chosen.add(current)
        else:
            last = dec31 - timedelta(days=(dec31.weekday() - weekday) % 7)
            current = last + timedelta(days=7 * (ordinal + 1))
            if current >= jan1:
                chosen.add(current)
    return sorted(chosen)


def _expand_rrule(rule: _Rule, wall_start: date | datetime, all_day: bool,
                  ctx_tz: tzinfo | None, window_start: date, window_end: date,
                  limits: Limits, total_budget: _Budget) -> tuple[list[date | datetime], bool]:
    """Expand one RRULE into wall-clock starts inside the inclusive window.

    Returns ``(starts, truncated)``.  DTSTART is the first counted instance.
    Without COUNT, periods far before the window are skipped arithmetically;
    with COUNT every period is walked under the step budget so COUNT stays
    exact.  All work, including empty filter periods, spends budget.
    """
    start_date = wall_start if all_day else wall_start.date()  # type: ignore[union-attr]
    if start_date > window_end:
        return [], False

    def within_until(candidate: date | datetime, cand_date: date) -> bool:
        if rule.until is None:
            return True
        mode, value = rule.until
        if mode == "date":
            return cand_date <= value
        if all_day:
            return candidate <= value  # type: ignore[operator]
        if mode == "utc":
            aware = candidate.replace(tzinfo=ctx_tz)  # type: ignore[union-attr]
            return aware.astimezone(timezone.utc) <= value
        return candidate <= value  # type: ignore[operator]

    if not within_until(wall_start, start_date):
        return [], False

    local_used = 0
    truncated = False

    def spend() -> bool:
        nonlocal local_used, truncated
        if (local_used >= limits.max_rrule_steps_per_event
                or total_budget.used >= total_budget.limit):
            truncated = True
            return False
        local_used += 1
        total_budget.used += 1
        return True

    results: list[date | datetime] = []
    count_target = rule.count
    count_used = 1 if count_target is not None else 0
    if start_date >= window_start:
        results.append(wall_start)

    start_time = None if all_day else wall_start.time()  # type: ignore[union-attr]
    interval = rule.interval

    def make_wall(day: date) -> date | datetime:
        if all_day:
            return day
        return datetime.combine(day, start_time)  # type: ignore[arg-type]

    if rule.freq == "WEEKLY":
        week0 = start_date - timedelta(days=(start_date.weekday() - rule.wkst) % 7)
    else:
        week0 = start_date

    period_index = 0
    if count_target is None:
        if rule.freq == "DAILY":
            delta = (window_start - start_date).days
            if delta > 0:
                period_index = max(0, delta // interval - 1)
        elif rule.freq == "WEEKLY":
            delta = (window_start - week0).days
            if delta > 0:
                period_index = max(0, delta // (7 * interval) - 1)
        elif rule.freq == "MONTHLY":
            m0 = (start_date.year - 1) * 12 + (start_date.month - 1)
            mt = (window_start.year - 1) * 12 + (window_start.month - 1)
            delta = mt - m0
            if delta > 0:
                period_index = max(0, delta // interval - 1)
        else:  # YEARLY
            delta = window_start.year - start_date.year
            if delta > 0:
                period_index = max(0, delta // interval - 1)

    byday = rule.byday
    byday_weekdays = {weekday for _, weekday in byday}
    stop_all = False

    while not stop_all and not truncated:
        if count_target is not None and count_used >= count_target:
            break
        try:
            if rule.freq == "DAILY":
                period_date = start_date + timedelta(days=period_index * interval)
                period_start = period_date
                candidates = (
                    [period_date]
                    if (not byday_weekdays or period_date.weekday() in byday_weekdays)
                    else []
                )
            elif rule.freq == "WEEKLY":
                week_start = week0 + timedelta(days=period_index * interval * 7)
                period_start = week_start
                wanted = byday_weekdays or {start_date.weekday()}
                candidates = [
                    week_start + timedelta(days=offset)
                    for offset in range(7)
                    if (week_start.weekday() + offset) % 7 in wanted
                ]
            elif rule.freq == "MONTHLY":
                month_number = (
                    (start_date.year - 1) * 12 + (start_date.month - 1)
                    + period_index * interval
                )
                year = month_number // 12 + 1
                month = month_number % 12 + 1
                if not 1 <= year <= 9999:
                    break
                period_start = date(year, month, 1)
                candidates = _month_candidates(year, month, start_date.day, byday)
            else:  # YEARLY
                year = start_date.year + period_index * interval
                if not 1 <= year <= 9999:
                    break
                period_start = date(year, 1, 1)
                candidates = _year_candidates(
                    year, start_date.month, start_date.day, byday
                )
        except (OverflowError, ValueError):
            break

        if period_start > window_end:
            break
        if rule.until is not None and rule.until[0] == "date":
            if period_start > rule.until[1]:
                break
        if not spend():
            break

        for day in candidates:
            if count_target is not None and count_used >= count_target:
                break
            if day > window_end:
                break
            candidate = make_wall(day)
            if candidate <= wall_start:
                continue
            if not within_until(candidate, day):
                stop_all = True
                break
            if not spend():
                break
            if count_target is not None:
                count_used += 1
            if day >= window_start:
                results.append(candidate)
        period_index += 1

    return results, truncated


# ---------------------------------------------------------------------------
# Dedupe, recurrence exceptions, occurrence materialization and alarms
# ---------------------------------------------------------------------------


def _rank_key(event: _EventDef) -> tuple[Any, ...]:
    return (event.sequence, event.rank_time, event.order)


def _master_context(master: _EventDef | None) -> tuple[bool, tzinfo | None] | None:
    if master is None or master.dtstart is None:
        return None
    if master.all_day:
        return True, None
    return False, master.tz


def _override_key(override: _EventDef, master: _EventDef | None) -> tuple[str, Any] | None:
    context = _master_context(master)
    if context is None:
        context = (override.all_day, None if override.all_day else override.tz)
    all_day, ctx_tz = context
    rid = override.recurrence_id
    if rid is None:
        return None
    if all_day:
        if isinstance(rid, datetime):
            return ("d", rid.date())
        return ("d", rid)
    if not isinstance(rid, datetime):
        return None
    if ctx_tz is not None:
        if rid.tzinfo is None:
            aware = rid.replace(tzinfo=ctx_tz)
        else:
            aware = rid.astimezone(ctx_tz)
        return ("a", aware.astimezone(timezone.utc))
    if rid.tzinfo is not None:
        return ("n", rid.astimezone(timezone.utc).replace(tzinfo=None))
    return ("n", rid)


def _wall_start(event: _EventDef) -> date | datetime:
    assert event.dtstart is not None
    if event.all_day:
        return event.dtstart
    assert isinstance(event.dtstart, datetime)
    if event.dtstart.tzinfo is not None:
        return event.dtstart.replace(tzinfo=None)
    return event.dtstart


def _from_wall(wall: date | datetime, event: _EventDef) -> date | datetime:
    if event.all_day:
        assert isinstance(wall, date) and not isinstance(wall, datetime)
        return wall
    assert isinstance(wall, datetime)
    if event.tz is not None:
        return wall.replace(tzinfo=event.tz)
    return wall


def _start_date(value: date | datetime, all_day: bool) -> date:
    if all_day:
        assert isinstance(value, date) and not isinstance(value, datetime)
        return value
    assert isinstance(value, datetime)
    return value.date()


def _in_window(value: date | datetime, all_day: bool,
               window_start: date, window_end: date) -> bool:
    return window_start <= _start_date(value, all_day) <= window_end


def _sortable_wall(value: date | datetime, all_day: bool) -> Any:
    if all_day:
        return value
    assert isinstance(value, datetime)
    if value.tzinfo is not None:
        return value.astimezone(timezone.utc)
    return value


def _compute_alarm(event: _EventDef, start_dt: datetime, end_dt: datetime,
                   recurring: bool, local: bool = False) -> str:
    best: tuple[Any, datetime] | None = None
    for alarm in event.alarms:
        if alarm.kind == "relative":
            assert alarm.delta is not None
            reference = end_dt if alarm.related_end else start_dt
            if reference.tzinfo is not None:
                value = (
                    reference.astimezone(timezone.utc) + alarm.delta
                ).astimezone(reference.tzinfo)
                sort_key: Any = value.astimezone(timezone.utc)
            else:
                value = reference + alarm.delta
                sort_key = value
        else:
            assert alarm.absolute is not None
            absolute = alarm.absolute
            if start_dt.tzinfo is not None:
                if absolute.tzinfo is not None:
                    value = absolute.astimezone(start_dt.tzinfo)
                else:
                    value = absolute.replace(tzinfo=start_dt.tzinfo)
            else:
                if absolute.tzinfo is not None:
                    value = absolute.astimezone(None if local else timezone.utc).replace(tzinfo=None)
                else:
                    value = absolute
            if recurring and value.date() != start_dt.date():
                continue
            sort_key = (
                value.astimezone(timezone.utc)
                if value.tzinfo is not None else value
            )
        # All keys for one occurrence share awareness; the wall value is a
        # deterministic tie breaker.
        candidate = ((1 if isinstance(sort_key, datetime) and sort_key.tzinfo else 0,
                      sort_key), value)
        if best is None or candidate[0] < best[0]:
            best = candidate
    if best is None:
        return ""
    value=best[1]
    return _fmt_alarm(value.astimezone() if local and value.tzinfo else value)


def _build_occurrence(event: _EventDef, start: date | datetime,
                      recurring: bool, local: bool = False) -> dict[str, Any]:
    if event.all_day:
        assert isinstance(start, date) and not isinstance(start, datetime)
        end_date = start + timedelta(days=event.duration_days)
        start_dt = datetime.combine(start, time.min)
        end_dt = datetime.combine(end_date, time.min)
        alarm = _compute_alarm(event, start_dt, end_dt, recurring,local)
        return {
            "date": _fmt_date(start),
            **({"lastDate":_fmt_date(max(start,end_date-timedelta(days=1)))} if local else {}),
            "title": event.title,
            "location": event.location,
            "start": "",
            "end": "",
            "allDay": True,
            "continues": event.duration_days > 1,
            "alarm": alarm,
        }
    assert isinstance(start, datetime)
    if start.tzinfo is not None:
        end_dt = (
            start.astimezone(timezone.utc) + event.duration_td
        ).astimezone(start.tzinfo)
    else:
        end_dt = start + event.duration_td
    alarm = _compute_alarm(event, start, end_dt, recurring,local)
    if local and start.tzinfo is not None:
        start,end_dt=start.astimezone(),end_dt.astimezone()
    last=end_dt.date()
    if end_dt.time()==time.min and last>start.date():
        last-=timedelta(days=1)
    return {
        "date": _fmt_date(start.date()),
        **({"lastDate":_fmt_date(last)} if local else {}),
        "title": event.title,
        "location": event.location,
        "start": _fmt_hm(start),
        "end": _fmt_hm(end_dt),
        "allDay": False,
        "continues": end_dt.date() > start.date(),
        "alarm": alarm,
    }


class _Normalizer:
    def __init__(self, limits: Limits, window_start: date, window_end: date,
                 budget: _Budget, local: bool = False) -> None:
        self.local = local
        self.limits = limits
        self.window_start = window_start
        self.window_end = window_end
        self.budget = budget
        self.events: list[dict[str, Any]] = []
        self.issues: set[str] = set()
        self._used_ids: set[str] = set()
        self.group_count = 0
        self.stop = False

    def unique_id(self, base: str) -> str:
        if base not in self._used_ids:
            self._used_ids.add(base)
            return base
        suffix = 2
        while f"{base}#{suffix}" in self._used_ids:
            suffix += 1
        result = f"{base}#{suffix}"
        self._used_ids.add(result)
        return result

    def add(self, event: _EventDef, start: date | datetime,
            base_id: str, recurring: bool) -> None:
        if self.stop:
            return
        if len(self.events) >= self.limits.max_events:
            self.issues.add("limit")
            self.stop = True
            return
        try:
            body = _build_occurrence(event, start, recurring, self.local)
            if self.local and (body["lastDate"]<_fmt_date(self.window_start) or body["date"]>_fmt_date(self.window_end)):
                return
        except (OverflowError, ValueError):
            # E.g. an occurrence at 9999-12-31 whose end crosses year 10000.
            self.issues.add("limit")
            return
        item = {"id": self.unique_id(base_id), **body}
        self.events.append(item)
        self.group_count += 1


def _normalize_events(defs: list[_EventDef], limits: Limits, window_start: date,
                      window_end: date, total_budget: _Budget, local: bool = False
                      ) -> tuple[list[dict[str, Any]], set[str]]:
    groups: dict[str, list[_EventDef]] = {}
    for event in defs:
        groups.setdefault(event.uid, []).append(event)

    norm = _Normalizer(limits, window_start, window_end, total_budget, local)
    if local:
        # RRULE expansion remains in the event zone. Bound the extra work
        # for events that cross a month boundary and for timezone shifts.
        window_start=date.fromordinal(max(1,window_start.toordinal()-33))
        window_end=date.fromordinal(min(date.max.toordinal(),window_end.toordinal()+2))

    for uid, group in groups.items():
        if norm.stop:
            break
        masters = [e for e in group if e.recurrence_id is None]
        override_defs = [e for e in group if e.recurrence_id is not None]
        master = max(masters, key=_rank_key) if masters else None

        overrides: dict[tuple[str, Any], _EventDef] = {}
        for candidate in override_defs:
            key = _override_key(candidate, master)
            if key is None:
                norm.issues.add("invalid")
                continue
            current = overrides.get(key)
            if current is None or _rank_key(candidate) > _rank_key(current):
                overrides[key] = candidate

        master_active = (
            master is not None and not master.cancelled and master.dtstart is not None
        )
        series_ids = master is not None and (
            master.rrule is not None or bool(master.rdates) or bool(overrides)
        )
        master_display_tz: tzinfo | None = None
        if master is not None and not master.all_day:
            master_display_tz = master.tz

        norm.group_count = 0
        if master_active:
            assert master is not None and master.dtstart is not None
            if master.rrule is not None:
                wall_starts, truncated = _expand_rrule(
                    master.rrule, _wall_start(master), master.all_day, master.tz,
                    window_start, window_end, limits, total_budget,
                )
                if truncated:
                    norm.issues.add("limit")
                starts: list[date | datetime] = [
                    _from_wall(wall, master) for wall in wall_starts
                ]
            else:
                starts = [master.dtstart]
            starts.extend(master.rdates)

            excluded_keys = {
                _key_for_start(value, master.all_day, master.tz)
                for value in master.exdates
            }
            occurrences: list[tuple[Any, date | datetime, tuple[str, Any]]] = []
            seen_keys: set[tuple[str, Any]] = set()
            for value in starts:
                key = _key_for_start(value, master.all_day, master.tz)
                if key in seen_keys or key in excluded_keys or key in overrides:
                    continue
                seen_keys.add(key)
                if not _in_window(value, master.all_day, window_start, window_end):
                    continue
                occurrences.append(
                    (_sortable_wall(value, master.all_day), value, key)
                )
            occurrences.sort(key=lambda item: item[0])

            group_limited = False
            for _, value, key in occurrences:
                if norm.stop:
                    break
                if norm.group_count >= limits.max_occurrences_per_event:
                    norm.issues.add("limit")
                    group_limited = True
                    break
                if series_ids:
                    base_id = (
                        f"{uid}@{_key_suffix(key, master_display_tz)}"
                    )
                else:
                    base_id = uid
                norm.add(master, value, base_id, series_ids)
            if norm.stop or group_limited:
                continue

        # Active overrides are emitted with their own timing/fields.  Cancelled
        # overrides only suppress the master's matching slot above.
        override_items: list[tuple[Any, tuple[str, Any], _EventDef]] = []
        for key, override in overrides.items():
            if override.cancelled or override.dtstart is None:
                continue
            if not _in_window(
                override.dtstart, override.all_day, window_start, window_end
            ):
                continue
            override_items.append(
                (
                    _sortable_wall(override.dtstart, override.all_day),
                    key,
                    override,
                )
            )
        override_items.sort(key=lambda item: item[0])

        for _, key, override in override_items:
            if norm.stop:
                break
            if norm.group_count >= limits.max_occurrences_per_event:
                norm.issues.add("limit")
                break
            display_tz: tzinfo | None
            if master_display_tz is not None:
                display_tz = master_display_tz
            elif not override.all_day:
                display_tz = override.tz
            else:
                display_tz = None
            base_id = f"{uid}@{_key_suffix(key, display_tz)}"
            recurring = bool(series_ids or overrides)
            assert override.dtstart is not None
            norm.add(override, override.dtstart, base_id, recurring)

    events = sorted(
        norm.events,
        key=lambda item: (
            item["date"], item["start"], item["end"], item["title"], item["id"]
        ),
    )
    return events, norm.issues


# ---------------------------------------------------------------------------
# Safe local filesystem access
# ---------------------------------------------------------------------------

_OPEN_FLAGS = (
    os.O_RDONLY
    | getattr(os, "O_CLOEXEC", 0)
    | getattr(os, "O_NOFOLLOW", 0)
    | getattr(os, "O_NONBLOCK", 0)
)
_DIR_OPEN_FLAGS = _OPEN_FLAGS | getattr(os, "O_DIRECTORY", 0)


def _reason_for_oserror(exc: OSError) -> str:
    code = exc.errno
    if code in (errno.ENOENT, errno.ENOTDIR):
        return "missing"
    if code in (errno.EACCES, errno.EPERM):
        return "permission"
    if code in (errno.ELOOP, errno.ENAMETOOLONG, errno.EINVAL):
        return "invalid"
    return "failed"


def _has_ics_suffix(name: str) -> bool:
    lowered = name.casefold()
    return any(lowered.endswith(suffix) for suffix in _ICAL_SUFFIXES)


def _lstat_abs_no_symlink(path: str) -> os.stat_result:
    """lstat an absolute path, rejecting symlinks in any path component."""
    normalized = os.path.normpath(path)
    if normalized == os.sep:
        return os.lstat(os.sep)
    current = os.sep
    result: os.stat_result | None = None
    for part in normalized.split(os.sep):
        if not part:
            continue
        current = os.path.join(current, part)
        result = os.lstat(current)
        if stat.S_ISLNK(result.st_mode):
            raise CalendarError("invalid")
    if result is None:
        raise CalendarError("invalid")
    return result


def _read_fd_bounded(fd: int, max_bytes: int) -> bytes:
    st = os.fstat(fd)
    if not stat.S_ISREG(st.st_mode):
        raise CalendarError("invalid")
    if st.st_size > max_bytes:
        raise CalendarError("limit")
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = os.read(fd, min(65_536, max_bytes + 1 - total))
        if not chunk:
            break
        total += len(chunk)
        if total > max_bytes:
            raise CalendarError("limit")
        chunks.append(chunk)
    return b"".join(chunks)


def _decode_and_parse(data: bytes, ctx: _ReadContext, limits: Limits
                      ) -> tuple[list[_EventDef], set[str]]:
    if b"\x00" in data:
        raise CalendarError("invalid")
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise CalendarError("invalid") from exc
    issues: set[str] = set()
    defs = _parse_ics(text, ctx, limits, issues)
    return defs, issues


def _read_directory(dir_path: str, window_start: date, window_end: date,
                    limits: Limits, ctx: _ReadContext, local: bool = False) -> dict[str, Any]:
    dir_fd = os.open(dir_path, _DIR_OPEN_FLAGS)
    issues: set[str] = set()
    entries: list[tuple[str, int, int]] = []
    try:
        scanned = 0
        with os.scandir(dir_fd) as iterator:
            for entry in iterator:
                scanned += 1
                if scanned > limits.max_dir_entries:
                    issues.add("limit")
                    break
                name = entry.name
                if not _has_ics_suffix(name):
                    continue
                try:
                    info = entry.stat(follow_symlinks=False)
                except FileNotFoundError:
                    issues.add("missing")
                    continue
                except PermissionError:
                    issues.add("permission")
                    continue
                except OSError as exc:
                    issues.add(_reason_for_oserror(exc))
                    continue
                entries.append((name, info.st_mode, info.st_size))
        entries.sort(key=lambda item: item[0])

        defs: list[_EventDef] = []
        parsed_any = False
        accepted = 0
        total_bytes = 0
        for name, mode, scanned_size in entries:
            if stat.S_ISLNK(mode):
                issues.add("invalid")
                continue
            if stat.S_ISDIR(mode):
                continue
            if not stat.S_ISREG(mode):
                issues.add("invalid")
                continue
            if accepted >= limits.max_files:
                issues.add("limit")
                break
            accepted += 1
            remaining_total = limits.max_total_bytes - total_bytes
            if remaining_total <= 0:
                issues.add("limit")
                break
            if scanned_size > limits.max_file_bytes:
                issues.add("limit")
                continue
            if scanned_size > remaining_total:
                issues.add("limit")
                break
            try:
                file_fd = os.open(name, _OPEN_FLAGS, dir_fd=dir_fd)
            except OSError as exc:
                issues.add(_reason_for_oserror(exc))
                continue
            try:
                data = _read_fd_bounded(
                    file_fd, min(limits.max_file_bytes, remaining_total)
                )
            except CalendarError as exc:
                issues.add(exc.reason)
                if exc.reason == "limit":
                    break
                continue
            finally:
                os.close(file_fd)
            total_bytes += len(data)
            try:
                file_defs, file_issues = _decode_and_parse(data, ctx, limits)
            except CalendarError as exc:
                issues.add(exc.reason)
                continue
            issues.update(file_issues)
            if file_defs or not file_issues:
                parsed_any = True
                defs.extend(file_defs)

        if not parsed_any:
            if issues:
                return _error(_priority(issues))
            return _success([])

        budget = _Budget(limits.max_rrule_steps_total)
        events, norm_issues = _normalize_events(
            defs, limits, window_start, window_end, budget, local
        )
        issues.update(norm_issues)
        return _success(events, _priority(issues) if issues else "")
    finally:
        os.close(dir_fd)


# ---------------------------------------------------------------------------
# Public API and CLI
# ---------------------------------------------------------------------------


def read_calendar(path: str | os.PathLike[str], start_date: Any,
                  end_date: Any, limits: Limits | None = None, *, local: bool = False) -> dict[str, Any]:
    """Read local ICS file(s) and return the JSON-ready contract dictionary.

    Expected failures are returned as ``{"ok": False, ...}`` with a fixed
    reason token; no ICS content, path or exception text is ever returned.
    """
    lim = limits if isinstance(limits, Limits) else DEFAULT_LIMITS
    try:
        window_start = _parse_iso_date(start_date)
        window_end = _parse_iso_date(end_date)
        if window_start > window_end:
            return _error("invalid")
        if (window_end - window_start).days + 1 > lim.max_range_days:
            return _error("limit")

        try:
            raw_path: Any = os.fspath(path)  # type: ignore[arg-type]
        except TypeError:
            return _error("invalid")
        if (not isinstance(raw_path, str) or not raw_path
                or "\x00" in raw_path or not os.path.isabs(raw_path)):
            return _error("invalid")
        if ".." in raw_path.split(os.sep):
            # Lexical normalization of "link/.." can disagree with kernel
            # resolution through a symlink; refuse such paths outright.
            return _error("invalid")
        safe_path = os.path.normpath(raw_path)

        info = _lstat_abs_no_symlink(safe_path)
        mode = info.st_mode
        if stat.S_ISLNK(mode):
            return _error("invalid")
        if stat.S_ISDIR(mode):
            return _read_directory(safe_path, window_start, window_end, lim, _ReadContext(lim),local)
        if not stat.S_ISREG(mode):
            return _error("invalid")
        if not _has_ics_suffix(safe_path):
            return _error("unsupported")

        ctx = _ReadContext(lim)
        fd = os.open(safe_path, _OPEN_FLAGS)
        try:
            data = _read_fd_bounded(fd, lim.max_file_bytes)
        finally:
            os.close(fd)

        defs, file_issues = _decode_and_parse(data, ctx, lim)
        if not defs and file_issues:
            return _error(_priority(file_issues))

        budget = _Budget(lim.max_rrule_steps_total)
        events, norm_issues = _normalize_events(
            defs, lim, window_start, window_end, budget, local
        )
        all_issues = set(file_issues)
        all_issues.update(norm_issues)
        return _success(events, _priority(all_issues) if all_issues else "")
    except CalendarError as exc:
        return _error(exc.reason)
    except PermissionError:
        return _error("permission")
    except FileNotFoundError:
        return _error("missing")
    except OSError as exc:
        return _error(_reason_for_oserror(exc))
    except (ValueError, TypeError):
        return _error("invalid")
    except Exception:
        return _error("failed")


def _json_line(result: dict[str, Any]) -> str:
    return json.dumps(result, ensure_ascii=False, separators=(",", ":")) + "\n"


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else list(argv)
    local = bool(args and args[0]=="--local")
    if local:
        args=args[1:]
    if len(args) != 3:
        result = _error("invalid")
    else:
        result = read_calendar(args[0], args[1], args[2], local=local)
    try:
        line = _json_line(result)
    except Exception:
        result = _error("failed")
        line = _json_line(result)
    try:
        sys.stdout.write(line)
        sys.stdout.flush()
    except Exception:
        return 1
    return 0 if result.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
